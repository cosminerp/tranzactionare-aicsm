"""Cerut de coordonator: (1) cât se umple și ce câștigă la 100–500 USD pe ordin, pe feluri de vânzători/cumpărători grăbiți; (2) când e valul probabil și cât se pierde dacă suntem prezenți numai atunci. Numai DEV, din tranzacții (plafon)."""
from alegere import *
P=Piete(); br={k:ia(k) for k in P.pf}; z0=14
def fill_info(r):
    f=r['fil']; f=f[(f['minut']>=z0*1440)&(f['fel']<4)]; y=np.zeros(len(f)); ty=np.empty(len(f),object); sig=np.zeros(len(f)); Sx=np.zeros(len(f)); r1=np.zeros(len(f)); r5=np.zeros(len(f))
    for m,pf in enumerate(P.pf):
        s=np.flatnonzero(f['m']==m); p=br[pf]; d=P.d[m]; y[s]=f['sens'][s]*(V_la(p,d['V'],T0+f['t'][s]/1000+300)-f['p'][s])/f['p'][s]*1e4-2; tt=p.e_ts-T0*1000; j=np.minimum(np.searchsorted(tt,f['t'][s]),p.n-1); fel=np.array(p.meta['fel'],object); ty[s]=fel[p.e_fel[j]]; i=f['minut'][s]; sig[s]=d['sig'][i]; Sx[s]=d['S'][i]; r1[s]=np.abs(np.nan_to_num(d['r'][i])); q=np.nan_to_num(d['r']); c=np.r_[0,np.cumsum(q)]; r5[s]=np.abs(c[i+1]-c[np.maximum(i-4,0)])
    return f,np.nan_to_num(y),ty,sig,Sx,r1,r5
if __name__=='__main__':
    print('1. MĂRIMEA (toate piețele, 15.10–22.11; plafon 3 ordine pe piață)')
    for n in ('R1','R2','R3'):
        for Q in (100,200,300,500):
            r=r3(P,latime(P,1,KR[n]),umpleri=True,Q=float(Q),cap=3.*Q,Nmax=30.*Q,Gmax=100.*Q); f,y,ty,*_=fill_info(r); I=f['x']==0; u=f['p']*f['q']; q=fise(P,r); G=y*u/1e4; T={'Market':ty=='Market','lichidări':np.array(['iquid' in str(a) for a in ty]),'roboți IoC':ty=='IoC','altele':np.isin(ty,['Limit','FillOrKill'])}
            print('%s %3d USD: net %6.2f USD/zi (t %.1f) cea mai rea %.0f, stoc mediu %d, umplere mediană %d%% |'%(n,Q,q['net_zi_usd'],q['t'],q['rea'],q['brut_med'],100*np.median(u[I])/Q),' '.join('%s: %.0f USD/zi la %.0f pb = %.2f;'%(a,u[I&b].sum()/39,G[I&b].sum()/max(u[I&b].sum(),1)*1e4,G[I&b].sum()/39) for a,b in T.items()),'ieșiri %.2f'%(G[~I].sum()/39))
    print('\n2. CÂND E VALUL PROBABIL (R2, 100 USD): partea din timp, partea din umpleri, câștig pe USD, USD pe zi')
    r=r3(P,latime(P,1,2.),umpleri=True); f,y,ty,sig,Sx,r1,r5=fill_info(r); I=f['x']==0; u=f['p']*f['q']; G=y*u/1e4; ora=(f['minut']%1440)//60
    # referinta: raportul sigma acum / mediana ei pe 7 zile dinainte, pe piata
    ref=[]
    import pandas as pd
    for d in P.d: s=pd.Series(d['sig'].astype(float)); ref.append((s/s.rolling(7*1440,min_periods=1440).median().shift(1)).to_numpy())
    ro=np.array([ref[m][i] for m,i in zip(f['m'],f['minut'])]); 
    def timp(fn): return np.mean([np.nanmean(fn(m)[z0*1440:]) for m in range(P.M)])
    rand=lambda nume,k,t: print('  %-34s timp %3d%% | umpleri %3d%% | %5.1f pb | %.2f USD/zi'%(nume,100*t,100*(k&I).sum()/I.sum(),G[k&I].sum()/max(u[k&I].sum(),1)*1e4,G[k&I].sum()/39))
    for a,b in ((0,.6),(.6,.9),(.9,1.3),(1.3,2),(2,3),(3,99)): rand('sigma/obișnuit %.1f–%.1f'%(a,b),(ro>=a)&(ro<b),timp(lambda m:np.where(np.isfinite(ref[m]),(ref[m]>=a)&(ref[m]<b),0.)))
    c5=[np.abs(np.r_[np.zeros(5),(lambda c:c[5:]-c[:-5])(np.cumsum(np.nan_to_num(d['r'])))]) for d in P.d]
    for a,b in ((0,1),(1,2),(2,4),(4,8),(8,1e9)): z=r5/np.maximum(sig,.5); rand('|mișcare Binance 5 min| %g–%g sigma'%(a,b),(z>=a)&(z<b),timp(lambda m:(c5[m]/np.maximum(P.d[m]['sig'],.5)>=a)&(c5[m]/np.maximum(P.d[m]['sig'],.5)<b)))
    for a in range(0,24,4): rand('ora UTC %02d–%02d'%(a,a+4),(ora>=a)&(ora<a+4),1/6)
