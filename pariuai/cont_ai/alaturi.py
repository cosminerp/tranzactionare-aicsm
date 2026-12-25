"""Exercițiile alăturate contului: perechea neutră pe acțiuni (LONG spot xStock + SHORT perpetuul aceleiași acțiuni, Kraken) și cele două burse (burse.py). Nu ating contul: nici ordine, nici mărimi, nici decizia zilnică.
Procesul separat (python -m pariuai.cont_ai.alaturi <intrare.json> <iesire.json>) pornește o dată pe zi, după ce alegerea contului e scrisă și ordinele ei s-au terminat; aduce date publice și cheamă modulele înghețate ale autorilor (perechi/).
Coduri de ieșire: 0 gata, 3 fereastra orei s-a terminat (se reia la ora următoare), 1 eroare. Restul funcțiilor sunt pure și lucrează în serviciu."""
import json
import sqlite3
import sys
import time
from contextlib import closing
from pathlib import Path

from .instrumente import baza, cost_imediat_pb, e_actiune
from .plan import mijloc, spread_pb
from .protocol import PROTOCOL
from .regula import P, ZI, numar

NEUTRU, Q = "pereche_neutra", PROTOCOL["parametri"]["pereche_neutra"]
SCHEMA = """
CREATE TABLE IF NOT EXISTS spot (sim TEXT, zi INTEGER, usd REAL, PRIMARY KEY (sim, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS fin_zi (sim TEXT, zi INTEGER, rel REAL, PRIMARY KEY (sim, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS fin_ora (sim TEXT, ora INTEGER, rel REAL, PRIMARY KEY (sim, ora)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS fin_cerut (sim TEXT PRIMARY KEY, zi INTEGER);
"""


def perechile() -> dict:
    """{PF_…: XS_…}"""
    from .perechi.neutru_actiuni import PERECHI
    return {p: "XS_" + x for p, x in PERECHI.items()}


def _pct(x): return f"{numar(100 * x)}%"


# ---------- în serviciu: funcții pure ----------
def intrare_neutru(b, cot, la, oprite=()) -> dict:
    """Ce vede modulul din prezent: perechile deschise, spreadurile, dacă spotul se tranzacționează, cât de departe stau laturile. O pereche fără amândouă cotațiile, suspendată sau înghețată nu se atinge."""
    r = {"deschise": {}, "oprit": bool((b or {}).get("memorie", {}).get("oprit")), "spread_spot_pb": {}, "spread_perp_pb": {}, "spot_deschis": {}, "baza": {}, "baza_ore": {}}; u = (b or {}).get("u", {})
    for p, x in perechile().items():
        a, s = cot.get(p), cot.get(x); r["spot_deschis"][p] = bool(a and s and not a.get("oprita") and not s.get("oprita") and p not in oprite and x not in oprite)
        if s:
            r["spread_spot_pb"][p] = spread_pb(s)
        if a:
            r["spread_perp_pb"][p] = spread_pb(a)
        if a and s:
            r["baza"][p] = mijloc(a) / mijloc(s) - 1
        if u.get(x):
            r["deschise"][p] = u[x] * (mijloc(s) if s else b["poz"][x]["mediu"]) / P["baza"]
            if p in b["departe"]:
                r["baza_ore"][p] = (la * 1000 - b["departe"][p]) / 3.6e6
    return r


