import sys; sys.path.insert(0,"/home/claude/orch/stiri/livrare")
import pret as p,numpy as np,json
n,P,vol=p.incarca(True);E,mom=p.evenimente(n,P);E=E[E.s.map(lambda s:p.asset_class(s.split("/")[0])=="crypto")].reset_index(drop=True);E["zi"]=E.av//(24*p.H)
b="BTC/USD:USD";D=p.pregateste(E,mom,P,vol,lambda s:b);r=np.random.default_rng(1);o={}
for k in("vechi","reparat"):
  for h in p.OR:
    x=1e4*np.sign(E[k].to_numpy())*D["rel",h];ok=(E[k]!=0)&np.isfinite(x);g=[x[ok&(E.zi==z)] for z in E.zi[ok].unique()];
    m=[np.concatenate([g[i] for i in r.integers(0,len(g),len(g))]).mean() for _ in range(2000)];o[f"{k}/{h}h"]=[round(float(v),1) for v in np.quantile(m,[.025,.975])]
e=E.iloc[1000];i=int(-(-e.av//p.H)*p.H);print(e.s,e.av,i,P[e.s][i],P[e.s][i+6*p.H],D["brut",6][1000],np.log(P[e.s][i+6*p.H]/P[e.s][i]))
print(o);json.dump(o,open("/home/claude/orch/stiri/livrare/ic_zile.json","w"))
