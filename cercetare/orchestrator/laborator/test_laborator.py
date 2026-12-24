"""Testele laboratorului, fara retea, cu date false. Rulare: python test_laborator.py"""
import json, os, re, shutil, subprocess, sys, tempfile, time, warnings; warnings.filterwarnings('ignore')
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AICI)
import numpy as np, pandas as pd
import laborator_lunar as LL
from laborator import aduce, judeca as J, memorie as mem, metode as me, model2 as m2
from laborator.clase import clasa, e_moneda, moneda
G = np.random.default_rng(7); ZI = pd.Timedelta(days=1); bune = []
def ok(nume, cond, extra=''): bune.append(bool(cond)); print(('OK   ' if cond else 'PICAT'), nume, extra, flush=True)

# ---------- o lume falsa: 34 de monede, 12 actiuni, aur, indici, cu bursa, finantare si spread ----------
MON = ['XBT', 'ETH'] + [f'M{i:02d}A' for i in range(32)]; ACT = ['AAPLX', 'NVDAX', 'TSLAX', 'GOOGLX', 'MSTRX', 'HOODX', 'COINX', 'METAX', 'AMZNX', 'INTC', 'AMD', 'MU']; TR = ['XAU', 'XAUT', 'XAG', 'XCU', 'WTIOIL', 'NATGAS', 'QQQX', 'SPYX', 'EWZ', 'EWY', 'SAMSUNG', 'SKHY', 'SOXL', 'SOXS', 'EUR']
def lume(rad, zile=760, sfarsit='2026-12-23', trend=0.0, revenire=0.0, seed=3, list_trad=140):
    g = np.random.default_rng(seed); z = pd.date_range(end=sfarsit, periods=zile); M = mem.Memorie(rad); S = ['PF_%sUSD' % x for x in MON + ACT + TR]; nm = len(MON); N = len(S)
    def serie(n, vol, k):
        e = g.standard_t(5, n) * vol / 1.29; r = np.zeros(n); mu = 0.0
        for i in range(1, n):
            if i % 90 == 0: mu = g.choice([-1, 1]) * trend * vol
            r[i] = e[i] + mu - (revenire * r[i - 1])
        return r
    R = np.column_stack([serie(zile, .03 if j < nm else .015, j) for j in range(N)]); R[:, :nm] += (g.standard_normal(zile) * .02)[:, None]; c = 100 * np.exp(np.cumsum(R, 0)); o = np.vstack([c[:1], c[:-1]]); v = np.full((zile, N), 2e4) * (1 + np.arange(N)[::-1] / 5); d0 = zile - list_trad
    for j in range(nm, N): o[:d0, j] = c[:d0, j] = np.nan; v[:d0, j] = np.nan
    v[:, S.index('PF_EURUSD')] = 1.0; D = lambda x, col=S: pd.DataFrame(x, z, col); M.scrie('kraken_viu', {'o': D(o), 'h': D(np.fmax(o, c) * 1.01), 'l': D(np.fmin(o, c) * .99), 'c': D(c), 'vol': D(v)}); f = g.normal(0, 3e-4, (zile, N)) + 1e-4 * np.linspace(-3, 3, N); f[np.isnan(c)] = np.nan; M.scrie('kraken_fin', {'f': D(f), 'ore': D(np.where(np.isnan(f), np.nan, 24))}); M.scrie('kraken_spread', {'bid': D(c * (1 - 3e-4)), 'ask': D(c * (1 + 3e-4))})
    so = np.random.default_rng(seed + 100).uniform(-.005, .005, (zile, N)); so[np.isnan(c)] = np.nan; M.scrie('kraken_ora', {'s': D(so), 'ora': D(np.where(np.isnan(so), np.nan, 0.0))})
    B = [moneda(s) + 'USDT' for s in S[:nm]]; M.scrie('binance_perp', {'o': D(o[:, :nm], B), 'h': D(o[:, :nm], B), 'l': D(o[:, :nm], B), 'c': D(c[:, :nm], B), 'vol_usd': D(v[:, :nm], B), 'cumparari_usd': D(v[:, :nm] / 2, B)}); M.scrie('binance_spot', {'o': D(o[:, :nm], B), 'h': D(o[:, :nm], B), 'l': D(o[:, :nm], B), 'c': D(c[:, :nm], B), 'vol_usd': D(v[:, :nm], B)}); M.scrie('binance_fin', {'f': D(f[:, :nm], B), 'n': D(np.full((zile, nm), 3.0), B)})
    zl = pd.bdate_range(end=sfarsit, periods=900); Y = {}                                             # bursa: aceleasi miscari dupa listare, istoric propriu inainte
    ys = {me.yahoo(s): s for s in S[nm:] if me.yahoo(s)}; ys.update({'SOXL': 'PF_SOXLUSD', 'SOXS': 'PF_SOXSUSD'})
    for y, s in ys.items():
        x = pd.Series(100 * np.exp(np.cumsum(g.standard_normal(900) * .012)), zl); k = pd.Series(c[:, S.index(s)], z).dropna(); com = zl[zl >= k.index[0]]; x[com] = k.reindex(com) * 1.0; h = x[zl < k.index[0]]; x[h.index] = h / h.iloc[-1] * float(k.iloc[0]); Y[y] = pd.DataFrame({'ts': 0.0, 'o': x.shift(1).fillna(x), 'c': x, 'adj': x})
    M.scrie_yahoo(Y); inst = [{'symbol': s, 'category': 'Equities' if s[3:-3] in ACT + ['EWY', 'SAMSUNG', 'SKHY', 'SOXL', 'SOXS', 'EWZ'] else 'Forex' if s == 'PF_EURUSD' else 'Commodities' if s[3:-3] in TR else 'Layer 1', 'openingDate': '2026-12-01T00:00:00Z' if s == 'PF_M31AUSD' else '2024-01-01T00:00:00Z', 'tradeable': True} for s in S]
    mem.scrie_json(os.path.join(M.d, 'kraken_instrumente.json'), inst); mem.scrie_json(os.path.join(M.d, 'binance_perp_info.json'), [{'symbol': b, 'underlyingType': 'COIN', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL'} for b in B]); open(os.path.join(M.d, 'kraken_scoase.csv'), 'w').write('contract,data\n'); return M, S
T = tempfile.mkdtemp(prefix='lab_'); suma = lambda d: float(J.net(d).sum())

# 1. registrul
f = os.path.join(T, 'reg.jsonl'); r = J.Registru(f); a = r.adauga([{'cheie': f'x|{i}'} for i in range(5)]); b = J.Registru(f).adauga([{'cheie': 'x|3'}, {'cheie': 'x|9'}]); ok('registrul creste si nu numara de doua ori aceeasi casuta', a == 5 and b == 1 and J.Registru(f).total == 6)
L_ = open(f, encoding='utf-8').read().splitlines(); open(f, 'w', encoding='utf-8').write('\n'.join(L_[:2] + L_[3:]) + '\n')
try: J.Registru(f); prins = False
except RuntimeError: prins = True
ok('un rand sters din registru e prins', prins)
# 2. pragul si cele patru cuvinte
ok('pragul creste cu incercarile, niciodata sub 3', J.prag_t(1) == 3.0 and J.prag_t(400) > 3.5 and J.prag_t(4000) > J.prag_t(400))
def fals(med, vol, n, exp=1.0, fin='2026-12-23', seed=1): z = pd.date_range(end=fin, periods=n); g = np.random.default_rng(seed); x = g.standard_normal(n); x = (x - x.mean()) / x.std(); return pd.DataFrame({'brut': med + vol * x, 'cost': 1e-5, 'finantare': 0.0, 'expunere': exp}, z)
F1 = J.fisa(fals(.0012, .004, 800), '2024-01-01', '2026-12-24'); F2 = J.fisa(fals(.0002, .004, 800), '2024-01-01', '2026-12-24'); F3 = J.fisa(fals(-.001, .004, 800), '2024-01-01', '2026-12-24'); F4 = J.fisa(fals(.0012, .004, 700), '2024-01-01', '2026-12-24'); F5 = J.fisa(fals(.0012, .004, 800), '2026-12-24', '2026-12-24'); dv = {'pe_an_pct': 20.0, 'vol_an_pct': 8.0, 'scadere_max_pct': 9.0}
ok('de propus: t mare pe 800 de zile nevazute', J.verdict(F1, 40)[0] == 'de propus', J.verdict(F1, 40)[1]); ok('acelasi castig, dar 700 de zile: numai de urmarit', J.verdict(F4, 40)[0] == 'de urmărit'); ok('castig mic: de urmarit; pierdere: nu', J.verdict(F2, 40)[0] == 'de urmărit' and J.verdict(F3, 40)[0] == 'nu'); ok('istoric bun fara zile nevazute: de urmarit, niciodata de propus', J.verdict(F5, 40)[0] == 'de urmărit')
ok('s-a stricat numai pentru ce e in cont', J.verdict(F3, 40, 'in_cont', dv)[0] == 's-a stricat' and J.verdict(F3, 40, 'afara', dv)[0] == 'nu'); ok('clasa fara volum: nu', J.verdict(F1, 40, tranzactionabila=False)[0] == 'nu'); ok('fara nicio zi masurata: nu, cu motiv', J.verdict(None, 40)[0] == 'nu')
# 3. memoria: o zi neincheiata nu intra; zilele noi se lipesc
M0 = mem.Memorie(os.path.join(T, 'm0')); ms = lambda d: int(pd.Timestamp(d).timestamp() * 1000); M0.adauga('p', [['A', ms('2026-12-01'), 1], ['A', ms('2026-12-02'), 2]], ('c',)); M0.adauga('p', [['A', ms('2026-12-02'), 5], ['B', ms('2026-12-03'), 7], ['B', ms('2026-12-04'), 9]], ('c',), pana='2026-12-03'); P0 = M0.panou('p')['c']; ok('memoria lipeste zile si simboluri noi si lasa afara ziua neincheiata', P0.shape == (3, 2) and P0.loc['2026-12-02', 'A'] == 5 and P0.index[-1] == pd.Timestamp('2026-12-03'))
sys.path.insert(0, AICI); os.makedirs(os.path.join(T, 'app', 'date', 'cont_ai', 'model2')); zz = pd.date_range('2026-12-01', periods=5); o_ = {}                                                            # istoricul modelului 2, in formatul aplicatiei (date_zilnice.salveaza)
for c in ('o', 'h', 'l', 'c', 'vol_usd'): o_[f'spot|{c}|i'] = mem.zi_nr(zz); o_[f'spot|{c}|v'] = np.arange(10, dtype='float32').reshape(5, 2); o_[f'spot|{c}|c'] = np.array(['BTCUSDT', 'LUNAUSDT'])
np.savez_compressed(os.path.join(T, 'app', 'date', 'cont_ai', 'model2', 'istoric.npz'), **o_); os.environ['AITRADING_PROIECT'] = os.path.join(T, 'app'); Mi = mem.Memorie(os.path.join(T, 'mi')); li = mem.importa(Mi, [], lambda *a: None); os.environ.pop('AITRADING_PROIECT'); ok('istoricul spot lipsa se ia din cel al modelului 2, numai prin citire', Mi.panou('binance_spot')['c'].shape == (5, 2) and 'zilnic.csv.gz' not in li and 'binance_perp_zilnic.csv.gz' in li)
# 4. ferestrele P+V
dorm = []; ceas = [1798074000 + 18000 * 3 - 100]
def dormi(s): dorm.append(s); ceas[0] += s
aduce.liniste(lambda: ceas[0], dormi); ok('sta pe loc in fereastra P+V, apoi pleaca', len(dorm) > 10 and 900 < (ceas[0] - 1798074000) % 18000 < 17820); n0 = len(dorm); aduce.liniste(lambda: 1798074000 + 5000, dormi); ok('in afara ferestrei nu asteapta', len(dorm) == n0)
# 5. impartirea actiunilor (split)
M, S = lume(os.path.join(T, 'l1')); V = M.panou('kraken_viu'); zs = V['c'].index[-30]
for c in 'ohlc': x = V[c]['PF_NVDAXUSD'].copy(); x[x.index < zs] *= 4; V[c]['PF_NVDAXUSD'] = x
M.scrie('kraken_viu', V); L = me.Lume(M, '2026-12-23'); rr = L.randament(['PF_NVDAXUSD'])[0]; ok('split-ul de 4 la 1 e gasit si preturile vechi aduse la unitatile de azi', L.impartiri.get('PF_NVDAXUSD', (0, 0))[1] == 4.0 and np.nanmax(np.abs(rr)) < .3, str(L.impartiri))
# 6. toate metodele merg si nu privesc in viitor
def toate(L): return {(m, c): getattr(me, m)(L, c) for m, cc in LL.SE_APLICA.items() if m not in ('model2', 'neutru', 'listari') for c in cc}
A = toate(L); gol = [k for k, d in A.items() if d is None or not (d.expunere > 0).any()]; ok('fiecare metoda tine pozitii pe lumea falsa', set(gol) <= {('trend', 'valute'), ('revenire', 'valute')}, f'fara pozitii: {gol}'); exp = max(float(d.expunere.max()) for (m, c), d in A.items() if d is not None and m in ('trend', 'ordonare', 'revenire')); ok('expunerea nu trece de 1 la inceputul zilei', exp < 1.6, f'maxim {exp:.2f}')
taie = pd.Timestamp('2026-11-10'); V2 = {c: x.copy() for c, x in M.panou('kraken_viu').items()}; zg = np.exp(np.cumsum(G.normal(0, .08, (int((V2['c'].index > taie).sum()), len(S))), 0))
for c in 'ohlc': V2[c][V2[c].index > taie] = (V2[c][V2[c].index > taie].to_numpy() * zg).astype('float32')
M2 = mem.Memorie(os.path.join(T, 'l2')); shutil.copytree(os.path.join(T, 'l1', 'memorie'), M2.d, dirs_exist_ok=True); M2.scrie('kraken_viu', V2); H2 = {c: x.copy() for c, x in M.panou('kraken_ora').items()}; H2['s'].loc[H2['s'].index > taie] *= -.7; M2.scrie('kraken_ora', H2); Yv = {k: x.copy() for k, x in M2.yahoo().items()}
zf = V2['c'].index[V2['c'].index > taie]
for k in Yv:                                                                                         # bursa primeste acelasi viitor ca perpetuul ei
    p = next((s_ for s_ in S if me.yahoo(s_) == k), None); m = Yv[k].index[Yv[k].index > taie]; Yv[k].loc[m, ['o', 'c', 'adj']] *= zg[zf.get_indexer(m), S.index(p)][:, None]
M2.scrie_yahoo(Yv); La = me.Lume(M2, '2026-12-23'); B_ = toate(La); dif = {k: float((J.net(A[k])[:taie - ZI] - J.net(B_[k])[:taie - ZI]).abs().max()) for k in A if A[k] is not None and B_[k] is not None}; rele = {k: v for k, v in dif.items() if v > 2e-6}; ok('viitorul schimbat nu schimba trecutul la nicio metoda', not rele, str(rele))
Ls = me.Lume(M, '2026-11-20'); Bs = toate(Ls); prag_ = pd.Timestamp('2026-11-20'); ln = me.listari(L), me.listari(Ls); dz = {k: float((A[k][:prag_][['brut', 'cost', 'finantare']] - Bs[k][['brut', 'cost', 'finantare']]).abs().max().max()) for k in A if A[k] is not None and Bs[k] is not None}; dz[('listari', 'monede_mici')] = float((ln[0][:prag_][['brut', 'cost', 'finantare']] - ln[1][['brut', 'cost', 'finantare']]).abs().max().max()); rele = {k: v for k, v in dz.items() if v > 2e-6}; ok('ultima zi a unei rulari da aceleasi cifre ca in rularea urmatoare (nu se plateste o iesire inchipuita)', not rele, str(rele))
# 7. efecte plantate: metodele le vad
MT, _ = lume(os.path.join(T, 'l3'), zile=1100, trend=.45, seed=5); LT = me.Lume(MT, '2026-12-23'); MR, _ = lume(os.path.join(T, 'l4'), zile=1100, revenire=.45, seed=6); LR = me.Lume(MR, '2026-12-23'); s_ = lambda d: float(J.net(d).mean() / J.net(d).std() * 365 ** .5); ok('trend plantat: trendul castiga', s_(me.trend(LT, 'monede_mari')) > 1, f"Sharpe {s_(me.trend(LT, 'monede_mari')):.2f}"); ok('intoarcere plantata: revenirea dupa soc castiga', s_(me.revenire(LR, 'monede_mari')) > 1, f"Sharpe {s_(me.revenire(LR, 'monede_mari')):.2f}"); ok('la intoarcere plantata trendul nu castiga', s_(me.trend(LR, 'monede_mari')) < 1)
# 7b. executia: in barele Kraken deschiderea e ultimul pret dinainte de semnal; schimbarea pozitiei se executa la prima bara orara cu volum
o7 = me._tine(np.array([[1.0], [1.0]]), [True, False], np.array([[.05], [.02]]), np.array([[.001], [.001]]), np.zeros((2, 1)), np.zeros((2, 1), bool), np.array([[.02], [.03]])); ok('intrarea pierde miscarea pana la prima bara cu volum, pozitia tinuta nu', abs(o7[0, 0] - .03) < 1e-12 and abs(o7[1, 0] - 1.05 * .02) < 1e-12 and abs(o7[0, 1] - .001) < 1e-12)
q7 = mem.prima_ora(['A'] * 4 + ['B'] * 2, [3_600_000 * h for h in (0, 1, 2, 24)] + [0, 3_600_000], [10, 10, 11, 12, 5, 5], [10, 11, 12, 12.6, 5, 5], [0, 2, 1, 4, 0, 0]); ok('prima bara orara cu volum pe zi; fara volum, nimic', len(q7) == 2 and q7[0][0] == 'A' and abs(q7[0][2] - .1) < 1e-12 and q7[0][3] == 1 and abs(q7[1][2] - .05) < 1e-12 and q7[1][1] == 86_400_000, str(q7))
MS, _ = lume(os.path.join(T, 'l4b'), zile=1100, seed=21); VS, HS = MS.panou('kraken_viu'), MS.panou('kraken_ora'); g7 = np.random.default_rng(5); mm = [k for k in VS['c'].columns if e_moneda(k)]; sar = np.where(g7.random((1100, len(mm))) < .15, g7.choice([-.09, .09], (1100, len(mm))), 0.0); c7_, o7_ = VS['c'][mm].to_numpy() * (1 + sar), VS['o'][mm].to_numpy().copy(); o7_[1:] = c7_[:-1]      # ultimul pret al zilei sare cu 9% in 15% din zile, iar prima tranzactie de a doua zi e inapoi
VS['c'][mm], VS['o'][mm] = c7_, o7_; VS['h'][mm] = np.fmax(o7_, c7_) * 1.12; VS['l'][mm] = np.fmin(o7_, c7_) * .88; HS['s'][mm] = np.vstack([np.zeros((1, len(mm))), 1 / (1 + sar[:-1]) - 1]); MS.scrie('kraken_viu', VS); MS.scrie('kraken_ora', HS); LS = me.Lume(MS, '2026-12-23'); cu = s_(me.revenire(LS, 'monede_mari')); LS2 = me.Lume(MS, '2026-12-23'); LS2.intarziere = lambda S: np.zeros((len(LS2.zile), len(S))); fara = s_(me.revenire(LS2, 'monede_mari')); ok('castig inchipuit din preturi vechi: fara corectura revenirea pare foarte buna, cu ea nu mai castiga', fara > 3 and cu < 1, f'Sharpe {fara:.1f} fara, {cu:.1f} cu corectura')
# 7c. prima pornire pe statie continua registrul si tabelul de aici, o singura data
pr7, ra7 = os.path.join(T, 'prima'), os.path.join(T, 'statie'); os.makedirs(pr7); os.makedirs(ra7); [open(os.path.join(pr7, x), 'w').write(x) for x in ('dovezi.json', 'stare.json', 'registru.jsonl')]; a7 = LL.porneste_de_la(pr7, ra7); open(os.path.join(ra7, 'registru.jsonl'), 'a').write('+1'); b7 = LL.porneste_de_la(pr7, ra7); ok('statia continua registrul de aici si nu-l rescrie a doua oara', a7 and not b7 and open(os.path.join(ra7, 'registru.jsonl')).read() == 'registru.jsonl+1' and open(os.path.join(ra7, 'stare.json')).read() == 'stare.json')
# 8. aducerea datelor, cu raspunsuri false, intrerupta si reluata
class Fals(aduce.Retea):
    def __init__(s, cade=None): s.cereri = []; s.cade = cade
    def cere(s, url, server='alt', n=5, brut=False):
        s.cereri.append(url)
        if s.cade and s.cade in url: raise OSError('retea cazuta')
        k = url.split('/trade/')[1].split('/')[0] if '/trade/' in url else None; t1 = int(pd.Timestamp('2026-12-26').timestamp())
        if 'instruments' in url: return {'instruments': [{'symbol': s_, 'category': 'Layer 1', 'openingDate': '2024-01-01T00:00:00Z'} for s_ in ('PF_XBTUSD', 'PF_ETHUSD', 'PF_NOUAUSD')]}
        if k and '/1h?' in url: return {'candles': [{'time': (t1 - 86400 * i + 3600 * h) * 1000, 'open': '10', 'close': ('10', '10.2', '10.4')[h], 'volume': ('0', '3', '3')[h]} for i in range(4) for h in range(3)], 'more_candles': False}
        if k: return {'candles': [{'time': (t1 - 86400 * i) * 1000, 'open': '10', 'high': '11', 'low': '9', 'close': '10.5', 'volume': '3'} for i in range(4)], 'more_candles': False}
        if 'historical-funding' in url: return {'rates': [{'timestamp': str(pd.Timestamp('2026-12-24') + pd.Timedelta(hours=h)) + 'Z', 'fundingRate': 1, 'relativeFundingRate': 1e-5} for h in range(48)]}
        if 'spreads' in url: return {'result': {'timestamp': [t1 - 86400, t1], 'data': {'bid': {'best_price': ['9.99', '9.99']}, 'ask': {'best_price': ['10.01', '10.01']}}, 'more': False}}
        if 'finance.yahoo' in url: ts = [int(x.timestamp()) + 52200 for x in pd.bdate_range('2021-01-01', '2026-12-25')]; return {'chart': {'result': [{'timestamp': ts, 'indicators': {'quote': [{'open': [5.0] * len(ts), 'close': [6.0] * len(ts)}], 'adjclose': [{'adjclose': [6.0] * len(ts)}]}}]}}
        if 'fapi' in url and 'exchangeInfo' in url: return {'symbols': [{'symbol': 'BTCUSDT', 'quoteAsset': 'USDT', 'contractType': 'PERPETUAL', 'underlyingType': 'COIN', 'status': 'TRADING'}]}
        if 'exchangeInfo' in url: return {'symbols': [{'symbol': 'BTCUSDT', 'quoteAsset': 'USDT', 'status': 'TRADING'}]}
        if 'fundingRate?' in url: a = int(url.split('startTime=')[1].split('&')[0]); return [{'symbol': 'BTCUSDT', 'fundingTime': a, 'fundingRate': '0.0001'}] if (a // 3_600_000) % 8 == 0 else []
        if 'lines?' in url or 'Klines?' in url: a = int(url.split('startTime=')[1].split('&')[0]); return [[t, '1', '2', '0.5', '1.5', '0', 0, '1000', 0, 0, '600', 0] for t in range(a - a % 86_400_000, t1 * 1000 + 1, 86_400_000)]
        if 'OHLC' in url: return {'result': {'X': [[t1 - 86400 * i, '1', '2', '1', '1.5', '1', '10', 5] for i in range(3)], 'last': 1}}
        if 'Ticker' in url: return {'result': {'AAPLxUSD': {'a': ['10.1'], 'b': ['10.0']}}}
        return b'{"data": []}' if brut else {}
aduce.liniste, vechi_l = (lambda *a, **k: None), aduce.liniste
MN, _ = lume(os.path.join(T, 'l5'), zile=400); FN = Fals('historical-funding-rates?symbol=PF_NOUA'); A5 = aduce.Aduce(MN, '2026-12-25', FN, jurnal=lambda *a: None); A5.kraken(); er1 = dict(A5.erori); FN2 = Fals(); A6 = aduce.Aduce(MN, '2026-12-25', FN2, jurnal=lambda *a: None); A6.kraken(); cf = [u for u in FN2.cereri if 'historical-funding' in u]
ok('o cerere picata nu opreste restul, iar reluarea cere numai ce lipsea', 'kraken_fin' in er1 and not A6.erori and len(cf) == 1, f'reluate: {len(cf)}'); Vn = MN.panou('kraken_viu'); ok('zilele noi si piata noua au intrat, ziua neincheiata nu', Vn['c'].index[-1] == pd.Timestamp('2026-12-25') and 'PF_NOUAUSD' in Vn['c'].columns and abs(float(Vn['c'].loc['2026-12-25', 'PF_XBTUSD']) - 10.5) < 1e-6); Fn = MN.panou('kraken_fin'); ok('finantarea orara se aduna pe zi UTC', abs(float(Fn['f'].loc['2026-12-24', 'PF_XBTUSD']) - 24e-5) < 1e-9 and Fn['ore'].loc['2026-12-24', 'PF_XBTUSD'] == 24)
Ho = MN.panou('kraken_ora'); ok('prima bara orara CU volum, nu prima bara; ziua neincheiata nu intra', abs(float(Ho['s'].loc['2026-12-25', 'PF_XBTUSD']) - .02) < 1e-6 and Ho['ora'].loc['2026-12-25', 'PF_NOUAUSD'] == 1 and Ho['s'].index[-1] == pd.Timestamp('2026-12-25'))
A6.binance(True); A6.yahoo(['AAPL', 'SOXL']); A6.xspot(); Bf = MN.panou('binance_fin')['f']['BTCUSDT']; ok('finantarea Binance: plata de la 00:00 apartine zilei care se incheie', abs(float(Bf['2026-12-24']) - 3e-4) < 1e-8, f"{float(Bf['2026-12-24']):.6f}"); ok('Yahoo, spotul si contractele Binance s-au adus', MN.yahoo()['AAPL'].index[-1] == pd.Timestamp('2026-12-25') and MN.panou('xspot') is not None and MN.panou('binance_spot')['c'].index[-1] == pd.Timestamp('2026-12-25') and not A6.erori, str(A6.erori))
rad7 = os.path.join(T, 'l7'); lume(rad7, zile=500, seed=9); ret_ = aduce.Retea; aduce.Retea = Fals; c7 = LL.main(['--radacina', rad7, '--date', '', '--pana', '2026-12-25', '--fara-model2', '--de-la-zero']); aduce.Retea = ret_; d7 = json.load(open(os.path.join(rad7, 'stare.json'), encoding='utf-8')); ok('rularea cu retea (falsa): aduce, calculeaza si nu cade nici cand aproape toate pietele dispar', c7 == 0 and d7['date_pana_la'] == '2026-12-25' and mem.citeste_json(os.path.join(rad7, 'adus.json'))['complet'], d7['mesaj'] + ' ' + str(d7['avertismente'])[:200])
rad8 = os.path.join(T, 'l7b'); lume(rad8, zile=500, seed=9); os.makedirs(rad8, exist_ok=True); r0 = J.Registru(os.path.join(rad8, 'registru.jsonl')); r0.adauga([{'cheie': 'x'}]); mem.scrie_json(os.path.join(rad8, 'stare.json'), {'schema': 'laborator-1', 'stare': 'gata', 'casute': [{'verdict': 'nu'}]}); aduce.Retea = Fals; c8 = LL.main(['--radacina', rad8, '--date', '', '--pana', '2026-12-25', '--numai-date']); aduce.Retea = ret_; d8 = mem.citeste_json(os.path.join(rad8, 'stare.json')); ok('--numai-date aduce datele, dar nu masoara si nu numara incercari', c8 == 0 and d8['stare'] == 'gata' and d8['casute'] == [{'verdict': 'nu'}] and '25.12.2026' in d8['mesaj'] and J.Registru(os.path.join(rad8, 'registru.jsonl')).total == 1 and mem.Memorie(rad8).panou('kraken_ora')['s'].index[-1] == pd.Timestamp('2026-12-25'), d8['mesaj'])
aduce.liniste = vechi_l
# 9. modelul 2 continuat zi cu zi: contabilitatea, reluarea si modelul lunii (cu un model de proba)
class SM:
    antrenari = []
    @staticmethod
    def pregateste(date, zi): T_ = date['kraken']['c'].index[date['kraken']['c'].index <= pd.Timestamp(zi)]; n = len(T_); return {'P': {'T': T_, 'kc': np.zeros((n, 1)), 'nume': [], 'kraken': []}, 'nume': [], 'G': {}, 'X': np.zeros((n, 1)), 'rows': np.arange(n), 'zi': np.arange(n), 'C': pd.DataFrame(np.zeros((n, 1))), 'A': {'v': np.zeros((n, 1))}, 'R': np.zeros((n, 1)), 'N': 1, 'w': np.zeros(n)}
    @staticmethod
    def antreneaza(q, luna): SM.antrenari.append((str(luna.date()), str(q['P']['T'][-1].date()))); return {'luna': luna}
    @staticmethod
    def salveaza_model(m, f): json.dump({'luna': str(m['luna'].date())}, open(f, 'w'))
    @staticmethod
    def citeste_model(f): return {'luna': pd.Timestamp(json.load(open(f))['luna'])}
    @staticmethod
    def calculeaza(date, z, det, mod, q): assert q['P']['T'][-1] == z and mod['luna'] == z.replace(day=1); s = 1 if z.day % 2 else -1; return {'PF_XBTUSD': .5 * s, 'PF_ETHUSD': -.5 * s}, {}
z_ = L.zile; bz = pd.DataFrame({'brut': 0.0, 'cost': 0.0, 'finantare': 0.0, 'expunere': 1.0}, z_[:-40]); st0 = {'zi': str(z_[-41].date()), 'detinut': {'PF_XBTUSD': .1}}; dm = os.path.join(T, 'm2'); tot = m2.model2(L, dm, lambda *a: None, baza=bz, start=st0, sm=SM); r2 = L.randament(['PF_XBTUSD', 'PF_ETHUSD'])[0]; i = len(z_) - 10; sg = 1 if z_[i - 1].day % 2 else -1; ok('modelul 2: castigul zilei = pozitia hotarata ieri x miscarea de azi', len(tot) == len(z_) and abs(float(tot.brut.iloc[i]) - .5 * sg * float(r2[i, 0] - r2[i, 1]) + float(np.sum((np.array([.5, -.5]) * sg - np.array([-.5, .5]) * sg * (1 + r2[i - 1])) * L.intarziere(['PF_XBTUSD', 'PF_ETHUSD'])[i]))) < 1e-9); ok('modelul 2: un model pe luna, antrenat numai cu zile dinainte', len(SM.antrenari) == len({x[0] for x in SM.antrenari}) == 2, str(SM.antrenari)); n1 = len(SM.antrenari); t2 = m2.model2(L, dm, lambda *a: None, baza=bz, start=st0, sm=SM); ok('modelul 2: a doua chemare nu mai calculeaza nimic', len(SM.antrenari) == n1 and np.allclose(t2.brut, tot.brut))
# 10. rularea intreaga, de doua ori: tabelul, arhiva inghetata, ce s-a schimbat, marimea fisierului
rad = os.path.join(T, 'l6'); lume(rad, zile=760, seed=8); ar = lambda pana, *x: ['--radacina', rad, '--date', '', '--pana', pana, '--fara-retea', '--fara-model2', '--de-la-zero', *x]; vechi_v = LL.verifica_amprente; c1 = LL.main(ar('2026-11-30')); d1 = json.load(open(os.path.join(rad, 'stare.json'), encoding='utf-8')); a1 = pd.read_csv(os.path.join(rad, 'fluxuri', 'trend__monede_mari.csv'), index_col=0, parse_dates=True); c2 = LL.main(ar('2026-12-23')); d2 = json.load(open(os.path.join(rad, 'stare.json'), encoding='utf-8')); a2 = pd.read_csv(os.path.join(rad, 'fluxuri', 'trend__monede_mari.csv'), index_col=0, parse_dates=True)
ok('rularea intreaga se termina', c1 == 0 and c2 == 0 and d2['stare'] == 'gata', d2['mesaj']); chei = {'schema', 'la', 'stare', 'mesaj', 'pornit_la', 'date_pana_la', 'luna', 'urmatoarea', 'pe_scurt', 'comparat_cu', 'schimbari', 'rezumat_verdicte', 'clase', 'metode', 'casute', 'nu_se_aplica', 'incercari', 'avertismente', 'piete_kraken', 'minute'}; ok('stare.json are exact campurile din contract', set(d2) == chei, str(set(d2) ^ chei)); ok('fiecare verdict e unul din cele patru cuvinte', all(c['verdict'] in J.VERDICTE for c in d2['casute']) and len(d2['casute']) + len(d2['nu_se_aplica']) == len(LL.METODE) * len(LL.TOATE)); mar = os.path.getsize(os.path.join(rad, 'stare.json')); ok('fisierul pentru ecran e mic', mar < 80_000, f'{mar} octeti')
ok('trecutul arhivat nu se schimba', np.allclose(a1.brut, a2.brut.reindex(a1.index))); ok('a doua rulare spune fata de ce compara', d1['comparat_cu']['refacut'] is True and d2['comparat_cu'] == {'pana': '2026-11-30', 'refacut': False}); ok('incercarile numai cresc', d2['incercari']['total'] > d1['incercari']['total']); n3 = d2['incercari']['total']; LL.main(ar('2026-12-23')); d3 = json.load(open(os.path.join(rad, 'stare.json'), encoding='utf-8')); ok('aceeasi rulare, reluata: acelasi numar de incercari si acelasi tabel', d3['incercari']['total'] == n3 and [c['verdict'] for c in d3['casute']] == [c['verdict'] for c in d2['casute']])
def la_fel(x, e): return set(x) == set(e)
ex = json.loads(re.search(r'```json\n(.*?)\n```', open(os.path.join(AICI, 'CONTRACT.md'), encoding='utf-8').read(), re.S).group(1)); gol = [c for c in d2['casute'] if c['an_pct'] is None]
ok('exemplul din CONTRACT.md are exact campurile fisierului adevarat', la_fel(ex, d2) and all(la_fel(set(c) - {'neactualizata'}, ex['casute'][0]) for c in d2['casute'] + d1['casute']) and all(la_fel(c, ex['clase'][0]) for c in d2['clase']) and all(la_fel(c, ex['metode'][0]) for c in d2['metode']) and all(la_fel(c, ex['nu_se_aplica'][0]) for c in d2['nu_se_aplica']) and la_fel(d2['incercari'], ex['incercari']) and la_fel(d2['rezumat_verdicte'], ex['rezumat_verdicte']) and la_fel(d2['comparat_cu'], ex['comparat_cu']) and all({'fel', 'text'} <= set(c) <= {k for x in ex['schimbari'] for k in x} for c in d1['schimbari'] + d2['schimbari']))
ok('o casuta fara cifre are toate campurile, cu null, nu cu 0', len(gol) > 0 and all(c['verdict'] == 'nu' and c['t_nevazut'] is None and c['an_cost_pct'] is None and c['luni_pct'] == [] and c['motiv'] for c in gol), f'{len(gol)} casute')
json.dump({'surse': [{'id': 'finantare', 'stare': 'in_cont'}, {'id': 'trend_btc_eth', 'stare': 'oprita'}]}, open(os.path.join(T, 'cont.json'), 'w')); LL.main(ar('2026-12-23', '--stare-cont', os.path.join(T, 'cont.json'))); d4 = json.load(open(os.path.join(rad, 'stare.json'), encoding='utf-8')); s4 = {c['metoda'] + '|' + c['clasa']: c['stare'] for c in d4['casute']}; ok('starea surselor vine din fisierul contului, daca exista', s4['finantare|monede'] == 'in_cont' and s4['trend_cont|monede_mari'] == 'afara')
# 10a. date venite pe jumatate: ultima zi fara finantare nu intra in arhiva; bursa ramasa in urma tine pe loc clasele ei
ra = os.path.join(T, 'la'); Ma, _ = lume(ra, zile=620, seed=12); Fa = Ma.panou('kraken_fin'); Fa['ore'].iloc[-2:] = 5; Ma.scrie('kraken_fin', Fa); arg = ['--radacina', ra, '--date', '', '--pana', '2026-12-23', '--fara-retea', '--fara-model2', '--de-la-zero']; LL.main(arg); da = json.load(open(os.path.join(ra, 'stare.json'), encoding='utf-8')); fa_ = pd.read_csv(os.path.join(ra, 'fluxuri', 'finantare__monede.csv'), index_col=0, parse_dates=True); ok('zilele fara finantare intreaga raman pe dinafara, cu avertisment', da['date_pana_la'] == '2026-12-21' and fa_.index[-1] == pd.Timestamp('2026-12-21') and any('se opresc la 21.12.2026' in x for x in da['avertismente']), str(da['avertismente'])[:160])
Fa['ore'].iloc[-2:] = 24; Ma.scrie('kraken_fin', Fa); Yb = {k: x[x.index <= '2026-12-10'] for k, x in Ma.yahoo().items()}; Ma.scrie_yahoo(Yb); LL.main(arg); db = json.load(open(os.path.join(ra, 'stare.json'), encoding='utf-8')); nea = {c['metoda'] + '|' + c['clasa'] for c in db['casute'] if c.get('neactualizata')}; ok('bursa ramasa in urma: numai casutele ei raman la cifrele vechi', db['date_pana_la'] == '2026-12-23' and 'trend|metale' in nea and 'c3|actiuni_sua' in nea and not any(k.split('|')[1].startswith('monede') for k in nea) and next(c for c in db['casute'] if c['metoda'] == 'trend' and c['clasa'] == 'metale')['pana'] == '2026-12-21', f'{len(nea)} casute vechi')
cz = [0]
class Mort(aduce.Retea):
    def __init__(s): pass
    def cere(s, *a, **k): cz[0] += 1; raise OSError('nu raspunde')
try: aduce.Aduce(Ma, '2026-12-23', Mort(), jurnal=lambda *a: None).yahoo([f'S{i}' for i in range(60)]); oprit = False
except ConnectionError: oprit = True
ok('server mort: se opreste dupa cateva incercari, nu dupa toate', oprit and cz[0] <= 14, f'{cz[0]} cereri din 60')
# 10b. rulare taiata la jumatate (ca la o cadere de curent), apoi reluata = rulare intreaga
r8, r9 = os.path.join(T, 'l8'), os.path.join(T, 'l9'); lume(r8, zile=620, seed=11); lume(r9, zile=620, seed=11); ar2 = lambda r: ['--radacina', r, '--date', '', '--pana', '2026-12-23', '--fara-retea', '--fara-model2', '--de-la-zero']; LL.main(ar2(r8)); rv = me.revenire
def cade(L, cl): raise KeyboardInterrupt
me.revenire = cade
try: LL.main(ar2(r9)); taiata = False
except KeyboardInterrupt: taiata = True
me.revenire = rv; st9 = json.load(open(os.path.join(r9, 'stare.json'), encoding='utf-8'))['stare']; gata = len(os.listdir(os.path.join(r9, 'calcule'))); LL.main(ar2(r9)); x8, x9 = (json.load(open(os.path.join(r, 'stare.json'), encoding='utf-8')) for r in (r8, r9)); ok('taiata la jumatate si reluata, peste lacatul ramas: exact acelasi tabel', taiata and st9 == 'ruleaza' and gata > 5 and x9['stare'] == 'gata' and x8['casute'] == x9['casute'] and x8['incercari'] == x9['incercari'], f'{gata} casute erau gata la oprire')
# 10c. lacatul: al doilea laborator nu porneste peste primul; un proces omorat elibereaza lacatul, chiar daca numarul lui ramane ocupat
lk = os.path.join(r9, 'lacat'); h1 = LL.incuie(lk); m0 = os.stat(os.path.join(r9, 'stare.json')).st_mtime_ns; c9 = LL.main(ar2(r9)); ok('doua laboratoare deodata: al doilea se opreste fara sa atinga tabelul', h1 is not None and c9 == 0 and os.stat(os.path.join(r9, 'stare.json')).st_mtime_ns == m0); h1.close()
pr = subprocess.Popen([sys.executable, '-c', f'import sys, time; sys.path.insert(0, {AICI!r}); import laborator_lunar as L; h = L.incuie({lk!r}); print(1, flush=True); time.sleep(90)'], stdout=subprocess.PIPE); pr.stdout.readline(); ocupat = LL.incuie(lk) is None; pr.kill(); h2 = None
for _ in range(40):
    h2 = LL.incuie(lk)
    if h2: break
    time.sleep(.25)
ok('procesul omorat elibereaza lacatul', ocupat and h2 is not None); h2 and h2.close(); pr.wait()
# 10d. fisierul tinut deschis de ecran: inlocuirea mai asteapta, nu opreste laboratorul
rp, nr, fj = os.replace, [0], os.path.join(T, 'x.json')
def ocupat_(a, b):
    nr[0] += 1
    if nr[0] < 4: raise PermissionError('tinut deschis')
    rp(a, b)
os.replace = ocupat_
try: mem.scrie_json(fj, {'a': 1})
finally: os.replace = rp
ok('fisierul tinut deschis o clipa de ecran nu opreste scrierea', nr[0] == 4 and mem.citeste_json(fj) == {'a': 1})
ok('antetele scurte exista pentru toate clasele', all(c.get('scurt') and len(c['scurt']) <= 9 for c in x8['clase']))
# 11. o regula inghetata schimbata opreste laboratorul
f = os.path.join(AICI, 'AMPRENTE.json'); am = mem.citeste_json(f)
if am: LL.amprente, va = (lambda: {**am, 'laborator/metode.py': 'altceva'}), LL.amprente; c5 = LL.main(ar('2026-12-23')); LL.amprente = va; d5 = json.load(open(os.path.join(rad, 'stare.json'), encoding='utf-8')); ok('o regula inghetata modificata opreste laboratorul, iar tabelul vechi ramane', c5 == 1 and d5['stare'] == 'eroare' and len(d5['casute']) == len(d4['casute'])); ok('amprentele din pachet se potrivesc cu fisierele', all(am.get(k) == v for k, v in LL.amprente().items()))
ok('clasele: o piata noua intra dupa categoria Kraken', clasa('PF_ORCLUSD', 'Equities') == 'actiuni_sua' and clasa('PF_XPTUSD', 'Commodities') == 'metale' and clasa('PF_ABCUSD', 'Layer 1') == 'monede' and clasa('PF_SOXLUSD', 'Equities') is None and clasa('PF_USDTUSD', 'Stablecoin') is None)
shutil.rmtree(T, ignore_errors=True); print(f'\n{sum(bune)} din {len(bune)} teste trecute'); sys.exit(0 if all(bune) else 1)
