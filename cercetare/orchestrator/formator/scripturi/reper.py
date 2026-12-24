"""Pasul 3: ce urmează cel mai bine prețul Kraken peste 1–5 minute. Numai DEV. Fără câștig, numai eroare de calcul (pb)."""
from baza import *
import pandas as pd
HB=(2,5,15,30,60,120,240,720)
def fisa(pf):
    p=ia(pf)
    if p.n<1000 or not p.are_bin: return None
    N=p.NM; obs,no=baza_obs(p); lB=1e4*np.log(p.B); i0=p.mi[0]+1440
    # tinte: marcajul mediu si mijlocul tranzactiilor (medie B si S) in minutul urmator si la 5 minute
    lp=1e4*np.log(p.px); lm=1e4*np.log(p.e_mk); b=p.e_sg>0
    def med(x,k): n=np.bincount(p.mi[k],minlength=N); s=np.bincount(p.mi[k],x[k],N); return np.where(n>0,s/np.maximum(n,1),np.nan)
    M=med(lm,np.ones(p.n,bool)); mB,mS=med(lp,b),med(lp,~b); mid=(mB+mS)/2
    def urm(x,h): return np.r_[x[h:],np.full(h,np.nan)]          # x in minutul [T_i+h min, +1)
    C={}
    for H in HB: C['Binance+diferenta %dm'%H]=lB[:N]+baza_trecut(p,H,obs)[0][:N]
    # ultimul marcaj, ultima tranzactie
    j=np.maximum.accumulate(np.where(np.isfinite(M),np.arange(N),-1)); u=np.full(N,-1,'i8'); ul=np.searchsorted(p.e_ts,(T0+np.arange(N)*60)*1000)-1; ok=ul>=0
    x=np.full(N,np.nan); x[ok]=lm[ul[ok]]; C['ultimul marcaj']=x
    y=np.full(N,np.nan); y[ok]=lp[ul[ok]]; C['ultima tranzactie']=y
    var=np.full(N,np.nan); var[ok]=(T0+np.arange(N)[ok]*60)-p.e_ts[ul[ok]]/1000
    # mijlocul: ultimul pret B si ultimul S
    ub=pd.Series(np.where(b,lp,np.nan)).ffill().to_numpy(); us=pd.Series(np.where(~b,lp,np.nan)).ffill().to_numpy(); z=np.full(N,np.nan); z[ok]=((ub+us)/2)[ul[ok]]; C['mijloc ultimele B si S']=z
    C['Binance simplu']=lB[:N]
    G=C['Binance+diferenta 30m']
    C['0.5 marcaj + 0.5 Binance30']=.5*x+.5*G
    C['0.25 marcaj + 0.75 Binance30']=.25*x+.75*G
    o={'pf':pf,'n':p.n}; ii=np.arange(N)>=i0
    comun=ii.copy()
    for v in C.values(): comun&=np.isfinite(v)
    for nt,T in (('marcaj',M),('mijloc tranzactii',mid)):
        for h in (0,1,5):
            t=urm(T,h); k=comun&np.isfinite(t); o['n|%s|%d'%(nt,h)]=int(k.sum())
            for nume,v in C.items(): e=t[k]-v[k]; o['%s|%s|%d'%(nume,nt,h)]=(round(float(np.mean(np.abs(e))),3),round(float(np.mean(e)),3),round(float(np.sqrt(np.mean(np.clip(e,-200,200)**2))),3))
    # panta: cat din abaterea (Binance corectat - ultimul marcaj) se recupereaza in marcajul urmator
    for h in (1,5):
        t=urm(M,h); k=comun&np.isfinite(t)&(var<120); d=np.clip(G[k]-x[k],-60,60); q=np.clip(t[k]-x[k],-150,150); A=np.c_[d,np.ones(len(d))]; o['panta marcaj->Binance|%d'%h]=round(float(np.linalg.lstsq(A,q,rcond=None)[0][0]),3) if len(d)>200 else None
    k=np.isfinite(mid)&np.isfinite(M); o['mijloc-marcaj']=round(float(np.nanmedian(mid[k]-M[k])),3); return o
if __name__=='__main__':
    R=[o for o in (fisa(pf) for pf in sorted(piete())) if o]; json.dump(R,open(W+'rez/reper.json','w'))
    nume=[k.split('|')[0] for k in R[0] if k.endswith('|marcaj|1') and not k.startswith('n|') and not k.startswith('panta')]
    print('Eroarea medie absolută (pb), media pe piețe egale; piețe:',len(R))
    print('%-32s'%'reper',*['%22s'%(a+' '+str(h)+'m') for a in ('marcaj','mijloc tranzactii') for h in (0,1,5)])
    for n in nume: print('%-32s'%n,*['%22.2f'%np.mean([r['%s|%s|%d'%(n,a,h)][0] for r in R]) for a in ('marcaj','mijloc tranzactii') for h in (0,1,5)])
    if len(R)<=6:
        for r in R: print(r['pf'],r['mijloc-marcaj'],r['panta marcaj->Binance|1'],r['panta marcaj->Binance|5'],{n:r['%s|mijloc tranzactii|1'%n][:2] for n in nume})
    print('panta medie 1m/5m',np.mean([r['panta marcaj->Binance|1'] or np.nan for r in R]),np.mean([r['panta marcaj->Binance|5'] or np.nan for r in R]))
