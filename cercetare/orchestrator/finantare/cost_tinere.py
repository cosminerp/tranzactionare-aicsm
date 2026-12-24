"""Costul REAL de ținere pe Kraken, pentru toate sursele: finanțarea așteptată pe LONG și pe SHORT, în % pe an din valoarea poziției.
Pozitiv = plătești, negativ = încasezi. Funcție pură peste finantare_kraken.json (măsurată pe 17.12.2025-23.12.2026)."""
import json, os
_J = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'finantare_kraken.json')))
_TR = ((5, '1-5'), (20, '6-20'), (40, '21-40'), (80, '41-80'), (10**9, 'peste 80'))
_ord = [s for s, v in _J['tabel'].items() if v['fel'] == 'moneda']                       # ordonate după volum
_cls = {s: next(n for r, n in _TR if i + 1 <= r) for i, s in enumerate(_ord)}
def _med(L): L = sorted(L); n = len(L); return (L[n // 2] + L[(n - 1) // 2]) / 2 if n else 0.
_mt = {n: _med([_J['tabel'][s]['media_an_pct_365'] for s in _ord if _cls[s] == n]) for _, n in _TR}
def finantare_an_pct(simbol=None, rang=None):
    """Finanțarea așteptată (% pe an, plătită de LONG): jumătate media pieței pe 365 de zile (tăiată la ±60), jumătate media treptei ei de volum. Fără simbol: media treptei după rang."""
    if simbol in _cls: return .5 * max(-60., min(60., _J['tabel'][simbol]['media_an_pct_365'])) + .5 * _mt[_cls[simbol]]
    if simbol in _J['tabel']: v = _J['tabel'][simbol]; x = v['media_an_pct_90']; return max(-60., min(60., x if x is not None else v['media_an_pct_365']))
    return _mt[next(n for r, n in _TR if (rang or 60) <= r)]
def cost_tinere(simbol=None, sens='LONG', rang=None):
    f = finantare_an_pct(simbol, rang); return round(f if sens.upper() == 'LONG' else -f, 2)
if __name__ == '__main__':
    print('pe trepte de volum (LONG platește, % pe an):', {k: round(v, 1) for k, v in _mt.items()})
    for s in ('PF_XBTUSD', 'PF_ETHUSD', 'PF_SOLUSD', 'PF_ADAUSD', 'PF_DOTUSD', 'PF_NVDAXUSD'): print(s, 'LONG', cost_tinere(s), 'SHORT', cost_tinere(s, 'SHORT'))
