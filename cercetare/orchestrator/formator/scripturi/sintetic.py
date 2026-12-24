"""Registru sintetic pentru zilele fără evenimente de ordine: cel mai bun bid/ask = F(t) ∓ jumătate din spreadul obișnuit, F(t) = Binance la ms × diferența obișnuită.
Se verifică pe zilele cu registru adevărat; apoi permite regula R pe orice zi cu aggTrades Binance."""
from registru import *
def sintetic(pf,zi,h=.5,r=None):
    """h = ce parte din S stă bidul sub F (0,5 = spreadul obișnuit, centrat)."""
    d=pre(pf); nt,np_=(r['nt'],r['np']) if r is not None else binance_ms(pf,zi); tick=float(d['tick']); a=zi_ms(zi); g=np.arange(a-7200000,a+864*10**5,60000); t=np.unique(np.r_[nt,g]); j=np.searchsorted(nt,t,'right')-1; ok=j>=0; t,j=t[ok],j[ok]; mi=np.clip((t-T0*1000)//60000,0,len(d['bz'])-1); F=np_[j]*np.exp(d['bz'][mi]*1e-4); S=np.where(d['Smin'][mi]>0,d['Smin'][mi],20.)
    bb=np.floor(F*(1-h*S*1e-4)/tick+1e-6).astype('i4'); ba=np.ceil(F*(1+h*S*1e-4)/tick-1e-6).astype('i4'); k=np.r_[True,(np.diff(bb)!=0)|(np.diff(ba)!=0)]; n=int(k.sum()); D=np.full((n,6),1e6,'f4'); return dict(rt=t[k].astype('i8'),bb=bb[k],ba=ba[k],d=D,mB=np.full(n,1e6,'f4'),mA=np.full(n,1e6,'f4'),nt=nt,np=np_)
def urma(pf,zi,R,tin=2000):
    """După un val, cel mai bun preț nu mai poate fi deasupra ultimei tranzacții: bidul sintetic se ține sub ea `tin` ms (askul simetric). Informație publică, știută live."""
    d=pre(pf); a=zi_ms(zi); k=(d['t4']>=a-7200000)&(d['t4']<a+864*10**5); t,p,f=d['t4'][k],d['p4'][k].astype('i8'),d['f4'][k]; rt,bb,ba=R['rt'],R['bb'].astype('i8'),R['ba'].astype('i8')
    if len(t)==0: return R
    T=np.unique(np.r_[rt,t,t+tin+1]); j=np.maximum(np.searchsorted(rt,T,'right')-1,0); B,A=bb[j].copy(),ba[j].copy()
    for sd,X,fn in ((0,B,np.minimum),(1,A,np.maximum)):
        q=f==sd; ts,ps=t[q],p[q]; lo=np.searchsorted(T,ts,'left'); hi=np.searchsorted(T,ts+tin,'right')
        for l,h,v in zip(lo,hi,ps): X[l:h]=fn(X[l:h],v)
    k=np.r_[True,(np.diff(B)!=0)|(np.diff(A)!=0)]; n=int(k.sum()); return dict(R,rt=T[k].astype('i8'),bb=B[k].astype('i4'),ba=A[k].astype('i4'),d=np.full((n,6),1e6,'f4'),mB=np.full(n,1e6,'f4'),mA=np.full(n,1e6,'f4'))
def compara(pf,zi,ks=(.5,1.,1.5,2.,3.),lat=250):
    r=prelucreaza(pf,zi); R=[]
    for k in ks:
        A=sim4(pf,zi,r,k=k,lat=lat,gol=0.); 
        for h in (.35,.5,.65):
            B=sim4(pf,zi,urma(pf,zi,sintetic(pf,zi,h,r)),k=k,lat=lat,gol=0.); fa,fb=A['fil'],B['fil']; ea,eb=fa[fa['inch']==0],fb[fb['inch']==0]; com=sum(np.any((np.abs(eb['t']-x['t'])<2000)&(eb['sens']==x['sens'])) for x in ea) if len(eb) else 0
            print(pf[3:-3],zi,'k',k,'h',h,'registru: intrări %d (atins %d) net %.2f | sintetic: intrări %d (atins %d) net %.2f | comune %d'%(len(ea),(ea['fel']==2).sum(),A['net'],len(eb),(eb['fel']==2).sum(),B['net'],com))
if __name__=='__main__':
    for pf,zi in ([tuple(x.split(':')) for x in sys.argv[1:]] or [('PF_MONUSD','2026-11-04')]): compara(pf,zi)
