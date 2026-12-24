"""MODEL2 pe doua burse: Kraken singur fata de uniunea Kraken + OKX EU. Protocol: livrare/doua_burse_protocol.json. Scorul si portofoliul sunt cele livrate."""
import sys; sys.path.insert(0, '/home/claude/orch/s_model2/cod')
from final import *
import warnings; warnings.filterwarnings('ignore'); np.seterr(all='ignore')
M = Lume('v4', CH); SC = scoruri(M, ('ARB_7', 'LIN_S')); B = np.load(L + 'burse_pret.npz'); z0 = int(B['z0']); zi = pd.DatetimeIndex(B['zi']); m = len(zi); N = M.N; C = json.load(open(L + 'burse_cost.json')); cor = C['corectie']; H = float(7.)
nm = np.array([a.split('#')[0].split('~')[0] for a in M.activ]); viu = np.isfinite(M.v60[-30:]).any(0); IB, IE = list(M.activ).index('BTC'), list(M.activ).index('ETH')
W = lambda x: x[z0:z0 + m]                                                                      # fereastra 2026
ff = lambda p: pd.DataFrame(p).ffill().to_numpy()
def castig(p): f = ff(p); r = np.full(f.shape, np.nan); r[:-1] = f[1:] / f[:-1] - 1; return r
RKx, ROx = castig(B['PK']), castig(B['PO']); BKx, BOx = B['BK'] > 0, B['BO'] > 0; exK = np.isfinite(W(M.RK)); exO = np.isfinite(B['PO']) | (pd.DataFrame(B['PO']).ffill().notna().to_numpy())
spO = np.array([C['okx'][a]['ef'] * cor if (a in C['okx'] and viu[j]) else np.nan for j, a in enumerate(nm)]); med = np.array([(C['kraken'].get(a) or {}).get('mediana3l') or np.nan for a in nm], float); ult = W(M.spb['kraken'])[-1]; spKs = np.where(np.isfinite(med), med, ult)
cK, cO = 6 + W(M.spb['kraken']) / 2, np.broadcast_to(6 + np.clip(spO, 0, 400) / 2, (m, N)); prefO = (6 + spO / 2) < (6 + spKs / 2) - .5
fK = np.where(np.isfinite(W(M.fkz)), W(M.fkz), W(M.fb)); FO = B['FO'].copy(); FO[zi <= pd.Timestamp('2026-09-22')] = np.nan; fO = np.where(np.isfinite(FO), FO, W(M.fb))
def eligO(varsta=30, plin=20): o = pd.DataFrame(B['OK']).fillna(0).cumsum().to_numpy(); v = pd.DataFrame(np.nan_to_num(B['VO'])); return W(M.E) & (o >= varsta) & (B['OK'] > 0) & ((v > 0).rolling(30, min_periods=1).sum().to_numpy() >= plin), pd.DataFrame(B['VO']).rolling(30, min_periods=min(20, varsta)).median().to_numpy()
eK, vK = W(M.kr), W(M.kvm)
def rang(x): return Lume.rang(np.where(np.isfinite(x), x, np.nan))
e5 = np.clip(rezidual_zi(M.R, M.vol, M.b1, M.b2, M.gama, IB, IE), -5, 5)
def ruleaza(venO, uni, vol, top=100, cK=cK, cO=cO, RK=RKx, RO=ROx, bl=True, d_end=m - 2, fel='imediat', masca=None):
    """venO[d,i] = True daca moneda se tranzactioneaza la OKX in ziua deciziei d; uni = eligibila pe bursa ei; vol = volumul bursei ei. Intoarce tabelul zilnic si ponderile, plus castigul pe burse."""
    r = np.nan_to_num(rang(np.where(uni, vol, np.nan)), nan=1e9); U, UX = r <= top, r <= 1.3 * top; w = np.zeros(N); pv = np.zeros(N, bool); O = np.zeros((m, 14)); WW = np.zeros((m, N), np.float32); VV = np.zeros((m, N), bool); V60, b1, bm, b2 = (W(x) for x in (M.vol, M.b1, M.bm, M.b2))
    for d in range(0, d_end):
        t = d + 1; vo = venO[d]; ex = np.where(vo, exO[t] & np.isfinite(RO[t]), exK[t] & np.isfinite(RK[t])); i = np.flatnonzero(UX[d]); wn = np.zeros(N); c = np.where(vo, cO[d], cK[d]) / 1e4; cv = np.where(pv, cO[d], cK[d]) / 1e4
        if masca is not None: i = i[masca[d, i]]
        s = np.stack([x[z0 + d, i] for x in SC]).astype(float); ok = np.isfinite(s.sum(0)); i, s = i[ok], s[:, ok]
        if len(i) >= 20:
            z = np.full(N, np.nan); z[i] = standard(amesteca(s[0], s[1])); inc = np.zeros(N); inc[i] = factor_rezidual(e5, i, z0 + d, M.vol); u = np.flatnonzero(np.isfinite(z) & (U[d] | (UX[d] & (w != 0))) & ex)
            if len(u) >= 20: v = V60[d, u].astype(float); wt, k = pondere_tinta(standard(z[u]), v, conditii(b1[d, u], bm[d, u], b2[d, u], inc[u])); wn[u] = pas(wt, k, np.where(pv[u] == vo[u], w[u], 0) if False else w[u], c[u], v, H)
        mut = (pv != vo) & (w != 0)                                                                # moneda si-a schimbat bursa: se inchide pe cea veche, se deschide pe cea noua
        if bl:                                                                                     # fara volum in ziua aceea nu se poate tranzactiona
            liber = np.where(vo, BOx[t], BKx[t]) & (~mut | np.where(pv, BOx[t], BKx[t])); stai = ~liber & np.where(pv, exO[t], exK[t]); vo = np.where(stai & (w != 0), pv, vo); wn = np.where(stai, w, wn); mut &= ~stai
        ct = np.where(mut, np.abs(w) * cv + np.abs(wn) * c, np.abs(wn - w) * np.where(vo, cO[d], cK[d]) / 1e4); ct = np.where(np.isfinite(ct), ct, np.abs(wn - w) * 25e-4); R = np.nan_to_num(np.where(vo, RO[t], RK[t])); p = wn * R; f = -np.nan_to_num(np.where(vo, fO[t], fK[t])) * wn
        O[t] = p.sum(), ct.sum(), f.sum(), np.abs(np.where(mut, np.abs(w) + np.abs(wn), wn - w)).sum(), np.abs(wn).sum(), (wn != 0).sum(), (vo & (wn != 0)).sum(), np.abs(wn[vo]).sum(), (p - ct + f)[vo].sum(), (p - ct + f)[~vo].sum(), wn[vo].sum(), (wn * np.nan_to_num(b1[d]))[vo].sum(), ct[vo].sum(), (np.abs(wn - w) > 1e-9).sum(); WW[t], VV[t] = wn, vo; w = np.where(np.where(vo, exO[t], exK[t]), wn * (1 + R), 0.); pv = np.where(w != 0, vo, venO[t] if t < m else vo)
    q = pd.DataFrame(O, zi, ['brut', 'cost', 'fin', 'rotatie', 'expunere', 'piete', 'piete_O', 'exp_O', 'net_O', 'net_K', 'net_usd_O', 'beta_O', 'cost_O', 'ordine']); q['net'] = q.brut - q.cost + q.fin; return q.iloc[1:d_end + 1], WW, VV
