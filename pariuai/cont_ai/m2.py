"""MODEL2 în aplicație: aduce zilele lipsă de la Binance, așază panourile, pregătește trăsăturile ultimei zile și antrenează modelul lunii. Regula și citirea datelor stau în surse/model2_semnal.py și surse/model2_date.py, neschimbate (agentul MODEL2).
Istoricul până la 23.12.2026 e un fișier livrat o dată, date/cont_ai/model2/istoric.npz; zilele de după se țin în piete.db, iar lumânările Kraken sunt cele aduse deja de date.py. Numai citiri publice, fără cheie."""
import hashlib
import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from .date import PreaTarziu, deschide
from .regula import P, ZI
from .surse import model2_date as DZ, model2_semnal as S

SCHEMA = """
CREATE TABLE IF NOT EXISTS m2 (fel TEXT, sim TEXT, zi INTEGER, v TEXT, PRIMARY KEY (fel, sim, zi)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m2_cerut (fel TEXT, sim TEXT, zi INTEGER, PRIMARY KEY (fel, sim)) WITHOUT ROWID;
"""
ZILE = 850                                             # cât istoric cer trăsăturile ultimei zile (contextul: 365 + 365 + 30); vârstele se iau din tot istoricul
CERERI_PE_S, LIPSA_MAX, PIETE_MIN = 8.0, .05, 60
PARAMETRI = Path(__file__).with_name("surse") / "model2_parametri.json"      # modelul lunii 12.2026, antrenat în studiu; folosit până la prima antrenare de pe calculator


def _http(url):
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=15) as r:
        return json.loads(r.read(64 * 1024 * 1024))


def ziua(z) -> pd.Timestamp: return pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(z))


def numar(t) -> int: return (pd.Timestamp(t) - pd.Timestamp("1970-01-01")).days


def _baza(c):
    c.executescript(SCHEMA); return c


