# Pasul 4: rețetele încercate, pe aceleași 12 trimestre (de asta pragul crește cu numărul de încercări).
import sys,os,time
for v in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"): os.environ[v]="1"
sys.path.insert(0,__import__('os').environ.get('AITRADING','../..'))
import numpy as np
from pariuai.geometrie import lucru as U, invata as I
A=[np.load(__import__('os').environ.get('GEO','.')+f'/cazuri_{k}.npz') for k in (0,1)]
d={k:np.concatenate([a[k] for a in A]) for k in A[0].files}; o=np.argsort(d['g'],kind='stable'); d={k:v[o] for k,v in d.items()}
X=d['X'].astype('f4'); B=np.stack([d['g'],d['tf'],d['net'],d['r']],1).astype('f8'); y=np.clip(d['r'],-1.4,1.7).astype('f4'); w=np.where(d['tf']==24,4,np.where(d['tf']==4,2,1)).astype('f4'); ora=int(d['g'].max())+24
class S: 
    oprire=None; mers=U.Geometru.mers; face=staticmethod(U.Geometru.face); ceas=time.time
    def voie(s): pass
for r in eval(sys.argv[1]):
    r={**U.RETETA,**r}; t0=time.time(); k,T=S().mers(X,B,y,w,r,ora); m,t=I.pe_zile(B[k,2],B[k,0]//24); print(r,'net %+.3f t %+.2f plus %d/%d n %d'%(m,t,sum(x[2]>0 for x in T),len(T),len(k)),round(time.time()-t0),'s',flush=True)
