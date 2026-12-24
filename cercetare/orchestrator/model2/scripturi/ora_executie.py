"""DEV: cat pierde modelul daca executia se face la 1, 2, 4, 8, 12 ore dupa miezul noptii UTC (preturi orare Kraken; numai contractele vii azi, singurele cu istoric orar)."""
from runda import *
M,S=incarca(); s=[S['ARB_7'],S['LIN_S']]; P=panou('kraken_orar.csv.gz',['o'])['o']; P=P[P.index<=pd.Timestamp('2025-01-01 23:00')]; kr=np.array([k if k in P.columns else '' for k in M.kraken]); are=kr!=''; rk0,RK0=M.rk,M.RK; M.rk=M.rang(np.where(M.kr&are[None],M.kvm,np.nan)); R={}
for h in (0,1,2,4,8,12):
    x=P[P.index.hour==h].copy(); x.index=x.index.floor('D'); x=x.reindex(M.T.append(pd.DatetimeIndex([M.T[-1]+pd.Timedelta(days=1)]))); o=np.full((len(M.T)+1,M.N),np.nan)
    for j,k in enumerate(kr):
        if k: o[:,j]=x[k].to_numpy()
    r=o[1:]/o[:-1]-1; M.RK=np.where(np.isfinite(RK0),np.where(np.isfinite(r),r,0.),np.nan); d,_=M.ruleaza(s,'kraken',neted=1,H=7.); f=fisa(d); R[h]={k:f[k] for k in ('net','sharpe','t','brut','sharpe_ani')}; print(h,'UTC',R[h],flush=True)
M.RK=RK0; d,_=M.ruleaza(s,'kraken',neted=1,H=7.); f=fisa(d); print('zilnic (deschiderea zilei)',f['net'],f['sharpe']); json.dump(R,open(L+'ora_executie.json','w'),indent=1,default=float)
