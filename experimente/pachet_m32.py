"""Arhivă locală din listă explicită, fără profil local și fără istoricul Git."""
from pathlib import Path
import hashlib
import json
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/"rapoarte"
dest=R/"TAI_M32_livrare.zip"
fis=next(R.glob("TAI_rezultat_*.json"))
r=json.loads(fis.read_text(encoding="utf-8"))
patch=(R/"M32.patch").read_bytes()
lista=[x.split(" b/",1)[1] for x in patch.decode().splitlines() if x.startswith("diff --git a/")]
assert len(set(lista))==len(lista) and len(lista)>15
assert all(x.startswith(("experimente/","tests/test_")) or x in
           ("pariuai/tranzactionabil_m31.py","pariuai/cercetare_m32.py","pariuai/static/studiu.js","pariuai/static/monitor.html") for x in lista)
assert all(Path(x).suffix in (".py",".cjs",".js",".html",".json") and ".." not in x for x in lista)
date={x:(ROOT/x).read_bytes() for x in lista}
for x in ["TAI_receptie_M32.html",fis.name,"M32.patch","versiuni.json","E1/registru_sintetic.sqlite",
          "E1/rezultat.json","viteza.json","diagnostic.json","paznic.json","flux.json","flux_rapid.json",
          "probe/test_TAI_atribuire_16.py","probe/test_m32.py","probe/m32.patch"]:
    date["rapoarte/"+x]=(R/x).read_bytes()
for x in ["dupa.log","inainte.txt","test_m31.log","selectie_sigura.log","atribuire_strict.log","regresie.log",
          "experiment.log","capital.log","interfata.log"]:
    # Păstrăm rezultatele verificărilor și eliminăm căile locale din urmele de eroare.
    text=(R/x).read_text(encoding="utf-8-sig")
    out="\n".join(l for l in text.splitlines() if not re.search(r"(?i)[a-z]:[\\/]",l))
    date["rapoarte/"+x]=out.encode("utf-8")
assert len(sys.argv)==2 and re.fullmatch("[0-9a-f]{40}",sys.argv[1])
meta={"sha_livrare":sys.argv[1],"baza_locala":r["plan"]["reper_local"],"sha_E1":r["sha_evaluare"],
      "loguri":"Căile absolute din loguri au fost eliminate la împachetare. Amprentele din rezultatul testelor indică logurile originale.",
      "fisiere":{k:hashlib.sha256(v).hexdigest() for k,v in sorted(date.items())}}
date["manifest.json"]=json.dumps(meta,indent=2,ensure_ascii=False).encode("utf-8")
with zipfile.ZipFile(dest,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for x,b in date.items():
        z.writestr(x,b)
with zipfile.ZipFile(dest,"r") as z:
    assert z.testzip() is None and len(z.namelist())==len(date)
    for k,h in meta["fisiere"].items():
        assert hashlib.sha256(z.read(k)).hexdigest()==h
print(dest.name,len(date),"fișiere",len(lista),"surse",dest.stat().st_size,"octeți")
print("SHA256",hashlib.sha256(dest.read_bytes()).hexdigest())