def carte_neutru(b, r, cot) -> tuple:
    """(cartea nouă, motivele pe instrument) din răspunsul modulului: același număr de unități pe amândouă laturile, în aceeași clipă, la costul ordinului imediat; altfel perechea rămâne cum e."""
    u, cost, per, motive, info = dict(b["u"]), {}, {}, {}, {}
    for p, x in perechile().items():
        t, n = r["perechi"].get(p), None                       # n = unitățile noi; None = laturile rămân cum sunt
        if all(s in cot and not cot[s].get("oprita") for s in (p, x)):
            n = t["long_spot"] * P["baza"] / mijloc(cot[x]) if t and t["actiune"] in ("deschide", "ajustează") else 0.0 if p in r["inchide"] else None
        for s, v in ((x, n), (p, -n)) if n is not None else ():
            if v != u.get(s, 0.0):
                cost[s] = abs(v - u.get(s, 0.0)) * mijloc(cot[s]) * cost_imediat_pb(s, spread_pb(cot[s])) / 1e4
            if v:
                u[s] = v
            else:
                u.pop(s, None)
        if x in u:
            per[p], f = [x, p], t or {}; info[p] = {"fin_30z_an": f.get("fin_30z_an") if f.get("fin_30z_an") is not None else r.get("fin_30z", {}).get(p), "fin_14z_an": f.get("fin_14z_an"), "actiune": f.get("actiune")}
        if x in b["u"] or x in u:
            m = f"{baza(p)}: {r['inchide'][p]}." if p in r["inchide"] else f"{baza(p)}: finanțarea perpetuului a plătit {_pct(t['fin_30z_an'])} pe an în ultimele 30 de zile. LONG acțiunea și SHORT perpetuul, la fel de mari: prețul nu contează." if t and t.get("fin_30z_an") is not None else None
            if m:
                motive[x] = motive[p] = m
    return {"u": u, "cost": cost, "perechi": per, "memorie": {"oprit": bool(r["oprit"]), "info": info, "nu_se_deschid": {baza(p): m for p, m in r.get("nu_se_deschid", {}).items()}}}, motive


def masuri_neutru(cot) -> dict:
    """La cererea judecătorului, zilnic, din aceeași clipă, pentru toate perechile: baza (perpetuu față de spot) și cele două spreaduri, în puncte de bază"""
    return {baza(p): [round(1e4 * (mijloc(cot[p]) / mijloc(cot[x]) - 1), 1), round(spread_pb(cot[x]), 1), round(spread_pb(cot[p]), 1)] for p, x in perechile().items() if p in cot and x in cot}


def frane(r, a, L, zi) -> dict:
    """Regulile adăugate după verdictul judecătorului, notate ca hotărâte după cifre (adaosul la protocol din 25.12.2026), peste răspunsul modulului. Numai închid sau interzic, nu măresc nimic:
    media finanțării pe 30 de zile a perechilor deschise sub 10% pe an = se închid toate; nicio pereche nouă sub 10%; nicio pereche peste un dividend de peste 1% din preț; nicio pereche nouă pe o acțiune fără listă publică."""
    from .evenimente import dividend_mare
    per, inchide, nu, f = dict(r["perechi"]), dict(r["inchide"]), {}, r["fin_30z"]; desc = [p for p in a["deschise"] if f.get(p) is not None]; m = sum(f[p] for p in desc) / len(desc) if desc else None; slab = m is not None and m < Q["finantare_min"]
    for p in list(per):
        tinuta, d = bool(a["deschise"].get(p)), dividend_mare(L.get(baza(p)), zi, Q)
        ce = f"finanțarea medie pe 30 de zile a perechilor deschise e {_pct(m)} pe an, sub {_pct(Q['finantare_min'])}" if slab else d if d and (not tinuta or L.get(baza(p))) else f"finanțarea pe 30 de zile e {_pct(f[p])} pe an, sub {_pct(Q['finantare_min'])}" if not tinuta and (f.get(p) or 0.0) < Q["finantare_min"] else None
        if ce and a["spot_deschis"].get(p, True):              # cu spotul închis perechea nu se poate atinge; se închide la prima zi cu piață
            per.pop(p); (inchide if tinuta else nu)[p] = ce
    return {**r, "perechi": per, "inchide": inchide, "nu_se_deschid": nu, "oprit": bool(r["oprit"] or slab), "capital_folosit": sum(t["long_spot"] * (1 + Q["marja"]) for t in per.values())}


# ---------- în procesul separat: date publice ----------
def _http(cale):
    from ..kraken_public_m31 import FUT, SPOT, citeste
    return citeste((SPOT if cale.startswith("OHLC") else FUT) + cale)[0]


def deschide(db, asteapta=30):
    c = sqlite3.connect(str(db), timeout=asteapta); c.executescript(SCHEMA)
    return closing(c)


