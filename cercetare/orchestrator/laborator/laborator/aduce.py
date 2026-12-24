"""Aducerea datelor publice, numai zilele care lipsesc. Fara chei, numai citire. Ritm politicos pe fiecare server, liniste in jurul ferestrelor P+V, reluare dupa intrerupere:
fiecare raspuns se scrie intr-un fisier `coada/<grup>.jsonl`; la reluare se sar simbolurile deja aduse; la sfarsit grupul intra in memorie si coada se sterge."""
import concurrent.futures as F, io, json, os, threading, time, urllib.error, urllib.parse as up, urllib.request as u, zipfile, csv
import numpy as np, pandas as pd
from .clase import *
from .memorie import citeste_json, prima_ora, scrie_json, sterge, yahoo_din_randuri
KR, SPOT, FAPI, YH, VIS = 'https://futures.kraken.com/', 'https://api.binance.com/api/v3/', 'https://fapi.binance.com/fapi/v1/', 'https://query1.finance.yahoo.com/v8/finance/chart/', 'https://data.binance.vision/data/'
ZI = 86_400
PAUZA = [0.0]                                                                                         # secunde stat pe loc in ferestrele P+V (nu se socotesc in buget)
def liniste(acum=None, dormi=time.sleep):
    """Pauza in jurul ferestrelor P+V (din 5 in 5 ore): cu 3 minute inainte si 15 minute dupa."""
    while True:
        s = ((acum or time.time)() - 1798074000) % 18000
        if 900 < s < 17820: return
        dormi(20); PAUZA[0] += 20 if threading.current_thread() is threading.main_thread() else 5
class Ritm:
    def __init__(s, pe_s): s.d = 1 / pe_s; s.t = 0; s.l = threading.Lock()
    def __call__(s):
        with s.l: a = time.time(); w = max(0, s.t - a); s.t = max(a, s.t) + s.d
        if w: time.sleep(w)
class Retea:
    """Toate cererile trec pe aici, ca testele sa poata pune raspunsuri false."""
    def __init__(s): s.r = {'kraken': Ritm(5), 'binance': Ritm(8), 'binance_fin': Ritm(1.5), 'yahoo': Ritm(2), 'kraken_spot': Ritm(.9), 'alt': Ritm(2)}
    def cere(s, url, server='alt', n=5, brut=False):
        err = None
        for i in range(n):
            liniste(); s.r[server]()
            try: b = u.urlopen(u.Request(url, headers={'User-Agent': 'Mozilla/5.0'}), timeout=40).read(); return b if brut else json.loads(b)
            except Exception as e:                                                                   # noqa: BLE001
                err = e; c = getattr(e, 'code', 0)
                if c in (400, 404, 451): raise
                time.sleep(65 if c in (418, 429, 403) else 3 * (i + 1))
        raise err
