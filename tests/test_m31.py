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



class _ServerReal:
    """Client minimal (urllib) către un server uvicorn pe 127.0.0.1, cu interfața folosită aici (ca în test_monitor.py)."""

    def __init__(self, app):
        import socket
        import uvicorn
        with socket.socket() as so:
            so.bind(("127.0.0.1", 0))
            self.port = so.getsockname()[1]
        self.srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))

    def __enter__(self):
        import socket
        import threading
        import time
        self.fir = threading.Thread(target=self.srv.run, daemon=True)
        self.fir.start()
        for _ in range(400):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=.2).close()
                break
            except OSError:
                time.sleep(.05)
        return self

    def __exit__(self, *a):
        self.srv.should_exit = True
        self.fir.join(timeout=20)

    def _cere(self, metoda, path, json=None):
        import json as _json
        import types
        import urllib.error
        import urllib.request
        corp = None if json is None else _json.dumps(json).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=corp, method=metoda,
                                     headers={"Content-Type": "application/json"} if corp is not None else {})
        try:
            r = urllib.request.urlopen(req, timeout=60)
            txt, cod = r.read(), r.status
        except urllib.error.HTTPError as ex:
            txt, cod = ex.read(), ex.code
        txt = txt.decode("utf-8", "replace")
        return types.SimpleNamespace(status_code=cod, text=txt, json=lambda: _json.loads(txt))

    def get(self, path):
        return self._cere("GET", path)

    def post(self, path, json=None):
        return self._cere("POST", path, json)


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
    f = a["forma24"]
    assert f["n"] == 48 and f["ora"] + 30*3600 < a["inchidere"]
    assert f["trecut"][0] == f["acum"][0] == 0 and len(f["acum"]) == 25
    assert 0 <= f["p"] <= 1 and 0 <= f["brier"] <= 1 and f["reper"] == a["brier"]
    ir = serie.copy()
    ir[-10] = ir[-10][0]+2, ir[-10][1]
    assert estima(ir, dict(ir), 20) is None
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


def test_tranzactionabil():
    from pariuai.tranzactionabil_m31 import esantioane, studiaza, urmareste, SCHEMA_EXECUTIE, ORA
    la = 5000*ORA
    rng = np.random.default_rng(42)
    ist = {"PF_%dUSD"%k:dict(zip(np.arange(1000,5000)*ORA,100*np.exp(np.cumsum(
        rng.normal(0,.01,4000))))) for k in range(8)}
    t, _, f, y = esantioane(ist, la)
    assert np.isfinite(f).all() and np.isnan(y[t==la]).all()
    # Modificarea prețurilor viitoare nu trebuie să schimbe trăsăturile deja disponibile.
    alterat = {k:{u:c*(50 if u>=la-24*ORA else 1) for u,c in v.items()} for k,v in ist.items()}
    f2 = esantioane(alterat,la)[2]
    assert np.array_equal(f[t<=la-24*ORA],f2[t<=la-24*ORA])
    proba = studiaza(ist,la)
    assert len(proba["ferestre"])==4 and len(proba["estimari"])==8
    for v in proba["estimari"].values():
        assert abs(v["sus"]+v["neutru"]+v["jos"]-1)<1e-10
    db=sqlite3.connect(":memory:")
    db.executescript(SCHEMA_EXECUTIE)
    m={"ora":la, "estimari":{"PF_XUSD":dict(sus=.7,jos=.1,neutru=.2,brut=78,sens=1)}}
    with db:
        urmareste(db,m,[],la+5)
        m["estimari"]["PF_XUSD"]["sens"]=-1
        urmareste(db,m,[],la+50)
        assert db.execute("SELECT sens FROM proba_6h").fetchone()==(1,)
        q=dict(id="PF_XUSD",tip="Derivate",activ=True,ts=la+ORA-1,bid=99,ask=100)
        urmareste(db,m,[q],la+ORA+1)
        assert db.execute("SELECT intrare FROM proba_6h").fetchone()==(None,)
        q.update(ts=la+ORA+5)
        urmareste(db,m,[q],la+ORA+6)
        q.update(ts=la+7*ORA+4,bid=101,ask=102)
        r=urmareste(db,m,[q],la+7*ORA+6)
        assert r["verificate"]==1 and abs(r["medie_pb"]-80)<1e-9
        m["ora"]=la+8*ORA
        urmareste(db,m,[],la+8*ORA+2)
        r=urmareste(db,m,[],la+10*ORA)
        assert r["lipsa"]==1 and r["verificate"]==1
    db.close()


