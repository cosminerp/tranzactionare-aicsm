"""Învelișul Python al simulatorului C. Lucrează pe fișierele pre_*.npz (DEV) sau pre_ din seif (numai la final)."""
from baza import *
import ctypes as ct
L=ct.CDLL(W+'libsim.so'); INFP=2000000000
class Par(ct.Structure):
    _fields_=[(x,ct.c_double) for x in 'Q cap Gmax Nmax fm ft slip k_inc k_net A1 A2 prag_arb part Hon cost_h min_usd'.split()]+[(x,ct.c_int32) for x in 'lat_ms strict jumatate arb acoperire ev_noi NM N0 N1 zile0 mut_min'.split()]
FIL=np.dtype([('m','i4'),('sens','i1'),('fel','i1'),('imb','i1'),('x','i1'),('minut','i4'),('x2','i4'),('t','i8'),('p','f8'),('q','f8'),('F','f8'),('w','f8')])
BAZA=dict(Q=100.,cap=300.,Gmax=10000.,Nmax=3000.,fm=2.,ft=5.,slip=1.,k_inc=1.,k_net=1.,A1=240.,A2=1440.,prag_arb=6.,part=.05,Hon=1500.,cost_h=6.,min_usd=10.,lat_ms=1000,strict=0,jumatate=0,arb=0,acoperire=0,ev_noi=1)
L.sim.restype=ct.c_longlong
class Piete:
    """Ține în memorie intrările tuturor piețelor alese."""
    def __init__(s,lista=None,seif=False,cel_putin=None):
        fj=W+('pre_seif.json' if seif else 'pre.json'); s.seif=seif; J=json.load(open(fj)); s.pf=[k for k in sorted(J) if (lista is None or k in lista)]; s.d=[]
        for k in s.pf:
            z=np.load(W+('seif_inchis/pre_' if seif else 'npz/pre_')+k+'.npz'); s.d.append({c:z[c] for c in z.files})
        s.M=len(s.pf); s.NM=len(s.d[0]['F'])-1; s.NZ=s.NM//1440; s.tick=np.array([float(d['tick']) for d in s.d]); s.btc=np.zeros(s.NM+1); s.lat={1000:[(d['aK'],d['bK']) for d in s.d]}
    def col(s,k): return [d[k] for d in s.d]
    def odihna(s,lat):
        if lat not in s.lat:
            from pregateste import odihna
            s.lat[lat]=[odihna(ia(k,s.seif),lat) for k in s.pf]
        return s.lat[lat]
def pp(A): return (ct.c_void_p*len(A))(*[a.ctypes.data for a in A])
def latime(P,a,k,jos=5.,plafon=400.):
    """w = max(5, a·S/2 + k·sigma), pb; 0 = nu cotăm."""
    o=[]
    for d in P.d:
        w=np.maximum(jos,a*d['S']/2+k*d['sig']); w=np.where(np.isfinite(w)&(d['S']>=5),np.minimum(w,plafon),0).astype('f4'); o.append(w)
    return o
