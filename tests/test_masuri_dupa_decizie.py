"""24.12.2026. Măsurătorile barei se fac după tranzacționare, nu înaintea ei: aceleași rezultate, aceeași bază, aceleași ponderi; decizia pleacă mai repede."""
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
COPIL = sys.argv[1:2] == ["motor"]
T = Path(tempfile.mkdtemp(prefix="masuri_")) if not COPIL else None
if not COPIL:
    os.environ["PARIUAI_DATA"] = str(T / "d")
import numpy as np  # noqa: E402

from pariuai import brain as B, config, cost, tranzactii_minte  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

n, H = 0, 3_600_000
T0 = 1_797_000_000_000 // H * H


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m)


def text(x):
    """Formă stabilă, exactă pe biți, și pentru dicționare cu chei amestecate."""
    if isinstance(x, dict):
        return "{" + ", ".join(sorted(f"{k!r}: {text(v)}" for k, v in x.items())) + "}"
    if isinstance(x, (list, tuple)):
        return "[" + ", ".join(map(text, x)) + "]"
    return repr(x)


# ---------- 1. aceeași bază, aceeași stare ----------
def baza(cale):
    rng = np.random.default_rng(11)
    st = Store(cale)
    S = ["BTC/USD:USD"] + [f"P{i}/USD:USD" for i in range(24)]
    pret = {s: 100 * np.exp(np.cumsum(rng.normal(0, .01, 240))) for s in S}
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", [(s, T0 + k * H, *([float(pret[s][k])] * 4), 1e4) for s in S for k in range(240)])
    rows = []
    for k in range(20, 239):
        gata = k + 6 <= 238
        for s in S:
            r = float(np.log(pret[s][k + 6] / pret[s][k])) if gata else None
            for v in ("trend", "revenire", "ml", "maestri", "ansamblu", "ansamblu_rang", "ansamblu_context"):
                x = float(np.clip(rng.normal(0, .3) + (4 * r if r is not None and v == "ml" else 0), -1, 1))
                rows.append((T0 + k * H, s, v, 6, x, x * .01 if v.startswith("ans") else None, float(pret[s][k]), r, int(gata), k % 3))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    st.execute(cost.SCHEMA_SPREAD)
    st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", [(s, T0 + k * H, float(pret[s][k]) * .9995, float(pret[s][k]) * 1.0005, .001) for s in S for k in range(240)])
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", [(T0 + k * H, s, float(pret[s][k]), float(pret[s][k]), .001, 1e-5, 1., 1e6) for s in S for k in range(240)])
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   [(S[i % 24 + 1], "long" if i % 2 else "short", 1.0, 1, T0 + (150 + i) * H + 60_000, 100., 90., T0 + (156 + i) * H + 60_000, 101., 1., "timp expirat", "simulare", "x") for i in range(40)])
    st.execute("CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, net_long_pb REAL, net_short_pb REAL, PRIMARY KEY (ts, symbol, h))")
    st.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?)", [(T0 + k * H, s, 6, 1e4 * float(np.log(pret[s][k + 6] / pret[s][k])) - 20, -1e4 * float(np.log(pret[s][k + 6] / pret[s][k])) - 20)
                                                                 for s in S for k in range(20, 232)])
    closes = {s: (T0 + 238 * H, {T0 + k * H: float(pret[s][k]) for k in range(239)}) for s in S}
    # ultimele bare încă neevaluate, ca învățarea să aibă ce evalua acum
    st.execute("UPDATE predictions SET evaluated=0, realized=NULL WHERE ts > ?", (T0 + 230 * H,))
    return st, closes


