"""Simțul „Lumea”: aceleași intrări din istoric și de pe viu (prin baza adevărată a colectorului), programul piețelor, nimic din viitor, surse lipsă, sămânța, cititorul coreean. Fără internet, câteva secunde."""
import json
import math
import sys
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai.oracol import citire  # noqa: E402
from pariuai.oracol.baza import Baza  # noqa: E402
from pariuai.oracol.cititori import Asteapta, cota_upbit  # noqa: E402
from pariuai.straturi import comun as C  # noqa: E402
from pariuai.straturi.simturi import bare as B, lume as L  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="lume_"))
ORA, ZI = 3600, 86400
Baza.SINCRON = "OFF"
SFARSIT = C.t_utc("2026-11-10 14:00")                         # marți; cu 45 de zile înainte: și un weekend de trecere la ora de iarnă


class _Oracol:
    """Oracolul din memorie, așa cum îl descrie VIU.md; dacă procesul viu e în depozit, se folosește chiar al lui."""

    def __new__(cls, dosar, t):
        try:
            from pariuai.straturi.viu import OracolViu
        except ImportError:
            return super().__new__(cls)
        o = OracolViu(dosar, [])
        o.la_zi(t)
        return o

    def __init__(self, dosar, t):
        self.d, self.t, self.tine = dosar, int(t), {}

    def la_zi(self, t):
        self.t = int(t)

    def _r(self, s, p):
        if (s, p) not in self.tine:
            self.tine[s, p] = citire.serie(s, p, 0, dosar=self.d)
        return [x for x in self.tine[s, p] if x[0] <= self.t and x[2] is not None]

    def serie(self, s, p, ore=24):
        R = [x for x in self._r(s, p) if x[0] > self.t - ore * ORA]
        return np.array([x[0] for x in R], "i8"), np.array([x[2] for x in R], float)

    def la(self, s, p, cel_mult_s=None, inapoi_s=0):
        t = self.t - inapoi_s
        R = [x for x in self._r(s, p) if x[0] <= t]
        return None if not R or (cel_mult_s is not None and t - R[-1][0] > cel_mult_s) else R[-1][2]


def _lume(zile=45):
    """O lume inventată: fiecare serie, la fiecare oră fixă și 20 de secunde, plus la jumătatea orei; scrisă în baza adevărată și păstrată și ca liste."""
    g = np.random.default_rng(5)
    t = np.sort(np.concatenate([np.arange(SFARSIT - zile * ZI, SFARSIT + 2 * ORA, ORA) + x for x in (20, 1790)]))
    V = {}
    for n, (serie, piata, _pr, _v) in L.SERII.items():
        a_doua = next((k for k in V if L.SERII[k][:2] == (serie, piata)), None)
        if a_doua:                                           # aceeași serie, cu alt program (acțiunile: în programul bursei și zi și noapte)
            V[n] = V[a_doua]
            continue
        x = np.cumsum(g.standard_normal(len(t))) * .003
        V[n] = {"kraken_pret": 300 * np.exp(x), "dvol": 55 * np.exp(3 * x), "inclinare_30z": 20 * x, "stabile_usd": 2.8e11 * np.exp(x / 20), "frica_lacomie": np.clip(np.round(50 + 300 * x), 1, 99),
                "coinbase_prima": x / 30, "upbit_prima": x / 5, "cota_upbit": 5 * x - 2, "vizite_wikipedia": np.round(900 * np.exp(5 * x)) + 1}[serie]
    b = Baza(TMP / "oracol")
    pasi = {s: 60 for s, *_ in L.SERII.values()}
    for i, ti in enumerate(t):
        if i % 97 != 5:                                      # din când în când colectorul nu a scris nimic
            b.scrie([("proba", float(ti), [], [(s, p, None, v) for (s, p), v in {L.SERII[n][:2]: float(V[n][i]) for n in L.SERII}.items()], pasi)])
    b.inchide()
    bun = np.arange(len(t)) % 97 != 5
    return t[bun], {n: np.array([float(f"{x:.7g}") for x in v[bun]]) for n, v in V.items()}


T_, V_ = _lume()
PIETE = [{"simbol": "PF_XBTUSD", "baza": "BTC", "clasa": "moneda"}, {"simbol": "PF_FETUSD", "baza": "FET", "clasa": "moneda"}, {"simbol": "PF_ZRXUSD", "baza": "ZRX", "clasa": "moneda"},
         {"simbol": "PF_NVDAXUSD", "baza": "NVDAX", "clasa": "actiune"}, {"simbol": "PF_XAUUSD", "baza": "XAU", "clasa": "marfa"}, {"simbol": "PF_US100USD", "baza": "US100", "clasa": "indice"}]
