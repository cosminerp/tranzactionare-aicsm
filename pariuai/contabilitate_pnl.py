"""[CONT] P0.2 — Situația P&L pe zi și pe săptămână, din registrul contabil (`jurnal_contabil`) și din execuții.

Liniile fiecărei perioade (UTC; săptămâna începe luni 00:00):
  brut la mijloc       câștigul pozițiilor închise, la mijlocul cotației (fără spread, alunecare, comisioane)
    din care factor    β × randamentul BTC pe durata poziției × noționalul la intrare (β din 336 h dinaintea intrării)
    din care selecție  restul: ce aduce alegerea pieței față de BTC
  spread + alunecare   costul execuției față de mijloc (intrare + ieșire), plătit în preț
  comisioane           intrare, adăugare, ieșire (rândurile registrului, la momentul plății)
  funding              plătit (-) sau încasat (+), o dată pe oră
  acoperire            acoperirea BTC: câștig realizat + comision + funding
  ajustări             numai `diferenta_neexplicata` (de investigat)
  = net realizat       exact Σ rândurilor registrului din perioadă (= variația numerarului)
  nerealizat           variația capitalului (tabelul `equity`) − net realizat: pozițiile încă deschise
  = variația capitalului

Identitatea (controlul): brut la mijloc + spread + comisioane + funding + acoperire + ajustări = net realizat, ≤ 0,01 USD.
Pentru poziții fără execuții salvate (înainte de 8.12, P0.2), mijlocul se estimează din formula simulatorului
(preț execuție = referință × (1 ± (alunecare + spread/2))) cu spreadul orar Kraken (`spread_istoric`): marcat `estimat`.
Fără informații din viitor în β (numai ore anterioare intrării); randamentul BTC pe durata poziției e atribuire ex post.
Variația față de perioada anterioară se explică pe cauze: factor, selecție, cost (spread + comisioane), funding,
acoperire, nerealizat; și pe tranzacțiile închise: efectul numărului (Δn × media anterioară) și al rezultatului mediu.
`descompune_tranzactie` e funcția pură folosită și pentru strategiile laboratorului (aceeași descompunere).

[CONT] U5 (P-URGENT, 8.12): fiecare perioadă are și `pe_tip` — aceleași linii pentru tranzacțiile „învățare” (intrările
sub prag ale motorului, `why` începe cu „[învățare]”, engine._intrare_invatare) și „peste prag” (restul): net realizat
(rândurile registrului cu trade_id, inclusiv comisionul și fundingul pozițiilor încă deschise), brut la mijloc = factor +
selecție, spread + alunecare, comisioane, funding, intrări, închise, câștigătoare, direcția nimerită la mijloc
(brut la mijloc > 0) și netul pe tranzacție închisă. Controlul: Σ tipuri + acoperire + rânduri fără tranzacție = net
realizat (≤ 0,01 USD). `pe_tip_total` (de la start) și `deschise_pe_tip` (nerealizat la ultima închidere orară).
"""
import math
from bisect import bisect_left, bisect_right
import time
import unicodedata
from datetime import datetime, timedelta, timezone

H_MS = 3_600_000
FEREASTRA_BETA = 336      # ore (ca în D1)
MIN_OBS_BETA = 120
TOLERANTA_USD = 0.01
SPREAD_IMPLICIT = 0.0005  # ca în motor, când nu există cotație
LINII = ("brut_mijloc", "factor", "selectie", "spread_alunecare", "comisioane", "finantare", "acoperire", "ajustari",
         "net_realizat", "nerealizat", "variatie_capital")
NUME = {"brut_mijloc": "Brut la mijloc", "factor": "  din care factor (β × BTC)", "selectie": "  din care selecție",
        "spread_alunecare": "Spread + alunecare", "comisioane": "Comisioane", "finantare": "Funding",
        "acoperire": "Acoperire BTC", "ajustari": "Ajustări (neexplicat)", "net_realizat": "Net realizat",
        "nerealizat": "Nerealizat (poziții deschise)", "variatie_capital": "Variația capitalului"}
