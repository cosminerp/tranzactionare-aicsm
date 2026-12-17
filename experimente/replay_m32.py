"""Protocol local M32. Folosește exclusiv scenarii sintetice și o bază nouă de cercetare."""
from __future__ import annotations

import datetime as dt
import collections
import itertools
import json
import os
import random
import sqlite3
import time
from pathlib import Path

import numpy as np
from pariuai.cercetare_m32 import (Semnal, H, VERSIUNE, pregateste, cod, sha, inscrie,
                                  maturizeaza, rezolva, ajusteaza, calibrare, decide)
from pariuai.tranzactionabil_m31 import alegeri
from pariuai.raport_m26 import evalueaza

ROOT=Path(__file__).resolve().parents[1]
PLAN=json.loads((ROOT/"experimente/m32_ipoteza.json").read_text(encoding="utf-8"))
CAP=PLAN["capital"]
UNIT=PLAN["slot_usd"]
N=PLAN["instrumente"]
SEED=PLAN["seed"]
T0=int(dt.datetime(2026,1,1,tzinfo=dt.timezone.utc).timestamp())
CAL=T0+(PLAN["antrenare_zile"]*24+8)*H
TEST=CAL+(PLAN["calibrare_zile"]*24+8)*H
END=TEST+PLAN["evaluare_zile"]*24*H
TITLURI=PLAN["politici"]+["FaraDirectie","FaraLichiditate"]
VOTURI=("directie","lichiditate")