def test_control_intermediar():
    from pariuai.engine import Engine
    from pariuai.tranzactionabil_m31 import pe_momente
    from unittest.mock import patch
    assert pe_momente([],[]) is None
    assert pe_momente([1,1,1,2],[8,8,8,-10])==-1
    e=Engine.__new__(Engine)
    e.s={"mod":"simulare"}
    e.fast_test=False
    e.last_bar_ts=None
    e._stiri_initiale=True
    cereri=[]
    e.news=SimpleNamespace(collect=lambda **kw:cereri.append(kw) or 3)
    e.say=lambda *args:None
    assert e._colectare_stiri()==0 and e._colectare_stiri()==3
    assert cereri==[{"backfill":True},{}]
    e._pornit_la=time.monotonic()
    assert not e._gata_pentru_rapoarte()
    e._pornit_la-=121
    assert e._gata_pentru_rapoarte()
    e._ultim_control=time.monotonic()-13
    valori=[]
    e.tick=lambda:valori.append(e._protectie_intermediara)
    with patch.object(config,"load",return_value=e.s):
        e._verifica_intre_etape()
        e._verifica_intre_etape()
        assert valori==[True] and not e._protectie_intermediara
        e._ultim_control-=20
        e.tick=lambda: 1/0
        try:
            e._verifica_intre_etape()
        except ZeroDivisionError:
            pass
        assert not e._protectie_intermediara


def test_rapid():
    from pariuai.tranzactionabil_m31 import UrmatorulPas
    with tempfile.TemporaryDirectory() as loc:
        cale=Path(loc)/"rapid.json"
        m=UrmatorulPas(cale)
        def pas(sec,px,ts=None):
            m.pas(sec,["X"],np.array([px]),np.array([.0001]),np.array([True]),np.array([ts or sec]))
        pas(100,50.)
        pas(101,51.)
        p=m.stare["prognoze"]["X"]
        pas(102,51.)
        pas(103,53.,95)
        assert m.stare["verificate"]==0 and m.stare["prognoze"]["X"]==p
        pas(104,52.)
        assert m.stare["verificate"]==1 and m.stare["brier"]==(1-p)**2
        pas(172,49.)
        assert m.stare["verificate"]==1 and not m.stare["prognoze"]
        nou=UrmatorulPas(cale)
        assert nou.scor==m.scor and nou.memorie==m.memorie and not nou.ultim


def test_validari_independente():
    import threading
    import sqlite3
    from unittest.mock import patch
    from pariuai import laborator as lab
    l = lab.Laborator.__new__(lab.Laborator)
    l._paza_validari = threading.Lock()
    l._validare_ceruta = None
    l._validare_activa = False
    a, b, gata = threading.Event(), threading.Event(), threading.Event()
    ore = []
    def test(con, ts):
        assert con.isolation_level is None
        ore.append(ts)
        a.set()
        b.wait(4)
        if len(ore)==6:
            gata.set()
        return {"stare":"ok"}
    with tempfile.TemporaryDirectory() as dosar:
        l.store = SimpleNamespace(path=Path(dosar)/"lab.db")
        with patch.object(lab.validare_examen,"pas",test), patch.object(lab.validare_n3,"pas",test), patch.object(lab.validare_n3c,"pas",test):
            l._planifica_validari(10)
            assert a.wait(2)
            l._planifica_validari(20)
            l._planifica_validari(30)
            con = sqlite3.connect(l.store.path, timeout=.2)
            con.execute("create table control(t integer)")
            con.close()
            b.set()
            assert gata.wait(3)
            for _ in range(100):
                if not l._validare_activa:
                    break
                time.sleep(.01)
            assert not l._validare_activa and ore == [lab.H+10]*3 + [lab.H+30]*3


