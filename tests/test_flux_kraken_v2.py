"""25.12.2026. Kraken închide `wss://futures.kraken.com/ws/v1` la 1 martie 2027. Fluxul unificat îi ia locul, cu cel vechi ca rezervă.
Mesajele sunt cele din documentație (docs.kraken.com/exchange/api-reference/unified-ws/{ticker,book}, websocket-v2/{trade,ping,heartbeat},
guides/websockets/book-checksum-v2), fără rețea; serverele din partea a patra rulează pe calculatorul acesta."""
import asyncio
import inspect
import json
import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
T = Path(tempfile.mkdtemp(prefix="flux_"))
os.environ["PARIUAI_DATA"] = str(T / "date")
from pariuai import wsfeed as W  # noqa: E402

n = 0


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m)


class WS:
    """Conexiune falsă: ține minte ce s-a trimis."""
    def __init__(self):
        self.trimise = []

    def send(self, x):
        self.trimise.append(json.loads(x))

    def close(self):
        self.trimise.append("închis")


def flux(url=W.WS_URL_NOU, piete=(("ALGO/USD", "ALGO/USD:USD"), ("PF_XBTUSD", "BTC/USD:USD"))):
    f = W.TickerFeed(url)
    f.set_markets([{"id": i, "symbol": s} for i, s in piete])
    f._ws, f.connected = WS(), True
    return f


compact = lambda d: json.dumps(d, separators=(",", ":"))
rfc = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + f".{int(round(t % 1 * 1e6)) % 1000000:06d}Z"
# documentația: unified-ws/ticker, exemplul „Snapshot” și „Update”
TK = {"symbol": "ALGO/USD", "bid": 0.10025, "bid_qty": 740.0, "ask": 0.10036, "ask_qty": 1361.44813783, "last": 0.10035, "volume": 997038.98383185, "vwap": 0.10148, "low": 0.09979,
      "high": 0.10285, "change": -0.00017, "change_pct": -0.17, "timestamp": "2023-09-25T09:04:31.742648Z"}
T_TK = 1695632671.742648


def tk(tip="update", **k):
    return compact({"channel": "ticker", "type": tip, "data": [dict(TK, **k)]})


# ---------- 1. protocolul ----------
f = flux()
f.set_carte(["PF_XBTUSD"])
f._subscribe(f._ws)
ids = ["ALGO/USD", "PF_XBTUSD"]
ok(f._ws.trimise == [
    {"method": "subscribe", "params": {"channel": "book", "asset_class": "derivatives", "symbol": ["PF_XBTUSD"], "depth": 10, "snapshot": True}, "req_id": 1},
    {"method": "subscribe", "params": {"channel": "ticker", "asset_class": "derivatives", "symbol": ids, "event_trigger": "bbo", "snapshot": True}, "req_id": 2},
    {"method": "subscribe", "params": {"channel": "trade", "asset_class": "derivatives", "symbol": ids, "snapshot": True}, "req_id": 3},
    {"method": "subscribe", "params": {"channel": "book", "asset_class": "derivatives", "symbol": ["PF_XBTUSD"], "depth": 10, "snapshot": True}, "req_id": 4}],
   "abonarea la fluxul nou: ticker, trade, book, cu asset_class derivatives", f._ws.trimise)
v = flux(W.WS_URL)
v.set_carte(["PF_XBTUSD"])
v._subscribe(v._ws)
ok(v._ws.trimise[1:] == [{"event": "subscribe", "feed": c, "product_ids": p} for c, p in (("ticker", ids), ("trade", ids), ("book", ["PF_XBTUSD"]))], "abonarea la fluxul vechi: neschimbată")

f._on_message(tk("snapshot"), primit=T_TK + .2)
x = f.snapshot("motor")["ALGO/USD:USD"]
v._on_message(json.dumps({"feed": "ticker", "product_id": "ALGO/USD", "time": 1695632671742, "bid": .10025, "ask": .10036, "bid_size": 740.0, "ask_size": 1361.44813783, "last": .10035,
                          "markPrice": .1003, "funding_rate": 1e-7, "openInterest": 5e6, "volumeQuote": 1e5, "change": -.17}), primit=T_TK + .2)
