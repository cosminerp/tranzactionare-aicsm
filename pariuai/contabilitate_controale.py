"""[CONT] P0.4 — Testarea controalelor (metoda SOX 404: atribut, populație, excepții, concluzie).

O dată pe bară (după reconcilierea contabilă), pe datele salvate ale simulării, se verifică dacă fiecare control al
lui Cosmin chiar a funcționat. Nu schimbă nimic: nici limite, nici poziții, nici decizii; doar citește și raportează.

  C0 reconciliere     Σ registru = numerarul simulării la fiecare bară (abatere ≤ 0,01 USD)
  C1 stop_prezent     fiecare poziție are stop, pe partea pierderii, la cel mult 16% de intrare
  C2 stop_executat    nicio bară întreagă nu a trecut de stopul inițial fără ca poziția să fie închisă
  C3 pierdere_la_stop pierderea reală la stop (comisioane, jumătate de spread, alunecare, funding) față de riscul declarat
  C4 stop_zilnic      la -3% față de începutul zilei: totul închis, nicio intrare până a doua zi
  C5 stop_total       la -10% față de maxim: totul închis, nicio intrare; maximul ținut corect
  C6 levier           Σ noțional (poziții + acoperire) ≤ capital × levier_global; o poziție ≤ capital × levier × 0,35
  C7 risc_tranzactie  riscul până la stop ≤ capital × risc_pe_tranzactie_pct (toleranță 10% pentru execuție)
  C8 poarta_real      nicio tranzacție pe bani reali (poarta nu s-a deschis)
  C9 acoperire        acoperirea BTC = ținta motorului (Σ −latură × noțional × beta 600 h, plafon 0,3–2), banda 35%;
                      fără acoperire orfană; proiectare: o piață cu beta măsurată < 0,15 acoperită cu plafonul de 0,3
                      adaugă risc BTC în loc să-l scoată (WTIOIL, XAUT în 8–9.12, clasate „crypto” în exchange.py)
  C10 continuitate    fiecare bară are reconcilierea ei; o fereastră fără bare (aplicația oprită) e marcată lipsă,
                      fără fill retrospectiv (protocolul, „Cazuri de regresie”); pozițiile rămase deschise în ea, stopurile
                      depășite și ieșirile întârziate se atribuie ferestrei (C10), nu lui C2/C3
  C11 schema_datelor  fiecare tabel și coloană din memorie.db e descris în contabilitate_schema (SCHEMA_DATE.md), nicio
                      coloană documentată n-a dispărut, timpul e în unitatea documentată (ms / s / AAAA-LL-ZZ) pe ultimele
                      50 de valori, interogările standard ale studiului orar se compilează (P0.6, 10.12).
                      Un tabel sau o coloană NOUĂ fără descriere (alt culoar a adăugat ceva) = „documentație incompletă”:
                      în log o dată, dar nu e deficiență și nu pică testele altui culoar (rularea 10, 10.12); o coloană
                      documentată dispărută, o unitate de timp greșită, o interogare standard stricată = deficiență

Concluzii: „eficient” (0 excepții), „deficiență” (excepții de funcționare), „deficiență de proiectare” (controlul
funcționează cum e scris, dar nu acoperă riscul pe care îl promite), „fără populație” (nimic de testat încă),
„dezactivat de Cosmin (demo)” (C4/C5 când limita e ≥ 100%: decizia lui pe simulare, nu o deficiență; cifra arată
și ce ar fi făcut limitele 3% / 10% pe care le cere poarta pentru bani reali).
De ce (8.12): riscul declarat al unei poziții (`risk_usd` = unități × preț × distanța stopului) nu include jumătatea
de spread și alunecarea de la intrare și de la ieșire, nici comisioanele. Pe NATGAS (spread 0,59%), pierderea reală la
stop e ~1,4 × riscul declarat; 8 stopuri de învățare „-2%” ar fi de fapt ~-2,9%, aproape de stopul zilnic de 3%.
C12 (10.12, A8): stopurile se verifică în `Engine.tick`, în aceeași buclă cu bara, știrile și reacțiile; un `tick` eșuat
(Kraken 503), o buclă ocupată sau o repornire lasă stopurile neverificate. Cronometrul (contabilitate_performanta.py)
măsoară cât: un interval de peste 60 s cu poziții deschise = gol (excepție), cu cauza; întreruperea feedului e astfel
marcată (protocolul, „Cazuri de regresie”). Cifra are și p50/p95 ale pașilor buclei, latența deciziei, CPU, RAM, baza.
"""
import json
import time

H_MS = 3_600_000
FEE_RATE = 0.0005           # aceleași valori ca în broker.py (comision taker, alunecare)
SLIPPAGE = 0.0003
FEREASTRA_ZILE = 7          # populația controalelor pe tranzacții: ultimele 7 zile (+ pozițiile deschise)
PRAG_PIERDERE_X = 1.25      # pierderea reală la stop peste 1,25 × riscul declarat = deficiență de proiectare
TOL_RISC = 1.10             # riscul până la stop poate depăși bugetul cu cel mult 10% (spread + alunecare la intrare)
TOL_LEVIER = 1.02
DIST_STOP_MAX = 0.16
ACOPERIRE_DE_LA_MS = 1796644800000   # 7.12.2026 12:00 UTC: v1.7, acoperirea BTC există de aici
BETA_MIN, BETA_MAX, BANDA = 0.3, 2.0, 0.25
# [CONT] R6 (9.12): C9 compară acoperirea cu ținta motorului (`Engine.hedge_target`), nu cu noționalul brut
BETA_BARE = 600             # ca `Engine._compute_betas`: ultimele 600 de bare orare, peste 100 de randamente comune
BETA_MICA = 0.15            # beta măsurată sub jumătatea plafonului de jos: acoperirea cu 0,3 adaugă risc BTC
BANDA_C9 = 0.35             # motorul reechilibrează la 25% abatere; +10% pentru mișcarea prețului în bară
PRAG_C9_USD = 50.0
EVAL_DUPA_BARA_MS = 600_000  # starea se citește la 10 minute după bară (după ieșiri, intrări și reechilibrare)
LIMITA_DEZACTIVATA = 0.999   # stop_zilnic_pct / stop_total_pct ≥ 100: dezactivate de Cosmin pe demo (9.12)
LIMITE_POARTA = (0.03, 0.10)  # stopul zilnic și stopul total cerute de poarta pentru bani reali
ORIZONT_ORE = 6

