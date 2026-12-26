import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""25.12.2026. Cititorii colectorului (pariuai/oracol/cititori), pe răspunsuri în forma adevărată a fiecărei surse (din documentație sau citite pe viu), servite de un calculator fals de pe aceeași mașină.
Fără rețea adevărată și fără așteptări: ceasul e fals, citirile se cer una câte una."""
import json
import math
import os
import random
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.oracol import cititori, incearca, masuri, unelte as U  # noqa: E402
from pariuai.oracol.net import Net  # noqa: E402

T, n = Path(tempfile.mkdtemp(prefix="oracol_c_")), 0


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m)


# ---------- internetul fals: (gazdă, începutul căii) -> răspuns (dicționar, text sau funcție de cale și corp) ----------
LUME, CERERI = {}, []


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _raspunde(self, corp=None):
        g, _, cale = self.path[1:].partition("/")
        CERERI.append((self.command, g, "/" + cale, corp, dict(self.headers)))
        r = next((v for (h, c), v in LUME.items() if h == g and ("/" + cale).startswith(c)), None)
        r = r("/" + cale, corp) if callable(r) else r
        b = b"" if r is None else r.encode() if isinstance(r, str) else json.dumps(r).encode()
        self.send_response(404 if r is None else 200)
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        self._raspunde()

    def do_POST(self):
        self._raspunde(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))

    def log_message(self, *a):
        pass


srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PROBA = f"http://127.0.0.1:{srv.server_address[1]}"
OPRITI = []
BUNE, RELE = cititori.incarca(opriti=OPRITI)
C = {c.id: c for c in BUNE + OPRITI}                         # și cei opriți se verifică: codul lor rămâne bun


def cititor(id_, **k):
    """Un cititor nou, ca la pornire, cu rețeaua falsă și cu memoria dată."""
    c = type(C[id_])()
    for a, b in k.items():
        setattr(c, a, b)
    return c, Net(c.gazde, proba=PROBA)


def tura(c, net, acum):
    """O tură întreagă, cu toate feliile ei."""
    E, S, c.continua = [], [], 0
    while c.continua is not None:
        c.continua = None
        e, x = c.citeste(net, acum)
        E, S = E + e, S + x
    return E, S


try:
    ok(not RELE and {"kraken_tickere", "kraken_spot", "hyperliquid", "prima_coinbase", "prima_upbit", "stiri", "frica_lacomie", "monede_stabile", "fonduri_etf", "calendar", "polymarket", "binance_finantare", "binance_pozitii", "deribit", "deblocari", "rezerve_burse", "clasament_aplicatii", "vizite_wikipedia", "presa_lumii",
                    "anunturi_binance", "anunturi_upbit", "anunturi_bithumb", "anunturi_okx", "anunturi_bybit", "anunturi_kucoin", "anunturi_coinbase"} <= {c.id for c in BUNE}, "toți cititorii se încarcă", RELE)
    ok({c.id for c in OPRITI} == {"coingecko", "geckoterminal", "balene", "anunturi_bwenews"} and all(len(c.oprit) > 40 for c in OPRITI), "cei opriți rămân în depozit, cu motivul scris, și nu sunt chemați", [(c.id, c.oprit) for c in OPRITI])
    ok(all(c.nume != "?" and c.ritm_s >= 15 and isinstance(c.gazde, dict) and all(p >= .05 for p in c.gazde.values()) and all(p in (0, 1) or p >= 60 for p in c.serii.values()) for c in BUNE), "fiecare cu nume, ritm, gazde cu pauză și serii cu pas")

    # ---------- măsurile: ce e ieșit din comun ----------
    ok([masuri.tarie(x, (6, 8, 12, 18)) for x in (5.9, 6, 7, 8, 12, 17.9, 18, 99)] == [0, 2, 2.5, 3, 4, 5.0, 5.0, 5.0], "tăria crește de la 2 la 5 între praguri", [masuri.tarie(x, (6, 8, 12, 18)) for x in (5.9, 6, 7, 8, 12, 17.9, 18, 99)])
    rng, M = random.Random(5), masuri.Miscari("pe Kraken")
    P, vol, t0 = {f"M{i}": 10.0 + i for i in range(20)}, {f"M{i}": 1e6 for i in range(20)}, 1798300000
    E = []
    for k in range(200):                                     # trei ore liniștite: 0,1% pe minut
        P = {p: v * math.exp(rng.gauss(0, .001)) for p, v in P.items()}
        E += M.vezi(t0 + 60 * k, {p: (v, vol[p], 5e5 / v * 10) for p, v in P.items()})
    ok(E == [], "piața obișnuită nu face niciun eveniment", E)
    t = t0 + 60 * 200
    P["M3"] *= 1.06
    vol["M4"] *= 1.12
    E = M.vezi(t, {p: (v, vol[p], 5e5 / v * 10 * (1.2 if p == "M5" else 1)) for p, v in P.items()})
    F = {e["fel"]: e for e in E}
    ok(sorted((e["fel"], *e["piete"]) for e in E) == [("poziții", "M5"), ("preț", "M3"), ("volum", "M4")], "un salt de preț, unul de volum și unul de poziții, fiecare pe piața lui", E)
    ok(F["preț"]["sens"] == 1 and F["preț"]["tarie"] == 5 and "M3 a urcat cu" in F["preț"]["titlu"] and F["volum"]["date"]["pe_scurt"] == "un volum de 12 ori mai mare" and F["poziții"]["sens"] is None
       and "au crescut cu 20%" in F["poziții"]["titlu"], "cu sens, tărie și o propoziție pentru om", E)
    E = [e for k in range(1, 20) for e in M.vezi(t + 60 * k, {p: (v, vol[p], 5e5 / v * 10) for p, v in P.items()})]
    ok(not [e for e in E if e["piete"] == ["M3"] and e["fel"] == "preț"] and len(E) <= 2, "același lucru nu se spune din nou în fiecare minut", E)
    E = M.vezi(t + 60 * 20, {p: (v * .97, vol[p], None) for p, v in P.items()})
    ok(len(E) == 1 and E[0]["piete"] == [] and E[0]["sens"] == -1 and "Toată piața coboară deodată: 19 piețe" in E[0]["titlu"], "când cade toată piața: un singur eveniment, nu douăzeci", E)
    M2 = masuri.Miscari()
    M2.reia("X", [(t0 + 60 * k, None, 5 * math.exp(.002 * math.sin(k))) for k in range(300)])
    ok(M2.var["X"][1] >= 290 and .05 < math.sqrt(M2.var["X"][0]) < .5, "după o repornire, obișnuitul fiecărei piețe se ia din istorie", M2.var)
    ok(masuri.finantare("A", .0004, "pe Kraken", t) is None and masuri.finantare("A", -.0031, "pe Kraken", t)["tarie"] in (4.5, 4.6)
       and "cine stă SHORT plătește 0,31% pe oră (cam 7,4% pe zi)" in masuri.finantare("A", -.0031, "pe Kraken", t)["titlu"], "finanțarea ieșită din comun", masuri.finantare("A", -.0031, "pe Kraken", t))

    # ---------- Kraken Futures: forma exactă, citită pe viu pe 24.12 ----------
    def contract(s, **k):
        return {**{"symbol": s, "last": 48996, "lastTime": "2026-12-24T22:42:32.679293776Z", "tag": "perpetual", "pair": "XBT:USD", "markPrice": 48992.44009089957, "bid": 48998, "bidSize": .0424, "ask": 48999, "askSize": .0096,
                   "vol24h": 9771.4952, "volumeQuote": 475289791.325, "openInterest": 2290.6227, "open24h": 47023, "high24h": 49923, "low24h": 46857, "vwap24h": 48640.436452857284, "lastSize": .0596,
                   "fundingRate": .1620501677869838, "fundingRatePrediction": .22119349283359968, "relativeFundingRate": 3.336820833333e-06, "suspended": False, "indexPrice": 48990.8, "postOnly": False, "change24h": 4.2}, **k}
    K = [contract("PF_XBTUSD"), contract("PF_FETUSD", markPrice=.812, openInterest=2.5e6, volumeQuote=9e5, fundingRate=-.0031 * .812, change24h=-6.1), contract("PF_AAPLXUSD", markPrice=346.5, openInterest=900, volumeQuote=8e5, fundingRate=.001),
         {"symbol": "FF_SOLUSD_261225", "markPrice": 60.8, "last": 60.49}, {"symbol": "rr_xbtusd", "last": 48000}, contract("PF_STRICATUSD", markPrice=None)]
    LUME["futures.kraken.com", "/derivatives/api/v3/tickers"] = lambda c, b: {"result": "success", "serverTime": "2026-12-24T22:42:34.075Z", "tickers": K}
    c, net = cititor("kraken_tickere")
    acum = 1798152155.0
    E, S = c.citeste(net, acum)
    S = {(a, b): (tp, v) for a, b, tp, v in S}
    ok(S["kraken_pret", "BTC"] == (1798152154.075, 48992.44009089957) and abs(S["kraken_finantare", "BTC"][1] - 3.3077e-6) < 1e-9 and abs(S["kraken_pozitii", "FET"][1] - 2.03e6) < 1 and ("kraken_pret", "AAPLX") in S
       and not [k for k in S if k[1] in ("SOL", "STRICAT")] and c.comun["contracte"] == {"BTC", "FET", "AAPLX"}, "Kraken: preț, volum, poziții în dolari și finanțare pe oră, numai pentru contractele perpetue", S)
    ok(len(E) == 1 and E[0]["fel"] == "finanțare" and E[0]["piete"] == ["FET"] and "FET, −6,1%" in c.text, "finanțarea lui FET iese din comun; textul pentru ecran", E, c.text)
    K.append(contract("PF_NOUAUSD"))
    K[1]["suspended"] = True
    E = [e for e in c.citeste(net, acum + 60)[0] if e["fel"] == "contract"]
    ok([e["titlu"] for e in E] == ["Kraken a pornit un contract nou: NOUA", "Kraken a oprit tranzacționarea pe FET"], "un contract nou și unul oprit", E)
    K.pop()
    E = [[e["titlu"] for e in c.citeste(net, acum + 120 + 60 * k)[0] if e["fel"] == "contract"] for k in range(6)]
    ok(E == [[], [], [], [], ["Kraken a scos contractul NOUA"], []], "un contract dispărut se spune abia după cinci citiri fără el", E)
    memorie = json.loads(json.dumps(c.tine))
    c2, _ = cititor("kraken_tickere", tine=memorie)
    ok(not [e for e in c2.citeste(net, acum + 900)[0] if e["fel"] == "contract"], "după o repornire nu crede că toate contractele sunt noi")

    # ---------- Kraken spot ----------
    PER = {"XXBTZUSD": "XBT/USD", "FETUSD": "FET/USD", "XDGUSD": "XDG/USD", "XXBTZEUR": "XBT/EUR", **{f"M{i}USD": f"M{i}/USD" for i in range(30)}}
    TIC = {k: {"a": ["32.43", "6", "6.000"], "b": ["32.06", "6", "6.000"], "c": ["32.96", "3.0"], "v": ["8.0", "200000.5"], "p": ["32.95", "32.5"], "t": [2, 250], "l": ["32.9", "32.9"], "h": ["33", "33"], "o": "32.95"} for k in PER}
    LUME["api.kraken.com", "/0/public/AssetPairs"] = lambda c, b: {"error": [], "result": {k: {"altname": k, "wsname": w, "base": "?", "quote": "ZUSD", "status": "online"} for k, w in PER.items()}}
    LUME["api.kraken.com", "/0/public/Ticker"] = lambda c, b: {"error": [], "result": TIC}
    c, net = cititor("kraken_spot", comun={"contracte": {"BTC", "FET"}})
    E, S = c.citeste(net, acum)
    ok(E == [] and ("spot_volum24", "BTC", None, 200000.5 * 32.5) in S and ("spot_pret", "DOGE", None, 32.96) in S and len(S) == 2 * 33, "Kraken spot: perechile în dolari, volumul în dolari", len(S), E)
    PER["NOUAUSD"], TIC["NOUAUSD"] = "NOUA/USD", TIC["FETUSD"]
    E, S = c.citeste(net, acum + 22000)
    ok([e["titlu"] for e in E] == ["Kraken a adăugat perechea spot NOUA/USD"], "o pereche nouă", E)
    LUME["api.kraken.com", "/0/public/Ticker"] = lambda c, b: {"error": ["EGeneral:Temporary lockout"]}
    try:
        c.citeste(net, acum + 22060)
        ok(False, "eroarea Kraken trebuie să se vadă")
    except ValueError as e:
        ok("Temporary lockout" in str(e), "eroarea spusă de Kraken ajunge în stare")

    # ---------- Hyperliquid: forma din documentație ----------
    HL = [{"universe": [{"name": "BTC", "szDecimals": 5, "maxLeverage": 50}, {"name": "kPEPE", "szDecimals": 0, "maxLeverage": 10}, {"name": "VECHE", "szDecimals": 1, "maxLeverage": 3, "isDelisted": True}], "marginTables": []},
          [{"dayNtlVlm": "1169046290.29", "funding": "0.0000125", "impactPxs": ["48990", "48995"], "markPx": "48992.0", "midPx": "48992.5", "openInterest": "20000.5", "oraclePx": "48990", "premium": "0.00031774", "prevDayPx": "47000"},
           {"dayNtlVlm": "5000000", "funding": "0.0011", "impactPxs": None, "markPx": "0.0055", "midPx": None, "openInterest": "900000000", "oraclePx": "0.0055", "premium": None, "prevDayPx": "0.005"},
           {"dayNtlVlm": "0", "funding": "0", "markPx": "1", "openInterest": "0", "prevDayPx": "1"}]]
    LUME["api.hyperliquid.xyz", "/info"] = lambda c, b: HL if b == {"type": "metaAndAssetCtxs"} else None
    c, net = cititor("hyperliquid")
    E, S = c.citeste(net, acum)
    ok(("hl_pozitii", "BTC", None, 20000.5 * 48992.0) in S and ("hl_prima", "PEPE", None, None) in S and not [x for x in S if x[1] == "VECHE"] and [e["fel"] for e in E] == ["finanțare"] and E[0]["piete"] == ["PEPE"]
       and CERERI[-1][0] == "POST", "Hyperliquid: o singură întrebare, contractele scoase lipsesc, kPEPE = PEPE", S, E)
    HL[0]["universe"][2] = {"name": "NOUA", "szDecimals": 1, "maxLeverage": 3}
    ok([e["titlu"] for e in c.citeste(net, acum + 60)[0] if e["fel"] == "contract"] == ["Hyperliquid a pornit un contract nou: NOUA"], "un contract nou pe Hyperliquid")

    # ---------- primele ----------
    BIN = {"BTCUSDT": 48990.0, "ETHUSDT": 1560.0, "FETUSDT": .81, "SOLUSDT": 60.0}
    LUME["data-api.binance.vision", "/api/v3/ticker/bookTicker"] = lambda c, b: [{"symbol": s, "bidPrice": f"{v * .9999:.8f}", "bidQty": "1", "askPrice": f"{v * 1.0001:.8f}", "askQty": "1"} for s, v in BIN.items()] + [
        {"symbol": "ETHBTC", "bidPrice": "0.03", "bidQty": "1", "askPrice": "0.031", "askQty": "1"}, {"symbol": "STINSAUSDT", "bidPrice": "0.00000000", "bidQty": "0", "askPrice": "0.00000000", "askQty": "0"}]
    CB = {"BTC-USD": "49000.0", "ETH-USD": "1560.2", "USDT-USD": "0.9995", "BTC-EUR": "42000", "FET-USD": "", "SOL-USD": "95", "MIC-USD": "0.0051", "STA-USD": "2", "FARA-USD": "3"}
    BIN.update(MICUSDT=.005, STAUSDT=2.0, FARAUSDT=3.0)
    LUNG = []

    def coinbase(c, b):
        """Ca adevărata listă: întreagă, sau numai perechile cerute."""
        cerute = c.split("&product_ids=")[1:]
        LUNG.append(len(cerute))
        return {"products": [{"product_id": k, "price": v, "mid_market_price": "0.00506" if k == "MIC-USD" else "", "is_disabled": False, "trading_disabled": False, "auction_mode": k == "STA-USD", "volume_24h": "1"} for k, v in CB.items()
                             if not cerute or k in cerute]}
    LUME["api.coinbase.com", "/api/v3/brokerage/market/products"] = coinbase
    c, net = cititor("prima_coinbase", comun={"contracte": {"BTC", "ETH", "FET", "SOL", "MIC", "STA"}})
    E, S = c.citeste(net, acum)
    S = {(a, b): v for a, b, _, v in S}
    ok(abs(S["coinbase_prima", "BTC"] - (49000 / (48990 * .9995) - 1)) < 1e-9 and S["usdt_usd", "USDT"] == .9995 and ("coinbase_prima", "SOL") not in S and ("coinbase_prima", "FET") not in S and E == [],
       "prima Coinbase, corectată cu prețul USDT; un preț cu 58% diferit nu e aceeași monedă", S)
    ok(abs(S["coinbase_prima", "MIC"] - (.00506 / (.005 * .9995) - 1)) < 1e-9 and S["coinbase_pret", "MIC"] == .0051 and not {("coinbase_prima", "STA"), ("coinbase_prima", "FARA"), ("coinbase_pret", "SOL")} & set(S) and c.faza == 45,
       "orice monedă cu contract, nu numai cele mari: mijlocul cotației și ultima tranzacție; cele oprite sau fără contract nu intră", S)
    S2 = c.citeste(net, acum + 60)[1]
    ok(LUNG == [0, 7] and {(a, b) for a, b, _, _ in S2} == set(S) and c.tine["perechi"][1] == ["BTC-USD", "ETH-USD", "FET-USD", "MIC-USD", "SOL-USD", "STA-USD", "USDT-USD"], "lista întreagă o dată, apoi numai perechile cu contract", LUNG, c.tine)
    LUME["api.coinbase.com", "/api/v3/brokerage/market/products"] = lambda q, b: coinbase(q, b) if "product_ids" not in q else None      # lista scurtă nu mai e primită
    ok(len(c.citeste(net, acum + 120)[1]) == len(S2) and c.tine["perechi"][1] == [] and len(c.citeste(net, acum + 180)[1]) == len(S2) and LUNG == [0, 7, 0, 0], "dacă lista scurtă e refuzată, se ia cea întreagă, fără să se mai încerce din minut în minut", LUNG)
    LUME["api.coinbase.com", "/api/v3/brokerage/market/products"] = coinbase
    c.citeste(net, acum + 43300), c.citeste(net, acum + 43360)
    ok(LUNG[-2:] == [0, 7], "la 12 ore lista se înnoiește", LUNG)
    c, net = cititor("prima_coinbase")                       # fără lista contractelor: cele 30 mari
    c.citeste(net, acum)
    for k in range(1, 31):
        c.citeste(net, acum + 300 * k)
    CB["BTC-USD"], CB["MIC-USD"] = "49150.0", "0.0058"
    E = [c.citeste(net, acum + 9300 + 60 * k)[0] for k in range(6)]
    ok([len(x) for x in E] == [0, 0, 1, 0, 0, 0] and E[2][0]["piete"] == ["BTC"] and E[2][0]["sens"] == 1 and "mai scump pe Coinbase decât pe Binance" in E[2][0]["titlu"], "un salt al primei se spune o dată, după trei citiri la rând", E)

    UP = {"KRW-BTC": "72000000.00000000", "KRW-ETH": 2290000, "KRW-USDT": "1470.0", "KRW-FET": "1290.0", "BTC-ETH": "0.03"}
    LUME["api.upbit.com", "/v1/ticker/all"] = lambda c, b: [{"market": m, "trade_date": "20261225", "trade_timestamp": 1798152150365, "trade_price": v, "signed_change_rate": -.0009, "acc_trade_price_24h": 178448329314.96686, "timestamp": 1798152150403} for m, v in UP.items()]
    LUME["api.frankfurter.dev", "/v2/rate/usd/krw"] = {"date": "2026-12-24", "base": "USD", "quote": "KRW", "rate": 1450.0}
    c, net = cititor("prima_upbit", comun={"contracte": {"BTC", "ETH", "FET"}})
    E, S = c.citeste(net, acum)
    S = {(a, b): v for a, b, _, v in S}
    ok(abs(S["upbit_prima", "BTC"] - (72000000 / (48990 * 1450) - 1)) < 1e-9 and S["usdt_krw", "USDT"] == 1470 and S["usd_krw", "KRW"] == 1450 and "1,4% mai scump" in c.text, "prima coreeană, cu cursul oficial", S, c.text)
    ok([(e["piete"], e["tarie"], e["sens"]) for e in E] == [(["FET"], 4, 1)] and "FET e cu 8,4% mai scumpă pe Upbit decât restul pieței coreene" in E[0]["titlu"], "o monedă cumpărată de coreeni mai scump decât celelalte", E)
    nr_curs = sum(x[1] == "api.frankfurter.dev" for x in CERERI)
    E = c.citeste(net, acum + 60)[0]
    ok(E == [] and sum(x[1] == "api.frankfurter.dev" for x in CERERI) == nr_curs, "cursul se cere la 6 ore, iar aceeași primă nu se repetă")
    LUME["api.frankfurter.dev", "/v2/rate/usd/krw"] = lambda c, b: None
    c, net = cititor("prima_upbit", comun={"contracte": {"FET"}})
    E, S = c.citeste(net, acum)
    ok([e["piete"] for e in E] == [["FET"]] and not [x for x in S if x[0] == "upbit_prima"], "fără cursul oficial: nicio primă întreagă, dar comparația între monede merge", S)

    # ---------- știrile din baza aplicației ----------
    d = T / "date"
    d.mkdir()
    b = sqlite3.connect(d / "memorie.db")
    b.execute("PRAGMA journal_mode=WAL")
    b.execute("CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT, importance REAL, avail_ts INTEGER, received_ts INTEGER)")
    ms = int(acum * 1000)
    stire = lambda i, primita, titlu="Titlu", simb="BTC/USD:USD", cat="altele", imp=.3: b.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"id{i}", primita - 60000, titlu, "CoinDesk", "https://x/" + str(i), simb, .4, cat, imp, primita, primita))
    for i in range(5000):
        stire(i, ms - 3 * 86400000 + i * 1000)
    for i in range(5000, 5010):
        stire(i, ms - 3600000 + i)
    b.commit()
    c, net = cititor("stiri", date=d)
    E, _ = c.citeste(net, acum)
    ok(len(E) == 10 and all(e["t_aflat"] and abs(e["t_aflat"] - (acum - 3600)) < 10 for e in E) and c.tine["rand"] == 5010, "prima pornire: numai ultima zi, cu ora la care a primit-o aplicația", len(E), c.tine)
    stire(6000, ms, "Binance will list\u202e FET \u0007(FET)", "FET/USD:USD,DOGE/USD:USD,MACRO", "listare", .6)
    b.commit()
    E, _ = c.citeste(net, acum + 15)
    ok(len(E) == 1 and E[0]["titlu"] == "FET, DOGE: „Binance will list FET (FET)” (CoinDesk)" and E[0]["piete"] == ["FET", "DOGE"] and E[0]["tarie"] == 3 and E[0]["sens"] == .4 and E[0]["t_aflat"] is None and E[0]["date"]["categorie"] == "listare",
       "o știre nouă: piețele, tonul și tăria ei, fără semne ascunse în titlu", E)
    ok(c.citeste(net, acum + 30) == ([], []), "nimic nou: nimic")
    b.execute("DELETE FROM news WHERE rowid < 5900")
    b.commit()
    b.execute("VACUUM")
    stire(6001, ms + 60000)
    b.commit()
    E, _ = c.citeste(net, acum + 75)
    ok({e["cheie"] for e in E} >= {"știre|id6001"} and len(E) <= 2, "baza refăcută, cu alte numere de rând: știrile vechi nu se întorc", E)
    b.close()
    c, net = cititor("stiri", date=T / "nimic")
    try:
        c.citeste(net, acum)
        ok(False, "fără bază trebuie să se vadă")
    except FileNotFoundError:
        ok(True, "fără baza aplicației: eroare la vedere, nu tăcere")

    # ---------- teamă și lăcomie, monede stabile, fonduri ----------
    LUME["api.alternative.me", "/fng/"] = {"name": "Fear and Greed Index", "data": [{"value": "28", "value_classification": "Fear", "timestamp": "1798070400", "time_until_update": "14234"}, {"value": "10", "value_classification": "Extreme Fear", "timestamp": "1797984000"}]}
    c, net = cititor("frica_lacomie")
    E, S = c.citeste(net, acum)
    ok(S == [("frica_lacomie", "TOATE", 1798070400.0, 28.0)] and E[0]["titlu"] == "Teamă și lăcomie: 28 din 100, teamă (ieri 10, teamă extremă)" and E[0]["tarie"] == 3, "teamă și lăcomie", E)

    # ---------- comunicatele băncilor centrale și pozițiile fondurilor ----------
    from email.utils import formatdate
    RSS = lambda L: "\ufeff<?xml version=\"1.0\"?><rss version=\"2.0\"><channel><title>FRB</title>" + "".join(f"<item><title>{t}</title><link><![CDATA[{l}]]></link><pubDate><![CDATA[{formatdate(q, usegmt=True)}]]></pubDate></item>" for t, l, q in L) + "</channel></rss>"  # noqa: E731
    LUME["www.federalreserve.gov", "/feeds/press_monetary.xml"] = RSS([("Federal Reserve issues FOMC statement", "https://f/1", acum - 60), ("Minutes of the Board&#39;s discount rate meetings", "https://f/2", acum - 3600), ("Veche", "https://f/3", acum - 30 * 86400)])
    LUME["www.federalreserve.gov", "/feeds/press_all.xml"] = RSS([("Federal Reserve issues FOMC statement", "https://f/1", acum - 60), ("Board issues enforcement action", "https://f/4", acum - 90)])
    LUME["www.federalreserve.gov", "/feeds/speeches"] = RSS([("Waller, Stablecoins and payments", "https://f/5", acum - 90)])
    LUME["www.ecb.europa.eu", "/rss/press.html"] = RSS([])
    LUME["www.cftc.gov", "/RSS/"] = RSS([("CFTC Sues California", "https://c/1", acum - 90)])
    c, net = cititor("banci_centrale", tine={})
    E, S = tura(c, net, acum)
    T_ = {e["titlu"]: e for e in E}
    ok(len(E) == 5 and T_["Fed: Federal Reserve issues FOMC statement"]["tarie"] == 4 and T_["Fed: Federal Reserve issues FOMC statement"]["piete"] == ["BTC", "ETH"] and T_["Fed: Minutes of the Board's discount rate meetings"]["tarie"] == 3
       and T_["Fed, discurs: Waller, Stablecoins and payments"]["piete"] == ["BTC", "ETH"] and T_["CFTC: CFTC Sues California"]["piete"] == [] and not any("Veche" in t for t in T_), "Fed, BCE, CFTC: comunicatele noi, o dată fiecare", E)
    ok(tura(c, net, acum + 300)[0] == [], "același comunicat nu intră de două ori")

    def cot(cale, _b):
        import urllib.parse as up
        q = dict(up.parse_qsl(up.urlsplit(cale).query))
        assert "report_date_as_yyyy_mm_dd>" in q["$where"] and "+" not in q["$select"]
        fin = "gpe5-46if" in cale
        R = []
        for z in range(30):
            zi = time.strftime("%Y-%m-%dT00:00:00.000", time.gmtime(acum - (30 - z) * 7 * 86400))
            if fin:
                R.append({"cftc_contract_market_code": "133741", "report_date_as_yyyy_mm_dd": zi, "open_interest_all": "1000", "asset_mgr_positions_long": "500", "asset_mgr_positions_short": "100", "lev_money_positions_long": "100", "lev_money_positions_short": str(400 + 5 * z)})
                R.append({"cftc_contract_market_code": "20974+", "report_date_as_yyyy_mm_dd": zi, "open_interest_all": "1000", "asset_mgr_positions_long": "300", "asset_mgr_positions_short": "100", "lev_money_positions_long": "0", "lev_money_positions_short": str(100 + 10 * (z % 3))})
            else:
                R.append({"cftc_contract_market_code": "088691", "report_date_as_yyyy_mm_dd": zi, "open_interest_all": "1000", "m_money_positions_long_all": "600" if z == 29 else "500", "m_money_positions_short_all": "50"})
        return R
    LUME["publicreporting.cftc.gov", "/resource/"] = cot
    c, net = cititor("pozitii_cftc", tine={})
    E, S = c.citeste(net, acum)
    ok({(a, b): v for a, b, _t, v in S} == {("cot_fonduri", "BTC"): -4.5, ("cot_fonduri", "US100"): 8.0, ("cot_fonduri", "XAU"): 55.0} and [e["piete"] for e in E] == [["BTC"], ["XAU"]] and "mai SHORT decât oricând în ultimul an" in E[0]["titlu"]
       and "55% LONG net, mai LONG decât oricând" in E[1]["titlu"] and c.citeste(net, acum + 3600) == ([], []), "pozițiile fondurilor la CFTC: capetele de an și salturile, o dată pe raport", (S, E))

    ST = [{"id": "1", "name": "Tether", "symbol": "USDT", "pegType": "peggedUSD", "price": 1.0002, "circulating": {"peggedUSD": 190e9}, "circulatingPrevDay": {"peggedUSD": 188.8e9}, "circulatingPrevWeek": {"peggedUSD": 187e9}, "chainCirculating": {}},
          {"id": "2", "name": "USD Coin", "symbol": "USDC", "pegType": "peggedUSD", "price": .991, "circulating": {"peggedUSD": 75e9}, "circulatingPrevDay": {"peggedUSD": 75.1e9}, "circulatingPrevWeek": {"peggedUSD": 75e9}},
          {"id": "50", "name": "Euro Coin", "symbol": "EURC", "pegType": "peggedEUR", "circulating": {"peggedEUR": 3e8}}] + [{"symbol": f"S{i}", "circulating": {"peggedUSD": 1e8}, "circulatingPrevDay": {"peggedUSD": 0}, "price": None} for i in range(6)]
    LUME["stablecoins.llama.fi", "/stablecoins"] = lambda c, b: {"peggedAssets": ST}
    c, net = cititor("monede_stabile")
    E, S = c.citeste(net, acum)
    ok(("stabile_usd", "TOATE", None, 265.6e9) in S and [e["titlu"] for e in E] == ["1,2 miliarde USD în USDT nou creați în ultimele 24 de ore (acum 190,0 miliarde USD)", "USDC s-a depărtat de 1 dolar: 0,991"] and [e["sens"] for e in E] == [1, -1],
       "monede stabile: totalul, o emisiune mare, o îndepărtare de 1 dolar", S[:1], E)

    antet = "<tr><th></th><th>IBIT</th><th>FBTC</th><th>GBTC</th><th>BTC</th><th>Total</th></tr><tr><td>Fee</td><td>0.25%</td><td>0.25%</td><td>1.50%</td><td>0.15%</td><td></td></tr>"
    rand = lambda z, *v: "<tr>" + "".join(f'<td><span class="tabletext">{x}</span></td>' for x in (z, *v)) + "</tr>"
    RAND = [rand("21 Dec 2026", "(50.0)", "0.0", "(12.5)", "0.0", "(62.5)"), rand("22 Dec 2026", "100.5", "20.0", "0.0", "-", "120.5"), rand("23 Dec 2026", "1,190.4", "23.6", "0.0", "0.0", "1,214.0"), rand("24 Dec 2026", "-", "-", "0.0", "-", "0.0")]
    LUME["farside.co.uk", "/"] = lambda c, b: "<html><table>" + antet + "".join(RAND) + rand("Total", "59,522", "9,819", "(28,548)", "2,843", "48,864") + rand("Average", "80.3", "13.3", "(38.5)", "4.7", "65.9") + "</table></html>"
    c, net = cititor("fonduri_etf")
    E, S = tura(c, net, acum)
    ok([x for x in S if x[1] == "BTC"] == [("etf_flux", "BTC", 1798059600.0, 1214e6)] and [e["date"]["milioane"] for e in E if e["piete"] == ["BTC"]] == [-62.5, 120.5, 1214.0], "fondurile: zilele raportate; ziua cu liniuțe încă nu există", S, E)
    ok(E[2]["titlu"] == "Fondurile Bitcoin: +1,2 miliarde USD pe 23 decembrie, a 2-a zi la rând pe plus" and E[2]["tarie"] == 4 and E[2]["sens"] == 1 and [U.nr(None), cititori.importlib.import_module("pariuai.oracol.cititori.fonduri_etf").cifra_etf("(119.6)")] == [None, -119.6],
       "propoziția și parantezele care înseamnă minus", E[2])
    RAND[2] = rand("23 Dec 2026", "1,190.4", "43.6", "0.0", "0.0", "1,234.0")
    E, S = tura(c, net, acum + 3600)
    ok(len(E) == 2 and all("(cifră corectată)" in e["titlu"] for e in E) and [x[3] for x in S] == [1234e6] * 2, "o corectură e o cifră nouă, cea veche rămâne cum s-a știut", E)
    LUME["farside.co.uk", "/"] = "<html>altă pagină</html>"
    try:
        c.citeste(net, acum + 7200)
        ok(False, "tabelul schimbat trebuie să se vadă")
    except ValueError as e:
        ok("nu se mai poate citi" in str(e), "dacă pagina se schimbă, sursa cade la vedere")

    # ---------- calendarul ----------
    c, net = cititor("calendar")
    t = U.din_iso("2027-01-13T13:30Z")
    E = [(k, e["titlu"], e["tarie"]) for k in (90000, 86000, 85000, 20000, 3600, 3000, 0, -60) for e in c.citeste(net, t - k)[0] if e["date"]["ce"] == "cpi"]
    ok(E == [(86000, "Mâine la 15:30: inflația din SUA (CPI)", 4), (3600, "Peste cel mult o oră, la 15:30: inflația din SUA (CPI)", 5), (0, "Acum, la 15:30: inflația din SUA (CPI)", 5)], "un punct din calendar se spune de trei ori: cu o zi înainte, cu o oră înainte, la ora lui", E)
    CE = cititori.importlib.import_module("pariuai.oracol.cititori.calendar_economic")
    c, net = cititor("calendar", comun={"contracte": {"BTC", "COINX", "MU"}}, puncte=[{"t": t, "ce": "cpi", "titlu": "inflația din SUA (CPI)", "tarie": 5, "piete": []}])
    c.vii = CE.viu({"evenimente": [{"t": "2027-01-13T13:30Z", "ce": "Inflația SUA (CPI, decembrie)", "piete": "BTC, aur", "fel": "ferit", "sigur": True, "sursa": "x"}, {"t": "2027-01-13T14:00Z", "ce": "După fereastră: Bursa americană închisă", "piete": "PF_MUUSD, COIN, acțiuni, indici", "fel": "ferit", "sigur": False, "sursa": "x"},
                                {"t": "2027-01-13T14:00Z", "ce": "Săptămâna dinaintea deblocării ONDO", "piete": "PF_ONDOUSD", "fel": "tranzactie", "sigur": True, "sursa": "x"}]})
    E = c.citeste(net, t - 3000)[0]
    ok([(e["titlu"], e["piete"], e["tarie"]) for e in E] == [("Peste cel mult o oră, la 15:30: inflația din SUA (CPI)", [], 5)] and [(e["titlu"], e["piete"], e["tarie"]) for e in c.citeste(net, t)[0]][1:] ==
       [("Peste cel mult o oră, la 16:00: Bursa americană închisă (de confirmat)", ["MU", "COINX"], 3.5)], "lista echipei LUMEA: fără dubluri cu datele oficiale, fără ordine de tranzacționat, cu numele de pe Kraken", E)
    ok(len(C["calendar"].vii) >= 15 and all(x["t"] and x["titlu"] for x in C["calendar"].vii), "lista lor întreagă se citește", len(C["calendar"].vii))
    X = CE.expirari(U.din_iso("2026-12-20"), 4)
    ok([(U.ora_ro(x["t"]), U.data_ro(x["t"])) for x in X] == [("10:00", "25 decembrie"), ("10:00", "29 ianuarie"), ("10:00", "26 februarie"), ("10:00", "26 martie")], "opțiunile expiră în ultima vineri din lună, la 08:00 UTC", [(U.ora_ro(x["t"]), U.data_ro(x["t"])) for x in X])
    ok([x["tarie"] for x in X] == [4, 3, 3, 4], "cele de trimestru cântăresc mai mult")

    # ---------- piețele de predicții ----------
    def piata(slug, p, intrebare, vol=250000, **k):
        return {"slug": slug, "question": intrebare, "outcomes": '["Yes", "No"]', "outcomePrices": json.dumps([str(p), str(round(1 - p, 3))]), "volume24hr": vol, "closed": False, "active": True, **k}
    PR = {"crypto": [{"slug": "bitcoin-up-or-down-15m-1798152300", "title": "Bitcoin Up or Down", "endDate": "2026-12-26T00:00:00Z", "markets": [piata("scurta", .5, "Up or down?")]},
                     {"slug": "btc-2027", "title": "What price will Bitcoin hit in 2027?", "endDate": "2027-12-31T00:00:00Z", "markets": [piata("btc-100k", .31, "Will Bitcoin reach $100,000 in 2027?"), piata("mica", .5, "Mică?", 100)]}],
          "economy": [{"slug": "fed-january", "title": "Fed decision in January?", "endDate": "2027-01-27T00:00:00Z", "markets": [piata("fed-cut", .22, "Will the Fed cut rates in January?"), {"slug": "altfel", "outcomes": '["A", "B"]', "outcomePrices": '["0.4", "0.6"]', "volume24hr": 1e6}]}]}
    LUME["gamma-api.polymarket.com", "/events"] = lambda c, b: PR[c.rsplit("=", 1)[1]]
    c, net = cititor("polymarket")
    E, S = c.citeste(net, acum)
    ok(E == [] and sorted(x[1] for x in S) == ["btc-100k", "fed-cut"] and "2 întrebări" in c.text or "două întrebări" in c.text, "piețele de câteva ore, cele mici și cele fără „da” lipsesc", S, c.text)
    PR["crypto"][1]["markets"][0] = piata("btc-100k", .48, "Will Bitcoin reach $100,000 in 2027?")
    E, S = c.citeste(net, acum + 300)
    ok(len(E) == 1 and E[0]["piete"] == ["BTC"] and E[0]["titlu"] == "„Will Bitcoin reach $100,000 in 2027?”: de la 31% la 48% în 5 minute" and E[0]["tarie"] == 3.4, "un salt mare devine eveniment", E)
    ok(c.citeste(net, acum + 600)[0] == [], "și se spune o singură dată")

    # ---------- Binance: finanțarea la decontare, pozițiile deschise și LONG/SHORT ----------
    acum = 1798152345.0
    TOT = {"BTCUSDT": (49000., 80000., .52), "FETUSDT": (.8, 9e7, .9), "1000PEPEUSDT": (.0055, 4e9, .6), "PEPEUSDT": (.0000055, 1, .5), "ARBUSDT": (.1, 5e8, .3), "STRAINUSDT": (1., 1., .5), "BTCUSDT_270326": (49500., 1., .5), "ETHUSDC": (1560., 1., .5)}
    PL, decont = {"FETUSDT": "-0.01210000", "ARBUSDT": "0.00010000"}, 1798156800
    LUME["fapi.binance.com", "/fapi/v1/premiumIndex"] = lambda c, b: [{"symbol": k, "markPrice": str(v[0]), "indexPrice": str(v[0]), "estimatedSettlePrice": "0", "lastFundingRate": PL.get(k, "0.00001000"), "interestRate": "0.0001", "nextFundingTime": 0 if "_" in k else decont * 1000, "time": 1798152300000} for k, v in TOT.items()]
    simbol = lambda c: c.split("symbol=")[1].split("&")[0]
    LUME["fapi.binance.com", "/futures/data/openInterestHist"] = lambda c, b: None if simbol(c) == "ARBUSDT" else [{"symbol": simbol(c), "sumOpenInterest": str(TOT[simbol(c)][1]), "sumOpenInterestValue": str(TOT[simbol(c)][1] * TOT[simbol(c)][0]), "CMCCirculatingSupply": "1", "timestamp": 1798152300000}]
    LUME["fapi.binance.com", "/futures/data/globalLongShortAccountRatio"] = lambda c, b: [{"symbol": simbol(c), "longShortRatio": "0", "longAccount": str(TOT[simbol(c)][2]), "shortAccount": str(round(1 - TOT[simbol(c)][2], 4)), "timestamp": 1798152300000}]
    f, net = cititor("binance_finantare")
    try:
        f.citeste(net, acum)
        ok(False, "fără contractele Kraken trebuie să aștepte")
    except cititori.Asteapta as e:
        ok(e.secunde == 10 and not [x for x in CERERI if x[1] == "fapi.binance.com"], "până vin contractele Kraken, cititorul Binance așteaptă fără să întrebe nimic")
    f.comun["contracte"] = {"BTC", "FET", "PEPE", "ARB", "AAPLX"}
    E, S = f.citeste(net, acum)
    ok(sorted(x[1] for x in S) == ["ARB", "BTC", "FET", "PEPE"] and ("binance_finantare", "FET", None, -.0121) in S and [(e["titlu"], e["tarie"], e["date"]["t_decontare"], e["date"]["la_decontare"]) for e in E] ==
       [("FET: pe Binance, la decontarea de la 02:00, cine stă SHORT plătește 1,21%", 3.4, decont, False)] and f.comun["binance"]["PEPE"] == ("PEPEUSDT", .0000055), "finanțarea Binance: cât se plătește la decontarea următoare", S, E)
    chei = [[(e["cheie"].split("|")[3], e["tarie"], e["date"]["la_decontare"]) for e in f.citeste(net, decont - z)[0]] for z in (3000, 70, 10)]
    ok(chei == [[("3", 3.4, False)], [("final", 3.9, True)], [("final", 3.9, True)]] and "FET, −1,21%" in f.text, "și încă o dată în ultimul minut dinainte de decontare", chei, f.text)
    c, net = cititor("binance_pozitii")
    try:
        c.citeste(net, acum)
        ok(False, "fără lista Binance trebuie să aștepte")
    except cititori.Asteapta:
        c.comun = f.comun
    k0 = len(CERERI)
    BP = cititori.importlib.import_module("pariuai.oracol.cititori.binance_viitoare")
    BP.FELIE = 3
    E, S = c.citeste(net, acum)
    ok(c.continua == 5 and len(c.tura) == 1 and {x[1] for x in S} == {"BTC", "FET"}, "o tură lungă merge în felii, ca să nu îi țină în loc pe ceilalți cititori", S)
    c.continua, (e2, s2) = None, c.citeste(net, acum + 5)
    E, S = E + e2, {(a, b): (tp, v) for a, b, tp, v in S + s2}
    ok(S["binance_pozitii", "BTC"] == (1798152300.0, 80000 * 49000.) and abs(S["binance_long_short", "BTC"][1] - .52 / .48) < 1e-9 and ("binance_pozitii", "PEPE") in S and "symbol=PEPEUSDT" in "".join(x[2] for x in CERERI) and "1000PEPE" not in "".join(x[2] for x in CERERI)
       and not [k for k in S if k[1] in ("STRAIN", "ETH", "ARB")] and len(CERERI) - k0 == 3 * 2 + 1, "Binance: două cereri pe monedă, numai pentru contractele de pe Kraken; una fără răspuns nu le oprește pe celelalte", S)
    ok([(e["fel"], e["piete"], e["tarie"]) for e in E] == [("sentiment", ["FET"], 3.8)] and "FET: 90% din conturile de pe Binance stau LONG" in E[0]["titlu"] and "la BTC, 52% din conturi stau LONG" in c.text, "aproape toți de aceeași parte: un semn", E, c.text)
    for k in range(1, 7):
        E = tura(c, net, acum + 300 * k)[0]
    TOT["BTCUSDT"] = (49400., 100000., .52)
    E = [e for e in tura(c, net, acum + 2100)[0] if e["fel"] != "sentiment"]
    ok(len(E) == 1 and "BTC: pozițiile deschise pe Binance au crescut cu 25% în jumătate de oră" in E[0]["titlu"], "un salt al pozițiilor deschise", E)
    LUME["fapi.binance.com", "/futures/data/"] = lambda c, b: None
    vechi = {k: LUME.pop(k) for k in [("fapi.binance.com", "/futures/data/openInterestHist"), ("fapi.binance.com", "/futures/data/globalLongShortAccountRatio")]}
    try:
        tura(c, net, acum + 2400)
        ok(False, "fără nicio cifră trebuie să cadă")
    except (ValueError, cititori.importlib.import_module("pariuai.oracol.net").Eroare):
        ok(True, "dacă nu mai răspunde la nimic, sursa cade la vedere")

    # ---------- Deribit ----------
    D = cititori.importlib.import_module("pariuai.oracol.cititori.deribit")
    acum, F = U.din_iso("2026-12-26T12:00Z"), {"BTC": 49000., "ETH": 1560.}

    def lant(p, sus, jos):
        """Opțiuni false: cele pe creștere (peste preț) cu volatilitatea `sus`, cele pe scădere cu `jos`."""
        o = []
        for zi in ("1JAN27", "8JAN27", "29JAN27", "26MAR27"):
            for k in range(40, 180, 2):
                K = round(F[p] * k / 100, 2)
                for tip in "CP":
                    o.append({"instrument_name": f"{p}-{zi}-{int(K)}-{tip}", "mark_iv": sus if K >= F[p] else jos, "underlying_price": F[p], "underlying_index": f"{p}-{zi}", "open_interest": 1.0, "interest_rate": 0.0})
        return o + [{"instrument_name": f"{p}-27DEC26-49000-C", "mark_iv": 80, "underlying_price": F[p]}, {"instrument_name": f"{p}-PERPETUAL", "mark_price": F[p]}, {"instrument_name": f"{p}-1JAN27-1-C", "mark_iv": 0, "underlying_price": F[p]}]
    DV, IV = {"BTC": [44.0] * 60 + [48.2] * 10, "ETH": [60.0] * 70}, {"BTC": (50, 54), "ETH": (61, 60)}
    LUME["www.deribit.com", "/api/v2/public/get_volatility_index_data"] = lambda c, b: {"jsonrpc": "2.0", "result": {"continuation": None, "data": [[int((acum - 60 * (len(DV[p]) - 1 - i)) * 1000), v, v, v, v] for i, v in enumerate(DV[p])]}} if (p := c.split("currency=")[1][:3]) else None
    LUME["www.deribit.com", "/api/v2/public/get_book_summary_by_currency"] = lambda c, b: {"jsonrpc": "2.0", "result": lant(p, *IV[p])} if (p := c.split("currency=")[1][:3]) else None
    c, net = cititor("deribit")
    E, S = c.citeste(net, acum)
    S = {(a, b): v for a, b, _, v in S}
    ok(S["dvol", "BTC"] == 48.2 and abs(S["inclinare_7z", "BTC"] + 4) < .01 and abs(S["inclinare_30z", "BTC"] + 4) < .01 and abs(S["inclinare_30z", "ETH"] - 1) < .01, "Deribit: volatilitatea așteptată și înclinarea opțiunilor", S)
    ok([e["titlu"] for e in E] == ["Volatilitatea așteptată la BTC (DVOL) a urcat cu 10% într-o oră, la 48,2"] and E[0]["tarie"] == 3.4 and "apărarea la scădere costă cu 4,0 puncte mai mult" in c.text, "un salt al volatilității", E, c.text)
    c.istoric = lambda s, p, de_la: [(acum - 21600, None, 2.0)] if (s, p) == ("inclinare_7z", "BTC") else []
    E = [e for e in c.citeste(net, acum)[0] if "7 zile" in e["titlu"]]
    ok(len(E) == 1 and E[0]["sens"] == -1 and E[0]["titlu"] == "Opțiunile pe BTC, la 7 zile: în 6 ore piața s-a mutat cu 6,0 puncte spre apărare la scădere (acum −4,0, era 2,0)", "piața opțiunilor și-a schimbat părerea", E)
    ok(D.la_zile({5 / 365: 1.0, 9 / 365: 3.0}, 7) == 2.0 and D.la_zile({10 / 365: 1.0}, 7) == 1.0 and D.la_zile({60 / 365: 1.0}, 7) is None and D.la_zile({}, 7) is None, "la un număr de zile fără expirare: între vecine; dacă vecina e prea departe, nimic")

    # ---------- în vogă ----------
    acum = 1798152345.0
    TR = [("PENGU", .01, 5.), ("FET", .81, 18.2), ("FET", .0002, 900.), ("pepe", .0000055, -3.), ("BTC", 21., 1.)]
    LUME["api.coingecko.com", "/api/v3/search/trending"] = lambda c, b: {"coins": [{"item": {"id": s.lower(), "coin_id": 1, "name": s, "symbol": s, "market_cap_rank": 100, "score": i, "data": {"price": p, "price_change_percentage_24h": {"usd": r, "btc": 0}, "total_volume": "$1"}}} for i, (s, p, r) in enumerate(TR)], "nfts": [], "categories": []}
    LUME["api.geckoterminal.com", "/api/v2/networks/trending_pools"] = lambda c, b: {"data": [{"id": "x", "type": "pool", "attributes": {"name": n, "base_token_price_usd": p, "price_change_percentage": {"h24": "12.5"}, "volume_usd": {"h24": "2500000"}, "reserve_in_usd": "900000"}} for n, p in (("FET / WETH 0.3%", "0.79"), ("FET / SOL", "0.0001"), ("ALTA / SOL", "1"))]}
    pr = {"FET": .8, "PEPE": .0000055, "BTC": 49000.}
    c, net = cititor("coingecko", comun={"preturi": pr})
    E, S = c.citeste(net, acum)
    ok([(e["piete"], e["tarie"], e["titlu"]) for e in E] == [(["FET"], 3.0, "FET a intrat în lista celor mai căutate monede de pe CoinGecko, pe locul 2 (+18,2% în 24 de ore)"), (["PEPE"], 2.0, "PEPE a intrat în lista celor mai căutate monede de pe CoinGecko, pe locul 4 (−3,0% în 24 de ore)")]
       and S == [("voga_coingecko", "FET", None, 2), ("voga_coingecko", "PEPE", None, 4)], "în vogă: numai monedele de pe Kraken, recunoscute și după preț (alt „BTC”, de 21 de dolari, nu e Bitcoin)", E, S)
    TR.pop(1)
    TR.pop(1)
    E, S = c.citeste(net, acum + 900)
    ok(E == [] and ("voga_coingecko", "FET", None, 0) in S and ("voga_coingecko", "PEPE", None, 2) in S, "cine a ieșit din listă primește locul 0; cine a rămas nu se spune din nou", S)
    c, net = cititor("geckoterminal", comun={"preturi": pr})
    E, S = c.citeste(net, acum)
    ok([e["titlu"] for e in E] == ["FET a intrat printre cele mai urmărite pe bursele de pe blockchain, pe locul 1 (2,5 milioane USD pe zi)"] and len(S) == 1, "și pe blockchain", E, S)

    # ---------- anunțurile burselor ----------
    from pariuai.oracol.cititori._clasificare_anunturi import FELURI as FEL_ANUNT, SENS as SENS_ANUNT, clasifica
    from pariuai.oracol.cititori import anunturi
    # (bursa, titlul, categoria dată de bursă, felul, monedele): titlurile de probă ale echipei ANUNȚURI, toate, cu tot cu monedele găsite: niciuna lipsă, niciuna în plus
    TITLURI = [("upbit", "카이토(KAITO) 신규 거래지원 안내 (KRW, BTC, USDT 마켓)", "Trade", "spot_krw", "KAITO"), ("upbit", "무브먼트(MOVE) 신규 거래지원 안내 (BTC, USDT 마켓)", "Trade", "spot_alt", "MOVE"), ("upbit", "[거래] 레이어제로(ZRO) KRW 마켓 디지털 자산 추가", "Trade", "spot_krw", "ZRO"),
               ("upbit", "Market Support for Euler(EUL), Plume(PLUME) (BTC, USDT Market)", "Trade", "spot_alt", "EUL PLUME"), ("upbit", "Market Support for Sahara AI(SAHARA) (KRW, BTC, USDT Market) (Update on Market Support)", "Trade", "spot_krw", "SAHARA"),
               ("upbit", "BTC, USDT 마켓 신규 거래지원 안내 (CYS, ICNT, XAN, EDEN, AIOZ, ALLO) (CYS 거래지원 개시 시점 안내)", "Trade", "spot_alt", "CYS ICNT XAN EDEN AIOZ ALLO"), ("upbit", "New Digital Assets Added to USDT Market (AGLD, AHT, FIL, NEAR)", "Trade", "spot_alt", "AGLD AHT FIL NEAR"),
               ("upbit", "아이콘(ICX) 거래지원 종료 안내 (10/19 15:00)", "Trade", "scoate", "ICX"), ("upbit", "Notice on Termination of Trading Support for Dent(DENT) (3/30 15:00)", "Trade", "scoate", "DENT"), ("upbit", "Termination of Market Support for 'Persona' NFT Collection (10/10 15:00)", "NFT", "altul", ""),
               ("upbit", "Investment Warning (SNX)", "Trade", "suprav", "SNX"), ("upbit", "Investment Warning (IOTX) Lifted", "Trade", "suprav_gata", "IOTX"), ("upbit", "만트라(MANTRA) 거래 유의 종목 지정 기간 연장 안내", "Trade", "suprav_prel", "MANTRA"), ("upbit", "인젝티브(INJ) 거래 유의 종목 지정 안내", "Trade", "suprav", "INJ"),
               ("upbit", "Attention Urged for Stargate Finance(STG) Investments", "Trade", "suprav", "STG"), ("upbit", "폴카닷(DOT) 유의 촉구 안내", "Trade", "suprav", "DOT"), ("upbit", "가상자산 거래 관련 이용자 유의사항 안내", "Notice", "altul", ""), ("upbit", "Temporary Suspension of XTZ Deposits and Withdrawals (Completed)", "D/W", "suspenda", "XTZ"),
               ("upbit", "36th round of Aquarius(AQUA) Airdrop for Lumen(XLM) Holders", "Digital Asset", "altul", "AQUA XLM"), ("bithumb", "[마켓 추가] 카이토(KAITO) 원화 마켓 추가", "", "spot_krw", "KAITO"), ("bithumb", "오닉스코인(XCN) 유의촉구 안내", "", "suprav", "XCN"),
               ("binance", "Binance Will List Kamino (KMNO) with Seed Tag Applied", "48", "spot", "KMNO"), ("binance", "Binance Will List Tether Gold (XAUt) with Seed Tag Applied", "48", "spot", "XAUT"), ("binance", "Binance Will Delist BIFI, FIO, FUN, MDT, OXT, WAN on 2026-04-23", "161", "scoate", "BIFI FIO FUN MDT OXT WAN"),
               ("binance", "Binance Will Extend the Monitoring Tag to Include ACT, BLUR, PIVX & QKC on 2026-06-18", "161", "suprav", "ACT BLUR PIVX QKC"), ("binance", "Notice of Removal of Spot Trading Pairs - 2026-06-05", "161", "perechi", ""), ("binance", "Binance Alpha Will Remove TTD, OIK, G, BOOST (2026-06-30)", "161", "altul", "TTD OIK G BOOST"),
               ("binance", "Binance Margin And Loan Will Delist BTTC & POWR on 2026-08-14", "161", "altul", "BTTC POWR"), ("binance", "Binance Futures Will Launch USDⓈ-Margined KAITOUSDT and 1000PEPEUSDT Perpetual Contract", "48", "perp", "KAITO PEPE"), ("binance", "Binance Futures Will Launch USDⓈ-Margined ZECUSDC Perpetual Contract (2025-11-19)", "48", "perechi", "ZEC"),
               ("binance", "Binance Futures Will Launch USDⓈ-Margined MEGAUSDT Perpetual Contract Pre-Market Trading (2026-01-30)", "48", "perp", "MEGA"), ("binance", "Binance Futures Will Launch MUUSDT and SNDKUSDT USDⓈ-Margined Equity Perpetual Contracts (2026-04-07)", "48", "tradfi", "MU SNDK"),
               ("binance", "Binance Futures Will Delist COIN-M GMTUSD and DOGSUSD Perpetual Contracts (2025-10-28)", "161", "perechi", "GMT DOGS"), ("binance", "Binance Futures Will Delist USDⓈ-M ALPACAUSDT, PDAUSDT, VIBUSDT and WINGUSDT Perpetual Contracts (2025-04-30)", "161", "scoate_perp", "ALPACA PDA VIB WING"),
               ("binance", "Introducing Defi App (HOME) on Binance HODLer Airdrops! Earn HOME With Retroactive BNB Simple Earn Subscriptions", "48", "lansare", "HOME"), ("binance", "aPriori (APR) Will Be Available on Binance Alpha and Binance Futures (2025-10-23)", "48", "alpha", "APR"), ("binance", "Binance Will Add Walrus (WAL) on Earn, Buy Crypto, Convert & Margin", "48", "altul", "WAL"),
               ("binance", "Movement (MOVE) Listing Will Be Advanced", "48", "amanare", "MOVE"), ("binance", "Binance Will Support the Injective (INJ) Network Upgrade & Hard Fork", "157", "retea", "INJ"), ("binance", "Binance Will Discontinue Mainnet Support of Moonriver (MOVR) and Moonbeam (GLMR)", "157", "retea", "MOVR GLMR"),
               ("coinbase", "ZKC-USD Markets Open", "stare", "spot", "ZKC"), ("coinbase", "MEGA-USD Marekts Open", "stare", "spot", "MEGA"), ("coinbase", "(BASE) EDGE-USD Markets Open", "stare", "spot", "EDGE"), ("coinbase", "ACX-USD Moved to Full Trading", "stare", "altul", "ACX"), ("coinbase", "Upcoming Trading Suspension: LOKA-USD and VOXEL-USD", "stare", "scoate", "LOKA VOXEL"),
               ("coinbase", "Upcoming Trading Suspension: ANKR-BTC, BAL-BTC, and ZEC-BTC", "stare", "perechi", "ANKR BAL ZEC"), ("coinbase", "SUI - Delayed Sends/Receives", "stare", "altul", "SUI"),
               ("okx", "OKX to list KAITO (Kaito) for spot trading", "", "spot", "KAITO"), ("okx", "OKX to list perpetual for BONK and JTO crypto, along with their margin trading and Simple Earn", "", "perp", "BONK JTO"), ("okx", "OKX to delist X, BSV, GOG, DIA, BONE and OXT spot trading pairs", "", "scoate", "X BSV GOG DIA BONE OXT"),
               ("okx", "OKX to delist perpetual futures for KITEUSDT", "", "scoate_perp", "KITE"), ("okx", "OKX to support new USDC spot trading pairs", "", "perechi", ""), ("bybit", "New Listing: KAITOUSDT Perpetual Contract, with up to 25x leverage", "new_crypto", "perp", "KAITO"), ("bybit", "Listing of BABYUSDT on Bybit Perpetual Pre-Market on Apr 3, 2025, 11:00AM UTC", "new_crypto", "perp", "BABY"),
               ("bybit", "Converting KITEUSDT Perpetual Pre-Market Trading to Standard Perpetual Contract on Bybit Derivatives", "new_crypto", "altul", "KITE"), ("bybit", "New listing: CORN/USDT — Grab a share of the 1,700,000 CORN prize pool", "new_crypto", "spot", "CORN"), ("bybit", "Bybit to List Spark (SPK) on Spot", "new_crypto", "spot", "SPK"), ("bybit", "🔥 Listing of SKR on Convert", "new_crypto", "altul", "SKR"),
               ("bybit", "New listing: MSTRUSDT Perpetual Contract, with up to 10x leverage", "new_crypto", "tradfi", "MSTR"), ("bybit", "Delisting of J, WEN and PERP", "delistings", "scoate", "J WEN PERP"), ("bybit", "Delisting of 10000ELONUSDT Perpetual Contract", "delistings", "scoate_perp", "ELON"), ("bybit", "Discontinuation of ZIL as Collateral and Lending Asset", "delistings", "altul", "ZIL"),
               ("kucoin", "Plasma (XPL) Gets Listed on KuCoin! World Premiere!", "new-listings", "spot", "XPL"), ("kucoin", "KuCoin Futures New Listing: WARDUSDT Perpetual Contract with Up to 20x Leverage", "new-listings", "perp", "WARD"), ("kucoin", "KuCoin Futures Has Launched the USDT-Margined NEIRO Contract", "new-listings", "perp", "NEIRO"),
               ("kucoin", "KuCoin Futures Will List OKLOUSDT, RDDTUSDT & ASMLUSDT Stock Index Perpetual Contracts (2026-05-20)", "new-listings", "tradfi", "OKLO RDDT ASML"), ("kucoin", "KuCoin Futures Will Delist the HIPPOUSDT, RLSUSDT & PUFFERUSDT Perpetual Contracts (2026-04-08)", "delistings", "scoate_perp", "HIPPO RLS PUFFER"), ("kucoin", "KuCoin Trading Bot Will Delist RNDR/USDT Trading Pair", "delistings", "altul", "RNDR"),
               ("binance", "Binance Futures Will Launch USDⓈ-Margined PENGUUSDC, CVXUSDT and SLPUSDT Perpetual Contracts (2025-07-23)", "48", "perp", "CVX SLP"), ("binance", "Binance Futures Will Launch WIFUSD COIN-M Perpetual Contract with up to 20x Leverage", "48", "perechi", "WIF"),
               ("binance", "Binance Futures Will Launch USDC-Margined CRV Perpetual Contract With Up to 25x Leverage", "48", "perechi", "CRV"), ("binance", "Binance Futures Will Delist USDⓈ-M SLERFUSDT and COIN-M CHZUSD Perpetual Contracts (2025-10-20 & 2025-10-21)", "161", "scoate_perp", "SLERF"),
               ("bybit", "New Listing: HYPEUSD Inverse Perpetual Contract, with up to 20x leverage", "new_crypto", "perechi", "HYPE"), ("bybit", "Bybit to List BBSOL/SOL Trading Pair on Spot", "new_crypto", "perechi", "BBSOL SOL"), ("bybit", "Delisting of ELIZAOS,PRCL,TUSD", "delistings", "scoate", "ELIZAOS PRCL"),
               ("coinbase", "Upcoming Trading Suspension: GUSD-USD and GYEN-USD", "stare", "scoate", "GYEN"), ("kucoin", "KuCoin to List XRP/USD1 , SOL/USD1 and DOGE/USD1 Trading Pairs", "new-listings", "perechi", "XRP SOL DOGE"), ("kucoin", "KuCoin to List INJ, HYPE, and FARTCOIN (USDC Trading Pairs)", "new-listings", "perechi", "INJ HYPE FARTCOIN"),
               ("kucoin", "Kucoin Futures Will Launch USDⓈ-Margined SOLUSDC,XRPUSDC and NXPCUSDT Perpetual Contracts", "new-listings", "perp", "NXPC"), ("okx", "OKX to discontinue support for DYDX on the ERC20 network", "", "retea", "DYDX"),
               ("kucoin", "Kucoin Futures Will Launch USDⓈ-Margined ZORAUSDTM , TAGUSDTM Perpetual Contracts And Trading Bots", "new-listings", "perp", "ZORA TAG")]
    G = [(s, t, g, f, m) for s, t, tip, f, m in TITLURI for g in [clasifica({"s": s, "titlu": t, "tip": tip})] if g[0] != f or set(g[1]) != set(m.split())]
    ok(len(TITLURI) == 81 and not G, "împărțirea anunțurilor pe feluri, pe titlurile echipei ANUNȚURI", *G)
    ALFA = [("binance", "Binance Will Delist ALPHA, BSW, KMD, LEVER, LTO on 2025-07-04", "scoate", "ALPHA BSW KMD LEVER LTO"), ("binance", "Binance Futures Will Delist USDⓈ-M ALPHAUSDT Perpetual Contract (2025-09-23)", "scoate_perp", "ALPHA"),
            ("bybit", "Delisting of ALPHAUSDT Perpetual Contract", "scoate_perp", "ALPHA"), ("kucoin", "KuCoin Futures Will Delist the DUCKUSDT,ALPHAUSDT and NEIROUSDT Perpetual Contracts (10-20)", "scoate_perp", "ALPHA DUCK NEIRO"),
            ("binance", "Binance Will Delist BOT, EARN, COPY on 2027-01-04", "scoate", "BOT EARN COPY"), ("binance", "Binance Alpha Will Remove REX, XO, Ghibli (SOL), PHY (2026-04-30)", "altul", None), ("binance", "Binance Alpha Trading Competition: Trade ALPHA", "altul", None)]
    G = [(s, t, g, f, m) for s, t, f, m in ALFA for g in [clasifica({"s": s, "titlu": t})] if g[0] != f or (m is not None and set(g[1]) != set(m.split()))]
    ok(not G, "o monedă care se cheamă ca un produs (ALPHA, BOT, EARN) rămâne monedă; produsul „Binance Alpha” rămâne produs", *G)
    WEN = {"s": "binance", "titlu": "Binance Futures Will Launch USDⓈ-Margined WENUSDT Perpetual Contract"}
    ok([clasifica({**WEN, "t": t})[0] for t in (1.75e12, 1.78e12)] == ["perp", "tradfi"] and anunturi.Binance()._fel(WEN["titlu"], 1.75e9, "")[0] == "perp" and anunturi.Binance()._fel(WEN["titlu"], 1.78e9, "")[0] == "tradfi",
       "WEN a fost monedă până în 2026, apoi acțiune: ora anunțului ajunge la reguli în unitatea lor")
    ok(all(set(FEL_ANUNT) == set(x) for x in (anunturi.SPUS, anunturi.TARIE)) and set(anunturi.SCURT) <= set(FEL_ANUNT) and set(SENS_ANUNT) <= set(FEL_ANUNT) and {f for _, _, _, f, _ in TITLURI} <= set(FEL_ANUNT), "fiecare fel are propoziția și tăria lui",
       set(FEL_ANUNT) ^ set(anunturi.SPUS), set(FEL_ANUNT) ^ set(anunturi.TARIE))
    CANAL = [("UPBIT LISTING: [Trade] Market Support for Solstice(SLX) (KRW, BTC, USDT Market)", "spot_krw", {"SLX"}), ("Coinbase will add support for Kaito (KAITO) perpetual futures", "spot", {"KAITO"}), ("Robinhood lists KAITO-USD", "spot", {"KAITO"}),
             ("Coinbase will suspend trading for Movement (MOVE)", "scoate", {"MOVE"}), ("UPBIT LISTING: something without a coin", "altul", set())]
    G = [(t, g, f, m) for t, f, m in CANAL for g in [anunturi.Canal()._fel(t, None, "")] if g[0] != f or set(g[1]) != m]
    ok(not G, "canalul public scrie altfel decât bursele: are felul lui de a citi, iar majusculele simple nu sunt monede", *G)
    iso = lambda t, fus: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t + fus * 3600)) + ("+09:00" if fus else "Z")
    NOT = [{"id": 7001, "title": "카이토(KAITO) 신규 거래지원 안내 (KRW, BTC, USDT 마켓)", "category": "Trade", "listed_at": iso(acum - 30, 9), "first_listed_at": iso(acum - 60, 9)}, {"id": 7000, "title": "솔라나(SOL) 입출금 일시 중단 안내", "listed_at": iso(acum - 9000, 9)[:-6], "first_listed_at": None},
           {"id": 6000, "title": "세이프(SAFE) 거래 유의 종목 지정 안내", "listed_at": iso(acum - 200000, 9)}]
    LUME["api-manager.upbit.com", "/api/v1/announcements"] = lambda c, b: {"success": True, "data": {"total_pages": 1, "notices": NOT, "fixed_notices": NOT[1:2]}}
    c, net = cititor("anunturi_upbit")
    A = []
    for _ in range(13):
        try:
            A.append(c.citeste(net, acum)[0][0]["tarie"])
        except cititori.Asteapta:
            A.append(None)
    ok(A == [None] * 12 + [5], "anunțurile așteaptă lista contractelor cel mult un minut; fără ea, orice monedă contează întreg", A)
    c, net = cititor("anunturi_upbit", comun={"contracte": {"KAITO", "SOL"}})
    E, _ = c.citeste(net, acum)
    ok([(e["titlu"], e["piete"], e["sens"], e["tarie"], acum - e["t_produs"]) for e in E] == [("Upbit listează KAITO, cu won coreean", ["KAITO"], 1, 5, 60), ("Upbit: depuneri și retrageri oprite sau reluate la SOL", ["SOL"], None, 1.5, 9000)] and E[0]["date"]["titlu_original"].startswith("카이토")
       and c.text == "Upbit listează KAITO, cu won coreean", "Upbit: ora Coreei, sensul și tăria; ce e mai vechi de o zi nu mai e noutate", E, c.text)
    NOT.insert(0, {"id": 7003, "title": "카이토(KAITO) 신규 거래지원 안내 (KRW, BTC, USDT 마켓)", "listed_at": iso(acum - 30000, 9)})
    ok([(e["tarie"], e["sens"]) for e in c.citeste(net, acum + 5)[0]] == [(2.0, 1)], "un anunț aflat la opt ore după publicare se știe, dar nu mai e o noutate mare")
    NOT.insert(0, {"id": 7002, "title": "아하토큰(AHT) 거래지원 종료 안내 (1/18 15:00)", "listed_at": iso(acum + 10, 9)})
    E, _ = c.citeste(net, acum + 15)
    ok([(e["titlu"], e["sens"], e["tarie"]) for e in E] == [("Upbit scoate de la tranzacționare AHT", -1, 2.5)], "numai anunțul nou; o monedă fără contract pe Kraken cântărește pe jumătate", E)
    NOT[:0] = [{"id": 7005, "title": "카이토(KAITO) 신규 거래지원 기념 이벤트", "category": "Event", "listed_at": iso(acum + 12, 9)}, {"id": 7004, "title": "카이토(KAITO) 거래 유의 종목 지정 기간 연장 안내", "category": "Trade", "listed_at": iso(acum + 11, 9)}]
    ok([(e["titlu"], e["sens"], e["tarie"], e["date"]["ce"]) for e in c.citeste(net, acum + 20)[0]] == [("Upbit: anunț despre KAITO", None, .5, "altul"), ("Upbit prelungește supravegherea pentru KAITO", None, 1.5, "suprav_prel")],
       "Upbit: un concurs despre o listare nu e o listare (o spune categoria); o supraveghere prelungită nu e una nouă")
    ART = {"48": [("a1", "Binance Will List Kamino (KMNO) with Seed Tag Applied")], "161": [("a2", "Binance Will Delist ALPACA, BSW, VIDT on 2026-12-30")], "49": [("a3", "Binance Will Add Kaito (KAITO) on Earn, Buy Crypto, Convert, Margin & Futures"), ("a4", "Join the Trading Competition")]}
    LUME["www.binance.com", "/bapi/apex/v1/public/apex/cms/article/list/query"] = lambda c, b: {"code": "000000", "data": {"catalogs": [{"catalogId": 1, "articles": [{"id": 5, "code": i, "title": t, "type": 1, "releaseDate": int((acum - 100) * 1000)} for i, t in ART[c.rsplit("=", 1)[1]]]}]}}
    c, net = cititor("anunturi_binance", comun={"contracte": {"KMNO", "KAITO"}})
    E = [[(e["titlu"], e["tarie"], e["sens"]) for e in c.citeste(net, acum + 15 * k)[0]] for k in range(4)]
    ok(E == [[("Binance listează KMNO", 5.0, 1)], [("Binance scoate de la tranzacționare ALPACA, BSW, VIDT", 2.5, -1)], [], [("Binance: anunț despre KAITO", .5, None)]] and CERERI[-1][4].get("clienttype") == "web", "Binance: listări, scoateri, noutăți, pe rând; concursurile lipsesc", E)
    LUME["api.bithumb.com", "/v1/notices"] = lambda c, b: [{"categories": ["마켓 추가"], "title": "[마켓 추가] 카이토(KAITO) 원화 마켓 추가", "pc_url": "https://feed.bithumb.com/notice/1650000", "published_at": iso(acum - 50, 9)[:-6].replace("T", " "), "modified_at": ""}]
    LUME["www.okx.com", "/api/v5/support/announcements"] = lambda c, b: {"code": "0", "data": [{"totalPage": "1", "details": [{"annType": "x", "title": "OKX to list perpetual futures for KAITO crypto", "pTime": str(int((acum - 70) * 1000)), "url": "https://okx/1"}]}]}
    LUME["api.bybit.com", "/v5/announcements/index"] = lambda c, b: {"retCode": 0, "result": {"total": 1, "list": [{"title": "Delisting of ALPACAUSDT Perpetual Contract", "url": "https://bybit/1", "type": {"key": "delistings"}, "dateTimestamp": int((acum - 80) * 1000), "publishTime": int((acum - 80) * 1000)}]}}
    LUME["api.kucoin.com", "/api/v3/announcements"] = lambda c, b: {"code": "200000", "data": {"items": [{"annId": 9, "annTitle": "Kaito (KAITO) Gets Listed on KuCoin!", "annType": ["new-listings"], "cTime": int((acum - 90) * 1000), "annUrl": "k"}]}}
    LUME["status.exchange.coinbase.com", "/api/v2/incidents.json"] = lambda c, b: {"incidents": [{"id": "z", "name": "KAITO-USD Markets Open", "created_at": iso(acum - 40, 0), "incident_updates": []}, {"id": "y", "name": "Elevated API latency", "created_at": iso(acum - 40, 0), "incident_updates": []}]}
    mesaj = lambda i, t, ora: f'<div class="tgme_widget_message_wrap js-widget"><div data-post="BWEnews/{i}"><div class="tgme_widget_message_text js-message_text" dir="auto">{t}<br/><br/><a href="https://x.com/1">sursa</a></div><time datetime="{iso(ora, 0)}" class="time">x</time></div></div>'
    LUME["t.me", "/s/BWEnews"] = lambda c, b: "<html>" + mesaj(1, "Coinbase will add support for <b>Kaito</b> (KAITO)", acum - 20) + mesaj(2, "Fed officials see BTC (KAITO) as risk", acum - 10) + mesaj(3, "UPBIT LISTING: something without a coin", acum - 5) + "</html>"
    R = {}
    for k in ("bithumb", "okx", "bybit", "kucoin", "coinbase", "bwenews"):
        c, net = cititor("anunturi_" + k, comun={"contracte": {"KAITO", "ALPACA"}})
        R[k] = [(e["titlu"], e["tarie"], round(acum - e["t_produs"])) for e in c.citeste(net, acum)[0]]
    ok(R == {"bithumb": [("Bithumb listează KAITO, cu won coreean", 4.0, 50)], "okx": [("OKX pornește contractul perpetuu pe KAITO", 2.5, 70)], "bybit": [("Bybit scoate contractul pe ALPACA", 3.0, 80)], "kucoin": [("KuCoin listează KAITO", 2.0, 90)],
             "coinbase": [("Coinbase listează KAITO", 4.0, 40)], "bwenews": [("Coinbase listează KAITO", 4.0, 20)]}, "celelalte burse și canalul public, fiecare în forma ei", R)

    # ---------- deblocările ----------
    c, net = cititor("deblocari")
    x = next(x for x in c.puncte if x["procent"] >= 25)
    E = [[(e["piete"], e["tarie"], e["sens"], e["titlu"].split(" (")[0]) for e in c.citeste(net, x["t"] - z * 86400)[0] if e["piete"] == [x["m"]]] for z in (8, 6.5, 3, .9, 0, -.5)]
    ok(E == [[], [([x["m"]], 4.0, None, "Peste șapte zile")], [], [([x["m"]], 5.0, None, "Mâine")], [([x["m"]], 5.0, None, "Azi")], []], "o deblocare mare se spune cu o săptămână înainte, cu o zi înainte și în ziua ei, fără să presupună un sens", E)

    # ---------- încercarea unui cititor nou ----------
    (T / "bun.py").write_text("""from pariuai.oracol.cititori import Citit, ev
