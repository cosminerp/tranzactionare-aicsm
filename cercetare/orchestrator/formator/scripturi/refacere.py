"""După un val adânc: în cât timp se reface cel mai bun preț? Și înainte de un val: de cât timp stătea cel mai bun preț la nivelul primei tranzacții?"""
from registru import *
import sys
for pf,zi in ([tuple(x.split(':')) for x in sys.argv[1:]] or [('PF_MONUSD','2026-11-04')]):
    r=prelucreaza(pf,zi); p=ia(pf); a=zi_ms(zi); k=(p.e_ts>=a)&(p.e_ts<a+864*10**5); t,s,x,u=p.e_ts[k],p.e_sg[k].astype(int),p.e_p[k].astype('i8'),p.usd[k]; nou=np.r_[True,(s[1:]!=s[:-1])|(t[1:]-t[:-1]>10)]; i0=np.flatnonzero(nou); i1=np.r_[i0[1:]-1,len(t)-1]; d=s[i0]*(x[i1]-x[i0])/x[i0]*1e4
    def pret(tt,sg): j=np.searchsorted(r['rt'],tt,'right')-1; return np.where(sg<0,r['bb'][j],r['ba'][j])
    for et,A in (('valuri ≥7 pb',d>=7),('toate valurile',d>=0)):
        i=i0[A]; j=i1[A]; print(pf[3:-3],zi,et,'n',len(i),'adâncime mediană %.1f pb'%np.median(d[A])); print('   după: cât lipsește până la prețul dinainte (pb, medie):',' '.join('%dms %.1f'%(dt,np.mean(s[i]*(pret(t[j]+dt,s[i])-x[i])/x[i]*1e4)) for dt in (1,10,50,100,250,500,1000,2000,5000,30000)))
        print('   înainte: cel mai bun preț față de prima tranzacție (pb, + = era mai departe de piață... minus = mai bun):',' '.join('-%dms %.1f/%.0f%%'%(dt,np.mean(s[i]*(pret(t[i]-dt,s[i])-x[i])/x[i]*1e4),100*np.mean(np.abs(pret(t[i]-dt,s[i])-x[i])/x[i]*1e4>5)) for dt in (1,10,50,100,250,500,1000,3000)))
