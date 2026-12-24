from paritate import *
for pf,zi,k,ore in (('PF_SOXLUSD','2026-11-04',1.,(12,13)),('PF_FARTCOINUSD','2026-11-04',.5,(6,9)),('PF_FETUSD','2026-11-12',.5,(16,19))):
    r=prelucreaza(pf,zi); t=time.time(); f=reda(pf,zi,r,ore=ore,k=k); g=sim4(pf,zi,r,ore=ore,k=k,gol=0.)['fil']; dif=sum(1 for a,b in zip(f,g) if a[0]!=b['t'] or a[1]!=b['sens'] or abs(a[3]/b['p']-1)>1e-9 or abs(a[4]-b['q'])>1e-3*b['q']); print(pf,zi,ore,'k',k,'umpleri: motor',len(f),', C',len(g),', diferite',dif,round(time.time()-t,1),'s',flush=True)
