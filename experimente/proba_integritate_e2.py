"""Reexecută numai funcția de decizie a supraveghetorului. Niciun proces nu e pornit sau oprit."""
import json
import tempfile
from pathlib import Path
from pariuai.integritate_m32 import Integritate
from experimente.replay_e2 import OUT,scrie


def verifica():
    randuri=[json.loads(l) for l in (OUT/"dupa_primul_update.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    with tempfile.TemporaryDirectory() as loc:
        p=Path(loc)
        def nou():
            return Integritate(p,p,8765)
        inceput=randuri[0]["control"]["ts"]-1
        g=nou()
        decizii=[]
        for r in randuri:
            t=r["ts"]
            d=dict(ts=t,mod="simulare",control=r["control"],fluxuri=dict(etapa=r["etapa"]))
            decizii.append(g.proba(d,t,inceput))
        assert not any(d["reporneste"] for d in decizii)
        # Un avertisment de arhivare nu înseamnă că bucla s-a oprit.
        separate=[bool(r["control"].get("eroare_masurare")) for r in randuri]
        assert all(v["stare"]==("arhivare întârziată" if ar else "activ")
                   for ar,v in zip(separate,decizii))
        grupuri=sum(x and (i==0 or not separate[i-1]) for i,x in enumerate(separate))
        assert not separate[-1]
        r=randuri[-1]
        ultim=r["control"]["ts"]
        def blocaj(guard,mod="simulare",vechi=False,pornit=inceput):
            z=[]
            for delta in range(0,211,15):
                t=ultim+delta
                d=dict(ts=ultim if vechi else t,mod=mod,control=r["control"])
                v=guard.proba(d,t,pornit)
                z.append((delta,v["stare"],v["reporneste"]))
                if v["reporneste"]:
                    break
            return z
        pozit=blocaj(g)
        assert pozit[-1]==(90,"blocat",True)
        assert pozit[1][1]=="întârziere"
        negativ={"mod_real":blocaj(nou(),"real"),"date_vechi":blocaj(nou(),vechi=True)}
        for stare,rep,baza in (("limita_ora",[ultim-1200,ultim-900],"ok"),
                               ("pauza",[ultim-100],"ok"),("integritate",[],"anomalie")):
            g=nou()
            g.reporniri=rep
            g.baza=baza
            negativ[stare]=blocaj(g)
        assert all(not x[2] for v in negativ.values() for x in v)
        assert blocaj(nou(),pornit=ultim)[-1]==(150,"blocat",True)
        g=nou()
        assert g.proba({},ultim,inceput)["stare"]=="semnal neverificat"
        # Un progres verificabil între două întârzieri întrerupe șirul de blocaje.
        for i in range(10):
            t=ultim+i*15
            control=dict(ts=t-100 if i%2 else t,cicluri=i+1,p95_s=2.)
            assert not g.proba(dict(ts=t,mod="simulare",control=control),t,inceput)["reporneste"]
        res=dict(probe_inregistrate=len(decizii),blocaje_in_inregistrare=sum(x["stare"]=="blocat" for x in decizii),
            probe_cu_eroare_arhivare=sum(separate),episoade_arhivare=grupuri,arhivare_finala="ok",
            scenariu_artificial=pozit,interdictii_verificate=list(negativ),procese_repornite_in_test=0,
            observatie="Reexecutarea deciziei pe probele salvate izolează logica de declanșare. Nu estimează fiabilitatea pe termen lung.")
        scrie(OUT/"control_reexecutat.json",res)
        print(res)


if __name__=="__main__":
    verifica()
