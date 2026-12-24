"""Rularea pe toată perioada (1.10–23.12). Fără --deschide arată NUMAI zilele DEV (proba că lanțul dă același rezultat). Cu --deschide: o singură dată, prin deschide_seiful()."""
from alegere import *
import resource
class Plin(Piete):
    """Ca Piete, dar pe toată perioada și numai cu ce folosește sim3 (memorie)."""
    def __init__(s,lista=None):
        J=json.load(open(W+'pre_seif.json')); s.seif=True; s.pf=[k for k in sorted(J) if lista is None or k in lista]; s.d=[]
        for k in s.pf:
            z=np.load(W+'seif_inchis/pre_'+k+'.npz'); d={c:z[c] for c in ('et','ep','ep0','eq','ef','em','ms','F','V','hs','S','sig','soc','rata','beta','adv','vz','tick','prim_min')}; d['epl']=d['et']; d['lo']=d['hi']=d['F']; s.d.append(d)
        s.M=len(s.pf); s.NM=len(s.d[0]['F'])-1; s.NZ=s.NM//1440; s.btc=np.zeros(s.NM+1)
def ruleaza_R5(P,Q=100.,tot=False):
    kw=dict(Q=Q,cap=3*Q); W_={n:latime(P,1,k) for n,k in KR.items()}; S={n:umbra(P,w,**kw) for n,w in W_.items()}; K,A5=masti(P,S); w,on=aplica(P,K,A5,W_); o={'R5':r3(P,w,on=on,**kw)}
    if tot: o.update({n:r3(P,W_[n],**kw) for n in KR})
    return o,A5
if __name__=='__main__':
    t0=time.time(); P=Plin(); Q=float(sys.argv[1]) if len(sys.argv)>1 and sys.argv[1][0].isdigit() else 100.; o,A5=ruleaza_R5(P,Q); r=o['R5']; print('piețe',P.M,'zile',P.NZ,round(time.time()-t0,1),'s, memorie',resource.getrusage(resource.RUSAGE_SELF).ru_maxrss//1024,'MB')
    if '--deschide' not in sys.argv:
        x=r['net'][:,14:53].sum(0); m,t=nw(x); print('PROBĂ, numai DEV 15.10–22.11: %.2f USD/zi (t %.1f)'%(m,t)); np.save(W+'rez/proba_dev_plin.npy',r['net'][:,:53])
    else: np.savez(W+'rez/seif_R5_%d.npz'%Q,net=r['net'],rul=r['rul'],tax=r['tax'],fin=r['fin'],imed=r['imed'],expo=r['expo'],vz=np.array([d['vz'] for d in P.d]),A5=A5,pf=np.array(P.pf))
