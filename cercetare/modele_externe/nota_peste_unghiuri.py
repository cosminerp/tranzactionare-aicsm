import sys, json; sys.argv=['x','x']; from externe import *
import importlib; import pariuai; pariuai.__path__.insert(0,'/home/claude/orch/pk4/pariuai'); from pariuai.analist import motor as MO, unghiuri as UN
K=C.kraken_zilnic(['o','h','l','c','vol']); al=lambda x: x.reindex(index=B.iq,columns=B.sim).to_numpy(float); o_,h_,l_,cc=(al(K[k]) for k in 'ohlc'); u_=cc*al(K['vol']); va=np.vstack([np.zeros((1,B.N)),np.cumsum(np.isfinite(cc),0)])
def rest(nume):
    J=json.load(open(U+nume+'.json')); A,Bb,R2=[],[],[]
    for z,P_,s in zip(J['zile'],J['piete'],J['scor']):
        d=E[z]; j=np.array([B.ps[p] for p in P_]); s=np.array([np.nan if x is None else x for x in s],float); y=cc[d+6,j]/cc[d-1,j]-1; F=slice(d-100,d); X,ok,vol_,_=UN.o_zi(o_[F],h_[F],l_[F],cc[F],u_[F],{k:B.W[k][d] for k in UN.SURSE},B.ps['PF_XBTUSD'],va[d]); X=X[j]; v=vol_[j]
        f=np.isfinite(s)&np.isfinite(y)&np.isfinite(v)
        if f.sum()<30: continue
        r=lambda q: (rk(np.nan_to_num(q,nan=np.nanmedian(q)))-(len(q)-1)/2)/len(q); a=r(s[f]/v[f]); yr=r(y[f]/v[f]); Z=np.stack([r(X[f][:,k].astype(float)) for k in range(MO.NU) if np.nanstd(X[f][:,k])>0],1); co=np.linalg.lstsq(Z.T@Z+np.eye(Z.shape[1])*.3,Z.T@a,rcond=None)[0]; p=Z@co; A.append(cor(a,yr)); Bb.append(cor(a-p,yr)); R2.append(1-((a-p)@(a-p))/(a@a))
    print(nume,'singur',t(A),'| dupa ce scoatem ce stiu cele 23 de unghiuri',t(Bb),'| cat din el era deja stiut',round(float(np.mean(R2)),2))
rest('chronos2'); rest('kronos')