y = v.snapshot("motor")["ALGO/USD:USD"]
ok(set(x) == set(y) and all(type(x[k]) is type(y[k]) for k in x), "aceeași structură ca de pe fluxul vechi, câmp cu câmp", set(x) ^ set(y), {k: (x[k], y[k]) for k in x if type(x[k]) is not type(y.get(k))})
ok(all(x[k] == y[k] for k in ("bid", "ask", "bid_size", "ask_size", "last", "mid", "spread", "bid_max", "ask_min", "change24", "cotatie_bilaterala", "sursa_cotatie", "ts_primit")), "aceleași valori")
ok(abs(x["ts_server"] - T_TK) < 1e-6 and abs(x["vol24"] - 997038.98383185 * .10148) < 1e-6 and x["mark"] == x["last"] and not x["funding_cunoscut"],
   "fără REST: ora serverului exactă, volumul în USD din volum × preț mediu, finanțarea necunoscută, mark = ultimul preț", x)

# mark, finanțare, contracte deschise și volum: din citirea REST, cu înțelesul lor din exchange.tickers
R = {"ALGO/USD:USD": {"bid": .10025, "ask": .10036, "bid_size": 740.0, "ask_size": 1361.4, "last": .10035, "mark": .1003, "funding": 2e-6, "funding_cunoscut": True, "oi": 5e6, "vol24": 101182.0,
                      "ts_primit": T_TK + 1}}
f.impaca(R, T_TK + .5)
ales = lambda x: tuple(x[k] for k in ("mark", "funding", "funding_cunoscut", "oi", "vol24"))
ok(ales(f.vedere()["ALGO/USD:USD"]) == (.1003, 2e-6, True, 5e6, 101182.0), "mark, finanțare, contracte deschise și volum vin din REST")
f._on_message(tk(ask=.10035, ask_qty=740.0, timestamp="2023-09-25T09:04:33.000000Z"), primit=T_TK + 2)
x = f.vedere()["ALGO/USD:USD"]
ok(ales(x) == (.1003, 2e-6, True, 5e6, 101182.0) and x["ask"] == .10035 and x["ts_cotatie"] == x["ts_server"] > T_TK, "mesajul următor (cel din documentație) le păstrează și schimbă numai cotația")
f._on_message(tk(timestamp="2023-09-25T09:15:00.000000Z"), primit=T_TK + 630)
ok(not f.vedere()["ALGO/USD:USD"]["funding_cunoscut"], "o citire REST mai veche de 5 minute nu mai trece drept finanțare cunoscută")

f = flux()
f.snapshot("motor")
for k, m in (("incrucisat", tk("snapshot", bid=.2)), ("ceas_imposibil", tk("snapshot", timestamp="2023-09-25T09:05:31.742648Z")), ("lipsa_pret", tk("snapshot", last=None))):
    f._on_message(m, primit=T_TK)
    ok(f.respinse[k] == 1 and not f.data, f"se respinge: {k}")
f._on_message(tk(), primit=T_TK)
f._on_message(tk("snapshot", timestamp="2023-09-25T09:04:30.000000Z"), primit=T_TK + 1)
ok(f.respinse["regresiv"] == 1, "se respinge: ora serverului dă înapoi")
f._on_message(tk("snapshot", bid=0, bid_qty=0, timestamp="2023-09-25T09:04:40.000000Z"), primit=T_TK + 9)
ok(f.vedere()["ALGO/USD:USD"]["cotatie_bilaterala"] is False, "o parte goală: fără cotație bilaterală, nu un bid de 0")

f._on_message('{"channel":"status","type":"update","data":[{"api_version":"v2","connection_id":1,"system":"online","version":"2.0.9"}]}')
f._on_message('{"method":"subscribe","result":{"channel":"ticker","snapshot":true,"symbol":"ALGO/USD"},"success":true,"time_in":"2023-09-25T09:04:31.742599Z","time_out":"2023-09-25T09:04:31.742648Z","req_id":2}')
f._on_message('{"error":"Currency pair not supported PF_X","method":"subscribe","success":false,"symbol":"PF_X","time_in":"2023-09-25T09:04:31.742599Z","time_out":"2023-09-25T09:04:31.742648Z"}')
f._ping = (101, time.time() - .05)
f._on_message('{"method":"pong","req_id":101,"time_in":"2023-09-24T14:10:23.799685Z","time_out":"2023-09-24T14:10:23.799703Z"}')
for m in ("nu e json", "[]", '{"channel":"ticker","data":[7]}', b'\xff\xfe', '{"channel":"nou_de_tot","data":[{}]}'):
    f._on_message(m)
