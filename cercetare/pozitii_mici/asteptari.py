import sys; sys.argv=['x']
from prudent3 import *
import json
x=ruleaza3(1.7)['net']; x=x-x.mean()*.5; nr=20000; i=np.random.default_rng(5).integers(0,len(x)-20,(nr,19)); y=x[(i[:,:,None]+np.arange(20)).reshape(nr,-1)[:,:365]]; e=np.zeros(nr); v=np.zeros(nr); op=np.zeros(nr,bool); o={}
for d in range(365):
    dd=v-e; q=np.ones(nr)
    for l,k in sorted(TR): q=np.where(dd>=l,k,q)
    e=e+np.where(op,0,y[:,d]*q); v=np.maximum(v,e); op|=(v-e)>=.20
    if d+1 in (28,91,182,364): o[str((d+1)//7)]=dict(minus_pct=int(round(100*(e<0).mean())),de_la_pct=round(100*float(np.quantile(e,.1)),1),pana_la_pct=round(100*float(np.quantile(e,.9)),1))
print(json.dumps(dict(an_pct=round(100*e.mean(),1),oprit_pct=round(100*op.mean(),1),sharpe=round(float(x.mean()/x.std()*AN),2),osc_an=round(100*float(x.std()*AN),1),zi_usd=round(1e4*float(x.std())),sapt=o)))
