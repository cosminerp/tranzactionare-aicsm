import numpy as np, json
L={x['base']:x for x in json.load(open('/home/claude/orch/date/kraken_instrumente.json')) if x['type']=='flexible_futures' and x['symbol'].startswith('PF_')}
pf={x['symbol']:x for x in json.load(open('/home/claude/orch/date/kraken_instrumente.json'))}
import glob,os
print('simbol tick  neintreg(bid/ask/ult)  spread_pasi med/p10  %spread>=2pasi  %L1<100/300/500 USD  srv: primit-srv min/p1/p50  ult in afara [bid,ask] >10pb')
for f in sorted(glob.glob('brut/*.npy')):
    s=os.path.basename(f)[:-4]; x=np.load(f); 
    ins=pf.get('PF_%sUSD'%{'BTC':'XBT'}.get(s,s)); 
    if ins is None: print(s,'fara instrument'); continue
    tk=ins['tickSize']; b,a,u=x[:,1],x[:,2],x[:,5]
    ni=[np.mean(np.abs(z/tk-np.round(z/tk))>1e-3) for z in (b,a,u)]
    sp=np.round((a-b)/tk); mid=(a+b)/2
    qa=x[:,4]*a; qb=x[:,3]*b; q=np.concatenate([qa,qb])
    ds=x[:,9]-x[:,6]
    out=np.maximum(np.maximum(b-u,u-a),0)/mid*1e4
    print('%-7s %-7g %.4f %.4f %.4f | %4.0f %3.0f | %.2f | %.2f %.2f %.2f | %.2f %.2f %.2f | %.4f max %.0f'%(s,tk,*ni,np.median(sp),np.percentile(sp,10),(sp>=2).mean(),(q<100).mean(),(q<300).mean(),(q<500).mean(),np.nanmin(ds),np.nanpercentile(ds,1),np.nanmedian(ds),(out>10).mean(),out.max()))
