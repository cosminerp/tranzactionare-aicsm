"""Scenariul de cădere generală: ce s-a întâmplat pe perpetuele Kraken cu spread mare la 10.10.2025 (date zilnice, numai pentru risc) și ce ar fi pățit plasa."""
import sys,json,numpy as np,pandas as pd; sys.path.insert(0,'/home/claude/orch/comun'); import comun as cm
P=cm.kraken_zilnic(['o','h','l','c','vol'],numai_monede=False); C=json.load(open(cm.D+'cost_kraken.json'))['piete']; mari=[k for k in P['c'].columns if (C.get(k) or {}).get('spread_pb',0)>=8]
for zi in ('2025-10-10','2026-02-05'):
    z=pd.Timestamp(zi); 
    if z not in P['c'].index: continue
    o=P['o'].loc[z,mari]; l=P['l'].loc[z,mari]; c=P['c'].loc[z,mari]; v=(P['vol'].loc[z,mari]*c); k=o.notna()&l.notna()&(o>0)&(v>5000); lo=100*(l/o-1)[k]; cl=100*(c/o-1)[k]; print(zi,'piețe',k.sum(),'| minimul zilei față de deschidere: mediana %.0f%%, sfertul rău %.0f%% | închidere: mediana %.0f%%'%(lo.median(),lo.quantile(.25),cl.median()),'| BTC minim %.0f%%, închidere %.0f%%'%(100*(P['l'].loc[z,'PF_XBTUSD']/P['o'].loc[z,'PF_XBTUSD']-1),100*(P['c'].loc[z,'PF_XBTUSD']/P['o'].loc[z,'PF_XBTUSD']-1)))
    for nume,exp in (('70 piețe × 200 USD, un strat',14000),('70 × 600 USD, plafonul plin',42000),('plafon 3.000 USD pe parte',3000),('plafon 1.500 USD pe parte',1500)): print('    %-32s la minimul zilei %7.0f USD, la închidere %6.0f USD (umplut la ~−1%%)'%(nume,exp*(lo.median()+1)/100,exp*(cl.median()+1)/100))
r=100*(P['l']/P['o']-1)[[k for k in mari]]; m=r.median(axis=1); n=r.notna().sum(axis=1); print('Cele mai rele zile după mediana minimului (≥40 piețe, 2022–22.11.2026):',{str(d.date()):round(float(x)) for d,x in m[(n>=40)&(m.index<'2026-11-23')].sort_values().head(8).items()})
