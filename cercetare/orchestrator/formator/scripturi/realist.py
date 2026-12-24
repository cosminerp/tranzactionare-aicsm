"""Varianta realistă: suma ordinelor de intrare pe o parte plafonată (câte piețe stăm deodată), piețele alese după scorul din ultimele 14 zile. Din tranzacții, DEV; plus cele 304 zile-piață la 100 ms pentru R4 și R5."""
from alegere import *
def top(P,S,W_,N,Q):
    """În fiecare zi: cele mai bune N piețe după scorul celei mai bune variante; restul numai închideri."""
    K=list(S); A=np.full((P.M,P.NZ),-1)
    for z in range(7,P.NZ):
        q=np.array([scor(*S[k],z) for k in K]); j=q.argmax(0); b=q.max(0); o=np.argsort(-b)[:N]; o=o[b[o]>0]; A[o,z]=j[o]
    w,on=aplica(P,K,A,W_); return r3(P,w,on=on,Q=Q,cap=3*Q,Nmax=1e12,Gmax=1e12,umpleri=True),A
if __name__=='__main__':
    from val_general import minute
    P=Piete(); W_={n:latime(P,1,k) for n,k in KR.items()}; z0=14
    for Q in [float(x) for x in sys.argv[1].split(',')]:
        S={n:umbra(P,w,Q=Q,cap=3*Q) for n,w in W_.items()}
        for N in [int(x) for x in sys.argv[2].split(',')]:
            r,A=top(P,S,W_,N,Q); x=r['net'][:,z0:].sum(0); m,t=nw(x); pl,brut,net=minute(P,r); h=np.convolve(pl[z0*1440:],np.ones(60),'valid').min(); act=(A[:,z0:]>=0).sum(0).mean(); print('ordin %d USD, cel mult %2d piețe (în medie %4.1f), ordine pe o parte ≤ %5.0f USD: %5.2f USD/zi (t %.1f), la 50%% %5.2f; cea mai rea zi %5.1f, cele mai rele 60 min %5.1f; cădere ca 10.10.2025, numai primul strat: %5.0f USD la închidere, %5.0f la minim'%(Q,N,act,act*Q,m,t,m/2,x.min(),h,-.27*act*Q,-.49*act*Q))
