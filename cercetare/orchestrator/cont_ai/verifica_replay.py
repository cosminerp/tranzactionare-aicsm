"""Proba de ansamblu: codul din aplicatie (pariuai/cont_ai) lasat sa mearga pe istoricul Kraken din 09-12.2024, zi cu zi, cu ceas si cotatii refacute, fata de fluxurile studiului.
Cotatiile = deschiderea zilei +- jumatate din spreadul de atunci; finantarea = cea zilnica a contractului, impartita pe ore. Fara modelul A (cel inghetat a invatat si din 2024). Ruleaza: greu python3 -W ignore verifica_replay.py [de_la pana_la]
Cu modelul 2 (al treilea argument = fisierul modelului lunii dinainte): istoricul se taie la ziua dinaintea pornirii, iar zilele de dupa vin prin cereri Binance false, ca pe calculator."""
import sys, tempfile, time as _t; sys.path[:0] = ['/home/claude/orch/comun', '/home/claude/orch/s_manager/copie', '/home/claude/orch/s_finantare/livrare']
import comun as C, numpy as np, pandas as pd, json
from pariuai import cont_ai as M
from pariuai.cont_ai import calcul, m2 as M2, surse
import os
from pariuai.model_zilnic import univers
A, B = (sys.argv[1:3] + ['2024-09-02', '2024-12-31'])[:2] if len(sys.argv) > 2 else ('2024-09-02', '2024-12-31'); ZI = 86400; L = '/home/claude/orch/s_manager/lucru/'
K = C.kraken_zilnic(); nr = lambda t: (t - pd.Timestamp('1970-01-01')).days; Z = np.array([nr(t) for t in K['c'].index]); S = list(K['c'].columns); O, H, Lo, Cl, V = (K[k].to_numpy(float) for k in ('o', 'h', 'l', 'c', 'vol')); SP = C.spread_istoric_pb().reindex(index=K['c'].index, columns=S).to_numpy(float); FZ = pd.read_csv(C.D + 'finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True).reindex(index=K['c'].index, columns=S).to_numpy(float); ix = {s: j for j, s in enumerate(S)}; z0 = Z[0]
from baza import finantare_binance
MOD = sys.argv[3] if len(sys.argv) > 3 else None
FB = finantare_binance(); FB.index = [nr(t) for t in FB.index]; mb = {C.moneda(s): s for s in FB.columns if s.endswith('USDT')}


class Istorie:
    def __init__(s, dosar): s.t, s.raspunsuri = nr(pd.Timestamp(A)) * ZI + 33 * 60, []; s.s = M.Serviciu(dosar, setari=lambda: {'levier_global': 3}, cotatii=s.cotatii, porneste=s.copil, rate_istorice=s.rate, ceas=lambda: s.t, jurnal=lambda m: 'nu a răspuns' in m or print('   jurnal:', m), dormi=lambda x: None)
    def cotatii(s):
        i = int(s.t // ZI) - z0; q = {}
        for j in np.flatnonzero(np.isfinite(O[i])):
            sp = SP[i, j] if np.isfinite(SP[i, j]) else 20.; p = O[i, j]; f = FZ[i, j] if np.isfinite(FZ[i, j]) else 0.; q[S[j]] = {'bid': p * (1 - sp / 2e4), 'ask': p * (1 + max(sp, .01) / 2e4), 'bid_n': 1e12, 'ask_n': 1e12, 'ultim': p, 'ts_tranzactie': s.t - 99, 'ts': s.t, 'rata': f * p / 24, 'zi_pct': 0., 'volum24': 0., 'oprita': False}
        return q, s.t
    def rate(s, sim):
        i = int(s.t // ZI) - z0; j = ix[sim]; return {int((z0 + k) * ZI + h * 3600): (FZ[k, j] if np.isfinite(FZ[k, j]) else 0.) * O[k, j] / 24 for k in (i - 1, i) for h in range(24) if np.isfinite(O[k, j])}
    def kraken(s, cale):
        i = int(s.t // ZI) - z0
        if cale == 'instruments': return {'instruments': [{'symbol': S[j], 'tickSize': 1e-9, 'contractValueTradePrecision': 6, 'tradeable': True} for j in np.flatnonzero(np.isfinite(O[i]))]}
        n, q = cale.split('/1d?'); a, b = (int(x.split('=')[1]) // ZI for x in q.split('&')); j = ix[n]; return {'candles': [{'time': int(Z[k]) * ZI * 1000, 'open': O[k, j], 'high': H[k, j], 'low': Lo[k, j], 'close': Cl[k, j], 'volume': V[k, j]} for k in range(max(a - z0, 0), min(b - z0, i)) if np.isfinite(Cl[k, j])]}
    def binance(s, cale):
        if cale == 'ticker/24hr':                             # preturile Binance = cele Kraken: proba nu cauta contracte moarte, studiul nu le-a scos nici el
            i = int(s.t // ZI) - z0; o = []
            for x in FB.columns:
                for pre, k in (('', 1), ('1000000', 1e6), ('10000', 1e4), ('1000', 1e3), ('1M', 1e6)):
                    j = ix.get('PF_' + {'BTC': 'XBT', 'DOGE': 'XDG'}.get(x[len(pre):-4], x[len(pre):-4]) + 'USD') if x.startswith(pre) else None
                    if j is not None and np.isfinite(O[i, j]): o.append({'symbol': x, 'lastPrice': O[i, j] * k, 'quoteVolume': 1.}); break
            return o
        b, st = (x.split('=')[1] for x in cale.split('?')[1].split('&')[:2]); d = int(st) // 1000 // ZI; x = FB[b]; return [{'fundingTime': (z + 1) * ZI * 1000, 'fundingRate': x[z]} for z in range(d, int(s.t // ZI)) if z in x.index and np.isfinite(x[z])]
    def http(s, url):
        """raspunsurile Binance pentru modelul 2, din panourile studiului; numai zile incheiate pana la ora curenta"""
        q = dict(x.split('=', 1) for x in url.split('?')[1].split('&')) if '?' in url else {}; azi = int(s.t // ZI); i = azi - 1 - s.m0; P = s.M; viu = lambda f: [c for c, x in zip(P[f]['c'].columns, P[f]['c'].to_numpy()[azi - 1 - s.z[f]]) if np.isfinite(x)]
        if 'exchangeInfo' in url: return {'symbols': [{'symbol': c, 'quoteAsset': 'USDT', 'status': 'TRADING', 'contractType': 'PERPETUAL', 'underlyingType': 'COIN'} for c in viu('perp' if 'fapi' in url else 'spot')]}
        if 'lines' in url:
            f = 'prima' if 'premium' in url else 'perp' if 'fapi' in url else 'spot'; c = q['symbol']; o = []
            if c not in P[f]['c'].columns: return o
            for z in range(int(q['startTime']) // 1000 // ZI, min(int(q['endTime']) // 1000 // ZI, azi - 1) + 1):
                v = [float(P[f][k][c].iat[z - s.z[f]]) for k in M2.DZ.CAMP[f]]
                if np.isfinite(v[3]): o.append([z * ZI * 1000, *v[:4], 0, 0, v[4] if f != 'prima' else 0, 0, 0, v[5] if f == 'perp' else 0, 0])
            return o
        if 'fundingRate' in url:
            a, b = int(q['startTime']), int(q['endTime']); z = a // 1000 // ZI; t = z * ZI * 1000 + 8 * 3600000; x = P['fin_binance'].iloc[z - s.z['fin']] if z < azi else None; return [{'symbol': c, 'fundingTime': t, 'fundingRate': float(v)} for c, v in x.items() if np.isfinite(v)] if x is not None and a <= t <= b else []
        if 'fng' in url: return {'data': [x for x in json.load(open(C.D + 'fng.json'))['data'] if azi - 12 <= int(x['timestamp']) // ZI <= azi]}
        return [x for x in json.load(open(C.D + 'stablecoins.json')) if int(x['date']) // ZI <= azi]
    def pregateste_m2(s, dosar):
        s.M = M2.DZ.citeste(L + 'm2/istoric_necomprimat.npz'); s.z = {f: nr(s.M[f]['c'].index[0]) for f in ('spot', 'perp', 'prima')}; s.z['fin'] = nr(s.M['fin_binance'].index[0]); s.m0 = 0; u = pd.Timestamp(A) - pd.Timedelta(days=1); t = lambda x: {k: v[v.index <= u] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= u]
        os.makedirs(dosar + '/cont_ai/model2', exist_ok=True); c = np.savez_compressed; np.savez_compressed = np.savez; M2.DZ.salveaza({k: t(v) for k, v in s.M.items()}, dosar + '/cont_ai/model2/istoric.npz'); np.savez_compressed = c; from pathlib import Path; M2.PARAMETRI = Path(MOD)
    def copil(s, dosar, a, ce='calcul'):
        a['carti'].pop('model', None); MOD or a['carti'].pop('model2', None); r = calcul.calculeaza(a, s.kraken, s.binance, lambda x: None, lambda: 0., http=s.http); s.raspunsuri.append(r)
        class Gata:
            def stare(g, la): return 0, r
            def opreste(g): pass
        return Gata()


if __name__ == '__main__':
    t0 = _t.time(); d = tempfile.mkdtemp(); I = Istorie(d); c = I.s.cont; r = I.s
    if MOD: I.pregateste_m2(d)
    for zi in range(nr(pd.Timestamp(A)), nr(pd.Timestamp(B)) + 1):
        I.t = zi * ZI + 33 * 60
        while zi not in c.zile or I.s.executori or I.s.refa: I.t += max(I.s.pas(), 7.)
    c.verifica(1e-4); aj = pd.read_csv(L + 'serii_ajutatoare.csv', index_col=0, parse_dates=True); fx = lambda k: pd.read_csv('/home/claude/orch/comun/fluxuri/' + k + '.csv', index_col=0, parse_dates=True).net; o = {}
    for k, ref in (('trend_btc_eth', fx('trend_btc_eth')), ('trend_saptamanal', aj['trend_numai_bare_kraken']), ('finantare', fx('finantare'))):
        x = pd.Series({pd.Timestamp('1970-01-01') + pd.Timedelta(days=z): v for z, v in c.randamente(k)}); q = pd.concat([x, ref], axis=1, keys=['aplicatie', 'studiu']).dropna(); o[k] = {'zile': len(q), 'corelatie': round(float(q.corr().iloc[0, 1]), 3), 'net_an_aplicatie': round(36500 * q.aplicatie.mean(), 1), 'net_an_studiu': round(36500 * q.studiu.mean(), 1), 'vol_an_aplicatie': round(100 * q.aplicatie.std() * 365**.5, 1), 'vol_an_studiu': round(100 * q.studiu.std() * 365**.5, 1), 'miscari': c.umbra[k]['miscari'], 'cost_usd': round(c.umbra[k]['cost'], 1), 'finantare_usd': round(c.umbra[k]['fin'], 1)}; print(k, o[k])
    if MOD:                                                   # cartea-umbra a modelului 2 fata de pozitiile studiului, zi cu zi
        z = np.load('/home/claude/orch/s_model2/lucru/W_final.npz'); T = pd.DatetimeIndex(z['T']); kr = z['kraken']; cr = []
        for x in I.raspunsuri:
            w = x['surse']['model2'].get('ponderi'); e = {}
            if w is None: print('   model2:', x['surse']['model2'].get('motiv')); continue
            for q, y in zip(kr, z['W'][T.get_loc(pd.Timestamp('1970-01-01') + pd.Timedelta(days=x['zi']))]):
                if q and y: e[q] = e.get(q, 0) + float(y)
            S_ = sorted(set(w) | set(e)); cr.append(round(float(np.corrcoef([w.get(q, 0) for q in S_], [e.get(q, 0) for q in S_])[0, 1]), 3)); mut = x['surse']['model2']['note']
        print('model2: corelatia ponderilor cu studiul, zi cu zi:', cr, '| ultima zi', mut); o['model2 corelatia ponderilor'] = cr; x = pd.Series({pd.Timestamp('1970-01-01') + pd.Timedelta(days=q): y for q, y in c.randamente('model2')}); print('model2: net zilnic, corelatie cu studiul din ziua a 5-a:', round(float(x.iloc[4:].corr(fx('model2').reindex(x.index).iloc[4:])), 3))
    e = c.exec; v = c.valoare(); print('contul:', round(v, 2), 'USD; ordine', e['tranzactii'], 'cost mediu pb', round(1e4 * e['cost'] / e['valoare'], 2), 'rulaj USD', round(e['valoare']), 'comisioane', round(e['comisioane'], 2), 'finantare', round(e['finantare'], 2), 'scadere maxima %', round(100 * c.scadere_max, 2), 'randuri in registru', c.nr, 'multiplicatori', {k: round(x, 3) for k, x in c.m.items()})
    s = {k: c.castig_sursa(k) for k in c.surse}; print('pe surse:', {k: round(x, 2) for k, x in s.items()}, 'suma - castigul contului =', round(sum(s.values()) - (v - c.capital), 9)); o['contul'] = {'valoare': round(v, 2), 'ordine': e['tranzactii'], 'cost_mediu_pb': round(1e4 * e['cost'] / e['valoare'], 2), 'randuri': c.nr}
    from pariuai.cont_ai.cont import Cont
    assert Cont(I.s.reg.citeste()).valoare() == v; J = M.raspuns(d); print('mostre din jurnal:'); [print('  ', x['unde'], x['sursa_nume'], '|', x['nume'], '|', x['ce'], x['valoare_usd'], 'USD | castig', x['castig_usd'], '|', x['motiv']) for x in J['jurnal'][:400:29]]; json.dump(o, open(L + ('replay_m2.json' if MOD else 'replay.json'), 'w'), indent=1, default=float); print('marimea starii pentru pagina, KB:', round(os.path.getsize(d + '/cont_ai/stare.json') / 1024), '| registrul, KB:', round(os.path.getsize(d + '/cont_ai/cont_ai.db') / 1024), '| ordine pe zi', round(e['tranzactii'] / max(len(I.raspunsuri), 1), 1)); print('timp', round(_t.time() - t0))
