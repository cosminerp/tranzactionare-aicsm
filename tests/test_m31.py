"""Regresii M31. Fără bursă, profil privat sau scrieri în datele instalate."""
import os
import sqlite3
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
TEMP = tempfile.TemporaryDirectory()
D = Path(TEMP.name)
os.environ.update(PARIUAI_DATA=str(D), EWT_SIMULARE="1")
sys.modules["keyring"] = None
from pariuai import config, kraken_public_m31 as k
from pariuai.analogii_m31 import estima, pregateste, motiv
from pariuai.paznic_m31 import LIMITA, Plafon, buget
from pariuai.studiu_m31 import invata, inscrie, SCHEMA, sumar, Studiu
from pariuai.broker import LiveBroker


def test_plafon():
    import pariuai.paznic_m31 as p
    with tempfile.TemporaryDirectory() as director:
        cont = Plafon(director)
        assert LIMITA == 500
        with sqlite3.connect(cont.cale) as db:
            db.execute("BEGIN IMMEDIATE")
            for _ in range(493):
                assert p.ocupa(db, "spot", "X", 172801)
        db.close()
        with ThreadPoolExecutor(12) as executori:
            assert sum(executori.map(lambda i: cont.admite("spot" if i%2 else "intrare", str(i), 172802),range(35))) == 7
        assert not Plafon(director).admite("suplimentare", "Y", 172803)
        assert cont.admite("intrare", "Z", 259200)
        assert sum(cont.azi(172802).values()) == 500
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE trades(mode TEXT,entry_ts INTEGER)")
        con.execute("INSERT INTO trades VALUES('simulare',86401000)")
        con.execute("INSERT INTO trades VALUES('real',86401000)")
        store = SimpleNamespace(conn=con, _lock=threading.Lock())
        cont.preia_ziua(store, 86401)
        cont.preia_ziua(store, 86402)
        assert cont.azi(86403) == {"anterior":1}
        con.close()
    assert not cont.admite("intrare","X")
    assert buget(905,905,1000,3,3,10) == 2
    assert buget(100,100,100,3,3,10) == 0
    assert buget(100,float("nan"),100,0,3,10) == 0


def test_cronologie():
    serie = [(i*3600, float(100+np.sin(i/5)+i/500)) for i in range(720)]
    x1 = pregateste(serie[:500],dict(serie[:500]))[2]
    x2 = pregateste(serie,dict(serie))[2]
    assert np.allclose(x1, x2[:500])
    a = estima(serie,dict(serie),20)
    assert a["verificari"] == 48 and 0 <= a["p"] <= 1
    assert all(t + 6*3600 < a["inchidere"] for t,_ in a["istoric"])
    assert estima(serie[:-2]+serie[-1:],dict(serie),20) is None
    t = a["inchidere"]
    m = dict(id="ABC", activ=True, ts=t-125, motiv="Costuri neacoperite")
    assert "veche" in motiv(m, a, t)
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    inscrie(db,m,a,t)
    inscrie(db,m,a,t)
    assert sumar(db)["asteptare"]==1
    viitor = [(t+5*3600,a["pret"]*1.01)]
    invata(db,"ABC",viitor,t+6*3600-1)
    assert sumar(db)["n"]==0
    invata(db,"ABC",viitor,t+6*3600)
    assert sumar(db)["refuzuri"]==1
    db.close()
    s = Studiu(None, D)
    s.index[(False, "BTCUSD")] = dict(sens=-1,inchidere=int(time.time()//3600)*3600,
                                        p=.2, scor=10,verificari=45,brier=.2)
    assert s.prioritate("BTC/USD:USD",1,7)==2
    assert s.prioritate("BTC/USD:USD",-1,7)==7


def test_raport():
    from pariuai.studiu_m31 import bilant, frana, verificare_risc
    rows=[(0,0,"long","avantaj",1.52),(0,0,"long","avantaj",-1.93)]*30
    b=bilant(rows)
    assert round(b["raport"],2)==.79 and round(b["prag"]*100,1)==55.9
    assert 0 < frana(rows)<1 and frana(rows[:10])==1
    assert frana([(0,0,"short","avantaj",2)]*35)==1
    assert bilant([])["prag"] is None
    assert not verificare_risc(rows)["admis"]


def test_public():
    from unittest.mock import patch
    with patch.object(k,"citeste",return_value=({"result":{"P":[[0,0,0,0,100],[3600,0,0,0,200]],"last":3600}},0)):
        assert k.istoric(dict(tip="Spot",cod="P"),10000)==[(0,100.)]
    with patch.object(k,"citeste",return_value=({"result":{"P:BTNL":{"altname":"P:BTNL","status":"online"}}},0)) as api:
        m=k.catalog("Bitnomial")
        assert "execution_venue=bitnomial_exchange" in api.call_args.args[0]
        assert m["P:BTNL"]["id"]=="Bitnomial:P:BTNL"
    try:
        k.cadru_local(D/"test.db", "alta_tabela", 0)
    except ValueError:
        pass
    else:
        raise AssertionError("Seriile necunoscute trebuie respinse")
    try:
        k.citeste("https://api.kraken.com/0/private/Balance")
    except ValueError:
        pass
    else:
        raise AssertionError("ruta privată trebuie respinsă")


def test_blocaj():
    assert config.DOAR_SIMULARE and config.SETTINGS_FILE.name=="simulare_m31.json"
    assert not config.load()["pornit"]
    s=config.save({"mod":"real","stop_zilnic_pct":100,"stop_total_pct":100,"levier_global":10,
                   "risc_pe_tranzactie_pct":.1})
    assert s["mod"]=="simulare" and s["stop_zilnic_pct"]==3 and s["stop_total_pct"]==10
    assert s["risc_pe_tranzactie_pct"]==.1 and s["levier_global"]==3
    try:
        LiveBroker(None,None)
    except RuntimeError:
        pass
    else:
        raise AssertionError("brokerul real nu trebuie să poată porni")
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    from pariuai.web import create_app
    from fastapi.testclient import TestClient
    e=Engine(exchange=SyntheticExchange(n_crypto=5,n_stocks=1,bars=250),fast_test=False)
    assert e.broker is e.paper and e.paper.selectiv
    with TestClient(create_app(e)) as client:
        assert client.post("/api/setari",json={"mod":"real"}).status_code==403
        assert client.get("/api/monitor/studiu").json()["limita"]==500
        assert "studiu.js" in client.get("/").text
        assert client.get("/static/studiu.js").status_code==200
    e.store.conn.close()


if __name__=="__main__":
    test_plafon()
    test_cronologie()
    test_raport()
    test_public()
    test_blocaj()
    print("M31 OK")
