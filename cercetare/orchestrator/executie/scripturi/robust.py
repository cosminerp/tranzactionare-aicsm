"""Controale: mărimea ordinului, regula fără ora serverului, latență, umplere mai strictă, treapta cu reacție, sensul mișcării de dinainte. Pe toate 4 zilele, pe trepte; politica 15 min."""
import sys,time; from baza import *; from analiza import nw
t00=time.time(); A={}
for s in simboluri():
    p=Piata(s); t=decizii(p,7205)
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol); t,spr,vol=t[k],spr[k],vol[k]
    if len(t)==0: continue
    t0m=(t//60*60).astype('i4'); t0m=np.where((p.varsta[t0m]<=15)&(p.urm_rau[t0m]>t0m+7205),t0m,t)
    for sens in (1,-1):
        f=lambda tt=t,**kw: simuleaza(p,tt,sens,**kw)['cost']
        L={'imediat 300':f(T=0),'pasiv15 300':f(T=900),'imediat 100':f(T=0,Q=100.),'pasiv15 100':f(T=900,Q=100.),'imediat 500':f(T=0,Q=500.),'pasiv15 500':f(T=900,Q=500.),
           'pasiv15 fara ts_server':f(T=900,regula=1),'pasiv15 la 5s':f(T=900,N=5),'pasiv15 la 30s':f(T=900,N=30),'treapta15':f(T=900,treapta=1),'treapta15 cu reactie':f(T=900,treapta=1,stres=1),
           'imediat la :00':f(t0m,T=0),'pasiv15 la :00':f(t0m,T=900)}
        for n,c in L.items(): A.setdefault(n,[]).append((t,spr,c))
R={n:[np.concatenate(z) for z in zip(*v)] for n,v in A.items()}
et=['<2','2-5','5-10','>10','toate']; o={}
for n,(t,spr,c) in R.items():
    tr=np.digitize(spr,[2,5,10]); l='%-26s'%n
    for i in range(5):
        k=(tr==i) if i<4 else np.ones(len(t),bool); m,e=nw(c[k],np.ones(k.sum()),t[k]//3600); l+=' | %s %.2f±%.2f'%(et[i],m,e); o.setdefault(n,{})[et[i]]=(round(float(m),3),round(float(e),3))
    print(l)
json.dump(o,open(W+'robust.json','w'),indent=1); print(round(time.time()-t00,1),'s')