BETA = np.arange(30, dtype=float).reshape(6, 5) / 10
ORE = SFARSIT // ORA * ORA - ORA * np.arange(45 * 24, -1, -1)      # orele întregi și prețurile piețelor la ele, ca în `bare.Cadru`; NVDAX și BTC au lipsuri
PRET = np.cumsum(np.random.default_rng(8).standard_normal((len(ORE), 6)), 0) * .004
PRET[:300, 3], PRET[700:705, 0] = np.nan, np.nan
ORELE = [0]                                                  # de câte ori s-au cerut


def _din_clipa(c):
    ORELE[0] += 1
    q = ORE <= c.t
    return SimpleNamespace(ot=ORE[q], O={"c": PRET[q]}), np.arange(6)


B.din_clipa = _din_clipa


def _clipa(oracol, t):
    oracol.la_zi(t)
    return SimpleNamespace(t=t, piete=PIETE, M=len(PIETE), clasa=C.clase(PIETE), beta=BETA, oracol=oracol)


def _istoric(pana_la, taie=None):
    """Drumul de la învățat: tabelul întreg, din liste."""
    st = L.Stare(pana_la, 45 * 24 + 1)
    q = T_ <= (taie or pana_la)
    for n in L.SERII:
        st.pune(n, T_[q], V_[n][q])
    return st, L.calculeaza(st.X)


def _legaturi(t):
    """Legăturile zilei, pe drumul de la învățat: orele din arhivă și tabelul întreg."""
    d0 = (t - 1) // ZI * ZI
    st, _ = _istoric(d0)
    i = int(np.searchsorted(ORE, d0))
    return L.legaturi(PRET[i - L.ORE_LEG:i + 1], np.array([0, 1, 2, 1])[C.clase(PIETE)], L.lumea_pe_ore(st.X)[-L.ORE_LEG:])


def _din_istoric(st, K, t):
    n = len(PIETE)
    return L.factor(K, st, np.array([t]))[0], L.propriu(K, st, np.full(n, t), C.clase(PIETE), BETA[:, L.BETA_H], L.locuri([p["baza"] for p in PIETE]), _legaturi(t))


def _la_fel(a, b):
    return (np.isfinite(a) == np.isfinite(b)).all() and np.nanmax(np.abs(a - b), initial=0) < 1e-6


def test_numele():
    for p, N in L.INTRARI.items():
        assert len(set(N)) == len(N), p
        for x in N:
            assert L.om(x) and L.grup(x), x
    assert len(L.INTRARI["factor"]) == 43 and len(L.INTRARI["propriu"]) == 32 and L.BETA_H == C.ORIZONTURI.index(240)
    assert L.ID in C.SIMTURI and set(L.PRIMA) <= set(L.MONEDE_PROPRII)
    forme = {"exp": 3, "ln1p": 3, "lin": 3, "semn": 3, "raport": 3, "scor": 3, "da_nu": 1, "ora": 1, "zi": 1}      # cele din VIU.md, cu câte părți are fiecare
    assert {p: list(v) for p, v in L.VALORI.items()} == L.INTRARI and all(len(v) == forme[v[0]] for d in L.VALORI.values() for v in d.values())
    assert [m for m in L.SERII if m.startswith("cb_")] == ["cb_BTC", "cb_ETH"]      # la monedele rare arhiva Coinbase vede în viitor: numai cele două, curate


