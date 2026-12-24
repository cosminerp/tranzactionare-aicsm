"""Rezultatele pe 16 piețe × 19 zile. Trei măsuri ale aceleiași reguli: s = sintetic (nu știe cel mai bun preț Kraken: prea pesimist), m = Binance la ms + cel mai bun preț știut (prea optimist cu umplerile „vechi”), t = numai marcajul Kraken."""
import json,numpy as np,sys
W='/home/claude/orch/s_formator/lucru/'
A=json.load(open(W+'rez/serie2.json')); B=json.load(open(W+'rez/serie3.json')); K=[k for k in A if A[k] and B.get(k)]; zz=np.array([k.rsplit('_',1)[1] for k in K]); pp=np.array([k.rsplit('_',1)[0][3:-3] for k in K])
def zi(x,g=zz):
    u=np.unique(g); s=np.array([x[g==a].sum() for a in u]); return s.mean(),s.mean()/s.std(ddof=1)*len(s)**.5
print(len(K),'zile-piață',len(set(zz)),'zile',len(set(pp)),'piețe. USD pe zi, toate piețele împreună (ordin 100 USD); t pe zile')
for v in ('R1','R2','R3'):
    for sursa,nume,c in ((A,'t|%s'%v,'numai marcaj, 1 s'),(B,'m|%s|100'%v,'Binance ms, 100 ms'),(B,'m|%s|250'%v,'Binance ms, 250 ms'),(B,'m|%s|1000'%v,'Binance ms, 1 s'),(B,'m|%s|3000'%v,'Binance ms, 3 s'),(A,'s|%s|250'%v,'sintetic, 250 ms'),(A,'s|%s|1000'%v,'sintetic, 1 s')):
        x=np.array([sursa[k][nume]['net'] for k in K]); m,t=zi(x); q=sursa[K[0]][nume]; e=''
        if 'i300' in q: y=np.array([sursa[k][nume]['i300']+sursa[k][nume]['e300'] for k in K]); m5,t5=zi(y); e=' | la 5 min %6.2f (t %5.2f); intrări %6.2f ieșiri %6.2f'%(m5,t5,np.mean([sursa[k][nume]['i300'] for k in K])*len(set(pp)),np.mean([sursa[k][nume]['e300'] for k in K])*len(set(pp)))
        nn=np.mean([sursa[k][nume]['n'] for k in K]); print('%s %-20s net %6.2f (t %5.2f) | intrări/zi-piață %5.2f%s'%(v,c,m,t,nn,e))
print('\nPe piață, USD/zi, R2: marcaj | Binance 250 ms | sintetic 250 ms')
for p in sorted(set(pp)): s=pp==p; print('  %-9s'%p,*['%6.2f'%np.mean([S[k][n]['net'] for k in np.array(K)[s]]) for S,n in ((A,'t|R2'),(B,'m|R2|250'),(A,'s|R2|250'))],'| R1',*['%6.2f'%np.mean([S[k][n]['net'] for k in np.array(K)[s]]) for S,n in ((A,'t|R1'),(B,'m|R1|250'),(A,'s|R1|250'))])
