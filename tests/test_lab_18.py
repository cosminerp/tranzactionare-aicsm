import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 18 — A3: examenul 2 al academiei (`examen-2`). Martori separați pentru selecție (instrument aleator din universul
biroului înghețat la T, fără înlocuire, aceleași sensuri), direcție (sens aleator) și intrare (cash), cu traiectorii întregi
și seed-uri fixate; interval pereche pe blocuri de zile cu Holm pe toate încercările analistului; costuri adverse 1,5× și 2×
(spread + alunecare); fereastra finală sigilată, consultată o singură dată.

Pe codul vechi pică: modulul `pariuai.validare_examen` nu există (examenul 1 compară numai cu regula fixă a rolului, pe
zile i.i.d., fără sigiliu și fără costuri adverse)."""
import ast
import inspect
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import experiment_scenarii as es  # noqa: E402
from pariuai import validare_examen as ve  # noqa: E402
from pariuai.company import academy  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI
ZILE = 26
BARE = [T0 + z * ZI + o * 6 * H for z in range(ZILE) for o in range(4)]      # 4 bare pe zi
UNIV = ["A/USD:USD", "B/USD:USD", "C/USD:USD", "D/USD:USD", "E/USD:USD", "F/USD:USD"]
SP = 0.002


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


def _net(brut):
    nl, ns = es.net_pb(1.0, 1.0 + brut / 1e4, SP, SP, 0.0)
    return float(nl), float(ns)


def construieste(cale, rau_in_sigiliu=False):
    """Biroul C04 (6 instrumente) și biroul X01 (un singur instrument). Candidatul R01 «comun-g1» ia LONG pe cel mai bun și
    SHORT pe cel mai slab instrument al barei; martorul rolului ia două instrumente la întâmplare."""
    con = sqlite3.connect(cale)
    academy.migreaza(con)
    con.execute(es.SCHEMA_SCENARII)
    rng = np.random.default_rng(7)
    eti, prog, scor = [], [], []
    for ts in BARE:
        brut = rng.normal(0, 40, len(UNIV))
        bun, slab = rng.choice(len(UNIV), 2, replace=False)
        rau = rau_in_sigiliu and ts >= T0 + 14 * ZI
        brut[bun], brut[slab] = (-150.0, 150.0) if rau else (150.0, -150.0)
        nets = {}
        for s, b in zip(UNIV + ["Z/USD:USD"], list(brut) + [float(rng.normal(0, 40))]):
            nl, ns = _net(b)
            nets[s] = (nl, ns)
            eti.append((ts, s, 6, SP, SP, 0.0, float(b), nl, ns))
        for s in UNIV:
            prog.append(("replay", ts, "C04-R04", "ctl", s, 0, 6, "C04", "R04", "estimare", 16.0, None, 0, ts))
        prog.append(("replay", ts, "X01-R04", "ctl", "Z/USD:USD", 0, 6, "X01", "R04", "estimare", 16.0, None, 0, ts))
        i_ctl = rng.choice(len(UNIV), 2, replace=False)
        for a, m, li, si in (("C04-R01", "comun-g1", bun, slab), ("C04-R01", "ctl", i_ctl[0], i_ctl[1])):
            sl, ss = UNIV[li], UNIV[si]
            prog.append(("replay", ts, a, m, sl, 1, 6, "C04", "R01", "idee", 1.0, None, 1, ts))
            prog.append(("replay", ts, a, m, ss, -1, 6, "C04", "R01", "idee", -1.0, None, 1, ts))
            scor.append((a, m, 6, ts, (nets[sl][0] + nets[ss][1]) / 2, None, 2, 2, "complete", 0, ts + 7 * H))
        # biroul fără alegere: un singur instrument, LONG mereu
        for m in ("comun-g1", "ctl"):
            prog.append(("replay", ts, "X01-R01", m, "Z/USD:USD", 1, 6, "X01", "R01", "idee", 1.0, None, 1, ts))
            scor.append(("X01-R01", m, 6, ts, nets["Z/USD:USD"][0] + (1.0 if m == "comun-g1" else 0.0), None, 1, 1,
                         "complete", 0, ts + 7 * H))
    con.executemany("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", eti)
    con.executemany("INSERT OR IGNORE INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", prog)
    con.executemany("INSERT OR REPLACE INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", scor)
    tr = [("t-c04-g1", "C04-R01", "C04", "R01", "comun-g1", "in_examinare"),
          ("t-c04-b1", "C04-R01", "C04", "R01", "birou-g1", "retras"),
          ("t-c04-g2", "C04-R01", "C04", "R01", "comun-g2-tare", "retras"),
          ("t-c04-g3", "C04-R01", "C04", "R01", "comun-g3-slab", "retras"),
          ("t-x01-g1", "X01-R01", "X01", "R01", "comun-g1", "in_examinare")]
    con.executemany("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    [(t, a, d, r, m, None, 1, "ip", "motiv", "{}", "{}", 1, T0, T0, st, None, None, None) for t, a, d, r, m, st in tr])
    con.commit()
    return con


def test_reguli_si_costuri():
    assert ve.VERSIUNE == "examen-2"
    assert ve.AMPRENTA == "802e58bc0619", f"regulile examenului 2 s-au schimbat fără versiune nouă (amprenta {ve.AMPRENTA})"
    brut = np.array([-80.0, 0.0, 35.0, 120.0])
    sp0, sp1, fu = np.array([0.001, 0.004, 0.0005, 0.01]), np.array([0.002, 0.003, 0.0005, 0.008]), np.array([1.0, -2.0, 0.0, 3.0])
    nl1, ns1 = ve.net_k(brut, sp0, sp1, fu, 1.0)
    rl, rs = es.net_pb(1.0, 1 + brut / 1e4, sp0, sp1, fu / 1e4)
    assert np.allclose(nl1, rl, atol=1e-9) and np.allclose(ns1, rs, atol=1e-9), "la 1× netul trebuie să fie exact cel din M3"
    c = [float(np.mean(-(np.add(*ve.net_k(brut, sp0, sp1, fu, k))) / 2)) for k in (1.0, 1.5, 2.0)]
    assert c[0] < c[1] < c[2], c
    # partea comisionului (10 pb dus-întors) nu crește; spreadul + alunecarea cresc liniar
    assert abs((c[2] - c[1]) - (c[1] - c[0])) < 0.5, c
    ok(f"reguli înghețate (amprenta {ve.AMPRENTA}); costul mediu dus-întors 1× / 1,5× / 2×: {c[0]:.1f} / {c[1]:.1f} / {c[2]:.1f} pb")


def test_martori_holm_bootstrap():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = construieste(Path(d) / "m.db")
        acum = T0 + 20 * ZI                                    # dezvoltarea completă, fereastra sigilată încă nematurizată
        rows, noi, sumar = ve.examineaza(con, acum)
        R = {r[0]: json.loads(r[10]) for r in rows}
        r = R["t-c04-g1"]
        e = r["economic"]
        assert r["fereastra"]["zile_dezvoltare"] == 14, r["fereastra"]
        assert e["selectie"]["aplicabil"] and e["selectie"]["percentila"] == 100.0 and e["selectie"]["p"] < 0.01, e["selectie"]
        assert e["directie"]["percentila"] == 100.0 and e["directie"]["p"] < 0.01, e["directie"]
        assert e["cash"]["p"] < 0.01 and e["cash"]["lim_jos"] > 0, e["cash"]
        assert e["cost_1.5x"]["candidat_pb"] < e["candidat_pb"] and e["cost_2.0x"]["candidat_pb"] < e["cost_1.5x"]["candidat_pb"]
        assert e["LONG"]["idei"] == e["SHORT"]["idei"] == 56 and e["LONG"]["net_pb"] > 0 and e["SHORT"]["net_pb"] > 0
        # Holm: 1 încercare activă din 4 ale analistului (3 retrase intră cu p = 1)
        pm = r["rol_martor"]
        assert abs(pm["p_holm"] - min(1.0, 4 * pm["p"])) < 1e-3, pm
        assert all(r["conditii"].values()), r["conditii"]
        assert r["verdict"] == "trece_dezvoltarea_asteapta_sigiliul" and r["sigiliu"] == {"stare": "sigilat (necitit)"}, r["verdict"]
        assert not noi
        # biroul cu un singur instrument: martorul de selecție nu se aplică (nu ar fi decât candidatul însuși)
        x = R["t-x01-g1"]["economic"]["selectie"]
        assert x["aplicabil"] is False and x["p"] is None and "selectie" not in R["t-x01-g1"]["conditii"], x
        # martorul de selecție are media universului: pe o bară, media replicilor = media instrumentelor pe aceleași sensuri
        M = ve._Martori(*ve._date(con, acum, T0)[2:])
        ts = BARE[5]
        v = M.selectie("C04", ts, 1, 1)
        nl, ns = M.univ[("C04", ts)]
        asteptat = (nl.mean() + ns.mean()) / 2
        assert abs(v.mean() - asteptat) < 0.15 * (abs(asteptat) + 50), (v.mean(), asteptat)
        # aceleași numere aleatoare (seed fix) la o a doua rulare; bootstrapul e determinist și pereche
        rows2, _, _ = ve.examineaza(con, acum)
        assert [x[10] for x in rows2] == [x[10] for x in rows], "examenul trebuie să fie reproductibil"
        z = np.array([1.0, -0.5, 2.0, 0.3, 0.8, -0.1, 1.2])
        b1, b2 = ve.bootstrap_zile(z, 11, 0.0), ve.bootstrap_zile(z, 11, 0.0)
        assert b1 == b2 and b1["lim_jos"] < z.mean() < b1["lim_sus"]
        h = ve.holm({"a": 0.01, "b": 0.04}, 3)
        assert abs(h["a"] - 0.03) < 1e-12 and abs(h["b"] - 0.08) < 1e-12, h
        con.close()
    ok(f"martori: selecție p {e['selectie']['p']}, direcție p {e['directie']['p']}, cash lim. jos {e['cash']['lim_jos']} pb; "
       f"Holm p {pm['p']} → {pm['p_holm']} (4 încercări); biroul cu un instrument: selecția nu se aplică")


def test_sigiliul_necitit_si_consultat_o_data():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        bun = construieste(Path(d) / "bun.db")
        rau = construieste(Path(d) / "rau.db", rau_in_sigiliu=True)
        acum = T0 + 20 * ZI
        A = {r[0]: json.loads(r[10]) for r in ve.examineaza(bun, acum)[0]}
        B = {r[0]: json.loads(r[10]) for r in ve.examineaza(rau, acum)[0]}
        for k in ("rol_martor", "economic", "conditii", "fereastra"):
            assert A["t-c04-g1"][k] == B["t-c04-g1"][k], f"dezvoltarea a citit fereastra sigilată ({k})"
        # după maturizare: consultarea unică; candidatul care pierde în fereastra sigilată e respins acolo
        acum2 = T0 + ZILE * ZI
        rr = ve.pas(rau, acum2, forta=True)
        n1 = rau.execute("SELECT COUNT(*), MAX(verdict) FROM lab_examen2_sigiliu WHERE trial_id = 't-c04-g1'").fetchone()
        assert n1 == (1, "respins_la_sigiliu"), n1
        rb = ve.pas(bun, acum2, forta=True)
        s = json.loads(bun.execute("SELECT rezultat FROM lab_examen2_sigiliu WHERE trial_id = 't-c04-g1'").fetchone()[0])
        assert s["verdict"] == "promovabil_examen2" and s["zile"] == 7 and s["candidat_pb"] > s["martor_selectie_pb"], s
        # a doua consultare nu recalculează: schimbăm etichetele ferestrei sigilate, verdictul rămâne cel scris
        bun.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb - 500, net_short_pb = net_short_pb - 500 WHERE ts >= ?",
                    (T0 + 14 * ZI,))
        bun.execute("UPDATE acad_scor SET valoare = valoare - 500, actualizat_la = actualizat_la + 1 WHERE ts >= ?", (T0 + 14 * ZI,))
        bun.commit()
        ve.pas(bun, acum2 + H, forta=True)
        n2 = bun.execute("SELECT COUNT(*), MAX(verdict), MAX(consultat_la) FROM lab_examen2_sigiliu WHERE trial_id = 't-c04-g1'").fetchone()
        assert n2 == (1, "promovabil_examen2", acum2), n2
        v = bun.execute("SELECT verdict FROM lab_examen2 WHERE trial_id = 't-c04-g1'").fetchone()[0]
        assert v == "promovabil_examen2", v
        assert rb["sigilii_consultate"] == 1 and rr["versiune"] == "examen-2"
        bun.close(); rau.close()
    ok("fereastra sigilată: necitită la dezvoltare (cifrele identice cu etichete schimbate în ea), consultată o singură dată; "
       "candidatul care pierde în ea e respins")


def test_laboratorul_il_ruleaza():
    from pariuai import laborator
    from pariuai.store import Store
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        cale = Path(d) / "lab.db"
        construieste(cale).close()
        st = Store(cale)

        class _L:
            pass
        lab = _L()
        lab.store, lab._erori, lab._ex2 = st, set(), {}
        laborator.Laborator._examen_pas(lab, T0 + ZILE * ZI)
        assert lab._ex2.get("versiune") == "examen-2" and lab._ex2.get("incercari") == 2, lab._ex2
        assert st.query("SELECT COUNT(*) FROM lab_examen2")[0][0] == 2
        src = _sursa(laborator, "Laborator", "step") + _sursa(laborator, "Laborator", "validare_raport")
        assert "self._examen_pas(ts)" in src and '"examen2": self._ex2' in src
        st.conn.close()
    ok("laboratorul rulează examenul 2 la fiecare bară și îl pune în raportul validării (laborator.validare.examen2)")


if __name__ == "__main__":
    test_reguli_si_costuri()
    test_martori_holm_bootstrap()
    test_sigiliul_necitit_si_consultat_o_data()
    test_laboratorul_il_ruleaza()
    print("TOATE TRECUTE")
