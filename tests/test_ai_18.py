import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[AI] 18 — U2 (P-URGENT): „să găsim ce a dus la creșteri și la scăderi […] dacă ne-am înșelat, să ne îmbunătățim”.
Pe fiecare voce: direcția corectă, deriva și netul virtual pe 24 h și 72 h, pe mijloc/mark (fără saltul bid/ask);
pe fiecare tranzacție închisă: de ce s-a mișcat piața (BTC × β, propriu, știri) și ce voci au nimerit.
O măsură și o explicație, o dată pe bară: nu schimbă nicio decizie, pondere, prag, tranzacție sau poziție de studiu.
Rulează: python tests/test_ai_18.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai18_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import numpy as np  # noqa: E402

from pariuai import brain as B  # noqa: E402

PASSED = []
BAR = 3_600_000
H = 6
T0 = 1_790_000_000_000 // BAR * BAR


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _cere():
    assert hasattr(B, "directie_voci") and hasattr(B, "explica_tranzactii"), \
        "lipsește U2: direcția pe voci și explicația fiecărei tranzacții închise"


def _store_directie(nume, bare=60, piete=30, seed=3):
    """Mark = mers aleator cu o ușoară tendință în sus; ultima tranzacție = mark ± 40 pb (latura la întâmplare).
    „real” vede mersul mark-ului pe 6 h, „salt” ghicește întoarcerea ultimei tranzacții, „jos” spune mereu „scade”."""
    from pariuai.store import Store
    st = Store(Path(TMP) / nume)
    rng = np.random.default_rng(seed)
    mark = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.002, (bare + H, piete)), axis=0))
    lat = rng.choice([-1.0, 1.0], (bare + H, piete))
    last = mark * (1 + lat * 0.004)
    st.executemany("INSERT INTO inregistrari (ts, symbol, last, mark, spread, funding, oi, vol24) VALUES (?,?,?,?,?,?,?,?)",
                   [(T0 + i * BAR, f"P{j}/USD:USD", float(last[i, j]), float(mark[i, j]), 0.001, 0.0, 0.0, 1e6)
                    for i in range(bare + H) for j in range(piete)])
    rows = []
    for i in range(bare):
        for j in range(piete):
            real = float(np.log(last[i + H, j] / last[i, j]))
            fk = float(np.log(mark[i + H, j] / mark[i, j]))
            for v, s in (("real", float(np.tanh(fk * 50))), ("salt", -lat[i, j] * 0.3), ("jos", -0.3)):
                rows.append((T0 + i * BAR, f"P{j}/USD:USD", v, H, s, 0.0, float(last[i, j]), real, 1, 0))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    return st, T0 + (bare + H - 1) * BAR, mark


def test_directie_pe_mark_deriva_si_net():
    _cere()
    st, now, mark = _store_directie("a.db")
    d = B.directie_voci(st, now)
    v = d["voci"]
    assert d["surse"].get("mark", 0) == 60 * 30 and d["orizont"] == H, d.get("surse")
    r, s, j = v["real"]["72h"], v["salt"]["72h"], v["jos"]["72h"]
    assert r["corect_pct"] > 95 and r["net_pb"] > 0, r
    assert 35 < s["corect_pct"] < 65, s          # pe închidere ar fi peste 70%: saltul nu mai e „direcție”
    sus = d["piata"]["72h"]["sus_pct"]
    assert abs(j["corect_pct"] - (100 - sus)) < 0.2 and abs(j["deriva_pp"] - (0 - sus)) < 0.2 and j["spune_sus_pct"] == 0, (j, sus)
    assert j["bare"] == 60 and v["jos"]["24h"]["bare"] == 24, (j, v["jos"]["24h"])
    # fără viitor: cu „acum” mutat 20 de bare înapoi, doar barele cu ts + 6 h ≤ acum
    d2 = B.directie_voci(st, now - 20 * BAR)
    assert d2["voci"]["jos"]["72h"]["bare"] == 40 and d2["ultima_bara"] + H * BAR <= now - 20 * BAR, d2["voci"]["jos"]
    ok(f"direcția pe mark: „real” {r['corect_pct']}% (net {r['net_pb']:+.0f} pb), „salt” {s['corect_pct']}%, "
       f"„jos” {j['corect_pct']}% cu deriva {j['deriva_pp']:+.1f} pp; fără viitor")


