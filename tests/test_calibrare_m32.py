"""Calibrare după costuri. Fără acces la datele instalate."""
import sys
import sqlite3
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pariuai.calibrare_m32 import masoara,H,din_registru
def exemplu(h,r=-1,pb=10):
    return (h*H+1,(h+6)*H+1,pb,r,100)
lot=[exemplu(h) for h in range(10,18)]
assert masoara(lot,23*H)['corectie_pb'] is None
init=masoara(lot,24*H)
assert init['corectie_pb']==-44 and init['examene']==0
assert masoara(lot+[exemplu(10)]*50,24*H)['corectie_pb']==-44
assert masoara(lot+[exemplu(20,50)],24*H)==init
assert masoara(lot+[exemplu(25)],32*H)['examene']==1
assert masoara(lot+[exemplu(25)],32*H)['ajustat_pb']==66
assert masoara(lot+[exemplu(25)],32*H)['pierderi_evitate']==1
assert masoara(lot+[exemplu(25,2)],32*H)['castiguri_omise']==1
assert masoara(lot+[exemplu(25,2)],32*H)['net_pas']==0.
assert masoara(lot,100*H)['corectie_pb'] is None
assert masoara([exemplu(h,100.) for h in range(10,18)],24*H)['corectie_pb']==0
assert masoara([exemplu(h,-90.) for h in range(10,40)],47*H)['corectie_pb']==-50
assert masoara(lot+[(0,1,1,1,1),(1,3,None,1,1),(3,4,0,1,0)],24*H)==init
# La intrarea 25, două rezultate încă necunoscute nu pot schimba ajustarea.
late=[(12*H+1,26*H,10,20,100),(16*H+1,27*H,10,20,100)]
assert masoara(lot+late+[exemplu(25)],32*H)['ajustat_pb']==66
db=sqlite3.connect(':memory:')
db.executescript("""
CREATE TABLE trades(id,mode,side,entry_ts,exit_ts);
CREATE TABLE m23_enet(trade_id,sens,ts,tip,e_net);
CREATE TABLE jurnal_contabil(trade_id,mod,tip,suma_usd,ts);
CREATE TABLE executii(trade_id,mod,faza,cantitate,pret_executie);
INSERT INTO trades VALUES (1,'simulare','short',4000,800000);
INSERT INTO m23_enet VALUES(1,-1,4020,'avantaj',10);
INSERT INTO executii VALUES(1,'simulare','intrare',1,100);
INSERT INTO jurnal_contabil VALUES (1,'simulare','comision_intrare',-.05,4020);
INSERT INTO jurnal_contabil VALUES (1,'simulare','pnl_realizat',1,800100);
INSERT INTO jurnal_contabil VALUES (1,'simulare','comision_iesire',-.05,800110);
""")
assert din_registru(db,800100)['short']['cazuri']==0
d=din_registru(db,900000)
assert d['long']['cazuri']==0 and abs(d['short']['net']-.9)<1e-8
db.execute("UPDATE m23_enet SET ts=700000")
assert din_registru(db,900000)['short']['cazuri']==0
db.close()
print('OK cronologie, întârzierea etichetelor, aceeași oră, costuri, închideri incomplete și limite')
