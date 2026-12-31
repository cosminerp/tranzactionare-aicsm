"""Pornește Pariu AI: motorul + interfața la http://127.0.0.1:8765

Fără argumente pornește SUPRAVEGHETORUL, care ține aplicația pornită și o actualizează singur:
  - dacă aplicația se oprește din eroare, o repornește;
  - dacă se schimbă codul (actualizările automate făcute de Claude), rulează întâi toate testele pe codul nou,
    apoi repornește aplicația pe el; dacă testele pică, dacă aplicația nu pornește sau cade în primele 10 minute,
    revine singur la versiunea bună de dinainte și te anunță pe telefon;
  - păstrează ultimele 5 versiuni bune în folderul .versiuni.
Supraveghetorul folosește doar biblioteca standard Python, ca să nu depindă de codul pe care îl actualizează."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
VERS = ROOT / ".versiuni"
DATA = Path(os.environ.get("PARIUAI_DATA", ROOT / "date"))
TESTE = ["test_v18.py", "test_v17.py", "test_v16.py", "test_ai.py", "test_audit.py", "test_simulare.py"]


# ======================= aplicația propriu-zisă =======================
def run_app(a):
    if os.environ.get("EWT_SIMULARE") == "1" or (DATA == ROOT / "date" and (ROOT / "SIMULARE_M31").is_file()):
        # Pe stația de simulare loturile mici concurează cu citirile SQLite.
        # Limita se aplică numai procesului motorului, înainte de importul NumPy.
        try:
            fire = int(os.environ.get("OPENBLAS_NUM_THREADS", "4"))
        except ValueError:
            fire = 4
        os.environ["OPENBLAS_NUM_THREADS"] = str(min(4, max(1, fire), os.cpu_count() or 1))
    from pariuai.engine import Engine
    from pariuai.paza_proces import Paznic
    from pariuai.web import create_app
    import uvicorn
    Paznic("aplicatia", memorie_mb=16000).start()            # de obicei ține 2–4 GB; peste 16 iese și o pornește la loc supraveghetorul

    if a.sintetic:
        from pariuai.exchange import SyntheticExchange
        ex = SyntheticExchange(n_crypto=40, n_stocks=4, bars=1700)
        ex.cursor = 1500
        eng = Engine(exchange=ex, fast_test=True)
        eng.news.fetch_rss = lambda: []

        def loop():
            eng.bootstrap()
            eng.tick(); eng.on_bar()
            while True:
                time.sleep(3)
                ex.advance(1); eng.tick(); eng.on_bar()
        threading.Thread(target=loop, daemon=True).start()
    else:
        eng = Engine()
        eng.start()

    if not a.fara_browser:
        threading.Timer(2.0, lambda: webbrowser.open(f"http://127.0.0.1:{a.port}")).start()
    uvicorn.run(create_app(eng), host="127.0.0.1", port=a.port, log_level="warning")


# ======================= supraveghetorul =======================
def _e_date(rel: Path) -> bool:
    """[25.12.2026] Fișier care nu e cod, dar codul nu merge fără el: parametri înghețați, modele, protocoale și amprentele lor (`pariuai`), datele
    testelor (`tests/date_*`). Fără ele în copie, o actualizare respinsă ar lăsa parametrii noi lângă codul vechi."""
    p = rel.parts
    if len(p) < 2 or rel.suffix == ".py":
        return False
    return (p[0] == "pariuai" and p[1] != "static" and rel.suffix in (".json", ".sha256", ".npz")) or (p[0] == "tests" and p[1].startswith("date_"))


def _files():
    out = [ROOT / "run.py", ROOT / "requirements.txt"]
    out += sorted((ROOT / "pariuai").rglob("*.py")) + sorted((ROOT / "pariuai" / "static").rglob("*"))
    out += sorted((ROOT / "tests").glob("*.py"))
    out += sorted(f for d in ("pariuai", "tests") for f in (ROOT / d).rglob("*") if _e_date(f.relative_to(ROOT)))
    return [f for f in out if f.is_file() and "__pycache__" not in f.parts]


def code_hash() -> str:
    h = hashlib.sha1()
    for f in _files():
        h.update(str(f.relative_to(ROOT)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:12]


def req_hash() -> str:
    f = ROOT / "requirements.txt"
    return hashlib.sha1(f.read_bytes()).hexdigest()[:12] if f.exists() else ""


class Supervisor:
    def __init__(self, port: int, browser: bool):
        self.port, self.browser = port, browser
        self.child = None
        self.started_at = 0.0
        self.state_file = DATA / "supraveghetor.json"
        DATA.mkdir(parents=True, exist_ok=True)
        try:
            self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
        except Exception:
            self.state = {}
        self.state.setdefault("evenimente", [])

    # ---------- jurnal și telefon ----------
    def log(self, msg, phone=False):
        line = time.strftime("%Y-%m-%d %H:%M:%S") + "  [supraveghetor] " + msg
        print(line, flush=True)
        self.state["evenimente"] = ([{"ts": int(time.time()), "msg": msg}] + self.state["evenimente"])[:100]
        self._save()
        if phone and os.environ.get("EWT_SIMULARE") != "1":
            try:
                s = json.loads((DATA / "setari.json").read_text(encoding="utf-8"))
                if s.get("notificari", True) and s.get("ntfy_subiect"):
                    req = urllib.request.Request(f"https://ntfy.sh/{s['ntfy_subiect']}", data=msg.encode("utf-8"),
                                                 headers={"Title": "Pariu AI - actualizare"})
                    urllib.request.urlopen(req, timeout=10)
            except Exception:
                pass

    def _save(self):
        tmp = self.state_file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.state_file)

    # ---------- versiuni ----------
    def backup(self, tag: str):
        dst = VERS / tag
        if dst.exists():
            return
        for f in _files():
            t = dst / f.relative_to(ROOT)
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, t)
        keep = sorted(p for p in VERS.iterdir() if p.is_dir())
        for old in [p for p in keep if p.name != self.state.get("versiune_buna")][:max(len(keep) - 5, 0)]:      # rămân cinci; cea la care se revine nu se șterge, oricât de veche ar fi
            shutil.rmtree(old, ignore_errors=True)

    def restore(self, tag: str):
        src = VERS / tag
        if not src.exists():
            return False
        current = {f.relative_to(ROOT) for f in _files()}
        saved = {f.relative_to(src) for f in src.rglob("*") if f.is_file()}
        for rel in saved:
            (ROOT / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, ROOT / rel)
        fara_date = not any(map(_e_date, saved))  # versiune salvată înainte să se copieze și fișierele de date: lipsa lor nu spune nimic
        for rel in current - saved:  # fișiere apărute în actualizarea respinsă
            if rel.parts[0] in ("pariuai", "tests") and not (fara_date and _e_date(rel)):
                (ROOT / rel).unlink(missing_ok=True)
        return True

    # ---------- aplicația ----------
    def start_child(self, browser: bool):
        args = [sys.executable, str(ROOT / "run.py"), "--copil", "--port", str(self.port)]
        if not browser:
            args.append("--fara-browser")
        self.child = subprocess.Popen(args, cwd=str(ROOT))
        self.started_at = time.time()

    def stop_child(self):
        if self.child and self.child.poll() is None:
            self.child.terminate()
            try:
                self.child.wait(30)
            except subprocess.TimeoutExpired:
                self.child.kill()
        self.child = None
        time.sleep(2)

    def healthy(self, wait_s=180) -> bool:
        t0 = time.time()
        while time.time() - t0 < wait_s:
            if self.child is None or self.child.poll() is not None:
                return False
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/stare", timeout=10) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
            time.sleep(5)
        return False

    def motor_blocat(self) -> str | None:
        """[13.12, M18/M19] Proba nu mai acceptă o versiune care servește pagina, dar al cărei motor e blocat: ≥ 5 erori
        „database is locked” sau o cădere a buclei în ultimele 10 minute. Fără răspuns de la pagină: nicio concluzie (None)."""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/stare", timeout=20) as r:
                st = json.loads(r.read().decode("utf-8"))
        except Exception:
            return None
        acum = time.time()
        recente = [m for m in (st.get("mesaje") or []) if acum - float(m.get("ts") or 0) < 600]
        lacat = sum("database is locked" in str(m.get("msg", "")) for m in recente)
        if lacat >= 5:
            return f"motorul blocat: {lacat} erori „database is locked” în ultimele 10 minute"
        if any("Bucla motorului a căzut" in str(m.get("msg", "")) for m in recente):
            return "bucla motorului a căzut în proba de 10 minute"
        return None

    # ---------- testele ----------
    # Regula: fiecare fișier de test trece sau versiunea se dă înapoi. Fișierele rulează mai multe deodată, fiecare cu dosarul lui
    # de date și de fișiere temporare; cel care nu trece așa se mai rulează o dată singur, exact ca înainte, și abia rezultatul
    # acela respinge versiunea. Dacă rularea deodată nu merge, toate se rulează pe rând. Oprire de mână: fișierul TESTE_PE_RAND
    # în dosarul aplicației sau EWT_TESTE_DEODATA=1.
    LUCRATORI_MAX = 8

    def lista_teste(self) -> list:
        """Suitele de bază întâi, apoi orice tests/test_*.py nou (fiecare sarcină orară își adaugă propriul fișier)."""
        noi = sorted(p.name for p in (ROOT / "tests").glob("test_*.py") if p.name not in TESTE)
        return [t for t in TESTE + noi if (ROOT / "tests" / t).exists()]

    def lucratori_teste(self) -> int:
        """Două treimi din firele procesorului, cel mult LUCRATORI_MAX: aplicația continuă să lucreze cât rulează testele (ele au prioritate mai mică)."""
        if (ROOT / "TESTE_PE_RAND").exists():
            return 1
        try:
            return max(1, int(os.environ["EWT_TESTE_DEODATA"]))
        except (KeyError, ValueError):
            return max(1, min(self.LUCRATORI_MAX, (os.cpu_count() or 1) * 2 // 3))

    def un_test(self, t: str, dosar=None):
        """(trecut, motiv) pentru un fișier. Cu `dosar`: date și fișiere temporare proprii, prioritate sub cea a aplicației și de trei ori mai mult timp: deodată cu altele,
        câteva fișiere lungi treceau de 30 de minute, erau tăiate și rulate din nou singure (o jumătate de oră pierdută la fiecare instalare)."""
        limita = 1800 if dosar is None else 5400
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", EWT_TESTE_DEODATA="1")
        optiuni = {}
        if dosar is not None:
            tmp = Path(dosar) / "tmp"
            tmp.mkdir(parents=True)
            env.update(TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp), PARIUAI_DATA=str(Path(dosar) / "date"))
            for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
                env.setdefault(k, "1")          # două fire de calcul pe fișier se așteaptă activ unul pe altul: pe un procesor ocupat, de 3–4 ori mai lent
            if os.name == "nt":
                optiuni["creationflags"] = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
        try:
            r = subprocess.run([sys.executable, str(ROOT / "tests" / t)], cwd=str(ROOT), capture_output=True, text=True,
                               timeout=limita, encoding="utf-8", errors="replace", env=env, **optiuni)
        except subprocess.TimeoutExpired:
            return False, f"{t}: a depășit {limita // 60} de minute"
        if r.returncode != 0:
            tail = (r.stdout + r.stderr).strip().splitlines()[-3:]
            return False, f"{t}: " + " | ".join(tail)[:300]
        return True, ""

    def _deodata(self, lista: list, lucratori: int) -> set:
        """Fișierele care au trecut rulate deodată. După 8 eșecuri nu mai pornește altele: hotărăște rularea pe rând."""
        from concurrent.futures import ThreadPoolExecutor
        durate = self.state.setdefault("durate_teste", {})
        ordine = sorted(lista, key=lambda t: -float(durate.get(t, 1e9)))          # cele lungi (sau necunoscute) întâi
        trecute, picate = set(), []
        radacina = Path(tempfile.mkdtemp(prefix="ewt_teste_"))
        try:
            def ruleaza(k, t):
                if len(picate) >= 8:
                    return
                t0 = time.time()
                bun, _ = self.un_test(t, radacina / str(k))
                durate[t] = round(time.time() - t0, 1)
                trecute.add(t) if bun else picate.append(t)
                shutil.rmtree(radacina / str(k), ignore_errors=True)
            with ThreadPoolExecutor(lucratori) as grup:
                for f in [grup.submit(ruleaza, k, t) for k, t in enumerate(ordine)]:
                    f.result()
        finally:
            shutil.rmtree(radacina, ignore_errors=True)
        return trecute

    def run_tests(self):
        t0, lista, lucratori, reluate = time.time(), self.lista_teste(), self.lucratori_teste(), []
        baza = [t for t in lista if t in TESTE]
        for grup in (baza, [t for t in lista if t not in TESTE]):                 # ca înainte: suitele de bază hotărăsc primele
            trecute = set()
            if lucratori > 1 and len(grup) > 1:
                try:
                    trecute = self._deodata(grup, lucratori)
                except Exception as e:  # noqa: BLE001 — calea nouă nu are voie să hotărască nimic singură
                    self.log(f"Testele nu au putut rula deodată ({type(e).__name__}: {str(e)[:120]}); le rulez pe rând.")
            for t in [t for t in grup if t not in trecute]:                       # picate sau nerulate: singure, exact ca înainte
                reluate.append(t)
                ok, why = self.un_test(t)
                if not ok:
                    return False, why
        self.state["teste"] = {"fisiere": len(lista), "deodata": lucratori, "singure": len(reluate), "minute": round((time.time() - t0) / 60, 1)}
        return True, ""

    def install_requirements(self) -> bool:
        r = subprocess.run([sys.executable, "-m", "pip", "install", "-r", str(ROOT / "requirements.txt")], cwd=str(ROOT))
        if r.returncode == 0:
            try:
                shutil.copy2(ROOT / "requirements.txt", Path(sys.prefix) / "instalat.txt")
            except Exception:
                pass
        return r.returncode == 0

    # ---------- bucla ----------
    def apply_update(self, new_hash: str):
        good = self.state.get("versiune_buna")
        self.log(f"Cod nou detectat ({new_hash}). Rulez toate testele înainte să-l folosesc…")
        if req_hash() != self.state.get("cerinte"):
            if not self.install_requirements():
                return self.rollback(good, "instalarea componentelor noi a eșuat")
            self.state["cerinte"] = req_hash()
        ok, why = self.run_tests()
        if not ok:
            # aplicația rămâne pe codul care rulează deja; dacă acela era încă în probă, revine și ea la versiunea bună
            return self.rollback(good, f"testele nu au trecut ({why})", restart=bool(self.state.get("proba_pana_la")))
        self.stop_child()
        self.start_child(False)
        if not self.healthy():
            return self.rollback(good, "aplicația nu a pornit pe codul nou")
        self.state["proba_pana_la"] = time.time() + 600  # 10 minute de probă
        self.state["versiune_noua"] = new_hash
        self._save()
        te = self.state.get("teste") or {}
        cat = f" ({te['fisiere']} de fișiere în {te['minute']} min, {te['deodata']} deodată, {te['singure']} rulate singure)" if te else ""
        self.log(f"Actualizare instalată ({new_hash}); toate testele au trecut{cat}. Urmăresc 10 minute să văd că merge.")

    def rollback(self, tag, why, restart=True):
        self.log(f"Actualizare respinsă: {why}. Revin la versiunea bună {tag}.", phone=True)
        if tag and self.restore(tag):
            self.state["cod"] = code_hash()
        self.state.pop("proba_pana_la", None)
        self._save()
        if restart:
            self.stop_child()
            self.start_child(False)

    def loop(self):
        h = code_hash()
        self.state["cod"] = h
        self.state.setdefault("cerinte", req_hash())
        buna = self.state.get("versiune_buna")
        in_proba = bool(self.state.get("proba_pana_la") and buna and not buna.endswith(h) and (VERS / buna).is_dir())
        self.backup(f"{time.strftime('%Y%m%d-%H%M%S')}-{h}")
        if in_proba:                                         # [27.12.2026] calculatorul s-a oprit în proba de 10 minute: codul de acum nu e încă dovedit, deci la nevoie se revine tot la cel dinainte
            self.state.update(proba_pana_la=time.time() + 600, versiune_noua=h)
        else:
            self.state.pop("proba_pana_la", None)
            self.state["versiune_buna"] = sorted(p.name for p in VERS.iterdir() if p.is_dir() and p.name.endswith(h))[-1]
        self._save()
        self.log(f"Pornit. Versiunea de acum: {h}. Aplicația: http://127.0.0.1:{self.port}" + (f". Proba întreruptă o ia de la capăt; versiunea bună rămâne {buna}." if in_proba else ""))
        self.start_child(self.browser)
        restarts = []
        integritate = None
        if (ROOT / "SIMULARE_M31").is_file() and os.environ.get("EWT_SIMULARE")=="1":
            from pariuai.integritate_m32 import Integritate
            integritate = Integritate(ROOT, DATA, self.port)
        pending, seen_at = None, 0.0
        while True:
            time.sleep(15)
            # 1) proba de 10 minute după o actualizare
            if self.state.get("proba_pana_la"):
                if self.child is None or self.child.poll() is not None:
                    self.rollback(self.state.get("versiune_buna"), "aplicația s-a oprit în primele 10 minute pe codul nou")
                    continue
                if time.time() > self.state["proba_pana_la"]:
                    blocaj = self.motor_blocat()
                    if blocaj:
                        self.state.pop("proba_pana_la", None)
                        self.rollback(self.state.get("versiune_buna"), blocaj)
                        continue
                    self.state.pop("proba_pana_la", None)
                    nh = self.state.get("versiune_noua") or code_hash()
                    tag = f"{time.strftime('%Y%m%d-%H%M%S')}-{nh}"
                    self.backup(tag)
                    self.state["versiune_buna"] = tag
                    self._save()
                    self.log(f"Versiunea {nh} merge bine: e noua versiune bună.", phone=True)
            # 2) aplicația s-a oprit singură -> repornire (cel mult 5 pe oră)
            if self.child is not None and self.child.poll() is not None:
                code = self.child.returncode
                restarts = [t for t in restarts if time.time() - t < 3600] + [time.time()]
                if len(restarts) > 5:
                    self.log("Aplicația a căzut de 5 ori într-o oră. Aștept 15 minute înainte de a reîncerca.", phone=True)
                    time.sleep(900); restarts = []
                self.log(f"Aplicația s-a oprit (cod {code}). O repornesc.")
                self.start_child(False)
            # 2b) [M24 §6] verificarea minimă M24 la 10 minute (numai citire). Codul 2 = dovezi în acumulare: fără repornire.
            if time.time() - getattr(self, "_verif24_la", 0) > 600 and (DATA / "m24").is_dir():
                self._verif24_la = time.time()
                try:
                    r = subprocess.run([sys.executable, str(ROOT / "pariuai" / "verifica_statie24.py"), str(DATA / "m24")], cwd=str(ROOT),
                                       capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
                    v = json.loads(r.stdout or "{}")
                    v.update(cod=r.returncode, verificat_la=int(time.time()))
                    if v.get("cod") != (self.state.get("m24_verificare") or {}).get("cod"):
                        self.log(f"M24: verificarea stației {'observată' if r.returncode == 0 else 'în acumulare de dovezi'}"
                                 + (f" ({'; '.join(v.get('probleme', [])[:2])})" if v.get("probleme") else ""))
                    self.state["m24_verificare"] = v
                    self._save()
                except Exception as e:  # noqa: BLE001
                    self.state["m24_verificare"] = {"cod": 2, "probleme": [f"verificarea nu a rulat: {e}"], "verificat_la": int(time.time())}
            if integritate and self.child and self.child.poll() is None and not self.state.get("proba_pana_la"):
                try:
                    if integritate.pas(self.started_at):
                        self.log("Simulare blocată confirmată. Repornire limitată prin supraveghetor.")
                        self.stop_child()
                        self.start_child(False)
                        continue
                except Exception as exc:
                    print("Monitor de integritate:", type(exc).__name__, flush=True)
            # 3) cod nou: așteptăm să se termine scrierea fișierelor (două citiri identice la 15 s distanță)
            try:
                h = code_hash()
            except Exception:
                continue
            if h != self.state.get("cod"):
                if pending != h:
                    pending, seen_at = h, time.time()
                elif time.time() - seen_at >= 15:
                    self.state["cod"] = h
                    pending = None
                    self.apply_update(h)


def _deja_pornita(port: int) -> bool:
    """True dacă pe port răspunde deja aplicația (o altă fereastră Porneste.bat e deschisă)."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/monitor/puls", timeout=3) as r:
            return r.status == 200
    except Exception:
        # La prima pornire motorul poate încă inițializa datele. Nu lansa un al doilea supraveghetor.
        import socket
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=.5):
                return True
        except OSError:
            return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--fara-browser", action="store_true")
    ap.add_argument("--sintetic", action="store_true", help="piață inventată, doar pentru verificarea interfeței")
    ap.add_argument("--copil", action="store_true", help="(intern) aplicația pornită de supraveghetor")
    ap.add_argument("--fara-supraveghetor", action="store_true", help="pornește aplicația direct, fără actualizări automate")
    a = ap.parse_args()
    # Profilul instalat se declară printr-un fișier separat, fără a deschide setările private.
    if (ROOT / "SIMULARE_M31").is_file() or (DATA / "simulare_m31.json").is_file():
        os.environ["EWT_SIMULARE"] = "1"
    if a.copil or a.sintetic or a.fara_supraveghetor:
        run_app(a)
    else:
        if _deja_pornita(a.port):
            # A doua fereastră (de ex. pornirea cu Windows + dublu clic pe Porneste.bat) s-ar bate cu prima pe același
            # port: aplicația ei cade cu cod 3, iar supraveghetorul ei respinge și șterge actualizările bune (9.12.2026).
            print(f"Aplicația rulează deja (http://127.0.0.1:{a.port}). Nu pornesc a doua oară. Poți închide fereastra asta.")
            if not a.fara_browser:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{a.port}/api/monitor/puls", timeout=4) as r:
                        if json.load(r).get("editie") == "M32-E2.8":
                            webbrowser.open(f"http://127.0.0.1:{a.port}/#monitor")
                except (OSError, ValueError):
                    print("Panoul încă se încarcă.")
            return
        Supervisor(a.port, not a.fara_browser).loop()


if __name__ == "__main__":
    main()
