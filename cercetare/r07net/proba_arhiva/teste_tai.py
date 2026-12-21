"""python -B teste_tai.py CALE_REPO. Numai date sintetice, SQLite în memorie."""
import sqlite3, unittest, sys, importlib.util
from pathlib import Path
from audit_m43 import audit, copie_stop, control_perechi, module_verificate
from r07_umbra import observa, H

repo=Path(sys.argv.pop(1))
def incarca(nume):
    spec=importlib.util.spec_from_file_location(nume,repo/"pariuai"/(nume+".py"))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
S,R=incarca("selectie_m43"),incarca("scalp_reguli")
N=incarca("net_episod")

def bare(sens=1):
    # opt bare compacte lângă maximul ultimelor 20, media urcă, apoi străpungere
    c=[98.0]*102
    c[-9:-1]=[100.0]*8
    c[-1]=101.
    h=[v+(0.10 if 93<=i<101 else 0.6) for i,v in enumerate(c)]
    l=[v-(0.10 if 93<=i<101 else 0.6) for i,v in enumerate(c)]
    if sens<0:
        c,h,l=([200-x for x in col] for col in (c,l,h))
    return R.Bare([i*H for i in range(len(c))],c.copy(),h,l,c,[5.]*len(c),H)

class TestTAI(unittest.TestCase):
    def setUp(self):
        c=self.c=sqlite3.connect(":memory:")
        self.addCleanup(c.close)
        c.executescript("""
        CREATE TABLE trades(id INTEGER,symbol,side,size,entry,stop,entry_ts,exit_ts,exit,pnl,reason,why,mode);
        CREATE TABLE jurnal_contabil(id INTEGER PRIMARY KEY,ts,mod,simbol,tip,suma_usd,trade_id,nota);
        CREATE TABLE executii(trade_id,cost_usd);
        INSERT INTO trades VALUES (1,'X','long',1,100,99,1,1000,100.08,0.03,'timp','[avantaj] E_net +2.0 pb','simulare');
        INSERT INTO jurnal_contabil VALUES (1,1,'simulare','X','comision_intrare',-0.05,1,'');
        INSERT INTO jurnal_contabil VALUES (2,1000,'simulare','X','comision_iesire',-0.05,1,'');
        INSERT INTO jurnal_contabil VALUES (3,1000,'simulare','X','pnl_realizat',0.08,1,'');
        INSERT INTO jurnal_contabil VALUES (4,900,'simulare','X','finantare',-0.01,1,'');
        INSERT INTO jurnal_contabil VALUES (5,950,'real','X','pnl_realizat',100,1,'');
        INSERT INTO jurnal_contabil VALUES (6,800,'simulare','BTC','acoperire_pnl',-50,NULL,'');
        INSERT INTO executii VALUES(1,0.02);
        """)
    def test_schimbare_semn(self):
        precedent=S.tranzactii(self.c)[0]
        self.assertEqual(precedent["est_pb"],2)
        self.assertEqual(precedent["pnl"],.03)
        x=audit(self.c,1001)["toate"]["comparatie"]
        self.assertEqual(x["jurnal_usd"],-.03)
        self.assertEqual(x["plus_devenit_minus"],1)
        self.assertEqual(x["procent_plus"],0)
        print("Exemplu sintetic M43 %.2f USD / jurnal %.2f USD"%(precedent["pnl"],x["jurnal_usd"]))
    def test_control_C_cu_net_M34(self):
        # Test de regresie determinist. Nu reprezintă frecvențele sau randamentele contului.
        c=self.c
        c.executescript("DELETE FROM trades; DELETE FROM jurnal_contabil;")
        for i in range(1,251):
            c.execute("INSERT INTO trades VALUES (?,?, 'long',1,1000,990,1,1000,1001.2,0.70,'timp',?,'simulare')",
                      (i,"X",f"[avantaj] E_net +{i%5+1}.0 pb"))
            for tip,val in (("pnl_realizat",1.20),("comision_iesire",-.5006),("comision_intrare",-.5),("finantare",-.4)):
                c.execute("INSERT INTO jurnal_contabil(ts,mod,simbol,tip,suma_usd,trade_id,nota) VALUES(900,'simulare','X',?,?,?,'')",
                          (tip,val,i))
        vechi=S.tranzactii(c)
        ne={x['id']:x['net'] for x in N.episoade(c.execute,"simulare",0,1001,1001) if x["complet"]}
        nou=[dict(t,pnl=ne[t['id']],net_pb=1e4*ne[t['id']]/t['notional']) for t in vechi]
        n_accept=lambda v:sum(a['accepta'] for a in S.calibreaza(v,1001)['grupe'])
        self.assertEqual((n_accept(vechi),n_accept(nou)),(5,0))
        perechi=control_perechi(c,1001,*module_verificate(repo))
        self.assertEqual(perechi["M43"]["C_grupe_acceptate"],5)
        self.assertEqual(perechi["control_M34"]["C_grupe_acceptate"],0)
        self.assertEqual(perechi["control_M34"]["A_usd"],-50.15)
        x=audit(c,1001)["toate"]["comparatie"]
        self.assertEqual((x["pnl_ultima_inchidere"],x["jurnal_usd"],x["plus_devenit_minus"]),(175.,-50.15,250))
        print("Stres sintetic pe 250 cazuri, calibrare C. M43 acceptă 5/5 grupe, cu netul M34 acceptă 0/5.")
    def test_iesire_fara_comision(self):
        self.c.execute("INSERT INTO jurnal_contabil VALUES (7,450,'simulare','X','pnl_realizat',.80,1,'reducere')")
        self.assertEqual(audit(self.c,1001)["toate"]["stare"],{"jurnal_minim_incomplet":1})
    def test_reducere_fara_dublare_spread(self):
        self.c.executescript("""
          INSERT INTO jurnal_contabil VALUES (7,450,'simulare','X','pnl_realizat',.80,1,'reducere');
          INSERT INTO jurnal_contabil VALUES (8,450,'simulare','X','comision_iesire',-.05,1,'reducere');
          INSERT INTO jurnal_contabil VALUES (9,1,'simulare','X','comision_intrare',-.05,1,'');
        """)
        x=audit(self.c,1001)["toate"]["comparatie"]
        self.assertEqual(x["jurnal_usd"],.67)
        self.assertEqual(x["n"],1)
    def test_fara_jurnal_nu_este_zero(self):
        self.c.execute("DELETE FROM jurnal_contabil WHERE tip='comision_intrare'")
        x=audit(self.c,1001)["toate"]
        self.assertEqual(x["comparatie"],{"n":0})
        self.assertEqual(x["stare"],{"jurnal_minim_incomplet":1})
        self.assertEqual(control_perechi(self.c,1001,S,N)["n"],0)
    def test_ora_mod_si_numai_citire(self):
        self.c.execute("INSERT INTO jurnal_contabil VALUES (7,2000,'simulare','X','finantare',50,1,'')")
        self.assertEqual(audit(self.c,999)["toate"]["inchise"],0)
        self.assertEqual(audit(self.c,1000)["toate"]["comparatie"]["jurnal_usd"],-.03)
        self.assertRaises(sqlite3.OperationalError,self.c.execute,"DELETE FROM trades")
    def test_r07_ambele_sensuri(self):
        for d in [1,-1]:
            b=bare(d)
            p=observa(R,b,102*H)
            self.assertEqual(p["sens"],d)
            self.assertEqual(p["raport"],1)
            for x in (10.,500.):
                z=bare(d)
                for col in (z.o,z.h,z.l,z.c,z.v):
                    col.extend([x]*4)
                z.ts.extend([j*H for j in range(102,106)])
                z.n+=4
                self.assertEqual(R.semnale(z,R.Ind(z),"R07")[0],(101,d,p["distanta"]))
    def test_r07_pauza_lipsa_si_duplicat(self):
        b=bare()
        self.assertEqual(observa(R,b,102*H,102*H)["stare"],"stare_invalida_sau_duplicat")
        self.assertEqual(observa(R,b,102*H,73*H)["stare"],"pauza")
        self.assertEqual(observa(R,b,102*H,72*H)["sens"],1)
        self.assertNotIn("sens",observa(R,b,101*H))
        b.ts[90]+=H
        self.assertEqual(observa(R,b,102*H)["stare"],"bara_invalida")
    def test_stop_separa_marimea_de_distanta(self):
        for sens in (1,-1):
            t=dict(intrare=100,stop=100-sens,notional=1000,sens=sens,spread=.0002)
            v=copie_stop(S,t,[(1,100.1,99.9,100)])
            self.assertAlmostEqual(v["stop_la_aceeasi_marime"],0)
            self.assertGreater(v["marime"],0)
            self.assertGreater(v["factor_marime"],.80)
            z=copie_stop(S,t,[(1,101.1,98.9,100)])
            self.assertGreater(z["stop_la_aceeasi_marime"],0)
            self.assertAlmostEqual(z["B"]-z["A"],z["marime"]+z["stop_la_aceeasi_marime"])
            w=copie_stop(S,t,[(1,102,98,100)])
            self.assertLess(w["stop_la_aceeasi_marime"],0)

if __name__=="__main__":
    unittest.main(verbosity=2)
