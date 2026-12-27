"""Examenul modelelor AI din afara, dupa regula scrisa in examen_comun.py: corelatie de rang cu rezultatul la 7 zile (t >= 2,5 pe saptamani) si ceva peste Modelul zilnic 2 (t >= 2)."""
import sys, json; sys.argv=['x']; from prudent3 import *
import pandas as pd, comun as C
E={int(z):k for k,z in enumerate(B.E0)}; U='rezultate_examen_'; rk=lambda x: np.argsort(np.argsort(x)).astype(float)
c_=C.kraken_zilnic(['c'])['c'].reindex(index=B.iq,columns=B.sim).to_numpy(float); vol=B.vol
def cor(a,b): a,b=a-a.mean(),b-b.mean(); d=((a@a)*(b@b))**.5; return a@b/d if d>0 else np.nan
def t(v): v=np.array(v); v=v[np.isfinite(v)]; return round(v.mean(),4),round(v.mean()/v.std(ddof=1)*len(v)**.5,2),len(v)
def judeca(nume):
    J=json.load(open(U+nume+'.json')); o={k:[] for k in ('model','brut','model2','peste_m2','mom7','LS_net')}
    for z,P_,s in zip(J['zile'],J['piete'],J['scor']):
        d=E[z]; j=np.array([B.ps[p] for p in P_]); s=np.array([np.nan if x is None else x for x in s],float); y=c_[d+6,j]/c_[d-1,j]-1; v=np.nan_to_num(vol[d,j],nan=.05); f=np.isfinite(s)&np.isfinite(y)
        if f.sum()<20: continue
        s,y,v,j=s[f],y[f],v[f],j[f]; yr=rk(y/v); m2=B.W['model2'][d,j]; o['model'].append(cor(rk(s/v),yr)); o['brut'].append(cor(rk(s),rk(y))); o['model2'].append(cor(rk(m2),yr)); a=rk(s/v); a-=a.mean(); b=rk(m2); b-=b.mean(); a-=b*(a@b)/max(b@b,1e-9); o['peste_m2'].append(cor(a,yr))
        o['mom7'].append(cor(rk(s/v),rk((c_[d-1,j]/c_[d-8,j]-1)/v))); q=len(s)//5; i=np.argsort(s/v); w=np.zeros(len(s)); w[i[-q:]]=1/v[i[-q:]]; w[i[:q]]=-1/v[i[:q]]; w/=np.abs(w).sum(); o['LS_net'].append((w@y)-2*.0015)
    x=np.array(o['LS_net']); print(nume,'saptamani',len(o['model']),'| ordine (abateri)',t(o['model']),'| ordine (bruta)',t(o['brut']),'| Modelul zilnic 2, aceleasi saptamani',t(o['model2']),'| peste Modelul 2',t(o['peste_m2']),'| cat seamana cu trendul de 7 zile',t(o['mom7'])[0],'| cincime sus - jos, dupa costuri, % pe an',round(x.mean()*5200,1),'Sharpe',round(x.mean()/x.std()*52**.5,2), 'gata' if J.get('gata') else 'partial')
for n in sys.argv[1:] or ('chronos2','kronos'):
    if n!='x': judeca(n)
if sys.argv==['x']: [judeca(n) for n in ('chronos2','kronos')]