class Cititor(Citit):
    id, nume, ritm_s, gazde, serii = "nou", "Cel nou", 300, {"nou.ro": 1.0}, {"scor": 300}
    def citeste(self, net, acum):
        d = net.json("https://nou.ro/x")
        return [ev("sentiment", "Scor mare", ["BTC"], 1, 2, acum - 5, "a")], [("scor", "BTC", acum - 5, d["scor"])]
""", encoding="utf-8")
    (T / "rau.py").write_text("""id, nume, ritm_s, gazde, serii = "rau", "Cel greșit", 300, ["nou.ro"], {}
from pariuai.oracol.cititori import ev
def citeste(net, acum):
    return [ev("minune", "x", ["PF_BTCUSD"], 1, 2, acum * 1000, "a")], [("scor", "BTC", None, 1)]
""", encoding="utf-8")
    LUME["nou.ro", "/x"] = {"scor": 12}
    import contextlib
    import io
    iesire = io.StringIO()
    with contextlib.redirect_stdout(iesire):
        cod = [incearca.main([str(T / f), "--proba", PROBA]) for f in ("bun.py", "rau.py")] + [incearca.main(["nu_exista"]), incearca.main(["binance_finantare", "--proba", PROBA])]
    z = iesire.getvalue()
    ok(cod == [0, 1, 2, 0] and "oprit: coingecko: documentația lor" in z and "1 evenimente, 1 cifre" in z and "fel necunoscut: „minune”" in z and "piețele se scriu ca „BTC”" in z and "t_produs nu e în secunde" in z and "seria „scor” lipsește" in z, "uneltele pentru cine scrie un cititor nou spun ce nu e în regulă", z)

    # nimic de-al nostru nu pleacă
    ok(all(set(k.lower() for k in x[4]) <= {"host", "user-agent", "accept", "accept-encoding", "accept-language", "content-type", "content-length", "connection", "clienttype", "lang"} for x in CERERI) and not any("lectric" in json.dumps(x[2:]) for x in CERERI),
       "cererile: numai antete obișnuite, nicio cheie, niciun nume")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    srv.shutdown()
    shutil.rmtree(T, ignore_errors=True)
