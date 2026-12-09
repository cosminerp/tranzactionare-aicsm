"""[AI] 13 — P0.3: istoricul de spread de la Kraken (analytics „spreads”) și profilul oră × weekend, în umbră.
Profilul spreadului nu se putea estima din `inregistrari` (~2 zile; rularea 12 l-a respins pentru lipsă de date).
Kraken Futures publică, fără chei, cea mai bună cotație bid/ask din oră în oră pe ultimele luni (verificat pe
PF_XBTUSD: 1.590 de ore, 3.10 → 8.12.2026). Aplicația descarcă istoricul, construiește profilul (contracție n/(n+20))
și îl compară pe cotațiile live cu mediana folosită acum. Nu schimbă nicio decizie.
Rulează: python tests/test_ai_13.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai13_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import cost  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def raspuns(ts_s, bids, asks, more=False):
    return {"result": {"timestamp": ts_s, "data": {"bid": {"best_price": bids}, "ask": {"best_price": asks}},
                       "more": more}, "errors": []}


def adevar(ora, wk, baza=0.001):
    """Spreadul „adevărat” al pieței sintetice: de 4 ori mai mare la 22 UTC în zilele lucrătoare, dublu în weekend."""
    return baza * (4.0 if (ora == 22 and not wk) else 1.0) * (2.0 if wk else 1.0)


def serie(simbol, t0, ore, rng, baza=0.001):
    t = t0 + np.arange(ore) * H
    ora, wk = cost._celule(t)
    s = np.array([adevar(o, w, baza) for o, w in zip(ora, wk)]) * np.exp(rng.normal(0, 0.15, ore))
    return pd.DataFrame({"symbol": simbol, "ts": t, "spread": s})


def test_parsare():
    """Răspunsul Kraken (forma verificată pe PF_XBTUSD): secunde, prețuri ca text, null-uri; spread relativ la mijloc."""
    rows, more = cost.parse_spreads(raspuns([1791000000, 1791003600, 1791007200, 1791010800],
                                            ["84563", None, "84600", "100"], ["84564", "84700", "84590", "200"], True))
    assert more is True
    assert len(rows) == 1, f"null, bid > ask și spread absurd trebuie sărite: {rows}"
    t, b, a, s = rows[0]
    assert t == 1791000000 * 1000 and b == 84563.0 and a == 84564.0
    assert abs(s - 1 / 84563.5) < 1e-12
    assert cost.parse_spreads({}) == ([], False) and cost.parse_spreads(None) == ([], False)
    ok("parsarea răspunsului Kraken: ms, spread relativ, null/bid>ask/absurd sărite, „more”")


def test_profil():
    rng = np.random.default_rng(1)
    t0 = 1793577600000  # luni 2.11.2026 00:00 UTC
    assert tuple(int(x) for x in cost._celule([t0])[1]) == (0,)
    assert int(cost._celule([t0 + 5 * 86_400_000])[1][0]) == 1  # sâmbătă
    assert int(cost._celule([t0 + 22 * H])[0][0]) == 22
    kr = serie("A/USD:USD", t0, 56 * 24, rng)
    cut = int(kr["ts"].max())
    p = cost.profil_spread(kr, cut)
    zi22 = cost.spread_la(p, "A/USD:USD", t0 + 22 * H)
    zi10 = cost.spread_la(p, "A/USD:USD", t0 + 10 * H)
    wk10 = cost.spread_la(p, "A/USD:USD", t0 + 5 * 86_400_000 + 10 * H)
    assert zi22 > 2.5 * zi10, f"ora 22 UTC trebuie să iasă mult mai scumpă: {zi22} față de {zi10}"
    assert wk10 > 1.3 * zi10, f"weekendul trebuie să iasă mai scump: {wk10} față de {zi10}"
    n = p["n"][("A/USD:USD", 22, 0)]
    med = p["mediana"]["A/USD:USD"]
    brut = float(kr[(cost._celule(kr["ts"])[0] == 22) & (cost._celule(kr["ts"])[1] == 0)]["spread"].median())
    assert abs(zi22 - (med + n / (n + 20) * (brut - med))) < 1e-12, "contracția n/(n+20) spre mediana pieței"
    # fără informații din viitor: cotațiile de după `pana_la` nu schimbă nimic
    viitor = kr.assign(ts=kr["ts"] + 56 * 86_400_000, spread=kr["spread"] * 50)
    p2 = cost.profil_spread(pd.concat([kr, viitor]), cut)
    assert p2["celule"] == p["celule"] and p2["mediana"] == p["mediana"]
    assert cost.spread_la(p, "B/USD:USD", t0) is None
    # fereastra de 56 de zile: cotațiile mai vechi nu intră
    vechi = kr.assign(ts=kr["ts"] - 56 * 86_400_000, spread=kr["spread"] * 50)
    assert cost.profil_spread(pd.concat([vechi, kr]), cut)["mediana"] == p["mediana"]
    ok("profilul oră × weekend: 22 UTC și weekendul ies scumpe, contracție n/(n+20), fără viitor, fereastra 56 de zile")


def test_evaluare():
    """Pe cotațiile live, profilul (din istoricul Kraken) bate mediana când spreadul are tipar orar; doar trecutul."""
    rng = np.random.default_rng(2)
    t0 = 1793577600000
    kr = pd.concat([serie(s, t0, 60 * 24, rng, b) for s, b in (("A/USD:USD", 0.001), ("B/USD:USD", 0.003))])
    t_live = t0 + 57 * 86_400_000
    live = pd.concat([serie(s, t_live, 72, rng, b) for s, b in (("A/USD:USD", 0.001), ("B/USD:USD", 0.003))])
    # eticheta din `inregistrari` = ora cotației − 1 h
    iv = live.assign(ts=live["ts"] - H)[["ts", "symbol", "spread"]]
    kr_trecut = kr[kr["ts"] < t_live]
    r = cost.evalueaza_profil(kr_trecut, iv, 6 * H, bare=48)
    assert r["perechi"] > 0 and r["bare"] > 0
    assert r["mae_profil_pb"]["1"] < r["mae_mediana_pb"], r
    assert r["piete_kraken"] == 2 and r["zile_kraken"] > 50
    # fără viitor: cotații Kraken absurde după ultimul moment de estimare (t − orizont) nu schimbă rezultatul
    ultim_cut = int(iv["ts"].max()) - 6 * H
    absurd = pd.DataFrame({"symbol": "A/USD:USD", "ts": ultim_cut + H * np.arange(1, 200), "spread": 0.4})
    r2 = cost.evalueaza_profil(pd.concat([kr_trecut, absurd]), iv, 6 * H, bare=48)
    assert r2["mae_profil_pb"] == r["mae_profil_pb"] and r2["mae_mediana_pb"] == r["mae_mediana_pb"], (r, r2)
    # potrivirea directă a orelor: cu istoricul Kraken suprapus pe live, decalajul +1 h se potrivește exact
    r3 = cost.evalueaza_profil(pd.concat([kr_trecut, live]), iv, 6 * H, bare=48)
    assert r3["potrivire_pb"]["1"] == 0.0 and r3["potrivire_pb"]["0"] > 0, r3["potrivire_pb"]
    assert cost.evalueaza_profil(pd.DataFrame(), iv, 6 * H)["perechi"] == 0
    ok(f"verificarea pe live: eroarea profilului {r['mae_profil_pb']['1']} pb < mediana {r['mae_mediana_pb']} pb; "
       "fără viitor; potrivirea orelor")


def test_motor():
    ex = SyntheticExchange(n_crypto=6, n_stocks=1, bars=1300, seed=13)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "spread.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai13.json")
    eng.state_file = eng.state_file.with_name("stare_ai13.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai13.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets()
    acum = int(pd.Timestamp.now(tz="UTC").timestamp()) // 3600 * 3600
    cereri = []

    def spread_history(mid, since_s, interval=3600):
        cereri.append((mid, since_s))
        if mid.endswith("C0USD"):
            raise RuntimeError("404 Symbol or analytics type could not be found")
        ts = list(range(int(since_s) // 3600 * 3600, acum + 1, 3600))
        return cost.parse_spreads(raspuns(ts, ["100"] * len(ts), ["100.1"] * len(ts)))[0]

    ex.spread_history = spread_history
    eng._spread_istoric()
    n_piete = len(eng.markets)
    assert len(cereri) == n_piete, (len(cereri), n_piete)
    assert all(abs(s - (acum - 60 * 86400)) <= 3600 for _, s in cereri), "prima descărcare: 60 de zile"
    rows = eng.store.query("SELECT COUNT(*), COUNT(DISTINCT symbol) FROM spread_istoric")[0]
    assert rows[1] == n_piete - 1 and rows[0] >= (n_piete - 1) * 60 * 24, rows
    assert eng.state.get("spread_istoric_ts"), "momentul descărcării se ține minte (o dată la 6 ore)"
    assert isinstance(eng.profil_spread, dict) and eng.profil_spread["piete_kraken"] == n_piete - 1
    # a doua oară: piețele la zi nu se mai cer; piața fără istoric se reîncearcă de la 60 de zile
    cereri.clear()
    eng._spread_istoric()
    assert [m for m, _ in cereri] == [m["id"] for m in eng.markets if m["id"].endswith("C0USD")], cereri
    assert eng.store.query("SELECT COUNT(*) FROM spread_istoric")[0][0] == rows[0], "INSERT OR IGNORE, fără dubluri"
    # o eroare completă nu oprește nimic
    ex.spread_history = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("fără rețea"))
    eng.state["spread_istoric_ts"] = 0
    eng._spread_istoric()
    assert eng._spread_ist_busy is False
    # nu schimbă decizia: scorul economic rămâne cel calculat din `inregistrari`
    d = pd.DataFrame({"symbol": [m["symbol"] for m in eng.markets], "semnal": 0.4, "miscare_asteptata": 0.01})
    tick = {m["symbol"]: {"spread": 0.001, "funding": 0.0} for m in eng.markets}
    eng.tickers = tick
    a = cost.scor_economic(d, tick, {}, 6)
    b = eng._economic(d, None)
    assert a["e_net_pb"].tolist() == b["e_net_pb"].tolist()
    eng.update_candles()
    snap = eng.snapshot()
    assert "profil_spread" in snap and snap["profil_spread"]["piete_kraken"] == n_piete - 1
    ok(f"motorul: {rows[0]} cotații pe {rows[1]} piețe, incremental, eroarea nu oprește nimic, decizia neschimbată, "
       "în panou")


if __name__ == "__main__":
    try:
        test_parsare()
        test_profil()
        test_evaluare()
        test_motor()
        print(f"OK — {len(PASSED)} verificări [AI] 13")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
