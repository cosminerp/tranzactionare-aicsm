"""24.12.2026. Supraveghetorul rulează fișierele de test mai multe deodată, fără să schimbe regula: toate trec sau versiunea se dă înapoi.
Pe un dosar mic, cu fișiere de test inventate, calea nouă și calea veche (pe rând) dau același verdict și rulează aceleași fișiere."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

APP = Path(__file__).resolve().parent.parent
T = Path(tempfile.mkdtemp(prefix="supr_"))
# Testul poate fi rulat chiar de supraveghetorul nou sau de o probă, care îi dau dosar de date și numărul de lucrători. Aplicațiile false de
# mai jos trebuie să le primească numai de la supraveghetorul pe care îl verifică: cu un PARIUAI_DATA moștenit, pe rând ar scrie toate în el.
for _k in ("EWT_TESTE_DEODATA", "PARIUAI_DATA"):
    os.environ.pop(_k, None)
n, IESIRI = 0, []


def ok(c, m, *valori):
    """La eșec: valorile comparate și tot ce au scris testele false care au picat (supraveghetorul păstrează numai ultimele 3 rânduri)."""
    global n
    if not c:
        print("NU:", m, *(f"\n  valoare: {x!r}" for x in valori), *(f"\n  a picat {x}" for x in IESIRI[-6:]), file=sys.stderr, flush=True)
    assert c, m + " | " + " | ".join(repr(x)[:120] for x in valori)
    n += 1
    print("ok:", m)


class Subproces:
    """`subprocess`, dar ține minte ieșirea întreagă a testelor false care pică."""
    def __getattr__(self, k):
        return getattr(subprocess, k)

    @staticmethod
    def run(a, **k):
        r = subprocess.run(a, **k)
        if r.returncode:
            IESIRI.append(f"{a} cod {r.returncode}, PARIUAI_DATA={(k.get('env') or {}).get('PARIUAI_DATA')}: {(r.stdout or '') + (r.stderr or '')}")
        return r


JURNAL = """import os, pathlib, sys, tempfile, time
J = pathlib.Path(__file__).resolve().parents[1] / "jurnal"
(J / f"{pathlib.Path(__file__).name}.{os.getpid()}_{time.time_ns()}").write_text(os.environ.get("PARIUAI_DATA", "-") + "|" + tempfile.gettempdir())
"""
TRECE = JURNAL + "time.sleep(.15)\n"
PICA = JURNAL + "print('un rând'); print('motivul picării'); sys.exit(1)\n"
# scrie în dosarul de date, sub același nume ca toate celelalte; ar pica dacă ar găsi fișierul altuia
IZOLAT = JURNAL + """d = pathlib.Path(os.environ.get("PARIUAI_DATA", tempfile.mkdtemp())); d.mkdir(parents=True, exist_ok=True)
with open(d / "memorie.db", "x") as f: f.write("al meu")
time.sleep(.2); assert (d / "memorie.db").read_text() == "al meu" and len(list(d.iterdir())) == 1
"""
# are nevoie de calculator numai pentru el: pică dacă rulează alături de altul, trece singur
SINGURATIC = JURNAL + """L = J.parent / "ocupat"
try: os.close(os.open(L, os.O_CREAT | os.O_EXCL))
except FileExistsError: sys.exit(3)
time.sleep(1.2)
for _ in range(50):
    try: os.unlink(L); break
    except OSError: time.sleep(.1)
