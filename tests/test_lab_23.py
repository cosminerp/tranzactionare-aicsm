import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 23 — M9: registrul comun și permanent al TUTUROR încercărilor aplicației (laborator, academie, companie,
rețele, creier) și N-ul lui în Deflated Sharpe (verdictul laboratorului și poarta U7 pentru bani reali).

Pe codul vechi pică: modulul `pariuai.validare_registru` nu există, iar DSR-ul folosea numai `lab_incercari`
(87 de încercări pe copia reală, față de 924 în toată aplicația)."""
import ast
import inspect
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import validare as V  # noqa: E402
from pariuai import validare_poarta as P  # noqa: E402
from pariuai import validare_registru as R  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI


def _sursa(modul, *cale):
    """Sursa unei clase / metode / funcții citită din fișierul de ACUM (ast), nu cu `inspect.getsource`, care ia
    numerele de linie de la import: un fișier înlocuit în timpul testelor (încărcarea altei sarcini) muta textul extras
    și testul pica fără motiv (rularea 28 [LAB], 19:20:49 UTC)."""
    txt = Path(modul.__file__).read_text(encoding="utf-8")
    noduri, gasit = ast.parse(txt).body, None
    for nume in cale:
        gasit = next((n for n in noduri if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and n.name == nume), None)
        if gasit is None:
            return ""
        noduri = gasit.body
    return ast.get_source_segment(txt, gasit) or ""


def ok(m):
    print("OK", m)


def construieste(cale):
    """O bază cu câte puțin din fiecare sursă de încercări (schemele reale, coloanele folosite)."""
    st = Store(cale)
    V.asigura_registru(st)                                   # încercările de dinainte (laboratorul)
    c = st.conn
    c.execute("""CREATE TABLE acad_trials (trial_id TEXT PRIMARY KEY, analyst_id TEXT, desk TEXT, rol TEXT, model TEXT,
                 parinte TEXT, generatie INTEGER, ipoteza TEXT, motiv TEXT, spec TEXT, versiuni TEXT, seed INTEGER,
                 creat_ts INTEGER, creat_la INTEGER, stare TEXT, decizie TEXT, decizie_ts INTEGER, rezultat TEXT)""")
    for i in range(7):
        c.execute("INSERT INTO acad_trials (trial_id, analyst_id, model, generatie, creat_la, stare, decizie) "
                  "VALUES (?,?,?,?,?,?,?)", (f"a{i}", f"S01-R0{i}", "comun", 1 + i % 3, T0 + i * H,
                                            "retras" if i < 3 else "in_examinare", "sub martor" if i < 3 else None))
    c.execute("""CREATE TABLE comp_trials (trial_id TEXT PRIMARY KEY, parent_trial TEXT, model TEXT, desk TEXT,
                 h INTEGER, rol TEXT, ipoteza TEXT, hiperparametri TEXT, cod_sha TEXT, config_sha TEXT, date_def TEXT,
                 reguli TEXT, seed INTEGER, de_la INTEGER, inregistrat_la INTEGER)""")
    for i in range(4):
        c.execute("INSERT INTO comp_trials (trial_id, model, desk, h, rol, inregistrat_la) VALUES (?,?,?,?,?,?)",
                  (f"k{i}", "specialist-v2-h6", f"C0{i}", 6, "candidat", T0))
    c.execute("""CREATE TABLE acad_experimente (id TEXT PRIMARY KEY, ipoteza TEXT, factor TEXT, comparatie TEXT,
                 criteriu_abandon TEXT, creat_la INTEGER, stare TEXT, rezultat TEXT)""")
    c.execute("INSERT INTO acad_experimente (id, creat_la, stare) VALUES ('E1', ?, 'in_desfasurare')", (T0,))
    for tab in ("neuronal_istoric", "neuronal_istoric_1m"):
        c.execute(f"""CREATE TABLE {tab} (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER,
                     ic_validare REAL, ic_live_24h REAL, n_live_24h INTEGER, directie_live_24h REAL, randuri INTEGER,
                     secunde REAL)""")
    # rețeaua orară: contorul 1, 2, 4 (două arhitecturi la o reantrenare), apoi refăcută de la zero: 1, 2 (epoca 2)
    for j, (k, a) in enumerate([(1, 0), (2, 1), (4, 0), (1, 1), (2, 0)]):
        c.execute("INSERT INTO neuronal_istoric (ts, incercari, acceptat, ic_validare) VALUES (?,?,?,?)",
                  (T0 + j * H, k, a, 0.01 * j))
    for j in range(3):
        c.execute("INSERT INTO neuronal_istoric_1m (ts, incercari, acceptat, ic_validare) VALUES (?,?,?,?)",
                  (T0 + j * H, j + 1, 0, -0.01))
    c.execute("""CREATE TABLE levier_istoric (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER,
                 g_validare REAL, g_fix REAL, g_aleator REAL, mult_mediu REAL, intra_pct REAL, randuri INTEGER,
                 randuri_val INTEGER, secunde REAL)""")
    c.execute("INSERT INTO levier_istoric (ts, incercari, acceptat, g_validare) VALUES (?, 2, 1, -0.0003)", (T0,))
    for v, tr in ((1, 6), (2, 12)):                          # experții creierului: 6 pe reantrenare (cumulat)
        c.execute("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?)", (v, T0 // 1000 + v, "campion", 0.52, 0.0, 0.01,
                                                                     tr, 100, ""))
    c.commit()
    return st


# laborator 81 + academie 7 + companie 4 + experimente 1 + rețea orară 4 + 2 (epoca 2) + la minut 3 + levier 2 + creier 12
ASTEPTAT = {"academie": 7, "companie": 4, "companie_exp": 1, "retea_1h": 6, "retea_1m": 3, "levier": 2, "creier": 12}


def test_n_comun_toate_sursele():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = construieste(Path(d) / "m.db")
        n_lab = V.n_incercari(st)
        assert n_lab == len(V.INCERCARI_ISTORICE)
        nc = R.n_comun(st)
        pe = nc["pe_sursa"]
        assert pe["lab"] == n_lab and all(pe[s] == k for s, k in ASTEPTAT.items()), pe
        assert nc["n"] == n_lab + sum(ASTEPTAT.values()) and nc["doar_in_registru"] == 0, nc
        # numai citire: n_comun nu creează nimic
        assert "reg_incercari" not in {r[0] for r in st.query("SELECT name FROM sqlite_master WHERE type='table'")}
        # epoca a doua a rețelei orare nu se pierde (contorul a scăzut de la 4 la 1)
        ids = R._ids(R.colecteaza(st))
        assert {"retea_1h:#4", "retea_1h:e2#1", "retea_1h:e2#2"} <= ids and "retea_1h:#5" not in ids
        assert V.n_dsr(st) == nc["n"] > n_lab
        st.conn.close()
    ok(f"N comun = {n_lab} (laboratorul) + {sum(ASTEPTAT.values())} (academie, companie, rețele, creier); "
       "contoarele refăcute de la zero intră ca epocă nouă; n_comun nu scrie nimic")


def test_registrul_permanent_si_auditul():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = construieste(Path(d) / "m.db")
        n = R.n_comun(st)["n"]
        r1 = R.sincron(st, T0 + 2 * H)
        assert r1["noi"] == n and r1["in_registru"] == n and r1["audit"] == {"zile": 1, "ok": True, "probleme": []}, r1
        r2 = R.sincron(st, T0 + 3 * H)                       # idempotent: nimic nou, aceeași fotografie a zilei
        assert r2["noi"] == 0 and r2["n"] == n and r2["audit"]["zile"] == 1
        # sursa își șterge încercările retrase: registrul comun le păstrează, N nu scade
        st.execute("DELETE FROM acad_trials WHERE stare='retras'")
        nc = R.n_comun(st)
        assert nc["n"] == n and nc["doar_in_registru"] == 3 and V.n_dsr(st) == n, nc
        # o încercare nouă a doua zi: intră, iar ziua nouă are fotografia ei, în lanț
        st.execute("INSERT INTO comp_trials (trial_id, model, desk, h, rol, inregistrat_la) VALUES "
                   "('k9', 'specialist-v2-h1', 'C09', 1, 'candidat', ?)", (T0 + ZI,))
        r3 = R.sincron(st, T0 + ZI + H)
        assert r3["noi"] == 1 and r3["n"] == n + 1 and r3["audit"]["zile"] == 2 and r3["audit"]["ok"], r3
        # cineva șterge un rând din registru: auditul îl prinde
        st.execute("DELETE FROM reg_incercari WHERE id='academie:a0'")
        a = R.verifica(st)
        assert not a["ok"] and any("s-a schimbat" in p for p in a["probleme"]), a
        st.conn.close()
    ok("registrul comun e permanent (o încercare ștearsă din sursă rămâne în N), idempotent, cu fotografia zilei în "
       "lanț; o ștergere din registru e prinsă de audit")


def test_dsr_verdict_si_poarta_folosesc_n_comun():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = construieste(Path(d) / "m.db")
        n_lab, n = V.n_incercari(st), R.n_comun(st)["n"]
        # poarta U7 (numai citire) citește N comun
        t0 = {r[0] for r in st.query("SELECT name FROM sqlite_master WHERE type='table'")}
        assert P.n_incercari_citire(st) == n
        assert {r[0] for r in st.query("SELECT name FROM sqlite_master WHERE type='table'")} == t0
        # verdictul laboratorului: aceleași zile, mai multe încercări -> prag mai sus, DSR mai mic
        rng = np.random.default_rng(7)
        zile = [f"2026-11-{i:02d}" for i in range(1, 31)]
        X = rng.normal(0, 0.01, (30, 6))
        X[:, 1] += 0.004
        import pandas as pd
        M = pd.DataFrame(X, index=zile, columns=["productie", "a", "b", "c", "d", "e"])
        v_lab = V.verdict_matrice(M, "a", ["a", "b"], n_lab, reps=500)
        v_com = V.verdict_matrice(M, "a", ["a", "b"], V.n_dsr(st), reps=500)
        assert v_com["n_incercari"] == n and v_com["sr_prag"] > v_lab["sr_prag"] and v_com["dsr"] < v_lab["dsr"], \
            (v_lab, v_com)
        src = _sursa(V, "verdict") + _sursa(V, "raport")
        assert "n_dsr(store)" in src and "registru_comun" in src
        st.conn.close()
    # o strategie fără avantaj, cea mai bună din 924 încercate: cu N = 87 trece DSR-ul mai des decât cu N = 924
    rng = np.random.default_rng(20261210)
    trece = {87: 0, 924: 0}
    for _ in range(60):
        X = rng.standard_t(4, size=(924, 60)) * 0.007
        sr = X.mean(1) / X.std(1, ddof=1)
        b, s_tr = int(np.argmax(sr)), float(np.std(sr, ddof=1))
        for k in trece:
            trece[k] += V.dsr(X[b], k, s_tr)["dsr"] >= V.DSR_MIN
    assert trece[924] <= trece[87], trece
    assert V.sr_prag(924, 0.1) > V.sr_prag(87, 0.1) * 1.25
    ok(f"verdictul și poarta U7 folosesc N comun ({n_lab} → {n}); pragul SR* crește, DSR scade; "
       f"cea mai bună din 924 fără avantaj trece DSR: {trece[87]}/60 cu N = 87, {trece[924]}/60 cu N = 924")


def test_laboratorul_il_ruleaza():
    from pariuai import laborator
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        st = construieste(Path(d) / "m.db")

        class _L:
            pass
        lab = _L()
        lab.store, lab._erori, lab._m9 = st, set(), {}
        laborator.Laborator._m9_pas(lab, T0 + 5 * H)
        assert lab._m9.get("versiune") == R.VERSIUNE and lab._m9["noi"] == lab._m9["n"] > len(V.INCERCARI_ISTORICE)
        assert st.query("SELECT COUNT(*) FROM reg_audit")[0][0] == 1 and not lab._erori
        src = _sursa(laborator, "Laborator", "step") + _sursa(laborator, "Laborator", "validare_raport")
        assert "self._m9_pas(ts)" in src and '"m9": self._m9' in src
        from pariuai import contabilitate_schema as CS
        assert {"reg_incercari", "reg_audit"} <= set(CS.TABELE)
        st.conn.close()
    ok("laboratorul sincronizează registrul comun la fiecare bară (laborator.validare.m9); tabelele sunt în schemă")


if __name__ == "__main__":
    test_n_comun_toate_sursele()
    test_registrul_permanent_si_auditul()
    test_dsr_verdict_si_poarta_folosesc_n_comun()
    test_laboratorul_il_ruleaza()
    print("TOATE TRECUTE")
