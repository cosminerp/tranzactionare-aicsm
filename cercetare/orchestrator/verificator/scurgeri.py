"""Viitor stricat: tot ce e dupa ziua t devine zgomot; scorurile pana la t trebuie identice bit cu bit. Codul meu si codul lui."""
import sys,gc,json; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *; import lightgbm as lgb
R={}; S0=np.load('/home/claude/orch/verificator/lucru/S.npy'); M=incarca(); zi=M['zi']; a0=M['a']; W0,_=ponderi(S0,trasaturi(M)); del M; gc.collect()
def sc_al_meu(cut):
    t=int(np.searchsorted(zi,np.datetime64(cut))); M=incarca(strica_de_la=int(zi[t].value//10**6)); T=trasaturi(M); assert (M['a']==a0).all()
    n0=int(np.searchsorted(zi,np.datetime64('2018-10-01'))); a=n0+(t-n0)//56*56
    # reface numai pliul care contine t
    S=scoruri(T,zi,start=str(zi[a].date()),pana=a); W,_=ponderi(S,T)
    d=slice(a,t+1); return dict(zile=t-a+1,scoruri_identice=bool(np.array_equal(S[d],S0[d],equal_nan=True)),ponderi_identice=bool(np.array_equal(W[d],W0[d])),dupa_t_difera=bool(not np.array_equal(S[t+1:a+56],S0[t+1:a+56],equal_nan=True)))
for c in('2020-03-20','2022-05-05','2025-10-09'): R['al_meu '+c]=sc_al_meu(c); print(c,R['al_meu '+c],flush=True); gc.collect()
sys.path.insert(0,'/home/claude/orch/antrenare/livrare'); import studiu_zilnic as Z
def al_lui(strica,t):
    W=Z.date(); r=np.random.default_rng(3)
    if strica:
        for k in W:
            v=W[k].values.copy(); v[t+1:]*=np.exp(r.normal(0,1,v[t+1:].shape)); W[k]=pd.DataFrame(v,W[k].index,W[k].columns)
    F,el,volm,v60,P,intra,y,yb=Z.trasaturi(W); del W; E=el.values; Y=y.values
    n0=int(np.searchsorted(P.index,pd.Timestamp('2018-10-01').value//10**6)); a=n0+(t-n0)//56*56
    X=np.empty((int(E.sum()),len(F)),np.float32)
    for i,k in enumerate(list(F)): X[:,i]=F.pop(k).values[E]
    X[~np.isfinite(X)]=np.nan; hi=a-Z.PURJ; tr=np.zeros(E.shape,bool); tr[:hi+1]=E[:hi+1]&np.isfinite(Y[:hi+1]); tr[1::2]=False
    te=np.zeros(E.shape,bool); te[a:t+1]=E[a:t+1]
    return te, lgb.LGBMRegressor(**Z.PAR,random_state=1).fit(X[tr[E]],Y[tr]).predict(X[te[E]])
for c in('2020-03-20','2022-05-05','2025-10-09'):
    t=int(np.searchsorted(zi,np.datetime64(c))); e1,p1=al_lui(False,t); gc.collect(); e2,p2=al_lui(True,t); gc.collect()
    R['al_lui '+c]=dict(n=len(p1),univers_identic=bool((e1==e2).all()),scoruri_identice=bool(len(p1)==len(p2) and (p1==p2).all())); print(c,R['al_lui '+c],flush=True)
json.dump(R,open('/home/claude/orch/verificator/lucru/scurgeri.json','w'),indent=1)
