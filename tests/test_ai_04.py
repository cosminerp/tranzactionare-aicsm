"""[AI] 04 — calitatea datelor (PLAN P0.5): o repornire a aplicației la aceeași bară nu mai dublează predicțiile și nici
costul de finanțare. Pe 7.12.2026 fiecare repornire (actualizări instalate sau respinse) a salvat bara curentă încă o dată:
8.722 de rânduri în plus din 50.196 (17%), bara de 20:00 de 5 ori; la 09:00 copia a doua venea de la alt model (știri cu
semn opus pe toate cele 178 de piețe), iar învățarea vocilor le amesteca: știri 75,3% nimerite pe prima copie, 48,6% cu
dubluri. Rulează: python tests/test_ai_04.py"""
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

TMP = tempfile.mkdtemp(prefix="pariuai_ai04_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai.brain import Brain, VOCI  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_400_000  # o bară întreagă (multiplu de oră)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _creier(name):
    st = Store(os.path.join(TMP, f"{name}.db"))
    b = Brain(st, config.load)
    b._save = lambda: None
    return b, st


def _voci_decizie(n=25, ts=T0, semn=1.0, seed=3):
    rng = np.random.default_rng(seed)
    sym = [f"M{i:02d}/USD:USD" for i in range(n)]
    v = pd.DataFrame({"symbol": sym, "ts": ts, "c": 1.0 + rng.random(n)})
    for x in VOCI:
        v[x] = semn * (0.05 + 0.3 * rng.random(n))
    d = pd.DataFrame({"symbol": sym, "ts": ts, "c": v["c"], "semnal": v["trend"], "miscare_asteptata": 0.01,
                      "semnal_rang": v["revenire"], "miscare_rang": 0.01})
    return v, d


def test_log_idempotent():
    b, st = _creier("idem")
    v, d = _voci_decizie()
    b.log_predictions(v, d, 6, None)
    n1 = st.query("SELECT COUNT(*) FROM predictions")[0][0]
    v2, d2 = _voci_decizie(semn=-1.0)  # aceeași bară recalculată după repornire (alt model): nu se mai scrie
    b.log_predictions(v2, d2, 6, None)
    n2 = st.query("SELECT COUNT(*) FROM predictions")[0][0]
    assert n2 == n1, f"bara salvată de două ori: {n1} -> {n2}"
    semn = st.query("SELECT MIN(signal) FROM predictions WHERE voice='ansamblu'")[0][0]
    assert semn > 0, "s-a păstrat copia a doua, nu cea de la închiderea barei"
    v3, d3 = _voci_decizie(ts=T0 + H)  # bara următoare se salvează normal
    b.log_predictions(v3, d3, 6, None)
    n3 = st.query("SELECT COUNT(*) FROM predictions")[0][0]
    assert n3 == 2 * n1, (n1, n3)
    assert b.ultima_bara_salvata() == T0 + H
    ok(f"aceeași bară salvată a doua oară: {n1} -> {n2} rânduri (fără dubluri), bara următoare +{n3 - n2}")


def _istoric_cu_dubluri(st, dubluri: bool):
    """Patru bare evaluate; la a doua, o copie salvată la repornire de alt model, cu semn opus pe toate piețele."""
    rng = np.random.default_rng(7)
    rows = []
    for k in range(4):
        ts = T0 + k * H
        for i in range(25):
            real = float(rng.normal(0, 0.02))
            for v in ("trend", "stiri"):
                s = float(np.sign(real) * 0.3) if v == "stiri" else float(rng.normal(0, 0.2))
                rows.append((ts, f"M{i:02d}/USD:USD", v, 6, s, None, 1.0, real, 1, -1))
            rows.append((ts, f"M{i:02d}/USD:USD", "ansamblu", 6, 0.2 * np.sign(real), 0.01 * np.sign(real), 1.0, real, 1, -1))
    if dubluri:
        extra = [(r[0], r[1], r[2], r[3], -r[4], None if r[5] is None else -r[5], r[6], r[7], r[8], r[9])
                 for r in rows if r[0] == T0 + H]
        rows = rows + extra  # id mai mare = salvată mai târziu (la repornire)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)


def test_invatare_fara_dubluri():
    rez = {}
    for tag, dub in (("curat", False), ("dubluri", True)):
        b, st = _creier(tag)
        _istoric_cu_dubluri(st, dub)
        b.learn_from_outcomes({}, H)
        rez[tag] = (dict(b.S), dict(b.weights), b.calib, b.hit_rate, b.compara_umbra(T0 + 10 * H))
    c, d = rez["curat"], rez["dubluri"]
    assert c[0].keys() == d[0].keys() and all(abs(c[0][k] - d[0][k]) < 1e-12 for k in c[0]), (c[0], d[0])
    assert all(abs(c[1][k] - d[1][k]) < 1e-12 for k in c[1]), (c[1], d[1])
    assert abs(c[2] - d[2]) < 1e-12 and c[3] == d[3], (c[2], d[2], c[3], d[3])
    assert c[4] == d[4], (c[4], d[4])
    ok(f"copiile vechi din memorie nu mai intră în învățare: Brier știri {d[0][('stiri', 'toate')]:.4f} "
       f"(identic cu fără dubluri), calibrarea mărimii {d[2]:.3f}, nimerit {d[3]:.2f}")


def _engine(tag, db, sim, lab):
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(TMP, db)), fast_test=True)
    eng.paper.file = eng.paper.file.with_name(sim)
    eng.state_file = eng.state_file.with_name(f"stare_{tag}.json"); eng.state = eng._load_state()
    eng.lab.file = eng.lab.file.with_name(lab); eng.lab.state = {}; eng.lab.last_bar = None
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    return eng, ex


