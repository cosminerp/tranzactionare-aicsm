"""Contul comun al surselor de profit. Ia automat ORICE flux din comun/fluxuri/, il cantareste dupa risc, masoara contul si robustetea lui.
Regula: livrare/protocol.json. Totul se masoara numai pana la 31.12.2024 (DEV); 2025-2026 nu se calculeaza si nu se afiseaza aici.
Ruleaza: greu python3 combina.py            -> rezultat.json (variantele, alegerea, corelatii, contributii, cu/fara, robustete)
         greu python3 combina.py --surse a,b,c   -> contul din exact aceste fluxuri, cu ponderarea aleasa
Contul de referinta e KRAKEN (contul real tranzactioneaza numai acolo); LUNG = aceleasi reguli pe Binance, pentru istoric si pentru alegerea ponderarii."""
import sys, os, json, glob, time, warnings; warnings.filterwarnings('ignore')
sys.path.insert(0, '/home/claude/orch/comun')
import numpy as np, pandas as pd
import comun as C
from comun import DEV_PANA
A = os.path.dirname(os.path.abspath(__file__)); L = os.path.join(A, '..', 'lucru', ''); FX = '/home/claude/orch/comun/fluxuri/'
FAMILII = {'trend_saptamanal': 'trend', 'trend_saptamanal_kraken': 'trend', 'trend_btc_eth': 'trend', 'model_A': 'model', 'model_A_kraken': 'model', 'model2': 'model', 'model2_binance_dev': 'model', 'vol_mica': 'model'}     # orice alt flux = familia lui
PARTI = {'finantare': .5}                                # partea de risc a familiei fata de o parte intreaga (hotararea coordonatorului pentru faza 2)
MARTORI = {'vol_mica'}                                   # nu intra in cont
GEMENI = {'trend_saptamanal': 'trend_saptamanal_kraken', 'model_A': 'model_A_kraken', 'model2_binance_dev': 'model2'}      # aceeasi regula pe Binance (istoric lung) si pe contractele Kraken de atunci: in cont intra una singura
KRAKEN_DE_LA = '2022-04-14'                              # prima zi cu ambele surse pe contracte Kraken
TINTA, L_VOL, L_COR, PODEA, ISTORIC, CAP_FAM = .12, 60, 180, .7, 90, .60
LEVIER, STOP_ZI, STOP_TOT, COST_MUT = 2.0, .03, .10, 10e-4     # limitele implicite din pariuai/config.py; costul mutarii ponderilor, pe latura
VOL_MIN, CAP_SURSA, ACTIVE_MIN = .03, 1.0, 30                   # plase de siguranta: o sursa adormita nu primeste pondere uriasa; o sursa tine cel mult 1x capitalul
AN = 365 ** .5


def familie(s): return FAMILII.get(s, s)


# ------------------------------------------------------------------ fluxurile
def incarca(nume=None):
    F = {}
    for f in sorted(glob.glob(FX + '*.csv')):
        k = os.path.basename(f)[:-4]
        if nume is not None and k not in nume: continue
        d = pd.read_csv(f, index_col=0, parse_dates=True); d = d[d.index < C.TAIERE]
        if 'net' not in d: continue
        if 'expunere' not in d: d['expunere'] = 1.0
        F[k] = _de_la_prima_zi(d)
    return F


def _de_la_prima_zi(d):
    nz = d.net.ne(0) & d.net.notna(); return d.loc[nz.idxmax():] if nz.any() else d


def matrice(F, surse, cost=1.0, net=None):
    """(zile, R net, E expunere): NaN inainte de prima zi; costul fluxului se poate inmulti"""
    i0, i1 = min(F[s].index[0] for s in surse), min(DEV_PANA, max(F[s].index[-1] for s in surse)); idx = pd.date_range(i0, i1); R, E = [], []
    for s in surse:
        d = F[s]; x = (d.net - (cost - 1) * d.cost) if net is None or s not in net else net[s]; x = x[d.index[0]:].reindex(idx); a = (idx >= d.index[0]) & (idx <= d.index[-1])
        R.append(np.where(a, x.fillna(0), np.nan)); E.append(d.expunere.reindex(idx).fillna(0).to_numpy())
    return idx, np.array(R).T, np.array(E).T


# ------------------------------------------------------------------ ponderile
def _erc(S):
    """contributii egale la risc (coordonate ciclice)"""
    n = len(S); x = 1 / np.sqrt(np.diag(S))
    for _ in range(200):
        v = x.copy()
        for i in range(n): b = S[i] @ x - S[i, i] * x[i]; x[i] = (-b + (b * b + 4 * S[i, i] / n) ** .5) / (2 * S[i, i])
        if np.abs(x - v).max() < 1e-10: break
    return x


