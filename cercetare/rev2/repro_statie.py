"""Programul 10 pe stație: analizele care citesc instantaneul (ipoteza V1, capacitate / întârzieri, H1V Nasdaq) rerulate din copia
curată (scripturi și module din clona ramurii, în repro/), pe același instantaneu imuabil; ieșirile comparate cu rulările inițiale."""
import hashlib, json, os, subprocess, sys, time
AICI = os.path.dirname(os.path.abspath(__file__)); RP = os.path.join(AICI, "repro"); DB = os.path.join(AICI, "instantaneu.db")
canon = lambda p: hashlib.sha256(json.dumps(json.load(open(p, encoding="utf-8")), sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
rap = {"la_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "analize": {}}
for s in ("ipoteza_v1", "capacitate_intarzieri", "h1v_nasdaq"):
    src = open(os.path.join(RP, s + ".py"), encoding="utf-8").read().replace('os.path.join(AICI, "instantaneu.db")', repr(DB))
    f = os.path.join(RP, "_" + s + ".py"); open(f, "w", encoding="utf-8").write(src)
    t0 = time.time(); r = subprocess.run([sys.executable, f], capture_output=True, text=True, cwd=RP)
    nou, ref = os.path.join(RP, s + "_rezultat.json"), os.path.join(AICI, s + "_rezultat.json")
    rap["analize"][s] = {"cod": r.returncode, "s": round(time.time() - t0, 1), "amprenta_noua": canon(nou) if os.path.exists(nou) else None,
                         "amprenta_initiala": canon(ref) if os.path.exists(ref) else None, "eroare": r.stderr[-400:] if r.returncode else None}
    rap["analize"][s]["identic"] = rap["analize"][s]["amprenta_noua"] is not None and rap["analize"][s]["amprenta_noua"] == rap["analize"][s]["amprenta_initiala"]
json.dump(rap, open(os.path.join(AICI, "repro_statie_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
