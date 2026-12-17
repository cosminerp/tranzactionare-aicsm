"""Compară aceleași semnale Futures din arhiva anonimă E2, la aceeași ieșire.
Nu folosește viitorul pentru decizie. Volumul de la prima cotă nu se află în export.
"""
from pathlib import Path
from contextlib import closing
from collections import Counter
import math
import sqlite3
import json
from pariuai.alocare_m32 import marja
from pariuai.filtru_e2 import lichidare, STOP
from pariuai.levier_m32 import decizie,presiune
from experimente.compara_levier_e28 import rezumat

def ruleaza(folder):
    semnale=sorted(json.loads((folder/'decizii_e2.json').read_text('utf-8-sig')),key=lambda v:v['t'])
    baza=(folder/'istoric_anonim.sqlite').resolve().as_uri()+'?mode=ro'
    variante=['initial','marja','adaptiv','marire_fara_validare','triplu']
    comparatie={}
    with closing(sqlite3.connect(baza,uri=True)) as db:
        for model in ('M31','E2'):
            probe={v:[] for v in variante}
            trecut={-1:[],1:[]}
            contor=Counter()
            for a in semnale:
                if model not in a['selectii']:continue
                sens,t,k=a['s'],a['t']*1000,a['k']
                contor['intrari']+=1
                cost=16.+max(a['sp'],(a['med']+a['sp'])/2)
                fin=max(0.,sens*a['fin6'])
                robust=marja(a['brut_est']-cost-fin,a['sp']/10000,0.)
                frana=presiune(trecut[sens],t)['frana']
                plan=decizie(robust,cost+fin,(STOP+cost+fin+20)*1e-4,3,False,frana,True)
                if plan:contor['eligibile']+=1
                # Intrarea și următoarele 6 ore sunt consultate abia după alegere.
                bare={tm:(bid,ask,f) for tm,bid,ask,f in db.execute(
                    "SELECT ora,bid,ask,rata FROM piata WHERE simbol=? AND ora BETWEEN ? AND ?",(k,t,t+21600000))}
                v=[bare.get(t+i*3600000,(None,None,None)) for i in range(7)]
                y=lichidare(sens,[(b or math.nan,c or math.nan) for b,c,_ in v],
                             [f if f is not None else math.nan for _,_,f in v[1:]])
                if not y:
                    contor["incomplete"]+=1
                    continue
                final=t+(y['ore']+1)*3600000
                def salveaza(n,vol,lev):
                    net=y['net']*vol/10000
                    stres=net-.25*(y['taxe']+y['spread']+y['alunecare'])*vol/10000
                    probe[n].append((final,net,vol,lev,stres))
                salveaza('initial',90.,3)
                if not plan:continue
                salveaza('marja',90.,3)
                salveaza('adaptiv',90*plan['scara'],plan['levier'])
                salveaza('marire_fara_validare',45*plan['levier'],plan['levier'])
                salveaza('triplu',270,3)
                trecut[sens].append((final,y['net']*90*plan['scara']/10000,y['stop']))
            comparatie[model]=dict(contor=dict(contor),scenarii={k:rezumat(w) for k,w in probe.items()})
    return comparatie

if __name__=="__main__":
    import sys
    print(json.dumps(ruleaza(Path(sys.argv[1])),indent=2,ensure_ascii=False))
