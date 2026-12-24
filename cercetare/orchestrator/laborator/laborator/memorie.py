"""Memoria locala a laboratorului: panouri zi x simbol in fisiere .npz (scriere atomica). La prima rulare se umple din fisierele .csv.gz deja descarcate; apoi se adauga numai zilele incheiate."""
import csv, gzip, json, os, time
import numpy as np, pandas as pd
EPOCA = pd.Timestamp(0)
def zi_nr(idx): return ((pd.DatetimeIndex(idx) - EPOCA) // pd.Timedelta(days=1)).to_numpy().astype('int64')
def pune_in_loc(t, cale, incercari=40):
    """inlocuire atomica; pe Windows, daca ecranul sau antivirusul tine fisierul deschis o clipa, mai asteapta (cel mult 10 secunde)"""
    for i in range(incercari):
        try: os.replace(t, cale); return
        except PermissionError:
            if i == incercari - 1: raise
            time.sleep(.25)
def sterge(cale):
    try: os.remove(cale)
    except OSError: pass
def scrie_json(cale, d):
    t = str(cale) + '.tmp'
    with open(t, 'w', encoding='utf-8') as h: json.dump(d, h, ensure_ascii=False, indent=1, allow_nan=False)
    pune_in_loc(t, cale)
def citeste_json(cale, implicit=None):
    try: return json.load(open(cale, encoding='utf-8'))
    except (OSError, ValueError): return implicit
def _ms(t):
    """coloana ts (secunde, milisecunde sau text ISO) -> milisecunde UTC"""
    if t.dtype.kind in 'iuf': return t.to_numpy('int64') * (1000 if float(t.iloc[0]) < 1e11 else 1)
    return ((pd.to_datetime(t, utc=True).dt.tz_localize(None) - EPOCA) // pd.Timedelta(milliseconds=1)).to_numpy('int64')
def din_csv(cale, campuri=None, numai=None):
    """csv.gz lung (simbol, ts, ...) -> {camp: DataFrame zi x simbol}, ca in studii (float32)."""
    cap = gzip.open(cale, 'rt').readline().strip().split(','); val = [c for c in cap[2:] if campuri is None or c in campuri]
    t = pd.read_csv(cale, usecols=['simbol', 'ts'] + val, dtype={**{c: 'float32' for c in val}, 'simbol': 'str'}); t = t if numai is None else t[t.simbol.isin(numai)]
    if not len(t): return {c: pd.DataFrame() for c in val}
    zi = _ms(t.ts) // 86_400_000; return _panou(t.simbol.to_numpy(str), zi, {c: t[c].to_numpy() for c in val})
def _panou(sim, zi, val):
    S, si = np.unique(sim, return_inverse=True); T, ti = np.unique(zi, return_inverse=True); idx = pd.to_datetime(T, unit='D'); o = {}
    for c, v in val.items(): m = np.full((len(T), len(S)), np.nan, 'float32'); m[ti, si] = v; o[c] = pd.DataFrame(m, idx, S)
    return o
def prima_ora(simbol, ms, o, c, vol):
    """Bare orare -> pe piata si zi UTC: [simbol, ms, s, ora]. s = miscarea de la deschiderea zilei (la Kraken Futures = ultima tranzactie dinainte) pana la inchiderea primei bare cu volum; ora = ora acelei bare."""
    t = pd.DataFrame({'k': np.asarray(simbol), 'ms': np.asarray(ms, 'int64'), 'o': np.asarray(o, float), 'c': np.asarray(c, float), 'v': np.asarray(vol, float)}).sort_values(['k', 'ms'], kind='stable'); t['zi'] = t.ms // 86_400_000; g = ['k', 'zi']; d = t.groupby(g, sort=False).o.first(); p = t[t.v > 0].groupby(g, sort=False)[['ms', 'c']].first().join(d); p = p[p.o > 0]
    return [[k, int(z) * 86_400_000, float(q), int(h)] for (k, z), q, h in zip(p.index, p.c / p.o - 1, p.ms // 3_600_000 % 24)]
class Memorie:
    def __init__(s, radacina): s.rad = str(radacina); s.d = os.path.join(s.rad, 'memorie'); os.makedirs(s.d, exist_ok=True); s._c = {}
    def cale(s, nume): return os.path.join(s.d, nume + '.npz')
    def are(s, nume): return os.path.exists(s.cale(nume))
    def scrie(s, nume, P):
        a = next(iter(P.values())); o = {'T': zi_nr(a.index), 'S': np.array(list(a.columns), dtype=str)}
        for c, x in P.items(): o['v_' + c] = x.reindex(index=a.index, columns=a.columns).to_numpy('float32')
        t = s.cale(nume) + '.tmp.npz'; np.savez_compressed(t, **o); pune_in_loc(t, s.cale(nume)); s._c.pop(nume, None)
    def panou(s, nume, pana=None):
        if nume not in s._c:
            if not s.are(nume): return None
            with np.load(s.cale(nume), allow_pickle=False) as z: i, S = pd.to_datetime(z['T'], unit='D'), z['S']; s._c[nume] = {k[2:]: pd.DataFrame(z[k], i, S) for k in z.files if k.startswith('v_')}      # fisierul se inchide: pe Windows altfel nu poate fi inlocuit
        return {k: (x if pana is None else x[x.index <= pana]) for k, x in s._c[nume].items()}
    def uita(s, nume=None): s._c.pop(nume, None) if nume else s._c.clear()
    def adauga(s, nume, randuri, campuri, pana=None):
        """randuri = [(simbol, ms, v1, v2, ...)]: scrie peste zilele acelea; zilele de dupa `pana` nu intra (o zi neincheiata nu intra niciodata)."""
        if not randuri: return 0
        zi = np.array([int(r[1]) // 86_400_000 for r in randuri]); lim = zi_nr([pd.Timestamp(pana)])[0] if pana is not None else 10**9; ok = zi <= lim
        if not ok.any(): return 0
        sim = np.array([str(r[0]) for r in randuri]); f = lambda x: np.nan if x is None or x == '' else float(x); val = {c: np.array([f(r[2 + j]) for r in randuri], 'float32')[ok] for j, c in enumerate(campuri)}; N = _panou(sim[ok], zi[ok], val); V = s.panou(nume)
        if V:
            idx = V[campuri[0]].index.union(N[campuri[0]].index); col = list(V[campuri[0]].columns) + [c for c in N[campuri[0]].columns if c not in V[campuri[0]].columns]; o = {}
            for c in set(V) | set(campuri):
                a = V[c].reindex(index=idx, columns=col).to_numpy('float32', copy=True) if c in V else np.full((len(idx), len(col)), np.nan, 'float32')
                if c in N: n = N[c].reindex(index=idx, columns=col).to_numpy('float32'); m = np.isfinite(n); a[m] = n[m]
                o[c] = pd.DataFrame(a, idx, col)
            N = {c: o[c] for c in list(V) + [c for c in campuri if c not in V]}
        s.scrie(nume, N); return int(ok.sum())
    # serii Yahoo: calendar propriu fiecarei piete
    def yahoo(s, pana=None):
        if '_yahoo' not in s._c:
            f = os.path.join(s.d, 'yahoo.npz')
            if not os.path.exists(f): return {}
            with np.load(f, allow_pickle=False) as z: s._c['_yahoo'] = {str(k): pd.DataFrame(z['v%d' % i], pd.to_datetime(z['t%d' % i], unit='D'), ['ts', 'o', 'c', 'adj']) for i, k in enumerate(z['S'])}
        return {k: (x if pana is None else x[x.index <= pana]) for k, x in s._c['_yahoo'].items()}
    def scrie_yahoo(s, Y):
        o = {'S': np.array(list(Y), dtype=str)}
        for i, x in enumerate(Y.values()): o['t%d' % i] = zi_nr(x.index); o['v%d' % i] = x[['ts', 'o', 'c', 'adj']].to_numpy('float64')
        f = os.path.join(s.d, 'yahoo.npz'); np.savez_compressed(f + '.tmp.npz', **o); pune_in_loc(f + '.tmp.npz', f); s._c.pop('_yahoo', None)
def yahoo_din_randuri(t):
    """DataFrame (simbol, ts secunde, o, c, adj) -> {simbol: serie pe zile}. Eticheta = data UTC a (deschiderii + 2 ore): valutele si Sydney deschid la 23:00 UTC."""
    O = {}; t = t.assign(zi=(pd.to_datetime(t.ts, unit='s') + pd.Timedelta(hours=2)).dt.floor('D'))
    for s, g in t.groupby('simbol'):
        g = g.dropna(subset=['c']); g = g[g.c > 0].drop_duplicates('zi', keep='last').set_index('zi').sort_index()[['ts', 'o', 'c', 'adj']]
        if (g.adj <= 0).any(): g['adj'] = g.c                                        # Yahoo da uneori pret ajustat negativ (Coreea): se foloseste pretul simplu
        if len(g): O[str(s)] = g.astype('float64')
    return O
def importa(M, baze, jurnal=print):
    """Prima rulare: umple memoria din folderele deja descarcate. Intoarce lista fisierelor lipsa."""
    ga = lambda n: next((os.path.join(b, n) for b in baze if b and os.path.exists(os.path.join(b, n))), None); lipsa = []
    def pas(nume, fisier, f):
        if M.are(nume): return
        c = ga(fisier)
        if c is None: lipsa.append(fisier); return
        f(c); jurnal(f'  memorie: {nume} din {fisier}')
    simplu = lambda nume, campuri=None: (lambda c: M.scrie(nume, din_csv(c, campuri)))
    pas('kraken_viu', 'kraken_zilnic.csv.gz', simplu('kraken_viu')); pas('kraken_scos', 'kraken_scoase_zilnic.csv.gz', simplu('kraken_scos'))
    def fin(c):
        t = pd.read_csv(c, usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'str'}); zi = _ms(t.ts) // 86_400_000; g = t.assign(zi=zi).groupby(['zi', 'simbol']).rata_relativa.agg(['sum', 'count']); s, n = g['sum'].unstack(), g['count'].unstack(); s.index = n.index = pd.to_datetime(s.index, unit='D'); M.scrie('kraken_fin', {'f': s, 'ore': n})
    pas('kraken_fin', 'kraken_finantare.csv.gz', fin)
    def est(c): x = pd.read_csv(c, index_col=0, parse_dates=True); M.scrie('kraken_fin_estimata', {'f': x})
    pas('kraken_fin_estimata', 'finantare_zilnica_kraken.csv.gz', est)
    def spr(c):
        o = {'bid': {}, 'ask': {}}
        for l in gzip.open(c, 'rt'):
            q = json.loads(l)
            for T, V in zip(q['T'], q['V']):
                for k in o: v = V[k].get('best_price') or V[k].get('bestPrice'); o[k].setdefault(q['s'], {}).update({t // 86400: _n(x) for t, x in zip(T, v)})
        P = {k: pd.DataFrame(v).sort_index().astype('float32') for k, v in o.items()}; sc = ga('kraken_scoase_spread.csv.gz')
        if sc:
            q = pd.read_csv(sc); q['zi'] = q.ts // 86400
            for k in o: b = q.pivot(index='zi', columns='simbol', values=k).astype('float32'); P[k] = pd.concat([P[k], b[[s for s in b.columns if s not in P[k].columns]]], axis=1).sort_index()
        for k in o: P[k].index = pd.to_datetime(P[k].index, unit='D')
        M.scrie('kraken_spread', P)
    pas('kraken_spread', os.path.join('analitice', 'spreads_86400.jsonl.gz'), spr)
    def fb(c):
        t = pd.read_csv(c); k = [x for x in t.columns if x not in ('simbol', 'ts')][0]; zi = (np.round(_ms(t.ts) / 60_000) - 1) // 1440; g = t.assign(zi=zi.astype('int64')).groupby(['zi', 'simbol'])[k].agg(['sum', 'count']); s, n = g['sum'].unstack(), g['count'].unstack(); s.index = n.index = pd.to_datetime(s.index, unit='D'); M.scrie('binance_fin', {'f': s, 'n': n})
    pas('binance_fin', 'binance_finantare.csv.gz', fb); pas('binance_perp', 'binance_perp_zilnic.csv.gz', simplu('binance_perp')); pas('binance_prima', 'binance_prima_zilnic.csv.gz', simplu('binance_prima')); pas('binance_spot', 'zilnic.csv.gz', simplu('binance_spot'))
    ist = os.path.join(os.environ.get('AITRADING_PROIECT', ''), 'date', 'cont_ai', 'model2', 'istoric.npz')           # daca istoricul spot nu e in foldere, se citeste (numai citire) cel al modelului 2 din aplicatie, care are si monedele scoase
    if os.path.exists(ist):
        with np.load(ist, allow_pickle=False) as z:
            for nume, g, fis in (('binance_spot', 'spot', 'zilnic.csv.gz'), ('binance_perp', 'perp', 'binance_perp_zilnic.csv.gz'), ('binance_prima', 'prima', 'binance_prima_zilnic.csv.gz')):
                ch = [k[len(g) + 1:-2] for k in z.files if k.startswith(g + '|') and k.endswith('|v')]
                if not M.are(nume) and ch: M.scrie(nume, {c: pd.DataFrame(z[f'{g}|{c}|v'], pd.to_datetime(z[f'{g}|{c}|i'], unit='D'), [str(q) for q in z[f'{g}|{c}|c']]) for c in ch}); lipsa = [x for x in lipsa if x != fis]; jurnal(f'  memorie: {nume} din istoricul modelului 2')
    def copie(c):                                                                                    # prima bara orara cu volum, scoasa din toate barele orare Kraken pana la 23.12.2026
        with open(c, 'rb') as a, open(M.cale('kraken_ora') + '.tmp', 'wb') as b: b.write(a.read())
        pune_in_loc(M.cale('kraken_ora') + '.tmp', M.cale('kraken_ora'))
    pas('kraken_ora', 'kraken_prima_ora.npz', copie)
    pas('xspot', 'xstocks_zilnic.csv.gz', simplu('xspot', ['o', 'h', 'l', 'c', 'vol', 'n']))
    if not os.path.exists(os.path.join(M.d, 'yahoo.npz')):
        c = ga('traditional_lung.csv.gz')
        if c: M.scrie_yahoo(yahoo_din_randuri(pd.read_csv(c, usecols=['simbol', 'ts', 'o', 'c', 'adj']))); jurnal('  memorie: yahoo din traditional_lung.csv.gz')
        else: lipsa.append('traditional_lung.csv.gz')
    for n in ('cost_kraken.json', 'kraken_instrumente.json', 'xstocks_ticker.json', 'fng.json', 'stablecoins.json', 'kraken_scoase.csv', 'binance_perp_info.json'):
        t = os.path.join(M.d, n)
        if not os.path.exists(t):
            c = ga(n)
            if c: open(t, 'wb').write(open(c, 'rb').read())
            else: lipsa.append(n)
    return lipsa
def _n(x):
    try: return float(x)
    except (TypeError, ValueError): return np.nan
