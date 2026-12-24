from analiza import *
from formula import ols
import json
R=incarca(); s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; tr=np.digitize(s,[2,5,10]); et=['<2','2-5','5-10','>10','toate']; zi=R['zi']
def F(s,v,u=0,T=15):
    x=s/v; tau=.2+3.5*x+85*x*x; p=1-np.exp(-T/tau); im=5.2+.5*s; um=np.maximum(2.85+.40*s+.0065*v,im-3); return im-p*(im-um)+u*tau*p/60,tau*p,im
c=R['3_asteapta_15m|c|cost'].astype(float); ci=R['1_imediat|c|cost'].astype(float); dt=R['3_asteapta_15m|c|dt']/60.; f,ta,im=F(s,v); m=R['m3600'].astype(float)
for nume,Z in (('20-21 (fixare)',zi<2),('22-23 (verificare)',zi>=2)):
    print('==',nume)
    for i in range(5):
        k=Z&((tr==i) if i<4 else True); a,e=med(c,b,k); a2,e2=med(ci,b,k); d,ed=med(ci-c,b,k); o,_=med(R['3_asteapta_15m|o|cost'],b,k)
        w=1/v[k]**2; be=(w*m[k]*c[k]).sum()/(w*m[k]**2).sum()*60
        print('%-6s n=%6d piete=%2d spread %.2f vol %.0f | imediat %.2f±%.2f (formula %.2f) | pasiv %.2f±%.2f optimist %.2f FORMULA %.2f %s | economie %.2f±%.2f t=%.0f | asteptare %.2f (formula %.2f, panta %.2f)'%(et[i],k.sum(),len(set(R['sim'][k])),s[k].mean(),v[k].mean(),a2,e2,im[k].mean(),a,e,o,f[k].mean(),'OK' if a<=f[k].mean()+e else 'DEPASIT',d,ed,d/ed,dt[k].mean(),ta[k].mean(),be))
