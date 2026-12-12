"""[CONT] S2 (mandatul 06 §3 P0; mandatul 09 C „verifică fundingul IOTX/NATGAS/ZIG înainte de a folosi aceste sume ca
dovadă de avantaj”): fundingul conturilor firmei (`pm_*`) recalculat din sursa OFICIALĂ Kraken și reconciliat cu orele
deținute. Numai citire; SIMULARE; nu schimbă nicio decizie, ordin, mărime sau sumă din registre.

Sursa oficială: `st_funding_oficial` (scrisă de `company/statie.py` din `historical-funding-rates`, publică, fără chei).
Kraken (support.mtf.kraken.com, articolul 360008643453): rata ABSOLUTĂ = suma primită de o poziție SHORT de o unitate de
contract ținută o oră (bună pentru registru); rata RELATIVĂ = absoluta împărțită la prețul spot de la calculul ratei
(valoarea afișată în procente). La perpetuele liniare PF_ o unitate de contract = o unitate din activ, deci fluxul exact
al orei L este  −cantitate × absoluta(L) × fracțiunea de oră  (+ = încasat; rata pozitivă o plătește LONG-ul).

Eticheta orei (studiul r20/r21, `contabilitate_finantare`): rata perioadei [L, L + 1 h) e publicată la L și poartă
eticheta L, în istoric ca și în tabela `funding` a aplicației. O poziție ținută în [L, L + 1 h) se decontează la L + 1 h
cu rata L. Pozițiile firmei se schimbă numai la barele procesate (execuțiile au ts = bara), deci cantitatea orei L este
suma execuțiilor cu ts ≤ L.

Ce dă `raport`: pe cont și instrument (implicit IOTX / NATGAS / ZIG):
  • orele deținute (din execuții) față de orele decontate în `pm_jurnal` (tip „finantare”);
  • suma aplicației, suma oficială exactă (absoluta), suma oficială din relativa × mijlocul barei de decontare,
    suma aplicației refăcută cu eticheta corectă (rata L pentru ora [L, L + 1 h)) — de aici descompunerea diferenței
    în „eticheta orei” și „sursa ratei / prețul”;
  • ratele extreme: câte ore depășesc ±0,50 %/h (limita din `statie.PLAFON_KRAKEN`) în aplicație și în sursa oficială;
  • verdictul: „confirmat” (abatere ≤ 2 % din suma oficială sau ≤ 0,01 USD), „corectat” (folosește suma oficială ca
    dovadă), „incomplet” (ore deținute fără rata oficială)."""
from __future__ import annotations

import time

VERSIUNE = "fin-ofic-1"
H = 3_600_000
SUSPECTE = ("IOTX/USD:USD", "NATGAS/USD:USD", "ZIG/USD:USD")
PLAFON = 0.005                  # ±0,50 % pe oră, ca `company.statie.PLAFON_KRAKEN`
TOLERANTA = 0.02                # 2 % din suma oficială
EPS = 1e-9
NOTA = ("SIMULARE: conturile firmei (pm_*) sunt conturi-umbră. Suma oficială exactă = −cantitate × rata absolută Kraken "
        "a orei (USD pe unitate de contract), eticheta L pentru ora [L, L + 1 h).")


def _exista(con, tabela) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (tabela,)).fetchone() is not None


def drum(con, cont: str, symbol: str) -> list:
    """[(ts, cantitatea după execuțiile de la ts)] în ordinea timpului (execuțiile aceleiași bare cumulate)."""
    out, q = [], 0.0
    for ts, dq in con.execute("SELECT ts, SUM(cantitate) FROM pm_executii WHERE cont = ? AND symbol = ? GROUP BY ts ORDER BY ts",
                              (cont, symbol)):
        q += float(dq or 0.0)
        out.append((int(ts), q))
    return out


