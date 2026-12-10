import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 12 — M8 (mandatul „Generația următoare”): conturi virtuale conduse de rețeaua orară și de cea la minut,
2 LONG + 2 SHORT, cu control aleator și comparator simplu, pe același flux și același model de execuție ca D2.
- rețeaua orară: la 00/06/12/18 UTC, cea mai nouă prezicere încheiată înainte de decizie (o prezicere „din viitor”
  e ignorată); controlul și comparatorul: brațele D2 existente (aleator, B04 rezidual);
- rețeaua la minut: rebalansare în fiecare oră, pe piețele ei; controlul aleator și comparatorul B04 pe ACELEAȘI piețe;
- fără preziceri: rebalansarea se sare (nu se închide nimic, nu se alege la întâmplare);
- raportul: pb pe tranzacție după toate costurile, cu comisionul de intrare inclus (−5 pb față de `ret`), față de
  control și comparator pe aceeași perioadă.
Pe codul vechi pică: brațele `exp_m8_*` nu există.
Rulează: python tests/test_lab_12.py"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab12_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import laborator as labmod  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
M = 60_000
PASSED = []
BTC = "BTC/USD:USD"
T_END = int(pd.Timestamp("2026-12-07 23:00", tz="UTC").timestamp() * 1000)  # bara 23:00 se închide la 00:00 UTC
N_HIST, N_FWD = 400, 8
ALT = [f"A{i:02d}/USD:USD" for i in range(45)]
MIN1 = ALT[5:15]  # piețele rețelei la minut (în universul D2)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def build_market(seed=7):
    rng = np.random.default_rng(seed)
    ts = T_END - (N_HIST - 1) * H + np.arange(N_HIST + N_FWD) * H
    rows = []
    for s in ALT + [BTC]:
        c = 10.0 * np.exp(np.cumsum(rng.normal(0, 0.002, len(ts))))
        for j in range(len(ts)):
            rows.append((s, int(ts[j]), float(c[j - 1] if j else c[j]), float(c[j] * 1.0005), float(c[j] * 0.9995),
                         float(c[j]), 1e6 / c[j]))
    return pd.DataFrame(rows, columns=["symbol", "ts", "o", "h", "l", "c", "v"])


def decided_at(cd, t):
    b = cd[cd["ts"] == t].copy()
    for k, v in {"semnal": 0.0, "semnal_rang": 0.0, "consens": 0, "atr_pct": 0.01, "vol24": 0.004,
                 "miscare_asteptata": 0.0}.items():
        b[k] = v
    b["clasa"] = "crypto"
    return b


def new_lab(tag, cd):
    st = Store(os.path.join(TMP, f"{tag}.db"))
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] < T_END].itertuples(index=False, name=None)))
    for t in ("neuronal_pred", "neuronal_pred_1m"):
        st.execute(f"CREATE TABLE IF NOT EXISTS {t} (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, "
                   "PRIMARY KEY (ts, symbol))")
    lab = Laborator(st)
    lab.file = lab.file.with_name(f"lab_{tag}.json"); lab.state = {}; lab.last_bar = None
    return lab, st


def step(lab, st, cd, t, s):
    st.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)",
                   list(cd[cd["ts"] == t].itertuples(index=False, name=None)))
    bar = cd[cd["ts"] == t][["symbol", "ts", "o", "h", "l", "c"]]
    lab.step(bar, decided_at(cd, t), s, {}, {x: 1.0 for x in cd["symbol"].unique()}, BTC, {}, None)


def pred(st, tab, ts, valori: dict):
    st.executemany(f"INSERT OR REPLACE INTO {tab} (ts, symbol, pred) VALUES (?,?,?)",
                   [(int(ts), s, float(v)) for s, v in valori.items()])


def ordine(sus: list, jos: list, toate: list) -> dict:
    """Prezicere mare pe `sus`, mică pe `jos`, mijlocie (distinctă) pe rest."""
    v = {s: 0.001 * i for i, s in enumerate(toate)}
    v.update({s: 5.0 + i for i, s in enumerate(sus)})
    v.update({s: -5.0 - i for i, s in enumerate(jos)})
    return v


def pozitii(lab, sid):
    return {k: v["side"] for k, v in lab.state[sid]["pos"].items()}


