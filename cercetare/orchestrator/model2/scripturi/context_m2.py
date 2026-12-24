"""Contextul din surse externe (cunoscut la inchiderea zilei d): frica/lacomie si cresterea stablecoinurilor pe 30 de zile, cu o zi intarziere in plus la stablecoins."""
import json, os, numpy as np, pandas as pd
D = '/home/claude/orch/date/'
def context_extra():
    o = {}
    if os.path.exists(D + 'fng.json'):
        d = json.load(open(D + 'fng.json'))['data']; s = pd.Series({pd.Timestamp(int(x['timestamp']), unit='s').normalize(): float(x['value']) for x in d}).sort_index(); s = s[s.index < '2026-12-24']; o['fng'] = s.asfreq('D').ffill(limit=5).rolling(3, min_periods=1).mean()
    if os.path.exists(D + 'stablecoins.json'):
        d = json.load(open(D + 'stablecoins.json')); s = pd.Series({pd.Timestamp(int(x['date']), unit='s').normalize(): float((x.get('totalCirculatingUSD') or {}).get('peggedUSD', np.nan)) for x in d}).sort_index(); s = s[s.index < '2026-12-24'].asfreq('D').ffill(limit=5); s = s.where(s > 1e8); o['stab30'] = np.log(s).diff(30).shift(1)
    return o
