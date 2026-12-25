r"""Repornește complet aplicația (supraveghetorul și copilul lui). Numai biblioteca standard; Python 3.12 „sistem”.

De ce: o actualizare schimbă fișierul `run.py`, dar supraveghetorul vechi rămâne în memorie. Numai o repornire a lui pune în lucru
supraveghetorul nou.

Se pune în D:\AITrading_lucru\modele\ și se cere prin coada executantului de lucrări:
    D:\AITrading_lucru\lucrari\coada\repornire-1.json
    {"script": "repornire.py", "python": "sistem", "args": [], "timeout_min": 10, "resursa": "repornire", "descriere": "Repornire completă"}
Întâi cu "args": ["--proba"]: scrie ce procese ar opri și cu ce comandă ar porni, fără să atingă nimic (repornire_proba.json).

Ce face:
  1. se desprinde de aplicație (executantul de lucrări trăiește în copilul care va fi oprit) și îi dă drumul lucrării cu cod 0;
  2. așteaptă până când nu rulează teste, nu e proba de 10 minute, nu e cod netestat pe disc și nu e aproape decizia P+V;
  3. oprește supraveghetorul, apoi copilul; nimic altceva (nici ferestrele cmd, nici celelalte lucrări);
  4. pornește ca Porneste.bat (aceleași variabile, fereastră proprie, prioritate normală), dar fără pip și fără browser;
  5. urmărește /api/stare 5 minute; dacă nu răspunde, oprește și mai pornește o singură dată.
Tot ce face ajunge în D:\AITrading_lucru\lucrari\repornire.json, rescris după fiecare pas. Câmpul `rezultat`: reușit, eșuat, renunțat."""
import argparse
import base64
import importlib.util
import json
import ntpath
import os
import posixpath
import re
import signal
import socket
import subprocess
import sys
import time
import traceback
import urllib.request
from pathlib import Path

VERSIUNE = "repornire-2"
WIN = os.name == "nt"
CALE = ntpath if WIN else posixpath
PORT = 8765
# Decizia P+V vine la fiecare 5 ore (secunda 0 a ciclului). Repornim numai între secundele 900 și 17.000: două încercări încap înaintea ei.
PV_START, PV_CICLU, PV_DE_LA, PV_PANA_LA = 1798074000, 18000, 900, 17000
# Steagurile de creare a proceselor din Windows (în `subprocess` există numai acolo)
DETACHED_PROCESS, CREATE_NEW_CONSOLE, CREATE_NEW_PROCESS_GROUP = 0x8, 0x10, 0x200
NORMAL_PRIORITY_CLASS, CREATE_BREAKAWAY_FROM_JOB, CREATE_NO_WINDOW = 0x20, 0x01000000, 0x08000000
# Variabile puse de executantul de lucrări sau de aplicație: la un dublu clic pe Porneste.bat nu există, deci nu trec în aplicația nouă
STRAINE = ("PYTHONIOENCODING", "PYTHONUTF8", "PYTHONPATH", "PYTHONHOME", "PYTHONDONTWRITEBYTECODE", "VIRTUAL_ENV", "__PYVENV_LAUNCHER__",
           "HF_HOME", "HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "REQUESTS_CA_BUNDLE", "WEBSOCKET_CLIENT_CA_BUNDLE",
           "OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS",
           "AITRADING_LUCRU", "AITRADING_PROIECT", "EWT_SIMULARE", "EWT_TESTE_DEODATA", "PARIUAI_DATA")


def ora(t=None) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


class Jurnal:
    def __init__(self, cale):
        self.cale = Path(cale)
        self.cale.parent.mkdir(parents=True, exist_ok=True)
        self.d = {"versiune": VERSIUNE, "rezultat": None, "etapa": "pornire", "motiv": None, "pid": os.getpid(), "inceput": ora(), "evenimente": []}

    def scrie(self, **k):
        self.d.update(k, actualizat=ora())
        tmp = self.cale.with_suffix(".tmp")
        for _ in range(20):                                # în Windows fișierul nu se poate înlocui cât îl citește cineva
            try:
                tmp.write_text(json.dumps(self.d, ensure_ascii=False, indent=1), encoding="utf-8")
                os.replace(tmp, self.cale)
                return
            except OSError:
                time.sleep(.25)

    def spune(self, mesaj, **k):
        self.d["evenimente"].append(f"{ora()}  {mesaj}")
        self.scrie(**k)
        print(mesaj, flush=True)


