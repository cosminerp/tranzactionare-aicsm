import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
from pariuai import alocare_m32 as a
from unittest.mock import patch
now = 200*a.ZI
hist = [(now-k*a.ZI,1.,2.) for k in range(1,16) for _ in range(8)]
assert a.dovada(hist, now, True)["validat"]
assert not a.dovada(hist,now,False)["validat"]
assert not a.dovada([(now,1.,2.)]*400+hist[:20],now,True)["validat"]
assert not a.dovada([(now-a.ZI,1.,2.)]*400,now,True)["validat"]
assert not a.dovada([(now-a.ZI,-200.,1.)]+hist,now,True)["validat"]
assert a.factor(150,20,1,True)==3 and a.factor(150,20,100,True)==1
assert a.factor(150,20,1,False)==1
assert a.marja(.7,.00058,0)<0 and a.marja(50,.00058,48)<0
assert a.marja(50,.00058,0)>0 and a.marja(float("nan"),.00058,0) is None
print("OK M32 test zilnic, finanțare, costuri stresate și concentrare")

import threading
import sqlite3
import tempfile
import time
from pathlib import Path
from pariuai.engine import Engine
from pariuai.store import Store
from pariuai import config
config.DOAR_SIMULARE=True
with tempfile.TemporaryDirectory() as loc:
    db=Path(loc)/"sim.db"
    e=Engine.__new__(Engine)
    e.store=Store(db)
    e.s={"mod":"simulare"}
    e.paper=object()
    e._stop=threading.Event()
    e._portofoliu_lock=threading.RLock()
    e._fir_control=True
    c=sqlite3.connect(db)
    calls=[]
    def fin(t):
        calls.append(t)
        e.store.execute("INSERT INTO equity VALUES(?, 'simulare', 1)",(t,))
        assert e.store.conn.in_transaction
    e._finantare_bara=fin
    worker=threading.Thread(target=e._finanteaza_fara_blocaj,args=(9,),daemon=True)
    try:
        c.execute("BEGIN IMMEDIATE")
        worker.start()
        time.sleep(.12)
        assert worker.is_alive() and not calls
        for _ in range(5):
            assert e._portofoliu_lock.acquire(timeout=.4)
            e._portofoliu_lock.release()
            time.sleep(.06)
        c.rollback()
        worker.join(timeout=3)
        assert calls==[9] and c.execute("SELECT COUNT(*) FROM equity").fetchone()==(1,)
        e._dovezi_m32=(time.monotonic(),{1:{"validat":True}})
        e._raport_m32=dict(ts=time.time(),abatere=-1.)
        assert not a.ultimele_probe(e)
        e._raport_m32["abatere"]=0
        assert a.ultimele_probe(e)[1]["validat"]
        e._raport_m32["ts"]-=60
        assert not a.ultimele_probe(e)
        print("OK acces la control în timpul blocajului, o singură decontare, dovadă recentă")
    finally:
        e._stop.set()
        c.close()
        worker.join(3)
        e.store.conn.close()
