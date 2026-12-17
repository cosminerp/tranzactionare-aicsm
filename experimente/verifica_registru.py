"""Verificare numai în citire și reconstituire independentă pe deciziile deja fixate."""
import json
import hashlib
import sqlite3
import collections
import statistics
from experimente.replay_m32 import ROOT,piata,T0,TEST,H,END,UNIT,CAP
from pariuai.cercetare_m32 import sha, Semnal, cod, rezolva
from pariuai.tranzactionabil_m31 import urmareste,SCHEMA_EXECUTIE


def verifica():
    out=ROOT/"rapoarte"/"E1"
    fis=out/"registru_sintetic.sqlite"
    r=json.loads((out/"rezultat.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(fis.read_bytes()).hexdigest()==r["sha256"]["rapoarte/E1/registru_sintetic.sqlite"]
    db=sqlite3.connect(fis.as_uri()+"?mode=ro&immutable=1",uri=True)
    ref=sqlite3.connect(":memory:")
    ref.executescript(SCHEMA_EXECUTIE)
    ref.row_factory=sqlite3.Row
    con=collections.Counter()
    probs=[];ev=[];net=[];valide=[];lots={};quotes={};candidati=[]
    _,cale=piata()
    for raw,digest,brut,vazut in db.execute("""SELECT d.continut,d.sha,r.continut,r.vazut FROM
            decizii32 d JOIN rezultate32 r USING(sha) ORDER BY d.moment,d.instrument"""):
        d=json.loads(raw)
        assert sha(d)==digest
        s=Semnal(**d["semnal"])
        x=d["analiza"]
        res=json.loads(brut)
        path=cale(s)
        assert cod(rezolva(s,path))==brut and vazut>=res["iesire"]
        assert s.receptie<=x["emis"]<path[0]["ts"]
        assert x["model"]==r["meta"]["amprenta"]
        con[x["motiv"]]+=1
        if x["vechi"]:
            probs.append(x["p_calibrata"])
            ev.append(x["valoare_neta_pb"])
            net.append(res["net_pb"])
            candidati.append((s.instrument,s.moment,x["p_calibrata"],x["valoare_neta_pb"]))
        # Aplică adaptorul M31 fără stop, pe aceleași două cotații.
        lots.setdefault(s.moment,{})[s.instrument]=dict(sens=s.sens if x["vechi"] else 0,
            sus=s.p if s.sens>0 else 0.,jos=s.p if s.sens<0 else 0.,neutru=1-s.p,brut=s.brut_pb)
        for q in (path[0],path[-1]):
            quotes.setdefault(q["ts"],{})[s.instrument]=dict(id=s.instrument,tip="Derivate",activ=True,**q)
        if x["vechi"]:
            a,b=path[0],path[-1]
            sens=s.sens
            px0=a["ask" if sens>0 else "bid"]
            px1=b["bid" if sens>0 else "ask"]
            valide.append((s.instrument,s.moment,(px1-px0)*sens/px0*1e4-20))
    assert sum(con.values())==r["meta"]["decizii"]
    for t in range(TEST,END+7*H,H):
        ses=lots.get(t,{})
        urmareste(ref,dict(ora=t,estimari=ses),list(quotes.get(t+3,{}).values()),t+3)
    r31={(k,t):net for k,t,net in ref.execute("""SELECT id,ora,CASE sens WHEN 1 THEN lung ELSE scurt END
          FROM proba_6h WHERE sens!=0 AND stare='inchis'""")}
    erreurs=sum(abs(val-r31[k,t])>1e-8 for k,t,val in valide)
    assert len(r31)==len(valide) and erreurs==0
    ref.close()
    db.close()
    zz=r["total"]["conturi"]["M31"]
    assert abs(sum(net)*UNIT/1e4-zz["net"])<1e-6
    return dict(motive=dict(con),eligibile_M31=len(ev),prob_min=min(probs),prob_max=max(probs),
        ev_min=min(ev),ev_max=max(ev),ev_pozitive=sum(x>0 for x in ev),p_peste_jumatate=sum(p>.5 for p in probs),
        brier=sum((p-int(y>0))**2 for p,y in zip(probs,net))/len(probs),
        verificari_adaptor_M31=len(valide),erori_adaptor_M31=erreurs,
        M31_termen_fara_stop_rezerva_20=sum(r31.values())*UNIT/1e4,
        media_p=statistics.mean(probs),rata_efectiva=zz["rata"],medie_ev=statistics.mean(ev),
        medie_net=statistics.mean(net),
        costuri_usd=zz["cost"],brut_inainte_de_costuri_usd=zz["net"]+zz["cost"],
        cel_mai_bun_scor=max(candidati,key=lambda x:x[3]))


if __name__=="__main__":
    rez=verifica()
    print(rez)
    (ROOT/"rapoarte"/"diagnostic.json").write_text(cod(rez),encoding="utf-8")
