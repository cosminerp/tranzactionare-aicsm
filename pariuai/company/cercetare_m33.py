"""Cercetare transversală pe prețurile Kraken. Fără broker, ordine sau schimbări de generație fictive."""
import json
import sqlite3
import time
from contextlib import closing

import numpy as np

from . import registry

H = 3600
# Numai în această cercetare. Acțiunile tokenizate nu sunt contracte Futures ale Academiei.
SECTOARE = {
    "E01": "NVDA AMD ASML AVGO INTC TSM MU AMAT ARM ANET KLAC SMCI",
    "E02": "MSFT ORCL CRM IBM ADBE AAPL PLTR NOW CRWD CSCO",
    "E03": "BAC GS HOOD JPM V MA COIN CRCL MSTR PYPL",
    "E04": "FDX HON CAT ETN UPS DE BA UNP GEV",
    "E05": "CVX XOM BKR LNG OXY COP SLB VLO",
    "E06": "LLY JNJ ABT ABBV AZN DHR PFE MRK UNH HIMS NVO",
    "E07": "TSLA AMZN WMT HD KO NKE COST MCD SBUX",
    "E08": "GOOGL META NFLX CMCSA DIS T VZ",
    "I01": "SPY QQQ IWM IJR DIA VOO",
    "I02": "EWY EWZ EWG EWQ EWU FEZ DAX IEMG EFA",
    "R01": "GLD SLV FGDL", "R02": "COPX", "R03": "USO UNG",
    "R04": "DBA CORN SOYB WEAT", "S01": "TLT BIL SHY JPST",
}
CLASA = {s: k for k, lista in SECTOARE.items() for s in lista.split()}


def destinatie(m):
    if not m.get("activ"):
        return None
    baza, _, cotare = m["nume"].partition("/")
    if cotare != "USD":
        return None
    if m["tip"] == "Tokenizat":
        if not baza.endswith("x"):  # reprezentările SPV nu se numără a doua oară
            return None
        return CLASA.get(baza[:-1])
    if m["tip"] == "Spot":
        if baza in {"USDC", "USDT", "DAI", "USDG", "PYUSD", "USDS", "USDE", "EURC"}:
            return None
        return registry.birou(("BTC" if baza == "XBT" else baza) + "/USD")
    return None


def exemple(serie, ora):
    """Închiderea T dă trăsăturile. Rezultatul este mișcarea dintre T+1 și T+2."""
    if len(serie) < 98:
        return None
    t, c = np.asarray(serie[-745:], dtype=float).T
    if not (np.isfinite(c).all() and (c > 0).all() and np.all(np.diff(t)>0)):
        return None
    t = t + H
    if t[-1] > ora or t[-1] < ora - 2*H:
        return None
    i = np.arange(24, len(c))
    ok = np.convolve((np.diff(t) == H).astype(int), np.ones(24), mode="valid") == 24
    x = np.log(c)
    r = np.diff(x)
    vol = np.sqrt(np.convolve(r*r, np.ones(24)/24, mode="valid")).clip(1e-5)
    z = np.stack([(x[i]-x[i-k]) / (np.sqrt(k)*vol) for k in (1, 3, 6, 24)], axis=1).clip(-5, 5)
    # Contraste între orizonturi, asimetrie, amplitudine și momentul zilei.
    faza = 2*np.pi*t[i]/86400
    X = np.column_stack((np.ones(len(i)), z, np.abs(z[:, 0]), np.tanh(z[:, 2])*z[:, 0],
                         np.log(vol/.005).clip(-4, 4), np.cos(faza), np.sin(faza)))
    bun = ok[:-2] & ok[2:] & (c[i[2:]] != c[i[1:-1]])
    y = (c[i[2:]] > c[i[1:-1]]).astype(float)
    if bun.sum() < 48:
        return None
    return t[i[:-2]][bun], X[:-2][bun], y[bun], X[-1] if ok[-1] and t[-1] == ora else None


def invata(date, ora):
    """Regresie ridge cu ponderare temporală. Ultimele 48 h rămân separate de antrenare."""
    if not date:
        return None
    t, x, y = [np.concatenate([v[k] for v in date.values()]) for k in range(3)]
    margine = ora-48*H
    antr, test = t+2*H < margine, t >= margine
    if antr.sum() < 30 or test.sum() < 8:
        return None
    def model(sel):
        w = np.exp2((t[sel]-t[sel].max()) / (7*24*H))
        A = x[sel]
        xt = A.T*w
        p = (np.dot(w,y[sel])+25)/(w.sum()+50)
        coef = np.linalg.solve(xt @ A + np.eye(A.shape[1])*max(10.,.08*w.sum()), xt @ (y[sel]-p))
        return coef, p
    coef, p = model(antr)
    pred = np.clip(p+x[test]@coef,.05,.95)
    coef_acum, baza = model(t+2*H <= ora)
    prog = {k:float(np.clip(baza+v[-1]@coef_acum, .05,.95)) for k,v in date.items() if v[-1] is not None}
    return dict(piete=len(date), exemple=int(antr.sum()), test=int(test.sum()),
                brier=float(np.mean((pred-y[test])**2)), reper=float(np.mean((p-y[test])**2)),
                prog=prog, baza=float(baza))


