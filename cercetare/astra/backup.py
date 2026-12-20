"""ASTRA 02 secț. 2 — backup local verificat prin restaurare. Citește din D:\\AITrading, scrie NUMAI în D:\\AITrading_backup.
Bazele SQLite se copiază prin backup online (consistent pe fiecare bază). Fișierele cu nume de secret se sar și se inventariază."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, time
AICI = os.path.dirname(os.path.abspath(__file__)); R = "D:\\AITrading"; t0 = time.time()
STAMP = time.strftime("%Y%m%d_%H%M%S", time.gmtime()); DEST = f"D:\\AITrading_backup\\astra02_{STAMP}"; PROBA = f"D:\\AITrading_backup\\_proba_restaurare_{STAMP}"
out = {"inceput_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "destinatie": DEST, "excluse": [], "erori": [], "pasi": {}}
def salveaza(): json.dump(out, open(os.path.join(AICI, "backup_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False)
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
SENSIBIL = ("cheie", "secret", "token", "apikey", "api_key", "credential", ".pem", ".key")
try:
    liber = shutil.disk_usage("D:\\").free
    if liber < 15e9: raise SystemExit("spațiu liber insuficient pe D:")
    os.makedirs(DEST)
    man = {}
    # 1) codul (fără date, fără mediul virtual, fără versiunile supraveghetorului)
    for baza, dirs, files in os.walk(R):
        dirs[:] = [d for d in dirs if d not in ("date", ".venv", "venv", ".versiuni", "__pycache__", ".git")]
        for f in files:
            if f.endswith(".pyc"): continue
            s = os.path.join(baza, f); rel = os.path.relpath(s, R)
            if any(k in f.lower() for k in SENSIBIL): out["excluse"].append("cod/" + rel); continue
            d = os.path.join(DEST, "cod", rel); os.makedirs(os.path.dirname(d), exist_ok=True); shutil.copy2(s, d)
            man["cod/" + rel.replace("\\", "/")] = [os.path.getsize(d), sha(d)]
    out["pasi"]["cod_s"] = round(time.time() - t0, 1); salveaza()
    # 2) datele: bazele prin backup online, restul copiat
    D = os.path.join(R, "date"); n_db = 0
    for baza, dirs, files in os.walk(D):
        for f in files:
            s = os.path.join(baza, f); rel = os.path.relpath(s, D)
            if f.endswith(("-wal", "-shm", "-journal", ".tmp", ".lock")): continue
            if any(k in f.lower() for k in SENSIBIL): out["excluse"].append("date/" + rel); continue
            d = os.path.join(DEST, "date", rel); os.makedirs(os.path.dirname(d), exist_ok=True)
            try:
                if f.endswith(".db"):
                    src = sqlite3.connect("file:" + s.replace("\\", "/") + "?mode=ro", uri=True, timeout=30); dst = sqlite3.connect(d)
                    src.backup(dst); dst.close(); src.close(); n_db += 1
                else:
                    shutil.copy2(s, d)
                man["date/" + rel.replace("\\", "/")] = [os.path.getsize(d), sha(d)]
            except Exception as e:
                out["erori"].append(f"date/{rel}: {repr(e)[:120]}")
    out["pasi"]["date_s"] = round(time.time() - t0, 1); out["baze_copiate"] = n_db; salveaza()
    # 3) dependențe (fără a copia mediul virtual) și starea supraveghetorului
    py = os.path.join(R, ".venv", "Scripts", "python.exe")
    try:
        fr = subprocess.run([py, "-m", "pip", "freeze"], capture_output=True, text=True, timeout=180).stdout
        open(os.path.join(DEST, "dependente_pip_freeze.txt"), "w", encoding="utf-8").write(fr); man["dependente_pip_freeze.txt"] = [len(fr), hashlib.sha256(fr.encode()).hexdigest()]
    except Exception as e: out["erori"].append("pip freeze: " + repr(e)[:120])
    json.dump({"creat_utc": out["inceput_utc"], "sursa": R, "fisiere": man, "excluse": out["excluse"],
               "nota": "bazele: backup online SQLite, consistent pe fiecare bază; NU există un punct comun de consistență între baze (aplicația a rămas pornită). Mediul virtual (.venv) și folderul .versiuni nu sunt incluse; secretele rămân în depozitul lor."},
              open(os.path.join(DEST, "MANIFEST.json"), "w", encoding="utf-8"), ensure_ascii=False)
    out["fisiere"] = len(man); out["octeti"] = sum(v[0] for v in man.values()); salveaza()
    try:
        u = os.environ.get("USERNAME", "")
        r = subprocess.run(["icacls", DEST, "/inheritance:r", "/grant:r", f"{u}:(OI)(CI)F", "/grant:r", "SYSTEM:(OI)(CI)F"], capture_output=True, text=True, timeout=120)
        out["acces_restrans"] = r.returncode == 0
    except Exception as e: out["acces_restrans"] = "eroare " + repr(e)[:80]
    # 4) proba de restaurare într-un director separat
    t1 = time.time(); shutil.copytree(DEST, PROBA)
    gresite = [k for k, v in man.items() if not os.path.exists(os.path.join(PROBA, k.replace("/", "\\"))) or sha(os.path.join(PROBA, k.replace("/", "\\"))) != v[1]]
    out["restaurare"] = {"copiere_s": round(time.time() - t1, 1), "hash_gresite": len(gresite), "exemple": gresite[:5], "baze": {}}; salveaza()
    for k in man:
        if not k.endswith(".db"): continue
        p = os.path.join(PROBA, k.replace("/", "\\"))
        try:
            c = sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro", uri=True)
            mare = os.path.getsize(p) > 3e8
            ic = c.execute("PRAGMA quick_check" if mare else "PRAGMA integrity_check").fetchone()[0]
            tb = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            nr = {}
            for t in (tb if not mare else [x for x in tb if x in ("trades", "jurnal_contabil", "reconciliere", "executii", "equity", "candles_1m")]):
                try: nr[t] = c.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                except Exception: nr[t] = None
            ult = None
            for t, col in (("trades", "exit_ts"), ("jurnal_contabil", "ts")):
                if t in tb:
                    try: ult = max(ult or 0, c.execute(f"SELECT MAX({col}) FROM {t}").fetchone()[0] or 0)
                    except Exception: pass
            out["restaurare"]["baze"][k] = {"verificare": ic, "fel": "quick_check" if mare else "integrity_check", "tabele": len(tb), "randuri": sum(v or 0 for v in nr.values()), "ultimul_eveniment_ms": ult}
            c.close()
        except Exception as e:
            out["restaurare"]["baze"][k] = {"verificare": "eroare " + repr(e)[:100]}
    salveaza()
    # 5) pornire izolată, fără rețea: numai importul configurației și al aplicației web din copia restaurată, cu datele restaurate
    cod = "import os,sys,json;sys.path.insert(0,'.');import pariuai.config as c;import pariuai.web;print(json.dumps({'doar_simulare':bool(c.DOAR_SIMULARE),'date':str(c.DATA_DIR),'setari':c.SETTINGS_FILE.name}))"
    try:
        env = {k: v for k, v in os.environ.items() if "KEY" not in k.upper() and "TOKEN" not in k.upper() and "SECRET" not in k.upper()}
        env.update(PARIUAI_DATA=os.path.join(PROBA, "date"), EWT_SIMULARE="1")
        r = subprocess.run([py, "-c", cod], cwd=os.path.join(PROBA, "cod"), env=env, capture_output=True, text=True, timeout=300)
        out["restaurare"]["import_izolat"] = (r.stdout.strip().splitlines() or [""])[-1][:300] or ("eroare: " + r.stderr[-300:])
    except Exception as e: out["restaurare"]["import_izolat"] = "eroare " + repr(e)[:150]
    # 6) modelele se încarcă?
    codm = "import sys,pickle,glob,os,json;sys.path.insert(0,'.');ok=0;rau=[]\nfor p in glob.glob(os.path.join(sys.argv[1],'**','*.pkl'),recursive=True)[:400]:\n    try:\n        pickle.load(open(p,'rb'));ok+=1\n    except Exception as e: rau.append(os.path.basename(p)+': '+repr(e)[:60])\nprint(json.dumps({'incarcate':ok,'esuate':len(rau),'exemple':rau[:5]}))"
    try:
        r = subprocess.run([py, "-c", codm, os.path.join(PROBA, "date")], cwd=os.path.join(PROBA, "cod"), env=env, capture_output=True, text=True, timeout=600)
        out["restaurare"]["modele"] = (r.stdout.strip().splitlines() or [""])[-1][:400] or ("eroare: " + r.stderr[-300:])
    except Exception as e: out["restaurare"]["modele"] = "eroare " + repr(e)[:150]
    out["restaurare"]["timp_total_s"] = round(time.time() - t1, 1)
    shutil.rmtree(PROBA, ignore_errors=True); out["restaurare"]["proba_stearsa"] = not os.path.exists(PROBA)
    out["gata"] = True; out["durata_s"] = round(time.time() - t0, 1)
except BaseException as e:
    import traceback; out["eroare"] = traceback.format_exc()[-1200:]
salveaza()