def _store_tranzactie(nume):
    """BTC și ALT pe 400 de bare; ALT = 2 × BTC + zgomot mic (β ≈ 2). O tranzacție LONG ALT închisă după 6 bare,
    una deschisă și una închisă „în viitor”; vocile barei de decizie: trend sus (nimerește), ml jos (greșește)."""
    from pariuai.store import Store
    st = Store(Path(TMP) / nume)
    rng = np.random.default_rng(11)
    n = 400
    rb = rng.normal(0, 0.004, n)
    rb[361:367] = 0.0025            # BTC +150 pb în fereastra poziției
    ra = 2 * rb + rng.normal(0, 0.0005, n)
    ra[361:367] += 0.001            # ALT: +60 pb proprii
    btc, alt = 50000 * np.exp(np.cumsum(rb)), 10 * np.exp(np.cumsum(ra))
    for sym, px in (("BTC/USD:USD", btc), ("ALT/USD:USD", alt)):
        st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                       [(sym, T0 + i * BAR, float(p), float(p), float(p), float(p), 1.0) for i, p in enumerate(px)])
        st.executemany("INSERT INTO inregistrari (ts, symbol, last, mark, spread, funding, oi, vol24) VALUES (?,?,?,?,?,?,?,?)",
                       [(T0 + i * BAR, sym, float(p), float(p), 0.001, 0.0, 0.0, 1e6) for i, p in enumerate(px)])
    t_in, t_out = T0 + 361 * BAR + 120_000, T0 + 367 * BAR + 120_000   # intrare după bara 360, ieșire după bara 366
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, "
                   "regime) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   [(T0 + 360 * BAR, "ALT/USD:USD", v, H, s, 0.0, float(alt[360]), None, 0, 0)
                    for v, s in (("trend", 0.3), ("ml", -0.3), ("stiri", 0.01), ("ansamblu", 0.1))])
    st.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                   [("n1", t_in - BAR, "ALT listed on a new exchange", "x", "u", "ALT/USD:USD", 0.5, "altele", 0.6,
                     t_in - BAR, t_in - BAR),
                    ("n2", t_in + BAR, "Fed holds rates", "x", "u", "MACRO", 0.0, "macro", 0.9, t_in + BAR, t_in + BAR),
                    ("n3", t_in - 30 * BAR, "veche", "x", "u", "ALT/USD:USD", 0.5, "altele", 0.9, 0, 0)])
    tr = [("ALT/USD:USD", "long", 1.0, 2.0, t_in, float(alt[361]), 0.0, None, t_out, float(alt[367]), 12.5, "timp expirat",
           "simulare", "[învățare] LONG (crește): E_net +11 pb"),
          ("ALT/USD:USD", "short", 1.0, 2.0, t_out, float(alt[367]), 0.0, None, None, None, None, None, "simulare", "deschisă"),
          ("BTC/USD:USD", "short", 1.0, 2.0, t_in, float(btc[361]), 0.0, None, T0 + 399 * BAR, float(btc[399]), -3.0,
           "stop-loss", "simulare", "SHORT")]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                   "reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tr)
    return st, t_out, alt, btc


def test_explicatia_tranzactiei_inchise():
    _cere()
    st, t_out, alt, btc = _store_tranzactie("b.db")
    assert B.explica_tranzactii(st, t_out + BAR) == 1      # cea deschisă și cea închisă după „acum”: nu
    r = st.df("SELECT * FROM jurnal_ai_tranzactii").iloc[0]
    m = 1e4 * np.log(alt[366] / alt[360])                  # ultimele bare închise înainte de ieșire / intrare
    b = 1e4 * np.log(btc[366] / btc[360])
    assert abs(r["miscare_pb"] - m) < 0.1 and r["sursa"] == "mark", (r["miscare_pb"], m, r["sursa"])
    assert abs(r["beta"] - 2.0) < 0.1 and abs(r["btc_pb"] - b) < 0.1, (r["beta"], r["btc_pb"], b)
    assert abs(r["factor_pb"] + r["propriu_pb"] - r["miscare_pb"]) < 0.2 and 40 < r["propriu_pb"] < 80, r.to_dict()
    assert r["voci_corecte"] == "trend" and r["voci_gresite"] == "ml" and r["latura_corecta"] == 1, r.to_dict()
    assert r["invatare"] == 1 and r["stiri_piata"] == 1 and r["stiri_macro"] == 1 and "ALT listed" in r["stire"], r.to_dict()
    assert "au nimerit: trend" in r["text"] and "au greșit: ml" in r["text"] and "(învățare)" in r["text"], r["text"]
    assert B.explica_tranzactii(st, t_out + BAR) == 0      # o singură dată pe tranzacție
    assert B.explica_tranzactii(st, T0 + 400 * BAR) == 1   # acum și cea închisă mai târziu
    t = B.directie_voci(st, t_out + BAR)["tranzactii"]["24h"]
    assert t["tranzactii"] == 1 and t["invatare"] == 1 and t["voci"] == {"trend": {"corect": 1, "gresit": 0},
                                                                        "ml": {"corect": 0, "gresit": 1}}, t
    ok(f"tranzacția: piața {r['miscare_pb']:+.0f} pb = BTC {r['btc_pb']:+.0f} × β {r['beta']:.2f} "
       f"({r['factor_pb']:+.0f}) + propriu {r['propriu_pb']:+.0f}; 1 știre, 1 macro; trend a nimerit, ml a greșit")


def test_o_data_pe_bara_in_status():
    _cere()
    st, t_out, alt, btc = _store_tranzactie("c.db")
    br = B.Brain(st, lambda: {})
    now = T0 + 368 * BAR
    br.learn_from_outcomes({"ALT/USD:USD": (now, {})}, BAR)
    d = br.status()["directie_voci"]
    assert "eroare" not in d and d["ultimele_explicatii"] and "ALT LONG (învățare)" in d["ultimele_explicatii"][0], d
    n = st.query("SELECT COUNT(*) FROM jurnal_ai_tranzactii")[0][0]
    br.learn_from_outcomes({"ALT/USD:USD": (now, {})}, BAR)   # aceeași bară: nu se recalculează
    assert st.query("SELECT COUNT(*) FROM jurnal_ai_tranzactii")[0][0] == n == 1
    # ponderile și deciziile nu se schimbă din U2
    st2, now2, _ = _store_directie("d.db")
    br2 = B.Brain(st2, lambda: {})
    w0 = dict(br2.weights)
    br2.directie = {}
    B.directie_voci(st2, now2)
    B.explica_tranzactii(st2, now2)
    assert br2.weights == w0
    ok("în status (`directie_voci`, cu ultimele explicații) o dată pe bară; ponderile neatinse")


if __name__ == "__main__":
    try:
        for t in (test_directie_pe_mark_deriva_si_net, test_explicatia_tranzactiei_inchise, test_o_data_pe_bara_in_status):
            t()
        print(f"OK — {len(PASSED)} verificări")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