s = f.status()
ok(s["sistem"] == "online" and s["abonari"]["bune"] == 1 and s["abonari"]["ultimele_refuzuri"] == ["PF_X: Currency pair not supported PF_X"] and 40 < s["ping_ms"] < 5000, "stare, abonări, refuzuri, pong", s)
ok(s["respinse"]["neinteles"] >= 3, "mesajele neînțelese se numără și nu opresc fluxul")

f = flux()
f._subscribe(f._ws)
for simbol in ids:                                           # un refuz pe fiecare piață, din aceeași cerere
    f._on_message(json.dumps({"error": "Unknown field: event_trigger", "method": "subscribe", "req_id": 1, "success": False, "symbol": simbol}))
ok([m["params"] for m in f._ws.trimise[2:]] == [{"channel": "ticker", "asset_class": "derivatives", "symbol": ids, "snapshot": True}] and f.abonari["refuzate"] == 0 and f.status()["event_trigger"] is None,
   "event_trigger refuzat la derivate: tickerul se cere încă o dată fără el", f._ws.trimise, f.abonari)
f._on_message(json.dumps({"error": "Unknown field: altceva", "method": "subscribe", "req_id": 3, "success": False, "symbol": "PF_XBTUSD"}))
ok(len(f._ws.trimise) == 3 and f.abonari["refuzate"] == 1, "refuzat și așa: se notează, nu se repetă la nesfârșit")
f = flux()
f._on_message('{"method":"subscribe","result":{"channel":"ticker","snapshot":true,"symbol":"ALGO/USD"},"success":true,"req_id":2}')

# tranzacții: websocket-v2/trade, exemplul „Update”
TR = {"symbol": "ALGO/USD", "side": "sell", "price": 0.5147, "qty": 6423.46326, "ord_type": "limit", "trade_id": 4665846, "timestamp": "2023-09-25T07:48:36.925533Z"}
tr = lambda tip, *L: compact({"channel": "trade", "type": tip, "data": [dict(TR, **k) for k in L]})
f._on_message(tr("snapshot", {}, {"trade_id": 4665847, "side": "buy", "timestamp": "2023-09-25T07:48:37.000000Z"}))
f._on_message(tr("update", {"trade_id": 4665847}, {"trade_id": 4665848, "timestamp": "2023-09-25T07:48:38.000000Z"}))
f._on_message(tr("snapshot", {"trade_id": 4665848}, {"trade_id": 4665849, "timestamp": "2023-09-25T07:48:39.000000Z"}))      # reconectare
L = f.ia_tranzactii()["ALGO/USD:USD"]
ok([(a, c, d, e) for a, _, c, d, e in L] == [(1695628116926, .5147, 6423.46326, -1), (1695628117000, .5147, 6423.46326, 1), (1695628118000, .5147, 6423.46326, -1), (1695628119000, .5147, 6423.46326, -1)],
   "tranzacțiile: aceeași formă ca înainte (ms, primit, preț, cantitate, sens), fiecare o singură dată", L)

# cartea: guides/websockets/book-checksum-v2, exemplul cu suma 3310070434
niv = lambda s: [dict(zip(("price", "qty"), x.split())) for x in s.split("|")]
A = niv("45285.2 0.00100000|45286.4 1.54571953|45286.6 1.54571109|45289.6 1.54560911|45290.2 0.15890660|45291.8 1.54553491|45294.7 0.04454749|45296.1 0.35380000|45297.5 0.09945542|45299.5 0.18772827")
B = niv("45283.5 0.10000000|45283.4 1.54582015|45282.1 0.10000000|45281.0 0.10000000|45280.3 1.54592586|45279.0 0.07990000|45277.6 0.03310103|45277.5 0.30000000|45277.3 1.54602737|45276.6 0.15445238")
perechi = lambda L: [(x["price"], x["qty"]) for x in L]
ok(W.suma_carte(perechi(A), perechi(B)) == 3310070434, "suma de control: exemplul din documentație")


def carte(tip, a, b, suma, simbol="PF_XBTUSD"):
    """Numerele scrise ca pe fir (cu zerourile de la coadă), nu cum le-ar rotunji Python."""
    lat = lambda L: "[" + ",".join(f'{{"price":{x["price"]},"qty":{x["qty"]}}}' for x in L) + "]"
    return f'{{"channel":"book","type":"{tip}","data":[{{"symbol":"{simbol}","bids":{lat(b)},"asks":{lat(a)},"checksum":{suma},"timestamp":"2023-10-06T17:35:55.440295Z"}}]}}'


