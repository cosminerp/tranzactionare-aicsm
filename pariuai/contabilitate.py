"""Registrul contabil al simulării (append-only) și reconcilierea lui cu numerarul, la fiecare bară.

Fiecare mișcare de numerar a brokerului are un rând în `jurnal_contabil` (USD; + intră în numerar, - iese):
  capital_initial      soldul de pornire al simulării (o dată, la primul rând)
  comision_intrare     comisionul la deschidere și la fiecare adăugare (negativ)
  comision_iesire      comisionul la închidere (negativ)
  pnl_realizat         câștigul brut la închidere, la prețul de execuție (spreadul și alunecarea sunt deja în preț)
  finantare            fundingul plătit (-) sau încasat (+) pe poziții, o dată pe oră
  acoperire_pnl        câștigul realizat pe acoperirea BTC
  acoperire_comision   comisionul acoperirii (negativ)
  acoperire_finantare  fundingul acoperirii
  resetare             diferența adusă de „Repornește simularea” (soldul revine la capital)
  diferenta_neexplicata  numai la reconstituirea istoricului, când datele nu explică tot numerarul (de investigat)

Reconcilierea: Σ registru (pe mod) = numerarul brokerului, abatere ≤ 0,01 USD; altfel avertisment în log.
Rândurile nu se modifică și nu se șterg (declanșatoare SQLite): o corectură este întotdeauna un rând nou.
De ce (7.12): numerarul simulării era cu 5,78 USD sub 10.000 + Σ P&L din `trades`: comisioanele de intrare (4,16 USD)
și fundingul (1,62 USD) scădeau numerarul, dar nu erau scrise nicăieri.
"""
import time

TOLERANTA_USD = 0.01
H_MS = 3_600_000

