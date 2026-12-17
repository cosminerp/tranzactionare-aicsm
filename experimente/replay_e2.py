"""Protocolul E2 utilizează doar instantaneul anonimizat, fără acces la profilul simulatorului."""
from pathlib import Path
import collections, sqlite3, json, hashlib, time, math, random, datetime as dt, statistics
import numpy as np
from pariuai.tranzactionabil_m31 import esantioane,estimeaza,alegeri
from pariuai.filtru_e2 import H,semnal,invata,clasare,lichidare,N

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"rapoarte/E2"
plan=json.loads((ROOT/"experimente/e2_plan.json").read_text(encoding="utf-8"))
def sec(s):
    return int(dt.datetime.fromisoformat(s).timestamp())
D=24*H
START=sec(plan["inceput_test"])
END=sec(plan["sfarsit_exclusiv"])
CAL=START-7*D
TRAIN=CAL-35*D
UNIT=plan["slot"]
CAP=plan["capital"]
SEED=plan["seed"]


def scrie(path,x):
    path.write_text(json.dumps(x,ensure_ascii=False,allow_nan=False,indent=2,default=lambda v:v.item()),encoding="utf-8")


def date(db):
    cl,quotes,rates={},{},{}
    for k,t,p,b,a,f in db.execute("SELECT * FROM piata ORDER BY simbol,ora"):
        t//=1000
        if k not in cl:
            cl[k],quotes[k],rates[k]={},{},{}
        if p and p>0:cl[k][t]=p
        if b and a and 0<b<=a:quotes[k][t]=(b,a)
        if f is not None:rates[k][t]=f
    return cl,quotes,rates


def propuneri(cl,quotes,rates):
    ids={"PF_"+k.split("/")[0]+"USD":k for k in sorted(cl)}
    ist={i:cl[k] for i,k in ids.items()}
    assert len(ist)==len(cl)
    lot=collections.defaultdict(list)
    cnt=collections.Counter()
    for faza in range(6):
        # O matrice per fază. Numai datele anterioare intră în trăsăturile fiecărei ore.
        tt,k,f,y=esantioane(ist,END-(6-faza)*H)
        for t0 in range(TRAIN,END,7*D):
            tr=(tt>=t0-120*D)&(tt+7*H<t0)&np.isfinite(y)
            ev=(tt>=t0)&(tt<t0+7*D)
            if tr.sum()<1000 or not ev.any():continue
            pp,amp,_=estimeaza(f[tr],y[tr],f[ev])
            sens=alegeri(pp,amp)
            ind=np.flatnonzero(ev)
            cnt["evaluate"]+=int(sum(ev))
            cnt["semnale"]+=int(sum(sens!=0))
            if t0>=START:
                cnt["evaluate_test"]+=int(sum(ev))
                cnt["semnale_test"]+=int(sum(sens!=0))
            for j in np.flatnonzero(sens):
                i=ind[j]
                t=int(tt[i])
                name=ids[k[i]]
                s=int(sens[j])
                v=semnal(t,name,s,float(pp[j,2 if s>0 else 0]),float(amp[j]),cl[name],quotes[name],rates[name])
                if v is not None:
                    lot[t].append(v)
                else:
                    cnt["intrari_incomplete_test" if t>=START else "intrari_incomplete_dev"]+=1
    return lot,dict(cnt)


def rezultat(v,q,r):
    t,k,s=v["t"],v["k"],v["s"]
    return lichidare(s,[q[k].get(t+j*H,(math.nan,math.nan)) for j in range(7)],
                     [r[k].get(t+j*H,math.nan) for j in range(1,7)])


def antreneaza(lot,q,r):
    def grup(de,la):
        a=[]
        for t in range(de,la-8*H,H):
            for v in lot[t]:
                y=rezultat(v,q,r)
                if y is not None:
                    a.append(dict(v,r=y))
        return a
    tr,cal=grup(TRAIN,CAL),grup(CAL,START)
    assert len(tr)>100 and len(cal)>30
    return invata(tr,cal)


