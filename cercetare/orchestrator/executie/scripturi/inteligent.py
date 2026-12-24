"""OBSERVAȚII cerute de coordonator (fără nicio alegere): (a) la spread sub 2 pb merită să așteptăm mereu? (b) când prețul fuge repede cât timp așteptăm, merită să trecem pe taker?"""
from baza import *; from analiza import nw, incarca, med
import ctypes as C
R=incarca(); s=R['spr'].astype(float); v=R['vol'].astype(float); b=R['bloc']; c=R['3_asteapta_15m|c|cost'].astype(float); ci=R['1_imediat|c|cost'].astype(float); d=ci-c; K=s<2; o={'a':{},'b':{}}
print('(a) spread sub 2 pb: economia (imediat - pasiv), pb, dupa ce se stie la decizie')
def rand(nume,k):
    m,e=med(d,b,k); a,_=med(c,b,k); o['a'][nume]=[int(k.sum()),round(float(m),2),round(float(e),2),round(float(a),2)]; print('  %-44s n=%6d economie %5.2f±%.2f  pasiv %.2f'%(nume,k.sum(),m,e,a))
rand('toate',K)
q=np.quantile(v[K],[.2,.5,.8,.95,.99]); print('  praguri vol',q.round(0))
for n,k in (('vol cele mai linistite 20%',v<q[0]),('vol 20-50%',(v>=q[0])&(v<q[1])),('vol 50-80%',(v>=q[1])&(v<q[2])),('vol 80-95%',(v>=q[2])&(v<q[3])),('vol 95-99%',(v>=q[3])&(v<q[4])),('vol cele mai agitate 1%',v>=q[4])): rand(n,K&k)
for h,et in ((60,'1 min'),(300,'5 min')):
    x=R['r%d'%h]/(v*np.sqrt(h/3600)); q=np.nanquantile(x[K],[.01,.05,.95,.99])
    for n,k in (('pretul a FUGIT de noi in ultimele %s, cele mai mari 1%%'%et,x>=q[3]),('  idem 1-5%',(x>=q[2])&(x<q[3])),('a venit spre noi, cele mai mari 1%',x<=q[0]),('  idem 1-5%',(x>q[0])&(x<=q[1]))): rand(n+' ['+et+']',K&np.isfinite(x)&k)
for n,k in (('cartea de partea miscarii care fuge (dez>0,8)',R['dez']>.8),('cartea impotriva (dez<-0,8)',R['dez']<-.8)): rand(n,K&k)
u=np.array([(d[K&(b==g)]).mean() for g in np.unique(b[K])]); o['a']['ore_in_care_asteptarea_e_mai_ieftina_pct']=round(100*float((u>0).mean()),1); print('  ore in care asteptarea a fost mai ieftina in medie: %.0f%% din %d (cea mai proasta ora: %.2f pb)'%(100*(u>0).mean(),len(u),u.min()))
pm=[(a,d[K&(R['sim']==a)].mean()) for a in np.unique(R['sim'][K]) if (K&(R['sim']==a)).sum()>200]; print('  pe piete:',[(a,round(float(x),2)) for a,x in pm])
# (b) cat timp asteptam
L=C.CDLL(W+'libtraseu.so'); P=lambda a:a.ctypes.data_as(C.c_void_p); Z={}
for sy in simboluri():
    p=Piata(sy); t=decizii(p,7205)
    if len(t)==0: continue
    spr,vol=p.trasaturi(t); k=np.isfinite(spr)&np.isfinite(vol); t,spr,vol=t[k],spr[k],vol[k]
    if len(t)==0: continue
    for sens in (1,-1):
        r=simuleaza(p,t,sens,T=900); B,A,qa=(p.bid,p.ask,p.qa) if sens>0 else (-p.ask,-p.bid,p.qb); B,A=np.ascontiguousarray(B,'i8'),np.ascontiguousarray(A,'i8'); m0=p.mid[t]
        for fel,W_,ks in ((0,0,(1,2,3,5)),(1,10,(2,3,5))):
            for kk in ks:
                sig=vol*np.sqrt((60 if fel==0 else W_)/3600)/1e4*m0; pr=np.ascontiguousarray(kk*sig,'f8'); out=np.empty(len(t),'i4'); te=np.ascontiguousarray(r['texec'],'i4')
                L.declansare(P(B),P(A),P(p.varsta),len(t),P(np.ascontiguousarray(t,'i4')),P(te),P(pr),fel,W_,P(out)); g=out>=0
                e=np.where(g,out+1,0); rest=np.maximum(0,1-qa[e]/300.); px=A[e]+rest*p.salt; ct=(px-sens*m0)/m0*1e4+5     # taker la o secunda dupa declansare
                Z.setdefault((fel,kk),[]).append((t[g],spr[g],ct[g],r['cost'][g],(r['texec'][g]-out[g])/60.,np.full(g.sum(),len(t)*1.0)[:g.sum()]))
print('\n(b) cat timp asteptam, pretul fuge: cost daca trecem ATUNCI pe taker fata de cost daca ramanem pasivi; diferenta = taker - pasiv (+ = e mai bine sa ramanem)')
N=len(R['t'])
for (fel,kk),z in Z.items():
    t,spr,ct,cp,ram,_=[np.concatenate(q) for q in zip(*z)]; tr=np.digitize(spr,[2,5,10]); nume=('de la decizie a fugit cu >= %d x miscarea de 1 min'%kk) if fel==0 else ('in ultimele 10 s a fugit cu >= %d x miscarea de 10 s'%kk); l='  %-52s %4.1f%% din ordine'%(nume,100*len(t)/N); o['b'][nume]={'procent_ordine':round(100*len(t)/N,2)}
    for i,e_ in enumerate(('<2','2-5','5-10','>10','toate')):
        k=(tr==i) if i<4 else np.ones(len(t),bool)
        if k.sum()<100: continue
        m,e=nw((ct-cp)[k],np.ones(k.sum()),t[k]//3600); l+=' | %s %+.2f±%.2f'%(e_,m,e); o['b'][nume][e_]=[int(k.sum()),round(float(ct[k].mean()),2),round(float(cp[k].mean()),2),round(float(m),2),round(float(e),2)]
    print(l+' | mai asteapta %.1f min'%ram.mean())
json.dump(o,open(W+'inteligent.json','w'),indent=1,ensure_ascii=False)
