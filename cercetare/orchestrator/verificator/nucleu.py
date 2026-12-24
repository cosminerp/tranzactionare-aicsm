"""Cod propriu al verificatorului: date -> trasaturi -> scoruri mers-inainte -> contabilitate pe unitati detinute."""
import numpy as np, pandas as pd, json, re, warnings
warnings.filterwarnings('ignore')
D='/home/claude/orch/date/'; ZI=86400000; LIM=int(pd.Timestamp('2026-12-24').value//10**6)

def incarca(gol=1, strica_de_la=None, seed=0):
    d=pd.read_csv(D+'zilnic.csv.gz'); d=d[d.ts<LIM].sort_values(['simbol','ts']).drop_duplicates(['simbol','ts'])
    d=d[~d.simbol.str.contains(r'(?:BULL|BEAR|UP|DOWN)USDT$')|d.simbol.isin(['JUPUSDT','SYRUPUSDT'])]
    if strica_de_la is not None:                       # viitor stricat: tot ce e dupa ziua t devine zgomot
        r=np.random.default_rng(seed); m=(d.ts>strica_de_la).values; n=m.sum()
        for k in 'ohlc': d.loc[m,k]=d.loc[m,k].values*np.exp(r.normal(0,1,n))
        d.loc[m,'vol_usd']=d.loc[m,'vol_usd'].values*np.exp(r.normal(0,2,n))
        d.loc[m,'h']=d.loc[m,['o','h','l','c']].max(axis=1); d.loc[m,'l']=d.loc[m,['o','h','l','c']].min(axis=1)
    f=(d.groupby('simbol').ts.diff()/ZI)>gol
    d['bucata']=f.groupby(d.simbol).cumsum().astype(int); d['a']=d.simbol+'#'+d.bucata.astype(str)
    z=np.arange(d.ts.min(),d.ts.max()+1,ZI)
    M={k:d.pivot(index='ts',columns='a',values=k).reindex(z) for k in ['o','h','l','c','vol_usd']}
    M['zi']=pd.to_datetime(z,unit='ms'); M['a']=M['c'].columns.values
    return M

def trasaturi(M):
    o,h,l,c,v=[M[k] for k in ['o','h','l','c','vol_usd']]
    lc=np.log(c); r1=lc.diff(); v60=r1.rolling(60,min_periods=40).std(); v7=r1.rolling(7).std(); v30=r1.rolling(30,min_periods=20).std()
    vm=v.rolling(30,min_periods=20).median(); varsta=c.notna().cumsum().where(c.notna())
    el=(varsta>=60)&(vm>=1e6)&(v60>=.01)&c.notna()
    F={}; med=lambda x:x.where(el).median(axis=1); rk=lambda x:x.where(el).rank(axis=1,pct=True)
    for n in (1,3,7,14,30,90):
        r=lc.diff(n); F[f'r{n}']=r.sub(med(r),axis=0)/(v60*np.sqrt(n))
        if n in(7,30): F[f'rk{n}']=rk(r)
        if n==7: r7=r
        if n==30: r30=r
    F['v7']=v7;F['v30']=v30;F['v60']=v60;F['v7_30']=v7/v30
    up=r1.clip(lower=0).rolling(14).mean(); dn=(-r1.clip(upper=0)).rolling(14).mean(); F['rsi']=up/(up+dn)
    for n in(20,50,200): F[f'ema{n}']=(lc-np.log(c.ewm(span=n,min_periods=min(n,60)).mean()))/v60
    cp=c.shift(1); tr=np.maximum(np.maximum(h-l,(h-cp).abs()),(l-cp).abs()); F['atr']=tr.rolling(14).mean()/c
    for n,mp in((20,20),(100,60)):
        lo=l.rolling(n,min_periods=mp).min();hi=h.rolling(n,min_periods=mp).max();F[f'poz{n}']=(c-lo)/(hi-lo)
    lv=np.log(v.clip(lower=1));F['vz']=(lv-lv.rolling(30,min_periods=20).mean())/lv.rolling(30,min_periods=20).std();F['vrk']=rk(vm)
    F['ili']=np.log((r1.abs()/v.clip(lower=1)).rolling(30,min_periods=20).mean()+1e-15);F['max30']=r1.rolling(30,min_periods=20).max();F['varsta']=varsta
    one=pd.DataFrame(1.,index=c.index,columns=c.columns)
    F['p7']=one.mul(med(r7),axis=0);F['p30']=one.mul(med(r30),axis=0);F['disp']=one.mul(r7.where(el).std(axis=1),axis=0)
    # tinta: deschidere d+1 -> d+8, activ disparut = ultimul pret
    of=o.copy(); last=c.ffill().shift(1); of=of.where(of.notna(),last)
    y=np.log(of.shift(-8)/of.shift(-1)).where(o.shift(-1).notna()); y=y.sub(med(y),axis=0)/(v60*np.sqrt(7))
    y.iloc[-8:]=np.nan
    names=list(F); X=np.stack([F[k].values.astype(np.float32) for k in names],2)
    return dict(X=X,nume=names,y=y.clip(-3,3).values,el=el.values,vm=vm.values,v60=v60.values,of=of.values,are=o.notna().values,r30=r30.values)

def scoruri(T,zi,start='2018-10-01',purj=9,sem=(1,2),pana=None,col=None,fereastra=None,permuta=False,pas=56):
    import lightgbm as lgb
    t0=int(np.searchsorted(zi,np.datetime64(start))); n=len(zi); S=np.full(T['el'].shape,np.nan); X=T['X'] if col is None else T['X'][:,:,col]
    y=T['y']
    if permuta:
        y=y.copy(); r=np.random.default_rng(5)
        for i in range(n):
            j=np.where(T['el'][i]&np.isfinite(y[i]))[0]; y[i,j]=y[i,r.permutation(j)]
    for a in range(t0,n,pas):
        if pana is not None and a>pana: break
        b=min(a+pas,n); tr=np.zeros(n,bool); tr[(0 if fereastra is None else max(0,a-fereastra)):a-purj+1]=1; tr&=(np.arange(n)%2==0)
        m=T['el']&np.isfinite(y)&tr[:,None]
        if m.sum()<400: continue
        Xt,yt=X[m],y[m]; te=T['el'][a:b]; Z=X[a:b][te]; p=0
        for s in sem:
            p=p+lgb.LGBMRegressor(n_estimators=220,num_leaves=15,learning_rate=.03,min_child_samples=200,subsample=.7,subsample_freq=1,colsample_bytree=.7,reg_lambda=5.,random_state=s,n_jobs=2,verbose=-1,deterministic=True,force_row_wise=True).fit(Xt,yt).predict(Z)
        q=np.full(te.shape,np.nan); q[te]=p/len(sem); S[a:b]=q
    return S

def ponderi(S,T,univ=None,top=40,scurt_top=None,long=True,short=True,minim=15,frac=.2,egal=False):
    """ponderi decise la inchiderea zilei d; brut 1 (0,5 pe sens)"""
    n,N=S.shape; W=np.zeros((n,N)); el=T['el'] if univ is None else T['el']&univ
    U=np.zeros((n,N),bool)
    for d in range(n):
        j=np.where(el[d]&np.isfinite(S[d]))[0]
        if len(j)<minim: continue
        j=j[np.argsort(-T['vm'][d,j],kind='stable')][:top]; U[d,j]=1; k=max(1,int(round(len(j)*frac)))
        iv=np.ones(N) if egal else 1/T['v60'][d]
        if long:
            L=j[np.argsort(-S[d,j],kind='stable')][:k]; W[d,L]+=.5*iv[L]/iv[L].sum()
        if short:
            js=j if scurt_top is None else j[:scurt_top]; ks=k if scurt_top is None else max(1,int(round(len(js)*frac)))
            H=js[np.argsort(S[d,js],kind='stable')][:ks]; W[d,H]-=.5*iv[H]/iv[H].sum()
    return W,U

def conturi(W,T,intarz=0,cost=1.,tine=7,fin=.10,imprumut=0.,cost_fix=None,detalii=False):
    """fiecare felie: 1/7 din capital constant, unitati = pondere/pret de intrare; intrare deschidere d+1+intarz, iesire dupa 7 zile"""
    P=T['of']; n,N=P.shape; e=1+intarz
    Pn=np.where(np.isfinite(P),P,0.); q=np.zeros((n,N)); 
    ok=np.zeros((n,N),bool); ok[:n-e]=T['are'][e:]
    q[e:]=np.where(ok[:n-e]&(Pn[e:]>0),W[:n-e]/tine/np.where(Pn[e:]>0,Pn[e:],1),0)
    cs=np.cumsum(q,0); Q=cs.copy(); Q[tine:]-=cs[:-tine]; Q[np.abs(Q)<1e-13*np.maximum(np.abs(cs),1e-300)]=0
    dP=np.zeros((n,N)); dP[:-1]=np.where((Pn[1:]>0)&(Pn[:-1]>0),Pn[1:]-Pn[:-1],0)
    pn=Q*dP; dQ=np.diff(np.vstack([np.zeros(N),Q]),axis=0); tr=np.abs(dQ)*Pn
    if cost_fix is None:
        vm=np.where(np.isfinite(T['vm']),T['vm'],-1); vm=np.vstack([vm[:1],vm[:-1]])
        r=(-vm).argsort(1).argsort(1); ct=np.where(r<5,.00105,.0018)
    else: ct=cost_fix
    no=Q*Pn; c=(tr*ct*cost).sum(1); f=np.maximum(no,0).sum(1)*fin/365+np.maximum(-no,0).sum(1)*imprumut/365
    out=pd.DataFrame(dict(brut=pn.sum(1),cost=c,fin=f,net=pn.sum(1)-c-f,rulaj=tr.sum(1),lung=np.maximum(no,0).sum(1),scurt=np.maximum(-no,0).sum(1)))
    return (out,pn,no,tr*ct*cost) if detalii else out

def tnw(x,L=4):
    x=np.asarray(x,float); x=x[np.isfinite(x)]; u=x-x.mean(); n=len(u); s=(u@u)/n
    for k in range(1,L+1): s+=2*(1-k/(L+1))*(u[k:]@u[:-k])/n
    return x.mean()/np.sqrt(s/n) if s>0 else np.nan
def sapt(x,zi): return pd.Series(np.asarray(x),index=zi).resample('W-WED').sum()
def rezumat(x,zi,de='2018-10-02',la=None):
    s=pd.Series(np.asarray(x),index=zi).loc[de:la]; w=s.resample('W-WED').sum()
    cum=s.cumsum(); r=dict(an=round(100*s.mean()*365,1),t=round(tnw(w),2),sharpe=round(s.mean()/s.std()*365**.5,2),dd=round(100*(cum-cum.cummax()).min(),1))
    r['per']={k:(round(100*g.mean()*365,1),round(tnw(g.resample('W-WED').sum()),2)) for k,g in (('<=2020',s[:'2020']),('2021-23',s['2021':'2023']),('>=2024',s['2024':])) if len(g)>30}
    r['ani']={int(y):round(100*g.sum(),1) for y,g in s.groupby(s.index.year)}
    return r
def reg(y,X,L=4):
    X=np.column_stack([np.ones(len(y)),X]);y=np.asarray(y);XX=np.linalg.inv(X.T@X);b=XX@X.T@y;u=(y-X@b)[:,None]*X;S=u.T@u
    for k in range(1,L+1): G=u[k:].T@u[:-k]; S+=(1-k/(L+1))*(G+G.T)
    V=XX@S@XX; return b,b/np.sqrt(np.diag(V))
def kraken(M):
    """listat pe Kraken la acel moment: ultima lumanare saptamanala INCHEIATA la sfarsitul zilei d, volum>0, inchidere la max 5% de Binance"""
    k=json.load(open(D+'saptamanal.json')); zi=M['zi']; n=len(zi); t0=zi[0].value//10**9; al={'BTC':'XBT','DOGE':'XDG'}
    C=M['c'].values; ok=np.zeros(C.shape,bool); vk=np.full(C.shape,np.nan); nep={}
    KO=np.full(C.shape,np.nan)
    for i,a in enumerate(M['a']):
        b=a.split('#')[0][:-4]; b=al.get(b,b)
        if b not in k: continue
        for t,o,c,v in k[b]:
            s=(t-t0)//86400
            if 0<=s<n: KO[s,i]=o                      # deschiderea saptamanii (joi 00:00)
            e=s+6                                      # ultima zi a saptamanii (miercuri): cunoscuta la inchiderea zilei e
            if e<0 or e>=n or not np.isfinite(C[e,i]): continue
            if v and v>0 and abs(np.log(c/C[e,i]))<.05: ok[e:e+7,i]=1; vk[e:e+7,i]=v/7
            else: nep[a]=nep.get(a,0)+1
    return ok,vk,KO,nep
