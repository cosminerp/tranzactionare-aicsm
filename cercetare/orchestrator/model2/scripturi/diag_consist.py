"""Sanatate: micul portofoliu al unei trasaturi (cum il vede LIN-S) fata de acelasi semnal trecut prin portofoliul adevarat (DEV)."""
from runda import *
M,S=incarca(); z=np.load(L+'tablou_v4.npz'); T0=pd.DatetimeIndex(np.load(L+'aux_v4.npz')['T']); rows=z['rows']; f=T0[rows//M.N]<=pd.Timestamp('2024-12-31'); rows=rows[f]; X=z['X'][f]; nume=list(z['nume']); a=list(M.activ); T=M.T; e=rezidual_zi(M.R,np.maximum(M.v60,.01),M.b1,M.b2,M.gama,a.index('BTC'),a.index('ETH'),M.fb); UK=(np.nan_to_num(M.rk,nan=1e9)<=100)[rows//M.N,rows%M.N]; UB=(np.nan_to_num(M.rb,nan=1e9)<=100)[rows//M.N,rows%M.N]
sh=lambda x:round(float(x.mean()/x.std()*365**.5),2)
for k,sg in (('im30',1),('im60',1),('im14',1),('imdiv',1),('fn1',-1),('ema50',1),('poz20',1),('ac30',1)):
    j=nume.index(k); m=np.full((len(T),M.N),np.nan,np.float32); m.ravel()[rows]=np.nan_to_num(X[:,j])*sg; o=[]
    for pn,U,d0 in (('kraken',UK,'2022-07-20'),('binance',UB,'2020-01-10')):
        P1,_=portofolii_trasaturi(X[U][:,[j]]*sg,rows[U],M.N,len(T),e,np.ones(int(U.sum()),np.float32),M.b1,M.bm); p=pd.Series(P1[:,0],T).loc[d0:]
        d,W=M.ruleaza([m],pn,neted=7,banda=False,H=7.); g=(d.brut+d.fin); d1,W1=M.ruleaza([m],pn,neted=1,H=7.); g1=(d1.brut+d1.fin); o.append(f"{pn}: LIN-S vede {sh(p):5.2f} | portofoliu mediat 7 zile, fara banda {sh(g):5.2f} | cu banda {sh(g1):5.2f} net {sh(d1.net):5.2f} rot {100*d1.rotatie.mean():.0f}% | corel {np.corrcoef(p.reindex(g.index).fillna(0),g)[0,1]:.2f}")
    print(k,*o,sep='\n    ',flush=True)