f = flux()
f.set_carte(["PF_XBTUSD"])
f._ws.trimise.clear()
f._on_message(carte("snapshot", A, B, 3310070434))
vb, va = sum(float(x["qty"]) for x in B[:5]), sum(float(x["qty"]) for x in A[:5])
d = f.dezechilibru_carte()["BTC/USD:USD"]
ok(abs(d["dezechilibru"] - (vb - va) / (vb + va)) < 1e-12 and d["ts"] == 1696613755440 and f._sume == [1, 0], "cartea întreagă: dezechilibrul primelor 5 niveluri, ora în ms", d)
A2 = niv("45284.9 2.00000000") + A[:9]                       # nivel nou în față: al 11-lea iese din adâncime fără să fie anunțat
f._on_message(carte("update", niv("45284.9 2.00000000"), [], W.suma_carte(perechi(A2), perechi(B))))
A3 = A2[:3] + A2[4:] + niv("45301.0 1.00000000")
f._on_message(carte("update", niv("45286.6 0.00000000|45301.0 1.00000000"), [], W.suma_carte(perechi(A3), perechi(B))))
ok(f._sume == [3, 0] and sorted(f.carte["BTC/USD:USD"]["asks"]) == [float(x["price"]) for x in A3], "actualizările: nivel nou, nivel șters, nivel ieșit din adâncime; suma iese de fiecare dată", f._sume)
f._on_message(carte("update", niv("45285.2 9.00000000"), [], 1))
ok(f.goluri_carte == 1 and f.dezechilibru_carte() == {} and [(m["method"], m["params"]["channel"], m["params"]["symbol"]) for m in f._ws.trimise] ==
   [("unsubscribe", "book", ["PF_XBTUSD"]), ("subscribe", "book", ["PF_XBTUSD"])], "sumă greșită: cartea se aruncă și se cere din nou", f._ws.trimise)
f.set_carte([])
ok(f._ws.trimise[-1]["method"] == "unsubscribe", "piețele scoase din listă se dezabonează")
f = flux()
f.set_carte(["PF_XBTUSD"])
for _ in range(7):
    f._on_message(carte("snapshot", A, B, 1))
ok(f.goluri_carte == 5 and "BTC/USD:USD" in f.dezechilibru_carte(), "dacă nicio sumă nu iese vreodată (alt format la derivate), cartea rămâne, verificată numai prin bid < ask")

# rafala
f = flux()
f.snapshot("motor")
t = T_TK
for k in range(50):
    f._on_message(tk(bid=round(.1 + k * 1e-5, 6), ask=.11, timestamp=rfc(t + k * .01)), primit=t + k * .01)
prelucrate = 50 - f.conflate
x = f.snapshot("motor")["ALGO/USD:USD"]
ok(prelucrate <= 4 and abs(x["bid"] - .10049) < 1e-9 and x["bid_max"] == x["bid"] and not f._amanate, f"rafală de 50 de mesaje în 0,5 s: {prelucrate} prelucrate pe loc, iar ultimul nu se pierde")

# ---------- 2. tăcerea ----------
N = 40
PIETE = tuple((f"PF_{i}USD", f"P{i}/USD:USD") for i in range(N))


def cu_piete(acum):
    f = flux(piete=PIETE)
    for i, _ in PIETE:
        f._on_message(tk("snapshot", symbol=i, bid=100.0, ask=100.2, last=100.1, timestamp=rfc(acum)), primit=acum + .1)
    return f


def rest(t, diferite=(), pret=100.0, **k):
    return {s: dict({"bid": pret + (.5 if j in diferite else 0), "ask": pret + .2 + (.5 if j in diferite else 0), "bid_size": "3", "ask_size": "4", "last": 100.1, "mark": 100.1,
                     "funding": 1e-5, "funding_cunoscut": True, "oi": 1.0, "vol24": 1e6, "ts_primit": t}, **k) for j, (_, s) in enumerate(PIETE)}


acum = round(time.time(), 1)
t0 = acum - 40
f = cu_piete(t0)
f._on_message('{"channel":"heartbeat"}', primit=acum)
f._srv = acum - .1                                           # un mesaj de la altă piață a dus ceasul serverului până aici
ok(f.vedere()["P1/USD:USD"]["ts_primit"] == t0 + .1, "tăcere neverificată încă: ora cotației rămâne cea a ultimului mesaj")
f.impaca(rest(acum - .5), acum - 1)
x = f.vedere()["P1/USD:USD"]
ok(f.tacere() == (N, N) and x["ts_primit"] == x["ts"] == acum and x["ts_server"] == acum - .1 and abs(x["ts_cotatie"] - t0) < 1e-5 and f.healthy(),
   "REST arată același bid/ask la perechile tăcute: pe conexiunea vie cotația e la zi, iar ora ultimei schimbări rămâne cea adevărată", f.tacere(), x, f.status())
