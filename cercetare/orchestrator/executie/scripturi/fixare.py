from analiza import *
from formula import ols
import io,contextlib
R=incarca(); D=R['zi']<2; s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10']
c=R['3_asteapta_15m|c|cost'].astype(float); dt=R['3_asteapta_15m|c|dt']/60.0
X=np.c_[np.ones(len(s)),s,v]; be,C=ols(X[D],c[D],b[D]); print('cost pasiv15 = %.3f + %.4f s + %.5f vol'%tuple(be),'se',np.sqrt(np.diag(C)).round(4))
q=(s/v)**2*60; Z=np.c_[np.ones(len(s)),q]; bt,Ct=ols(Z[D],dt[D],b[D]); print('tau(min) = %.3f + %.3f*(s/vol)^2*60'%tuple(bt),'se',np.sqrt(np.diag(Ct)).round(3))
Z2=np.c_[np.ones(len(s)),s/v*10]; bt2,Ct2=ols(Z2[D],dt[D],b[D]); print('tau(min) = %.3f + %.3f*(10 s/vol)'%tuple(bt2),'se',np.sqrt(np.diag(Ct2)).round(3))
tv=np.digitize(v,[51.8,80.5]); print('celule: medii reale (cost, tau) fata de formula, zilele 20-21')
for i in range(4):
    for j in range(3):
        k=D&(tr==i)&(tv==j)
        if k.sum()<200: continue
        x=X[k].mean(0); m,e=med(c,b,k); print('%-5s vol%d cost %.2f±%.2f formula %.2f (+1.64se %.2f) | tau %.2f f1 %.2f f2 %.2f'%(et[i],j,m,e,x@be,x@be+1.64*np.sqrt(x@C@x),dt[k].mean(),(Z[k]@bt).mean(),(Z2[k]@bt2).mean()))
print('pe piete, 20-21: n, spread, vol, cost pasiv15, imediat, tau, f1, f2')
for a in sorted(set(R['sim'][D])):
    k=D&(R['sim']==a); print('%-6s %5d %6.2f %6.1f | %6.2f %6.2f | formula %.2f | %.2f %.2f %.2f'%(a,k.sum(),s[k].mean(),v[k].mean(),c[k].mean(),R['1_imediat|c|cost'][k].mean(),(X[k]@be).mean(),dt[k].mean(),(Z[k]@bt).mean(),(Z2[k]@bt2).mean()))
