"""Test cronologic pe intrările simulate înregistrate. Nu folosește bazele active."""
import json,math,statistics,collections
from pathlib import Path
from pariuai.levier_m32 import decizie,presiune
from pariuai.alocare_m32 import marja,dovada

def rezumat(v):
    w=sorted(v,key=lambda x:x[0])
    eq=peak=dd=0.
    for t,p,q,l,st in w:
        eq+=p
        peak=max(peak,eq)
        dd=max(dd,peak-eq)
    vol=sum(x[2] for x in w)
    return dict(n=len(w),pozitive=sum(1 for x in w if x[1]>0),vol=vol,net=eq,
        net_pb=eq*10000/vol if vol else None,stres=sum(x[-1] for x in w),scadere_inchisa=dd,
        levier=dict(collections.Counter(int(x[3]) for x in w)))

def compara(d):
    r={}
    for sens,name in [(1,'long'),(-1,'short')]:
        g=[x for x in d if x['sens']==sens]
        for grup in ('toate','termen','stop','altele','avantaj','explorare','vechi','învățare impusă'):
            z=[x for x in g if grup in ('toate',x['motiv'],x['tip'])]
            r[name+'_'+grup]=dict(n=len(z),pozitive=sum(x['net']>0 for x in z),
                **{k:math.fsum(x[k] or 0 for x in z) for k in ('net','gross','fee','fund','vol','frict')})
    lot=sorted([x for x in d if x['tip']=='avantaj' and x['e_net']!=None and x['spread_intrare'] is not None
              and x['finantare_pb'] is not None and x['risc'] and x['vol']>0],key=lambda x:x['entry_ts'])
    scen=collections.defaultdict(list)
    for x in lot:
        t=x['entry_ts']
        def pune(n,scara=1.,lev=x['lev']):
            cost=abs(x['fee'])+max(0,x['frict'] or 0)
            scen[n].append((x['exit_ts'],x['net']*scara,x['vol']*scara,lev,(x['net']-.25*cost)*scara))
        pune('arhivat')
        sp=x['spread_intrare']
        adv=marja(x['e_net']-max(0.,sp*10000-x['spread_pb']) if x['spread_pb'] is not None else x['e_net'],sp,x['finantare_pb'])
        if adv is None or adv<=0:continue
        pune('dupa_stres')
        pune('egal_1x',max(min(1.,10/x['vol']),.5),1)
        anterior=[g for g in d if g['sens']==x['sens'] and g['exit_ts']<t]
        frana=presiune([(g['exit_ts'],g['net'],g['motiv']=='stop') for g in anterior],t)['frana']
        valid=dovada([(g['exit_ts'],g['net'],g['risc']) for g in anterior if g['tip']=='avantaj' and g['risc']],t,True)['validat']
        # Cartea la intrare nu a fost arhivată. Două scenarii distincte, nu execuții promise.
        for n,prof,confirmat in [('fara_carte',valid,False),('carte_suficienta',valid,True),('ridicare_2x_nevalidata',False,True),('fara_dovada',True,True)]:
            plan=decizie(adv,16+sp*10000+max(0,-x['finantare_pb']),x['risc']/x['vol'],3,prof,frana,confirmat)
            if plan is None:continue
            scala=max(min(1.,10/x['vol']),plan['levier']/2 if n=='ridicare_2x_nevalidata' else plan['scara'])
            pune(n,scala,plan['levier'])
        pune('triplu_neconditionat',3,3)
    split=(min(t['entry_ts'] for t in lot)+max(t['exit_ts'] for t in lot))//2
    r['pe_perioada']={k:[rezumat([x for x in w if x[0]<split]),rezumat([x for x in w if x[0]>=split])] for k,w in scen.items()}
    r['comparatie']={k:rezumat(w) for k,w in scen.items()}
    r['perioada']=[min(t['entry_ts'] for t in lot),max(t['exit_ts'] for t in lot)]
    return r
if __name__=='__main__':
    import sys
    p=Path(sys.argv[1])
    print(json.dumps(compara(json.loads(p.read_text(encoding="utf-8"))),indent=2,ensure_ascii=False))
