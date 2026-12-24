"""Contul AI, configuratia finala (hotararea coordonatorului, 24.12.2026, inainte de seif): doua familii la risc egal. TREND = trend_btc_eth + trend_saptamanal pe Kraken, egale. MODEL = model2. Daca judecatorul spune "fragil" la model2, partea lui se injumatateste, iar restul riscului NU se redistribuie.
Prima hotarare punea si modelul A in cont, pe baza unei cifre a altei reguli; schimbata inainte de seif. Tinta 15%, frana x0,75 la -8%, x0,5 la -13%, oprire la -20%, repornire de mana. Modelul A, finantarea si formatorul raman in exercitiu.
Ruleaza: greu python3 -W ignore cont_final.py dev     -> cont_final.json (numai pana la 31.12.2024)
         greu python3 -W ignore cont_final.py seif <real|fragil>   -> O SINGURA DATA, dupa ce protocolul are configuratia finala
         greu python3 -W ignore cont_final.py ordine  -> cate ordine pe zi ies din pozitiile compensate (numai DEV)"""
import combina as K
from combina import *
K.LEVIER = 3.0
T2 = ['trend_saptamanal_kraken', 'trend_btc_eth']; REALIST = '/home/claude/orch/s_judecator/livrare/model2/flux_realist_model2.csv'      # model2 la pragurile contului (50.000 USD, 60 pb), loturi si ordin real, 01:00-02:00: numai pentru marimea din aplicatie, nu pentru seif
SURSE = T2 + ['model2']; COTE = {'real': (1., 1., 1.), 'fragil': (1., 1., .5)}; TREPTE = ((.20, 0.), (.13, .5), (.08, .75)); KR = ('2022-07-13', '2024-12-31')


def frana(dd): return next((m for l, m in TREPTE if dd >= l), 1.)


def cont_frana(idx, R, E, M, cu=True, cost=1.0):
    """netul zilnic pe 1 USD capital constant; la -20% contul se opreste, iar repornirea de mana ia varful de la capat"""
    n, k = R.shape; R0 = np.nan_to_num(R); g = (M * R0).sum(1); eq = pk = 0.; net, f, pm, stop = np.zeros(n), np.ones(n), np.zeros(k), []
    for d in range(n):
        f[d] = frana(pk - eq) if cu else 1.; m = M[d] * f[d]; x = f[d] * g[d] - (np.abs(m - pm) * E[d]).sum() * COST_MUT * cost
        if cu and pk - eq >= .20: stop.append(str(idx[d].date())); pk = eq
        net[d] = x; eq += x; pk = max(pk, eq); pm = m
    return pd.Series(net, idx), f, stop


def bootstrap(r, medie=1., nr=3000, bloc=20):
    """un an simulat din blocuri de 20 de zile ale seriei fara frana; frana se aplica pe fiecare drum"""
    x = r.to_numpy(); x = x - x.mean() * (1 - medie); i = np.random.default_rng(5).integers(0, len(x) - bloc, (nr, 19)); y = x[(i[:, :, None] + np.arange(bloc)).reshape(nr, -1)[:, :365]]; e, v, mx = np.zeros(nr), np.zeros(nr), np.zeros(nr); oprit = np.zeros(nr, bool)
    for d in range(365):
        dd = v - e; m = np.ones(nr)
        for l, q in sorted(TREPTE): m = np.where(dd >= l, q, m)
        e = e + np.where(oprit, 0, y[:, d] * m); v = np.maximum(v, e); mx = np.maximum(mx, v - e); oprit |= (v - e) >= .20
    return {'oprire_la_minus_20_pct': round(100 * float(oprit.mean()), 1), 'net_mediu_pct': round(100 * float(e.mean()), 1), 'an_pe_minus_pct': round(100 * float((e < 0).mean()), 1), 'scadere_mediana_pct': round(100 * float(np.median(mx)), 1)}


def date_toate():
    """fluxurile, cu modelul A din aplicatie (regula inghetata) prelungit inapoi cu geamanul lui de pe Binance, ca volatilitatile sa aiba istoric"""
    F = incarca(); G = kraken(F); y = pd.read_csv(L + 'model_A_aplicatie.csv', index_col=0, parse_dates=True); x = F['model_A']; y['net_asteptare'] = y.net; x = x.assign(net_intarziat=x.net, net_asteptare=x.net); G['model_A_aplicatie'] = pd.concat([x[:y.index[0] - pd.Timedelta(days=1)], y]); FAMILII['model_A_aplicatie'] = 'model'
    r = pd.read_csv(REALIST, index_col=0, parse_dates=True)[['cost', 'net', 'expunere']]; x = F['model2_binance_dev']; G['model2_realist'] = pd.concat([x[:r.index[0] - pd.Timedelta(days=1)], r]); FAMILII['model2_realist'] = 'model'; return G


