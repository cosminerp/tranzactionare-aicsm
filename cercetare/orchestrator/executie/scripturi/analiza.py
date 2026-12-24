import numpy as np, json, glob, os
from baza import W, POL
def nw(num,den,bloc,L=3):
    """Medie = sum(num)/sum(den); eroare pe blocuri de oră cu Newey-West."""
    b=np.asarray(bloc); u=np.arange(b.min(),b.max()+1); i=b-b.min(); N=np.bincount(i,num,len(u)); D=np.bincount(i,den,len(u)); m=N.sum()/D.sum(); e=N-m*D
    v=(e@e)+sum(2*(1-l/(L+1))*(e[l:]@e[:-l]) for l in range(1,L+1)); return m,np.sqrt(max(v,0))/D.sum()
def incarca(q=300,sim=None):
    R={}; 
    for f in sorted(glob.glob(W+'dec_%d/*.npz'%q)):
        s=os.path.basename(f)[:-4]
        if sim and s not in sim: continue
        z=np.load(f); n=len(z['t']); 
        for c in z.files: R.setdefault(c,[]).append(z[c])
        R.setdefault('sim',[]).append(np.full(n,s))
    R={c:np.concatenate(v) for c,v in R.items()}; R['bloc']=R['t']//3600; R['zi']=R['t']//86400; return R
def med(x,b,k=None):
    k=np.isfinite(x) if k is None else k&np.isfinite(x); return nw(x[k].astype(float),np.ones(k.sum()),b[k])