def ore_detinute(drum_: list, pana_la: int) -> list:
    """[(L, fracțiunea, cantitatea)] pentru fiecare perioadă orară [L, L + 1 h) dinainte de `pana_la` în care poziția e
    nenulă. Cantitatea se schimbă numai la ts-urile execuțiilor."""
    out = []
    for i, (t0, q) in enumerate(drum_):
        t1 = drum_[i + 1][0] if i + 1 < len(drum_) else int(pana_la)
        t1 = min(t1, int(pana_la))
        if abs(q) <= EPS or t1 <= t0:
            continue
        t = t0
        while t < t1:
            L = (t // H) * H
            b = min(L + H, t1)
            out.append((L, (b - t) / H, q))
            t = b
    return out


def _mijloc(con, symbol, ts, cache):
    k = (symbol, ts)
    if k not in cache:
        r = con.execute("SELECT bid, ask FROM spread_istoric WHERE symbol = ? AND ts <= ? AND bid > 0 AND ask >= bid "
                        "ORDER BY ts DESC LIMIT 1", (symbol, int(ts))).fetchone() if _exista(con, "spread_istoric") else None
        cache[k] = (r[0] + r[1]) / 2 if r else None
    return cache[k]


def _instrument(con, cont, symbol, pana_la, cache) -> dict:
    ore = ore_detinute(drum(con, cont, symbol), pana_la)
    app = {int(t): float(s or 0.0) for t, s in con.execute(
        "SELECT ts, SUM(suma_usd) FROM pm_jurnal WHERE cont = ? AND symbol = ? AND tip = 'finantare' GROUP BY ts", (cont, symbol))}
    ofi = {int(t): (a, r) for t, a, r in con.execute("SELECT ts, absolut, relativ FROM st_funding_oficial WHERE symbol = ?", (symbol,))} \
        if _exista(con, "st_funding_oficial") else {}
    fun = {int(t): r for t, r in con.execute("SELECT ts, rate FROM funding WHERE symbol = ?", (symbol,))} if _exista(con, "funding") else {}
    d = {"ore_detinute": 0.0, "ore_decontate": len(app), "ore_detinute_nedecontate": 0, "ore_decontate_nedetinute": 0,
         "app_usd": sum(app.values()), "oficial_exact_usd": 0.0, "oficial_relativ_usd": 0.0, "app_eticheta_corecta_usd": 0.0,
         "ore_fara_oficial": 0, "ore_fara_rata_app": 0, "ore_peste_plafon_app": 0, "ore_peste_plafon_oficial": 0,
         "max_rata_app_pct": None, "max_rata_oficial_pct": None, "app_pe_orele_oficiale_usd": 0.0}
    detinute_dec = set()
    mx_a = mx_o = 0.0
    for L, fr, q in ore:
        d["ore_detinute"] += fr
        dec = L + H                                   # decontarea orei [L, L + 1 h)
        if dec in app:
            detinute_dec.add(dec)
        else:
            d["ore_detinute_nedecontate"] += 1
        m = _mijloc(con, symbol, dec, cache)
        o = ofi.get(L)
        if o is None or o[0] is None:
            d["ore_fara_oficial"] += 1
        else:
            d["oficial_exact_usd"] += -q * float(o[0]) * fr
            if m:
                d["oficial_relativ_usd"] += -q * float(o[1]) * m * fr
            d["app_pe_orele_oficiale_usd"] += app.get(dec, 0.0)
            mx_o = max(mx_o, abs(float(o[1])))
            d["ore_peste_plafon_oficial"] += int(abs(float(o[1])) > PLAFON * 1.001)
        r = fun.get(L)
        if r is None:
            d["ore_fara_rata_app"] += 1
        elif m:
            d["app_eticheta_corecta_usd"] += -q * float(r) * m * fr
        ra = fun.get(dec)                              # rata pe care o aplica regula veche la decontare (eticheta dec)
        if ra is not None:
            mx_a = max(mx_a, abs(float(ra)))
            d["ore_peste_plafon_app"] += int(abs(float(ra)) > PLAFON * 1.001)
    d["ore_decontate_nedetinute"] = sum(1 for t, s in app.items() if t not in detinute_dec and abs(s) > 1e-9)
    d["max_rata_app_pct"] = round(mx_a * 100, 4) if ore else None
    d["max_rata_oficial_pct"] = round(mx_o * 100, 4) if ore else None
    ref = d["oficial_exact_usd"]
    d["abatere_usd"] = d["app_usd"] - ref
    d["abatere_pct"] = None if abs(ref) < 1e-9 else d["abatere_usd"] / abs(ref) * 100
    d["din_eticheta_usd"] = d["app_usd"] - d["app_eticheta_corecta_usd"]
    d["din_sursa_ratei_usd"] = d["app_eticheta_corecta_usd"] - ref
    if not ore:
        d["verdict"] = "fără poziții"
    elif d["ore_fara_oficial"]:
        d["verdict"] = "incomplet"
    elif abs(d["abatere_usd"]) <= max(0.01, TOLERANTA * abs(ref)):
        d["verdict"] = "confirmat"
    else:
        d["verdict"] = "corectat"
    d["suma_de_folosit_usd"] = ref if d["verdict"] == "corectat" else d["app_usd"]
    for k, v in list(d.items()):
        if isinstance(v, float):
            d[k] = round(v, 4)
    return d


def raport(con, conturi=None, simboluri=SUSPECTE, acum_ms=None) -> dict:
    """Raportul S2 pe conturile firmei. `pana_la` pe cont = ultima bară decontată (ultima decizie din `pm_decizii`)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    out = {"versiune": VERSIUNE, "as_of": acum, "nota": NOTA, "plafon_pe_ora_pct": PLAFON * 100, "toleranta_pct": TOLERANTA * 100,
           "conturi": {}, "total": {}}
    if not all(_exista(con, t) for t in ("pm_executii", "pm_jurnal", "pm_decizii")):
        out["mesaj"] = "Conturile firmei nu există încă."
        return out
    if not _exista(con, "st_funding_oficial"):
        out["mesaj"] = "Sursa oficială (st_funding_oficial) nu există încă: stația n-a citit fundingul oficial."
    if conturi is None:
        conturi = [r[0] for r in con.execute("SELECT DISTINCT cont FROM pm_jurnal WHERE tip = 'capital_initial' ORDER BY 1")]
    cache = {}
    tot = {"app_usd": 0.0, "oficial_exact_usd": 0.0, "abatere_usd": 0.0, "din_eticheta_usd": 0.0, "din_sursa_ratei_usd": 0.0,
           "ore_detinute": 0.0, "ore_detinute_nedecontate": 0, "ore_fara_oficial": 0}
    for c in conturi:
        pana = con.execute("SELECT MAX(ts) FROM pm_decizii WHERE cont = ?", (c,)).fetchone()[0]
        if pana is None:
            continue
        fin_cont = con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM pm_jurnal WHERE cont = ? AND tip = 'finantare'", (c,)).fetchone()[0]
        bloc = {"pana_la": int(pana), "finantare_totala_usd": round(fin_cont, 4), "instrumente": {}}
        if _exista(con, "st_funding_oficial"):
            for s in simboluri:
                d = _instrument(con, c, s, int(pana), cache)
                if d["verdict"] == "fără poziții":
                    continue
                bloc["instrumente"][s] = d
                for k in tot:
                    tot[k] += d[k]
        sus = sum(d["app_usd"] for d in bloc["instrumente"].values())
        bloc["pondere_suspecte_pct"] = None if abs(fin_cont) < 1e-9 else round(sus / fin_cont * 100, 1)
        out["conturi"][c] = bloc
    out["total"] = {k: round(v, 4) for k, v in tot.items()}
    vs = [d["verdict"] for b in out["conturi"].values() for d in b["instrumente"].values()]
    out["verdict"] = ("incomplet" if "incomplet" in vs else "corectat" if "corectat" in vs else "confirmat" if vs else "fără poziții")
    return out


def raport_store(store, **kw) -> dict:
    """Același raport pe `Store`-ul aplicației, citit sub blocajul lui."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return raport(store.conn, **kw)
    citire = store.conexiune_citire() if hasattr(store, "conexiune_citire") else None
    if citire is not None:              # raportul doar citește: pe conexiunea de citire, fără să țină baza ocupată
        return raport(citire, **kw)
    with lacat:
        return raport(store.conn, **kw)


def text_scurt(r: dict) -> str:
    parti = []
    for c, b in (r.get("conturi") or {}).items():
        for s, d in b["instrumente"].items():
            parti.append(f"{c} {s.split('/')[0]}: aplicația {d['app_usd']:+.2f}, oficial {d['oficial_exact_usd']:+.2f} USD "
                         f"({d['verdict']}; ore {d['ore_detinute']:.0f} deținute / {d['ore_decontate']} decontate)")
    return "; ".join(parti) or "Fundingul oficial: nimic de comparat."
