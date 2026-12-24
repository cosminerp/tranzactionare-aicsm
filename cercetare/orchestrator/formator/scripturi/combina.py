"""R1–R5 pe zilele cu Binance la ms (registru sintetic) și cu registru adevărat: medii pe zi-piață, erori pe zile, raport față de estimarea din tranzacții."""
from alegere import *
def alegeri():
    f=W+'rez/alegeri.npz'; P=Piete(); W_={n:latime(P,1,k) for n,k in KR.items()}; S={n:umbra(P,w) for n,w in W_.items()}; _,A=masti(P,{'R2':S['R2']}); K,A5=masti(P,S); return P.pf,A,A5
def bloc(x,zile,L=2):
    """Suma pe zi și t pe zile."""
    u=np.unique(zile); g=np.array([x[zile==a].sum() for a in u]); return g.mean(),(g.mean()/g.std(ddof=1)*len(g)**.5 if len(g)>2 and g.std()>0 else np.nan),len(u)
def tabel(tip='s',filtru=None,L=None,scurt=True):
    L=L or json.load(open(W+'rez/serie.json')); pf_,A,A5=alegeri(); K=[k for k in L if L[k] and any(c.startswith(tip+'|') for c in L[k]) and (filtru is None or filtru(k))]; zz=np.array([k.rsplit('_',1)[1] for k in K]); o={}
    zi=lambda z:int((np.datetime64(z)-np.datetime64('2026-10-01'))/np.timedelta64(1,'D'))
    print('%s: %d zile-piață, %d zile, %d piețe'%({'s':'registru sintetic','r':'registru adevărat'}[tip],len(K),len(set(zz)),len({k.rsplit('_',1)[0] for k in K})))
    for v in ('R1','R2','R3','R4','R5'):
        for suf in ('50','250','1000','3000','250|jumatate','250|strict','250|fara_retragere','t'):
            x=[];y=[];n=[];at=[];ru=[];ia=[]
            for k in K:
                pf,z=k.rsplit('_',1); j=pf_.index(pf); a=A5[j,zi(z)] if v=='R5' else (1 if A[j,zi(z)]>=0 else -1) if v=='R4' else {'R1':0,'R2':1,'R3':2}[v]
                if a<0: x.append(0.);y.append(0.);n.append(0);at.append(0);ru.append(0.);ia.append(0.);continue
                q=L[k][('t|R%d'%(a+1)) if suf=='t' else '%s|R%d|%s'%(tip,a+1,suf)]; x.append(q['net']); y.append(q.get('i300',np.nan)+q.get('e300',np.nan) if suf!='t' else np.nan); n.append(q['n']); at.append(q.get('at',0)); ru.append(q['rul']); ia.append(q.get('at300',0.))
            x,y=np.array(x),np.array(y); m,t,nz=bloc(x,zz); m5,t5,_=bloc(y,zz) if suf!='t' else (np.nan,np.nan,0); o[v+'|'+suf]=dict(net_zi_piata=x.mean(),t=t,la5=y.mean() if suf!='t' else None,t5=t5,intrari=np.mean(n),atins=np.mean(at),rulaj=np.mean(ru))
            if not scurt or suf in ('250','1000','250|jumatate','t'): print('%-20s net/zi-piață %7.3f (t pe zile %5.2f) | la 5 min %7.3f (t %5.2f) | intrări/zi %5.2f, atins %.2f (%.3f USD) | rulaj %6.0f'%(v+' '+suf,x.mean(),t,np.mean(y),t5,np.mean(n),np.mean(at),np.mean(ia),np.mean(ru)))
    return o
if __name__=='__main__':
    L=json.load(open(W+'rez/serie.json')); tabel('s',L=L)
    if any(c.startswith('r|') for v in L.values() if v for c in v): tabel('r',L=L); J=[k for k in L if L[k] and any(c.startswith('r|') for c in L[k])]; print('--- aceleași zile, sintetic:'); tabel('s',filtru=lambda k:k in J,L=L)
