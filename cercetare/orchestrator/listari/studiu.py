"""Studiul complet pe DEV (până la 31.12.2024): cele 12 variante + 1 adăugată după, pe B, T (rămasele) și TC (universul Kraken corectat), alegerea după criteriul din protocol, verificările. Scrie rezultat.json."""
import sys; sys.path.insert(0, '/home/claude/orch/s_listari/livrare'); from motor import *
AICI = '/home/claude/orch/s_listari/livrare/'
def cur(o):
    if isinstance(o, dict): return {str(k): cur(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [cur(v) for v in o]
    if isinstance(o, (np.floating, float)): return None if not math.isfinite(o) else round(float(o), 4)
    if isinstance(o, (bool, np.bool_)): return bool(o)
    return int(o) if isinstance(o, np.integer) else o
def desc(d):
    v = d.loc[(d.net != 0).idxmax():]; a = lambda x: round(36500 * float(x.mean()), 1); m15 = masoara(d.brut - 1.5 * d.cost + d.finantare)['dev_total'] or {}
    return {'pe_an_pct': {'brut': a(v.brut), 'cost': a(v.cost), 'finantare': a(v.finantare), 'net': a(v.net)}, 'numai_short_pe_an_pct': {'pret': a(v.scurt), 'cost': a(v.cost_scurt), 'finantare': a(v.fin_scurt)}, 'numai_long_pret_pe_an_pct': a(v.lung), 'short_singur_fara_btc': fata_de_btc(d.scurt - d.cost_scurt + d.fin_scurt),
            'rotatie_pe_zi_pct': round(100 * float(v.rotatie.mean()), 2), 'expunere_medie': round(float(v.expunere.mean()), 2), 'monede_medie': round(float(v.n.mean()), 1), 'cost_x1_5': {'net_an_pct': m15.get('net_an_pct'), 't': m15.get('t')}, **{k: x for k, x in fise('listari', d.net).items() if k != 'tema'}}
def pe_fete(n, v, B, K, C):
    b = simuleaza(B, v); k = simuleaza(K, v, de_la=KR0); c = simuleaza(C, v, de_la=KR0); return {'B': b, 'T': lipeste(b, k), 'TC': lipeste(b, c)}
if __name__ == '__main__':
    B, K, C = Fata('B'), Fata('K'), Fata('KC'); print('finanțare', B.sursa_fin, '|', K.sursa_fin); viu = lambda F: round(100 * float(np.isfinite(F.F_reala[F.viu]).mean()), 1)
    out = {'tema': 'LISTĂRI NOI', 'perioada_alegere': 'până la 31.12.2024 (DEV)', 'finantare': {'B': B.sursa_fin, 'T/TC': C.sursa_fin, 'acoperire_reala_pct': {'B': viu(B), 'K': viu(K), 'KC': viu(C)}}, 'variante': {}}; FL = {}
    for n, v in VAR.items():
        FL[n] = pe_fete(n, v, B, K, C); out['variante'][n] = {f: desc(d) for f, d in FL[n].items()}
    if not B.sursa_fin.startswith('Binance'): out['variante']['FILTRU_FIN']['nota'] = 'neevaluabilă fără finanțarea reală'
    t = lambda n, f: out['variante'][n][f]['masura']['dev_total']; pr = {}
    print(f"{'':14s}{'B':>34s}{'T (ramase)':>34s}{'TC (corectat)':>34s}{'TC x1,5':>14s}  scor")
    for n in VAR:
        ok = all(t(n, f)['net_an_pct'] > 0 for f in ('B', 'TC')); s = (t(n, 'B')['t'] + t(n, 'TC')['t']) / 2; pr[n] = {'scor': round(s, 3), 'pozitiv_pe_amandoua': bool(ok), 'rotatie': out['variante'][n]['TC']['rotatie_pe_zi_pct']}
        print(f'{n:14s}' + ''.join(f"{t(n, f)['net_an_pct']:9.1f}% t{t(n, f)['t']:5.2f} S{t(n, f)['sharpe']:5.2f} dd{t(n, f)['scadere_max_pct']:4.0f}" for f in ('B', 'T', 'TC')) + f"{out['variante'][n]['TC']['cost_x1_5']['net_an_pct']:9.1f}%  {s:6.2f} {'' if ok else '(nu e pe plus pe amandoua)'}")
    bun = {n: x for n, x in pr.items() if x['pozitiv_pe_amandoua'] and not (n == 'FILTRU_FIN' and not B.sursa_fin.startswith('Binance'))}; mx = max(x['scor'] for x in bun.values()); ales = min((n for n, x in bun.items() if x['scor'] >= mx - .1), key=lambda n: bun[n]['rotatie'])
    out['alegere'] = {'scoruri': pr, 'aleasa': ales, 'pe_plus_TC': sum(t(n, 'TC')['net_an_pct'] > 0 for n in VAR), 'pe_plus_B': sum(t(n, 'B')['net_an_pct'] > 0 for n in VAR), 'din': len(VAR)}; print('ALEASĂ', ales, out['alegere']['pe_plus_TC'], out['alegere']['pe_plus_B'], 'din', len(VAR)); v = VAR[ales]
    # ---- verificări pe varianta aleasă (declarate dinainte, nu se alege după ele)
    lin = lambda x: {k: (masoara(x)['dev_total'] or {}).get(k) for k in ('net_an_pct', 't', 'sharpe', 'scadere_max_pct')} | {'ani': masoara(x)['ani_net_pct']}; ver = {}; b = FL[ales]['B']; lp = lambda C, v, **k: lipeste(simuleaza(B, v, **k), simuleaza(C, v, de_la=KR0, **k)).net
    ver['pragul_de_volum_Kraken_USD_pe_zi'] = {}
    for pr_ in (0, 1e5): C.vmin = pr_; ver['pragul_de_volum_Kraken_USD_pe_zi'][str(int(pr_))] = lin(lipeste(b, simuleaza(C, v, de_la=KR0)).net)
    C.vmin = 25e3
    ver['ziua_reechilibrarii_L_D'] = [lin(lp(C, v, zi_sapt=z)) for z in range(7)]; ver['plafon'] = {str(c): lin(lp(C, v, cap=c)) for c in (.03, .05)}
    mv = dict(v, a=366, b=99999); m = lipeste(simuleaza(B, mv), simuleaza(C, mv, de_la=KR0)); ver['martor_monede_vechi'] = {'TC': lin(m.net), 'B': lin(simuleaza(B, mv).net)}
    S = Fata('S'); are = set(B.M); ms = np.array([x in are for x in S.M]); ver['spot_cu_disparute'] = {'toate': lin(simuleaza(S, v, de_la=ZERO).net), 'numai_cu_perpetuu_azi': lin(simuleaza(S, dict(v, masca=ms), de_la=ZERO).net), 'numai_disparute_din_lista': lin(simuleaza(S, dict(v, masca=~ms), de_la=ZERO).net)}
    d, Det, Poz = simuleaza(K, v, de_la=KR0, detaliu=True); mb = {moneda(x): i for i, x in enumerate(B.S)}; z0 = B.zile.get_indexer(K.zile); RB = np.full_like(K.R, np.nan)
    for i, x in enumerate(K.M):
        if x in mb: RB[:, i] = np.where(B.viu[z0, mb[x]], B.R[z0, mb[x]], np.nan)
    pe = (Poz < 0) & np.isfinite(RB); ver['aceleasi_pozitii_Kraken_pe_preturi_Binance'] = {'short_pret_Kraken_pct_total': round(100 * float((Poz * K.R)[pe].sum()), 2), 'short_pret_Binance_pct_total': round(100 * float((Poz * np.nan_to_num(RB))[pe].sum()), 2), 'zile_moneda': int(pe.sum())}
    rau = {}
    for nm, F, de in (('B', B, None), ('KC', C, KR0)):
        d, Det, Poz = simuleaza(F, v, de_la=de, detaliu=True); X = pd.DataFrame(Det, index=F.zile, columns=F.S); tin = (Poz < 0).any(0); tot = 100 * X.sum()[tin]; w = 100 * X.rolling(7).sum(); n = 100 * d.net; mi = w.min().nsmallest(5)
        rau[nm] = {'monede_tinute': int(tin.sum()), 'monede_pe_plus_pct_numai_short': round(100 * float((tot > 0).mean()), 1), 'cele_mai_rele_monede_total_pct': tot.nsmallest(5).round(1).to_dict(), 'cele_mai_rele_7_zile_pe_o_moneda': {f'{c} {w[c].idxmin().date()}': round(float(x), 1) for c, x in mi.items()}, 'cos_zi_7z_30z_pct': [round(float(n.min()), 1), round(float(n.rolling(7).sum().min()), 1), round(float(n.rolling(30).sum().min()), 1)], 'pondere_maxima_pct': round(100 * float(-Poz.min()), 1)}
    ver['cel_mai_rau_caz'] = rau
    def soc(ori, zile):      # o monedă urcă de `ori` ori în `zile` zile, uniform; plafonul zilnic taie la 4% când trece de 6%
        p, L, u = .04, 0.0, ori ** (1 / zile)
        for _ in range(zile): L += p * (u - 1); p *= u; p = .04 if p > .06 else p
        return round(100 * L, 1)
    ver['soc_teoretic_pierdere_pct_din_capital'] = {'x10 intr-o zi': soc(10, 1), 'x10 in 7 zile': soc(10, 7), 'x5 in 7 zile': soc(5, 7), 'x3 intr-o zi': soc(3, 1)}
    cor = {}
    for f in sorted(os.listdir('/home/claude/orch/comun/fluxuri')):
        if f.endswith('.csv') and f != 'listari.csv':
            try:
                x = pd.read_csv('/home/claude/orch/comun/fluxuri/' + f, index_col=0, parse_dates=True)['net'][:DEV_PANA]; y = pd.concat([x, FL[ales]['TC'].net[:DEV_PANA]], axis=1, sort=True).dropna(); cor[f[:-4]] = round(float(y.corr().iloc[0, 1]), 3)
            except Exception as e: cor[f] = str(e)[:80]
    ver['corelatie_DEV_cu_sursele_existente'] = cor; out['verificari_varianta_aleasa'] = ver
    # cât de des ar arăta cel mai bun din 13 la fel de bine din pură întâmplare: variantele fără medie, reluate împreună pe blocuri de 20 de zile
    M = pd.concat({n: FL[n]['TC'].net for n in VAR}, axis=1).fillna(0.0)[pd.Timestamp('2019-10-01'):].to_numpy(); rg = np.random.default_rng(11); L = 20; T_ = len(M); X = M - M.mean(0); ts = lambda Y: Y.mean(0) / np.maximum(Y.std(0), 1e-12) * len(Y) ** .5; nb = T_ // L
    mx_ = np.array([ts(X[(rg.integers(0, T_ - L, nb)[:, None] + np.arange(L)[None]).ravel()]).max() for _ in range(2000)]); ver['intamplare'] = {'t_simplu_al_alesei': round(float(ts(M)[list(VAR).index(ales)]), 2), 'probabilitate_ca_maximul_din_13_sa_fie_cel_putin_atat': round(float((mx_ >= ts(M).max()).mean()), 3)}
    q = t(ales, 'TC'); out['prag_DEV'] = {'t>=2': bool(q['t'] >= 2), 'majoritatea_pe_plus': out['alegere']['pe_plus_TC'] > len(VAR) / 2, 'pe_plus_la_cost_x1_5': bool(out['variante'][ales]['TC']['cost_x1_5']['net_an_pct'] > 0), 'corelatie<0,6': all(abs(x) < .6 for x in cor.values() if isinstance(x, float))}
    try: out['curba_dupa_listare'] = json.load(open('/home/claude/orch/s_listari/lucru/curba.json'))
    except FileNotFoundError: pass
    json.dump(cur(out), open(AICI + 'rezultat.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(cur(ver), ensure_ascii=False, indent=0)); print(out['prag_DEV']); pd.to_pickle(FL, '/home/claude/orch/s_listari/lucru/fluxuri_dev.pkl')
