"""Trecere prospectivă simulată pe altă sămânță. Nu intră în rezultatele E1."""
import sqlite3
import time
import json
from experimente.incremental_m32 import Flux
from pariuai.cercetare_m32 import Semnal, ajusteaza, calibrare
import tempfile
from contextlib import ExitStack
from pathlib import Path
from experimente.replay_m32 import piata,T0,SEED,ROOT
from pariuai.cercetare_m32 import H, Umbra, cod, rezolva


def ruleaza():
    inceput=time.perf_counter()
    controale=0
    moment,cale=piata(SEED+1)
    coada={}
    with tempfile.TemporaryDirectory() as d, ExitStack() as stack:
        path=Path(d)/"experiment.sqlite"
        db=sqlite3.connect(path)
        stack.callback(db.close)
        u=Flux(db,versiune="TEST-FLUX")
        for i in range(24*10+7):
            t=T0+i*H
            if i==200:
                db.close()
                db=sqlite3.connect(path)
                stack.callback(db.close)
                u=Flux(db,versiune="TEST-FLUX")
            if i in coada:
                lot=[(h,t+3,rezolva(s,cale(s))) for h,s in coada.pop(i)]
                u.actualizeaza(lot,t+4)
            if i in (176,199,201,246):
                date=[(Semnal(**json.loads(raw)["semnal"]),json.loads(rez)["net_pb"],v)
                      for raw,rez,v in db.execute("""SELECT d.continut,r.continut,r.vazut FROM
                            decizii32 d JOIN rezultate32 r USING(sha) ORDER BY d.moment,d.instrument""")]
                sep=t+4-7*24*H
                m=ajusteaza(date,sep)
                cal=calibrare(m,(x for x in date if x[0].moment>=sep),t+4)
                assert cod([m,cal])==cod([u.model,u.cal]), (i,cal,u.cal,[(k,m[k],u.model.get(k)) for k in m if cod(m[k])!=cod(u.model.get(k))][:2])
                controale+=1
            if i<240:
                etape=moment(i)
                ids=u.emite(etape,t+5)
                coada[i+7]=list(zip(ids,etape))
            if i==239:
                pendant=u.acoperire(t+5)
        fin=u.acoperire(t+5)
        assert not coada and fin["total"]==fin["etichete"]==2880 and pendant["asteapta"]==84
        versions=db.execute("SELECT COUNT(*) FROM invatare32").fetchone()[0]
        assert versions>0
        assert db.execute("""SELECT COUNT(*) FROM decizii32 d JOIN invatare32 a USING(versiune)
                              WHERE a.pana>=json_extract(d.continut,'$.analiza.emis')""").fetchone()[0]==0
        r=dict(provenienta="test de flux artificial distinct, ceas simulat",actualizari=versions,
               dupa_240_ore=pendant,dupa_ultimul_lot=fin,termen_s=7*H+3,reporniri=1,prospectiv_real=False,
               verificari_integrale=controale,secunde_cu_verificari=time.perf_counter()-inceput)
        db.close()
        return r


if __name__=="__main__":
    r=ruleaza()
    print(r)
    (ROOT/"rapoarte"/"flux_rapid.json").write_text(cod(r),encoding="utf-8")