class Zavor:
    """O singură repornire odată. Sistemul îl eliberează singur la moartea procesului."""
    def __init__(self, cale):
        self.f = open(cale, "a+b")
        try:
            if WIN:
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.al_meu = True
        except OSError:
            self.al_meu = False


# ---------- procesele ----------
PS = ("$ErrorActionPreference='Stop';try{[Console]::OutputEncoding=New-Object System.Text.UTF8Encoding $false}catch{};"
      "@(Get-CimInstance Win32_Process -Filter \"Name LIKE 'py%' OR Name='cmd.exe'\"|ForEach-Object{[pscustomobject]@{"
      "pid=$_.ProcessId;ppid=$_.ParentProcessId;exe=$_.ExecutablePath;linie=$_.CommandLine;"
      "creat=$(if($_.CreationDate){([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds()}else{0})}})|ConvertTo-Json -Compress")


def citeste_procese(text: str) -> list:
    """Ieșirea PowerShell: o listă, un singur obiect (un singur proces) sau nimic."""
    d = json.loads(text) if text.strip() else []
    return [{"pid": int(x["pid"]), "ppid": int(x["ppid"] or 0), "creat": int(x["creat"] or 0), "exe": x.get("exe") or "", "linie": x.get("linie") or ""}
            for x in ([d] if isinstance(d, dict) else d)]


def _procese_windows() -> list:
    ps = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\WindowsPowerShell\v1.0\powershell.exe")
    r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-EncodedCommand", base64.b64encode(PS.encode("utf-16-le")).decode()],
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120, creationflags=CREATE_NO_WINDOW)
    if r.returncode:
        raise RuntimeError("PowerShell: " + r.stderr.decode("utf-8", "replace").strip()[-300:])
    return citeste_procese(r.stdout.decode("utf-8", "replace"))


def _procese_linux() -> list:
    out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            arg = [x.decode("utf-8", "replace") for x in (d / "cmdline").read_bytes().split(b"\0")[:-1]]
            st = (d / "stat").read_text().rsplit(")", 1)[1].split()
            exe = os.readlink(d / "exe")
        except OSError:
            continue
        if arg:
            out.append({"pid": int(d.name), "ppid": int(st[1]), "creat": int(st[19]), "exe": exe, "linie": " ".join(f'"{a}"' if " " in a or not a else a for a in arg)})
    return out


def procese() -> list:
    for k in range(3):
        try:
            L = _procese_windows() if WIN else _procese_linux()
            if any(p["pid"] == os.getpid() for p in L):    # dacă nu mă văd nici pe mine, lista nu e bună
                return L
            motiv = "lista proceselor e incompletă"
        except Exception as e:  # noqa: BLE001
            motiv = f"{type(e).__name__}: {e}"
        time.sleep(3)
    raise RuntimeError("nu pot vedea procesele (" + motiv + ")")


