"""Verifică repornire.py pe Linux, cu o aplicație falsă pornită de `run.py` cel adevărat și cu executantul de lucrări cel adevărat.
  python3 test_repornire.py <dosarul aplicației> <dosarul aplicației dinaintea schimbării supraveghetorului>
Ca în Windows: python din .venv e un lansator care pornește interpretorul adevărat (două procese cu aceeași linie de comandă, al doilea moare
odată cu primul), supraveghetorul are în linia de comandă numai „run.py”, iar scriptul e pornit de executantul din copilul care va fi oprit.
Ce nu se poate verifica aici: PowerShell, steagurile de creare a proceselor, fereastra cmd și registrul; pentru ele se verifică textele trimise."""
import importlib.util
import json
import ntpath
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

AICI = Path(__file__).resolve().parent
APP = Path(sys.argv[1] if len(sys.argv) > 1 else AICI.parent / "final").resolve()
VECHE = Path(sys.argv[2] if len(sys.argv) > 2 else AICI.parent / "copie").resolve()       # supraveghetorul care nu ține și fișierele JSON
T = Path(tempfile.mkdtemp(prefix="arh_rep_"))
n, pornite = 0, []


def ok(c, m):
    global n
    assert c, m
    n += 1
    print("ok:", m, flush=True)


