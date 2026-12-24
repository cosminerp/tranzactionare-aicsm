"""A1. Testul de scurgeri, pe codul LUI (semnal.py): la fiecare zi `zi`, datele brute se taie la `zi` INAINTE de orice prelucrare (si inainte de taierea contractelor scoase din comun.py),
iar in varianta a doua viitorul e inlocuit cu zgomot. Se refac trasaturile, se reantreneaza luna si se compara scorurile cu cele salvate de el, bit cu bit."""
import sys, os, time, json, csv, gzip
sys.path.insert(0, '/home/claude/orch/s_model2/livrare'); sys.path.insert(1, '/home/claude/orch/s_model2/cod'); sys.path.insert(2, '/home/claude/orch/comun')
import numpy as np, pandas as pd, semnal
from comun import panou, D, spread_istoric_pb, e_moneda
from date_m2 import finantare_zi; from context_m2 import context_extra
L = '/home/claude/orch/s_model2/lucru/'; OUT = '/home/claude/orch/s_judecator/lucru/m2/'
ZILE = sys.argv[1:] or ['2023-05-17', '2024-09-10', '2025-03-21', '2025-11-12', '2026-08-27']
def kraken_la(zi):
    """ce se stia la inchiderea zilei zi: contractele scoase traiesc pana la ultima zi cu volum DE PANA ATUNCI (nu din viitor)"""
    P = panou('kraken_zilnic.csv.gz'); Q = panou('kraken_scoase_zilnic.csv.gz'); nou = [s for s in Q['c'].columns if s not in P['c'].columns]; idx = P['c'].index.union(Q['c'].index); idx = idx[idx <= zi]; sc = {r[0]: r[1] for r in csv.reader(open(D + 'kraken_scoase.csv')) if len(r) > 1 and r[0].startswith('PF_')}
    v = Q['vol'][nou].reindex(idx); ult = (v > 0)[::-1].cummax()[::-1]
    for s in nou:
        if s in sc: ult.loc[idx > pd.Timestamp(sc[s]), s] = False
    X = {c: pd.concat([P[c].reindex(idx), Q[c][nou].reindex(idx).where(ult)], axis=1) for c in P}; k = [s for s in X['c'].columns if e_moneda(s)]; return {c: x[k] for c, x in X.items()}
t0 = time.time(); B = {'spot': panou('zilnic.csv.gz'), 'perp': panou('binance_perp_zilnic.csv.gz'), 'prima': panou('binance_prima_zilnic.csv.gz'), 'fin_binance': finantare_zi('binance_finantare.csv.gz')}; ex = context_extra(); print('incarcat', round(time.time() - t0), flush=True)
z = np.load(L + 'aux_v4.npz'); T = pd.DatetimeIndex(z['T']); act = z['activ']; N = len(act); S = {}
for et in ('s4', 's4v'):
    for m in ('ARB_7', 'LIN_S'): q = np.load(L + f'{et}_{m}.npz'); S[et, m] = (q['rows'], q['s'])
def salvat(m, d):
    o = np.full(N, np.nan, np.float32)
    for et in ('s4', 's4v'): r, s = S[et, m]; k = (r // N == d) & np.isfinite(s); o[r[k] % N] = s[k]
    return o
REZ = []
for zi in ZILE:
    t1 = time.time(); zi = pd.Timestamp(zi); d = int(np.searchsorted(T, zi)); taie = lambda x: {k: v[v.index <= zi] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= zi]
    date = {k: taie(v) for k, v in B.items()}; date['kraken'] = kraken_la(zi); date['extra'] = {k: v[v.index <= zi] for k, v in ex.items()}
    q = semnal.pregateste(date, zi); mo = semnal.antreneaza(q); r = q['zi'] == len(q['P']['T']) - 1; ac = q['rows'][r] % q['N']; nm = [str(q['P']['nume'][i]) for i in ac]
    sA = np.mean([g.predict(semnal.matrice_arb({**q, 'X': q['X'][r], 'zi': q['zi'][r]})) for g in mo['arb']], 0).astype(np.float32); sL = (np.nan_to_num(q['X'][r]) @ mo['lin']).astype(np.float32); poz = {str(a): i for i, a in enumerate(act)}; ii = np.array([poz.get(x, -1) for x in nm])
    pauza = mo['luna'] - pd.Timedelta(days=9); rz = {'zi': str(zi.date()), 'piete_refacute': len(nm), 'nume_lipsa_la_el': int((ii < 0).sum()), 'luna_model': str(mo['luna'].date()), 'ultima_zi_de_antrenare': str(pauza.date())}
    for m, s in (('ARB_7', sA), ('LIN_S', sL)):
        o = salvat(m, d); ale = o[ii[ii >= 0]]; mele = s[ii >= 0]; k = np.isfinite(ale); rz[m] = {'comparate': int(k.sum()), 'salvate_in_ziua_asta': int(np.isfinite(o).sum()), 'identice_bit': int((ale[k] == mele[k]).sum()), 'dif_max': float(np.abs(ale[k] - mele[k]).max()), 'corelatie': float(np.corrcoef(ale[k], mele[k])[0, 1])}
    rz['secunde'] = round(time.time() - t1); REZ.append(rz); print(json.dumps(rz), flush=True); json.dump(REZ, open(OUT + 'scurgeri.json', 'w'), indent=1); del q, mo, date
print('gata', round(time.time() - t0))