def fisa2(q, a, b='2026-12-22'):
    x = q.loc[a:b]; A = lambda y: round(36500 * float(y.mean()), 1); r = x.net; return {'zile': len(x), 'net': A(r), 'sharpe': round(float(r.mean() / r.std() * 365 ** .5), 2), 'vol': round(100 * float(r.std()) * 365 ** .5, 1), 'brut': A(x.brut), 'cost': A(x.cost), 'fin': A(x.fin), 'rotatie': round(100 * float(x.rotatie.mean()), 1), 'expunere': round(float(x.expunere.mean()), 2), 'piete': round(float(x.piete.mean())), 'piete_OKX': round(float(x.piete_O.mean())), 'exp_OKX': round(float(x.exp_O.mean()), 2), 'net_din_OKX': A(x.net_O), 'net_din_Kraken': A(x.net_K), 'ordine': round(float(x.ordine.mean()))}
def dif(q, k, a, b='2026-12-22'): e = (q.net - k.net).loc[a:b]; se = nw_t(e); s = 36500 * float(e.mean()); return {'diferenta': round(s, 1), 't': round(se, 2), 'cea_mai_mica_dovedibila': round(abs(2 * s / se), 1) if se else None, 'corelatie': round(float(np.corrcoef(q.net.loc[a:b], k.net.loc[a:b])[0, 1]), 2)}
if __name__ == '__main__':
    # sanatate: Kraken singur la deschiderea zilei, fara blocaj = fluxul livrat (dupa ce se sting pozitiile de pornire)
    nu = np.zeros((m, N), bool); k0, _, _ = ruleaza(nu, eK, vK, RK=W(M.RK), bl=False); f0 = pd.read_csv(L + 'flux_kraken_tot.csv', index_col=0, parse_dates=True).net; j = pd.concat([k0.net, f0], axis=1).loc['2026-03-01':'2026-12-22']; print('motorul nou fata de fluxul livrat, din martie: corelatie', round(float(j.corr().iloc[0, 1]), 5), 'net', round(36500 * j.iloc[:, 0].mean(), 2), round(36500 * j.iloc[:, 1].mean(), 2), flush=True)
    eO, vO = eligO(); n_O = eO.sum(1); a = zi[np.flatnonzero(n_O >= 20)[0] + 1]; print('eligibile la OKX pe luni', {str(x)[:7]: int(y) for x, y in pd.Series(n_O, zi).resample('MS').max().items() if y}, '| fereastra incepe la', a.date(), '| OKX preferat dupa cost la', [nm[i] for i in np.flatnonzero(prefO)])
    k = pd.DataFrame({'o': FO[np.isfinite(FO)], 'b': W(M.fb)[np.isfinite(FO)]}).dropna(); print('finantare OKX fata de Binance pe zile comune: corelatie', round(float(k.corr().iloc[0, 1]), 2), 'rang', round(float(k.corr('spearman').iloc[0, 1]), 2), 'medii %/an', round(36500 * k.o.mean(), 1), round(36500 * k.b.mean(), 1), len(k))
    R = {'fereastra': str(a.date()), 'okx_eligibile_pe_luni': {str(x)[:7]: int(y) for x, y in pd.Series(n_O, zi).resample('MS').max().items()}}; X = {}
    def pune(nume, eO, vO, uK, top, masca=None):
        vn = eO & (prefO[None] | ~uK); un = np.where(vn, eO, uK); X[nume] = ruleaza(vn, un, np.where(vn, vO, vK), top, masca=masca); return vn, un
    X['K100'] = ruleaza(nu, eK, vK); rk = np.nan_to_num(rang(np.where(eK, vK, np.nan)), nan=1e9); vn = eO & prefO[None] & eK; X['K100c'] = ruleaza(vn, eK, vK)
    for t in (100, 150, 200): v1, u1 = pune(f'U{t}', eO, vO, eK, t); print('gata', t, flush=True)
    X['O100'] = ruleaza(np.ones((m, N), bool), eO, vO); X['K150'] = ruleaza(nu, eK, vK, 150); e7, v7 = eligO(7, 5); pune('U100 (7 zile)', e7, v7, eK, 100); pune('U150 (7 zile)', e7, v7, eK, 150)
    for k_, (q, _, _) in X.items(): R[k_] = {'principala': fisa2(q, a), 'fata_de_K100': dif(q, X['K100'][0], a) if k_ != 'K100' else None, 'din_22_09_finantare_reala': {**fisa2(q, '2026-09-23'), **({'fata_de_K100': dif(q, X['K100'][0], '2026-09-23')} if k_ != 'K100' else {})}}; f = R[k_]['principala']; print(f"{k_:14s} net {f['net']:6.1f} Sh {f['sharpe']:5.2f} vol {f['vol']:4.1f} brut {f['brut']:6.1f} cost {f['cost']:5.1f} fin {f['fin']:5.1f} rot {f['rotatie']:4.1f} exp {f['expunere']} piete {f['piete']} (OKX {f['piete_OKX']}, exp {f['exp_OKX']}, net {f['net_din_OKX']}) | {R[k_]['fata_de_K100']} | din 23.09: net {R[k_]['din_22_09_finantare_reala']['net']}", flush=True)
    json.dump(R, open(L + 'doua_burse.json', 'w'), ensure_ascii=False, indent=1, default=float); pd.to_pickle({k_: (q, w.astype(np.float32), v) for k_, (q, w, v) in X.items()}, L + 'doua_burse.pkl')
