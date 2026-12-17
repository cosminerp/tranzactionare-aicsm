"""Învățare de cercetare cu prețuri publice din memorie. Nu cunoaște contul sau executorul."""
from __future__ import annotations
import gzip
import json
import math
import os
import statistics
import time
from pathlib import Path
import numpy as np

ORIZONTURI=(5,15,60)
DIM=12
VERSIUNE="E2-ritm-1"
TAXA=.0005
ALUNECARE=.0003


def init():
    return dict(a=np.zeros((DIM,DIM)).tolist(),b=np.zeros(DIM).tolist(),n=0,
                runde=0,Corecte=0,emise=0,notate=0,selectii=0,profitabile=0,
                net_pb=0.,necunoscute=0,fara_finantare=0,evitate=0,ratate=0,eroare=0.,puncte=0)


def extrage(tickere,acum):
    out={}
    for k,t in tickere.items():
        try:
            if not k.endswith("/USD:USD"):
                continue
            b,a=float(t["bid"]),float(t["ask"])
            ts=float(t.get("ts_primit") or t["ts"])
            if not (0<b<=a and math.isfinite(a) and 0<=acum-ts<=20):
                continue
            f=t.get("funding")
            if f is None or not math.isfinite(float(f)) or (not f and not t.get("funding_cunoscut")):
                f=None
            volum=float(t.get("vol24") or 0)
            out[k]=[b,a,f if f is None else float(f),volum if math.isfinite(volum) else 0.,ts]
        except (KeyError,ValueError,TypeError):
            continue
    return out


def mijloc(q):
    return .5*(q[0]+q[1])


def spread(q):
    return (q[1]-q[0])/mijloc(q)*1e4


def vectori(hist,m):
    cot=hist[m]["q"]
    def miscare(k,h):
        q=hist.get(m-h,{}).get("q",{}).get(k)
        return math.log(mijloc(cot[k])/mijloc(q))*1e4 if q else None
    d={k:mis for k in cot if (mis:=miscare(k,1)) is not None}
    if not d:
        return {}
    factor=statistics.median(d.values())
    largime=2*sum(v>0 for v in d.values())/len(d)-1
    x={}
    for k,v in d.items():
        q=cot[k]
        r5,r15=miscare(k,5),miscare(k,15)
        sg=spread(q)
        x[k]=[1.,v/30,(r5 or 0)/60,(r15 or 0)/100,factor/30,largime,(v-factor)/30,
              sg/25,math.log1p(max(q[3],0))/15,abs(v)/30,float(r5 is not None),float(r15 is not None)]
    return {k:[min(6.,max(-6.,i)) for i in v] for k,v in x.items()}


def decontare(hist,k,m,h,side):
    """Etichetă de cercetare. Intrare după un minut. Finanțarea publică este doar o estimare."""
    intr=hist.get(m-h,{}).get("q",{}).get(k)
    final=hist[m]["q"].get(k)
    if not intr or not final or not 0<final[4]-intr[4]<=h*60+40:
        return None
    brut=(mijloc(final)/mijloc(intr)-1)*1e4
    if not side:
        return brut,None
    pret0=intr[1 if side>0 else 0]*(1+side*ALUNECARE)
    pret1=final[0 if side>0 else 1]*(1-side*ALUNECARE)
    funding=0.
    for i in range(m-h,m):
        q=hist.get(i,{}).get("q",{}).get(k)
        if not q or q[2] is None:
            return brut,None
        funding+=side*q[2]*mijloc(q)/pret0/60
    net=((side*(pret1-pret0)-(pret0+pret1)*TAXA)/pret0-funding)*1e4
    return brut,net


