"""G4 (Bybit: interes deschis, raport LONG/SHORT), numai pe LIN-S si numai ca diagnostic: datele lipsesc la 96% din contractele scoase intre timp, deci NU pot intra in LightGBM (absenta = 'va fi scos')."""
from antreneaza_s import *
import warnings; warnings.filterwarnings('ignore')
M=Lume('v4'); n,N=len(M.T),M.N; baza={}
for i,a in enumerate(M.activ):
    if M.perp[i]: baza[baza_mult(M.perp[i])[0]]=(i,baza_mult(M.perp[i])[1])
def pan(f,col,lag):
    t=pd.read_csv(D+f); t['zi']=pd.to_datetime(t.ts,unit='ms').dt.floor('D')+pd.Timedelta(days=lag); t=t[t.zi<='2024-12-31']; x=t.groupby(['zi','simbol'])[col].last().unstack().reindex(M.T); m=np.full((n,N),np.nan)
    for c in x.columns:
        b,k=baza_mult(c)
        if b in baza: m[:,baza[b][0]]=x[c].to_numpy()*(k if col=='oi' else 1)
    return pd.DataFrame(m)
oi=pan('bybit_interes_deschis.csv.gz','oi',0); lg=pan('bybit_long_short.csv.gz','long',1); el=pd.DataFrame(M.E); z=np.load(L+'tablou_v4.npz'); T0=pd.DatetimeIndex(np.load(L+'aux_v4.npz')['T']); rows=z['rows']; f=T0[rows//N]<=pd.Timestamp('2024-12-31'); rows=rows[f]; X=z['X'][f]; nume=list(z['nume'])
c=pd.DataFrame(np.cumprod(1+np.nan_to_num(M.R),0)); lo=np.log(oi.where(oi>0)); vt=pd.DataFrame(np.nan_to_num(M.vs)+np.nan_to_num(M.vp)); r7=pd.DataFrame(np.full((n,N),np.nan)); r7.values.ravel()[rows]=X[:,nume.index('rb7')]
F={'oi1':lo.diff(1),'oi7':lo.diff(7),'oi30':lo.diff(30),'oivol':lo-lo.rolling(60,min_periods=30).mean()-(np.log(vt.where(vt>0).rolling(7).mean())-np.log(vt.where(vt>0).rolling(60,min_periods=30).mean())),'ls':lg.rolling(3,min_periods=1).mean(),'lsd':lg.rolling(3,min_periods=1).mean()-lg.rolling(30,min_periods=10).mean()}
F['oidiv']=lo.diff(7).where(el).rank(axis=1,pct=True)-.5-r7
G=np.stack([(q.where(el).rank(axis=1,pct=True)-.5).to_numpy(np.float32).ravel()[rows] for q in F.values()],1); G=np.nan_to_num(G); print('acoperire G4 in randurile DEV cu perpetuu %',round(100*float((G[:,1]!=0).mean()),1))
w=greutati(rows,N,X[:,nume.index('rangvol')]); a=list(M.activ); e=rezidual_zi(M.R,np.maximum(M.v60,.01),M.b1,M.b2,M.gama,a.index('BTC'),a.index('ETH'),M.fb); cap=luni(M.T,'2020-01-01','2024-12-31')
viu=np.array([bool(M.perp[i]) and baza_mult(M.perp[i])[0] in set(baza_mult(s)[0] for s in pd.read_csv(D+'bybit_long_short.csv.gz',usecols=['simbol']).simbol.unique()) for i in range(N)])
P,nz=portofolii_trasaturi(G,rows,N,n,e,w,M.b1,M.bm); sh=lambda x:round(float(x.mean()/x.std()*365**.5),2); d=pd.DataFrame(P,index=M.T,columns=list(F)); print(pd.DataFrame({k:{'2021-24':sh(d[k]['2021':]),**{y:sh(d[k][str(y)]) for y in range(2021,2025)}} for k in F}).T.to_string())
for nm,XX in (('fara G4',X),('cu G4',np.concatenate([X,G],1))):
    s,B,_=scor_lin_s(XX,rows,N,M.T,e,w,M.b1,M.bm,cap); np.savez(L+'tmp_g4.npz',rows=rows,s=s); S=M.scor('tmp_g4.npz',et='v4'); rk,rb=M.rk,M.rb
    for et in ('tot','numai vii azi'):
        if et!='tot': M.rk=M.rang(np.where(M.kr&viu[None],M.kvm,np.nan)); M.rb=M.rang(np.where(M.bi&viu[None],M.volm,np.nan))
        q=[fisa(M.ruleaza(S,pn,neted=1,H=7.)[0]) for pn in ('kraken','binance')]; print(nm,et,'Kraken',q[0]['net'],q[0]['sharpe'],q[0]['sharpe_ani'],'Binance',q[1]['net'],q[1]['sharpe'],q[1]['sharpe_ani'],flush=True)
    M.rk,M.rb=rk,rb
