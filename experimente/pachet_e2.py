"""Pachet local E2 pe listă explicită. Nu citește profilul sau bazele aplicației."""
from pathlib import Path
import hashlib
import json
import re
import sys
import zipfile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"rapoarte/E2"
if len(sys.argv)!=2 or not re.fullmatch("[0-9a-f]{40}",sys.argv[1]):
    raise ValueError("Specifică SHA al livrării locale")
fisiere={}
for k in ["experimente/__init__.py","experimente/izolare_m32.py","experimente/e2_plan.json",
          "experimente/replay_e2.py","experimente/proba_integritate_e2.py","experimente/verifica_e2.py",
          "experimente/receptie_e2.py","experimente/raport_e2.html","experimente/pachet_e2.py",
          "pariuai/tranzactionabil_m31.py","pariuai/ritm_e2.py","pariuai/filtru_e2.py","pariuai/integritate_m32.py",
          "tests/test_e2.py","tests/test_integritate_m32.py","tests/raport_e2.cjs"]:
    fisiere[k]=(ROOT/k).read_bytes()
rezultat,=OUT.glob("TAI_rezultat_*.json")
rez=json.loads(rezultat.read_text(encoding="utf-8"))
prefix="rapoarte/E2/"
for k in ("istoric_anonim.sqlite","manifest_export.json","TAI_receptie_E2.html",rezultat.name,
          "TAI_M32_E2.json","verificare_e2.json","control_reexecutat.json","model_e2.json",
          "decizii_e2.json","pozitii_e2.json","detaliu_e2.json","episoade_anonime.json",
          "pozitii_profitabile.json","M32_E2.patch","integritate_instalata.patch","studiu_in_umbra.patch"):
    fisiere[prefix+k]=(OUT/k).read_bytes()
assert hashlib.sha256(fisiere[prefix+"istoric_anonim.sqlite"]).hexdigest()==rez["export"]["sha256"]
assert hashlib.sha256(fisiere["experimente/e2_plan.json"]).hexdigest()==rez["export"]["sha_plan"]
# Excludem prețurile, pozițiile curente, numele proceselor și stivele din telemetria pachetului.
randuri=[]
for l in (OUT/"dupa_primul_update.jsonl").read_text(encoding="utf-8").splitlines():
    if not l.strip():continue
    v=json.loads(l)
    r={k:v.get(k) for k in ("ts","varsta","raspuns","etapa","birouri")}
    for nume,keys in (("control",("ts","cicluri","eroare","erori","eroare_masurare","record_s","p95_s")),
                 ("integritate",("baza","verificat","stare")),
                 ("minut",("ts","stare","exemple","neuroni","secunde","erori","piete","lumanari_noi","ultima"))):
        r[nume]={k:(v.get(nume) or {}).get(k) for k in keys} if v.get(nume) else {}
    randuri.append(json.dumps(r,allow_nan=False,ensure_ascii=False))
fisiere[prefix+"dupa_primul_update.jsonl"]=("\n".join(randuri)+"\n").encode()
for test in ["test_e2","test_integritate_m32","test_m31","test_m32","test_monitor","test_selectie_sigura"]:
    lines=(OUT/(test+".log")).read_text(encoding="utf-8-sig").splitlines()
    assert any("OK" in s for s in lines) and not any("Traceback" in s for s in lines)
    fisiere[prefix+test+".log"]=("\n".join(s for s in lines if not re.search(r"(?i)[a-z]:[\\/]",s))+"\n").encode()
fisiere["CITESTE.txt"]="""Electric Wall TAI · M32-E2 · 17 decembrie 2026
Deschide rapoarte/E2/TAI_receptie_E2.html în browser. Tot conținutul rămâne local.
Este un pachet de analiză și dovezi, fără instalare automată. Conține simboluri, ore și rezultate din simulare,
cu identificatorii înlocuiți. Păstrează-l privat. Corelarea cu un jurnal extern este posibilă.

integritate_instalata.patch descrie numai fișierele corecției instalate față de baza locală 7af7c12c.
studiu_in_umbra.patch conține diferențele aplicației de la corecție la experimentul local, inclusiv
diagnosticul extins de arhivare, învățarea la 5, 15 și 60 de minute și afișarea rezultatelor.
M32_E2.patch cuprinde întreaga etapă după E1 (ec068168). Patch-urile se suprapun.
Nu instala aceste fișiere direct peste aplicație. Nu sunt necesare pentru citirea raportului.

Pentru reproducere, într-o copie temporară extrasă, cu Python 3.12 și dependențele proiectului,
folosește următoarele comenzi în ordine. Ele rescriu rezultatele din copia extrasă.
python -I -X utf8 experimente/izolare_m32.py tests/test_e2.py
python -I -X utf8 experimente/izolare_m32.py experimente/replay_e2.py
python -I -X utf8 experimente/izolare_m32.py experimente/verifica_e2.py
python -I -X utf8 experimente/izolare_m32.py experimente/proba_integritate_e2.py
python -I -X utf8 experimente/izolare_m32.py experimente/receptie_e2.py
node tests/raport_e2.cjs
Pentru restul testelor de integrare este necesar proiectul întreg în copia izolată, la versiunea din manifest.
Repetarea acelorași date verifică reproducerea și nu adaugă dovezi independente de profit.
""".encode()
manifest=dict(revizie_locala=sys.argv[1],baza_E1="ec068168b41eb7527727276da48a5df57fea7142",
              versiuni=rez["revizii"],export=rez["export"]["sha256"],politica=rez["versiune"],
              sha256={k:hashlib.sha256(v).hexdigest() for k,v in fisiere.items()})
fisiere["MANIFEST.json"]=json.dumps(manifest,ensure_ascii=False,indent=2).encode()
dest=OUT/"TAI_M32_E2_local.zip"
tmp=dest.with_suffix(".nou")
with zipfile.ZipFile(tmp,"w",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as z:
    for k,v in fisiere.items():
        z.writestr(k,v)
with zipfile.ZipFile(tmp) as z:
    assert z.testzip() is None and set(z.namelist())==set(fisiere)
    for k,h in manifest["sha256"].items():
        assert hashlib.sha256(z.read(k)).hexdigest()==h
tmp.replace(dest)
with dest.open("rb") as f:
    sha=hashlib.file_digest(f,"sha256").hexdigest()
dest.with_suffix(".sha256").write_text(sha+"  "+dest.name+"\n",encoding="ascii")
print(len(fisiere),dest.name,dest.stat().st_size,sha)
