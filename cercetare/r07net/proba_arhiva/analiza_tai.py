"""Recalculare de pe copia GitHub. python -B analiza_tai.py CALE_REPO
Fără dependențe, rețea ori importuri din aplicație. Trimite rezultatul JSON la stdout.
"""
from pathlib import Path
from collections import defaultdict
import csv, json, hashlib, re, sys, math

p = Path(sys.argv[1]) / "cercetare"
surse = {}
def sursa(f):
    b = (p / f).read_bytes()
    surse[f] = hashlib.sha256(b).hexdigest()
    return b.decode("utf-8-sig")

def r(x):
    return round(x, 5)

# Ponderare după numărul de semnale, noțional identic. Coloana net_total_pb e rotunjită la 0,1 pb.
per = ("dezvoltare","calibrare","evaluare","final")
g = defaultdict(dict)
for a in csv.DictReader(sursa("scalp/comparatie.csv").splitlines()):
    if a["perioada"] not in per or a["scara"].startswith("nasdaq"):
        continue
    k = tuple(a[c] for c in ("scara","regula_sau_politica","directie","executie_sau_martor"))
    assert a["perioada"] not in g[k]
    g[k][a["perioada"]] = a
complet = {k:[v[x] for x in per] for k,v in g.items()
           if all(x in v and all(v[x][f] and math.isfinite(float(v[x][f])) for f in ("net_pb","brut_pb")) for x in per)}
def minim(v, f):
    return min(float(a[f]) for a in v)
def serie(k):
    vals = complet[k]
    n = sum(int(a["tranzactii"]) for a in vals)
    total = sum(float(a["net_total_pb"]) for a in vals)
    return dict(n=n, medie_pb=r(total/n), n_perioada=[int(a["tranzactii"]) for a in vals],
                net_pb=[float(a["net_pb"]) for a in vals], t_zile=[a["t_pe_zile"] or None for a in vals],
                brut_pe_plus_pct=[float(a["corecte_pct"]) for a in vals], verdict=[a["stare"] for a in vals])

stud = json.loads(sursa("scalp/studiu_dovada_rezultat.json"))
k = ("1_ora","R07","ambele","imediat")
for a in complet[k]:
    original=stud["reguli_cu_final"]["1_ora"]["reguli"]["R07"][a["perioada"]]["T"]["imediat"]
    assert original == [float(a[c]) for c in ("tranzactii","brut_pb","net_pb","corecte_pct","t_pe_zile","net_total_pb")]
    assert abs(float(a["brut_pb"])-float(a["net_pb"])-21)<1e-6
rez = {t:serie(k[:-1]+(t,)) for t in ("imediat","pe_dos","amanat","pasiv","refuz_sub_2x_cost","orizont_1","orizont_2","orizont_5")}
assert rez["imediat"]["n_perioada"]==rez["pe_dos"]["n_perioada"]==rez["amanat"]["n_perioada"]
v = rez["imediat"]["medie_pb"]
s = {"variante_complete":len(complet), "ordine":per, "brut_pozitiv_in_toate":sum(minim(x,"brut_pb")>0 for x in complet.values()),
     "net_pozitiv_in_toate":sum(minim(x,"net_pb")>0 for x in complet.values()),
     "minim_brut_peste_10pb":[k for k,x in complet.items() if minim(x,"brut_pb")>10],
     "R07_ora":rez, "long":serie(("1_ora","R07","LONG","imediat")), "short":serie(("1_ora","R07","SHORT","imediat")),
     "1_minut":serie(("1_minut","R07","ambele","imediat")), "5_minute":serie(("5_minute","R07","ambele","imediat")),
     "sens_aleator_50_50_aceleasi_semnale_pb":r((v+rez["pe_dos"]["medie_pb"])/2),
     "sensibilitate_medie_pb_dupa_cost_total_pb":{t:r(v+21-t) for t in (21,26,31.5,42,50)},
     "prag_cost_mediu_liniar_pb":r(v+21),
     "fara_fiecare_perioada_pb":{x:r(sum(float(a["net_total_pb"]) for a in complet[k] if a["perioada"]!=x)/
                                    sum(int(a["tranzactii"]) for a in complet[k] if a["perioada"]!=x)) for x in per},
     "avertisment":"Selecție retrospectivă. Cost fix, fără dovada execuției, finanțării, simultaneității sau a riscului egal. Corecte = brut > 0."}
