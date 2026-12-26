"""Probe locale pentru auditul Pascal. Folosește numai directoare temporare."""
import tempfile, json, math, sys, os, time, itertools
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import run
from pariuai.dirijor.elev import Elev, ZI, potrivire, dreptate
from pariuai.dirijor.baza import Baza
from pariuai.dirijor.unelte import citeste_json
from pariuai.curajos.registru import Registru
def verdict():
    # 5 lecții, fiecare cu 30 de note. Elevul copiază semnul ultimelor 24 h.
    # Profesorul coincide în 72%, rezultatul viitor coincide în 50%.
    with tempfile.TemporaryDirectory() as td:
        B=Baza(td)
        e=Elev(B,td)
        t=1798510000
        with B:
            for i in range(150):
                v=2 if i%2 else -2
                n=v if i%20<14 else -v
                B.pune("INSERT INTO elev_note(t,piata,nota,spus,x,pret,misca,dupa_24h) VALUES(?,?,?,?,?,100,1,?)",t-(15-i//30)*ZI,'PF_M%dUSD'%(i%30),n,v,json.dumps([0,v/2]+[0]*20),1 if (i%4)<2 else -1)
        L=B.randuri("SELECT * FROM elev_note")
        print('24h',potrivire(L),dreptate(L,'spus'),e.treapta(t)[0])
        assert e.treapta(t)[0]==3
        # Primele 38 au același sens, unul opus se termină la orizont.
        # Ultimul oprește elevul dar nu atinge imediat ținta martorului.
        for i in range(40):
            a=t-(40-i)*18000-(ZI if i==0 else 0)
            pf='PF_M%dUSD'%i
            B.pune("INSERT INTO elev_hartie(t,piata,sens,usd,pret,stop_pct,tinta_pct,pana,cost_pct,nota,martor) VALUES(?,?,1,1500,100,1,1.5,?,0.1,2,?)",a,pf,a+ZI,-1 if i in (0,39) else 1)
            p=100.9 if i==0 else 101.7 if i<=19 else 98.6 if i<39 else 99
            e._pe_hartie({pf:p},a+(ZI if i==0 else 60))
        print('39 perechi + martor deschis',e.hartia(t),e.treapta(t)[0])
        e._pe_hartie({'PF_M39USD':98.4},t+60)
        print('40 perechi',e.hartia(t+60),e.treapta(t+60)[0])
        B.inchide()
def nul():
    # Calcul exact pentru o singură examinare eligibilă la 40 de tranzacții.
    # La prima citire, mișcare de +/-2%, ambii ating o barieră, stop 0,8% și țintă 1,2%.
    # Direcții simetrice independente ale elevului și martorului, condiționat de treapta anterioară.
    n=40
    for pb in (10,15,20):
        prob=sum(math.comb(n,w)*math.comb(n,m) for w in range(n+1) for m in range(w) if 200*(2*w-n)>pb*n)/4**n
        print('cost pb',pb,'p treapta 4',prob)
def restart():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        g=d/'pariuai'/'geometrie'
        g.mkdir(parents=True)
        py=g/'lucru.py'
        npz=g/'model.npz'
        py.write_text('v=1');npz.write_bytes(b'v1')
        with patch.multiple(run,ROOT=d,VERS=d/'.versiuni',DATA=d/'date'):
            sv=run.Supervisor(8765,False)
            h=run.code_hash()
            sv.backup('buna')
            npz.write_bytes(b'v2')
            print('Doar NPZ schimbat, aceeași amprentă',h==run.code_hash())
            py.write_text('v=2')
            sv.restore('buna')
            print('Restaurare mixtă',py.read_text(),npz.read_bytes())
            sv.state.update(versiune_buna='buna',cod=h,proba_pana_la=time.time()+300)
            sv._save()
            py.write_text('v=2')
            sv=run.Supervisor(8765,False)
            class Sfarsit(Exception):pass
            class Copil:
                def poll(self):return 1
            def pornire(*args):sv.child=Copil()
            with patch.object(sv,'start_child',side_effect=pornire),patch.object(sv,'stop_child'),patch.object(run.time,'sleep',side_effect=[None,Sfarsit()]),patch.dict(os.environ,{'EWT_SIMULARE':'1'}):
                try:sv.loop()
                except Sfarsit:pass
            print('După repornire în probă și cădere',py.read_text(),sv.state['versiune_buna'])
            assert py.read_text()=='v=2'
def scriere():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td); r=Registru(d); f=d/'stare.json'
        f.write_text('{"scris_la": 12}')
        with patch("pariuai.curajos.registru.os.replace",side_effect=PermissionError),patch("pariuai.curajos.registru.time.sleep"):
            erori=[]
            r._fisierele({'stare.json':'{"scris_la": 13}'},erori)
            print('Stare citită după refuz de scriere',citeste_json(f),'erori',erori)
        f.write_text('{"scris_la":')
        print('Citire JSON incomplet',citeste_json(f))
        r.inchide()
if __name__=="__main__":
    verdict();nul();restart();scriere()
