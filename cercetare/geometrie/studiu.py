# Pasul 1: strânge cazurile (formă, trăsături, rezultat după costuri) din panoul orar. Argument: partea 0 sau 1.
import os,sys,time
for v in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","MKL_NUM_THREADS"): os.environ[v]="1"
import numpy as np
sys.path.insert(0,__import__('os').environ.get('AITRADING','../..'))
from pariuai.atelier.panou import Panou
from pariuai.geometrie import invata as I, forme as G
par,din=int(sys.argv[1]),int(sys.argv[2])
P=Panou(__import__('os').environ.get('GEO','.')+'/panou'); B=I.btc(P); LU=I.lumea(P); TI=list(G.TIPURI); t0=time.time()
O={k:[] for k in ('X','m','tf','tip','g','net','r','rc','netc','vol')}
g=np.random.default_rng(par)
for m in range(par,len(P.S),din):
    if P.activ[m] or P.S[m].endswith('*') or len(P.c[m])<24*60: continue
    for tf in I.TF:
        L,X,q=I.cazuri(P,m,tf,B,lume=LU)
        if not L: continue
        gg=q[0]; A=G.atr(q[2],q[3],q[4]); C=q[4]
        R=[];C_=[];ok=[]
        for j,(t,gi,i,p,nv,a,vol) in enumerate(L):
            s=1 if G.TIPURI[t][0]=='LONG' else -1
            r=I.rezultat(P,m,gi,s,a,vol,tf)
            if r is None: continue
            k=i+int(g.integers(20,121))*(1 if g.random()<.5 else -1); k=min(max(k,20),len(gg)-1)
            rc=I.rezultat(P,m,int(gg[k]),s,A[k],vol,tf) if A[k]>0 else None
            ok.append(j); R.append((r[0],r[1])); C_.append((rc[0],rc[1]) if rc else (np.nan,np.nan))
        if not ok: continue
        ok=np.array(ok); R=np.array(R,'f4'); C_=np.array(C_,'f4')
        O['X'].append(X[ok]); O['m'].append(np.full(len(ok),m,'i2')); O['tf'].append(np.full(len(ok),tf,'i1')); O['tip'].append(np.array([TI.index(L[j][0]) for j in ok],'i1')); O['g'].append(np.array([L[j][1] for j in ok],'i4'))
        O['net'].append(R[:,0]); O['r'].append(R[:,1]); O['netc'].append(C_[:,0]); O['rc'].append(C_[:,1]); O['vol'].append(np.array([L[j][6] for j in ok],'f4'))
    if (m//din)%25==0: print(par,m,len(P.S),P.S[m],round(time.time()-t0),'s',sum(map(len,O['g'])),flush=True)
np.savez(__import__('os').environ.get('GEO','.')+f'/cazuri_{par}.npz',**{k:np.concatenate(v) for k,v in O.items()}); print('gata',par,round(time.time()-t0),flush=True)
