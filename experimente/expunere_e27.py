"""Diagnostic M32-E2.7. Exclusiv exportul anonim local, fără conexiuni externe."""
import json
import statistics
import math
import sqlite3
import sys
from pathlib import Path
from contextlib import closing

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from pariuai.filtru_e2 import lichidare
from pariuai.alocare_m32 import marja
H=3600000


def cercetare(db, inceput, sfarsit):
    """Patru reguli concurente. La T, doar observații închise înainte de T.
    La 8 ore, compară impulsul cu revenirea pe 6h și pe 24h. Lecțiile apar după ieșire."""
    from collections import defaultdict, deque
    piata=defaultdict(dict)
    for k,t,c,b,a,f in db.execute("SELECT * FROM piata WHERE ora BETWEEN ? AND ?",
                                  (inceput-30*24*H,sfarsit+6*H)):
        piata[k][t]=(c,b,a,f)
    ist=defaultdict(lambda:deque(maxlen=84))
    bilant=defaultdict(list)
    for t in range(inceput-28*24*H,sfarsit,8*H):
        lot=defaultdict(list)
        for k,pret in piata.items():
            p=[pret.get(t-i*H) for i in range(25,0,-1)]
            if any(not x or not x[0] or x[0]<=0 for x in p): continue
            c,b,a,f=p[-1]
            if not (a and b and 0<b<=a and f is not None): continue
            sp=20000*(a-b)/(a+b)
            if sp>15: continue
            vol=math.sqrt(sum(math.log(x[0]/y[0])**2 for x,y in zip(p[1:],p))/24)*1e4
            if not vol:continue
            for h in (6,24):
                r=math.log(c/p[-h-1][0])*1e4
                for mod in (1,-1):
                    s=mod*(1 if r>0 else -1)
                    cost=1.25*(16+sp)+max(s*f*60000,0)
                    scor=(abs(r)-cost)/(vol*math.sqrt(h))
                    if scor>=1:
                        lot[(h,mod)].append((scor,k,s))
        # Alegerea se bazează doar pe blocurile precedente, inclusiv zilele slabe.
        def calitate(g):
            z=ist[g]
            return statistics.mean(z)-2*statistics.stdev(z)/math.sqrt(len(z)) if len(z)>=30 else -math.inf
        ales=max(lot,key=calitate) if lot else None
        admis=ales is not None and calitate(ales)>0
        for g, opt in lot.items():
            castig=0.
            for _,k,s in sorted(opt,reverse=True)[:5]:
                pr=[piata[k].get(t+j*H,(None,None,None,None)) for j in range(7)]
                y=lichidare(s,[(b or math.nan,a or math.nan) for _,b,a,_ in pr],
                             [f if f is not None else math.nan for *_,f in pr[1:]])
                net=None if y is None else y['net']*.009
                stres=None if y is None else net-.25*(y['spread']+y['taxe']+y['alunecare'])*.009
                if stres is not None:castig+=stres
                if t>=inceput:
                    bilant[("impuls" if g[1]==1 else "revenire")+str(g[0])].append((net,stres))
                    if g==ales:bilant["adaptiv"].append((net,stres))
                    if g==ales and admis:bilant["adaptiv_prudent"].append((net,stres))
            ist[g].append(castig)
    def sumar(rows):
        v=[x for x in rows if x[0] is not None]
        return dict(n=len(rows),confirmate=len(v),pozitive=sum(x>0 for x,_ in v),
                    net=sum(x for x,_ in v) if v else None,stres=sum(y for _,y in v) if v else None)
    return {k:sumar(bilant[k]) for k in ("impuls6","impuls24","revenire6","revenire24","adaptiv","adaptiv_prudent")}


def masoara(folder):
    def read(name):
        return json.loads((folder/name).read_text(encoding="utf-8-sig"))
    episodes=read("episoade_anonime.json")
    rows=[v for v in episodes if v["stare"]=="decontat" and v["net"] is not None and v["notional"]]
    result={}
    for group in ("toate","explorare","exercitiu","avantaj","impus"):
        w=[v for v in rows if group=="toate" or v["cohorta"]==group]
        if not w:
            continue
        nets=[v["net"] for v in w]
        result[group]=dict(n=len(w),castigatoare=sum(v>0 for v in nets),
                           median_usd=statistics.median(v["notional"] for v in w),
                           net=sum(nets),taxe=sum(v["comision_intrare"]+v["comision_iesire"] for v in w),
                           finantare=sum(v["finantare"] or 0 for v in w),
                           stres_liniar={str(x):x*sum(nets) for x in (1,2,5,10)})
    decisions=sorted(read("decizii_e2.json"),key=lambda x:(x["t"],x["k"]))
    split=(min(v["t"] for v in decisions)+max(v["t"] for v in decisions))//2
    with closing(sqlite3.connect((folder/"istoric_anonim.sqlite").resolve().as_uri()+'?mode=ro',uri=True)) as db:
        import datetime as dt
        plan=json.loads((ROOT/"experimente/e2_plan.json").read_text(encoding="utf-8-sig"))
        start,end=[int(dt.datetime.fromisoformat(plan[k]).timestamp()*1000) for k in ("inceput_test","sfarsit_exclusiv")]
        result['competitie']=cercetare(db,start,end)
        for name in ("M31","E2","E2_fara_credit","E2_cost_stres","alternativa"):
            chosen=[]
            ocupat={}
            for v in decisions:
                s,t,k=v["s"],v["t"],v["k"]
                # Datele de intrare sunt cele deja arhivate la momentul deciziei.
                credit=max(0.,-s*v["fin6"])
                ajustat=marja(v["net_est"],v["sp"]/10000,credit)
                if name=="alternativa":
                    # Ipoteză independentă de probabilitatea de profit E2. Numai impuls confirmat,
                    # costuri proprii acoperite fără încasări de finanțare. Cel mult o poziție per piață.
                    if not (v["brut_est"]>1.25*(16+max(v["med"],v["sp"]))+max(0,s*v["fin6"])
                            and v["p_cal"]>.5 and s*v["amp"]>0 and ocupat.get(k,0)<=t):
                        continue
                elif name in ("M31","E2"):
                    if name not in v["selectii"]: continue
                elif "E2" not in v["selectii"] or (v["net_est"]-credit if name=="E2_fara_credit" else ajustat)<=0:
                    continue
                ocupat[k]=t+7*3600
                q={int(ora): (b,a,r) for ora,b,a,r in db.execute(
                    "SELECT ora,bid,ask,rata FROM piata WHERE simbol=? AND ora BETWEEN ? AND ?",(k,t*1000,t*1000+6*H))}
                v7=[q.get(t*1000+j*H,(None,None,None)) for j in range(7)]
                raw=lichidare(s,[(b or math.nan,a or math.nan) for b,a,_ in v7],
                              [r if r is not None else math.nan for _,_,r in v7[1:]])
                chosen.append((t,raw))
            def rez(sub):
                known=[a for _,a in sub if a is not None]
                return dict(semnale=len(sub),confirmate=len(known),pozitive=sum(r["net"]>0 for r in known),
                            net_90=sum(r["net"]*.009 for r in known) if known else None,
                            stres_90=sum((r["net"]-.25*(r["spread"]+r["taxe"]+r["alunecare"]))*0.009 for r in known) if known else None)
            result[name]=dict(total=rez(chosen),inceput=rez([v for v in chosen if v[0]+7*3600<split]),
                              final=rez([v for v in chosen if v[0]>=split]))
    return result


if __name__=="__main__":
    print(json.dumps(masoara(ROOT/"rapoarte"/"E2"),allow_nan=False,indent=2))