def tinta_zilei(R, fam, d, fel, lung, tinta, dep=0):
    """multiplicatorii doriti pentru ziua d, numai din R[:d-dep]"""
    h = R[:d - dep]; n, k = R.shape; M = np.zeros(k); act = np.flatnonzero((np.isfinite(h).sum(0) >= ISTORIC) & ((np.nan_to_num(h) != 0).sum(0) >= ACTIVE_MIN) & np.isfinite(R[d]))
    if not len(act): return M
    H = h[:, act]; w = lung or len(H); U = H[-w:]; s_l = np.nanstd(H, 0, ddof=1); sg = np.maximum(np.nanstd(U, 0, ddof=1), PODEA * s_l); sg = np.maximum(sg, VOL_MIN / AN); fa = np.array(fam)[act]; H0, U0 = np.nan_to_num(H), np.nan_to_num(U)
    if fel == 'dolari': x = np.ones(len(act))
    elif fel == 'risc': x = 1 / sg
    elif fel == 'erc':
        c = np.atleast_2d(np.corrcoef(np.nan_to_num(H[-L_COR:]).T)); c = np.nan_to_num(c); c = .5 * c; np.fill_diagonal(c, 1); x = _erc(c * np.outer(sg, sg))
    elif fel in ('familii', 'familii_sharpe'):
        x = np.zeros(len(act))
        for f in dict.fromkeys(fa):
            j = np.flatnonzero(fa == f); y = 1 / sg[j]; v = max(np.std(U0[:, j] @ y, ddof=1), PODEA * np.std(H0[:, j] @ y, ddof=1), 1e-9); g = 1.
            if fel == 'familii_sharpe': a = len(H) / 365; q = H0[:, j] @ y; g = ((q.mean() / q.std() * AN) * a + .5 * 6) / (a + 6)
            x[j] = (y / v * max(g, 1e-6) if fel != 'familii' else y / v) * PARTI.get(f, 1.)
        if fel == 'familii_sharpe':
            g = {f: np.std(U0[:, fa == f] @ x[fa == f]) for f in dict.fromkeys(fa)}; m = np.mean(list(g.values()))
            for f in g: x[fa == f] *= np.clip(g[f] / m, .67, 1.5) / (g[f] / m)
    v = max(np.std(U0 @ x, ddof=1), PODEA * np.std(H0[np.isfinite(H).all(1)] @ x, ddof=1) if np.isfinite(H).all(1).sum() > 60 else 0, 1e-9); x = x * tinta / AN / v
    for f in dict.fromkeys(fa):                          # o familie poarta cel mult 60% din tinta
        j = fa == f; v = max(np.std(U0[:, j] @ x[j], ddof=1), PODEA * np.std(H0[:, j] @ x[j], ddof=1)); x[j] *= min(1, CAP_FAM * tinta / AN / max(v, 1e-9))
    M[act] = x; return M


def ponderi(idx, R, E, fam, fel='familii', lung=L_VOL, tinta=TINTA, dep=0):
    """multiplicatorii zilnici: joia, banda de 20%, jumatate din drum; expunere bruta cel mult LEVIER"""
    n, k = R.shape; M = np.zeros((n, k)); m = np.zeros(k); joi = (idx - pd.Timestamp('1970-01-01')).days % 7 == 0; Em = pd.DataFrame(E).rolling(60, min_periods=1).mean().shift(1).fillna(0).to_numpy()
    for d in range(1, n):
        m = np.where(np.isfinite(R[d]), m, 0.)
        if joi[d]:
            t = tinta_zilei(R, fam, d, fel, lung, tinta, dep); t = np.minimum(t, CAP_SURSA / np.maximum(Em[d], .02)); b = np.abs(t - m) > .2 * np.maximum(m, 1e-12); m = np.where(b, m + .5 * (t - m), m); g = (m * Em[d]).sum()
            if g > LEVIER: m = m * LEVIER / g
        M[d] = m
    return M


def sharpe_aleatorii(idx, R, E, fam, P, de, lung=L_VOL, tinta=TINTA):
    """Sharpe-ul pe DEV al contului cu parti de risc aleatorii pe familii (P: extrageri x familii); aceeasi regula ca `familii`, toate extragerile deodata, fara frana"""
    n, k = R.shape; fs = list(dict.fromkeys(fam)); fa = np.array(fam); nr = len(P); m = np.zeros((nr, k)); joi = (idx - pd.Timestamp('1970-01-01')).days % 7 == 0; Em = pd.DataFrame(E).rolling(60, min_periods=1).mean().shift(1).fillna(0).to_numpy(); R0 = np.nan_to_num(R); S = np.zeros((n, nr))
    for d in range(1, n):
        v = np.where(np.isfinite(R[d]), m, 0.); mut = np.abs(v - m) @ E[d]; m = v
        if joi[d]:
            h = R[:d]; act = (np.isfinite(h).sum(0) >= ISTORIC) & ((np.nan_to_num(h) != 0).sum(0) >= ACTIVE_MIN) & np.isfinite(R[d]); t = np.zeros((nr, k))
            if act.any():
                H = np.where(act, h, np.nan); U0, H0 = R0[max(0, d - lung):d] * act, R0[:d] * act; sg = np.maximum(np.maximum(np.nanstd(H[-lung:], 0, ddof=1), PODEA * np.nanstd(H, 0, ddof=1)), VOL_MIN / AN); X = np.zeros((k, len(fs)))
                for q, f in enumerate(fs):
                    j = (fa == f) & act
                    if j.any(): y = 1 / sg[j]; X[j, q] = y / max(np.std(U0[:, j] @ y, ddof=1), PODEA * np.std(H0[:, j] @ y, ddof=1), 1e-9)
                c1 = np.atleast_2d(np.cov((U0 @ X).T)); ok = np.isfinite(h[:, act]).all(1); c2 = np.atleast_2d(np.cov((H0[ok] @ X).T)) if ok.sum() > 60 else 0 * c1; s2 = lambda c: np.sqrt(np.maximum(np.einsum('ij,jk,ik->i', P, c, P), 0)); K = tinta / AN / np.maximum(np.maximum(s2(c1), PODEA * s2(c2)), 1e-9)
                vf = np.maximum(np.sqrt(np.diag(c1)), PODEA * np.std(H0 @ X, 0, ddof=1)); G = P * K[:, None]; G = G * np.minimum(1, CAP_FAM * tinta / AN / np.maximum(G * vf, 1e-12)); t = G @ X.T
            t = np.minimum(t, CAP_SURSA / np.maximum(Em[d], .02)); nou = np.where(np.abs(t - m) > .2 * np.maximum(m, 1e-12), m + .5 * (t - m), m); g = nou @ Em[d]; nou = nou * np.minimum(1, LEVIER / np.maximum(g, 1e-9))[:, None]; mut += np.abs(nou - m) @ E[d]; m = nou
        S[d] = m @ R0[d] - mut * COST_MUT
    x = S[(idx >= de) & (idx <= DEV_PANA)]; return x.mean(0) / x.std(0) * AN


