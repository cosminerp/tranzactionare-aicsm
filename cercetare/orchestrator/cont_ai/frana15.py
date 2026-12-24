import sys; sys.path.insert(0,'/home/claude/orch/s_manager/livrare')
import combina as K
from combina import *
K.LEVIER=3.0
G=kraken(incarca()); T=['trend_saptamanal_kraken','trend_btc_eth']
def trepte(p): return lambda dd: next((m for l,m in p if dd>=l),1.)
COORD=((.20,0.),(.13,.5),(.08,.75)); LINIAR=lambda dd: float(np.interp(dd,[0,.08,.14,.20],[1,1,.5,.25]))
FR={'fara':None,'coord 8/13/20':trepte(COORD),'liniar 8/14/20':LINIAR,'coord 6/10/20':trepte(((.20,0.),(.10,.5),(.06,.75)))}
def cont2(idx,R,E,M,fr):
    n,k=R.shape; R0=np.nan_to_num(R); g=(M*R0).sum(1); eq=0.; pk=0.; net=np.zeros(n); f=np.ones(n); pm=np.zeros(k); stop=None
    for d in range(n):
        f[d]=1. if fr is None else fr(pk-eq); m=M[d]*f[d]
        x=f[d]*g[d]-(np.abs(m-pm)*E[d]).sum()*COST_MUT
        if fr is not None and pk-eq>=.20 and stop is None: stop=idx[d]; pk=eq        # oprire si repornire manuala: varful se reia
        net[d]=x; eq+=x; pk=max(pk,eq); pm=m
    return pd.Series(net,idx),f,stop
def boot(r,fr,scal=1.,medie=1.,nr=3000,bloc=20):
    x=r.to_numpy(); x=x-x.mean()*(1-medie); i=np.random.default_rng(5).integers(0,len(x)-bloc,(nr,19)); y=x[(i[:,:,None]+np.arange(bloc)).reshape(nr,-1)[:,:365]]; e=np.zeros(nr); v=np.zeros(nr); hit=np.zeros(nr,bool); mx=np.zeros(nr)
    for d in range(365):
        dd=v-e
        if fr is None: m=np.ones(nr)
        elif fr is LINIAR: m=np.interp(dd,[0,.08,.14,.20],[1,1,.5,.25])
        else:
            m=np.ones(nr)
            for l,q in sorted(fr): m=np.where(dd>=l,q,m)
        e=e+np.where(hit,0,y[:,d]*m); v=np.maximum(v,e); mx=np.maximum(mx,v-e); hit|=(v-e)>=.20
    return [round(100*float(hit.mean()),1),round(100*float(e.mean()),1),round(100*float((e<0).mean()),1),round(100*float(np.median(mx)),1)]
for et,S in (('trend',T),('trend + 1/2 finantare',T+['finantare']),('trend + 1/2 finantare + model A',T+['finantare','model_A_kraken'])):
    idx,R,E=matrice(G,S); fam=[familie(s) for s in S]
    for t in (.12,.15):
        M=ponderi(idx,R,E,fam,tinta=t); de=start_cont(idx,M); r0=None; print('==',et,'tinta',t,'expunere medie',round(float((M*E).sum(1)[idx>=de].mean()),2),'max',round(float((M*E).sum(1).max()),2))
        for n,fr in FR.items():
            r,f,st=cont2(idx,R,E,M,fr); m=masura(r,de); r0=r[de:DEV_PANA] if r0 is None else r0; b=COORD if n.startswith('coord 8') else ((.20,0.),(.10,.5),(.06,.75)) if n.startswith('coord 6') else fr
            print('  ',f'{n:16s}',{k:m[k] for k in ('net_an_pct','vol_an_pct','sharpe','t','scadere_max_pct')},'frana medie',round(float(f[idx>=de].mean()),2),'stop',st and str(st.date()),'un an [stop20,net,minus,DDmed]',boot(r0,b),'jumatate',boot(r0,b,medie=.5),'zero',boot(r0,b,medie=0.))
