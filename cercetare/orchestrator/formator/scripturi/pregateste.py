"""Calculează o dată, pe piață, tot ce nu depinde de variantă (numai DEV; cu --seif lucrează pe tot, numai la final). greu python3 pregateste.py"""
from baza import *
import pandas as pd, ctypes as ct
from scipy.signal import lfilter
sys.path.insert(0,'/home/claude/orch/comun'); import comun as cm
L=ct.CDLL(W+'libsim.so'); HB=60; INFP=2000000000
def ptr(a): return a.ctypes.data_as(ct.c_void_p)
def zilnice():
    """Din cache dacă există (se calculează o dată)."""
    import pickle; fc=W+'zilnice.pkl'
    if os.path.exists(fc): return pickle.load(open(fc,'rb'))
    x=_zilnice(); pickle.dump(x,open(fc,'wb')); return x
def _zilnice():
    """Volum mediu zilnic (USD) pe 14 zile dinainte, beta față de BTC pe 30 de zile dinainte (randamente la 4 ore), finanțarea orară."""
    P=cm.kraken_zilnic(['c','vol'],numai_monede=False); usd=(P['c']*P['vol']); adv=usd.rolling(14,min_periods=3).mean().shift(1)
    o=pd.read_csv(cm.D+'kraken_orar.csv.gz',usecols=['simbol','ts','c']); o=o[(o.ts>=(T0-45*86400)*1000)]; c=o.pivot_table(index='ts',columns='simbol',values='c'); c.index=pd.to_datetime(c.index,unit='ms'); c4=np.log(c.ffill()).resample('4h').last(); r=c4.diff(); b=r['PF_XBTUSD']
    cov=(r.mul(b,axis=0)).rolling(180,min_periods=30).mean()-r.rolling(180,min_periods=30).mean().mul(b.rolling(180,min_periods=30).mean(),axis=0); be=cov.div(b.rolling(180,min_periods=30).var(),axis=0); be=be.shift(1).resample('1D').first()
    f=pd.read_csv(cm.D+'kraken_finantare.csv.gz',usecols=['simbol','ts','rata_relativa']); f=f[f.ts>='2026-09-30']; f['h']=(pd.to_datetime(f.ts,utc=True).astype('int64')//10**(9 if str(pd.to_datetime(f.ts.iloc[:1],utc=True).dtype).startswith('datetime64[ns') else 6 if 'us' in str(pd.to_datetime(f.ts.iloc[:1],utc=True).dtype) else 0)-T0)//3600
    return adv,be,f
def ewm(x,H):
    a=.5**(1/H); k=np.isfinite(x); n=lfilter([1],[1,-a],np.where(k,x,0)); d=lfilter([1],[1,-a],k.astype(float)); return np.where(d>5,n/np.maximum(d,1e-300),np.nan)
def odihna(p,lat_ms):
    aK=np.empty(p.NM+1,'i4'); bK=np.empty(p.NM+1,'i4'); t=(p.e_ts-T0*1000).astype('i8'); pl=(p.e_pl-T0*1000).astype('i8'); q=p.e_p.astype('i4'); L.odihna(p.n,ptr(t),ptr(pl),ptr(q),ptr(p.e_sg),p.NM,lat_ms,ptr(aK),ptr(bK)); return aK,bK
def una(pf,adv,be,f,seif=False):
    p=ia(pf,seif)
    if p.n<200 or not p.are_bin: return None
    N=p.NM; dm=getattr(p,'din_marcaj',False); obs,_=baza_obs(p) if not dm else (np.zeros(N),None); bz,den=baza_trecut(p,HB,obs); o={}; F=p.B*np.exp(bz/1e4); F[den<2.0**-6]=np.nan
    gol=np.r_[False,np.convolve(p.gol.astype(float),np.ones(5))[:N]>=5]; F[gol]=np.nan           # Binance fără preț de 5 minute
    o['F']=F.astype('f8'); o['V']=valoare(p).astype('f8'); r=np.r_[np.nan,np.diff(np.log(p.B))]*1e4       # r[i] = randamentul minutului i-1, cunoscut la T_i
    s2=ewm(r**2,30); sg=np.sqrt(s2); o['sig']=np.maximum(sg,.5).astype('f4'); sv=np.r_[np.nan,sg[:-1]]; o['soc']=((np.abs(r)>4*np.maximum(sv,.5))&(np.abs(r)>5)).astype('i1'); o['r']=r.astype('f4')
    S=pd.Series(np.where(np.isfinite(p.sp)&(p.sp>0),p.sp,np.nan)).rolling(1440,min_periods=240).median().shift(1).to_numpy(); S=np.r_[S,S[-1]]
    if not p.meta['minut']:                                          # fără fișier de minut: spreadul zilnic Kraken al zilei precedente
        q=cm.spread_istoric_pb(); zz=pd.to_datetime(T0,unit='s')+pd.to_timedelta(np.arange(N//1440),unit='D'); v=q[pf].ffill(limit=3).shift(1).reindex(zz).to_numpy() if pf in q else np.full(N//1440,np.nan); S=np.repeat(v,1440); S=np.r_[S,S[-1]]
    o['S']=S.astype('f4'); o['hs']=np.nan_to_num(S/2,nan=30).astype('f4')
    t=(p.e_ts-T0*1000).astype('i8'); pl=(p.e_pl-T0*1000).astype('i8'); sgn=p.e_sg; ep=p.e_p.astype('i4')
    # prima tranzacție a fiecărui val (aceeași parte, pauze ≤ 10 ms)
    nou=np.r_[True,(sgn[1:]!=sgn[:-1])|(t[1:]-t[:-1]>10)]; ep0=ep[np.maximum.accumulate(np.where(nou,np.arange(p.n),0))]
    # ordine noi văzute din executări: prima execuție a fiecărui ordin la prețul lui
    ord_=np.lexsort((np.arange(p.n),pl,p.e_mts,sgn)); a=ord_; prim=np.r_[True,(p.e_mts[a][1:]!=p.e_mts[a][:-1])|(sgn[a][1:]!=sgn[a][:-1])|(pl[a][1:]!=pl[a][:-1])|(ep[a][1:]!=ep[a][:-1])]; j=a[prim]; j=j[pl[j]>=0]
    T=np.r_[pl[j],t]; fe=np.r_[np.where(sgn[j]>0,2,3),np.where(sgn>0,1,0)].astype('i1'); k=np.lexsort((np.r_[np.arange(len(j)),np.arange(p.n)],fe<2,T))
    o['et']=T[k]; o['ef']=fe[k]; o['ep']=np.r_[ep[j],ep][k].astype('i4'); o['eq']=np.r_[p.e_mq[j],p.e_q][k].astype('f4'); o['epl']=np.r_[pl[j],pl][k]; o['ep0']=np.r_[ep[j],ep0][k].astype('i4')
    o['em']=np.r_[p.e_mk[j],p.e_mk][k].astype('f8'); o['ms']=np.searchsorted(o['et'],np.arange(N+1)*60000).astype('i4')
    # ultima tranzacție a fiecărei părți din ultimul minut
    for nume,sd,gol_ in (('uB',1,INFP),('uS',-1,-1)):
        x=np.full(N+1,gol_,'i4'); q=np.flatnonzero(sgn==sd); u=np.searchsorted(t[q],np.arange(N+1)*60000)-1; ok=u>=0; ok[ok]&=(np.arange(N+1)[ok]*60000-t[q][u[ok]])<=60000; x[ok]=ep[q][u[ok]]; o[nume]=x
    o['aK'],o['bK']=odihna(p,1000)
    e=np.exp(bz[:N]/1e4); o['lo']=np.nan_to_num(p.bl*e,nan=1e18).astype('f8'); o['hi']=np.nan_to_num(p.bh*e,nan=-1).astype('f8')
    nz=N//1440; zile=pd.to_datetime(T0,unit='s')+pd.to_timedelta(np.arange(nz),unit='D'); A=adv[pf].reindex(zile).to_numpy() if pf in adv else np.full(nz,np.nan); vz=np.bincount(p.mi//1440,p.usd,nz)
    A=np.where(np.isfinite(A),A,np.r_[np.nan,pd.Series(vz).rolling(14,min_periods=1).mean().to_numpy()[:-1]]); o['adv']=np.nan_to_num(A,nan=0).astype('f8'); o['vz']=vz
    b=be[pf].reindex(zile).to_numpy() if pf in be else np.full(nz,np.nan); o['beta']=np.clip(.2+.8*np.nan_to_num(b,nan=1.0 if cm.e_moneda(pf) else .3),0,3).astype('f4') if cm.e_moneda(pf) else np.clip(np.nan_to_num(b,nan=.3),0,3).astype('f4')
    g=f[f.simbol==pf]; x=np.zeros(nz*24); h=g.h.to_numpy(); ok=(h>=0)&(h<nz*24); x[h[ok]]=g.rata_relativa.to_numpy()[ok]; o['rata']=np.nan_to_num(x).astype('f8')
    o['prim_min']=np.array(p.mi[0]); np.savez(W+('seif_inchis/pre_' if seif else 'npz/pre_')+pf+'.npz',tick=p.tick,**o); return dict(pf=pf,prim=int(p.mi[0]),n=p.n)
if __name__=='__main__':
    seif='--seif' in sys.argv; assert not seif or os.path.exists(W+'SEIF_PERMIS'),'seiful e închis'
    t0=time.time(); adv,be,f=zilnice(); print('zilnice',round(time.time()-t0,1),flush=True); fj=W+('pre_seif.json' if seif else 'pre.json'); R=json.load(open(fj)) if os.path.exists(fj) else {}
    for pf in sorted(piete()):
        src=W+('seif_inchis/' if seif else 'npz/')+pf+'.npz'; out=W+('seif_inchis/pre_' if seif else 'npz/pre_')+pf+'.npz'
        if '--tot' not in sys.argv and pf in R and os.path.exists(out) and os.path.getmtime(out)>os.path.getmtime(src): continue
        d=una(pf,adv,be,f,seif)
        if d: R[pf]=d; print(pf,d,round(time.time()-t0,1),flush=True)
        if '--scurt' in sys.argv and time.time()-t0>14: print('mai sunt'); break
    json.dump(R,open(fj,'w'),indent=0)