def un_cont(G, surse, cote=None, cost=1.0, cu=True):
    """(net zilnic, multiplicatori, idx, R, E, prima zi, opriri, frana); cote = cat din marimea socotita ia fiecare sursa (restul ramane neinvestit)"""
    idx, R, E = matrice(G, surse, cost); M = ponderi(idx, R, E, [familie(s) for s in surse], tinta=.15) * np.array(cote or [1.] * len(surse)); r, f, st = cont_frana(idx, R, E, M, cu, cost); return r, M, idx, R, E, start_cont(idx, M), st, f


SC = ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct')
def scurt(r, de, pana=None):
    x = r[de:pana or DEV_PANA]; m = masura(x); return {**{k: m[k] for k in SC}, 'ani': m['ani'], 'regimuri': {k: (v['net_an_pct'], v['t']) for k, v in m['regimuri'].items()}, 'luni_plus_pct': m['luni_plus_pct'], 'luni_plus_pe_regim_pct': m['luni_plus_pe_regim_pct'], 'cea_mai_rea_luna_pct': m['cea_mai_rea_luna_pct']}


def dev():
    G = date_toate(); o = {'masurat_pana_la': '31.12.2024'}
    for et, S, p in (('trenduri', T2, None), ('FINAL, model2 real', SURSE, COTE['real']), ('FINAL, model2 fragil', SURSE, COTE['fragil']), ('real + modelul A cu regula inghetata', SURSE + ['model_A_aplicatie'], None), ('real + 1/2 finantare', SURSE + ['finantare'], None)):
        r, M, idx, R, E, de, st, f = un_cont(G, S, p); r0 = un_cont(G, S, p, cu=False)[0]; k = (idx >= KR[0]) & (idx <= KR[1]); x = {'tot (cu Binance inainte de Kraken)': scurt(r, de), 'numai Kraken, 13.07.2022-31.12.2024': scurt(r, KR[0]), 'opriri la -20%': st, 'un an simulat': {'avantajul din trecut': bootstrap(r0[de:DEV_PANA]), 'jumatate din el': bootstrap(r0[de:DEV_PANA], .5)}, 'cost x1,5': {q: masura(un_cont(G, S, p, 1.5)[0], de)[q] for q in ('net_an_pct', 'sharpe', 't')}}
        x['multiplicatori medii (Kraken)'] = {s: round(float(M[k][:, i].mean()), 2) for i, s in enumerate(S)}; x['expunere bruta medie (Kraken)'] = round(float((M * E).sum(1)[k].mean()), 2); x['contributii (Kraken)'] = contributii(idx[k], R[k], M[k] * f[k][:, None], S, idx[k][0]); x['corelatii saptamanale (Kraken)'] = pd.DataFrame(R, idx, S)[KR[0]:KR[1]].resample('W-WED').sum().corr().round(2).to_dict(); x['prima_zi'] = str(de.date()); o[et] = x
        print('==', et, 'din', x['prima_zi'], '\n   tot   ', {q: v for q, v in x['tot (cu Binance inainte de Kraken)'].items()}, '\n   kraken', x['numai Kraken, 13.07.2022-31.12.2024'], '\n   ', x['un an simulat'], 'opriri', st, 'cost x1,5', x['cost x1,5'], '\n   mult', x['multiplicatori medii (Kraken)'], 'brut', x['expunere bruta medie (Kraken)'], {a: (b['risc_pct'], b['profit_an_pct']) for a, b in x['contributii (Kraken)'].items()}, flush=True)
    json.dump(o, open(os.path.join(A, 'cont_final.json'), 'w'), indent=1, ensure_ascii=False, default=float)


