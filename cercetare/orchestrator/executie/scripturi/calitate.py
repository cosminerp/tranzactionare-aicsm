import numpy as np, glob, os, json
O='brut/'
L=json.load(open('/home/claude/orch/date/kraken_instrumente.json')); cost=json.load(open('/home/claude/orch/date/cost_kraken.json'))['piete']
I={}
for x in L:
    I.setdefault(x['base'],[]).append((x['symbol'],x['tickSize'],x['type']))
inv={v['moneda']:k for k,v in cost.items()}
for f in sorted(glob.glob(O+'*.npy')):
    s=os.path.basename(f)[:-4]; x=np.load(f); sec=x[:,0]; d=np.diff(sec); bid,ask,u=x[:,1],x[:,2],x[:,5]
    tick=min(np.abs(np.diff(np.unique(np.round(np.concatenate([bid[:20000],ask[:20000]]),10)))).min(),9e9)
    g=d[d>12]; 
    # sincron ultim / tranzactie
    tt=x[:,8]; ts=x[:,6]; ch=np.flatnonzero(np.diff(tt)>0)+1
    du=np.diff(u)!=0
    lag=(ts[ch]<tt[ch]).mean() if len(ch) else np.nan
    # la rândurile cu tranzactie noua: ultim se schimba la acelasi rand?
    same=du[ch-1].mean() if len(ch) else np.nan
    # ultim schimbat fara tranzactie noua
    chu=np.flatnonzero(du)+1; fara=(np.diff(tt)[chu-1]<=0).mean() if len(chu) else np.nan
    vt=(sec[ch]-tt[ch]); 
    print('%-8s n=%6d zile=%.2f goluri>12s: %3d (max %6d, 12-60s:%d, 60-600:%d) med_dt=%.0f pas=%g instr=%s cost_spr=%s lagTick=%.3f ultSchimb=%.2f ultFaraTr=%.3f varstaTr p50/p90=%.1f/%.1f'%(s,len(x),len(x)/86400,len(g),d.max() if len(d) else 0,((d>12)&(d<=60)).sum(),((d>60)&(d<=600)).sum(),np.median(d),tick,I.get(s,inv.get(s)),(cost.get(inv.get(s)) or {}).get('spread_pb'),lag,same,fara,np.percentile(vt,50) if len(vt) else np.nan,np.percentile(vt,90) if len(vt) else np.nan))
