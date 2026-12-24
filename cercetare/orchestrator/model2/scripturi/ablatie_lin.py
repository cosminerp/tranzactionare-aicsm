"""Scoaterea pe rand a grupurilor, pe LIN-S (rapid), DEV. Diagnostic, nu alege."""
from antreneaza_s import *
import warnings; warnings.filterwarnings('ignore')
R={}
def una(nm,fara=(),numai=None):
    rows,s,B,P,nume,M=fa('v4','2024-12-31',fara,numai); np.savez(L+'tmp_abl.npz',rows=rows,s=s); S=M.scor('tmp_abl.npz',et='v4'); F={}
    for pn in ('kraken','binance'): d,W=M.ruleaza(S,pn,neted=1,H=7.); F[pn]=fisa(d)
    R[nm]={p:{k:F[p][k] for k in ('net','sharpe','t','brut','cost','fin','sharpe_ani','regim')} for p in F}; print(f"{nm:18s}",'Kraken net',F['kraken']['net'],'Sh',F['kraken']['sharpe'],F['kraken']['sharpe_ani'],'| Binance net',F['binance']['net'],'Sh',F['binance']['sharpe'],F['binance']['sharpe_ani'],flush=True)
una('toate')
for g in ('G1_flux','G2_perpetuu','G3_prima','G5_risc','G0'): una('fara '+g,(g,))
for g in ('G0','G1_flux','G2_perpetuu','G3_prima','G5_risc'): una('numai '+g,numai=(g,))
json.dump(R,open(L+'ablatie_lin.json','w'),ensure_ascii=False,indent=1,default=float)