def script_din(linie: str):
    """(script, argumente) pentru „python [opțiuni] script.py …”; None pentru -c, -m și orice altceva. Calea lui run.py ca argument nu contează."""
    w = [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', linie)][1:]
    i = 0
    while i < len(w) and w[i].startswith("-"):
        if w[i][:2] in ("-c", "-m"):
            return None
        i += 2 if w[i] in ("-X", "-W") else 1
    return (w[i], w[i + 1:]) if i < len(w) and w[i].lower().endswith(".py") else None


def _norma(p) -> str:
    return CALE.normcase(CALE.normpath(str(p)))


def fel(p: dict, radacina):
    """„copil” / „supraveghetor” dacă procesul rulează run.py al aplicației; „relativ” dacă scrie numai run.py (așa pornește Porneste.bat)."""
    s = script_din(p["linie"])
    if s is None:
        return None
    if _norma(s[0]) == _norma(CALE.join(str(radacina), "run.py")):
        return "copil" if "--copil" in s[1] else "supraveghetor"
    return "relativ" if _norma(s[0]) == "run.py" else None


def aplicatia(lista: list, radacina) -> dict:
    """Procesele aplicației. Copilul are calea întreagă în linia de comandă. Supraveghetorul pornit de Porneste.bat are numai „run.py”: îl
    recunosc ca părinte al copilului sau, dacă acum nu există copil, după python.exe din .venv al aplicației. În Windows fiecare apare de două
    ori (python.exe din .venv și interpretorul pornit de el), cu aceeași linie de comandă."""
    dupa_pid = {p["pid"]: p for p in lista if p["pid"] != os.getpid()}
    tip = {k: fel(p, radacina) for k, p in dupa_pid.items()}
    copii = {k for k, t in tip.items() if t == "copil"}
    sup = {k for k, t in tip.items() if t == "supraveghetor"}

    def parinte(k):
        q = dupa_pid.get(dupa_pid[k]["ppid"])
        return q["pid"] if q and q["creat"] <= dupa_pid[k]["creat"] else None      # numărul unui părinte mort poate fi refolosit
    if not copii:
        venv = _norma(CALE.join(str(radacina), ".venv")) + CALE.sep
        sup |= {k for k, t in tip.items() if t == "relativ" and _norma(dupa_pid[k]["exe"]).startswith(venv)}
        sup |= {k for k, t in tip.items() if t == "relativ" and parinte(k) in sup}
    for k in list(copii | sup):
        q = parinte(k)
        while q is not None and tip[q] in ("relativ", "supraveghetor", "copil"):
            if tip[q] != "copil":
                sup.add(q)
            q = parinte(q)

    def randuri(S):                                        # cel mai nou întâi: interpretorul care face treaba, apoi lansatorul lui
        return sorted((dupa_pid[k] for k in S), key=lambda p: (-p["creat"], -p["pid"]))
    fereastra = [p for p in dupa_pid.values() if "porneste.bat" in p["linie"].lower() and any(dupa_pid[k]["ppid"] == p["pid"] for k in sup)]
    return {"supraveghetor": randuri(sup), "copil": randuri(copii), "fereastra": fereastra,
            "neatinse": [p for k, p in dupa_pid.items() if tip[k] == "relativ" and k not in sup]}


def pe_scurt(p: dict) -> str:
    return f"{p['pid']} (părinte {p['ppid']}): {p['linie'][:200]}"


# ---------- când e voie ----------
def cod_pe_disc(radacina) -> list:
    """Amprenta codului, calculată de chiar `run.py` de pe disc, deci exact cum o calculează supraveghetorul. Din 25.12.2026 ea cuprinde și fișierele
    de date din pachet (JSON); supraveghetorul din memorie poate fi cel dinainte, așa că a doua valoare e fără ele, după regula lui."""
    cai, sys.dont_write_bytecode = list(sys.path), True
    try:
        s = importlib.util.spec_from_file_location("run_aplicatie", Path(radacina) / "run.py")
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
        coduri = [m.code_hash()]
        if hasattr(m, "_e_date"):
            toate = m._files
            m._files = lambda: [f for f in toate() if not m._e_date(f.relative_to(m.ROOT))]
            coduri.append(m.code_hash())
        return coduri
    finally:
        sys.path[:] = cai


def starea(radacina) -> dict:
    return json.loads((Path(radacina) / "date" / "supraveghetor.json").read_text(encoding="utf-8"))


def ultimul(st: dict, *inceputuri):
    """Cel mai nou eveniment al supraveghetorului care începe cu unul dintre texte (lista lui e cu cele noi primele)."""
    return next((e for e in st.get("evenimente") or [] if str(e.get("msg", "")).startswith(inceputuri)), None)


def piedici(radacina, acum: float, lista=None) -> list:
    """De ce nu e voie acum; listă goală = se poate."""
    L, faza = [], int(acum - PV_START) % PV_CICLU
    if not PV_DE_LA <= faza <= PV_PANA_LA:
        L.append(f"decizia P+V e aproape (secunda {faza} din {PV_CICLU})")
    try:
        st = starea(radacina)
        if st.get("proba_pana_la"):
            L.append("proba de 10 minute după actualizare")
        e = ultimul(st, "Cod nou detectat", "Actualizare instalată", "Actualizare respinsă", "Pornit.")
        if e and e["msg"].startswith("Cod nou detectat"):
            L.append("supraveghetorul rulează testele")
        if not L:                                          # un supraveghetor nou ia codul de pe disc drept bun, fără teste
            coduri, cod = cod_pe_disc(radacina), st.get("cod")
            if cod not in coduri:
                L.append(f"cod nou pe disc ({coduri[0]}), încă netestat")
            elif not str(st.get("versiune_buna") or "").endswith(cod):
                L.append(f"codul de pe disc ({cod}) nu e versiunea bună a supraveghetorului ({st.get('versiune_buna')})")
        if not L:
            teste = _norma(CALE.join(str(radacina), "tests")) + CALE.sep
            for p in procese() if lista is None else lista:
                s = script_din(p["linie"])
                if s and _norma(s[0]).startswith(teste):
                    L.append(f"rulează {CALE.basename(s[0])}")
    except Exception as e:  # noqa: BLE001 — ce nu pot verifica nu e voie
        L.append(f"nu pot verifica: {type(e).__name__}: {str(e)[:160]}")
    return L


def asteapta(j: Jurnal, radacina, pas_s: float, max_min: float) -> bool:
    inceput, t0, curate, spuse = time.time(), time.monotonic(), 0, None
    while True:
        L = piedici(radacina, time.time())
        try:
            r = ultimul(starea(radacina), "Actualizare respinsă")
        except Exception:  # noqa: BLE001
            r = None
        if r and float(r.get("ts") or 0) >= int(inceput):
            j.spune("Actualizarea a fost respinsă cât așteptam: repornirea nu mai are rost.", rezultat="renunțat", etapa="gata", motiv=r["msg"][:300])
            return False
        curate = 0 if L else curate + 1
        if curate >= 2:                                    # de două ori la rând: supraveghetorul vede codul nou abia după 15 secunde
            j.spune("Nicio piedică. Repornesc.", etapa="oprire", asteptat_min=round((time.monotonic() - t0) / 60, 1), piedici=[])
            return True
        if L != spuse:
            j.spune("Aștept: " + "; ".join(L) if L else "Nicio piedică; mai verific o dată.", etapa="așteptare", piedici=L)
            spuse = L
        else:
            j.scrie()
        if time.monotonic() - t0 > max_min * 60:
            j.spune(f"Nu s-a putut în {max_min:.0f} minute. Nu am atins nimic.", rezultat="renunțat", etapa="gata", motiv="; ".join(L))
            return False
        time.sleep(pas_s)


# ---------- oprirea ----------
def ucide(pid: int):
    """Același fel de oprire ca `Supervisor.stop_child` (în Windows: TerminateProcess). Numai procesul, niciodată tot arborele lui:
    din arbore fac parte și lucrările executantului, inclusiv scriptul acesta."""
    try:
        os.kill(pid, signal.SIGTERM if WIN else signal.SIGKILL)
        return None
    except ProcessLookupError:
        return None
    except OSError as e:
        return None if getattr(e, "winerror", None) == 87 else str(e)      # 87: procesul nu mai există


def opreste(j: Jurnal, radacina) -> bool:
    oprite = j.d.setdefault("oprite", [])
    for tura in range(8):
        A = aplicatia(procese(), radacina)
        if not A["supraveghetor"] and not A["copil"]:
            j.spune("Aplicația e oprită." if tura else "Aplicația nu rula.")
            return True
        if tura == 0 and A["fereastra"]:
            j.scrie(fereastra_veche=[pe_scurt(p) for p in A["fereastra"]])         # rămâne la „Press any key”; nu o ating
        for rol in ("supraveghetor", "copil"):             # supraveghetorul întâi, altfel repornește copilul
            for p in A[rol]:
                e = ucide(p["pid"])
                oprite.append(f"{rol} {pe_scurt(p)}" + (f" [răspunsul Windows: {e}]" if e else ""))    # lansatorul se închide uneori singur
        j.scrie()
        time.sleep(2)
    j.spune("Nu am putut opri toate procesele aplicației.")
    return False


def port_ocupat(port: int) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=1):
            return True
    except OSError:
        return False


