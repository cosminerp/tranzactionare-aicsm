"""Citește fișierele sosite, pe piață, și le salvează compact: DEV în npz/, tot (cu seiful) în seif_inchis/ (nu se deschide înainte de alegere).
Folosire: greu python3 incarca.py   (prelucrează numai ce e nou)"""
import os,sys,json,gzip,time,numpy as np,pandas as pd
D='/home/claude/orch/date/formator/'; W='/home/claude/orch/s_formator/lucru/'; T0=1790812800; NZ=84; NM=NZ*1440; NDEV=53*1440; TDEV=(T0+NDEV*60)*1000; TFIN=(T0+NM*60)*1000
INST={x['symbol']:x for x in json.load(open('/home/claude/orch/date/kraken_instrumente.json'))}
FEL={}
def fel(s):
    c=s.astype('category'); return c.cat.codes.to_numpy('i1'),list(map(str,c.cat.categories))
def loc_asezare(ts,mts,mup,pt,sens):
    """Ora de la care ordinul care aștepta stă la prețul acesta. maker_upd se schimbă și la umplerea parțială: atunci păstrăm ora de dinainte."""
    n=len(ts); o=np.lexsort((np.arange(n),mts,sens)); pl=mup.copy(); part=np.zeros(n,bool)
    m,s,p,t,u=mts[o],sens[o],pt[o],ts[o],mup[o]; r=pl[o].copy(); pa=np.zeros(n,bool)
    acelasi=np.r_[False,(m[1:]==m[:-1])&(s[1:]==s[:-1])&(p[1:]==p[:-1])]
    prev=np.r_[False,(u[1:]==t[:-1])|(u[1:]==u[:-1])]          # ultima modificare = umplerea precedentă a aceluiași ordin
    k=np.flatnonzero(acelasi&prev)
    for i in k: r[i]=r[i-1]; pa[i]=True
    pl[o]=r; part[o]=pa; return pl,part
def una(pf):
    f=D+pf+'_executii.csv.gz'; g=D+pf+'_binance.csv.gz'; h=D+pf+'_minut.csv.gz'; tick=INST[pf]['tickSize'] if pf in INST else None
    t=pd.read_csv(f,dtype={'ts':'int64','pret':'float64','cant':'float64','taker':'str','marcaj':'float64','maker_ts':'float64','maker_upd':'float64','maker_cant':'float64','taker_cant':'float64','taker_fel':'str','reduce':'float32','plin':'float32'})
    n0=len(t); t=t.iloc[::-1].reset_index(drop=True); t=t[(t.ts>=T0*1000)&(t.ts<TFIN)]; o=np.argsort(t.ts.to_numpy(),kind='stable'); t=t.iloc[o].reset_index(drop=True)
    pt=np.rint(t.pret.to_numpy()/tick); err=float(np.abs(pt*tick-t.pret.to_numpy()).max()/tick) if len(t) else 0
    sg=np.where(t.taker.to_numpy()=='B',1,-1).astype('i1'); fc,fn=fel(t.taker_fel.fillna('?'))
    mts=t.maker_ts.fillna(0).to_numpy('int64'); mup=np.maximum(t.maker_upd.fillna(0).to_numpy('int64'),mts); ts=t.ts.to_numpy()
    pl,pa=loc_asezare(ts,mts,mup,pt.astype('int64'),sg)
    E=dict(ts=ts,p=pt.astype('i4') if (len(pt)==0 or pt.max()<2**31) else pt.astype('i8'),q=t.cant.to_numpy('f4'),sg=sg,mk=t.marcaj.to_numpy('f8'),mts=mts,pl=pl,part=pa,mq=t.maker_cant.to_numpy('f4'),tq=t.taker_cant.to_numpy('f4'),fel=fc,red=t['reduce'].fillna(0).to_numpy('i1'),plin=t.plin.fillna(0).to_numpy('i1'))
    B={}
    if os.path.exists(g):
        b=pd.read_csv(g); b=b[(b.ts>=T0)&(b.ts<T0+NM*60)]; i=((b.ts.to_numpy()-T0)//60).astype(int)
        for c in 'ohlc': x=np.full(NM,np.nan); x[i]=b[c].to_numpy(); B['b'+c]=x
        x=np.zeros(NM,'f4'); x[i]=b.vol_usd.to_numpy(); B['bv']=x
    m=pd.read_csv(h) if os.path.exists(h) else None; sp=np.full(NM,np.nan,'f4')
    if m is not None:
        m=m[(m.ts>=T0)&(m.ts<T0+NM*60)]; i=((m.ts.to_numpy()-T0)//60).astype(int); sp[i]=((m.ask-m.bid)/(m.ask+m.bid)*2e4).to_numpy()
    meta=dict(pf=pf,tick=tick,fel=fn,n=len(t),n_brut=n0,prim=int(ts[0]) if len(t) else None,err_pas=err,binance=bool(B),minut=m is not None,zec=INST.get(pf,{}).get('contractValueTradePrecision'))
    A={**{'e_'+k:v for k,v in E.items()},**B,'sp':sp}
    np.savez(W+'seif_inchis/'+pf+'.npz',meta=json.dumps(meta),**A)
    k=ts<TDEV; Z={**{'e_'+c:v[k] for c,v in E.items()},**{c:v[:NDEV] for c,v in B.items()},'sp':sp[:NDEV]}
    md=dict(meta); md['n']=int(k.sum()); np.savez(W+'npz/'+pf+'.npz',meta=json.dumps(md),**Z); return md
if __name__=='__main__':
    t0=time.time(); S=sorted(x[:-len('_executii.csv.gz')] for x in os.listdir(D) if x.endswith('_executii.csv.gz')); L=json.load(open(W+'piete.json')) if os.path.exists(W+'piete.json') else {}
    for pf in S:
        f=W+'npz/'+pf+'.npz'; src=[D+pf+s for s in ('_executii.csv.gz','_binance.csv.gz','_minut.csv.gz') if os.path.exists(D+pf+s)]
        if os.path.exists(f) and pf in L and os.path.getmtime(f)>max(map(os.path.getmtime,src)) and L[pf]['binance']==os.path.exists(D+pf+'_binance.csv.gz') and L[pf]['minut']==os.path.exists(D+pf+'_minut.csv.gz'): continue
        if time.time()-max(map(os.path.getmtime,src))<5: continue      # încă se scrie
        try: L[pf]=una(pf); d=L[pf]; print(pf,'n DEV',d['n'],'brut',d['n_brut'],'din',time.strftime('%d.%m %H:%M',time.gmtime(d['prim']/1000)) if d['prim'] else None,'pas',d['tick'],'err',round(d['err_pas'],4),'binance',d['binance'],'minut',d['minut'],d['fel'],round(time.time()-t0,1),flush=True)
        except Exception as e: print(pf,'EROARE',repr(e),flush=True)
        if '--scurt' in sys.argv and time.time()-t0>14: print('mai sunt'); break
    json.dump(L,open(W+'piete.json','w'),indent=0)
