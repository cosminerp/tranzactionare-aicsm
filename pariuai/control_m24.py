"""M24. Diagnostic local, fără ordine. Rulare din rădăcină: python -m pariuai.control_m24 COPIE.db"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
import json
import math
import time

H=3_600_000
ZI=24*H
MOTIVE={"stop-loss":"stop_pierdere","stop de protecție a profitului":"stop_protectie",
        "timp expirat":"expirare","schimbare direcție":"schimbare"}
TIPURI=("pnl_realizat","comision_intrare","comision_iesire","finantare")

def _t(c,table):
    return bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(table,)).fetchone())

def _zi(t):
    return datetime.fromtimestamp(t/1000,timezone.utc).date().isoformat()

def _poz(js):
    p=json.loads(js)
    return sorted((x["symbol"],int(x["sens"]),float(x["w_cio"])) for x in p)

def _poz_cro(js):
    """Pozițiile cu ponderea aprobată de CRO; None dacă brațul nu are w_cro (decizie de dinaintea M24 sau CRO eșuat)."""
    p=json.loads(js)
    if any("w_cro" not in x for x in p):
        return None
    return sorted((x["symbol"],int(x["sens"]),float(x["w_cro"])) for x in p if float(x["w_cro"])>0)

def interval_zile(zile,seed=24,rep=4000):
    """Interval 95% al sumei, bootstrap circular pe blocuri de 7 zile (valorile marginale nu sunt aditive între roluri)."""
    import numpy as np
    v=np.array([zile[k] for k in sorted(zile)],float)
    n=len(v)
    if n<3:
        return None
    rng=np.random.default_rng(seed)
    i=(rng.integers(n,size=(rep,(n+6)//7,1))+np.arange(7))%n
    m=v[i.reshape(rep,-1)[:,:n]].sum(axis=1)
    return [round(float(x),4) for x in np.percentile(m,[2.5,97.5])]

def roluri(c,start,end):
    """Efect de propunere înainte de risc, ambele brațe la w_cio. Capital standard 1000 USD per birou."""
    roles={}
    if _t(c,"acad_roluri"):
        roles={a:dict(birou=b,rol=r,nume=n,serii={}) for a,b,r,n in c.execute(
            "SELECT analyst_id,desk,rol,nume FROM acad_roluri WHERE creat_la<=?",(end,))}
    ids={(x["birou"],x["rol"]):a for a,x in roles.items()}
    if not all(_t(c,k) for k in ("acad_decizii","acad_decizii_fara","lab_scenarii")):
        return dict(stare="lipsesc decizii pereche",agenti=roles)
    y={(t,s):(l,r) for t,s,l,r in c.execute("""SELECT ts,symbol,net_long_pb,net_short_pb
       FROM lab_scenarii WHERE ts>=? AND ts+?<=? AND h=6 AND ts%?=0""",(start,7*H,end,6*H))}
    def valoare(t,p):
        tot=0.
        for s,semn,w in p:
            a=y.get((t,s))
            if a is None or semn not in (-1,1) or not math.isfinite(w) or w<0:
                return None
            b=a[0 if semn==1 else 1]
            if b is None or not math.isfinite(b):
                return None
            tot+=w*b*1000./1e4
        return tot
    rows=c.execute("""SELECT d.ts,d.desk,f.rol,d.provenienta,d.pozitii,f.pozitii,f.schimbat,d.surse
       FROM acad_decizii d JOIN acad_decizii_fara f USING(ts,desk,model)
       WHERE d.model='coord-ctl-1' AND d.h=6 AND d.ts>=? AND d.ts+?<=? AND d.ts%?=0
       AND d.emis_la<=? AND d.actualizat_la<=? AND d.stare='complete'
       ORDER BY d.ts,d.desk,f.rol""",(start,7*H,end,6*H,end,end))
    for t,b,r,prov,pl,pf,old,surse in rows:
        if str(r).startswith("dublu-"):
            continue
        a=ids.get((b,r),b+"-"+r)
        item=roles.setdefault(a,dict(birou=b,rol=r,nume=a,serii={}))
        # Nu atribuim zero unui canal pe care decide_ctl nu îl poate elimina.
        if r in ("R04","R05"):
            item["motiv"]="cost și finanțare fără test complet de eliminare în coord-ctl-1"
            continue
        model=(json.loads(surse or "{}").get("folosite") or {}).get(r)
        if not model:
            item["fara_emisie"]=item.get("fara_emisie",0)+1
            continue
        cheie=str(prov or "necunoscut")+" / "+str(model)
        x=item["serii"].setdefault(cheie,dict(perechi=0,lipsa=0,modificate=0,
               schimbari_omise=0,cu_usd=None,fara_usd=None,delta_usd=None))
        if not pl or not pf:
            x["lipsa"]+=1
            continue
        l,f=_poz(pl),_poz(pf)
        v,z=valoare(t,l),valoare(t,f)
        if v is None or z is None:
            x["lipsa"]+=1
            continue
        x["perechi"]+=1
        x["modificate"]+=int(l!=f)
        x["schimbari_omise"]+=int(l!=f and not old)
        for k,bani in (("cu_usd",v),("fara_usd",z),("delta_usd",v-z)):
            x[k]=(x[k] or 0.)+bani
        # [M24 B] post-CRO: ambele brațe cu ponderile aprobate de același control, fiecare cu pierderile lui; braț incomplet → necunoscut
        lc,fc=_poz_cro(pl),_poz_cro(pf)
        vc=valoare(t,lc) if lc is not None else None
        zc=valoare(t,fc) if fc is not None else None
        x.setdefault("post_cro_perechi",0); x.setdefault("post_cro_necunoscut",0); x.setdefault("post_cro_delta_usd",None)
        if vc is None or zc is None:
            x["post_cro_necunoscut"]+=1
        else:
            x["post_cro_perechi"]+=1
            x["post_cro_delta_usd"]=(x["post_cro_delta_usd"] or 0.)+vc-zc
        x.setdefault("zile",{})
        zd=x["zile"].setdefault(_zi(t),0.)
        x["zile"][_zi(t)]=zd+(v-z)
    for a in roles.values():
        a["stare"]="perechi evaluate" if any(r["perechi"] for r in a["serii"].values()) else "fără perechi complete"
        for r in a["serii"].values():
            r["interval_95_delta_usd"]=interval_zile(r.pop("zile",{}))
    return dict(agenti=roles,numar=len(roles),cu_perechi=sum(a["stare"]=="perechi evaluate" for a in roles.values()),
                metoda="coord-ctl-1, înainte de CRO pe ambele brațe, 1000 USD/birou, intervale de 6h fără suprapunere, separat pe proveniență. Etichete de scenariu, fără verdict.")

def episoade(c,start,end):
    if not all(_t(c,k) for k in ("trades","m15_intentii","jurnal_contabil")):
        return dict(stare="tabele M15 insuficiente")
    j=defaultdict(Counter)
    comp=set()
    zile=defaultdict(Counter)
    prag=start-60_000
    t=c.execute("""SELECT id,symbol,side,entry_ts,exit_ts,reason,stop,exit FROM trades WHERE mode='simulare'
       AND entry_ts<=? AND (exit_ts>=? OR exit_ts IS NULL) ORDER BY entry_ts,id""",(end,prag)).fetchall()
    ids={x[0] for x in t}
    its=defaultdict(list)
    for i,s,sens,b,tip in c.execute("""SELECT trade_id,simbol,sens,bara_ts,tip FROM m15_intentii
        WHERE stare='executat' AND ts<=?""",(end,)):
        if i in ids:
            its[i].append((s,'long' if sens==1 else 'short' if sens==-1 else '?',b,tip))
    for i,ts,k,v,note in c.execute("""SELECT trade_id,ts,tip,suma_usd,nota FROM jurnal_contabil
        WHERE mod='simulare' AND ts<=? ORDER BY ts,id""",(end,)):
        if "M23 compensare" in (note or ""):
            comp.add(i)
        if ts>=start:
            zile[_zi(ts)][k]+=Decimal(str(v))
        if i in ids and k in TIPURI:
            j[i][k]+=Decimal(str(v))
    out=[]
    prev={}
    conflict=[]
    sums=defaultdict(list)
    for i,s,side,te,tx,r,sl,px in t:
        ok=len(its[i])==1 and its[i][0][:2]==(s,side)
        if its[i] and not ok:
            conflict.append(i)
        a=prev.get(s)
        prev[s]=(i,side,tx,r,ok)
        if not ok or not tx or tx<start or tx>end:
            continue
        dt=te-a[2] if a and a[2] else None
        cat="fara_reintrare_60s"
        if dt is not None and 0<=dt<=60000 and a[1]==side:
            cat=MOTIVE.get(a[3],"alt_motiv") if a[4] else "predecesor_neconfirmat_M15"
        elif a and (dt is None or dt<0):
            cat="suprapunere_de_verificat"
        incert=i in comp or "orfan" in (r or "").lower()
        complet=all(k in j[i] for k in TIPURI[:3]) and not incert
        net=float(sum(j[i].values())) if complet else None
        b=its[i][0][2]
        stop=r in ("stop-loss","stop de protecție a profitului")
        item=dict(id=i,simbol=s,sens=side,tip=its[i][0][3],intrare=te,iesire=tx,motiv=r,
                  stop_din_tabel=sl,pret_iesire=px,precedenta=a[0] if a else None,dupa=cat,
                  interval_ms=dt,net_usd=net,finantare_in_registru="finantare" in j[i],
                  reconstituit=incert,stop_declarat=stop,traiectorie_stop="necunoscută" if stop else None,
                  bara_dupa_stop=(b+H>a[2]) if b is not None and cat.startswith("stop_") else None)
        out.append(item)
        sums[cat].append(net)
    rez={k:dict(n=len(v),cu_net=sum(x is not None for x in v),net_usd=sum(v) if None not in v else None) for k,v in sums.items()}
    return dict(episoade=out,pe_motiv_anterior=rez,conflicte=conflict,
                fluxuri_zilnice_cont_simulare={d:{k:float(n) for k,n in a.items()} for d,a in zile.items()},
                nota="Episoade închise M15, după motivul precedent. Fluxurile de numerar ale întregii simulări includ hedge separat. Nu sunt variația equity. Fără a scădea încă o dată spreadul.")

def compensare(*,motiv,stop,confirmat,aceeasi_cotatie,risc_ok,avantaj_pb,vechi,nou,
               varsta_ms,extensie_ms,limita_ms):
    """Calcul izolat în loturi întregi semnate. Niciodată ordin sau amânare a protecției."""
    if type(vechi) is not int or type(nou) is not int or not vechi:
        raise ValueError("loturi întregi, poziție curentă nenulă")
    ok=(motiv=="timp expirat" and stop is False and confirmat is True and aceeasi_cotatie is True
        and risc_ok is True and isinstance(avantaj_pb,(int,float)) and math.isfinite(avantaj_pb)
        and avantaj_pb>0 and vechi*nou>0 and all(type(x) is int for x in (varsta_ms,extensie_ms,limita_ms))
        and varsta_ms>=0 and extensie_ms>0 and varsta_ms+extensie_ms<=limita_ms)
    if not ok:
        return dict(comun=0,delta=-vechi,actiune="fara_compensare")
    return dict(comun=min(abs(vechi),abs(nou)),delta=nou-vechi,actiune="diferenta",varsta_initiala=varsta_ms)

def raport(c,end,zile=7):
    start=(end//ZI-zile)*ZI
    out=dict(de_la=start,pana_la=end)
    for name,fn in (("roluri",roluri),("m15",episoade)):
        try:
            out[name]=fn(c,start,end)
        except Exception as exc:
            out[name]={"eroare":str(exc)}
    return out

if __name__=="__main__":
    from .invata_m24 import ro
    from contextlib import closing
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("copie")
    parser.add_argument("--end-ms",type=int,default=int(time.time()*1000))
    a=parser.parse_args()
    with closing(ro(a.copie)) as c:
        print(json.dumps(raport(c,a.end_ms),indent=2,ensure_ascii=False,allow_nan=False))

def actualizeaza(db,dosar,clock=None):
    """O singură fotografie pe interval, după salvarea predicțiilor, în afara tranzacției lor."""
    from .invata_m24 import ro
    from contextlib import closing
    from pathlib import Path
    import tempfile
    now=clock or (lambda:int(time.time()*1000))
    ms=now()
    t=ms//(6*H)*(6*H)
    folder=Path(dosar)
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/"control.json"
    if file.exists():
        try:
            if json.loads(file.read_text(encoding="utf-8"))["termen"]==t:
                return False
        except (ValueError,KeyError):
            pass
    with closing(ro(db)) as c:
        data=raport(c,ms)
    data["termen"]=t
    with tempfile.NamedTemporaryFile(mode="w",dir=folder,encoding="utf-8",delete=False) as f:
        tmp=Path(f.name)
        json.dump(data,f,ensure_ascii=False,allow_nan=False)
    try:
        tmp.replace(file)
    finally:
        tmp.unlink(missing_ok=True)
    return True
