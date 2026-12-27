"""25.12.2026. Supraveghetorul ține la un loc codul și fișierele de date din pachet (parametri înghețați, modele, protocoale, amprentele lor): sunt în
amprentă, în copii și în întoarcere. O versiune salvată înainte de asta, fără ele, nu le șterge. Pe un dosar mic, apoi pe lista adevărată a aplicației."""
import importlib.util
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
T = Path(tempfile.mkdtemp(prefix="supr_date_"))
for _k in ("EWT_TESTE_DEODATA", "PARIUAI_DATA"):
    os.environ.pop(_k, None)
n = 0


def ok(c, m, *valori):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in valori)
    n += 1
    print("ok:", m)


def incarca(radacina):
    s = importlib.util.spec_from_file_location("run_" + radacina.name, radacina / "run.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


BAZA = {"requirements.txt": "nimic\n", "pariuai/__init__.py": "", "pariuai/cont/regula.py": "PRAG = 1\n", "pariuai/cont/protocol.json": '{"prag": 1}', "pariuai/cont/protocol.sha256": "amprenta 1",
        "pariuai/cont/surse/model.json": "[1, 2]", "pariuai/static/index.html": "<p>1", "pariuai/static/istoric.json": "[1]", "tests/test_a.py": "", "tests/date_a.json": "[1]", "tests/date_b/proba.npz": "1",
        "date/setari.json": "{}", "pariuai/cont/note.txt": "nu e citit de cod"}


def aplicatie(nume, fisiere=BAZA):
    r = T / nume
    for f, t in fisiere.items():
        (r / f).parent.mkdir(parents=True, exist_ok=True)
        (r / f).write_text(t, encoding="utf-8")
    shutil.copy(APP / "run.py", r / "run.py")
    m = incarca(r)
    return r, m, m.Supervisor(8797, False)


def cuprins(r):
    return {str(f.relative_to(r)).replace("\\", "/"): f.read_text(encoding="utf-8") for d in ("pariuai", "tests") for f in (r / d).rglob("*") if f.is_file() and "__pycache__" not in f.parts}


try:
    # ---------- amprenta ----------
    r, m, sup = aplicatie("a")
    L = [str(f.relative_to(r)).replace("\\", "/") for f in m._files()]
    ok(len(L) == len(set(L)) and set(L) == set(BAZA) - {"date/setari.json", "pariuai/cont/note.txt"} | {"run.py"}, "fiecare fișier o singură dată; baza de date și notele rămân afară", sorted(L))
    h = m.code_hash()
    for f in ("pariuai/cont/protocol.json", "pariuai/cont/protocol.sha256", "pariuai/cont/surse/model.json", "tests/date_a.json", "tests/date_b/proba.npz"):
        (r / f).write_text("altceva", encoding="utf-8")
        ok(m.code_hash() != h, f"amprenta vede o schimbare în {f}")
        (r / f).write_text(BAZA[f], encoding="utf-8")
    for f in ("date/setari.json", "pariuai/cont/note.txt"):
        (r / f).write_text("altceva", encoding="utf-8")
    ok(m.code_hash() == h, "și nu vede altceva")

    # ---------- copie și întoarcere ----------
    sup.backup("A")
    inainte = cuprins(r)
    for f, t in {"pariuai/cont/regula.py": "PRAG = 2\n", "pariuai/cont/protocol.json": '{"prag": 2}', "pariuai/cont/protocol.sha256": "amprenta 2", "pariuai/cont/nou.json": "{}", "pariuai/nou/__init__.py": "",
                 "pariuai/nou/parametri.json": "{}", "tests/date_a.json": "[2]", "tests/date_nou/x.txt": "x"}.items():
        (r / f).parent.mkdir(parents=True, exist_ok=True)
        (r / f).write_text(t, encoding="utf-8")
    (r / "pariuai/cont/surse/model.json").unlink()
    ok(sup.restore("A") and cuprins(r) == inainte and m.code_hash() == h, "întoarcerea readuce parametrii vechi, îi reface pe cei șterși și îi scoate pe cei nou apăruți", cuprins(r))

    # o actualizare respinsă de teste, cap-coadă
    sup.state.update(versiune_buna="A", cerinte=m.req_hash())
    m.TESTE = []
    (r / "tests/test_a.py").write_text("import json, pathlib, sys\nsys.exit(json.loads((pathlib.Path(__file__).parents[1] / 'pariuai/cont/protocol.json').read_text())['prag'] - 1)\n", encoding="utf-8")
    (r / "pariuai/cont/protocol.json").write_text('{"prag": 2}', encoding="utf-8")
    nou = m.code_hash()
    sup.apply_update(nou)
    ok(nou != h and cuprins(r) == inainte and sup.state["cod"] == h and "respinsă" in sup.state["evenimente"][0]["msg"], "o actualizare numai de parametri trece prin teste; respinsă, parametrii se întorc", sup.state["evenimente"][:2])

    # ---------- versiunile salvate înainte, fără fișierele de date ----------
    r, m, sup = aplicatie("b")
    for f in BAZA:
        if f.endswith(".py") or f.startswith("pariuai/static/") or f == "requirements.txt":
            (r / ".versiuni/veche" / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(r / f, r / ".versiuni/veche" / f)
    shutil.copy2(r / "run.py", r / ".versiuni/veche/run.py")
    inainte = cuprins(r)
    (r / "pariuai/cont/regula.py").write_text("PRAG = 2\n", encoding="utf-8")
    (r / "pariuai/modul_nou.py").write_text("x = 1\n", encoding="utf-8")
    (r / "pariuai/static/nou.json").write_text("{}", encoding="utf-8")
    ok(sup.restore("veche") and cuprins(r) == inainte, "o versiune veche, fără parametri în ea: codul se întoarce, parametrii de pe disc rămân neatinși", cuprins(r))

    # prima pornire a supraveghetorului nou: codul de pe disc e bun și se salvează cu tot cu parametri
    class Gata(Exception):
        pass

    def opreste(browser):
        raise Gata
    sup.start_child = opreste
    sup.state["cod"] = "amprenta-veche"
    try:
        sup.loop()
    except Gata:
        pass
    v = r / ".versiuni" / sup.state["versiune_buna"]
    ok(sup.state["cod"] == m.code_hash() and v.name.endswith(sup.state["cod"]) and (v / "pariuai/cont/protocol.json").is_file() and (v / "tests/date_b/proba.npz").is_file(),
       "la prima pornire: codul de pe disc devine versiunea bună, salvată cu parametri, fără teste", sup.state)

    # ---------- aplicația adevărată ----------
    m = incarca(APP)
    L = [f.relative_to(APP).as_posix() for f in m._files()]
    pe_disc = [f.relative_to(APP).as_posix() for f in (APP / "pariuai").rglob("*.json")]
    ok(len(L) == len(set(L)) and pe_disc and set(pe_disc) <= set(L), f"aplicația: toate cele {len(pe_disc)} fișiere JSON din pachet sunt în copie, o singură dată", sorted(set(pe_disc) - set(L)))
    from importlib import import_module
    sys.path.insert(0, str(APP))
    for modul in ("pariuai.cont_ai", "pariuai.model_zilnic"):
        M = import_module(modul)
        lipsa = [f for f in M.INGHETATE if (M.DOSAR / f).resolve().relative_to(APP.resolve()).as_posix() not in L]
        ok(not lipsa and (M.DOSAR / "amprenta.json").relative_to(APP).as_posix() in L, f"{modul}: tot ce intră în amprenta înghețată e în copie, împreună cu amprenta", lipsa)
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(T, ignore_errors=True)
