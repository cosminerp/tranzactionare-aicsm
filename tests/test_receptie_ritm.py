"""Teste pentru corecțiile măsurate la instalarea E2. Numai date temporare."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
import sqlite3
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch
from pariuai.istoric15 import LongMemory
from pariuai import lectii_tranzactii as lectii
from pariuai.contabilitate_pnl import SituatiePnL, H_MS
from pariuai.store import Store


def test_macro():
    with tempfile.TemporaryDirectory() as loc:
        p = Path(loc) / "istoric.db"
        s = Store(str(p))
        m = LongMemory(s)
        a = [("X",str(i),float(i)) for i in range(5200)]
        try:
            # O altă activitate ține lacătul Python al motorului, fără tranzacție SQLite.
            with s._lock:
                t = threading.Thread(target=m._serie_macro, args=("X", a, "fed"), daemon=True)
                t.start()
                t.join(5)
                assert not t.is_alive()
            assert s.query("select count(*) from macro")==[(5200,)]
            s.execute("CREATE TRIGGER verifica BEFORE UPDATE ON macro BEGIN SELECT RAISE(ABORT,'proba'); END")
            m._serie_macro("X", a, "fed")
            try:
                m._serie_macro("X", [("X","8",12.)], "yahoo")
            except sqlite3.IntegrityError:
                pass
            else:
                raise AssertionError("nu s-a declanșat revenirea")
            assert s.query("select count(*) from macro")==[(5200,)]
            assert s.query("select sursa from macro_sursa")==[("fed",)]
            s.execute("DROP TRIGGER verifica")
            m._serie_macro("X", [("X","8",12.)], "yahoo")
            assert s.query("select * from macro")==[("X","8",12.)]
            assert s.query("select sursa from macro_sursa")==[("yahoo",)]
        finally:
            s.conn.close()


def test_calcul_unic():
    with tempfile.TemporaryDirectory() as loc:
        p = Path(loc)/"sim.db"
        db = sqlite3.connect(p)
        db.executescript("""
            CREATE TABLE candles(symbol,ts,c,PRIMARY KEY(symbol,ts));
            CREATE TABLE trades(id,symbol,side,size,entry_ts,entry,exit_ts,exit,why,mode);
            CREATE TABLE jurnal_contabil(trade_id,tip,suma_usd,mod);
        """)
        db.executemany("insert into candles values(?,?,?)",
                       [(s,i*H_MS,100+i*.02+(i%7)*.14+j) for j,s in enumerate(("BTC/USD:USD","B","C"))
                        for i in range(650) if i%29 or j==0])
        db.executemany("insert into trades values(?,?,?,?,?,?,?,?,?,?)",
                       [(i,"B" if i%2 else "C","short" if i%5 else "long",2,(350+i)*H_MS+144,
                         105,(356+i)*H_MS+20,110,"test","simulare") for i in range(220)])
        class Citire:
            def __init__(self):
                self.n=0
            def query(self,sql,params=()):
                self.n+=1
                return db.execute(sql,params).fetchall()
        try:
            s=Citire()
            a=SituatiePnL(s)
            start=time.monotonic()
            with patch.object(a,"_pregateste_serii",return_value=None):
                direct=a.tranzactii()
            vechi=s.n
            dur=time.monotonic()-start
            s.n=0
            start=time.monotonic()
            b=SituatiePnL(s)
            lot=b.tranzactii()
            assert lot==direct and len(lot)==220 and s.n<vechi/2
            print("Interogări pe 220 de închideri",vechi,s.n,"durate",round(dur,3),round(time.monotonic()-start,3))
            db.execute("update candles set c=c+1 where symbol='BTC/USD:USD' and ts=?", (355*H_MS,))
            assert b.tranzactii()!=lot
        finally:
            db.close()


def test_lectii_fundal():
    with tempfile.TemporaryDirectory() as loc:
        p=Path(loc)/"jurnal.db"
        db=sqlite3.connect(p)
        try:
            db.execute("create table candles_1m(symbol,ts,c,primary key(symbol,ts))")
            db.executemany("insert into candles_1m values('X',?,?)",[(60000*i,100+i) for i in range(62)])
            assert lectii._dupa_iesire(db,"X",-1,0,100,2)==-120
            assert lectii._dupa_iesire(db,"X",1,35*60000,100,2) is None
            event=threading.Event()
            with patch.object(lectii,"calculeaza",side_effect=lambda *a,**kw:event.wait(3)) as worker:
                try:
                    for _ in range(12):
                        r=lectii.raspuns(p)
                        assert r["se_calculeaza"]
                finally:
                    event.set()
                    lectii._lucru[(str(p),2000)].join(5)
                assert worker.call_count==1
            r=lectii.raspuns(p)
            lectii._lucru[(str(p),2000)].join(5)
            assert lectii.raspuns(p)["n"]==0 and not lectii.raspuns(p)["se_calculeaza"]
        finally:
            db.close()


def test_sinteza():
    from pariuai import agent_executie as ag
    with tempfile.TemporaryDirectory() as loc:
        p = Path(loc)/"agent.db"
        db = sqlite3.connect(p)
        try:
            ag.migreaza(db)
            for i in range(6001):
                a = .02 if i%2 else .04
                k = ag._cheie(ag.grupa(5e6, 10, a, 2), 0)
                db.execute("INSERT INTO exec_decizii(id,vol24,spread_pb,atr_pct,varsta_min,grupa,e_net_pb,stare,final_ms)"
                           " VALUES(?,5000000,10,?,2,?,?,?,?)",
                           (str(i),a,k,None if i%9==0 else i%7,'deschisa' if i==6000 else 'maturata',i))
                for alt in ag.ALTERNATIVE:
                    if i%13==0 and alt=='imediat':
                        continue
                    db.execute("INSERT INTO exec_rezultate(decizie_id,alternativa,evaluabil,rezultat_pb,cantitate_exec,cantitate_ceruta)"
                               " VALUES(?,?,?,?,?,4)", (str(i),alt,int(i%3!=0),i%29-3,2 if i%4 else 0))
            db.commit()
            grupe = [ag.grupa(5e6,10,a,2) for a in (.02,.04,.003)]+[ag.grupa(10,25,.03,1)]
            snap = ag.sinteza(db, 0)
            assert ag.din_sinteza(snap,grupe[0],0) == ag.estimari(db,grupe[0],0)
            assert ag.citeste_sinteza(p)[1] == ag.sinteza(db,6000)[1]
            t = time.perf_counter()
            ref = [ag.estimari(db,g,5600) for g in grupe]
            vechi = time.perf_counter()-t
            t = time.perf_counter()
            s = ag.sinteza(db,5600)
            assert [ag.din_sinteza(s,g,5600) for g in grupe] == ref
            assert [v['nivel'] for v in ref] == [0,0,1,2]
            try:
                ag.din_sinteza(s,grupe[0],5599)
                raise AssertionError("informație din viitor")
            except ValueError:
                pass
            print("4 evaluari pe 5601 cazuri, inainte si dupa",round(vechi,4),round(time.perf_counter()-t,4))
            with patch.object(ag,"estimari",side_effect=AssertionError("citire repetata")):
                for i in range(195):
                    assert ag.inregistreaza(db,symbol=str(i),sens=1,cantitate=1,ticker={"bid":100,"ask":101},
                                            e_net_pb=20,spread_pb=10,acum_ms=6001,rezumat=s)
        finally:
            db.close()


def test_reduceri():
    from pariuai.contabilitate import Registru
    with tempfile.TemporaryDirectory() as loc:
        s = Store(Path(loc)/"jurnal.db")
        try:
            reg = Registru(s)
            mod = "simulare"
            t = 19000*24*H_MS
            s.execute("INSERT INTO trades(id,mode,symbol,side,size,entry_ts,entry,exit_ts,exit,why)"
                      " VALUES(1,?,'XYZ','long',1,?,100,?,98,'test')",(mod,t,t+26*H_MS))
            for h,tip,val in ((0,"comision_intrare",-.5),(2,"pnl_realizat",6),
                              (3,"pnl_realizat",3),(26,"pnl_realizat",-2),(26,"comision_iesire",-.5)):
                reg.inregistreaza(mod,tip,val,"XYZ",1,ts=t+h*H_MS)
            a = SituatiePnL(s)
            tr = a.tranzactii()
            assert tr[1]["net"] == 6 and tr[1]["brut_fill"] == 7
            inainte = s.query("SELECT COUNT(*) FROM jurnal_contabil")
            zile = a.perioade("zi", 2, t+30*H_MS)
            assert [j["inchise"] for j in zile] == [0,1]
            assert [j["linii"]["net_realizat"] for j in zile] == [8.5,-2.5]
            assert all(j["control"]["ok"] for j in zile)
            assert sum(j["pe_sens"]["LONG"]["inchise"] for j in zile)==1
            assert sum(v["inchise"] for j in zile for v in j["pe_tip"].values())==1
            assert s.query("SELECT COUNT(*) FROM jurnal_contabil")==inainte
            print("OK reduceri parțiale pe două zile, fără dublarea rezultatului")
        finally:
            s.conn.close()


def test_fara_cotatii():
    from pariuai.integritate_m32 import Integritate
    from pariuai.engine import CotatiiInsuficiente, Engine
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory() as loc:
        u = Integritate(Path(loc), Path(loc), 8765)
        c = dict(ts=100, cicluri=40, p95_s=2, eroare=CotatiiInsuficiente.__name__, lipsa=31, cotatii=0)
        e = SimpleNamespace(control=c, _fir_control=SimpleNamespace(is_alive=lambda: True), _ultim_control=time.monotonic())
        assert not Engine._control_actual(e)
        def verifica(t, incercare, raspuns):
            c.update(incercare=incercare, rezerva_terminata=raspuns)
            return u.proba(dict(ts=t, mod="simulare", control=c), t, 0)
        for t in (110,160,175,190,205):
            s = verifica(t, t-1, t-11)
            assert s["stare"]=="cotații insuficiente" and not s["reporneste"] and s["varsta_s"]==t-100
        c.update(cotatii=192, lipsa=1)
        assert verifica(220,219,100)["stare"]=="cotații insuficiente"
        # Colector blocat, fără prețuri și fără cereri terminate.
        c.update(cotatii=0, lipsa=31)
        for t in (240,255,270):
            s = verifica(t,t-1,150)
        assert s["reporneste"]
        assert not verifica(280,279,278)["reporneste"]
        # Bucla s-a oprit. O eroare veche de preț nu poate masca blocajul.
        for t in (300,315,330):
            s = verifica(t,279,t-1)
        assert s["reporneste"]
        c.update(ts=345, cicluri=41, eroare=None, lipsa=0, cotatii=208)
        assert verifica(345,279,344)["stare"]=="activ"
        assert Engine._control_actual(e)
        print("OK lipsă cotații, reluare, blocaj colector sau motor")


def test_statie():
    from pariuai.company import statie
    with tempfile.TemporaryDirectory() as loc:
        db = Path(loc)/"statie.db"
        import sqlite3
        con = sqlite3.connect(db)
        try:
            con.executescript(statie.SCHEMA)
            con.execute("INSERT INTO st_cheie VALUES('eroare',?,1000)", ('"blocaj"',))
            con.commit()
            assert statie.sumar(db,2000)["eroare"]["scris_la"] == 1000
            con.execute("INSERT INTO st_masuratori(ts,cpu_total) VALUES (60000,12)")
            con.commit()
            x = statie.sumar(db,61000)
            assert x["eroare"] is None and x["ultima_eroare"]["scris_la"]==1000
        finally:
            con.close()


def test_reia_examen():
    from pariuai.company import academy as a
    import pandas as pd
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory() as loc:
        db = Path(loc)/"ac.db"
        c = sqlite3.connect(db, isolation_level="IMMEDIATE")
        try:
            a.migreaza(c)
            rz = a._Rezervare(c)
            T = 23*a.H
            assert rz.ia(T)
            c.execute("CREATE TABLE probe(val)")
            c.execute("INSERT INTO probe VALUES(1)")
            def scrie():
                assert not c.in_transaction
                alt = sqlite3.connect(db, timeout=.2)
                try:
                    alt.execute("INSERT INTO probe VALUES(2)")
                    alt.commit()
                finally:
                    alt.close()
            def calc(e,t):
                assert list(e["ts"])==[T-a.H]
                scrie()
                c.execute("INSERT INTO probe VALUES(3)")
                return 1
            def intrerupe(t):
                scrie()
                raise InterruptedError()
            E = pd.DataFrame(dict(ts=[T-a.H,T], h=[1,1]))
            ac = SimpleNamespace(con=c,acum=T,scoreaza=calc,examineaza=intrerupe)
            rez = dict(scoruri=0, schimbari=0)
            try:
                a._examen_istoric(ac,E,T,rz,T,rez)
                raise AssertionError("întrerupere nedetectată")
            except InterruptedError:
                c.rollback()
            assert c.execute("SELECT valoare FROM acad_puls WHERE cheie='examen_in_curs'").fetchone()==(str(T),)
            ac.examineaza = lambda t: 1
            a._examen_istoric(ac,E,T,rz,T,rez)
            assert not c.execute("SELECT 1 FROM acad_puls WHERE cheie='examen_in_curs'").fetchone()
            assert not c.in_transaction and rez["schimbari"]==1
            rz.elibereaza(T)
            print("OK reluare examen, două scrieri concurente, viitor exclus")
        finally:
            c.close()


def test_mesaj_in_blocaj():
    from collections import deque
    with tempfile.TemporaryDirectory() as loc:
        db = Path(loc)/"jurnal.db"
        s = Store(db)
        c = sqlite3.connect(db)
        try:
            s._jurnal_simulare = deque(maxlen=4096)
            c.execute("BEGIN IMMEDIATE")
            t = time.monotonic()
            s.log("mesaj de probă","warn")
            assert time.monotonic()-t < 1
            try:
                s.goleste_jurnal_simulare()
                raise AssertionError("trebuia sa fie ocupata")
            except sqlite3.OperationalError as ex:
                assert ex.sqlite_errorname == "SQLITE_BUSY"
            assert len(s._jurnal_simulare)==1
            c.rollback()
            s.goleste_jurnal_simulare()
            s.goleste_jurnal_simulare()
            assert not s._jurnal_simulare
            assert c.execute("SELECT COUNT(*) FROM log").fetchone()==(1,)
        finally:
            c.close()
            s.conn.close()


def test_emitere_intarziata():
    from pariuai.company import academy as a
    T = 120*a.H
    x = a.Academie(None,T+1)
    rand = ("shadow", T, "id", "m", "X", 1, 6, "d", "r", "prob", .4, None, 0, T+1)
    assert x._prov(T,6)=="shadow_prospectiv"
    x.ceas_emitere = lambda: T+a.H//2+1
    y = x._marcheaza_emitere(T,[rand])[0]
    assert y[1:-1]==rand[1:-1] and y[-1]==x.ceas_emitere() and x._prov(T,6)=="tardiv"
    x.ceas_emitere = lambda: T+7*a.H
    assert x._marcheaza_emitere(T,[rand])[0][0]=="replay" and x._prov(T,6)=="replay"


def test_stop_concurent():
    from pariuai import broker
    from pariuai.portofoliu_m15 import Coordonator
    from pariuai.engine import Engine
    from unittest.mock import Mock
    with tempfile.TemporaryDirectory() as loc, patch.object(broker, "DATA_DIR", Path(loc)):
        db = Path(loc)/"sim.db"
        s = Store(db)
        c = sqlite3.connect(db)
        try:
            e = Engine.__new__(Engine)
            e.store, e.s, e.control, e._rest_at = s, {"mod":"simulare"}, {}, time.time()
            e.paper = b = broker.PaperBroker(s,10000)
            e._coord = Coordonator(e)
            e._control_gata, e._inlocuire = threading.Event(),threading.Event()
            e._spread = lambda sym: .0005
            e.say, e._hedge = Mock(),Mock()
            e._risk_gate = Mock(side_effect=StopIteration)
            e._trail = Mock()
            for sym in ("A","B","C"):
                assert b.open(sym,1,1,100,98,1,"test",2,extra={"bara_ts":10})
            plati = b.cash
            c.execute("BEGIN IMMEDIATE")
            def lot(px):
                return {k:dict(last=p,ts=time.time()) for k,p in [("A",px),("B",px),("C",103)]}
            t = time.monotonic()
            try:
                e._controleaza(lot(97),True)
                raise AssertionError("lipsă semnal de așteptare")
            except sqlite3.OperationalError as ex:
                assert ex.sqlite_errorname=="SQLITE_BUSY"
            durata=time.monotonic()-t
            assert durata<1 and b.cash==plati and len(b.positions)==3 and e._trail.call_count==1
            assert e.control["stopuri_in_asteptare"]==2
            assert s.conn.execute("PRAGMA busy_timeout").fetchone()==(30000,)
            c.rollback()
            e.paper=b=broker.PaperBroker(s,10000)
            assert b.positions["A"]["stop_de_executat"]
            for i in range(2):
                try:
                    e._controleaza(lot(101),True)
                except StopIteration:
                    pass
            assert not e.control["stopuri_in_asteptare"] and list(b.positions)==["C"]
            assert c.execute("SELECT COUNT(*) FROM trades WHERE exit_ts IS NOT NULL").fetchone()==(2,)
            assert c.execute("SELECT COUNT(*) FROM m15_excluse").fetchone()==(2,)
            assert c.execute("SELECT COUNT(*) FROM jurnal_contabil WHERE tip='comision_iesire'").fetchone()==(2,)
            assert c.execute("SELECT COUNT(*) FROM executii WHERE faza='iesire'").fetchone()==(2,)
            print("OK două stopuri, a treia poziție verificată, reluare fără dublare, secunde",round(durata,4))
        finally:
            c.close()
            s.conn.close()


if __name__=="__main__":
    test_stop_concurent()
    test_emitere_intarziata()
    test_mesaj_in_blocaj()
    test_reia_examen()
    test_statie()
    test_fara_cotatii()
    test_reduceri()
    test_sinteza()
    test_macro()
    test_calcul_unic()
    test_lectii_fundal()
    print("OK • scriere atomică, calcul identic, cereri simultane și date lipsă")
