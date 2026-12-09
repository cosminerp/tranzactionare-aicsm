"""[AI] 11 — după o repornire, prima bară se decide cu studiul pe 15 ani (umbra „15 ani” și stresul pieței).
Pe 8.12.2026 aplicația a repornit la 06:57 UTC (actualizare); bara de 06:00 s-a închis la 07:00, dar semnalele studiului
pe 15 ani veneau abia după descărcarea Yahoo/Fed (~07:03). Bara s-a decis fără ele: 0 din 178 de predicții „istoric”
(umbra verificată după 6 ore, pentru retestarea din 14 zile) și stresul pieței necontat în mărimea pozițiilor.
Modelul e deja încărcat din memorie_lunga.pkl și zilele sunt în baza de date, deci semnalele se refac înainte de decizie.
Rulează: python tests/test_ai_11.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai11_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _engine():
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=13)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "repornire.db")), fast_test=True)
    eng.paper.file = eng.paper.file.with_name("sim_ai11.json")
    eng.state_file = eng.state_file.with_name("stare_ai11.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name("lab_ai11.json"); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def _repornire(eng, model=True):
    """Starea de după repornire: modelul pe 15 ani încărcat din fișier, semnalele încă necalculate (descărcarea Yahoo/Fed
    abia a pornit). refresh_signals din baza de date e înlocuit cu unul determinist, numărat."""
    lm = eng.longmem
    lm.model = object() if model else None
    lm.signals = {}
    lm.stress = 0.0
    lm.last_update = 0
    apeluri = []

    def refresh(markets):
        apeluri.append(len(markets))
        lm.signals = {m["symbol"]: (0.2 if i % 2 else -0.1) for i, m in enumerate(markets)}
        lm.stress = 0.95  # VIX și creditul în top 10% din 15 ani: riscul la 0,6
        import time
        lm.last_update = time.time()

    lm.refresh_signals = refresh
    return apeluri


def test_prima_bara_dupa_repornire():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    eng, ex = _engine()
    eng.paper.reset(10000.0)
    eng.train("(test)")
    eng.tick(); eng.on_bar()                       # procesul vechi: o bară decisă normal
    ex.advance(1); eng.tick()                      # repornire chiar înainte de închiderea barei următoare
    apeluri = _repornire(eng)
    scala = {}
    decide = eng.brain.decide

    def spion(voices, horizon, regime=None):     # ce știa decizia în clipa ei
        scala["stres"] = eng.longmem.risk_scale()
        scala["istoric"] = int((voices["istoric"] != 0).sum())
        scala["voci"] = voices.copy(); scala["w"] = eng.brain.current_weights(regime)
        return decide(voices, horizon, regime)

    eng.brain.decide = spion
    eng.on_bar()
    eng.brain.decide = decide
    bara = int(eng.last_bar_ts)
    n = len(eng.markets)
    nist = eng.store.query("SELECT COUNT(*) FROM predictions WHERE ts=? AND voice='istoric'", (bara,))[0][0]
    nans = eng.store.query("SELECT COUNT(*) FROM predictions WHERE ts=? AND voice='ansamblu'", (bara,))[0][0]
    assert nans > 0, "bara nu s-a decis"
    assert nist == nans, f"prima bară după repornire s-a decis fără studiul pe 15 ani: {nist} predicții „istoric” din {nans}"
    assert scala["istoric"] == nans, scala
    assert scala["stres"] == 0.6, f"stresul pieței nu a intrat în decizie (scala riscului {scala['stres']}, nu 0,6)"
    assert apeluri == [n], apeluri
    ok(f"prima bară după repornire: {nist} din {nans} predicții „istoric” salvate (umbra), stresul pieței contat "
       f"(scala riscului 0,6); semnalele refăcute o dată, înainte de decizie")

    # 15 ani tot fără vot orar: ansamblul e același cu sau fără semnalele lui
    from pariuai.brain import _combina
    v0 = scala["voci"].copy(); v0["istoric"] = 0.0
    _, _, c1, a1 = _combina(scala["voci"], scala["w"])
    _, _, c0, a0 = _combina(v0, scala["w"])
    assert scala["w"].get("istoric") == 0.0 and (c1 - c0).abs().max() == 0.0 and (a1 == a0).all()
    ok(f"„15 ani” rămâne fără vot orar: pondere 0, semnal și consens identice pe {len(c1)} piețe cu sau fără el")

    # 2) barele următoare nu mai recalculează sincron (semnalele există); fără model antrenat, nu se cheamă nimic
    ex.advance(1); eng.tick(); eng.on_bar()
    assert apeluri == [n], f"semnalele s-au recalculat sincron și la bara următoare: {apeluri}"
    apeluri2 = _repornire(eng, model=False)
    ex.advance(1); eng.tick(); eng.on_bar()
    assert apeluri2 == [], apeluri2
    ok("bara următoare: fără recalculare sincronă (o singură dată după repornire); fără model pe 15 ani: nimic de refăcut")


if __name__ == "__main__":
    try:
        test_prima_bara_dupa_repornire()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
