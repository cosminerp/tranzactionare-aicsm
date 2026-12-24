"""Punctul 5: formula fixată aplicată la cost_kraken.json, pe trepte; economia pe an la rotații de 5/20/100/400% pe zi. Scrie cost_kraken_executie.json."""
import sys; sys.path[:0]=['/home/claude/orch/comun','/home/claude/orch/s_executie/livrare']; import comun as cm, numpy as np, pandas as pd, json, executie as E
from baza import pf
P=cm.panou('kraken_zilnic.csv.gz',['c'])['c'].iloc[-31:]; r=np.log(P).diff().iloc[1:]*1e4; sd=np.sqrt((r**2).mean()); n=r.notna().sum()
C=json.load(open(cm.D+'cost_kraken.json'))['piete']; M=json.load(open('pe_piete.json'))['piete']; mas={pf(k):v for k,v in M.items()}
vm=np.nanmedian([E.vol_ora_din_zi(sd[k]) for k in C if n.get(k,0)>=15]); rows=[]
for k,v in C.items():
    s=v['spread_pb']; vo=E.vol_ora_din_zi(float(sd[k])) if n.get(k,0)>=15 else float(vm); im=E.cost_latura_imediat(s); pa=E.cost_latura_pasiv(s,vo); tau=E.timp_asteptare_min(s,vo); x=s/vo
    # extrapolare pentru spread mare: aceeași formulă, fără poarta „fără dovezi”, cu limită 15 și 120 min
    ex=lambda T:im-(1-np.exp(-T/tau))*(im-max(2.85+.4*s+.0065*vo,im-3)); dov='masurat' if k in mas else ('formula' if pa<im else 'fara dovezi: imediat')
    rows.append(dict(piata=k,moneda=v['moneda'],volum_usd_zi=v['volum_median_30z_usd'],spread_pb=s,vol_ora_pb=round(vo,1),imediat_pb=round(im,2),pasiv_pb=round(min(pa,im),2),economie_pb=round(im-min(pa,im),2),asteptare_min=round(tau,2),umplut_15min_pct=round(100*(1-np.exp(-15/tau)),1),extrapolat_15min_pb=round(ex(15),2),extrapolat_120min_pb=round(ex(120),2),dovada=dov))
d=pd.DataFrame(rows); d['tr']=pd.cut(d.spread_pb,[0,2,5,10,18,40,1e9],labels=['sub 2','2-5','5-10','10-18','18-40','peste 40'],right=False)
print('vol mediana folosita cand lipsesc zile',round(vm,1)); T={}
for a,g in d.groupby('tr',observed=True):
    q=dict(piete=len(g),masurate_direct=int((g.dovada=='masurat').sum()),fara_dovezi=int(g.dovada.str.startswith('fara').sum()),volum_median_mii_usd=round(float(g.volum_usd_zi.median()/1e3)),spread_median_pb=round(float(g.spread_pb.median()),2),imediat_pb=round(float(g.imediat_pb.mean()),2),pasiv_pb=round(float(g.pasiv_pb.mean()),2),economie_pb=round(float(g.economie_pb.mean()),2),asteptare_mediana_min=round(float(g.asteptare_min.median()),2),extrapolat_120min_pb=round(float(g.extrapolat_120min_pb.mean()),2))
    q['economie_pct_an']={'%d%%/zi'%x:round(x/100*q['economie_pb']*3.65,1) for x in (5,20,100,400)}; q['cost_imediat_pct_an']={'%d%%/zi'%x:round(x/100*q['imediat_pb']*3.65,1) for x in (5,20,100,400)}; q['cost_pasiv_pct_an']={'%d%%/zi'%x:round(x/100*q['pasiv_pb']*3.65,1) for x in (5,20,100,400)}
    T[a]=q; print(a,q)
json.dump(dict(nota='pb pe latură, cu comision. imediat = 5 + spread/2 + 0,2 alunecare (300 USD); pasiv = formula prudentă din executie.py, limită 15 min; „fara dovezi: imediat” = nu contați pe economie. extrapolat_* = aceeași formulă dincolo de ce am măsurat, numai orientativ. volatilitatea pe oră = 0,137 × abaterea zilnică pe ultimele 30 de zile.',trepte=T,piete={x.pop('piata'):x for x in d.drop(columns='tr').to_dict('records')}),open('/home/claude/orch/s_executie/livrare/cost_kraken_executie.json','w'),indent=1,ensure_ascii=False)
print(d[d.dovada=='masurat'][['moneda','spread_pb','vol_ora_pb','imediat_pb','pasiv_pb']].assign(real=[mas[k]['pasiv_pb'] for k in d[d.dovada=='masurat'].piata],real_im=[mas[k]['imediat_pb'] for k in d[d.dovada=='masurat'].piata]).to_string())
print(d.dovada.value_counts())
