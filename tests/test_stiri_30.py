import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Culoarul Știri, rularea 34 (11.12.2026): examenul MiniLM pe lotul etichetat (M2 / mandatul 07 §2.1 și §5).

Verifică, fără model și fără rețea:
1. lotul exportat pentru lucrare: 205 perechi reale + 24 sintetice, titluri unice, amprentă stabilă;
2. scriptul lucrării: se compilează, lucrează numai din cache (HF_HUB_OFFLINE), nu descarcă nimic;
3. lucrarea: fără `env_text` nu se pune nimic; cu el se pune O singură lucrare validă pentru executant, fără dubluri,
   iar o lucrare terminată nu se repune;
4. examenul: reperele (actual 0,861 / 0,484; stare 2 / 18 contradicții) reproduse; pragul MiniLM e ales în afara foii
   (schimbarea similarităților dintr-o parte nu-i schimbă pragul); verdictul preînregistrat;
5. pasul din aplicație: pune lucrarea → examenul se scrie când sosesc similaritățile → nu se recalculează; o bază
   temporară (teste) nu pune nicio lucrare pe stație; `news.collect` apelează pasul.
"""
import ast
import inspect
import json
import os
import shutil
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT))

from pariuai import stiri_lot as L  # noqa: E402
from pariuai import stiri_minilm as M  # noqa: E402
from pariuai.company import lucrari  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _rez(sim_real, sim_sint, amp=None):
    """Un rezultat de lucrare cu similaritățile date (funcții de rândul lotului)."""
    per = [{"cheie": f"r{r[0]}", "sim": float(sim_real(r))} for r in L.REAL]
    per += [{"cheie": f"s{i}", "sim": float(sim_sint(i, s))} for i, s in enumerate(L.SINTETIC)]
    return {"versiune": M.VERSIUNE, "amprenta_lot": amp or M.date_lot()["amprenta_lot"], "perechi": per,
            "model": M.MODEL, "revizie_gasita": M.REVIZIE, "eroare": None}


def test_lot():
    d = M.date_lot()
    reale = [p for p in d["perechi"] if p["cheie"].startswith("r")]
    sint = [p for p in d["perechi"] if p["cheie"].startswith("s")]
    assert len(reale) == len(L.REAL) == 205 and len(sint) == len(L.SINTETIC) == 24
    assert len(d["titluri"]) == len(set(d["titluri"]))
    r6 = next(r for r in L.REAL if r[0] == 6)
    p6 = next(p for p in d["perechi"] if p["cheie"] == "r6")
    assert d["titluri"][p6["a"]] == r6[3] and d["titluri"][p6["b"]] == r6[4]
    assert M.date_lot()["amprenta_lot"] == d["amprenta_lot"] and len(d["amprenta_lot"]) == 12
    assert d["model"] == "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2" and d["revizie"] == M.REVIZIE
    ok("lotul pentru lucrare: 205 reale + 24 sintetice, titluri unice, amprentă stabilă")


def test_script():
    compile(M.SCRIPT, M.SCRIPT_NUME, "exec")
    ast.parse(M.SCRIPT)
    assert 'os.environ["HF_HUB_OFFLINE"] = "1"' in M.SCRIPT
    for interzis in ("download(", "requests", "urllib", "http://", "https://", "subprocess"):
        assert interzis not in M.SCRIPT, interzis
    assert "stiri_minilm_lot.json" in M.SCRIPT and "AITRADING_PROIECT" in M.SCRIPT
    ok("scriptul lucrării: se compilează, numai din cache, fără rețea")


def test_lucrare():
    tmp = Path(tempfile.mkdtemp(prefix="stiri30_"))
    try:
        rad, rap = tmp / "AITrading_lucru", tmp / "rapoarte"
        st = M.pune_lucrarea(rad, rap, acum=1000.0)
        assert st["stare"] == "fara_mediu_text"
        assert not (rad / "lucrari").exists() and not (rad / "modele" / M.SCRIPT_NUME).exists()
        exe = rad / "modele" / "env_text" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        st = M.pune_lucrarea(rad, rap, acum=1000.0)
        assert st == {"stare": "pus_in_coada", "id": M.LUCRARE}, st
        coada = list((rad / "lucrari" / "coada").glob("*.json"))
        assert [p.name for p in coada] == [f"{M.LUCRARE}.json"]
        job = json.loads(coada[0].read_text(encoding="utf-8"))
        assert job["python"] == "text" and job["resursa"] == "text" and job["script"] == M.SCRIPT_NUME
        cmd, motiv = lucrari.valideaza(rad, job)
        assert motiv is None and cmd[1].endswith(M.SCRIPT_NUME) and cmd[2] == M.DATE_NUME
        date = json.loads((rad / "modele" / M.DATE_NUME).read_text(encoding="utf-8"))
        assert date["amprenta_lot"] == M.date_lot()["amprenta_lot"] and len(date["perechi"]) == 229
        assert (rad / "modele" / M.SCRIPT_NUME).read_text(encoding="utf-8") == M.SCRIPT
        st = M.pune_lucrarea(rad, rap, acum=1100.0)
        assert st["stare"] == "in_coada" and len(list((rad / "lucrari" / "coada").glob("*.json"))) == 1
        g = rad / "lucrari" / "gata"
        g.mkdir(parents=True)
        os.replace(coada[0], g / coada[0].name)
        st = M.pune_lucrarea(rad, rap, acum=1200.0)
        assert st["stare"] == "terminata" and not list((rad / "lucrari" / "coada").glob("*.json"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok("lucrarea: fără env_text nimic; apoi o singură lucrare validă, fără dubluri, nerepusă după terminare")


def test_examen_repere_si_prag_in_afara_foii():
    # similaritate „perfectă”: D/C sus, A jos; sinteticele K jos (MiniLM nu le-ar uni)
    perf = _rez(lambda r: 0.9 if r[5] in "DC" else (0.5 if r[5] == "A" else 0.6), lambda i, s: 0.3 if s[2] == "K" else 0.9)
    ex = M.examen(perf)
    m = ex["metode"]
    assert m["actual"]["real"]["precizie"] == 0.861 and m["actual"]["real"]["acoperire"] == 0.484
    assert m["stare"]["sintetic"]["contradictii_unite"] == 2 and m["actual"]["sintetic"]["contradictii_unite"] == 17
    assert m["minilm_vi"]["real"]["acoperire"] == 1.0 and m["minilm_vi"]["real"]["precizie"] == 1.0
    assert m["minilm_vi+stare"]["sintetic"]["contradictii_unite"] == 0
    assert ex["bate_reperul"] is True and ex["influenta_pe_ordine"] == 0 and ex["statut"].startswith("provizoriu")
    assert ex["lot"] == {"real": 205, "sintetic": 24}
    assert sum(1 for c in ex["curba"]) == 46
    # pragul părții 0 nu depinde de similaritățile din partea 0 (validare încrucișată)
    alt = _rez(lambda r: (0.99 if (r[0] - 1) % 5 == 0 else (0.9 if r[5] in "DC" else 0.5)), lambda i, s: 0.3)
    ex2 = M.examen(alt)
    assert ex2["praguri_vi"]["0"] == ex["praguri_vi"]["0"], (ex2["praguri_vi"], ex["praguri_vi"])
    # partea 0 are acum toate perechile la 0,99 → toate unite în afara foii: erori de unire = clasele A din partea 0
    a0 = sum(1 for r in L.REAL if (r[0] - 1) % 5 == 0 and r[5] == "A")
    assert ex2["metode"]["minilm_vi"]["real"]["unite_gresit"] == a0
    # sinteticele K unite de MiniLM → stare le oprește pe cele pe care le recunoaște; peste reper → NU bate
    k_sus = _rez(lambda r: 0.9 if r[5] in "DC" else 0.5, lambda i, s: 0.95)
    ex3 = M.examen(k_sus)
    assert ex3["metode"]["minilm_vi"]["sintetic"]["contradictii_unite"] == 18
    k3 = ex3["metode"]["minilm_vi+stare"]["sintetic"]["contradictii_unite"]
    assert k3 >= 2 and ex3["bate_reperul"] is (k3 <= M.CONTRADICTII_REPER)
    # fără similarități: stare explicită, nu excepție
    assert M.examen({"perechi": [], "eroare": "x"})["stare"] == "fara_similaritati"
    ok("examenul: reperele 0,861 / 0,484 și 2 / 18 reproduse; pragul ales în afara foii; verdictul preînregistrat")


def test_pas_si_poarta():
    tmp = Path(tempfile.mkdtemp(prefix="stiri30p_"))
    try:
        rad, rap = tmp / "AITrading_lucru", tmp / "rapoarte"
        exe = rad / "modele" / "env_text" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        assert M.pas(rad=rad, rapoarte=rap, acum=10.0, fortat=True)["stare"] == "pus_in_coada"
        assert M.pas(rad=rad, rapoarte=rap, acum=11.0)["stare"] == "asteapta"       # cel mult o dată la PAS_S
        assert M.pas(rad=rad, rapoarte=rap, acum=500.0)["stare"] == "in_coada"
        rap.mkdir(parents=True, exist_ok=True)
        (rap / M.REZULTAT_NUME).write_text(json.dumps(_rez(lambda r: 0.9 if r[5] in "DC" else 0.5, lambda i, s: 0.3)),
                                           encoding="utf-8")
        st = M.pas(rad=rad, rapoarte=rap, acum=1000.0, fortat=True)
        assert st["stare"] == "examen_scris", st
        ex = json.loads((rap / M.EXAMEN_NUME).read_text(encoding="utf-8"))
        assert ex["stare"] == "calculat" and ex["versiune"] == M.VERSIUNE
        t = (rap / M.EXAMEN_NUME).stat().st_mtime_ns
        assert M.pas(rad=rad, rapoarte=rap, acum=2000.0, fortat=True)["stare"] == "examen_gata"
        assert (rap / M.EXAMEN_NUME).stat().st_mtime_ns == t
        # un rezultat pentru alt lot nu e folosit
        (rap / M.REZULTAT_NUME).write_text(json.dumps(_rez(lambda r: 0.9, lambda i, s: 0.9, amp="altlot00000")),
                                           encoding="utf-8")
        assert M.pas(rad=rad, rapoarte=rap, acum=3000.0, fortat=True)["stare"] == "in_coada"
        # poarta: o bază temporară (ca în teste) nu e baza aplicației → nicio lucrare pe stație
        falsa = types.SimpleNamespace(path=tmp / "date" / "memorie.db")
        assert M.dosare(falsa) == (None, None)
        assert M.pas(falsa, fortat=True)["stare"] == "nu_e_baza_aplicatiei"
        reala = types.SimpleNamespace(path=ROOT / "date" / "memorie.db")
        r, p = M.dosare(reala)
        assert r == lucrari.radacina() and p == ROOT / "rapoarte"
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    from pariuai.news import NewsBrain
    assert "stiri_minilm.pas(self.store)" in inspect.getsource(NewsBrain.collect)
    ok("pasul: lucrare → examen scris o dată; alt lot ignorat; baza temporară nu atinge stația; legat în news.collect")


if __name__ == "__main__":
    test_lot()
    test_script()
    test_lucrare()
    test_examen_repere_si_prag_in_afara_foii()
    test_pas_si_poarta()
    print(f"\nTOATE TESTELE AU TRECUT ({len(PASSED)}/5)")