SCHEMA = """CREATE TABLE IF NOT EXISTS estimari(
 desk TEXT, id TEXT, ora INTEGER, emis REAL, p REAL, baza REAL, rezultat INTEGER, verificat REAL,
 tip TEXT, PRIMARY KEY(desk,id,ora));
 CREATE INDEX IF NOT EXISTS restante ON estimari(id,ora) WHERE verificat IS NULL;"""


def pas(src, db, piete, acum, ceas=time.time):
    ora = int(acum//H)*H
    db.executescript(SCHEMA)
    grupe = {k:{} for k in registry.BIROURI}
    instrumente = {m["id"]:destinatie(m) for m in piete}
    restante = {k for k, in db.execute("SELECT DISTINCT id FROM estimari WHERE verificat IS NULL AND ora<=?", (ora-2*H,))}
    with db:
        for k, continut in src.execute("SELECT id,bare FROM serii"):
            dest = instrumente.get(k)
            if not dest and k not in restante:
                continue
            try:
                serie = json.loads(continut)
                if k in restante:
                    prix = {d+H:p for d,p in serie if d+H <= ora}
                    for h, in db.execute("SELECT DISTINCT ora FROM estimari WHERE id=? AND verificat IS NULL AND ora<=?",
                                         (k,ora-2*H)).fetchall():
                        if h+H in prix and h+2*H in prix:
                            sig = int(np.sign(prix[h+2*H]-prix[h+H]))
                            db.execute("UPDATE estimari SET rezultat=?,verificat=? WHERE id=? AND ora=? AND verificat IS NULL",
                                       (sig,acum,k,h))
                lot = exemple(serie, ora) if dest else None
                if lot:
                    grupe[dest][k] = lot
            except (ValueError,TypeError,IndexError):
                continue
    date = {}
    for desk, grup in grupe.items():
        transfer = None
        if desk == "S02":
            # Benchmark comun al direcției pentru comparația dintre birouri, fără etichete de arbitraj.
            grup = {k:v for b,g in grupe.items() if b.startswith("C") for k,v in g.items()}
            transfer = "Reper comun pe criptomonede"
        elif not grup:
            grup = {k:v for b,g in grupe.items() if b[0]==desk[0] for k,v in g.items()}
            transfer = "Transfer din aceeași clasă"
        r = invata(grup, ora)
        if not r and not transfer:
            grup = {k:v for b,g in grupe.items() if b[0]==desk[0] for k,v in g.items()}
            transfer = "Transfer din aceeași clasă"
            r = invata(grup, ora)
        if not r:
            date[desk] = dict(stare="Istoric insuficient", piete=len(grup), transfer=transfer)
            continue
        emis = ceas()
        with db:
            if ora <= emis < ora+H:
                db.executemany("INSERT OR IGNORE INTO estimari VALUES(?,?,?,?,?,?,NULL,NULL,?)",
                               [(desk,k,ora,emis,p,r["baza"],transfer or "direct") for k,p in r["prog"].items()])
        r.pop("prog")
        r.pop("baza")
        active = db.execute("SELECT id,p FROM estimari WHERE desk=? AND ora=? AND tip=? ORDER BY abs(p-.5) DESC,id",
                            (desk,ora,transfer or "direct")).fetchall()
        n, b, ref = db.execute("""SELECT count(*), avg((p-(rezultat=1))*(p-(rezultat=1))),
                         avg((baza-(rezultat=1))*(baza-(rezultat=1))) FROM estimari
                         WHERE desk=? AND tip=? AND rezultat<>0""",(desk,transfer or "direct")).fetchone()
        date[desk] = dict(r, stare="Cercetare", ora=ora, transfer=transfer, prognoze=len(active),
                          exemple_azi=active[:3], verificate=n, scor_nou=b, reper_nou=ref)
    return date


def urmareste(e, folder):
    while not e._stop.is_set():
        try:
            piete = getattr(getattr(e, "studiu", None), "stare", {}).get("piete")
            if not piete:
                e._stop.wait(5)
                continue
            uri = (folder/"analogii_m31.db").resolve().as_uri()+"?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=3)) as src, closing(
                    sqlite3.connect(folder/"birouri_m33.db", timeout=3)) as db:
                e.birouri33 = dict(ts=time.time(), birouri=pas(src,db,piete,time.time()))
        except Exception as exc:
            e.birouri33 = dict(getattr(e,"birouri33",{}), eroare=type(exc).__name__)
        e._stop.wait(180 if not e.birouri33.get("eroare") else 30)