M2 = '/home/claude/orch/s_model2/lucru/W_final.npz'
def poz_kraken(surse):
    """pozitiile zilnice ale surselor pe contracte Kraken, la expunerea lor naturala: (zile, simboluri, {sursa: zile x simboluri}, randamente, cost pe latura, volatilitate)"""
    Z, idx = {}, pd.date_range('2022-04-01', DEV_PANA)
    for s in surse:
        z = np.load(M2 if s == 'model2' else L + f'poz_{s}.npz', allow_pickle=True); t = pd.DatetimeIndex(z['T'] if s == 'model2' else z['idx']); nm = z['kraken'] if s == 'model2' else z['sim']; w, r = (z['W'], z['RK']) if s == 'model2' else (z['V'], z['r']); j = np.flatnonzero((nm != '') & (np.nan_to_num(w) != 0).any(0)); k = (t >= idx[0]) & (t <= idx[-1]); Z[s] = (pd.DataFrame(np.nan_to_num(w[k][:, j]), t[k], nm[j]).T.groupby(level=0).sum().T, pd.DataFrame(r[k][:, j], t[k], nm[j]).T.groupby(level=0).first().T)
    sim = sorted({c for w, _ in Z.values() for c in w.columns}); V = {s: w.reindex(index=idx, columns=sim).fillna(0).to_numpy(float) for s, (w, _) in Z.items()}; r = np.zeros((len(idx), len(sim)))
    for _, x in Z.values(): x = x.reindex(index=idx, columns=sim).fillna(0).to_numpy(float); r = np.where(r == 0, x, r)
    vol = pd.DataFrame(np.where(r == 0, np.nan, r)).rolling(60, min_periods=20).std().shift(1).fillna(.05).to_numpy(); return idx, sim, V, r, vol


def ordine(capital=10000., minim=10.):
    """cate ordine pe zi: pozitia neta pe piata, plafon 1% la 2 abateri, ordin minim, frana; numai DEV pe Kraken"""
    G = date_toate(); o = {}
    for et, S, p in (('trenduri', T2, None), ('FINAL, model2 real', SURSE, COTE['real']), ('FINAL, model2 fragil', SURSE, COTE['fragil'])):
        r_, M, ix, R, E, de, st, f = un_cont(G, S, p); idx, sim, V, r, vol = poz_kraken(S); Mx = pd.DataFrame(M * f[:, None], ix, S).reindex(idx).fillna(0).to_numpy(); T = sum(V[s] * Mx[:, i:i + 1] for i, s in enumerate(S)); pl = .01 / (2 * np.maximum(vol, .005)); taiat = float((np.abs(T) > pl)[T != 0].mean()); T = np.clip(T, -pl, pl); H = np.zeros(T.shape[1]); n, v, br, poz, mari, net = [], [], [], [], [], []
        for d in range(len(idx)):
            t = T[d]; x = t - H; m = np.abs(x) * capital >= minim; m |= (t == 0) & (H != 0); H = np.where(m, t, H); n.append(int(m.sum())); v.append(float(np.abs(x[m]).sum() * capital)); mari.append(int((np.abs(x[m]) * capital >= 50).sum())); br.append(float(np.abs(H).sum())); poz.append(int((H != 0).sum())); net.append(float((H * r[d]).sum())); H = H * (1 + r[d])
        k = (idx >= KR[0]) & (idx <= KR[1]); joi = (idx - pd.Timestamp('1970-01-01')).days % 7 == 0; a = lambda x, q=k: round(float(np.array(x)[q].mean()), 1); y = {'ordine pe zi': a(n), 'mediana': float(np.median(np.array(n)[k])), 'joia': a(n, k & joi), 'in celelalte zile': a(n, k & ~joi), 'in 2024': a(n, idx.year == 2024), 'ordine de peste 50 USD pe zi': a(mari), 'rulaj USD pe zi': a(v), 'marimea medie a unui ordin USD': round(float(np.array(v)[k].sum() / max(np.array(n)[k].sum(), 1)), 1), 'pozitii deschise deodata': a(poz), 'expunere bruta': round(float(np.array(br)[k].mean()), 2), 'pozitii taiate de plafonul de 1% pe piata, %': round(100 * taiat, 1), 'corelatie cu contul din fluxuri (brut)': round(float(np.corrcoef(np.array(net)[k], (r_.reindex(idx).fillna(0).to_numpy())[k])[0, 1]), 3)}; o[et] = y; print(et, y, flush=True)
    f_ = os.path.join(A, 'cont_final.json'); q = json.load(open(f_)); q['ordine (13.07.2022-31.12.2024)'] = o; json.dump(q, open(f_, 'w'), indent=1, ensure_ascii=False, default=float)


