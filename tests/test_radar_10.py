import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 10 — M12 (PLAN, Cosmin 10.12 08:28), partea panoului: la fiecare tranzacție, levierul ales și de ce.
Pe fiecare rând din „Tranzacțiile din 24 h”: levierul efectiv (noțional ÷ capitalul de la intrare, nu levierul maxim al
pieței), cele trei intrări care au decis mărimea (bugetul de risc, stopul, costul), ce a limitat-o și rezultatul în R
(1 R = pierderea la stopul inițial); plus rezumatul pe toate tranzacțiile închise = baza „mărime fixă” pentru rețeaua de
levier. Doar citește memoria.
Rulează: python tests/test_radar_10.py"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar10_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_500_800_000
NOW = T0 + 40 * H
SET = {"risc_pe_tranzactie_pct": 1.0, "levier_global": 3, "capital_simulare": 10000.0}
INV = ("[învățare] LONG (crește): E_net +11.0 pb, cel mai bun LONG din 69 piețe lichide | semnal AI -0.08 (pragul 0.35), "
       "3 voci de acord (trend -0.16) | ieșire la stop sau după 6 h | risc 25% din normal")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def close(a, b, tol=1e-6):
    return a is not None and abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))


def make_store():
    st = Store(os.path.join(TMP, "r10.db"))
    c = []
    for k in range(41):
        ts = T0 + k * H
        c.append(("X/USD:USD", ts, 0, 0, 0, 100.0 + 0.5 * k, 1))
        c.append(("Y/USD:USD", ts, 0, 0, 0, 10.0 - 0.05 * k, 1))
        c.append(("BTC/USD:USD", ts, 0, 0, 0, 50_000.0, 1))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    # capitalul: 10.000 la început, 8.000 de la T0 + 29 h (ts în SECUNDE, ca în aplicație)
    st.executemany("INSERT INTO equity VALUES (?,?,?)", [((T0 - 10 * H) // 1000, "simulare", 10000.0),
                                                         ((T0 + 29 * H) // 1000, "simulare", 8000.0)])
    # stop 5% sub intrare, bugetul = 8.000 × 1% × 25% = 20 $; noțional = 20 / (0,05 + 0,0025) = 380,95 $ → cost 0,25%
    q1 = 20.0 / 0.0525 / 100.0
    tr = [
        # 1: învățare LONG pe X la 100 (capital 8.000), închisă cu −1,5 × riscul la stop (prețul a sărit peste stop)
        ("X/USD:USD", "long", q1, 3.0, T0 + 30 * H, 100.0, 95.0, None, T0 + 36 * H, 92.5, -1.5 * q1 * 5.0, "stop-loss",
         "simulare", INV),
        # 2: peste prag SHORT pe Y, capital 8.000, risc la stop 40 $ (0,5% = ×0,5 din normal), închisă cu +1 R
        ("Y/USD:USD", "short", 100.0, 3.0, T0 + 31 * H, 8.0, 8.4, None, T0 + 37 * H, 7.6, 40.0, "timp expirat",
         "simulare", "SHORT (scade): trend -0.18 | 3 voci de acord | mișcare așteptată 0.80%"),
        # 3: învățare LONG pe X, încă deschisă (R provizoriu pe prețul de acum)
        ("X/USD:USD", "long", q1, 3.0, T0 + 38 * H, 100.0, 95.0, None, None, None, None, None, "simulare", INV),
        # 4: plafonul pe poziție: noțional = 8.000 × 3 × 0,35 = 8.400 $
        ("Y/USD:USD", "long", 1050.0, 3.0, T0 + 32 * H, 8.0, 7.99, None, T0 + 33 * H, 8.0, 0.0, "timp expirat",
         "simulare", "LONG (crește): trend +0.50 | rețeaua de levier ×1,40: volatilitate mică, acord 5 voci, cost mic"),
        # 5: alt mod: nu intră nicăieri
        ("X/USD:USD", "long", 1.0, 2.0, T0 + 33 * H, 116.0, 110.0, None, None, None, None, None, "real", "LONG"),
    ]
    st.executemany("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                   "reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", tr)
    return st, q1


def test_marime_pe_tranzactie(st, q1):
    from pariuai import radar_tranzactii
    T = radar_tranzactii.tranzactii_azi(st, "simulare", now_ms=NOW, preturi={"X/USD:USD": 102.0}, setari=SET)
    R = {r["id"]: r for r in T["randuri"]}
    assert set(R) == {1, 2, 3, 4}, R.keys()
    m1 = R[1]["marime"]
    assert close(m1["capital"], 8000.0), m1                      # capitalul de la intrare (ts în secunde), nu cel de acum
    assert close(m1["notional"], 100.0 * q1, 1e-4) and close(m1["levier_efectiv"], 100.0 * q1 / 8000.0, 1e-2), m1
    assert m1["levier_max"] == 3.0 and m1["levier_efectiv"] < 0.1     # levierul maxim al pieței ≠ levierul folosit
    assert close(m1["stop_pct"], 5.0) and close(m1["risc_stop_usd"], q1 * 5.0, 1e-3), m1
    assert close(m1["factor"], 0.25) and close(m1["buget_usd"], 20.0), m1
    assert close(m1["cost_pct"], 0.25, 1e-2), m1                      # 20 / 380,95 − 5% = 0,25%
    assert close(m1["r"], -1.5, 1e-2), m1                             # fără registru: P&L / riscul la stop
    assert m1["legat_de"] == "bugetul de risc" and len(m1["de_ce"]) == 3, m1
    assert "25%" in m1["de_ce"][0] and "învățare" in m1["de_ce"][0] and "5,00%" in m1["de_ce"][1] and "0,25%" in m1["de_ce"][2]
    m2 = R[2]["marime"]
    assert close(m2["factor"], 0.5) and close(m2["risc_pct"], 0.5) and close(m2["r"], 1.0), m2
    assert m2["cost_pct"] is None and len(m2["de_ce"]) == 2, m2       # costul nu se poate reface fără bugetul scris
    m4 = R[4]["marime"]
    assert m4["legat_de"] == "plafonul pe poziție" and close(m4["levier_efectiv"], 1.05, 1e-3), m4
    assert m4["retea"] and m4["retea"].startswith("rețeaua de levier ×1,40"), m4
    ok("pe fiecare tranzacție: levierul efectiv, cele 3 intrări care au decis mărimea, ce a limitat-o, rezultatul în R")
    return T


def test_deschisa_provizoriu(T, q1):
    m3 = {r["id"]: r for r in T["randuri"]}[3]["marime"]
    assert m3.get("provizoriu") is True and close(m3["r"], (102.0 - 100.0) / 5.0, 1e-2), m3
    ok("poziția deschisă: R provizoriu pe prețul de acum (+0,40 R), marcat ca atare")


def test_rezumat(T):
    M = T["marime"]
    assert M["n"] == 3 and M["n_toate"] == 4, M                    # 3 închise (1, 2, 4), modul „real” exclus
    assert close(M["r"]["medie"], (-1.5 + 1.0 + 0.0) / 3, 1e-2), M
    assert M["long"]["n"] == 2 and M["short"]["n"] == 1 and close(M["short"]["medie"], 1.0), M
    assert M["invatare"]["n"] == 1 and M["peste_prag"]["n"] == 2, M
    assert M["cea_mai_mare_pierdere"]["id"] == 1 and M["peste_stop"] == 1 and M["stop_atins"] == 1, M
    assert M["levier_global"] == 3.0 and M["levier_max"] >= 1.0, M
    ok("rezumatul pe toate tranzacțiile închise: R mediu, LONG/SHORT, învățare/peste prag, cea mai mare pierdere")


def test_eroare_nu_strica(st):
    from pariuai import radar_marime, radar_tranzactii
    vechi = radar_marime.toate
    radar_marime.toate = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("test"))
    try:
        T = radar_tranzactii.tranzactii_azi(st, "simulare", now_ms=NOW, preturi={}, setari=SET)
    finally:
        radar_marime.toate = vechi
    assert len(T["randuri"]) == 4 and "eroare" in T["marime"], T["marime"]
    n0 = st.query("SELECT COUNT(*), SUM(leverage), SUM(size) FROM trades")[0]
    radar_tranzactii.tranzactii_azi(st, "simulare", now_ms=NOW, preturi={}, setari=SET)
    assert st.query("SELECT COUNT(*), SUM(leverage), SUM(size) FROM trades")[0] == n0
    ok("o eroare la mărime nu strică tabelul; memoria nu se schimbă (doar citire)")


def test_panou():
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert "<th title=\"Levierul efectiv" in html and "function marimeCel" in html and "function marimeRez" in html
    assert 'colspan="7"' in html and "marimeRez(T.marime)" in html
    for a in ("// ---------- setări ----------", "loadState(); loadRadar();", "setInterval(loadProb"):
        assert a in html, a                                         # ancorele celorlalte culoare rămân
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    assert "setari=dict(getattr(engine, \"s\", None) or {})" in web
    ok("panoul: coloana „Mărimea”, rândul „Mărimea: riscul ÷ (stop + cost)”, rezumatul; ancorele altor culoare neatinse")


if __name__ == "__main__":
    print("Radar 10 — M12: levierul ales și de ce, la fiecare tranzacție")
    try:
        st, q1 = make_store()
        T = test_marime_pe_tranzactie(st, q1)
        test_deschisa_provizoriu(T, q1)
        test_rezumat(T)
        test_eroare_nu_strica(st)
        test_panou()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"Toate cele {len(PASSED)} verificări au trecut.")
