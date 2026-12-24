"""R1–R5 pe toate piețele sosite, DEV 15.10–22.11. python3 r_toate.py 100"""
from alegere import *
from evaluare import fisa
import resource
Q=float(sys.argv[1]); P=Piete(); t0=time.time(); o,A,A5,S=toate(P,Q=Q,cap=3*Q); vii=[i for i,d in enumerate(P.d) if (d['vz'][14:]>0).sum()>=5]; R={}
print('piețe',P.M,', cu ≥5 zile în fereastră',len(vii),'| ordin',Q)
for n,r in o.items():
    f=fisa(P,r); R[n]=f; x=r['net'][:,14:].sum(1)/39; print('%s %6.2f USD/zi (t %4.1f), la 50%% %5.2f | %5.2f pb pe rulaj, rulaj %6d | zile+ %d%%, cea mai rea %6.1f | fără 3 zile %5.2f, fără cea mai bună piață %5.2f | %s; aduc ≥0,10 USD/zi: %d; pierd ≥0,10: %d | BTC sus/jos/stă %.1f/%.1f/%.1f (t %s/%s/%s)'%(n,f['net_usd_zi'],f['t'],f['net_usd_zi']/2,f['pb_pe_rulaj'],f['rulaj_usd_zi'],f['zile_plus_pct'],f['cea_mai_rea_zi_usd'],f['fara_cele_mai_bune_3_zile'],f['fara_cea_mai_buna_piata'],f['piete_pe_plus'],(x>=.1).sum(),(x<=-.1).sum(),*[f[k]['net_usd_zi'] for k in ('btc_urca','btc_coboara','btc_sta')],*[f[k]['t'] for k in ('btc_urca','btc_coboara','btc_sta')]))
print('active pe zi R4',round((A[:,14:]>=0).sum(0).mean(),1),'R5',round((A5[:,14:]>=0).sum(0).mean(),1))
vechi=set(json.load(open(W+'rez/final_dev.json'))['piete']); 
for n in ('R2','R3','R5'): pp_=R[n]['pe_piata_usd_zi']; print(n,'primele 24 de piețe %.2f, cele %d noi %.2f |'%(sum(v for k,v in pp_.items() if 'PF_'+k+'USD' in vechi),P.M-len(vechi),sum(v for k,v in pp_.items() if 'PF_'+k+'USD' not in vechi)),'cele mai bune:',list(pp_.items())[:12],'cele mai rele:',list(pp_.items())[-6:])
json.dump({n:R[n] for n in R},open(W+'rez/r_toate_%d.json'%Q,'w'),ensure_ascii=False); print(round(time.time()-t0,1),'s, memorie',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MB')
