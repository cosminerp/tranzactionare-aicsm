"""Probe izolate. Rulare din rădăcina copiei de audit cu python prudent.py. Nu citește date de pe computerul utilizatorului, nu folosește rețeaua."""
from types import SimpleNamespace
import numpy as np, pandas as pd, json, os, sys, tempfile
from pathlib import Path
src=Path('cercetare/orchestrator')
sys.path.insert(0,str(Path.cwd()))
sys.path.insert(0,str(src/'convingere/scripturi'))
import trepte as t
from pariuai.cont_ai import Serviciu
def snippet(path,start,end): return '\n'.join((src/path).read_text(encoding="utf-8").splitlines()[start-1:end])
with tempfile.TemporaryDirectory() as temp:
    t.P=temp+os.sep
    dt=np.arange("2024-12-20","2025-01-15",dtype='datetime64[D]'); shape=(len(dt),1)
    a=np.ones(shape); b=np.zeros(shape)
    for r1 in [0,.10]:
        r=b.copy();r[dt==np.datetime64("2025-01-01")]=r1
        np.savez(t.P+'probe.npz',u=a.astype(bool),s=a,x=a,r=r,c=b,f=b,v=a*.05,neutru=False,zile=dt)
        rows=t.tranzactii('probe'); dev=rows[rows.zi<=t.DEV]
        print('Randament 1 ianuarie',r1,'Randamente nenule decembrie',dev[dev.net!=0][["zi","net"]])
exec(snippet("cont_ai/fluxuri_baza.py",159,171))
idx=pd.date_range('2024-12-01',periods=32)
def serie(val):return pd.DataFrame({'PF_TESTUSD':val},index=idx)
kraken_zilnic=lambda **kwargs:dict(c=serie(100),o=serie(100),vol=serie(5000))
moneda=lambda x:x
fin_matrice=lambda *args: np.zeros((32,1))
for future in [10,100]:
    C=SimpleNamespace(_C={},_TREPTE=[(100,50)],spread_istoric_pb=lambda:serie([np.nan]*31+[future]))
    K=Kraken(idx)
    print("Future",future,"Dec31",K.spread[30,0],K.CT[30,0]*1e4,K.lichid[30,0])
exec(snippet('cont_ai/combina.py',12,20)); exec(snippet('cont_ai/combina.py',63,96));exec(snippet('cont_ai/cont_final.py',9,23)); LEVIER=3
dat=json.load(open('pariuai/cont_ai/istoric_surse.json'))
a,b={},{}
for s in ['trend_saptamanal','trend_btc_eth','model2']:
    src=dat[s]
    j=pd.date_range(pd.Timestamp('1970-01-01')+pd.Timedelta(days=src['de_la']),periods=len(src['net']))
    a[s]=pd.Series(src['net'],index=j)
    b[s]=pd.Series(src['expunere'],index=j)
    print(s, j[0],j[-1],len(j))
R=pd.DataFrame(a);E=pd.DataFrame(b).fillna(0);idx=R.index;R=R.to_numpy(); E=E.to_numpy()
M=ponderi(idx,R,E,['trend','trend','model'],tinta=.15)*np.array([1.,1.,.5])
for start,end in [('2025-01-01','2026-12-23'),('2022-07-13','2024-12-31')]:
 k=(idx>=start)&(idx<=end)
 r,f,st=cont_frana(idx[k],R[k],E[k],M[k]); print(start,len(r),36500*r.mean(),r.mean()/r.std()*365**.5, (r.cumsum().cummax()-r.cumsum()).max(), (M[k]*f[:,None]).mean(axis=0), r.groupby(r.index.year).sum(), np.unique(f))
idx=pd.date_range('2025-01-01',periods=3)
r,f,st=cont_frana(idx,np.array([[-.21],[.01],[.05]]), np.ones((3,1)),np.ones((3,1)))
print(r, f, st)
for delay,askn in [(1,.01),(1,100),(7,.01),(7,100)]:
    o={"id":1,"sim":"PF_TESTUSD","du":5,"mij":99.99,"tick":.01,"fel":"imediat","imediat_pb":6}
    s=Serviciu.__new__(Serviciu)
    s.executori={};s.fara={};s.cont=SimpleNamespace(capital=10000,ordine={1:o},verifica=lambda:None)
    s._scrie=lambda i,e: print('Pauza, cantitate, moment, eveniment',delay,askn,i,e) if e and e[0][0]=='umplere' else None
    s._evaluare=lambda: ("eval",{});s._finantare=lambda t:[]
    s._executor(o)
    for ts,a in [(100,100),(100+delay,110)]:
        s.cot={"PF_TESTUSD":{"oprita":False,"ts":ts,"bid":a-.02,"ask":a,"ultim":a,"ts_tranzactie":None,"bid_n":10,"ask_n":askn}}
        s._ordine_vii(ts)