def test_programul():
    d = lambda pr, *z: [bool(x) for x in L.deschis(pr, np.array([C.t_utc(a) for a in z]))]
    # iarna: contractele futures se închid vineri la 22:00 UTC și se redeschid duminică la 23:00; pauză zilnică 22–23. Vara: cu o oră mai devreme
    assert d("cme", "2026-01-09 22:00", "2026-01-09 23:00", "2026-01-11 23:00", "2026-01-12 00:00", "2026-01-13 22:00", "2026-01-13 23:00", "2026-01-14 00:00") == [True, False, False, True, True, False, True]
    assert d("cme", "2026-07-10 21:00", "2026-07-10 22:00", "2026-07-12 22:00", "2026-07-12 23:00", "2026-07-14 22:00") == [True, False, False, True, False]
    assert d("actiuni", "2026-07-10 08:00", "2026-07-10 09:00", "2026-07-11 00:00", "2026-07-11 01:00", "2026-01-09 09:00", "2026-01-09 10:00") == [False, True, True, False, False, True]
    assert d("valute", "2026-07-10 21:00", "2026-07-10 22:00", "2026-07-12 22:00", "2026-07-11 12:00", "2026-07-14 22:00") == [True, False, True, False, True] and d("mereu", "2026-07-11 12:00") == [True]
    # ora de vară în America: 8.03.2026 – 1.11.2026
    assert [int(L.ora_ny(C.t_utc(z))[0]) // 60 for z in ("2026-03-06 14:30", "2026-03-09 13:30", "2026-10-30 13:30", "2026-11-02 14:30")] == [570] * 4
    c = lambda pr, z: time.strftime("%d %H:%M", time.gmtime(int(L.clipa(pr, C.t_utc(z)))))
    assert c("actiuni", "2026-07-10 15:00") == "10 14:30" and c("actiuni", "2026-07-10 13:00") == "10 13:00" and c("actiuni", "2026-07-10 20:00") == "10 20:00"
    assert c("ieri", "2026-07-10 00:00") == "10 00:00" and c("ieri", "2026-07-10 00:01") == "10 00:00" and c("ieri", "2026-07-10 23:59") == "10 00:00"
    assert c("zilnic", "2026-07-10 02:00") == "09 01:00" and c("zilnic", "2026-07-10 01:00") == "08 01:00" and c("vizite", "2026-07-10 11:00") == "09 12:00" and c("vizite", "2026-07-10 12:00") == "10 12:00"


def test_ceasul():
    N = {n: i for i, n in enumerate(L.CEAS)}
    x = L.ceas([C.t_utc(z) for z in ("2026-07-10 14:00", "2026-07-11 14:00", "2026-07-10 08:00", "2026-07-10 07:45", "2026-07-06 03:00")])
    assert x[:, N["america"]].tolist() == [1, 0, 0, 0, 0] and x[:, N["weekend"]].tolist() == [0, 1, 0, 0, 0] and x[:, N["vineri"]].tolist() == [1, 0, 1, 1, 0] and x[:, N["asia"]].tolist() == [0, 0, 0, 1, 1]
    assert x[2, N["expirare_optiuni"]] == 1 and .98 < x[3, N["expirare_optiuni"]] < 1 and x[0, N["expirare_optiuni"]] == 0 and x[2, N["pana_la_decontare"]] == 0 and abs(x[3, N["pana_la_decontare"]] - 7.75 / 8) < 1e-9


def test_paritatea_istoric_viu():
    """Aceleași cifre, din listele de la învățat și din baza colectorului: la ore fixe, între ele, la orice minut, noaptea, în weekend, la miezul nopții; un singur proces care merge înainte și unul abia pornit."""
    tine, tine2, oracol = L.Tabel(TMP / "fara.npz"), L.Tabel(TMP / "fara.npz"), _Oracol(TMP / "oracol", SFARSIT - 80 * ORA)
    vazut = 0
    for z in range(-80, 1, 2):
        t = SFARSIT + z * ORA + (0, 900, 1020, 2700, 60)[z // 2 % 5]
        c = _clipa(oracol, t)
        L._tabel, L._la_zi, L._piete, L._leg = tine, tine2, (None, None), L._leg
        a = L.intrari(c)
        st, K = _istoric(t)
        f, p = _din_istoric(st, K, t)
        assert a["Xf"].shape == (4, 43) and a["X"].shape == (6, 32) and a["X"].dtype == a["Xf"].dtype == np.float32
        assert _la_fel(a["Xf"], f) and _la_fel(a["X"], p), (z, [(n, float(x), float(y)) for n, x, y in zip(L.INTRARI["factor"], a["Xf"][0], f[0]) if not (abs(x - y) < 1e-6 or (x != x and y != y))][:5])
        assert a["ok"].all() == K["ok"][-1]
        vazut += int(np.isfinite(f).sum())
        if z % 16 == 0:                                      # după o repornire: același lucru
            L._tabel, L._la_zi, L._piete, L._leg = L.Tabel(TMP / "fara.npz"), L.Tabel(TMP / "fara.npz"), (None, None), (None, None, None)
            b = L.intrari(_clipa(_Oracol(TMP / "oracol", t), t))
            assert _la_fel(a["Xf"], b["Xf"]) and _la_fel(a["X"], b["X"])
    assert vazut > 40 * 4 * 40                               # aproape toate intrările chiar au valori
    x = dict(zip(L.INTRARI["propriu"], p.T))
    assert np.isnan(x["prima_coreea_moneda"][0]) and np.isfinite(x["prima_coreea_moneda"][1]) and np.isfinite(x["graba_coreeana"][2]) and np.isnan(x["graba_coreeana"][3]) and np.isfinite(x["atentie"][:2]).all()
    assert x["clasa_actiune"].tolist() == [0, 0, 0, 1, 0, 0] and np.allclose(x["beta"], BETA[:, 3])
    assert np.isfinite(p[:, [L.INTRARI["propriu"].index("legat_" + k) for k in L.LEG]]).all() and ORELE[0] < 12      # legăturile se socotesc o dată pe zi, nu în fiecare minut


def test_legaturile():
    """O piață care se mișcă odată cu aurul se vede legată de aur și de nimic altceva; una fără legătură stă aproape de zero; ce e prea tânără sau ce nu se știe din lume lipsește."""
    g = np.random.default_rng(3)
    lume, clasa = g.standard_normal((672, 6)) * .003, g.standard_normal(672) * .01
    r = clasa[:, None] + g.standard_normal((672, 40)) * .01
    r[:, 0] += 3 * lume[:, 2]
    c = np.concatenate([np.zeros((1, 40)), np.cumsum(r, 0)])
    c[:560, 1] = np.nan
    lume[:, 4] = np.nan
    o = L.legaturi(c, np.zeros(40, int), lume)
    assert o.shape == (40, 6) and .4 < o[0, 2] < .75 and np.abs(o[2:, 2]).max() < .2 and np.abs(o[0, [0, 1, 3, 5]]).max() < .15 and np.isnan(o[1]).all() and np.isnan(o[:, 4]).all()
    assert np.allclose(np.delete(L.legaturi(c * 2, np.zeros(40, int), lume * 5), 4, 1), np.delete(o, 4, 1), equal_nan=True)      # nu contează cât de tare se mișcă, ci cât de împreună


def test_nimic_din_viitor():
    """Ce s-a aflat după t nu schimbă nimic la t; iar rândul de la t nu se mai schimbă când trec orele."""
    t = SFARSIT - 30 * ORA
    st, K = _istoric(SFARSIT)
    s2, K2 = _istoric(SFARSIT, taie=t)
    a, b = _din_istoric(st, K, t), _din_istoric(s2, K2, t)
    assert _la_fel(a[0], b[0]) and _la_fel(a[1], b[1])
    k = int(st.rand(t))
    assert not np.array_equal(K["G"][k + 5], K2["G"][k + 5], equal_nan=True)      # proba chiar taie ceva


def test_inapoi_in_timp():
    """Un tabel cerut pentru o clipă mai veche nu păstrează nimic din ce știa deja."""
    T, o = L.Tabel(TMP / "fara.npz"), _Oracol(TMP / "oracol", SFARSIT)
    T.la(o, SFARSIT)
    t = SFARSIT - 5 * ORA + 420
    o.la_zi(t)
    K, st = T.la(o, t)
    s2, K2 = _istoric(t)
    assert _la_fel(L.factor(K, st, np.array([t])), L.factor(K2, s2, np.array([t])))


def test_fara_date():
    o = SimpleNamespace(serie=lambda s, p, ore=24: (np.zeros(0, "i8"), np.zeros(0)), la=lambda s, p, cel_mult_s=None, inapoi_s=0: None)
    L._tabel, L._la_zi, L._piete, L._leg = L.Tabel(TMP / "fara.npz"), L.Tabel(TMP / "fara.npz"), (None, None), (None, None, None)
    for t in (SFARSIT, SFARSIT + ORA):
        a = L.intrari(SimpleNamespace(t=t, piete=PIETE, M=6, clasa=C.clase(PIETE), beta=np.full((6, 5), np.nan), oracol=o))
        assert not a["ok"].any() and np.isnan(a["Xf"][:, :len(L.GLOBALE)]).all() and np.isfinite(a["Xf"][:, len(L.GLOBALE):len(L.GLOBALE) + 9]).all()


def test_o_sursa_care_tace():
    """Fără opțiuni și fără Coreea: intrările lor lipsesc (NaN), restul rămân, simțul vorbește; fără BTC nu mai vorbește."""
    st, _ = _istoric(SFARSIT)
    G = lambda K, n: K["G"][-1, L.GLOBALE.index(n)]
    st.X[-200:, [L.S["dvol_btc"], *(L.S["kr_" + m] for m in L.PRIMA)]] = np.nan
    K = L.calculeaza(st.X)
    assert np.isnan(G(K, "vol_btc")) and np.isnan(G(K, "prima_coreea")) and np.isfinite(G(K, "prima_coinbase")) and np.isfinite(G(K, "aur_1z")) and K["ok"][-1]
    st.X[-3:, L.S["m_BTC"]] = np.nan
    assert not L.calculeaza(st.X)["ok"][-1]


def test_samanta():
    """Ce lipsește din bază vine din sămânță; unde știu amândouă, contează baza."""
    st, _ = _istoric(SFARSIT)
    nume = ["aur", "m_BTC", "dvol_btc"]
    np.savez_compressed(TMP / "samanta.npz", t0=st.t[0], nume=np.array(nume), X=np.where(np.isfinite(st.X[:-100, [L.S[n] for n in nume]]), 7.0, np.nan).astype("f4"))
    T, o = L.Tabel(TMP / "samanta.npz"), _Oracol(TMP / "oracol", SFARSIT)
    ser = o.serie
    o.serie = lambda s, p, ore=24: (lambda a, b: (a[a > SFARSIT - 400 * ORA], b[a > SFARSIT - 400 * ORA]))(*ser(s, p, ore=ore))      # colectorul merge numai de 400 de ore
    T.la(o, SFARSIT)
    x = T.st.X[:, L.S["m_BTC"]]
    assert (x[:-402] == 7).mean() > .95 and not (x[-395:] == 7).any() and np.isnan(T.st.X[:-402, L.S["m_ETH"]]).all()


def test_iuteala():
    P = [{"simbol": f"PF_{i}USD", "baza": L.MONEDE_PROPRII[i % len(L.MONEDE_PROPRII)], "clasa": C.CLASE[i % 4]} for i in range(451)]
    o = _Oracol(TMP / "oracol", SFARSIT)
    L._tabel, L._la_zi, L._piete, L._leg = L.Tabel(TMP / "fara.npz"), L.Tabel(TMP / "fara.npz"), (None, None), (None, None, None)
    c = SimpleNamespace(t=SFARSIT, piete=P, M=451, clasa=C.clase(P), beta=np.ones((451, 5)), oracol=o)
    L.intrari(c)
    c.t += 60
    d = []
    for _ in range(5):
        a = time.perf_counter()
        L.intrari(c)
        d.append(time.perf_counter() - a)
    assert min(d) < .05, d                                   # aceeași clipă
    d = []
    for _ in range(5):
        c.t += 60
        o.la_zi(c.t)
        a = time.perf_counter()
        L.intrari(c)
        d.append(time.perf_counter() - a)
    print("   un minut nou:", round(1000 * min(d)), "ms")
    assert min(d) < (.6 if type(o) is _Oracol else .2), d    # un minut nou, cu tot cu tabelul


def test_cititorul_coreean():
    U = [{"market": "KRW-BTC", "trade_price": 150e6, "acc_trade_price_24h": 3e11}, {"market": "KRW-FET", "trade_price": 500.0, "acc_trade_price_24h": 1.5e10}, {"market": "KRW-NUARE", "trade_price": 1.0, "acc_trade_price_24h": 1e9},
         {"market": "BTC-FET", "trade_price": 1e-6, "acc_trade_price_24h": 5.0}, {"market": "KRW-PEPE", "trade_price": .01, "acc_trade_price_24h": 3e9}]
    B = [{"symbol": "BTCUSDT", "lastPrice": "100000", "quoteVolume": "2000000000"}, {"symbol": "FETUSDT", "lastPrice": "0.33", "quoteVolume": "5000000"}, {"symbol": "1000PEPEUSDT", "lastPrice": "0.01", "quoteVolume": "1000000"},
         {"symbol": "FETBTC", "lastPrice": "1", "quoteVolume": "9e15"}]
    net = SimpleNamespace(json=lambda a, **k: U if "upbit" in a else B)
    c = cota_upbit.Cititor()
    try:
        c.citeste(net, 0)
        raise AssertionError("trebuia să aștepte lista contractelor")
    except Asteapta:
        pass
    c.comun["contracte"] = {"BTC", "FET", "PEPE", "ETH"}
    E, S = c.citeste(net, 0)
    v = {p: x for _, p, _, x in S}
    assert not E and set(v) == {"BTC", "FET", "PEPE"} and abs(v["FET"] - math.log(1.5e10 / 1500 / 5e6)) < 1e-9 and abs(v["PEPE"] - math.log(2.0)) < 1e-9 and {s for s, *_ in S} == set(c.serii)
    assert all(g in c.gazde for g in ("api.upbit.com", "data-api.binance.vision")) and "FET" not in L.GRABA and L.SERII["vk_BTC" if "BTC" in L.GRABA else "vk_ETH"][0] == "cota_upbit"
    json.dumps(c.tine)


if __name__ == "__main__":
    for nume, f in list(globals().items()):
        if nume.startswith("test_"):
            t0 = time.time()
            f()
            print("ok:", nume, f"{time.time() - t0:.1f}s")