def piata(seed=SEED):
    """Evoluție comună a prețurilor pe instrument, independentă de alegerea politicilor."""
    g=np.random.default_rng(seed)
    n=(END-T0)//H+11
    soc=g.normal(0,39,(n,N))+g.normal(0,19,(n,1))
    ret=soc.copy()
    for i in range(1,n):
        ret[i]+=ret[i-1]*(.15 if i//168%2 else -.10)
    pret=100*np.exp(np.cumsum(ret/1e4,axis=0))
    spread=g.uniform(3,17,(n,N))
    volume=g.uniform(70,1700,(n,N))
    rate=g.normal(.04,.5,(n,N))
    def moment(i):
        ora=T0+i*H
        lot=[]
        for k in range(N):
            amp=float(ret[i,k]*1.3)
            conf=float(.38+min(.37,abs(amp)/305))
            sens=1 if amp>0 else -1
            entree=dict(moment=ora,receptie=ora+2,instrument=f"PF_SIM{k:02d}USD",sens=sens,p=conf,
                        brut_pb=amp,cost_pb=float(spread[i,k])+20,spread_pb=float(spread[i,k]),
                        risc_usd=UNIT*PLAN["stop_pb"]/1e4,lichiditate_usd=float(volume[i,k]))
            # Voturi din scenariul artificial. Nu se atribuie vreunui agent instalat.
            pro=[(1-conf)*.6,(1-conf)*.4,conf] if sens==1 else [conf,(1-conf)*.4,(1-conf)*.6]
            direct=int(alegeri(np.asarray([pro]),np.asarray([amp]))[0])
            assert direct==(sens if conf>.5 and abs(amp)>30 else 0)
            s=Semnal(**entree,vechi=bool(direct),voturi=(("directie",conf),("lichiditate",float(spread[i,k]))),
                     veto="volum insuficient" if volume[i,k]<UNIT else "")
            lot.append(s)
        return lot
    def cale(s):
        i=(s.moment-T0)//H
        k=int(s.instrument[6:8])
        drum=[]
        for j in range(i+1,i+8):
            px=float(pret[j,k])
            sp=float(spread[j,k])*.00005
            drum.append(dict(ts=T0+j*H+3,bid=px*(1-sp),ask=px*(1+sp),finantare_pb=float(rate[j,k]),
                             lichiditate=180.+float(volume[j,k])))
        return drum
    return moment,cale


def filtru(lot, model, cal):
    """Fără prețuri viitoare. Martorii păstrează simultan momentul, numărul, sensul și riscul."""
    indicii={s.instrument:decide(model,cal,s) for s in lot}
    plan={k:set() for k in TITLURI}
    for s in lot:
        x=indicii[s.instrument]
        if x["vechi"]:
            plan["M31"].add(s.instrument)
            if abs(s.brut_pb)>PLAN["fix_pb"]:
                plan["Prag"].add(s.instrument)
        if x["ales"]:
            for nume in ("M32","Marime","Iesire"):
                plan[nume].add(s.instrument)
        for birou,nume in zip(VOTURI,("FaraDirectie","FaraLichiditate")):
            if decide(model,cal,s,fara=birou)["ales"]:
                plan[nume].add(s.instrument)
    for side in (-1,1):
        pool=sorted(s.instrument for s in lot if s.eligibil and s.sens==side)
        vechi=[k for k in pool if k in plan["M31"]]
        cnt=len(set(pool)&plan["M32"])
        rng=random.Random(SEED+lot[0].moment+side)
        plan["Aleator"].update(rng.sample(pool,cnt))
        plan["Refuz"].update(rng.sample(vechi,cnt))
    return plan,indicii


def independent(s, path, stop):
    """Al doilea adaptor fictiv. Un contract cu noțional de 10.000, calcul prin cantitate."""
    if not path or len(path)!=7 or not s.sens:
        return None
    qty=None
    suma=0.
    for j,q in enumerate(path):
        if not q or q.get("ordine_incerta") or q["lichiditate"]<90 or q.get("finantare_pb") is None:
            return None
        if not 0<=q["ts"]-(s.moment+H*(j+1))<=300 or not 0<q["bid"]<=q["ask"]:
            return None
        if j==0:
            entry=q["ask" if s.sens>0 else "bid"]
            qty=10000/entry
            continue
        pnl=(q["bid" if s.sens>0 else "ask"]-entry)*qty*s.sens
        suma+=s.sens*q["finantare_pb"]
        if pnl<=-stop or j==6:
            return pnl-14-suma
    return None


def simuleaza(db, seed=SEED):
    t0=time.perf_counter()
    moment,cale=piata(seed)
    pregateste(db)
    # O etichetă a instruirii nu trece peste începutul calibrării. Similar la test.
    def trecut(start,stop):
        lot=[]
        for t in range(start,stop-PLAN["embargo_ore"]*H,H):
            for s in moment((t-T0)//H):
                if s.eligibil:
                    y=rezolva(s,cale(s))["net_pb"]
                    lot.append((s,y,t+7*H+3))
        return lot
    instruire=trecut(T0,CAL)
    model=ajusteaza(instruire,CAL)
    lot_cal=trecut(CAL,TEST)
    cal=calibrare(model,lot_cal,TEST)
    bloc=sha([PLAN,model,cal])
    test=[]
    # Ceasul de evaluare este înghețat înainte de extragerea rezultatelor de test.
    with db:
        for t in range(TEST,END,H):
            lot=moment((t-T0)//H)
            plan,ind=filtru(lot,model,cal)
            univers=[s.instrument for s in lot if s.eligibil]
            for s in lot:
                dec=ind[s.instrument]
                z=dict(dec,analist="impuls sintetic",coordonator="M31.alegeri",risc="plafon de slot și veto",
                       fara_directie=s.instrument in plan["FaraDirectie"],
                       fara_lichiditate=s.instrument in plan["FaraLichiditate"],univers_eligibil=univers,politici=[k for k in TITLURI if s.instrument in plan[k]],
                       stop_pb=120,model=bloc,iesire="T+7h sau stop",emis=t+2)
                digest=inscrie(db,s,VERSIUNE,[x.instrument for x in lot],z,"replay_sintetic")
                test.append((s,z,digest))
    # Toate deciziile sunt deja fixate. Modelul evaluat rămâne înghețat.
    cas=[]
    erori=0
    with db:
        for s,z,digest in test:
            traseu=cale(s)
            r=rezolva(s,traseu)
            variante=rezolva(s,traseu,90)
            for stop,a in [(120,r),(90,variante)]:
                ref=independent(s,traseu,stop)
                if (ref is None)!=(a["net_pb"] is None) or (ref is not None and abs(ref-a["net_pb"])>1e-8):
                    erori+=1
            maturizeaza(db,digest,s.moment+7*H+3,r)
            cas.append(dict(t=s.moment,i=s.instrument,sens=s.sens,elig=s.eligibil,
                            accept=z["politici"],est=z["valoare_neta_pb"],p=z["p_calibrata"],
                            signal=s.voturi,res=r,alt=variante))
    return cas,dict(amprenta=bloc,exemple=len(instruire),calibrare=len(lot_cal),
        instruire_acceptate=sum(s.vechi for s,_,_ in instruire),
        instruire_refuzate=sum(not s.vechi for s,_,_ in instruire),
        decizii=len(test),diferente_paritate=erori,verificari_paritate=2*len(test),
        secunde=time.perf_counter()-t0)


def balanta(rows, politica, start, end):
    """Cont independent, marcat din oră în oră, inclusiv perioade integral în numerar."""
    durata=(end-start)//H
    dim=UNIT*(.5 if politica=="Marime" else 1)
    capital=np.zeros(durata+8)
    exp=np.zeros_like(capital)
    risc=np.zeros_like(capital)
    pnl=[];costuri=collections.Counter();zi=collections.Counter()
    ordine=[];lipsa=0
    for v in rows:
        if politica not in v["accept"]:
            continue
        r=v["alt"] if politica=="Iesire" else v["res"]
        if r["net_pb"] is None:
            lipsa+=1
            continue
        val=dim*r["net_pb"]/1e4
        pnl.append(val)
        ordine.append((v['t'],v['i'],v['sens'],val))
        j=(v["t"]-start)//H+1
        m=np.asarray(r["marcaje"])*dim/1e4
        capital[j:j+len(m)-1]+=m[:-1]
        capital[j+len(m)-1:]+=val
        exp[j:j+len(m)-1]+=dim
        risc[j:j+len(m)-1]+=dim*(90 if politica=="Iesire" else 120)/1e4
        for k in ("spread_pb","taxe_pb","alunecare_pb","finantare_pb"):
            costuri[k]+=dim*r[k]/1e4
        zi[(v["t"]-start)//86400]+=val
    eq=CAP+capital
    assert np.all(exp<=eq*PLAN["expunere_max_fractie"]) and np.all(risc<=eq*PLAN["risc_max_fractie"])
    assert abs(sum(pnl)-capital[-1])<1e-6
    pos=[v for v in pnl if v>0];neg=[v for v in pnl if v<0]
    n=len(pnl)
    return dict(n=n,castigatoare=len(pos),zero=sum(v==0 for v in pnl),rata=len(pos)/n if n else None,
                castig_mediu=sum(pos)/len(pos) if pos else None,pierdere_medie=sum(neg)/len(neg) if neg else None,
                net=sum(pnl),pe_pozitie=sum(pnl)/n if n else None,costuri=dict(costuri),cost=sum(costuri.values()),
                risc_max=float(max(risc)),exp_max=float(max(exp)),exp_medie=float(exp.mean()),
                ore_cash=int(sum(exp==0)),capital_final=float(eq[-1]),lipsa=lipsa,
                scadere_max=float(max(1-eq/np.maximum.accumulate(eq))),
                zilnic=[zi[k] for k in range(durata//24)]),eq.tolist(),ordine


def interval(x):
    if len(x)<5:return None
    rng=np.random.default_rng(SEED)
    a=np.asarray(x);n=len(a)
    bloc=3
    starts=rng.integers(0,n-bloc+1,size=(2000,(n+bloc-1)//bloc))
    idx=(starts[:,:,None]+np.arange(bloc)).reshape(2000,-1)[:,:n]
    return np.quantile(a[idx].sum(1),[.025,.975]).tolist()


def fereastra(cas,start,end):
    lot=[v for v in cas if start<=v['t']<end]
    assert len(lot)==N*((end-start)//H)
    conturi={};curbe={}
    for k in TITLURI:
        conturi[k],curbe[k],_=balanta(lot,k,start,end)
    ref=conturi["M31"];m=conturi["M32"]
    evitate=[];ratate=[];noi=[];dif=[];cunoscut=0
    for v in lot:
        a,b=("M31" in v["accept"],"M32" in v["accept"])
        if v["res"]["net_pb"] is None:continue
        cunoscut+=1
        val=UNIT*v["res"]["net_pb"]/1e4
        if a and not b:
            if val<0:evitate.append(-val)
            if val>0:ratate.append(val)
        elif b and not a:noi.append(val)
        if b:dif.append(v["est"]*UNIT/1e4)
    atrib=dict(evitate=[len(evitate),sum(evitate)],ratate=[len(ratate),sum(ratate)],noi=[len(noi),sum(noi)])
    delta=sum(evitate)-sum(ratate)+sum(noi)
    assert abs(m["net"]-ref["net"]-delta)<1e-7
    atrib["diferenta_reconciliata"]=delta
    compara={k:dict(delta=m["net"]-v["net"],interval95=interval(np.subtract(m["zilnic"],v["zilnic"])))
             for k,v in conturi.items() if k!="M32"}
    contributii={}
    for b,n in zip(VOTURI,("FaraDirectie","FaraLichiditate")):
        schimbari=[v["t"] for v in lot if ("M32" in v["accept"])!=(n in v["accept"])]
        contributii[b]=dict(schimbari=len(schimbari),delta=compara[n]["delta"],
                            prima=min(schimbari,default=None),folosit_de=VERSIUNE)
    for k in TITLURI:
        assert len(curbe[k])==(end-start)//H+8
    return dict(start=start,final=end,conturi=conturi,atrib=atrib,contributii=contributii,
                comparatii=compara,curbe=curbe,acoperire=cunoscut/len(lot),univers=len(lot),
                estimat=sum(dif),deschise=0,lipsa=len(lot)-cunoscut)


def executa(db):
    lot,meta=simuleaza(db)
    rez={}
    for zile in (1,3,14):
        dur=zile*86400
        rez[str(zile)]=dict(curent=fereastra(lot,END-dur,END),anterior=fereastra(lot,END-2*dur,END-dur))
    tot=fereastra(lot,TEST,END)
    z=tot["conturi"]
    pe_zi={}
    for j in range(28):
        cost=sum(v["res"]["cost_pb"]*UNIT/1e4 for v in lot if "M32" in v["accept"] and (v["t"]-TEST)//86400==j)
        pe_zi[j]=dict(model=z["M32"]["zilnic"][j]*1e4/CAP,selectie=z["Aleator"]["zilnic"][j]*1e4/CAP,
                      refuz=z["Refuz"]["zilnic"][j]*1e4/CAP,cost=cost*1e4/CAP)
    # Sensibilitate la ipotezele de cost. O singură deducere din aceeași bază pentru fiecare convenție.
    costuri={}
    for k in ("M31","M32"):
        rr=[v["res"] for v in lot if k in v["accept"] and v["res"]["net_pb"] is not None]
        costuri[k]=dict(n=len(rr),istoric_30_usd=sum((a["brut_pb"]-30)*UNIT/1e4 for a in rr),
                        bilateral_20_usd=sum((a["brut_pb"]-a["spread_pb"]-20)*UNIT/1e4 for a in rr),
                        simulat_usd=z[k]["net"],jurnal_decontat_usd=None)
    return dict(meta=meta,sensibilitate_costuri=costuri,ferestre=rez,total=tot,teste_indicative=evalueaza(pe_zi),
                blocaje=["Date sintetice", "Lipsesc jurnalul și capitalul primar realocat pe evenimente",
                "Fără 90 de zile și 620 de poziții prospective", "Paritatea completă cu politica instalată este necunoscută"],
                promovare=False, prospectiv=dict(zile_verificate=0,pozitii_reale_verificate=0,
                data_minima=None), politica=VERSIUNE,inceput=TEST,final_exclusiv=END,
                ultimul_eveniment_decontat=max(v["res"]["iesire"] for v in lot if "M32" in v["accept"]) if z["M32"]["n"] else None,
                fus="UTC",sursa="Sinteză reproductibilă · fără cotații sau conturi de la broker")
