from binance_teren import *
import time, sys
t0 = time.time(); Q = pd.read_pickle(L + 'binance_teren.pkl'); X, K = Q['X'], Q['K']; XK = Date(); kb = pd.read_pickle(L + 'baza_c.pkl')['baza']; REZ = {}; NR = int(sys.argv[1]) if len(sys.argv) > 1 else 400
pk = set(XK.b); nk = kb.n.reindex(X.zile).fillna(0).to_numpy()
# universul Binance top 100 (cu iesire la 120) ca masca zi x contract
def masca():
    vm = np.where(K.el == 1, K.vm, np.nan); r = (-pd.DataFrame(vm)).rank(axis=1).to_numpy(); return r
rk = masca()
FER = {'2022-04-22..2024': ('2022-04-22', '2024-12-31', '2022-04-01'), '2025-26': ('2025-01-01', '2026-12-23', '2024-12-01')}
def m(o, a): x = o.net[a:]; return round(36500 * x.mean(), 1), round(x.mean() / x.std() * 365 ** .5, 2), round(nw_t(x), 2), round(36500 * o.brut[a:].mean(), 1), round(36500 * o.finantare[a:].mean(), 1)
rng = np.random.default_rng(7)
for nume, (a, z, w) in FER.items():
    d0, d1 = X.zile.get_loc(pd.Timestamp(w)), X.zile.get_loc(pd.Timestamp(z)) + 1; ob = kb.net[a:z]; ob = (round(36500 * ob.mean(), 1), round(ob.mean() / ob.std() * 365 ** .5, 2)); print('==', nume, '| Kraken adevarat net %.1f Sharpe %.2f' % ob)
    print('   Binance top 100:', m(K.fa(w, z), a)); print('   Binance, numai monede aflate vreodata pe Kraken:', m(K.fa(w, z, el=K.el * np.array([k in pk for k in X.k])[None, :]), a)); print('   Binance, numai monede care NU au fost pe Kraken:', m(K.fa(w, z, el=K.el * np.array([k not in pk for k in X.k])[None, :]), a))
    # exact lista Kraken din ziua respectiva, dar preturi/finantare/cost Binance
    KK = teren_kraken(XK, None); jj = {k: i for i, k in enumerate(X.k)}; e = np.zeros_like(K.el); viz = [(i, jj[b]) for i, b in enumerate(XK.b) if b in jj]; _, HK = KK.fa('2022-03-23', '2026-12-23', H=True); dz = [X.zile.get_loc(q) for q in XK.zile]
    rr = (-pd.DataFrame(np.where(KK.el == 1, KK.vm, np.nan))).rank(axis=1).to_numpy() <= 100
    for i, j in viz: e[dz, j] = rr[:, i]
    print('   Binance, exact lista Kraken a zilei (vol/beta/pret/cost Binance):', m(K.fa(w, z, el=K.el * e), a))
    for f in ('primele n dupa volum',): print('   Binance, primele n(zi) dupa volum:', m(K.fa(w, z, prio=np.arange(X.S) * 0.0, nmax=nk, el=(rk <= nk[:, None])), a))
    for baza, top in (('top 100', 100), ('top 200', 200)):
        el = (K.el == 1) & (rk <= top); cols = np.flatnonzero(el[d0:d1].any(0)); cols = np.union1d(cols, [X.btc]); N = taie(K, cols, X); el = el[:, cols]; R = []
        for t in range(NR):
            o = N.fa(w, z, prio=rng.random(N.S), nmax=nk, el=el); x = o.net[a:]; R.append((36500 * x.mean(), x.mean() / x.std() * 365 ** .5, 36500 * o.brut[a:].mean(), 36500 * o.finantare[a:].mean(), 100 * (x.cumsum().cummax().clip(lower=0) - x.cumsum()).max()))
        R = np.array(R); pc = (R[:, 0] <= ob[0]).mean() * 100; ps = (R[:, 1] <= ob[1]).mean() * 100; q = np.quantile(R[:, 0], [.05, .25, .5, .75, .95]).round(1); qs = np.quantile(R[:, 1], [.05, .5, .95]).round(2); REZ[f'{nume} {baza}'] = {'N': NR, 'net_p5_p25_p50_p75_p95': q, 'sharpe_p5_p50_p95': qs, 'percentila_kraken_net': pc, 'percentila_kraken_sharpe': ps, 'pe_plus_pct': 100 * (R[:, 0] > 0).mean(), 'scadere_mediana': np.median(R[:, 4])}
        print(f'   {NR} liste aleatorii din {baza}, tot atatea piete ca pe Kraken: net p5/25/50/75/95 {q}, Sharpe p5/50/95 {qs}, pe plus {100*(R[:,0]>0).mean():.0f}%, scadere mediana {np.median(R[:,4]):.0f}% | Kraken e la percentila {pc:.0f} (net), {ps:.0f} (Sharpe)   [{time.time()-t0:.0f}s]')
json.dump(REZ, open(L + 'rez_e.json', 'w'), default=lambda v: v.tolist() if hasattr(v, 'tolist') else float(v), indent=1)
