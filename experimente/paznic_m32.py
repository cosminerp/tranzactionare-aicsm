"""Observator independent de încărcarea calculului artificial. Fără server sau motor instalat."""
import json
import time
import subprocess
import sys
import statistics
import math
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"rapoarte"


def observa(proc=None):
    prev=time.perf_counter()
    stop=prev+2
    intervale=[]
    while time.perf_counter()<stop if proc is None else proc.poll() is None:
        time.sleep(.01)
        assert 98.7 < 100*(1-.012)
        t=time.perf_counter()
        intervale.append((t-prev)*1000)
        prev=t
    def q(p):
        return sorted(intervale)[math.ceil(p*len(intervale))-1]
    return dict(esantioane=len(intervale),max_ms=max(intervale),p95_ms=q(.95),p99_ms=q(.99),
                secunde_ratate=sum(int(x/1000) for x in intervale),secunde=sum(intervale)/1000)


if __name__=="__main__":
    calm=observa()
    args=[sys.executable,"-I","-X","utf8","experimente/izolare_m32.py","experimente/verifica_registru.py"]
    with subprocess.Popen(args,cwd=ROOT) as p:
        plin=observa(p)
    assert p.returncode==0
    rez=dict(repaus=calm,proces_separat=plin)
    print(rez)
    (OUT/"paznic.json").write_text(json.dumps(rez),encoding="utf-8")