def evalueaza(rows,de=START,la=END):
    ar=[v for v in rows if de<=v["t"]<la]
    ok=[v for v in ar if v["r"] is not None]
    eq=np.zeros((la-de)//H+8)
    exp=np.zeros_like(eq)
    zile=np.zeros((la-de)//D)
    vnet=[]
    sume=collections.Counter()
    for v in ok:
        res=v["r"]
        for k in ("brut","spread","alunecare","taxe","finantare","cost","net"):
            sume[k]+=res[k]*UNIT/1e4
        pnl=res["net"]*UNIT/1e4
        vnet.append(pnl)
        i=(v["t"]-de)//H+1
        j=i+res["ore"]
        eq[i:j]+=np.asarray(res["marcaje"][:-1])*UNIT/1e4
        eq[j:]+=pnl
        exp[i:j]+=UNIT
        zile[(v["t"]-de)//D]+=pnl
    eq+=CAP
    assert abs(eq[-1]-CAP-sum(vnet))<1e-6 and max(exp)<=UNIT*6*N and min(eq)>max(exp)
    bune=[y for y in vnet if y>0]
    rele=[y for y in vnet if y<0]
    n=len(ok)
    def med(x):return statistics.mean(x) if x else None
    rez=dict(emise=len(ar),n=n,lipsa=len(ar)-n,castig=len(bune),pierderi=len(rele),zero=n-len(bune)-len(rele),
        rata=len(bune)/n if n else None,medie_castig=med(bune),medie_pierdere=med(rele),pe_pozitie=med(vnet),
        net=sum(vnet),brut=sume["brut"],cost=sume["cost"],detaliu=dict(sume),zile=zile.tolist(),
        profit_factor=sum(bune)/(-sum(rele)) if rele else None,
        maxdd=float(max(1-eq/np.maximum.accumulate(eq))),exp_max=float(max(exp)),risc_max=float(max(exp)*.012),
        pozitive_brut=sum(v["r"]["brut"]>0 for v in ok),stopuri=sum(v["r"]["stop"] for v in ok),
        numerar_ore=int(sum(exp==0)),cost_50=sum(vnet)-.5*sum((v["r"]["cost"]-min(0,v["r"]["finantare"]))*UNIT/1e4 for v in ok),
        fara_top5=float(sum(sorted(zile)[:-5])) if len(zile)>5 else None,curba=eq.tolist())
    return rez


def ci(z):
    if len(z)<6:return None
    n=len(z)
    rng=np.random.default_rng(SEED)
    j=rng.integers(0,n-2,(4000,(n+2)//3))
    idx=(j[:,:,None]+np.arange(3)).reshape(4000,-1)[:,:n]
    return np.quantile(np.asarray(z)[idx].sum(1),[.025,.975]).tolist()


def jurnal(db):
    db.row_factory=sqlite3.Row
    ep=[dict(v) for v in db.execute("SELECT * FROM episoade ORDER BY intrare")]
    db.row_factory=None
    def bilant(x):
        p=[v["net"] for v in x]
        return dict(n=len(x),bune=sum(y>0 for y in p),rele=sum(y<0 for y in p),zero=sum(y==0 for y in p),
                    net=sum(p),cost_executie=sum(v["cost_executie"] for v in x),brut_fills=sum(v["realizat"] for v in x),
                    taxe=-sum(v["comision_intrare"]+v["comision_iesire"] for v in x),finantare=sum(v["finantare"] for v in x),
                    inversate=sum(v["realizat"]+v["cost_executie"]>0 and v["net"]<=0 for v in x))
    bun=[v for v in ep if v["stare"]=="decontat"]
    alte=[v for v in ep if v["stare"]=="executii_neconfirmate"]
    net_alte=sum(v["realizat"]+v["comision_intrare"]+v["comision_iesire"]+v["finantare"] for v in alte)
    for v in bun:
        assert abs(v["net"]-(v["realizat"]+v["comision_intrare"]+v["comision_iesire"]+v["finantare"]))<1e-6
    castig=sorted([v for v in bun if v["net"]>0],key=lambda v:-v["net"])
    scrie(OUT/"pozitii_profitabile.json",castig)
    return dict(total=bilant(bun),cohorte={k:bilant([v for v in bun if v["cohorta"]==k]) for k in sorted(set(v["cohorta"] for v in bun))},
        stare=dict(collections.Counter(v["stare"] for v in ep)),alte_fluxuri=net_alte,
        suma_fluxuri_cu_finantare=sum(v["net"] for v in bun)+net_alte,primele=castig[:10])


def compara(selection,ref):
    def chei(a):return {(v["t"],v["k"],v["s"]):v["r"]["net"]*UNIT/1e4 for v in a if v["r"] is not None}
    a,b=chei(selection),chei(ref)
    ev=[-b[k] for k in b.keys()-a.keys() if b[k]<0]
    rat=[b[k] for k in b.keys()-a.keys() if b[k]>0]
    noi=[a[k] for k in a.keys()-b.keys()]
    delta=sum(ev)-sum(rat)+sum(noi)
    assert abs(sum(a.values())-sum(b.values())-delta)<1e-7
    return dict(pierderi_evitate=[len(ev),sum(ev)],castiguri_ratate=[len(rat),sum(rat)],
                adaugate=[len(noi),sum(noi)],delta=delta)

def executa():
    inceput=time.monotonic()
    sursa=OUT/"istoric_anonim.sqlite"
    meta=json.loads((OUT/"manifest_export.json").read_text(encoding="utf-8"))
    with sursa.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==meta["sha256"]
    assert meta["sha_plan"]==hashlib.sha256((ROOT/"experimente/e2_plan.json").read_bytes()).hexdigest()
    db=sqlite3.connect(sursa.as_uri()+"?mode=ro&immutable=1",uri=True)
    j=jurnal(db)
    cl,q,r=date(db)
    db.close()
    print("Date",len(cl),flush=True)
    lot,cnt=propuneri(cl,q,r)
    model=antreneaza(lot,q,r)
    print("Exemple",cnt,model["n"],model["n_cal"],flush=True)
    sel={"M31":[],"Fix":[],"E2":[],"Numerar":[]}
    randomi=[[] for _ in range(200)]
    simul=random.Random(SEED)
    semnale=[]
    for t in range(START,END,H):
        a=lot[t]
        z=clasare(a,model)
        for k,rows in z.items():
            sel[k].extend(rows)
        for sens in (-1,1):
            pool=sorted([v for v in a if v["s"]==sens],key=lambda v:v["k"])
            cnt_s=sum(v["s"]==sens for v in z["E2"])
            for b in randomi:
                b.extend(simul.sample(pool,cnt_s))
        for v in a:
            v["selectii"]=[k for k,rows in z.items() if any(x is v for x in rows)]
            semnale.append(v)
    # Salvăm predicțiile și modelul înainte de calculul ieșirilor din lotul de evaluare.
    scrie(OUT/"model_e2.json",model)
    scrie(OUT/"decizii_e2.json",[{k:x for k,x in v.items() if k!="x"} for v in semnale])
    for v in semnale:
        v["r"]=rezultat(v,q,r)
    scrie(OUT/"pozitii_e2.json",[{k:x for k,x in v.items() if k!="x"} for v in sel["E2"]])
    val=[v for v in semnale if v["r"]]
    diag=dict(propuse=len(semnale),complete=len(val),zile=14,ore=(END-START)//H,
              ore_semnal=len(set(x["t"] for x in semnale)),instrumente=len(set(x["k"] for x in semnale)),
              instrumente_istoric=sum(len(v)>73 for v in cl.values()),instrumente_cu_cotatii=sum(bool(v) for v in q.values()),
              mae_30=statistics.mean(abs(v["r"]["cost"]-30) for v in val),
              mae_E2=statistics.mean(abs(v["r"]["cost"]-v["cost"]) for v in val),
              brier=statistics.mean((v["p_cal"]-int(v["r"]["net"]>0))**2 for v in val),
              pret_estimare=statistics.mean(v["cost"] for v in val),
              cost_observat=statistics.mean(v["r"]["cost"] for v in val))
    fin={k:evalueaza(a) for k,a in sel.items()}
    zile_r=[]
    for a in randomi:
        assert len(a)==len(sel["E2"])
        z=np.zeros(14)
        for v in a:
            if v["r"]:z[(v["t"]-START)//D]+=v["r"]["net"]*UNIT/1e4
        zile_r.append(z)
    r_net=np.array(zile_r).sum(1)
    control=dict(medie=float(r_net.mean()),min_5_max_95=np.quantile(r_net,[.05,.95]).tolist(),
                 fractie_depasita=float((r_net<fin["E2"]["net"]).mean()),repetari=len(randomi),
                 acoperire_medie=statistics.mean(sum(v["r"] is not None for v in a) for a in randomi),
                 delta_95=ci(np.subtract(fin["E2"]["zile"],np.mean(zile_r,axis=0))))
    comparatii={k:dict(**compara(sel["E2"],sel[k]),interval95=ci(np.subtract(fin["E2"]["zile"],fin[k]["zile"]))) for k in ("M31","Fix","Numerar")}
    ferestre={}
    for zile in (1,3,7,14):
        ferestre[str(zile)]={k:{col:x for col,x in evalueaza(a,END-zile*D,END).items() if col!="curba"} for k,a in sel.items()}
    rez=dict(versiune=plan["id"],plan=plan,export=meta,jurnal=j,inceput=START,final_exclusiv=END,
        acoperire=cnt,model=dict(n=model["n"],n_cal=model["n_cal"]),diagnostic=diag,conturi=fin,comparatii=comparatii,
        aleator=control,ferestre=ferestre,calcul_s=time.monotonic()-inceput,autorizare=False,
        natura="Simulare retrospectivă la oră pe prețuri Kraken, cu cotare bid/ask, taxă și alunecare de simulator, finanțare istorică.")
    scrie(OUT/"TAI_M32_E2.json",rez)
    print(diag)
    for k,obj in fin.items():
        print(k,{v:obj[v] for v in ("emise","n","lipsa","castig","net","brut","cost","maxdd","cost_50","fara_top5")})
    print(control,comparatii)


if __name__=="__main__":
    executa()
