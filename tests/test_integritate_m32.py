"""Fără procese reale, verificări ale progresului, SQL și rezervării SQLite."""
import sqlite3
import tempfile
from pathlib import Path
from unittest.mock import patch
from pariuai.integritate_m32 import Integritate
from pariuai.company import generatia as g


def test_paznic():
    with tempfile.TemporaryDirectory() as f:
        p=Path(f)
        u=Integritate(p,p,8765)
        def proba(t,ok=1,mod="simulare"):
            d=dict(ts=t,mod=mod,control=dict(ts=100 if ok==1 else t,cicluri=ok,p95_s=2))
            return u.proba(d,t,0)
        assert not proba(100)["reporneste"]
        assert not proba(160)["reporneste"]
        assert not proba(175)["reporneste"]
        assert proba(190)["reporneste"]
        u.reporniri=[190]
        assert not proba(205)["reporneste"]
        assert proba(210,2)["stare"]=="activ"
        for t in (220,350,380,500,700,920):
            assert not proba(t,1,"real")["reporneste"]
        for t in (1000,1020,1040,1060):
            u.reporniri=[500,600]
            assert not proba(t)["reporneste"]
        db=sqlite3.connect(p/"memorie.db")
        db.executescript("create table trades(mode,entry,exit_ts,entry_ts); create table jurnal_contabil(id); create table executii(id);")
        assert u.verifica_baza()=="ok"
        db.execute("INSERT INTO trades VALUES('simulare',1,2,3)")
        db.commit()
        assert u.verifica_baza()=="anomalie"
        db.close()


def test_scriere():
    with tempfile.TemporaryDirectory() as f:
        path=Path(f)/"db"
        a=sqlite3.connect(path,isolation_level="IMMEDIATE")
        b=sqlite3.connect(path,timeout=.05)
        try:
            a.execute("pragma journal_mode=WAL")
            a.executescript(g.SCHEMA)
            a.execute("CREATE TABLE santinela(x)")
            a.execute("INSERT INTO gen_puls VALUES ('duplicare',?,0)",('{"zi":0}',))
            a.commit()
            def ev(c,*args):
                assert not c.in_transaction
                b.execute("INSERT INTO santinela VALUES(1)")
                b.commit()
                return {}
            with patch.object(g,"inregistreaza"),patch.object(g,"planifica",return_value=[]),patch.object(
                    g,"_maturizeaza_stiri",return_value=0),patch.object(g,"_maturizeaza_uf",return_value=0),patch.object(
                    g,"evaluare",side_effect=ev):
                g.pas(a,1000,1000)
            assert b.execute("SELECT COUNT(*) FROM santinela").fetchone()==(2,)
            a.execute("CREATE TABLE uf_evenimente(event_id)")
            a.execute("INSERT INTO uf_evenimente VALUES('A')")
            a.execute("INSERT INTO gen_emisii VALUES('G1-ACT','A','ETH',1,1,1,1,'replay',.4,.2,NULL,1,'propune','{}',0)")
            a.execute("INSERT INTO gen_rezultate VALUES('G1-ACT','A','ETH',1,2,1,1,1,1.5,2,3)")
            a.commit()
            def copie(c,_,cand_id):
                b.execute("INSERT INTO santinela VALUES(2)")
                b.commit()
                c.execute("INSERT INTO gen_emisii VALUES(?,'A','ETH',1,1,1,1,'replay',.4,.2,NULL,1,'propune','{}',0)",(cand_id,))
                return 0
            with patch.object(g,"specialist_activitate",side_effect=copie):
                assert g.duplicare_campion(a)["identic"]
            assert a.execute("select count(*) from gen_emisii").fetchone()[0]==1
            r=g.evaluare(a)["G1-ACT"]
            assert r["pe_orizont"][1]["brier"]==.36 and r["propuneri"]["mature"]==1
            assert g.evaluare(a,"shadow_prospectiv")["G1-ACT"]["emisii"]==0
        finally:
            a.close()
            b.close()


if __name__=="__main__":
    test_paznic()
    test_scriere()
    print("OK • control simultan cu evaluarea și duplicarea, integritate, repornire limitată")