f.connected = False
x = f.vedere()["P1/USD:USD"]
ok(x["ts_primit"] == acum - 1 and abs(x["ts_server"] - (acum - 1.1)) < 1e-5, "conexiune căzută: cotația e valabilă numai până la ora cererii REST", x)
f.connected = True
f.impaca(rest(acum + 12, diferite=(3,)), acum + 11.5)
x, y = f.vedere()["P3/USD:USD"], f.vedere()["P4/USD:USD"]
ok(x["bid"] == 100.5 and x["bid_size"] == 3.0 and x["ts_primit"] == acum + 11.5 and x["ts_cotatie"] == acum + 11.5 and y["bid"] == 100.0 and f.rar() is None,
   "o pereche tăcută diferită de REST: se ia cotația REST, cu ora ei", x)
f._on_message(tk(symbol="PF_5USD", bid=101.0, ask=101.2, last=101.1, timestamp=rfc(acum + 22)), primit=acum + 22.1)
f.impaca(rest(acum + 24), acum + 23)
ok(f.vedere()["P5/USD:USD"]["bid"] == 101.0, "o pereche care tocmai a vorbit nu e înlocuită de o citire REST care poate fi mai veche")
f = cu_piete(t0)
f._on_message('{"channel":"heartbeat"}', primit=acum)
f.impaca(rest(acum - .5, diferite=range(20)), acum - 1)
x = f.vedere()["P30/USD:USD"]
ok(f.rar() == "numai 20 din 40 perechi tăcute aveau bid/ask-ul la zi" and x["ts_primit"] == acum - 1, "dacă bid/ask-ul se schimbă fără anunț, tăcerea nu mai trece drept „neschimbat”", f.rar(), x["ts_primit"] - acum)
f = cu_piete(t0)
f._on_message('{"channel":"heartbeat"}', primit=acum)
f.impaca(rest(acum - 100), acum - 101)
Q = rest(acum - .5)
Q.pop("P7/USD:USD")
Q["P8/USD:USD"]["bid"] = None
f.impaca(Q, acum - 1)
V = f.vedere()
ok(V["P6/USD:USD"]["ts_primit"] == acum and V["P7/USD:USD"]["ts_primit"] < acum - 30 and V["P8/USD:USD"]["ts_primit"] < acum - 30,
   "o piață care lipsește din REST sau e fără cotație acolo nu e ținută la zi de heartbeat", [V[f"P{i}/USD:USD"]["ts_primit"] - acum for i in (6, 7, 8)])
f._ws.trimise.clear()
f.set_markets([{"id": i, "symbol": s} for i, s in PIETE[1:]] + [{"id": "PF_NOUUSD", "symbol": "NOU/USD:USD"}])
ok([(m["method"], m["params"]["channel"], m["params"]["symbol"]) for m in f._ws.trimise] ==
   [("unsubscribe", "ticker", ["PF_0USD"]), ("unsubscribe", "trade", ["PF_0USD"]), ("subscribe", "ticker", ["PF_NOUUSD"]), ("subscribe", "trade", ["PF_NOUUSD"])] and "P0/USD:USD" not in f.vedere(),
   "lista piețelor se schimbă: se cere numai diferența, iar piața scoasă dispare", f._ws.trimise)
f = cu_piete(acum)
f.impaca(rest(acum + 1, pret=140.0), acum)
ok(not f.healthy() and "40 din 40 piețe sunt la peste 2% de prețul REST" in f.de_ce_nu(), "prețuri departe de REST (altă piață sau altă unitate): fluxul nu e folosit", f.de_ce_nu())


