"""[CONT] P3 (mandatul 04 §4) — costul execuției pe fiecare ordin simulat: întârzierea și execuția, în pb și USD.

Formulele mandatului (contracte liniare, toate prețurile în USD), pe fiecare execuție:
    întârziere_pb = sens × (mijloc_la_trimitere − preț_la_decizie) / preț_la_decizie × 10.000
    execuție_pb   = sens × (preț_execuție − mijloc_la_trimitere) / preț_la_decizie × 10.000
    sens = +1 la cumpărare, −1 la vânzare (și la ieșiri); USD = pb × |cantitate| × preț_la_decizie / 10.000.
Execuțiile parțiale se ponderează cu cantitatea. Comisionul, finanțarea și cantitatea rămasă stau separat (nu intră în pb).
Diferența de preț include deja spreadul traversat. TOATE cifrele vin din SIMULAREA execuției (nu din ordine reale).

Prețul la decizie (fără informații din viitor: numai date cu ts ≤ momentul deciziei):
  contul demo (`executii` + `trades`):
    intrare / adăugare           → închiderea barei orare pe care a decis motorul (ultima bară încheiată înaintea execuției;
                                   calea rapidă la știri și intrarea de învățare decid pe aceeași bară)   «close_bara»
    ieșire la stop               → nivelul stopului (pragul care a declanșat ieșirea)                       «nivel_stop»
    ieșire de învățare la termen → închiderea minutului dinaintea momentului programat (intrare + 6 h), din
                                   `candles_1m`; fără minut: bara orară încheiată înainte                  «minut_termen»
    alte ieșiri                  → închiderea barei orare încheiate înaintea execuției                      «close_bara»
    acoperirea BTC               → decisă în clipa execuției (urmează cartea): întârziere 0 prin construcție «executie»
    Închiderea barei e ultimul preț tranzacționat, nu mijlocul: proxy pentru mijlocul la decizie.
  conturile firmei (`pm_executii` + `pm_ordine` + `pm_tinte.pret_ref`): prețul de referință al deciziei. Execuția simulată
    folosește cotația barei deciziei, deci întârzierea e 0 prin construcție (optimist față de demo; [RADAR] r25: rândul
    barei din `spread_istoric` se poate rescrie după decizie, de aceea prețul deciziei se ia din `pm_tinte`).
Sesiunile (ora UTC a execuției): asia 00–07, europa 07–13, sua 13–20, seara 20–24.
Modulul doar citește; nu schimbă nicio decizie, mărime, ordin, limită sau sumă din registre.
Statut: IMPLEMENTAT ÎN COD, TESTAT SINTETIC (tests/test_cont_22.py), TESTAT PE COPIA REALĂ (JURNAL_CONTABILITATE.md, r24)."""
from __future__ import annotations

import pandas as pd

H = 3_600_000
M = 60_000
ORIZONT_INVATARE_H = 6
ETICHETA_INVATARE = "[învățare]"   # aceeași ca `engine.ETICHETA_INVATARE` (fără import: modulul rămâne ușor)
DEMO = "demo"
SESIUNI = ((0, 7, "asia"), (7, 13, "europa"), (13, 20, "sua"), (20, 24, "seara"))
COLOANE = ["cont", "ts", "simbol", "faza", "motiv", "sens", "cantitate", "ts_decizie", "pret_decizie", "sursa_decizie",
           "mijloc_trimitere", "pret_executie", "latenta_s", "intarziere_pb", "executie_pb", "intarziere_usd",
           "executie_usd", "notional_usd", "comision_usd", "sesiune"]
NOTA = ("Rezultate din SIMULAREA execuției: demo = cotația bid/ask a momentului + 3 pb alunecare; firma = bid/ask-ul "
        "barei deciziei. Întârzierea demo se măsoară de la prețul pe care l-a văzut decizia; la firmă e 0 prin construcție.")


def _tabel(con, nume) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone())


