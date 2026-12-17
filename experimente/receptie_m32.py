"""Raport autonom. Nu citi fișiere externe, secrete sau date ale instalației."""
from pathlib import Path
import datetime as dt
import sqlite3
import hashlib
import json
import sys
import re

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/"rapoarte"


def citeste(nume):
    return json.loads((R/nume).read_text(encoding="utf-8-sig"))


def raport():
    r=citeste("E1/rezultat.json")
    for nume,h in r["sha256"].items():
        assert hashlib.sha256((ROOT/nume).read_bytes()).hexdigest()==h,nume
    r["sha_evaluare"]="4ac176d02eaa680f815b2e411d8dc456112c73f6"
    r["sha_ipoteza"]="91218a09548b57686bb019e5ec35e65a52080026"
    r["versiuni"]=citeste("versiuni.json")
    r["diagnostic"]=citeste("diagnostic.json")
    r["viteza"]=citeste("viteza.json")
    r["paznic"]=citeste("paznic.json")
    r["flux"]=citeste("flux_rapid.json")
    lent=citeste("flux.json")
    assert all(lent[k]==r["flux"][k] for k in lent)
    r["evaluare"]=dict(stare="avantaj nedovedit",criteriu="net peste numerar și martorii de aceeași activitate",
        instalat=False,publicat=False,ordine_reale=False,date_reale_verificate=0,cohorta="selectiv",
        costuri="bid/ask plus taxe 10 pb, alunecare 4 pb și finanțare semnată, scenariu artificial",
        consuma_interval_test=True,independenta_unei_repetari=False,capital_reconciliat_real=None,
        termen_s=25203,orizont="M31 6h cu intrare la T+1h",manifest_anonim=None,
        urmatoarea_proba="E2 · costul realist la intrare, pe export nou și eligibil, cu orizont și semnal fixe")
    r["incercari"]=[
        "Indicator absent pe reper, regresia strictă eșuată înainte de patch.",
        "Filtrul E1 nu deschide poziții. Toate valorile nete estimate sunt nepozitive.",
        "Control mecanic cu semnal construit. Patru intrări din douăsprezece. Exclus din comparația E1.",
        "Două și patru fire nu cresc debitul median față de unul.",
        "Prima comparație incrementală a eșuat. Suma simplă diferea la ultima zecimală. Am aplicat suma compensată și închiderea sigură a conexiunii temporare.",
        "Flux incremental și calcul complet identice în patru puncte, inclusiv după repornire."]
    r["calendar"]={"2026-12-25":"evaluare cu observații disponibile","2026-12-26":"export nou independent și bilanț",
                   "data_minima_verificabila":None}
    r["export_necesar"]=["manifest rulare anonim cu versiune, fus, interval și ultimul eveniment",
        "univers, oră recepție și decizie, sens, voturi, veto, abțineri, cohortă și politici",
        "bid/ask, profunzime și traseu în ordine temporală, goluri, stopuri și latențe",
        "execuții simulate, comisioane, alunecare, finanțare și identificatori stabili pe episod",
        "capital marcat primar și jurnal separat de exerciții, spot și acoperire"]
    r["statistica"]=dict(metoda="bootstrap pe blocuri consecutive de 3 zile",repetari=2000,
                         deschidere_fereastra="momentul deciziei UTC",coada_lichidare_ore=7,
                         Holm="indicativ fără dispersie, neconcludent",date_sintetice=True)
    r["controale"]=dict(SURSA_EQUITY="păstrat",M26="90 zile prospective și 620 poziții mature cu costuri complete",
                        poarta="90 zile, 620 primare, MDD sub 7%, statistici și limite active",paritate_executabila=None)
    probe={}
    for f,cerinta in (("dupa","medie_selectie_pb"),("test_m31","M31 OK"),("selectie_sigura","OK"),
                       ("atribuire_strict","Cazul A a fost respins"),("regresie","M32 OK"),
                       ("experiment","test_control_activ OK"),("capital","OK")):
        txt=(R/(f+".log")).read_text(encoding="utf-8-sig")
        assert cerinta in txt and "Traceback" not in txt and "FAILED" not in txt,f
        probe[f]=dict(stare="trecut",sha256=hashlib.sha256((R/(f+".log")).read_bytes()).hexdigest())
        if f=="atribuire_strict":
            r["atribuire"]=json.JSONDecoder().raw_decode(txt.lstrip())[0]
            assert not r["atribuire"]["A"]["trecut"] and not r["atribuire"]["B"]["trecut"]
    r["teste"]=probe
    r["regresie"]={"inainte":"câmp absent", "dupa":citeste("dupa.log"),"momente":2,"abtineri":1,
                   "estimare":True,"este_curba_contului":False}
    assert r["meta"]["diferente_paritate"]==0 and r["diagnostic"]["erori_adaptor_M31"]==0
    assert r["total"]["conturi"]["M32"]["n"]==0 and not r["promovare"]
    assert r["viteza"]["echivalente"] and r["flux"]["verificari_integrale"]==4
    baza=R/"E1"/"registru_sintetic.sqlite"
    with sqlite3.connect(baza.as_uri()+"?mode=ro&immutable=1",uri=True) as db:
        r["ultima_eticheta_sintetica_utc"]=db.execute("SELECT max(vazut) FROM rezultate32").fetchone()[0]
        r["ultima_iesire_M31_sintetica_utc"]=db.execute("""SELECT MAX(json_extract(r.continut,'$.iesire'))
            FROM decizii32 d JOIN rezultate32 r USING(sha) WHERE json_extract(d.continut,'$.analiza.vechi')=1""").fetchone()[0]
    db.close()
    r["ultimul_eveniment_decontat_real"]=None
    r["generat_utc"]=dt.datetime.now(dt.timezone.utc).isoformat()
    # Data rulării în București, UTC+2 în luna decembrie a protocolului.
    stamp=dt.datetime.fromisoformat(r["data_rularii_utc"]).astimezone(dt.timezone(dt.timedelta(hours=2)))
    r["fus_fisier"]="Europe/Bucharest"
    stamp=stamp.strftime("%Y%m%d_%H%M")
    text=json.dumps(r,ensure_ascii=False,allow_nan=False,separators=(",",":"))
    assert not re.search(r"(?i)([a-z]:\\\\|bearer |api[_-]?key|password|token=)",text)
    dest=R/("TAI_rezultat_"+stamp+".json")
    dest.write_text(text,encoding="utf-8")
    page=(ROOT/"experimente"/"raport_m32.html").read_text(encoding="utf-8")
    assert page.count("__DATE_M32__")==1
    (R/"TAI_receptie_M32.html").write_text(page.replace("__DATE_M32__",text.replace("<","\\u003c")),encoding="utf-8")
    print(dest.name, len(text), "octeți logici de date, niciun export extern")


if __name__=="__main__":
    raport()
