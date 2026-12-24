"""Eșantionul scurt (30 min înainte, minimum 15 min istorie): aduce și piețele cu spread mare care au numai o oră de date. Numai zilele 20–21 până la fixarea formulei."""
import sys; from baza import *
zile=(0,1) if len(sys.argv)<2 else (2,3)
print('simbol n spread vol | cost imediat | 15m c/o | 30m c | umplut 5/15/30m % | timp med (min) | fix30 umplut')
for s in simboluri():
    p=Piata(s); t=decizii(p,1805); 
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol)&np.isin(t//86400,zile); t,spr,vol=t[k],spr[k],vol[k]
    if len(t)<10 or (np.median(spr)<8 and len(t)>700): continue
    f=lambda **kw:[np.concatenate(z) for z in zip(*[(lambda r:(r['cost'],r['tip'],r['texec']-t))(simuleaza(p,t,ss,**kw)) for ss in (1,-1)])]
    i=f(T=0); a5=f(T=300); a=f(T=900); ao=f(T=900,optim=1); c=f(T=1800); fx=f(T=1800,N=0)
    print('%-7s %4d %6.1f %6.1f | %6.2f | %6.2f %6.2f | %6.2f | %3.0f %3.0f %3.0f | %5.1f | %3.0f'%(s,len(t),np.median(spr),np.median(vol),i[0].mean(),a[0].mean(),ao[0].mean(),c[0].mean(),100*(a5[1]==1).mean(),100*(a[1]==1).mean(),100*(c[1]==1).mean(),c[2].mean()/60,100*(fx[1]==1).mean()))
