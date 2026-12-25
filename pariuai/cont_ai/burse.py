"""Exercițiul „două burse”: aceeași monedă sau acțiune, LONG la o bursă și SHORT la cealaltă (perpetue Kraken și OKX Europe), pentru diferența de finanțare. Regula e modulul înghețat al agentului FINANȚARE (perechi/doua_burse_modul.py).
Banii stau separat la fiecare bursă, cu marjă verificată în fiecare oră. Funcțiile de sus sunt pure și lucrează în serviciu; cele de jos aduc date publice în procesul alăturat."""
import json
import time
import urllib.request
from pathlib import Path

from .cont import DEPARTE
from .instrumente import baza, cost_imediat_pb, e_actiune
from .plan import mijloc, spread_pb
from .protocol import PROTOCOL
from .regula import P, ZI, numar

ID, Q = "doua_burse", PROTOCOL["parametri"]["doua_burse"]
OKX = "https://eea.okx.com/api/v5/"
SCHEMA = """
CREATE TABLE IF NOT EXISTS okx_zi (baza TEXT, zi INTEGER, usd REAL, PRIMARY KEY (baza, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS okx_fin (baza TEXT, ts INTEGER, rata REAL, PRIMARY KEY (baza, ts)) WITHOUT ROWID;
"""


def comune(cot) -> dict:
    """{moneda sau acțiunea: perpetuul Kraken} pentru ce are cotație la amândouă bursele"""
    return {baza(s): s for s in cot if s[:3] == "PF_" and "OX_" + baza(s) in cot}


# ---------- în serviciu: funcții pure ----------
def intrare(b, cot, la) -> dict:
    """Ce vede modulul din prezent: perechile deschise (cu semn: plus = LONG Kraken), spreadurile, volumele pe 24 de ore, ce se poate executa, ce stă departe"""
    r = {"deschise": {}, "oprit": bool((b or {}).get("memorie", {}).get("oprit")), "spread_kraken_pb": {}, "spread_okx_pb": {}, "volum24": {}, "executabil": {}, "pret_departat": {}, "harta": {}}
    for n, p in comune(cot).items():
        k, o = cot[p], cot["OX_" + n]; r["harta"][n] = p; r["spread_kraken_pb"][n], r["spread_okx_pb"][n] = spread_pb(k), spread_pb(o); r["volum24"][n] = min(k.get("volum24") or 0.0, o.get("volum24") or 0.0); r["executabil"][n] = not k.get("oprita") and not o.get("oprita") and abs(mijloc(o) / mijloc(k) - 1) <= DEPARTE      # la peste 3% distanță, contractele au alte unități sau acțiunea s-a împărțit: nu se deschide
    for n, (p, _) in (b or {}).get("perechi", {}).items():
        z = b["poz"].get(p)
        if z:
            r["harta"][n] = p; r["deschise"][n] = z["u"] * (mijloc(cot[p]) if p in cot else z["mediu"]) / P["baza"]; r["executabil"].setdefault(n, False)
            if n in b["departe"]:
                r["pret_departat"][n] = la * 1000 - b["departe"][n] >= 24 * 3.6e6
    return r


def carte(b, r, cot) -> tuple:
    """(cartea nouă, motivele pe instrument): același număr de unități la amândouă bursele, cu semne opuse, în aceeași clipă; fără una dintre cotații perechea rămâne cum e"""
    u, cost, per, motive, info = dict(b["u"]), {}, {}, {}, {}
    for n, p in r["harta"].items():
        x, t, v = "OX_" + n, r["perechi"].get(n), None
        if all(s in cot and not cot[s].get("oprita") for s in (p, x)):
            v = t["kraken"] * P["baza"] / mijloc(cot[p]) if t and t["actiune"] in ("deschide", "ajustează") else 0.0 if n in r["inchide"] else None
        for s, y in ((p, v), (x, -v)) if v is not None else ():
            if y != u.get(s, 0.0):
                cost[s] = abs(y - u.get(s, 0.0)) * mijloc(cot[s]) * cost_imediat_pb(s, spread_pb(cot[s])) / 1e4
            if y:
                u[s] = y
            else:
                u.pop(s, None)
        if x in u:
            per[n] = [p, x]; info[n] = {"diferenta_14z_an": (t or {}).get("diferenta_14z_an"), "actiune": (t or {}).get("actiune")}
        if x in b["u"] or x in u:
            sens = "LONG la Kraken și SHORT la OKX" if (u.get(p) or b["u"].get(p, 0.0)) > 0 else "SHORT la Kraken și LONG la OKX"; d = (t or {}).get("diferenta_14z_an")
            m = f"{n}: {r['inchide'][n]}." if n in r["inchide"] else f"{n}: {sens}, la fel de mari. Diferența de finanțare dintre burse a fost de {numar(100 * abs(d))}% pe an în ultimele 14 zile." if d is not None else None
            if m:
                motive[p] = motive[x] = m
    return {"u": u, "cost": cost, "perechi": per, "memorie": {"oprit": bool(r["oprit"]), "info": info, "nu_se_deschid": r.get("nu_se_deschid", {})}}, motive


