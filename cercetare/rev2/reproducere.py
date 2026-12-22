"""Programul 10: reproducere dintr-o copie curată (clonă nouă a ramurii audit/invatare de pe GitHub): rulează analizele locale pe
copia izolată a instantaneului și testele modulelor rev. 2; compară ieșirile cu rulările inițiale (JSON canonic, identic)."""
import hashlib, json, os, shutil, subprocess, sys, time
CL = "/tmp/curat"; OUT = "/tmp/curat_iesiri"; ORIG = "/home/claude/rev2"; REPO = "/home/claude/tranzactionare-aicsm"
shutil.rmtree(CL, ignore_errors=True); shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
subprocess.run(["git", "clone", "-q", "--branch", "audit/invatare", "--single-branch", "https://github.com/cosminerp/tranzactionare-aicsm.git", CL], check=True)
head = subprocess.run(["git", "-C", CL, "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
rap = {"clona": head, "la_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "analize": {}, "teste": {}}
canon = lambda p: hashlib.sha256(json.dumps(json.load(open(p, encoding="utf-8")), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
for nume, ref in (("analiza_rev2", f"{ORIG}/analiza_rev2_rezultat.json"), ("stop_amic", f"{ORIG}/stop_amic_rezultat.json"), ("infirmare_b", f"{ORIG}/infirmare_b_rezultat.json"),
                  ("ipoteza_d1", f"{ORIG}/ipoteza_d1_rezultat.json"), ("paritate_b_oglinda", f"{REPO}/cercetare/rev2/paritate_b_oglinda_rezultat.json"),
                  ("infirmare_b_v2", f"{ORIG}/infirmare_b_v2_rezultat.json")):
    s = open(f"{CL}/cercetare/rev2/{nume}.py", encoding="utf-8").read()
    s = s.replace("/home/claude/rev2/", OUT + "/").replace("/home/claude/tranzactionare-aicsm/cercetare/rev2/", OUT + "/").replace("/home/claude/tranzactionare-aicsm", CL)
    f = f"{OUT}/_{nume}.py"; open(f, "w", encoding="utf-8").write(s)
    t0 = time.time(); r = subprocess.run([sys.executable, f], capture_output=True, text=True, cwd=OUT)
    nou = f"{OUT}/{nume}_rezultat.json"
    rap["analize"][nume] = {"cod": r.returncode, "s": round(time.time() - t0, 1), "identic": os.path.exists(nou) and canon(nou) == canon(ref),
                            "amprenta": canon(nou) if os.path.exists(nou) else None, "eroare": r.stderr[-300:] if r.returncode else None}
for t in ("test_selectie_m43_net", "test_laborator_virtual", "test_laborator_oglinda", "test_finantare_v2", "test_astra_voci", "test_reguli_flux",
          "test_ce_merita", "test_capacitate_l1"):
    t0 = time.time(); r = subprocess.run([sys.executable, f"tests/{t}.py"], capture_output=True, text=True, cwd=CL, timeout=1800)
    rap["teste"][t] = {"cod": r.returncode, "s": round(time.time() - t0, 1), "ultima_linie": (r.stdout.strip().splitlines() or [""])[-1][:120]}
r = subprocess.run([sys.executable, "cercetare/rev2/test_infirmare_b_v2.py"], capture_output=True, text=True, cwd=CL)
rap["teste"]["cercetare/rev2/test_infirmare_b_v2"] = {"cod": r.returncode, "ultima_linie": (r.stdout.strip().splitlines() or [""])[-1][:120]}
json.dump(rap, open("/home/claude/repro/reproducere_rezultat.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps(rap, ensure_ascii=False, indent=1))
