"""proba finala a contului prudent: regula livrata (pariuai/minim.py), zi de zi"""
import sys; sys.argv=['x']
from prudent import *
sys.path.insert(0,'/home/claude/orch/pk4')
import importlib.util
s_=importlib.util.spec_from_file_location('minim','/home/claude/orch/pk4/pariuai/minim.py'); MN=importlib.util.module_from_spec(s_); s_.loader.exec_module(MN)
def ruleaza3(g=1.8,minim=200.,E0=1e4,volum=.01,risc=.01,Tt=T,start=0):
    h={}; net=np.zeros(B.n); ct=np.zeros(B.n); br=np.zeros(B.n); nr=np.zeros(B.n); rul=np.zeros(B.n); inch=[]; vii={}; mic=np.zeros(B.n)
    for d in range(B.n):
        t=np.where(viu[d],Tt[d]*g*E0,0.); v=np.nan_to_num(B.vol[B.d0+d],nan=.05); L=np.minimum(np.maximum(med[d]*volum,0.),E0*risc/(2*np.maximum(v,.005))); t=np.clip(t,-L,L)
        w=MN.tinte({int(j):float(t[j]) for j in np.flatnonzero(t)},h,{int(j):float(L[j]) for j in range(B.N)},minim); cost=0.; nou={}
        for p in set(w)|set(h):
            a,b=h.get(p,0.),w.get(p,0.)
            u=b if MN.se_muta(b,a,minim) else a; k=abs(u-a)*c[d][p]; cost+=k; rul[d]+=abs(u-a)/E0
            if a and a*u<=0: x=vii.pop(p); inch.append((x[0]-k*abs(a)/max(abs(u-a),1e-9),x[1],d-x[2])); k*=abs(u)/max(abs(u-a),1e-9)
            if u and a*u<=0: vii[p]=[-k,abs(u),d]
            elif u: vii[p][0]-=k; vii[p][1]=max(vii[p][1],abs(u))
            if u: nou[p]=u
        gz=0.
        for p,u in nou.items(): x=u*(r[d][p]-f[d][p]); gz+=x; vii[p][0]+=x
        net[d]=(gz-cost)/E0; ct[d]=cost/E0; br[d]=sum(map(abs,nou.values()))/E0; nr[d]=len(nou); mic[d]=sum(abs(u)<100 for u in nou.values()); h={p:u*(1+r[d][p]) for p,u in nou.items() if abs(u*(1+r[d][p]))>1}
    return dict(net=net,cost=ct,brut=br,nr=nr,rul=rul,inch=np.array(inch),mici=mic)
if __name__=='__main__':
    for g in (1.6,1.7,1.8):
        S=ruleaza3(g); arata(f'x{g}, regula livrata',S); I=S['inch']; print('     inchise',len(I),'pe plus',round(100*(I[:,0]>0).mean()),'% medie',round(I[:,0].mean(),2),'USD, peste +20:',round(100*(I[:,0]>=20).mean()),'%, zile',np.median(I[:,2]),'mici/zi',S['mici'].mean().round(2),'poz p10/p90',np.percentile(S['nr'],[10,90]))
