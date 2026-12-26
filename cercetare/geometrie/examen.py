# Pasul 2: examenul pe ultima perioadă, văzută o singură dată.
import sys,time,numpy as np,datetime as D
sys.path.insert(0,__import__('os').environ.get('AITRADING','../..'))
from pariuai.geometrie import invata as I, forme as G
A=[np.load(__import__('os').environ.get('GEO','.')+f'/cazuri_{k}.npz') for k in (0,1)]
d={k:np.concatenate([a[k] for a in A]) for k in A[0].files}
o=np.argsort(d['g'],kind='stable'); d={k:v[o] for k,v in d.items()}
ora=lambda s:int(D.datetime.fromisoformat(s+'+00:00').timestamp()//3600)-457752
T1,T2=ora('2025-10-01'),ora('2026-04-01'); g=d['g']; zi=g//24; r=d['r']; y=np.clip(r,-1.4,1.7); sens=d['X'][:,27]
parti={'invata':g<T1-240,'alegere':(g>=T1)&(g<T2-240),'examen':g>=T2}
print('cazuri',{k:int(v.sum()) for k,v in parti.items()})
f=lambda x,z:'%+.3f (t %+.1f)'%I.pe_zile(x,z)
for tf in I.TF:
    for s in (1,-1):
        m=(d['tf']==tf)&(sens==s); ok=m&np.isfinite(d['rc'])
        print('tf',tf,'LONG' if s>0 else 'SHORT',int(m.sum()),'net %.3f%%'%d['net'][m].mean(),'stopuri',f(r[m],zi[m]),'martor',f(d['rc'][ok],zi[ok]),'diferenta',f((r-d['rc'])[ok],zi[ok]))
TI=list(G.TIPURI); L=[]
for tf in I.TF:
    for t in range(len(TI)):
        m=(d['tf']==tf)&(d['tip']==t)&np.isfinite(d['rc']); n=int(m.sum())
        if n<150: continue
        a,ta=I.pe_zile((r-d['rc'])[m],zi[m]); b,tb=I.pe_zile(r[m],zi[m]); e=m&parti['examen']; L.append((ta,TI[t],tf,n,a,b,tb,d['net'][m].mean(),I.pe_zile(r[e],zi[e])[0] if e.sum()>30 else np.nan))
L.sort(); print(len(L),'randuri; cele mai bune fata de martor:')
for x in L[::-1][:14]: print('%-26s tf%-3d n%6d dif %+.3f t %+.1f | net %+.3f stopuri t %+.1f, %+.2f%% | dupa 1.04.2026 %+.3f'%(x[1],x[2],x[3],x[4],x[0],x[5],x[6],x[7],x[8]))
print('cele mai slabe:'); 
for x in L[:5]: print('%-26s tf%-3d n%6d dif %+.3f t %+.1f | net %+.3f'%(x[1],x[2],x[3],x[4],x[0],x[5]))
X=d['X'].astype('f4'); w=np.where(d['tf']==24,4,np.where(d['tf']==4,2,1)).astype('f4')
for nume,col in (('toate',np.arange(X.shape[1])),('fara forma',np.arange(24,X.shape[1]))):
    t0=time.time(); i=parti['invata']; M=I.antreneaza(X[i][:,col],y[i],w[i]); p=I.spune(M,X[:,col])
    print('==',nume,round(time.time()-t0),'s; asteptat mediu',round(float(p[i].mean()),3))
    for part in ('alegere','examen'):
        j=parti[part]
        for tf in (0,)+I.TF:
            q=j&((d['tf']==tf) if tf else True); c=np.corrcoef(p[q],y[q])[0,1]
            zz=[];
            for u in np.unique(zi[q]):
                k=q&(zi==u) if tf==0 and False else None
            s=np.quantile(p[parti['alegere']&((d['tf']==tf) if tf else True)],[.9,.97]); e=[f'{int((q&(p>=x)).sum())}: {f(r[q&(p>=x)],zi[q&(p>=x)])} net {d["net"][q&(p>=x)].mean():+.2f}%' for x in s]
            print(part,'tf',tf,'cor %+.3f'%c,'| primele 10%:',e[0],'| 3%:',e[1])
    if nume=='toate': np.savez(__import__('os').environ.get('GEO','.')+'/p.npz',p=p)
