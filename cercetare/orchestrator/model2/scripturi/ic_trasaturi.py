"""Diagnostic pe DEV: corelatia de rang a fiecarei trasaturi cu tinta, pe ani, in universul tranzactionat."""
from evalueaza import *
et=sys.argv[1] if len(sys.argv)>1 else 'v2'
M=Lume(et); z=np.load(L+f'tablou_{et}.npz'); nume=list(z['nume']); rows=z['rows']; N=M.N; zi,ac=rows//N,rows%N; f=(M.T[-1]>=pd.DatetimeIndex(np.load(L+f'aux_{et}.npz')['T'])[zi]); rows,zi,ac=rows[f],zi[f],ac[f]; X=z['X'][f]; y=np.mean([z[f'y{h}'][f] for h in (3,7,14,28)],0)
f28=zi<len(M.T)-30; an=M.T.year.to_numpy()[zi]
G=json.loads(str(z['G'])); gr={k:g for g,v in G.items() for k in v}
def ic(m,x):
    k=m&np.isfinite(x)&np.isfinite(y)&f28; q=pd.DataFrame({'d':zi[k],'x':x[k],'y':y[k]}); q['x']=q.groupby('d').x.rank(); q['y']=q.groupby('d').y.rank(); g=q.groupby('d'); n=g.size(); q['x']-=g.x.transform('mean'); q['y']-=g.y.transform('mean'); q['xy']=q.x*q.y; q['xx']=q.x**2; q['yy']=q.y**2; s=q.groupby('d')[['xy','xx','yy']].sum(); i=(s.xy/np.sqrt(s.xx*s.yy))[n>=20]; i.index=M.T[i.index]; return i
UB=(np.nan_to_num(M.rb,nan=1e9)<=100)[zi,ac]; UK=(np.nan_to_num(M.rk,nan=1e9)<=100)[zi,ac]&(zi>=M.d0k)
R=[]
for j,k in enumerate(nume):
    b=ic(UB,X[:,j]); kk=ic(UK,X[:,j]); w=b.resample('W').mean(); w2=kk.resample('W').mean()
    R.append(dict(grup=gr[k][:4],tr=k,B=b.mean(),tB=nw_t(w,6),K=kk.mean(),tK=nw_t(w2,6),**{f'b{y}':b[b.index.year==y].mean() for y in range(2020,2025)},**{f'k{y}':kk[kk.index.year==y].mean() for y in range(2022,2025)}))
r=pd.DataFrame(R); pd.set_option('display.width',220); pd.set_option('display.max_rows',100); print(r.round(3).sort_values('tB',key=abs,ascending=False).to_string(index=False)); r.to_csv(L+f'ic_{et}.csv',index=False)
for nm in ('LIN_MULTI','ARB_MULTI','ARB_7'):
    S=M.scor(f's_{nm}.npz')[0][zi,ac]; b,kk=ic(UB,S),ic(UK,S); print(nm,'IC Binance',round(b.mean(),4),'t',round(nw_t(b.resample('W').mean(),6),2),{y:round(b[b.index.year==y].mean(),3) for y in range(2020,2025)},'Kraken',round(kk.mean(),4),round(nw_t(kk.resample('W').mean(),6),2),{y:round(kk[kk.index.year==y].mean(),3) for y in range(2022,2025)})
