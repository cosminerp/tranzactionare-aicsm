"""Pe cele 5 zile cu registru adevărat: aceeași regulă măsurată în trei feluri. Care e mai aproape de adevăr?"""
from serie2 import *
Z=[('PF_FARTCOINUSD','2026-11-04'),('PF_FETUSD','2026-11-04'),('PF_FETUSD','2026-11-12'),('PF_MONUSD','2026-11-04'),('PF_SOXLUSD','2026-11-04')]
A=json.load(open(W+'rez/serie2.json')); B=json.load(open(W+'rez/serie3.json')); VK={**VR,'k=0,5':.5,'k=1,5':1.5}
for v,k in VR.items():
    for lat in (250,1000):
        a=[rand(pf,sim4(pf,zi,prelucreaza(pf,zi),k=k,lat=lat,gol=0.)) for pf,zi in Z]; g=[rand(pf,sim4(pf,zi,prelucreaza(pf,zi),k=k,lat=lat)) for pf,zi in Z]; f=lambda L,c:[sum(L[p+'_'+z][c][x] for p,z in Z) for x in ('net','n')]+[sum(L[p+'_'+z][c]['i300']+L[p+'_'+z][c]['e300'] for p,z in Z)]
        s=f(A,'s|%s|%d'%(v,lat)); m=f(B,'m|%s|%d'%(v,lat)); q=lambda L:(sum(x['net'] for x in L),sum(x['n'] for x in L),sum(x['i300']+x['e300'] for x in L)); print('%s %4d ms (5 zile-piață): REGISTRU net %6.2f, intrări %3d, la 5 min %6.2f | cu regula adâncimii %6.2f, %3d, %6.2f | știut %6.2f, %3d, %6.2f | pesimist %6.2f, %3d, %6.2f'%(v,lat,*q(a),*q(g),*m,*s))
