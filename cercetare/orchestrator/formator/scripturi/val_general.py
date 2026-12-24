"""Riscul adevărat: valul general. Din umplerile simulate pe toate piețele refac, minut cu minut, stocul net și brut și câștigul; caut cea mai proastă oră, cele mai multe umpleri în aceeași direcție și efectul plafonului net și al acoperirii în BTC."""
from alegere import *
import pandas as pd
sys.path.insert(0,'/home/claude/orch/comun'); import comun as cm
def btc_minut(NM):
    o=pd.read_csv(cm.D+'kraken_orar.csv.gz',usecols=['simbol','ts','o','c']); o=o[o.simbol=='PF_XBTUSD'].sort_values('ts'); return np.interp((T0+np.arange(NM+1)*60)*1000.,o.ts.to_numpy(float),o.o.to_numpy(float))
def minute(P,r):
    f=r['fil']; M,NM=P.M,P.NM; brut=np.zeros(NM+1); net=np.zeros(NM+1); pl=np.zeros(NM); 
    for m in range(M):
        g=f[f['m']==m]; V=P.d[m]['V']; i=g['minut']; s=g['sens'].astype(float); dq=np.bincount(i,s*g['q'],NM); pos=np.cumsum(dq); fee=np.where(g['fel']==4,5e-4,2e-4); pl+=np.bincount(i,s*g['q']*(np.nan_to_num(V[i+1])-g['p'])-g['q']*g['p']*fee,NM); dV=np.nan_to_num(np.diff(V)); pl[1:]+=pos[:-1]*dV[1:]; u=pos*np.nan_to_num(V[1:]); brut[1:]+=np.abs(u); net[1:]+=u*np.repeat(P.d[m]['beta'],1440)[:NM]
    return pl,brut,net
def raport(P,nume,r,z0=14,scara=1.):
    pl,brut,net=minute(P,r); a=z0*1440; pl,brut,net=pl[a:]*scara,brut[a+1:]*scara,net[a+1:]*scara; hz=r['bz'][z0:,0]*scara; h=pl.reshape(-1,60).sum(1); c=np.r_[0,np.cumsum(pl)]; j=int(h.argmin()); w60=pd.Series(pl).rolling(60).sum(); k=int(w60.argmin()); f=r['fil']; f=f[f['minut']>=a]; S=np.zeros((2,len(pl))); 
    for x,sg in ((0,1),(1,-1)): q=f[(f['sens']==sg)&(f['x']==0)]; S[x]=np.bincount(q['minut']-a,q['p']*q['q'],len(pl))*scara
    un5=[pd.Series(S[x]).rolling(5).sum().max() for x in (0,1)]; t=lambda i: time.strftime('%d.%m %H:%M',time.gmtime(T0+(a+i)*60)); print('%-34s câștig %6.2f/zi%s | stoc brut mediu %5.0f, maxim %6.0f | net maxim %6.0f | cele mai rele 60 min %7.1f USD (până la %s, net atunci %5.0f) | cea mai rea zi %6.1f | scădere maximă %6.1f | cele mai multe intrări în 5 min pe o parte: %5.0f / %5.0f USD'%(nume,pl.sum()/(len(pl)/1440),' (cu BTC %.2f)'%((pl.sum()+hz.sum())/(len(pl)/1440)) if hz.any() else '',brut.mean(),brut.max(),np.abs(net).max(),w60.min(),t(k),net[k],pl.reshape(-1,1440).sum(1).min(),(np.maximum.accumulate(c)-c).max(),*un5)); return pl,net,S
if __name__=='__main__':
    P=Piete(); B=btc_minut(P.NM); P.btc=B; W_={n:latime(P,1,k) for n,k in KR.items()}; print('24 de piețe, ordine de 200 USD, plafon 600 pe piață')
    for n in ('R1','R2','R3'):
        for nume,kw in (('fără plafon net',dict(Nmax=1e12,Gmax=1e12)),('plafon net 1.500',dict(Nmax=1500.,Gmax=10000.)),('plafon net 1.500 + BTC peste 750',dict(Nmax=1500.,Gmax=10000.,acoperire=1,Hon=750.))): r=r3(P,W_[n],umpleri=True,Q=200.,cap=600.,**kw); raport(P,n+' '+nume,r)
    r=r3(P,W_['R2'],umpleri=True,Q=200.,cap=600.,Nmax=1e12,Gmax=1e12); pl,net,S=raport(P,'R2 fără plafon',r); w=pd.Series(pl).rolling(60).sum(); 
    print('\nCele mai proaste 5 ore (R2, fără plafon):'); x=w.copy()
    for _ in range(5):
        k=int(x.argmin()); b0,b1=B[14*1440+k-59],B[14*1440+k+1]; print('   până la',time.strftime('%d.%m %H:%M',time.gmtime(T0+(14*1440+k)*60)),'%.1f USD; intrări cumpărare %.0f, vânzare %.0f USD; BTC %.2f%%'%(x.min(),S[0][k-59:k+1].sum(),S[1][k-59:k+1].sum(),100*(b1/b0-1))); x[max(0,k-60):k+61]=1e9