# ---------- zilele lipsă ----------
def adu(db, zi, capat, pana_la, citeste=_http, dormi=time.sleep, ceas=time.time, fire=6):
    """Barele zilnice [capat, zi) pentru toate piețele USDT de pe Binance (spot, perpetue, primă), finanțarea lor, frica/lăcomia și stablecoinurile. capat = prima zi de după istoric.
    Întoarce mesajul erorii sau None; ce s-a adus rămâne, deci o întrerupere nu pierde nimic."""
    try:
        (_, _, u1), (_, _, u2) = DZ.liste()[:2]; spot, perp, _ = DZ.simboluri(citeste(u1), citeste(u2), {"instruments": []})
    except Exception as ex:  # noqa: BLE001
        return f"Binance nu răspunde ({type(ex).__name__})"
    L = [("spot", s, DZ.SPOT, "klines", 7) for s in spot] + [("perp", s, DZ.FAPI, "klines", 7) for s in perp] + [("prima", s, DZ.FAPI, "premiumIndexKlines", 0) for s in perp]; greseli, pas = 0, fire / CERERI_PE_S
    with deschide(db) as c, ThreadPoolExecutor(fire) as ex:
        _baza(c); cerut = {(f, s): z for f, s, z in c.execute("SELECT fel, sim, zi FROM m2_cerut")}; de_adus = [(f, s, b, cale, cerut.get((f, s), capat)) for f, s, b, cale, _ in L if cerut.get((f, s), capat) < zi]

        def una(x):
            f, s, b, cale, de = x; dormi(pas)                  # ritmul: `fire` cereri la `pas` secunde
            try:
                return x, citeste(f"{b}/{cale}?symbol={s}&interval=1d&startTime={de * ZI * 1000}&endTime={zi * ZI * 1000 - 1}&limit={min(max(zi - de + 1, 10), 1000)}")
            except Exception:  # noqa: BLE001 — se numără; peste prag modelul nu alege azi
                return x, None
        for i in range(0, len(de_adus), 60):
            if ceas() >= pana_la:
                raise PreaTarziu(f"model2: au rămas {len(de_adus) - i} cereri Binance")
            for (f, s, _, _, de), j in ex.map(una, de_adus[i:i + 60]):
                if j is None:
                    greseli += 1; continue
                R = {}
                for x in j:
                    z = int(x[0]) // 1000 // ZI; v = [float(x[k]) for k in ((1, 2, 3, 4) if f == "prima" else (1, 2, 3, 4, 7) if f == "spot" else (1, 2, 3, 4, 7, 10))]
                    if int(x[0]) % (ZI * 1000) == 0 and de <= z < zi and all(map(math.isfinite, v)):
                        R[z] = v
                with c:
                    c.executemany("INSERT OR REPLACE INTO m2 VALUES (?,?,?,?)", [(f, s, z, json.dumps(v)) for z, v in R.items()]); c.execute("INSERT OR REPLACE INTO m2_cerut VALUES (?,?,?)", (f, s, max(R) + 1 if R else de if de == capat else zi))
            if greseli > 100 and greseli > i // 2:
                return "Binance nu răspunde la cele mai multe cereri"
        if greseli > LIPSA_MAX * max(len(L), 1):
            return f"{greseli} din {len(L)} cereri Binance fără răspuns"
        # finanțarea tuturor piețelor, zi cu zi, pe bucăți de 4 ore; o bucată plină (1.000 de rânduri) se cere din nou pe ore
        try:
            for z in range(cerut.get(("fin", ""), capat), zi):
                F = {}
                for fel, _, url in DZ.cereri(ziua(z), [], [], []):
                    if fel != "finantare":
                        continue
                    j = citeste(url); a, b = (int(url.split(k + "=")[1].split("&")[0]) for k in ("startTime", "endTime")); j = j if len(j) < 1000 else [x for h in range(a, b + 1, 3_600_000) for x in citeste(url.replace(f"startTime={a}", f"startTime={h}").replace(f"endTime={b}", f"endTime={min(h + 3_599_999, b)}"))]; dormi(.3)
                    for x in j:
                        if z * ZI * 1000 + 3_600_000 <= int(x["fundingTime"]) < (z + 1) * ZI * 1000 + 3_600_000:
                            F[x["symbol"]] = F.get(x["symbol"], 0.0) + float(x["fundingRate"])
                with c:
                    c.executemany("INSERT OR REPLACE INTO m2 VALUES (?,?,?,?)", [("fin", s, z, json.dumps([v])) for s, v in F.items()]); c.execute("INSERT OR REPLACE INTO m2_cerut VALUES ('fin', '', ?)", (z + 1,))
        except Exception as ex_:  # noqa: BLE001
            return f"finanțarea Binance nu răspunde ({type(ex_).__name__})"
        for fel, _, url in DZ.cereri(ziua(zi - 1), [], [], []):      # contextul pieței: fără el modelul merge mai departe cu ultima valoare știută
            if fel in ("fng", "stable"):
                try:
                    j = citeste(url); R = {int(x["timestamp"]) // ZI: float(x["value"]) for x in j["data"]} if fel == "fng" else {int(x["date"]) // ZI: float(x["totalCirculatingUSD"]["peggedUSD"]) for x in j if int(x["date"]) // ZI >= capat - 60 and (x.get("totalCirculatingUSD") or {}).get("peggedUSD")}
                    with c:
                        c.executemany("INSERT OR REPLACE INTO m2 VALUES (?,?,?,?)", [(fel, "", z, json.dumps([v])) for z, v in R.items()])
                except Exception:  # noqa: BLE001
                    pass
    return None


def noteaza_spread(db, zi, spreaduri):
    """O citire a spreadurilor pe zi; modelul folosește mediana ultimelor 30."""
    with deschide(db) as c, _baza(c):
        c.executemany("INSERT OR IGNORE INTO m2 VALUES ('spread', ?, ?, ?)", [(s, zi, json.dumps([v])) for s, v in spreaduri.items()])


# ---------- panourile ----------
def capat(cale) -> int:
    """Prima zi de după istoricul livrat, fără să-l citească pe tot"""
    with np.load(str(cale), allow_pickle=False) as z:
        return int(z["spot|c|i"][-1]) + 1


def panouri(cale, db, zi) -> dict:
    """Istoricul livrat + zilele din piete.db, numai până la zi − 1, în forma cerută de model2_semnal"""
    D, z0, R = DZ.citeste(str(cale)), capat(cale), {}
    with deschide(db) as c:
        _baza(c)
        for f, s, z, v in c.execute("SELECT fel, sim, zi, v FROM m2 WHERE zi < ? AND zi >= ?", (zi, z0 - 60)):
            R.setdefault(f, []).append((s, z, json.loads(v)))
        kr = c.execute("SELECT sim, zi, o, h, l, c, usd FROM bare WHERE zi < ? AND zi >= ?", (zi, z0)).fetchall()
    R["kraken"] = [(s, z, [o, h, l, c, usd / c]) for s, z, o, h, l, c, usd in kr]
    for f in ("spot", "perp", "prima", "kraken"):
        r = [x for x in R.get(f, []) if x[1] >= z0]
        if r:
            D[f] = {k: _lipeste(D[f][k], [(s, z, v[i]) for s, z, v in r]) for i, k in enumerate(DZ.CAMP[f])}
    D["fin_binance"] = _lipeste(D["fin_binance"], [(s, z, v[0]) for s, z, v in R.get("fin", []) if z >= z0]); D["spread"] = _spread(D["spread"], [(s, z, v[0]) for s, z, v in R.get("spread", []) if z >= z0]); D["spread"].index = [ziua(zi - 1)]; e = dict(D.get("extra") or {})
    for f, k, g in (("fng", "fng", lambda s: s.asfreq("D").ffill(limit=5).rolling(3, min_periods=1).mean()), ("stable", "stab30", lambda s: (lambda x: np.log(x.where(x > 1e8)).diff(30).shift(1))(s.asfreq("D").ffill(limit=5)))):
        s = pd.Series({ziua(z): v[0] for _, z, v in sorted(R.get(f, []), key=lambda x: x[1])}, dtype=float)
        if len(s) and k in e:
            n = g(s); e[k] = pd.concat([e[k][e[k].index < ziua(z0)], n[n.index >= ziua(z0)]])
    D["extra"] = e
    return D


def _spread(istoric, r) -> pd.DataFrame:
    """Mediana ultimelor 30 de citiri zilnice, de la 5 citiri în sus; până atunci ultima valoare din istoric (regula autorului, model2_date.lipeste)"""
    v = istoric.ffill().iloc[-1]
    if not r:
        return v.to_frame().T
    x = pd.DataFrame(r, columns=["s", "z", "v"]).pivot(index="z", columns="s", values="v").iloc[-30:]; m = x.median().where(x.notna().sum() >= 5); m = m.reindex(m.index.union(v.index))
    return m.fillna(v).fillna(x.ffill().iloc[-1]).to_frame().T


def _lipeste(X, r) -> pd.DataFrame:
    if not r:
        return X
    n = pd.DataFrame(r, columns=["s", "z", "v"]).pivot(index="z", columns="s", values="v"); n.index = [ziua(z) for z in n.index]
    return pd.concat([X[X.index < n.index[0]], n.astype("float32")], sort=False)


# ---------- trăsăturile ultimei zile ----------
def pregateste(D, zi) -> dict:
    """Ca model2_semnal.pregateste, pentru ultima zi încheiată (zi − 1), dar trăsăturile se socotesc numai pe ultimele 850 de zile. Potrivirea piețelor se face pe tot istoricul; cele două vârste, care depind de el, se pun la loc."""
    u = ziua(zi - 1); taie = lambda x: {k: v[v.index <= u] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= u]
    Q = S.panou_comun({k: taie(v) for k, v in D.items() if k not in ("extra", "spread")}); n = len(Q["T"])
    if Q["T"][-1] != u:
        raise ValueError(f"lipsesc barele zilei {u.date()}")
    fara = {k for k, x in zip(Q["kraken"], Q["c"][-1]) if k and not math.isfinite(x)}      # contracte Kraken cu bara de ieri lipsă
    if n <= ZILE:
        return {**S.pregateste(D, u), "fara": fara}
    viu = np.isfinite(Q["c"][-ZILE:]).any(0); varste = {k: np.where(np.isfinite(Q[f][-1]), np.isfinite(Q[f]).sum(0), np.nan)[viu] for k, f in (("varsta", "c"), ("pvarsta", "vp"))}; T = Q["T"]
    q = {k: v[-ZILE:][:, viu] if isinstance(v, np.ndarray) and v.ndim == 2 else v[viu] if isinstance(v, np.ndarray) else v for k, v in Q.items() if k != "T"}; q["T"] = T[-ZILE:]; N = int(viu.sum())
    nume, G, X, rows, C, CZ, A = S.trasaturi(q, {k: v[v.index <= u] for k, v in (D.get("extra") or {}).items()}); R, _ = S.randamente(q); r = rows // N == ZILE - 1; ac = rows[r] % N
    for k, v in varste.items():                                # rangul între piețele eligibile ale ultimei zile, ca în trasaturi()
        x = pd.Series(v[ac]).rank(pct=True).to_numpy(np.float32); X[r, nume.index(k)] = x - (.5 + np.float32(.5 / len(ac)))
    R = R.astype(np.float32); return {"P": {k: q[k] for k in ("T", "nume", "kraken", "kc", "fb") if k in q}, "fara": fara, "nume": nume, "G": G, "X": X, "rows": rows, "zi": rows // N, "C": C, "A": A, "R": R, "N": N, "w": S.greutati(rows, N, X[:, nume.index("rangvol")])}


# ---------- modelul lunii ----------
def fisierul(dosar, luna) -> Path: return Path(dosar) / f"model_{luna}.json"


def modelul(dosar, luna) -> tuple:
    """(modelul, luna lui): cel antrenat pentru `luna` (AAAA-LL), altfel cel mai nou de dinainte, altfel cel livrat"""
    L = sorted(f for f in Path(dosar).glob("model_????-??.json") if f.stem[6:] <= luna); f = L[-1] if L else PARAMETRI; m = S.citeste_model(str(f)); a = str(m["luna"].date())[:7]
    return {**m, "luna": pd.Timestamp(luna + "-01")}, a


def lipseste(dosar, luna) -> bool:
    """Trebuie antrenat modelul lunii? Cel livrat acoperă luna lui."""
    return not fisierul(dosar, luna).exists() and luna > json.loads(PARAMETRI.read_text(encoding="utf-8"))["luna"][:7]


def istoricul(dosar) -> Path:
    """Fișierul livrat o dată, verificat la fiecare folosire: o copie pe jumătate sau alt fișier nu intră în model"""
    f = Path(dosar) / "istoric.npz"
    if not f.exists():
        raise ValueError("lipsește istoricul modelului (date/cont_ai/model2/istoric.npz)")
    with open(f, "rb") as h:
        a = hashlib.file_digest(h, "sha256").hexdigest() if hasattr(hashlib, "file_digest") else hashlib.sha256(h.read()).hexdigest()
    if a != P["istoric_model2_sha256"]:
        raise ValueError("istoricul modelului nu are amprenta așteptată (copiat pe jumătate sau alt fișier)")
    return f


def pentru_calcul(dosar, db, zi) -> dict:
    """Ce primește sursa model2: trăsăturile, modelul lunii și spreadurile. dosar = date/cont_ai/model2"""
    D = panouri(istoricul(dosar), db, zi); c = D["perp"]["c"]; u = ziua(zi - 1); ieri = c.iloc[-2 if len(c) > 1 else -1].notna(); azi = c.loc[u].notna() if u in c.index else ieri & False
    if not azi.get("BTCUSDT", False) or not azi.get("ETHUSDT", False) or (azi & ieri).sum() < (1 - LIPSA_MAX) * ieri.sum():      # rangurile compară piețele între ele: o zi pe jumătate completă ar muta tot clasamentul
        raise ValueError(f"barele Binance ale zilei {u.date()} sunt incomplete ({int((azi & ieri).sum())} din {int(ieri.sum())})")
    q = pregateste(D, zi); m, a = modelul(dosar, str(ziua(zi - 1).date())[:7]); return {"q": q, "model": m, "luna_model": a, "spread": D["spread"], "ziua": u, "piete_min": PIETE_MIN}


def antreneaza(dosar, db, zi, luna, fire=2) -> dict:
    """Modelul lunii `luna`, din tot istoricul cunoscut în prima ei zi, scris în dosar. Un model care ordonează piețele altfel decât cel de dinainte (corelație sub 0,5 în ultimele 60 de zile) nu se folosește."""
    t = time.time(); D = panouri(istoricul(dosar), db, zi); q = S.pregateste(D, ziua(zi - 1)); m = S.antreneaza(q, luna + "-01", fire=fire); v, a = modelul(dosar, luna); d = len(q["P"]["T"]); c = []
    j = {**q, "zi": q["zi"][q["zi"] >= d - 60]}; r = q["zi"] >= d - 60; j["X"] = q["X"][r]; M = S.matrice_arb(j); s = [S.amesteca(np.mean([g.predict(M) for g in x["arb"]], 0), np.nan_to_num(j["X"]) @ x["lin"]) for x in (m, v)]
    for z in np.unique(j["zi"]):
        k = j["zi"] == z; c.append(pd.Series(s[0][k]).corr(pd.Series(s[1][k]), method="spearman"))
    cor = float(np.nanmean(c)); ok = cor >= .5; f = fisierul(dosar, luna)
    S.salveaza_model(m, str(f if ok else f.with_name(f"respins_{luna}.json")))
    return {"luna": luna, "bun": ok, "randuri": int(m["randuri"]), "zile": d, "piete": int(q["N"]), "corelatie": round(cor, 3), "fata_de": a, "secunde": round(time.time() - t)}
