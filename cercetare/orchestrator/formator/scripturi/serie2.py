"""Plasa adâncă pe 16 piețe × 19 zile, Binance la 100 ms. Porții scurte: python3 serie2.py 15 (secunde). Pentru fiecare zi-piață:
 - R1–R3 pe registru sintetic la 250 ms și 1 s (prudent: nu știe adevăratul cel mai bun preț Kraken);
 - intrările din tranzacții (sim3) cu istoria Binance dinaintea lor: cât se mișcase împotriva noastră și de cât timp -> ce rămâne dacă ne-am retras."""
from serie import *
from serie import _pz,_wz
D1='/home/claude/orch/date/binance100/'
def lista(): return sorted(tuple(os.path.basename(f)[:-len('_b100.csv.gz')].rsplit('_',1)) for f in glob.glob(D1+'*_b100.csv.gz'))
def inainte(pf,zi,R,f3,k):
    """Pentru fiecare intrare sim3 la ora t: unde ar fi stat ordinul (min(ep0·(1−7pb), F(t−lat)·(1−w))) și mișcarea Binance dinainte."""
    d=pre(pf); nt,np_=R['nt'],R['np']; t=f3['t']+T0*1000; mi=f3['minut']; sg=f3['sens'].astype(float); e=np.exp(d['bz'][mi]*1e-4); P=f3['p']; w=np.maximum(5,d['Smin'][mi]/2+k*d['sigm'][mi]); sig=d['sigm'][mi]
    F=lambda dt: np_[np.maximum(np.searchsorted(nt,t-dt,'right')-1,0)]*e
    o=dict(t=t.tolist(),sens=sg.tolist(),p=P.tolist(),usd=(P*f3['q']).tolist(),sig=sig.tolist(),w=w.tolist())
    for dt in (0,100,250,500,1000,2000,3000,5000): o['F%d'%dt]=(sg*(F(dt)/P-1)*1e4).tolist()        # cât e F deasupra prețului nostru (pb), acum dt ms; umplerea e „veche” când scade sub w
    p=iac(pf); V=d['V']
    for h in (60,300,1800): o['y%d'%h]=np.nan_to_num(sg*(V_la(p,V,t/1000+h)-P)/P*1e4-2).tolist()
    return o
def una(pf,zi):
    d=pre(pf); z=int((zi_ms(zi)//1000-T0)//86400)
    if not np.isfinite(d['F'][z*1440:(z+1)*1440]).any(): return None
    nt,np_=binance_ms(pf,zi); r0=dict(nt=nt,np=np_); R=urma(pf,zi,sintetic(pf,zi,.5,r0)); o={}
    for n,k in VR.items():
        for lat in (250,1000): o['s|%s|%d'%(n,lat)]=rand(pf,sim4(pf,zi,R,k=k,lat=lat,gol=0.))
        P_=_pz(pf); s3=ruleaza3(P_,_wz(pf)[n],N0=z*1440,N1=(z+1)*1440,umpleri=True,nfmax=200000,dbb=7.,x1=1,wies=0.); f=s3['fil']; I=f['x']==0; o['t|'+n]=dict(net=float(s3['net'][0,z]),rul=float(s3['rul'][0,z]),n=int(I.sum()),imd=float(s3['imed'][0,z])); o['b|'+n]=inainte(pf,zi,R,f[I],k)
    return o
if __name__=='__main__':
    fj=W+'rez/serie2.json'; L=json.load(open(fj)) if os.path.exists(fj) else {}; t0=time.time(); lim=float(sys.argv[1]) if len(sys.argv)>1 else 15; n0=len(L); T=lista()
    for pf,zi in T:
        n=pf+'_'+zi
        if n in L: continue
        if time.time()-t0>lim: break
        L[n]=una(pf,zi)
    json.dump(L,open(fj+'.tmp','w')); os.replace(fj+'.tmp',fj); print('făcute',len(L),'din',len(T),'în',round(time.time()-t0,1),'s (+%d)'%(len(L)-n0))
