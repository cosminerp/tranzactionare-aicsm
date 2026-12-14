"""Verificare M24 cu ceas artificial și schema reală de scenarii. Nicio cerere de rețea."""
import sys
import json
import hashlib
import unittest
import sqlite3
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pariuai import experiment_scenarii as exp, invata_m24 as m, config, web
from pariuai.invata_m24 import H,PAS,ZI

T=20525*ZI
M=60000

def db_test(path,terms=20):
    with closing(sqlite3.connect(path)) as c:
        for req in (exp.SCHEMA_DECIZIE,exp.SCHEMA_SCENARII,exp.SCHEMA_KRONOS):
            c.execute(req)
        c.execute('CREATE TABLE funding(symbol TEXT,ts INTEGER,rate REAL,PRIMARY KEY(symbol,ts))')
        for k in range(-terms,9):
            b=T+k*PAS
            for i,z in enumerate([-.9,-.6,-.3,0.,.3,.6,.9]):
                s="XYZ"+str(i)
                c.execute(exp.INSERT_DECIZIE,(b-H,s,100,z,None,None,z,0,0,0,0,0,0,None,None))
                c.execute("INSERT INTO lab_scenarii VALUES(?,?,?,?,?,?,?,?,?)",(b+H,s,6,.001,.001,0,100*z,100*z-20,-100*z-20))
                c.executemany("INSERT INTO funding VALUES(?,?,?)",[(s,b+H+j*H,0.) for j in range(1,7)])
        c.commit()