def incarca():
    s = importlib.util.spec_from_file_location("repornire", AICI / "repornire.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def pana(f, sec, ce):
    t = time.time()
    while time.time() - t < sec:
        try:
            v = f()
            if v:
                return v
        except (OSError, ValueError, KeyError):
            pass
        time.sleep(.1)
    raise AssertionError("a expirat așteptarea: " + ce)


LANSATOR = r"""
#include <limits.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int n, char **v) {
  char eu[PATH_MAX], d[PATH_MAX]; ssize_t k = readlink("/proc/self/exe", eu, sizeof eu - 1); eu[k] = 0;
  strcpy(d, eu); *strrchr(d, '/') = 0; strcat(d, "/../extra");
  setenv("PYTHONPATH", d, 1); setenv("LANSATOR", eu, 1);
  pid_t p = fork();
  if (!p) { prctl(PR_SET_PDEATHSIG, SIGKILL); v[0] = PY; execv(PY, v); _exit(127); }
  int st; waitpid(p, &st, 0); return WIFEXITED(st) ? WEXITSTATUS(st) : 1;
}"""
UVICORN = '''
import json, os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
class H(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200); self.end_headers(); self.wfile.write(json.dumps({"mesaje": []}).encode())
    def log_message(self, *a): pass
def run(app, host, port, log_level):
    m = Path(__file__).parents[2] / "date" / "mut"          # câte porniri de acum înainte nu răspund
    k = int(m.read_text()) if m.exists() else 0
    if k > 0:
        m.write_text(str(k - 1)); time.sleep(3600)
    ThreadingHTTPServer((host, port), H).serve_forever()
'''
MOTOR = f'''
import importlib.util, json, os, threading, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]
s = importlib.util.spec_from_file_location("lucrari", {str(APP / "pariuai/company/lucrari.py")!r}); L = importlib.util.module_from_spec(s); s.loader.exec_module(L)
L.REZERVA_GB = 0
class Engine:
    def start(self):
        (R / "date" / f"mediu_{{os.getpid()}}.json").write_text(json.dumps(dict(os.environ)))
        def b():
            while True:                                  # un .cod creat, dar încă gol, ar fi citit „-1” (aici se verifică de 200 de ori mai des ca în aplicație)
                if all(f.stat().st_size for f in (R.parent / "lucru/lucrari/in_lucru").glob("*.cod")): L.pas(R.parent / "lucru")
                time.sleep(.3)
        threading.Thread(target=b, daemon=True).start()
'''


def cu_pauze_scurte(app):
    s = (app / "run.py").read_text(encoding="utf-8")
    for a, z in (("time.sleep(15)", "time.sleep(.3)"), ("time.time() - seen_at >= 15", "time.time() - seen_at >= 1"), ("time.time() + 600", "time.time() + 3")):
        assert s.count(a) == 1, a
        s = s.replace(a, z)
    return s


def aplicatie(nume, app=APP):
    """Dosarul unei aplicații false: `run.py` cel adevărat (numai cu pauze scurte), motor și pagină false."""
    b = T / nume
    r, v = b / "AITrading", b / "AITrading" / ".venv"
    for d in (r / "pariuai" / "static", r / "tests", v / "bin", v / "extra", b / "lucru" / "modele", b / "lucru" / "lucrari" / "coada"):
        d.mkdir(parents=True)
    (r / "run.py").write_text(cu_pauze_scurte(app), encoding="utf-8")
    (r / "requirements.txt").write_text("nimic\n")
    (r / "pariuai" / "__init__.py").write_text("")
    (r / "pariuai" / "engine.py").write_text(MOTOR, encoding="utf-8")
    (r / "pariuai" / "web.py").write_text("def create_app(e): return None\n")
    (r / "tests" / "test_a.py").write_text("import time; time.sleep(1.5)\n")
    (v / "extra" / "uvicorn.py").write_text(UVICORN, encoding="utf-8")
    (v / "extra" / "sitecustomize.py").write_text("import os, sys\nsys.executable = os.environ.get('LANSATOR', sys.executable)\n")
    c = T / "lansator.c"
    c.write_text(LANSATOR)
    subprocess.run(["gcc", "-O1", f'-DPY="{os.path.realpath(sys.executable)}"', "-o", str(v / "bin" / "python"), str(c)], check=True)
    # scriptul livrat, fără oprirea din jurul deciziei P+V (altfel testul ar aștepta la anumite ore)
    s = (AICI / "repornire.py").read_text(encoding="utf-8")
    assert s.count("18000, 900, 17000") == 1
    (b / "lucru" / "modele" / "repornire.py").write_text(s.replace("18000, 900, 17000", "18000, 0, 18000"), encoding="utf-8")
    (b / "lucru" / "modele" / "mediu.py").write_text(f"import json, os\nopen({str(b / 'mediu_lucrare.json')!r}, 'w').write(json.dumps(dict(os.environ)))\n")
    (b / "lucru/lucrari/coada/mediu.json").write_text(json.dumps({"script": "mediu.py", "python": "sistem", "timeout_min": 1}))
    with socket.socket() as q:
        q.bind(("127.0.0.1", 0))
        port = q.getsockname()[1]
    # ca Porneste.bat: supraveghetorul e pornit cu cale relativă dintr-o fereastră care rămâne deschisă după el
    pornite.append(subprocess.Popen(["bash", "-c", f"cd '{r}'; .venv/bin/python run.py --fara-browser --port {port}; sleep 900; : Porneste.bat"],
                                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))
    pana(lambda: M.raspunde(port)[0], 30, "prima pornire")
    return b, r, port


def cere(b, r, port, *altele, nume="rep-1"):
    arg = ["--proiect", str(r), "--lucru", str(b / "lucru"), "--port", str(port), "--pas-s", ".4", "--verificare-s", "6", "--pas-verificare-s", ".5", *altele]
    (b / "lucru/lucrari/coada" / f"{nume}.json").write_text(json.dumps({"script": "repornire.py", "python": "sistem", "args": arg, "timeout_min": 10, "resursa": "repornire"}))
    return b / "lucru/lucrari/repornire.json"


def citit(f):
    return json.loads(Path(f).read_text(encoding="utf-8"))


def gata(f, sec=60):
    return pana(lambda: citit(f)["rezultat"] and citit(f), sec, f"rezultatul din {f}")


def pid_uri(r):
    A = M.aplicatia(M.procese(), r)
    return [p["pid"] for p in A["supraveghetor"]], [p["pid"] for p in A["copil"]]


def viu(pid):
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


M = incarca()
try:
    # ---------- 1. drumul întreg, cerut prin executantul de lucrări din copilul care moare ----------
    b, r, port = aplicatie("unu")
    strain = T / "altundeva"
    (strain / "tests").mkdir(parents=True)
    (strain / "run.py").write_text("import time; time.sleep(900)\n")
    (strain / "altul.py").write_text("import time; time.sleep(900)\n")
    altele = [subprocess.Popen(c, cwd=strain) for c in ([sys.executable, "run.py"], [sys.executable, str(strain / "run.py"), "--copil"], [sys.executable, "altul.py", str(r / "run.py"), "--copil"],
                                                       [sys.executable, "-c", "import time; time.sleep(900)", str(r / "run.py"), "--copil"])]
    pornite += altele
    s0, c0 = pid_uri(r)
    ok(len(s0) == 2 and len(c0) == 2, "supraveghetorul și copilul sunt recunoscuți, fiecare cu lansatorul lui")
    f = cere(b, r, port, "--proba", nume="proba")
    d = gata(f.with_name("repornire_proba.json"))
    ok(d["rezultat"] == "probă" and pid_uri(r) == (s0, c0) and len(d["as_opri"]) == 4 and d["as_opri"][0].startswith("supraveghetor") and d["piedici"] == [] and not f.exists(),
       "--proba: arată cele 4 procese și nu atinge nimic")
    f = cere(b, r, port)
    pana(lambda: f.exists(), 20, "scriptul desprins")
    d = gata(f)
    s1, c1 = pid_uri(r)
    ok(d["rezultat"] == "reușit" and len(d["incercari"]) == 1 and M.raspunde(port)[0], f"repornit din prima; aplicația a lipsit {d['oprita_s']} s")
    ok(len(d["procese_dupa"]) == 4 and len(s1) == 2 and len(c1) == 2 and not set(s0 + c0) & set(s1 + c1) and not any(map(viu, s0 + c0)), "toate cele 4 procese vechi au murit; altele 4 le-au luat locul, fără dubluri")
    ok([x.split()[0] for x in d["oprite"]][0] == "supraveghetor" and int(d["oprite"][0].split()[1]) == s0[0], "primul oprit: interpretorul supraveghetorului")
    ok(all(p.poll() is None for p in altele), "alte procese cu run.py în linia de comandă: neatinse")
    ok("Porneste.bat" in d["fereastra_veche"][0] and pornite[0].poll() is None, "fereastra veche e numai notată")
    ok([e["msg"][:7] for e in M.starea(r)["evenimente"]].count("Pornit.") == 2 and "Pornit." in d["incercari"][0]["supraveghetor"], "un singur supraveghetor nou, pornit o singură dată")
    j = pana(lambda: citit(b / "lucru/lucrari/gata/rep-1.json"), 10, "lucrarea încheiată")
    ok(j["cod"] == 0 and "Repornirea rulează singură" in " ".join(j["ultimele_randuri"]), "lucrarea s-a încheiat cu cod 0, iar scriptul a supraviețuit copilului" if j["cod"] == 0 else str(j))
    e0, e1 = (citit(next(q for p in S if (q := r / "date" / f"mediu_{p}.json").exists())) for S in (c0, c1))
    # TEMP, TMP și PIP_CACHE_DIR le pune și Porneste.bat, cu aceleași valori
    in_plus = sorted(set(e1) - set(e0) - {"TEMP", "TMP", "PIP_CACHE_DIR"})
    ok(not in_plus and "OMP_NUM_THREADS" in citit(b / "mediu_lucrare.json"), f"variabilele puse de executantul de lucrări nu ajung în aplicația nouă {in_plus or ''}")

    # ---------- 2. prima pornire nu răspunde ----------
    (r / "date" / "mut").write_text("1")
    d = gata(cere(b, r, port, nume="rep-2")) if not f.unlink() else None
    ok(d["rezultat"] == "reușit" and [x["bun"] for x in d["incercari"]] == [False, True] and list(map(len, pid_uri(r))) == [2, 2], "prima pornire nu răspunde: oprită, a doua merge, fără dubluri")
    f.unlink()
    (r / "date" / "mut").write_text("9")
    d = gata(cere(b, r, port, nume="rep-3"))
    ok(d["rezultat"] == "eșuat" and len(d["incercari"]) == 2 and "supraveghetorul mai încearcă" in d["motiv"] and list(map(len, pid_uri(r))) == [2, 2],
       "nici a doua nu răspunde: spune eșuat, cu un singur supraveghetor lăsat în lucru")

    # ---------- 3. așteptarea, cu o actualizare adevărată (teste, apoi proba) ----------
    b, r, port = aplicatie("trei")
    s0, c0 = pid_uri(r)
    (r / "pariuai" / "nou.py").write_text("x = 1\n")
    f = cere(b, r, port, nume="rep-4")
    d = gata(f)
    ev = [e["msg"] for e in M.starea(r)["evenimente"]][::-1]
    k = [next(i for i, m in enumerate(ev) if m.startswith(x)) for x in ("Cod nou", "Actualizare instalată", "Versiunea")]
    ok(d["rezultat"] == "reușit" and k == sorted(k) and [i for i, m in enumerate(ev) if m.startswith("Pornit.")][-1] > k[-1], "repornire numai după teste, instalare și proba încheiată cu bine")
    motive = " ".join(d["evenimente"])
    ok("rulează testele" in motive or "netestat" in motive, "cât rulau testele a așteptat")
    ok("proba de 10 minute" in motive, "cât a ținut proba a așteptat")
    f.unlink()
    s0 = pid_uri(r)
    (r / "tests" / "test_b.py").write_text("import sys, time; time.sleep(1); sys.exit(1)\n")
    f = cere(b, r, port, nume="rep-5")
    d = gata(f)
    ok(d["rezultat"] == "renunțat" and "respinsă" in d["motiv"] and pid_uri(r) == s0, "actualizare respinsă cât aștepta: renunță, nimic atins")
    f.unlink()

    # ---------- 3b. instalarea supraveghetorului care ține și fișierele JSON: în memorie rămâne cel vechi, cu altă regulă de amprentă ----------
    assert "_e_date" in (APP / "run.py").read_text(encoding="utf-8") and "_e_date" not in (VECHE / "run.py").read_text(encoding="utf-8")
    b2, r2, port2 = aplicatie("trecere", VECHE)
    (r2 / "pariuai" / "protocol.json").write_text("[1]")
    (r2 / "run.py").write_text(cu_pauze_scurte(APP), encoding="utf-8")
    d = gata(cere(b2, r2, port2, nume="rep-6"))
    st = M.starea(r2)
    ok(d["rezultat"] == "reușit" and any(e["msg"].startswith("Versiunea") for e in st["evenimente"]) and any("netestat" in e or "testele" in e or "proba" in e for e in d["evenimente"]),
       "după instalarea făcută de supraveghetorul vechi, repornirea nu așteaptă degeaba o amprentă pe care el nu o știe")
    coduri = M.cod_pe_disc(r2)
    v = r2 / ".versiuni" / st["versiune_buna"]
    ok(coduri[0] != coduri[1] and st["cod"] == coduri[0] and (v / "pariuai/protocol.json").read_text() == "[1]", "supraveghetorul nou pornește cu amprenta lui, iar versiunea bună are și fișierele JSON")
    d = M.piedici(r2, M.PV_START + 5000, [])
    (r2 / "pariuai" / "protocol.json").write_text("[2]")
    e = M.piedici(r2, M.PV_START + 5000, [])
    ok(d == [] and len(e) == 1 and "netestat" in e[0], f"de acum și un JSON schimbat înseamnă cod netestat {d} {e}")

    # ---------- 4. două deodată; termen depășit ----------
    st = M.starea(r)
    (r / "date/supraveghetor.json").write_text(json.dumps(dict(st, proba_pana_la=time.time() + 600)), encoding="utf-8")
    arg = [sys.executable, str(b / "lucru/modele/repornire.py"), "--proiect", str(r), "--lucru", str(b / "lucru"), "--port", str(port), "--pas-s", ".3", "--asteptare-max-min", ".1"]
    a1 = subprocess.run(arg, capture_output=True, text=True)
    a2 = subprocess.run(arg, capture_output=True, text=True)
    ok(a1.returncode == 0 and a2.returncode == 4, "a doua cerere, cât prima așteaptă: refuzată")
    d = gata(f)
    ok(d["rezultat"] == "renunțat" and "proba" in d["motiv"] and pid_uri(r) == s0, "nu s-a putut până la termen: renunță, nimic atins")

    # ---------- 5. regulile, fără procese ----------
    ora0 = M.PV_START + 7 * M.PV_CICLU
    liber = [x for x in range(0, M.PV_CICLU, 100) if not any("P+V" in m for m in M.piedici(T / "nu_exista", ora0 + x, []))]
    ok((liber[0], liber[-1]) == (900, 17000) and any("nu pot verifica" in m for m in M.piedici(T / "nu_exista", ora0 + 5000, [])), "P+V: numai între 900 și 17.000; fără supraveghetor.json nu e voie")
    ok(M.script_din(r'"C:\Py\python.exe" -X utf8 -B D:\AITrading\run.py --copil --port 8765') == (r"D:\AITrading\run.py", ["--copil", "--port", "8765"])
       and M.script_din(r'python.exe -c "import x" D:\AITrading\run.py') is None and M.script_din("python.exe -m pytest run.py") is None and M.script_din("python.exe") is None, "linia de comandă: numai scriptul contează")

    # Windows, cu lista pe care o dă PowerShell
    rand = lambda pid, ppid, creat, exe, linie: {"pid": pid, "ppid": ppid, "creat": creat, "exe": exe, "linie": linie}
    V, B = r"D:\AITrading\.venv\Scripts\python.exe", r"C:\Users\x\AppData\Local\Programs\Python\Python312\python.exe"
    lista = [rand(10, 1, 100, r"C:\Windows\System32\cmd.exe", r'C:\Windows\system32\cmd.exe /c ""D:\AITrading\Porneste.bat" "'), rand(20, 10, 110, V, r'".venv\Scripts\python.exe" run.py'), rand(21, 20, 111, B, f'"{B}" run.py'),
             rand(30, 21, 200, V, V + r" D:\AITrading\run.py --copil --port 8765 --fara-browser"), rand(31, 30, 201, B, f'"{B}" ' + r"d:\aitrading\RUN.py --copil --port 8765 --fara-browser"),
             rand(40, 31, 300, B, f'"{B}" -c "import subprocess" "[\\"D:\\\\AITrading\\\\run.py\\"]"'), rand(41, 40, 301, B, f'"{B}" ' + r"D:\AITrading_lucru\modele\repornire.py"),
             rand(50, 1, 90, V, V + r" D:\AITrading_lucru\proba\run.py --copil"), rand(51, 5, 91, V, V + " run.py"), rand(60, 21, 400, V, V + r" D:\AITrading\tests\test_a.py")]
    assert [x for x in M.citeste_procese(json.dumps(lista))] == lista
    with patch.object(M, "CALE", ntpath):
        A = M.aplicatia(lista, r"D:\AITrading")
        ok(([p["pid"] for p in A["supraveghetor"]], [p["pid"] for p in A["copil"]], [p["pid"] for p in A["neatinse"]], [p["pid"] for p in A["fereastra"]]) == ([21, 20], [31, 30], [51], [10]),
           "Windows: perechile corecte, supraveghetorul întâi; celelalte run.py neatinse")
        A = M.aplicatia([p for p in lista if p["pid"] not in (30, 31, 51)], r"D:\AITrading")
        ok([p["pid"] for p in A["supraveghetor"]] == [21, 20] and not A["copil"], "Windows: copil căzut, supraveghetorul e recunoscut după .venv")
        A = M.aplicatia([dict(p, creat=999) if p["pid"] == 21 else p for p in lista], r"D:\AITrading")
        ok(21 not in [p["pid"] for p in A["supraveghetor"]], "Windows: un număr de proces refolosit nu trece drept părinte")
    ok(M.citeste_procese("") == [] and M.citeste_procese('{"pid":5,"ppid":null,"exe":null,"linie":null,"creat":7}') == [rand(5, 0, 7, "", "")], "PowerShell: niciun proces sau unul singur")

    cereri = []

    class PopenFals:
        pid = 77

        def __init__(self, comanda, **k):
            cereri.append((comanda, k))
            if k["creationflags"] & M.CREATE_BREAKAWAY_FROM_JOB:
                raise PermissionError(13, "Access is denied")

    class Info:
        dwFlags = wShowWindow = 0
    with patch.object(M, "WIN", True), patch.object(M.subprocess, "Popen", PopenFals), patch.object(M.subprocess, "STARTUPINFO", Info, create=True), patch.object(M, "_din_registru", lambda k: None), \
            patch.dict(os.environ, {"SystemRoot": r"C:\Windows", "OMP_NUM_THREADS": "4", "PATH": "x"}):
        p, afara = M.porneste(r"D:\AITrading", T / "lucru_w", 8765)
        c, k = cereri[-1]
        ok(p.pid == 77 and not afara and len(cereri) == 2, "breakaway refuzat: încă o dată fără el")
        ok(c.endswith(r'''cmd.exe" /d /s /c "title AITrading&chcp 65001 >nul&.venv\Scripts\python.exe run.py --fara-browser&pause"''') and "pip" not in c, "comanda: ca Porneste.bat, fără pip și fără browser")
        ok(k["creationflags"] == M.CREATE_NEW_CONSOLE | M.NORMAL_PRIORITY_CLASS and k["startupinfo"].wShowWindow == 7 and k["cwd"] == r"D:\AITrading", "fereastră proprie, micșorată, prioritate normală")
        ok("OMP_NUM_THREADS" not in k["env"] and k["env"]["PATH"] == "x" and k["env"]["TEMP"] == str(T / "lucru_w" / "temp") and k["env"]["PIP_CACHE_DIR"].endswith("pipcache"), "variabilele din Porneste.bat")
        ok("Porneste.bat" in M.comanda_pornire(8765, True), "rezerva: chiar Porneste.bat")
    ok(M.bat_fara_pip(T) is False, "Porneste.bat nu se folosește dacă ar putea rula pip")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    for p in M.procese():                                  # numai procesele din dosarul acestui test
        if str(T) in p["linie"] or str(T) in p["exe"]:
            M.ucide(p["pid"])
    for p in pornite:
        try:
            os.killpg(p.pid, signal.SIGKILL) if os.getpgid(p.pid) == p.pid else p.kill()
        except OSError:
            pass
    time.sleep(.5)
    for d in list(Path("/proc").iterdir()):                # supraveghetorii false au cale relativă: îi recunosc după dosarul curent
        try:
            if d.name.isdigit() and str(T) in os.readlink(d / "cwd"):
                os.kill(int(d.name), signal.SIGKILL)
        except OSError:
            pass
    shutil.rmtree(T, ignore_errors=True)
