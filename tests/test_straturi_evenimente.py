import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""25.12.2026. Simțul „Știri și evenimente” (pariuai/straturi/simturi/evenimente.py): aceleași intrări din istoric și din baza vie a Colectorului, bit cu bit; nimic nu se vede înainte să fie aflat.
Totul e inventat: monede, anunțuri, știri. Baza e scrisă și citită cu codul adevărat al Colectorului."""
import calendar
import json
import random
import shutil
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.oracol import baza, citire  # noqa: E402
from pariuai.oracol.cititori import _clasificare_anunturi, anunturi, calendar_economic, deblocari, ev  # noqa: E402
from pariuai.straturi import comun, invatare, retea  # noqa: E402
from pariuai.straturi.simturi import evenimente as S  # noqa: E402

T, n = Path(tempfile.mkdtemp(prefix="straturi_ev_")), 0
baza.Baza.SINCRON = "OFF"
MIN, ORA, ZI = 60, 3600, 86400
T0 = calendar.timegm((2025, 3, 3, 0, 0, 0))                  # luni


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m)


PIETE = [{"simbol": f"PF_{b}USD", "baza": b, "clasa": k} for b, k in (("AAA", "moneda"), ("BBB", "moneda"), ("CCC", "moneda"), ("DDD", "moneda"), ("EEE", "moneda"), ("ACTX", "actiune"), ("AUR", "marfa"), ("IND", "indice"))]
BAZE = [p["baza"] for p in PIETE]
CLASA = np.array([0, 0, 0, 0, 0, 1, 2, 3])
MONEDA = CLASA == 0


class Oracol:
    """`c.oracol` peste o bază adevărată: numai ce s-a aflat până la t."""
    def __init__(self, dosar, t):
        self.d, self.t = dosar, t

    def evenimente(self, ore=24, feluri=None):
        E = citire.evenimente(self.t - ore * ORA, self.t + 1e-6, self.d, 100000)
        return [e for e in E if feluri is None or e["fel"] in feluri]


def viu(dosar, t):
    return S.intrari(SimpleNamespace(t=t, piete=PIETE, M=len(PIETE), clasa=CLASA, oracol=Oracol(dosar, t)))


def din_trecut(E, t):
    """Drumul de la învățat: tot trecutul (și viitorul) deodată, orice rânduri."""
    F, m = S.fapte(E, PIETE), len(PIETE)
    tt, pp = np.repeat(np.asarray(t), m), np.tile(np.arange(m), len(t))
    X, k = S.propriu(F, tt, pp, MONEDA[pp])
    assert (k == S.randuri(F, tt, pp)).all()
    return X.reshape(len(t), m, -1), k.reshape(len(t), m), S.factor(F, t)


def in_baza(E, nume):
    """Scrise cu scriitorul adevărat, în ordinea aflării."""
    b = baza.Baza(T / nume)
    for e in sorted(E, key=lambda e: e["t_aflat"]):
        b.scrie([(e["sursa"], e["t_aflat"], [e], [], {})])
    b.c.close()
    return T / nume


def rand(E, t, piata, *nume):
    X, k, _ = din_trecut(E, [t])
    i = BAZE.index(piata)
    return [round(float(X[0, i, S.IX["propriu"][x]]), 4) for x in nume], bool(k[0, i])


def anunt(bursa, titlu, t, intarziere=20):
    c = next(c for c in anunturi.CITITORI if c.bursa == bursa)()
    e = c._eveniment(f"{bursa}{t}{titlu}", t, titlu, "", None)
    return {**e, "sursa": c.id, "t_aflat": t + intarziere}


try:
    # ---------- forma ----------
    for p in ("propriu", "factor"):
        L = S.INTRARI[p]
        ok(len(L) == len(set(L)) == len(S.GRUP[p]) == len(S.OM[p]) and all(S.OM[p]), f"{p}: {len(L)} intrări, fiecare cu nume, grup și nume pe românește")
    ok(20 <= len(S.INTRARI["propriu"]) <= 35 and S.ID == "evenimente" and "încă nu învăț din ele" in S.CE, "între 20 și 35 de intrări; fișa spune că din știri nu se învață încă")

    # ---------- un anunț, minut cu minut ----------
    E = [anunt("upbit", "Market Support for Alfa(AAA) (KRW, BTC, USDT Market)", T0 + 10 * ORA), anunt("binance", "Binance Will Delist BBB, ZZZ on 2025-03-20", T0 + 10 * ORA, 60)]
    ok([e["date"]["ce"] for e in E] == ["spot_krw", "scoate"] and E[1]["piete"] == ["BBB", "ZZZ"], "cititorul viu recunoaște cele două anunțuri", E)
    COR = ("lst_cor_2h", "lst_cor_24h", "lst_cor_7z")
    X = [rand(E, T0 + 10 * ORA + s, "AAA", *COR, "lst_alt_7z", "ult_impuls") for s in (0, 19, 20, 3 * ORA, 2 * ZI, 8 * ZI)]
    ok(X[0] == X[1] == ([0, 0, 0, 0, 0], False), "până la secunda aflării nu se vede nimic, deși bursa l-a publicat", X[:2])
    ok(X[2] == ([1, 1, 1, 0, 1], True) and X[3][0][:4] == [0, 1, 1, 0] and X[4][0][:4] == [0, 0, 1, 0] and X[5] == ([0, 0, 0, 0, 0], False), "apoi iese pe rând din ferestrele de 2 ore, o zi și 7 zile", X[2:])
    ok(rand(E, T0 + 11 * ORA, "BBB", "sct_2h", "sct_mon_24h", "lst_alt_24h", "brs_listari") == ([1, 1, 0, round(np.log(2), 4)], True) and rand(E, T0 + 11 * ORA, "CCC", "sct_2h", "brs_listari", "ult_impuls") == ([0, round(np.log(2), 4), 0], False),
       "scoaterea are coloana ei; o piață fără eveniment nu are nimic de zis, chiar dacă azi s-au anunțat altele")
    I = [[rand(E, T0 + 10 * ORA + s, x, "ult_impuls")[0][0] for s in (60, 200, 3660, 90000, 6 * ZI)] for x in ("AAA", "BBB")]
    ok(I[0] == sorted(I[0], reverse=True) and I[1] == sorted(I[1]) and I[0][-1] > 0 > I[1][-1] and I[1][0] == -1 and I[0][0] == round(1 - np.log1p(40 / 60) / np.log1p(10080), 4), "impulsul are semnul anunțului și se stinge cu vârsta", I)
    N = [anunt("bybit", "Delisting of AAAUSDT Perpetual Contract", T0)]
    ok(rand(N, T0 + ORA, "AAA", "sct_24h", "sct_mon_24h") == ([1, 0], True), "un contract scos nu e o monedă scoasă")

    # ---------- aflat târziu ----------
    L = [anunt("bybit", "New listing: AAAUSDT Perpetual Contract", T0, 5 * ORA)]
    ok(rand(L, T0 + 4 * ORA, "AAA", "lst_alt_24h")[0] == [0] and rand(L, T0 + 5 * ORA, "AAA", "lst_alt_2h", "lst_alt_24h", "lst_alt_7z") == ([0, 1, 1], True), "un anunț aflat după 5 ore: nu se vede înainte, iar când se vede nu trece drept noutate")
    ok(rand(L, T0 + 5 * ORA, "AAA", "ult_impuls")[0][0] == round(.5 * (1 - np.log1p(300) / np.log1p(10080)), 4), "vârsta lui e cea adevărată")

    # ---------- ce nu intră ----------
    N = [anunt("bithumb", "델타(DDD) 원화 마켓 추가", T0), {**anunt("binance", "Binance Will List DDD", T0), "date": {"ce": "altul", "bursa": "binance"}}]
    ok(N[0]["date"]["ce"] == "spot_krw" and rand(N, T0 + ORA, "DDD", "lst_cor_24h", "lst_alt_24h", "brs_listari") == ([0, 0, 0], False), "o bursă fără istoric (Bithumb) și un anunț care nu spune nimic nu intră")
    N = [anunt(b, t, T0) for b, t in (("binance", "Binance Will Extend the Monitoring Tag to Include AAA & BBB on 2025-03-10"), ("binance", "Alfa (AAA) Listing Will Be Postponed"), ("binance", "Binance Futures Will Launch USDⓈ-Margined AAAUSDC Perpetual Contract"),
                                      ("upbit", "알파(AAA) 거래 유의 종목 지정 기간 연장 안내"))]
    ok([e["date"]["ce"] for e in N] == ["suprav", "amanare", "perechi", "suprav_prel"] and rand(N, T0 + ORA, "AAA", "lst_cor_24h", "lst_alt_24h", "sct_24h", "spv_24h", "brs_listari", "brs_scoateri") == ([0] * 6, False),
       "supravegherile Binance (fără istoric), ora schimbată, perechea în plus și supravegherea prelungită nu intră", [e["date"]["ce"] for e in N])
    N = [anunt("binance", "Introducing Alfa (AAA) on Binance HODLer Airdrops! Earn AAA With Retroactive BNB Simple Earn Subscriptions", T0)]
    ok(N[0]["date"]["ce"] == "lansare" and rand(N, T0 + ORA, "AAA", "lst_alt_24h", "lst_cor_24h") == ([1, 0], True), "un program de lansare de la Binance aduce o listare", N)
    ok(set(_clasificare_anunturi.FELURI) - set(S.FEL) == {"suprav_prel", "perechi", "amanare", "arde", "tradfi", "altul"} and set(S.FEL) == set(S.TARIE), "fiecare fel de anunț e ori ascultat, ori lăsat deoparte cu bună știință")
    ok(all(S.TARIE[x] == anunturi.TARIE[x] for x in S.TARIE) and S.MARI == {x: v for x, v in anunturi.MARI.items() if x[0] in S.BURSE}, "tăriile sunt cele ale cititorului viu; dacă se schimbă acolo, aici se hotărăște anume")

    # ---------- deblocări și calendar, prin cititorii adevărați ----------
    def spune(c, momente):
        o = []
        for t in momente:
            o += [{**e, "sursa": c.id, "t_aflat": t} for e in c.citeste(None, t)[0]]
        return o
    c = deblocari.Cititor()
    c.puncte = [{"t": T0 + 10 * ZI, "m": "CCC", "procent": 8.0, "milioane": 30.0, "primitori": "echipa", "sursa": "inventat"}]
    D = spune(c, [T0 + 3 * ZI + 300, T0 + 9 * ZI + 300, T0 + 10 * ZI + 300])
    ok(len(D) == 3 and rand(D, T0 + 3 * ZI, "CCC", "dbl_7z", "dbl_procent") == ([0, 0], False), "cu 7 zile înainte cititorul abia o spune")
    DB, pr = ("dbl_7z", "dbl_3z", "dbl_dupa_3z", "dbl_procent"), round(np.log1p(8), 4)
    ok([rand(D, T0 + z * ZI, "CCC", *DB) for z in (6, 8, 10, 12)] == [([1, 0, 0, pr], True), ([1, 1, 0, pr], True), ([0, 0, 1, pr], True), ([0, 0, 1, pr], True)] and rand(D, T0 + 13 * ZI, "CCC", *DB) == ([0] * 4, False),
       "deblocarea: în 7 zile, în 3 zile, a trecut, apoi se uită", [rand(D, T0 + z * ZI, "CCC", *DB) for z in (6, 8, 10, 12, 13)])
    ok(rand([{**e, "t_aflat": T0 + 9.5 * ZI} for e in D], T0 + 9 * ZI, "CCC", "dbl_procent") == ([0], False), "o deblocare pusă târziu pe listă nu se vede înainte să fie știută")
    c = calendar_economic.Cititor()
    c.vii, fed = [], T0 + 2 * ZI + 19 * ORA
    c.puncte = [{"t": float(fed), "ce": "fed", "titlu": "hotărârea", "tarie": 5, "piete": []}, {"t": float(fed + 5 * ORA), "ce": "ppi", "titlu": "altceva", "tarie": 3, "piete": []}]
    K = spune(c, range(T0 + 30, T0 + 6 * ZI, 1800))
    ok({e["date"]["ce"] for e in K} >= {"fed", "ppi"} and rand(K, fed - 6 * ORA, "AUR", "cal_apropiere", "cal_dupa", "cal_fed", "cal_inflatie", "e_moneda") == ([.75, 0, .75, 0, 0], True), "cu 6 ore înainte de Fed: se vede la toate piețele")
    ok(rand(K, fed, "AAA", "cal_apropiere", "cal_dupa", "cal_fed") == ([0, 1, 1], True) and rand(K, fed + 12 * ORA, "AAA", "cal_apropiere", "cal_dupa", "cal_fed") == ([0, .5, .5], True) and not rand(K, fed + ZI, "AAA")[1],
       "în minutul hotărârii trece la „abia dată”; prețurile de producător, fără istoric, nu se văd")

    # ---------- paritatea: 40 de zile inventate, prin baza adevărată ----------
    g = random.Random(5)
    G = list(D) + list(K)
    BURSA = {"binance": ("Binance Will List {m}", "Binance Futures Will Launch USDⓈ-Margined {m}USDT Perpetual Contract", "Binance Will Delist {m} on 2025-04-01"), "upbit": ("Market Support for X({m}) (KRW, BTC, USDT Market)", "X({m}) 거래지원 종료 안내", "X({m}) 입출금 일시 중단 안내",
             "X({m}) 거래 유의 종목 지정 안내"), "bybit": ("New listing: {m}USDT Perpetual Contract", "Delisting of {m}USDT Perpetual Contract"), "kucoin": ("X ({m}) Gets Listed on KuCoin!", "KuCoin Futures Will Delist {m}USDT Contract"),
             "okx": ("OKX to list {m} (X) for spot trading",), "coinbase": ("{m}-USD market open",), "bithumb": ("X({m}) 원화 마켓 추가",)}
    for i in range(700):
        b = g.choice(list(BURSA))
        t = T0 + g.random() * 40 * ZI
        G.append(anunt(b, g.choice(BURSA[b]).format(m=g.choice(BAZE[:5] + ["YYY", "ZZZ"])), t, g.choice([g.uniform(5, 61), g.uniform(5, 61), g.uniform(5, 61), g.uniform(700, 90000)])))
    for i in range(6000):
        t = T0 + g.random() * 40 * ZI
        G.append({**ev("știre", f"știrea {i}", g.sample(BAZE, g.randint(0, 2)), g.uniform(-1, 1), g.uniform(0, 5), t, i), "sursa": "stiri", "t_aflat": t + g.uniform(20, 4000)})
    G.append({**ev("știre", "presa lumii", ["AAA"], None, 4, T0, "p"), "sursa": "presa_lumii", "t_aflat": T0 + 60.0})
    d = in_baza(G, "mare")
    S.scrie_istoric(T / "istoric.json.gz", G, de_unde="inventat")
    H = S.citeste_istoric(T / "istoric.json.gz")
    grila = np.array(sorted({T0 + 900 * g.randrange(9 * 96, 40 * 96) for _ in range(60)} | {fed, fed - 900, T0 + 10 * ZI, T0 + 10 * ZI - 900, T0 + 3 * ZI + 900}))
    grila = grila[grila >= T0 + 9 * ZI]                      # de aici încolo baza vie are și cele 8 zile din care iese obiceiul știrilor
    X, k, Xf = din_trecut(H, grila)
    dif, altfel = 0.0, 0
    for i, t in enumerate(grila):
        v = viu(d, int(t))
        for a, b in ((v["X"], X[i]), (v["Xf"], Xf[i])):
            assert a.dtype == b.dtype == np.float32 and a.shape == b.shape and (np.isnan(a) == np.isnan(b)).all(), t
            dif = max(dif, float(np.nanmax(np.abs(a - b))))
            altfel += int((a != b).sum())
        assert (v["ok"] == k[i]).all(), t
    ok(dif < 1e-6 and k.any() and not k.all(), f"istoric = viu pe {len(grila)} clipe × {len(PIETE)} piețe: diferența cea mai mare {dif:.1e}, {altfel} numere altfel la ultima cifră", dif)
    q = [i for i, x in enumerate(S.GRUP["propriu"]) if x != "știri"]
    ok(all((viu(d, int(t))["X"][:, q] == X[i][:, q]).all() for i, t in enumerate(grila[:20])), "fără știri: bit cu bit")
    ok(all(np.array_equal(din_trecut([e for e in H if e["t_aflat"] <= t], [t])[0][0], X[i], equal_nan=True) for i, t in enumerate(grila[:25])), "ce se află după t nu schimbă nimic la t")
    ok(b"titlu" not in __import__("gzip").decompress((T / "istoric.json.gz").read_bytes()), "istoricul nu ține titluri")
    S.scrie_istoric(T / "vechi.json.gz", G[:3], clasificare="alta")
    S.scrie_istoric(T / "nou.json.gz", G[:3], clasificare=S.clasificarea())
    try:
        S.citeste_istoric(T / "vechi.json.gz")
        refuzat = False
    except ValueError as e:
        refuzat = "refăcut" in str(e)
    ok(refuzat and len(S.citeste_istoric(T / "nou.json.gz")) == 3, "un istoric făcut cu alte reguli de împărțit anunțurile e refuzat")

    # ---------- forma pentru învățat ----------
    q = np.repeat(grila, len(PIETE)), np.tile(np.arange(len(PIETE), dtype="i2"), len(grila))
    P, Q = S.pentru_invatat(S.fapte(H, PIETE), *q, CLASA)
    assert (P["X"][:, S.STIRI["propriu"]] != S.LIPSA).any()
    a = k.reshape(-1)
    x = np.where(P["X"] == S.LIPSA, np.nan, P["X"] * P["scara"])
    xf = np.where(Q["X"] == S.LIPSA, np.nan, Q["X"] * Q["scara"])
    ok((P["t"] == q[0][a]).all() and (P["piata"] == q[1][a]).all() and np.nanmax(np.abs(x - X.reshape(-1, X.shape[-1])[a])) <= .00021 and (np.isnan(x) == np.isnan(X.reshape(-1, X.shape[-1])[a])).all() and P["ok"].all(),
       "pentru învățat: aceleași intrări, numai pe rândurile cu ceva de zis")
    i = np.searchsorted(grila, Q["t"])
    ok(len(Q["t"]) == len(grila) * len(set(CLASA)) and np.nanmax(np.abs(xf - Xf[i, Q["clasa"]])) <= .00021 and (np.diff(Q["t"] * 8 + Q["clasa"]) > 0).all(), "clasele, câte un rând la fiecare clipă")

    # ---------- mașina de noapte ----------
    N = T / "straturi"
    N.mkdir()
    fara = [e for e in H if e["fel"] != "știre"]
    S.scrie_istoric(N / S.ISTORIC, fara, clasificare=S.clasificarea())
    (N / "piete.json").write_text(json.dumps(PIETE), encoding="utf-8")
    u = np.ones((len(q[0]), 5), "f4")
    comun.scrie_tinte(N / "tinte", *q, u, u, u, u, u, u)
    P, Q = S.pentru_invatat(S.fapte(fara, PIETE), *q, CLASA)
    for A, B in zip(S.istoric(N, comun.T_INCEPUT, comun.T_PROBA, viu=False), (P, Q)):
        assert set(A) == set(B) and all(np.array_equal(A[x], B[x]) for x in A), set(A) ^ set(B)
    ok(S.istoric(N, comun.T_INCEPUT, comun.t_utc("2024-02-01")) == (None, None), "mașina de noapte: rândurile din ținte, făcute din istoric cu codul de azi; fără ținte, nimic")
    viitor = comun.T_VIU + 3 * ORA
    (T / "oracol").mkdir()
    b = baza.Baza(T / "oracol")
    e = anunt("upbit", "Market Support for Alfa(AAA) (KRW, BTC, USDT Market)", viitor, 20)
    b.scrie([(e["sursa"], e["t_aflat"], [e], [], {})])
    b.c.close()
    comun.scrie_tinte(N / "tinte", *(np.array(x) for x in ([viitor, viitor + 900], [0, 0])), *([u[:2]] * 6))
    A, _ = S.istoric(N, comun.T_VIU, comun.T_VIU + ZI, viu=True)
    ok(A["t"].tolist() == [viitor + 900] and A["X"][0, S.IX["propriu"]["lst_cor_2h"]] * A["scara"][0] == 1, "zilele vii vin din baza Colectorului", A["t"])

    # ---------- cifra cu unitatea ei ----------
    fel = {"ln1p": lambda a, x: a * np.expm1(x), "lin": lambda a, x: a * x, "exp": lambda a, x: a * np.exp(x)}
    ok(all(set(S.VALORI[p]) == set(S.INTRARI[p]) for p in S.INTRARI) and all((v[0] in fel and len(v) == 3) or v == ["da_nu"] for L in S.VALORI.values() for v in L.values()), "fiecare intrare are cifra ei, cu unitate, pentru ecran")
    arata = lambda E, t, m, n: round(float(fel[S.VALORI["propriu"][n][0]](S.VALORI["propriu"][n][1], rand(E, t, m, n)[0][0])), 1)
    D3 = [anunt("bybit", f"New listing: {m}USDT Perpetual Contract", T0) for m in ("AAA", "BBB", "YYY")]
    ok(arata(D3, T0 + ORA, "AAA", "brs_listari") == 3 and arata(D, T0 + 8 * ZI, "CCC", "dbl_procent") == 8 and arata(K, fed - 6 * ORA, "AUR", "cal_fed") == 75 and arata([anunt("binance", "Binance Will List AAA", T0)], T0 + 20, "AAA", "ult_impuls") == 5,
       "pe ecran ies înapoi: 3 listări, 8% din circulație, 75% din drumul până la Fed, tăria 5 din 5")

    # ---------- fără date, știrile mute, creierul întreg ----------
    v = viu(T / "nu_exista", T0)
    ok(not v["ok"].any() and np.isnan(v["X"][:, S.STIRI["propriu"]]).all(), "fără Colector: ok = 0 peste tot, știrile lipsesc, nimic inventat")
    h = np.random.default_rng(1)
    parti = {}
    for p, L in S.INTRARI.items():
        D = P if p == "propriu" else Q
        med, ab = invatare.norme(D["X"], D["scara"])         # istoricul de mai jos nu are știri: mașina ține mute coloanele care nu s-au mișcat
        R = [[(h.normal(size=(len(L), 16)), h.normal(size=16)), (h.normal(size=(16, 10)), h.normal(size=10))] for _ in range(3)]
        parti[p] = retea.parte(L, S.GRUP[p], med, ab, R, om=S.OM[p])
    C = retea.creier(S.ID, "simt", parti)
    retea.salveaza(T / "ev.npz", C)
    C = retea.incarca(T / "ev.npz", S.INTRARI)
    v = viu(d, int(grila[30]))
    w = {x: v[x].copy() for x in ("X", "Xf")}
    w["X"][:, S.STIRI["propriu"]], w["Xf"][:, S.STIRI["factor"]] = 5e6, np.nan
    B = np.ones((len(PIETE), 5), "f4")
    a, b = (retea.calculeaza(C, x["X"], v["ok"], x["Xf"], CLASA, B, B, B) for x in (v, w))
    ok(all(np.array_equal(x, y) for x, y in zip(a, b)) and np.abs(a[0]).max() > 0 and not a[2][~v["ok"]].any(), "știrile sunt mute: orice ar veni pe viu, creierul spune același lucru; unde nu e eveniment, masca e 0")

    # ---------- viteza ----------
    P2 = [{"simbol": f"PF_M{i}USD", "baza": f"M{i}", "clasa": "moneda"} for i in range(451)]
    t1 = T0 + 30 * ZI
    G2 = [anunt("bybit", f"New listing: M{g.randrange(600)}USDT Perpetual Contract", t1 - g.random() * 15 * ZI) for _ in range(400)] + [{**ev("știre", "s", [f"M{g.randrange(451)}"], .1, 2, t1 - 9, i), "sursa": "stiri", "t_aflat": t1 - g.random() * 8 * ZI} for i in range(7000)] + K
    c = SimpleNamespace(t=t1, piete=P2, M=451, clasa=np.zeros(451, int), oracol=SimpleNamespace(evenimente=lambda ore=24, feluri=None: [e for e in G2 if feluri is None or e["fel"] in feluri]))
    m = []
    for _ in range(5):
        a = time.perf_counter()
        S.intrari(c)
        m.append(time.perf_counter() - a)
    ok(min(m) < .2, f"451 de piețe, 7.000 de știri și 400 de anunțuri în urmă: {1000 * min(m):.0f} ms")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(T, ignore_errors=True)
