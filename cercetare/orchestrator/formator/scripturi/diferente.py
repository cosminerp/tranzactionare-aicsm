from serie2 import *
from serie import _pz,_wz
Z=[('PF_FARTCOINUSD','2026-11-04'),('PF_FETUSD','2026-11-04'),('PF_FETUSD','2026-11-12'),('PF_MONUSD','2026-11-04'),('PF_SOXLUSD','2026-11-04')]
def stiut(pf,zi,k,lat):
    d=pre(pf); a=zi_ms(zi); z=int((a//1000-T0)//86400); nt,np_=binance_ms(pf,zi); P=_pz(pf); D=P.d[0]; ms=D['ms']; e0,e1=int(ms[z*1440]),int(ms[(z+1)*1440]); t=D['et'][e0:e1]+T0*1000; em0=D['em']; j=np.maximum(np.searchsorted(nt,t-lat,'right')-1,0); mi=np.clip((t-lat-T0*1000)//60000,0,len(d['bz'])-1); em=em0.copy(); em[e0:e1]=np_[j]*np.exp(d['bz'][mi]*1e-4); D['em']=em
    f=ruleaza3(P,latime(P,1,k),N0=z*1440,N1=(z+1)*1440,umpleri=True,nfmax=200000,dbb=7.,x1=3,wies=0.,lat_ms=lat)['fil']; D['em']=em0; f=f[f['x']==0]; return [(int(x['t'])+T0*1000,int(x['sens']),float(x['p']),float(x['p']*x['q'])) for x in f]
def y5(pf,t,s,p): q=iac(pf); return float(np.nan_to_num(s*(V_la(q,pre(pf)['V'],np.array([t/1000+300.]))[0]-p)/p*1e4-2))
for k,n in ((1.,'R1'),(2.,'R2')):
    print(n,'umpleri: ora | sens | știut: preț, USD, câștig 5 min | registru (cu retragere): la fel | registru fără retragere'); tot=[0,0,0]
    for pf,zi in Z:
        r=prelucreaza(pf,zi); A=stiut(pf,zi,k,250); F=[[(int(x['t']),int(x['sens']),float(x['p']),float(x['p']*x['q'])) for x in sim4(pf,zi,r,k=k,lat=250,gol=0.,**kw)['fil'] if x['inch']==0] for kw in ({},dict(ret_pb=0.))]
        T=sorted({(t//1000,s) for L in [A]+F for t,s,_,_ in L}); 
        for tt,s in T:
            c=[]
            for i,L in enumerate([A]+F):
                q=[x for x in L if x[0]//1000==tt and x[1]==s]; g=sum(y5(pf,*x[:3])*x[3]/1e4 for x in q); tot[i]+=g; c.append('%.5g %4.0f %6.2f'%(q[0][2],sum(x[3] for x in q),g) if q else '        —         ')
            if n=='R1' and max(abs(float(x.split()[-1])) if '—' not in x else 0 for x in c)<.25: continue
            print('  %-9s %s %+d | %s'%(pf[3:-3],time.strftime('%d.%m %H:%M:%S',time.gmtime(tt)),s,' | '.join(c)))
    print('  total câștig 5 min:',[round(x,2) for x in tot])
