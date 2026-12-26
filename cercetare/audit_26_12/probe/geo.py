from types import SimpleNamespace
import numpy as np
from pariuai.geometrie import invata as I,forme as G
from statistics import NormalDist
print("one-tail, 12 ind, crit",1-NormalDist().cdf(2),1-NormalDist().cdf(2)**12,NormalDist().inv_cdf(1-.025/12))
n=60
for seed in range(100):
    gen=np.random.default_rng(seed)
    c=100*np.exp(np.cumsum(gen.normal(0,.01,n)));o=np.r_[c[0],c[:-1]];w=np.abs(gen.normal(0,.005,(2,n)))*c
    h,l=np.maximum(c,o)+w[0],np.minimum(c,o)-w[1]
    def panel(n):
        return SimpleNamespace(t0=[0],c=[c[:n]],h=[h[:n]],l=[l[:n]],v=[np.ones(n)*1e6],clase=["monede"])
    b=[np.zeros(500)]*2
    forms=G.toate(o,h,l,c)
    cases=I.cazuri(panel(n),0,1,b)[0]
    missing=[(x[0], x[1]) for x in forms if x[1]<25 and x[1]>=21 and x[:2] not in [f[:2] for f in G.toate(o[:25],h[:25],l[:25],c[:25])]]
    if missing:
        print("seed",seed,"forms absent at 25:",missing, "cases at 25:",I.cazuri(panel(25),0,1,b)[0], "cases at 39:",I.cazuri(panel(39),0,1,b)[0], "cases at 40:",[(x[0],x[1]) for x in I.cazuri(panel(40),0,1,b)[0]]);break
P=SimpleNamespace(t0=[0],c=[np.array([100.,90.])],h=[np.array([100.,90.])],l=[np.array([100.,90.])],fin=[np.array([0.,.0009])])
print("gap",I.rezultat(P,0,1,1,1.,5e6,1))
P.fin[0][1]=-.0009
print("gap other rate",I.rezultat(P,0,1,1,1.,5e6,1))
from pariuai.geometrie import lucru as U
from tempfile import TemporaryDirectory
from pathlib import Path
with TemporaryDirectory() as d:
    g=U.Geometru(d,None,ceas=lambda:7200,fus=lambda _:0)
    # 2184h=1 fold. 19999 before calibration, 720 in calibration, and 640 in evaluation
    ora=42000
    a = ora-91*24
    hours=np.r_[np.linspace(500,5000,19999,dtype=int),np.linspace(a-4200,a-480,720,dtype=int),np.linspace(a,a+2000,640,dtype=int)]
    y=np.where(np.arange(len(hours))%2,.6,-.05).astype('f4');w=np.ones_like(y)
    X=np.random.default_rng(42).standard_normal((len(hours),63)).astype("f4")
    A=np.column_stack([hours,w,y,y])
    e=g.mers(X,A,y,w,U.RETETA,ora)
    print("folds",e[1])
    g.incheie(X,A,y,w,U.RETETA,e,ora,"2000-01-01",12,None,print)
    print("trecut",g.stare["examene"][0]["trecut"],"sir",g.stare['sir'])