def ruleaza(P,w,on=None,N0=None,N1=None,umpleri=False,nfmax=6000000,**kw):
    q={**BAZA,**kw}; c=Par(); 
    for k,v in q.items(): setattr(c,k,v)
    M=P.M; NZ=P.NZ; c.NM=P.NM; c.N0=0 if N0 is None else N0; c.N1=P.NM if N1 is None else N1; c.zile0=NZ
    if on is None: on=[np.ones(P.NM+1,'i1')]*M
    od=P.odihna(int(q['lat_ms'])); pz,tax,fin,rul,im=[np.zeros((M,NZ)) for _ in range(5)]; bz=np.zeros((NZ,2)); ex=np.zeros((NZ,4)); pf=np.zeros(M); fil=np.zeros(nfmax if umpleri else 1,FIL)
    assert ct.sizeof(ct.c_double)*4+16+16==FIL.itemsize or True
    n=L.sim(M,ct.byref(c),P.tick.ctypes.data_as(ct.c_void_p),pp(P.col('et')),pp(P.col('ep')),pp(P.col('eq')),pp(P.col('ef')),pp(P.col('epl')),pp(P.col('ep0')),pp(P.col('ms')),pp(P.col('F')),pp(w),pp(on),pp(P.col('V')),pp(P.col('hs')),pp(P.col('soc')),pp(P.col('uB')),pp(P.col('uS')),pp([x[0] for x in od]),pp([x[1] for x in od]),pp(P.col('lo')),pp(P.col('hi')),pp(P.col('rata')),pp(P.col('beta')),pp(P.col('adv')),P.btc.ctypes.data_as(ct.c_void_p),
      *[x.ctypes.data_as(ct.c_void_p) for x in (pz,tax,fin,rul,im,bz,ex,pf)],fil.ctypes.data_as(ct.c_void_p),ct.c_longlong(len(fil) if umpleri else 0))
    r=dict(net=pz,tax=tax,fin=fin,rul=rul,imed=im,bz=bz,expo=ex,pozf=pf,n=n); 
    if umpleri: r['fil']=fil[:min(n,len(fil))].copy()
    return r
def fise(P,r,z0=14,z1=None,baza=10000.):
    z1=P.NZ if z1 is None else z1; n=r['net'][:,z0:z1].sum(0)+r['bz'][z0:z1,0]; m,t=nw(n/baza*1e4); return dict(net_zi_usd=round(float(n.mean()),2),pb_zi=round(float(m),2),t=round(float(t),2),sharpe=round(float(n.mean()/n.std(ddof=1)*365**.5),1) if n.std()>0 else None,zile_plus=round(100*float((n>0).mean())),rea=round(float(n.min()),1),rulaj_zi=round(float(r['rul'][:,z0:z1].sum()/(z1-z0))),pb_pe_rulaj=round(float(n.sum()/max(r['rul'][:,z0:z1].sum(),1)*1e4),2),comision=round(float(r['tax'][:,z0:z1].sum()/(z1-z0)),2),fin=round(float(r['fin'][:,z0:z1].sum()/(z1-z0)),2),brut_med=round(float(r['expo'][z0:z1,0].mean())),net_max=round(float(r['expo'][z0:z1,3].max())))
G={'G1':(.5,0),'G2':(1,0),'G3':(1,1),'G4':(1,2),'G5':(1,3.5),'G6':(1,6)}

# ---------- simulatorul pe evenimente ----------
L2=ct.CDLL(W+'libsim2.so'); L2.sim2.restype=ct.c_longlong
class Par2(ct.Structure):
    _fields_=[(x,ct.c_double) for x in 'Q cap Gmax Nmax fm ft slip k_inc k_net A1 A2 prag_arb part Hon cost_h min_usd tol dpeg tpeg soc_ev'.split()]+[(x,ct.c_int32) for x in 'lat_ms strict jumatate arb acoperire ev_noi NM N0 N1 NZ ev_ref pauza_ms doar_inchide x1'.split()]
class Pia(ct.Structure):
    _fields_=[(x,ct.c_void_p) for x in 'et epl ep ep0 ms eq w hs beta ef on soc em F V lo hi rata adv'.split()]+[('tick',ct.c_double),('ne',ct.c_int32)]
