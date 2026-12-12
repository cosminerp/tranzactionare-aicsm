import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Culoarul Știri, rularea 41 (12.12.2026): mandatul 07 §2.3 + §5 — examenul EVENIMENTULUI și al STĂRII din extracția
structurată (Qwen față de reguli), pe etichete oarbe ale aceluiași lot de 295 de titluri.

Verifică, fără model și fără rețea:
1. `stiri_extragere_etichete2`: aceeași amprentă a lotului (a0f4fd5fe72a), 3 × 295 etichete valide pe EVENIMENT / STARE /
   ENTITATE; acordul (Fleiss κ eveniment grosier 0,948, fin 0,927, stare 0,925) și majoritatea reproduse; 0 titluri fără
   majoritate;
2. reperele pe reguli pe majoritate: `news.categorize` 216 / 295 (0,7322), starea din reguli 157 / 295 (0,5322), „mereu
   confirmat” 0,5729; maparea GRUPA acoperă toate cele 13 clase fine și numai clasele lui `news.categorize`;
3. examenul pe rezultate sintetice: răspunsurile majorității → „trece” pe ambele câmpuri; răspunsurile regulilor →
   „nu trece” (Δ = 0); JSON invalid = greșit, nu exclus; rezultat parțial → „nedecis”;
4. pasul: fără rezultat nimic; scris o singură dată pe rezultat, rescris la rezultat nou; alt lot = ignorat; nu pune
   nicio lucrare; `stiri_minilm.pas` îl cheamă;
5. potrivirea entităților (conținere după normalizare; „necunoscut” numai cu „necunoscut”);
6. pe stație: rezultatul Qwen real al lotului (cheia 95e7a8ff7904cfb6) dă exact cifrele din jurnal (eveniment Qwen
   151 / 295 față de reguli 216 / 295, stare 162 / 295 față de 157 / 295, precizia „confirmat” 0,9048) → „nu trece” /
   „nu trece”. Numai citire.
