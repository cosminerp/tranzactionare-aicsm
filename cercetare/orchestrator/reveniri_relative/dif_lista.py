"""Cat umfla lista orara de azi rezultatele LONG: castigul acoperit de a doua zi, monedele din lista de azi fata de restul (perpetue Binance cu cele scoase, primele 60 dupa volum, DEV)."""
import sys; sys.path.insert(0,'/home/claude/orch/s_reziduuri/livrare'); from zilnic_a6 import *
l60={moneda(s) for s in panou('orar.csv.gz',['c'])['c'].columns}; X=incarca_perp(); az=np.array([moneda(s) in l60 for s in X['S']]); e,b,sg=rezid_zi(X); O=X['o']; T,N=e.shape; y=np.full((T,N),np.nan); y[:T-2]=O[2:]/O[1:T-1]-1; y=y-b[...,0]*y[:,:1]-b[...,1]*y[:,1:2]
z=e/sg; vr=np.log(np.maximum(X['v'],1e-9)/np.maximum(intarzie(X['mv'],1),1e-9))
def dif(m):
    a=m&az[None]&np.isfinite(y); c=m&~az[None]&np.isfinite(y); ma,mc=y[a].mean(),y[c].mean(); t=np.arange(T); s=np.zeros(T)
    np.add.at(s,np.where(a)[0],(y[a]-ma)/a.sum()); np.add.at(s,np.where(c)[0],-(y[c]-mc)/c.sum()); return f'lista de azi {1e4*ma:+.1f} pb ({a.sum()}), restul {1e4*mc:+.1f} pb ({c.sum()}), diferenta {1e4*(ma-mc):+.1f}, t {(ma-mc)/np.sqrt((s**2).sum()):.2f}'
u=X['top']; print('orice zi:',dif(u&np.isfinite(e))); print('dupa miscare mare cu volum 3x:',dif(u&(np.abs(z)>=2.5)&(vr>=np.log(3)))); print('  numai urcari:',dif(u&(z>=2.5)&(vr>=np.log(3)))); print('  numai caderi:',dif(u&(z<=-2.5)&(vr>=np.log(3))))