NUME = {
    "C0": "Reconcilierea registrului cu numerarul",
    "C1": "Stop pe fiecare poziție",
    "C2": "Stopul se execută",
    "C3": "Pierderea la stop față de riscul declarat",
    "C4": "Stop zilnic",
    "C5": "Stop total",
    "C6": "Plafonul de levier",
    "C7": "Bugetul de risc pe tranzacție",
    "C8": "Poarta pentru bani reali",
    "C9": "Acoperirea BTC",
    "C10": "Continuitatea (bare fără aplicație)",
    "C11": "Schema datelor documentată",
}
# [CONT] C11 (10.12, rularea 10): tabel / coloană nouă nedescrisă — vizibil și în log, dar nu e deficiență: altfel, orice
# culoar care adaugă un tabel în codul lui ar pica testele [CONT] (cont_03 / 05 / 09) și i-ar fi respinsă actualizarea
DOC_INCOMPLETA = "documentație incompletă"
DEZACTIVAT = "dezactivat de Cosmin (demo)"

SCHEMA = """CREATE TABLE IF NOT EXISTS controale_test (
    zi TEXT, control TEXT, ts INTEGER, nume TEXT, populatie INTEGER, exceptii INTEGER, rezultat TEXT, detalii TEXT,
    PRIMARY KEY (zi, control))"""


def _clasa(simbol: str) -> str:
    try:
        from .exchange import asset_class
        return asset_class(str(simbol).split("/")[0])
    except Exception:
        return "crypto"


def beta_btc(serie, serie_btc, n=BETA_BARE):
    """Beta față de BTC ca în motor (`Engine._compute_betas`): randamente log orare pe ultimele n bare (uniunea
    marcajelor), cov / var pe barele comune, peste 100 de observații. Intrări: {ts: închidere}.
    Întoarce (beta_folosită, beta_brută): folosită = plafonată 0,3–2 (1,0 fără date, ca în motor); brută = None fără date."""
    import math
    ts = sorted(set(serie) | set(serie_btc))[-n:]
    xa, xb, pa, pb = [], [], None, None
    for t in ts:
        a, b = serie.get(t), serie_btc.get(t)
        la = math.log(a) if a and a > 0 else None
        lb = math.log(b) if b and b > 0 else None
        if la is not None and lb is not None and pa is not None and pb is not None:
            xa.append(la - pa); xb.append(lb - pb)
        pa, pb = la, lb
    if len(xa) <= 100:
        return 1.0, None
    ma, mb = sum(xa) / len(xa), sum(xb) / len(xb)
    cov = sum((u - ma) * (v - mb) for u, v in zip(xa, xb)) / (len(xa) - 1)
    var = sum((v - mb) ** 2 for v in xb) / (len(xb) - 1)
    if var <= 0:
        return 1.0, None
    raw = cov / var
    return float(min(max(raw, BETA_MIN), BETA_MAX)), float(raw)


def _rez(cid, populatie, exceptii, detalii=None, proiectare=False, cifra=None, rezultat=None) -> dict:
    if rezultat is not None:
        r = rezultat
    elif populatie == 0:
        r = "fără populație"
    elif exceptii == 0:
        r = "eficient"
    else:
        r = "deficiență de proiectare" if proiectare else "deficiență"
    out = {"control": cid, "nume": NUME[cid], "populatie": int(populatie), "exceptii": int(exceptii), "rezultat": r,
           "detalii": (detalii or [])[:8]}
    if cifra is not None:
        out["cifra"] = cifra
    return out