Pe codul vechi pică la import (`stiri_extragere_ev`, `stiri_extragere_etichete2` lipsesc).
"""
import hashlib
import json
import shutil
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT))

from pariuai import stiri_extragere_ev as V  # noqa: E402  (pe codul vechi: ImportError)
from pariuai import stiri_extragere_etichete2 as E2  # noqa: E402
from pariuai import stiri_extragere as X  # noqa: E402
from pariuai import news  # noqa: E402

PASSED = []
AMP = "a0f4fd5fe72a"
COD_EV = {v: k for k, v in E2.EV_COD.items()}
COD_ST = {v: k for k, v in E2.ST_COD.items()}
CHEIE_STATIE = "95e7a8ff7904cfb6"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def test_etichete_si_acord():
    et = V.etichete()
    assert et is not None
    tit, pe = et
    assert len(tit) == 295 and X.amprenta(tit) == AMP == E2.AMPRENTA
    assert sorted(pe) == ["1", "2", "3"]
    for k, (ev, st, ent) in pe.items():
        assert set(ev) <= set(E2.EV_COD.values()) and set(st) <= set(E2.ST_COD.values()), k
        assert len(ent) == 295 and all(isinstance(x, str) and x for x in ent), k
    ex = V.examen({}, et)
    a = ex["acord"]
    assert (a["eveniment_grosier_fleiss"], a["eveniment_fin_fleiss"], a["stare_fleiss"]) == (0.948, 0.927, 0.925), a
    assert a["fara_majoritate"] == {"eveniment_grosier": 0, "eveniment_fin": 0, "stare": 0}
    assert a["majoritate_stare"] == {"confirmat": 169, "necunoscut": 76, "anuntat": 50}, a["majoritate_stare"]
    assert a["majoritate_eveniment"]["altele"] == 199 and a["majoritate_eveniment"]["reglementare"] == 23
    assert ex["stare"] == "fara_iesire_qwen" and ex["verdict"] == {"eveniment": "nedecis", "stare": "nedecis"}
    ok("etichetele: 3 × 295 pe EVENIMENT / STARE / ENTITATE, lotul a0f4fd5fe72a; Fleiss κ 0,948 / 0,927 / 0,925; "
       "majoritatea pe toate 295")


def test_reperele_pe_reguli():
    assert set(V.GRUPA) == set(E2.EV_COD.values())
    assert set(V.GRUPA.values()) == {c for c, _ in news.CATEGORII} | {"altele"}
    ex = V.examen({})
    r = ex["reguli"]
    assert (r["eveniment"]["corect"], r["eveniment"]["n"], r["eveniment"]["acuratete"]) == (216, 295, 0.7322), r
    assert (r["stare"]["corect"], r["stare"]["acuratete"]) == (157, 0.5322), r["stare"]
    assert r["stare_mereu_confirmat"] == 0.5729
    assert V.reguli_ev("Exchange drained of $12M in exploit") == "hack"
    assert V.reguli_st("Correction: Company X did not file") == "k"
    assert V.reguli_st("SEC could approve Solana ETF next week") == "a"
    ok("reperele: news.categorize 216 / 295 (0,7322), starea din reguli 157 / 295, „mereu confirmat” 0,5729; GRUPA = "
       "taxonomia aplicației")


def _rezultat(tit, ev_fin, st, stare="gata", stricat=()):
    return {"amprenta_lot": AMP, "stare": stare, "versiune_script": "stiri-extr-1",
            "rezultate": [{"id": i, "json_ok": j not in stricat, "dovada_ok": True, "entitate_ok": True,
                           "entitate": "necunoscut", "eveniment": COD_EV[e], "stare": COD_ST[s], "tip": "fapt",
                           "decizie": "niciuna"}
                          for j, ((i, _), e, s) in enumerate(zip(tit, ev_fin, st))]}


def _majoritati(pe):
    k3 = sorted(pe)
    evf = V.majoritate([pe[k][0] for k in k3])
    st = V.majoritate([pe[k][1] for k in k3])
    return evf, st


def test_examenul():
    tit, pe = V.etichete()
    evf, st = _majoritati(pe)
    ex = V.examen(_rezultat(tit, evf, st))
    assert ex["verdict"] == {"eveniment": "trece", "stare": "trece"}, ex["verdict"]
    assert ex["qwen"]["eveniment"]["acuratete"] == 1.0 and ex["qwen"]["stare"]["acuratete"] == 1.0
    assert ex["qwen_minus_reguli"]["eveniment"]["ic95"][0] > 0 and ex["precizie_confirmat"]["qwen"] == 1.0
    assert ex["prereg"]["eveniment"]["trece_daca"]["e1"].startswith("acuratețea lui Qwen")
    # răspunsurile regulilor (în clase fine echivalente) → Δ = 0 → nu trece
    inv = {"listare": "L", "reglementare": "R", "etf_institutional": "E", "hack": "H", "rezultate": "Z",
           "parteneriat": "T", "lansare": "N", "macro": "M", "altele": "A"}
    rev = [inv[V.reguli_ev(t)] for _, t in tit]
    rst = [V.reguli_st(t) for _, t in tit]
    ex = V.examen(_rezultat(tit, rev, rst))
    assert ex["verdict"] == {"eveniment": "nu trece", "stare": "nu trece"}, ex["verdict"]
    assert ex["qwen_minus_reguli"]["eveniment"]["delta"] == 0 and not ex["criterii"]["eveniment"]["e2"]
    assert ex["qwen"]["eveniment"]["corect"] == 216 and ex["qwen"]["stare"]["corect"] == 157
    # JSON invalid = greșit (nu exclus din numitor)
    ex = V.examen(_rezultat(tit, evf, st, stricat=set(range(30))))
    assert ex["qwen"]["eveniment"]["n"] == 295 and ex["qwen"]["eveniment"]["corect"] == 265
    assert ex["qwen"]["json_valid"] == round(265 / 295, 4)
    # parțial → nedecis
    ex = V.examen(_rezultat(tit, evf, st, stare="partial"))
    assert ex["verdict"]["eveniment"].startswith("nedecis") and ex["stare"] == "partial"
    ok("examenul: majoritatea → „trece” / „trece”; regulile → „nu trece” (Δ = 0); JSON invalid numărat greșit; "
       "parțial → „nedecis”")


def test_pasul():
    tmp = Path(tempfile.mkdtemp(prefix="stiri37_"))
    try:
        rad, rap = tmp / "AITrading_lucru", tmp / "AITrading" / "rapoarte"
        rad.mkdir(parents=True)
        rap.mkdir(parents=True)
        assert V.pas(None, rad, None)["stare"] == "nu_e_baza_aplicatiei"
        assert V.pas(None, rad, rap, 100.0) == {"stare": "fara_rezultat_qwen"}
        assert not (rap / V.EXAMEN_NUME).exists()
        tit, pe = V.etichete()
        evf, st = _majoritati(pe)
        alt = _rezultat(tit, evf, st)
        alt["amprenta_lot"] = "altlot000000"
        (rap / V.REZULTAT_NUME).write_text(json.dumps(alt), encoding="utf-8")
        assert V.pas(None, rad, rap, 150.0) == {"stare": "fara_rezultat_qwen"}
        (rap / V.REZULTAT_NUME).write_text(json.dumps(_rezultat(tit, evf, st)), encoding="utf-8")
        r = V.pas(None, rad, rap, 200.0)
        assert r == {"stare": "examen_scris", "verdict": {"eveniment": "trece", "stare": "trece"}}, r
        t = (rap / V.EXAMEN_NUME).stat().st_mtime_ns
        assert V.pas(None, rad, rap, 300.0)["stare"] == "examen_gata"
        assert (rap / V.EXAMEN_NUME).stat().st_mtime_ns == t
        # rezultat nou (aceeași lungime) → examen nou
        rst = [V.reguli_st(x) for _, x in tit]
        (rap / V.REZULTAT_NUME).write_text(json.dumps(_rezultat(tit, evf, rst)), encoding="utf-8")
        r = V.pas(None, rad, rap, 400.0)
        assert r == {"stare": "examen_scris", "verdict": {"eveniment": "trece", "stare": "nu trece"}}, r
        assert not (rad / "lucrari").exists() and not (rad / "modele").exists()
        # stiri_minilm.pas îl cheamă
        from pariuai import stiri_minilm as M
        st2 = M.pas(rad=rad, rapoarte=rap, acum=900.0, fortat=True)
        assert st2.get("extragere_ev", {}).get("stare") == "examen_gata", st2.get("extragere_ev")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok("pasul: fără rezultat / alt lot nimic; scris o dată pe rezultat, rescris la rezultat nou; nicio lucrare; "
       "chemat din stiri_minilm.pas")


def test_entitatea():
    p = V.potrivire_ent
    assert p("SEC", "the SEC") and p("Tesla", "Tesla’s") and p("Jack Dorsey’s Block", "Block")
    assert p("necunoscut", "necunoscut") and not p("necunoscut", "Bitcoin") and not p("", "Bitcoin")
    assert not p("Nvidia", "Broadcom")
    ok("entitatea: conținere după normalizare; „necunoscut” numai cu „necunoscut”")


def test_rezultatul_de_pe_statie():
    f = ROOT / "rapoarte" / V.REZULTAT_NUME
    if not f.exists():
        ok("rezultatul de pe stație: fișierul lipsește aici (verificare sărită)")
        return
    rez = json.loads(f.read_text(encoding="utf-8"))
    cheie = hashlib.sha256(json.dumps(rez.get("rezultate"), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    if rez.get("amprenta_lot") != AMP or rez.get("stare") != "gata" or cheie != CHEIE_STATIE:
        ok(f"rezultatul de pe stație: alt rezultat ({cheie}), verificare sărită")
        return
    ex = V.examen(rez)
    q, r = ex["qwen"], ex["reguli"]
    assert (q["eveniment"]["corect"], r["eveniment"]["corect"]) == (151, 216), (q["eveniment"], r["eveniment"])
    assert (q["stare"]["corect"], r["stare"]["corect"]) == (162, 157)
    assert ex["precizie_confirmat"]["qwen"] == 0.9048 and ex["precizie_confirmat"]["reguli"] == 0.6276
    assert ex["verdict"] == {"eveniment": "nu trece", "stare": "nu trece"}
    assert ex["criterii"]["stare"] == {"s1": False, "s2": False, "s3": True}
    ok("rezultatul de pe stație (95e7a8ff7904cfb6): eveniment Qwen 151 / reguli 216, stare 162 / 157, precizia "
       "„confirmat” 0,9048 / 0,6276 → „nu trece” / „nu trece”")


if __name__ == "__main__":
    test_etichete_si_acord()
    test_reperele_pe_reguli()
    test_examenul()
    test_pasul()
    test_entitatea()
    test_rezultatul_de_pe_statie()
    print(f"\nTOATE TESTELE AU TRECUT ({len(PASSED)}/6)")
