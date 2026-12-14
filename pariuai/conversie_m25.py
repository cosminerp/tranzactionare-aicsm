"""Numai citire. Direcția mișcării pe durata deținerii și rezultatul net, pe aceleași episoade M15."""
from collections import defaultdict
import math

def episod(sens, executii, jurnal):
    if sens not in (1,-1) or len(executii)<2:
        raise ValueError("execuții absente")
    if executii[0][0]!="intrare" or executii[-1][0]!="iesire":
        raise ValueError("capete lipsă")
    if any(x[0] not in ("adaugare","reducere") for x in executii[1:-1]):
        raise ValueError("succesiune invalidă")
    mid=brut=poz=0.
    for i,(f,d,q,m,src,px) in enumerate(executii):
        if src!="cotatie" or not all(v is not None and math.isfinite(v) and v>0 for v in (m,q,px)):
            raise ValueError("lipsă cotație sau volum")
        if d!=(sens if f in ("intrare","adaugare") else -sens):
            raise ValueError("sens inconsistent")
        poz+=d*q
        if i<len(executii)-1 and poz*sens<=0:
            raise ValueError("traseu invalid")
        mid-=d*q*m
        brut-=d*q*px
    if abs(poz)>1e-8:
        raise ValueError("cantitate nereconciliată")
    for k in ("pnl_realizat","comision_intrare","comision_iesire"):
        if k not in jurnal:
            raise ValueError("registru incomplet")
    if not all(v is not None and math.isfinite(v) for v in jurnal.values()):
        raise ValueError("flux invalid")
    if abs(brut-jurnal["pnl_realizat"])>.01:
        raise ValueError("execuții diferite de registru")
    taxe=jurnal["comision_intrare"]+jurnal["comision_iesire"]
    fin=jurnal.get("finantare",0.)
    net=jurnal["pnl_realizat"]+taxe+fin
    # Mișcare a pieței la cantitatea inițială, separată de efectul adăugărilor și al reducerilor.
    simplu=sens*executii[0][2]*(executii[-1][3]-executii[0][3])
    return dict(miscare=simplu,redimensionare=mid-simplu,executie=brut-mid,
                abatere=jurnal["pnl_realizat"]-brut,taxe=taxe,finantare=fin,net=net)

def sumar(rows):
    n=len(rows)
    plus=[r["net"] for r in rows if r["net"]>0]
    minus=[r["net"] for r in rows if r["net"]<0]
    return dict(n=n, pozitive_net=len(plus),directie_favorabila=sum(r["miscare"]>1e-9 for r in rows),
                favorabile_fara_profit=sum(r["miscare"]>1e-9 and r["net"]<=0 for r in rows),
                medie_plus=sum(plus)/len(plus) if plus else None,medie_minus=sum(minus)/len(minus) if minus else None,
                medie_net=sum(r["net"] for r in rows)/n if n else None,
                **{k:round(math.fsum(r[k] for r in rows),7) for k in rows[0]} if rows else {"net":None})

