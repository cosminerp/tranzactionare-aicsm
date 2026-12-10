import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 25 — U1 pe calea rapidă la știri: intrarea de învățare alege din TOATE piețele, nu doar din cele cu știre.
`fast_news` recalculează doar piețele cu știre și apela `trade` numai cu ele, iar intrarea de învățare (când nimic nu
trece pragul) se alegea din acea listă. Pe 8–10.12, 5 din 33 de intrări de învățare au fost alese „din 1–2 piețe
lichide” (NVDAX ×2, CRCLX, COINX ×2: acțiuni xStocks cu știri), cu E_net median −20,7 pb față de −14,2 pb la cele
alese din ~65 de piețe. Acum: ieșirile și intrările peste prag folosesc tot piețele recalculate, iar intrarea de
învățare alege din lista completă (cele recalculate + restul de la ultima bară). Rulează: python tests/test_ai_25.py"""
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai25_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai import engine as engine_mod  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
ETICHETA = getattr(engine_mod, "ETICHETA_INVATARE", "[învățare]")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 10, "prag_semnal": 0.99, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False, "piramidare": False})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "ai25.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai25.json"); eng.paper.reset(10000.0)
    eng.state_file = eng.state_file.with_name("stare_ai25.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai25.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    # pornim fără poziții și fără intrări în registru: următoarea intrare de învățare e liberă
    for s_ in list(eng.broker.positions):
        eng.broker.close(s_, float(eng.prices.get(s_) or eng.broker.positions[s_]["entry"]), "test")
    eng.store.execute("DELETE FROM trades")
    return eng, ex


def _scoruri(eng):
    """Pe datele sintetice, toate piețele au E_net −18 pb (semnal 0). Dăm ultimei decizii complete scoruri diferite
    (LONG −40 … −7 pb, SHORT −45 … −23 pb), ca alegerea să depindă de lista din care se alege."""
    d = eng.decisions.copy().reset_index(drop=True)
    d["e_long_pb"] = [-40.0 + 3.0 * i for i in range(len(d))]
    d["e_short_pb"] = [-45.0 + 2.0 * i for i in range(len(d))]
    eng.decisions = d
    return d


def _invatare(eng):
    return {s: p for s, p in eng.broker.positions.items() if str(p.get("why") or "").startswith(ETICHETA)}


def _asteptat(eng, dec):
    """Ce ar alege intrarea de învățare din lista `dec`: latura cu E_net maxim (0 LONG / 0 SHORT în 24 h), apoi piața."""
    d = eng._eligibile_invatare(dec, eng._cache["candles"])
    side = 1 if float(d["e_long_pb"].max()) >= float(d["e_short_pb"].max()) else -1
    col = "e_long_pb" if side > 0 else "e_short_pb"
    best = d.sort_values(col, ascending=False, kind="stable").iloc[0]
    return d, side, col, str(best["symbol"]), float(best[col])


def test_calea_rapida_alege_din_toate():
    eng, ex = _engine()
    dec = _scoruri(eng)
    assert dec is not None and len(dec) >= 6 and float(dec["semnal"].abs().max()) < 0.99, "pragul de test nu e atins"
    d, side, col, best, e_best = _asteptat(eng, dec)
    assert len(d) >= 4, f"prea puține piețe eligibile în test: {len(d)}"
    # știrea lovește o piață eligibilă care NU e cea mai bună (cea mai slabă după E_net pe ambele laturi)
    slaba = d.assign(_m=d[["e_long_pb", "e_short_pb"]].max(axis=1)).sort_values("_m", kind="stable").iloc[0]["symbol"]
    assert slaba != best
    eng.fast_news([slaba])
    assert int(eng.funnel.get("analizate", -1)) == 1, f"ieșirile / pragul nu mai folosesc doar piața recalculată: {eng.funnel}"
    inv = _invatare(eng)
    assert len(inv) == 1, f"lipsește intrarea de învățare pe calea rapidă: {eng.funnel}"
    sym, p = next(iter(inv.items()))
    why = eng.store.query("SELECT why FROM trades WHERE symbol = ?", (sym,))[-1][0]
    n = int(re.search(r"din (\d+) piețe", why).group(1))
    # aceeași alegere ca regula U1 pe lista completă de după știre (piața recalculată + restul de la ultima bară)
    tinute = dict(eng.broker.positions)  # lista eligibilă de dinaintea intrării (fără poziția tocmai deschisă)
    eng.broker.positions.clear()
    try:
        d2, side2, col2, best2, e2 = _asteptat(eng, eng.decisions)
    finally:
        eng.broker.positions.update(tinute)
    assert n == len(d2) and n > 1, f"lipsește U1 pe lista completă: intrarea a fost aleasă din {n} piață(e) " \
                                   f"(eligibile în total: {len(d2)}); why: {why[:120]}"
    assert sym == best2 and p["side"] == side2, (sym, best2, p["side"], side2)
    ok(f"știre pe {slaba.split('/')[0]}: intrarea de învățare e {sym.split('/')[0]} "
       f"{'LONG' if side2 > 0 else 'SHORT'}, E_net maxim din {n} piețe (înainte: din 1, piața cu știre)")
    return eng


def test_bara_normala_neschimbata():
    # pe bara normală (fără `toate`), intrarea se alege din lista primită, exact ca înainte
    eng, ex = _engine()
    dec = _scoruri(eng)
    d, side, col, best, e_best = _asteptat(eng, dec)
    eng.trade(dec, eng._cache["candles"])
    inv = _invatare(eng)
    assert list(inv) == [best] and inv[best]["side"] == side, (list(inv), best)
    # `toate` gol sau lipsă: se folosește `decided`
    for s_ in list(eng.broker.positions):
        eng.broker.close(s_, float(eng.prices.get(s_) or eng.broker.positions[s_]["entry"]), "test")
    eng.store.execute("DELETE FROM trades")
    eng.trade(dec, eng._cache["candles"], toate=dec.iloc[0:0])
    inv = _invatare(eng)
    assert list(inv) == [best], (list(inv), best)
    ok(f"bara normală: aceeași intrare ca înainte ({best.split('/')[0]}, E_net {e_best:+.1f} pb); "
       f"cu lista completă goală se folosește lista primită")


if __name__ == "__main__":
    try:
        test_calea_rapida_alege_din_toate()
        test_bara_normala_neschimbata()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
