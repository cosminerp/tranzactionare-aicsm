"""Câte mesaje cere regula și ce se pierde dacă le rărim. R2 și R3, 250 ms, registru sintetic, 304 zile-piață. python3 mesaje.py 14"""
from serie2 import *
VAR={'normal':{},'rar':dict(tol_dep=3.,tol_apr=8.,pauza=5000),'foarte rar':dict(tol_dep=5.,tol_apr=15.,pauza=15000)}
if __name__=='__main__':
    fj=W+'rez/mesaje.json'; L=json.load(open(fj)) if os.path.exists(fj) else {}; t0=time.time(); lim=float(sys.argv[1]); T=lista()[::2]        # o zi-piață din două, ca să țină puțin
    for pf,zi in T:
        n=pf+'_'+zi
        if n in L: continue
        if time.time()-t0>lim: break
        nt,np_=binance_ms(pf,zi); R=urma(pf,zi,sintetic(pf,zi,.5,dict(nt=nt,np=np_))); L[n]={'%s|%s'%(v,m):(lambda x:[x['net'],x['mesaje'],x['brut_usd']])(sim4(pf,zi,R,k=VR[v],lat=250,gol=0.,**kw)) for v in ('R2','R3') for m,kw in VAR.items()}
    json.dump(L,open(fj,'w')); print(len(L),'din',len(T),round(time.time()-t0,1))
    if len(L)==len(T):
        for v in ('R2','R3'):
            for m in VAR: x=np.array([L[k]['%s|%s'%(v,m)] for k in L],float); print(v,'%-11s'%m,'net %.3f USD pe zi-piață; mesaje pe zi și piață %6d (maxim %d) = %.2f pe secundă la 15 piețe, %.1f la 70'%(x[:,0].mean(),x[:,1].mean(),x[:,1].max(),x[:,1].mean()*15/86400,x[:,1].mean()*70/86400))