def noteaza_rate(db, ora, rate):
    """Rata relativă a orei, pentru toate perpetuele Kraken, din cotația pe care contul o citește oricum; altfel ar trebui cerute zilnic istorice întregi, zeci de MB"""
    with deschide(db, 3) as c, c:
        c.executemany("INSERT OR IGNORE INTO fin_ora VALUES (?,?,?)", [(s, int(ora), float(x)) for s, x in rate.items()])


def finantare_zile(c, sim, zi, n, pana_la, http, dormi, ceas) -> dict:
    """Umple finanțarea ultimelor n zile încheiate: întâi din ratele notate în fiecare oră (cel puțin 20 pe zi), apoi din istoricul public, numai la piețele cărora le lipsesc zile. Întoarce {PF_…: motivul}."""
    from .date import PAUZA_S, PreaTarziu
    from .perechi import neutru_actiuni as N
    lipsa = {}
    with c:
        c.execute("INSERT OR IGNORE INTO fin_zi SELECT sim, ora / 24, SUM(rel) FROM fin_ora WHERE ora >= ? AND ora < ? GROUP BY sim, ora / 24 HAVING COUNT(*) >= 20", ((zi - 40) * 24, zi * 24)); c.execute("DELETE FROM fin_ora WHERE ora < ?", ((zi - 45) * 24,))
    for p in sim:
        are = {z for (z,) in c.execute("SELECT zi FROM fin_zi WHERE sim = ? AND zi >= ?", (p, zi - n))}; r = c.execute("SELECT zi FROM fin_cerut WHERE sim = ?", (p,)).fetchone()
        if not [z for z in range(zi - n, zi) if z not in are and z >= (r[0] if r else 0)]:
            continue
        if ceas() >= pana_la:
            raise PreaTarziu(f"finanțarea: s-a ajuns la {p}")
        try:
            f = N.finantare_pe_zi({p: http(f"historical-funding-rates?symbol={p}")["rates"]})[p].dropna()
            with c:
                c.executemany("INSERT OR REPLACE INTO fin_zi VALUES (?,?,?)", [(p, int(t.timestamp()) // ZI, float(v)) for t, v in f.items() if zi - 60 <= int(t.timestamp()) // ZI < zi]); c.execute("INSERT OR REPLACE INTO fin_cerut VALUES (?,?)", (p, zi))
        except Exception as ex:  # noqa: BLE001 — o piață fără finanțare nu se deschide; celelalte merg
            lipsa[p] = f"finanțarea: {type(ex).__name__}"
        dormi(PAUZA_S)
    return lipsa


def aduce_neutru(db, zi, deschise, pana_la, http=_http, kraken=None, dormi=time.sleep, ceas=time.time) -> dict:
    """Ultimele 30 de zile încheiate pentru perechi: volumul perpetuului și al spotului, apoi finanțarea zilnică, numai la cele destul de lichide sau deschise. Întoarce {PF_…: motivul} pentru cele fără date."""
    from . import date as D
    from .perechi import neutru_actiuni as N
    per, lipsa = perechile(), {}

    def timp(s):
        if ceas() >= pana_la:
            raise D.PreaTarziu(f"perechea neutră: s-a ajuns la {s}")
    for p in per:                                              # bara zilnică a perpetuului; una câte una, ca o piață fără răspuns să nu le oprească pe celelalte
        timp(p)
        try:
            D.lumanari(db, zi, [p], pana_la, kraken or D._kraken, dormi, ceas)
        except RuntimeError:
            lipsa[p] = "perpetuul nu are bara de ieri"
    with deschide(db) as c:
        for p, x in per.items():
            if c.execute("SELECT 1 FROM spot WHERE sim = ? AND zi = ?", (x, zi - 1)).fetchone():
                continue
            timp(x)
            try:
                r = http(f"OHLC?pair={x[3:]}&interval=1440&asset_class=tokenized_asset")["result"]; L = next(v for k, v in r.items() if k != "last")
                with c:
                    c.executemany("INSERT OR REPLACE INTO spot VALUES (?,?,?)", [(x, int(q[0]) // ZI, float(q[6]) * float(q[4])) for q in L if zi - 60 <= int(q[0]) // ZI < zi])
            except Exception as ex:  # noqa: BLE001 — o pereche fără date nu se deschide; cele deschise așteaptă
                lipsa[p] = f"spotul: {type(ex).__name__}"
            dormi(D.PAUZA_S)
        vol = {p: sorted([u for (u,) in c.execute("SELECT usd FROM spot WHERE sim = ? AND zi >= ? AND zi < ?", (x, zi - 30, zi))] + [0.0] * 30)[-30:] for p, x in per.items()}
        lipsa.update(finantare_zile(c, [p for p in per if p in deschise or sum(vol[p][14:16]) / 2 >= N.VOL_SPOT_MIN], zi, N.ZILE_MEDIE, pana_la, http, dormi, ceas))
    return lipsa


def calcul_neutru(db, zi, a) -> dict:
    """Răspunsul modulului înghețat, din datele strânse și din prezentul trimis de serviciu"""
    import pandas as pd
    from .perechi import neutru_actiuni as N
    z = pd.Timestamp("1970-01-01") + pd.Timedelta(days=zi); per = perechile(); idx = pd.date_range(z - pd.Timedelta(days=31), periods=31)

    def tabel(sql, nume):
        o = pd.DataFrame(index=idx, columns=list(N.PERECHI), dtype="float64")
        with deschide(db) as c:
            for s, d, v in c.execute(sql, (zi - 31, zi)):
                if s in nume:
                    o.at[pd.Timestamp("1970-01-01") + pd.Timedelta(days=d), nume[s]] = v
        return o
    from . import date as D
    with D.deschide(db):
        pass
    d = {"finantare": tabel("SELECT sim, zi, rel FROM fin_zi WHERE zi >= ? AND zi < ?", {p: p for p in per}), "volum_spot_usd": tabel("SELECT sim, zi, usd FROM spot WHERE zi >= ? AND zi < ?", {x: p for p, x in per.items()}),
         "volum_perp_usd": tabel("SELECT sim, zi, usd FROM bare WHERE zi >= ? AND zi < ?", {p: p for p in per}), "parte_capital": Q["parte_capital"], "plafon": Q["plafon"], "marja": Q["marja"], "fel": "imediat", **a}
    f = d["finantare"].reindex(pd.date_range(z - pd.Timedelta(days=N.ZILE_MEDIE), periods=N.ZILE_MEDIE)); m = (f.mean() * 365).where(f.notna().all())
    return {**N.tinte(d, z), "fin_30z": {p: float(v) for p, v in m.items() if v == v}}


def lucreaza_burse(a, http, kraken, yahoo, okx, dormi, ceas) -> tuple:
    """(răspunsul modulului cu regulile din protocol, piețele fără date). Volumele Kraken vin din lumânările deja aduse de cont; numai ce nu are contul se cere aici."""
    from . import burse as B, date as D, evenimente as V
    x, zi, vol, prima = a[B.ID], a["zi"], {}, {}
    with D.deschide(a["db"]):
        pass
    with deschide(a["db"]) as c:
        X, lipsa = B.aduce(c, zi, x, a["pana_la"], okx or B.citeste_okx, dormi, ceas); lipsa.update({k: v for k, v in finantare_zile(c, [x["harta"][n] for n in X], zi, 14, a["pana_la"], http, dormi, ceas).items()})
        for n in X:
            for db in (a["piete"], a["db"]):
                try:                                           # numai citire: baza contului nu se atinge și nu se creează de aici
                    with closing(sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=30)) as k:
                        L = dict(k.execute("SELECT zi, usd FROM bare WHERE sim = ? AND zi >= ? AND zi < ?", (x["harta"][n], zi - 31, zi)).fetchall()); z0 = k.execute("SELECT MIN(zi) FROM bare WHERE sim = ?", (x["harta"][n],)).fetchone()[0]
                except sqlite3.Error:
                    L, z0 = {}, None
                if zi - 1 not in L and db == a["db"]:
                    try:
                        D.lumanari(db, zi, [x["harta"][n]], a["pana_la"], kraken or D._kraken, dormi, ceas)
                        L = dict(c.execute("SELECT zi, usd FROM bare WHERE sim = ? AND zi >= ? AND zi < ?", (x["harta"][n], zi - 31, zi)).fetchall()); z0 = c.execute("SELECT MIN(zi) FROM bare WHERE sim = ?", (x["harta"][n],)).fetchone()[0]
                    except RuntimeError:
                        lipsa[n] = "perpetuul Kraken nu are bara de ieri"
                if zi - 1 in L:
                    vol[n], prima[n] = L, z0
                    break
        F = {n: dict(c.execute("SELECT zi, rel FROM fin_zi WHERE sim = ? AND zi >= ? AND zi < ?", (x["harta"][n], zi - 31, zi)).fetchall()) for n in X}; r = B.calcul(c, zi, x, X, F, vol, prima)
    L = V.lista(a["dosar"]); de_citit = [n for n, t in r["perechi"].items() if t["actiune"] == "deschide" and e_actiune(x["harta"][n]) and ceas() - L.get(n, {}).get("la", 0) > 3 * ZI]
    if de_citit:
        V.aduce(a["dosar"], de_citit, *([yahoo] if yahoo else []), dormi=dormi, ceas=ceas, pana_la=a["pana_la"])
    return B.frane(r, x, V.lista(a["dosar"]), zi), lipsa


def lucreaza(a, http=_http, kraken=None, yahoo=None, dormi=time.sleep, ceas=time.time, okx=None) -> dict:
    from . import evenimente as V
    from .burse import ID as BURSE
    from .date import PreaTarziu
    r = {"zi": a["zi"], "surse": {}, "lipsa": {}}
    if a["actiuni"]:                                           # întâi evenimentele: o împărțire nescrisă strică tot restul
        r["lipsa_evenimente"] = V.aduce(a["dosar"], a["actiuni"], *([yahoo] if yahoo else []), dormi=dormi, ceas=ceas, pana_la=a["pana_la"])
    if a.get(NEUTRU) is not None:
        try:
            r["lipsa"][NEUTRU] = aduce_neutru(a["db"], a["zi"], a[NEUTRU]["deschise"], a["pana_la"], http, kraken, dormi, ceas); x = calcul_neutru(a["db"], a["zi"], a[NEUTRU])
            L = V.lista(a["dosar"]); de_citit = [baza(p) for p, t in x["perechi"].items() if t["actiune"] == "deschide" and ceas() - L.get(baza(p), {}).get("la", 0) > 3 * ZI]      # o pereche nouă se deschide numai cu lista citită
            if de_citit:
                r["lipsa_evenimente"] = {**r.get("lipsa_evenimente", {}), **V.aduce(a["dosar"], de_citit, *([yahoo] if yahoo else []), dormi=dormi, ceas=ceas, pana_la=a["pana_la"])}
            r["surse"][NEUTRU] = frane(x, a[NEUTRU], V.lista(a["dosar"]), a["zi"])
        except PreaTarziu:
            raise
        except Exception as ex:  # noqa: BLE001 — un exercițiu căzut nu le oprește pe celelalte
            r["surse"][NEUTRU] = {"eroare": f"{type(ex).__name__}: {ex}"[:200]}
    if a.get(BURSE) is not None:
        try:
            r["surse"][BURSE], r["lipsa"][BURSE] = lucreaza_burse(a, http, kraken, yahoo, okx, dormi, ceas)
        except PreaTarziu as ex:                               # prima dată aduce multe istorice; ce s-a adus rămâne, iar perechea neutră nu așteaptă după el
            r["surse"][BURSE] = {"eroare": f"datele nu au încăput în ora aceasta ({ex}); se continuă mâine"}
        except Exception as ex:  # noqa: BLE001
            r["surse"][BURSE] = {"eroare": f"{type(ex).__name__}: {ex}"[:200]}
    return r


def main(intrare, iesire, **k) -> int:
    from . import amprenta
    from .date import PreaTarziu
    a = json.loads(Path(intrare).read_text(encoding="utf-8"))
    if a.get("amprenta") not in (None, amprenta()):
        print("codul de pe disc are altă regulă decât aplicația pornită; se reia la ora următoare", file=sys.stderr); return 3
    try:
        r = lucreaza(a, **k)
    except PreaTarziu as ex:
        print(ex, file=sys.stderr); return 3
    tmp = Path(iesire).with_suffix(".tmp"); tmp.write_text(json.dumps(r, ensure_ascii=False, allow_nan=False), encoding="utf-8"); tmp.replace(iesire); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
