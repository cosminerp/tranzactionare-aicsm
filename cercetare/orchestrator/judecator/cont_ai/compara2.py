import sys, sqlite3, json; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/cont_ai'); from lume_reluare import *; from cont_meu import fl, S, FX
from pariuai.cont_ai.registru import Registru; from pariuai.cont_ai.cont import Cont
nume, de = sys.argv[1], sys.argv[2]; LCA_ = LCA; R = Registru(LCA + nume + '/cont_ai/cont_ai.db').citeste(); C = Cont(R); zz = [d['zi'] for _, _, t, d in R if t == 'decizie']; a, b = E0 + pd.Timedelta(days=zz[0]), E0 + pd.Timedelta(days=zz[-1] - 1); print('interval', a.date(), b.date())
for s in S:
    u = C.umbra[s]; f = fl(LCA + f'cinstit_{s}.csv')[a:b]; p = fl({'trend_btc_eth': 'trend_btc_eth', 'trend_saptamanal': 'trend_saptamanal_kraken', 'model2': 'model2'}[s])[a:b]; pret_app = u['num'] + sum(x * C.pret[k] for k, x in u['u'].items()) - u['fin'] + u['cost']; print(f"{s}: exercitiul din aplicatie, USD la 10.000: pret {pret_app:.0f}, cost {u['cost']:.0f}, finantare {u['fin']:+.0f} | eu (dupa semnal): pret {1e4*f.brut.sum():.0f}, cost {1e4*f.cost.sum():.0f}, finantare {1e4*f.finantare.sum():+.0f} | publicat: pret {1e4*p.brut.sum():.0f}, cost {1e4*p.cost.sum():.0f}, finantare {1e4*p.finantare.sum():+.0f}")
# finantarea contului refacuta din rata RELATIVA a fisierului brut si pozitiile din registru
k = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category'}); k['h'] = pd.to_datetime(k.ts).dt.tz_localize(None).astype('datetime64[s]').astype('int64') // 3600; k = k[k.h >= zz[0] * 24]; rel = {x: dict(zip(g.h, g.rata_relativa)) for x, g in k.groupby('simbol', observed=True)}; M = Piata(); poz, ord_, fin_la, f1, f2, pe = {}, {}, None, 0., 0., {}
for nr, la, tip, d in R:
    if tip == 'start': fin_la = la
    elif tip == 'ordin': ord_.update({o['id']: o for o in d['ordine']})
    elif tip == 'anulare': ord_.pop(d['id'])
    elif tip == 'umplere': o = ord_.pop(d['id']); poz[o['sim']] = poz.get(o['sim'], 0.) + o['du']
    elif tip == 'finantare':
        h = int(fin_la // 3600000); dt = (d['pana_la'] - fin_la) / 3.6e6; fin_la = d['pana_la']
        for s, u in poz.items():
            if abs(u) < 1e-12 or s not in d['rate']: continue
            p = M.pret(s, h * 3600 + 1800) or 0.; q = rel.get(s, {}).get(h); x = -u * d['rate'][s] * dt; f1 += x
            if q is not None: y = -u * p * q * dt; f2 += y; pe[s] = pe.get(s, 0) + x
            else: f2 += x
print('finantarea contului: din registru %.2f USD; refacuta din rata relativa x valoare %.2f USD' % (f1, f2)); w = sorted(pe.items(), key=lambda t: t[1]); print('cele mai mari plati', [(s, round(x, 1)) for s, x in w[:5]], 'incasari', [(s, round(x, 1)) for s, x in w[-5:]])
