"""Exercițiile nu pot îmbunătăți capitalul strategiei primare."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct, ca la supraveghetor (fără PYTHONPATH)
from copy import deepcopy
from experimente.capital_m32 import serie_primara


def test_capital():
    def e(i,tip,x,c="primar"):
        return dict(id=i,tip=tip,suma_usd=x,cohorta=c,episod="A")
    s=[dict(ts=1,evenimente=[e(1,"comision_intrare",-1),e(2,"pnl_realizat",300,"explorare")],
            marcaje_primare={"A":-6},control_primar=993),
       dict(ts=2,evenimente=[e(3,"finantare",.25),e(4,"pnl_realizat",-3),e(5,"comision_iesire",-1)],
            marcaje_primare={},control_primar=995.25)]
    r=serie_primara(1000,s)
    assert r["curba"]==[(1,993),(2,995.25)] and r["verificat"] and not r["autorizeaza"]
    v=deepcopy(s)
    v[-1]["control_primar"]+=300
    assert not serie_primara(1000,v)["verificat"]
    for k in ("duplicat","marcaj","finantare","atrib"):
        v=deepcopy(s)
        if k=="duplicat":
            v[1]["evenimente"][1]["id"]=1
        if k=="marcaj":
            v[0]["marcaje_primare"]={}
        if k=="finantare":
            v[1]["evenimente"].pop(0)
        if k=="atrib":
            v[0]["evenimente"][1]["cohorta"]="?"
        try:
            serie_primara(1000,v)
        except ValueError:
            continue
        raise AssertionError(k)


if __name__=="__main__":
    test_capital()
    print("OK • capital primar marcat, exerciții excluse, control mixt refuzat, date incomplete blocate")
