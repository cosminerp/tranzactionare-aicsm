import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 20 — K3: registrul încercărilor companiei (ResearchTrial) și campion / candidat pe FIECARE birou, cu martor
aleator (aceleași sensuri, instrumente fără înlocuire din universul biroului la T, numere aleatoare comune), martor simplu
(generația existentă pe birou), cash și, la candidați, campionul pe aceleași bare; Holm pe tot registrul; fotografia
zilnică și semnătura raportului (append-only, verificabilă).

Pe codul vechi pică: modulul `pariuai.validare_companie` nu există (compania se compara doar în total, cu un aleator fără
seed comun, fără martor simplu pe birou, fără registrul încercărilor și fără semnătură)."""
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
from pariuai import validare_companie as K  # noqa: E402
from pariuai.company import orchestration  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI
UNIV = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "BNB/USD:USD", "DOGE/USD:USD", "ADA/USD:USD",
        "TRX/USD:USD"]                                         # biroul C01, 8 instrumente
MIC = ["XAU/USD:USD", "XAG/USD:USD"]                           # biroul R01 cu 2 instrumente: fără alegere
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


def construieste(cale, zile=16):
    """La fiecare bară (4 pe zi): campionul v1 ia LONG pe cele 2 instrumente cu cel mai bun rezultat și SHORT pe cele
    mai slabe 2 (are îndemânare); candidatul v2-h6 ia exact pe dos. Ansamblul (martorul simplu) e zgomot."""
    con = sqlite3.connect(cale)
    con.executescript(orchestration.SCHEMA)
    con.executescript(orchestration.SCHEMA_V2)
    con.executescript(orchestration.SCHEMA_K3)
    con.execute(es.SCHEMA_SCENARII)
    con.execute(es.SCHEMA_DECIZIE)
    rng = np.random.default_rng(11)
    for z in range(zile):
        for o in range(4):
            ts = T0 + z * ZI + o * 6 * H
            brut = rng.normal(0, 60, len(UNIV))
            ans = rng.normal(0, 0.2, len(UNIV))
            for s, b, a in list(zip(UNIV, brut, ans)) + [(m, float(rng.normal(0, 30)), 0.0) for m in MIC]:
                nl, ns = _net(b)
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, s, 6, SP, SP, 0.0, float(b), nl, ns))
                con.execute("INSERT INTO comp_manifest VALUES (?,?,?,?,?,?,?)",
                            (ts, s, "C01" if s in UNIV else "R01", SP, float(a), 1, ts))
            o_ = np.argsort(-brut)
            bune, slabe = [UNIV[i] for i in o_[:2]], [UNIV[i] for i in o_[-2:]]
            for s in bune:
                con.execute("INSERT INTO comp_oportunitati (ts, desk, symbol, sens, h, model, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "C01", s, 1, 6, "specialist-ridge-v1", 0))
                con.execute("INSERT INTO comp_candidati (ts, model, desk, symbol, sens, h, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "specialist-v2-h6", "C01", s, -1, 6, 1))
            for s in slabe:
                con.execute("INSERT INTO comp_oportunitati (ts, desk, symbol, sens, h, model, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "C01", s, -1, 6, "specialist-ridge-v1", 1))
                con.execute("INSERT INTO comp_candidati (ts, model, desk, symbol, sens, h, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "specialist-v2-h6", "C01", s, 1, 6, 1))
            for s in MIC:                                     # biroul fără alegere: 2 LONG + 2 SHORT pe cele 2 instrumente
                for sens in (1, -1):
                    con.execute("INSERT INTO comp_oportunitati (ts, desk, symbol, sens, h, model, experiment) "
                                "VALUES (?,?,?,?,?,?,?)", (ts, "R01", s, sens, 6, "specialist-ridge-v1", 1))
    con.commit()
    return con


def _inc(ev, model, desk):
    return next(x for x in ev["incercari"] if x["model"] == model and x["desk"] == desk)


def test_reguli_inghetate_si_identitatea():
    # k3-1 rămâne înghețat (fotografiile vechi sunt pe el); versiunea curentă e k3-2 (test_lab_21)
    assert K.REGULI_K3_1["versiune"] == "k3-1" and K.AMPRENTA_K3_1 == "edc3f8f59360", K.AMPRENTA_K3_1
    a = K.identitate("specialist-ridge-v1", "C01", 6)
    b = K.identitate("specialist-ridge-v1", "C01", 6)
    c = K.identitate("specialist-v2-h6", "C01", 6)
    assert a == b and a["rol"] == "campion" and c["rol"] == "candidat" and a["trial_id"] != c["trial_id"]
    assert a["cod_sha"] != c["cod_sha"], "fiecare model are codul lui în amprentă"
    hp = json.loads(a["hiperparametri"])
    assert hp["TOP"] == 2 and hp["orizont_h"] == 6 and "walk-forward" in hp["antrenare"]
    ok(f"regulile k3-1 sunt înghețate (amprenta {K.AMPRENTA_K3_1}); identitatea încercării = model × birou × orizont × cod × configurație")


def test_campion_candidat_martori_holm():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = construieste(Path(d) / "c.db")
        acum = T0 + 17 * ZI
        ev = K.evalueaza(con, acum, "k3-1")
        ev2 = K.evalueaza(con, acum, "k3-1")
        assert json.dumps(ev, sort_keys=True, default=str) == json.dumps(ev2, sort_keys=True, default=str), "reproductibil"
        camp, cand = _inc(ev, "specialist-ridge-v1", "C01"), _inc(ev, "specialist-v2-h6", "C01")
        mc, md = camp["metrici"], cand["metrici"]
        assert mc["zile"] == 16 and mc["bare"] == 64 and mc["idei"] == 256
        # campionul are îndemânare: peste aleator (percentila 100), peste simplu, peste cash; candidatul e pe dos
        assert mc["aleator"]["percentila"] == 100.0 and mc["aleator"]["dif"] > 50 and mc["simplu"]["dif"] > 50, mc
        assert mc["cash"]["dif"] > 0 and mc["aleator"]["p_holm"] < 0.05 and mc["simplu"]["p_holm"] < 0.05
        assert camp["verdict"] == "campion_cu_avantaj", (camp["verdict"], camp["motiv"])
        assert md["campion"]["bare"] == 64 and md["campion"]["dif"] < -100 and md["aleator"]["percentila"] == 0.0
        assert cand["verdict"] == "respins" and "nu bate" in cand["motiv"], (cand["verdict"], cand["motiv"])
        # LONG și SHORT separat: campionul câștigă pe ambele, candidatul pierde pe ambele
        assert mc["long"]["net_pb"] > 0 and mc["short"]["net_pb"] > 0 and md["long"]["net_pb"] < 0 and md["short"]["net_pb"] < 0
        assert mc["cu_avantaj"]["idei"] == 128                       # ideile LONG au fost marcate „cu avantaj”
        # numere aleatoare comune: martorul aleator al aceleiași bare e identic pentru ambii (aceleași sensuri pe bară)
        assert abs(mc["aleator"]["net_martor_pb"] - md["aleator"]["net_martor_pb"]) < 1e-9
        # Holm pe tot registrul: p ajustat ≥ p brut, cu m = încercările din registru
        for x in ev["incercari"]:
            for c in K.COMPARATII:
                r = (x["metrici"] or {}).get(c)
                if r and r.get("p") is not None:
                    assert r["p_holm"] >= r["p"] - 1e-12
        # biroul fără alegere (2 instrumente, 2 LONG + 2 SHORT): martorul aleator și cel simplu nu se aplică
        r01 = _inc(ev, "specialist-ridge-v1", "R01")
        assert r01["metrici"]["aleator"].get("nu_se_aplica") and r01["metrici"]["simplu"].get("nu_se_aplica")
        assert "fără comparația" not in r01["motiv"]
        # fără viitor: la 10 zile, numai barele maturizate intră, iar verdictul e „insuficient”
        ev10 = K.evalueaza(con, T0 + 10 * ZI, "k3-1")
        c10 = _inc(ev10, "specialist-ridge-v1", "C01")
        assert c10["metrici"]["pana_la"] + 6 * H <= T0 + 10 * ZI and c10["verdict"] == "insuficient", c10["motiv"]
        assert c10["motiv"].startswith("10/14") or c10["motiv"].startswith("9/14"), c10["motiv"]
        con.close()
    ok("pe birou: campionul cu îndemânare trece aleatorul (percentila 100), simplul și cash-ul; candidatul pe dos e respins; "
       "biroul fără alegere nu are martor aleator; sub 14 zile «insuficient»")


def test_registru_si_semnatura():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = construieste(Path(d) / "c.db")
        acum = T0 + 17 * ZI
        K._CACHE.clear()
        r = K.pas(con, acum)
        assert r["incercari"] == 3 and r["incercari_noi"] == 3 and r["semnatura_zi"]["raport_sha"]
        assert con.execute("SELECT COUNT(*) FROM comp_trials").fetchone()[0] == 3
        assert con.execute("SELECT COUNT(*) FROM comp_trial_evaluari").fetchone()[0] == 3
        zi = r["semnatura_zi"]["zi"]
        sha1 = r["semnatura_zi"]["raport_sha"]
        assert K.verifica_semnatura(con, zi) == {"zi": zi, "exista": True, "intact": True}
        # un rezultat slab nu se poate rescrie în aceeași zi: etichetele se schimbă, fotografia zilei rămâne
        con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb + 500")
        con.commit()
        K._CACHE.clear()
        r2 = K.pas(con, acum + H)
        assert r2["date_sha"] != r["date_sha"], "alte date → altă amprentă a datelor"
        assert r2["semnatura_zi"]["raport_sha"] == sha1 and r2["semnatura_zi"]["date_sha"] == r["date_sha"]
        assert con.execute("SELECT COUNT(*) FROM comp_trial_evaluari").fetchone()[0] == 3
        # a doua zi: o fotografie nouă, rândurile vechi neatinse
        K._CACHE.clear()
        r3 = K.pas(con, acum + ZI)
        assert r3["semnatura_zi"]["zi"] != zi and con.execute("SELECT COUNT(*) FROM comp_trial_evaluari").fetchone()[0] == 6
        assert con.execute("SELECT COUNT(*) FROM comp_audit").fetchone()[0] == 2
        # auditul vede o rescriere a raportului semnat
        con.execute("UPDATE comp_audit SET rezumat = replace(rezumat, 'campion', 'xampion') WHERE zi = ?", (zi,))
        con.commit()
        assert K.verifica_semnatura(con, zi)["intact"] is False
        # o versiune nouă a modelului (altă configurație) = încercare nouă, cu părintele ei
        vechi = K.identitate("specialist-ridge-v1", "C01", 6)["trial_id"]
        ridge = K._desks.RIDGE
        try:
            K._desks.RIDGE = ridge * 2
            K._CACHE.clear()
            r4 = K.pas(con, acum + ZI + H)
            nou = K.identitate("specialist-ridge-v1", "C01", 6)["trial_id"]
        finally:
            K._desks.RIDGE = ridge
        assert nou != vechi and r4["incercari_noi"] == 2         # campionul C01 și R01
        p = con.execute("SELECT parent_trial FROM comp_trials WHERE trial_id = ?", (nou,)).fetchone()[0]
        assert p == vechi and con.execute("SELECT COUNT(*) FROM comp_trials").fetchone()[0] == 5
        con.close()
    ok("registrul păstrează fiecare încercare (o versiune nouă are părintele ei); fotografia zilei și semnătura nu se "
       "rescriu; auditul verifică amprenta raportului")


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
        lab.store, lab._erori, lab._k3 = st, set(), {}
        K._CACHE.clear()
        laborator.Laborator._k3_pas(lab, T0 + 17 * ZI)
        assert lab._k3.get("versiune") == K.VERSIUNE and lab._k3.get("incercari") == 3, lab._k3
        assert lab._k3["campion"]["birouri"] == 2 and lab._k3["birouri_cu_martori"] == 1, lab._k3
        assert st.query("SELECT COUNT(*) FROM comp_audit")[0][0] == 1
        src = _sursa(laborator, "Laborator", "step") + _sursa(laborator, "Laborator", "validare_raport")
        assert "self._k3_pas(ts)" in src and '"k3": self._k3' in src
        st.conn.close()
    ok("laboratorul rulează K3 la fiecare bară și îl pune în raportul validării (laborator.validare.k3)")


if __name__ == "__main__":
    test_reguli_inghetate_si_identitatea()
    test_campion_candidat_martori_holm()
    test_registru_si_semnatura()
    test_laboratorul_il_ruleaza()
    print("TOATE TRECUTE")
