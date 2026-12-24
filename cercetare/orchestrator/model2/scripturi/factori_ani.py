"""DEV: Sharpe-ul pe ani al micului portofoliu al fiecarei trasaturi (rang x reziduu), pe toate pietele si numai pe universul Kraken. Diagnostic."""
from antreneaza_s import *
rows,s,B,P,nume,M=fa('v4'); T=M.T; d=pd.DataFrame(P,index=T,columns=nume)
z=np.load(L+'tablou_v4.npz'); r=z['rows']; f=pd.DatetimeIndex(np.load(L+'aux_v4.npz')['T'])[r//M.N]<=pd.Timestamp('2024-12-31'); r=r[f]; X=z['X'][f]; UK=(np.nan_to_num(M.rk,nan=1e9)<=100)[r//M.N,r%M.N]; a=list(M.activ); e=rezidual_zi(M.R,np.maximum(M.v60,.01),M.b1,M.b2,M.gama,a.index('BTC'),a.index('ETH'),M.fb)
PK,_=portofolii_trasaturi(X[UK],r[UK],M.N,len(T),e,np.ones(int(UK.sum()),np.float32),M.b1,M.bm); k=pd.DataFrame(PK,index=T,columns=nume).loc['2022-07-20':]
sh=lambda x:round(float(x.mean()/x.std()*365**.5),2)
o=pd.DataFrame({'tot':[sh(d[c]['2020':]) for c in nume],**{y:[sh(d[c][str(y)]) for c in nume] for y in range(2020,2025)},'K_tot':[sh(k[c]) for c in nume],**{f'K{y}':[sh(k[c][str(y)]) for c in nume] for y in (2022,2023,2024)}},index=nume)
print(o.sort_values('tot',key=abs,ascending=False).to_string())