"""


def dosar(nume, teste, baza):
    r = T / nume
    (r / "tests").mkdir(parents=True); (r / "jurnal").mkdir()
    shutil.copy(APP / "run.py", r / "run.py")
    for t, cod in teste.items():
        (r / "tests" / t).write_text(cod, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("run_" + nume, r / "run.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.ROOT, m.VERS, m.DATA, m.TESTE, m.subprocess = r, r / ".versiuni", r / "date", baza, Subproces()
    return m, m.Supervisor(8798, False), r


def rulate(r):
    return sorted(f.name.rsplit(".", 1)[0] for f in (r / "jurnal").iterdir())


def ambele(nume, teste, baza=("test_a.py",)):
    """(verdictul pe rând, verdictul deodată, fișierele rulate pe rând, fișierele rulate deodată, supraveghetorul nou)"""
    out = []
    for k, lucratori in (("rand", "1"), ("deodata", "4")):
        m, sv, r = dosar(f"{nume}_{k}", teste, list(baza))
        with patch.dict(os.environ, EWT_TESTE_DEODATA=lucratori):
            out.append((sv.run_tests(), rulate(r), sv, m))
    return out


multe = {f"test_{c}.py": TRECE for c in "abcdefghij"} | {f"test_izolat{i}.py": IZOLAT for i in range(6)} | {"ajutor.py": "raise SystemExit('nu e test')"}
v, d = ambele("trec", multe)
ok(v[0] == d[0] == (True, ""), "toate trec: același verdict", v[:2], d[:2])
ok(v[1] == d[1] == sorted(t for t in multe if t.startswith("test_")) and len(d[1]) == 16, "aceleași 16 fișiere, fiecare rulat exact o dată", v[1], d[1])
ok(d[2].state["teste"]["fisiere"] == 16 and d[2].state["teste"]["singure"] == 1 and v[2].state["teste"]["singure"] == 16,
   "jurnalul spune câte fișiere au rulat și câte singure (suita de bază)", v[2].state.get("teste"), d[2].state.get("teste"))
urme = [f.read_text().split("|") for f in (d[3].ROOT / "jurnal").iterdir() if not f.name.startswith("test_a.py")]
ok(len({u[0] for u in urme}) == len({u[1] for u in urme}) == 15, "fiecare fișier are dosarul lui de date și de fișiere temporare", urme)
# în Windows antivirusul poate ține deschis un fișier abia scris: un dosar rămas din când în când nu e o greșeală
ok(sum(Path(u[1]).exists() for u in urme) <= (3 if os.name == "nt" else 0), "dosarele temporare sunt șterse la final", [u[1] for u in urme if Path(u[1]).exists()])

v, d = ambele("pica", dict(multe, **{"test_e.py": PICA}))
ok(v[0] == d[0] and d[0][0] is False and d[0][1] == "test_e.py: un rând | motivul picării", f"un fișier pică: aceeași respingere, același mesaj ({d[0][1]})", v[:2], d[:2])
ok(d[1].count("test_e.py") == 2 and all(d[1].count(t) == 1 for t in multe if t.startswith("test_") and t != "test_e.py"), "cel picat a mai fost rulat o dată singur înainte de verdict", d[1])

v, d = ambele("baza", dict(multe, **{"test_a.py": PICA}))
ok(v[0] == d[0] and v[1] == d[1] == ["test_a.py"], "o suită de bază pică: respingere imediată, restul nu mai pornesc", v[:2], d[:2])

v, d = ambele("singuratic", {"test_a.py": TRECE, **{f"test_s{i}.py": SINGURATIC for i in range(4)}})
ok(v[0] == d[0] == (True, "") and d[2].state["teste"]["singure"] >= 2, "un test care nu suportă vecini trece la rularea singură: versiunea nu e respinsă degeaba", v[:2], d[:2], d[2].state.get("teste"))

m, sv, r = dosar("stricat", dict(multe, **{"test_j.py": PICA}), ["test_a.py"])
mesaje = []
sv.log = lambda msg, phone=False: mesaje.append(msg)
with patch.object(m.Supervisor, "_deodata", side_effect=OSError("fără loc pe disc")), patch.dict(os.environ, EWT_TESTE_DEODATA="4"):
    ok(sv.run_tests() == (False, "test_j.py: un rând | motivul picării") and "pe rând" in mesaje[0], "rularea deodată nu merge: cade pe cea veche, cu același verdict")
m, sv, r = dosar("mincinos", dict(multe, **{"test_j.py": PICA}), ["test_a.py"])
with patch.object(m.Supervisor, "_deodata", return_value=set()), patch.dict(os.environ, EWT_TESTE_DEODATA="4"):
    ok(sv.run_tests()[0] is False, "un fișier fără rezultat nu trece niciodată drept trecut")

m, sv, r = dosar("reguli", multe, ["test_a.py"])
nuclee = {}
for k in (1, 2, 4, 12, 32):
    with patch.object(m.os, "cpu_count", return_value=k):
        nuclee[k] = sv.lucratori_teste()
ok(nuclee == {1: 1, 2: 1, 4: 2, 12: 8, 32: 8}, f"câte rulează deodată, după firele procesorului: {nuclee}")
# deodată cu altele, un fișier lung are de trei ori mai mult timp: tăiat la 30 de minute, era rulat a doua oară singur și instalarea ținea cu o jumătate de oră mai mult
limite = []
with patch.object(m.subprocess, "run", side_effect=lambda *a, **k: limite.append(k["timeout"]) or (_ for _ in ()).throw(m.subprocess.TimeoutExpired("x", k["timeout"]))):
    singur = sv.un_test("test_a.py")
    deodata = sv.un_test("test_a.py", m.Path(tempfile.mkdtemp()) / "d")
ok(limite == [1800, 5400] and singur[0] is False and "30 de minute" in singur[1] and "90 de minute" in deodata[1], "limita de timp: singur 30 de minute, deodată 90", (limite, singur, deodata))
(r / "TESTE_PE_RAND").write_text("")
ok(sv.lucratori_teste() == 1, "fișierul TESTE_PE_RAND readuce rularea pe rând")
aici = sorted(p.name for p in (APP / "tests").glob("test_*.py"))
spec = importlib.util.spec_from_file_location("run_real", APP / "run.py")
real = importlib.util.module_from_spec(spec); spec.loader.exec_module(real)
sv.lista_teste = real.Supervisor.lista_teste.__get__(sv)
lista = real.Supervisor.lista_teste(sv)
ok(lista[:len(real.TESTE)] == real.TESTE and sorted(lista) == aici and len(set(lista)) == len(lista), f"lista aplicației: toate cele {len(lista)} de fișiere, suitele de bază întâi")
shutil.rmtree(T, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