_CACHE = {}
TIPURI = ("invatare", "peste_prag")
NUME_TIP = {"invatare": "Învățare", "peste_prag": "Peste prag"}
CHEI_TIP = ("brut_mijloc", "factor", "selectie", "spread_alunecare", "comisioane", "finantare", "net")


def tip_tranzactie(why) -> str:
    """[CONT] U5: „invatare” dacă motivul începe cu eticheta motorului „[învățare]” (cu sau fără diacritice, ș/ş, ț/ţ),
    altfel „peste_prag”."""
    s = unicodedata.normalize("NFKD", str(why or "")).encode("ascii", "ignore").decode("ascii").strip().lower()
    return "invatare" if s.startswith("[invatare]") else "peste_prag"


def _gol_tip() -> dict:
    d = {k: 0.0 for k in CHEI_TIP}
    d.update({"intrari": 0, "inchise": 0, "castigatoare": 0, "directie_nimerita": 0, "net_inchise": 0.0})
    return d


def _fin_tip(d) -> dict:
    n = d["inchise"]
    o = {k: _r(d[k]) for k in CHEI_TIP + ("net_inchise",)}
    o.update({"intrari": d["intrari"], "inchise": n, "castigatoare": d["castigatoare"],
              "directie_nimerita": d["directie_nimerita"],
              "net_pe_tranzactie": _r(d["net_inchise"] / n) if n else None,
              "pct_castigatoare": _r(100.0 * d["castigatoare"] / n, 1) if n else None})
    return o


def _r(x, n=2):
    try:
        x = float(x)
        return None if math.isnan(x) or math.isinf(x) else round(x, n)
    except Exception:
        return None


def descompune_tranzactie(side, cantitate, pret_intrare, pret_iesire, cost_intrare=0.0, cost_iesire=0.0,
                          comisioane=0.0, finantare=0.0, beta=0.0, r_btc=0.0, mijloc_intrare=None) -> dict:
    """Funcția pură a descompunerii (USD). side ±1; prețurile sunt cele de execuție; costurile de execuție ≥ 0 față de
    mijloc; comisioanele ≤ 0; fundingul cu semnul fluxului. brut la fill = brut la mijloc − cost intrare − cost ieșire."""
    d, q = (1 if side > 0 else -1), abs(float(cantitate))
    brut_fill = d * q * (float(pret_iesire) - float(pret_intrare))
    brut_mijloc = brut_fill + float(cost_intrare) + float(cost_iesire)
    m_in = float(mijloc_intrare) if mijloc_intrare else float(pret_intrare) - float(cost_intrare) / (d * q) if q else 0.0
    factor = d * q * m_in * float(beta or 0.0) * float(r_btc or 0.0)
    return {"brut_fill": brut_fill, "brut_mijloc": brut_mijloc, "factor": factor, "selectie": brut_mijloc - factor,
            "spread_alunecare": -(float(cost_intrare) + float(cost_iesire)), "comisioane": float(comisioane),
            "finantare": float(finantare), "net": brut_fill + float(comisioane) + float(finantare)}


def _inchideri_pe_rand(reg, tr):
    """Reducerea este un flux în ziua ei. Atribuim o singură dată factorul și
    costurile întregii poziții, la ultimul flux, inclusiv pentru ore identice.
    Nu rescriem jurnalul și nu compensăm abaterile față de sold."""
    ultim, sume = {}, {}
    for j, (ts, tip, suma, tid) in enumerate(reg):
        if tip == "pnl_realizat" and tid in tr:
            ultim[tid] = max((int(ts), j), ultim.get(tid, (-1, -1)))
            sume[tid] = sume.get(tid, 0.) + float(suma or 0.)
    alocari = {}
    for tid, (_, j) in ultim.items():
        partial = sume[tid] - float(reg[j][2] or 0.)
        t = tr[tid]
        alocari[j] = dict(t, brut_mijloc=t["brut_mijloc"]-partial, selectie=t["selectie"]-partial)
    return alocari


