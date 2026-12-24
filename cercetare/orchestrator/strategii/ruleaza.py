"""Rulează tot lanțul și arată memoria maximă."""
import os, resource, subprocess, sys
A = os.path.dirname(os.path.abspath(__file__))
for f in ("partea1.py", "partea2.py", "verificari.py"):
    r = subprocess.run([sys.executable, os.path.join(A, f)], stdout=subprocess.DEVNULL)
    print(f, "cod", r.returncode, "memorie maximă până acum MB", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, flush=True)
    if r.returncode: sys.exit(1)
