import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pariuai import contabilitate, store, portofoliu_m15, experiment_scenarii
from pariuai import control_m24 as c
from pariuai.company import coordinator, academy

T=20525*c.ZI
H=c.H

class TestControl(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.con=sqlite3.connect(self.root/"src.db")
        self.addCleanup(self.con.close)
        for sql in (store.SCHEMA,portofoliu_m15.SCHEMA,academy.SCHEMA,coordinator.SCHEMA,
                    experiment_scenarii.SCHEMA_SCENARII,*contabilitate.SCHEMA):
            self.con.executescript(sql)
        self.q=self.con.execute
    def cas(self,net=-100):
        x={"pstres":.8,"voturi":{"R01":{"ABC":1},"R02":{"ABC":1}},"pl":{"ABC":.8},"ps":{},"cost":{},"fund":{}}
        l=coordinator.decide_ctl(x)[0]
        f=coordinator.decide_ctl(x,fara="R08")[0]
        self.assertAlmostEqual(l[0]["w_cio"],.05)
        self.assertAlmostEqual(f[0]["w_cio"],.10)
        l[0]["w_cro"]=0
        self.q("INSERT INTO acad_roluri VALUES('A-R08','A','R08','Regim','regim',?)",(T,))
        self.q("""INSERT INTO acad_decizii (ts,desk,model,h,stare,provenienta,emis_la,actualizat_la,pozitii,surse)
                     VALUES(?,'A','coord-ctl-1',6,'complete','replay',?,?,?,?)""",
               (T,T,T+7*H,json.dumps(l),json.dumps({"folosite":{"R08":"ctl"}})))
        self.q("INSERT INTO acad_decizii_fara VALUES(?,'A','coord-ctl-1','R08',0,'LONG',?,NULL)",(T,json.dumps(f)))
        self.q("INSERT INTO lab_scenarii(ts,symbol,h,net_long_pb,net_short_pb) VALUES(?,'ABC',6,?,?)",(T,net,-net))
    def agent(self):
        return c.roluri(self.con,T,T+8*H)["agenti"]["A-R08"]
    def test_schimbare_omisa_R08(self):
        self.cas()
        s=self.agent()["serii"]["replay / ctl"]
        self.assertEqual(s["schimbari_omise"],1)
        self.assertAlmostEqual(s["delta_usd"],.5)
        self.assertAlmostEqual(s["cu_usd"],-.5)
    def test_R08_poate_dauna(self):
        self.cas(100)
        self.assertAlmostEqual(self.agent()["serii"]["replay / ctl"]["delta_usd"],-.5)
    def test_fara_eticheta(self):
        self.cas()
        self.q("DELETE FROM lab_scenarii")
        self.assertIsNone(self.agent()["serii"]["replay / ctl"]["delta_usd"])
    def test_rol_inactiv(self):
        self.cas()
        self.q("UPDATE acad_decizii SET surse='{}'")
        self.assertEqual(self.agent()["serii"],{})
    def test_fotografie_unica(self):
        self.cas()
        self.con.commit()
        for ok in (True,False):
            self.assertEqual(c.actualizeaza(self.root/"src.db",self.root/"m24",lambda:T+8*H),ok)
        d=json.loads((self.root/"m24/control.json").read_text(encoding="utf-8"))
        self.assertEqual(d["roluri"]["cu_perechi"],1)
        self.assertEqual(d["m15"]["episoade"],[])
    def episod(self,i,r,delta=0):
        s=T+i*H+delta
        self.q("INSERT INTO trades(id,symbol,side,entry_ts,exit_ts,reason,stop,exit,mode) VALUES(?,'X','long',?,?,?,12,11,'simulare')",(i,s,T+(i+1)*H-1000,r))
        self.q("""INSERT INTO m15_intentii(cheie,ts,simbol,bara_ts,sens,tip,stare,trade_id)
            VALUES(?,?,'X',?,1,'explorare','executat',?)""",(str(i),s,s-2*H,i))
        for k,v in (('comision_intrare',-.2),('comision_iesire',-.1),('pnl_realizat',1.),('pnl_realizat',-.4)):
            self.q("INSERT INTO jurnal_contabil (ts,mod,tip,suma_usd,trade_id) VALUES(?,'simulare',?,?,?)",(s,k,v,i))
    def test_stop_nu_e_expirare(self):
        self.episod(1,"stop-loss")
        self.episod(2,"timp expirat")
        self.episod(3,"stop de protecție a profitului")
        self.episod(4,"stop-loss")
        d=c.episoade(self.con,T,T+6*H)
        self.assertEqual([x['dupa'] for x in d['episoade']],['fara_reintrare_60s','stop_pierdere','expirare','stop_protectie'])
        self.assertEqual(d['episoade'][0]["traiectorie_stop"],"necunoscută")
        self.assertFalse(d['episoade'][1]["bara_dupa_stop"])
        self.assertAlmostEqual(d["episoade"][0]["net_usd"],.3)
        self.assertEqual(list(d["fluxuri_zilnice_cont_simulare"].values())[0]["pnl_realizat"],2.4)
    def test_fereastra_si_registru(self):
        self.episod(1,"stop-loss")
        self.episod(2,"timp expirat",59000)
        self.episod(3,"stop-loss",59001)
        self.q("INSERT INTO jurnal_contabil(ts,mod,tip,suma_usd,trade_id,nota) VALUES(?,'simulare','pnl_realizat',1,2,'M23 compensare')",(T+2*H,))
        d=c.episoade(self.con,T+2*H,T+5*H)
        self.assertEqual([x["dupa"] for x in d["episoade"]],["stop_pierdere","fara_reintrare_60s"])
        self.assertIsNone(d["episoade"][0]["net_usd"])
    def test_compensare_sigura(self):
        d=dict(motiv="timp expirat",stop=False,confirmat=True,aceeasi_cotatie=True,risc_ok=True,
               avantaj_pb=4.,vechi=-8,nou=-5,varsta_ms=6*H,extensie_ms=6*H,limita_ms=12*H)
        self.assertEqual(c.compensare(**d)["delta"],3)
        self.assertEqual(c.compensare(**dict(d,nou=-10))["delta"],-2)
        for k,v in (("stop",True),("confirmat",False),("aceeasi_cotatie",False),("risc_ok",False),
                    ("avantaj_pb",None),("avantaj_pb",0.),("nou",5),("varsta_ms",7*H),("motiv","stop-loss")):
            self.assertEqual(c.compensare(**dict(d,**{k:v}))["comun"],0)
if __name__=="__main__":
    unittest.main(verbosity=2)
