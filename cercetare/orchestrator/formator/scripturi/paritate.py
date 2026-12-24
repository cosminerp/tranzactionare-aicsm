"""Motorul Python (livrare/formator.py) + o bursă simulată simplă, pe aceleași evenimente ca sim4. Trebuie să dea aceleași umpleri."""
import sys; sys.path.insert(0,'/home/claude/orch/s_formator/livrare')
from registru import *
from formator import Formator, JOS, SUS
def reda(pf,zi,r,ore=(0,24),k=2.,lat=250,egal=True,Q=100.):
    d=pre(pf); pas=float(d['tick']); a=zi_ms(zi); t0,t1=a+int(ore[0]*36e5),a+int(ore[1]*36e5); z=int((a//1000-T0)//86400)
    M=Formator({pf:pas},dict(k=k,Q=Q),{pf:float(d['adv'][z])*.05}); x=M.P[pf]; viu={JOS:None,SUS:None}; zb={JOS:[],SUS:[]}; fil=[]; bb=ba=None; mi_=-1
    ib=np.searchsorted(r['rt'],t0); ie=np.searchsorted(d['t4'],t0); i_n=np.searchsorted(r['nt'],t0); EV=[]
    if ib>0: bb,ba=int(r['bb'][ib-1]),int(r['ba'][ib-1])
    if ib>0: M.la_eveniment(dict(fel='cotatie',piata=pf,t=t0-1,bid=bb*pas,ask=ba*pas,ad_bid=float(r['d'][ib-1,2]),ad_ask=float(r['d'][ib-1,5]),ad_med_bid=float(r['mB'][ib-1]),ad_med_ask=float(r['mA'][ib-1])))
    for j in range(max(0,i_n-400),i_n): M.la_eveniment(dict(fel='binance',piata=pf,t=int(r['nt'][j]),pret=float(r['np'][j])))
    x.zbor={JOS:[],SUS:[]}; x.cred={JOS:None,SUS:None}; x.ult={JOS:-10**12,SUS:-10**12}; NB,NN,NE=len(r['rt']),len(r['nt']),len(d['t4']); INF=1<<62
    def trimite(A,t):
        for c in A: zb[c['parte']].append([t+lat,c,0.])
    def umple(parte,q,t,fel):
        P,rem,tpl,inch=viu[parte]; q=min(rem,q); viu[parte]=(P,rem-q,tpl,inch) if (rem-q)*P*pas>1e-6 else None; fil.append((t,1 if parte==JOS else -1,fel,P*pas,q,int(inch)))
        for y in zb[parte]: y[2]+=q
        trimite(M.la_eveniment(dict(fel='umplere',piata=pf,t=t,parte=parte,pret=P*pas,cant=q)),t)
    while True:
        tz=min([v[0][0] for v in zb.values() if v],default=INF); te=int(d['t4'][ie]) if ie<NE else INF; tb=int(r['rt'][ib]) if ib<NB else INF; tn=int(r['nt'][i_n]) if i_n<NN else INF; t=min(tz,te,tb,tn)
        if t>=t1: break
        m=int((t-T0*1000)//60000)
        if m!=mi_: mi_=m; M.la_eveniment(dict(fel='marime',piata=pf,t=t,S=float(d['Smin'][m]),sigma=float(d['sigm'][m]),baza=float(d['bz'][m])))
        if t==tz:
            s=JOS if (zb[JOS] and zb[JOS][0][0]==t) else SUS; _,c,um=zb[s].pop(0); resp=False
            if c['fel']=='anuleaza': viu[s]=None; pr=None
            else:
                P=round(c['pret']/pas); rem=c['cant']-um; trece=P>=ba if s==JOS else P<=bb
                if trece or rem<=1e-12: viu[s]=None; pr=None; resp=True
                else: viu[s]=(P,rem,t,c['inchide']); pr=c['pret']
            trimite(M.la_eveniment(dict(fel='confirmare',piata=pf,t=t,parte=s,pret=pr,respins=resp)),t)
        elif t==te:
            p,fe,q,l=int(d['p4'][ie]),int(d['f4'][ie]),float(d['q4'][ie]),int(d['l4'][ie]); ie+=1; s=JOS if fe==0 else SUS; o=viu[s]
            if o and t>o[2]:
                mai=(o[0]>p) if s==JOS else (o[0]<p)
                if mai: umple(s,q,t,0)
                elif o[0]==p and egal and l>o[2]: umple(s,q,t,1)
        elif t==tb:
            bb,ba=int(r['bb'][ib]),int(r['ba'][ib]); 
            if bb>0 and ba>bb:
                for s in (JOS,SUS):
                    o=viu[s]
                    if o and t>o[2] and ((ba<=o[0]) if s==JOS else (bb>=o[0])): umple(s,o[1],t,2)
            trimite(M.la_eveniment(dict(fel='cotatie',piata=pf,t=t,bid=bb*pas if bb>0 else None,ask=ba*pas if ba>0 else None,ad_bid=float(r['d'][ib,2]),ad_ask=float(r['d'][ib,5]),ad_med_bid=float(r['mB'][ib]),ad_med_ask=float(r['mA'][ib]))),t); ib+=1
        else: trimite(M.la_eveniment(dict(fel='binance',piata=pf,t=t,pret=float(r['np'][i_n]))),t); i_n+=1
    return fil
if __name__=='__main__':
    pf,zi=(sys.argv+['PF_MONUSD','2026-11-04'])[1:3] if len(sys.argv)>2 else ('PF_MONUSD','2026-11-04'); r=prelucreaza(pf,zi)
    for k in (1.,.3):
        t=time.time(); f=reda(pf,zi,r,k=k); x=sim4(pf,zi,r,k=k); g=x['fil']; n=min(len(f),len(g)); dif=sum(1 for a,b in zip(f,g) if a[0]!=b['t'] or a[1]!=b['sens'] or abs(a[3]/b['p']-1)>1e-9 or abs(a[4]-b['q'])>1e-3*b['q']); print(pf,zi,'k',k,'umpleri Python',len(f),'C',len(g),'diferite',dif,round(time.time()-t,1),'s')
        for a,b in list(zip(f,g))[:4]: print('  ',a,tuple(b)[:8])
