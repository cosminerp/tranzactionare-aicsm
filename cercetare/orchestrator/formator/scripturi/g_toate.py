"""G1–G6 și L1 pe toate piețele, DEV, cu stresurile din protocol. Porții: python3 g_toate.py G1 G2 ..."""
from alegere import *
from evaluare import fisa
fj=W+'rez/g_toate.json'; T=json.load(open(fj)) if os.path.exists(fj) else {}; P=Piete(); m2=lambda w,**k: ruleaza2(P,w,ev_ref=0,**k); t0=time.time()
for g in sys.argv[1:]:
    if g!='L1': w=latime(P,*G[g]); on=None
    else:
        w0=latime(P,*G['G3']); r=ruleaza2(P,w0,ev_ref=0,umpleri=True,Gmax=1e12,Nmax=1e12); f=r['fil']; n=np.zeros((P.M,P.NZ)); np.add.at(n,(f['m'],f['minut']//1440),1); K,A=masti(P,{'G3':(r['net'],n)}); w,on=aplica(P,K,A,{'G3':w0})
    b=fisa(P,m2(w,on=on)); T[g]={'baza':b}
    for c,kw in (('strict',dict(strict=1)),('jumatate',dict(jumatate=1)),('arbitrajist',dict(arb=1)),('latenta_5s',dict(lat_ms=5000))): f=fisa(P,m2(w,on=on,**kw)); T[g][c]={k:f[k] for k in ('net_usd_zi','t','pb_pe_rulaj','rulaj_usd_zi')}
    print(g,b['net_usd_zi'],'USD/zi (t',b['t'],')',b['pb_pe_rulaj'],'pb;',b['piete_pe_plus'],'|',{c:T[g][c]['net_usd_zi'] for c in T[g] if c!='baza'},round(time.time()-t0,1),flush=True)
json.dump(T,open(fj,'w'),ensure_ascii=False)