# ---------- 2. motorul: întâi tranzacționarea, apoi măsurătorile; deciziile nu se schimbă ----------
def motor(amana):
    """8 bare pe piața inventată, într-un proces cu dosarul lui de date (numerarul simulat se ține în fișier)."""
    config.save({"pornit": True, "mod": "simulare"})       # în profilul stației, fără fișier de setări robotul stă oprit și nu tranzacționează
    ordine, dec = [], []
    ex = SyntheticExchange(n_crypto=24, n_stocks=2, bars=700)
    ex.cursor = 690
    e = Engine(exchange=ex, store=Store(config.DATA_DIR / "m.db"), fast_test=True)
    e.load_markets()

    def voci(rows, *a, **k):
        v = rows[["symbol", "ts", "c", "vol24", "atr_pct", "clasa"]].copy()
        for i, x in enumerate(B.VOCI):
            v[x] = np.sin(np.arange(len(v)) * (i + 1) + float(rows["ts"].max() // H % 97))
        return v.assign(mag=1.0)
    e.brain.voices = voci
    inv, tr, ms = e.brain.learn_from_outcomes, e.trade, e.brain.masoara_amanate
    e.brain.learn_from_outcomes = lambda c, b, amana=False, _v=amana: (ordine.append("învăț"), inv(c, b, amana=_v))[1]
    e.trade = lambda *a, **k: (ordine.append("decid"), tr(*a, **k))[1]
    e.brain.masoara_amanate = lambda: (ordine.append(f"măsor {len(e.brain._amanate)}"), ms())[1]
    for _ in range(8):
        ex.advance(1)
        e.tickers = ex.tickers()
        e.prices = {s: t["last"] for s, t in e.tickers.items()}
        e.on_bar()
        dec.append(e.decisions[["symbol", "semnal", "consens", "e_net_pb"]].to_numpy().tolist())
    trz = e.store.query("SELECT symbol, side, size, entry, stop, exit, pnl, reason, why FROM trades ORDER BY id")
    pr = e.store.query("SELECT ts, symbol, voice, signal, expected, realized, evaluated FROM predictions ORDER BY id")
    return dec, trz, pr, text(e.brain.weights), str(e.paper.cash), ordine


if COPIL:
    (config.DATA_DIR / "rezultat.pkl").write_bytes(pickle.dumps(motor(sys.argv[2] == "1")))
    raise SystemExit(0)

CHEI = ("reluare", "directie", "u8", "context_poarta", "retea_poarta", "umbra", "mijloc_live", "frontiera", "fara_verdict", "directie_calc", "hit_rate", "S", "weights",
        "weights_regime", "calib", "ph", "struggling", "_last_eval_id")
stari, continut, inainte = [], [], []
for nume, amana in (("acum", False), ("amanat", True)):
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    (config.DATA_DIR / "creier.pkl").unlink(missing_ok=True)
    st, closes = baza(T / f"{nume}.db")
    b = B.Brain(st, lambda: {"prag_semnal": .35, "consens_min": 2})
    b.learn_from_outcomes(closes, H, amana=amana)
    inainte.append(({k: text(getattr(b, k)) for k in CHEI}, len(b._amanate)))
    b.masoara_amanate()
    stari.append({k: text(getattr(b, k)) for k in CHEI})
    tabele = [r[0] for r in st.query("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite%' ORDER BY name")]
    continut.append({t: [tuple(x.hex() if isinstance(x, float) else x for x in r) for r in st.query(f"SELECT * FROM {t}")] for t in tabele if t != "log"})
    ok(b._amanate == [] and b.masoara_amanate() is None, "după măsurare lista e goală; a doua chemare nu face nimic")
    st.conn.close()
for k in CHEI:
    assert stari[0][k] == stari[1][k], (k, stari[0][k][:300], stari[1][k][:300])
ok("eroare" not in stari[0]["mijloc_live"] and len(stari[0]["directie"]) > 500 and len(stari[0]["u8"]) > 500 and len(stari[0]["frontiera"]) > 500, "măsurătorile au ce măsura pe baza de probă")
ok(stari[0] == stari[1], f"cele {len(CHEI)} de rezultate (ponderi, calibrare, porți, măsurători): identice")
ok(continut[0] == continut[1] and len(continut[0]["jurnal_ai_tranzactii"]) == 40, f"baza: identică în toate cele {len(continut[0])} tabele")
de_decizie = ("S", "weights", "weights_regime", "calib", "struggling", "retea_poarta", "_last_eval_id", "ph")
ok(inainte[1][1] == 2 and all(inainte[1][0][k] == stari[1][k] for k in de_decizie), "ce folosește tranzacționarea e gata înaintea măsurătorilor amânate")
ok(inainte[1][0]["frontiera"] == "{}" and inainte[0][1] == 0 and inainte[0][0] == stari[0], "fără `amana`: totul se face pe loc, ca înainte")

rez = []
for amana in (0, 1):
    # EWT_SIMULARE=1: profilul în care lucrează stația, oricum ar fi pornit testul (de mână, de supraveghetor, dintr-o probă)
    env = dict(os.environ, PARIUAI_DATA=str(T / f"motor{amana}"), PYTHONUTF8="1", EWT_SIMULARE="1")
    r = subprocess.run([sys.executable, __file__, "motor", str(amana)], env=env, capture_output=True, timeout=600)
    assert r.returncode == 0, r.stderr.decode("utf-8", "replace")[-1500:]
    rez.append(pickle.loads((T / f"motor{amana}" / "rezultat.pkl").read_bytes()))
ok(rez[1][5][:3] == ["învăț", "decid", "măsor 1"] and rez[1][5][-1] == "măsor 2", f"ordinea în motor: {rez[1][5][-3:]}")
ok(rez[0][0] == rez[1][0] and len(rez[0][0]) == 8, "8 bare: aceleași decizii pe toate piețele")
ok(len(rez[0][1]) >= 5, f"motorul din test tranzacționează ({len(rez[0][1])} tranzacții), deci are ce compara")
ok(rez[0][1:5] == rez[1][1:5], f"aceleași tranzacții ({len(rez[0][1])}), predicții ({len(rez[0][2])}), ponderi și numerar ({rez[0][4]})")

e = Engine.__new__(Engine)
cad = B.Brain.__new__(B.Brain)
cad._amanate = [lambda: (_ for _ in ()).throw(RuntimeError("x"))]
ok(e._safe(cad.masoara_amanate) == "x" and cad._amanate == [], "o măsurătoare care cade nu oprește bara")
shutil.rmtree(T, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
