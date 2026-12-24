"""Variantele cu alegere numai din trecut: L1 (G3 pe piețele pe plus în 14 zile), R4 (R2 pe piețele pe plus), R5 (k pe piață din {1;2;3,5}). Scorul e cel din protocol."""
from motor import *
KR={'R1':1.,'R2':2.,'R3':3.5}
def r3(P,w,**kw): return ruleaza3(P,w,**{**dict(dbb=7.,x1=1,wies=0.),**kw})
def umbra(P,w,motor3=True,**kw):
    """Fiecare piață singură, fără plafoane pe total: câștig și număr de umpleri pe zi."""
    r=(r3 if motor3 else (lambda P,w,**k: ruleaza2(P,w,ev_ref=0,**k)))(P,w,umpleri=True,**{**kw,'Gmax':1e12,'Nmax':1e12}); f=r['fil']; n=np.zeros((P.M,P.NZ)); np.add.at(n,(f['m'],f['minut']//1440),1); return r['net'],n
def scor(net,n,z,L=14):
    """Scorul pe piață la începutul zilei z, din zilele [z-14, z)."""
    a=max(0,z-L); x=net[:,a:z]; m=n[:,a:z]; act=(m>0).sum(1); s=x.sum(1); sd=x.std(1)*np.sqrt(x.shape[1]); sc=s/(sd+.5); sc[(m.sum(1)<20)|((np.cumsum(n,1)[:,z-1]>0)&False)|(z-a<7)|(act<3)]=-1; return sc
def masti(P,S,z0=7):
    """S: {nume: (net,n)}. Întoarce pentru fiecare zi și piață indicele variantei alese sau -1."""
    K=list(S); A=np.full((P.M,P.NZ),-1)
    for z in range(z0,P.NZ):
        Q=np.array([scor(*S[k],z) for k in K]); j=Q.argmax(0); ok=Q.max(0)>0; A[ok,z]=j[ok]
    return K,A
def aplica(P,K,A,W_):
    """Lățimile pe minut după alegere; unde nu e aleasă nicio variantă: numai închideri (on=0)."""
    w=[];on=[]
    for m in range(P.M):
        a=np.repeat(A[m],1440); a=np.r_[a,a[-1]]; x=np.array(W_[K[0]][m]); o=(a>=0).astype('i1')
        for j,k in enumerate(K): s=a==j; x[s]=W_[k][m][s]
        w.append(x.astype('f4')); on.append(o)
    return w,on
def toate(P,**kw):
    W_={n:latime(P,1,k) for n,k in KR.items()}; S={n:umbra(P,w,**kw) for n,w in W_.items()}; o={n:r3(P,w,**kw) for n,w in W_.items()}
    K,A=masti(P,{'R2':S['R2']}); w,on=aplica(P,K,A,W_); o['R4']=r3(P,w,on=on,**kw); K,A5=masti(P,S); w,on=aplica(P,K,A5,W_); o['R5']=r3(P,w,on=on,**kw); return o,A,A5,S
if __name__=='__main__':
    from evaluare import fisa
    P=Piete(); o,A,A5,S=toate(P)
    for n,r in o.items(): f=fisa(P,r); print(n,{k:f[k] for k in ('net_usd_zi','t','sharpe','zile_plus_pct','cea_mai_rea_zi_usd','fara_cele_mai_bune_3_zile','fara_cea_mai_buna_piata','piete_pe_plus','rulaj_usd_zi','pb_pe_rulaj')}); 
    print('piețe active pe zi R4:',(A[:,14:]>=0).sum(0),' R5:',(A5[:,14:]>=0).sum(0)); f=fisa(P,o['R5']); print(f['pe_piata_usd_zi'])
    x=S['R1'][0][:,14:]; print('t pe piață, R1:',{p[3:-3]:(round(float(a.mean()),2),round(float(a.mean()/(a.std(ddof=1)+1e-9)*39**.5),1)) for p,a in zip(P.pf,x)}); x=S['R2'][0][:,14:]; print('t pe piață, R2:',{p[3:-3]:(round(float(a.mean()),2),round(float(a.mean()/(a.std(ddof=1)+1e-9)*39**.5),1)) for p,a in zip(P.pf,x)})
