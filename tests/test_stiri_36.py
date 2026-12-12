import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Culoarul Știri, rularea 40 (12.12.2026): mandatul 07 §2.3 + §5 — examenul extracției structurate (Qwen față de reguli)
pe un lot etichetat orb.

Verifică, fără model și fără rețea:
1. `stiri_extragere_etichete`: 295 de titluri (cele distincte ale lotului 2), amprenta a0f4fd5fe72a, 3 × 295 etichete
   valide; acordul (Fleiss κ TIP 0,898, DECIZIE 0,857) și majoritatea (F 200 / P 55 / A 25 / N 15) reproduse;
2. reperul pe reguli (`stiri_stare`) pe majoritate: TIP 201 / 295 (0,681), 13 inversiuni de sens, DECIZIE 0,973;
3. scriptul lucrării, rulat cu un llama.cpp simulat: găsește GGUF-ul, verifică sha256 cu manifestul, trece la varianta
   următoare când un argument nu e acceptat, validează dovada / entitatea ca subșir al titlului, numără JSON-ul invalid,
   scrie rezultatul „gata”; fără GGUF scrie „eroare” cu inventarul, fără să descarce nimic;
4. pasul: fără GGUF nu pune nimic; cu GGUF pune O lucrare validă pentru executant (resursa „llm”, interpretorul de bază),
   fără dubluri; examenul preînregistrat: răspunsurile majorității → „trece”, răspunsurile regulilor → „nu trece”,
   parțial → „nedecis”; scris o singură dată pe rezultat; `rezultate_qwen.json` al sesiunii principale neatins;