# ---------- 3. principal și rezervă ----------
class Fals:
    """Un flux de probă: bun sau rău la comandă."""
    def __init__(self, nume):
        self.nume, self.bun, self.motiv_rar, self.pornit, self.oprit, self.trz, self.id_to_symbol = nume, False, None, 0, False, {}, {}
        self.last_msg, self.reconnects, self.impacari, self.carte_cerute = 0, 0, 0, None

    def set_markets(self, m): self.id_to_symbol = {x["id"]: x["symbol"] for x in m}
    def set_carte(self, ids): self.carte_cerute = list(ids)
    def start(self): self.pornit += 1
    def stop(self): self.oprit = True
    def healthy(self, *a): return self.bun
    def de_ce_nu(self): return None if self.bun else "neconectat (probă)"
    def rar(self): return self.motiv_rar
    def impaca(self, rest, la): self.impacari += rest is not None
    def uita_tranzactii(self, ms): self.trz = {s: [t for t in L if t[0] >= ms] for s, L in self.trz.items()}
    def snapshot(self, c="motor"): return {"de_la": self.nume, "consumator": c}
    def vedere(self): return {"de_la": self.nume}
    def dezechilibru_carte(self, n=5): return {}
    def ia_tranzactii(self): o, self.trz = self.trz, {}; return o
    def status(self): return {"conectat": self.bun}


def pereche(alegere=lambda: "nou", **k):
    jurnal, facute = [], {"nou": [], "vechi": []}
    fa = lambda x: lambda: facute[x].append(Fals(x)) or facute[x][-1]
    d = W.FluxDublu({x: fa(x) for x in facute}, alegere, lambda: ({"x": 1}, 5.0), lambda m, niv: jurnal.append((niv, m)), **k)
    d.set_markets([{"id": "PF_A", "symbol": "A"}])
    return d, jurnal, facute


ok(all(list(inspect.signature(getattr(W.FluxDublu, m)).parameters) == list(inspect.signature(getattr(W.TickerFeed, m)).parameters)
       for m in ("snapshot", "ia_tranzactii", "dezechilibru_carte", "set_carte", "set_markets", "vedere", "start", "stop", "status")), "aceeași față ca TickerFeed")
d, jurnal, F = pereche()
d.pas(1000)
F["nou"][0].bun = True
d.pas(1001)
d.pas(1002)
ok(len(jurnal) == 1 and "fluxul nou (uws.kraken.com), 1 de piețe, merge" in jurnal[0][1] and not F["vechi"] and F["nou"][0].impacari == 3, "totul bine: numai fluxul nou, un singur rând în jurnal", jurnal)
d.set_carte(["PF_A"])
F["nou"][0].trz = {"A": [(10, 0, 1., 1., 1), (20, 0, 1., 1., 1)]}
ok(d.ia_tranzactii() == {"A": [(10, 0, 1., 1., 1), (20, 0, 1., 1., 1)]} and d.snapshot("scalp") == {"de_la": "nou", "consumator": "scalp"} and d.id_to_symbol == {"PF_A": "A"} and d.last_msg == 0, "consumatorii citesc prin aceeași față")
F["nou"][0].bun = False
for t in range(1003, 1018):
    d.pas(t)
ok(not F["vechi"], "o cădere sub 15 secunde nu pornește rezerva")
d.pas(1018)
ok(F["vechi"][0].pornit and F["vechi"][0].carte_cerute == ["PF_A"] and d._activ_nume == "nou" and jurnal[-1][0] == "warn" and "neconectat (probă). Pornesc rezerva, fluxul vechi (se închide la 1 martie 2027)" in jurnal[-1][1],
   "după 15 secunde rele pornește fluxul vechi, cu motivul în jurnal", jurnal[-1])
F["vechi"][0].bun = True
F["vechi"][0].trz = {"A": [(15, 0, 1., 1., 1), (20, 0, 1., 1., 1), (30, 0, 1., 1., -1)], "B": [(5, 0, 1., 1., 1)]}
d.pas(1019)
F["vechi"][0].trz = {"A": [(15, 0, 1., 1., 1), (20, 0, 1., 1., 1), (30, 0, 1., 1., -1)], "B": [(5, 0, 1., 1., 1)]}
ok(d.vedere()["de_la"] == "vechi" and "prețurile vin acum din rezervă" in jurnal[-1][1] and d.ia_tranzactii() == {"A": [(30, 0, 1., 1., -1)], "B": [(5, 0, 1., 1., 1)]},
   "rezerva preia; tranzacțiile date deja de celălalt flux nu se repetă")
F["nou"][0].bun = True
for t in range(1020, 1079):
    d.pas(t)
ok(d._activ_nume == "vechi" and len(F["nou"]) == 1, "fluxul nou se reface: întâi 60 de secunde bune, pe rezervă")
d.pas(1080)
ok(d._activ_nume == "nou" and F["vechi"][0].oprit and "merge" in jurnal[-1][1] and d.status()["comutari"] == 2 and not d.status()["rezerva_pornita"], "apoi revine și oprește rezerva", jurnal[-1])
F["nou"][0].motiv_rar = "numai 20 din 40 perechi tăcute aveau bid/ask-ul la zi"
d.pas(1081)
d.pas(1096)
ok(len(F["vechi"]) == 2 and "numai 20 din 40" in jurnal[-1][1], "cotații schimbate fără anunț: cât există, se preferă fluxul vechi")