class Cercetator:
    def __init__(self,dosar):
        self.dir=Path(dosar)/"cercetare_e2"
        self.dir.mkdir(parents=True,exist_ok=True)
        self.hist={}
        self.stari={str(h):init() for h in ORIZONTURI}
        self.ultim=-1
        self.rez={}
        # Fișierul comprimat, redenumit atomic, este punctul de reluare.
        # Indexul poate lipsi sau poate rămâne în urmă după o pană, inclusiv după o pauză de date.
        zile=sorted((int(p.name) for p in self.dir.iterdir()
                     if p.name.isdecimal() and p.is_dir()),reverse=True)
        last=None
        for zi in zile:
            minute=[int(p.name[:-8]) for p in (self.dir/str(zi)).glob("*.json.gz")
                    if p.name[:-8].isdecimal() and int(p.name[:-8])//1440==zi]
            if minute:
                last=max(minute)
                break
        if last is not None:
            for m in range(last-max(ORIZONTURI)-1,last+1):
                f=self.cale(m)
                if f.is_file():
                    d=json.loads(gzip.decompress(f.read_bytes()))
                    if d["versiune"]!=VERSIUNE or d["minut"]!=m:
                        raise ValueError("istoric incompatibil")
                    self.hist[m]=d
            self.stari=self.hist[last]["dupa"]
            self.rez=self.hist[last]["rez"]
            self.ultim=last

    def cale(self,m):
        return self.dir/str(m//1440)/(str(m)+".json.gz")

    def pas(self,tickere,acum):
        m=int(acum//60)
        if m<=self.ultim:
            return self.rez
        q=extrage(tickere,acum)
        if not q:
            return dict(stare="Aștept cotații recente",piete=0,ts=acum)
        cur=dict(versiune=VERSIUNE,minut=m,ts=acum,q=q,decizii={},rezultate={})
        self.hist[m]=cur
        x=vectori(self.hist,m)
        cur["x"]=x
        stari={}
        for h in ORIZONTURI:
            tag=str(h)
            st=dict(self.stari[tag])
            a=np.asarray(st["a"])
            b=np.asarray(st["b"])
            w=np.linalg.solve(a+np.eye(DIM)*600,b)
            emise={}
            for k,v in x.items():
                scor=float(w@v)
                sens=1 if scor>0 else -1 if scor<0 else 0
                sp=[spread(z["q"][k]) for t,z in self.hist.items() if m-24<t<=m and k in z["q"]]
                f=q[k][2]
                cost=(16+(spread(q[k])+statistics.median(sp))/2+sens*f*h/60*1e4) if f is not None else None
                net=abs(scor)-cost if cost is not None else None
                emise[k]=[sens,scor,net,False]
            # Toate predicțiile se fixează ÎNAINTE de actualizarea cu lotul ajuns la termen.
            top=sorted((k for k,v in emise.items() if v[2] is not None and v[2]>0 and v[0] and st["runde"]>=15),
                       key=lambda k:(-emise[k][2],k))[:5]
            for k in top:
                emise[k][3]=True
            st["emise"]+=len(emise)
            cur["decizii"][tag]=emise
            vechi=self.hist.get(m-h-1)
            xx,yy=[],[]
            etichete={}
            if vechi:
                for k,(sens,scor,net_est,ales) in vechi["decizii"][tag].items():
                    r=decontare(self.hist,k,m,h,sens)
                    intr=self.hist.get(m-h,{}).get("q",{}).get(k)
                    if r is None or intr[4]<=vechi["ts"]:
                        st["necunoscute"]+=1
                        continue
                    brut,net=r
                    etichete[k]=[brut,net]
                    xx.append(vechi["x"][k])
                    yy.append(min(500.,max(-500.,brut)))
                    if sens:
                        st["notate"]+=1
                        st["Corecte"]+=int(sens*brut>0)
                    if net is None:
                        st["fara_finantare"]+=int(bool(sens))
                    elif ales:
                        st["selectii"]+=1
                        st["profitabile"]+=int(net>0)
                        st["net_pb"]+=net
                    else:
                        st["evitate"]+=int(net<0)
                        st["ratate"]+=int(net>0)
                    if net is not None and net_est is not None:
                        st["eroare"]+=abs((sens*brut-net)-(abs(scor)-net_est))
                        st["puncte"]+=1
            if yy:
                mat=np.asarray(xx)
                st.update(a=(.999*a+mat.T@mat).tolist(),b=(.999*b+mat.T@yy).tolist(),
                          n=st["n"]+len(yy),runde=st["runde"]+1)
            cur["rezultate"][tag]=etichete
            stari[tag]=st
        rez=dict(ts=acum,versiune=VERSIUNE,stare="Observare" if not x else "Predicții în umbră",
                 piete=len(q),semnale=len(x),ordine=0,orizonturi={k:{i:v for i,v in s.items() if i not in ("a","b")}
                     for k,s in stari.items()})
        cur.update(dupa=stari,rez=rez)
        path=self.cale(m)
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists():
            raise ValueError("lot deja salvat")
        raw=json.dumps(cur,separators=(",",":"),allow_nan=False).encode()
        tmp=path.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(raw,compresslevel=2))
        tmp.replace(path)
        self.stari=stari
        self.rez=rez
        self.ultim=m
        self.hist={t:v for t,v in self.hist.items() if t>=m-max(ORIZONTURI)}
        return rez


def ruleaza(e,dosar):
    """Un fir local. Nu poate trimite ordine și nu utilizează vreo conexiune de bază de date."""
    cercetator=None
    while not e._stop.wait(2):
        try:
            if e.s.get("mod")!="simulare" or e.broker is not e.paper:
                return
            if cercetator is None:
                cercetator=Cercetator(dosar)
            now=time.time()
            if now//60>cercetator.ultim and e._control_actual():
                e.lectii_e2=cercetator.pas(dict(e.tickers),now)
        except Exception as exc:
            e.lectii_e2=dict(ts=time.time(),stare="Reluare în așteptare",eroare=type(exc).__name__)
            cercetator=None
            e._stop.wait(20)
