"""MODEL2: datele publice de care are nevoie semnal.py, ca functii pure: ce cereri se fac, cum se citesc raspunsurile, cum se lipeste o zi noua de istoric. Aici nu se face nicio cerere si nu e nicio cheie: aplicatia aduce raspunsurile cu clientul ei.
Istoricul (din 2017) se livreaza o data, ca fisier .npz; apoi se adauga numai zilele incheiate. O zi neincheiata nu intra niciodata.
Folosire:  L = cereri(zi, spot, perp, kraken)              -> [(fel, simbol, url)], circa 1.900 pe zi, toate GET publice
           date = lipeste(date, zi, {(fel, simbol): json})  -> panourile cu ziua `zi` adaugata (sau inlocuita)
           salveaza(date, cale) / citeste(cale)"""
import json, os
import numpy as np, pandas as pd
SPOT, FAPI, KR = 'https://api.binance.com/api/v3', 'https://fapi.binance.com/fapi/v1', 'https://futures.kraken.com'
ZI = 86_400_000
CAMP = {'spot': ('o', 'h', 'l', 'c', 'vol_usd'), 'perp': ('o', 'h', 'l', 'c', 'vol_usd', 'cumparari_usd'), 'kraken': ('o', 'h', 'l', 'c', 'vol'), 'prima': ('o', 'h', 'l', 'c')}