def marime_frana(dd):
    """1 pana la 4%; 0,5 la 7% (ca preventive_scale din risk.py); 0,25 de la 10%"""
    return float(np.interp(dd, [0, .04, .07, .10], [1, 1, .5, .25]))


def cont(idx, R, E, M, frana=False, cost=1.0):
    """netul zilnic al contului pe 1 USD capital constant + marimea franei"""
    n, k = R.shape; R0 = np.nan_to_num(R); g = (M * R0).sum(1)
    if not frana:
        mut = (np.abs(np.diff(np.vstack([np.zeros(k), M]), axis=0)) * E).sum(1) * COST_MUT * cost; f = np.ones(n)
        net = g - mut; net = net - np.where(net <= -STOP_ZI, 2 * (M * E).sum(1) * COST_MUT * cost, 0); return pd.Series(net, idx), f
    net, f, eq, V = np.zeros(n), np.ones(n), 0., np.zeros(n + 1); pm = np.zeros(k)
    for d in range(n):
        f[d] = marime_frana(max(V[max(0, d - 364):d + 1].max() - eq, 0)); m = M[d] * f[d]; x = f[d] * g[d] - (np.abs(m - pm) * E[d]).sum() * COST_MUT * cost
        if x <= -STOP_ZI: x -= 2 * (m * E[d]).sum() * COST_MUT * cost
        net[d] = x; eq += x; V[d + 1] = eq; pm = m
    return pd.Series(net, idx), f


# ------------------------------------------------------------------ masuratori (numai DEV)
def start_cont(idx, M): return idx[np.flatnonzero(M.sum(1) > 0)[0]]


def masura(r, de=None):
    r = r[de:DEV_PANA] if de is not None else r[:DEV_PANA]; m = C.masoara(r); lu = r.resample('ME').sum(); reg = C.regim_luni(); e = pd.Series(lu.index.to_period('M'), lu.index).map(dict(zip(reg.index.to_period('M'), reg)))
    return {**m['dev_total'], 'perioade': {k: m[k] and {q: m[k][q] for q in ('net_an_pct', 'sharpe', 't', 'scadere_max_pct')} for k in ('pana_2020', '2021_2022', '2023_2024')}, 'ani': m['ani_net_pct'], 'regimuri': C.pe_regim(r), 'btc': C.fata_de_btc(r),
            'luni_plus_pct': round(100 * float((lu > 0).mean()), 1), 'luni_plus_pe_regim_pct': {k: round(100 * float((lu[e == k] > 0).mean()), 1) for k in ('urcare', 'coborare', 'lateral')}, 'cea_mai_rea_luna_pct': round(100 * float(lu.min()), 1)}


def compara(a, b):
    """diferenta zilnica a doua conturi aduse la aceeasi volatilitate: (Sharpe a - Sharpe b, t, in cate din 3 perioade e a mai bun)"""
    d = pd.concat([a, b], axis=1).dropna()[:DEV_PANA]; x = d.iloc[:, 0] / d.iloc[:, 0].std() - d.iloc[:, 1] / d.iloc[:, 1].std(); sh = lambda q: q.mean() / q.std() * AN
    p = [(d[u:v].iloc[:, 0], d[u:v].iloc[:, 1]) for u, v in (('2000', '2020'), ('2021', '2022'), ('2023', '2024'))]
    return {'dif_sharpe': round(float(sh(d.iloc[:, 0]) - sh(d.iloc[:, 1])), 3), 't': round(C.nw_t(x), 2), 'perioade_mai_bune': int(sum(sh(u) > sh(v) for u, v in p if len(u) > 30))}


