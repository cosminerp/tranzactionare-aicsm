"""Runda pe datele finale: toate variantele din protocol, pe DEV. python3 runda.py [v4]"""
from evalueaza import *
import warnings; warnings.filterwarnings('ignore')
def incarca(et='v4', pre='s4_'):
    M = Lume(et); S = {}
    for k in ('LIN_7', 'LIN_MULTI', 'LIN_S', 'ARB_7', 'ARB_7L', 'ARB_7_G0', 'LIN_S_G0'):
        f = L + pre + k + '.npz'
        if os.path.exists(f): S[k], = M.scor(f, et=et)
    return M, S
def variante(M, S):
    C = [M.vol, M.r30, M.bm]; V = {}
    def pune(k, nm, s, **q):
        if all(x in S for x in s): V[k] = (nm, [S[x] for x in s], q)
    pune('1', 'MIX-7SL', ('ARB_7L', 'LIN_S'), H=7.); pune('2', 'LIN-MULTI', ('LIN_MULTI',)); pune('3', 'ARB-7L', ('ARB_7L',), H=7.); pune('4', 'LIN-S', ('LIN_S',)); pune('5', 'LIN-7', ('LIN_7',), H=7.); pune('6', 'ARB-7', ('ARB_7',), H=7.)
    m = ('ARB_7', 'LIN_S'); pune('7', 'MIX-7S top 60', m, H=7., top=60); pune('8', 'MIX-7S 20/20', m, H=7., mod='2020'); pune('9', 'MIX-7S numai G0', ('ARB_7_G0', 'LIN_S_G0'), H=7.); pune('10', 'MIX-7S curatat', m, H=7., curata=C); pune('11', 'MIX-7S asteptare', m, H=7., fel='asteptare'); pune('12', 'MIX-7S', m, H=7.)
    return V
def ruleaza(M, V, k, pn, **x): nm, s, q = V[k]; return M.ruleaza(s, pn, neted=1, **{**q, **x})
if __name__ == '__main__':
    M, S = incarca(); V = variante(M, S); O = {}
    for k, (nm, s, q) in V.items():
        F = {}
        for pn in ('kraken', 'binance'): d, W = ruleaza(M, V, k, pn); F[pn] = fisa(d); arata(k + ' ' + nm + ' ' + pn, F[pn])
        F['nota'] = nota(F['kraken'], F['binance']); print('   nota', F['nota'], '| cu finantare fixa: Kraken', F['kraken']['net_finantare_fixa'], 'Binance', F['binance']['net_finantare_fixa'], flush=True); O[k] = {'nume': nm, **F}
    json.dump(O, open(L + 'runda_v4.json', 'w'), ensure_ascii=False, indent=1, default=float)
