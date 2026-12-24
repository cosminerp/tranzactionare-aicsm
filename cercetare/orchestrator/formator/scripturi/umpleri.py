from motor import *
P=Piete(); bruta={k:ia(k) for k in P.pf}
def desface(w,titlu,**kw):
    r=ruleaza(P,w,umpleri=True,**kw); f=r['fil']; t=T0+f['t']/1000; V=np.full((5,len(f)),np.nan)
    for m,k in enumerate(P.pf):
        s=f['m']==m; p=bruta[k]; v=P.d[m]['V']
        for j,h in enumerate((0,60,300,1800,3600)): V[j,s]=V_la(p,v,t[s]+h)
    y=f['sens']*(V-f['p'])/f['p']*1e4; u=f['p']*f['q']; dF=f['sens']*(f['F']-f['p'])/f['p']*1e4; sec=(f['t']-f['minut']*60000.)/1000; zi=f['minut']//1440
    print('==',titlu,'umpleri',len(f),'USD/zi',round(u.sum()/52)); 
    def rand(nume,k):
        k=k&(f['fel']<4)
        if k.sum()<30: return
        print('  %-28s n %6d  USD %4.0f%%  fata de F %6.1f | la 0: %6.2f 1m: %6.2f 5m: %6.2f 30m: %6.2f 60m: %6.2f'%(nume,k.sum(),100*u[k].sum()/u.sum(),np.average(dF[k],weights=u[k]),*[np.average(np.nan_to_num(z[k]),weights=u[k]) for z in y]))
    rand('toate',f['fel']<4)
    for i,n in enumerate(('pret trecut prin noi','egal, inaintea la coada','ordin nou care ne-ar lovi','arbitrajist')): rand(n,f['fel']==i)
    rand('eram mai buni (imb)',f['imb']==1); rand('nu eram mai buni',f['imb']==0)
    for a,b in ((0,1.001),(1.001,5),(5,15),(15,30),(30,45),(45,60)): rand('secunda %g-%g din minut'%(a,b),(sec>=a)&(sec<b))
    return f,y,u
for g in ('G2','G4','G5'): desface(latime(P,*G[g]),g)
