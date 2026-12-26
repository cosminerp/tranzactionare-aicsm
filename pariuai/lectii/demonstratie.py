"""Simulare artificială, reproductibilă. Nu citește nicio bază a utilizatorului."""
import math
import tempfile
from pathlib import Path
import numpy as np
from ..atelier import panou as P
from .istoric import analiza
from .motor import Motor, M, cod
from .serviciu import stare, pagina, scrie, Resurse

def ruleaza(iesire):
    iesire=Path(iesire)
    iesire.mkdir(parents=True,exist_ok=True)
    res=Resurse()
    rng=np.random.default_rng(20261227)
    n=200
    nume=[f"TEST_{i+1:03}" for i in range(n)]
    preturi=np.full(n,100.)
    inceput=1_780_272_000_000
    with tempfile.TemporaryDirectory() as tmp:
        rad=Path(tmp)
        a=Motor(rad/"exemplu.sqlite")
        try:
            for minut in range(150):
                t=inceput+minut*M
                preturi*=np.exp(rng.normal(0,.0028,n))
                piete,ev={},[]
                for i,(p,v) in enumerate(zip(nume,preturi)):
                    v=float(v)
                    cant=5 if i%11==0 else 30
                    fin=.00001*math.sin(i) if i%19 else None
                    piete[p]=[v*.9998,v*1.0002,cant,cant,fin,(i+minut)%197!=0,t-300]
                    if (i+minut)%17==0:
                        k=("refuz","intrare","neexecutat","cerere","detine")[i%5]
                        ev.append([t-100,p,1 if i%2 else -1,k,"Exemplu","Filtru de test" if k=="refuz" else ""])
                a.pas(dict(t=t,piete=piete,evenimente=ev,recuperat=minut<20))
            drum=rad/"atelier"/"panou"
            drum.mkdir(parents=True)
            nr=168
            inc=t//3600000-P.INCEPUT-nr
            c=list(100*np.exp(np.cumsum(rng.normal(0,.008,(n,nr)),axis=1)))
            P.scrie(drum/"baza_1.npz",nume,["monede"]*n,[True]*n,[inc]*n,c,c,c,
                    [np.ones(nr)]*n,[np.zeros(nr)]*n,{k:np.zeros((1,n)) for k in P.ZILNICE})
            ist=analiza(rad,t//1000)
            ist["sursa"]="Serie orară artificială, separată de exemplul la minut"
            d=stare(a,t//1000,ist,res.citire(),["Exemplu artificial pe 200 de piețe, timp de 150 de minute. "
                "Primele 20 de minute simulează recuperarea din urmă. Valorile în dolari și resursele afișate "
                "aparțin demonstrației. Nu sunt rezultate de pe calculatorul tău."],True)
            scrie(iesire/"Pascal_Cum_invata_DEMO.html",pagina(d))
            scrie(iesire/"Pascal_Cum_invata_DEMO.json",cod(d))
            print(n,"piețe sintetice,",len(d["orizonturi"]),"orizonturi,",d["ferestre"][1]["invatate"],"cazuri învățate")
        finally:
            a.inchide()
