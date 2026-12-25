"""Cât duce registrul: alunecarea față de cel mai bun preț la 1.000 / 10.000 / 100.000 USD, din fotografia zilnică Kraken (00:00 UTC). Implicit numai DEV."""
from baza import *
import gzip
def alunecare(simb, a, b):
    S = {PF(s) for s in simb}; o = {}; sp = {}
    for typ in ('spreads', 'slippage'):
        for l in gzip.open(D + f'analitice/{typ}_86400.jsonl.gz', 'rt'):
            q = json.loads(l)
            if q['s'] not in S: continue
            R = []
            for T, V in zip(q['T'], q['V']):
                T = pd.to_datetime(pd.Series(T), unit='s')
                if typ == 'spreads': R.append(pd.DataFrame({'bid': pd.to_numeric(pd.Series(V['bid'].get('best_price') or V['bid'].get('bestPrice')), errors='coerce').to_numpy(), 'ask': pd.to_numeric(pd.Series(V['ask'].get('best_price') or V['ask'].get('bestPrice')), errors='coerce').to_numpy()}, index=T))
                else: R.append(pd.DataFrame({f'{p}{k}': pd.to_numeric(pd.Series(V[p][f'slippage_{k}']), errors='coerce').to_numpy() for p in ('bid', 'ask') for k in ('1k', '10k', '100k')}, index=T))
            (sp if typ == 'spreads' else o)[q['s']] = pd.concat(R)
    rez = {}
    for s in simb:
        if PF(s) not in o: continue
        x = o[PF(s)].join(sp[PF(s)], how='inner'); x = x[(x.index >= a) & (x.index < b)]; r = {'zile': len(x), 'spread_pb': round(float((1e4 * (x.ask - x.bid) / x.bid).median()), 2)}
        for k in ('1k', '10k', '100k'): v = pd.concat([1e4 * (x.bid - x[f'bid{k}']) / x.bid, 1e4 * (x[f'ask{k}'] - x.ask) / x.ask]); r[k] = round(float(v.median()), 2); r[k + '_p80'] = round(float(v.quantile(.8)), 1)
        rez[s] = r
    return pd.DataFrame(rez).T
if __name__ == '__main__': print(alunecare('XAU XAUT PAXG GLDX US100 QQQX SPYX SOXL SOXS EWY SAMSUNG SKHY WTIOIL BRENTOIL MSTRX COINX XBT'.split(), pd.Timestamp('2026-08-20'), DEV_FIN).to_string())