TIPURI = ("capital_initial", "comision_intrare", "comision_iesire", "pnl_realizat", "finantare", "acoperire_pnl",
          "acoperire_comision", "acoperire_finantare", "resetare", "diferenta_neexplicata")

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS jurnal_contabil (
         id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT,
         suma_usd REAL, trade_id INTEGER, nota TEXT)""",
    "CREATE INDEX IF NOT EXISTS ix_jurnal_contabil_mod_ts ON jurnal_contabil(mod, ts)",
    """CREATE TRIGGER IF NOT EXISTS jurnal_contabil_fara_modificare BEFORE UPDATE ON jurnal_contabil
       BEGIN SELECT RAISE(ABORT, 'jurnal_contabil este append-only: o corectura se scrie ca rand nou'); END""",
    """CREATE TRIGGER IF NOT EXISTS jurnal_contabil_fara_stergere BEFORE DELETE ON jurnal_contabil
       BEGIN SELECT RAISE(ABORT, 'jurnal_contabil este append-only: nu se sterge nimic'); END""",
    """CREATE TABLE IF NOT EXISTS reconciliere (
         ts INTEGER, mod TEXT, sold_registru REAL, numerar REAL, abatere REAL, inregistrari INTEGER, ok INTEGER)""",
    # [CONT] P0.2: fiecare execuție (intrare, adăugare, ieșire, acoperire) cu mijlocul cotației din acel moment, ca
    # situația P&L să separe câștigul brut la mijloc de costul de execuție (spread + alunecare), cum cere protocolul
    """CREATE TABLE IF NOT EXISTS executii (
         ts INTEGER, mod TEXT, simbol TEXT, trade_id INTEGER, faza TEXT, sens INTEGER, cantitate REAL,
         pret_ref REAL, mijloc REAL, sursa_mijloc TEXT, pret_executie REAL, spread REAL,
         cost_usd REAL, cost_model_usd REAL)""",
    "CREATE INDEX IF NOT EXISTS ix_executii_trade ON executii(mod, trade_id)",
    """CREATE TRIGGER IF NOT EXISTS executii_fara_modificare BEFORE UPDATE ON executii
       BEGIN SELECT RAISE(ABORT, 'executii este append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS executii_fara_stergere BEFORE DELETE ON executii
       BEGIN SELECT RAISE(ABORT, 'executii este append-only'); END""",
]


def _now_ms() -> int:
    return int(time.time() * 1000)


class Registru:
    """Registrul contabil: scriere append-only, sold, reconstituirea istoricului, reconciliere, situație."""

    def __init__(self, store):
        self.store = store
        for sql in SCHEMA:
            store.execute(sql)
        self.ultima = None             # ultima reconciliere (dict)
        self.reconstituire = None      # ce s-a refăcut din istoric la prima pornire cu registrul
        self.bare_neok = 0             # bare consecutive cu abatere peste toleranță
        self._cache = (0.0, None)

    # ---------- scriere ----------
    def inregistreaza(self, mod, tip, suma, simbol=None, trade_id=None, nota=None, ts=None):
        """Un rând nou. Nu ridică excepții: dacă scrierea pică, reconcilierea de la bara următoare o arată."""
        try:
            self.store.execute(
                "INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)",
                (int(ts or _now_ms()), mod, simbol, tip, float(suma), trade_id, nota))
            self._cache = (0.0, None)
        except Exception as e:
            if mod=="simulare" and getattr(self.store,"_salvare_m32",None) is not None:
                raise
            try:
                self.store.log(f"Registrul contabil: rândul {tip} {simbol or ''} {float(suma):+.4f} USD nu a fost scris ({e})",
                               "warn")
            except Exception:
                pass

    def inregistreaza_executie(self, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, mijloc, pret_executie,
                               spread=None, ts=None):
        """O execuție: `sens` +1 cumpărare / -1 vânzare. cost_usd = sens × (preț execuție − mijloc) × cantitate (≥ 0 la o
        execuție normală: cumperi peste mijloc, vinzi sub el); cost_model_usd = același cost față de prețul de referință
        primit de broker (ultima tranzacție). Mijlocul lipsă sau absurd (> 5% de referință) → se folosește referința."""
        try:
            ref, px, q = float(pret_ref), float(pret_executie), abs(float(cantitate))
            m, sursa = None, "ref"
            try:
                if mijloc is not None and float(mijloc) > 0 and abs(float(mijloc) / ref - 1) <= 0.05:
                    m, sursa = float(mijloc), "cotatie"
            except Exception:
                m = None
            if m is None:
                m = ref
            self.store.execute(
                "INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, mijloc, sursa_mijloc, "
                "pret_executie, spread, cost_usd, cost_model_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (int(ts or _now_ms()), mod, simbol, trade_id, faza, int(sens), q, ref, m, sursa, px,
                 None if spread is None else float(spread), int(sens) * (px - m) * q, int(sens) * (px - ref) * q))
        except Exception as e:
            if mod=="simulare" and getattr(self.store,"_salvare_m32",None) is not None:
                raise
            try:
                self.store.log(f"Registrul contabil: execuția {faza} {simbol or ''} nu a fost scrisă ({e})", "warn")
            except Exception:
                pass

    # ---------- citire ----------
    def sold(self, mod) -> tuple:
        r = self.store.query("SELECT COALESCE(SUM(suma_usd), 0), COUNT(*) FROM jurnal_contabil WHERE mod=?", (mod,))[0]
        return float(r[0] or 0.0), int(r[1] or 0)

    def pe_tip(self, mod) -> dict:
        return {t: round(float(v or 0.0), 4) for t, v in
                self.store.query("SELECT tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? GROUP BY tip", (mod,))}

    # ---------- reconstituirea istoricului (o singură dată, când registrul modului e gol) ----------
    def _finantare_reconstituita(self, symbol, units_at, t0, t1):
        """Fundingul aplicat de motor la fiecare bară `b` din (t0, t1]: -unități(b) × închiderea barei care se termină la b
        × rata cu eticheta b (aceeași rată și același preț pe care îi vedea motorul la `apply_funding`)."""
        first, last = (int(t0) // H_MS + 1) * H_MS, (int(t1) // H_MS) * H_MS
        if last < first:
            return 0.0, 0, 0
        rates = dict(self.store.query("SELECT ts, rate FROM funding WHERE symbol=? AND ts BETWEEN ? AND ?",
                                      (symbol, first, last)))
        closes = self.store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts BETWEEN ? AND ? ORDER BY ts",
                                  (symbol, first - 48 * H_MS, last))
        total, n, lipsa = 0.0, 0, 0
        j, px = 0, None
        for b in range(first, last + 1, H_MS):
            while j < len(closes) and closes[j][0] < b:
                px = closes[j][1]; j += 1
            u = units_at(b)
            if not u:
                continue
            r = rates.get(b)
            if r is None or px is None:
                lipsa += 1
                continue
            total -= u * px * r
            n += 1
        return total, n, lipsa

    def reconstituie(self, mod, numerar, capital, fee_rate) -> dict:
        """Prima pornire cu registrul: rândurile istoricului se refac din `trades`, `acoperire`, `funding` și `candles`.
        Ce nu se poate explica intră pe un singur rând `diferenta_neexplicata` (vizibil în situație, de investigat)."""
        if self.sold(mod)[1] > 0:
            return {}
        now = _now_ms()
        fee = float(fee_rate)
        rows = []
        trades = self.store.query("SELECT id, symbol, side, size, entry_ts, entry, exit_ts, exit FROM trades "
                                  "WHERE mode=? ORDER BY id", (mod,))
        t_first = min([t[4] for t in trades if t[4]] or [now])
        rows.append((t_first - 1, mod, None, "capital_initial", float(capital), None, "soldul de pornire al simulării"))
        n_bare, lipsa = 0, 0
        for tid, sym, side, size, ets, entry, xts, xpx in trades:
            sd = 1 if side == "long" else -1
            size, entry = float(size or 0), float(entry or 0)
            rows.append((ets, mod, sym, "comision_intrare", -entry * size * fee, tid, "reconstituit din trades"))
            if xts is not None and xpx is not None:
                rows.append((xts, mod, sym, "pnl_realizat", sd * size * (float(xpx) - entry), tid, "reconstituit din trades"))
                rows.append((xts, mod, sym, "comision_iesire", -float(xpx) * size * fee, tid, "reconstituit din trades"))
            f, n, l = self._finantare_reconstituita(sym, lambda b, u=sd * size: u, ets, xts if xts is not None else now)
            n_bare += n; lipsa += l
            if n:
                rows.append((xts if xts is not None else now, mod, sym, "finantare", f, tid,
                             f"reconstituit: {n} bare (rata funding × închiderea barei)"))
        hedge_rows = []
        if self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name='acoperire'"):
            hedge_rows = self.store.query("SELECT ts, symbol, delta, pnl, fee FROM acoperire WHERE mode=? ORDER BY ts",
                                          (mod,))
        for ts, sym, d, pnl, fe in hedge_rows:
            if fe:
                rows.append((ts, mod, sym, "acoperire_comision", -float(fe), None, "reconstituit din acoperire (rotunjit la cent)"))
            if pnl:
                rows.append((ts, mod, sym, "acoperire_pnl", float(pnl), None, "reconstituit din acoperire (rotunjit la cent)"))
        for sym in sorted({r[1] for r in hedge_rows}):
            moves = [(int(r[0]), float(r[2])) for r in hedge_rows if r[1] == sym]

            def units_at(b, mv=moves):
                return sum(d for t, d in mv if t < b)
            f, n, l = self._finantare_reconstituita(sym, units_at, moves[0][0], now)
            n_bare += n; lipsa += l
            if n:
                rows.append((now, mod, sym, "acoperire_finantare", f, None, f"reconstituit: {n} bare"))
        total = sum(r[4] for r in rows)
        rest = float(numerar) - total
        if abs(rest) > TOLERANTA_USD:
            rows.append((now, mod, None, "diferenta_neexplicata", rest, None,
                         "numerarul simulării nu e explicat de istoric (de investigat)"))
        self.store.executemany(
            "INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)", rows)
        self._cache = (0.0, None)
        self.reconstituire = {"ts": now, "randuri": len(rows), "tranzactii": len(trades), "bare_finantare": n_bare,
                              "bare_fara_date": lipsa, "abatere_inainte_usd": round(rest, 4),
                              "diferenta_neexplicata_usd": round(rest, 4) if abs(rest) > TOLERANTA_USD else 0.0}
        try:
            self.store.log(f"Registrul contabil reconstituit din istoric: {len(trades)} tranzacții, {len(rows)} rânduri, "
                           f"funding pe {n_bare} bare; numerar neexplicat {rest:+.4f} USD"
                           + (" (de investigat)" if abs(rest) > TOLERANTA_USD else " (în toleranță)"),
                           "warn" if abs(rest) > TOLERANTA_USD else "info")
        except Exception:
            pass
        return self.reconstituire

    # ---------- reconcilierea ----------
    def reconciliaza(self, mod, numerar, ts=None, salveaza=True) -> dict:
        """Σ registru vs. numerarul brokerului. Abatere ≤ 0,01 USD = în regulă; altfel avertisment în log."""
        sold, n = self.sold(mod)
        abatere = float(numerar) - sold
        ok = abs(abatere) <= TOLERANTA_USD
        self.bare_neok = 0 if ok else self.bare_neok + 1
        rez = {"ts": int(ts or _now_ms()), "mod": mod, "sold_registru": round(sold, 4), "numerar": round(float(numerar), 4),
               "abatere_usd": round(abatere, 4), "ok": ok, "inregistrari": n, "bare_consecutive_neok": self.bare_neok,
               "toleranta_usd": TOLERANTA_USD}
        self.ultima = rez
        if salveaza:
            try:
                self.store.execute("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)",
                                   (rez["ts"], mod, sold, float(numerar), abatere, n, int(ok)))
            except Exception:
                pass
            if not ok:
                try:
                    self.store.log(f"Reconcilierea contabilă NU se închide: numerar {float(numerar):,.4f} USD, registru "
                                   f"{sold:,.4f} USD, abatere {abatere:+.4f} USD ({self.bare_neok} bare la rând)", "warn")
                except Exception:
                    pass
        return rez

    def status(self, mod) -> dict:
        t, v = self._cache
        if v is not None and v.get("mod") == mod and time.time() - t < 30:
            return v
        sold, n = self.sold(mod)
        v = {"mod": mod, "sold_registru": round(sold, 2), "inregistrari": n, "pe_tip": self.pe_tip(mod),
             "reconciliere": self.ultima, "reconstituire": self.reconstituire}
        try:
            r = self.store.query("SELECT COUNT(*), SUM(ok) FROM reconciliere WHERE mod=?", (mod,))[0]
            v["reconcilieri"] = {"total": int(r[0] or 0), "in_regula": int(r[1] or 0)}
        except Exception:
            pass
        self._cache = (time.time(), v)
        return v