def test_m8_brate_si_fara_viitor():
    s = config.load()
    cd = build_market()
    lab, st = new_lab("m8", cd)
    # rețeaua orară: prezicerea barei 22:00 (încheiată la 23:00) + una „din viitor” (bara 00:00, încheiată la 01:00)
    pred(st, "neuronal_pred", T_END - H, ordine(ALT[30:32], ALT[32:34], ALT))
    pred(st, "neuronal_pred", T_END + H, ordine(ALT[32:34], ALT[30:32], ALT))
    # rețeaua la minut: bara de 5 min de la 23:50 (încheiată la 23:55) + una de la 00:00 (încheiată la 00:05, viitor)
    pred(st, "neuronal_pred_1m", T_END + H - 10 * M, ordine(MIN1[:2], MIN1[-2:], MIN1))
    pred(st, "neuronal_pred_1m", T_END + H, ordine(MIN1[-2:], MIN1[:2], MIN1))
    step(lab, st, cd, T_END, s)
    exp = {r[0]: r[1] for r in st.query("SELECT id, sursa FROM lab_strategii WHERE id LIKE 'exp_m8%'")}
    assert exp == {k: "experiment M8" for k in ("exp_m8_retea_ora", "exp_m8_retea_minut", "exp_m8_aleator_1h",
                                                  "exp_m8_b04_1h")}, exp
    ok("4 brațe M8 pornite, fiecare cu cont propriu de 10.000 USD (rețeaua orară, rețeaua la minut, aleator, B04)")
    p = pozitii(lab, "exp_m8_retea_ora")
    assert p == {ALT[30]: 1, ALT[31]: 1, ALT[32]: -1, ALT[33]: -1}, p
    ok("rețeaua orară: LONG pe primele 2, SHORT pe ultimele 2, din prezicerea încheiată; cea „din viitor” e ignorată")
    p = pozitii(lab, "exp_m8_retea_minut")
    assert p == {MIN1[0]: 1, MIN1[1]: 1, MIN1[-1]: -1, MIN1[-2]: -1}, p
    ok("rețeaua la minut: aceeași regulă, din bara de 5 min încheiată înainte de decizie; cea de la 00:00 e ignorată")
    for sid in ("exp_m8_aleator_1h", "exp_m8_b04_1h"):
        p = pozitii(lab, sid)
        assert len(p) == 4 and set(p) <= set(MIN1) and sorted(p.values()) == [-1, -1, 1, 1], (sid, p)
    ok("controlul aleator și comparatorul B04 la 1 h aleg doar din piețele rețelei la minut, 2 LONG + 2 SHORT")
    eq, rk = labmod.START_EQ, labmod.params_from_settings(s)["risc"]
    for sid in exp:
        P = lab.state[sid]["pos"]
        assert all(x["risk"] <= eq * rk + 1e-6 for x in P.values()), sid
        assert sum(x["units"] * x["entry"] for x in P.values()) <= eq + 1e-6, sid
        assert all(x.get("mij0", 0) is None for x in P.values()), sid  # fără cotații: umbra la mijloc nu are intrare
    ok("același model de execuție ca D2: riscul pe tranzacție în limita ta, expunerea brută ≤ 1×")

    # 01:00: rețeaua la minut își inversează ordinea → coșul se întoarce; rețeaua orară nu rebalansează (nu e oră D2)
    pred(st, "neuronal_pred_1m", T_END + 2 * H - 10 * M, ordine(MIN1[-2:], MIN1[:2], MIN1))
    pred(st, "neuronal_pred", T_END, ordine(ALT[40:42], ALT[42:44], ALT))
    t_ora = {k: v["t0"] for k, v in lab.state["exp_m8_retea_ora"]["pos"].items()}
    step(lab, st, cd, T_END + H, s)
    p = pozitii(lab, "exp_m8_retea_minut")
    assert p == {MIN1[-1]: 1, MIN1[-2]: 1, MIN1[0]: -1, MIN1[1]: -1}, p
    tr = st.query("SELECT symbol, side, motiv FROM lab_tranzactii WHERE strategie='exp_m8_retea_minut'")
    assert sorted(tr) == sorted([(MIN1[0], 1, "rebalansare"), (MIN1[1], 1, "rebalansare"),
                                 (MIN1[-1], -1, "rebalansare"), (MIN1[-2], -1, "rebalansare")]), tr
    assert {k: v["t0"] for k, v in lab.state["exp_m8_retea_ora"]["pos"].items()} == t_ora
    ok("la 01:00 rețeaua la minut rebalansează (4 ieșiri „rebalansare”, coșul întors); rețeaua orară ține până la 06:00")

    # 02:00: nicio prezicere la minut în ultimele 30 de minute → cele trei brațe la 1 h sar rebalansarea, nu închid
    before = {sid: dict(pozitii(lab, sid)) for sid in ("exp_m8_retea_minut", "exp_m8_aleator_1h", "exp_m8_b04_1h")}
    n_tr = st.query("SELECT COUNT(*) FROM lab_tranzactii WHERE strategie LIKE 'exp_m8%'")[0][0]
    step(lab, st, cd, T_END + 2 * H, s)
    for sid, p in before.items():
        assert pozitii(lab, sid) == p, sid
        assert lab.state[sid]["m8_sarite"] == 1, (sid, lab.state[sid].get("m8_sarite"))
    assert st.query("SELECT COUNT(*) FROM lab_tranzactii WHERE strategie LIKE 'exp_m8%'")[0][0] == n_tr
    ok("fără preziceri la minut: rebalansarea se sare la toate cele 3 brațe (0 închideri, nimic ales la întâmplare)")

    # raportul M8: pb după toate costurile (comisionul de intrare inclus), față de control pe aceeași perioadă
    R = lab.m8_raport()
    r = R["exp_m8_retea_minut"]
    ret = np.array([x[0] for x in st.query("SELECT ret FROM lab_tranzactii WHERE strategie='exp_m8_retea_minut'")])
    assert r["inchidere"]["n"] == 4 and abs(r["inchidere"]["pb"] - round(float(ret.mean() * 1e4 - 5.0), 1)) < 0.051, r
    assert r["inchidere"]["long_n"] == 2 and r["inchidere"]["short_n"] == 2
    assert r["control"]["id"] == "exp_m8_aleator_1h" and r["comparator"]["id"] == "exp_m8_b04_1h"
    assert r["rebalansari"] == 2 and r["sarite"] == 1, r
    assert R["exp_m8_retea_ora"]["control"]["id"] == "exp_d2_aleator"
    assert R["exp_m8_retea_ora"]["comparator"]["id"] == "exp_d2_b04_rez"
    rk_ = {x["id"]: x for x in lab.ranking(s)}
    assert rk_["exp_m8_retea_minut"]["m8"]["inchidere"]["n"] == 4
    assert lab.validare_raport()["m8"]["exp_m8_retea_minut"]["rebalansari"] == 2
    ok(f"raportul M8: 4 tranzacții, {r['inchidere']['pb']:+.1f} pb cu comisionul de intrare inclus (−5 pb față de "
       "`ret`), LONG/SHORT separat, controlul și comparatorul pe aceeași perioadă, în clasament și în validare")


def test_m8_fata_de_control():
    rng = np.random.default_rng(3)
    c = rng.normal(0.0, 20.0, 400)
    f = labmod.m8_fata([30.0, 35.0, 40.0, 33.0], c)
    assert f["dif_pb"] > 25 and f["t"] > 3 and f["percentila"] == 100.0, f
    f0 = labmod.m8_fata(rng.choice(c, 50), c)
    assert 2.5 < f0["percentila"] < 97.5 and abs(f0["t"]) < 2.5, f0
    assert labmod.m8_fata([1.0], c) is None and labmod.m8_fata([1.0, 2.0], c[:5]) is None
    ok("față de control: un braț de +35 pb peste un aleator de 0 pb are percentila 100; unul tras din control, între "
       "2,5 și 97,5; prea puține tranzacții → fără verdict")


if __name__ == "__main__":
    print("[LAB] 12 — M8: conturi virtuale conduse de rețeaua orară și de cea la minut")
    for f in (test_m8_brate_si_fara_viitor, test_m8_fata_de_control):
        f()
    print(f"OK: {len(PASSED)} verificări")
