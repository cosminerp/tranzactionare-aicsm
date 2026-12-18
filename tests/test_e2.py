"""Testele E2 nu deschid servicii și nu consultă instalația."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
import math
import tempfile
import time
import numpy as np
from pariuai.ritm_e2 import Cercetator, extrage, decontare
from pariuai.filtru_e2 import H,semnal,lichidare,cost_anticipat,clasare,invata
from pariuai.tranzactionabil_m31 import esantioane


def test_cost():
    cote=[(100+i,100.1+i) for i in range(7)]
    for s in (-1,1):
        v=lichidare(s,cote,[.0001]*6)
        k=v["ore"]
        x=(100.1 if s>0 else 100)*(1+.0003*s)
        q=90/x
        vente=(cote[k][0] if s>0 else cote[k][1])*(1-.0003*s)
        total=(vente-x)*s*q-(x+vente)*.0005*q
        total-=s*sum((b+a)/2*.0001*q for b,a in cote[1:k+1])
        assert abs(total-v["net"]*90/1e4)<1e-8
        assert v["stop"]==(s<0)
    assert lichidare(1,cote,[math.nan]*6) is None
    assert lichidare(1,cote[:-1]+[(2.,1.)],[0]*6) is None
    assert cost_anticipat(-1,15,17,1)==31


def test_cauzal():
    t=20000*86400
    cl={t-j*H:100+j*.1 for j in range(1,151)}
    q={a:(b-.01,b+.01) for a,b in cl.items()}
    f={a:.0001 for a in cl}
    v=semnal(t,"BTC",1,.53,50,cl,q,f)
    for k in range(20):
        cl[t+k*H]=1000.
        q[t+k*H]=(1.,5000.)
        f[t+k*H]=100.
    assert np.array_equal(v["x"],semnal(t,"BTC",1,.53,50,cl,q,f)["x"])
    ist={f"PF_{i}USD":cl.copy() for i in range(6)}
    a=esantioane(ist,t+12*H)
    for h in ist.values():
        for k in range(20):
            h[t+k*H]=.002
    b=esantioane(ist,t+12*H)
    assert np.array_equal(a[2][a[0]<=t],b[2][b[0]<=t])
    # Testul nu depinde de exportul sau de rezultatele unei instalații.
    rng=np.random.default_rng(321217)
    exemple=[dict(x=v["x"]+rng.normal(size=v["x"].shape),
                   r=dict(brut=i%90-35,net=i%90-51)) for i in range(250)]
    model=invata(exemple[:200],exemple[200:])
    aa=clasare([v],model)
    assert len(aa["M31"])==1
    assert len(aa["E2"])==int(v["net_est"]>0)


def test_online():
    t0=30000000*60
    def lot(i,n):
        t=t0+60*i+3
        def tick(k):
            p=100*math.exp(.004*math.sin(.19*i+k))
            return {"bid":p-.01,"ask":p+.01,"ts":t-1,"funding":.00001,"vol24":12000000}
        return {f"M{k}/USD:USD":tick(k) for k in range(n)},t
    assert not extrage(lot(0,5)[0],t0+100)
    with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
        u,v=Cercetator(a),Cercetator(b)
        for i in range(70):
            if i==33:
                v=Cercetator(b)
            c,t=lot(i,8)
            assert u.pas(c,t)==v.pas(c,t)
            assert u.pas(c,t+1)==v.rez
            if i==6:
                assert u.stari["5"]["n"]==0
            if i==7:
                assert u.stari["5"]["n"]==8 and u.stari["15"]["n"]==0
        assert u.stari["60"]["n"]==8*8
        assert u.stari["5"]["n"]==63*8
        c,t=lot(71,8)
        u.pas(c,t)
        assert u.stari["5"]["fara_finantare"]>0
        assert u.rez["ordine"]==0
        # Un minut lipsă și un index vechi nu pot pierde ultimul lot complet.
        (u.dir/"ultim.json").write_text('{"minut":0}',encoding="utf-8")
        (u.dir/"incomplet.tmp").write_bytes(b"partial")
        nou=Cercetator(a)
        assert nou.ultim==u.ultim and nou.stari==u.stari
        v.pas(*lot(71,8))
        assert nou.pas(*lot(72,8))==v.pas(*lot(72,8))
        try:
            u.pas(*lot(72,8))
        except ValueError as exc:
            assert "deja salvat" in str(exc)
        else:
            raise AssertionError("al doilea scriitor a modificat lotul")
    with tempfile.TemporaryDirectory() as a:
        u=Cercetator(a)
        start=time.perf_counter()
        for i in range(85):
            u.pas(*lot(i,195))
        duree=time.perf_counter()-start
        st={k:dict(n=w["n"],runde=w["runde"],selectii=w["selectii"]) for k,w in u.stari.items()}
        assert st["5"]["n"]==78*195 and st["60"]["n"]==23*195
        assert len(u.hist)<=61
        print("Probă cu ceas sintetic",round(duree,2),"s",st,"ordine",u.rez["ordine"])


if __name__=="__main__":
    test_cost()
    test_cauzal()
    test_online()
    print("OK • cost independent LONG/SHORT, fără date viitoare, maturizare, reluare, 195 fluxuri")
