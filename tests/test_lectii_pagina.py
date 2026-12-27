"""Lecțiile pe ecranul Creier: pagina se desenează cu ele, fără ele și cu date lipsă. Rulat în node, cu un raport adevărat al motorului; fără node se sare, spus pe față."""
import json, re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from pariuai.lectii.motor import H, M, Motor, samanta  # noqa: E402
from pariuai.lectii.serviciu import stare  # noqa: E402

JS = r"""
const fs=require('fs'),vm=require('vm'),[A,F]=process.argv.slice(-2);const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8'),w);const c=w.contAI,fara=h=>h.replace(/<[^>]*>/g,' ').replace(/\s+/g,' '),G=JSON.parse(fs.readFileSync(F,'utf8')),d={stare:'ruleaza',surse:[],cont:{}},O={};
const cu=x=>{if(x)c.LUAT.lectii={t:Date.now(),d:x};else delete c.LUAT.lectii;c.S.d=d;const h=c.FA.creier(d);return h.includes('id="s-lectii"')?fara(h.split('id="s-lectii"')[1].split('</section>')[0]):''};
O.fara=cu(null);O.plin=cu(G);const s=Math.floor(Date.now()/1000),v={...G,t:s-20,acum:s};v.luna=G.luna.map((x,i)=>({...x,n:9000,brier:i<9?.2496:.2503,nimerite:51.2,dovedit:i<5?3.1:null}));O.viu=cu(v);O.vechi=cu({...v,t:s-900});O.nou=cu({acum:s,t:null,sursa:'captura'});
O.gol=['ferestre','luna','valide','creiere','samanta'].map(k=>cu({...v,[k]:null}));console.log(JSON.stringify(O));"""


def main():
    node = shutil.which("node")
    if not node:
        return print("node lipsește: desenul lecțiilor nu s-a verificat aici")
    with tempfile.TemporaryDirectory(prefix="lectii_pagina_", ignore_cleanup_errors=True) as tmp:
        a = Motor(Path(tmp) / "a.db", pornire=samanta())
        for i in range(70):
            t = 1_800_000_000_000 + i * M
            a.pas(dict(t=t, piete={p: [100 + j + .01 * (i * (j + 1) % 7), 100.05 + j + .01 * (i * (j + 1) % 7), 1e6, 1e6, 0., True, t - 100] for j, p in enumerate("ABCD")}))
        G = stare(a, a.ultim["t"] // 1000 + 5, {}, {})
        a.inchide()
        (Path(tmp) / "g.json").write_text(json.dumps(G), "utf-8")
        r = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js"), str(Path(tmp) / "g.json")], input=JS, capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stderr[-900:]
    O = json.loads(r.stdout)
    toate = [O["plin"], O["viu"], O["vechi"], O["nou"], *O["gol"]]
    assert O["fara"] == "" and all("Lecții în fiecare minut" in x for x in toate), O
    assert not any(k in x for x in toate for k in ("undefined", "NaN", "null", "[object", "Infinity")), toate
    assert "Bate banul, dovedit" in O["viu"] and "Puțin mai bine" in O["viu"] and "Nu mai bine" in O["viu"] and "51,2%" in O["viu"], O["viu"]
    assert "A pornit cu ce a învățat din 106 zile reale" in O["viu"] and "Pe 106 zile reale" in O["gol"][4]
    assert "În ultima oră a învățat din" in O["viu"] and "Nu a mai învățat" not in O["viu"] + O["plin"], O["viu"]
    assert "Nu a mai învățat de la" in O["vechi"] and "Așteaptă primul minut" in O["nou"] and len(G["luna"]) == len(H)
    css = (RAD / "pariuai" / "static" / "ai" / "ai.css").read_text("utf-8")
    assert re.search(r"\.lectii\b[^{}]*\{[^}]*padding:[^;}]*var\(--lat\)", css), "secțiunea are aceleași margini ca vecinele ei; fără ele, textul se lipește de marginea ferestrei"
    print("Lecțiile pe ecranul Creier: trec")


if __name__ == "__main__":
    main()
