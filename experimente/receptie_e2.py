"""Raport local, construit exclusiv din exportul înghețat și măsurătorile consemnate."""
import datetime as dt
import hashlib
import json
import math
from pathlib import Path
import statistics
from experimente.replay_e2 import OUT, END, D, evalueaza, scrie

def citeste(nume):
    return json.loads((OUT/(nume+".json")).read_text(encoding="utf-8"))


def probe():
    sir=[json.loads(l) for l in (OUT/"dupa_primul_update.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    z=[v for v in sir if v.get("varsta") is not None]
    final=z[-1]["control"]
    progrese=[v["control"]["cicluri"] for v in z]
    stari=[v["integritate"] for v in z if v.get("integritate")]
    minute=[v["minut"] for v in z if v.get("minut") and "salvat" in v["minut"]["stare"].lower()]
    erori=[v["control"]["erori"] for v in z]
    raspuns=sorted(v["raspuns"] for v in z)
    return dict(inainte=dict(stagnare_observata_s=925,erori=244,dupa_simpla_repornire_s=425),
        inceput=z[0]["ts"],sfarsit=z[-1]["ts"],interval_s=z[-1]["ts"]-z[0]["ts"],probe=len(sir),
        raspunsuri=len(z),cicluri=progrese[-1],primul=progrese[0],progres=progrese[-1]-progrese[0],
        reveniri_contor=sum(b<a for a,b in zip(progrese,progrese[1:])),erori_initiale=erori[0],
        crestere_erori=sum(max(0,b-a) for a,b in zip(erori,erori[1:])),
        p95_recent_s=final["p95_s"],maxim_s=max(v["control"]["record_s"] for v in z),
        p95_raspuns_s=raspuns[math.ceil(.95*len(raspuns))-1],
        varsta_max_s=max(v["varsta"] for v in z),
        verificari_ok=len({i["verificat"] for i in stari if i.get("baza")=="ok"}),
        ultim_control_baza=stari[-1]["baza"],retea_minut=minute[-1] if minute else None,
        stare_finala=stari[-1]["stare"],birouri=z[-1]["birouri"],
        sursa="Înregistrare după actualizarea locală, punctul de monitorizare. Fără interogări noi.",
        necunoscute=["rata incidentelor pe termen lung","numărul intrărilor ratate din cauza blocajului",
                     "temperaturi, VRAM, CPU, I/O și p99 al ciclurilor în acest interval"])


def raport():
    r=citeste("TAI_M32_E2")
    a=citeste("verificare_e2")
    det=citeste("detaliu_e2")
    ep=citeste("episoade_anonime")
    sim=citeste("pozitii_e2")
    with (OUT/"istoric_anonim.sqlite").open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==r["export"]["sha256"]
    assert {v["cod"] for v in ep if (v["net"] or 0)>0}=={v["cod"] for v in citeste("pozitii_profitabile")}
    assert len(det)==r["conturi"]["E2"]["emise"]==len(sim)
    assert all(v["net_est"]>0 for v in det)
    # Diagnostic a posteriori, fără reoptimizarea strategiei sau a pragurilor.
    dependente=[v for v in det if v["net_est"]+v["s"]*v["fin6"]<=0]
    inchise=[v for v in dependente if v["cash"]]
    fin=dict(n=len(dependente),complete=len(inchise),profitabile=sum(v["cash"]["net"]>0 for v in inchise),
             net=math.fsum(v["cash"]["net"] for v in inchise),
             credit_estimat=math.fsum(-v["s"]*v["fin6"]*.009 for v in inchise),
             credit_observat=math.fsum(v["cash"]["finantare"] for v in inchise))
    precedente={}
    for zile in (1,3,7):
        prev=evalueaza(sim, END-2*zile*D, END-zile*D)
        precedente[str(zile)]={k:prev[k] for k in ("n","emise","net","castig","lipsa")}
    info=probe()
    info["audit_arhivare"]=citeste("control_reexecutat")
    rez=dict(**r,verificari=a,masuratori=info,finantare_determinanta=fin,precedente_E2=precedente,
        instalat="Controlul simulării și integritatea. Nicio modificare a permisiunilor de tranzacționare.",
        local="E2 la 6 h rămâne experiment. Cercetarea la 5, 15 și 60 de minute a fost verificată doar artificial. Diagnosticul extins de arhivare este doar în copie.",
        revizii=dict(protocol="2077abfae40d536f554c3fa6ff22aa51d2ebee36",
            calcul="a057084e8a35cb092fd26b5d4ef6fb6ac8074383",control="954210d7681974e0be44c939bf5be096d2ad19a6"),
        decizie="Sub numerar, sub martorul cu frecvență egală. SURSA_EQUITY rămâne blocant. Fără promovare.")
    ora=dt.datetime.fromtimestamp(info["sfarsit"],dt.timezone(dt.timedelta(hours=2)))
    nume=ora.strftime("TAI_rezultat_%Y%m%d_%H%M.json")
    scrie(OUT/nume,rez)
    # Doar câmpuri de prezentare. Codurile episoadelor rămân în export.
    jr=[dict(k=v["simbol"],t=v["intrare"],s=v["sens"],c=v["cohorta"],st=v["stare"],
             g=v["realizat"] if v["net"] is not None else None,net=v["net"],
             cost=-v["comision_intrare"]-v["comision_iesire"]-v["finantare"] if v["net"] is not None else None)
        for v in ep]
    liste=[dict(k=v["k"],t=v["t"]*1000,s=v["s"],c="E2",st="decontat" if v["cash"] else "date_lipsa",
                 g=v["cash"]["brut"] if v["cash"] else None,net=v["cash"]["net"] if v["cash"] else None,
                 cost=v["cash"]["brut"]-v["cash"]["net"] if v["cash"] else None,estimare=v["net_est"]*.009)
            for v in det]
    payload={k:rez[k] for k in ("masuratori","ferestre","diagnostic","comparatii","verificari",
                         "jurnal","finantare_determinanta","precedente_E2")}
    payload.update(e2=liste,istoric=jr,sha=r["export"]["sha256"],ultima=r["export"]["ultima_decontare_ms"])
    text=json.dumps(payload,ensure_ascii=False,allow_nan=False,separators=(",",":")).replace("<","\\u003c")
    html=Path(__file__).with_name("raport_e2.html").read_text(encoding="utf-8")
    assert html.count("__DATE_E2__")==1
    (OUT/"TAI_receptie_E2.html").write_text(html.replace("__DATE_E2__",text),encoding="utf-8")
    print(nume,info,fin,precedente)


if __name__=="__main__":
    raport()