# Jurnale și execuții sunt agregate pe timpul evenimentelor, separat de cohorta închisă.
j = stud["reconciliere"]
assert all(x[0]=="simulare" for x in j["jurnal_pe_tip_5_19_dec"]+j["executii_5_19_dec"])
jj = {t:z for _,t,_,z in j["jurnal_pe_tip_5_19_dec"] if t!="capital_initial"}
xx = {a[1]:a[3] for a in j["executii_5_19_dec"]}
cl = {t:z for t,_,z in j["jurnal_pentru_tranzactiile_inchise"]}
cont = {"jurnal_usd":jj, "executie_deja_in_pret_usd":xx, "comisioane_usd":r(sum(z for k1,z in jj.items() if "comision" in k1)),
        "finantare_usd":r(sum(z for k1,z in jj.items() if "finantare" in k1)),
        "acoperire_usd":r(sum(z for k1,z in jj.items() if k1.startswith("acoperire_"))),
        "primar_usd":r(sum(z for k1,z in jj.items() if not k1.startswith("acoperire_"))),
        "flux_jurnal_fara_capital_usd":r(sum(jj.values())), "executie_vs_mijloc_sau_referinta_usd":r(sum(xx.values())),
        "inchise_trades":j["trades_inchise_5_19_dec"],"inchise_jurnal":cl, "inchise_suma_usd":r(sum(cl.values())),
        "reconcilieri":j["reconcilieri_5_19_dec"],
        "nota":"Extras disponibil 5–19 dec. Evenimentele includ poziții deschise, fără marcajul lor la piață. Interogările pentru închise folosesc filtre diferite."}
d = json.loads(sursa("scalp/diagnostic_usd_rezultat.json"))
grupe = d["pe_marime"]
mari = [grupe["500–1.500 USD"],grupe["peste 1.500 USD"]]
n = sum(a["n"] for a in mari)
l = sum(a["net_usd"] for a in mari)
marime = {"utc":d["perioada_utc"], "toate":d["total"], "n_500_sau_mai_mult":n,"pnl_500_sau_mai_mult":r(l),
          "procent_n":r(100*n/d["total"]["n"]), "procent_minus":r(100*l/d["total"]["net_usd"]),
          "nota":"Mărime din size × entry la citire, poate fi restul după reduceri. P&L la închidere, nu net contabil."}
m = sursa("tipare/s2_selectie_istoric.txt")
a0, b0 = [next(x for x in m.splitlines() if x.startswith(z+"  ")) for z in ("A","B")]
na,pa,ne,pe,nv,pv = map(float,re.findall(r"-?\d+(?:\.\d+)?",a0.split("; pe zi")[0]))
nb,ref,pb,ev,rat,dif,mp,mr,pct=map(float,re.findall(r"-?\d+(?:\.\d+)?",b0.split("păstrează ")[1]))
assert na==ne+nv==nb+ref and abs(pa-pe-pv)<.02 and abs(pb-pa-dif)<.02 and abs(ev-rat-dif)<.02
ctrl = pa*pct/100
sel = {"n":na,"A_usd":pa,"B_usd":pb,"B_n":nb,"evitate":ev,"ratate":rat,"B_minus_A":dif,
       "cost_liniar_control_volum_pastrat_pct":pct,"control_volum_usd":r(ctrl),
       "efect_volum_usd":r(ctrl-pa),"reziduu_B_vs_control_usd":r(pb-ctrl),
       "incertitudine_rotunjire_pct_usd":r(abs(pa)*.0005),
       "control_dupa_numar_usd":r(pa*nb/na), "rezidual_non_exercitiu_n_pct":r(100*nv/na),
       "rezidual_non_exercitiu_pierdere_pct":r(100*pv/pa),
       "nota":"Reper proporțional pe trades.pnl și noționalul M43 raportat. Nu este o simulare la risc egal sau un test prospectiv."}
print(json.dumps(dict(scanare=s,jurnal=cont,marime=marime,M43=sel,sha256=surse),ensure_ascii=False,indent=2))
