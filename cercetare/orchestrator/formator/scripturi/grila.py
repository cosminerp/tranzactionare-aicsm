"""Economia ordinului mutat o dată pe minut, la distanța d de reper, fără stoc și fără plafoane (numai DEV). Fiecare minut: ordin de 100 USD pe fiecare parte.
Valoarea = umplut × (evaluarea la 5 min − preț) − 2 pb. Se vede unde (raport d/sigma, piață, oră, S/sigma) există câștig."""
from motor import *
D=(5,8,12,17,24,34,48,68,96,136,200)
def ruleaza_static(P,d,**kw):
    w=[np.where((x['S']>=5)&np.isfinite(x['sig']),float(d),0).astype('f4') for x in P.d]
    return ruleaza(P,w,umpleri=True,nfmax=3000000,Gmax=1e12,Nmax=1e12,cap=1e9,k_inc=0.,k_net=0.,A1=1e9,A2=1e9,part=1e9,**kw)
def tabel(P,**kw):
    br={k:ia(k,P.seif) for k in P.pf}; R=[]
    for d in D:
        f=ruleaza_static(P,d,**kw)['fil']; t=T0+f['t']/1000; V=np.full((3,len(f)),np.nan); s=np.zeros(len(f)); S=np.zeros(len(f)); 
        for m,k in enumerate(P.pf):
            q=f['m']==m; p=br[k]; v=P.d[m]['V']
            for j,h in enumerate((60,300,1800)): V[j,q]=V_la(p,v,t[q]+h)
            s[q]=P.d[m]['sig'][f['minut'][q]]; S[q]=P.d[m]['S'][f['minut'][q]]
        y=f['sens']*(V-f['p'])/f['p']*1e4-2; R.append(dict(d=d,m=f['m'],mi=f['minut'],u=(f['p']*f['q']).astype('f4'),y1=y[0].astype('f4'),y5=y[1].astype('f4'),y30=y[2].astype('f4'),sig=s.astype('f4'),S=S.astype('f4'),imb=f['imb'],fel=f['fel']))
    return R
if __name__=='__main__':
    P=Piete(); t0=time.time(); R=tabel(P); print(round(time.time()-t0,1)); NZ=P.NZ
    print('net la 5 min (pb pe USD rulat | USD pe zi și piață) la ordin static de 100 USD')
    print('%-9s'%'piata',*['%13d'%d for d in D])
    for m,k in enumerate(P.pf): print('%-9s'%k[3:-3],*['%6.1f|%6.2f'%(np.average(np.nan_to_num(r['y5'][r['m']==m]),weights=r['u'][r['m']==m]+1e-9),(np.nan_to_num(r['y5'])*r['u'])[r['m']==m].sum()/1e4/NZ) for r in R])
    print('pe raportul d/sigma:'); 
    for a,b in ((0,.5),(.5,1),(1,1.5),(1.5,2),(2,3),(3,4),(4,6),(6,10),(10,20),(20,1e9)):
        print('%4g-%-4g'%(a,b),*['%6.1f|%6.2f'%((lambda k:(np.average(np.nan_to_num(r['y5'][k]),weights=r['u'][k]),(np.nan_to_num(r['y5'])*r['u'])[k].sum()/1e4/NZ/P.M) if k.sum()>30 else (np.nan,np.nan))((r['d']/r['sig']>=a)&(r['d']/r['sig']<b))) for r in R])
    print('pe sigma/S:')
    for a,b in ((0,.1),(.1,.2),(.2,.3),(.3,.5),(.5,.8),(.8,1.2),(1.2,2),(2,1e9)):
        print('%4g-%-4g'%(a,b),*['%6.1f|%6.2f'%((lambda k:(np.average(np.nan_to_num(r['y5'][k]),weights=r['u'][k]),(np.nan_to_num(r['y5'])*r['u'])[k].sum()/1e4/NZ/P.M) if k.sum()>30 else (np.nan,np.nan))((r['sig']/r['S']>=a)&(r['sig']/r['S']<b))) for r in R])
    print('pe ore UTC:')
    for a in range(0,24,4):
        print('%4d-%-4d'%(a,a+4),*['%6.1f|%6.2f'%((lambda k:(np.average(np.nan_to_num(r['y5'][k]),weights=r['u'][k]),(np.nan_to_num(r['y5'])*r['u'])[k].sum()/1e4/NZ/P.M) if k.sum()>30 else (np.nan,np.nan))((r['mi']%1440//60>=a)&(r['mi']%1440//60<a+4))) for r in R])
