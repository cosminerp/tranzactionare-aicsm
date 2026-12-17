"""Test sintetic de refacere a numerarului. Nu deschide instalația."""
import json, tempfile, sqlite3, sys
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from experimente.reconciliere_e28 import repara
with tempfile.TemporaryDirectory() as loc:
    root=Path(loc)
    src=root/'date'
    src.mkdir()
    bak=root/'revenire'
    bak.mkdir()
    (root/'SIMULARE_M31').touch()
    con=sqlite3.connect(src/'memorie.db')
    con.executescript("""
    CREATE TABLE trades(id INTEGER,mode TEXT,side TEXT,size REAL,entry REAL,exit REAL,exit_ts INTEGER,symbol TEXT);
    CREATE TABLE jurnal_contabil(id INTEGER PRIMARY KEY,mod TEXT,tip TEXT,suma_usd REAL,trade_id INTEGER);
    CREATE TABLE executii(mod TEXT,trade_id INTEGER,faza TEXT,sens INTEGER,cantitate REAL,pret_executie REAL);
    CREATE TABLE acoperire(mode TEXT,symbol TEXT,delta REAL,price REAL,pnl REAL,fee REAL);
    CREATE TABLE reconciliere(ts INTEGER,mod TEXT,inregistrari INTEGER,abatere REAL);
    INSERT INTO jurnal_contabil VALUES (1,'simulare','capital_initial',10000,NULL);
    INSERT INTO reconciliere VALUES (1797156000000,'simulare',3059,-1.0546748909437156);
    INSERT INTO reconciliere VALUES (1797379200000,'simulare',8699,-1.036375634417709);
    INSERT INTO reconciliere VALUES (1797454800000,'simulare',10884,-1.027285633943393);
    """)
    for tid in (1,2,3,4,5,6,214):
        con.execute("INSERT INTO trades VALUES (?,'simulare','long',1,10,11,1,'X')",(tid,))
        for tip,amt in [('pnl_realizat',1.),('comision_intrare',-.005),('comision_iesire',-.0055)]:
            con.execute("INSERT INTO jurnal_contabil VALUES (NULL,'simulare',?,?,?)",(tip,amt,tid))
    con.execute("INSERT INTO executii VALUES ('simulare',6,'iesire',-1,1,11)")
    con.execute("INSERT INTO executii VALUES ('simulare',214,'intrare',1,1,10)")
    con.commit()
    con.close()
    s=dict(cash='0',positions={},acoperire={})
    f=src/'simulare.json'
    def copie():
        f.write_text(json.dumps(s),encoding='utf8')
        (bak/'simulare.json').write_bytes(f.read_bytes())
    with patch('socket.create_connection',side_effect=ConnectionRefusedError):
        copie()
        try:repara(src,bak)
        except ValueError:pass
        else:raise AssertionError('sold neconfirmat acceptat')
        assert json.loads(f.read_bytes())==s and not (bak/'reconciliere.json').exists()
        initial=10000+7*(1-.005-.0055)
        s['cash']=str(initial-1.027285633943393)
        copie()
        before=(src/'memorie.db').read_bytes()
        assert abs(repara(src,bak))<1e-8
        after=f.read_bytes()
        assert abs(float(json.loads(after)['cash'])-initial)<1e-7
        assert json.loads((bak/'simulare.json').read_bytes())==s
        copie_bak=(bak/'simulare.json').read_bytes()
        try:repara(src,bak)
        except ValueError:pass
        assert f.read_bytes()==after and (bak/'simulare.json').read_bytes()==copie_bak
        assert (src/'memorie.db').read_bytes()==before
        print("OK corecție unică, sumă verificată, istoric identic, sold necunoscut refuzat")
