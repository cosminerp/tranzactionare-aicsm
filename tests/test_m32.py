"""Regresia strictă cu buget egal plus limitele de maturizare și contractul API."""
import os
os.environ.setdefault("EWT_SIMULARE", "1")  # testul rulează numai în simulare
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
import os,tempfile
from types import SimpleNamespace
import sqlite3,sys,math,json
from pathlib import Path
sys.path.insert(0,str(Path.cwd()))
from pariuai.tranzactionabil_m31 import urmareste,SCHEMA_EXECUTIE,ORA

def test_ponderare():
    db=sqlite3.connect(':memory:')
    db.executescript(SCHEMA_EXECUTIE)
    t=20000*24*ORA
    def lot(ora,n,sens,bid):
        ids=[f'PF_TEST{i}USD' for i in range(n)]
        m=dict(ora=ora,estimari={k:dict(sens=sens,sus=.65 if sens else .3,
                     jos=.2,neutru=.15 if sens else .5,brut=80 if sens else 0) for k in ids})
        def quotes(ts,b,a):
            return [dict(id=k,tip='Derivate',activ=True,ts=ts,bid=b,ask=a) for k in ids]
        urmareste(db,m,[],ora+5)
        x=ora+ORA+1
        urmareste(db,{},quotes(x,99.99,100),x)
        y=ora+7*ORA+1
        return urmareste(db,{},quotes(y,bid,bid+.01),y)
    empty=urmareste(db,{},[],t)
    lot(t,9,1,100.60)
    r=lot(t+8*ORA,1,1,99)
    other=lot(t+16*ORA,1,0,110)
    assert r['selectate']==10 and other['abtineri']==1
    assert math.isclose(r['medie_pb'],24,abs_tol=1e-8)
    # Calcul independent, nu se apeleaza pe_momente.
    rows=db.execute("""SELECT ora,avg(CASE sens WHEN 1 THEN lung ELSE scurt END)
                       FROM proba_6h WHERE stare='inchis' AND sens IN (-1,1) GROUP BY ora""").fetchall()
    ref=sum(x for _,x in rows)/len(rows)
    assert len(rows)==2 and math.isclose(ref,-40,abs_tol=1e-8)
    print(json.dumps(dict(sintetic=True,selectate=10,pozitive=9,medie_selectie_pb=round(r['medie_pb'],5),
                      medie_moment_independenta_pb=round(ref,5),camp_M31_pe_moment_pb=r.get('pe_moment_pb'))))
    assert 'pe_moment_pb' in empty and empty['pe_moment_pb'] is None and empty['momente']==0, 'rezumat incomplet'
    for a in (r,other):
        assert a['momente']==2 and math.isclose(a['pe_moment_pb'],ref,abs_tol=1e-8)
    db.close()

def test_maturizare():
    with tempfile.TemporaryDirectory() as d:
        f=Path(d)/"ora.db"
        db=sqlite3.connect(f)
        db.executescript(SCHEMA_EXECUTIE)
        t=20000*24*ORA
        m=dict(ora=t,estimari={k:dict(sens=-1,sus=.2,jos=.65,neutru=.15,brut=-80) for k in ("A","B")})
        def p(k,ts,b,a):
            return dict(id=k,tip="Derivate",activ=True,ts=ts,bid=b,ask=a)
        q=urmareste(db,m,[],t+5)
        assert q["in_curs"]==2 and q["selectate"]==0 and q["pe_moment_pb"] is None
        assert urmareste(db,m,[],t+6)["total"]==2
        x=t+ORA+1
        assert urmareste(db,{},[p(k,x,100,100.02) for k in "AB"],x)["in_curs"]==2
        db.commit()
        db.close()
        db=sqlite3.connect(f)
        db.executescript(SCHEMA_EXECUTIE)
        y=t+7*ORA+1
        r=urmareste(db,{},[p("A",y,99,99.4),p("B",y-150,90,90.01)],y)
        assert r["ore_partiale"]==1 and r["ore_complete"]==0 and r["provizoriu"]
        assert math.isclose(r["medie_pb"],40) and r["pe_ora_completa_pb"] is None
        assert urmareste(db,{},[p("A",y,55,56)],y+1)==r
        q=urmareste(db,{},[p("B",y+301,90,90.01)],y+301)
        assert q["lipsa"]==1 and q["ore_partiale"]==1 and q["in_curs"]==0
        assert q["selectate"]==1 and math.isclose(q["pe_moment_pb"],40)
        assert urmareste(db,{},[],t+30*24*ORA+1)["total"]==0
        db.close()


def test_api():
    assert os.environ.get("EWT_SIMULARE")=="1"
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(PARIUAI_DATA=str(Path(d)/"date"),AITRADING_LUCRU=str(Path(d)/"lucru"))
        sys.modules["keyring"]=None
        from fastapi.testclient import TestClient
        from pariuai.web import create_app
        from pariuai.engine import Engine
        from pariuai.exchange import SyntheticExchange
        e=Engine(exchange=SyntheticExchange(n_crypto=5,n_stocks=1,bars=250),fast_test=False)
        db=sqlite3.connect(":memory:")
        db.executescript(SCHEMA_EXECUTIE)
        db.executemany("INSERT INTO proba_6h(id,ora,sens,lung,stare) VALUES(?,?,1,?,'inchis')",
                       [(str(i),100*ORA,40) for i in range(9)]+[("B",108*ORA,-120)])
        r=urmareste(db,{},[],120*ORA)
        e.studiu=SimpleNamespace(stare=dict(proba=dict(urmarire=r)))
        try:
            with TestClient(create_app(e)) as client:
                body=client.get("/api/monitor/studiu").json()
                assert body["simulare"] and body["proba"]["urmarire"]==r
                assert (r["momente"],r["selectate"],r["medie_pb"],r["pe_moment_pb"])==(2,10,24,-40)
                js=client.get("/static/studiu.js").text
                assert "probe.pe_moment_pb" in js and "probe.ore_partiale" in js
        finally:
            e.store.conn.close()
            db.close()


if __name__=="__main__":
    test_ponderare()
    test_maturizare()
    test_api()
    print("M32 OK • ponderare, SHORT, duplicat, reluare, întârziere, expirare, API și UI")
