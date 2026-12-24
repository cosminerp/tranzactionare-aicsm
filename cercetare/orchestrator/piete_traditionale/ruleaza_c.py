"""Ruleaza C1-C3 pana la 31.12.2024 si C4 pana la 31.08.2026. Seiful nu se afiseaza."""
from familia_c import *
from ruleaza_a import finantare_medie_2026
PF = {'GC=F': 'PF_XAUUSD', 'SI=F': 'PF_XAGUSD', 'USO': 'PF_WTIOILUSD', 'BNO': 'PF_BRENTOILUSD', '^NDX': 'PF_QQQXUSD', '^GSPC': 'PF_SPYXUSD', 'NVDA': 'PF_NVDAXUSD', 'AMD': 'PF_AMDUSD', 'MU': 'PF_MUUSD', 'MSTR': 'PF_MSTRXUSD', 'COIN': 'PF_COINXUSD', 'BTC-USD': 'PF_XBTUSD', 'SOXL': 'PF_SOXLUSD', 'SOXS': 'PF_SOXSUSD'}
def preturi(Y): return {s: (g.c if s.startswith('^') or '=' in s or s == 'BTC-USD' else g.adj) for s, g in Y.items() if s in PF}
def cost_fin(col, stres=1.0): m = finantare_medie_2026(); s = {c: c.split('|')[1] for c in col}; return {c: cost_latura(PF[x], stres=stres) / 1e4 for c, x in s.items()}, {c: (.10 if x in ('USO', 'BNO') else max(.10, m.get(PF[x], .10))) for c, x in s.items()}
if __name__ == '__main__':
    Y = yahoo(None); P = preturi(Y); out = {}
    for nume, fel in (('C1', 'revenire'), ('C2', 'trend')):
        W, R = perechi(P, fel, pana=DEV_PANA); c, f = cost_fin(W.columns); d, det = bani(W, R, c, f, 0.0); out[nume] = rezumat(d); out[nume]['net_cost_x1.5'] = rezumat(d, stres=1.5)['net_an_pct']; d.to_pickle(LU + nume + '_dev.pkl'); print(nume, out[nume])
        det = pd.DataFrame(det, index=W.index, columns=W.columns)[:DEV_PANA]; pp = det.T.groupby(lambda c: c.split('|')[0]).sum().T; g0 = pd.DataFrame((W.to_numpy() * R.to_numpy()), index=W.index, columns=W.columns)[:DEV_PANA].T.groupby(lambda c: c.split('|')[0]).sum().T
        out[nume]['pe_pereche'] = {q: {'din': str((pp[q] != 0).idxmax())[:10], 'brut_an_pct': round(100 * float(g0[q].loc[(pp[q] != 0).idxmax():].mean()) * 261, 2), 'net_an_pct': round(100 * float(pp[q].loc[(pp[q] != 0).idxmax():].mean()) * 261, 2), 't_brut': round(nw_t(g0[q].loc[(pp[q] != 0).idxmax():]), 2), 't_net': round(nw_t(pp[q].loc[(pp[q] != 0).idxmax():]), 2)} for q in pp}; [print('   ', q, v) for q, v in out[nume]['pe_pereche'].items()]
    m = finantare_medie_2026(); d = dublu_short(P, pana=DEV_PANA); out['C3'] = rezumat(d); out['C3']['net_cost_x1.5'] = rezumat(d, stres=1.5)['net_an_pct']; d.to_pickle(LU + 'C3_dev.pkl'); print('C3', out['C3'])
    out['C3_stres_SHORT_pe_SOXS_plateste_media_2026'] = rezumat(dublu_short(P, pana=DEV_PANA, fin=(0.0, min(0.0, m['PF_SOXSUSD'])))); print('C3 stres', out['C3_stres_SHORT_pe_SOXS_plateste_media_2026'])
    d, r, j = acelasi_activ(); x = d[:SFARSIT_ALEGERE_B]; x = x.loc[x.index[x.expunere > 0].min():]; f = lambda s: round(36500 * float(s.mean()), 1); n = x.net
    out['C4'] = {'din': str(x.index[0])[:10], 'pana': '2026-08-31', 'brut_an_pct': f(x.brut), 'cost_an_pct': f(x.cost), 'finantare_an_pct': f(x.finantare), 'net_an_pct': f(n), 'sharpe': round(float(n.mean() / n.std() * 365 ** .5), 2), 't': round(nw_t(n), 2), 'net_cost_x1.5': f(n - .5 * x.cost), 'expunere_medie': round(float(x.expunere.mean()), 2)}; print('C4', out['C4'])
    json.dump(out, open(LU + 'rez_c_alegere.json', 'w'), ensure_ascii=False, indent=1)