5. `stiri_minilm.pas` îl cheamă; pe stație, amprenta lotului recalculată din `rapoarte\\stiri_lot2_perechi.json`.
Pe codul vechi pică la import (`stiri_extragere`, `stiri_extragere_etichete` lipsesc).
"""
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT))

from pariuai import stiri_extragere as X  # noqa: E402  (pe codul vechi: ImportError)
from pariuai import stiri_extragere_etichete as E  # noqa: E402
from pariuai.company import lucrari  # noqa: E402

PASSED = []
AMP = "a0f4fd5fe72a"
COD_TIP = {v: k for k, v in X.TIP_COD.items()}
COD_DEC = {v: k for k, v in X.DEC_COD.items()}


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


STUB = r'''
import json, os, sys
a = sys.argv[1:]
if os.environ.get("STUB_FARA_CNV") and "-no-cnv" in a:
    sys.stderr.write("error: invalid argument: -no-cnv\n"); sys.exit(1)
pf = a[a.index("-f") + 1]
p = open(pf, encoding="utf-8").read()
t = p.split("Headline: «", 1)[1].split("» /no_think", 1)[0]
r = json.load(open(os.environ["STUB_RASPUNSURI"], encoding="utf-8"))
x = r.get(t)
if x is None or x == "gresit":
    print("nu am inteles [end of text]"); sys.exit(0)
print(json.dumps(x, ensure_ascii=False) + " [end of text]")
'''


def _raspuns(titlu, tip, dec, dovada=None):
    return {"entitate": titlu.split()[0], "eveniment": "altul", "dovada": dovada if dovada is not None else titlu[:12],
            "tip": COD_TIP[tip], "decizie": COD_DEC[dec], "stare": "necunoscut"}


def test_etichete_si_acord():
    assert E.AMPRENTA == AMP and X.amprenta(E.TITLURI) == AMP and len(E.TITLURI) == 295
    assert len({i for i, _ in E.TITLURI}) == 295 and [i for i, _ in E.TITLURI] == sorted(i for i, _ in E.TITLURI)
    et = X.etichete()
    assert et is not None
    tit, mt, md, pe = et
    assert sorted(pe) == ["1", "2", "3"]
    for k, (t, d) in pe.items():
        assert len(t) == 295 and set(t) <= set("FPNA") and len(d) == 295 and set(d) <= set("arm-"), k
    assert round(X.kappa_fleiss([v[0] for v in pe.values()], "FPNA"), 3) == 0.898
    assert round(X.kappa_fleiss([v[1] for v in pe.values()], "arm-"), 3) == 0.857
    assert sum(len({pe[k][0][i] for k in pe}) == 1 for i in range(295)) == 273
    assert dict(Counter(mt)) == {"F": 200, "P": 55, "A": 25, "N": 15}, Counter(mt)
    assert dict(Counter(md)) == {"-": 279, "r": 7, "a": 6, "m": 3}, Counter(md)
    ok("etichetele: 295 de titluri (a0f4fd5fe72a), Fleiss κ TIP 0,898 / DECIZIE 0,857, majoritatea F 200 / P 55 / A 25 / N 15")


def test_reperul_reguli():
    ex = X.examen({})
    assert ex["stare"] == "fara_iesire_qwen" and ex["verdict"] == "nedecis"
    r = ex["reguli"]
    assert (r["tip_corect"], r["acuratete_tip"], r["inversiuni"]) == (201, 0.6814, 13), r
    assert r["acuratete_decizie"] == 0.9729 and r["tip_pe_clasa"]["A"] == [0, 25]
    assert X.reguli("SEC rejects spot Solana ETF") == ("N", "r")
    assert X.reguli("SEC approves spot Solana ETF") == ("F", "a")
    assert X.reguli("SEC could approve spot Solana ETF") == ("P", "a")
    ok("reperul pe reguli: TIP 201 / 295 (0,681), 13 inversiuni de sens, DECIZIE 0,973, „altul” 0 / 25")


def _mediu(tmp: Path, cu_model=True):
    rad, rap, proiect = tmp / "AITrading_lucru", tmp / "AITrading" / "rapoarte", tmp / "AITrading"
    modele = rad / "modele"
    (modele / "hf_cache" / "qwen").mkdir(parents=True)
    rap.mkdir(parents=True)
    (modele / "env_text" / "Lib").mkdir(parents=True)
    (modele / "env_text" / "Lib" / "Qwen3-4B-capcana.gguf").write_bytes(b"nu")      # în env_*: ignorat
    if cu_model:
        g = modele / "hf_cache" / "qwen" / "Qwen3-4B-Q4_K_M.gguf"
        g.write_bytes(b"GGUF" + bytes(range(256)) * 64)
        sha = hashlib.sha256(g.read_bytes()).hexdigest()
        (modele / "manifest_modele.json").write_text(json.dumps(
            {"modele": [{"depozit": "Qwen/Qwen3-4B-GGUF", "fisier": "Qwen3-4B-Q4_K_M.gguf", "sha256": sha,
                         "licenta": "apache-2.0"}]}), encoding="utf-8")
    return rad, rap, proiect, modele


def _ruleaza_script(rad, proiect, modele, titluri, raspunsuri, fara_cnv=True):
    stub = rad.parent / "stub_llama.py"
    stub.write_text(STUB, encoding="utf-8")
    (rad.parent / "raspunsuri.json").write_text(json.dumps(raspunsuri, ensure_ascii=False), encoding="utf-8")
    (modele / X.SCRIPT_NUME).write_text(X.SCRIPT, encoding="utf-8")
    d = X.date_lucrare()
    d["titluri"] = [list(x) for x in titluri]
    d["comanda_test"] = [_sys.executable, str(stub)]
    (modele / X.DATE_NUME).write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    env = dict(os.environ, AITRADING_PROIECT=str(proiect), STUB_RASPUNSURI=str(rad.parent / "raspunsuri.json"),
               PYTHONIOENCODING="utf-8")
    if fara_cnv:
        env["STUB_FARA_CNV"] = "1"
    p = subprocess.run([_sys.executable, str(modele / X.SCRIPT_NUME), X.DATE_NUME], env=env, capture_output=True,
                       timeout=300)
    return p.returncode, json.loads((proiect / "rapoarte" / X.REZULTAT_NUME).read_text(encoding="utf-8"))


def test_scriptul_lucrarii():
    tmp = Path(tempfile.mkdtemp(prefix="stiri36_"))
    try:
        rad, rap, proiect, modele = _mediu(tmp)
        tit, mt, md, _ = X.etichete()
        sub = tit[:24]
        rasp = {t: _raspuns(t, mt[i], md[i]) for i, (_, t) in enumerate(sub)}
        rasp[sub[3][1]] = "gresit"                                   # ieșire fără JSON
        rasp[sub[5][1]]["dovada"] = "text inventat care nu e în titlu"
        rasp[sub[6][1]]["entitate"] = "Altcineva Inc"
        cod, r = _ruleaza_script(rad, proiect, modele, sub, rasp)
        assert cod == 0 and r["stare"] == "gata", (cod, r.get("stare"), r.get("motiv"))
        assert r["varianta"] == "B" and r["gramatica_folosita"] is True          # „-no-cnv” refuzat → varianta B
        assert r["model"].replace("\\", "/") == "hf_cache/qwen/Qwen3-4B-Q4_K_M.gguf" and r["sha256_potrivit"] is True
        assert r["json_valid"] == "23/24" and r["dovada_valida"] == "22/24" and len(r["rezultate"]) == 24
        q = {x["id"]: x for x in r["rezultate"]}
        assert q[sub[3][0]]["json_ok"] is False and "nu am inteles" in q[sub[3][0]]["brut"]
        assert q[sub[5][0]]["dovada"] == "necunoscut" and q[sub[5][0]]["dovada_ok"] is False
        assert q[sub[6][0]]["entitate"] == "necunoscut" and q[sub[6][0]]["entitate_ok"] is False
        assert q[sub[0][0]]["tip"] == COD_TIP[mt[0]] and r["latenta_ms_p50"] is not None and r["articole_ora"] > 0
        assert (modele / "rezultate_stiri_qwen_extr.json").exists() and not (modele / "rezultate_qwen.json").exists()
        # sha256 diferit de manifest: modelul NU se folosește
        man = json.loads((modele / "manifest_modele.json").read_text(encoding="utf-8"))
        man["modele"][0]["sha256"] = "0" * 64
        (modele / "manifest_modele.json").write_text(json.dumps(man), encoding="utf-8")
        cod, r = _ruleaza_script(rad, proiect, modele, sub[:2], rasp)
        assert cod == 3 and r["stare"] == "eroare" and "sha256" in r["motiv"] and not r["rezultate"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    tmp = Path(tempfile.mkdtemp(prefix="stiri36_"))
    try:
        rad, rap, proiect, modele = _mediu(tmp, cu_model=False)
        cod, r = _ruleaza_script(rad, proiect, modele, X.etichete()[0][:2], {})
        assert cod == 2 and r["stare"] == "eroare" and "GGUF" in r["motiv"] and r["inventar"]["gguf"] == []
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok("scriptul: GGUF găsit (nu cel din env_*), sha256 = manifest, varianta B după „-no-cnv” refuzat, JSON 23/24, "
       "dovada 22/24 (subșir), sha256 diferit / fără GGUF → „eroare”, nimic descărcat")


def _rezultat(tit, tipuri, decizii, stare="gata"):
    return {"amprenta_lot": AMP, "stare": stare, "terminat_la": 1797080000 if stare == "gata" else None,
            "rezultate": [{"id": i, "json_ok": True, "dovada_ok": True, "entitate_ok": True, "stare": "necunoscut",
                           "eveniment": "altul", "tip": COD_TIP[t], "decizie": COD_DEC[d]}
                          for (i, _), t, d in zip(tit, tipuri, decizii)]}


def test_pasul_si_examenul():
    tmp = Path(tempfile.mkdtemp(prefix="stiri36_"))
    X._ultim.update(model=None, model_t=-1e18)
    try:
        rad0, rap0, _, _ = _mediu(tmp / "fara", cu_model=False)
        assert X.pas(None, None, None)["stare"] == "nu_e_baza_aplicatiei"
        assert X.pas(None, rad0, rap0, 100.0)["stare"] == "fara_model"
        assert not (rad0 / "lucrari" / "coada").exists()
        rad, rap, _, modele = _mediu(tmp / "cu")
        r = X.pas(None, rad, rap, 200.0)
        assert r == {"stare": "pus_in_coada", "id": X.LUCRARE}, r
        job = json.loads((rad / "lucrari" / "coada" / f"{X.LUCRARE}.json").read_text(encoding="utf-8"))
        assert job["resursa"] == "llm" and job["python"] == "sistem" and job["timeout_min"] == X.TIMEOUT_MIN
        cmd, motiv = lucrari.valideaza(rad, job)
        assert motiv is None and cmd[2:] == [X.DATE_NUME], motiv
        d = json.loads((modele / X.DATE_NUME).read_text(encoding="utf-8"))
        assert d["amprenta_lot"] == AMP and len(d["titluri"]) == 295 and "comanda_test" not in d
        assert "root ::=" in d["gramatica"] and d["prompt"].count("%s") == 1
        assert X.pas(None, rad, rap, 300.0)["stare"] == "in_coada"
        assert len(list((rad / "lucrari" / "coada").glob("*.json"))) == 1
        tit, mt, md, _ = X.etichete()
        # rezultatul = răspunsurile majorității → trece
        (rap / X.REZULTAT_NUME).write_text(json.dumps(_rezultat(tit, mt, md)), encoding="utf-8")
        r = X.pas(None, rad, rap, 400.0)
        assert r == {"stare": "examen_scris", "verdict": "trece"}, r
        ex = json.loads((rap / X.EXAMEN_NUME).read_text(encoding="utf-8"))
        assert ex["qwen"]["acuratete_tip"] == 1.0 and ex["qwen"]["inversiuni"] == 0 and all(ex["criterii"].values())
        assert ex["qwen_minus_reguli_tip"]["ic95"][0] > 0 and ex["reguli"]["tip_corect"] == 201
        assert ex["prereg"]["trece_daca"]["a"].startswith("acuratețea TIP")
        t = (rap / X.EXAMEN_NUME).stat().st_mtime_ns
        assert X.pas(None, rad, rap, 500.0)["stare"] == "examen_gata"
        assert (rap / X.EXAMEN_NUME).stat().st_mtime_ns == t
        # rezultatul = răspunsurile regulilor → nu trece (b: Δ = 0; a: 0,68 < 0,80)
        rt, rd = zip(*[X.reguli(x[1]) for x in tit])
        (rap / X.REZULTAT_NUME).write_text(json.dumps(_rezultat(tit, rt, rd)), encoding="utf-8")
        r = X.pas(None, rad, rap, 600.0)
        assert r == {"stare": "examen_scris", "verdict": "nu trece"}, r
        ex = json.loads((rap / X.EXAMEN_NUME).read_text(encoding="utf-8"))
        assert not ex["criterii"]["a"] and not ex["criterii"]["b"] and ex["qwen"]["inversiuni"] == 13
        # parțial → nedecis
        p = _rezultat(tit[:100], mt[:100], md[:100], stare="partial")
        (rap / X.REZULTAT_NUME).write_text(json.dumps(p), encoding="utf-8")
        r = X.pas(None, rad, rap, 700.0)
        assert r["stare"] == "examen_scris" and r["verdict"].startswith("nedecis"), r
        # eroarea lucrării e raportată, nu repusă
        (rap / X.REZULTAT_NUME).write_text(json.dumps({"amprenta_lot": AMP, "stare": "eroare", "motiv": "x"}),
                                           encoding="utf-8")
        assert X.pas(None, rad, rap, 800.0) == {"stare": "eroare_lucrare", "motiv": "x"}
        assert not (modele / "rezultate_qwen.json").exists()
        # stiri_minilm.pas cheamă pasul extracției
        from pariuai import stiri_minilm as M
        st = M.pas(rad=rad, rapoarte=rap, acum=900.0, fortat=True)
        assert st.get("extragere") == {"stare": "eroare_lucrare", "motiv": "x"}, st.get("extragere")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok("pasul: fără GGUF nimic; cu GGUF o lucrare validă (llm, sistem), fără dubluri; examenul: majoritatea → „trece”, "
       "regulile → „nu trece”, parțial → „nedecis”, scris o dată; `rezultate_qwen.json` neatins; chemat din stiri_minilm.pas")


def test_lotul_de_pe_statie():
    f = ROOT / "rapoarte" / "stiri_lot2_perechi.json"
    if not f.exists():
        ok("lotul de pe stație: fișierul lipsește aici (verificare sărită)")
        return
    pub = json.loads(f.read_text(encoding="utf-8"))
    if pub.get("amprenta") != E.AMPRENTA_LOT2:
        ok(f"lotul de pe stație: alt lot ({pub.get('amprenta')}), verificare sărită")
        return
    tit = {}
    for p in pub["perechi"]:
        for k in "ab":
            tit.setdefault(p["id_" + k], p["titlu_" + k])
    assert X.amprenta(sorted(tit.items())) == AMP and len(tit) == 295
    ok("lotul de pe stație: cele 295 de titluri ale lotului 2 dau amprenta a0f4fd5fe72a")


if __name__ == "__main__":
    test_etichete_si_acord()
    test_reperul_reguli()
    test_scriptul_lucrarii()
    test_pasul_si_examenul()
    test_lotul_de_pe_statie()
    print(f"\nTOATE TESTELE AU TRECUT ({len(PASSED)}/5)")