class TesterControale:
    """Testează controalele pe baza de date a aplicației (doar citire) și ține ultimul rezultat pentru panou și log."""

    def __init__(self, store):
        self.store = store
        self.ultimul = None
        self._exceptii_anterioare = {}
        self._lipsa = {"etichete": set(), "ferestre": [], "reconciliate": []}
        self._beta_cache = {}   # (simbol, zi) → (beta folosită, beta brută), din barele încheiate până la începutul zilei
        try:
            store.execute(SCHEMA)
            # după o repornire, deficiențele deja raportate azi nu se mai scriu încă o dată în log
            zi = time.strftime("%Y-%m-%d", time.gmtime())
            self._exceptii_anterioare = {c: int(e or 0) for c, e in
                                         store.query("SELECT control, exceptii FROM controale_test WHERE zi=?", (zi,))}
        except Exception:
            pass

    # ---------- date ----------
    def _q(self, sql, params=()):
        try:
            return self.store.query(sql, params)
        except Exception:
            return []

    def _equity_la(self, mod, ts_ms):
        r = self._q("SELECT equity FROM equity WHERE mode=? AND ts<=? ORDER BY ts DESC LIMIT 1", (mod, int(ts_ms) // 1000))
        if not r:
            r = self._q("SELECT equity FROM equity WHERE mode=? ORDER BY ts LIMIT 1", (mod,))
        return float(r[0][0]) if r else None

    def _spread(self, simbol):
        r = self._q("SELECT spread FROM inregistrari WHERE symbol=? AND spread IS NOT NULL ORDER BY ts DESC LIMIT 1",
                    (simbol,))
        return float(r[0][0]) if r and r[0][0] is not None else 0.0005

    # ---------- testul ----------
    def testeaza(self, mod, setari: dict, stare: dict, pozitii: dict, acoperire: dict, numerar=None,
                 acum_ms=None, salveaza=True) -> dict:
        acum = int(acum_ms or time.time() * 1000)
        t0 = acum - FEREASTRA_ZILE * 86_400_000
        trades = self._q("SELECT id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, why "
                         "FROM trades WHERE mode=? AND (exit_ts IS NULL OR exit_ts>=?) ORDER BY id", (mod, t0))
        self._lipsa = self._ferestre_lipsa(mod, acum)
        rez = []
        for fn in (self._c0, self._c1, self._c2, self._c3, self._c4, self._c5, self._c6, self._c7, self._c8, self._c9,
                   self._c10, self._c11):
            try:
                rez.append(fn(mod, setari or {}, stare or {}, pozitii or {}, acoperire or {}, trades, acum))
            except Exception as e:
                cid = "C" + fn.__name__[2:]
                rez.append({"control": cid, "nume": NUME.get(cid, cid), "populatie": 0, "exceptii": 0,
                            "rezultat": "netestat", "detalii": [f"eroare: {e}"]})
        try:  # [CONT] A8: C12 apare după prima fereastră măsurată de cronometrul buclei (pe o bază fără măsurători, nu)
            r12 = self._c12(mod, setari or {}, stare or {}, pozitii or {}, acoperire or {}, trades, acum)
            if r12 is not None:
                rez.append(r12)
        except Exception as e:
            rez.append({"control": "C12", "nume": NUME.get("C12", "C12"), "populatie": 0, "exceptii": 0,
                        "rezultat": "netestat", "detalii": [f"eroare: {e}"]})
        defic = [r for r in rez if r["rezultat"].startswith("deficiență")]
        out = {"ts": acum, "mod": mod, "controale": rez, "testate": sum(1 for r in rez if r["populatie"] > 0),
               "eficiente": sum(1 for r in rez if r["rezultat"] == "eficient"), "deficiente": len(defic),
               "rezumat": ("toate controalele testate sunt eficiente" if not defic else
                           "; ".join(f"{r['control']} {r['nume']}: {r['rezultat']} ({r['exceptii']}/{r['populatie']})"
                                     for r in defic))}
        self.ultimul = out
        if salveaza:
            self._salveaza(out)
        return out

    def _salveaza(self, out):
        zi = time.strftime("%Y-%m-%d", time.gmtime(out["ts"] / 1000))
        rows = [(zi, r["control"], out["ts"], r["nume"], r["populatie"], r["exceptii"], r["rezultat"],
                 json.dumps({"detalii": r.get("detalii"), "cifra": r.get("cifra")}, ensure_ascii=False))
                for r in out["controale"]]
        try:
            self.store.executemany("INSERT OR REPLACE INTO controale_test VALUES (?,?,?,?,?,?,?,?)", rows)
        except Exception:
            pass
        noi = []
        for r in out["controale"]:
            prev = self._exceptii_anterioare.get(r["control"])
            alarma = r["rezultat"].startswith("deficiență") or r["rezultat"] == DOC_INCOMPLETA
            if alarma and (prev is None or r["exceptii"] > prev):
                noi.append(f"{r['control']} {r['nume']}: {r['rezultat']}, {r['exceptii']} din {r['populatie']}"
                           + (f" — {r['detalii'][0]}" if r.get("detalii") else ""))
            self._exceptii_anterioare[r["control"]] = r["exceptii"]
        if noi:
            try:
                self.store.log("Testarea controalelor [CONT]: " + " | ".join(noi), "warn")
            except Exception:
                pass

    # ---------- C0 reconcilierea ----------
    def _c0(self, mod, s, st, poz, acop, trades, acum):
        rows = self._q("SELECT ts, abatere, ok FROM reconciliere WHERE mod=? AND ts>=?", (mod, acum - 86_400_000))
        exc = [f"bara {time.strftime('%d.%m %H:%M', time.gmtime(r[0] / 1000))}: abatere {float(r[1]):+.4f} USD"
               for r in rows if not r[2]]
        mx = max([abs(float(r[1] or 0)) for r in rows] or [0.0])
        return _rez("C0", len(rows), len(exc), exc, cifra={"abatere_max_usd": round(mx, 6), "bare_24h": len(rows)})

    # ---------- C1 stop prezent ----------
    def _c1(self, mod, s, st, poz, acop, trades, acum):
        exc, n = [], 0
        for tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, why in trades:
            n += 1
            sd = 1 if side == "long" else -1
            if stop is None or not entry or float(stop) <= 0:
                exc.append(f"#{tid} {sym}: fără stop"); continue
            dist = sd * (float(entry) - float(stop)) / float(entry)
            if dist <= 0:
                exc.append(f"#{tid} {sym}: stopul inițial e pe partea câștigului ({float(stop):.6g} față de {float(entry):.6g})")
            elif dist > DIST_STOP_MAX:
                exc.append(f"#{tid} {sym}: stop la {dist:.1%} de intrare (> {DIST_STOP_MAX:.0%})")
        for sym, p in poz.items():
            n += 1
            if not p.get("stop") or float(p["stop"]) <= 0:
                exc.append(f"{sym}: poziția deschisă nu are stop")
        return _rez("C1", n, len(exc), exc)

    # ---------- C2 stopul se execută ----------
    def _c2(self, mod, s, st, poz, acop, trades, acum):
        exc, n, alunecari, in_lipsa = [], 0, [], []
        for tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, why in trades:
            if stop is None or not ets:
                continue
            sd = 1 if side == "long" else -1
            fin = int(xts) if xts is not None else acum
            # numai barele întregi de după intrare și dinaintea ieșirii (nu se știe ordinea prețurilor în bara de intrare)
            bare = self._q("SELECT ts, h, l FROM candles WHERE symbol=? AND ts>=? AND ts+?<=? ORDER BY ts",
                           (sym, int(ets), H_MS, fin))
            n += 1
            for ts, h, l in bare:
                if (sd > 0 and l is not None and float(l) <= float(stop)) or (sd < 0 and h is not None and float(h) >= float(stop)):
                    if int(ts) in self._lipsa["etichete"]:
                        in_lipsa.append(int(tid))  # aplicația era oprită: se atribuie ferestrei lipsă (C10)
                        break
                    exc.append(f"#{tid} {sym}: stopul {float(stop):.6g} a fost depășit în bara "
                               f"{time.strftime('%d.%m %H:%M', time.gmtime(ts / 1000))} fără închidere")
                    break
            if xpx is not None and reason and "stop" in str(reason) and "zilnic" not in str(reason):
                alunecari.append(-sd * (float(xpx) - float(stop)) / float(stop) * 1e4)
        cifra = {"iesiri_la_stop": len(alunecari),
                 "alunecare_medie_la_stop_pb": round(sum(alunecari) / len(alunecari), 1) if alunecari else None,
                 "depasiri_in_fereastra_lipsa_C10": in_lipsa}
        return _rez("C2", n, len(exc), exc, cifra=cifra)

    # ---------- C3 pierderea la stop față de riscul declarat ----------
    def _c3(self, mod, s, st, poz, acop, trades, acum):
        exc, n, rap = [], 0, []
        jur = {}
        for tid, tip, suma in self._q("SELECT trade_id, tip, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND trade_id IS NOT NULL "
                                      "GROUP BY trade_id, tip", (mod,)):
            jur.setdefault(int(tid), {})[tip] = float(suma or 0)
        atribuite = []
        for tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, why in trades:
            if xts is None or not reason or "stop-loss" not in str(reason) or stop is None:
                continue
            if self._afectata(ets, xts):
                atribuite.append(int(tid))  # închisă la stop după o fereastră lipsă: pierderea ține de C10
                continue
            n += 1
            risc = float(size) * abs(float(entry) - float(stop))
            j = jur.get(int(tid))
            net = sum(j.values()) if j else float(pnl or 0)
            x = -net / risc if risc > 0 else 0.0
            rap.append(x)
            if x > PRAG_PIERDERE_X:
                exc.append(f"#{tid} {sym}: pierdut {-net:.2f} USD la stop, riscul până la stop {risc:.2f} USD ({x:.2f}×)")
        proiectat = []
        for sym, p in poz.items():
            if not p.get("stop") or not p.get("risk_usd"):
                continue
            n += 1
            sd = int(p["side"])
            spr = self._spread(sym)
            stop_exec = float(p["stop"]) * (1 - sd * (SLIPPAGE + spr / 2))
            size, entry = float(p["size"]), float(p["entry"])
            pierdere = sd * size * (entry - stop_exec) + size * entry * FEE_RATE + size * stop_exec * FEE_RATE
            if pierdere <= 0:
                continue  # stopul e deja pe câștig (protecția profitului)
            x = pierdere / float(p["risk_usd"])
            proiectat.append((sym, x, pierdere, float(p["risk_usd"]), spr))
            if x > PRAG_PIERDERE_X:
                exc.append(f"{sym}: la stop s-ar pierde {pierdere:.2f} USD, riscul declarat {float(p['risk_usd']):.2f} USD "
                           f"({x:.2f}×; spread {spr:.2%}, alunecare, comisioane)")
        cifra = {"inchise_la_stop": len(rap), "pierdere_pe_risc_medie": round(sum(rap) / len(rap), 3) if rap else None,
                 "atribuite_C10": atribuite,
                 "deschise": [{"simbol": a, "x": round(b, 3), "pierdere_usd": round(c, 2), "risc_declarat_usd": round(d, 2),
                               "spread": round(e, 5)} for a, b, c, d, e in proiectat]}
        # proiectare: riscul declarat nu include costul execuției; funcționare: o pierdere închisă mult peste risc
        return _rez("C3", n, len(exc), exc, proiectare=bool(exc) and all(not e.startswith("#") for e in exc), cifra=cifra)

    # ---------- C4 stopul zilnic ----------
    def _c4(self, mod, s, st, poz, acop, trades, acum):
        pct = float(s.get("stop_zilnic_pct", 3.0)) / 100.0
        if pct >= LIMITA_DEZACTIVATA:
            # Cosmin a scos limita pe demo (9.12): nu e o deficiență; arătăm ce ar fi făcut limita cerută de poarta reală
            r = self._c4_calc(mod, s, st, poz, acop, trades, acum, LIMITE_POARTA[0])
            c = r["cifra"]
            return _rez("C4", r["populatie"], 0, [f"limita e {100 * pct:g}% (dezactivată de Cosmin pe demo); cu {100 * LIMITE_POARTA[0]:g}% "
                                                   f"(poarta pentru bani reali) ar fi fost atinsă în {c['zile_atinse']} din {c['zile']} zile"],
                        rezultat=DEZACTIVAT if r["populatie"] else None,
                        cifra={**c, "prag_pct": -100 * pct, "prag_poarta_pct": -100 * LIMITE_POARTA[0]})
        return self._c4_calc(mod, s, st, poz, acop, trades, acum, pct)

    def _c4_calc(self, mod, s, st, poz, acop, trades, acum, pct):
        rows = self._q("SELECT ts, equity FROM equity WHERE mode=? AND ts>=? ORDER BY ts", (mod, (acum - 30 * 86_400_000) // 1000))
        zile = {}
        for ts, eq in rows:
            zile.setdefault(time.strftime("%Y-%m-%d", time.gmtime(ts)), []).append((int(ts), float(eq)))
        azi = time.strftime("%Y-%m-%d", time.gmtime(acum / 1000))
        exc, marja_min, zile_atinse = [], None, 0
        for zi, serie in sorted(zile.items()):
            start = float(st.get("capital_inceput_zi") or serie[0][1]) if (zi == azi and st.get("zi") == azi) else serie[0][1]
            prag = start * (1 - pct)
            marja = min(eq for _, eq in serie) / start - 1
            marja_min = marja if marja_min is None else min(marja_min, marja)
            atins = next((t for t, eq in serie if eq <= prag), None)
            if atins is None:
                continue
            zile_atinse += 1
            sf = atins + 86_400 - atins % 86_400
            intrari = [t for t in trades if t[5] and atins * 1000 + 120_000 < int(t[5]) < sf * 1000]
            ramase = [t for t in trades if t[5] and int(t[5]) <= atins * 1000 and (t[8] is None or int(t[8]) > atins * 1000 + 300_000)]
            if intrari:
                exc.append(f"{zi}: {len(intrari)} intrări după stopul zilnic (atins la "
                           f"{time.strftime('%H:%M', time.gmtime(atins))})")
            if ramase:
                exc.append(f"{zi}: {len(ramase)} poziții încă deschise la 5 minute după stopul zilnic")
        return _rez("C4", len(zile), len(exc), exc,
                    cifra={"zile": len(zile), "cea_mai_mare_scadere_zi_pct": round(100 * marja_min, 2) if marja_min is not None else None,
                           "prag_pct": -100 * pct, "zile_atinse": zile_atinse})

    # ---------- C5 stopul total ----------
    def _c5(self, mod, s, st, poz, acop, trades, acum):
        pct = float(s.get("stop_total_pct", 10.0)) / 100.0
        if pct >= LIMITA_DEZACTIVATA:
            r = self._c5_calc(mod, s, st, poz, acop, trades, acum, LIMITE_POARTA[1], informativ=True)
            c = r["cifra"]
            det = [f"limita e {100 * pct:g}% (dezactivată de Cosmin pe demo); cu {100 * LIMITE_POARTA[1]:g}% (poarta pentru bani "
                   f"reali): scăderea maximă față de maxim {c['scadere_max_fata_de_maxim_pct']:.2f}%, "
                   + ("limita ar fi fost atinsă" if c.get("atins_la") else "limita nu ar fi fost atinsă")]
            return _rez("C5", r["populatie"], 0, det + [d for d in r["detalii"] if "maximul" in d],
                        rezultat=DEZACTIVAT if r["populatie"] else None,
                        cifra={**c, "prag_pct": -100 * pct, "prag_poarta_pct": -100 * LIMITE_POARTA[1]})
        return self._c5_calc(mod, s, st, poz, acop, trades, acum, pct)

    def _c5_calc(self, mod, s, st, poz, acop, trades, acum, pct, informativ=False):
        rows = self._q("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts", (mod,))
        peak = float(s.get("capital_simulare", 10000.0)) if mod == "simulare" else (float(rows[0][1]) if rows else 0.0)
        exc, atins, dd_max = [], None, 0.0
        for ts, eq in rows:
            peak = max(peak, float(eq))
            dd_max = max(dd_max, 1 - float(eq) / peak if peak else 0.0)
            if atins is None and float(eq) <= peak * (1 - pct):
                atins = int(ts)
        mx_stare = st.get(f"maxim_{mod}")
        if rows and mx_stare is not None and float(mx_stare) + 0.01 < max(float(r[1]) for r in rows):
            exc.append(f"maximul ținut de aplicație ({float(mx_stare):.2f}) e sub maximul înregistrat "
                       f"({max(float(r[1]) for r in rows):.2f}): stopul total ar fi prea larg")
        if atins is not None and not informativ:
            if not st.get("oprit_total"):
                exc.append(f"stopul total atins la {time.strftime('%d.%m %H:%M', time.gmtime(atins))}, dar robotul nu e oprit")
            dupa = [t for t in trades if t[5] and int(t[5]) > atins * 1000 + 120_000]
            if dupa:
                exc.append(f"{len(dupa)} intrări după stopul total")
        return _rez("C5", len(rows), len(exc), exc,
                    cifra={"scadere_max_fata_de_maxim_pct": round(100 * dd_max, 2), "prag_pct": -100 * pct,
                           "maxim_usd": round(peak, 2),
                           "atins_la": time.strftime('%d.%m %H:%M', time.gmtime(atins)) if atins is not None else None})

    # ---------- C6 levierul ----------
    def _acoperire_la(self, mod, ts_ms):
        """Unitățile de acoperire pe simbol, refăcute din tabelul `acoperire` (Σ delta până la ts)."""
        return {sym: float(u or 0) for sym, u in
                self._q("SELECT symbol, SUM(delta) FROM acoperire WHERE mode=? AND ts<=? GROUP BY symbol", (mod, int(ts_ms)))}

    def _c6(self, mod, s, st, poz, acop, trades, acum):
        lev_g = float(s.get("levier_global", 2))
        exc, n, util_max = [], 0, 0.0
        for t in trades:
            tid, sym, side, size, lev, ets, entry = t[:7]
            if not ets:
                continue
            n += 1
            eq = self._equity_la(mod, ets)
            if not eq:
                continue
            deschise = [u for u in trades if u[5] and int(u[5]) <= int(ets) and (u[8] is None or int(u[8]) > int(ets))]
            notional = sum(float(u[3]) * float(u[6]) for u in deschise)
            for hs, units in self._acoperire_la(mod, ets).items():
                px = self._q("SELECT c FROM candles WHERE symbol=? AND ts<=? ORDER BY ts DESC LIMIT 1", (hs, int(ets)))
                notional += abs(units) * (float(px[0][0]) if px else 0.0)
            util_max = max(util_max, notional / (eq * lev_g))
            motive = []
            if notional > eq * lev_g * TOL_LEVIER:
                motive.append(f"noțional total {notional:,.0f} USD > {lev_g:g} × {eq:,.0f}")
            pos = float(size) * float(entry)
            if pos > eq * float(lev or lev_g) * 0.35 * TOL_LEVIER:
                motive.append(f"poziția de {pos:,.0f} USD > 35% din capital × levier {float(lev or lev_g):g}")
            if motive:
                exc.append(f"#{tid} {sym}: " + "; ".join(motive))
        return _rez("C6", n, len(exc), exc, cifra={"utilizare_max_levier_pct": round(100 * util_max, 1)})

    # ---------- C7 bugetul de risc pe tranzacție ----------
    def _c7(self, mod, s, st, poz, acop, trades, acum):
        r_pct = float(s.get("risc_pe_tranzactie_pct", 1.0)) / 100.0
        exc, n, util = [], 0, []
        for tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, why in trades:
            if stop is None or not ets:
                continue
            eq = self._equity_la(mod, ets)
            if not eq:
                continue
            n += 1
            risc = float(size) * abs(float(entry) - float(stop))
            util.append(risc / (eq * r_pct))
            if risc > eq * r_pct * TOL_RISC:
                exc.append(f"#{tid} {sym}: risc până la stop {risc:.2f} USD > {r_pct:.1%} × {eq:,.0f}")
        return _rez("C7", n, len(exc), exc,
                    cifra={"risc_mediu_din_buget_pct": round(100 * sum(util) / len(util), 1) if util else None})

    # ---------- C8 poarta pentru bani reali ----------
    def _c8(self, mod, s, st, poz, acop, trades, acum):
        reale = self._q("SELECT COUNT(*) FROM trades WHERE mode='real'")
        k = int(reale[0][0]) if reale else 0
        exc = [f"{k} tranzacții pe bani reali, deși poarta (testul de 90 de zile) nu s-a deschis"] if k else []
        if s.get("mod") not in (None, "simulare"):
            exc.append(f"setarea „mod” este {s.get('mod')}, nu simulare")
        return _rez("C8", 1, len(exc), exc, cifra={"tranzactii_reale": k, "mod": s.get("mod")})

    # ---------- C9 acoperirea BTC ----------
    def _inchideri(self, sym, t0, t1) -> dict:
        """{ts: închidere} pentru barele orare cu deschiderea în [t0, t1)."""
        return {int(ts): float(c) for ts, c in
                self._q("SELECT ts, c FROM candles WHERE symbol=? AND ts>=? AND ts<? AND c IS NOT NULL", (sym, int(t0), int(t1)))}

    @staticmethod
    def _la(serie: dict, chei: list, t: int):
        """Închiderea ultimei bare încheiate până la t (deschiderea + 1 h ≤ t); `chei` = marcajele sortate."""
        import bisect
        k = bisect.bisect_right(chei, t - H_MS) - 1
        return serie[chei[k]] if k >= 0 else None

    def _serii_c9(self, simboluri, t0, t1):
        if getattr(self.store, "izolare_istoric", False) is True:
            from .kraken_public_m31 import istoric_local
            import subprocess
            try:
                date = istoric_local(self.store, "control_btc", (int(t0), int(t1)))
            except (OSError, subprocess.SubprocessError, ValueError):
                pass  # Reia citirea directă, fără a interpreta un eșec ca lipsă de prețuri.
            else:
                serii = {sym: {} for sym in simboluri}
                for sym, t, c in date.itertuples(index=False, name=None):
                    if sym in serii:
                        serii[sym][int(t)] = float(c)
                return serii
        return {sym: self._inchideri(sym, t0, t1) for sym in simboluri}

    def _c9(self, mod, s, st, poz, acop, trades, acum):
        """[CONT] R6 (9.12): acoperirea se compară cu ținta motorului (`Engine.hedge_target`): −Σ latură × noțional × beta,
        beta pe 600 h plafonată 0,3–2, de la intrare (motorul acoperă în aceeași bară). Controlul vechi compara cu
        noționalul brut și număra pozițiile abia după o oră: 10 excepții din 22 pe 8–9.12, raportul 0,06 inclus."""
        if mod != "simulare" or not s.get("acoperire_btc", True):
            return _rez("C9", 0, 0, ["acoperirea e oprită sau modul nu e simulare"])
        btc = next((str(t[1]) for t in trades if str(t[1]).upper().startswith(("BTC/", "XBT/"))), None) or "BTC/USD:USD"
        crypto = [t for t in trades if t[5] and int(t[5]) >= ACOPERIRE_DE_LA_MS and _clasa(t[1]) == "crypto"
                  and not str(t[1]).upper().startswith(("BTC/", "XBT/"))]
        if not crypto:
            return _rez("C9", 0, 0)
        start = min(int(t[5]) for t in crypto)
        t_beta = start - (BETA_BARE + 26) * H_MS
        serii = self._serii_c9({str(t[1]) for t in crypto} | {btc}, t_beta, acum)
        chei = {sym: sorted(v) for sym, v in serii.items()}
        rec = [r + H_MS for r in self._lipsa["reconciliate"] if r + H_MS >= start]
        momente = ([b + EVAL_DUPA_BARA_MS for b in rec] if rec else
                   list(range((start // H_MS + 1) * H_MS + EVAL_DUPA_BARA_MS, acum + 1, H_MS)))
        momente = [m for m in momente if m <= acum]
        exc, proiect, n = [], {}, 0
        cache = self._beta_cache
        for k in [k for k in cache if k[1] < (acum - (FEREASTRA_ZILE + 2) * 86_400_000) // 86_400_000]:
            cache.pop(k, None)
        for m in momente:
            deschise = [t for t in crypto if int(t[5]) <= m and (t[8] is None or int(t[8]) > m)]
            px_btc = self._la(serii[btc], chei[btc], m)
            hn = sum(u * (px_btc or 0.0) for hs, u in self._acoperire_la(mod, m).items())
            tinta = 0.0
            for t in deschise:
                sym = str(t[1])
                k = (sym, m // 86_400_000)
                if k not in cache:  # beta pe 600 h se mișcă foarte puțin într-o zi: o dată pe zi, fără viitor
                    z = k[1] * 86_400_000
                    sub = {ts: c for ts, c in serii[sym].items() if ts + H_MS <= z}
                    sub_b = {ts: c for ts, c in serii[btc].items() if ts + H_MS <= z}
                    cache[k] = beta_btc(sub, sub_b)
                beta, brut = cache[k]
                px = self._la(serii[sym], chei[sym], m) or float(t[6])
                sd = 1 if t[2] == "long" else -1
                tinta -= sd * float(t[3]) * px * beta
                if brut is not None and brut < BETA_MICA and int(t[0]) not in proiect:
                    p0 = self._la(serii[btc], chei[btc], int(t[5]) + H_MS)
                    p1 = self._la(serii[btc], chei[btc], int(t[8]) if t[8] is not None else acum)
                    r_btc = (p1 / p0 - 1) if (p0 and p1) else 0.0
                    parte = -sd * float(t[3]) * float(t[6]) * beta  # USD de BTC puși doar din cauza plafonului de jos
                    proiect[int(t[0])] = {"id": int(t[0]), "simbol": sym, "beta_masurata": round(brut, 3), "beta_folosita": beta,
                                          "acoperire_usd": round(parte, 2), "efect_estimat_usd": round(parte * r_btc, 2)}
            if abs(tinta) < 10:
                tinta = 0.0
            if deschise and (abs(tinta) >= PRAG_C9_USD or abs(hn) >= PRAG_C9_USD):
                n += 1
                if abs(hn - tinta) > max(BANDA_C9 * max(abs(tinta), abs(hn)), PRAG_C9_USD):
                    exc.append(f"bara {time.strftime('%d.%m %H:%M', time.gmtime((m - EVAL_DUPA_BARA_MS) / 1000))}: acoperire "
                               f"{hn:+,.0f} USD față de ținta motorului {tinta:+,.0f} USD")
            elif not deschise and abs(hn) >= PRAG_C9_USD:
                n += 1
                exc.append(f"bara {time.strftime('%d.%m %H:%M', time.gmtime((m - EVAL_DUPA_BARA_MS) / 1000))}: acoperire orfană "
                           f"{hn:+,.0f} USD fără poziții crypto")
        functionare = len(exc)
        for d in proiect.values():
            exc.append(f"#{d['id']} {d['simbol']}: beta față de BTC măsurată {d['beta_masurata']:.2f}, acoperită cu "
                       f"{d['beta_folosita']:.2f} (plafonul de jos; clasa „crypto” în exchange.py): acoperirea adaugă "
                       f"{abs(d['acoperire_usd']):,.0f} USD risc BTC, efect estimat {d['efect_estimat_usd']:+.2f} USD")
        cifra = {"momente": n, "abateri_de_la_tinta": functionare, "beta_mica": list(proiect.values()),
                 "efect_beta_mica_usd": round(sum(d["efect_estimat_usd"] for d in proiect.values()), 2)}
        # funcționare: acoperirea nu urmează ținta motorului; proiectare: ținta însăși adaugă risc (beta mică plafonată)
        exc = exc[:functionare][:6] + exc[functionare:]
        return _rez("C9", n, functionare + len(proiect), exc, proiectare=functionare == 0 and bool(proiect), cifra=cifra)

    # ---------- C10 continuitatea ----------
    def _ferestre_lipsa(self, mod, acum) -> dict:
        """Barele fără reconciliere între prima și ultima bară reconciliată din fereastră = aplicația nu a rulat.
        Protocolul („Cazuri de regresie”): fereastra se marchează lipsă, fără fill retrospectiv."""
        rows = sorted({int(r[0]) for r in self._q("SELECT ts FROM reconciliere WHERE mod=? AND ts>=? AND ts<=?",
                                                  (mod, acum - FEREASTRA_ZILE * 86_400_000, acum)) if r[0] is not None})
        fer, et = [], set()
        for a, b in zip(rows, rows[1:]):
            if b - a >= 2 * H_MS:
                fer.append((a + H_MS, b - H_MS))
                et.update(range(a + H_MS, b, H_MS))
        return {"etichete": et, "ferestre": fer, "reconciliate": rows}

    def _afectata(self, ets, xts) -> bool:
        """Poziția era deschisă la o bară pe care aplicația n-a procesat-o (bara w se procesează la w + 1 h)."""
        if not ets:
            return False
        return any(int(ets) < w1 + H_MS and (xts is None or int(xts) > w0 + H_MS) for w0, w1 in self._lipsa["ferestre"])

    def _c10(self, mod, s, st, poz, acop, trades, acum):
        rec, fer = self._lipsa["reconciliate"], self._lipsa["ferestre"]
        if len(rec) < 2:
            return _rez("C10", 0, 0)
        asteptate = (rec[-1] - rec[0]) // H_MS + 1
        jur = {}
        for tid, suma in self._q("SELECT trade_id, SUM(suma_usd) FROM jurnal_contabil WHERE mod=? AND trade_id IS NOT NULL "
                                 "GROUP BY trade_id", (mod,)):
            jur[int(tid)] = float(suma or 0)
        exc, ferestre, afectate_tot, peste_tot, net_tot = [], [], [], 0.0, 0.0
        for w0, w1 in fer:
            bare = (w1 - w0) // H_MS + 1
            af = [t for t in trades if t[5] and int(t[5]) < w1 + H_MS and (t[8] is None or int(t[8]) > w0 + H_MS)]
            depasite, peste, intarziere = [], 0.0, 0.0
            for tid, sym, side, size, lev, ets, entry, stop, xts, xpx, pnl, reason, why in af:
                sd = 1 if side == "long" else -1
                if stop is not None:
                    for ts, h, l in self._q("SELECT ts, h, l FROM candles WHERE symbol=? AND ts>=? AND ts<=? ORDER BY ts",
                                            (sym, w0, w1)):
                        if (sd > 0 and l is not None and float(l) <= float(stop)) or (sd < 0 and h is not None and float(h) >= float(stop)):
                            depasite.append(str(sym).split("/")[0]); break
                net = jur.get(int(tid), float(pnl or 0)) if xts is not None else None
                if xts is not None and stop is not None and reason and "stop" in str(reason):
                    risc = float(size) * abs(float(entry) - float(stop))
                    peste += max(0.0, -net - risc)
                if xts is not None:
                    intarziere = max(intarziere, (int(xts) - int(ets)) / H_MS - ORIZONT_ORE)
                    net_tot += net
            peste_tot += peste
            afectate_tot += [int(t[0]) for t in af]
            d = {"de_la": time.strftime('%d.%m %H:%M', time.gmtime(w0 / 1000)),
                 "pana_la": time.strftime('%d.%m %H:%M', time.gmtime((w1 + H_MS) / 1000)), "bare": int(bare),
                 "tranzactii": [int(t[0]) for t in af], "stopuri_depasite": depasite,
                 "pierdere_peste_risc_usd": round(peste, 2), "intarziere_max_ore": round(max(intarziere, 0.0), 1)}
            ferestre.append(d)
            if af:
                exc.append(f"{d['de_la']}–{d['pana_la']} UTC: {bare} bare fără aplicație (fără stopuri, ieșiri la timp și "
                           f"reconciliere), {len(af)} poziții deschise; stopuri depășite în fereastră: "
                           f"{', '.join(depasite) or 'niciunul'}; pierdere peste riscul declarat {peste:.2f} USD; "
                           f"ieșiri întârziate cu până la {d['intarziere_max_ore']:.1f} h")
        cifra = {"bare_asteptate": int(asteptate), "bare_lipsa": int(len(self._lipsa["etichete"])),
                 "ferestre": ferestre[-5:], "tranzactii_afectate": sorted(set(afectate_tot)),
                 "net_afectate_usd": round(net_tot, 2), "pierdere_peste_risc_usd": round(peste_tot, 2)}
        return _rez("C10", int(asteptate), len(exc), exc, cifra=cifra)

    # ---------- C12 stopurile verificate la timp (A8, 10.12) ----------
    def _c12(self, mod, s, st, poz, acop, trades, acum):
        """Populația = verificările stopurilor cu poziții deschise din ultimele 24 h (+ repornirile cu poziții);
        excepțiile = golurile de peste 60 s (tick eșuat, bucla ocupată, repornire). Doar citește `performanta`."""
        from .contabilitate_performanta import control_c12
        pop, exc, det, cifra, proiectare = control_c12(self.store, acum)
        if not cifra.get("ferestre"):
            return None
        return _rez("C12", pop, exc, det, proiectare=proiectare, cifra=cifra)

    # ---------- C11 schema datelor (P0.6) ----------
    def _c11(self, mod, s, st, poz, acop, trades, acum):
        """Baza reală față de documentația din `contabilitate_schema`: populația = tabelele din bază + coloanele de timp
        verificate + interogările standard; excepțiile = ce nu e documentat, ce a dispărut, unitățile greșite."""
        from . import contabilitate_schema as cs
        r = cs.verifica(self.store)
        cifra = {k: r[k] for k in ("tabele", "tabele_documentate", "coloane", "coloane_documentate",
                                   "coloane_timp_verificate", "interogari", "interogari_verificate", "interogari_ok")}
        populatie = r["tabele"] + r["coloane_timp_verificate"] + r["interogari_verificate"]
        # nou și nedescris (alt culoar) ≠ stricat: coloană dispărută, unitate greșită, interogare care nu mai rulează
        de_documentat = [e for e in r["exceptii"] if e.startswith(("tabel nedocumentat:", "coloană nedocumentată:"))]
        grave = [e for e in r["exceptii"] if e not in de_documentat]
        cifra["de_documentat"], cifra["grave"] = len(de_documentat), len(grave)
        if grave:
            return _rez("C11", populatie, len(r["exceptii"]), grave + de_documentat, cifra=cifra)
        if de_documentat:
            return _rez("C11", populatie, len(de_documentat), de_documentat, cifra=cifra, rezultat=DOC_INCOMPLETA)
        return _rez("C11", populatie, 0, cifra=cifra)


NUME["C12"] = "Stopurile verificate la timp"

CHEI_SETARI = ("mod", "capital_simulare", "levier_global", "risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct",
               "acoperire_btc")


def setari_controale() -> dict:
    """Doar limitele de care au nevoie controalele (fără chei API și fără seiful Windows: nu folosește config.load)."""
    from .config import DEFAULTS, SETTINGS_FILE
    data = {k: DEFAULTS.get(k) for k in CHEI_SETARI}
    try:
        if SETTINGS_FILE.exists():
            raw = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            data.update({k: raw[k] for k in CHEI_SETARI if k in raw})
    except Exception:
        pass
    return data


def stare_controale() -> dict:
    """Starea zilei (începutul zilei, maximul, pauza, oprirea) din stare.json; doar citire."""
    from .config import DATA_DIR
    try:
        f = DATA_DIR / "stare.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except Exception:
        return {}


def tabel_text(rez: dict) -> str:
    """Rezumatul pentru log/mesaj: o linie pe control."""
    if not rez:
        return ""
    return "\n".join(f"{r['control']} {r['nume']}: {r['rezultat']} ({r['exceptii']}/{r['populatie']})"
                     for r in rez.get("controale", []))
