"""[M15 §2] Catalogul public Kraken pe răspunsuri simulate (fără rețea): toate cheile contabilizate, XBT/BTC și XDG/DOGE
normalizate, xStock la activul suport, volumul în USD cu traseul conversiei (fără paritate presupusă pentru stabile),
derivatele separate (perpetuu, scadență, expirat, suspendat, indice, necunoscut, fără preț păstrat), un simbol nou intră,
o delistare se confirmă după două citiri complete, o sursă căzută păstrează ultima versiune sănătoasă."""
import copy
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import catalog_kraken as ck  # noqa: E402
from pariuai import kraken_public as kp  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


SPOT_INT = {"XXBTZUSD": {"wsname": "XBT/USD", "base": "XXBT", "quote": "ZUSD", "status": "online", "ordermin": "0.0001", "tick_size": "0.1"},
            "XDGEUR": {"wsname": "XDG/EUR", "base": "XXDG", "quote": "ZEUR", "status": "post_only"},
            "EURUSD": {"wsname": "EUR/USD", "base": "ZEUR", "quote": "ZUSD", "status": "online"},
            "SOLUSDT": {"wsname": "SOL/USDT", "base": "SOL", "quote": "USDT", "status": "cancel_only"}}
TOK = {"AAPLxUSD": {"wsname": "AAPLx/USD", "base": "AAPLx", "quote": "ZUSD", "status": "post_only"}}
BIT = {"XXBTZUSD": {"wsname": "XBT/USD", "base": "XXBT", "quote": "ZUSD", "status": "online"}}
TICK = {"XXBTZUSD": {"b": ["99990", "1", "0.5"], "a": ["100010", "1", "0.4"], "c": ["100000", "0.1"], "v": ["10", "20"], "p": ["100000", "100000"]},
        "XDGEUR": {"b": ["0.10", "1", "1000"], "a": ["0.11", "1", "900"], "c": ["0.1", "1"], "v": ["1", "1000000"], "p": ["0.1", "0.1"]},
        "EURUSD": {"b": ["1.09", "1", "1"], "a": ["1.11", "1", "1"], "c": ["1.1", "1"], "v": ["1", "100"], "p": ["1.1", "1.1"]},
        "SOLUSDT": {"b": ["100", "1", "1"], "a": ["101", "1", "1"], "c": ["100", "1"], "v": ["1", "10"], "p": ["100", "100"]}}
INSTR = [{"symbol": "PF_XBTUSD", "type": "flexible_futures", "tradeable": True, "base": "XBT", "quote": "USD", "contractSize": 1},
         {"symbol": "FI_XBTUSD_261225", "type": "futures_inverse", "tradeable": True, "lastTradingTime": "2026-12-25T16:00:00.000Z", "base": "XBT"},
         {"symbol": "FI_XBTUSD_260101", "type": "futures_inverse", "tradeable": False, "lastTradingTime": "2026-01-01T16:00:00.000Z", "base": "XBT"},
         {"symbol": "PF_DOGEUSD", "type": "flexible_futures", "tradeable": True, "base": "DOGE", "quote": "USD"},
         {"symbol": "in_xbtusd", "type": "spot index", "tradeable": False},
         {"symbol": "PF_NEWUSD", "type": "flexible_futures", "tradeable": True, "base": "NEW", "quote": "USD"}]
TICKERS = [{"symbol": "PF_XBTUSD", "bid": 99990, "ask": 100010, "volumeQuote": 5e8, "fundingRate": 0.0001, "tag": "perpetual"},
           {"symbol": "PF_DOGEUSD", "bid": 0.1, "ask": 0.1001, "volumeQuote": 1e6, "suspended": True},
           {"symbol": "PF_GHOSTUSD", "bid": 1, "ask": 1.01}]


def fabrica(stare):
    def fetch(url, p):
        if stare.get("cade") and "futures" in url:
            raise RuntimeError("sursă căzută")
        if url.endswith("/AssetPairs"):
            if "country_code" in p:
                return {"error": [], "result": {k: v for k, v in (SPOT_INT if p["aclass_base"] == "currency" else TOK).items() if k != "SOLUSDT"}}
            src = {("currency", "international"): stare["spot"], ("tokenized_asset", "international"): TOK,
                   ("currency", "bitnomial_exchange"): BIT, ("tokenized_asset", "bitnomial_exchange"): {}}[(p["aclass_base"], p["execution_venue"])]
            return {"error": [], "result": src}
        if url.endswith("/Ticker"):
            return {"error": [], "result": {k: TICK[k] for k in p["pair"].split(",") if k in TICK}}
        if url.endswith("/instruments"):
            return {"result": "success", "instruments": stare["instr"]}
        if url.endswith("/tickers"):
            return {"result": "success", "tickers": TICKERS}
        raise RuntimeError(url)
    return fetch


