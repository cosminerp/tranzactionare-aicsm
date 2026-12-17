"""Trecere prospectivă simulată pe altă sămânță. Nu intră în rezultatele E1."""
import sqlite3
import tempfile
from pathlib import Path
from experimente.replay_m32 import piata,T0,SEED,ROOT
from pariuai.cercetare_m32 import H, Umbra, cod, rezolva


def ruleaza():
    moment,cale=piata(SEED+1)
    coada={}
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"experiment.sqlite"
        db=sqlite3.connect(path)
        u=Umbra(db,versiune="TEST-FLUX")
        for i in range(24*10+7):
            t=T0+i*H
            if i==200:
                db.close()
                db=sqlite3.connect(path)
                u=Umbra(db,versiune="TEST-FLUX")
            if i in coada:
                lot=[(h,t+3,rezolva(s,cale(s))) for h,s in coada.pop(i)]
                u.actualizeaza(lot,t+4)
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
               dupa_240_ore=pendant,dupa_ultimul_lot=fin,termen_s=7*H+3,reporniri=1,prospectiv_real=False)
        db.close()
        return r


if __name__=="__main__":
    r=ruleaza()
    print(r)
    (ROOT/"rapoarte"/"flux.json").write_text(cod(r),encoding="utf-8")
