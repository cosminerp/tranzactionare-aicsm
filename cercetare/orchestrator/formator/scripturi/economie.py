"""Pasul 2: economia brută a celui umplut (maker), pe DEV. Câștig în pb față de prețul de umplere, evaluat la Binance corectat; greutate = min(USD, 300)."""
from baza import *
H=(0,1,5,30,60); DIN=0
def fisa(pf,det=False):
    p=ia(pf)
    if p.n<200 or not p.are_bin: return None
    V=valoare(p); t=p.e_ts/1000; m=-p.e_sg.astype(float); zi=((t-T0)//86400).astype(int); w=np.minimum(p.usd,300.); o={'pf':pf,'tranz_zi':round(p.n/len(np.unique(zi))),'usd_zi':round(p.usd.sum()/len(np.unique(zi))),'zile':len(np.unique(zi)),'spread':round(float(np.nanmedian(p.sp)),1)}
    o['marcaj0']=[round(x,2) for x in medie_zile(m*(p.e_mk-p.px)/p.px*1e4,w,zi)[:2]]
    Y={h:m*(V_la(p,V,t+60*h)-p.px)/p.px*1e4 for h in H}
    for h in H: o['m%d'%h]=[round(x,2) for x in medie_zile(Y[h],w,zi)[:2]]
    r=np.abs(np.diff(np.log(p.B)))*1e4; o['sigma1m']=round(float(np.sqrt(np.nanmean(r**2))),1)
    if det:
        ora=((t%86400)//3600).astype(int); var=(p.e_ts-p.e_pl)/1000; f=p.meta['fel']; lic=np.isin(p.e_fel,[i for i,x in enumerate(f) if 'iquid' in x])
        T={}
        for nume,g in (('ora',[(ora>=a)&(ora<a+4) for a in range(0,24,4)]),('usd',[(p.usd>=a)&(p.usd<b) for a,b in ((0,20),(20,100),(100,300),(300,1000),(1000,1e12))]),('taker_total_usd',[(p.px*p.e_tq>=a)&(p.px*p.e_tq<b) for a,b in ((0,20),(20,100),(100,300),(300,1000),(1000,5000),(5000,1e12))]),('varsta',[(var>=a)&(var<b) for a,b in ((-1,.005),(.005,.1),(.1,1),(1,10),(10,60),(60,600),(600,1e12))]),('fel',[p.e_fel==i for i in range(len(f))]),('dist',[(m*(p.e_mk-p.px)/p.px*1e4>=a)&(m*(p.e_mk-p.px)/p.px*1e4<b) for a,b in ((-1e9,-10),(-10,-5),(-5,0),(0,5),(5,10),(10,20),(20,40),(40,80),(80,1e9))])):
            T[nume]=[[int(k.sum()),round(float(w[k].sum()/w.sum()),3)]+[round(x,2) for h in (0,1,5,30) for x in medie_zile(Y[h][k],w[k],zi[k])[:2]] for k in g]
        o['det']=T; o['fel']=f
    return o
if __name__=='__main__':
    L=[]; det='det' in sys.argv
    for pf in sorted(piete()):
        o=fisa(pf,True)
        if o is None: continue
        L.append(o); print('%-14s zile %2d tranz/zi %5d USD/zi %9d spread %5.1f sig1m %5.1f | marcaj0 %6.2f | la 0: %6.2f±%.2f 1m: %6.2f±%.2f 5m: %6.2f±%.2f 30m: %6.2f±%.2f 60m: %6.2f±%.2f'%(pf,o['zile'],o['tranz_zi'],o['usd_zi'],o['spread'],o['sigma1m'],o['marcaj0'][0],*o['m0'],*o['m1'],*o['m5'],*o['m30'],*o['m60']),flush=True)
        if det:
            for k,v in o['det'].items():
                print('   ',k)
                for i,r in enumerate(v): print('      ',i,(o['fel'][i] if k=='fel' else ''),r)
    json.dump(L,open(W+'rez/economie.json','w'))
