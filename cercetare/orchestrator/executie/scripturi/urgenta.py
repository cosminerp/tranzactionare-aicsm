from analiza import *
import sys
R=incarca(); zi=R['zi']; D=(zi<2) if len(sys.argv)<2 else (zi>=2); s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10','toate']
print('== panta costului pe miscarea viitoare (ponderata 1/vol^2) x orizont = minute de asteptare efectiva; langa: timpul mediu real pana la executie (min)')
for nume in ('1_imediat','2_asteapta_5m','3_asteapta_15m','7_asteapta_30m_la60s','8_fix_30m','10_treapta_30m'):
    c=R[nume+'|c|cost'].astype(float); dt=R[nume+'|c|dt']
    for H in (1800,3600,7200):
        m=R['m%d'%H].astype(float); o='%-22s H=%3dmin'%(nume,H//60)
        for i in range(5):
            k=D&((tr==i) if i<4 else True)&np.isfinite(m); w=1/v[k]**2; x=m[k]; y=c[k]; 
            # ambele sensuri => media lui m este 0 prin constructie; pante cu eroare pe blocuri
            num=w*x*y; den=w*x*x; be,_=nw(num,den,b[k]); 
            z=(y-np.average(y,weights=w)-be*x)*x*w; u=b[k]-b[k].min(); Z=np.bincount(u,z); se=np.sqrt(Z@Z+sum(2*(1-l/4)*(Z[l:]@Z[:-l]) for l in (1,2,3)))/den.sum()
            o+=' | %s %.2f±%.2f (%.2f)'%(et[i],be*H/60,se*H/60,dt[k].mean()/60)
        print(o)
print('\n== inclinare exponentiala H=60 min: cost sub semnal cu viteza u (pb/ora); tinta, viteza obtinuta, cost pasiv 15m, cost imediat, si 5m')
for i in range(5):
    k=D&((tr==i) if i<4 else True); m=R['m3600'][k].astype(float); vv=v[k]
    # ponderea foloseste volatilitatea viitoare tipica: scalam ca media ponderata sa atinga tinta
    for u in (0,10,30,60,100,200):
        lo,hi=0.0,50.0
        for _ in range(50):
            f=(lo+hi)/2; w=np.exp(np.clip(f*u*m/vv**2,-20,20)); a=(w*m).sum()/w.sum(); 
            if a<u: lo=f
            else: hi=f
        ess=w.sum()**2/(w@w)
        cp=(w*R['3_asteapta_15m|c|cost'][k]).sum()/w.sum(); ci=(w*R['1_imediat|c|cost'][k]).sum()/w.sum(); c5=(w*R['2_asteapta_5m|c|cost'][k]).sum()/w.sum()
        print('%-5s u=%3d obtinut %.0f ess=%.0f | pasiv15 %.2f pasiv5 %.2f imediat %.2f economie %.2f'%(et[i],u,a,ess,cp,c5,ci,ci-cp))
