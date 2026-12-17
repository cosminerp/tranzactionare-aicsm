"""Teste pentru fiecare problemă găsită la audit. Rulează: python tests/test_audit.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import json
import math
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone

TMP = tempfile.mkdtemp(prefix="pariuai_audit_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.broker import LiveBroker, PaperBroker  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import KrakenExchange, SyntheticExchange  # noqa: E402
from pariuai.risk import RiskGate, market_leverage, stop_distance  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


# ---------------------------------------------------------------- bursă falsă pentru modul real
class FakeCCXT:
    def __init__(self, fail_stop=False, portfolio=10000.0):
        self.pos = {}          # symbol -> contracte (+ long / - short)
        self.open_orders = []  # stopuri active
        self.sent = []         # tot ce s-a trimis
        self.cancelled = []
        self.fail_stop = fail_stop
        self.portfolio = portfolio
        self.price = 100.0

    def create_orders(self, reqs):
        out = []
        for r in reqs:
            self.sent.append(r)
            p = r["params"]
            if "stopPrice" in p:
                if self.fail_stop:
                    out.append({"status": "rejected"}); continue
                self.open_orders.append({"clientOrderId": p["cliOrdId"], "info": {"cliOrdId": p["cliOrdId"]},
                                         "stopPrice": p["stopPrice"], "side": r["side"]})
                out.append({"status": "open"})
            else:
                q = r["amount"] * (1 if r["side"] == "buy" else -1)
                if p.get("reduceOnly") and self.pos.get(r["symbol"], 0) == 0:
                    out.append({"status": "rejected"}); continue
                self.pos[r["symbol"]] = self.pos.get(r["symbol"], 0) + q
                out.append({"status": "closed"})
        return out

    def fetch_positions(self, symbols=None):
        return [{"symbol": s, "contracts": abs(q), "side": "long" if q > 0 else "short", "markPrice": self.price}
                for s, q in self.pos.items() if q != 0 and (not symbols or s in symbols)]

    def fetch_open_orders(self, symbol=None):
        return list(self.open_orders)

    def cancel_all_orders(self, symbol=None):
        self.cancelled.append(("all", symbol)); self.open_orders = []

    def cancel_orders(self, ids, symbol=None, params=None):
        cids = (params or {}).get("clientOrderIds", [])
        self.cancelled += cids
        self.open_orders = [o for o in self.open_orders if o["clientOrderId"] not in cids]

    def set_leverage(self, lev, symbol):
        pass

    def amount_to_precision(self, symbol, x):
        return f"{math.floor(x * 1000) / 1000:.3f}"

    def fetch_balance(self):
        return {"total": {"USD": 1.0}, "info": {"accounts": {"flex": {"portfolioValue": str(self.portfolio)}}}}


def fake_kraken(fake):
    ex = KrakenExchange.__new__(KrakenExchange)
    ex.ccxt = fake; ex.has_keys = True; ex._markets = None
    return ex


def test_live_broker():
    st = Store(os.path.join(TMP, "live.db"))
    fake = fake_kraken(FakeCCXT(portfolio=12345.0))
    if config.DOAR_SIMULARE:
        from unittest import TestCase
        with TestCase().assertRaisesRegex(RuntimeError, "Profil exclusiv de simulare"):
            LiveBroker(st, fake)
        assert not fake.ccxt.sent
        ok("profilul de simulare refuză brokerul real înaintea oricărui ordin")
        return
    lb = LiveBroker(st, fake)
    # valoarea contului vine din portfolioValue, nu din „USD total” (care ignoră pozițiile deschise)
    assert lb.equity({}) == 12345.0
    ok("modul real: capitalul se citește corect (portfolioValue, cu pozițiile deschise)")
    lb.open("BTC/USD:USD", 1, 0.5, 100.0, 97.0, 2, "test", 1.5)
    entry, stop = fake.ccxt.sent[0], fake.ccxt.sent[1]
    assert entry["type"] == "market" and "cliOrdId" in entry["params"]
    assert stop["params"]["stopPrice"] == 97.0 and stop["params"]["reduceOnly"] and stop["params"]["triggerSignal"] == "mark"
    assert stop["side"] == "sell" and stop["amount"] == 0.5
    assert "BTC/USD:USD" in lb.positions and lb.positions["BTC/USD:USD"]["size"] == 0.5
    ok("modul real: intrare + stop pe bursă (reduce-only, declanșat pe preț de marcaj, ID propriu)")
    # mutarea stopului: întâi stopul nou, apoi anularea celui vechi; cel mult o dată pe minut
    old_id = lb.positions["BTC/USD:USD"]["stop_id"]
    lb.positions["BTC/USD:USD"]["stop_moved_at"] = 0
    lb.update_stop("BTC/USD:USD", 99.0)
    assert old_id in fake.ccxt.cancelled and len(fake.ccxt.open_orders) == 1
    assert fake.ccxt.open_orders[0]["stopPrice"] == 99.0
    n_sent = len(fake.ccxt.sent)
    lb.update_stop("BTC/USD:USD", 99.5)  # prea curând: nu se mai trimite nimic
    assert len(fake.ccxt.sent) == n_sent
    ok("modul real: stopul urmăritor se mută fără gol de protecție și fără să consume bugetul API")
    # stop respins -> poziția se închide imediat
    fake2 = fake_kraken(FakeCCXT(fail_stop=True))
    lb2 = LiveBroker(Store(os.path.join(TMP, "live2.db")), fake2)
    lb2.file = lb2.file.with_name("real2.json")
    try:
        lb2.open("ETH/USD:USD", 1, 1.0, 100.0, 97.0, 2, "test", 3.0)
        raise AssertionError("trebuia să refuze")
    except RuntimeError:
        pass
    assert fake2.ccxt.pos.get("ETH/USD:USD", 0) == 0 and "ETH/USD:USD" not in lb2.positions
    ok("modul real: fără stop confirmat, poziția se închide pe loc (nu rămâne descoperită)")


def test_risk():
    s = config.load() | {"levier_global": 3, "levier_piete": {"X": 10, "Y": 1}, "risc_pe_tranzactie_pct": 1.0,
                         "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "max_pozitii": 25}
    assert market_leverage(s, "Y", 50) == 1 and market_leverage(s, "Z", 50) == 3 and market_leverage(s, "Z", 2) == 2
    ok("levier: plafonul pe piață și cel al Kraken sunt respectate")
    g = RiskGate(s, 10000, 10000, 10000)
    units, lev, sd = g.size("Z", 100.0, 0.01, 50, {}, None, 1)
    assert abs(units * 100 * sd - 100) < 1e-6 or units * 100 <= 10000 * 3 * 0.35 + 1e-6
    ok("mărime poziție: riscul până la stop = 1% din cont (sau mai puțin, dacă îl taie plafonul)")
    corr = pd.DataFrame([[1, .9], [.9, 1]], index=["A", "B"], columns=["A", "B"])
    near = {"B": {"side": 1, "risk_usd": 130.0, "notional": 1000}}   # 130 + 30 > 150 (jumătate din bugetul zilei)
    room = {"B": {"side": 1, "risk_usd": 110.0, "notional": 1000}}   # 110 + 30 <= 150
    assert g.size("A", 100.0, 0.01, 50, near, corr, 1, 0.3)[0] == 0
    assert g.size("A", 100.0, 0.01, 50, room, corr, 1, 0.3)[0] != 0
    assert g.size("A", 100.0, 0.01, 50, near, corr, -1, 0.3)[0] != 0
    ok("poziții corelate: același pariu (ex. altcoins legate de BTC) e plafonat; direcția opusă e acoperire, permisă")
    assert abs(g.room_left({"B": {"side": 1, "risk_usd": 100.0, "notional": 1}}) - 200.0) < 1e-6
    ok("bugetul zilei: riscul tuturor pozițiilor deschise nu poate depăși distanța până la stopul zilnic")
    g2 = RiskGate(s, 9750, 10000, 10000)  # deja -2,5% azi: mai încap doar 50 USD de risc
    u, lv, sd2 = g2.size("Z", 100.0, 0.01, 50, {}, None, 1)
    assert u * 100 * sd2 <= 50.0 + 1e-6
    assert RiskGate(s, 9705, 10000, 10000).size("Z", 100.0, 0.01, 50, {}, None, 1)[0] == 0
    ok("stop zilnic: o poziție nouă riscă cel mult cât a mai rămas până la -3% pe zi")
    g3 = RiskGate(s, 10800, 10800, 12000)
    assert g3.total_breached() and abs(g3.drawdown_pct() - 10.0) < 1e-9
    assert RiskGate(s, 11100, 11100, 12000).preventive_scale() == 0.5 and RiskGate(s, 11300, 11300, 12000).preventive_scale() == 1.0
    ok("stop total: -10% din MAXIMUL atins (12.000 -> oprire la 10.800); de la -7% riscul se înjumătățește")
    assert stop_distance(0.001, 0.01, 6) > 0.02  # stopul ține cont de volatilitatea pe orizont, nu doar de ATR
    ok("stopul e destul de larg cât să nu fie atins de zgomotul normal")


def make_engine(tag):
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare"})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, f"{tag}.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(f"sim_{tag}.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles(); eng.train("(test)")
    return eng, ex


def test_engine_paths():
    eng, ex = make_engine("e1")
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    n1 = eng.store.query("SELECT COUNT(*) FROM predictions")[0][0]
    cash_before = eng.paper.cash
    for sym in list(eng.paper.positions):
        eng.tickers[sym]["funding"] = 0.001
    eng.on_bar()  # decizie forțată (de o știre) în aceeași bară
    n2 = eng.store.query("SELECT COUNT(*) FROM predictions")[0][0]
    assert n1 == n2, "predicții dublate"
    assert eng.paper.cash == cash_before or not eng.paper.positions, "funding plătit de două ori"
    ok("o decizie repetată în aceeași bară nu dublează predicțiile și nici costul de finanțare")
    # stop cu salt de preț: execuție la prețul pieței, nu la stop (prin bucla reală tick())
    sym = "C0/USD:USD"
    eng.paper.positions.pop(sym, None)
    eng.paper.open(sym, 1, 1.0, 100.0, 97.0, 2, "t", 3.0)
    real_tickers = eng.ex.tickers
    eng.ex.tickers = lambda: {**real_tickers(), sym: {"last": 90.0, "mark": 90.0, "funding": 0.0, "oi": 0, "vol24": 1, "change24": 0, "spread": 0.0002}}
    eng.tick()
    eng.ex.tickers = real_tickers
    pnl = eng.store.query("SELECT pnl FROM trades WHERE symbol=? ORDER BY id DESC LIMIT 1", (sym,))[0][0]
    assert sym not in eng.paper.positions and pnl < -9.5, pnl
    ok("stop atins după un salt de preț: pierderea se calculează la prețul real (90), nu la stop (97)")
    assert "peste_prag" in eng.funnel or "blocat" in eng.funnel
    ok("pâlnia deciziei e completată (interfața arată de ce s-a tranzacționat sau nu)")
    # stop zilnic -> pauză -> zi nouă -> reluare
    eng.state["capital_inceput_zi"] = eng.paper.equity(eng.prices) / 0.96
    eng.state["zi"] = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    eng.tick()
    assert eng.state.get("pauza_pana_la") and not eng.paper.positions
    eng.state["zi"] = "2000-01-01"; eng.state["pauza_pana_la"] = "2000-01-02"
    eng.tick()
    assert eng.state.get("pauza_pana_la") is None
    ok("stop zilnic: închide tot, pauză, iar a doua zi (UTC) se reia singur")
    # starea se scrie atomic și se recitește identic
    eng.state["test"] = 123; eng._save_state()
    assert json.loads(eng.state_file.read_text())["test"] == 123 and not eng.state_file.with_suffix(".tmp").exists()
    ok("starea (maximul contului, opririle) se salvează atomic")


def test_external_positions():
    eng, ex = make_engine("e2")
    eng.tick(); ex.advance(1); eng.tick()
    eng.external = {"C9/USD:USD": {"side": 1, "notional": 25000.0, "risk_usd": 750.0}}
    eng.on_bar()
    used = sum(p["notional"] for p in eng.paper.positions.values())
    assert used <= 10000 * 3 - 25000 + 1e-6 + 1  # marja folosită de poziția externă nu mai e disponibilă
    ok("pozițiile deschise manual pe Kraken intră în calculul riscului")


def test_bootstrap_and_snapshot():
    """Pornirea completă (ca la un utilizator nou) și starea trimisă interfeței, cu toate componentele AI."""
    config.save({"capital_simulare": 10000.0, "pornit": True, "mod": "simulare"})
    ex = SyntheticExchange(n_crypto=8, n_stocks=2, bars=1100, seed=21)
    ex.cursor = 1000
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "boot.db")), fast_test=True)
    eng.news.fetch_rss = lambda: []
    eng.bootstrap()
    assert eng.progress["etapa"] == "activ" and eng.brain.models
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    from pariuai.web import clean
    snap = clean({**eng.snapshot(), "poarta_real": eng.gate_real()})
    json.dumps(snap, allow_nan=False)
    for k in ("regim", "harta", "meta", "catalog", "stres", "palnie", "creier", "istoric15"):
        assert k in snap, k
    assert set(snap["creier"]["experti"]) == {"trend", "revenire", "relatii", "stiri", "maestri", "ml"}
    ok("pornirea completă merge cap-coadă și panoul primește toate componentele AI")


def test_fast_news():
    """Știre importantă: decizie în sub o secundă, doar pe piețele afectate, fără descărcare de lumânări."""
    eng, ex = make_engine("fast")
    eng.tick(); ex.advance(1); eng.tick(); eng.on_bar()
    sym = "C2/USD:USD"
    eng.news.base_to_symbol["BTC"] = sym  # „bitcoin” din titlu -> piața C2 în bursa de test
    eng._news_seen = 0
    eng.news.ingest([{"title": "Bitcoin hack exploit drained", "source": "t", "url": "", "ts": int(time.time() * 1000),
                      "summary": "", "sentiment": -0.9, "category": "hack", "importance": 0.95}], live=True)
    calls = []
    real = eng.ex.ohlcv
    eng.ex.ohlcv = lambda *a, **k: calls.append(1) or real(*a, **k)
    before = float(eng._cache["rows"].set_index("symbol").loc[sym, "news_score"])
    eng.check_important_news()
    eng.ex.ohlcv = real
    row = eng.decisions[eng.decisions["symbol"] == sym]
    assert not calls, "a descărcat lumânări"
    assert eng.fast_ms is not None and eng.fast_ms < 1000, eng.fast_ms
    assert not row.empty
    ok(f"știre importantă: doar piața afectată recalculată în {eng.fast_ms} ms, fără descărcare de lumânări")


def test_ws_feed():
    """Fluxul WebSocket: citește prețurile, se reconectează singur dacă serverul cade."""
    import asyncio, threading
    import websockets
    from pariuai.wsfeed import TickerFeed
    import socket
    with socket.socket() as _s:          # port liber (pe Windows 18765 poate fi ocupat sau rezervat)
        _s.bind(("127.0.0.1", 0))
        port = _s.getsockname()[1]
    for _k in ("NO_PROXY", "no_proxy"):  # conexiunea locală nu trece printr-un proxy setat pe calculator
        os.environ[_k] = "127.0.0.1,localhost"
    state = {"drops": 0}

    async def handler(ws):
        sub = json.loads(await ws.recv())
        assert sub["feed"] == "ticker"
        for i in range(5):
            for pid in sub["product_ids"]:
                await ws.send(json.dumps({"feed": "ticker", "product_id": pid, "last": 100 + i, "markPrice": 100 + i,
                                          "bid": 99.9, "ask": 100.1, "funding_rate": 0.01, "openInterest": 5}))
            await asyncio.sleep(0.05)
        if state["drops"] == 0:
            state["drops"] += 1
            await ws.close()  # serverul „cade” o dată
            return
        await asyncio.sleep(30)

    def serve():
        async def main():
            async with websockets.serve(handler, "127.0.0.1", port):
                await asyncio.sleep(40)
        asyncio.run(main())

    threading.Thread(target=serve, daemon=True).start()
    t0 = time.time()
    while time.time() - t0 < 10:         # așteaptă până ascultă serverul (pe Windows pornirea e mai lentă)
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
            break
        except OSError:
            time.sleep(0.2)
    f = TickerFeed(f"ws://127.0.0.1:{port}")
    f.set_markets([{"id": "PF_XBTUSD", "symbol": "BTC/USD:USD"}, {"id": "PF_ETHUSD", "symbol": "ETH/USD:USD"}])
    f.start()
    deadline = time.time() + 20
    while time.time() < deadline and not (f.reconnects >= 1 and f.healthy()):
        time.sleep(0.2)
    snap = f.snapshot()
    f.stop()
    assert f.reconnects >= 1 and f.healthy(), f.status()
    t = snap["BTC/USD:USD"]
    assert t["last"] >= 100 and abs(t["spread"] - 0.002) < 1e-3 and abs(t["funding"] - 0.01 / t["mark"]) < 1e-9
    ok(f"prețuri în flux continuu (WebSocket): citite corect și reconectare automată ({f.reconnects} reconectare)")


def test_maestri_features():
    """Trăsăturile maeștrilor nu privesc în viitor și fac ce spun (canal Turtles, momentum AQR, lichiditate)."""
    from pariuai import features
    ex = SyntheticExchange(n_crypto=6, n_stocks=2, bars=1000, seed=3)
    ex.cursor = 1000
    rows = []
    for m in ex.markets():
        for r in ex.ohlcv(m["symbol"], "1h", limit=1000):
            rows.append((m["symbol"], *r))
    C = pd.DataFrame(rows, columns=["symbol", "ts", "o", "h", "l", "c", "v"])
    classes = {m["symbol"]: m["clasa"] for m in ex.markets()}
    days = pd.date_range(pd.Timestamp(int(C.ts.min()), unit="ms").normalize() - pd.Timedelta(days=40),
                         pd.Timestamp(int(C.ts.max()), unit="ms").normalize(), freq="D")
    macro = pd.DataFrame([(sid, d.strftime("%Y-%m-%d"), 20.0 + i) for sid in ("VIXCLS", "BAMLH0A0HYM2", "DTWEXBGS", "DGS10")
                          for i, d in enumerate(days)], columns=["serie", "d", "val"])
    full = features.build(C, classes, 6, with_target=False, macro=macro)
    cut_ts = sorted(C.ts.unique())[850]
    part = features.build(C[C.ts <= cut_ts], classes, 6, with_target=False, macro=macro)
    cols = ["tsm_24", "tsm_72", "tsm_168", "tsm_720", "brk20", "brk55", "range_pos55", "xs_mom_24", "xs_mom_168",
            "mac_vix", "mac_credit_ch"]
    a = full[full.ts == cut_ts].set_index("symbol")[cols].sort_index()
    b = part[part.ts == cut_ts].set_index("symbol")[cols].sort_index()
    assert np.allclose(a.values.astype(float), b.values.astype(float), equal_nan=True, rtol=1e-4, atol=1e-5)
    assert a["tsm_720"].notna().all() and a["brk55"].isin([-1, 0, 1]).all()
    ok("maeștrii (Turtles 20/55, momentum AQR 1z-30z, momentum relativ): identici cu sau fără viitor -> fără trișat")
    # Turtles: o ieșire peste maximul ultimelor 55 de bare = +1; sub minim = -1
    one = full[full.symbol == full.symbol.iloc[0]].sort_values("ts")
    brk = one["brk55"].values
    assert np.nanmin(brk) >= -1 and np.nanmax(brk) <= 1 and (np.nansum(np.abs(brk)) > 0)
    # lichiditate (Druckenmiller): valoarea folosită într-o zi e cea de acum 2 zile (FRED publică cu întârziere)
    d = pd.Timestamp(int(cut_ts), unit="ms").normalize()
    exp = 20.0 + list(days).index(d - pd.Timedelta(days=2))
    assert abs(float(a["mac_vix"].iloc[0]) - exp) < 1e-6
    ok("lichiditate Fed/credit/dolar/VIX (Druckenmiller): folosește doar date deja publicate (întârziere 2 zile)")


def test_piramidare():
    """Adaugă doar la câștigătoare deja protejate pe zero pierdere, o singură dată; niciodată la pierderi."""
    eng, ex = make_engine("pir")
    eng.on_bar()
    d = eng.decisions.copy()
    assert not d.empty
    sym = d.iloc[0]["symbol"]
    px = float(d.iloc[0]["c"])
    eng.prices[sym] = px
    side = 1
    d.loc[d.symbol == sym, ["semnal", "consens"]] = [0.9, 4]
    d = d[d.symbol == sym]
    b = eng.broker
    for k in list(b.positions):
        b.close(k, eng.prices.get(k, b.positions[k]["entry"]), "test")
    # 1) poziție pe pierdere (stop sub intrare): nu se adaugă nimic
    b.open(sym, side, 1.0, px * 1.02, px * 0.99, 2, "test", 0.03 * px)
    eng.trade(d.assign(semnal=0.9, consens=4), eng.store.candles())
    assert b.positions[sym]["size"] == 1.0 and eng.funnel.get("adaugari", 0) == 0
    ok("piramidare: nu adaugă NICIODATĂ la o poziție pe pierdere sau neprotejată (Paul Tudor Jones)")
    # 2) poziție câștigătoare, stop mutat pe zero pierdere: o singură adăugare
    b.close(sym, px, "test")
    b.open(sym, side, 1.0, px * 0.97, px * 0.95, 2, "test", 0.02 * px)
    b.update_stop(sym, b.positions[sym]["entry"])
    # blocată pe zero pierdere -> din bugetul zilei rămân doar costurile ieșirii și comisioanele ([CONT] V6, 10.12)
    p0 = b.positions[sym]
    assert 0 < p0["risk_usd"] < 0.005 * p0["entry"] * p0["size"], p0["risk_usd"]
    eng.trade(d.assign(semnal=0.9, consens=4), eng.store.candles())
    p = b.positions[sym]
    assert p["size"] > 1.0 and p.get("adaugari") == 1 and eng.funnel.get("adaugari") == 1
    assert p["risk_usd"] <= 0.01 * eng._risk_gate().equity * 1.0001  # riscul adăugării ≤ 1% din cont
    size_after = p["size"]
    eng.trade(d.assign(semnal=0.9, consens=4), eng.store.candles())
    assert b.positions[sym]["size"] == size_after
    ok("piramidare: o singură adăugare la câștigătoarea protejată, cu risc ≤ 1% (Turtles, Livermore)")
    # 3) AI-ul nu mai susține direcția -> nu adaugă
    b.close(sym, px, "test")
    b.open(sym, side, 1.0, px * 0.97, px * 0.95, 2, "test", 0.02 * px)
    b.update_stop(sym, b.positions[sym]["entry"])
    eng.trade(d.assign(semnal=0.05, consens=1), eng.store.candles())
    assert b.positions[sym]["size"] == 1.0
    config.save({"piramidare": False}); eng.s = config.load()
    eng.trade(d.assign(semnal=0.9, consens=4), eng.store.candles())
    assert b.positions[sym]["size"] == 1.0
    config.save({"piramidare": True}); eng.s = config.load()
    ok("piramidare: doar dacă AI-ul încă susține direcția; butonul o poate opri")


def test_live_pyramid_safe():
    st = Store(os.path.join(TMP, "livepyr.db"))
    fake = fake_kraken(FakeCCXT())
    if config.DOAR_SIMULARE:
        from unittest import TestCase
        with TestCase().assertRaisesRegex(RuntimeError, "Profil exclusiv de simulare"):
            LiveBroker(st, fake)
        assert not fake.ccxt.sent and not fake.ccxt.open_orders
        ok("piramidarea nu poate crea poziții reale în simulare")
        return
    lb = LiveBroker(st, fake)
    lb.file = lb.file.with_name("real_pyr.json")
    lb.open("SOL/USD:USD", 1, 1.0, 100.0, 97.0, 2, "test", 3.0)
    lb.positions["SOL/USD:USD"]["stop_moved_at"] = 0
    lb.update_stop("SOL/USD:USD", 100.0)
    assert lb.add("SOL/USD:USD", 0.5, 104.0, 2.0)
    stops = [o for o in fake.ccxt.open_orders]
    assert len(stops) == 1 and fake.ccxt.sent[-1]["amount"] == 1.5  # stopul nou acoperă toată cantitatea
    assert fake.ccxt.pos["SOL/USD:USD"] == 1.5
    ok("modul real, piramidare: stopul de pe bursă e refăcut pentru toată cantitatea nouă")
    fake.ccxt.fail_stop = True
    lb.positions["SOL/USD:USD"]["adaugari"] = 0
    assert not lb.add("SOL/USD:USD", 0.5, 106.0, 2.0)
    assert fake.ccxt.pos["SOL/USD:USD"] == 1.5 and lb.positions["SOL/USD:USD"]["size"] == 1.5
    assert lb.positions["SOL/USD:USD"]["adaugari"] == 0
    ok("modul real, piramidare: dacă stopul nou nu se confirmă, adăugarea se anulează pe loc (nimic descoperit)")


def test_json_clean():
    from pariuai.web import clean
    d = clean({"a": float("nan"), "b": [1.0, float("inf")], "c": np.float32(1.5), "d": np.int64(3)})
    json.dumps(d, allow_nan=False)
    ok("interfața primește mereu JSON valid (fără NaN)")


def test_15y_stock_features():
    from pariuai.istoric15 import LongMemory
    st = Store(os.path.join(TMP, "lm.db"))
    lm = LongMemory(st)
    days = pd.date_range("2018-01-01", "2020-12-31", freq="D")
    rows = []
    for t, cal in (("BTC-USD", days), ("SPY", days[days.dayofweek < 5])):
        c = 100 * np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, len(cal))))
        rows += [(t, d.strftime("%Y-%m-%d"), x, x, x, x, 1.0) for d, x in zip(cal, c)]
    st.executemany("INSERT INTO daily VALUES (?,?,?,?,?,?,?)", rows)
    df = lm.features(True)
    spy = df[(df["ticker"] == "SPY") & (df["d"] > "2019-01-01")]
    assert spy["d5"].notna().mean() > 0.99 and spy["fwd"].notna().mean() > 0.98
    assert (spy["d"].dt.dayofweek < 5).all()
    ok("15 ani: acțiunile își calculează indicatorii pe zile de bursă (weekendul crypto nu le strică)")


def main():
    t0 = time.time()
    print("Audit Pariu AI — teste:")
    test_risk()
    test_live_broker()
    test_json_clean()
    test_ws_feed()
    test_bootstrap_and_snapshot()
    test_fast_news()
    test_15y_stock_features()
    test_maestri_features()
    test_live_pyramid_safe()
    test_piramidare()
    test_engine_paths()
    test_external_positions()
    print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT ({time.time()-t0:.0f}s)")


if __name__ == "__main__":
    try:
        main()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