def masura_simpla(r):
    """aceleasi marimi ca in comun.masoara, pe orice fereastra"""
    c = r.cumsum(); lu = r.resample('ME').sum(); reg = C.regim_luni(); reg.index = reg.index.to_period('M'); e = pd.Series(lu.index.to_period('M'), lu.index).map(reg.to_dict())
    return {'zile': len(r), 'net_an_pct': round(36500 * float(r.mean()), 1), 'vol_an_pct': round(100 * float(r.std() * AN), 1), 'sharpe': round(float(r.mean() / r.std() * AN), 2), 't': round(C.nw_t(r), 2), 'scadere_max_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 1), 'ani': {int(y): round(100 * float(x.sum()), 1) for y, x in r.groupby(r.index.year)},
            'regimuri': {k: (v['net_an_pct'], v['t'], v['zile']) for k, v in C.pe_regim(r, pana=r.index[-1]).items()}, 'luni_plus_pct': round(100 * float((lu > 0).mean()), 1), 'luni_plus_pe_regim_pct': {k: round(100 * float((lu[e == k] > 0).mean()), 1) for k in ('urcare', 'coborare', 'lateral') if (e == k).any()}, 'luni': {str(a.date())[:7]: round(100 * float(b), 1) for a, b in lu.items()}}


def fereastra(verdict, u, v):
    """contul final pornit de la zero in ziua u, cu multiplicatorii pe care regula ii are din istoric: (net zilnic, descriere)"""
    G = date_toate(); K.DEV_PANA = pd.Timestamp(v); idx, R, E = matrice(G, SURSE); assert idx[-1] == K.DEV_PANA; M = ponderi(idx, R, E, [familie(s) for s in SURSE], tinta=.15) * np.array(COTE[verdict]); K.DEV_PANA = C.DEV_PANA; k = np.flatnonzero(idx >= u); r, f, st = cont_frana(idx[k], R[k], E[k], M[k]); P = np.nan_to_num(R[k]) * M[k] * f[:, None]
    return r, {'opriri la -20%': st, 'zile_cu_frana_pct': round(100 * float((f < 1).mean()), 1), 'aport pe an, puncte': {s: round(36500 * float(P[:, i].mean()), 1) for i, s in enumerate(SURSE)}, 'multiplicatori medii': {s: round(float(M[k][:, i].mean()), 2) for i, s in enumerate(SURSE)}, 'expunere bruta medie': round(float((M[k] * f[:, None] * E[k]).sum(1).mean()), 2)}


def proba(verdict='real'):
    """aceeasi socoteala ca la seif, pe 2023-2024 (DEV), ca drumul codului sa fie verificat inainte de deschidere"""
    r, o = fereastra(verdict, '2023-01-01', '2024-12-31'); print(json.dumps({**masura_simpla(r), **o}, ensure_ascii=False, default=float)); a = un_cont(date_toate(), SURSE, COTE[verdict])[0]['2023':'2024']; print('fata de contul din dev, aceleasi zile: corelatie', round(float(np.corrcoef(a, r)[0, 1]), 4), 'net pe an', round(36500 * float(a.mean()), 1))


def seif(verdict):
    """O SINGURA DATA, dupa verdictul judecatorului despre model2: contul final pe 2025-2026; frana porneste de la zero la 01.01.2025, ca un cont nou"""
    cf = json.load(open(os.path.join(A, 'protocol.json')))['configuratia_finala']; r, o = fereastra(verdict, '2025-01-01', '2026-12-23')
    v = {'surse': SURSE, 'partea_model2': COTE[verdict][2], 'verdict_model2': verdict, 'ponderare': 'P6_familii', 'tinta': .15, 'frana': TREPTE, 'levier': 3, 'protocol': cf['scris_la']}; rez = C.deschide_seiful('cont_ai', v, r, 'configuratia hotarata de coordonator inainte de seif; verdictul judecatorului despre model2: ' + verdict)
    tot = pd.concat([un_cont(date_toate(), SURSE, COTE[verdict])[0][KR[0]:'2024-12-31'], r]); x = {'rezultat (seif.jsonl)': rez, **masura_simpla(r), **o, 'toata fereastra Kraken, 13.07.2022-23.12.2026': {q: w for q, w in masura_simpla(tot).items() if q != 'luni'}, 'net zilnic': [round(float(q), 7) for q in r]}
    f_ = os.path.join(A, 'cont_final.json'); q = json.load(open(f_)); q['seif (deschis o singura data)'] = x; json.dump(q, open(f_, 'w'), indent=1, ensure_ascii=False, default=float); print(json.dumps({a: b for a, b in x.items() if a != 'net zilnic'}, ensure_ascii=False, default=float))


if __name__ == '__main__': {'dev': dev, 'ordine': ordine, 'proba': proba, 'seif': lambda: seif(sys.argv[2])}[sys.argv[1]]()