def test_control_continuu():
    import threading
    from unittest.mock import patch
    from pariuai.engine import Engine
    from pariuai.contabilitate_performanta import instaleaza

    e = Engine.__new__(Engine)
    e.s = {"mod": "simulare", "pornit": True}
    e.fast_test = False
    e._stop = threading.Event()
    e._portofoliu_lock = threading.RLock()
    e._control_gata = threading.Event()
    e._inlocuire = threading.Event()
    e._rest_tickers = {}
    e._rest_at = 0.
    e.control = {}
    e._fir_control = None
    e._equity_minut = int(time.time())//60
    e.state = {}
    e._risk_gate = lambda: SimpleNamespace(total_breached=lambda:False, daily_breached=lambda:False)
    e._trail = lambda *a: None
    e._hedge = lambda: None
    e.store = SimpleNamespace(query=lambda *a:[(None,)], execute=lambda *a:None)
    stopuri = []
    e.paper = SimpleNamespace(mode="simulare", positions={"X":{"side":1, "stop":90.}}, hedges={})
    def inchide(sym, p, pret):
        stopuri.append((sym, pret))
        e.paper.positions.pop(sym)
    e._stop_atins = inchide
    # Analiza orară și rezervarea REST nu se termină până după controlul pragului.
    elibereaza = threading.Event()
    inceput = threading.Event()
    def lent():
        inceput.set()
        elibereaza.wait(5)
        return {}
    e.ex = SimpleNamespace(tickers=lent)
    citiri = []
    def preturi(_):
        citiri.append(time.time())
        if len(citiri) == 1:
            raise TimeoutError("probă")
        return {"X":dict(last=89. if len(citiri)>=3 else 100., ts=time.time(), bid=88., ask=90.)}
    e.feed = SimpleNamespace(snapshot=preturi, last_msg=time.time())
    e.on_bar = lent
    e._control_continuu_original = e._control_continuu
    e._control_continuu = lambda:e._control_continuu_original(.08)
    instaleaza(e)
    t = threading.Thread(target=e.on_bar, daemon=True)
    t.start()
    try:
        assert inceput.wait(2)
        e._porneste_control()
        fir = e._fir_control
        e._porneste_control()
        assert e._fir_control is fir
        assert e._inlocuire.wait(3)
        assert t.is_alive() and e._rezerva.in_curs()
        assert stopuri == [("X", 89.)]
        assert e.control["erori"] == 1 and e._cronometru._ultim_ok
        assert e._control_actual()
    finally:
        e._stop.set()
        elibereaza.set()
        t.join(2)
        if e._fir_control:
            e._fir_control.join(2)
    assert not e._control_actual()
    e.paper.positions = {"X":{"side":1,"stop":90.}}
    try:
        e._controleaza({"X":dict(last=80., ts=time.time()-60)}, True)
    except LookupError:
        pass
    else:
        raise AssertionError("o cotație veche nu trebuie să confirme verificarea")
    assert len(stopuri) == 1


def test_tendinte():
    from pariuai.studiu_m31 import Tendinte
    from sqlite3 import connect
    db = connect(":memory:")
    t = Tendinte(db)
    def lot(ts, p):
        return [dict(id=k, tip="Spot", activ=k!="X", ts=ts, mid=x, spread=5)
                for k, x in [("A", p), ("B", 2.), ("X", 7.)]]
    t.pas(db, lot(100, 1.), 100)
    assert t.rezumat["active"] == 2 and t.rezumat["n"] == 0
    t.pas(db, lot(100, 9.), 110)
    assert t.rezumat["noi"] == 0 and t.ultime["A"][1] == 1.
    t.pas(db, lot(160, 1.1), 161)
    assert t.rezumat["brier"] == .25 and t.rezumat["n"] == t.rezumat["stationare"] == 1
    t2 = Tendinte(db)
    t2.pas(db, lot(160, 1.1), 162)
    assert t2.rezumat["n"] == 1 and t2.rezumat["noi"] == 0
    t2.pas(db, lot(350, 1.2), 350)
    assert t2.rezumat["n"] == 1
    t2.pas(db, lot(400, 1.3), 650)
    assert t2.rezumat["active"] == 0 and t2.rezumat["n"] == 1
    db.close()


def test_blocaj():
    assert config.DOAR_SIMULARE and config.SETTINGS_FILE.name=="simulare_m31.json"
    assert not config.load()["pornit"]
    s=config.save({"mod":"real","stop_zilnic_pct":100,"stop_total_pct":100,"levier_global":10,
                   "risc_pe_tranzactie_pct":.1})
    # 18.12: plafoanele profilului de test ridicate de Cosmin la 10% pe zi și 50% total (numai simulare)
    assert s["mod"]=="simulare" and s["stop_zilnic_pct"]==10 and s["stop_total_pct"]==50
    # 19.12.2026: Cosmin a cerut trepte de levier peste 3x în profilul de test (numai simulare) → plafonul profilului e 10x;
    # pe bani reali plafonul rămâne 3x (config.LEVIER_MAX_REAL, test_levier_trepte, test_gate_real_fara_derogare).
    assert s["risc_pe_tranzactie_pct"]==.1 and s["levier_global"]==config.LEVIER_MAX_SIMULARE==10 and config.LEVIER_MAX_REAL==3
    try:
        LiveBroker(None,None)
    except RuntimeError:
        pass
    else:
        raise AssertionError("brokerul real nu trebuie să poată porni")
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    from pariuai.web import create_app
    try:
        if os.environ.get("TEST_FARA_TESTCLIENT") == "1":
            raise RuntimeError("forțat")
        from fastapi.testclient import TestClient
    except (ImportError, RuntimeError):   # stația nu are clientul HTTP al starlette: aceleași verificări pe un server uvicorn real
        TestClient = _ServerReal
    e=Engine(exchange=SyntheticExchange(n_crypto=5,n_stocks=1,bars=250),fast_test=False)
    assert e.broker is e.paper and e.paper.selectiv
    with TestClient(create_app(e)) as client:
        assert client.post("/api/setari",json={"mod":"real"}).status_code==403
        assert client.get("/api/monitor/studiu").json()["limita"]==500
        assert "studiu.js" in client.get("/").text
        assert client.get("/static/studiu.js").status_code==200
    e.store.conn.close()


