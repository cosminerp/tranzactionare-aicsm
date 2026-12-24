from evalueaza import *
import warnings; warnings.filterwarnings('ignore')
M=Lume('v2'); AM,=M.scor('s_ARB_MULTI.npz'); LS,=M.scor('s_LIN_S.npz',et='v2'); S=[AM,LS]; RK0=M.RK; R0=M.R
def r(nm,pn='kraken',**k):
    d,W=M.ruleaza(S,pn,**k); q=d.brut; print(f'{nm:52s} brut {36500*q.mean():6.1f} Sh {q.mean()/q.std()*365**.5:5.2f} rot {100*d.rotatie.mean():5.1f}',{int(y):round(36500*float(x.mean()),1) for y,x in q.groupby(q.index.year)},flush=True)
for n_ in (1,2,3,5,7,10): r(f'Kraken, preturi Kraken, mediere {n_}, fara banda',neted=n_,banda=False)
M.RK=np.where(np.isfinite(RK0),np.nan_to_num(R0),np.nan)
for n_ in (1,2,3,5,7,10): r(f'Kraken, preturi Binance, mediere {n_}, fara banda',neted=n_,banda=False)
r('Kraken, preturi Binance, mediere 1, o zi intarziere',neted=1,banda=False,intarziere=1); r('Kraken, preturi Binance, mediere 7, o zi intarziere',neted=7,banda=False,intarziere=1); M.RK=RK0
r('Kraken, preturi Kraken, mediere 1, o zi intarziere',neted=1,banda=False,intarziere=1)
for n_ in (1,3,7): r(f'Binance, mediere {n_}, fara banda','binance',neted=n_,banda=False)
r('Binance, mediere 1, o zi intarziere','binance',neted=1,banda=False,intarziere=1)
