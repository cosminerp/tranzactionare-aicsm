"""Timpul de așteptare tau(x), x = spread/volatilitate pe oră, din eșantionul scurt (limita 30 min), zilele 20–21, medii pe piață."""
from baza import *; from scipy.optimize import least_squares
P=[]
for s in simboluri():
    p=Piata(s); t=decizii(p,1805)
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol)&(t//86400<2); t,spr,vol=t[k],spr[k],vol[k]
    if len(t)<10: continue
    d=[];u15=[];
    for ss in (1,-1): r=simuleaza(p,t,ss,T=1800); d.append((r['texec']-t)/60.); u15.append(simuleaza(p,t,ss,T=900)['tip']==1)
    P.append((s,len(t),np.median(spr),np.median(vol),np.median(spr/vol),np.mean(d),np.mean(u15)))
x=np.array([q[4] for q in P]); y=np.array([q[5] for q in P]); n=np.array([q[1] for q in P])
trunc=lambda mu:mu*(1-np.exp(-30/mu))
f=lambda z:(np.log(trunc(np.abs(z[0])*x+np.abs(z[1])*x*x+np.abs(z[2])))-np.log(y))*np.sqrt(np.minimum(n,500))
r=least_squares(f,[10,40,.1]); a,b,c=np.abs(r.x); print('tau = %.2f + %.1f x + %.1f x^2 (min)'%(c,a,b))
for q in P: mu=c+a*q[4]+b*q[4]**2; print('%-7s n=%5d s=%5.1f vol=%5.1f x=%.3f tau30 real %.2f formula %.2f | umplut15 %.3f formula %.3f'%(*q[:6],trunc(mu),q[6],1-np.exp(-15/mu)))
