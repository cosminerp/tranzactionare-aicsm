"""Costuri și estimări M32-E2. Bibliotecă independentă de broker și de motor."""
import math
import statistics
import numpy as np

H = 3600
V = "M32-E2-v1"
COM = .0005
SLIP = .0003
STOP = 120.
N = 5


def cost_anticipat(sens, spread, uzual, fin6):
    return 16. + (spread + uzual) / 2 + sens * fin6


def lichidare(sens, traseu, rate):
    """Traseu de 7 bid/ask de la T+1h la T+7h. Ratele corespund perioadelor deținute."""
    if sens not in (-1, 1) or len(traseu)!=7 or len(rate)!=6:
        return None
    marks=[]
    fin=0.
    for j,(b,a) in enumerate(traseu):
        if not (math.isfinite(b) and math.isfinite(a) and 0<b<=a):
            return None
        mid=(a+b)/2
        if not j:
            ref=mid
            q0=a if sens>0 else b
            entry=q0*(1+sens*SLIP)
        else:
            if not math.isfinite(rate[j-1]):
                return None
            fin+=sens*rate[j-1]*mid/entry*10000
        q1=b if sens>0 else a
        px=q1*(1-sens*SLIP)
        fees=(entry+px)*COM/entry*10000
        gross=sens*(mid-ref)/entry*10000
        spread=sens*((q0-ref)+(mid-q1))/entry*10000
        slip=sens*((entry-q0)+(q1-px))/entry*10000
        bilateral=sens*(q1-q0)/q0*10000
        net=sens*(px-entry)/entry*10000-fees-fin
        assert abs(gross-spread-slip-fees-fin-net)<1e-6
        marks.append(net)
        if j and (bilateral<=-STOP or j==6):
            return {"brut":gross,"spread":spread,"alunecare":slip,"taxe":fees,"finantare":fin,
                    "cost":gross-net,"net":net,"ore":j,"stop":bilateral<=-STOP,"marcaje":marks}
    return None


def trasaturi(s,p,amplitudine,spread,mediana,fin6,r6,r24,vol):
    return np.asarray([s,p,abs(amplitudine),math.log1p(spread),math.log1p(mediana),
            fin6*s,r6*s,r24*s,vol,abs(r6),abs(r24),vol*p,abs(amplitudine)*p,spread-mediana,
            int(p>=.58),int(abs(amplitudine)>=60),int(spread>=9),int(s*r6>0)],dtype=float)


def invata(train,cal):
    x=np.array([v["x"] for v in train])
    brut=np.asarray([v["r"]["brut"] for v in train])
    castig=np.asarray([v["r"]["net"]>0 for v in train],float)
    loc=x.mean(0)
    sc=x.std(0).clip(.0001)
    def norm(a):
        return ((a-loc)/sc).clip(-4,4)
    a=norm(x)
    y=np.column_stack([brut.clip(-600,600),castig])
    baza=y.mean(0)
    coef=np.linalg.solve(a.T@a+np.eye(x.shape[1])*len(a)*.06,a.T@(y-baza))
    pred=norm(np.array([v["x"] for v in cal]))@coef+baza
    real=np.asarray([[np.clip(v["r"]["brut"],-600,600),int(v["r"]["net"]>0)] for v in cal])
    # Calibrare pe bloc ulterior, regularizată spre panta 1. Niciun prag ales după test.
    centre=pred.mean(0)
    dif=pred-centre
    prior=np.array([100*30**2,100*.05**2])
    panta=((np.sum(dif*(real-real.mean(0)),0)+prior)/(np.sum(dif**2,0)+prior)).clip(0,1.5)
    b=(real.sum(0)+200*baza)/(len(real)+200)
    return dict(versiune=V,loc=loc.tolist(),sc=sc.tolist(),coef=coef.tolist(),baza=baza.tolist(),
                centre=centre.tolist(),panta=panta.tolist(),b=b.tolist(),n=len(train),n_cal=len(cal))


def prezice(model,x):
    if model["versiune"]!=V or not np.isfinite(x).all():
        raise ValueError("model sau trăsături nevalide")
    a=((np.asarray(x)-model["loc"])/model["sc"]).clip(-4,4)
    y=model["b"]+(a@model["coef"]+model["baza"]-model["centre"])*model["panta"]
    if not np.isfinite(y).all():
        raise ValueError("predicție nevalidă")
    return float(y[0]), float(np.clip(y[1],0,1))


def semnal(t,k,s,p,amp,pret,cot,rata):
    """Valoarea orei de la t-H poate intra la decizie doar la t sau ulterior."""
    closes=[pret.get(t-i*H) for i in range(25,0,-1)]
    if not all(v and v>0 and math.isfinite(v) for v in closes):
        return None
    sp=[]
    for i in range(24,0,-1):
        q=cot.get(t-i*H)
        if not q or not 0<q[0]<=q[1]:
            return None
        sp.append(20000*(q[1]-q[0])/(q[1]+q[0]))
    rate=[rata.get(t-i*H) for i in range(6,0,-1)]
    if any(v is None or not math.isfinite(v) for v in rate):
        return None
    f6=math.fsum(rate)*10000
    r6=math.log(closes[-1]/closes[-7])*10000
    r24=math.log(closes[-1]/closes[0])*10000
    vol=math.sqrt(sum(math.log(b/a)**2 for a,b in zip(closes,closes[1:]))/24)*10000
    med=statistics.median(sp)
    return dict(t=t,k=k,s=s,p=p,amp=amp,sp=sp[-1],med=med,fin6=f6,
                cost=cost_anticipat(s,sp[-1],med,f6),x=trasaturi(s,p,amp,sp[-1],med,f6,r6,r24,vol))


def clasare(lot,model,corectie=0.):
    for v in lot:
        brut,prob=prezice(model,v["x"])
        v.update(brut_est=brut,p_cal=prob,fix=brut-30,net_est=brut-v["cost"]+corectie)
    def top(col):
        return sorted([v for v in lot if v[col]>0],key=lambda v:(-v[col],v["k"]))[:N]
    return {"M31":sorted(lot,key=lambda v:(-abs(v["amp"]),v["k"]))[:N],
            "Fix":top("fix"),"E2":top("net_est")}
