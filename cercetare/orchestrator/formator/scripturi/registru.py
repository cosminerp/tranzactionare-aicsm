"""Registrul adevărat: citire, reconstrucție, verificare cu tranzacțiile, simulare cu reacție (sim4)."""
from motor import *
import pandas as pd, zipfile, io, glob
DO='/home/claude/orch/date/ordine/'; WO=W+'ordine/'; os.makedirs(WO,exist_ok=True); LR=ct.CDLL(W+'libreg.so'); LR.registru.restype=ct.c_longlong; L4=ct.CDLL(W+'libsim4.so')
def zi_ms(zi): return int(pd.Timestamp(zi).value//10**6)
def construieste(t,fel,pa,p,q,idn,pv,qv,tick,benzi=(5.,10.,20.),lat=.35,nmax=None):
    """Evenimente (ordonate) -> starea registrului. Prețurile în pași întregi."""
    ref=float(np.median(p)); lo=int(ref*(1-lat)); NP=int(ref*2*lat)+2; pr=(p-lo).astype('i4'); pr[(p-lo<0)|(p-lo>=NP)]=-1; pv2=np.where(pv>0,pv-lo,-1).astype('i4'); n=len(t); nmax=nmax or n
    o=dict(t=np.empty(nmax,'i8'),bb=np.empty(nmax,'i4'),ba=np.empty(nmax,'i4'),qb=np.empty(nmax,'f4'),qa=np.empty(nmax,'f4'),d=np.empty((nmax,6),'f4')); st=np.zeros(4,'i8'); b=np.array(benzi,'f8')
    A=[np.ascontiguousarray(x) for x in (t.astype('i8'),fel.astype('i1'),pa.astype('i1'),pr,q.astype('f8'),idn.astype('u8'),pv2,qv.astype('f8'))]
    w=LR.registru(ct.c_longlong(n),*[ptr(x) for x in A],NP,ct.c_double(tick),ct.c_double(lo*tick),ptr(b),*[ptr(o[k]) for k in ('t','bb','ba','qb','qa','d')],ct.c_longlong(nmax),ptr(st))
    o={k:v[:w].copy() for k,v in o.items()}; o['bb']=np.where(o['bb']>=0,o['bb']+lo,-1).astype('i4'); o['ba']=np.where(o['ba']<NP,o['ba']+lo,-1).astype('i4'); o['incrucisat']=int(st[0]); o['necunoscut']=int(st[1]); return o
def ptr(a): return a.ctypes.data_as(ct.c_void_p)
def citeste(pf,zi):
    f=glob.glob(DO+'%s_%s_ordine.csv.gz'%(pf,zi))[0]; x=pd.read_csv(f,dtype={'id':'str','fel':'category','parte':'category','tip':'category','motiv':'category'}); tick=INST(pf); 
    if x.ts.iloc[0]>x.ts.iloc[-1]: x=x.iloc[::-1]
    x=x.iloc[np.argsort(x.ts.to_numpy(),kind='stable')].reset_index(drop=True); return x,tick
_I=None
def INST(pf):
    global _I
    if _I is None: _I={a['symbol']:a['tickSize'] for a in json.load(open('/home/claude/orch/date/kraken_instrumente.json'))}
    return _I[pf]
def binance_ms(pf,zi):
    f1='/home/claude/orch/date/binance100/%s_%s_b100.csv.gz'%(pf,zi)
    if not os.path.exists(DO+'%s_%s_binance.zip'%(pf,zi)):
        b=pd.read_csv(f1); t,p=b.ms.to_numpy('i8'),b.pret.to_numpy('f8'); o=np.argsort(t,kind='stable'); return t[o],p[o]
    z=zipfile.ZipFile(DO+'%s_%s_binance.zip'%(pf,zi)); n=z.namelist()[0]; r=z.open(n).read(200).decode().split('\n')[0]; cap=0 if any(ch.isalpha() for ch in r) else None
    b=pd.read_csv(z.open(n),header=cap,usecols=[1,2,5,6]); b.columns=['p','q','t','bm']; t=b.t.to_numpy('i8'); t=t//1000 if t[0]>10**14 else t; p=b.p.to_numpy('f8'); o=np.argsort(t,kind='stable'); t,p=t[o],p[o]
    k=np.r_[(t[1:]//10!=t[:-1]//10),True]; k&=np.r_[True,np.diff(p)!=0]|True; t,p=t[k],p[k]; k=np.r_[True,np.diff(p)!=0]; return t[k],p[k]          # ultimul preț pe 10 ms, numai schimbările
def test_registru(n=20000,seed=1):
    """Reconstrucția în C față de una naivă în Python, pe evenimente la întâmplare."""
    g=np.random.default_rng(seed); viu={}; E=[]; t=0; nid=1; ast=[]
    for j in range(n):
        t+=int(g.integers(0,3)); r=g.random()
        if r<.5 or len(viu)<5:
            s=int(g.integers(0,2)); p=int(1000-g.integers(1,40)) if s==0 else int(1000+g.integers(1,40)); q=float(g.integers(1,50)); E.append((t,0,s,p,q,nid,0,0.)); viu[nid]=[s,p,q]; nid+=1
        else:
            k=list(viu)[int(g.integers(0,len(viu)))]; s,p,q=viu[k]
            if r<.75: E.append((t,2,s,p,q,k,0,0.)); del viu[k]
            else: p2=p+int(g.integers(-3,4)); p2=min(p2,999) if s==0 else max(p2,1001); q2=float(g.integers(1,50)); E.append((t,1,s,p2,q2,k,p,q)); viu[k]=[s,p2,q2]
        B=[v[1] for v in viu.values() if v[0]==0]; A=[v[1] for v in viu.values() if v[0]==1]; bb=max(B) if B else -1; ba=min(A) if A else -1
        dB=sum(v[1]*v[2] for v in viu.values() if v[0]==0 and v[1]>=bb-int(bb*100e-4)) if B else 0; ast.append((t,bb,ba,dB))
    e=np.array(E); o=construieste(*[e[:,i] for i in range(8)],tick=1.,benzi=(50.,80.,100.),lat=.35); a=pd.DataFrame(ast,columns=['t','bb','ba','dB']).groupby('t').last(); j=np.searchsorted(o['t'],a.index.to_numpy(),side='right')-1; ok=j>=0
    e1=(o['bb'][j[ok]]!=a.bb.to_numpy()[ok]).sum()+(o['ba'][j[ok]]!=a.ba.to_numpy()[ok]).sum(); both=(a.bb.to_numpy()[ok]>0)&(a.ba.to_numpy()[ok]>0); e2=np.abs(o['d'][j[ok],2]-a.dB.to_numpy()[ok])[both]/np.maximum(a.dB.to_numpy()[ok][both],1); return int(e1),float(np.max(e2)),len(a)
if __name__=='__main__': print('erori cel mai bun preț, abatere maximă a adâncimii, ms verificate:',test_registru())
# ---------- prelucrarea unei zile de registru ----------
def prelucreaza(pf,zi,refa=False):
    f=WO+'%s_%s.npz'%(pf,zi)
    if os.path.exists(f) and not refa: z=np.load(f); return {k:z[k] for k in z.files}
    assert pd.Timestamp(zi)<pd.Timestamp('2026-11-23'),'zi din seif'
    t0=time.time(); x,tick=citeste(pf,zi); resp=x[~x.fel.isin(['P','U','C'])]; nresp=len(resp); x=x[x.fel.isin(['P','U','C'])].reset_index(drop=True); T_=x.ts.to_numpy(); g_=np.flatnonzero(np.diff(T_)>60000)        # gol mare în date: anulările din el lipsesc, deci registrul se reia de după el
    if len(g_): print(pf,zi,'goluri > 60 s:',[(str(pd.to_datetime(T_[i],unit='ms'))[5:19],round((T_[i+1]-T_[i])/1000)) for i in g_],flush=True); x=x.iloc[g_[T_[g_]<zi_ms(zi)].max()+1:].reset_index(drop=True) if (T_[g_]<zi_ms(zi)).any() else x
    pa=(x.parte.astype(str)!='B').to_numpy('i1'); fl=x.fel.astype(str).map({'P':0,'U':1,'C':2}).to_numpy('i1'); tip=x.tip.astype(str).to_numpy()
    idn=np.array([int(a,16) if isinstance(a,str) else 0 for a in x['id'].to_numpy()],'u8') if len(x)<3e5 else x['id'].fillna('0').map(lambda a:int(a,16)).to_numpy('u8'); p=np.rint(x.pret.fillna(0).to_numpy()/tick).astype('i8'); q=x.cant.fillna(0).to_numpy('f8')
    pv=np.rint(pd.to_numeric(x.pret_vechi,errors='coerce').fillna(0).to_numpy()/tick).astype('i8'); qv=pd.to_numeric(x.cant_veche,errors='coerce').fillna(0).to_numpy('f8'); t=x.ts.to_numpy('i8')
    odih=~np.isin(tip,['IoC','Market','FillOrKill','IOC','FOK','Ioc','market','ioc','fok','Marke','FillO']); k=(odih|(fl!=0))&((p>0)|(fl==2)); st=dict(n=len(x),respinse=nresp,tipuri=x.tip.value_counts().to_dict(),fel=x.fel.value_counts().to_dict(),motiv=x.motiv.value_counts().head(12).to_dict())
    # ordinele care nu se odihnesc (IoC, Market) nu intră; mutările și anulările lor se ignoră prin id necunoscut
    ne=np.isin(idn,idn[(fl==0)&~odih]); k&=~ne; pz=np.where(p>0,p,np.where(pv>0,pv,0)); pz=np.where(pz>0,pz,int(np.median(p[p>0])))
    o=construieste(t[k],fl[k],pa[k],pz[k],q[k],idn[k],pv[k],qv[k],tick); r=dict(rt=o['t'],bb=o['bb'],ba=o['ba'],qb=o['qb'],qa=o['qa'],d=o['d']); st.update(incrucisat=o['incrucisat'],necunoscut=o['necunoscut'],randuri=len(o['t']))
    try: r['nt'],r['np']=binance_ms(pf,zi)
    except Exception as e: st['binance']=repr(e)
    # media adâncimii la 20 pb, pe 30 de minute, numai din trecut
    s0=o['t'][0]//1000; sec=np.arange(s0,o['t'][-1]//1000+1); j=np.searchsorted(o['t'],sec*1000,side='right')-1; dd=o['d'][np.maximum(j,0)][:,[2,5]].astype(float); from_=.5**(1/1800)
    from scipy.signal import lfilter
    m=lfilter([1-from_],[1,-from_],dd,axis=0); n=lfilter([1-from_],[1,-from_],np.ones(len(dd))); m=m/n[:,None]; i=np.clip(o['t']//1000-s0,0,len(sec)-1); r['mB'],r['mA']=m[i,0].astype('f4'),m[i,1].astype('f4')
    r['stat']=np.array(json.dumps(st,default=str)); np.savez(f,**r); print(pf,zi,'evenimente',st['n'],'rânduri registru',st['randuri'],'încrucișat',st['incrucisat'],'id necunoscut',st['necunoscut'],round(time.time()-t0,1),'s',flush=True); return r
def verifica(pf,zi,r):
    """Compară cel mai bun preț din registru, chiar înainte de fiecare val, cu prețul primei tranzacții."""
    p=ia(pf); a=zi_ms(zi); k=(p.e_ts>=a)&(p.e_ts<a+864*10**5); t,s,pr=p.e_ts[k],p.e_sg[k],p.e_p[k]; nou=np.r_[True,(s[1:]!=s[:-1])|(t[1:]-t[:-1]>10)]; t,s,pr=t[nou],s[nou],pr[nou]; o={}
    for d in (0,1,5,20):
        j=np.searchsorted(r['rt'],t-d,side='left')-1; ok=j>=0; b=np.where(s<0,r['bb'][np.maximum(j,0)],r['ba'][np.maximum(j,0)]); o['potrivire exactă, -%d ms'%d]=round(float((b[ok]==pr[ok]).mean()),4); o['abatere medie pb, -%d ms'%d]=round(float(np.mean(np.minimum(np.abs(b[ok]-pr[ok])*p.tick/(pr[ok]*p.tick)*1e4,100))),3)
    kk=(r['bb']>0)&(r['ba']>r['bb'])&(r['rt']>=a); o['spread median pb']=round(float(np.median((r['ba'][kk]-r['bb'][kk])/r['bb'][kk]*1e4)),2); o['valuri']=int(len(t)); return o
class Par4(ct.Structure):
    _fields_=[(x,ct.c_double) for x in 'Q cap dbb k tol_dep tol_apr ret_pb ret_sig gol fm ft slip k_inc A1 A2 min_usd wmin aS'.split()]+[(x,ct.c_int32) for x in 'lat strict jumatate pauza ies plasa_int ret_ms x'.split()]
BAZA4=dict(Q=100.,cap=300.,dbb=7.,k=2.,tol_dep=1.,tol_apr=3.,ret_pb=5.,ret_sig=1.,gol=.4,fm=2.,ft=5.,slip=1.,k_inc=1.,A1=240.,A2=1440.,min_usd=10.,wmin=5.,aS=1.,lat=250,strict=0,jumatate=0,pauza=1000,ies=0,plasa_int=0,ret_ms=3000,x=0)
FIL4=np.dtype([('t','i8'),('sens','i1'),('fel','i1'),('imb','i1'),('inch','i1'),('dt','i4'),('p','f8'),('q','f8'),('F','f8'),('mid','f8')]); REZ=['net','brut_usd','comision','imediat','pos_final','mesaje','timp_poz_s','umpleri']
_pre={}
def pre(pf):
    if pf not in _pre:
        z=np.load(W+'npz/pre_'+pf+'.npz'); d={k:z[k] for k in z.files}; p=ia(pf); b,_=baza_trecut(p,60); d['bz']=np.nan_to_num(b,nan=0).astype('f4'); d['Smin']=np.nan_to_num(d['S'],nan=0).astype('f4'); d['sigm']=np.nan_to_num(d['sig'],nan=0).astype('f4'); k=d['ef']<2; d['t4']=(d['et'][k]+T0*1000).astype('i8'); d['p4']=d['ep'][k].astype('i4'); d['p04']=d['ep0'][k].astype('i4'); d['q4']=d['eq'][k].astype('f4'); d['f4']=d['ef'][k].astype('i1'); d['l4']=(d['epl'][k]+T0*1000).astype('i8'); _pre[pf]=d
    return _pre[pf]
def sim4(pf,zi,r,ore=(0,24),umpleri=True,**kw):
    d=pre(pf); q={**BAZA4,**kw}; c=Par4()
    for k,v in q.items(): setattr(c,k,v)
    a=zi_ms(zi); t0_,t1_=a+int(ore[0]*36e5),a+int(ore[1]*36e5); R=np.zeros(8); fil=np.zeros(200000,FIL4); z=int((a//1000-T0)//86400); cota=float(d['adv'][z])*.05
    dB,dA=np.ascontiguousarray(r['d'][:,2]),np.ascontiguousarray(r['d'][:,5]); ll=ct.c_longlong
    n=L4.sim4(ll(t0_),ll(t1_),ct.c_double(float(d['tick'])),ct.byref(c),ll(len(r['rt'])),ptr(r['rt']),ptr(r['bb']),ptr(r['ba']),ptr(dB),ptr(dA),ptr(r['mB']),ptr(r['mA']),ll(len(r['nt'])),ptr(r['nt']),ptr(r['np']),ll(len(d['t4'])),ptr(d['t4']),ptr(d['p4']),ptr(d['p04']),ptr(d['q4']),ptr(d['f4']),ptr(d['l4']),ll(T0*1000),len(d['bz'])-1,ptr(d['bz']),ptr(d['Smin']),ptr(d['sigm']),ct.c_double(cota),ptr(R),ptr(fil),len(fil))
    o=dict(zip(REZ,R)); o['fil']=fil[:n].copy(); return o
