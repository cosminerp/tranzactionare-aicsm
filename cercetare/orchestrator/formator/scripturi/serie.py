"""Regula R pe multe zile-piață, cu registru sintetic (Binance la ms + tranzacții Kraken) și, unde există, și cu registrul adevărat. Rezultate pe zi-piață în rez/serie.json.
python3 serie.py [--scurt]"""
from sintetic import *
VR={'R1':1.,'R2':2.,'R3':3.5}; LAT=(50,250,1000,3000)
_ia_cache={}
def iac(pf):
    if pf not in _ia_cache: _ia_cache.clear(); _ia_cache[pf]=ia(pf)
    return _ia_cache[pf]
def marc(pf,f,h):
    p=iac(pf); V=pre(pf)['V']; return f['sens']*(V_la(p,V,f['t']/1000+h)-f['p'])/f['p']*1e4
def rand(pf,x):
    f=x['fil']; u=f['p']*f['q']; fe=np.where(f['fel']==4,5.,2.); I=f['inch']==0; o=dict(net=x['net'],rul=x['brut_usd'],mes=x['mesaje'],n=int(I.sum()),usd=float(u[I].sum()),at=int((I&(f['fel']==2)).sum()),imb=int((I&(f['imb']==1)).sum()),egal=int((I&(f['fel']==1)).sum()))
    for h in (60,300):
        y=np.nan_to_num(marc(pf,f,h)-fe)*u/1e4; o['i%d'%h]=float(y[I].sum()); o['e%d'%h]=float(y[~I].sum()); o['at%d'%h]=float(y[I&(f['fel']==2)].sum())
    o['imd']=x['imediat']; return o
def zi_piata(pf,zi):
    d=pre(pf); z=int((zi_ms(zi)//1000-T0)//86400); 
    if not np.isfinite(d['F'][z*1440+720]): return None
    o={}; adev=os.path.exists(DO+'%s_%s_ordine.csv.gz'%(pf,zi)); R=[('s',urma(pf,zi,sintetic(pf,zi)))]
    if adev: R.append(('r',prelucreaza(pf,zi)))
    for t,r in R:
        g={} if t=='r' else dict(gol=0.)
        for n,k in VR.items():
            for lat in LAT: o['%s|%s|%d'%(t,n,lat)]=rand(pf,sim4(pf,zi,r,k=k,lat=lat,**g))
            for nume,kw in (('jumatate',dict(jumatate=1)),('strict',dict(strict=1)),('fara_retragere',dict(ret_pb=0.,gol=0.))): o['%s|%s|250|%s'%(t,n,nume)]=rand(pf,sim4(pf,zi,r,k=k,lat=250,**{**g,**kw}))
    P_=_pz(pf); W_=_wz(pf)
    for n,k in VR.items(): s3=ruleaza3(P_,W_[n],N0=z*1440,N1=(z+1)*1440,umpleri=True,nfmax=200000,dbb=7.,x1=1,wies=0.); o['t|'+n]=dict(net=float(s3['net'][0,z]),rul=float(s3['rul'][0,z]),n=int((s3['fil']['x']==0).sum()))
    return o
_PZ={}
def _pz(pf):
    if pf not in _PZ: _PZ.clear(); P=Piete([pf]); _PZ[pf]=(P,{n:latime(P,1,k) for n,k in VR.items()})
    return _PZ[pf][0]
def _wz(pf): _pz(pf); return _PZ[pf][1]
def sosite():
    o=[]
    for f in sorted(glob.glob(DO+'*_binance.zip')+glob.glob('/home/claude/orch/date/binance100/*_b100.csv.gz')):
        pf,zi=os.path.basename(f).replace('_binance.zip','').replace('_b100.csv.gz','').rsplit('_',1)
        if (pf,zi) in o: continue
        if os.path.exists(W+'npz/pre_'+pf+'.npz') and time.time()-os.path.getmtime(f)>5 and pd.Timestamp(zi)<pd.Timestamp('2026-11-23'): o.append((pf,zi))
    return o
def tabel(L,filtru=None):
    K=[k for k in L if L[k] and (filtru is None or filtru(k))]; zile=np.array([k.rsplit('_',1)[1] for k in K]); u=np.unique(zile); print('zile-piață',len(K),'zile',len(u),'piețe',len(set(k.rsplit('_',1)[0] for k in K)))
    chei=[c for c in next(iter([L[k] for k in K])) ] if K else []; toate=sorted({c for k in K for c in L[k]},key=lambda c:(c[0],c[2:4],c))
    for c in toate:
        J=[k for k in K if c in L[k]]; x=np.array([L[k][c]['net'] for k in J]); zz=np.array([k.rsplit('_',1)[1] for k in J]); g=np.array([x[zz==a].sum() for a in np.unique(zz)]); t=x.mean()/x.std(ddof=1)*len(x)**.5 if len(x)>2 and x.std()>0 else np.nan
        e=''
        if 'i300' in L[J[0]][c]:
            y=np.array([L[k][c]['i300']+L[k][c]['e300'] for k in J]); y1=np.array([L[k][c]['i60']+L[k][c]['e60'] for k in J]); ty=y.mean()/y.std(ddof=1)*len(y)**.5 if len(y)>2 and y.std()>0 else np.nan
            e='| la 5 min %6.3f (t %5.2f) la 1 min %6.3f | intrări/zi %5.2f din care atins %.2f; intrări %6.3f atins %6.3f ieșiri %6.3f mesaje/zi %d'%(y.mean(),ty,y1.mean(),np.mean([L[k][c]['n'] for k in J]),np.mean([L[k][c]['at'] for k in J]),np.mean([L[k][c]['i300'] for k in J]),np.mean([L[k][c]['at300'] for k in J]),np.mean([L[k][c]['e300'] for k in J]),np.mean([L[k][c]['mes'] for k in J]))
        print('%-24s USD/zi-piață %6.3f (t %5.2f) rulaj %6.0f %s'%(c,x.mean(),t,np.mean([L[k][c]['rul'] for k in J]),e))
if __name__=='__main__':
    fj=W+'rez/serie.json'; L=json.load(open(fj)) if os.path.exists(fj) and '--refa' not in sys.argv else {}; t0=time.time()
    for pf,zi in sosite():
        n=pf+'_'+zi; are_r=os.path.exists(DO+n+'_ordine.csv.gz') and time.time()-os.path.getmtime(DO+n+'_ordine.csv.gz')>5
        if n in L and (L[n] is None or not are_r or any(c.startswith('r|') for c in L[n])): continue
        L[n]=zi_piata(pf,zi); print(n,'net sintetic R2 250 ms:',L[n] and round(L[n]['s|R2|250']['net'],2),round(time.time()-t0,1),flush=True); json.dump(L,open(fj,'w'))
        if '--scurt' in sys.argv and time.time()-t0>13: print('mai sunt'); break
    tabel(L)
