"""Comparatia cinstita cu modelul A, pe acelasi Kraken complet, aceeasi fereastra; si ce da jumatate-jumatate la risc egal. (Seiful meu e deja deschis; fluxul A e al coordonatorului.)"""
import sys; sys.path.insert(0,'/home/claude/orch/s_model2/cod')
from date_m2 import *
FX='/home/claude/orch/comun/fluxuri/'; L='/home/claude/orch/s_model2/lucru/'; ia=lambda n: pd.read_csv(FX+n+'.csv',index_col=0,parse_dates=True)
A,E=ia('model_A_kraken'),ia('model2'); sh=lambda r:round(float(r.mean()/r.std()*365**.5),2); R={}
def f(r): c=r.cumsum(); return {'net':round(36500*float(r.mean()),1),'vol':round(100*float(r.std())*365**.5,1),'sharpe':sh(r),'t':round(nw_t(r),2),'scadere':round(100*float((c.cummax().clip(lower=0)-c).max()),1),'regim':{k:v['net_an_pct'] for k,v in pe_regim(r,pana=pd.Timestamp('2026-12-23')).items()},'beta_btc':fata_de_btc(r,pana=pd.Timestamp('2026-12-23'))['beta'],'ani':{int(y):round(100*float(x.sum()),1) for y,x in r.groupby(r.index.year)}}
for et,(a,b) in {'DEV':('2022-07-13','2024-12-31'),'seif':('2025-01-01','2026-12-23'),'tot':('2022-07-13','2026-12-23')}.items():
    j=pd.concat([A.net.rename('A'),E.net.rename('M2')],axis=1).loc[a:b].dropna(); v=j.rolling(60,min_periods=30).std().shift(1); w=(.10/365**.5/v).clip(upper=3).fillna(.5); mix=(j*w).mean(axis=1); R[et]={'A':f(j.A),'MODEL2':f(j.M2),'corelatie_sapt':round(float(j.resample('W').sum().corr().iloc[0,1]),2),'jumatate-jumatate la risc egal (10% volatilitate fiecare)':f(mix),'A la risc 10%':f(j.A*w.A),'MODEL2 la risc 10%':f(j.M2*w.M2)}
    print(et); [print('  ',k,x) for k,x in R[et].items()]
json.dump(R,open(L+'fata_de_A.json','w'),ensure_ascii=False,indent=1)