# ---------- pornirea ----------
def _din_registru(nume: str):
    """Valoarea pusă de om în Windows (utilizator, apoi sistem), dacă există."""
    if not WIN:
        return None
    import winreg
    for r, c in ((winreg.HKEY_CURRENT_USER, "Environment"), (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(r, c) as k:
                v, tip = winreg.QueryValueEx(k, nume)
            return winreg.ExpandEnvironmentStrings(v) if tip == winreg.REG_EXPAND_SZ else str(v)
        except OSError:
            continue
    return None


def mediu(lucru) -> dict:
    """Variabilele de la un dublu clic pe Porneste.bat, plus cele trei puse de el."""
    env = {k: v for k, v in os.environ.items() if k.upper() not in STRAINE}
    for k in STRAINE:
        v = _din_registru(k)
        if v is not None:
            env[k] = v
    if WIN:
        temp = Path(lucru) / "temp"
        temp.mkdir(parents=True, exist_ok=True)
        env.update(TEMP=str(temp), TMP=str(temp), PIP_CACHE_DIR=str(Path(lucru) / "pipcache"))
    return env


def lanseaza(comanda, steaguri: int, **k):
    """Popen în afara job object-ului; dacă Windows nu dă voie, fără această cerere. → (proces, în afara job-ului?)"""
    if not WIN:
        return subprocess.Popen(comanda, start_new_session=True, close_fds=True, **k), True
    try:
        return subprocess.Popen(comanda, creationflags=steaguri | CREATE_BREAKAWAY_FROM_JOB, close_fds=True, **k), True
    except OSError as e:
        if getattr(e, "winerror", None) not in (5, None):
            raise
        return subprocess.Popen(comanda, creationflags=steaguri, close_fds=True, **k), False


def comanda_pornire(port: int, prin_bat: bool = False):
    arg = ["run.py", "--fara-browser"] + ([] if port == PORT else ["--port", str(port)])
    if not WIN:
        return [".venv/bin/python", *arg]
    cmd = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), r"System32\cmd.exe")
    corp = "Porneste.bat" if prin_bat else r"title AITrading&chcp 65001 >nul&.venv\Scripts\python.exe " + " ".join(arg) + "&pause"
    return f'"{cmd}" /d /s /c "{corp}"'


