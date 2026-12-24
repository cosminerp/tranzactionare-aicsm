"""Modelul zilnic 2, continuat zi cu zi: istoricul pana la 23.12.2026 e fluxul studiului; dupa aceea fiecare zi se calculeaza cu modulul inghetat (semnal_model2.py), cu modelul antrenat la inceputul lunii ei.
Tine in <radacina>/model2/: pozitiile ultimei zile, zilele calculate si modelul lunii. Merge cu un singur fir; circa 1,6 GB memorie in timpul antrenarii."""
import json, os, time
import numpy as np, pandas as pd
from .memorie import citeste_json, scrie_json
from .metode import tabel, ZI, AN
AICI = os.path.dirname(__file__)
def context(M):
    """frica/lacomie si cresterea stablecoinurilor, exact ca in studiu"""
    o = {}; f, st = citeste_json(os.path.join(M.d, 'fng.json')), citeste_json(os.path.join(M.d, 'stablecoins.json'))
    if f: s = pd.Series({pd.Timestamp(int(x['timestamp']), unit='s').normalize(): float(x['value']) for x in f['data']}).sort_index(); o['fng'] = s.asfreq('D').ffill(limit=5).rolling(3, min_periods=1).mean()
    if st: s = pd.Series({pd.Timestamp(int(x['date']), unit='s').normalize(): float((x.get('totalCirculatingUSD') or {}).get('peggedUSD', np.nan)) for x in st}).sort_index().asfreq('D').ffill(limit=5); s = s.where(s > 1e8); o['stab30'] = np.log(s).diff(30).shift(1)
    return o
def _taie(q, d):
    """starea de la inchiderea zilei d, din trasaturile calculate o data pentru toata luna (toate privesc numai inapoi)"""
    k = int(np.searchsorted(q['zi'], d, side='right')); P = {a: (v[:d + 1] if a in ('T', 'kc', 'fb') else v) for a, v in q['P'].items()}; return {'P': P, 'nume': q['nume'], 'G': q['G'], 'X': q['X'][:k], 'rows': q['rows'][:k], 'zi': q['zi'][:k], 'C': q['C'].iloc[:d + 1], 'A': {a: v[:d + 1] for a, v in q['A'].items()}, 'R': q['R'][:d + 1], 'N': q['N'], 'w': q['w'][:k]}
def flux_baza(cale=None):
    d = pd.read_csv(cale or os.path.join(AICI, 'inghetate', 'flux_model2.csv'), index_col=0, parse_dates=True); return d[['brut', 'cost', 'finantare', 'expunere']]
def model2(L, dosar, jurnal=print, baza=None, start=None, liniste=lambda: None, sm=None):
    """Intoarce fluxul complet pana la L.pana. baza/start se schimba numai in teste."""
    if sm is None: from .inghetate import semnal_model2 as sm
    os.makedirs(dosar, exist_ok=True); b = flux_baza() if baza is None else baza; fc = os.path.join(dosar, 'zile.csv'); fs = os.path.join(dosar, 'stare.json'); st = citeste_json(fs) or start or citeste_json(os.path.join(AICI, 'inghetate', 'model2_pozitii.json')); c = pd.read_csv(fc, index_col=0, parse_dates=True) if os.path.exists(fc) else b.iloc[:0]
    c = c[(c.index > b.index[-1]) & (c.index <= pd.Timestamp(st['zi']))]; ult = pd.Timestamp(st['zi']); tot = lambda: pd.concat([b[b.index <= L.pana], c[c.index <= L.pana]])
    if ult >= L.pana: return tot()
    M = L.M; kr = {k: L.P[k] for k in ('o', 'h', 'l', 'c', 'vol')}; date = {'spot': M.panou('binance_spot', L.pana), 'perp': M.panou('binance_perp', L.pana), 'kraken': kr, 'prima': M.panou('binance_prima', L.pana), 'fin_binance': L.fb, 'extra': context(M), 'spread': L.spread()}
    if date['spot'] is None or date['perp'] is None: raise RuntimeError('lipsesc panourile Binance pentru modelul 2')
    proaspat = min(date['spot']['c'].index[-1], date['perp']['c'].index[-1]); t0 = time.time(); q = sm.pregateste(date, L.pana); jurnal(f'  model2: trasaturi in {time.time() - t0:.0f} s'); T = q['P']['T']; S = list(kr['c'].columns); loc = {k: i for i, k in enumerate(S)}; r, _ = L.randament(S); K, F, D = L.cost(S), L.fin_kraken(S), L.intarziere(S); det = {k: float(v) for k, v in st['detinut'].items()}; mod = None; fm = os.path.join(dosar, 'model.json'); rind = []
    if proaspat < L.pana - ZI: raise RuntimeError(f'panourile Binance se opresc la {proaspat.date()}')
    for t in pd.date_range(ult + ZI, L.pana):
        z = t - ZI; d = int(np.searchsorted(T, z)); luna = z.replace(day=1)
        if mod is None or pd.Timestamp(mod['luna']) != luna:
            mod = sm.citeste_model(fm) if os.path.exists(fm) else None
            if mod is None or pd.Timestamp(mod['luna']) != luna: liniste(); t0 = time.time(); mod = sm.antreneaza(_taie(q, d), luna); sm.salveaza_model(mod, fm); jurnal(f'  model2: antrenat pentru {luna:%m.%Y} in {time.time() - t0:.0f} s')
        w, _ = sm.calculeaza(date, z, det, mod, _taie(q, d)); i = int(np.searchsorted(L.zile, t)); w = {k: v for k, v in w.items() if k in loc and np.isfinite(r[i, loc[k]])}; f = {k: (F[i, loc[k]] if np.isfinite(F[i, loc[k]]) else (.10 / AN if v > 0 else 0.0)) for k, v in w.items()}
        rind.append((t, sum(v * r[i, loc[k]] for k, v in w.items()) - sum((w.get(k, 0) - det.get(k, 0)) * D[i, loc[k]] for k in set(w) | set(det) if k in loc), sum(abs(w.get(k, 0) - det.get(k, 0)) * (K[i, loc[k]] if k in loc else .0025) for k in set(w) | set(det)), -sum(v * f[k] for k, v in w.items()), sum(abs(v) for v in w.values()))); det = {k: v * (1 + r[i, loc[k]]) for k, v in w.items()}
        if t.day == 1 or t == L.pana:                                                               # se salveaza la fiecare inceput de luna: o intrerupere nu pierde tot
            n = pd.DataFrame(rind, columns=['zi', 'brut', 'cost', 'finantare', 'expunere']).set_index('zi'); c = pd.concat([c, n]); rind = []; c.index.name = 'zi'; c.to_csv(fc + '.tmp', float_format='%.9f'); os.replace(fc + '.tmp', fc); scrie_json(fs, {'zi': str(t.date()), 'detinut': det})
    return tot()
