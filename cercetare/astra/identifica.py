"""ASTRA 02 secț. 2 — identificarea instalării. NUMAI CITIRE: nu scrie nimic în D:\\AITrading, nu afișează mediul sau secrete."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, time, urllib.request
AICI = os.path.dirname(os.path.abspath(__file__)); R = "D:/AITrading"
out = {"la_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()), "python_executor": sys.version.split()[0], "note": []}
def incearca(nume, f):
    try: out[nume] = f()
    except Exception as e: out[nume] = "eroare: " + repr(e)[:200]
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()
def manifest():
    m = {}; SAR = {"date", ".versiuni", ".git", "venv", ".venv", "node_modules", "__pycache__"}
    for baza, dirs, files in os.walk(R):
        dirs[:] = [d for d in dirs if d not in SAR]
        rel = os.path.relpath(baza, R).replace("\\", "/")
        for f in files:
            if f.endswith(".pyc"): continue
            p = os.path.join(baza, f); cheie = f if rel == "." else rel + "/" + f
            try: m[cheie] = [os.path.getsize(p), int(os.path.getmtime(p)), sha(p)]
            except Exception as e: m[cheie] = "eroare " + repr(e)[:60]
    return m
incearca("manifest_cod", manifest)
incearca("radacina", lambda: sorted(os.listdir(R)))
incearca("steaguri", lambda: {n: os.path.exists(os.path.join(R, n)) for n in ("SIMULARE_M31", "SCALP_COLECTOR", "SCALP_REGISTRU", ".git", "Porneste.bat", "run.py", "venv", ".venv", ".versiuni")})
incearca("porneste_bat", lambda: open(os.path.join(R, "Porneste.bat"), encoding="utf-8", errors="replace").read()[:1500])
incearca("versiuni", lambda: sorted(os.listdir(os.path.join(R, ".versiuni")))[-6:])
def date():
    d = {}
    for baza, _, files in os.walk(os.path.join(R, "date")):
        for f in files:
            p = os.path.join(baza, f); rel = os.path.relpath(p, os.path.join(R, "date")).replace("\\", "/")
            if any(k in f.lower() for k in ("cheie", "secret", "token", "key")): d[rel] = "omis (nume sensibil)"; continue
            d[rel] = [os.path.getsize(p), int(os.path.getmtime(p))]
    return d
incearca("date_fisiere", date)
def baze():
    b = {}
    for rel, v in (out.get("date_fisiere") or {}).items():
        if not rel.endswith(".db") or not isinstance(v, list): continue
        p = os.path.join(R, "date", rel)
        try:
            c = sqlite3.connect("file:" + p.replace("\\", "/") + "?mode=ro", uri=True, timeout=5)
            jm = c.execute("PRAGMA journal_mode").fetchone()[0]
            t = [r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")]
            b[rel] = {"octeti": v[0], "journal": jm, "tabele": len(t), "nume_tabele": t[:60]}; c.close()
        except Exception as e: b[rel] = "eroare " + repr(e)[:80]
    return b
incearca("baze", baze)
incearca("disc", lambda: {k: round(getattr(shutil.disk_usage("D:/"), k) / 1e9, 1) for k in ("total", "used", "free")})
incearca("disc_c", lambda: {k: round(getattr(shutil.disk_usage("C:/"), k) / 1e9, 1) for k in ("total", "used", "free")})
incearca("mediu", lambda: {"EWT_SIMULARE": os.environ.get("EWT_SIMULARE"), "PARIUAI_DATA": os.environ.get("PARIUAI_DATA"), "OPENAI_API_KEY_prezenta_in_mediul_executorului": "OPENAI_API_KEY" in os.environ, "utilizator": os.environ.get("USERNAME")})
def procese():
    ps = "Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' } | ForEach-Object { $c = $_.CommandLine; $s = if ($c -match '([\\w\\-\\.\\\\/:]+\\.py)') { $Matches[1] } elseif ($c -match '-m\\s+([\\w\\.]+)') { '-m ' + $Matches[1] } else { '' }; '{0}|{1}|{2}|{3}|{4}' -f $_.ProcessId, $_.ParentProcessId, $_.ExecutablePath, $s, $_.CreationDate }"
    r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=60)
    return [l.strip() for l in r.stdout.splitlines() if l.strip()][:40]
incearca("procese_python", procese)
def http(cale):
    req = urllib.request.Request("http://127.0.0.1:8765" + cale, headers={"X-Panou": "monitor"})
    return json.loads(urllib.request.urlopen(req, timeout=20).read().decode())
def stare():
    s = http("/api/stare"); 
    return {k: s[k] for k in s if k in ("versiune", "mod", "doar_simulare", "simulare", "pornit", "cod", "profil", "m31", "capital", "port")} or {"chei": list(s)[:60]}
incearca("api_stare", stare)
incearca("supraveghetor", lambda: {k: v for k, v in json.load(open(os.path.join(R, "date", "supraveghetor.json"), encoding="utf-8")).items() if k != "evenimente"})
def config_txt():
    t = open(os.path.join(R, "pariuai", "config.py"), encoding="utf-8", errors="replace").read().splitlines()
    return [l[:200] for l in t if any(k in l for k in ("DOAR_SIMULARE", "SIMULARE_M31", "EWT_SIMULARE", "PARIUAI_DATA", "DATA_DIR =", "ROOT =", "LEVIER_MAX"))][:30]
incearca("config_linii", config_txt)
def setari_sigure():
    s = json.load(open(os.path.join(R, "date", "simulare_m31.json"), encoding="utf-8"))
    return {k: s.get(k) for k in ("mod", "pornit", "levier_global", "risc_pe_tranzactie_pct", "stop_zilnic_pct", "stop_total_pct", "capital_simulare", "acoperire_btc")}
incearca("setari_sigure", setari_sigure)
def runpy():
    t = open(os.path.join(R, "run.py"), encoding="utf-8", errors="replace").read()
    import re
    return {"octeti": len(t), "functii": re.findall(r"^\s*def (\w+)", t, re.M)[:80], "linii_files": [l[:220] for l in t.splitlines() if any(k in l for k in ("def _files", "glob(", "rglob(", "code_hash", ".versiuni", "def backup", "def restore", "def run_tests"))][:40]}
incearca("run_py", runpy)
json.dump(out, open(os.path.join(AICI, "identifica_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False)