def marje(pe_burse) -> dict:
    """{bursa: (marja în USD, cât e deschis, marja ca parte)}; la Kraken nu se numără banii din carte pe care exercițiul nu îi folosește"""
    o = {}
    for k in ("kraken", "okx"):
        _, d, v = pe_burse.get(k, (0.0, 0.0, 0.0)); m = v - (P["baza"] * (1 - Q["parte"]) if k == "kraken" else 0.0); o[k] = (m, d, m / d if d else None)
    return o


def verifica_marja(pe_burse) -> tuple:
    """La fiecare oră: ("mutare", din, în, suma) când o bursă are sub 20% marjă, ("inchide", motivul) când are sub 5%, altfel (None,)"""
    from .perechi.doua_burse_modul import mutare_bani
    m = marje(pe_burse); rele = [(x[2], k) for k, x in m.items() if x[2] is not None]
    if rele and min(rele)[0] < Q["lichidare"]:
        return "inchide", f"marja de la {'Kraken' if min(rele)[1] == 'kraken' else 'OKX'} a ajuns la {numar(100 * min(rele)[0])}%, iar bursa ar lichida pozițiile"
    x = mutare_bani(m["kraken"][0], m["okx"][0], m["kraken"][1], m["okx"][1], Q["mutare"]) if rele else None
    return ("mutare", *(("okx", "kraken") if x[0].startswith("OKX") else ("kraken", "okx")), round(x[1], 2)) if x and x[1] > 0 else (None,)


def frane(r, a, L, zi) -> dict:
    """Peste răspunsul modulului, după protocolul scris înainte de cifre: la acțiuni nicio pereche peste un dividend mare și nicio pereche nouă fără listă publică"""
    from .evenimente import dividend_mare
    per, inchide, nu = dict(r["perechi"]), dict(r["inchide"]), {}
    for n in list(per):
        if e_actiune(a["harta"][n]):
            tinuta, d = bool(a["deschise"].get(n)), dividend_mare(L.get(n), zi, P["pereche_neutra"])
            if d and (not tinuta or L.get(n)) and a["executabil"].get(n, True):
                per.pop(n); (inchide if tinuta else nu)[n] = d
    return {**r, "perechi": per, "inchide": inchide, "nu_se_deschid": nu, "harta": a["harta"]}


# ---------- în procesul separat: date publice ----------
def citeste_okx(cale):
    """Numai citire publică, fără cheie."""
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(urllib.request.Request(OKX + cale, headers={"User-Agent": "Mozilla/5.0"}), timeout=12) as r:
        d = json.loads(r.read(16 * 1024 * 1024))
    if str(d.get("code", "0")) != "0":
        raise ValueError(f"OKX: {str(d.get('msg'))[:80]}")
    return d["data"]


def din_tickere(randuri, la: float) -> dict:
    """{OX_…: cotația} din tickerele publice; numai contractele europene pe termen lung (X-Perp)"""
    from .cotatii import _nr
    o = {}
    for t in randuri:
        n, sep, _ = str(t.get("instId", "")).partition("-USD_UM_XPERP"); b, a = _nr(t.get("bidPx")), _nr(t.get("askPx"))
        if sep and b and a and 0 < b <= a:
            u, d, v = _nr(t.get("last")), _nr(t.get("open24h")), _nr(t.get("volCcy24h")); o["OX_" + n] = {"bid": b, "ask": a if a > b else b * (1 + 1e-9), "bid_n": None, "ask_n": None, "ultim": u, "ts_tranzactie": None, "ts": la, "rata": None, "zi_pct": 100 * (u / d - 1) if u and d else None, "volum24": v * u if v is not None and u else None, "oprita": False}
    return o


