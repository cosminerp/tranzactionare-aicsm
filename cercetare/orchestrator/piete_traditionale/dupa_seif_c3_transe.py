"""DUPA deschiderea seifului, deci NU e dovada: C3 impartita in 5 transe egale (fiecare readusa in alta zi a saptamanii) si acelasi mecanism pe fonduri sintetice (+3x / -3x) construite din indici, pana la 31.12.2024."""
import warnings; warnings.filterwarnings('ignore')
from familia_c import *
from ruleaza_c import preturi
from ruleaza_a import finantare_medie_2026
from seif import finantare_pe_sedinte
def transe(P, pana=None, fin=(0.0, 0.0), a='SOXL', b='SOXS', **k): L = [dublu_short(P, a, b, zi=z, pana=pana, fin=fin, **k) for z in range(5)]; return sum(L) / 5
def fisa(d, stres=1.0): n = pe_zile(d.brut - stres * d.cost + d.finantare); m = masoara(n); t = m['dev_total']; return {'net_an_pct': float(t['net_an_pct']), 'vol': float(t['vol_an_pct']), 'sharpe': t['sharpe'], 't': t['t'], 'scadere': float(t['scadere_max_pct'])}
if __name__ == '__main__':
    o = {}; Y = yahoo(None); P = preturi(Y); D_ = {k: v[:DEV_PANA] for k, v in P.items()}; m = finantare_medie_2026(); fs = (min(0, m['PF_SOXLUSD']), min(0, m['PF_SOXSUSD']))
    d = transe(D_); o['5 transe, 2010-2024'] = fisa(d); o['5 transe, cost x1,5'] = fisa(d, 1.5); o['5 transe, SHORT pe SOXS plateste 5,6%/an'] = fisa(transe(D_, fin=fs)); n = pe_zile(d.net); o['pe ani %'] = {int(k): round(100 * float(v), 1) for k, v in n.groupby(n.index.year).sum().items()}; o['fara martie 2020, % pe an'] = round(100 * float(n[(n.index < '2020-03-01') | (n.index > '2020-03-31')].sum()) / 14.7, 1); w = n.resample('W').sum().sort_values(ascending=False); o['fara cele mai bune 10 saptamani, % pe an'] = round(100 * float(w.iloc[10:].sum()) / 14.8, 1); o['regimuri'] = pe_regim(n); o['banda 0 / 10 / 30 / 50%'] = [fisa(transe(D_, banda=b)) for b in (0, .1, .3, .5)]; o['intarziere 0 / 2 zile'] = [fisa(transe(D_, intarziere=i)) for i in (0, 2)]
    # mecanismul pe indici: fonduri sintetice +-3x, fara comision si fara finantare, 5 transe
    for s, a0 in (('SMH', '2000'), ('^NDX', '1985'), ('^RUT', '1987'), ('^GSPC', '1970'), ('^GDAXI', '1988'), ('EWY', '2000'), ('GC=F', '2000'), ('USO', '2006')):
        x = (Y[s].adj if not s.startswith('^') and '=' not in s else Y[s].c)[:DEV_PANA]; r = x.pct_change().fillna(0); Q = {'L': (1 + 3 * r).clip(lower=.01).cumprod(), 'S': (1 - 3 * r).clip(lower=.01).cumprod()}; q = transe(Q, a='L', b='S'); q['cost'] = 0.0; u = pe_zile(q.brut); f = lambda a, b: (lambda v: [round(36500 * float(v.mean()), 1), round(nw_t(v), 2)] if len(v) > 400 else None)(u[a:b]); o['sintetic ' + s] = {'total [%/an, t]': f(None, None), 'pana in 1999': f(None, '1999'), '2000-2009': f('2000', '2009'), '2010-2019': f('2010', '2019'), '2020-2024': f('2020', '2024')}
    json.dump(o, open(LU + 'c3_transe.json', 'w'), ensure_ascii=False, indent=1, default=float)
    for k, v in o.items(): print(k, v)
