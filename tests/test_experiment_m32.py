"""Teste de metodă, independente de cotațiile unei burse."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
import json
import sqlite3
import math
from dataclasses import replace
from pariuai.cercetare_m32 import (
    H, Umbra, ajusteaza, calibrare, decide, rezolva, Semnal, reconciliere_jurnal, cod, sha)
from experimente.replay_m32 import filtru, T0, TEST, END, piata, independent, ROOT, balanta, UNIT


def refuza(f, tip=ValueError):
    try:
        f()
    except tip:
        return
    raise AssertionError("lipsă blocaj")


def s0(i=0, sens=1):
    return Semnal(T0,"PF_SIM%02dUSD"%i,T0+1,sens,.65,80*sens,25.,5.,1.08,150.,
                  (("directie",.65),("lichiditate",5)),True)


def test_timp():
    s=s0()
    ac=T0+20*H
    viitor=replace(s,moment=ac-7*H,receptie=ac-7*H+2)
    vechi=[(s,30.,T0+7*H+2)]
    def f(y):
        lot=vechi+[(viitor,y,ac),(s,y,ac+1000),(s,y,T0+H)]
        m=ajusteaza(lot,ac)
        c=calibrare(m,lot,ac)
        return m,c,decide(m,c,s)
    assert f(-1e9)==f(1e9) and f(50)[0]["total"][0]==1
    assert not decide(ajusteaza([(s,-5,T0+8*H)],ac),{},s)["ales"]
    assert not decide({}, {},s)["ales"]
    assert not decide(f(50)[0],{},replace(s,veto="risc"))["ales"]
    refuza(lambda:replace(s,orizont="M26_1h"))
    refuza(lambda:replace(s,p=float("nan")))


def test_umbra():
    db=sqlite3.connect(":memory:")
    u=Umbra(db)
    s=s0()
    ids=u.emite([s,replace(s0(1),vechi=False)],T0+3)
    assert Umbra(db).emite([s,replace(s0(1),vechi=False)],T0+10)==ids
    assert u.acoperire(T0+10)["pana_la_termen_s"]==7*H-10
    refuza(lambda:u.emite([s,s],T0+3))
    refuza(lambda:u.emite([replace(s,p=.7),replace(s0(1),vechi=False)],T0+3))
    refuza(lambda:u.emite([s],T0+H))
    for op in ("DELETE FROM decizii32","UPDATE decizii32 SET continut='x'",
               "INSERT OR REPLACE INTO decizii32 SELECT * FROM decizii32 LIMIT 1"):
        refuza(lambda:db.execute(op),sqlite3.IntegrityError)
    m=T0+7*H+5
    lot=[(ids[0],m,dict(net_pb=45)),(ids[1],m,dict(net_pb=-3))]
    refuza(lambda:u.actualizeaza(lot,m-1))
    refuza(lambda:u.actualizeaza([(ids[0],m-6,dict(net_pb=7))],m))
    refuza(lambda:u.actualizeaza([(ids[0],m,dict(net_pb=7,iesire=m+3))],m))
    b=Umbra(db,versiune="alta")
    assert b.acoperire(m)["total"]==0
    refuza(lambda:b.actualizeaza(lot,m+1))
    assert not u.actualizeaza(lot,m+1)
    assert u.actualizeaza([],m+8*24*H)
    assert u.model["total"][0]==2 and u.acoperire(m+8*24*H)["etichete"]==2
    assert not u.actualizeaza(lot,m+8*24*H+1)
    assert Umbra(db).versiune==u.versiune
    refuza(lambda:u.actualizeaza([(ids[1],m,dict(net_pb=12))],m+1))
    assert Umbra(db,cohorta="impusa").acoperire(m)["total"]==0
    db.close()


def test_executie():
    moment,path=piata()
    s=moment(0)[0]
    quotes=path(s)
    for sens in (1,-1):
        a=replace(s,sens=sens)
        r=rezolva(a,quotes)
        assert abs(r["brut_pb"]-r["cost_pb"]-r["net_pb"])<1e-8
        assert abs(r["net_pb"]-independent(a,quotes,120))<1e-8
        for bad in (None,dict(quotes[1],ordre="?",ordine_incerta=True),
                    dict(quotes[1],finantare_pb=None),dict(quotes[1],ts=T0+6*H),
                    dict(quotes[1],lichiditate=10),dict(quotes[1],ask=0)):
            qs=quotes[:1]+[bad]+quotes[2:]
            assert rezolva(a,qs)["net_pb"] is None and independent(a,qs,120) is None
    assert rezolva(replace(s,sens=0,vechi=False),quotes)["net_pb"] is None
    ops=[dict(id=i,tip=k,suma_usd=v) for i,(k,v) in enumerate((
        ("pnl_realizat",10),("comision_intrare",-1),("comision_iesire",-2),
        ("finantare",.25),("spread",-10),("alunecare",-5)))]
    assert reconciliere_jurnal(ops)["net_usd"]==7.25
    assert reconciliere_jurnal(ops[:2]) is None
    refuza(lambda:reconciliere_jurnal(ops+ops))


def test_control_activ():
    # Positiv construit intenționat, pentru a testa ramura de acceptare, fără valoare ca prognoză.
    lot=[replace(s0(i,(-1)**i),spread_pb=4 if i<4 else 13) for i in range(12)]
    date=[(s,75 if s.spread_pb<9 else -50,T0+8*H) for _ in range(20) for s in lot]
    m=ajusteaza(date,T0+10*H)
    lot_test=[replace(s,moment=TEST,receptie=TEST+1) for s in lot]
    p,_=filtru(lot_test,m,{})
    assert p["M32"]==set(s.instrument for s in lot_test[:4])
    assert p["M32"]==p["Marime"]==p["Iesire"]
    for k in ("Aleator","Refuz"):
        for side in (-1,1):
            assert sum(s.sens==side and s.instrument in p[k] for s in lot_test)==2
    assert p==filtru(lot_test,m,{})[0]
    rows=[]
    for s in lot_test:
        # La T+2h mișcarea de 1% atinge doar pragul de 90 pb.
        px=[100,100-s.sens,100,100,100,100,100+s.sens]
        chemin=[dict(ts=TEST+(j+1)*H+3,bid=x,ask=x,finantare_pb=0,lichiditate=120)
                for j,x in enumerate(px)]
        rows.append(dict(t=TEST,i=s.instrument,sens=s.sens,accept=[k for k in p if s.instrument in p[k]],
                         res=rezolva(s,chemin),alt=rezolva(s,chemin,90)))
    def sim(k):
        return balanta(rows,k,TEST,TEST+24*H)[0]
    assert sim("M32")["n"]==4 and sim("M32")["net"]>0 and sim("Iesire")["net"]<0
    assert sim("M32")["net"]==2*sim("Marime")["net"]
    assert sim("M32")["exp_max"]==4*UNIT
    assert sim("Numerar")["net"]==0
    print("Control artificial cu semnal construit, fără validitate economică",len(p["M32"]),sim("M32")["net"])


if __name__=="__main__":
    for f in (test_timp,test_umbra,test_executie,test_control_activ):
        f()
        print(f.__name__,"OK")
