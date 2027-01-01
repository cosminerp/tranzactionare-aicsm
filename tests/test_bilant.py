"""1.01.2027. Bilanțul din Portofoliu: care semnal e bun (fiecare cu contul lui de exercițiu) și ce piețe aduc bani. Desenat în node, din stări inventate. Rulare: python tests/test_bilant.py"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
JS = r"""
const fs=require('fs'),vm=require('vm'),A=process.argv[process.argv.length-1];const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8'),w);const c=w.contAI,Z=864e5,az=Date.now(),O={};
// patru zile încheiate, apoi azi: +, −, +, + ; ziua de azi nu se numără
const curba=(...v)=>v.map((x,i)=>[az-(v.length-1-i)*Z,x]);
const surse=[{id:'t',nume:'Trend',stare:'in_cont',exercitiu_usd:59,verdict_la:'2027-01-22',exercitiu:{curba:curba(10010,9990,10020,10059,10001)}},{id:'a',nume:'Modelul <A>',stare:'in_exercitiu',exercitiu_usd:-340,verdict_la:'2027-01-22',exercitiu:{curba:curba(9900,9800)}},
 {id:'f',nume:'Finanțarea',stare:'in_exercitiu',exercitiu_usd:-344,verdict_la:null,exercitiu:{curba:[]}},{id:'n',nume:'Fără cifre',stare:'in_exercitiu'}];
const P=[['PF_ONDOUSD',145],['PF_TAOUSD',138],['PF_A1USD',9],['PF_A2USD',8],['PF_A3USD',7],['PF_A4USD',6],['PF_A5USD',-5],['PF_A6USD',-6],['PF_A7USD',-7],['PF_A8USD',-8],['PF_PUMPUSD',-300],['PF_ZECUSD',-398],['PF_NIMICUSD',.4],['PF_LIPSAUSD',null]].map(([piata,net])=>({piata,net}));
const cur=(x={})=>({d:{stare:'merge',scris_la:az/1000,cont:{valoare:8600},pozitii:[],ultimele:[],piete:P,jucatori:[{id:'directia',nume:'Direcția',net_total:-900,surse:{t:.1,a:.3},strateg:{hartie:{zile:8,usd:144.4}}}],...x},la:az});
const vezi=(d,m)=>{c.S.d=d;c.MOD.curajos=m;const h=c.FA.portofoliu(d),i=h.indexOf('id="s-bilant"');return i<0?'':h.slice(i,h.indexOf('id="s-inc"'))};const d={stare:'ruleaza',surse,cont:{}};
O.plin=vezi(d,cur());O.fara=vezi({stare:'ruleaza',cont:{}},cur({piete:[],jucatori:[]}));O.putine=vezi(d,cur({piete:P.slice(0,3)}));console.log(JSON.stringify(O));"""
curat = lambda h: re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).replace("\u202f", " ").replace("\xa0", " ").strip()


def test_bilantul():
    node = shutil.which("node")
    if not node:
        return print("   (node lipsește: ecranul nu s-a verificat aici)")
    r = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js")], input=JS, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    O = json.loads(r.stdout)
    t, piete = (curat(x) for x in O["plin"].split("Ce piețe aduc bani și care iau"))
    assert not any(k in O["plin"] for k in ("undefined", "NaN", "[object", "Infinity", "Invalid", "<A>")), "niciun câmp stricat și niciun cod din nume"
    i = [t.index(k) for k in ("Strategul +144 USD", "Trend +59 USD", "Modelul &lt;A&gt; −340 USD", "Finanțarea −344 USD")]
    assert i == sorted(i) and "Fără cifre" not in t, "de la cel mai bun la cel mai slab; cine nu are cifre nu apare"
    assert "3 din 4 zile pe plus; are bani în amândouă conturile; verdict pe 22 ianuarie" in t, t
    assert "o zi, pe minus; are bani în contul curajos" in t and "abia începe; fără bani" in t and "8 zile pe hârtie; are bani în contul curajos din 31 decembrie" in t, t
    assert "6 din 12 piețe pe plus" in piete and piete.index("ONDO +145 USD") < piete.index("PUMP −300 USD") < piete.index("Zcash −398 USD"), piete
    assert "Celelalte 2, la un loc: +1 USD" in piete, piete    # cele zece de la capete se văd, restul la un loc; sub un dolar nu se numără
    assert O["fara"] == "", "fără semnale și fără piețe nu se arată nimic"
    assert "Celelalte" not in O["putine"] and "3 din 3 piețe pe plus" in curat(O["putine"])


if __name__ == "__main__":
    test_bilantul()
    print("Bilanțul: trece")
