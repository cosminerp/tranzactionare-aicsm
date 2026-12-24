"""DEV Kraken: ce se pierde daca ordinele sub 10 USD nu se dau, dupa cat din contul de 10.000 USD primeste sursa."""
from runda import *
M,S=incarca(); s=[S['ARB_7'],S['LIN_S']]; g=simuleaza.__globals__; p0=pas; R={}
for cota in (1.,.5,.3,.2,.1):
    m=10/(10000*cota)
    def pm(wt,k,w,c,v,H): x=p0(wt,k,w,c,v,H); return np.where((np.abs(x-w)<m)&(x!=0),w,x)
    g['pas']=pm; d,_=M.ruleaza(s,'kraken',neted=1,H=7.); g['pas']=p0; f=fisa(d); R[cota]={k:f[k] for k in ('net','sharpe','cost','rotatie_zi_pct','ordine_zi','expunere')}; print('cota',cota,'ordin minim',round(100*m,2),'% din sursa',R[cota],flush=True)
json.dump(R,open(L+'ordin_minim.json','w'),default=float)
