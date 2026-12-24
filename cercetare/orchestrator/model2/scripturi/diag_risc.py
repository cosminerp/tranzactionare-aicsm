"""DEV: neutralizare suplimentara: beta la ETH si primii K factori statistici ai reziduurilor (120 de zile, refacuti saptamanal)."""
from runda import *
M,S=incarca(); a=list(M.activ); T=M.T; n,N=M.R.shape; e=rezidual_zi(M.R,np.maximum(M.v60,.01),M.b1,M.b2,M.gama,a.index('BTC'),a.index('ETH'),None); e=np.clip(e,-5,5)
def incarcaturi(pn,K,L_=120):
    r=M.rk if pn=='kraken' else M.rb; U=np.nan_to_num(r,nan=1e9)<=130; F=np.zeros((n,N,K),np.float32); d0=M.d0k if pn=='kraken' else M.d0b
    for d in range(d0,n,7):
        i=np.flatnonzero(U[d]); x=e[max(0,d-L_+1):d+1][:,i]; ok=np.isfinite(x).sum(0)>=45; i=i[ok]; x=np.nan_to_num(x[:,ok]); x=x-x.mean(1,keepdims=True)
        if len(i)<20: continue
        u,s,vt=np.linalg.svd(x,full_matrices=False); q=(vt[:K]*np.sqrt(len(i))).T; F[d:d+7][:,i]=q[None]*M.vol[d,i][None,:,None]           # incarcatura in randament = incarcatura in reziduu x volatilitate
    return F
pt0=pondere_tinta; stare={}
def ptK(z,vol,b1,bm,plafon=3.):
    G=np.concatenate([np.ones((len(z),1)),np.nan_to_num(b1,nan=1.)[:,None],np.nan_to_num(bm.real,nan=1.)[:,None],stare['F'][stare['d']][bm.imag.astype(int)]],1).astype(float); D=1/vol; GD=G*D[:,None]; A=G.T@GD+1e-9*np.eye(G.shape[1]); w=D*(z-G@np.linalg.solve(A,GD.T@z)); g=np.abs(w).sum(); k=1/g; w=w*k; cap=plafon/len(z)
    for _ in range(4): w=np.clip(w,-cap,cap); w=w-GD@np.linalg.solve(A,G.T@w); g=np.abs(w).sum(); w=w/g; k=k/g
    return np.clip(w,-cap*1.05,cap*1.05),k
g=simuleaza.__globals__; bm0=M.bm; cod=1j*np.arange(N)[None]
class Zi:                                               # afla ziua curenta din apelul lui bm[d, idx]
    def __init__(s,x): s.x=x
    def __getitem__(s,q): stare['d']=q[0]; return s.x[q]
res={}
for nm,s in (('MIX-7S',[S['ARB_7'],S['LIN_S']]),('ARB-7',[S['ARB_7']])):
    for pn in ('kraken','binance'):
        d,_=M.ruleaza(s,pn,neted=1,H=7.); f=fisa(d); print(nm,pn,'de baza          net',f['net'],'Sh',f['sharpe'],f['sharpe_ani'],'rot',f['rotatie_zi_pct'],flush=True); E2=np.nan_to_num(M.b2)[:,:,None]
        for et,F in (('ETH',E2),('ETH+1 factor',np.concatenate([E2,incarcaturi(pn,1)],2)),('ETH+3 factori',np.concatenate([E2,incarcaturi(pn,3)],2)),('ETH+5 factori',np.concatenate([E2,incarcaturi(pn,5)],2))):
            stare['F']=F; M.bm=Zi(bm0+cod); g['pondere_tinta']=ptK; d,_=M.ruleaza(s,pn,neted=1,H=7.); g['pondere_tinta']=pt0; M.bm=bm0; f=fisa(d); print(nm,pn,f'{et:16s} net',f['net'],'Sh',f['sharpe'],f['sharpe_ani'],'rot',f['rotatie_zi_pct'],f['regim'],flush=True)
