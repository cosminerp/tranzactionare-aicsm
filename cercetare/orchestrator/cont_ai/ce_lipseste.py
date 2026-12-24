"""Cat ar trebui sa aduca sursele noi: adauga la contul KRAKEN surse INVENTATE (zgomot + Sharpe ales, necorelate, acelasi Sharpe in orice luna) si masoara contul cu acelasi motor.
E o socoteala de plan, nu un rezultat. Ruleaza: greu python3 ce_lipseste.py -> scrie in rezultat.json, cheia ce_lipseste"""
from combina import *


def main(seminte=6):
    G = kraken(incarca()); KB = ['trend_saptamanal_kraken', 'trend_btc_eth', 'model_A_kraken']; f = os.path.join(A, 'rezultat.json'); rez = json.load(open(f)); fel, lung, _ = VAR[rez['alegere']['ponderare']]; fr = rez['alegere']['frana_se_ia']; o = {}; i0 = pd.date_range('2019-01-01', DEV_PANA); g = np.random.default_rng(11)
    def unul(surse, FF):
        idx, R, E = matrice(FF, surse); M = ponderi(idx, R, E, [familie(s) for s in surse], fel, lung); de = max(start_cont(idx, M), pd.Timestamp('2019-06-01')); a, b = [masura(cont(idx, R, E, M, q)[0], de) for q in (False, True)]
        return [a['sharpe'], a['t'], a['net_an_pct'], b['sharpe'], b['t'], b['net_an_pct'], b['scadere_max_pct'], a['regimuri']['lateral']['net_an_pct'], a['regimuri']['lateral']['t'], a['luni_plus_pe_regim_pct']['lateral'], a['luni_plus_pct']]
    nume = ['sharpe fara frana', 't fara frana', 'net_an fara frana', 'sharpe cu frana', 't cu frana', 'net_an cu frana', 'scadere_max cu frana', 'lateral_net_an fara frana', 'lateral_t fara frana', 'luni_laterale_pe_plus_pct', 'luni_pe_plus_pct']
    for et, baza in (('cu modelul A pe Kraken', KB), ('fara modelul A', KB[:2])):
        o[f'{et}: azi'] = dict(zip(nume, unul(baza, G)))
        for k, s in ((1, .7), (2, .5), (2, .7), (2, 1.), (4, .7)):
            v = []
            for _ in range(seminte):
                H = dict(G); z = g.normal(0, 1, (len(i0), k)); z = (z - z.mean(0)) / z.std(0)                        # Sharpe-ul realizat e exact cel ales
                for q in range(k): x = pd.Series((z[:, q] + s / AN) * .20 / AN, i0); H[f'noua{q}'] = pd.DataFrame({'net': x, 'cost': 0., 'expunere': 1.})
                v.append(unul(baza + [f'noua{q}' for q in range(k)], H))
            o[f'{et}: + {k} surse noi cu Sharpe {s}'] = dict(zip(nume, np.round(np.median(v, 0), 2).tolist()))
    rez['ce_lipseste'] = {'nota': 'surse inventate, necorelate, acelasi Sharpe in orice luna; mediana a %d extrageri' % seminte, **o}; json.dump(rez, open(f, 'w'), indent=1, ensure_ascii=False, default=float)
    for k, v in o.items(): print(f'{k:52s}', v)


if __name__ == '__main__': main()
