import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[ȘTIRI] 21 — Căutările Bing și GDELT continuă după repornire (10.12.2026, rularea 25).

Aplicația repornește la fiecare actualizare (41 de porniri în 24 h pe 9–10.12, mediana 22 min între ele). Rotația Bing
(27 de grupuri de nume, câte o cerere la ~2 min) și cea GDELT (20 de grupuri) porneau de fiecare dată de la primul
grup, deci grupurile de la coadă nu erau căutate aproape niciodată: pe memoria de la 10.12, 15:24 UTC, 9 din cele 27
de grupuri Bing (RSR…SNX, SOON…STRK, STX…SYRUP, TAO/TIA/TLM/TRB, TRUMP/TRX/UNI/VIRTUAL, WIF/WLD/WLFI, XLM/XMR/XPL,
XTZ…ZK, ZRO) nu fuseseră căutate niciodată de la introducerea Bing (10.12, ~09:05 UTC), alte 6 de 5 h, iar căutarea pe
o singură monedă relua aceeași monedă (TRUMP, INJ) după fiecare repornire.
Acum rotațiile pornesc de la grupul căutat cel mai demult, după `surse_stiri.ultima_incercare` lăsată de instanța de
dinainte; fără istoric, ordinea e exact cea de până acum.
Rulează: python tests/test_stiri_21.py"""
import os
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TMP = tempfile.mkdtemp(prefix="pariuai_stiri21_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import stiri_bing as sb  # noqa: E402
from pariuai import stiri_gdelt as sg  # noqa: E402
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai.news import NewsBrain  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []

# Piețele urmărite pe 10.12.2026 (178 de baze, din lumânările ultimelor 24 h).
BAZE = ("AAPLX AAVE ADA ALGO ALICE AMZNX APE APT ARB ARC ASTER ATOM AVAX AXS BAT BCH BICO BIO BNB BOME BONK BRENTOIL "
        "BRETT BTC C98 CAKE CATI CFG CFX CHF CHILLGUY CHZ COINX COMP COOKIE CRCLX CRO CRV CSPR CTSI CVX DASH DEXE DOGE "
        "DOT DYDX EGLD EIGEN ENA ENS ETC ETH ETHFI EUR FARTCOIN FET FIL FLOKI FLOW GALA GBP GLDX GOAT GOOGLX GPS GRASS "
        "GRT HBAR HOODX HYPE ICP IMX INJ IOTX JASMY JTO JUP KAIA KAITO KAS LDO LINK LPT LTC LUNA2 MANA MELANIA METAX MEW "
        "MNT MOG MON MOODENG MORPHO MOVR MSTRX MUBARAK NATGAS NEAR NEIRO NIGHT NOT NVDAX ONDO OP OPEN OPENAIX OPN ORDI "
        "PAXG PENDLE PENGU PEPE POL POPCAT PORTAL PUMP PYTH QNT QQQX QTUM RAY RENDER RIVER ROSE RSR RUNE SAGA SAND SEI "
        "SHIB SNX SOL SOON SPCXX SPK SPX SPYX STRK STX SUI SUPER SUSHI SYN SYRUP TAO TIA TLM TRB TRUMP TRX TSLAX TURBO "
        "UNI US100 USDC USDT VIRTUAL W WIF WLD WLFI WTIOIL XAG XAU XAUT XCU XLM XMR XPL XRP XTZ YFI ZEC ZEN ZIG ZK "
        "ZRO").split()
MARKETS = [{"base": b, "symbol": f"{b}/USD:USD"} for b in BAZE]

# Pornirile reale ale aplicației pe 10.12.2026 (UTC, din `log`: „… piețe urmărite”), de la prima cerere Bing (09:05)
# până la copia memoriei (15:24).
PORNIRI = ["09:05", "09:18", "09:41", "10:17", "10:41", "11:04", "11:18", "11:42", "12:07", "12:32", "12:56", "13:11",
           "13:36", "14:02", "14:28", "14:54", "15:10"]
SFARSIT = "15:24"
ZI0 = 1796860800.0  # 10.12.2026 00:00 UTC (s)


def t_s(hhmm: str) -> float:
    h, m = hhmm.split(":")
    return ZI0 + int(h) * 3600 + int(m) * 60


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def q(url):
    return parse_qs(urlsplit(url).query).get("q", [""])[0]


def ruleaza_porniri(st, cu_gdelt=True):
    """Pornirile reale, fiecare cu un NewsBrain nou pe aceeași memorie; o colectare la 2 minute. Cititorul e înlocuit
    (fără rețea), dar scrie starea sursei ca cel adevărat (`ultima_incercare`), iar `fetch_rss` o salvează în
    `surse_stiri`, de unde o citește instanța de după repornire. Întoarce [(ora s, cheie)] pentru Bing și GDELT."""
    ceas = [0.0]
    cereri = []
    orig = time.time
    time.time = lambda: ceas[0]
    try:
        for k, p in enumerate(PORNIRI):
            ceas[0] = t_s(p) + 5
            nb = NewsBrain(st, lambda: {})
            nb.set_markets(MARKETS)

            def citeste(surse, *a, _nb=nb, **kw):
                chei = []
                for sursa, url, _interval, _filtru in surse:
                    if sursa not in ("Bing", "GDELT") or (sursa == "GDELT" and not cu_gdelt):
                        continue
                    kk = ss.Cititor.cheie(sursa, url)
                    s = _nb.cititor.stare.setdefault(kk, {"cereri": 0, "reusite": 0})
                    s.update({"sursa": sursa, "url": url, "cereri": s["cereri"] + 1, "reusite": s["reusite"] + 1,
                              "ultima_incercare": int(ceas[0] * 1000), "ultima_reusita": int(ceas[0] * 1000),
                              "http": 200, "eroare": "", "itemi": 0})
                    chei.append(kk)
                    cereri.append((ceas[0], kk))
                return [], chei

            nb.cititor.citeste = citeste
            fin = t_s(PORNIRI[k + 1]) if k + 1 < len(PORNIRI) else t_s(SFARSIT)
            t = t_s(p) + 15
            while t < fin:
                ceas[0] = t
                nb.fetch_rss()
                t += 120
    finally:
        time.time = orig
    return cereri


def test_porniri_reale():
    st = Store(Path(TMP) / "porniri.db")
    cereri = ruleaza_porniri(st)
    gb = [sb.cheie(sb.url_grup(g[1])) for g in sb.grupuri(frozenset(BAZE))]
    gg = [sg.cheie(sg.url_grup(g[1])) for g in sg.grupuri(frozenset(BAZE))]
    assert len(gb) == 27 and len(gg) == 20, (len(gb), len(gg))
    fin = t_s(SFARSIT)
    ult = {}
    for t, k in cereri:
        ult[k] = max(ult.get(k, 0.0), t)
    bing_cautate = [k for k in gb if k in ult]
    gdelt_cautate = [k for k in gg if k in ult]
    coada = [sb.grupuri(frozenset(BAZE))[i][0] for i, k in enumerate(gb) if k not in ult]
    # pe codul vechi: grupurile 18–26 (RSR … ZRO) nu sunt căutate niciodată, ca pe calculator
    assert len(bing_cautate) == 27, f"grupuri Bing căutate {len(bing_cautate)}/27; niciodată: {coada}"
    varsta_h = max((fin - ult[k]) / 3600 for k in gb)
    assert varsta_h <= 2.0, varsta_h  # niciun grup necăutat de peste 2 h (fereastra Bing e de 12 h)
    assert len(gdelt_cautate) == 20, len(gdelt_cautate)
    assert max((fin - ult[k]) / 3600 for k in gg) <= 1.0  # fereastra GDELT e de 2 h
    # același buget: o cerere Bing și una GDELT la ~2 minute
    nb_ = sum(1 for _, k in cereri if k.startswith("Bing ("))
    assert 150 <= nb_ <= 200, nb_
    # surse_stiri ține ultima încercare a fiecărui grup
    rows = dict(st.query("SELECT cheie, ultima_incercare FROM surse_stiri WHERE cheie LIKE 'Bing (%'"))
    assert all(k in rows for k in gb)
    ok(f"pornirile reale 10.12 (17, 09:05–15:24 UTC): grupuri Bing căutate 27/27 (cod vechi 18/27, ca pe calculator), "
       f"cel mai vechi la {varsta_h:.1f} h; GDELT 20/20; aceeași rată de cereri ({nb_} Bing)")


def test_fara_istoric_ca_inainte():
    gr = [g[1] for g in sb.grupuri(frozenset(BAZE))]
    r = sb.Rotatie(pas_s=110)
    t = 1_000_000.0
    seq = [q(r.surse(BAZE, now=t + 120 * k)[0][1]) for k in range(len(gr) + 3)]
    assert seq == gr + gr[:3], "fără istoric: grupurile în ordinea de până acum"
    r2 = sb.Rotatie(pas_s=110)
    r2.surse(BAZE, now=0)
    r2.i, r2.ultima = 5, 0.0  # poziția pusă din afară (test_stiri_14) e respectată
    assert q(r2.surse(BAZE, now=t)[0][1]) == gr[5]
    g = sg.Rotatie(pas_s=110)
    ggr = [x[1] for x in sg.grupuri(frozenset(BAZE))]
    seqg = [parse_qs(urlsplit(g.surse(BAZE, now=t + 120 * k)[0][1]).query)["query"][0] for k in range(len(ggr) + 1)]
    assert seqg == ggr + ggr[:1]
    ok("fără istoric (prima pornire): Bing și GDELT în ordinea de până acum; poziția i e respectată")


def test_repornire_continua():
    gr = sb.grupuri(frozenset(BAZE))
    chei = [sb.cheie(sb.url_grup(g[1])) for g in gr]
    t = 2_000_000.0
    r = sb.Rotatie(pas_s=110)
    # instanța de dinainte a căutat grupurile 0–9 (cele mai noi la sfârșit); 10–26 niciodată
    r.inainte = {chei[i]: t - 3600 + 60 * i for i in range(10)}
    seq = [q(r.surse(BAZE, now=t + 120 * k)[0][1]) for k in range(17)]
    assert seq == [g[1] for g in gr[10:27]], seq[:3]
    # după ce toate au fost căutate: cel căutat cel mai demult (grupul 0, căutat la t-3600)
    assert q(r.surse(BAZE, now=t + 120 * 17)[0][1]) == gr[0][1]
    # moneda fără știre căutată acum 10 minute de instanța de dinainte nu se reia; vine următoarea
    lipsa = ["ZEC", "TRUMP", "INJ"]
    r2 = sb.Rotatie(pas_s=110)
    r2.inainte = {sb.cheie(sb.url_grup(sb.grup_moneda("ZEC")[1])): t - 600}
    assert q(r2.surse(BAZE, now=t, lipsa=lipsa)[0][1]) == sb.grup_moneda("TRUMP")[1]
    r2.surse(BAZE, now=t + 120, lipsa=lipsa)  # pas par: grup
    assert q(r2.surse(BAZE, now=t + 240, lipsa=lipsa)[0][1]) == "injective"
    # GDELT, la fel
    g = sg.Rotatie(pas_s=110)
    gg = sg.grupuri(frozenset(BAZE))
    g.inainte = {sg.cheie(sg.url_grup(x[1])): t - 100 for x in gg[:15]}
    assert sg.cheie(g.surse(BAZE, now=t)[0][1]) == sg.cheie(sg.url_grup(gg[15][1]))
    ok("după repornire: grupurile necăutate întâi, apoi cel mai vechi; moneda căutată acum 10 min nu se reia; GDELT la fel")


def test_newsbrain_citeste_istoricul():
    st = Store(Path(TMP) / "istoric.db")
    nb = NewsBrain(st, lambda: {})
    assert nb.bing.inainte == {} and nb.gdelt.inainte == {}  # memorie goală: fără istoric
    st.executemany("INSERT INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("Bing (zcash)", "Bing", "u", 1, 1, 1_796_917_000_000, 1_796_917_000_000, 200, "", 1, None, 900),
        ("GDELT (monero)", "GDELT", "u", 1, 0, 1_796_917_100_000, None, 429, "HTTP 429", None, None, 12000),
        ("CoinDesk", "CoinDesk", "u", 3, 3, 1_796_917_200_000, 1_796_917_200_000, 200, "", 20, None, 800),
    ])
    nb2 = NewsBrain(st, lambda: {})
    assert nb2.bing.inainte == {"Bing (zcash)": 1_796_917_000.0}, nb2.bing.inainte
    assert nb2.gdelt.inainte == {"GDELT (monero)": 1_796_917_100.0}  # și cererile eșuate (429) contează ca încercări
    ok("NewsBrain citește la pornire ultimele încercări Bing/GDELT din surse_stiri (secunde), numai pe cheile lor")


if __name__ == "__main__":
    t0 = time.time()
    fs = (test_fara_istoric_ca_inainte, test_repornire_continua, test_newsbrain_citeste_istoricul, test_porniri_reale)
    for f in fs:
        f()
    print(f"\n{len(PASSED)}/{len(fs)} verificări trecute ({time.time() - t0:.1f} s)")
    if len(PASSED) != len(fs):
        sys.exit(1)
