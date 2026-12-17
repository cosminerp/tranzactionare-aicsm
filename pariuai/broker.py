"""Execuția: simulare (bani virtuali, prețuri reale) sau Kraken (bani reali). Contabilitate în Decimal."""
import json
import time
from decimal import Decimal, ROUND_HALF_UP

from .config import DATA_DIR
from .decontare_m32 import atomic
from .contabilitate import Registru

FEE_RATE = Decimal("0.0005")     # comision taker Kraken Futures (aprox.)
SLIPPAGE = Decimal("0.0003")


def D(x) -> Decimal:
    return Decimal(str(x))


def money(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


class PaperBroker:
    """Simulare: execută la prețul real de pe Kraken, cu comision și alunecare."""

    mode = "simulare"

    def __init__(self, store, capital: float):
        self.store = store
        self.file = DATA_DIR / "simulare.json"
        self.cash = D(capital)
        self.positions = {}
        self.hedges = {}  # acoperirea pe BTC: simbol -> {"units": +long/-short, "entry": preț mediu}
        if self.file.exists():
            st = json.loads(self.file.read_text(encoding="utf-8"))
            self.cash = D(st["cash"])
            self.positions = st["positions"]
            self.hedges = st.get("acoperire", {})
        store.execute("CREATE TABLE IF NOT EXISTS acoperire (ts INTEGER, symbol TEXT, delta REAL, price REAL, pnl REAL, fee REAL, mode TEXT)")
        # registrul contabil: fiecare mișcare de numerar are un rând (contabilitate.py); la prima pornire cu registrul,
        # istoricul se reface din trades/acoperire/funding, apoi se verifică imediat față de numerar
        try:
            self._reg().reconstituie(self.mode, self.cash, capital, FEE_RATE)
            self.reconciliaza(salveaza=False)
        except Exception as e:
            try:
                store.log(f"Registrul contabil nu a putut fi reconstituit: {e}", "warn")
            except Exception:
                pass

    # ---------- registrul contabil ----------
    def _reg(self):
        r = getattr(self, "registru", None)
        if r is None:  # LiveBroker nu trece prin __init__-ul simulării: registrul se creează la prima scriere
            r = self.registru = Registru(self.store)
        return r

    def _jurnal(self, tip, suma, symbol=None, trade_id=None, nota=None):
        if suma:
            self._reg().inregistreaza(self.mode, tip, suma, symbol, trade_id, nota)

    def _mijloc(self, symbol):
        """Mijlocul cotației de acum, (bid + ask) / 2, de la motor (`mijloc_fn`); None dacă lipsește."""
        fn = getattr(self, "mijloc_fn", None)
        if fn is None:
            return None
        try:
            m = fn(symbol)
            return float(m) if m is not None else None
        except Exception:
            return None

    def _pret_executie(self, symbol, price, side, spread):
        """[CONT] M10/V4 (protocolul: „la long plătești ask la intrare și primești bid la ieșire”): în simulare, execuția
        pornește de la mijlocul cotației, nu de la ultima tranzacție: cumperi la ask, vinzi la bid, plus alunecarea.
        Ultima tranzacție sare între bid și ask (bid/ask bounce): pe 35 de execuții reale din 9–10.12 a dat 7 execuții
        mai bune decât mijlocul (imposibil pentru un ordin la piață) și un cost de 8,63 USD în loc de 15,65.
        Fără mijloc valid (lipsă sau > 5% de referință, ca la înregistrare) și pe bani reali: formula de până acum.
        Întoarce (prețul de execuție, mijlocul folosit sau None)."""
        if self.mode == "simulare":
            m = self._mijloc(symbol)
            try:
                if m is not None and m > 0 and abs(m / float(price) - 1) <= 0.05:
                    return self._fill(m, side, spread), m
            except (TypeError, ValueError, ZeroDivisionError):
                pass
        return self._fill(price, side, spread), None

    def _executie(self, faza, symbol, sens, qty, ref, px, spread, trade_id=None, mid=None):
        """[CONT] P0.2: execuția cu mijlocul cotației de acum (motorul dă `mijloc_fn`); fără el, mijlocul = referința.
        `mid`: mijlocul cu care s-a calculat deja execuția (același, nu unul citit o clipă mai târziu)."""
        if mid is None:
            mid = self._mijloc(symbol)
        try:
            self._reg().inregistreaza_executie(self.mode, symbol, trade_id, faza, sens, qty, ref, mid, px, spread)
        except Exception:
            if getattr(self.store,"_salvare_m32",None) is not None:
                raise
        try:   # [M25 §2.6] identificatorul cotației folosite (ora de pe bursă + bid/ask), ca „aceeași cotație” să fie dovedibilă
            q = (getattr(self, "cotatie_fn", None) or (lambda _s: None))(symbol) or {}
            ts_q = int(float(q["ts"]) * 1000) if q.get("ts") else None
            with self.store._lock:
                self.store.conn.execute("CREATE TABLE IF NOT EXISTS executii_cotatie (ts INTEGER, mod TEXT, trade_id INTEGER, faza TEXT, "
                                        "simbol TEXT, ts_cotatie INTEGER, bid REAL, ask REAL, cantitate REAL, pret_executie REAL)")
                self.store.conn.execute("INSERT INTO executii_cotatie VALUES (?,?,?,?,?,?,?,?,?,?)",
                                        (int(time.time() * 1000), self.mode, trade_id, faza, symbol, ts_q, q.get("bid"), q.get("ask"),
                                         float(qty), float(px)))
                if not getattr(self.store,"_in_stop_simulat",False):
                    self.store.conn.commit()
        except Exception:  # noqa: BLE001
            pass

    def reconciliaza(self, ts=None, salveaza=True) -> dict:
        """Σ registru = numerarul simulării (abatere ≤ 0,01 USD), o dată pe bară. Nu ridică excepții.
        [CONT] P0.4: după reconcilierea de pe bară se testează și controalele (contabilitate_controale.py)."""
        rez = self.reconciliaza_registrul(ts, salveaza)
        if salveaza:
            self.testeaza_controale()
        return rez

    def reconciliaza_registrul(self, ts=None, salveaza=True):
        try:
            return self._reg().reconciliaza(self.mode, self.cash, ts, salveaza)
        except Exception as e:
            return {"ok": None, "eroare": str(e)}

    def orfane(self, varsta_min_ms: int = 600_000) -> list:
        """[M23 P0.1/P0.6] Tranzacții de simulare deschise în tabel (exit_ts NULL) care nu mai sunt în pozițiile brokerului
        (ex. UNI #214: ținută până la 09:00 UTC pe 13.12, apoi absentă din simulare.json, rândul rămas deschis)."""
        if self.mode != "simulare":
            return []
        tin = {int(p.get("trade_id")) for p in self.positions.values() if p.get("trade_id") is not None}
        lim = int(time.time() * 1000) - int(varsta_min_ms)
        try:
            rows = self.store.query("SELECT id, symbol, side, size, entry, entry_ts FROM trades WHERE mode = 'simulare' AND exit_ts IS NULL "
                                    "AND entry_ts <= ?", (lim,))
        except Exception:  # noqa: BLE001
            return []
        return [dict(zip(("id", "symbol", "side", "size", "entry", "entry_ts"), r)) for r in rows if int(r[0]) not in tin]

    def compenseaza_orfane(self, pret_la) -> dict:
        """[M23] Corecție prin înregistrări compensatoare justificate, niciodată prin ștergere: o tranzacție orfană se închide la
        momentul în care a încetat să fie ținută (ultima mișcare din registru pe acel trade_id) la închiderea orară de atunci
        (`pret_la(simbol, ts_ms)` → preț sau None), cu brutul și comisionul de ieșire în registru și numerarul ajustat egal
        (registru = numerar). Fără preț: rămâne nereconciliată și blochează intrările economice noi (ieșirile nu se amână)."""
        out = {"compensate": [], "nereconciliate": []}
        for t in self.orfane():
            tid = int(t["id"])
            try:
                r = self.store.query("SELECT MAX(ts) FROM jurnal_contabil WHERE trade_id = ?", (tid,))
                ts_fin = int(r[0][0]) if r and r[0][0] else int(t["entry_ts"])
            except Exception:  # noqa: BLE001
                ts_fin = int(t["entry_ts"])
            px = None
            try:
                px = pret_la(t["symbol"], ts_fin)
            except Exception:  # noqa: BLE001
                px = None
            if px is None or not float(px) > 0:
                out["nereconciliate"].append(tid)
                continue
            side = 1 if t["side"] == "long" else -1
            pxd = D(str(float(px)))
            gross = D(side) * D(str(t["size"])) * (pxd - D(str(t["entry"])))
            fee = pxd * D(str(t["size"])) * FEE_RATE
            pnl = gross - fee
            nota = f"M23 compensare: poziție orfană (absentă din broker după {ts_fin}); închisă la închiderea orară de atunci"
            n = self.store.execute("UPDATE trades SET exit_ts=?, exit=?, pnl=?, reason=? WHERE id=? AND exit_ts IS NULL",
                                   (ts_fin, float(pxd), money(pnl), "orfană: compensare M23", tid)).rowcount
            if not n:
                continue
            self.cash += pnl
            self._persist()
            self._jurnal("pnl_realizat", gross, t["symbol"], tid, nota)
            self._jurnal("comision_iesire", -fee, t["symbol"], tid, nota)
            out["compensate"].append({"id": tid, "simbol": t["symbol"], "ts": ts_fin, "pret": float(pxd), "net_usd": float(pnl)})
        try:
            if out["compensate"] or out["nereconciliate"]:
                self.store.log(f"M23: orfane compensate {out['compensate']}, nereconciliate {out['nereconciliate']}", "warn")
        except Exception:  # noqa: BLE001
            pass
        return out

    def testeaza_controale(self, instantaneu=None) -> dict:
        """[CONT] P0.4: stop pe poziție, stop zilnic și total, levier, buget de risc, poarta pentru bani reali, acoperirea,
        pe datele salvate. Doar citește: nu schimbă limite, poziții sau decizii. Nu ridică excepții."""
        try:
            from .contabilitate_controale import TesterControale, setari_controale, stare_controale
            t = getattr(self, "controale", None)
            if t is None:
                t = self.controale = TesterControale(self.store)
            poz, hedge = instantaneu if instantaneu is not None else (self.positions, getattr(self, "hedges", {}) or {})
            return t.testeaza(self.mode, setari_controale(), stare_controale(), poz, hedge)
        except Exception as e:
            return {"eroare": str(e)}

    def situatie_contabila(self) -> dict:
        try:
            v = dict(self._reg().status(self.mode))
            t = getattr(self, "controale", None)
            if t is not None and t.ultimul:
                v["controale"] = t.ultimul
            return v
        except Exception as e:
            return {"eroare": str(e)}

    def _persist(self):
        salvare=getattr(self.store,"_salvare_m32",None)
        if salvare is not None and salvare.b is self:
            salvare.scrie=True
            return
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"cash": str(self.cash), "positions": self.positions, "acoperire": self.hedges},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    def reset(self, capital: float):
        before = self.cash
        self.cash = D(capital); self.positions = {}; self.hedges = {}; self._persist()
        self._jurnal("resetare", D(capital) - before, nota="simularea repornită de la zero")

    def equity(self, prices: dict) -> float:
        eq = self.cash
        for s, p in self.positions.items():
            px = D(prices.get(s, p["entry"]))
            eq += D(p["side"]) * D(p["size"]) * (px - D(p["entry"]))
        for s, h in self.hedges.items():
            eq += D(h["units"]) * (D(prices.get(s, h["entry"])) - D(h["entry"]))
        return money(eq)

    @staticmethod
    def _fill(price, side, spread) -> Decimal:
        """Prețul real de execuție la piață: cumperi la ask, vinzi la bid (jumătate de spread) + alunecare."""
        return D(price) * (1 + (SLIPPAGE + D(spread or 0) / 2) * D(side))

    @atomic
    def set_hedge(self, symbol, target_units, price, spread=0.0) -> float:
        """Aduce acoperirea pe `symbol` la `target_units` (+ long / - short). Întoarce profitul realizat."""
        cur = self.hedges.get(symbol, {"units": 0.0, "entry": float(price)})
        u0, d = D(cur["units"]), D(target_units) - D(cur["units"])
        if abs(d) * D(price) < 1:
            return 0.0
        if self.mode == "simulare" and getattr(self, "plafon", None):
            tinta = D(target_units)
            if (abs(tinta) > abs(u0) or tinta * u0 < 0) and not self.plafon.admite("acoperire", symbol):
                if tinta * u0 >= 0:
                    return 0.0
                d = -u0  # permite închiderea chiar când inversarea este interzisă
        acum_ms = int(time.time() * 1000)
        if getattr(self, "finantare", None) is not None and symbol in self.hedges:  # [CONT] r21: fundingul până acum
            self._acumuleaza(symbol, self.hedges[symbol], cur["units"], acum_ms, price, "acoperire_finantare")
        side = 1 if d > 0 else -1
        px, mid = self._pret_executie(symbol, price, side, spread)
        fee = abs(d) * px * FEE_RATE
        self.cash -= fee
        realized = D(0)
        new = u0 + d
        if u0 != 0 and (d > 0) != (u0 > 0):  # reducere sau inversare: se realizează profitul pe partea închisă
            closed = min(abs(d), abs(u0)) * (1 if u0 > 0 else -1)
            realized = closed * (px - D(cur["entry"]))
            self.cash += realized
            entry = D(cur["entry"]) if abs(d) <= abs(u0) else px
        else:
            entry = (u0 * D(cur["entry"]) + d * px) / new if new != 0 else px
        if new == 0:
            self.hedges.pop(symbol, None)
        else:
            self.hedges[symbol] = {"units": float(new), "entry": float(entry)}
            if getattr(self, "finantare", None) is not None:
                self.hedges[symbol]["fund_ts"] = acum_ms
        self.store.execute("INSERT INTO acoperire VALUES (?,?,?,?,?,?,?)",
                           (int(time.time() * 1000), symbol, float(d), float(px), money(realized), money(fee), self.mode))
        self._persist()
        self._jurnal("acoperire_comision", -fee, symbol)
        self._jurnal("acoperire_pnl", realized, symbol)
        self._executie("acoperire", symbol, side, abs(d), price, px, spread, mid=mid)
        return money(realized - fee)

    def estimeaza_net_inchidere(self, symbol, price, spread=0.0) -> float | None:
        """[M15 §5.1] Netul COMPLET pe care l-ar avea tranzacția dacă s-ar închide acum la `price`: brutul la prețul de
        execuție (bid pentru long, ask pentru short, plus alunecare) − comisionul de ieșire + comisioanele de intrare și
        finanțarea deja înregistrate în registru. Folosit înainte de închidere, ca eticheta „profit” să nu mai vină din
        simpla comparație stop / intrare (care ignora costurile)."""
        p = self.positions.get(symbol)
        if not p:
            return None
        side = int(p["side"])
        px = self._fill(price, -side, spread)
        brut = D(side) * D(p["size"]) * (px - D(p["entry"]))
        net = brut - px * D(p["size"]) * FEE_RATE
        try:
            r = self.store.query("SELECT COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE trade_id = ? AND tip IN "
                                 "('comision_intrare', 'finantare')", (p.get("trade_id"),))
            net += D(r[0][0] or 0)
        except Exception:                                   # noqa: BLE001 — fără registru (teste vechi): comisionul calculat
            net -= D(p["entry"]) * D(p["size"]) * FEE_RATE
        return float(net)

    @atomic
    def open(self, symbol, side, size, price, stop, leverage, why, risk_usd, extra=None, spread=0.0) -> bool:
        if symbol in self.positions:   # [M15 §3.7] o deschidere nu suprascrie niciodată o poziție existentă
            return False
        px, mid = self._pret_executie(symbol, price, side, spread)
        if self.mode == "simulare" and getattr(self, "plafon", None) and not self.plafon.admite("intrare", symbol):
            return False
        notional = px * D(size)
        self.cash -= notional * FEE_RATE
        self.positions[symbol] = {"side": side, "size": float(size), "entry": float(px), "stop": float(stop),
                                  "leverage": leverage, "entry_ts": int(time.time() * 1000), "why": why,
                                  "notional": float(notional), "risk_usd": float(risk_usd), "best": float(px),
                                  **(extra or {})}
        tid = self.store.execute(
            "INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, mode, why) VALUES (?,?,?,?,?,?,?,?,?)",
            (symbol, "long" if side > 0 else "short", float(size), leverage, int(time.time() * 1000), float(px),
             float(stop), self.mode, why)).lastrowid
        self.positions[symbol]["trade_id"] = tid
        if getattr(self, "finantare", None) is not None:  # [CONT] r21: fundingul curge de la intrare
            self.positions[symbol]["fund_ts"] = int(self.positions[symbol]["entry_ts"])
        self._persist()
        self._jurnal("comision_intrare", -notional * FEE_RATE, symbol, tid)
        self._executie("intrare", symbol, 1 if side > 0 else -1, size, price, px, spread, tid, mid=mid)
        try:   # [M24 A] inițializarea stopului (după ce poziția e protejată; jurnalul nu blochează)
            from .stop_m24 import inregistreaza
            inregistreaza(self.store, self.mode, tid, symbol, "init", stop_dupa=float(stop), motiv="deschidere",
                          pret_referinta=float(price), pret_executie=float(px))
        except Exception:  # noqa: BLE001
            pass
        return True

    @atomic
    def add(self, symbol, size, price, risk_add, spread=0.0) -> bool:
        """Piramidare (Turtles, Livermore): o singură adăugare, doar la o poziție deja protejată pe zero pierdere."""
        p = self.positions.get(symbol)
        if not p or size <= 0:
            return False
        if self.mode == "simulare" and getattr(self, "plafon", None) and not self.plafon.admite("suplimentare", symbol):
            return False
        if getattr(self, "finantare", None) is not None:  # [CONT] r21: fundingul cantității vechi, până acum
            self._acumuleaza(symbol, p, float(p["side"]) * float(p["size"]), int(time.time() * 1000), price,
                             "finantare", p.get("trade_id"))
        px, mid = self._pret_executie(symbol, price, p["side"], spread)
        self.cash -= px * D(size) * FEE_RATE
        new = D(p["size"]) + D(size)
        p["entry"] = float((D(p["entry"]) * D(p["size"]) + px * D(size)) / new)
        p["size"] = float(new)
        p["notional"] = float(D(p["notional"]) + px * D(size))
        # [CONT] V6: riscul nu scade sub pierderea reală la stop a poziției mărite (cu costul execuției)
        p["risk_usd"] = max(float(p["risk_usd"]) + float(risk_add), self.risc_la_stop(symbol, p))
        p["adaugari"] = int(p.get("adaugari", 0)) + 1
        self.store.execute("UPDATE trades SET size=?, entry=? WHERE id=?", (p["size"], p["entry"], p.get("trade_id")))
        self._persist()
        self._jurnal("comision_intrare", -px * D(size) * FEE_RATE, symbol, p.get("trade_id"), "adăugare")
        self._executie("adaugare", symbol, 1 if p["side"] > 0 else -1, size, price, px, spread, p.get("trade_id"),
                       mid=mid)
        return True

    @atomic
    def close(self, symbol, price, reason, spread=0.0):
        p = self.positions.pop(symbol, None)
        if not p:
            return 0.0
        if getattr(self, "finantare", None) is not None:  # [CONT] r21: fracțiunea de oră ținută până la ieșire
            self._acumuleaza(symbol, p, float(p["side"]) * float(p["size"]), int(time.time() * 1000), price,
                             "finantare", p.get("trade_id"))
        px, mid = self._pret_executie(symbol, price, -p["side"], spread)
        gross = D(p["side"]) * D(p["size"]) * (px - D(p["entry"]))
        fee = px * D(p["size"]) * FEE_RATE
        pnl = gross - fee
        self.cash += pnl
        self.store.execute("UPDATE trades SET exit_ts=?, exit=?, pnl=?, reason=? WHERE id=?",
                           (int(time.time() * 1000), float(px), money(pnl), reason, p.get("trade_id")))
        self._persist()
        self._jurnal("pnl_realizat", gross, symbol, p.get("trade_id"), reason)
        self._jurnal("comision_iesire", -fee, symbol, p.get("trade_id"))
        self._executie("iesire", symbol, -1 if p["side"] > 0 else 1, p["size"], price, px, spread, p.get("trade_id"),
                       mid=mid)
        return money(pnl)

    @atomic
    def reduce(self, symbol, qty, price, reason, spread=0.0) -> dict | None:
        """[M16 §7] Reducere PARȚIALĂ în simulare: întâi finanțarea cantității anterioare până acum, apoi brutul realizat pe partea
        închisă și comisionul de ieșire, în registru cu același trade_id. Identitatea poziției rămâne până la cantitate zero; o
        reducere nu e o tranzacție închisă și nu eliberează un loc. Fără trecere prin zero: o cantitate ≥ poziția = None (folosește
        close). Baza de cost a restului rămâne prețul mediu; noționalul și riscul se scalează. Întoarce detaliile execuției."""
        p = self.positions.get(symbol)
        q = D(qty)
        if not p or q <= 0 or q >= D(p["size"]):
            return None
        if getattr(self, "finantare", None) is not None:
            self._acumuleaza(symbol, p, float(p["side"]) * float(p["size"]), int(time.time() * 1000), price, "finantare", p.get("trade_id"))
        px, mid = self._pret_executie(symbol, price, -p["side"], spread)
        brut = D(p["side"]) * q * (px - D(p["entry"]))
        fee = px * q * FEE_RATE
        self.cash += brut - fee
        rest = D(p["size"]) - q
        frac = rest / D(p["size"])
        p["notional"] = float(D(p.get("notional") or D(p["entry"]) * D(p["size"])) * frac)
        p["size"] = float(rest)
        p["reduceri"] = int(p.get("reduceri", 0)) + 1
        p["ver"] = int(p.get("ver", 0)) + 1
        p["risk_usd"] = self.risc_la_stop(symbol, p, spread)
        self.store.execute("UPDATE trades SET size=? WHERE id=?", (p["size"], p.get("trade_id")))
        self._persist()
        self._jurnal("pnl_realizat", brut, symbol, p.get("trade_id"), f"reducere parțială: {reason}")
        self._jurnal("comision_iesire", -fee, symbol, p.get("trade_id"), "reducere parțială")
        self._executie("reducere", symbol, -1 if p["side"] > 0 else 1, float(q), price, px, spread, p.get("trade_id"), mid=mid)
        return {"cantitate": float(q), "pret": float(px), "brut": float(brut), "comision": float(fee), "ramas": float(rest)}

    @atomic
    def apply_funding(self, symbol, rate, price):
        p = self.positions.get(symbol)
        if p and rate:
            f = D(p["side"]) * D(p["size"]) * D(price) * D(rate)
            self.cash -= f
            self._jurnal("finantare", -f, symbol, p.get("trade_id"))
        h = self.hedges.get(symbol)
        if h and rate:
            f = D(h["units"]) * D(price) * D(rate)
            self.cash -= f
            self._jurnal("acoperire_finantare", -f, symbol)
        if (p or h) and rate:
            self._persist()  # altfel, la o repornire, fundingul plătit de la ultima scriere s-ar pierde din numerar

    # ---------- [CONT] r21: fundingul continuu, pe perioada lui (contabilitate_finantare.py) ----------
    # Activ numai când motorul dă `finantare` (RateFinantare); fără el (LiveBroker, testele vechi) totul rămâne ca înainte.
    def _acumuleaza(self, symbol, d, unitati, pana_la_ms, pret, tip, trade_id=None, de_la_ms=None):
        """Fundingul lui `d` (poziție sau acoperire) din `fund_ts` până la `pana_la_ms`, pe perioadele orare, la rata
        fiecărei perioade. Fără `fund_ts` (deschisă cu codul vechi, plătită până la ultima bară): de la începutul
        perioadei de acum (sau de la intrare, dacă e mai târziu). Întoarce suma (+ = încasat)."""
        fin = getattr(self, "finantare", None)
        if fin is None or d is None:
            return 0.0
        from .contabilitate_finantare import ora, segmente, suma_usd
        t1 = int(pana_la_ms)
        t0 = d.get("fund_ts")
        if t0 is None:
            t0 = de_la_ms if de_la_ms is not None else ora(t1 - 1)
            if d.get("entry_ts"):
                t0 = max(int(t0), int(d["entry_ts"]))
        t0 = int(t0)
        if t1 <= t0 or not unitati or not pret:
            d["fund_ts"] = max(t0, t1)
            return 0.0
        f, _ = suma_usd(float(unitati), float(pret), segmente(t0, t1), lambda L: fin.rata(symbol, L))
        d["fund_ts"] = t1
        if f:
            self.cash += D(f)
            self._jurnal(tip, D(f), symbol, trade_id)
        return f

    @atomic
    def acumuleaza_finantare(self, pana_la_ms, preturi: dict) -> float:
        """La bara nouă: fundingul tuturor pozițiilor și acoperirilor până la închiderea barei (`pana_la_ms`), la rata
        perioadei în care au fost ținute (nu rata orei care abia începe), proporțional cu timpul ținut."""
        tot = 0.0
        for s, h in list(self.hedges.items()):
            px = (preturi or {}).get(s) or h.get("entry")
            tot += self._acumuleaza(s, h, h.get("units"), pana_la_ms, px, "acoperire_finantare")
        for s, p in list(self.positions.items()):
            px = (preturi or {}).get(s) or p.get("entry")
            tot += self._acumuleaza(s, p, float(p["side"]) * float(p["size"]), pana_la_ms, px, "finantare",
                                    p.get("trade_id"))
        if self.positions or self.hedges:
            self._persist()
        return tot

    def _spread_ultim(self, symbol) -> float:
        """Spreadul relativ al pieței la ultima bară înregistrată (`inregistrari`, aceeași sursă ca în controlul C3);
        0,0005 (ca `engine._spread`) fără date."""
        try:
            r = self.store.query("SELECT spread FROM inregistrari WHERE symbol=? AND spread IS NOT NULL "
                                 "ORDER BY ts DESC LIMIT 1", (symbol,))
            if r and r[0][0] is not None and 0 <= float(r[0][0]) < 1:
                return float(r[0][0])
        except Exception:
            pass
        return 0.0005

    def risc_la_stop(self, symbol, p=None, spread=None) -> float:
        """[CONT] V6: pierderea reală dacă poziția se închide la stop, cu aceeași definiție ca la deschidere (C3:
        `risk_usd` = unități × preț × (distanța stopului + costul execuției)) și ca proiecția din controlul C3:
        intrare − execuția la stop (bid/ask − alunecare) + comisioanele de intrare plătite + comisionul de ieșire.
        0 dacă stopul păstrează un câștig și după costuri. Doar calcul: nu schimbă poziția."""
        p = p if p is not None else self.positions.get(symbol)
        if not p or p.get("stop") is None:
            return 0.0
        spr = self._spread_ultim(symbol) if spread is None else spread
        side, size, entry = int(p["side"]), D(p["size"]), D(p["entry"])
        iesire = self._fill(p["stop"], -side, spr)
        comision_intrare = D(p.get("notional") or entry * size) * FEE_RATE
        pierdere = D(side) * size * (entry - iesire) + comision_intrare + iesire * size * FEE_RATE
        return max(0.0, float(pierdere))

    def update_stop(self, symbol, new_stop):
        p = self.positions.get(symbol)
        if p:
            p["stop"] = float(new_stop)
            # riscul deschis real = cât se pierde dacă se atinge stopul; o poziție blocată pe zero pierdere consumă din
            # bugetul zilei doar costul ieșirii și comisioanele (eliberează restul pentru alte oportunități).
            # [CONT] V6 (10.12): înainte, `side × (intrare − stop) × unități`, fără costul execuției: la zero pierdere
            # riscul devenea 0, iar C3 nu mai vedea poziția, deși la stop se pierd comisioanele, alunecarea și spreadul.
            p["risk_usd"] = self.risc_la_stop(symbol, p)
            self._persist()