class SituatiePnL:
    def __init__(self, store, mod="simulare", capital=10000.0):
        self.store, self.mod, self.capital = store, mod, float(capital)
        from .broker import FEE_RATE, SLIPPAGE
        self.fee, self.slip = float(FEE_RATE), float(SLIPPAGE)
        self._px = {}
        self._serii = {}

    def _pregateste_serii(self, rows, btc):
        """Citește o dată ferestrele suprapuse. Un calcul nou nu moștenește prețuri vechi."""
        self._serii.clear()
        self._px.clear()
        if not btc or not rows:
            return
        inceput = (min(int(row[4]) for row in rows) // H_MS - FEREASTRA_BETA - 1) * H_MS
        final = max(int(row[6]) for row in rows)
        if final - inceput > 180 * 24 * H_MS:
            return
        self._limite = (inceput, final)
        simboluri = sorted({row[1] for row in rows} | {btc})
        for i in range(0, len(simboluri), 40):
            grup = simboluri[i:i+40]
            locuri = ",".join("?" for _ in grup)
            for sym in grup:
                self._serii[sym] = ([], [])
            for sym, ts, c in self.store.query(
                    f"SELECT symbol,ts,c FROM candles WHERE symbol IN ({locuri}) AND ts BETWEEN ? AND ? ORDER BY symbol,ts",
                    (*grup, inceput, final)):
                momente, valori = self._serii[sym]
                momente.append(ts)
                valori.append(c)

    # ---------- date ----------
    def _tabel(self, nume) -> bool:
        return bool(self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))

    def _btc(self):
        r = self.store.query("SELECT symbol FROM candles WHERE symbol LIKE 'BTC/%' OR symbol LIKE 'XBT/%' LIMIT 1")
        return r[0][0] if r else None

    def _inchideri(self, sym, t0, t1):
        """Închiderile orare (ts = începutul barei; prețul e cunoscut la ts + 1 h)."""
        key = (sym, t0, t1)
        if sym in self._serii and self._limite[0] <= t0 <= t1 <= self._limite[1]:
            ts, v = self._serii[sym]
            i, j = bisect_left(ts, t0), bisect_right(ts, t1)
            return list(zip(ts[i:j], v[i:j]))
        if key not in self._px:
            self._px[key] = self.store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts BETWEEN ? AND ? ORDER BY ts",
                                             (sym, int(t0), int(t1)))
        return self._px[key]

    def _pret_la(self, sym, t):
        """Ultimul preț cunoscut la momentul t: închiderea barei care s-a terminat la sau înainte de t."""
        if sym in self._serii and int(t) - H_MS <= self._limite[1]:
            ts, v = self._serii[sym]
            j = bisect_right(ts, int(t) - H_MS)
            if j:
                return float(v[j-1])
        r = self.store.query("SELECT c FROM candles WHERE symbol=? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                             (sym, int(t) - H_MS))
        return float(r[0][0]) if r else None

    def beta(self, sym, t, btc):
        """β față de BTC din randamentele orare logaritmice ale celor 336 de ore încheiate înainte de t (fără viitor)."""
        if not btc or sym == btc:
            return 1.0 if sym == btc else 0.0
        t1 = (int(t) // H_MS) * H_MS - H_MS
        t0 = t1 - FEREASTRA_BETA * H_MS
        a = dict(self._inchideri(sym, t0, t1))
        b = dict(self._inchideri(btc, t0, t1))
        ts = sorted(set(a) & set(b))
        ra, rb = [], []
        for i in range(1, len(ts)):
            if ts[i] - ts[i - 1] != H_MS:
                continue
            try:
                x, y = math.log(a[ts[i]] / a[ts[i - 1]]), math.log(b[ts[i]] / b[ts[i - 1]])
            except (ValueError, ZeroDivisionError):
                continue
            ra.append(x); rb.append(y)
        if len(ra) < MIN_OBS_BETA:
            return 0.0
        ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
        cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
        var = sum((y - mb) ** 2 for y in rb)
        return cov / var if var > 0 else 0.0

    def _spread_estimat(self, sym, t):
        if not self._tabel("spread_istoric"):
            return SPREAD_IMPLICIT, "implicit"
        r = self.store.query("SELECT spread FROM spread_istoric WHERE symbol=? AND ts BETWEEN ? AND ? "
                             "ORDER BY ABS(ts - ?) LIMIT 1", (sym, int(t) - 2 * H_MS, int(t) + H_MS, int(t)))
        if r and r[0][0] is not None and 0 <= float(r[0][0]) < 0.2:
            return float(r[0][0]), "spread_istoric"
        return SPREAD_IMPLICIT, "implicit"

    def _executii(self) -> dict:
        out = {}
        if not self._tabel("executii"):
            return out
        for tid, faza, cost in self.store.query("SELECT trade_id, faza, cost_usd FROM executii WHERE mod=? AND "
                                                "trade_id IS NOT NULL", (self.mod,)):
            k = "iesire" if faza in ("iesire", "reducere") else "intrare"
            out.setdefault(tid, {}).setdefault(k, 0.0)
            out[tid][k] += float(cost or 0.0)
        return out

    def tranzactii(self) -> dict:
        """Descompunerea fiecărei tranzacții închise (cheie: trade_id)."""
        rows = self.store.query("SELECT id, symbol, side, size, entry_ts, entry, exit_ts, exit, why FROM trades "
                                "WHERE mode=? AND exit_ts IS NOT NULL AND exit IS NOT NULL", (self.mod,))
        reg = {}
        for tid, tip, s in self.store.query("SELECT trade_id, tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND "
                                            "trade_id IS NOT NULL GROUP BY trade_id, tip", (self.mod,)):
            reg.setdefault(tid, {})[tip] = float(s or 0.0)
        ex = self._executii()
        btc = self._btc()
        self._pregateste_serii(rows, btc)
        out = {}
        for tid, sym, side, size, ets, entry, xts, xpx, why in rows:
            d = 1 if side == "long" else -1
            q, entry, xpx = abs(float(size or 0)), float(entry or 0), float(xpx or 0)
            if q <= 0 or entry <= 0 or xpx <= 0:
                continue
            e = ex.get(tid, {})
            estimat = []
            if "intrare" in e:
                c_in = e["intrare"]
            else:  # înainte de P0.2: referința = execuția fără (alunecare + spread/2) în sensul cumpărării/vânzării
                s, src = self._spread_estimat(sym, ets)
                ref = entry / (1 + d * (self.slip + s / 2))
                c_in = d * (entry - ref) * q
                estimat.append(f"intrare ({src})")
            if "iesire" in e:
                c_out = e["iesire"]
            else:
                s, src = self._spread_estimat(sym, xts)
                ref = xpx / (1 - d * (self.slip + s / 2))
                c_out = -d * (xpx - ref) * q
                estimat.append(f"ieșire ({src})")
            b = self.beta(sym, ets, btc)
            p0, p1 = (self._pret_la(btc, ets), self._pret_la(btc, xts)) if btc else (None, None)
            r_btc = (p1 / p0 - 1) if (p0 and p1) else 0.0
            g = reg.get(tid, {})
            dec = descompune_tranzactie(d, q, entry, xpx, c_in, c_out,
                                        g.get("comision_intrare", 0.0) + g.get("comision_iesire", 0.0),
                                        g.get("finantare", 0.0), b, r_btc)
            # brutul la fill din registru (exact ce a intrat în numerar); diferența de rotunjire merge în selecție
            if "pnl_realizat" in g:
                dif = g["pnl_realizat"] - dec["brut_fill"]
                dec["brut_fill"] += dif; dec["brut_mijloc"] += dif; dec["selectie"] += dif
                dec["net"] = dec["brut_fill"] + dec["comisioane"] + dec["finantare"]
            out[tid] = {"id": tid, "simbol": sym, "sens": "LONG" if d > 0 else "SHORT", "tip": tip_tranzactie(why),
                        "intrare_ts": ets, "iesire_ts": xts,
                        "beta": round(b, 3), "r_btc_pct": round(100 * r_btc, 3),
                        "cost_intrare": c_in, "cost_iesire": c_out, "estimat": ", ".join(estimat) or None, **dec}
        self._serii.clear()
        return out

    def _capital_la(self, t_ms):
        """Capitalul la momentul t: ultimul rând din `equity` (ts în secunde) dinainte de t; înainte de primul rând,
        capitalul de pornire."""
        r = self.store.query("SELECT equity FROM equity WHERE mode=? AND ts < ? ORDER BY ts DESC LIMIT 1",
                             (self.mod, int(t_ms) // 1000))
        return float(r[0][0]) if r else self.capital

    def _info_tip(self) -> dict:
        """trade_id → tipul („invatare” / „peste_prag”) și momentul intrării, pentru toate tranzacțiile modului."""
        return {tid: {"tip": tip_tranzactie(why), "intrare_ts": ets}
                for tid, why, ets in self.store.query("SELECT id, why, entry_ts FROM trades WHERE mode=?", (self.mod,))}

    @staticmethod
    def pe_tip(reg, tr, info, t0=None, t1=None) -> tuple:
        """[CONT] U5: liniile P&L pe tip de tranzacție în [t0, t1). Întoarce (pe_tip brut, suma rândurilor fără tranzacție
        cunoscută, în afara acoperirii). Rândurile de acoperire nu țin de un tip (acoperirea e a portofoliului)."""
        P = {k: _gol_tip() for k in TIPURI}
        fara = 0.0
        inn = (lambda ts: True) if t0 is None else (lambda ts: t0 <= int(ts) < t1)
        alocari = _inchideri_pe_rand(reg, tr)
        for j, (ts, tip, suma, tid) in enumerate(reg):
            if tip in ("capital_initial", "resetare") or tip.startswith("acoperire") or not inn(ts):
                continue
            v = float(suma or 0.0)
            i = info.get(tid) if tid is not None else None
            if i is None:
                fara += v
                continue
            d = P[i["tip"]]
            d["net"] += v
            if tip == "pnl_realizat":
                t = alocari.get(j)
                if t is not None:
                    d["inchise"] += 1
                    for k in ("brut_mijloc", "factor", "selectie", "spread_alunecare"):
                        d[k] += t[k]
                    d["net_inchise"] += t["net"]
                    d["castigatoare"] += int(t["net"] > 0)
                    d["directie_nimerita"] += int(tr[tid]["brut_mijloc"] > 0)
                else:
                    d["brut_mijloc"] += v; d["selectie"] += v
            elif tip in ("comision_intrare", "comision_iesire"):
                d["comisioane"] += v
            elif tip == "finantare":
                d["finantare"] += v
        for tid, i in info.items():
            if i["intrare_ts"] is not None and inn(i["intrare_ts"]):
                P[i["tip"]]["intrari"] += 1
        return P, fara

    def deschise_pe_tip(self, acum_ms=None) -> dict:
        """Pozițiile încă deschise, pe tip: număr, piețe și nerealizatul la ultima închidere orară (fără viitor)."""
        acum_ms = int(acum_ms or time.time() * 1000)
        out = {k: {"n": 0, "nerealizat": 0.0, "piete": []} for k in TIPURI}
        for tid, sym, side, size, entry, why in self.store.query(
                "SELECT id, symbol, side, size, entry, why FROM trades WHERE mode=? AND exit_ts IS NULL", (self.mod,)):
            k = tip_tranzactie(why)
            o = out[k]
            o["n"] += 1
            o["piete"].append(str(sym).split("/")[0])
            px = self._pret_la(sym, acum_ms)
            if px and entry:
                o["nerealizat"] += (1 if side == "long" else -1) * abs(float(size or 0)) * (px - float(entry))
        for o in out.values():
            o["nerealizat"] = _r(o["nerealizat"])
        return out

    # ---------- situația ----------
    @staticmethod
    def _inceput(t_ms, perioada):
        d = datetime.fromtimestamp(t_ms / 1000, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        if perioada == "saptamana":
            d -= timedelta(days=d.weekday())
        return d

    def perioade(self, perioada="zi", n=7, acum_ms=None, *, tranzactii=None) -> list:
        acum_ms = int(acum_ms or time.time() * 1000)
        pas = timedelta(days=7 if perioada == "saptamana" else 1)
        start = self._inceput(acum_ms, perioada)
        limite = [(start - k * pas, start - (k - 1) * pas) for k in range(n - 1, -1, -1)]
        tr = self.tranzactii() if tranzactii is None else tranzactii
        side = {tid: s for tid, s in self.store.query("SELECT id, side FROM trades WHERE mode=?", (self.mod,))}
        reg = self.store.query("SELECT ts, tip, suma_usd, trade_id FROM jurnal_contabil WHERE mod=?", (self.mod,))
        deschise = self.store.query("SELECT entry_ts FROM trades WHERE mode=?", (self.mod,))
        info = self._info_tip()
        alocari = _inchideri_pe_rand(reg, tr)
        out = []
        for a, b in limite:
            t0, t1 = int(a.timestamp() * 1000), int(b.timestamp() * 1000)
            L = {k: 0.0 for k in LINII}
            pe_sens = {s: {"brut_mijloc": 0.0, "spread_alunecare": 0.0, "comisioane": 0.0, "finantare": 0.0, "net": 0.0,
                           "inchise": 0} for s in ("LONG", "SHORT")}
            inchise, net_tr = set(), 0.0
            for j, (ts, tip, suma, tid) in enumerate(reg):
                if not (t0 <= int(ts) < t1) or tip in ("capital_initial", "resetare"):
                    continue
                v = float(suma or 0.0)
                L["net_realizat"] += v
                sens = None
                if tid is not None and side.get(tid):
                    sens = "LONG" if side[tid] == "long" else "SHORT"
                if tip == "pnl_realizat":
                    t = alocari.get(j)
                    if t is not None:
                        inchise.add(tid)
                        L["brut_mijloc"] += t["brut_mijloc"]; L["factor"] += t["factor"]
                        L["selectie"] += t["selectie"]; L["spread_alunecare"] += t["spread_alunecare"]
                        if sens:
                            pe_sens[sens]["brut_mijloc"] += t["brut_mijloc"]
                            pe_sens[sens]["spread_alunecare"] += t["spread_alunecare"]
                    else:  # reducere sau flux fără tranzacție asociată
                        L["brut_mijloc"] += v; L["selectie"] += v
                        if sens:
                            pe_sens[sens]["brut_mijloc"] += v
                elif tip in ("comision_intrare", "comision_iesire"):
                    L["comisioane"] += v
                    if sens:
                        pe_sens[sens]["comisioane"] += v
                elif tip == "finantare":
                    L["finantare"] += v
                    if sens:
                        pe_sens[sens]["finantare"] += v
                elif tip.startswith("acoperire"):
                    L["acoperire"] += v
                else:
                    L["ajustari"] += v
                if sens and not tip.startswith("acoperire"):
                    pe_sens[sens]["net"] += v
                    if tid is not None:
                        net_tr += v
            for tid in inchise:
                s = tr[tid]["sens"]
                pe_sens[s]["inchise"] += 1
            cap0 = self._capital_la(t0)
            cap1 = self._capital_la(min(t1, acum_ms + 1000))
            L["variatie_capital"] = cap1 - cap0
            L["nerealizat"] = L["variatie_capital"] - L["net_realizat"]
            suma_linii = (L["brut_mijloc"] + L["spread_alunecare"] + L["comisioane"] + L["finantare"] + L["acoperire"]
                          + L["ajustari"])
            PT, fara = self.pe_tip(reg, tr, info, t0, t1)
            abatere_tip = L["net_realizat"] - (sum(d["net"] for d in PT.values()) + L["acoperire"] + fara)
            out.append({"perioada": a.strftime("%Y-%m-%d") if perioada == "zi" else f"{a:%G}-S{a:%V}",
                        "de_la": t0, "pana_la": t1, "in_curs": t0 <= acum_ms < t1,
                        "linii": {k: _r(v) for k, v in L.items()}, "_L": dict(L),
                        "capital_inceput": _r(cap0), "capital_sfarsit": _r(cap1),
                        "pe_sens": {s: {k: (_r(v) if k != "inchise" else v) for k, v in d.items()} for s, d in pe_sens.items()},
                        "inchise": len(inchise), "deschise": sum(1 for (e,) in deschise if e and t0 <= int(e) < t1),
                        "net_pe_tranzactie": _r(net_tr / len(inchise)) if inchise else None,
                        "_net_tr": net_tr,
                        "pe_tip": {k: _fin_tip(d) for k, d in PT.items()}, "fara_tranzactie": _r(fara),
                        "control": {"abatere_usd": _r(L["net_realizat"] - suma_linii, 6),
                                    "abatere_pe_tip_usd": _r(abatere_tip, 6),
                                    "ok": abs(L["net_realizat"] - suma_linii) <= TOLERANTA_USD
                                    and abs(abatere_tip) <= TOLERANTA_USD}})
        for i in range(1, len(out)):
            out[i]["variatie"] = self.variatie(out[i - 1], out[i])
        for o in out:
            o.pop("_net_tr", None); o.pop("_L", None)
        return out

    @staticmethod
    def variatie(prev, cur) -> dict:
        """Δ față de perioada anterioară, pe cauze. Cost = spread + alunecare + comisioane."""
        a, b = prev.get("_L") or prev["linii"], cur.get("_L") or cur["linii"]
        g = lambda L, k: float(L.get(k) or 0.0)
        cauze = {"factor": g(b, "factor") - g(a, "factor"), "selectie": g(b, "selectie") - g(a, "selectie"),
                 "cost": (g(b, "spread_alunecare") + g(b, "comisioane")) - (g(a, "spread_alunecare") + g(a, "comisioane")),
                 "finantare": g(b, "finantare") - g(a, "finantare"), "acoperire": g(b, "acoperire") - g(a, "acoperire"),
                 "ajustari": g(b, "ajustari") - g(a, "ajustari"), "nerealizat": g(b, "nerealizat") - g(a, "nerealizat")}
        total = g(b, "variatie_capital") - g(a, "variatie_capital")
        n0, n1 = prev["inchise"], cur["inchise"]
        m0 = prev["_net_tr"] / n0 if n0 else 0.0
        m1 = cur["_net_tr"] / n1 if n1 else 0.0
        efect_numar = (n1 - n0) * m0
        efect_rezultat = n1 * (m1 - m0)
        principala = max(cauze, key=lambda k: abs(cauze[k])) if any(abs(v) > 0.005 for v in cauze.values()) else None
        return {"total": _r(total), "cauze": {k: _r(v) for k, v in cauze.items()},
                "explicat": _r(sum(cauze.values())), "rest": _r(total - sum(cauze.values()), 6),
                "tranzactii_inchise": {"inainte": n0, "acum": n1, "efect_numar": _r(efect_numar),
                                       "efect_rezultat_mediu": _r(efect_rezultat)},
                "cauza_principala": principala}

    def situatie(self, n_zile=7, n_sapt=4, acum_ms=None) -> dict:
        trd = self.tranzactii()
        acum_ms = int(acum_ms or time.time() * 1000)
        zile = self.perioade("zi", n_zile, acum_ms, tranzactii=trd)
        sapt = self.perioade("saptamana", n_sapt, acum_ms, tranzactii=trd)
        tr = sorted(trd.values(), key=lambda t: t["iesire_ts"] or 0, reverse=True)
        tot = {k: 0.0 for k in ("brut_mijloc", "factor", "selectie", "spread_alunecare", "comisioane", "finantare", "net")}
        for t in tr:
            for k in tot:
                tot[k] += t[k]
        reg = self.store.query("SELECT ts, tip, suma_usd, trade_id FROM jurnal_contabil WHERE mod=?", (self.mod,))
        PT, fara = self.pe_tip(reg, trd, self._info_tip())
        try:  # [CONT] P2b (b) pasul 2: fundingul și netul pe capacitate (noțional / interes deschis, volum 24 h; doar raport)
            from .contabilitate_capacitate import DEMO, raport_store
            cap = raport_store(self.store, DEMO, mod=self.mod)
        except Exception as e:
            cap = {"eroare": str(e)}
        try:  # [CONT] P3: costul execuției pe ordin (întârziere + execuție, pb și USD), demo și conturile firmei; doar raport
            from .contabilitate_executie import raport_store as _cost_exec
            cex = _cost_exec(self.store, mod=self.mod)
        except Exception as e:
            cex = {"eroare": str(e)}
        try:  # [CONT] S2: fundingul conturilor firmei față de sursa oficială Kraken (IOTX / NATGAS / ZIG); doar raport
            from .contabilitate_finantare_oficiala import raport_store as _fin_ofic
            fof = _fin_ofic(self.store)
        except Exception as e:
            fof = {"eroare": str(e)}
        return {"mod": self.mod, "zile": zile, "saptamani": sapt, "capacitate": cap, "cost_executie": cex, "finantare_oficiala": fof,
                "pe_tip_total": {k: _fin_tip(d) for k, d in PT.items()}, "fara_tranzactie_total": _r(fara),
                "deschise_pe_tip": self.deschise_pe_tip(acum_ms), "nume_tip": NUME_TIP,
                "tranzactii": [{k: (_r(v, 4) if isinstance(v, float) else v) for k, v in t.items()} for t in tr[:30]],
                "total_tranzactii": {k: _r(v) for k, v in tot.items()}, "n_tranzactii": len(tr),
                "estimate": sum(1 for t in tr if t.get("estimat")),
                "control_ok": all(p["control"]["ok"] for p in zile + sapt),
                "nume_linii": NUME}


def situatie(store, mod="simulare", capital=10000.0, n_zile=7, n_sapt=4, cache_s=60) -> dict:
    """Situația P&L (pentru panou): cache 60 s pe mod."""
    t, v = _CACHE.get(mod, (0.0, None))
    if v is not None and time.time() - t < cache_s:
        return v
    v = SituatiePnL(store, mod, capital).situatie(n_zile, n_sapt)
    _CACHE[mod] = (time.time(), v)
    return v


def text_scurt(sit) -> str:
    """Un rând pentru mesaje: azi vs ieri, cu cauza principală."""
    try:
        z = sit["zile"][-1]; L = z["linii"]
        s = (f"P&L {z['perioada']}: net realizat {L['net_realizat']:+.2f} USD (brut la mijloc {L['brut_mijloc']:+.2f}, "
             f"cost {L['spread_alunecare'] + L['comisioane']:+.2f}, funding {L['finantare']:+.2f}, acoperire "
             f"{L['acoperire']:+.2f}), capital {L['variatie_capital']:+.2f}")
        pt = z.get("pe_tip") or {}
        if pt:
            s += "; " + ", ".join(f"{NUME_TIP[k].lower()} {pt[k]['net']:+.2f} ({pt[k]['intrari']} intrări, "
                                  f"{pt[k]['inchise']} închise)" for k in TIPURI if k in pt)
        v = z.get("variatie") or {}
        if v.get("cauza_principala"):
            s += f"; față de ieri {v['total']:+.2f}, mai ales {v['cauza_principala']} {v['cauze'][v['cauza_principala']]:+.2f}"
        return s
    except Exception:
        return ""
