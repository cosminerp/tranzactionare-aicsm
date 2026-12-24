"""Cât timp avem: la intrările presupuse din tranzacții (sim3), când a început Binance să se miște împotriva noastră și ce rămâne dacă ne retragem în 100 ms / 250 ms / 1 s / 3 s."""
import json,numpy as np
W='/home/claude/orch/s_formator/lucru/'; A=json.load(open(W+'rez/serie2.json')); K=[k for k in A if A[k]]; lipsa=[k for k in A if not A[k]]; print('zile-piață fără calcul:',len(lipsa),sorted({k.rsplit('_',1)[0][3:-3] for k in lipsa}),lipsa[:4])
nzile=len({k.rsplit('_',1)[1] for k in K})
for v in ('R1','R2','R3'):
    Z={c:np.concatenate([np.array(A[k]['b|'+v][c],float) for k in K]) for c in ('usd','sig','w','F0','F100','F250','F500','F1000','F2000','F3000','F5000','y60','y300','y1800')}; g=Z['y300']*Z['usd']/1e4; n=len(g); mis=Z['F3000']-Z['F0']; prag=np.maximum(5,Z['sig'])
    print('\n%s: %d intrări, câștig la 5 min %.2f USD/zi (16 piețe)'%(v,n,g.sum()/nzile)); print('  Mișcarea Binance împotriva noastră în ultimele 3 s:')
    for a,b in ((-1e9,-5),(-5,2),(2,5),(5,10),(10,20),(20,1e9)): s=(mis>=a)&(mis<b); print('    %6s–%-5s pb: %4.0f%% din intrări, %6.1f pb pe USD, %6.2f USD/zi'%(a if a>-1e8 else 'sub',b if b<1e8 else 'peste',100*s.mean(),g[s].sum()/max(Z['usd'][s].sum(),1)*1e4,g[s].sum()/nzile))
    # semnalul de retragere (mișcare ≥ max(5 pb, 1 sigma) față de acum 3 s) era deja aprins cu dt înainte de val?
    ap={dt:(Z['F3000']-Z['F%d'%dt])>=prag for dt in (0,100,250,500,1000,2000)}
    s=ap[0]; print('  semnal aprins până la val: %.0f%% din intrări, valoarea lor %.2f USD/zi. Cu cât timp înainte (din ele): ≥100 ms %.0f%%, ≥250 ms %.0f%%, ≥500 ms %.0f%%, ≥1 s %.0f%%, ≥2 s %.0f%%'%(100*s.mean(),g[s].sum()/nzile,*[100*(ap[dt]&s).sum()/max(s.sum(),1) for dt in (100,250,500,1000,2000)]))
    for dt in (100,250,500,1000): r=ap[dt]; print('     retragere în %4d ms: scăpăm de %3d intrări (%.2f USD/zi), rămân %d cu %.2f USD/zi (%.1f pb)'%(dt,r.sum(),g[r].sum()/nzile,(~r).sum(),g[~r].sum()/nzile,g[~r].sum()/Z['usd'][~r].sum()*1e4))
