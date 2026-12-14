import sys,sqlite3,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pandas as pd
from pariuai import conversie_m25 as m,brain,store,contabilitate,portofoliu_m15,conturi_m24
J={"pnl_realizat":-1,"comision_intrare":-.1,"comision_iesire":-.1}
class Test(unittest.TestCase):
    def setUp(self):
        self.c=sqlite3.connect(":memory:")
        self.addCleanup(self.c.close)
        for s in (store.SCHEMA,portofoliu_m15.SCHEMA,*contabilitate.SCHEMA):
            self.c.executescript(s)
        self.e=[("intrare",1,1,100,"cotatie",101),("iesire",-1,1,101,"cotatie",100)]
    def test_miscare_favorabila_pierdere_neta(self):
        v=m.episod(1,self.e,J)
        self.assertAlmostEqual(v["net"],-1.2)
        self.assertEqual(v["executie"],-2.)
        self.assertEqual(m.sumar([v])["favorabile_fara_profit"],1)
    def test_adaugare_reducere(self):
        ex=[("intrare",1,1,100,"cotatie",100),("adaugare",1,1,104,"cotatie",104),
            ("reducere",-1,1,98,"cotatie",98),("iesire",-1,1,105,"cotatie",105)]
        r=m.episod(1,ex,J)
        self.assertEqual(r["miscare"],5.)
        self.assertEqual(r["redimensionare"],-6.)
        self.assertAlmostEqual(r["net"],-1.2)
    def test_short(self):
        v=m.episod(-1,[("intrare",-1,1,100,"cotatie",100),("iesire",1,1,99,"cotatie",99)],dict(J,pnl_realizat=1,finantare=-.9))
        self.assertAlmostEqual(v["net"],-.1)
    def test_lipsuri(self):
        for j in ({},dict(J,pnl_realizat=0)):
            self.assertRaises(ValueError,m.episod,1,self.e,j)
        self.assertRaises(ValueError,m.episod,1,self.e[:-1],J)
    def test_sql(self):
        c=self.c
        c.execute("INSERT INTO trades(id,symbol,side,mode,exit_ts) VALUES(1,'X','long','simulare',10)")
        c.execute("INSERT INTO m15_intentii(cheie,trade_id,simbol,sens,tip,stare) VALUES('a',1,'X',1,'explorare','executat')")
        for f,d,q,mid,src,px in self.e:
            c.execute("INSERT INTO executii(ts,mod,simbol,trade_id,faza,sens,cantitate,mijloc,sursa_mijloc,pret_executie) VALUES(8,'simulare','X',1,?,?,?,?,?,?)",(f,d,q,mid,src,px))
        for k,x in J.items():
            c.execute("INSERT INTO jurnal_contabil(ts,mod,trade_id,tip,suma_usd) VALUES(10,'simulare',1,?,?)",(k,x))
        self.assertEqual(m.raport(c,0,20)["grupe"]["Total"]["net"],-1.2)
        c.execute("INSERT INTO m15_intentii(cheie,trade_id,simbol,sens,tip,stare) VALUES('b',1,'X',1,'explorare','executat')")
        self.assertIn("1",m.raport(c,0,20)["excluse"])
    def test_directie(self):
        h=3600000
        self.c.executemany("INSERT INTO predictions(ts,symbol,voice,horizon,expected,realized,evaluated) VALUES(?,?,'ansamblu',6,1,?,1)",
                         ((k*h,str(i),1 if k<68 else -1) for i in range(195) for k in range(168)))
        self.df=lambda q,p:pd.read_sql(q,self.c,params=p)
        o=brain.directie_6h(self,173*h,h)
        self.assertEqual(o["momente"],168)
        self.assertEqual(o["predictii"],32760)
        self.assertEqual(o["directie_pct"],round(68/168,4))
    def test_fara_pret_vechi(self):
        self.c.execute("INSERT INTO candles(symbol,ts,c) VALUES('X',0,100)")
        self.assertIsNone(conturi_m24._pret(self.c,"X",7200000))
if __name__=="__main__":unittest.main(verbosity=2)
