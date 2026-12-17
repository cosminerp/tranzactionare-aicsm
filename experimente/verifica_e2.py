"""Audit independent al prețurilor și al tuturor fluxurilor eligibile. Exclusiv copie anonimă."""
import datetime as dt
import sqlite3
import math
import collections
import statistics
import json
import random
from pathlib import Path
from statistics import median
import numpy as np
from experimente.replay_e2 import OUT, scrie, H,UNIT,START,D,SEED,ci

def decontare(db,v):
    t,k,s=v["t"]*1000,v["k"],v["s"]
    rows={int((a-t)//3600000):(b,c,f) for a,b,c,f in db.execute(
        "SELECT ora,bid,ask,rata FROM piata WHERE simbol=? AND ora BETWEEN ? AND ? ORDER BY ora",(k,t,t+6*3600000))}
    flux=0.
    for i in range(7):
        if i not in rows:return None
        b,a,f=rows[i]
        if b is None or a is None or not 0<b<=a:return None
        if not i:
            pret=a if s==1 else b
            intr=pret*(1+s*.0003)
            qty=UNIT/intr
            cash=-s*qty*intr-UNIT*.0005
            initial=(b+a)/2
            continue
        if f is None:return None
        flux-=f*s*(a+b)/2*qty
        piata=b if s>0 else a
        if s*(piata-pret)<=-.012*pret or i==6:
            px=piata*(1-s*.0003)
            brut=s*qty*((a+b)/2-initial)
            net=cash+s*qty*px-qty*px*.0005+flux
            return dict(net=net,brut=brut,taxa=(px+intr)*qty*.0005,finantare=flux,slip=(pret+piata)*qty*.0003,
                        spread=(a-b+rows[0][1]-rows[0][0])*qty/2,ore=i,entry=intr,exit=px)

def verifica():
    result=json.loads((OUT/"TAI_M32_E2.json").read_text(encoding="utf-8"))
    db=sqlite3.connect((OUT/"istoric_anonim.sqlite").as_uri()+"?mode=ro&immutable=1",uri=True)
    dec=json.loads((OUT/"decizii_e2.json").read_text(encoding="utf-8"))
    grup=collections.defaultdict(list)
    rez={}
    for v in dec:
        x=decontare(db,v)
        v["cash"]=x
        if x:
            assert abs(x["brut"]-x["spread"]-x["slip"]-x["taxa"]+x["finantare"]-x["net"])<1e-6
        grup[v["t"],v["s"]].append(v)
    for k in ("M31","E2","Fix"):
        rows=[v for v in dec if k in v["selectii"] and v["cash"]]
        a=result["conturi"][k]
        assert len(rows)==a["n"] and abs(sum(v["cash"]["net"] for v in rows)-a["net"])<1e-6
        assert sum(v["cash"]["net"]>0 for v in rows)==a["castig"]
        rez[k]=dict(net=a["net"],n=a["n"],emisii=a["emise"])
    alese=[v for v in dec if "E2" in v["selectii"]]
    ok=[v for v in alese if v["cash"]]
    # Subset de sensibilitate cu acoperire integrală în fiecare grup de semnale.
    perechi=[a for a in grup.values() if all(x["cash"] for x in a) and any("E2" in x["selectii"] for x in a)]
    rng=random.Random(SEED)
    cont=[v for p in perechi for v in p if "E2" in v["selectii"]]
    rep=[sum(v["cash"]["net"] for p in perechi for v in rng.sample(p,sum("E2" in x["selectii"] for x in p))) for j in range(200)]
    strict=dict(n=len(cont),net=sum(x["cash"]["net"] for x in cont),martor=statistics.mean(rep),grupe=len(perechi))
    db.row_factory=sqlite3.Row
    ep=[dict(v) for v in db.execute("SELECT * FROM episoade ORDER BY intrare DESC")]
    db.close()
    j=[v for v in ep if v["stare"]=="decontat"]
    assert len(set(v["cod"] for v in ep))==len(ep)
    assert len(j)==998 and sum(v["net"]>0 for v in j)==466
    for v in j:
        assert abs(v["net"]-math.fsum(v[k] for k in ("realizat","comision_intrare","comision_iesire","finantare")))<1e-7
    a=result["jurnal"]["total"]
    assert abs(sum(v["net"] for v in j)-a["net"])<1e-6
    def rand(c):
        return dict(n=len(c),net=sum(v["cash"]["net"] for v in c),brut=sum(v["cash"]["brut"] for v in c))
    diag={"independent":rez,"martor_complet":strict,
          "pozitive":rand([v for v in ok if v["cash"]["net"]>0]),
          "directie":rand([v for v in ok if v["cash"]["brut"]<=0 and v["cash"]["net"]<=0]),
          "rasturnate":rand([v for v in ok if v["cash"]["brut"]>0 and v["cash"]["net"]<=0]),
          "intervale_emisie":len(set(v["t"] for v in ok)),
          "zile_emisie":len(set((v["t"]-START)//D for v in ok)),
          "instrumente":len(set(v["k"] for v in ok))}
    print(diag)
    scrie(OUT/"verificare_e2.json",diag)
    scrie(OUT/"detaliu_e2.json",alese)
    scrie(OUT/"episoade_anonime.json",ep)


if __name__=="__main__":
    verifica()