_BL = {}
def _blocuri(m, nr, n, bloc, seed):
    k = (m, nr, n, bloc, seed)
    if k not in _BL: _BL[k] = (np.random.default_rng(seed).integers(0, m - bloc, (nr, n // bloc + 1))[:, :, None] + np.arange(bloc)).reshape(nr, -1)[:, :n]
    return _BL[k]


def sansa_stop(r, tinta_rel=1.0, medie=1.0, frana=False, ani=1, nr=2000, bloc=20, seed=20261224):
    """bootstrap pe blocuri de 20 de zile din seria FARA frana; frana se aplica pe fiecare drum. Sansa ca intr-un an scaderea fata de varf sa atinga stopul total, o zi de -3%, un an pe minus"""
    x = r.to_numpy() * tinta_rel; x = x - x.mean() * (1 - medie); n = int(365 * ani); y = x[_blocuri(len(x), nr, n, bloc, seed)]
    if frana:
        e, v = np.zeros(nr), np.zeros(nr); z = np.empty_like(y)
        for d in range(n): z[:, d] = y[:, d] * np.interp(v - e, [0, .4 * STOP_TOT, .7 * STOP_TOT, STOP_TOT], [1, 1, .5, .25]); e = e + z[:, d]; v = np.maximum(v, e)
        y = z
    c = np.cumsum(y, 1); dd = np.maximum.accumulate(np.maximum(c, 0), 1) - c
    return {'stop_total_pct': round(100 * float((dd.max(1) >= STOP_TOT).mean()), 1), 'o_zi_de_minus_3_pct': round(100 * float((y.min(1) <= -STOP_ZI).mean()), 1), 'an_pe_minus_pct': round(100 * float((c[:, -1] < 0).mean()), 1), 'net_mediu_pct': round(100 * float(c[:, -1].mean()), 1), 'scadere_mediana_pct': round(100 * float(np.median(dd.max(1))), 1)}


def tabel_stop(r12):
    """r12 = seria contului la tinta 12%, fara frana"""
    return {f'tinta {t}%, ' + ('cu frana' if f else 'fara frana'): {k: sansa_stop(r12, t / 12, m, f) for k, m in (('media_din_trecut', 1.), ('jumatate', .5), ('fara_avantaj', 0.))} for t in (6, 8, 10, 12, 15) for f in (False, True)}


def contributii(idx, R, M, surse, de):
    k = idx >= de; P = np.nan_to_num(R[k]) * M[k]; t = P.sum(1); v = t.var()
    return {s: {'risc_pct': round(100 * float(np.cov(P[:, i], t)[0, 1] / v), 1), 'profit_an_pct': round(36500 * float(P[:, i].mean()), 1), 'multiplicator_mediu': round(float(M[k][:, i].mean()), 2)} for i, s in enumerate(surse)}


VAR = {'P1_egal_dolari': ('dolari', 60, TINTA), 'P2_egal_risc_60': ('risc', 60, TINTA), 'P3_egal_risc_30': ('risc', 30, TINTA), 'P4_egal_risc_90': ('risc', 90, TINTA), 'P5_erc_micsorat': ('erc', 60, TINTA),
       'P6_familii': ('familii', 60, TINTA), 'P7_familii_sharpe_micsorat': ('familii_sharpe', 60, TINTA), 'P8_fara_tinta_de_volatilitate': ('risc', None, TINTA)}


# ------------------------------------------------------------------ pozitii compensate intre surse (numai sursele care au pozitiile salvate)
def incarca_poz(surse):
    Z = {s: np.load(L + f'poz_{s}.npz') for s in surse if os.path.exists(L + f'poz_{s}.npz')}
    if len(Z) < len(surse): return None
    idx = pd.DatetimeIndex(next(iter(Z.values()))['idx']); sim = sorted({x for z in Z.values() for x in z['sim']}); ix = {s: i for i, s in enumerate(sim)}; n, m = len(idx), len(sim); V = {}; r = np.zeros((n, m)); ct = np.full(m, np.nan)
    for s, z in Z.items():
        j = np.array([ix[x] for x in z['sim']]); W = np.zeros((n, m)); np.add.at(W.T, j, z['V'].T.astype(float)); V[s] = W
        for q, jj in enumerate(j): r[:, jj] = np.where(r[:, jj] == 0, z['r'][:, q], r[:, jj]); ct[jj] = z['ct'][q]
    vol = pd.DataFrame(np.where(r == 0, np.nan, r)).rolling(60, min_periods=20).std().shift(1).fillna(.05).to_numpy(); return idx, sim, V, r, ct, vol


def tinte_nete(poz, surse, idxM, M):
    idx, sim, V, r, ct, vol = poz; Mx = pd.DataFrame(M, idxM, surse).reindex(idx).fillna(0).to_numpy(); G = sum(V[s] * Mx[:, i:i + 1] for i, s in enumerate(surse)); plaf = .01 / (2 * np.maximum(vol, .005)); return G, np.clip(G, -plaf, plaf), plaf


def cont_pozitii(poz, G, banda=0., cost=1.0, frana=False, ordin_min=0.):
    """contul care tine numai pozitia neta pe piata; banda = fractie din cont fara tranzactii, mutare pana la marginea benzii; iesirile complete se fac imediat"""
    idx, sim, V, r, ct, vol = poz; n, m = G.shape; H = np.zeros(m); o = np.zeros((n, 5)); eq = 0.; vf = np.zeros(n + 1)
    for d in range(n):
        f = marime_frana(max(vf[max(0, d - 364):d + 1].max() - eq, 0)) if frana else 1.; t = G[d] * f; x = t - H
        tr = np.where(np.abs(x) > banda, x - np.sign(x) * banda, 0.) if banda else x
        if banda: tr = np.where(t == 0, -H, tr)
        if ordin_min: tr = np.where(np.abs(tr) >= ordin_min, tr, 0.)
        H = H + tr; c = (np.abs(tr) * ct).sum() * cost; fin = np.maximum(H, 0).sum() * .10 / 365; b = (H * r[d]).sum(); o[d] = b - c - fin, c, fin, np.abs(tr).sum(), np.abs(H).sum(); eq += o[d, 0]; vf[d + 1] = eq; H = H * (1 + r[d])
    return pd.DataFrame(o, idx, ['net', 'cost', 'fin', 'rotatie', 'brut'])


# ------------------------------------------------------------------ sursa noua: ponderea dupa Sharpe si corelatie
def tabel_sursa_noua(S0, F, sharpe=(.3, .5, .7, 1.0, 1.5), rho=(-.2, 0., .3, .6)):
    """S0 = Sharpe-ul contului de azi, F = numar de familii. Partea de risc optima (doua active), micsorata la jumatate spre partea egala 1/(F+1); Sharpe-ul contului cu ea si cu partea egala"""
    o = {}; e = 1 / (F + 1)
    for s in sharpe:
        for q in rho:
            a, b = max(s - q * S0, 0), max(S0 - q * s, 0); w = a / (a + b) if a + b > 0 else 0; w2 = min(.5 * w + .5 * e, CAP_FAM) if w > 0 else 0.; sh = lambda u: (u * s + (1 - u) * S0) / (u * u + (1 - u)**2 + 2 * u * (1 - u) * q) ** .5
            o[f'Sharpe {s} / corelatie {q}'] = {'parte_de_risc_pct': round(100 * w2), 'sharpe_cont': round(sh(w2), 2), 'sharpe_cont_cu_parte_egala': round(sh(e), 2), 'castig_sharpe': round(sh(w2) - S0, 2)}
    return o


# ------------------------------------------------------------------ raportul
def raport(F, surse, fel, lung, tinta, frana, aleatorii=0):
    fam = [familie(s) for s in surse]; idx, R, E = matrice(F, surse); M = ponderi(idx, R, E, fam, fel, lung, tinta); de = start_cont(idx, M); r, f = cont(idx, R, E, M, frana); o = {'surse': surse, 'de_la': str(de.date()), 'cont': masura(r, de)}; Rd = pd.DataFrame(R, idx, surse)[de:]
    o['expunere_bruta_medie'] = round(float((M * E).sum(1)[idx >= de].mean()), 2); o['frana_medie'] = round(float(f[idx >= de].mean()), 2); o['contributii'] = contributii(idx, R, M * f[:, None], surse, de)
    o['corelatii_zilnice'] = Rd.corr().round(2).to_dict(); w = Rd.resample('W-WED').sum(min_count=1); o['corelatii_saptamanale'] = w.corr().round(2).to_dict(); mm = Rd.resample('ME').sum(min_count=1); o['corelatii_lunare'] = mm.corr().round(2).to_dict()
    rau = r[de:].resample('ME').sum(); q = rau[rau <= rau.quantile(.2)].index; o['in_cele_mai_rele_20pct_luni'] = {s: round(100 * float((mm[s] * 1).reindex(q).mean()), 2) for s in surse}
    o['surse_singure'] = {s: {**{k: v for k, v in C.masoara(F[s].net)['dev_total'].items() if k in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct')}, 'regimuri': {k: v['net_an_pct'] for k, v in C.pe_regim(F[s].net).items()}, 'ani': C.masoara(F[s].net)['ani_net_pct']} for s in surse}
    o['avertismente'] = [f'{a} si {b}: corelatie saptamanala {w.corr().loc[a, b]:.2f}, familii diferite' for i, a in enumerate(surse) for b in surse[i + 1:] if familie(a) != familie(b) and w.corr().loc[a, b] > .6]
    o['cu_fara'] = {}
    for grup in list(dict.fromkeys(surse + fam)):
        ram = [s for s in surse if s != grup and familie(s) != grup]
        if not ram or len(ram) == len(surse) or any(set(v['ramase']) == set(ram) for v in o['cu_fara'].values()): continue
        i2, R2, E2 = matrice(F, ram); M2 = ponderi(i2, R2, E2, [familie(s) for s in ram], fel, lung, tinta); x, _ = cont(i2, R2, E2, M2, frana); d2 = max(de, start_cont(i2, M2)); m2 = masura(x, d2)
        o['cu_fara']['fara ' + grup] = {'ramase': ram, **{k: m2[k] for k in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct', 'luni_plus_pct')}, 'lateral_net_an_pct': m2['regimuri']['lateral']['net_an_pct'], 'fata_de_contul_intreg': compara(r[d2:], x[d2:])}
    # robustete
    b = {}; i3, R3, E3 = matrice(F, surse, cost=1.5); x, _ = cont(i3, R3, E3, ponderi(i3, R3, E3, fam, fel, lung, tinta), frana, 1.5); b['cost_x1_5'] = {k: masura(x, de)[k] for k in ('net_an_pct', 'sharpe', 't')}
    aj = L + 'serii_ajutatoare.csv'; N = pd.read_csv(aj, index_col=0, parse_dates=True) if os.path.exists(aj) else pd.DataFrame(); nt = {s: (F[s].net_intarziat if 'net_intarziat' in F[s] else N[s + '_intarziat']).fillna(0) for s in surse if s + '_intarziat' in N or 'net_intarziat' in F[s]}
    i4, R4, E4 = matrice(F, surse, net=nt); x, _ = cont(i4, R4, E4, ponderi(i4, R4, E4, fam, fel, lung, tinta, dep=1), frana); b['o_zi_intarziere'] = {**{k: masura(x, de)[k] for k in ('net_an_pct', 'sharpe', 't')}, 'surse_fara_serie_intarziata': [s for s in surse if s not in nt]}
    if aleatorii and len(set(fam)) > 1:
        g = np.random.default_rng(7); fs = list(dict.fromkeys(fam)); v = sharpe_aleatorii(idx, R, E, fam, g.dirichlet(np.ones(len(fs)), aleatorii), de, lung or L_VOL, tinta)
        r0, _ = cont(idx, R, E, M, False); s0 = C.masoara(r0[de:DEV_PANA])['dev_total']['sharpe']; b['ponderi_aleatorii'] = {'n': aleatorii, 'sharpe_p5_p50_p95': [round(float(q), 2) for q in np.quantile(v, [.05, .5, .95])], 'sharpe_ales_fara_frana': s0, 'ales_bate_pct': round(100 * float(np.mean(np.array(v) < s0)), 1), 'pe_plus_pct': round(100 * float(np.mean(np.array(v) > 0)), 1)}
    o['robustete'] = b; r0, _ = cont(idx, R, E, M, False); o['fara_frana'] = {k: masura(r0, de)[k] for k in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct')}; o['zile_sub_minus_3_pct'] = [str(x.date()) for x in r0[de:DEV_PANA].index[r0[de:DEV_PANA] <= -STOP_ZI]]; o['sansa_stop_un_an'] = tabel_stop(r0[de:DEV_PANA])
    return o, r, M, idx, R, E, de


def cont_surse(F, conturi='KRAKEN'):
    """sursele contului: tot ce e in folder, fara martori; din doi gemeni, cel de pe Kraken (KRAKEN = contul de referinta) sau cel de pe Binance (LUNG)"""
    afara = MARTORI | (set(GEMENI.values()) if conturi == 'LUNG' else {a for a, b in GEMENI.items() if b in F}); o = ['trend_saptamanal', 'trend_saptamanal_kraken', 'trend_btc_eth', 'model_A', 'model_A_kraken']
    return sorted((x for x in F if x not in afara), key=lambda x: (o.index(x) if x in o else 9, x))


def kraken(F):
    """fluxurile de pe Kraken, prelungite inapoi cu geamanul lor de pe Binance (inainte de 04.2022 nu existau contracte), ca volatilitatile si t-ul sa aiba istoric"""
    G = dict(F); aj = L + 'serii_ajutatoare.csv'; N = pd.read_csv(aj, index_col=0, parse_dates=True) if os.path.exists(aj) else pd.DataFrame()
    for a, k in GEMENI.items():
        if k not in F: continue
        x, y = [F[q].assign(net_intarziat=N[q + '_intarziat'].reindex(F[q].index) if q + '_intarziat' in N else F[q].net) for q in (a, k)]; y['net_asteptare'] = N[k + '_asteptare'].reindex(y.index) if k + '_asteptare' in N else y.net; x['net_asteptare'] = x.net; G[k] = pd.concat([x[:y.index[0] - pd.Timedelta(days=1)], y])
    return G


def poarta(F, s, baza):
    """conditiile din REGULI2 care se pot masura din flux, numai pe DEV; majoritatea variantelor si seiful le verifica omul in rezultat.json al temei"""
    d = F[s][:DEV_PANA]; m = C.masoara(d.net)['dev_total'] or {}; x = 36500 * float((d.net - .5 * d.cost).mean()); w = lambda a: float(pd.concat([d.net, F[a].net], axis=1).dropna()[:DEV_PANA].resample('W-WED').sum().corr().iloc[0, 1]); c = {a: round(w(a), 2) for a in baza if a != s and familie(a) != familie(s)}; a = max(c, key=c.get); ok = (m.get('t') or 0) >= 2 and x > 0 and c[a] < .6
    return {**{k: m.get(k) for k in ('zile', 'net_an_pct', 'sharpe', 't', 'scadere_max_pct')}, 'net_cost_x1_5': round(x, 1), 'familia': familie(s), 'cea_mai_mare_corelatie_cu_alta_familie': [a, c[a]], 'lateral_net_an_pct': C.pe_regim(d.net)['lateral']['net_an_pct'], 'trece_pe_DEV': bool(ok)}


def pozitii(surse, idx, M, de, benzi=False):
    """contul la nivel de pozitii pe piata: fiecare sursa separat, compensat, cu ordin minim; numai pana la 31.12.2024"""
    poz = incarca_poz(surse); de = max(pd.Timestamp(de), idx[0])
    if poz is None: return None, None
    i0 = poz[0]; G, Gp, plaf = tinte_nete(poz, surse, idx, M); Mx = pd.DataFrame(M, idx, surse).reindex(i0).fillna(0); a = lambda x: round(36500 * float(x[de:DEV_PANA].mean()), 2)
    v = lambda d: {**{k: masura(d.net, de)[k] for k in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct')}, 'cost_an_pct': a(d.cost), 'finantare_an_pct': a(d.fin), 'rotatie_pe_zi': round(float(d.rotatie[de:DEV_PANA].mean()), 3), 'expunere_bruta': round(float(d.brut[de:DEV_PANA].mean()), 2)}
    D = {'compensat, fara banda': cont_pozitii(poz, G), 'compensat, plafon pe piata': cont_pozitii(poz, Gp), 'adaugat dupa: ordin minim 10 USD': cont_pozitii(poz, Gp, ordin_min=.001), 'ordin minim 10 USD, cu frana': cont_pozitii(poz, Gp, ordin_min=.001, frana=True)}
    if benzi: D.update({'P11_banda_0_5': cont_pozitii(poz, Gp, .005), 'P12_banda_1_0': cont_pozitii(poz, Gp, .01)})
    o = {'separat, fiecare sursa cu contul ei': v(sum(cont_pozitii(poz, poz[2][x] * Mx[[x]].to_numpy()) for x in surse)), **{k: v(d) for k, d in D.items()}}; k0 = (i0 >= de) & (i0 <= DEV_PANA); o['pozitii_taiate_de_plafonul_pe_piata_pct'] = round(100 * float((np.abs(G[k0]) > plaf[k0])[G[k0] != 0].mean()), 2); return o, D


def main():
    t0 = time.time(); F = incarca(); S = cont_surse(F); BAZA = ['trend_saptamanal', 'trend_btc_eth', 'model_A']; fam = [familie(s) for s in BAZA]; rez = {'scris': time.strftime('%d.%m.%Y %H:%M UTC', time.gmtime()), 'masurat_pana_la': '31.12.2024 (DEV); seiful contului comun nu a fost deschis', 'variante': {}}
    idx, R, E = matrice(F, BAZA); ser = {}; MM = {}
    for k, (fel, lung, tinta) in VAR.items(): MM[k] = ponderi(idx, R, E, fam, fel, lung, tinta)
    de = max(start_cont(idx, m) for m in MM.values())
    for k, m in MM.items(): x, _ = cont(idx, R, E, m); ser[k] = x[de:]; rez['variante'][k] = masura(x, de)
    # alegerea ponderarii, dupa protocol (pe LUNG)
    sh = {k: v['sharpe'] for k, v in rez['variante'].items()}; ales = 'P6_familii' if sh['P6_familii'] >= sh['P2_egal_risc_60'] - .05 else 'P2_egal_risc_60'; cmpv = {}
    for k in ('P3_egal_risc_30', 'P4_egal_risc_90', 'P5_erc_micsorat', 'P7_familii_sharpe_micsorat', 'P8_fara_tinta_de_volatilitate', 'P1_egal_dolari', 'P2_egal_risc_60'): cmpv[k + ' fata de ' + ales] = compara(ser[k], ser[ales])
    tr = [(v['t'], k.split(' ')[0]) for k, v in cmpv.items() if v['dif_sharpe'] >= .10 and v['t'] >= 2 and v['perioade_mai_bune'] >= 2 and not k.startswith(('P1', 'P2'))]; ales = max(tr)[1] if tr else ales; fel, lung, _ = VAR[ales]
    # frana si tinta
    x9, f9 = cont(idx, R, E, MM[ales], True); M15 = ponderi(idx, R, E, fam, fel, lung, .15); x10, f10 = cont(idx, R, E, M15, True); rez['variante']['P9_frana_12'], rez['variante']['P10_frana_15'] = masura(x9, de), masura(x10, de); a, b = rez['variante'][ales], rez['variante']['P9_frana_12']
    fr = b['scadere_max_pct'] <= .85 * a['scadere_max_pct'] and b['sharpe'] >= a['sharpe'] - .10; st = tabel_stop(ser[ales][:DEV_PANA]); trec = lambda z: max([t for t in (6, 8, 10, 12, 15) if z[f'tinta {t}%, ' + ('cu frana' if fr else 'fara frana')]['media_din_trecut']['stop_total_pct'] < 10], default=None)
    # banda, la nivel de pozitii compensate
    pz, D = pozitii(BAZA, idx, MM[ales], de, True); b0 = pz['compensat, plafon pe piata']; rez['variante']['P11_banda_0_5'], rez['variante']['P12_banda_1_0'] = masura(D['P11_banda_0_5'].net, de), masura(D['P12_banda_1_0'].net, de); ok = [k for k in ('P11_banda_0_5', 'P12_banda_1_0') if pz[k]['rotatie_pe_zi'] <= .8 * b0['rotatie_pe_zi'] and pz[k]['sharpe'] >= b0['sharpe']]
    rez['alegere'] = {'ponderare': ales, 'comparatii': cmpv, 'frana_se_ia': bool(fr), 'banda': ok[-1] if ok else 'fara banda', 'tinta_maxima_cu_sansa_stop_sub_10_pct (LUNG)': trec(st), 'sansa_stop_un_an (LUNG)': st, 'pozitii (LUNG)': pz}
    # contul LUNG (dovada regulilor) si contul KRAKEN (de referinta: numai contracte Kraken din 04.2022)
    rez['cont_LUNG'], r, *_ = raport(F, BAZA, fel, lung, TINTA, fr, 1000); FK = kraken(F); KB = ['trend_saptamanal_kraken', 'trend_btc_eth', 'model_A_kraken']; rez['cont_KRAKEN'], rk, MK, iK, *_ = raport(FK, KB, fel, lung, TINTA, fr, 1000); w0, w1 = KRAKEN_DE_LA, DEV_PANA
    rez['alegere']['tinta_maxima_cu_sansa_stop_sub_10_pct (KRAKEN)'] = trec(rez['cont_KRAKEN']['sansa_stop_un_an']); FA = {k: d.assign(net=d.net_asteptare) if 'net_asteptare' in d else d for k, d in FK.items()}; i2, R2, E2 = matrice(FA, KB); ra, _ = cont(i2, R2, E2, ponderi(i2, R2, E2, [familie(s) for s in KB], fel, lung), fr)
    d_ = lambda x: (lambda c: str((np.maximum(c.cummax(), 0) - c).idxmax().date()))(x[:DEV_PANA].cumsum()); t10 = {}
    for et, (FF, SS) in {'LUNG': (F, BAZA), 'KRAKEN': (FK, KB)}.items():
        i3, R3, E3 = matrice(FF, SS)
        for t in (.08, .10, .12): x, _ = cont(i3, R3, E3, ponderi(i3, R3, E3, [familie(s) for s in SS], fel, lung, t), fr); t10[f'{et}, tinta {t * 100:.0f}% cu frana'] = {**{q: masura(x, start_cont(i3, MK if et == 'KRAKEN' else MM[ales]))[q] for q in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct', 'ani', 'regimuri', 'luni_plus_pct')}, 'fundul_scaderii_maxime': d_(x)}
    rez['adaugat dupa: tinte mai mici, istoricul real'] = t10; rez['cont_KRAKEN_tinta_10 (recomandat)'], r10, *_ = raport(FK, KB, fel, lung, .10, fr)
    rez['numai_contracte_Kraken (14.04.2022-31.12.2024)'] = {k: {**{q: masura(x[w0:w1])[q] for q in ('net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct', 'ani', 'luni_plus_pct')}, 'regimuri': {a: (b['net_an_pct'], b['t']) for a, b in C.pe_regim(x[w0:w1]).items()}} for k, x in (('contul KRAKEN, tinta 12%', rk), ('contul KRAKEN, tinta 12%, cu ordine care asteapta', ra), ('contul KRAKEN, tinta 10% (recomandat)', r10), ('contul LUNG (Binance), tinta 12%, aceleasi zile', r))}
    rez['pozitii (KRAKEN, din 14.04.2022)'], _ = pozitii(KB, iK, MK, w0); noi = [s for s in S if s not in KB]
    rez['poarta_de_intrare'] = {s: poarta(FK, s, KB + noi) for s in KB + noi}
    if noi:
        trec_ = [s for s in noi if rez['poarta_de_intrare'][s]['trece_pe_DEV']]; rez['surse_noi'] = {'toate': noi, 'trec_pe_DEV': trec_}; rez['cont_KRAKEN_cu_toate_sursele_noi'], *_ = raport(FK, KB + noi, fel, lung, TINTA, fr, 1000)
        if trec_ and trec_ != noi: rez['cont_KRAKEN_cu_sursele_noi_care_trec'], *_ = raport(FK, KB + trec_, fel, lung, TINTA, fr, 1000)
    s0 = t10['KRAKEN, tinta 10% cu frana']['sharpe']; rez['sursa_noua'] = {'Sharpe_cont_KRAKEN (tinta 10%)': s0, 'familii_azi': len(set(fam)), 'tabel': tabel_sursa_noua(s0, len(set(fam)))}
    json.dump(rez, open(os.path.join(A, 'rezultat.json'), 'w'), indent=1, ensure_ascii=False, default=float); pd.DataFrame({'lung': r, 'kraken': rk, 'kraken_10': r10}).to_csv(L + 'conturi.csv'); print('gata', round(time.time() - t0), 's'); return rez


if __name__ == '__main__':
    if '--surse' in sys.argv:
        s = sys.argv[sys.argv.index('--surse') + 1].split(','); a = json.load(open(os.path.join(A, 'rezultat.json')))['alegere']; fel, lung, _ = VAR[a['ponderare']]; o, *_ = raport(kraken(incarca()), s, fel, lung, TINTA, a['frana_se_ia'], 1000); print(json.dumps(o, indent=1, ensure_ascii=False, default=float))
    else: main()