def aduce(c, zi, a, pana_la, okx=citeste_okx, dormi=time.sleep, ceas=time.time) -> tuple:
    """Pentru ce e deschis sau destul de lichid azi: contractul, volumul zilnic și finanțarea realizată OKX. Întoarce ({baza: contractul}, {baza: motivul})."""
    from .date import PreaTarziu
    c.executescript(SCHEMA); X = {x["ctValCcy"]: x for x in okx("public/instruments?instType=FUTURES") if x.get("ruleType") == "xperp" and x.get("state") == "live"}; lipsa = {}
    cer = [n for n in sorted(a["harta"]) if n in X and (a["deschise"].get(n) or a["volum24"].get(n, 0.0) >= Q["volum24_min"] and max(a["spread_kraken_pb"].get(n, 1e9), a["spread_okx_pb"].get(n, 1e9)) <= Q["spread_max_pb"])]
    for n in cer:
        if ceas() >= pana_la:
            raise PreaTarziu(f"două burse: s-a ajuns la {n}")
        try:
            i = X[n]["instId"]
            if not c.execute("SELECT 1 FROM okx_zi WHERE baza = ? AND zi = ?", (n, zi - 1)).fetchone():
                L = okx(f"market/candles?instId={i}&bar=1Dutc&limit=60"); dormi(.25)
                with c:
                    c.executemany("INSERT OR REPLACE INTO okx_zi VALUES (?,?,?)", [(n, int(q[0]) // 86_400_000, float(q[7])) for q in L if int(q[0]) // 86_400_000 < zi])
            L = okx(f"public/funding-rate-history?instId={i}&limit=100"); dormi(.25)
            with c:
                c.executemany("INSERT OR REPLACE INTO okx_fin VALUES (?,?,?)", [(n, int(q["fundingTime"]), float(q["realizedRate"])) for q in L if q.get("realizedRate") not in (None, "")])
        except PreaTarziu:
            raise
        except Exception as ex:  # noqa: BLE001 — un contract fără date nu se deschide; cele deschise se închid numai dacă modulul o cere
            lipsa[n] = f"{type(ex).__name__}: {ex}"[:100]; dormi(.5)
    return {n: X[n] for n in cer}, lipsa


def calcul(c, zi, a, X, fin_kraken, volum_kraken, prima_kraken) -> dict:
    """Răspunsul modulului înghețat. fin_kraken, volum_kraken = {baza: {zi: valoare}}; prima_kraken = {baza: prima zi cu bară}"""
    import pandas as pd
    from .perechi import doua_burse_modul as M
    zz = lambda d: pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(d)); B = sorted(X); idx = pd.date_range(zz(zi - 31), periods=31); tab = lambda F: pd.DataFrame({n: pd.Series({zz(d): v for d, v in F.get(n, {}).items()}, dtype="float64").reindex(idx) for n in B}, index=idx)
    fo, vo = {}, {}
    for n in B:
        s = M.finantare_okx_pe_zi({"data": [{"fundingTime": t, "realizedRate": r} for t, r in c.execute("SELECT ts, rata FROM okx_fin WHERE baza = ? AND ts > ? ORDER BY ts", (n, (zi - 33) * 86_400_000))]}); fo[n] = {int(t.timestamp()) // ZI: float(v) for t, v in s.items()}
        vo[n] = dict(c.execute("SELECT zi, usd FROM okx_zi WHERE baza = ? AND zi >= ? AND zi < ?", (n, zi - 31, zi)).fetchall())
    d = {"fin_kraken": tab(fin_kraken), "fin_okx": tab(fo), "volum_kraken_usd": tab(volum_kraken), "volum_okx_usd": tab(vo), "zile_listate": {n: min(zi - int(X[n]["listTime"]) // 86_400_000, zi - prima_kraken.get(n, zi)) for n in B},
         **{k: a[k] for k in ("spread_kraken_pb", "spread_okx_pb", "deschise", "oprit", "pret_departat", "executabil")}}
    r = M.tinte(d, zz(zi)); plati = {n: c.execute("SELECT ts, rata FROM okx_fin WHERE baza = ? AND ts > ? ORDER BY ts", (n, (zi - 5) * 86_400_000)).fetchall() for n in a["deschise"]}
    return {**r, "plati_okx": {n: [list(q) for q in L] for n, L in plati.items()}}


# ---------- plasa adâncă: numai citire ----------
def plasa(data_dir, acum) -> dict | None:
    """Starea exercițiului „Plasa adâncă”, scrisă de procesul ei (date/plasa/stare.json); None = nu a pornit niciodată"""
    try:
        x = json.loads((Path(data_dir) / "plasa" / "stare.json").read_text(encoding="utf-8"))
        return {"net_total": float(x["cont"]["net_total"]), "net_azi": x["cont"].get("net_azi"), "zile": x.get("zile_de_la_pornire"), "pornit_la": x.get("pornit_la"), "verdict_la": x.get("verdict_final_la"), "verdict": (x.get("verdict") or {}).get("text"), "text": str(x.get("text") or ""), "stare": str(x.get("stare")), "capital": float(x.get("capital_usd") or 0), "scris_la": float(x["scris_la"]), "vechi": acum - float(x["scris_la"]) > 900}
    except (OSError, ValueError, KeyError, TypeError):
        return None