class Test24(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"motor.db"
        self.lat=self.root/"m24"
        self.b=self.lat/(m.VERS+'.db')
        db_test(self.path)
    def run24(self,t):
        return m.ciclu(self.path,self.lat,lambda:t)
    def fix(self,sql,*params):
        with closing(sqlite3.connect(self.path)) as c:
            c.execute(sql,params)
            c.commit()
    def test_ceas_si_4_termene(self):
        digest=lambda:hashlib.sha256(self.path.read_bytes()).hexdigest()
        h=digest()
        self.assertEqual(self.run24(T)["stare"],"astept_ora")
        for i in range(4):
            self.assertEqual(self.run24(T+10*M+i*PAS)["stare"],"emis")
        x=m.raport(self.lat,T+18*H+10*M)
        self.assertEqual(len(x["generatii"]),4)
        self.assertEqual(x["termene"],2)
        self.assertEqual(x["pozitii"],4)
        self.assertAlmostEqual(x["net"],14.)
        self.assertEqual(x["voci"]["trend"]["schimbari"],2)
        self.assertAlmostEqual(x["voci"]["trend"]["usd"],14.)
        self.assertIsNone(x["voci"]["kronos"]["usd"])
        self.assertEqual(digest(),h)
        self.assertFalse(x["live"])
    def test_aceeasi_prevedere_dupa_schimbarea_viitorului(self):
        with closing(m.ro(self.path)) as c:
            a=m.invata(c,T)
        self.fix("DELETE FROM lab_scenarii WHERE ts>=?",T)
        self.fix("DELETE FROM funding WHERE ts>?",T)
        with closing(m.ro(self.path)) as c:
            b=m.invata(c,T)
        self.assertEqual(m._sha(a),m._sha(b))
        self.assertLess(a["ultima_eticheta"],T)
        self.assertEqual(a["intrare_la"],T+H)
    def test_pornire_tarzie_si_pauza(self):
        self.assertEqual(self.run24(T+H)["stare"],"ratat")
        self.run24(T+3*PAS+10*M)
        self.assertEqual([x['stare'] for x in m.raport(self.lat,T+3*PAS+10*M)["generatii"]],['emis','ratat','ratat','ratat'])
    def test_nu_se_dubleaza(self):
        self.run24(T)
        with ThreadPoolExecutor(2) as pool:
            re=list(pool.map(self.run24,[T+10*M]*2))
        self.assertEqual(sum(r["stare"]=="emis" for r in re),1)
        self.assertEqual(self.run24(T+25*M)["stare"],"deja_rulat")
        self.assertEqual(len(m.raport(self.lat)["generatii"]),1)
    def test_nu_inventeaza_finantare(self):
        self.run24(T+10*M)
        self.fix('DELETE FROM funding WHERE symbol=? AND ts=?','XYZ6',T+3*H)
        self.assertTrue(self.run24(T+8*H)["incomplete"])
        self.assertIsNone(m.raport(self.lat)["net"])
        self.fix('INSERT INTO funding VALUES(?,?,0)','XYZ6',T+3*H)
        self.assertEqual(self.run24(T+8*H+10*M)["decontate"],1)
        self.assertAlmostEqual(m.raport(self.lat)["net"],7)
    def test_martor_incomplet(self):
        self.run24(T+10*M)
        self.fix('DELETE FROM funding WHERE symbol=? AND ts=?','XYZ2',T+3*H)
        self.run24(T+8*H)
        x=m.raport(self.lat)
        self.assertEqual(x["comparabile"],0)
        self.assertIsNone(x["selectie"])
        self.assertEqual(x["termene"],1)
    def test_semnal_lipsa_reincearca(self):
        self.fix("DELETE FROM lab_scenarii_decizie WHERE ts=?",T-H)
        self.assertEqual(self.run24(T+10*M)["stare"],"astept_fotografie")
        self.assertEqual(self.run24(T+46*M)["stare"],"ratat")
    def test_finantare_corectata_dupa_scriere(self):
        self.run24(T+10*M)
        self.fix("UPDATE funding SET rate=.001 WHERE ts=? AND symbol='XYZ6'",T+3*H)
        self.assertTrue(self.run24(T+8*H)["incomplete"])
    def test_pe_zi(self):
        self.run24(T+10*M)
        self.run24(T+8*H)
        d=next(iter(m.raport(self.lat)["pe_zi_de_maturizare"].values()))
        self.assertEqual(d["pozitii"],2)
        self.assertAlmostEqual(d["net"],d["directie_cu_finantare"]+d["componenta_comuna"])
        self.assertAlmostEqual(d["componenta_comuna"],-2.)
    def test_incalzire(self):
        self.fix("DELETE FROM lab_scenarii WHERE ts<?",T-4*PAS)
        self.assertEqual(self.run24(T+10*M)["stare"],"incalzire")
        self.assertEqual(m.raport(self.lat)["pozitii"],0)
    def test_date_corupte(self):
        self.run24(T+10*M)
        with closing(sqlite3.connect(self.b)) as c:
            c.execute("UPDATE sloturi SET corp='{}'")
            c.commit()
        self.assertRaises(ValueError,self.run24,T+8*H)
        self.assertRaises(ValueError,m.raport,self.lat)
    def test_expira_in_timpul_calculului(self):
        it=iter([T+10*M,T+46*M,T+46*M])
        self.assertEqual(m.ciclu(self.path,self.lat,it.__next__)["stare"],"ratat")
    def test_pagina(self):
        self.run24(T+10*M)
        with patch.object(config,"DATA_DIR",self.root), patch.object(m.time,"time",return_value=(T+10*M)/1000):
            app=web.create_app(None)
            endpoints={r.path:r.endpoint for r in app.routes}
            self.assertEqual(json.loads(endpoints["/api/m24"]().body)["generatii"][0]["stare"],"emis")
            self.assertTrue(Path(endpoints['/static/{nume}']("m24.js").path).is_file())
            # [monitor AI, 15.12] panoul clasic (cu secțiunea M24) a trecut la /clasic; / deschide monitorul
            self.assertIn('id="secM24"',Path(endpoints['/clasic']().path).read_text(encoding="utf-8"))
            self.assertIn('monitor.js',Path(endpoints['/']().path).read_text(encoding="utf-8"))
    def test_nu_se_intoarce_ceasul(self):
        self.run24(T+10*M)
        self.assertRaises(ValueError,self.run24,T-PAS)
    def test_termen_fara_pozitii(self):
        self.fix("UPDATE lab_scenarii SET net_long_pb=-20,net_short_pb=-20 WHERE ts<?",T)
        self.run24(T+10*M)
        self.run24(T+8*H)
        x=m.raport(self.lat)
        self.assertEqual(x["pozitii"],0)
        self.assertEqual(x["termene"],1)
        self.assertEqual(x["net"],0)
if __name__=="__main__":
    unittest.main(verbosity=2)