d, jurnal, F = pereche(vechi_pana_la=2000)
for t in (2001, 2020, 2040):
    d.pas(t)
ok(not F["vechi"] and len(jurnal) == 1 and "iar cel vechi nu mai există din 1 martie 2027. Rămân prețurile REST" in jurnal[0][1], "după 1 martie 2027 nu mai încearcă fluxul vechi; spune o dată că rămâne REST", jurnal)
F["nou"][0].bun, F["nou"][0].motiv_rar = True, "cotații rare"
d.pas(2041)
ok("merge" in jurnal[-1][1], "după 1 martie, cotațiile rare nu mai sunt motiv de oprire: REST le completează")

steag = T / "FLUX_KRAKEN"
d, jurnal, F = pereche(lambda: "vechi" if steag.exists() else "nou")
F["nou"][0].bun = True
d.pas(3000)
steag.write_text("vechi")
d.pas(3001)
F["vechi"][0].bun = True
d.pas(3002)
d.pas(3063)
ok(d._activ_nume == "vechi" and F["nou"][0].oprit and "fluxul vechi" in jurnal[-1][1], "steagul „vechi” se citește din mers: trece pe fluxul vechi și îl oprește pe cel nou", jurnal)
k = W.flux_kraken(None, None, steag)
ok(k._alegere() == "vechi" and k.activ.url == W.WS_URL and W.flux_kraken(None, None, T / "lipsă").activ.url == W.WS_URL_NOU, "fabrica motorului: adresele și steagul FLUX_KRAKEN")
steag.write_text("\ufeffnou cu rezervă", encoding="utf-8")
ok(k._alegere() == "nou", "orice alt conținut: fluxul nou cu rezervă")

# motorul: aceeași pornire, prin `load_markets`
from types import SimpleNamespace as NS  # noqa: E402
from unittest.mock import patch  # noqa: E402

from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import KrakenExchange  # noqa: E402


def motor(**setari):
    e, e.ex = Engine.__new__(Engine), KrakenExchange.__new__(KrakenExchange)
    e.ex.markets = lambda: [{"id": "PF_XBTUSD", "symbol": "BTC/USD:USD", "base": "BTC", "clasa": "crypto"}]
    e.s, e.fast_test, e.feed, e._rest_tickers, e._rest_at = setari, False, None, {"BTC/USD:USD": {"mark": 1.0}}, 77.0
    e.news, e.store, e.say = NS(set_markets=lambda m: None), NS(log=lambda m, niv: None, execute=lambda *a: None), lambda *a, **k: None
    with patch.object(W.FluxDublu, "start"), patch.object(W.TickerFeed, "start"):
        e.load_markets()
        e.load_markets()                                       # a doua oară (lista se reîmprospătează) nu face alt flux
    return e


e = motor()
ok(isinstance(e.feed, W.FluxDublu) and e.feed.activ.url == W.WS_URL_NOU and e.feed.id_to_symbol == {"PF_XBTUSD": "BTC/USD:USD"} and e.feed._rest_motor() == (e._rest_tickers, 77.0),
   "motorul pornește fluxul nou cu rezervă și îi dă ultima lui citire REST")
e = motor(kraken_demo=True)
ok(type(e.feed) is W.TickerFeed and e.feed.url == W.WS_URL_DEMO and not e.feed.nou, "mediul demo: fluxul de până acum")

# biblioteca nu mai verifică UTF-8 literă cu literă în Python; mesajele ajung ca octeți, pe amândouă modulele
import websocket  # noqa: E402

from pariuai.wsfeed_spot import SpotFeed  # noqa: E402

pornit = []


class App:
    def __init__(self, url, **k): self.k = k
    def run_forever(self, **k): pornit.append(k)
    def close(self): pass


sp = SpotFeed("ws://proba", get=lambda *a: {})
sp.cat, sp.ult_catalog, sp.ws2sym = [1], time.time(), {"BTC/USD": "BTC/USD"}
with patch.object(websocket, "WebSocketApp", App):
    for x in (W.TickerFeed("ws://proba/v2"), W.TickerFeed("ws://proba/ws/v1"), sp):
        x._stop.wait = lambda s, x=x: x._stop.set()
        x._run()
