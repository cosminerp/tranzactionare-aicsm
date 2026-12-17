"""Reconciliere de cercetare pentru un export fără date personale. Nu alimentează nicio poartă."""
from math import fsum,isfinite
from pariuai.cercetare_m32 import reconciliere_jurnal


def serie_primara(capital, instantanee):
    """Fiecare instantaneu are toate pozițiile deschise și numai evenimentele noi.

    Sumele sunt fluxuri USD semnate la prețuri de execuție. Marcajele sunt valorile
    nerealizate la lichidare, nete de rezerva de ieșire. Un episod are ID unic,
    cu intrare și ieșire agregate din fill-uri. Finanțarea zero se declară explicit.
    Capitalul etalon trebuie să provină dintr-o a doua sursă strict primară.
    """
    if not isfinite(capital) or capital<=0:
        raise ValueError("capital invalid")
    vazut=set()
    active=set()
    finalizate=set()
    iesiri=set()
    ops={}
    curba=[]
    retineri=[]
    cash=capital
    anterior=None
    for snap in instantanee:
        t=snap["ts"]
        if anterior is not None and t<=anterior:
            raise ValueError("cronologie ambiguă")
        anterior=t
        for e in snap["evenimente"]:
            if e["id"] in vazut or not isfinite(e["suma_usd"]):
                raise ValueError("eveniment duplicat sau sumă invalidă")
            vazut.add(e["id"])
            if e["cohorta"] in ("explorare","impusa","acoperire_BTC","spot","studiu"):
                continue
            if e["cohorta"]!="primar":
                raise ValueError("atribuire ambiguă")
            k=e["episod"]
            tip=e["tip"]
            if tip=="comision_intrare" and k not in ops:
                active.add(k)
                ops[k]=[]
            if k not in active or tip not in {"comision_intrare","comision_iesire","pnl_realizat","finantare"}:
                raise ValueError("secvență incompletă sau transfer nespecificat")
            if tip=="comision_iesire":
                iesiri.add(k)
            ops[k].append(e)
            cash+=e["suma_usd"]
        for k in iesiri:
            if k in finalizate:
                continue
            rez=reconciliere_jurnal(ops[k])
            if rez is None or "finantare" not in rez["componente"]:
                raise ValueError("lipsă cost sau finanțare nespecificată")
            active.remove(k)
            finalizate.add(k)
        mark=snap["marcaje_primare"]
        if set(mark)!=active or not all(isfinite(x) for x in mark.values()):
            raise ValueError("marcaj absent sau străin de cohortă")
        eq=cash+fsum(mark.values())
        ref=snap.get("control_primar")
        if ref is None or not isfinite(ref) or abs(eq-ref)>.005:
            retineri.append(t)
        curba.append((t,eq))
    return dict(curba=curba,incheiate=len(finalizate),deschise=len(active),
                verificat=bool(curba) and not retineri,abatere_sau_lipsa=retineri,
                sursa="exclusiv primară, pentru cercetare",autorizeaza=False)