def ms(zi): return int(pd.Timestamp(zi).value // 10**6) if pd.Timestamp(zi).unit == 'ns' else int((pd.Timestamp(zi) - pd.Timestamp(0)) // pd.Timedelta(milliseconds=1))
def liste():
    """Cererile care dau listele de simboluri: o data pe zi (3 cereri)."""
    return [('lista_spot', '', SPOT + '/exchangeInfo?permissions=SPOT'), ('lista_perp', '', FAPI + '/exchangeInfo'), ('lista_kraken', '', KR + '/derivatives/api/v3/instruments')]
def simboluri(jspot, jperp, jkraken):
    """(spot USDT, perpetue USDT pe monede, PF_ tranzactionabile) din raspunsurile de mai sus."""
    s = [x['symbol'] for x in jspot['symbols'] if x['quoteAsset'] == 'USDT' and x['status'] == 'TRADING']; p = [x['symbol'] for x in jperp['symbols'] if x['quoteAsset'] == 'USDT' and x['contractType'] == 'PERPETUAL' and x.get('underlyingType', 'COIN') == 'COIN' and x['status'] in ('TRADING', 'SETTLING')]
    return s, p, [x['symbol'] for x in jkraken['instruments'] if x['symbol'].startswith('PF_') and x.get('tradeable')]
def cereri(zi, spot, perp, kraken):
    """Cererile pentru ziua UTC incheiata `zi`. Limite: Binance spot 6.000 si fapi 2.400 de puncte pe minut (o cerere = 1-2 puncte, fiindca `limit` e sub 100; fara el fapi ia 5); 10 cereri pe secunda ajung cu mult sub ele."""
    a = ms(zi); b = a + ZI - 1; L = [('spot', s, f'{SPOT}/klines?symbol={s}&interval=1d&startTime={a}&endTime={b}&limit=2') for s in spot]
    L += [('perp', s, f'{FAPI}/klines?symbol={s}&interval=1d&startTime={a}&endTime={b}&limit=2') for s in perp] + [('prima', s, f'{FAPI}/premiumIndexKlines?symbol={s}&interval=1d&startTime={a}&endTime={b}&limit=2') for s in perp]
    L += [('finantare', str(k), f'{FAPI}/fundingRate?startTime={a + 3_600_000 + k * 4 * 3_600_000}&endTime={min(a + ZI + 3_599_999, a + 3_600_000 + (k + 1) * 4 * 3_600_000 - 1)}&limit=1000') for k in range(6)]          # platile din (zi 01:00, zi+1 00:59], pe bucati de 4 ore
    L += [('kraken', s, f'{KR}/api/charts/v1/trade/{s}/1d?from={a // 1000}&to={b // 1000}') for s in kraken]
    return L + [('spread', '', KR + '/derivatives/api/v3/tickers'), ('fng', '', 'https://api.alternative.me/fng/?limit=10'), ('stable', '', 'https://stablecoins.llama.fi/stablecoincharts/all')]

def _rand(P, zi, val, camp):
    """scrie {simbol: valori} pe randul `zi` al fiecarui panou; coloane noi unde apare un simbol nou"""
    zi = pd.Timestamp(zi); o = {}
    for j, c in enumerate(camp):
        x = P[c]; nou = [s for s in val if s not in x.columns]
        if nou: x = pd.concat([x, pd.DataFrame(np.nan, x.index, nou, dtype='float32')], axis=1)
        if zi not in x.index: x = pd.concat([x, pd.DataFrame(np.nan, pd.DatetimeIndex([zi]), x.columns, dtype='float32')])
        r = x.loc[zi].to_numpy(dtype='float32', copy=True); poz = {s: i for i, s in enumerate(x.columns)}
        for s, v in val.items(): r[poz[s]] = v[j]
        x = x.copy(); x.loc[zi] = r; o[c] = x.sort_index()
    return o
def lipeste(date, zi, rasp):
    """date + raspunsurile unei zile incheiate -> date noi. Raspuns lipsa sau lumanare din alta zi = NaN (semnalul sare moneda in ziua aceea)."""
    a = ms(zi); D = dict(date); v = {k: {} for k in CAMP}; f = {}
    for (fel, s), j in rasp.items():
        if fel in ('spot', 'perp', 'prima'):
            for x in j or []:
                if int(x[0]) == a: v[fel][s] = [float(x[1]), float(x[2]), float(x[3]), float(x[4])] + ([float(x[7])] if fel != 'prima' else []) + ([float(x[10])] if fel == 'perp' else [])
        elif fel == 'kraken':
            for x in (j or {}).get('candles', []):
                if int(x['time']) == a: v['kraken'][s] = [float(x[q]) for q in ('open', 'high', 'low', 'close', 'volume')]
        elif fel == 'finantare':
            for x in j or []:
                if a + 3_600_000 <= int(x['fundingTime']) < a + ZI + 3_600_000: f[x['symbol']] = f.get(x['symbol'], 0.) + float(x['fundingRate'])
    for k in CAMP:
        if v[k]: D[k] = _rand(D[k], zi, v[k], CAMP[k])
    if f: D['fin_binance'] = _rand({'r': D['fin_binance']}, zi, {s: [x] for s, x in f.items()}, ('r',))['r']
    z = pd.Timestamp(zi); ex = dict(D.get('extra') or {})
    if rasp.get(('spread', '')):
        q = {}
        for x in rasp[('spread', '')].get('tickers', []):
            if x.get('bid') and x.get('ask') and x['ask'] >= x['bid'] > 0: q[x['symbol']] = [1e4 * (x['ask'] - x['bid']) / ((x['ask'] + x['bid']) / 2)]
        if q:                                                                                       # spreadul folosit = mediana ultimelor 30 de citiri zilnice (minimum 5), ca in studiu; pana atunci ultima valoare cunoscuta
            r = _rand({'r': D['spread_brut']}, zi, q, ('r',))['r'] if 'spread_brut' in D else pd.DataFrame({k: v for k, v in q.items()}, pd.DatetimeIndex([z]), dtype='float32'); r = r.iloc[-60:]; D['spread_brut'] = r; m = r.iloc[-30:].median().where(r.iloc[-30:].notna().sum() >= 5)
            v = D['spread'].ffill().iloc[-1] if len(D['spread']) else pd.Series(dtype='float32'); m = m.fillna(v.reindex(m.index)).fillna(r.iloc[-1]); D['spread'] = _rand({'r': D['spread']}, zi, {k: [x] for k, x in m.items() if np.isfinite(x)}, ('r',))['r']
    if rasp.get(('fng', '')):
        s = pd.Series({pd.Timestamp(int(x['timestamp']), unit='s').normalize(): float(x['value']) for x in rasp[('fng', '')]['data']}).sort_index(); b = D.get('fng_brut', pd.Series(dtype=float)); b = pd.concat([b[~b.index.isin(s.index)], s[s.index <= z]]).sort_index(); D['fng_brut'] = b; ex['fng'] = b.asfreq('D').ffill(limit=5).rolling(3, min_periods=1).mean()
    if rasp.get(('stable', '')):
        s = pd.Series({pd.Timestamp(int(x['date']), unit='s').normalize(): float((x.get('totalCirculatingUSD') or {}).get('peggedUSD', np.nan)) for x in rasp[('stable', '')]}).sort_index(); s = s[s.index <= z].asfreq('D').ffill(limit=5); s = s.where(s > 1e8); ex['stab30'] = np.log(s).diff(30).shift(1)
    D['extra'] = ex; return D

def salveaza(date, cale):
    """istoricul intreg intr-un singur .npz comprimat (circa 150 MB); scriere atomica"""
    o = {}
    def pune(n, x): o[n + '|i'] = (x.index - pd.Timestamp(0)) // pd.Timedelta(days=1); o[n + '|v'] = x.to_numpy('float32' if isinstance(x, pd.DataFrame) else 'float64'); o[n + '|c'] = np.array(list(x.columns) if isinstance(x, pd.DataFrame) else [], dtype=str)
    for k, x in date.items():
        if isinstance(x, dict): [pune(f'{k}|{a}', b) for a, b in x.items()]
        else: pune(f'{k}|', x)
    t = cale + '.tmp.npz'; np.savez_compressed(t, **o); os.replace(t, cale)
def citeste(cale):
    z = np.load(cale, allow_pickle=False); D = {}
    for n in [f[:-2] for f in z.files if f.endswith('|i')]:
        k, a = n.split('|', 1); i = pd.Timestamp(0) + pd.to_timedelta(z[n + '|i'], unit='D'); c = z[n + '|c']; x = pd.DataFrame(z[n + '|v'], i, [str(q) for q in c]) if len(c) else pd.Series(z[n + '|v'], i)
        if a: D.setdefault(k, {})[a] = x
        else: D[k] = x
    return D