sp._on_message(tk(symbol="BTC/USD").encode(), primit=T_TK)
ok(len(pornit) == 3 and all(k.get("skip_utf8_validation") and k["ping_interval"] == 30 for k in pornit) and sp.data["BTC/USD"]["bid"] == .10025, "fără verificarea UTF-8 în Python; mesajele ca octeți se citesc la fel", pornit)

# ---------- 4. pe servere locale: cade cel nou, preia cel vechi, se întoarce cel nou ----------
import websockets  # noqa: E402

for _k in ("NO_PROXY", "no_proxy"):
    os.environ[_k] = "127.0.0.1,localhost"
stare, cereri = {"nou": True}, []


def port_liber():
    with socket.socket() as q:
        q.bind(("127.0.0.1", 0))
        return q.getsockname()[1]


async def server_nou(ws):
    await ws.send('{"channel":"status","type":"update","data":[{"api_version":"v2","connection_id":7,"system":"online","version":"2.0.9"}]}')
    try:
        while stare["nou"]:
            try:
                m = json.loads(await asyncio.wait_for(ws.recv(), .1))
            except asyncio.TimeoutError:
                await ws.send('{"channel":"heartbeat"}')
                continue
            cereri.append(m)
            if m["method"] == "ping":
                await ws.send(json.dumps({"method": "pong", "req_id": m["req_id"]}))
            elif m["params"]["channel"] == "ticker":
                for s in m["params"]["symbol"]:
                    await ws.send(tk("snapshot", symbol=s, bid=100.0, ask=100.2, last=100.1, timestamp=rfc(time.time())))
        await ws.close()
    except websockets.ConnectionClosed:
        pass


async def server_vechi(ws):
    try:
        m = json.loads(await ws.recv())
        while True:
            for s in m["product_ids"]:
                await ws.send(json.dumps({"feed": "ticker", "product_id": s, "time": int(time.time() * 1000), "last": 200.1, "bid": 200.0, "ask": 200.2, "markPrice": 200.1, "funding_rate": .01}))
            await asyncio.sleep(.2)
    except websockets.ConnectionClosed:
        pass

pn, pv = port_liber(), port_liber()


def servere():
    async def m():
        async with websockets.serve(server_nou, "127.0.0.1", pn), websockets.serve(server_vechi, "127.0.0.1", pv):
            await asyncio.sleep(120)
    asyncio.run(m())


def pana(c, sec, ce):
    t = time.time()
    while time.time() - t < sec:
        if c():
            return
        time.sleep(.05)
    raise AssertionError(f"a expirat: {ce}; {d.status()} {jurnal}")


threading.Thread(target=servere, daemon=True).start()
for p in (pn, pv):
    pana_t = time.time() + 15
    while time.time() < pana_t:
        try:
            socket.create_connection(("127.0.0.1", p), timeout=.5).close()
            break
        except OSError:
            time.sleep(.1)
jurnal = []
d = W.FluxDublu({"nou": lambda: W.TickerFeed(f"ws://127.0.0.1:{pn}/v2/public"), "vechi": lambda: W.TickerFeed(f"ws://127.0.0.1:{pv}/ws/v1")}, jurnal=lambda m, niv: jurnal.append(m))
d.RABDARE_S, d.STABIL_S = .5, 1.
d.set_markets([{"id": "PF_XBTUSD", "symbol": "BTC/USD:USD"}, {"id": "PF_ETHUSD", "symbol": "ETH/USD:USD"}])
d.start()
bid = lambda: d.snapshot().get("BTC/USD:USD", {}).get("bid")
pana(lambda: d.healthy() and bid() == 100.0, 30, "fluxul nou")
ok(cereri[0]["params"]["asset_class"] == "derivatives" and d.status()["sistem"] == "online", "pe viu: conectare, abonare și cotații de pe fluxul nou")
stare["nou"] = False
pana(lambda: bid() == 200.0, 60, "rezerva")
ok(d.status()["flux"] == "vechi" and any("Pornesc rezerva" in m for m in jurnal), "serverul nou cade: prețurile vin din fluxul vechi", jurnal)
stare["nou"] = True
pana(lambda: bid() == 100.0 and d.status()["flux"] == "nou", 90, "revenirea")
pana(lambda: not d.status()["rezerva_pornita"], 15, "oprirea rezervei")
ok(d.healthy() and jurnal[-1].endswith("merge."), "serverul nou revine: înapoi la el, rezerva oprită", jurnal)
d.stop()
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
os._exit(0)
