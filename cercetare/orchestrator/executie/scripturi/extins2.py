"""Verificare pe eșantionul scurt (30 min înainte) pentru piețele cu puține ore sau spread mare: real față de formulă, 20–21 și 22–23."""
from baza import *; from analiza import nw
def F(s,v,T=15):
    x=s/v; tau=.2+3.5*x+85*x*x; p=1-np.exp(-T/tau); im=5.2+.5*s; um=np.maximum(2.85+.40*s+.0065*v,im-3); return im-p*(im-um),p,tau*p,im
Z=[]
for s in simboluri():
    p=Piata(s); t=decizii(p,1805)
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol); t,spr,vol=t[k],spr[k],vol[k]
    for ss in (1,-1):
        a=simuleaza(p,t,ss,T=900); i=simuleaza(p,t,ss,T=0); Z.append((np.full(len(t),s,object),t,spr,vol,a['cost'],i['cost'],a['tip']==1,(a['texec']-t)/60.))
Z=[np.concatenate(z) for z in zip(*Z)]; sy,t,spr,vol,c,ci,um,dt=Z; f,pf_,ta,im=F(spr,vol); x=spr/vol
print('decizii',len(t),'spread p50/p90/p99/max',np.percentile(spr,[50,90,99,100]).round(1),'x p50/p90/p99/max',np.percentile(x,[50,90,99,100]).round(3))
for nume,zz in (('20-21',(0,1)),('22-23',(2,3))):
    print('==',nume,' x=spread/vol:  n, piete, spread, real pasiv15, formula, imediat real/formula, umplut real/formula, asteptare real/formula')
    for lo,hi in ((0,.05),(.05,.1),(.1,.2),(.2,.35),(.35,2)):
        k=np.isin(t//86400,zz)&(x>=lo)&(x<hi)
        if k.sum()<10: continue
        m,e=nw(c[k],np.ones(k.sum()),t[k]//3600); print('  x %.2f-%.2f n=%6d piete=%2d (%s) s=%.1f | %.2f±%.2f f %.2f | %.2f/%.2f | %.3f/%.3f | %.2f/%.2f'%(lo,hi,k.sum(),len(set(sy[k])),','.join(sorted(set(sy[k]))[:6]),spr[k].mean(),m,e,f[k].mean(),ci[k].mean(),im[k].mean(),um[k].mean(),pf_[k].mean(),dt[k].mean(),ta[k].mean()))
    print('  pe spread >15 pb, pe piete:')
    for s in sorted(set(sy)):
        k=(sy==s)&np.isin(t//86400,zz)&(spr>15)
        if k.sum()>=20: print('   %-8s n=%5d s=%.1f v=%.0f | pasiv %.2f f %.2f | imediat %.2f f %.2f | umplut %.2f f %.2f'%(s,k.sum(),spr[k].mean(),vol[k].mean(),c[k].mean(),f[k].mean(),ci[k].mean(),im[k].mean(),um[k].mean(),pf_[k].mean()))
