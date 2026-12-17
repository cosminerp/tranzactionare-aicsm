"""Rulare unică în copia izolată. Directorul de ieșire nu trebuie să existe."""
import datetime as dt
import sqlite3
import sys
import json
import hashlib
from pathlib import Path
from experimente.replay_m32 import executa, ROOT, PLAN
from pariuai.cercetare_m32 import cod

if __name__=="__main__":
    assert sys.flags.optimize==0 and sys.version_info[:2]==(3,12)
    out=ROOT/"rapoarte"/"E1"
    out.mkdir(exist_ok=False)
    db=sqlite3.connect(out/"registru_sintetic.sqlite")
    r=executa(db)
    r["registru"]={"decizii":db.execute("SELECT COUNT(*) FROM decizii32").fetchone()[0],
                   "rezultate":db.execute("SELECT COUNT(*) FROM rezultate32").fetchone()[0],
                   "integritate":db.execute("PRAGMA integrity_check").fetchone()[0]}
    db.close()
    r["plan"]=PLAN
    r["sha256"]={k:hashlib.sha256((ROOT/k).read_bytes()).hexdigest() for k in (
                "experimente/m32_ipoteza.json","experimente/replay_m32.py","pariuai/cercetare_m32.py",
                "pariuai/tranzactionabil_m31.py","rapoarte/E1/registru_sintetic.sqlite")}
    r["data_rularii_utc"]=dt.datetime.now(dt.timezone.utc).isoformat()
    (out/"rezultat.json").write_text(cod(r),encoding="utf-8")
    print(r["meta"],r["registru"])
    for k,c in r["total"]["conturi"].items():
        print(k,c["castigatoare"],c["n"],round(c["net"],4))
    print(r["total"]["atrib"],r["teste_indicative"])
