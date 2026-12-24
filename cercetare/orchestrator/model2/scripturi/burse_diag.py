"""De unde vine castigul mare de la OKX? Pe monede; aceleasi pozitii la preturi Binance; cat de vechi/zgomotoase sunt preturile OKX."""
from doua_burse import *
X=pd.read_pickle(L+'doua_burse.pkl'); a='2026-07-11'; RB=W(M.R).astype(float); BAN=np.isfinite(RB); i0=int(np.searchsorted(zi,pd.Timestamp(a))); s=slice(i0,m-1)
g=np.isfinite(ROx)&BOx&np.vstack([BOx[1:],BOx[-1:]])&BAN; x,y=ROx[s][g[s]],RB[s][g[s]]; print('randament zilnic OKX (01:00-01:00) fata de Binance (00:00-00:00): corelatie',round(float(np.corrcoef(np.clip(x,-1,2),np.clip(y,-1,2))[0,1]),3),'abaterea diferentei pb',round(1e4*float(np.std(np.clip(x-y,-.5,.5))),0)); g2=np.isfinite(RKx)&BKx&BAN&W(M.kr); x,y=RKx[s][g2[s]],RB[s][g2[s]]; print('la Kraken: corelatie',round(float(np.corrcoef(np.clip(x,-1,2),np.clip(y,-1,2))[0,1]),3),'abaterea diferentei pb',round(1e4*float(np.std(np.clip(x-y,-.5,.5))),0))
for k in ('U100','O100','K100'):
    q,w,v=X[k]; po=np.where(v,w*np.nan_to_num(ROx),0)[s].sum(0); pb=np.where(v,w*np.nan_to_num(RB),0)[s].sum(0); kk=np.where(~v,w*np.nan_to_num(RKx),0)[s].sum(0); kb=np.where(~v,w*np.nan_to_num(RB),0)[s].sum(0); n=m-1-i0; an=36500/n
    print(f"{k}: brut din OKX la preturi OKX {an*po.sum():.1f}, la preturi Binance {an*pb.sum():.1f} | brut din Kraken la preturi Kraken {an*kk.sum():.1f}, la Binance {an*kb.sum():.1f}")
    if k!='K100':
        o=np.argsort(-np.abs(po)); print('   cele mai mari contributii OKX (puncte de procent pe fereastra: la OKX / la Binance; pondere medie %)',[(nm[i],round(100*po[i],1),round(100*pb[i],1),round(100*float(np.where(v,w,0)[s][:,i].mean()),2)) for i in o[:16]]); print('   monede cu pozitie la OKX',int((po!=0).sum()),'pe plus %',round(100*float((po[po!=0]>0).mean())))
