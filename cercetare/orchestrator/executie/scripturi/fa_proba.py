"""Bucata reală mică pentru teste: rândurile brute + rezultatele simulatorului C (sursa independentă) pe aceleași decizii."""
import csv,json; from baza import *
L='/home/claude/orch/s_executie/livrare/'; INC=6*3600; DUR=2700; out=[]; asteptat=[]
CF=[('15m',dict(T=900)),('5m',dict(T=300)),('60s_verificare',dict(T=1800,N=60)),('fix_10m',dict(T=600,N=0)),('treapta_5m',dict(T=300,treapta=1)),('renunta_1m',dict(T=60,renunta=1)),('scurt_1m',dict(T=60)),('imediat',dict(T=0)),('15m_optimist',dict(T=900,optim=1)),('15m_fara_ts_server',dict(T=900,regula=1))]
for s in ('NEAR','SOL'):
    p=Piata(s); x=np.load(W+'brut/%s.npy'%s); sec=(x[:,0]-SEC0).astype(int); k=(sec>=INC)&(sec<INC+DUR); y=x[k]
    for q in y: out.append([s,int(q[0]),q[1],q[2],q[5],round(q[8],3),round(q[6],3),round(q[3]*q[1],3),round(q[4]*q[2],3)])
    se=sec[k]; t=np.array([se[np.searchsorted(se,INC+60*m+7)] for m in range(0,14)],'i4')
    # cantitățile rotunjite la 3 zecimale intră și în simulator, ca să fie exact aceleași date
    p.qb=np.round(p.qb,3); p.qa=np.round(p.qa,3); p.ttr=np.round(p.ttr,3); p.tsrv=np.round(p.tsrv,3)
    for nume,kw in CF:
        for sens in (1,-1):
            r=simuleaza(p,t,sens,**kw)
            for i,t1 in enumerate(t): asteptat.append(dict(simbol=s,pas=p.tick,salt=p.salt,t=int(t1)+SEC0,sens=sens,politica=nume,tip=int(r['tip'][i]),secunde=int(r['texec'][i]-t1),mutari=int(r['mutari'][i]),cost=None if np.isnan(r['cost'][i]) else round(float(r['cost'][i]),9)))
with open(L+'proba_reala.csv','w',newline='') as f:
    w=csv.writer(f); w.writerow('simbol,sec,bid,ask,ultim,ts_tranzactie,ts_server,bid_usd,ask_usd'.split(',')); w.writerows(out)
json.dump(asteptat,open(L+'proba_reala.json','w'),separators=(',',':')); print(len(out),len(asteptat),{t:sum(a['tip']==t for a in asteptat) for t in (-1,0,1)})
