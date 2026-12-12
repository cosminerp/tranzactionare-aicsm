import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 16 — M12 (b): brațul „Rețea de levier” cu cont propriu, pe aceleași intrări ca producția.

Trei brațe oglindă (`exp_m12_levier`, `exp_m12_fix`, `exp_m12_aleator`), fiecare cu cont de 10.000 USD, copiază intrările
și ieșirile brațului „productie” (aceeași piață, bară, latură, preț de intrare, stop, preț și motiv de ieșire). Diferă
doar mărimea: × m al rețelei de levier, × 1, × m tras din multiplicatoarele aceleiași bare. m = 0 → intrare sărită și
numărată; fără m → × 1 în toate, marcată „fără m”; riscul pe tranzacție plafonat la setarea lui Cosmin.
Multiplicatorii vin din modelul salvat (`levier.pkl`), doar din ce se știa la închiderea barei.
Pe codul vechi pică: brațele M12 și `experiment_levier` nu există.
Rulează: python tests/test_lab_16.py"""
import os
import pickle
import sys
import tempfile

import numpy as np
import pandas as pd

TMP = tempfile.mkdtemp(prefix="pariuai_lab16_")
os.environ["PARIUAI_DATA"] = TMP
RAD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAD)

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

try:
    from pariuai import experiment_levier as el  # noqa: E402
except ImportError:
    el = None

PASSED = []
H = 3_600_000
BTC = "BTC/USD:USD"
A = [f"A{i:02d}/USD:USD" for i in range(12)]
T = int(pd.Timestamp("2026-12-01 01:00", tz="UTC").timestamp() * 1000)
BRATE = ("exp_m12_levier", "exp_m12_fix", "exp_m12_aleator")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _magazin(path, bare):
    st = Store(path)
    rows = []
    rng = np.random.default_rng(16)
    for i, s in enumerate(A + [BTC]):
        px = 60000.0 if s == BTC else 10.0 + i
        for k in range(-400, bare + 1):
            t = T + k * H
            px *= float(np.exp(0.002 * rng.standard_normal()))
            rows.append((s, t, px, px * 1.001, px * 0.999, px, 1000.0))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return st


def _decizie(b, semnal=None):
    sem = np.array([(semnal or {}).get(s, 0.05) for s in b["symbol"]], dtype=float)
    rank = np.array([int(s[1:3]) if s != BTC else -50 for s in b["symbol"]], dtype=float)
    e_l = -30.0 + 2.0 * rank
    e_s = -60.0 - e_l / 4
    return pd.DataFrame({"symbol": b["symbol"].values, "ts": b["ts"].values, "c": b["c"].values, "vol24": 0.004,
                         "atr_pct": 0.02, "clasa": "crypto", "semnal": sem, "consens": 3,
                         "miscare_asteptata": 0.05, "semnal_rang": 0.0, "e_long_pb": e_l, "e_short_pb": e_s,
                         "e_net_pb": np.where(sem >= 0, e_l, e_s)})


def _cotatii(b):
    return {s: {"mid": float(c), "last": float(c), "spread": 0.001, "vol24": 5e6, "funding": 0.0, "index": float(c)}
            for s, c in zip(b["symbol"], b["c"])}


def _pas(lab, st, k, s, semnal=None, funding=None):
    ts = T + k * H
    b = st.df("SELECT symbol, ts, o, h, l, c FROM candles WHERE ts=?", (ts,))
    tk = _cotatii(b)
    lab.step(b, _decizie(b, semnal), s, {x: v["spread"] for x, v in tk.items()}, {x: 1.0 for x in b["symbol"]}, BTC,
             funding or {}, None, tickers=tk)


def _m_fals(db, data_dir, ts):
    """Multiplicatorii rețelei, fixați pentru test: A11 LONG ×2, A00 SHORT ×0 (sărită), A10 LONG ×0,5, A01 SHORT ×3;
    A09 lipsește (fără m); restul ×1."""
    out = {(a, s): 1.0 for a in A for s in (1, -1)}
    out.update({(A[11], 1): 2.0, (A[0], -1): 0.0, (A[10], 1): 0.5, (A[1], -1): 3.0})
    out.pop((A[9], 1)); out.pop((A[9], -1))
    return out


def test_bratele_pornesc():
    assert el is not None, "lipsește pariuai/experiment_levier.py (M12 b)"
    ids = [x[0] for x in labmod.EXPERIMENTE]
    assert all(b in ids for b in BRATE), ids
    P = {x[0]: x[2] for x in labmod.EXPERIMENTE}
    assert all(P[b]["tip"] == "oglinda" and P[b]["sursa"] == "productie" for b in BRATE)
    assert [P[b]["marime"] for b in BRATE] == ["levier", "fix", "aleator"]
    assert not labmod._cu_u1(P["exp_m12_fix"]), "brațul oglindă nu are intrări proprii"
    ok("3 brațe M12 noi (rețea, fix, aleator), fiecare cu cont propriu; copiază producția, nu au intrări proprii")


def test_aceleasi_intrari_doar_marimea_difera():
    st = _magazin(os.path.join(TMP, "a.db"), 40)
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_a.json")
    el_orig = el.multiplicatori
    el.multiplicatori = _m_fals
    try:
        s = config.load()
        # bara 20: A05 cade sub orice stop (LONG deschis la bara 16? verificăm doar că oglinda iese la fel ca sursa)
        for k in range(0, 30):
            _pas(lab, st, k, s)
    finally:
        el.multiplicatori = el_orig
    S = lab.state
    tr = st.df("SELECT strategie, symbol, side, t0, t1, ret, pnl, motiv FROM lab_tranzactii")
    L = st.df("SELECT * FROM lab_levier")
    prod = tr[tr["strategie"] == "productie"].set_index(["symbol", "side", "t0"]).sort_index()
    assert len(prod) >= 15, len(prod)
    for b in BRATE:
        g = tr[tr["strategie"] == b].set_index(["symbol", "side", "t0"]).sort_index()
        lb = L[L["strategie"] == b]
        sarite = lb[lb["motiv"] != "deschisa"]
        k_sar = set(zip(sarite["symbol"], sarite["latura"], sarite["ts"]))
        k_prod = set(prod.index) - k_sar
        assert set(g.index) == k_prod, (b, set(g.index) ^ k_prod)
        assert (g["t1"] == prod.loc[g.index, "t1"]).all() and (g["motiv"] == prod.loc[g.index, "motiv"]).all(), b
        assert np.allclose(g["ret"].to_numpy(), prod.loc[g.index, "ret"].to_numpy(), atol=1e-9), b  # același preț
    ok(f"aceleași intrări și ieșiri ca producția ({len(prod)} tranzacții închise): piață, bară, latură, ieșire, motiv "
       "și randament pe tranzacție identice; diferă doar mărimea")

    Lf = L[(L["strategie"] == "exp_m12_fix") & (L["motiv"] == "deschisa")].set_index(["symbol", "latura", "ts"])
    Ll = L[(L["strategie"] == "exp_m12_levier")].set_index(["symbol", "latura", "ts"])
    assert (Lf["m"] == 1.0).all()
    m0 = Ll[Ll["motiv"] == "m0"]
    assert len(m0) >= 1 and all(x[0] == A[0] and x[1] == -1 for x in m0.index), m0
    assert all(m == 0.0 for m in m0["m"])
    jum = [x for x in Ll.index if x[0] == A[10] and x[1] == 1 and Ll.loc[x, "motiv"] == "deschisa"]
    dub = [x for x in Ll.index if x[0] == A[11] and x[1] == 1 and Ll.loc[x, "motiv"] == "deschisa"]
    assert jum and dub, (jum, dub)
    for x in jum:
        assert abs(Ll.loc[x, "notional"] / Lf.loc[x, "notional"] - 0.5) < 0.03, (x, Ll.loc[x, "notional"], Lf.loc[x, "notional"])
    for x in dub:
        assert abs(Ll.loc[x, "notional"] / Lf.loc[x, "notional"] - 2.0) < 0.06, x
    fm = Ll[Ll["sursa"] == "fără m"]
    assert len(fm) >= 1 and all(x[0] == A[9] for x in fm.index) and (fm["m"] == 1.0).all(), fm
    La = L[L["strategie"] == "exp_m12_aleator"]
    vals = set(_m_fals(None, None, 0).values())
    assert set(La.loc[La["sursa"] == "aleator", "m"]) <= vals and (La.loc[La["sursa"] == "fără m", "m"] == 1.0).all()
    ok(f"mărimea: × m (A10 LONG × 0,5, A11 LONG × 2 față de brațul fix); m = 0 → sărită ({len(m0)} A00 SHORT, scrisă în "
       f"lab_levier); fără m → × 1 ({len(fm)} A09); aleatorul trage m din multiplicatoarele aceleiași bare")

    # mărimea fixă = fracțiunea din capital a producției (aceleași unități la capital egal)
    pp, pf = S["productie"]["pos"], S["exp_m12_fix"]["pos"]
    com = [x for x in pp if x in pf and pp[x]["t0"] == pf[x]["t0"]]
    assert com, (list(pp), list(pf))
    for x in com:
        assert abs(pf[x]["units"] / pp[x]["units"] - 1.0) < 0.02 and pf[x]["entry"] == pp[x]["entry"], x
        assert pf[x]["stop"] == pp[x]["stop"] and pf[x]["sd"] == pp[x]["sd"] and pf[x].get("mij0") == pp[x].get("mij0")
    for b in ("productie",) + BRATE:  # acoperirea BTC (beta 1 în test): de semn opus expunerii nete a coșului
        net_usd = sum(p["side"] * p["units"] * p["last"] for p in S[b]["pos"].values())
        assert abs(net_usd) < 10 or np.sign(S[b]["h_units"]) == -np.sign(net_usd), (b, net_usd, S[b]["h_units"])
    ok("brațul fix are mărimea producției (aceeași fracțiune din capital); acoperirea BTC ca la producție")

    R = el.raport(st, S)
    for b in BRATE:
        assert R["brate"][b]["inchise"] == len(tr[tr["strategie"] == b]), (b, R["brate"][b])
    assert R["brate"]["exp_m12_levier"]["sarite_retea"] == len(m0)
    pr = R["pereche"]
    assert pr and pr["intrari_comune"] >= 10 and pr["toate"]["n"] >= 5, pr
    f = tr[tr["strategie"] == "exp_m12_fix"].merge(
        Lf.reset_index().rename(columns={"latura": "side", "ts": "t0"})[["symbol", "side", "t0", "risc"]],
        on=["symbol", "side", "t0"])
    f["R"] = f["pnl"] / f["risc"]
    lv = Ll.reset_index().rename(columns={"latura": "side", "ts": "t0"})
    q = f.merge(lv[["symbol", "side", "t0", "m", "sursa"]], on=["symbol", "side", "t0"])
    q = q[q["sursa"] != "fără m"]
    exp_r = float((q["m"] * q["R"]).sum() / q["m"].sum())
    assert abs(pr["toate"]["retea_r"] - exp_r) < 1e-3 and abs(pr["toate"]["fix_r"] - q["R"].mean()) < 1e-3, (pr, exp_r)
    assert "percentila_permutari" in pr and pr["long"]["n"] + pr["short"]["n"] == pr["toate"]["n"]
    rk = {r["id"]: r for r in lab.ranking(s)}
    assert rk["exp_m12_levier"]["m12"]["pereche"]["intrari_comune"] == pr["intrari_comune"]
    assert lab.validare_raport()["m12"]["brate"]["exp_m12_fix"]["intrari"] == len(Lf)
    ok(f"raportul: pe {pr['intrari_comune']} intrări comune, rețeaua Σm·R/Σm = {pr['toate']['retea_r']:+.3f} R față de "
       f"fix {pr['toate']['fix_r']:+.3f} R (calculat de mână), LONG/SHORT, percentila între permutări; în clasament")


def test_plafon_risc():
    st = _magazin(os.path.join(TMP, "b.db"), 6)
    lab = Laborator(st)
    lab.file = lab.file.with_name("lab_b.json")
    el_orig = el.multiplicatori
    el.multiplicatori = lambda db, dd, ts: {(A[1], -1): 3.0, (A[1], 1): 3.0}
    try:
        s = config.load()
        _pas(lab, st, 0, s, semnal={A[1]: -0.6})  # peste prag: intrarea normală (100% din risc), SHORT A01, m = 3
    finally:
        el.multiplicatori = el_orig
    P = labmod.params_from_settings(s)
    pp, pl = lab.state["productie"]["pos"][A[1]], lab.state["exp_m12_levier"]["pos"][A[1]]
    assert pp["side"] == pl["side"] == -1 and pp["entry"] == pl["entry"] and pp["stop"] == pl["stop"]
    rf = lab.state["exp_m12_fix"]["pos"][A[1]]["risk"]
    assert abs(pl["risk"] - 2 * P["risc"] * 10000) < 1.0, (pl["risk"], rf)  # plafonat la risc_pe_tranzactie_pct
    assert pl["risk"] < 3 * rf * 0.9
    ok(f"plafonul: m = 3 pe o intrare peste prag ar fi {3 * rf / 100:.2f}% risc; brațul ia {pl['risk'] / 100:.2f}% "
       f"(= risc_pe_tranzactie_pct al setărilor); limitele lui Cosmin nu se schimbă")


def test_multiplicatori_fara_viitor():
    from pariuai import experiment_scenarii, levier
    from pariuai.neuronal import Retea
    st = _magazin(os.path.join(TMP, "c.db"), 30)
    experiment_scenarii.asigura(st)
    ts = T + 20 * H
    vot = np.linspace(-0.5, 0.5, len(A))
    st.executemany("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, relatii, stiri, maestri, ml, "
                   "istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   [(ts, a, None, float(v), float(v) / 2, None, float(v), -float(v), 0.0, 0.0, 0.1, float(v), 0.0, None,
                     None) for a, v in zip(A, vot)])
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)",
                   [(ts, a, 10.0, 10.0, 0.001 * (1 + i % 3), 0.0, 0.0, 5e6) for i, a in enumerate(A)])
    net = Retea(len(levier.INTRARI), seed=3)
    net.a, net.c = np.array([0.02]), 0.005
    with open(os.path.join(TMP, levier.FISIER), "wb") as f:
        pickle.dump({"retea": net, "sigma2": 1.0}, f)
    m1 = el.multiplicatori(st.path, TMP, ts)
    assert len(m1) == 2 * len(A), len(m1)
    d = levier._date(st.path, ts + H, zile=2, decizii_pana_la=ts)
    X, _r, tss, sym, lat, *_ = levier.trasaturi(d[d["ts"] == ts])
    m_ref = levier.multiplicator(net.prezice(X), 1.0)
    assert all(abs(m1[(str(a), int(b))] - float(v)) < 1e-12 for a, b, v in zip(sym, lat, m_ref))
    assert len({round(v, 6) for v in m1.values()}) > 4 and max(m1.values()) <= levier.MULT_MAX
    # viitorul nu schimbă nimic: lumânări după bară mutate mult, fotografii și rezultate noi după bară
    st.execute("UPDATE candles SET c = c * 3, h = h * 3, l = l * 3, o = o * 3 WHERE ts > ?", (ts + H,))
    st.executemany("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea, trend, revenire, relatii, stiri, maestri, ml, "
                   "istoric, exec_latura, exec_invatare) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                   [(ts + H, a, None, 0.9, 0.9, None, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.9, None, None) for a in A])
    m2 = el.multiplicatori(st.path, TMP, ts)
    assert m1 == m2
    assert el.multiplicatori(st.path, os.path.join(TMP, "nu_exista"), ts) == {}
    ok(f"multiplicatorii la bară = cei ai rețelei de levier pe aceleași trăsături ({len(m1)} scenarii, m în "
       f"[{min(m1.values()):.2f}; {max(m1.values()):.2f}]); prețurile și fotografiile de după bară nu-i schimbă; "
       "fără model → nimic (× 1, „fără m”)")


if __name__ == "__main__":
    test_bratele_pornesc()
    test_aceleasi_intrari_doar_marimea_difera()
    test_plafon_risc()
    test_multiplicatori_fara_viitor()
    print(f"OK: {len(PASSED)} verificări [LAB] 16 (M12 b: brațul „Rețea de levier” pe aceleași intrări ca producția)")