class Aduce:
    def __init__(s, M, pana, retea=None, jurnal=print, termen=None):
        s.M, s.pana, s.N, s.j, s.erori, s.termen = M, pd.Timestamp(pana), retea or Retea(), jurnal, {}, termen; s.coada = os.path.join(M.rad, 'coada'); os.makedirs(s.coada, exist_ok=True); s.t1 = int((s.pana - pd.Timestamp(0)).total_seconds()) + ZI - 1      # ultima secunda a ultimei zile incheiate
    def grup(s, nume, simboluri, f, fire=4):
        """ruleaza f(simbol) -> lista de randuri, pe rand reluabil; intoarce toate randurile"""
        cale = os.path.join(s.coada, f'{nume}_{s.pana.date()}.jsonl'); gata = {}
        if os.path.exists(cale):
            for l in open(cale, encoding='utf-8'):
                try: x = json.loads(l); gata[x['s']] = x['r']
                except ValueError: pass                                                              # ultimul rand poate fi rupt de o intrerupere
        rest = [x for x in simboluri if x not in gata]; er = []; stop = threading.Event(); n = [0, 0]; lk = threading.Lock()
        def g(x):
            if stop.is_set(): raise ConnectionError('server fără răspuns')
            try: r = f(x)
            except Exception:
                with lk:
                    n[1] += 1
                    if not n[0] and n[1] >= 8: stop.set()                                            # 8 esecuri fara niciun raspuns: nu mai insista cu restul
                raise
            with lk: n[0] += 1
            return r
        with open(cale, 'a', encoding='utf-8') as h, F.ThreadPoolExecutor(fire) as p:
            fu = {p.submit(g, x): x for x in rest}
            for q in F.as_completed(fu):
                x = fu[q]
                try: gata[x] = q.result(); h.write(json.dumps({'s': x, 'r': gata[x]}, separators=(',', ':')) + '\n'); h.flush()
                except Exception as e: er.append([x, str(e)[:80]])                                    # noqa: BLE001
        if stop.is_set(): raise ConnectionError(f'{nume}: serverul nu răspunde ({er[0][1]})')
        if er: s.erori[nume] = {'cate': len(er), 'exemple': er[:5]}
        elif len(simboluri) and not any(gata.values()): s.erori[nume] = {'cate': len(gata), 'exemple': ['toate răspunsurile au venit goale']}
        s.j(f'  {nume}: {len(gata)} aduse, {len(er)} erori'); return [r for x in gata.values() for r in x], cale
    def _pune(s, nume, randuri, campuri, cale):
        k = s.M.adauga(nume, randuri, campuri, s.pana)
        if os.path.exists(cale) and nume not in s.erori: sterge(cale)
        return k
    def ultima(s, nume, camp='c', implicit='2022-03-23'):
        """{simbol: ultima zi cu date} din memorie"""
        P = s.M.panou(nume)
        if not P: return {}, pd.Timestamp(implicit)
        x = P[camp].notna(); u_ = x[::-1].idxmax(); return {k: u_[k] for k in x.columns if x[k].any()}, pd.Timestamp(implicit)
    def _de_la(s, ult, k, inceput, zile=3): t = ult.get(k); return int(((t - pd.Timedelta(days=zile)) - pd.Timestamp(0)).total_seconds()) if t is not None else int((pd.Timestamp(inceput) - pd.Timestamp(0)).total_seconds())
    # --- Kraken Futures ---
    def kraken(s):
        inst = s.N.cere(KR + 'derivatives/api/v3/instruments', 'kraken')['instruments']; vii = sorted(x['symbol'].upper() for x in inst if x['symbol'].upper().startswith('PF_')); f = os.path.join(s.M.d, 'kraken_instrumente.json'); vechi = citeste_json(f, []) or []; scrie_json(f, inst)
        ult, _ = s.ultima('kraken_viu'); limita = s.pana - pd.Timedelta(days=45); S = sorted(set(vii) | {k for k, t in ult.items() if t >= limita})                        # si cele scoase de curand, pana la ultima lor zi
        def lum(k):
            R = []; t = s._de_la(ult, k, '2022-03-22')
            for _ in range(80):
                d = s.N.cere(f'{KR}api/charts/v1/trade/{k}/1d?from={t}&to={s.t1}', 'kraken'); c = d.get('candles', []); R += [[k, int(x['time']), x['open'], x['high'], x['low'], x['close'], x['volume']] for x in c]
                if not d.get('more_candles') or not c: break
                t2 = int(c[-1]['time']) // 1000 + ZI
                if t2 <= t: break
                t = t2
            return R
        s._pune('kraken_viu', *_doi(s.grup('kraken_viu', S, lum), ('o', 'h', 'l', 'c', 'vol')))
        uo, _ = s.ultima('kraken_ora', 's')
        def orar(k):
            R = []; t = s._de_la(uo, k, '2022-03-22', 1)
            for _ in range(80):
                d = s.N.cere(f'{KR}api/charts/v1/trade/{k}/1h?from={t}&to={s.t1}', 'kraken'); c = d.get('candles', []); R += [[k, int(x['time']), x['open'], x['close'], x['volume']] for x in c]
                if not d.get('more_candles') or not c: break
                t2 = int(c[-1]['time']) // 1000 + 3600
                if t2 <= t: break
                t = t2
            return prima_ora(*zip(*R)) if R else []
        s._pune('kraken_ora', *_doi(s.grup('kraken_ora', S, orar), ('s', 'ora')))
        uf, _ = s.ultima('kraken_fin', 'f')
        def fin(k):
            z = {}; lim = s._de_la(uf, k, '2025-12-17') * 1000
            for x in s.N.cere(f'{KR}derivatives/api/v3/historical-funding-rates?symbol={k}', 'kraken').get('rates', []):
                t = _iso(x['timestamp'])
                if t >= lim and x.get('relativeFundingRate') is not None: q = z.setdefault(t // 86_400_000, [0.0, 0]); q[0] += float(x['relativeFundingRate']); q[1] += 1
            return [[k, d * 86_400_000, q[0], q[1]] for d, q in z.items()]
        s._pune('kraken_fin', *_doi(s.grup('kraken_fin', S, fin, 3), ('f', 'ore')))
        us, _ = s.ultima('kraken_spread', 'bid')
        def spr(k):
            R = []; t = s._de_la(us, k, '2023-06-01', 2)
            for _ in range(8):
                q = s.N.cere(f'{KR}api/charts/v1/analytics/{k}/spreads?since={t}&interval=86400&to={s.t1}', 'kraken')['result']; ts = q['timestamp']
                if not ts: break
                b, a = q['data']['bid'], q['data']['ask']; b = b.get('best_price') or b.get('bestPrice'); a = a.get('best_price') or a.get('bestPrice'); R += [[k, int(x) * 1000, y, z] for x, y, z in zip(ts, b, a)]
                if not q.get('more'): break
                t = int(ts[-1]) + ZI
            return R
        s._pune('kraken_spread', *_doi(s.grup('kraken_spread', S, spr), ('bid', 'ask'))); return vii, sorted(x['symbol'].upper() for x in vechi if x['symbol'].upper().startswith('PF_'))
    # --- Yahoo: seriile se iau intregi (preturile ajustate se schimba la fiecare dividend) ---
    def yahoo(s, S):
        def ia(k):
            q = s.N.cere(f'{YH}{up.quote(k)}?period1=0&period2={s.t1}&interval=1d&events=div%2Csplit', 'yahoo')['chart']['result'][0]; b = q['indicators']['quote'][0]; a = (q['indicators'].get('adjclose') or [{}])[0].get('adjclose') or b['close']; t = q.get('timestamp', []); return [[k, t[i], b['open'][i], b['close'][i], a[i]] for i in range(len(t)) if b['close'][i] is not None]
        R, cale = s.grup('yahoo', S, ia, 2); Y = dict(s.M.yahoo()); av = []
        if R:
            N = yahoo_din_randuri(pd.DataFrame(R, columns=['simbol', 'ts', 'o', 'c', 'adj']))
            for k, x in N.items():
                x = x[x.index <= s.pana]; v = Y.get(k)
                if v is not None and len(x) < .97 * len(v): av.append(k); continue                      # serie noua mult mai scurta: ramane cea veche
                Y[k] = x
            s.M.scrie_yahoo(Y)
        if av: s.erori['yahoo_scurte'] = {'cate': len(av), 'exemple': av[:5]}
        if os.path.exists(cale) and 'yahoo' not in s.erori: sterge(cale)
    # --- Binance: contracte, prima, finantare; spotul numai pentru modelul 2 ---
    def binance(s, cu_model=True):
        info = s.N.cere(FAPI + 'exchangeInfo', 'binance')['symbols']; ch = ('symbol', 'status', 'onboardDate', 'contractType', 'underlyingType', 'baseAsset', 'quoteAsset', 'deliveryDate'); vechi = {x['symbol']: x for x in citeste_json(os.path.join(s.M.d, 'binance_perp_info.json'), []) or []}; vechi.update({x['symbol']: {k: x.get(k) for k in ch} for x in info}); scrie_json(os.path.join(s.M.d, 'binance_perp_info.json'), list(vechi.values()))
        S = sorted(x['symbol'] for x in info if x['quoteAsset'] == 'USDT' and x['contractType'] == 'PERPETUAL')
        def kl(baza_, cale, ult, inceput, camp, srv='binance'):
            def f(k):
                R = []; t = s._de_la(ult, k, inceput) * 1000
                while True:
                    d = s.N.cere(f'{baza_}{cale}?symbol={k}&interval=1d&startTime={t}&endTime={s.t1 * 1000}&limit=1000', srv); R += [[k, x[0], *[x[i] for i in camp]] for x in d]
                    if len(d) < 1000: return R
                    t = d[-1][0] + 86_400_000
            return f
        up_, _ = s.ultima('binance_perp'); s._pune('binance_perp', *_doi(s.grup('binance_perp', S, kl(FAPI, 'klines', up_, '2019-09-01', (1, 2, 3, 4, 7, 10)), 6), ('o', 'h', 'l', 'c', 'vol_usd', 'cumparari_usd')))
        P = s.M.panou('binance_fin'); d0 = (P['f'].index[-1] if P else pd.Timestamp('2019-09-07')) - pd.Timedelta(days=1); felii = [int((t - pd.Timestamp(0)).total_seconds()) for t in pd.date_range(d0, s.pana + pd.Timedelta(days=1), freq='4h')]
        def fin(a):                                                                                  # toate monedele deodata, pe felii de 4 ore; plata de la 00:00 apartine zilei care se incheie
            return [[x['symbol'], x['fundingTime'], x['fundingRate']] for x in s.N.cere(f'{FAPI}fundingRate?startTime={a * 1000}&endTime={(a + 14400) * 1000 - 1}&limit=1000', 'binance_fin')]
        R, cale = s.grup('binance_fin', felii, fin, 2)
        if R:
            z = pd.DataFrame(R, columns=['s', 't', 'r']); z['r'] = z.r.astype(float); z['zi'] = ((z.t / 60_000).round().astype('int64') - 1) // 1440; z = z[z.zi > (d0 - pd.Timestamp(0)).days]; g = z.groupby(['s', 'zi']).r.agg(['sum', 'count']).reset_index(); s._pune('binance_fin', [[a, int(b) * 86_400_000, c, d] for a, b, c, d in g.itertuples(index=False)], ('f', 'n'), cale)
        if not cu_model: return
        ur, _ = s.ultima('binance_prima'); s._pune('binance_prima', *_doi(s.grup('binance_prima', S, kl(FAPI, 'premiumIndexKlines', ur, '2019-09-01', (1, 2, 3, 4)), 6), ('o', 'h', 'l', 'c')))
        Q = sorted(x['symbol'] for x in s.N.cere(SPOT + 'exchangeInfo?permissions=SPOT', 'binance')['symbols'] if x['quoteAsset'] == 'USDT' and x['status'] == 'TRADING'); uq, _ = s.ultima('binance_spot'); s._pune('binance_spot', *_doi(s.grup('binance_spot', Q, kl(SPOT, 'klines', uq, '2017-08-17', (1, 2, 3, 4, 7)), 6), ('o', 'h', 'l', 'c', 'vol_usd')))
        for n, url in (('fng.json', 'https://api.alternative.me/fng/?limit=0'), ('stablecoins.json', 'https://stablecoins.llama.fi/stablecoincharts/all')):
            try: b = s.N.cere(url, 'alt', brut=True); json.loads(b); open(os.path.join(s.M.d, n), 'wb').write(b)
            except Exception as e: s.erori[n] = {'cate': 1, 'exemple': [str(e)[:80]]}                   # noqa: BLE001
    # --- Kraken spot: actiunile tokenizate (pentru perechea neutra) ---
    def xspot(s):
        A = 'https://api.kraken.com/0/public/'
        def lum(k):
            for suf in ('&asset_class=tokenized_asset', '&aclass_base=tokenized_asset', ''):            # Kraken a schimbat de cateva ori numele parametrului
                r = s.N.cere(f'{A}OHLC?pair={up.quote(k)}&interval=1440{suf}', 'kraken_spot').get('result') or {}; R = [[k, int(x[0]) * 1000, x[1], x[2], x[3], x[4], x[6], x[7]] for y, v in r.items() if y != 'last' for x in v]
                if R: return R
            return []
        s._pune('xspot', *_doi(s.grup('xspot', sorted(XSPOT.values()), lum, 1), ('o', 'h', 'l', 'c', 'vol', 'n')))
        try:
            T = {}
            for i in range(0, len(XSPOT), 20): T.update(s.N.cere(A + 'Ticker?pair=' + ','.join(sorted(XSPOT.values())[i:i + 20]) + '&asset_class=tokenized_asset', 'kraken_spot').get('result') or {})
            if T: scrie_json(os.path.join(s.M.d, 'xstocks_ticker.json'), {'la': time.time(), 'ticker': T})
        except Exception as e: s.erori['xspot_ticker'] = {'cate': 1, 'exemple': [str(e)[:80]]}         # noqa: BLE001
def _doi(x, campuri): return x[0], campuri, x[1]
def _iso(t): return t if isinstance(t, (int, float)) else int(pd.Timestamp(t).tz_convert('UTC').timestamp() * 1000) if pd.Timestamp(t).tzinfo else int(pd.Timestamp(t, tz='UTC').timestamp() * 1000)
