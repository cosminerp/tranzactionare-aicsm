"""Pe zilele cu registru adevărat: intrările motorului (fără retragere) față de cele presupuse de sim3 (tranzacții). Comune, în plus, lipsă, cu câștigul lor la 5 min."""
from ruleaza_registru import *
def net5(pf,sens,p,q,tms): pp=ia(pf); y=sens*(V_la(pp,pre(pf)['V'],tms/1000+300)-p)/p*1e4-2; return np.nan_to_num(y)*p*q/1e4
def compara(zile,ks=(0.,.5,1.,1.5,2.),lats=(50,250,1000,3000),**kw):
    for k in ks:
        A=[]
        for pf,zi in zile: s3,z=sim3_zi(pf,zi,k); f=s3['fil']; f=f[(f['x']==0)]; A.append((f['t']+T0*1000,f['sens'],f['p'],f['q']))
        print('k %.1f: sim3 intrări %d, câștig la 5 min %.2f'%(k,sum(len(a[0]) for a in A),sum(net5(pf,a[1],a[2],a[3],a[0]).sum() for (pf,zi),a in zip(zile,A))))
        for lat in lats:
            nc=ns=0; gc=gs=0.; gl=0.; nl=0; imb=0; gi=0.
            for (pf,zi),a in zip(zile,A):
                f=sim4(pf,zi,prelucreaza(pf,zi),k=k,lat=lat,**{**dict(ret_pb=0.,gol=0.),**kw})['fil']; f=f[f['inch']==0]; g=net5(pf,f['sens'],f['p'],f['q'],f['t']); c=np.array([np.any((np.abs(a[0]-x['t'])<1000)&(a[1]==x['sens'])) for x in f],bool) if len(f) else np.zeros(0,bool); l=np.array([not np.any((np.abs(f['t']-t)<1000)&(f['sens']==s)) for t,s in zip(a[0],a[1])],bool) if len(a[0]) else np.zeros(0,bool)
                ga=net5(pf,a[1],a[2],a[3],a[0]); nc+=c.sum(); ns+=(~c).sum(); gc+=g[c].sum(); gs+=g[~c].sum(); nl+=l.sum(); gl+=ga[l].sum(); im=f['imb']==1; imb+=im.sum(); gi+=g[im].sum()
            print('    %4d ms: comune %d (%.2f USD) | în plus %d (%.2f USD), din care cu prețul nostru cel mai bun %d (%.2f) | lipsă din sim3 %d (%.2f USD)'%(lat,nc,gc,ns,gs,imb,gi,nl,gl))
if __name__=='__main__': Z=[(pf,zi) for pf,zi in zile_sosite()]; print(Z); compara(Z)
