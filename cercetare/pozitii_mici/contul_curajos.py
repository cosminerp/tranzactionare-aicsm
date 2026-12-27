"""Contul curajos cu pozitii de cel putin 200 USD. Regula de hotarare, scrisa inainte de cifre: trece daca Sharpe e cel mult cu 0,05 mai mic si cea mai rea zi cel mult cu un punct mai rea decat regula de azi (aceeasi ca la proba companiilor din 26.12)."""
import sys, json, time; t0=time.time(); sys.argv=['x']; sys.path.insert(0,'/home/claude/orch/pk4/cercetare/orchestrator/directia_mare')
import proba as Q
from proba import *
import importlib.util
s_=importlib.util.spec_from_file_location('minim','/home/claude/orch/pk4/pariuai/minim.py'); MN=importlib.util.module_from_spec(s_); s_.loader.exec_module(MN)
Z=zilele(D.COMPANII); print('zilele gata',round(time.time()-t0),'s',flush=True)
vechi=D.mutari; LIM={}
def cu(minim,grupe=True,prag=100.):
    def m(dorit,tinut,banda=D.BANDA,p=D.PRAG_USD): return vechi(MN.tinte(dorit,tinut,LIM,minim,(lambda x:'c' if x in bare else 'm') if grupe else (lambda x:'')),tinut,banda,prag)
    return m
Z2=[]
class ZL(list):
    def __iter__(self):
        for x in list.__iter__(self): LIM.clear(); LIM.update({q:.01*x[4].get(q,0.) for q in x[6]['usd'] if q not in bare}); yield x
for nume,f in (('ca azi',vechi),('min 200, grupe',cu(200.))):
    D.mutari=f; s,I,de=ruleaza('toate',0,ZL(Z) if f is not vechi else Z); F=fisa(s,I,de); D.mutari=vechi
    print(nume,json.dumps({k:{a:F[k][a] for a in ('sharpe','pe_an_pct','scadere_max_pct','zi_rea_pct','oscilatie_zi_pct','cost_an_pct','expunere','pozitii','companii')} for k in ('tot','pana_2024','2025_26')}),json.dumps(F['pozitie_2025_26']),round(time.time()-t0),'s',flush=True)