class LiveBroker(PaperBroker):
    """Bani reali pe Kraken: intrare la piață + stop-loss pe bursă (protejează poziția chiar dacă aplicația cade)."""

    mode = "real"
    STOP_REFRESH_S = 60

    def reduce(self, *a, **k):   # [M16 §7] reducerea parțială există NUMAI în adaptorul de simulare
        raise NotImplementedError("reducerea parțială nu e disponibilă pe bani reali (mecanismul mandatului 16 rulează numai în simulare)")  # stopul de pe bursă se mută cel mult o dată pe minut (fiecare mutare costă din bugetul API)

    def __init__(self, store, exchange):
        from .config import DOAR_SIMULARE
        if DOAR_SIMULARE:
            raise RuntimeError("Profil exclusiv de simulare")
        self.store = store
        self.ex = exchange
        self.file = DATA_DIR / "real.json"
        self.cash = D(0)
        self.positions = {}
        self.hedges = {}  # acoperirea cu BTC funcționează deocamdată doar în simulare
        self._eq_cache = (0.0, None)
        if self.file.exists():
            self.positions = json.loads(self.file.read_text(encoding="utf-8")).get("positions", {})

    def equity(self, prices: dict) -> float:
        t, v = self._eq_cache
        if v is not None and time.time() - t < 10:
            return v
        try:
            v = float(self.ex.balance_usd())
            self._eq_cache = (time.time(), v)
            return v
        except Exception:
            return v if v is not None else super().equity(prices)

    def set_hedge(self, symbol, target_units, price, spread=0.0) -> float:
        return 0.0  # pe bani reali, o acoperire are nevoie de stop pe bursă și de reconciliere separată: nu e activă încă

    def open(self, symbol, side, size, price, stop, leverage, why, risk_usd, extra=None, spread=0.0) -> bool:
        import uuid
        amt = self.ex.amount(symbol, size)
        if amt <= 0:
            return False  # sub cantitatea minimă tranzacționabilă
        self.ex.set_leverage(symbol, leverage)
        s = "buy" if side > 0 else "sell"
        entry_id, stop_id = str(uuid.uuid4()), str(uuid.uuid4())
        before = self.ex.position_size(symbol)
        res = self.ex.place_orders([
            {"symbol": symbol, "side": s, "amount": amt, "type": "market", "id": entry_id},
            {"symbol": symbol, "side": "sell" if side > 0 else "buy", "amount": amt, "type": "stop",
             "price": float(stop), "id": stop_id},
        ])
        time.sleep(0.5)
        filled = abs(self.ex.position_size(symbol) - before)
        if filled <= 0:
            raise RuntimeError("ordinul de intrare nu s-a executat (" + str((res[0] or {}).get("status")) + ")")
        stop_ok = self._stop_exists(symbol, stop_id)
        if not stop_ok:  # fără stop confirmat pe bursă nu ținem poziția deschisă
            self.ex.place_orders([{"symbol": symbol, "side": "sell" if side > 0 else "buy", "amount": filled,
                                   "type": "market", "reduce_only": True}])
            raise RuntimeError("stopul de protecție nu a fost confirmat; poziția a fost închisă imediat")
        ok = super().open(symbol, side, filled, price, stop, leverage, why, risk_usd,
                          {**(extra or {}), "stop_id": stop_id, "stop_moved_at": time.time()})
        return ok

    def _stop_exists(self, symbol, cli_id) -> bool:
        """Verificăm pe bursă că stopul chiar există (nu ne bazăm doar pe răspunsul la trimitere)."""
        for _ in range(3):
            try:
                for o in self.ex.ccxt.fetch_open_orders(symbol):
                    if o.get("clientOrderId") == cli_id or (o.get("info") or {}).get("cliOrdId") == cli_id:
                        return True
            except Exception:
                pass
            time.sleep(0.4)
        return False

    def close(self, symbol, price, reason, spread=0.0):
        p = self.positions.get(symbol)
        if p:
            try:
                self.ex.ccxt.cancel_all_orders(symbol)
            except Exception:
                pass
            qty = abs(self.ex.position_size(symbol))
            if qty > 0:
                self.ex.place_orders([{"symbol": symbol, "side": "sell" if p["side"] > 0 else "buy",
                                       "amount": qty, "type": "market", "reduce_only": True}])
        return super().close(symbol, price, reason)

    def add(self, symbol, size, price, risk_add, spread=0.0) -> bool:
        p = self.positions.get(symbol)
        if not p:
            return False
        amt = self.ex.amount(symbol, size)
        if amt <= 0:
            return False
        before = abs(self.ex.position_size(symbol))
        self.ex.place_orders([{"symbol": symbol, "side": "buy" if p["side"] > 0 else "sell", "amount": amt, "type": "market"}])
        time.sleep(0.5)
        filled = abs(self.ex.position_size(symbol)) - before
        if filled <= 0:
            return False
        before_add, old_stop_id = dict(p), p.get("stop_id")
        super().add(symbol, filled, price, risk_add)
        self.update_stop(symbol, p["stop"], force=True)  # stopul de pe bursă trebuie să acopere noua cantitate totală
        if p.get("stop_id") == old_stop_id:
            # stopul pentru cantitatea nouă nu s-a confirmat: anulăm adăugarea, ca nimic să nu rămână neprotejat
            try:
                self.ex.place_orders([{"symbol": symbol, "side": "sell" if p["side"] > 0 else "buy",
                                       "amount": self.ex.amount(symbol, filled), "type": "market", "reduce_only": True}])
            except Exception:
                pass
            p.clear(); p.update(before_add)
            self.store.execute("UPDATE trades SET size=?, entry=? WHERE id=?", (p["size"], p["entry"], p.get("trade_id")))
            self._persist()
            return False
        return True

    def update_stop(self, symbol, new_stop, force=False):
        p = self.positions.get(symbol)
        if not p or (not force and time.time() - p.get("stop_moved_at", 0) < self.STOP_REFRESH_S):
            return
        try:
            import uuid
            sid = str(uuid.uuid4())
            # întâi stopul nou, apoi anulăm vechiul: poziția nu rămâne nicio clipă fără protecție
            self.ex.place_orders([{"symbol": symbol, "side": "sell" if p["side"] > 0 else "buy", "amount": p["size"],
                                   "type": "stop", "price": float(new_stop), "id": sid}])
            if not self._stop_exists(symbol, sid):
                return  # stopul nou nu a fost confirmat: îl păstrăm pe cel vechi
            if p.get("stop_id"):
                try:
                    self.ex.ccxt.cancel_orders([], symbol, {"clientOrderIds": [p["stop_id"]]})
                except Exception:
                    pass
            p["stop_id"] = sid
            p["stop_moved_at"] = time.time()
        except Exception:
            return
        super().update_stop(symbol, new_stop)