def sesiune(ts_ms) -> str:
    ora = int(ts_ms // H) % 24
    for a, b, n in SESIUNI:
        if a <= ora < b:
            return n
    return "seara"


def _cost(df: pd.DataFrame) -> pd.DataFrame:
    """Aplică formulele mandatului pe coloanele sens, cantitate, pret_decizie, mijloc_trimitere, pret_executie."""
    d = df.copy()
    ok = d["pret_decizie"].notna() & (d["pret_decizie"] > 0) & d["mijloc_trimitere"].notna() & d["pret_executie"].notna()
    ref = d["pret_decizie"].where(ok)
    d["intarziere_pb"] = d["sens"] * (d["mijloc_trimitere"] - ref) / ref * 1e4
    d["executie_pb"] = d["sens"] * (d["pret_executie"] - d["mijloc_trimitere"]) / ref * 1e4
    notional = d["cantitate"].abs() * ref
    d["notional_usd"] = notional
    d["intarziere_usd"] = d["intarziere_pb"] * notional / 1e4
    d["executie_usd"] = d["executie_pb"] * notional / 1e4
    d["sesiune"] = d["ts"].map(sesiune)
    return d


def ordine_demo(con, mod: str = "simulare", pana_la_ms: int | None = None) -> pd.DataFrame:
    """O linie pe execuție a contului demo, cu prețul la decizie după regulile din antet."""
    if not _tabel(con, "executii"):
        return pd.DataFrame(columns=COLOANE)
    lim = int(pana_la_ms) if pana_la_ms is not None else 2 ** 62
    e = pd.read_sql_query("SELECT ts, simbol, trade_id, faza, sens, cantitate, mijloc, pret_executie FROM executii "
                          "WHERE mod = ? AND ts <= ? ORDER BY ts", con, params=(mod, lim))
    if e.empty:
        return pd.DataFrame(columns=COLOANE)
    tr = pd.DataFrame(columns=["trade_id", "entry_ts", "stop", "reason", "why"])
    if _tabel(con, "trades"):
        tr = pd.read_sql_query("SELECT id AS trade_id, entry_ts, stop, reason, why FROM trades WHERE mode = ?", con, params=(mod,))
    e = e.merge(tr, on="trade_id", how="left")
    e["T"] = (e["ts"] // H) * H                                       # închiderea ultimei bare încheiate
    are_c = _tabel(con, "candles")
    are_1m = _tabel(con, "candles_1m")
    pret, sursa, tsd, motiv = [], [], [], []
    for r in e.itertuples(index=False):
        p, s, t = float("nan"), "", None
        mot = str(r.reason) if r.faza == "iesire" and isinstance(r.reason, str) else ""
        if r.faza == "acoperire":
            p, s, t = float(r.mijloc), "executie", int(r.ts)
        elif r.faza == "iesire" and "stop" in mot.lower() and r.stop == r.stop and r.stop is not None and float(r.stop) > 0:
            p, s, t = float(r.stop), "nivel_stop", int(r.ts)
        else:
            if (r.faza == "iesire" and "expirat" in mot and are_1m and str(r.why or "").startswith(ETICHETA_INVATARE)
                    and r.entry_ts == r.entry_ts and r.entry_ts is not None):
                termen = int(r.entry_ts) + ORIZONT_INVATARE_H * H
                if termen <= int(r.ts):
                    q = con.execute("SELECT ts, c FROM candles_1m WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                                    (r.simbol, termen - M)).fetchone()
                    if q and q[1] and int(q[0]) >= termen - 3 * M:     # minutul există și nu e vechi
                        p, s, t = float(q[1]), "minut_termen", termen
            if s == "" and are_c:
                q = con.execute("SELECT c FROM candles WHERE symbol = ? AND ts = ?", (r.simbol, int(r.T) - H)).fetchone()
                if q and q[0]:
                    p, s, t = float(q[0]), "close_bara", int(r.T)
        pret.append(p); sursa.append(s or "necunoscut"); tsd.append(t); motiv.append(mot)
    e["pret_decizie"], e["sursa_decizie"], e["ts_decizie"], e["motiv"] = pret, sursa, tsd, motiv
    e["cont"] = DEMO
    e["mijloc_trimitere"] = e["mijloc"]
    e["latenta_s"] = [(float(a) - float(b)) / 1000 if b is not None else float("nan") for a, b in zip(e["ts"], e["ts_decizie"])]
    e["comision_usd"] = _comisioane_demo(con, e, mod)
    return _cost(e)[COLOANE]


def _comisioane_demo(con, e: pd.DataFrame, mod: str) -> list:
    """Comisionul fiecărei execuții din registru (separat de pb): rândul de comision cu același moment și aceeași piață."""
    if not _tabel(con, "jurnal_contabil"):
        return [float("nan")] * len(e)
    j = pd.read_sql_query("SELECT ts, simbol, tip, suma_usd FROM jurnal_contabil WHERE mod = ? AND tip IN "
                          "('comision_intrare', 'comision_iesire', 'acoperire_comision')", con, params=(mod,))
    tip = {"intrare": "comision_intrare", "adaugare": "comision_intrare", "iesire": "comision_iesire", "reducere": "comision_iesire",
           "acoperire": "acoperire_comision"}
    idx = {}
    for r in j.itertuples(index=False):
        idx.setdefault((r.simbol, r.tip), []).append((int(r.ts), float(r.suma_usd)))
    out = []
    for r in e.itertuples(index=False):
        cand = idx.get((r.simbol, tip.get(r.faza, "")), [])
        best = min(cand, key=lambda x: abs(x[0] - int(r.ts)), default=None)
        out.append(-best[1] if best is not None and abs(best[0] - int(r.ts)) <= 5_000 else float("nan"))
    return out


def ordine_firma(con, pana_la_ms: int | None = None) -> pd.DataFrame:
    """O linie pe execuție a conturilor virtuale ale firmei (`pm_*`): prețul deciziei din `pm_tinte.pret_ref`."""
    if not all(_tabel(con, t) for t in ("pm_executii", "pm_ordine", "pm_decizii", "pm_tinte")):
        return pd.DataFrame(columns=COLOANE)
    lim = int(pana_la_ms) if pana_la_ms is not None else 2 ** 62
    x = pd.read_sql_query(
        "SELECT x.cont AS cont, x.ts AS ts, x.symbol AS simbol, o.fel AS faza, x.cantitate AS cantitate, x.mijloc AS mijloc_trimitere, "
        "x.pret AS pret_executie, x.comision_usd AS comision_usd, d.ts AS ts_decizie, t.pret_ref AS pret_decizie "
        "FROM pm_executii x JOIN pm_ordine o ON o.ordin_id = x.ordin_id JOIN pm_decizii d ON d.decizie_id = o.decizie_id "
        "LEFT JOIN pm_tinte t ON t.decizie_id = o.decizie_id AND t.symbol = x.symbol WHERE x.ts <= ? ORDER BY x.ts",
        con, params=(lim,))
    if x.empty:
        return pd.DataFrame(columns=COLOANE)
    x["sens"] = x["cantitate"].map(lambda q: 1 if q > 0 else -1)
    x["motiv"] = ""
    x["sursa_decizie"] = x["pret_decizie"].map(lambda p: "pret_ref" if p == p and p is not None and p > 0 else "necunoscut")
    x["latenta_s"] = (x["ts"] - x["ts_decizie"]) / 1000
    return _cost(x)[COLOANE]


def _q(s: pd.Series, q: float):
    s = s.dropna()
    return round(float(s.quantile(q)), 2) if len(s) else None


def _bloc(g: pd.DataFrame) -> dict:
    """Mediană și p95 (pe execuție) + media ponderată cu noționalul (= USD / noțional) și sumele în USD."""
    v = g.dropna(subset=["intarziere_pb"])
    tot = v["intarziere_pb"] + v["executie_pb"]
    n_usd = float(v["notional_usd"].sum())
    return {"n": int(len(g)), "cu_pret_decizie": int(len(v)),
            "intarziere_pb_mediana": _q(v["intarziere_pb"], .5), "intarziere_pb_p95": _q(v["intarziere_pb"], .95),
            "executie_pb_mediana": _q(v["executie_pb"], .5), "executie_pb_p95": _q(v["executie_pb"], .95),
            "total_pb_mediana": _q(tot, .5), "total_pb_p95": _q(tot, .95),
            "total_pb_ponderat": round((float(v["intarziere_usd"].sum()) + float(v["executie_usd"].sum())) / n_usd * 1e4, 2) if n_usd > 0 else None,
            "intarziere_usd": round(float(v["intarziere_usd"].sum()), 2), "executie_usd": round(float(v["executie_usd"].sum()), 2),
            "comision_usd": round(float(g["comision_usd"].sum(skipna=True)), 2), "notional_usd": round(n_usd, 2)}


def raport(con, pana_la_ms: int | None = None, mod: str = "simulare", top: int = 8) -> dict:
    """Raportul pe conturi: total, pe fază, pe sesiune, pe instrument (primele `top` după costul în USD), acoperirea datelor,
    plus cantitatea rămasă neexecutată la firmă. Pe toate liniile: SIMULARE."""
    out = {"nota": NOTA, "formule": {"intarziere_pb": "sens × (mijloc_trimitere − pret_decizie) / pret_decizie × 1e4",
                                     "executie_pb": "sens × (pret_executie − mijloc_trimitere) / pret_decizie × 1e4"},
           "sesiuni_utc": {n: f"{a:02d}–{b:02d}" for a, b, n in SESIUNI}, "conturi": {}}
    parti = [x for x in (ordine_demo(con, mod, pana_la_ms), ordine_firma(con, pana_la_ms)) if len(x)]
    if not parti:
        return out
    d = pd.concat(parti, ignore_index=True)
    for cont, g in d.groupby("cont", sort=True):
        b = _bloc(g)
        b["acoperire_date_pct"] = round(b["cu_pret_decizie"] / b["n"] * 100, 1) if b["n"] else None
        b["surse_decizie"] = {k: int(v) for k, v in g["sursa_decizie"].value_counts().items()}
        b["pe_faza"] = {f: _bloc(gg) for f, gg in g.groupby("faza", sort=True)}
        b["pe_sesiune"] = {s: _bloc(gg) for s, gg in g.groupby("sesiune", sort=True)}
        cost = (g["intarziere_usd"].fillna(0) + g["executie_usd"].fillna(0)).groupby(g["simbol"]).sum().sort_values(ascending=False)
        b["pe_instrument"] = {s: _bloc(g[g["simbol"] == s]) for s in list(cost.index[:top])}
        lat = g["latenta_s"].dropna()
        b["latenta_s_mediana"] = round(float(lat.median()), 1) if len(lat) else None
        b["latenta_s_p95"] = round(float(lat.quantile(.95)), 1) if len(lat) else None
        out["conturi"][cont] = b
    if _tabel(con, "pm_ordine"):
        rest = {c: {"ordine": int(n), "ramase_contracte": float(r or 0.0), "nefinalizate": int(a or 0)} for c, n, r, a in con.execute(
            "SELECT cont, COUNT(*), SUM(ABS(cantitate - executat)), SUM(stare IN ('activ', 'partial')) FROM pm_ordine GROUP BY cont")}
        for c, v in rest.items():
            if c in out["conturi"]:
                out["conturi"][c]["cantitate_ramasa"] = v
    if DEMO in out["conturi"]:
        out["conturi"][DEMO]["cantitate_ramasa"] = {"ordine": out["conturi"][DEMO]["n"], "ramase_contracte": 0.0, "nefinalizate": 0,
                                                     "nota": "simularea demo umple integral la piață"}
    return out


def raport_store(store, mod: str = "simulare") -> dict:
    """Același raport pe `Store`-ul aplicației, citit sub blocajul lui (ca `Store.df`)."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return raport(store.conn, None, mod)
    citire = store.conexiune_citire() if hasattr(store, "conexiune_citire") else None
    if citire is not None:              # raportul doar citește: pe conexiunea de citire, fără să țină baza ocupată
        return raport(citire, None, mod)
    with lacat:
        return raport(store.conn, None, mod)


def text_scurt(r: dict) -> str:
    """Un rând: costul total median / p95 pe conturi (SIMULARE)."""
    parti = []
    for c, b in (r.get("conturi") or {}).items():
        if b.get("total_pb_mediana") is not None:
            parti.append(f"{c}: {b['total_pb_mediana']:+.1f} pb median, p95 {b['total_pb_p95']:+.1f} pb "
                         f"(întârziere {b['intarziere_pb_mediana']:+.1f}, execuție {b['executie_pb_mediana']:+.1f}; n {b['n']})")
    return "Costul execuției (simulat): " + "; ".join(parti) if parti else ""
