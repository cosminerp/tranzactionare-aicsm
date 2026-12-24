"""Defect gasit la testul de reproducere: la monedele cu serie rupta (redenominare, suspendare), prima si finantarea perpetuului au mers numai la ultimul segment, deci lipsesc inainte de ruptura. Cat conteaza?"""
from final import *
M0=Lume('v4',CH); T=M0.T; f=panou('binance_prima_zilnic.csv.gz',['c'])['c'].reindex(T); n={}; lips=np.zeros((len(T),M0.N),bool)
from collections import Counter
c=Counter(p for p in M0.perp if p); dub=[p for p,k in c.items() if k>1]
for p in dub:
    for j in np.flatnonzero(M0.perp==p):
        a=np.isfinite(M0.vp[:,j]); g=a&~np.isfinite(M0.fb[:,j])&f[p].notna().to_numpy()&M0.E[:,j]; lips[:,j]=g
        if g.any(): n[str(M0.activ[j])]=(str(T[g][0].date()),str(T[g][-1].date()),int(g.sum()))
print('active cu prima/finantarea lipsa inainte de ruptura:',n); print('randuri atinse',int(lips.sum()),'din',int((M0.E&np.isfinite(M0.vp)).sum()),'cu perpetuu =',round(100*lips.sum()/(M0.E&np.isfinite(M0.vp)).sum(),2),'%'); d=(T<='2024-12-31'); print('din care pana in 2024',int(lips[d].sum()),', 2025-2026',int(lips[~d].sum()),'; in primele 100 Kraken',int((lips&(np.nan_to_num(M0.rk,nan=1e9)<=100)).sum()))
M,nm,nume,q,o,dk,db,Wk,Wb=construieste('12'); s=scoruri(M,nume); at=lips.any(0); s2=[np.where(at[None],np.nan,x) for x in s]; A=lambda x:round(36500*float(x.mean()),1); sh=lambda x:round(float(x.mean()/x.std()*365**.5),2); R={'active':n,'randuri_pct':round(100*float(lips.sum()/(M0.E&np.isfinite(M0.vp)).sum()),2)}
for pn in ('kraken','binance'):
    b=dk if pn=='kraken' else db; x,_=M.ruleaza(s2,pn,neted=1,**q); R[pn]={'de baza DEV':(A(b.net.loc[:'2024-12-31']),sh(b.net.loc[:'2024-12-31'])),'fara aceste monede DEV':(A(x.net.loc[:'2024-12-31']),sh(x.net.loc[:'2024-12-31'])),'de baza 2025-2026':(A(b.net.loc['2025':]),sh(b.net.loc['2025':])),'fara aceste monede 2025-2026':(A(x.net.loc['2025':]),sh(x.net.loc['2025':]))}; print(pn,R[pn],flush=True)
json.dump(R,open(L+'defect_segmente.json','w'),ensure_ascii=False,indent=1,default=str)
