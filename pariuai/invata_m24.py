"""M24 • Candidat de cercetare la 6 ore. Exclusiv simulare. Nicio cale spre un broker.
Nu contează pentru eligibilitatea LIVE. USD standardizați, fără execuții.
Slot UTC t, fotografie d.ts=t-1h, intrare amânată q=t+1h, ieșire q+6h.
Prima publicare până la t+45min. Nicio publicare retroactivă la repornire.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
PAS = 6 * H
ZI = 24 * H
VOCI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric", "kronos", "retea", "rang")
VERS = "m24-r1"
# [M24 B] surse derivate care reutilizează informația vocilor: efectul TOTAL al unei voci le scoate și pe ele
DERIVATE = ("rang", "retea")
NOMINAL = 500.0  # pe sens, virtual, fără levier. Numerarul neutilizat rămâne numerar.
MIN_BARE = 12
MIN_RANDURI = 60
FEREASTRA = 45 * ZI
DELA = 5 * 60_000
PANA = 45 * 60_000

def _json(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",",":"))

def _sha(x):
    return hashlib.sha256(_json(x).encode()).hexdigest()

def ro(db):
    c = sqlite3.connect(Path(db).resolve().as_uri() + "?mode=ro", uri=True, timeout=1.5)
    c.execute("PRAGMA query_only=ON")
    c.execute("BEGIN")
    return c

def _are(c, nume):
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None

def _schema(w):
    w.executescript("""
    CREATE TABLE IF NOT EXISTS sloturi(t INTEGER PRIMARY KEY, scris INTEGER, stare TEXT, sha TEXT, corp TEXT);
    CREATE TABLE IF NOT EXISTS scoruri(t INTEGER PRIMARY KEY, scris INTEGER, sha TEXT, corp TEXT);
    CREATE TABLE IF NOT EXISTS control(id INTEGER PRIMARY KEY, puls INTEGER, eroare TEXT);
    """)

def _istoric(c,t):
    # Etichete de scenariu la o oră întreagă DUPĂ decizie. Absența ratelor nu devine zero.
    kr = _are(c,"lab_scenarii_kronos")
    fields = ",".join("d."+v for v in VOCI if v!="kronos")
    k = "k.kronos" if kr else "NULL AS kronos"
    join = "LEFT JOIN lab_scenarii_kronos k ON k.ts=d.ts AND k.symbol=d.symbol" if kr else ""
    sql = f"""SELECT d.ts,d.symbol,{fields},{k} FROM lab_scenarii_decizie d {join}
        WHERE d.ts BETWEEN ? AND ? AND (d.ts+{H}) % {PAS}=0 AND d.ansamblu IS NOT NULL
        ORDER BY d.ts,d.symbol"""
    a=pd.read_sql_query(sql,c,params=(t-FEREASTRA-H,t-H))
    if a.empty:
        return None,None
    for v in VOCI:
        a[v]=pd.to_numeric(a[v],errors="coerce").replace([np.inf,-np.inf],np.nan)
    a=a[a[list(VOCI)].notna().any(axis=1)].copy()
    a["q"]=a.ts+2*H
    old=a[a.q+PAS<t].copy()
    new=a[a.ts==t-H].copy()
    y=pd.read_sql_query("""SELECT s.ts AS q,s.symbol,s.net_long_pb AS l,s.net_short_pb AS s
       FROM lab_scenarii s WHERE s.h=6 AND s.ts>=? AND s.ts+?<? AND (s.ts-?) % ?=0
       AND s.net_long_pb IS NOT NULL AND s.net_short_pb IS NOT NULL
       AND (SELECT COUNT(*) FROM funding f WHERE f.symbol=s.symbol AND f.ts>s.ts
            AND f.ts<=s.ts+? AND f.ts % ?=0 AND f.rate IS NOT NULL)=6
       AND abs(s.fund_pb-1e4*(SELECT SUM(f.rate) FROM funding f WHERE f.symbol=s.symbol AND f.ts>s.ts
            AND f.ts<=s.ts+? AND f.ts % ?=0)) < 0.00001""",
       c,params=(t-FEREASTRA,PAS,t,H,PAS,PAS,H,PAS,H))
    if old.empty or y.empty:
        return old.iloc[:0],new
    old=old.merge(y,on=["q","symbol"],validate="one_to_one")
    old=old[np.isfinite(old[["l","s"]].astype(float)).all(axis=1)]
    return old,new

def _x(d):
    # Semnal comun, diferență față de piață și prezență. Tăcerea se vede separat.
    parts=[]
    for v in VOCI:
        z=d[v].astype(float)
        if v in ("stiri","kronos","istoric"):
            z=z.mask(z==0)
        center=z.groupby(d.ts).transform("median").fillna(0.)
        parts.extend([center,(z-center).fillna(0.),z.notna().astype(float)])
    return np.column_stack(parts)

def _alege(simboluri,p):
    # Cel mult o idee pe sens. O piață nu poate ocupa ambele locuri.
    alese={}
    for i,side in sorted(((i,j) for i in range(len(p)) for j in (0,1)),
                         key=lambda k:(-p[k],simboluri[k[0]],k[1])):
        key=("long","short")[side]
        if p[i,side]>0 and key not in alese and simboluri[i] not in alese.values():
            alese[key]=simboluri[i]
    return alese

def invata(c,t):
    old,new=_istoric(c,t)
    if new is None or len(new)<2:
        return {"stare":"astept_fotografie"}
    n=int(old.ts.nunique())
    info=dict(bare=n,randuri=len(old),piete=len(new),versiune=VERS,semnal_la=t,
              intrare_la=t+H,matur_la=t+H+PAS,nominal_usd_pe_sens=NOMINAL)
    if n<MIN_BARE or len(old)<MIN_RANDURI:
        return dict(info,stare="incalzire")
    # Filtru stabilit la decizie, fără a întreba dacă există prețul de mâine.
    disponibile=old[old.q>=t-2*ZI].groupby("symbol").size()
    info["inainte_filtru"]=len(new)
    new=new[new.symbol.isin(disponibile[disponibile>=4].index)].copy()
    info["piete"]=len(new)
    if len(new)<2:
        return dict(info,stare="acoperire_insuficienta")
    y=old[["l","s"]].to_numpy(dtype=float)
    x,x1=_x(old),_x(new)
    mu=x.mean(0)
    sd=x.std(0)
    sd[sd<1e-8]=1
    x=(x-mu)/sd
    x1=(x1-mu)/sd
    sim=new.symbol.tolist()
    actions={}
    params={}
    y0=y.mean(0)
    # Omiterea unei voci elimină toate cele trei coloane și reface antrenarea.
    for i,nume in enumerate(("complet",)+VOCI):
        ix=np.arange(x.shape[1])//3 != i-1
        z=x[:,ix]
        beta=np.linalg.solve(z.T@z+100.*np.eye(z.shape[1]),z.T@(y-y0))
        pred=x1[:,ix]@beta+y0
        if not np.isfinite(pred).all():
            raise ValueError("predicții nefinite")
        actions[nume]=_alege(sim,pred)
        params[nume]=beta.tolist()
        if i==0:
            complet=pred
    # [M24 B] efectul total al sursei: coloanele ei plus căile derivate care o reutilizează (diferit de eliminarea unei coloane)
    actions_total={}
    for i,nume in enumerate(VOCI):
        scoase={i}|({VOCI.index(d) for d in DERIVATE} if nume not in DERIVATE else set())
        ix=~np.isin(np.arange(x.shape[1])//3,list(scoase))
        z=x[:,ix]
        beta=np.linalg.solve(z.T@z+100.*np.eye(z.shape[1]),z.T@(y-y0))
        actions_total[nume]=_alege(sim,x1[:,ix]@beta+y0)
    antrenare=hashlib.sha256(pd.util.hash_pandas_object(old,index=False).values.tobytes()).hexdigest()
    viz={v:int((new[v].notna() & (new[v]!=0 if v in ("kronos","istoric","stiri") else True)).sum()) for v in VOCI}
    return dict(info,stare="emis",hash_antrenare=antrenare,ultima_eticheta=int(old.q.max())+PAS,
                univers=sim,semnale=_x(new).tolist(),acoperire=viz,scoruri_pb=complet.tolist(),brat=actions,brat_total=actions_total,
                model=dict(mu=mu.tolist(),sd=sd.tolist(),intercept=y0.tolist(),beta=params,ridge=100.))

def _decont(c,p):
    # Netul cere toate alegerile cu și fără voci. Martorul cere universul integral.
    start=p["intrare_la"]
    q=c.execute("""SELECT symbol,net_long_pb,net_short_pb,brut_pb,fund_pb FROM lab_scenarii s WHERE h=6 AND ts=?
        AND (SELECT COUNT(*) FROM funding f WHERE f.symbol=s.symbol AND f.ts>? AND f.ts<=?
        AND f.ts % ?=0 AND f.rate IS NOT NULL)=6
        AND abs(s.fund_pb-1e4*(SELECT SUM(f.rate) FROM funding f WHERE f.symbol=s.symbol AND f.ts>?
        AND f.ts<=? AND f.ts % ?=0)) < 0.00001""",(start,start,start+PAS,H,start,start+PAS,H))
    q=list(q)
    ys={s:{"long":l,"short":r} for s,l,r,_b,_f in q if l is not None and r is not None
        and math.isfinite(l) and math.isfinite(r)}
    # [M25 §2.2] costul de execuție al fiecărui scenariu (bid/ask, taxe, alunecare), fără finanțare: net = ±brut − cost ∓ fin
    cost={s:{"long":(b-f)-l,"short":(-b+f)-r} for s,l,r,b,f in q if s in ys and b is not None and f is not None}
    lipsa=[s for s in p["univers"] if s not in ys]
    necesare={s for a in p["brat"].values() for s in a.values()}
    if necesare.intersection(lipsa):
        return None,lipsa
    def bani(a):
        return sum(ys[s][k]*NOMINAL/1e4 for k,s in a.items())
    b=p["brat"]["complet"]
    net=bani(b)
    martor=sum(sum(ys[s][k] for s in p["univers"])/len(p["univers"])*NOMINAL/1e4 for k in b) if not lipsa else None
    # Identitate pe scenariile LONG/SHORT. Termenul impar conține și finanțarea.
    directie=sum((1 if k=="long" else -1)*(ys[s]["long"]-ys[s]["short"])*NOMINAL/2e4 for k,s in b.items())
    comun=sum((ys[s]["long"]+ys[s]["short"])*NOMINAL/2e4 for s in b.values())
    if abs(net-directie-comun)>1e-7:
        raise ValueError("descompunere inconsistentă")
    net150=(net-sum(0.5*cost[s][k]*NOMINAL/1e4 for k,s in b.items())) if all(s in cost for s in b.values()) else None
    # [M25 §2.2] riscul ex ante: volatilitatea orară pe 24 h ÎNAINTE de decizie (numai date trecute), ales față de universul eligibil
    def _vol(sym):
        v=[r_[0] for r_ in c.execute("SELECT c FROM candles WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts",(sym,start-26*H,start-H))]
        if len(v)<12:
            return None
        rr=[math.log(v[i+1]/v[i]) for i in range(len(v)-1) if v[i]>0 and v[i+1]>0]
        return (sum(x*x for x in rr)/len(rr))**.5 if rr else None
    try:
        vu=sorted(x for x in (_vol(s_) for s_ in p["univers"]) if x)
        va=[_vol(s_) for s_ in b.values()]
        risc=dict(ales=[x for x in va],univers_median=vu[len(vu)//2] if vu else None)
        risc["raport"]=(max(va)/risc["univers_median"]) if (va and all(va) and risc["univers_median"]) else None
    except Exception:  # noqa: BLE001
        risc=dict(raport=None)
    return dict(net=net,n=len(b),activ_uniform=martor,selectie=net-martor if martor is not None else None,net_cost150=net150,risc_ex_ante=risc,
                directie_cu_finantare=directie,componenta_comuna=comun,
                lipsa_martor=lipsa,
                voce={v:dict(fara=bani(p["brat"][v]),delta=net-bani(p["brat"][v]),
                             schimbat=b!=p["brat"][v],prezenta=p["acoperire"][v],
                             **({"fara_total":bani(p["brat_total"][v]),"delta_total":net-bani(p["brat_total"][v]),
                                 "schimbat_total":b!=p["brat_total"][v]} if "brat_total" in p
                                and all(s_ in ys for a_ in p["brat_total"].values() for s_ in a_.values()) else {})) for v in VOCI},
                medii_univers=({k:sum(ys[s][k] for s in p["univers"])/len(p["univers"])*NOMINAL/1e4 for k in ("long","short")}
                               if not lipsa else None),
                etichete={s:ys[s] for s in p["univers"] if s in ys}),[]

def ciclu(db,dosar,clock=None):
    """O singură tranzacție SQLite în baza laterală. Ceasul de test este injectabil."""
    now=clock or (lambda:int(time.time()*1000))
    ms=now()
    t=ms//PAS*PAS
    Path(dosar).mkdir(parents=True,exist_ok=True)
    file=Path(dosar)/(VERS+".db")
    with closing(sqlite3.connect(file,timeout=2)) as w:
        _schema(w)
        w.execute("BEGIN IMMEDIATE")
        try:
            last=w.execute("SELECT MAX(t) FROM sloturi").fetchone()[0]
            if last is not None and t<last:
                raise ValueError("ceas în regresie")
            if last is not None and last==t and ms-w.execute("SELECT COALESCE(MAX(puls),0) FROM control").fetchone()[0]<240000:
                w.rollback()
                return {"slot":t,"stare":"deja_rulat"}
            if last is not None:
                for a in range(last+PAS,t,PAS):
                    w.execute("INSERT INTO sloturi VALUES(?,?,?,NULL,?)",(a,ms,"ratat","{}"))
            with closing(ro(db)) as c:
                out={"slot":t,"stare":"astept_ora","decontate":0,"incomplete":{}}
                if last==t:
                    out["stare"]="deja_rulat"
                elif ms-t>=DELA:
                    p=invata(c,t) if ms-t<PANA else {"stare":"nu se reconstituie"}
                    stamp=now()
                    if stamp<t or stamp-t>=PANA:
                        p={"stare":"ratat","motiv":"în afara ferestrei","pregatire":p["stare"]}
                    out["stare"]=p["stare"]
                    if p["stare"]!="astept_fotografie":
                        w.execute("INSERT INTO sloturi VALUES(?,?,?,?,?)",(t,stamp,p["stare"],_sha(p),_json(p)))
                for a,h,corp in w.execute("""SELECT t,sha,corp FROM sloturi WHERE stare='emis' AND t+?<?
                         AND t NOT IN (SELECT t FROM scoruri) ORDER BY t""",(PAS+H,ms)).fetchall():
                    p=json.loads(corp)
                    if _sha(p)!=h:
                        raise ValueError("amprentă predicție invalidă")
                    r,miss=_decont(c,p)
                    if miss:
                        out["incomplete"][str(a)]=len(miss)
                    else:
                        w.execute("INSERT INTO scoruri VALUES(?,?,?,?)",(a,now(),_sha(r),_json(r)))
                        out["decontate"]+=1
                w.execute("INSERT OR REPLACE INTO control VALUES(1,?,?)",(now(),_json(out)))
            w.commit()
            return out
        except Exception:
            w.rollback()
            raise

def raport(dosar,acum=None):
    ms=acum if acum is not None else int(time.time()*1000)
    f=Path(dosar)/(VERS+".db")
    if not f.exists():
        return dict(stare="încă nu a rulat",live=False)
    with closing(ro(f)) as c:
        pulse=c.execute("SELECT puls,eroare FROM control WHERE id=1").fetchone()
        if not pulse:
            return dict(stare="fără puls",live=False)
        out=dict(stare="întârziat" if ms-pulse[0]>20*60_000 else "simulare",live=False,
                 puls=pulse[0],control=json.loads(pulse[1]),generatii=[],istoric_evaluare=[],urmator=(ms//PAS+1)*PAS,
                 politica=VERS,verdict="experimental, fără promovare")
        spec="SELECT a.t,a.scris,a.stare,a.sha,a.corp,b.corp,b.sha FROM sloturi a LEFT JOIN scoruri b ON a.t=b.t ORDER BY a.t DESC"
        voci={v:dict(usd=0.,schimbari=0,termene_cu_date=0,usd_total=None) for v in VOCI}
        luate=laturi=0
        medii=[]
        total=uniform=n=terms=paired=delta=0
        out["pe_zi_de_maturizare"]={}
        for t,stamp,status,h,corp,rez,hr in c.execute(spec):
            p=json.loads(corp)
            if h and _sha(p)!=h:
                raise ValueError("amprentă invalidă")
            g=dict(t=t,scris=stamp,stare=status,sha=h,bare=p.get("bare"),randuri=p.get("randuri"),piete=p.get("piete"),
                   intrari=p.get("brat",{}).get("complet"),matur_la=p.get("matur_la"),net=None)
            if rez is not None:
                r=json.loads(rez)
                if _sha(r)!=hr:
                    raise ValueError("amprentă decontare invalidă")
                g.update(net=r["net"],n=r["n"],selectie=r["selectie"],stare="evaluat",voci=r["voce"])
                # M25. Istoricul compact al evaluării este independent de pagina ultimelor 100.
                if (ms//ZI-90)*ZI <= p["matur_la"] <= ms:
                    out["istoric_evaluare"].append(dict(t=t,stare="evaluat",matur_la=p["matur_la"],
                        net=r["net"],n=r["n"],selectie=r["selectie"],medii=r.get("medii_univers"),
                        sensuri=list((g.get("intrari") or {}).keys()),net150=r.get("net_cost150"),
                        risc_raport=(r.get("risc_ex_ante") or {}).get("raport"),lipsa_martor=len(r.get("lipsa_martor") or []),
                        sha_slot=h,sha_scor=hr))
                zi=datetime.fromtimestamp(p["matur_la"]/1000,timezone.utc).date().isoformat()
                z=out["pe_zi_de_maturizare"].setdefault(zi,dict(termene=0,pozitii=0,net=0.,directie_cu_finantare=0.,componenta_comuna=0.))
                z["termene"]+=1
                z["pozitii"]+=r["n"]
                for k in ("net","directie_cu_finantare","componenta_comuna"):
                    z[k]+=r[k]
                terms+=1
                total+=r["net"]
                if r["activ_uniform"] is not None:
                    paired+=1
                    uniform+=r["activ_uniform"]
                    delta+=r["selectie"]
                else:
                    g["lipsa_martor"]=len(r["lipsa_martor"])
                n+=r["n"]
                luate+=r["n"]; laturi+=2
                if r.get("medii_univers"):
                    medii.append(r["medii_univers"])
                for v,vals in r["voce"].items():
                    if "delta_total" in vals:
                        voci[v]["usd_total"]=(voci[v]["usd_total"] or 0.)+vals["delta_total"]
                    voci[v]["usd"]+=vals["delta"]
                    voci[v]["schimbari"]+=int(vals["schimbat"])
                    voci[v]["termene_cu_date"]+=int(vals["prezenta"]>0)
            elif status=="emis" and p["matur_la"]<ms:
                g["stare"]="decontare în așteptare"
            if status=="ratat":
                out.setdefault("termene_ratate",[]).append(dict(t=t,scris=stamp,motiv=p.get("motiv") or "fereastra de publicare depășită (pornire/repornire/blocaj)"))
            if len(out["generatii"])<100:
                out["generatii"].append(g)
        for v in voci.values():
            if not terms or (not v["termene_cu_date"] and not v["schimbari"]):
                v["usd"]=None
        # [M24 §5] martorul refuzului aleator la aceeași frecvență: fiecare latură luată cu probabilitatea k/n observată,
        # pe un activ uniform din univers (valoarea așteptată exactă, fără trageri)
        fr=luate/laturi if laturi else None
        out["refuz_aleator"]=(fr*sum(m["long"]+m["short"] for m in medii)) if (fr is not None and medii and len(medii)==terms) else None
        out["frecventa_luare"]=fr
        out.update(net=total if terms else None,uniform=uniform if paired else None,comparabile=paired,
                   selectie=delta if paired else None,pozitii=n,termene=terms,voci=voci)
        return out
