import sys,time; from baza import *; from analiza import nw
sys.path.insert(0,'/home/claude/orch/comun'); import comun as cm
A={}
for s in simboluri():
    p=Piata(s); t=decizii(p,7205)
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol); t,spr=t[k],spr[k]
    if len(t)==0: continue
    cr=np.full(len(t),cm.e_moneda(pf(s)))
    for sens in (1,-1):
        f=lambda **kw: simuleaza(p,t,sens,**kw)['cost']
        L={'pasiv15 baza':f(T=900),'pasiv15 umplere stricta':f(T=900,strict=1),'pasiv15 latenta 2s':f(T=900,lat=2),'pasiv15 latenta 3s':f(T=900,lat=3),'pasiv15 latenta 3s stricta':f(T=900,lat=3,strict=1),'imediat latenta 3s':f(T=0,lat=3),'imediat baza':f(T=0)}
        for n,c in L.items(): A.setdefault(n,[]).append((t,spr,c,cr,np.full(len(t),hash(s)%10**9)))
R={n:[np.concatenate(z) for z in zip(*v)] for n,v in A.items()}; et=['<2','2-5','5-10','>10','toate']; o=json.load(open(W+'robust.json'))
def rand(n,k0,nume):
    t,spr,c,cr,sy=R[n]; tr=np.digitize(spr,[2,5,10]); l='%-34s'%nume
    for i in range(5):
        k=k0&((tr==i) if i<4 else True); m,e=nw(c[k],np.ones(k.sum()),t[k]//3600); l+=' | %s %.2f±%.2f'%(et[i],m,e); o.setdefault(nume,{})[et[i]]=(round(float(m),3),round(float(e),3))
    print(l)
for n in R: rand(n,np.ones(len(R[n][0]),bool),n)
for n in ('imediat baza','pasiv15 baza'): rand(n,R[n][3],n+', numai monede'); 
# pondere egala pe piata
for n in ('imediat baza','pasiv15 baza'):
    t,spr,c,cr,sy=R[n]; tr=np.digitize(spr,[2,5,10]); l='%-34s'%(n+', piete egale')
    for i in range(4): k=tr==i; u=[c[k&(sy==a)].mean() for a in np.unique(sy[k]) if (k&(sy==a)).sum()>=200]; l+=' | %s %.2f (%d piete)'%(et[i],np.mean(u),len(u)); o.setdefault(n+', piete egale',{})[et[i]]=round(float(np.mean(u)),3)
    print(l)
json.dump(o,open(W+'robust.json','w'),indent=1)
