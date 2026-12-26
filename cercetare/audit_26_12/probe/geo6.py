from pariuai.straturi.simturi import bare as B,multime as M
import numpy as np
from types import SimpleNamespace
class Bars(dict):
    pass
T=1790000000//3600*3600
n=8641
N=4
a=Bars({k:np.zeros((n,N),tip) for k,(tip,unit) in B.CAMPURI.items()})
a.t=T+300*np.arange(1-n,1)
a['pr_ok']=np.ones((n,N),'i2')
a['ok'][:]=5
a['n'][:]=200
a['v'][:]=2500
a['b'][:]=125
a['ga'][:]=200
a['oi'][:]=1200000
a['c'][:]=3000000+np.cumsum(np.random.default_rng(42).integers(-2000,2000,(n,N)),axis=0)
a['oi'][-3:,0]=1200100
a['oi'][-50,-1]=1200100
def clip(t):
    def bare(n):
        i=(t-T)//300+len(a.t)
        k=slice(i-n,i)
        b=Bars({x:v[k] for x,v in a.items()});b.t=a.t[k]
        return b
    return SimpleNamespace(t=t,piete=[dict(simbol=f"PF_X{j}USD",binance=f"X{j}USD",clasa="moneda",baza=f"X{j}") for j in range(N)],finantare=[()] * N,bare=bare)
def run(t):
    c=clip(t)
    q,j=B.din_clipa(c)
    X,Xf,ok=M.din_cadru(q)
    print("live",ok, "poz_60",X[0,0,M.PROPRIU.cod.index("poz_60")],q.O["oi"][-6:,0])
    return c
B._VIU.clear()
run(T-300)
a['oi'][-50,0]+=10000
a['oi'][-49,0]-=10000
q=run(T)
B._VIU.clear()
run(T)
bars=B._numere(q.bare(8640), np.arange(N),q.finantare)
ot,O=B.pe_ore(bars)
Q=B.Cadru(bars,ot,O,B.fisa(q.piete),[8639])
X,Xf,ok=M.din_cadru(Q)
print("train",ok,"poz_60",X[0,0,M.PROPRIU.cod.index("poz_60")])