def test_birouri_anticipare():
    from pariuai.company import cercetare_m33 as c, academy
    import pandas as pd
    import json
    from unittest.mock import patch
    from pariuai.companie_m26 import _citeste_qwen
    for v in ("asimetrie","interactiuni"):
        spec=academy._spec("birou-g7-"+v)
        assert spec[v] is True
        d=pd.DataFrame({"a":[1.,2.,3.],"b":[0.,np.nan,1.]})
        x,stat=academy._matrice(d,["a","b"],False,spec=spec)
        y,_=academy._matrice(d.iloc[:1],["a","b"],False,stat,spec=spec)
        assert x.shape[1]>3 and np.isfinite(x).all() and np.allclose(x[0],y[0])
    src=sqlite3.connect(":memory:")
    db=sqlite3.connect(":memory:")
    src.execute("CREATE TABLE serii(id TEXT PRIMARY KEY, bare TEXT)")
    m=[dict(id="ab",tip="Tokenizat",nume="LLYx/USD",activ=True)]
    assert c.destinatie(m[0])=="E06" and c.destinatie(dict(m[0],nume="LLYSPV/USD")) is None
    ore=[(i*3600,100.+float(np.sin(i/5))) for i in range(302)]
    t=300*3600
    src.execute("insert into serii values('ab',?)",(json.dumps(ore[:300]),))
    a=c.pas(src,db,m,t,lambda:t+10)
    assert a["E06"]["prognoze"]==1 and not a["E06"]["transfer"] and a["E05"]["transfer"]
    assert a["E06"]["verificate"]==0 and a["E06"]["test"]>10
    q="select p,emis,rezultat from estimari where desk='E06' and ora=?"
    p=db.execute(q,(t,)).fetchone()
    c.pas(src,db,m,t+20,lambda:t+25)
    assert p==db.execute(q,(t,)).fetchone()
    src.execute("update serii set bare=?",(json.dumps(ore),))
    c.pas(src,db,m,t+3600,lambda:t+3650)
    assert db.execute(q,(t,)).fetchone()[2] is None
    c.pas(src,db,m,t+7200,lambda:t+7250)
    assert db.execute(q,(t,)).fetchone()==(p[0],t+10,int(np.sign(ore[301][1]-ore[300][1])))
    assert c.exemple(ore,t) is None
    db.close()
    src.close()
    with patch("subprocess.run") as ruleaza:
        ruleaza.return_value.stdout=json.dumps(dict(tip="prognoza",decizie="niciuna",dovada="by March"))
        assert _citeste_qwen("Expected by March",D/"m",D/"exe")["tip"]=="prognoza"
        assert not ruleaza.call_args.kwargs.get("shell")
        try:
            _citeste_qwen("Expected by April",D/"m",D/"exe")
            raise AssertionError("citat inventat")
        except ValueError:
            pass


def test_minut_dupa_repornire():
    from pariuai.engine import Engine
    from unittest.mock import patch
    from pariuai import neuronal
    e=Engine.__new__(Engine)
    e.tickers={}
    e.ex=SimpleNamespace()
    e.store=SimpleNamespace(path=D/"fara_date",log=lambda *a:None)
    t=int(time.time()//300)*300000
    retea=[t-3600000]
    def citire(q):
        if "sqlite_master" in q:return [(1,)]
        return [(t-60000 if "candles_1m" in q else retea[0],)]
    e.store.query=citire
    def invata(*a,**kw):
        retea[0]=t-300000
        return dict(neuroni=14,randuri=1000)
    with patch.object(neuronal,"colecteaza_1m",return_value=dict(piete=2,lumanari_noi=10,erori=0)), patch.object(
            neuronal,"pas",side_effect=invata) as pas:
        e._neuronal_minut()
        assert e.minut33["stare"]=="Predicții salvate" and pas.call_count==1, e.minut33
        e._neuronal_minut()
        assert e.minut33["stare"]=="Așteaptă o bară nouă" and pas.call_count==1


if __name__=="__main__":
    test_minut_dupa_repornire()
    test_birouri_anticipare()
    test_plafon()
    test_cronologie()
    test_raport()
    test_public()
    test_tranzactionabil()
    test_rapid()
    test_tendinte()
    test_control_intermediar()
    test_control_continuu()
    test_validari_independente()
    test_blocaj()
    print("M31 OK")