def test_repornire():
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare", "notificari": False, "acoperire_btc": False})
    a, ex = _engine("a", "rep.db", "sim_a.json", "lab_a.json")
    a.paper.reset(10000.0)
    a.train("(test)")
    a.tick(); ex.advance(1); a.tick(); a.on_bar()
    bara = int(a.last_bar_ts)
    n1 = a.store.query("SELECT COUNT(*) FROM predictions")[0][0]
    assert n1 > 0 and a.brain.ultima_bara_salvata() == bara
    # repornirea (actualizare instalată): proces nou, aceeași memorie, aceeași bară încă deschisă
    b, _ = _engine("b", "rep.db", "sim_b.json", "lab_b.json")
    b.ex = ex
    b.paper.reset(10000.0)
    sym = "C0/USD:USD"
    b.tick()
    px = float(b.tickers[sym]["last"])
    b.paper.open(sym, 1, 1.0, px, px * 0.8, 2, "t", 0.2 * px)
    for s in list(b.tickers):
        b.tickers[s]["funding"] = 0.001
    cash0 = b.paper.cash
    # [CONT] r24: fundingul se citește din registru; numerarul poate scădea doar cu comisioanele intrărilor noi ale barei
    # (piețele sintetice sunt ancorate la ora de acum, deci la unele ore b.on_bar deschide o poziție nouă: C9 la 22 UTC)
    _reg = "SELECT COUNT(*), COALESCE(SUM(CASE WHEN tip LIKE '%comision%' THEN suma_usd ELSE 0 END), 0) FROM jurnal_contabil " \
           "WHERE tip IN ('finantare', 'acoperire_finantare', 'comision_intrare', 'acoperire_comision') AND tip LIKE ?"
    fin0 = b.store.query(_reg, ("%finantare",))[0][0]
    com0 = b.store.query(_reg, ("%comision%",))[0][1]
    b.on_bar()
    n2 = b.store.query("SELECT COUNT(*) FROM predictions")[0][0]
    dub = b.store.query("SELECT COUNT(*) FROM (SELECT ts, symbol, voice, COUNT(*) n FROM predictions "
                        "GROUP BY ts, symbol, voice HAVING n > 1)")[0][0]
    assert int(b.last_bar_ts) == bara, (b.last_bar_ts, bara)
    assert n2 == n1 and dub == 0, f"repornirea a dublat bara: {n1} -> {n2} rânduri, {dub} dubluri"
    assert sym in b.paper.positions, "poziția de test a fost închisă"
    fin1 = b.store.query(_reg, ("%finantare",))[0][0]
    com1 = b.store.query(_reg, ("%comision%",))[0][1]
    assert fin1 == fin0, f"funding plătit a doua oară pentru aceeași bară: {fin0} -> {fin1} rânduri de finanțare"
    assert abs(float(b.paper.cash) - float(cash0) - (com1 - com0)) < 1e-9, \
        f"numerarul s-a schimbat altfel decât prin comisioanele intrărilor noi: {cash0} -> {b.paper.cash} (comisioane {com1 - com0:+.6f})"
    assert b.lab.last_bar == bara, "laboratorul a pierdut bara de după repornire"
    # bara următoare se procesează normal: predicții noi și funding plătit o dată
    ex.advance(1); b.tick()
    for s in list(b.tickers):
        b.tickers[s]["funding"] = 0.001
    cash1 = b.paper.cash
    tine = sym in b.paper.positions
    b.on_bar()
    n3 = b.store.query("SELECT COUNT(*) FROM predictions")[0][0]
    assert n3 > n2 and b.brain.ultima_bara_salvata() == bara + H, (n2, n3)
    if tine and sym in b.paper.positions:
        assert b.paper.cash != cash1, "bara nouă nu a plătit fundingul"
    ok(f"repornire la aceeași bară: {n1} -> {n2} predicții (0 dubluri), funding neplătit a doua oară, laboratorul are "
       f"bara; bara următoare +{n3 - n2} predicții")


if __name__ == "__main__":
    try:
        test_log_idempotent()
        test_invatare_fara_dubluri()
        test_repornire()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
