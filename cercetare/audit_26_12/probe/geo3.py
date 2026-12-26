import numpy as np
from types import SimpleNamespace
import tempfile
from pariuai.geometrie import lucru as U, invata as I
from pathlib import Path
rng=np.random.default_rng(42)
N=2200
C=100*np.exp(np.cumsum(rng.normal(0,.01,N)))
L=C*.99
H=C*1.01
base=SimpleNamespace(t0=[0],c=[C],h=[H],l=[L],v=[np.ones(N)*5e6],clase=["monede"],S=['PF_XBTUSD'],nr={'PF_XBTUSD':0},activ=[False],ora_max=N,zi={k:np.full((100,1),np.nan) for k in ('fin_zi','oi','raport_long','agresor')})
def sim(n):
    p=SimpleNamespace(**vars(base))
    p.S=p.S+['NEW'];p.nr={**p.nr,'NEW':1};p.activ=[False]*2;p.clase=p.clase*2
    for attr in ('c','h','l','v'):
        setattr(p, attr, [getattr(base,attr)[0], getattr(base,attr)[0][:n]])
    p.t0=[0,0]
    p.zi={k:np.repeat(v,2,axis=1) for k,v in base.zi.items()}
    with tempfile.TemporaryDirectory() as d:
        g=U.Geometru(d,None,ceas=lambda:7200,fus=lambda _:0)
        X,A=g.cazurile(p, N)
        print(n,len(A),sum(A[:,0]<24*10))
sim(1439)
sim(1440)
