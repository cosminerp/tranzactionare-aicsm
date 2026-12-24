"""Funcții comune: încărcare DEV, diferența obișnuită (din trecut și centrată), evaluare, statistici pe zile."""
import numpy as np,json,os,sys,time
W='/home/claude/orch/s_formator/lucru/'; T0=1790812800; MZ=1440
def piete(): return json.load(open(W+'piete.json'))
class P: pass
def ia(pf,seif=False):
    z=np.load(W+('seif_inchis/' if seif else 'npz/')+pf+'.npz',allow_pickle=False); p=P(); p.pf=pf; p.meta=json.loads(str(z['meta'])); p.tick=p.meta['tick']
    for k in z.files:
        if k!='meta': setattr(p,k,z[k])
    p.n=len(p.e_ts); p.NM=len(p.sp); p.px=p.e_p*p.tick; p.usd=p.px*p.e_q; p.mi=((p.e_ts/1000-T0)/60).astype('i8') if p.n else np.zeros(0,'i8'); p.are_bin=hasattr(p,'bc')
    if p.are_bin:
        c=p.bc.copy(); k=np.isfinite(c); i=np.arange(len(c)); p.gol=~k
        if k.any(): j=np.maximum.accumulate(np.where(k,i,-1)); c=np.where(j>=0,c[np.maximum(j,0)],np.nan)
        p.B=np.r_[p.bo[0],c]      # B[i] = prețul Binance la clipa T_i (închiderea minutului i-1), lungime NM+1
    elif p.n>=200:               # fara Binance: reperul e marcajul Kraken (ultimul dinainte de T_i pentru decizii)
        g=(T0+np.arange(p.NM+1)*60)*1000; j=np.searchsorted(p.e_ts,g,'left')-1; p.B=np.where(j>=0,p.e_mk[np.maximum(j,0)],np.nan); p.are_bin=True; p.din_marcaj=True; v=np.where(j>=0,g-p.e_ts[np.maximum(j,0)],1e18); p.gol=v[1:]>6*36e5
        p.Bv=np.interp(g,p.e_ts,p.e_mk); p.bl=np.minimum(p.Bv[:-1],p.Bv[1:]); p.bh=np.maximum(p.Bv[:-1],p.Bv[1:])      # numai pentru evaluare
    return p
def bin_la(p,t_s):
    """Prețul Binance interpolat la secunda t_s (float, epoch). Numai pentru evaluare sau pentru minute deja închise."""
    x=(np.asarray(t_s,float)-T0)/60; i=np.clip(np.floor(x).astype('i8'),0,p.NM-1); f=np.clip(x-i,0,1); return p.B[i]*(1-f)+p.B[i+1]*f
def baza_obs(p):
    """Pe minut: media log(marcaj/Binance) la tranzacțiile din minut, în pb; nan unde nu sunt."""
    b=1e4*np.log(p.e_mk/bin_la(p,p.e_ts/1000)); ok=np.isfinite(b)&(p.e_mk>0); s=np.bincount(p.mi[ok],b[ok],p.NM); n=np.bincount(p.mi[ok],minlength=p.NM); return np.where(n>0,s/np.maximum(n,1),np.nan),n
def baza_trecut(p,H,obs=None):
    """Diferența obișnuită cunoscută la T_i (numai minute < i): medie exponențială, înjumătățire H minute, cu greutate pe timp."""
    from scipy.signal import lfilter
    o=baza_obs(p)[0] if obs is None else obs; a=.5**(1/H); k=np.isfinite(o); num=lfilter([1],[1,-a],np.where(k,o,0)); den=lfilter([1],[1,-a],k.astype(float)); r=np.where(den>1e-6,num/np.maximum(den,1e-300),np.nan); return np.r_[np.nan,r],np.r_[0,den]
def baza_centrata(p,H=30,obs=None):
    """Pentru evaluare (nu decizii): mediana mobilă pe ±H minute, completată liniar."""
    import pandas as pd
    o=baza_obs(p)[0] if obs is None else obs; r=pd.Series(o).rolling(2*H+1,center=True,min_periods=3).median().interpolate(limit_direction='both').to_numpy(); return np.r_[r[0],r]
def valoare(p,H=30):
    """V[i] = prețul de evaluare la T_i."""
    if getattr(p,'din_marcaj',False): return p.Bv.copy()
    return p.B*np.exp(baza_centrata(p,H)/1e4)
def V_la(p,V,t_s):
    x=(np.asarray(t_s,float)-T0)/60; i=np.floor(x).astype('i8'); bun=(i>=0)&(i<p.NM); i=np.clip(i,0,p.NM-1); f=np.clip(x-i,0,1); return np.where(bun,V[i]*(1-f)+V[i+1]*f,np.nan)
def nw(x,L=3):
    x=np.asarray(x,float); x=x[np.isfinite(x)]; n=len(x)
    if n<5: return np.nan,np.nan
    e=x-x.mean(); v=e@e/n
    for i in range(1,L+1): v+=2*(1-i/(L+1))*(e[i:]@e[:-i])/n
    return x.mean(),x.mean()/np.sqrt(max(v,1e-18)/n)
def medie_zile(y,w,zi):
    """Media ponderată și eroarea ei, cu blocuri de o zi (raport)."""
    ok=np.isfinite(y)&(w>0); y,w,zi=y[ok],w[ok],zi[ok]
    if len(y)<30: return np.nan,np.nan,len(y)
    u,k=np.unique(zi,return_inverse=True); a=np.bincount(k,y*w); b=np.bincount(k,w); m=a.sum()/b.sum(); e=a-m*b; G=len(u); return m,np.sqrt((e@e)*G/max(G-1,1))/b.sum(),len(y)