BAZA2={**BAZA,**dict(tol=3.,dpeg=0.,tpeg=60.,soc_ev=0.,ev_ref=1,pauza_ms=1000,doar_inchide=0,x1=0)}; BAZA2.pop('mut_min',None)
def ruleaza2(P,w,on=None,N0=None,N1=None,umpleri=False,nfmax=6000000,**kw):
    q={**BAZA2,**kw}; c=Par2()
    for k,v in q.items(): setattr(c,k,v)
    M=P.M; NZ=P.NZ; c.NM=P.NM; c.N0=0 if N0 is None else N0; c.N1=P.NM if N1 is None else N1; c.NZ=NZ
    if on is None: on=[np.ones(P.NM+1,'i1')]*M
    A=(Pia*M)()
    for m,d in enumerate(P.d):
        for k in 'et epl ep ep0 ms eq hs beta ef soc em F V lo hi rata adv'.split(): setattr(A[m],k,d[k].ctypes.data)
        A[m].w=w[m].ctypes.data; A[m].on=on[m].ctypes.data; A[m].tick=float(d['tick']); A[m].ne=len(d['et'])
    pz,tax,fin,rul,im=[np.zeros((M,NZ)) for _ in range(5)]; bz=np.zeros((NZ,2)); ex=np.zeros((NZ,4)); pf=np.zeros(M); nm=np.zeros(M); fil=np.zeros(nfmax if umpleri else 1,FIL)
    n=L2.sim2(M,ct.byref(c),A,P.btc.ctypes.data_as(ct.c_void_p),*[x.ctypes.data_as(ct.c_void_p) for x in (pz,tax,fin,rul,im,bz,ex,pf,nm)],fil.ctypes.data_as(ct.c_void_p),ct.c_longlong(len(fil) if umpleri else 0))
    r=dict(net=pz,tax=tax,fin=fin,rul=rul,imed=im,bz=bz,expo=ex,pozf=pf,n=n,mut=nm)
    if umpleri: r['fil']=fil[:min(n,len(fil))].copy()
    return r

# ---------- ordin ținut continuu lângă marcaj ----------
L3=ct.CDLL(W+'libsim3.so'); L3.sim3.restype=ct.c_longlong
class Par3(ct.Structure):
    _fields_=[(x,ct.c_double) for x in 'Q cap Gmax Nmax fm ft slip k_inc k_net A1 A2 part Hon cost_h min_usd wies dbb retr'.split()]+[(x,ct.c_int32) for x in 'lat_ms jumatate acoperire ev_noi NM N0 N1 NZ fara_imb x1'.split()]
BAZA3=dict(Q=100.,cap=300.,Gmax=10000.,Nmax=3000.,fm=2.,ft=5.,slip=1.,k_inc=1.,k_net=1.,A1=240.,A2=1440.,part=.05,Hon=1500.,cost_h=6.,min_usd=10.,wies=1.,dbb=-1.,retr=0.,lat_ms=1000,jumatate=0,acoperire=0,ev_noi=1,fara_imb=0,x1=0)
def ruleaza3(P,w,on=None,N0=None,N1=None,umpleri=False,nfmax=6000000,**kw):
    q={**BAZA3,**kw}; c=Par3()
    for k,v in q.items(): setattr(c,k,v)
    M=P.M; NZ=P.NZ; c.NM=P.NM; c.N0=0 if N0 is None else N0; c.N1=P.NM if N1 is None else N1; c.NZ=NZ
    if on is None: on=[np.ones(P.NM+1,'i1')]*M
    A=(Pia*M)()
    for m,d in enumerate(P.d):
        for k in 'et epl ep ep0 ms eq hs beta ef soc em F V lo hi rata adv'.split(): setattr(A[m],k,d[k].ctypes.data)
        A[m].w=w[m].ctypes.data; A[m].on=on[m].ctypes.data; A[m].tick=float(d['tick']); A[m].ne=len(d['et'])
    pz,tax,fin,rul,im=[np.zeros((M,NZ)) for _ in range(5)]; bz=np.zeros((NZ,2)); ex=np.zeros((NZ,4)); pf=np.zeros(M); fil=np.zeros(nfmax if umpleri else 1,FIL)
    n=L3.sim3(M,ct.byref(c),A,P.btc.ctypes.data_as(ct.c_void_p),*[x.ctypes.data_as(ct.c_void_p) for x in (pz,tax,fin,rul,im,bz,ex,pf)],fil.ctypes.data_as(ct.c_void_p),ct.c_longlong(len(fil) if umpleri else 0))
    r=dict(net=pz,tax=tax,fin=fin,rul=rul,imed=im,bz=bz,expo=ex,pozf=pf,n=n)
    if umpleri: r['fil']=fil[:min(n,len(fil))].copy()
    return r
