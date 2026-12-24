"""Ca sim3, dar prețul corect vine din Binance la ms cu latența dată (nu din marcaj). 304 zile-piață. python3 serie3.py 14"""
from serie2 import *
from serie import _pz,_wz
def una3(pf,zi,lats=(100,250,1000,3000),Qs=(100.,)):
    d=pre(pf); a=zi_ms(zi); z=int((a//1000-T0)//86400)
    if not np.isfinite(d['F'][z*1440:(z+1)*1440]).any(): return None
    nt,np_=binance_ms(pf,zi); P=_pz(pf); D=P.d[0]; ms=D['ms']; e0,e1=int(ms[z*1440]),int(ms[(z+1)*1440]); t=D['et'][e0:e1]+T0*1000; em0=D['em']; o={}
    for lat in lats:
        j=np.maximum(np.searchsorted(nt,t-lat,'right')-1,0); mi=np.clip((t-lat-T0*1000)//60000,0,len(d['bz'])-1); em=em0.copy(); em[e0:e1]=np_[j]*np.exp(d['bz'][mi]*1e-4); D['em']=em
        for n,k in VR.items():
            for Q in Qs:
                r=ruleaza3(P,_wz(pf)[n],N0=z*1440,N1=(z+1)*1440,umpleri=True,nfmax=200000,dbb=7.,x1=3,wies=0.,lat_ms=lat,Q=Q,cap=3*Q); f=r['fil']; I=f['x']==0; p=iac(pf); tt=T0+f['t']/1000; u=f['p']*f['q']; y=np.nan_to_num(f['sens']*(V_la(p,d['V'],tt+300)-f['p'])/f['p']*1e4)-np.where(f['fel']==4,5,2); o['m|%s|%d'%(n,lat)+('' if Q==100 else '|%d'%Q)]=dict(net=float(r['net'][0,z]),rul=float(r['rul'][0,z]),n=int(I.sum()),i300=float((y*u)[I].sum()/1e4),e300=float((y*u)[~I].sum()/1e4),imd=float(r['imed'][0,z]))
    D['em']=em0; return o
if __name__=='__main__':
    fj=W+'rez/serie3.json'; L=json.load(open(fj)) if os.path.exists(fj) else {}; t0=time.time(); lim=float(sys.argv[1]) if len(sys.argv)>1 else 14; n0=len(L); T=lista()
    for pf,zi in T:
        n=pf+'_'+zi
        if n in L: continue
        if time.time()-t0>lim: break
        L[n]=una3(pf,zi)
    json.dump(L,open(fj+'.tmp','w')); os.replace(fj+'.tmp',fj); print('făcute',len(L),'din',len(T),'în',round(time.time()-t0,1),'s (+%d)'%(len(L)-n0))
