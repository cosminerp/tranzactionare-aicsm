# Pasul 3: examenul pe 12 trimestre la rând; rețeaua învață numai din ce a fost înainte.
import sys,time,numpy as np,datetime as D
sys.path.insert(0,__import__('os').environ.get('AITRADING','../..'))
from pariuai.geometrie import invata as I, forme as G
A=[np.load(__import__('os').environ.get('GEO','.')+f'/cazuri_{k}.npz') for k in (0,1)]
d={k:np.concatenate([a[k] for a in A]) for k in A[0].files}; o=np.argsort(d['g'],kind='stable'); d={k:v[o] for k,v in d.items()}
g,tf,net,r,X=d['g'],d['tf'],d['net'],d['r'],d['X'].astype('f4'); sens=X[:,27]; y=np.clip(r,-1.4,1.7).astype('f4'); w=np.where(tf==24,4,np.where(tf==4,2,1)).astype('f4')
ora=lambda a,l:int(D.datetime(a,l,1,tzinfo=D.timezone.utc).timestamp()//3600)-457752
Q=[(a,l) for a in (2023,2024,2025,2026) for l in (1,4,7,10)][2:]; T=[]
print('trim      n    net%    t   | LONG n net% | SHORT n net% | 1h 4h zi net% | toate net% | martor net% (aceleasi)')
for a,l in Q:
    t0=ora(a,l); t1=ora(a+(l==10),1 if l==10 else l+3); i=g<t0-240; e=(g>=t0)&(g<t1); v=(g>=t0-180*24)&(g<t0-240)
    if e.sum()<500: continue
    M=I.antreneaza(X[i],y[i],w[i]); 
    p=I.spune(M,X[e]); prag=np.quantile(I.spune(M,X[v]),.9); s=p>=prag; k=np.flatnonzero(e)[s]; T.append(k)
    m,t=I.pe_zile(net[k],g[k]//24); f=lambda q:('%5d %+.2f'%(q.sum(),net[k][q].mean())) if q.sum() else '    0   -  '
    print(a,l,'%6d %+.3f %+.1f |'%(len(k),m,t),f(sens[k]>0),'|',f(sens[k]<0),'|',' '.join('%+.2f'%net[k][tf[k]==z].mean() if (tf[k]==z).any() else '-' for z in I.TF),'| %+.3f'%net[e].mean(),'| %+.3f'%np.nanmean(d['netc'][k]),flush=True)
k=np.concatenate(T); m,t=I.pe_zile(net[k],g[k]//24); print('TOTAL',len(k),'net %+.3f%% t %+.2f'%(m,t),'| LONG %+.3f t %+.1f'%I.pe_zile(net[k][sens[k]>0],g[k][sens[k]>0]//24),'| SHORT %+.3f t %+.1f'%I.pe_zile(net[k][sens[k]<0],g[k][sens[k]<0]//24)); q=np.isfinite(d['netc'][k]); print('fata de martor %+.3f t %+.2f'%I.pe_zile((net[k]-d['netc'][k])[q],g[k][q]//24)); 
for z in I.TF: j=k[tf[k]==z]; print('tf',z,len(j),'net %+.3f t %+.2f'%I.pe_zile(net[j],g[j]//24),'vs martor %+.3f t %+.2f'%I.pe_zile((net[j]-d['netc'][j])[np.isfinite(d['netc'][j])],g[j][np.isfinite(d['netc'][j])]//24))
np.save(__import__('os').environ.get('GEO','.')+'/alese.npy',k)
