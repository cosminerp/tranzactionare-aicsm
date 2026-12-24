"""Citește bazele la secundă (numai citire) și le pune în numpy, câte un fișier pe simbol. Fără nicio măsurătoare de cost."""
import sqlite3, glob, numpy as np, os, time, json
D='/mnt/user-data/uploads/d/AITrading/date/scalp/zi/'; O='/home/claude/orch/s_executie/lucru/brut/'; os.makedirs(O,exist_ok=True)
F=[D+'2026-12-%d.db'%z for z in (20,21,22,23)]; t0=time.time(); per={}
TAIERE=1798070400   # 24.12.2026 00:00 UTC
for f in F:
    c=sqlite3.connect('file:%s?mode=ro&immutable=1'%f,uri=True); S=[r[0] for r in c.execute('select distinct simbol from l1')]
    ix={s:i for i,s in enumerate(S)}; n=c.execute('select count(*) from l1').fetchone()[0]; a=np.empty((n,11)); k=0
    cur=c.execute('select sec,simbol,bid,ask,bid_cant,ask_cant,ultim,ts_server,ts_cotatie,ts_tranzactie,primit,control from l1 order by sec')
    si=np.empty(n,'i2')
    while True:
        R=cur.fetchmany(50000)
        if not R: break
        m=len(R); a[k:k+m]=np.array([[r[0]]+[np.nan if x is None else x for x in r[2:]] for r in R],float)[:,:11]; si[k:k+m]=[ix[r[1]] for r in R]; k+=m
    # coloane: sec,bid,ask,qb,qa,ultim,ts_server,ts_cotatie,ts_tranzactie,primit,control
    for s,i in ix.items(): per.setdefault(s,[]).append(a[si==i])
    print(f[-13:],n,round(time.time()-t0,1),flush=True); c.close(); del a
for s,L in per.items():
    x=np.concatenate(L); x=x[x[:,0]<TAIERE]; assert (np.diff(x[:,0])>0).all(); np.save(O+s.split('/')[0]+'.npy',x)
print(len(per),'simboluri',round(time.time()-t0,1))
