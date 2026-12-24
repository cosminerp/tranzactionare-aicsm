"""Observație: costul în prima jumătate de oră după 00:00 UTC (când intră strategiile zilnice) și pe ore ale zilei."""
from analiza import *
R=incarca(); s=R['spr'].astype(float); b=R['bloc']; c=R['3_asteapta_15m|c|cost'].astype(float); ci=R['1_imediat|c|cost'].astype(float); sec=R['t']%86400; tr=np.digitize(s,[2,5,10]); o={}
for nume,k in (('00:00-00:10 UTC',sec<600),('00:10-00:30',(sec>=600)&(sec<1800)),('00:30-01:00',(sec>=1800)&(sec<3600)),('restul zilei',sec>=3600),('14:00-16:00 (deschiderea SUA)',(sec>=14*3600)&(sec<16*3600))):
    if k.sum()==0: print(nume,'fara date'); continue
    z=np.bincount(R['zi'][k],minlength=4); a,e=med(c,b,k) ; i,_=med(ci,b,k); d,ed=med(ci-c,b,k); o[nume]=[int(k.sum()),round(float(i),2),round(float(a),2),round(float(d),2),round(float(ed),2)]
    print('%-30s n=%6d pe zile %s imediat %.2f pasiv %.2f economie %.2f±%.2f | spread mediu la decizie %.2f fata de mediana pe 30 min %.2f'%(nume,k.sum(),z,i,a,d,ed,R['spr0'][k].mean(),s[k].mean()))
h=[]; 
for x in range(24):
    k=sec//3600==x; h.append((x,round(float((ci-c)[k].mean()),2)))
print('economia pe ora zilei (UTC):',h); o['pe_ora_utc']=h; json.dump(o,open(W+'miezul.json','w'),ensure_ascii=False)