st = {"spot": copy.deepcopy(SPOT_INT), "instr": copy.deepcopy(INSTR)}
r = kp.descopera(fetch=fabrica(st), country="RO")
I = r["instrumente"]
ok(r["complet"] and r["total_chei"] == len(SPOT_INT) + len(TOK) + len(BIT) + len(INSTR) + 1, f"toate cheile publicate contabilizate: {r['numarari']}")
ok(I["kraken|international|spot:currency|XDGEUR"]["cheie_economica"] == "DOGE" and I["kraken|international|spot:currency|XXBTZUSD"]["cheie_economica"] == "BTC",
   "XBT→BTC, XDG→DOGE")
ok(I["kraken|international|spot:tokenized_asset|AAPLxUSD"]["cheie_economica"] == "AAPL", "xStock dus la activul suport")
ok(abs(I["kraken|international|spot:currency|XXBTZUSD"]["vol_usd_24h"] - 2e6) < 1, "volum USD direct: v[1] × p[1]")
ok(abs(I["kraken|international|spot:currency|XDGEUR"]["vol_usd_24h"] - 1e6 * 0.1 * 1.1) < 1e-6 and "EUR/USD" in I["kraken|international|spot:currency|XDGEUR"]["conversie"],
   "volum în EUR convertit cu cursul contemporan, traseul păstrat")
ok(I["kraken|international|spot:currency|SOLUSDT"]["vol_usd_24h"] is None and "paritate" in I["kraken|international|spot:currency|SOLUSDT"]["conversie"],
   "USDT fără curs verificat: volum necunoscut, fără paritate presupusă")
clase = {v["cod"]: v["clasa"] for v in I.values() if v["loc"] == "derivatives"}
ok(clase == {"PF_XBTUSD": "perpetuu", "FI_XBTUSD_261225": "scadenta", "FI_XBTUSD_260101": "expirat", "PF_DOGEUSD": "suspendat",
             "in_xbtusd": "indice_informativ", "PF_NEWUSD": "perpetuu", "PF_GHOSTUSD": "necunoscut"}, f"derivatele separate: {clase}")
ok(I["kraken|international|spot:currency|SOLUSDT"]["permis_tara"] is False and I["kraken|international|spot:currency|XXBTZUSD"]["permis_tara"] is True,
   "filtrul de țară RO rulat separat")
ok(I["kraken|derivatives|perpetuu|PF_NEWUSD"]["cotatie"] is None, "contractul fără preț rămâne vizibil")

con = sqlite3.connect(":memory:")
a = ck.actualizeaza(con, r, 1_000)
ok(a["noi"] == r["total_chei"] and a["acoperire"]["eligibile_simulare"] == 1, f"prima versiune: {a['acoperire']}")
# un simbol nou intră automat
st["spot"]["NEWUSD"] = {"wsname": "NEW/USD", "base": "NEW", "quote": "ZUSD", "status": "online"}
b = ck.actualizeaza(con, kp.descopera(fetch=fabrica(st)), 2_000)
ok(b["noi"] == 1, "un simbol nou intră automat")
# delistare: o citire lipsă nu ajunge; a doua citire completă o confirmă
del st["spot"]["EURUSD"]
c1 = ck.actualizeaza(con, kp.descopera(fetch=fabrica(st)), 3_000)
dl = con.execute("SELECT delistat, lipsa_citiri FROM kr_instrumente WHERE cod = 'EURUSD'").fetchone()
ok(c1["delistate_confirmate"] == 0 and dl == (0, 1), f"o singură citire fără cheie: încă listată {dl}")
# o sursă căzută: versiune parțială, nu numără la delistare
st["cade"] = True
p = ck.actualizeaza(con, kp.descopera(fetch=fabrica(st)), 4_000)
ok(not p["complet"] and con.execute("SELECT delistat FROM kr_instrumente WHERE cod = 'EURUSD'").fetchone()[0] == 0,
   "sursă căzută: citire parțială, ultima versiune sănătoasă rămâne, nicio delistare din ea")
st["cade"] = False
c2 = ck.actualizeaza(con, kp.descopera(fetch=fabrica(st)), 5_000)
ok(c2["delistate_confirmate"] == 1, "a doua citire completă fără cheie: delistarea confirmată")
ok(con.execute("SELECT COUNT(*) FROM kr_statut_istoric WHERE cheie LIKE '%EURUSD' AND la = 'delistat'").fetchone()[0] == 1,
   "istoricul statutelor păstrat (nimic șters)")
s = ck.stare(con)
ok(s["ultima_sanatoasa"] == c2["versiune"] and any(not x["ok"] for x in con.execute("SELECT sursa, ok FROM kr_surse WHERE ts = 4000").fetchall() for x in [dict(sursa=x[0], ok=x[1])]),
   "starea surselor înregistrată la fiecare citire")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
