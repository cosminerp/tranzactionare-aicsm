"""Teste pentru corecțiile măsurate la instalarea E2. Numai date temporare."""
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


if __name__=="__main__":
    test_sinteza()
    test_macro()
    test_calcul_unic()
    test_lectii_fundal()
    print("OK • scriere atomică, calcul identic, cereri simultane și date lipsă")
