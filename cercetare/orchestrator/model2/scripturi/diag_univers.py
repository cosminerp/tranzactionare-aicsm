"""DEV, aceeasi perioada (din 13.07.2022): de ce e Kraken mai slab? Acelasi scor, universuri diferite, preturi Binance si costul Kraken/dupa rang."""
from runda import *
M,S=incarca(); s=[S['ARB_7'],S['LIN_S']]; rb=M.rb.copy(); d0=M.d0k; K1=np.nan_to_num(M.rk,nan=1e9)<=100; B1=np.nan_to_num(rb,nan=1e9)<=100; KR=M.kr; spb=M.spb['binance'].copy(); sk=M.spb['kraken']; P0=M.R
def pe(nm,U,rg=None,top=400,cost_k=True):
    M.rb=M.rang(np.where(U,M.volm if rg is None else rg,np.nan)); M.spb['binance']=np.where(M.kr,sk,spb) if cost_k else spb; d,W=M.ruleaza(s,'binance',top=top,d0=d0,neted=1,H=7.); d=d.loc['2022-07-13':]; f=fisa(d); f['g']=round(36500*float((d.brut+d.fin).mean()),1); print(f"{nm:52s} n {f['piete']:3d} brut+fin {f['g']:5.1f} cost {f['cost']:4.1f} net {f['net']:6.1f} Sh {f['sharpe']:5.2f} ani {f['sharpe_ani']} regim {f['regim']}",flush=True); M.rb=rb; M.spb['binance']=spb; return d
b=pe('Binance top 100',B1,cost_k=False); pe('Binance top 100, cost Kraken unde e listat',B1); k=pe('Kraken top 100 (volum Kraken)',K1); pe('Kraken listate, primele 100 dupa volum Binance',np.nan_to_num(M.rang(np.where(KR,M.volm,np.nan)),nan=1e9)<=100); pe('toate Kraken',KR)
pe('Binance top 100 si listate pe Kraken',B1&KR); pe('Binance top 100, NElistate pe Kraken',B1&~KR); pe('Kraken top 100, in afara de Binance top 100',K1&~B1); pe('Binance top 200',np.nan_to_num(rb,nan=1e9)<=200)
rng=np.random.default_rng(3); v=[]
nk=int(K1[d0+30:].sum(1).mean()); print('corelatie zilnica Binance/Kraken',round(float(pd.concat([b.net,k.net],axis=1).corr().iloc[0,1]),2))
# 12 universuri aleatorii de aceeasi marime din Binance top 200
B2=np.nan_to_num(rb,nan=1e9)<=200; nz=K1.sum(1)
for q in range(12):
    u=rng.random(M.N)[None]*np.ones((len(M.T),1)); r=M.rang(np.where(B2,u,np.nan)); d=None; M.rb=M.rang(np.where(r<=nz[:,None],M.volm,np.nan)); d,_=M.ruleaza(s,'binance',top=400,d0=d0,neted=1,H=7.); M.rb=rb; x=d.net.loc['2022-07-13':]; v.append(float(x.mean()/x.std()*365**.5))
print('12 universuri aleatorii din Binance top 200, aceeasi marime: Sharpe mediu',round(np.mean(v),2),'min',round(min(v),2),'max',round(max(v),2))