def raport(c,start,end):
    ore={r[0]:(r[1],r[2]) for r in c.execute("SELECT id,entry_ts,exit_ts FROM trades WHERE mode='simulare' AND exit_ts>? AND exit_ts<=?",(start,end))}
    tr=c.execute("""SELECT t.id,t.symbol,t.side,t.reason,i.simbol,i.sens,i.tip
         FROM trades t JOIN m15_intentii i ON i.trade_id=t.id AND i.stare='executat'
         WHERE t.mode='simulare' AND t.exit_ts>? AND t.exit_ts<=? ORDER BY t.id""",(start,end)).fetchall()
    ids=defaultdict(list)
    for i,*row in tr: ids[i].append(row)
    ex=defaultdict(list)
    j=defaultdict(dict)
    for a in range(0,len(ids),400):
        keys=list(ids)[a:a+400]
        ph=','.join('?'*len(keys))
        for i,sym,f,d,q,m,src,px in c.execute(f"""SELECT trade_id,simbol,faza,sens,cantitate,mijloc,sursa_mijloc,pret_executie
              FROM executii WHERE mod='simulare' AND trade_id IN ({ph}) AND ts<=? ORDER BY ts,rowid""",(*keys,end)):
            ex[i].append((f,d,q,m,src if sym==ids[i][0][0] else None,px))
        for i,k,v in c.execute(f"""SELECT trade_id,tip,SUM(suma_usd) FROM jurnal_contabil WHERE mod='simulare'
               AND trade_id IN ({ph}) AND ts<=? GROUP BY trade_id,tip""",(*keys,end)):
            j[i][k]=v
    groups=defaultdict(list)
    bad={}
    detail=[]
    for i,links in ids.items():
        sym,side,reason,s2,sd,tip=links[0]
        if len(links)!=1 or sym!=s2 or (side,sd) not in (("long",1),("short",-1)) or "orfan" in (reason or "").lower():
            bad[str(i)]="intenție neclară sau compensare"
            continue
        try:
            r=episod(sd,ex[i],j[i])
        except ValueError as e:
            bad[str(i)]=str(e)
            continue
        te,tx=ore.get(i,(None,None))
        trece_ora = te is not None and tx is not None and (tx//3_600_000) > (te//3_600_000)
        # o poziție ținută peste o oră întreagă are decontări de finanțare obligatorii; lipsa lor nu e „zero”
        fin_lipsa = trece_ora and "finantare" not in j[i]
        detail.append(dict(id=i,simbol=sym,tip=tip,motiv=reason,finantare_inregistrata="finantare" in j[i],finantare_lipsa=fin_lipsa,**r))
        for name in ("Total","tip / "+str(tip),"ieșire / "+str(reason),side):
            groups[name].append(r)
    # [M25 §2.5] câte un exemplu anonimizat pe fiecare cauză întâlnită (fără ID și simbol; numai forma execuțiilor și sumele)
    exemple={}
    for k,(i,mot) in enumerate(bad.items()):
        if mot in exemple:
            continue
        e=ex.get(int(i),[])
        exemple[mot]=dict(episod=f"E{len(exemple)+1}",faze=[f for f,*_ in e],surse_mijloc=sorted({str(x[4]) for x in e}),
                          registru={a:round(b,4) for a,b in j.get(int(i),{}).items()})
    for d in detail:
        if d["finantare_lipsa"] and "finanțare obligatorie neînregistrată" not in exemple:
            exemple["finanțare obligatorie neînregistrată"]=dict(episod="F1",net_fara_finantare=round(d["net"],4),
                                                                   nota="netul acestui episod e incomplet: finanțarea lipsă nu e zero")
    try:
        rc=c.execute("SELECT sold_registru,numerar,abatere FROM reconciliere WHERE mod='simulare' ORDER BY ts DESC LIMIT 1").fetchone()
    except Exception:
        rc=None
    return dict(de_la=start,pana_la=end,total=len(ids),excluse=bad,episoade=detail,exemple_pe_cauza=exemple,
                acoperire=dict(analizate=len(detail),excluse=len(bad),total=len(ids),
                               finantare_lipsa=sum(d["finantare_lipsa"] for d in detail)),
                abatere_registru=None if rc is None else dict(sold_registru=rc[0],numerar=rc[1],abatere=rc[2],
                    nota="abaterea registru–numerar (−1,054675 USD de la repornirea din 13.12 09:19 UTC) e în cont, nu în episoade; hedge-ul e separat"),
                grupe={k:sumar(v) for k,v in groups.items()},
                nota="M15 închise în 7 zile mobile, fără hedge. Direcția urmărește cotațiile de la intrare la ieșire. Grupele se suprapun. Finanțarea reprezintă numai fluxurile înregistrate.")


def intrari_m15(c, start, end, fee=0.0005):
    """[M25 §2.3] Numai intrările M15: sensul efectiv și ora fiecărei intrări; netul la +6 h, la +24 h (estimare pe închiderea orară,
    sursa marcată; fără finanțare, care nu e observată pentru ieșiri ipotetice) și netul la ieșirea efectivă (registru). Diferit de
    acuratețea predicțiilor pe 6 h ale tuturor piețelor: aici e direcția observată pe pozițiile luate."""
    H=3_600_000
    rows=c.execute("""SELECT t.id,t.symbol,t.side,t.size,t.entry_ts,t.entry,t.exit_ts,t.exit,i.tip FROM trades t
         JOIN m15_intentii i ON i.trade_id=t.id AND i.stare='executat' WHERE t.mode='simulare' AND t.entry_ts>? AND t.entry_ts<=?
         ORDER BY t.entry_ts""",(start,end)).fetchall()
    def pret(sym,ts):
        r=c.execute("SELECT c FROM candles WHERE symbol=? AND ts=?",(sym,(int(ts)//H-1)*H)).fetchone()
        return float(r[0]) if r and r[0] else None
    out=[]
    for tid,sym,side,q,te,pe,tx,px,tip in rows:
        s=1 if side=="long" else -1
        o=dict(sens=s,tip=tip,intrare_ts=te,sursa="închidere orară (estimare); fără finanțare")
        for h in (6,24):
            if te+h*H>end:
                o[f"net{h}"]=None; o[f"stare{h}"]="nematur"; continue
            p=pret(sym,te+h*H)
            if p is None:
                o[f"net{h}"]=None; o[f"stare{h}"]="cotație lipsă (fără completare)"; continue
            o[f"net{h}"]=s*q*(p-pe)-fee*q*(pe+p)
            o[f"directie{h}"]=s*(p-pe)>0
        j=dict(c.execute("SELECT tip,SUM(suma_usd) FROM jurnal_contabil WHERE trade_id=? AND mod='simulare' GROUP BY tip",(tid,)).fetchall())
        if tx is not None and "pnl_realizat" in j:
            o["net_iesire"]=sum(v for k,v in j.items() if k in ("pnl_realizat","comision_intrare","comision_iesire","finantare"))
            o["directie_iesire"]=s*(px-pe)>0
        out.append(o)
    def rez(k,dk):
        v=[o for o in out if o.get(k) is not None]
        return dict(n=len(v),net=round(sum(o[k] for o in v),4) if v else None,
                    directie_favorabila=round(sum(bool(o.get(dk)) for o in v)/len(v),4) if v else None)
    sumar={"6h":rez("net6","directie6"),"24h":rez("net24","directie24"),"iesire_efectiva":rez("net_iesire","directie_iesire")}
    pe_tip={}
    for t in sorted({o["tip"] for o in out}):
        sub=[o for o in out if o["tip"]==t]
        pe_tip[t]={k:dict(n=sum(o.get(k) is not None for o in sub),net=round(sum(o[k] for o in sub if o.get(k) is not None),4))
                   for k in ("net6","net24","net_iesire")}
    return dict(de_la=start,pana_la=end,intrari=len(out),sumar=sumar,pe_tip=pe_tip,
                nota="Direcția observată pe pozițiile luate (până la ieșire) nu e acuratețea predicției pe 6 h. +6 h / +24 h: estimări pe "
                     "închiderea orară, comision pe ambele laturi, fără finanțare; ieșirea efectivă: registrul contabil.")
