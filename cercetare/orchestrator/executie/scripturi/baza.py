"""Pregătirea pe secunde + chemarea simulatorului. Fără nicio alegere aici."""
import numpy as np, ctypes as C, json, os, glob
W='/home/claude/orch/s_executie/lucru/'; SEC0=1797724800; NS=4*86400; VAL=60
_I={x['symbol']:x for x in json.load(open('/home/claude/orch/date/kraken_instrumente.json'))}
def pf(s): return 'PF_%sUSD'%{'BTC':'XBT'}.get(s,s)
def pas(s): return _I[pf(s)]['tickSize']
def simboluri(): return sorted(os.path.basename(f)[:-4] for f in glob.glob(W+'brut/*.npy'))
class Piata:
    def __init__(p,s,baza=None):
        x=np.load((baza or W+'brut/')+s+'.npy') if isinstance(s,str) else s; p.s=s; p.tick=tk=pas(s); sec=(x[:,0]-SEC0).astype(int)
        i=np.full(NS,-1); i[sec]=np.arange(len(sec)); i=np.maximum.accumulate(i); ok=i>=0; j=np.where(ok,i,0); g=lambda c:x[j,c]
        p.varsta=np.where(ok,np.arange(NS)-sec[j],10**6).astype('i4')
        r=lambda c:np.round(g(c)/tk).astype('i8'); p.bid,p.ask,p.ult=r(1),r(2),r(5)
        p.qb=(g(3)*g(1)).astype('f4'); p.qa=(g(4)*g(2)).astype('f4'); p.tsrv=g(6)-SEC0; p.ttr=np.nan_to_num(g(8)-SEC0,nan=-1e9)
        p.mid=(p.bid+p.ask)/2.0
        bun=p.varsta<=VAL; p.bun=bun
        rau=np.where(~bun,np.arange(NS),NS); p.urm_rau=np.minimum.accumulate(rau[::-1])[::-1]    # prima secundă rea de la s încolo
        # saltul la nivelul următor când primul nivel (<300 USD) dispare, pe rânduri la cel mult 2 s
        d=np.diff(sec)<=2; b,a=np.round(x[:,1]/tk),np.round(x[:,2]/tk); qb,qa=x[:,3]*x[:,1],x[:,4]*x[:,2]
        u=np.concatenate([(a[1:]-a[:-1])[d&(a[1:]>a[:-1])&(qa[:-1]<300)],(b[:-1]-b[1:])[d&(b[1:]<b[:-1])&(qb[:-1]<300)]])
        p.salt=float(np.median(u)) if len(u)>=30 else float(np.median(a-b)); p.salt_medie=float(u.mean()) if len(u) else np.nan
        # spread (mediana pe 30 min) și volatilitate, din minute, numai trecut
        p.spr=(p.ask-p.bid)/p.mid*1e4
    def trasaturi(p,t):
        """La secundele t: mediana spreadului și volatilitatea pe oră, din ultimele 30 min (minimum 15 minute bune)."""
        t=np.asarray(t); g=np.arange(0,1801,60)[None,:]; k=t[:,None]-g; ok=(k>=0); kk=np.where(ok,k,0); ok&=p.varsta[kk]<=VAL; m=np.where(ok,p.mid[kk],np.nan)
        r=np.diff(np.log(m),axis=1)*1e4; nr=np.isfinite(r).sum(1); vol=np.sqrt(np.nansum(r*r,1)/np.maximum(nr,1)*60)
        g2=np.arange(0,1800,15)[None,:]; k=t[:,None]-g2; ok2=k>=0; kk=np.where(ok2,k,0); ok2&=p.varsta[kk]<=VAL; s=np.where(ok2,p.spr[kk],np.nan)
        bun=nr>=15; o=np.full(len(t),np.nan); o[bun]=np.nanmedian(s[bun],axis=1); return o,np.where(bun,vol,np.nan)
_L=C.CDLL(W+'libsim.so'); _P=lambda a:a.ctypes.data_as(C.c_void_p)
def simuleaza(p,t0,sens,T,N=10,treapta=0,renunta=0,optim=0,stres=0,regula=0,Q=300.0,lat=1,strict=0):
    t0=np.ascontiguousarray(t0,'i4'); n=len(t0)
    B,A,U,q=(p.bid,p.ask,p.ult,p.qa) if sens>0 else (-p.ask,-p.bid,-p.ult,p.qb)
    B,A,U=[np.ascontiguousarray(z,'i8') for z in (B,A,U)]
    pr=np.empty(n); te=np.empty(n,'i4'); ti=np.empty(n,'i1'); mu=np.empty(n,'i2'); p0=np.empty(n)
    _L.sim(NS,_P(B),_P(A),_P(U),_P(q),_P(p.ttr),_P(p.tsrv),_P(p.varsta),n,_P(t0),int(T),int(N),int(treapta),int(renunta),int(optim),int(stres),int(regula),int(lat),int(strict),C.c_double(Q),C.c_double(p.salt),_P(pr),_P(te),_P(ti),_P(mu),_P(p0))
    m0=p.mid[t0]; com=np.where(ti==1,2.0,np.where(ti==0,5.0,0.0)); px=np.where(ti==-1,np.nan,(pr-sens*m0)/m0*1e4)
    return dict(pret=px,cost=px+com,tip=ti,texec=te,mutari=mu,pret_ticks=sens*pr)
POL=[('1_imediat',dict(T=0)),('2_asteapta_5m',dict(T=300)),('3_asteapta_15m',dict(T=900)),('4_asteapta_30m',dict(T=1800)),('5_asteapta_60m',dict(T=3600)),('6_asteapta_120m',dict(T=7200)),
     ('7_asteapta_30m_la60s',dict(T=1800,N=60)),('8_fix_30m',dict(T=1800,N=0)),('9_treapta_5m',dict(T=300,treapta=1)),('10_treapta_30m',dict(T=1800,treapta=1)),('11_treapta_120m',dict(T=7200,treapta=1)),('12_renunta_30m',dict(T=1800,renunta=1))]
def decizii(p,inainte,seed=20261224):
    """O decizie pe minut, la o secundă la întâmplare; data bună de la decizie până la `inainte` secunde după."""
    import zlib; g=np.random.default_rng([seed,zlib.crc32(p.s.encode())]); t=np.arange(0,NS,60)+g.integers(0,60,NS//60); t=t[t+inainte+2<NS]
    ok=(p.varsta[t]<=15)&(p.urm_rau[t]>t+inainte); return t[ok].astype('i4')