def bat_fara_pip(radacina) -> bool:
    """Porneste.bat nu instalează nimic numai dacă mediul există și cerințele sunt neschimbate."""
    r = Path(radacina)
    try:
        return (r / ".venv/Scripts/python.exe").is_file() and (r / "requirements.txt").read_bytes() == (r / ".venv/instalat.txt").read_bytes()
    except OSError:
        return False


def porneste(radacina, lucru, port: int, prin_bat: bool = False):
    k = {}
    if WIN:
        k["startupinfo"] = si = subprocess.STARTUPINFO()
        si.dwFlags |= 1                                    # STARTF_USESHOWWINDOW
        si.wShowWindow = 7                                 # micșorată, fără să ia tastatura (ca `start /min`)
        try:                                               # procesele desprinse ignoră Ctrl+C și ar lăsa asta moștenire ferestrei noi
            import ctypes
            ctypes.WinDLL("kernel32").SetConsoleCtrlHandler(None, False)
        except Exception:  # noqa: BLE001
            pass
    else:
        k.update(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # prioritatea normală e cerută explicit: executantul de lucrări rulează sub normal, iar copiii ar moșteni asta
    return lanseaza(comanda_pornire(port, prin_bat), CREATE_NEW_CONSOLE | NORMAL_PRIORITY_CLASS, cwd=str(radacina), env=mediu(lucru), **k)


# ---------- verificarea ----------
def raspunde(port: int):
    """(răspunde 200?, secunde sau eroare)"""
    t = time.monotonic()
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{port}/api/stare", timeout=20) as r:
            r.read()
            return r.status == 200, round(time.monotonic() - t, 2)
    except Exception as e:  # noqa: BLE001
        return False, f"{type(e).__name__}: {str(e)[:120]}"


def verifica(j: Jurnal, inc: dict, radacina, port: int, de_la: float, durata_s: float, pas_s: float) -> bool:
    """Bun = supraveghetorul a pornit după `de_la` și pagina răspunde la sfârșitul urmăririi (în ultima cincime a ei)."""
    t0, ultim_bun, proces_vazut = time.monotonic(), None, False
    inc.update(raspunsuri=0, fara_raspuns=0, primul_raspuns_s=None)
    while time.monotonic() - t0 < durata_s:
        ok, cat = raspunde(port)
        t = time.monotonic() - t0
        if ok:
            ultim_bun = t
            inc["raspunsuri"] += 1
            if inc["primul_raspuns_s"] is None:
                inc["primul_raspuns_s"] = round(t, 1)
                j.spune(f"/api/stare răspunde după {t:.0f} s.")
        else:
            inc["fara_raspuns"] += 1
            inc["ultima_eroare"] = cat
            if not proces_vazut and ultim_bun is None:
                try:
                    A = aplicatia(procese(), radacina)
                    proces_vazut = bool(A["supraveghetor"] or A["copil"])
                except RuntimeError as e:                  # nu pot vedea procesele: nu trag nicio concluzie
                    proces_vazut, inc["ultima_eroare"] = True, str(e)
                if not proces_vazut and t > min(45, durata_s / 2):
                    j.spune("Niciun proces al aplicației nu a apărut.")
                    break
        j.scrie()
        time.sleep(pas_s)
    try:
        e = ultimul(starea(radacina), "Pornit.")
        if e and float(e["ts"]) >= int(de_la):
            inc["supraveghetor"] = e["msg"][:200]
    except Exception as e:  # noqa: BLE001
        inc["ultima_eroare"] = f"supraveghetor.json: {e}"
    inc["proces_vazut"] = proces_vazut or ultim_bun is not None
    inc["bun"] = ultim_bun is not None and ultim_bun >= .8 * (time.monotonic() - t0) - 2 * pas_s and "supraveghetor" in inc
    return inc["bun"]


def reporneste(j: Jurnal, a) -> int:
    t_oprit = time.monotonic()
    if not opreste(j, a.proiect):
        j.spune("Nu pornesc un al doilea supraveghetor peste cel rămas.", rezultat="eșuat", etapa="gata", motiv="procese care nu s-au lăsat oprite")
        return 1
    incercari, aparut = j.d.setdefault("incercari", []), True
    for k in (1, 2):
        for _ in range(60):
            if not port_ocupat(a.port):
                break
            time.sleep(1)
        # a doua oară, dacă prima pornire nu a produs niciun proces: drumul obișnuit, Porneste.bat, numai când sigur nu rulează pip
        prin_bat = k == 2 and WIN and not aparut and bat_fara_pip(a.proiect)
        inc = {"nr": k, "ora": ora(), "comanda": comanda_pornire(a.port, prin_bat)}
        incercari.append(inc)
        de_la, t_pornit, p = time.time(), time.monotonic(), None
        try:
            p, inc["in_afara_job"] = porneste(a.proiect, a.lucru, a.port, prin_bat)
            inc["pid"] = p.pid
            j.spune(f"Am pornit aplicația (încercarea {k}, proces {p.pid}). Urmăresc /api/stare {a.verificare_s:.0f} s.", etapa="verificare")
            bun = verifica(j, inc, a.proiect, a.port, de_la, a.verificare_s, a.pas_verificare_s)
        except Exception as e:  # noqa: BLE001 — aplicația e oprită: orice s-ar întâmpla, mai încerc o dată
            inc["eroare"] = f"{type(e).__name__}: {str(e)[:300]}"
            bun = False
        aparut = inc.get("proces_vazut", False)
        if bun:
            try:
                A = aplicatia(procese(), a.proiect)
                j.scrie(procese_dupa=[f"{x} {pe_scurt(q)}" for x in ("supraveghetor", "copil") for q in A[x]])
            except RuntimeError:
                pass
            j.spune("Aplicația merge.", rezultat="reușit", etapa="gata", oprita_s=round(t_pornit - t_oprit + inc["primul_raspuns_s"], 1))
            return 0
        if k == 1:
            j.spune("Nu răspunde. Mai încerc o dată.", etapa="a doua încercare")
            opreste(j, a.proiect)
            if p is not None and p.poll() is None:         # fereastra pornită de mine, rămasă la „Press any key”
                p.kill()
    A = aplicatia(procese(), a.proiect)
    ramas = "procesele aplicației rulează; supraveghetorul mai încearcă singur" if A["supraveghetor"] else "aplicația e OPRITĂ: trebuie pornit Porneste.bat de mână"
    j.spune(f"Nici a doua încercare nu a mers: {ramas}.", rezultat="eșuat", etapa="gata", motiv=ramas)
    return 1


# ---------- desprinderea ----------
def desprinde(argv: list, cale_json: Path) -> int:
    """Pornește același script ca proces de sine stătător și se întoarce după ce el a început să scrie."""
    jeton = f"{os.getpid()}-{time.time_ns()}"
    comanda = [getattr(sys, "_base_executable", None) or sys.executable, str(Path(__file__).resolve()), "--desprins", jeton, *argv]
    p, afara = lanseaza(comanda, DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | NORMAL_PRIORITY_CLASS, cwd=str(Path(__file__).resolve().parent),
                        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        time.sleep(.5)
        try:
            d = json.loads(cale_json.read_text(encoding="utf-8"))
            if d.get("jeton") == jeton:
                print(f"Repornirea rulează singură: proces {d['pid']}, {'în afara' if afara else 'ÎN'} job object-ului. Urmărește {cale_json}", flush=True)
                return 0
        except (OSError, ValueError):
            pass
        if p.poll() is not None:
            break
    print(f"Procesul desprins nu a pornit (cod {p.poll()}). 4 = rulează deja o repornire.", flush=True)
    return p.poll() or 2


def proba(a) -> int:
    j = Jurnal(a.json.with_name(a.json.stem + "_proba.json"))
    L = procese()
    A = aplicatia(L, a.proiect)
    env = mediu(a.lucru)
    j.spune("Probă: nu am atins nimic.", rezultat="probă", etapa="gata", piedici=piedici(a.proiect, time.time(), L),
            as_opri=[f"{r} {pe_scurt(p)}" for r in ("supraveghetor", "copil") for p in A[r]], neatinse=[pe_scurt(p) for p in A["neatinse"]],
            fereastra_veche=[pe_scurt(p) for p in A["fereastra"]], comanda=comanda_pornire(a.port), variabile_scoase=sorted(k for k in os.environ if k not in env),
            pagina=raspunde(a.port), porneste_bat_fara_pip=bat_fara_pip(a.proiect))
    print(json.dumps(j.d, ensure_ascii=False, indent=1), flush=True)
    return 0 if A["supraveghetor"] and A["copil"] else 1


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--proba", action="store_true", help="arată ce ar face, fără să atingă nimic")
    ap.add_argument("--desprins", metavar="JETON", help="(intern) procesul de sine stătător")
    ap.add_argument("--proiect", type=Path, default=Path(r"D:\AITrading"))
    ap.add_argument("--lucru", type=Path, default=Path(r"D:\AITrading_lucru"))
    ap.add_argument("--json", type=Path, default=None)
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--asteptare-max-min", type=float, default=360.0)
    ap.add_argument("--pas-s", type=float, default=20.0)
    ap.add_argument("--verificare-s", type=float, default=300.0)
    ap.add_argument("--pas-verificare-s", type=float, default=10.0)
    a = ap.parse_args()
    a.json = a.json or a.lucru / "lucrari" / "repornire.json"
    if a.proba:
        return proba(a)
    if not a.desprins:
        return desprinde(sys.argv[1:], a.json)
    a.json.parent.mkdir(parents=True, exist_ok=True)
    zavor = Zavor(a.json.with_suffix(".zavor"))
    if not zavor.al_meu:
        return 4
    j = Jurnal(a.json)
    j.spune(f"Repornire cerută pentru {a.proiect}.", jeton=a.desprins)
    try:
        return reporneste(j, a) if asteapta(j, a.proiect, a.pas_s, a.asteptare_max_min) else 3
    except Exception as e:  # noqa: BLE001
        j.spune(f"Eroare: {type(e).__name__}: {str(e)[:300]}", rezultat="eșuat", etapa="gata", motiv=traceback.format_exc()[-1500:])
        return 1


if __name__ == "__main__":
    sys.exit(main())
