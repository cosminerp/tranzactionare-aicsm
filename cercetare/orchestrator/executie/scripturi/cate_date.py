"""Câte date ne trebuie pentru piețele cu spread peste 20 pb: împrăștierea costului pe un ordin și pe o oră de piață, raportată la spread."""
from analiza import *
R=incarca(); s=R['spr'].astype(float); v=R['vol'].astype(float); c=R['3_asteapta_15m|c|cost'].astype(float); dt=R['3_asteapta_15m|c|dt']/60.; tr=np.digitize(s,[2,5,10]); ci=R['1_imediat|c|cost'].astype(float)
for i,e in enumerate(('<2','2-5','5-10','>10')):
    k=tr==i; key=np.char.add(R['sim'][k].astype(str),np.char.add('|',(R['bloc'][k]).astype(str))); u,inv,n=np.unique(key,return_inverse=True,return_counts=True); d=(ci-c)[k]; m=np.bincount(inv,d)/n; ok=n>=60
    print(e,'abatere pe ordin/spread %.2f'%(np.std((ci-c)[k])/s[k].mean()),'abatere pe ora-piata %.2f pb (%.2f x spread), ore-piata %d'%(m[ok].std(),m[ok].std()/s[k].mean(),ok.sum()),'asteptare %.2f min'%dt[k].mean(), 'episoade independente/ora ~ %.1f'%((np.std(d)/m[ok].std())**2))
