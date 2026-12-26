import sys
sys.path.insert(0,"tests")
import test_geometrie as test
from pariuai.geometrie import lucru as U, invata as I
from tempfile import TemporaryDirectory
from pathlib import Path
import numpy as np
from datetime import datetime,timezone
with TemporaryDirectory() as dd:
    d=Path(dd)
    P=test.panou_mic(d,piete=10)
    ora=test.ORE
    t=(ora+U.INCEPUT)*3600+80
    G=U.Geometru(d/"geometrie",test.Net(P),ceas=lambda:t,fus=lambda _:0)
    G.stare.update(sir=dict(n=3,prima=ora-24*62,ultima=ora-72),privit_pana=ora-49,noaptea=datetime.fromtimestamp(t,timezone.utc).strftime("%Y-%m-%d"))
    G.model=lambda: dict(medie=np.zeros(63),abatere=np.ones(63),retele=[[(np.zeros((63,1)),np.ones(1))]],meta=dict(prag=.5))
    for x in range(199):
        G.c.execute("INSERT INTO forme(g,tf,piata,tip,sens,pret,atr,vol,nivel,puncte,scor,ales,r,net,cum) VALUES(?,1,'ex','W',1,100,1,2e6,100,'[]',1,1,1,2,'tinta')",(ora-500+x,))
    G.c.commit()
    G.scrie(type("Panel",(),dict(nr={}))(),ora,10,G.model())
    print(G.stare['alese'],G.stare['bani'])
    G.lucreaza()
    print(G.stare['alese'],G.stare['bani'])
    print(G.c.execute('select count(*) from forme where g <= ? - 24 and g >= ? - 48 and tf=1 and r is not null',(ora,ora)).fetchone())
