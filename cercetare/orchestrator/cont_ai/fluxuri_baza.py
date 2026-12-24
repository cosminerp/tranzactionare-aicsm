"""Fluxurile de baza ale contului comun, din reguli deja inghetate: trend_saptamanal, trend_btc_eth, model_A, vol_mica (Binance) si trend_saptamanal_kraken, model_A_kraken (contractele Kraken de atunci).
Costuri Kraken reale (cost_latura), finantare 10% pe an platita de LONG. Scrie fluxurile cu flux() si pozitiile zilnice (pentru compensare) in lucru/.
Fluxurile *_kraken folosesc numai contractele care existau atunci pe Kraken, cu cele scoase intre timp. Ordinea: fluxuri_baza.py -> combina.py -> ce_lipseste.py"""
import sys, json, time, warnings; warnings.filterwarnings('ignore')
sys.path[:0] = ['/home/claude/orch/comun', '/home/claude/orch/s_manager/copie', '/home/claude/orch/antrenare/livrare', '/home/claude/orch/strategii/livrare']
import numpy as np, pandas as pd
import comun as C
from comun import spot_zilnic, kraken_zilnic, cost_latura, flux, moneda, DEV_PANA
from pariuai.directia_lenta import tinte, STAB                      # regula inghetata, neschimbata
from date_binance import STAB_PLUS, IMPACHETATE, LEVIER, FACTOR     # numai listele si factorii de redenominare
L = '/home/claude/orch/s_manager/lucru/'; FX = '/home/claude/orch/comun/fluxuri/'; ZI = 86400; FIN = .10
sys.path.insert(0, '/home/claude/orch/s_finantare/livrare')
from cost_tinere import finantare_an_pct, _mt, _TR as _TRF           # % pe an platit de LONG, masurat pe Kraken 17.12.2025-23.12.2026
REALA = '--finantare-veche' not in sys.argv


FINZI = pd.read_csv('/home/claude/orch/date/finantare_zilnica_kraken.csv.gz', index_col=0, parse_dates=True)     # zi x contract, fractie platita de LONG; reala din 17.12.2025, estimata inainte (FINANTARE)
_FM = {moneda(x): x for x in FINZI.columns}


def fin_matrice(simboluri, volum, idx):
    """zi x simbol: fractia pe zi platita de LONG (negativ = plateste SHORT). Din 23.03.2022: finantarea zilnica a contractului Kraken al monedei; in rest: cost_tinere (contractul de azi sau treapta dupa rangul volumului de atunci)"""
    pf = [x if x.startswith('PF_') else C._DUPA.get(moneda(x)) for x in simboluri]; cun = np.array([finantare_an_pct(x) if x in C._C else np.nan for x in pf]); r = (-np.nan_to_num(volum, nan=-1)).argsort(1).argsort(1) + 1
    tr = np.array([t[0] for t in _TRF]); val = np.array([_mt[t[1]] for t in _TRF]); F = np.where(np.isfinite(cun), cun, val[np.searchsorted(tr, r)]) / 100 / 365; Z = FINZI.reindex(idx); z = np.full(F.shape, np.nan)
    for j, x in enumerate(simboluri):
        k = x if x in Z.columns else _FM.get(moneda(x))
        if k: z[:, j] = Z[k].to_numpy(float)
    return np.where(np.isfinite(z), z, F)


def fin_plata(V, FM):
    """finantarea incasata (+) sau platita (-) pe zi"""
    return -(V * FM).sum(1) if REALA else -np.maximum(V, 0).sum(1) * FIN / 365


def cost_vector(simboluri):
    """cost pe latura (fractie) pentru simbolurile cunoscute pe Kraken, NaN pentru celelalte (se pun dupa rang)"""
    return np.array([cost_latura(s) * 1e-4 if C._DUPA.get(moneda(s)) else np.nan for s in simboluri])


def cost_matrice(simboluri, volum):
    """zi x simbol; pentru monedele fara contract pe Kraken costul vine din rangul volumului de atunci"""
    cv = cost_vector(simboluri); r = (-np.nan_to_num(volum, nan=-1)).argsort(1).argsort(1) + 1
    tr = np.array([t[0] for t in C._TREPTE]); ct = np.array([(6 + t[1] / 2) * 1e-4 for t in C._TREPTE]); m = ct[np.searchsorted(tr, r)]
    return np.where(np.isfinite(cv), cv, m)


# ---------------------------------------------------------------- 1. Binance spot, curatat ca in studiul STRATEGII
class Spot:
    def __init__(s):
        X = spot_zilnic(); idx = X['c'].index; n = len(idx); s.idx = idx; s.z0 = (idx[0] - pd.Timestamp('1970-01-01')).days
        A = {k: X[k].to_numpy(float) for k in ('o', 'h', 'l', 'c', 'vol_usd')}; scoase = set(STAB) | STAB_PLUS | IMPACHETATE | LEVIER; nume, sim, P = [], [], {k: [] for k in A}
        for j, sy in enumerate(X['c'].columns):
            b = sy[:-4]
            if b in scoase: continue
            ok = np.flatnonzero(np.isfinite(A['c'][:, j]) & (A['vol_usd'][:, j] > 0))
            if not len(ok) or (b.endswith('B') and idx[ok[0]] >= pd.Timestamp('2026-06-01')): continue
            o, c = A['o'][:, j].copy(), A['c'][:, j].copy(); g = np.diff(ok); rup = set(np.flatnonzero(g > 7) + 1); f = FACTOR.get(b); mul = np.ones(n)
            if f:
                k = [i + 1 for i in np.flatnonzero(g > 1) if .5 < o[ok[i + 1]] / c[ok[i]] / f < 2]; assert len(k) == 1, (b, k); mul[:ok[k[0]]] = f; rup.discard(k[0])
            t = sorted(rup | {0}) + [len(ok)]
            for q in range(len(t) - 1):
                r = ok[t[q]:t[q + 1]]; nume.append(b if q == 0 else f'{b}#{q + 1}'); sim.append(sy)
                for kk in A: x = np.full(n, np.nan); x[r] = A[kk][r, j] * (mul[r] if kk != 'vol_usd' else 1); P[kk].append(x)
        s.nume, s.sim = nume, sim; s.o, s.c, s.v = (np.array(P[k]).T for k in ('o', 'c', 'vol_usd')); s.n, s.m = s.c.shape; s.bara = np.isfinite(s.c)
        cf = pd.DataFrame(s.c).ffill().to_numpy(); s.P = np.full((n + 1, s.m), np.nan); s.P[:-1] = np.where(s.bara, s.o, np.vstack([np.full(s.m, np.nan), cf[:-1]])); s.P[-1] = cf[-1]
        s.ultima = np.array([np.flatnonzero(s.bara[:, k])[-1] for k in range(s.m)]); s.r = np.nan_to_num(s.P[1:] / s.P[:-1] - 1); s.zile = np.arange(s.z0, s.z0 + n); s.viu = np.arange(n)[:, None] <= s.ultima[None, :]

    def saptamani(s):
        w = s.zile // 7; pl = {int(k) for k in np.unique(w) if k * 7 >= s.z0 and k * 7 + 6 <= s.zile[-1]}; D = {}
        for k in range(s.m):
            b = {}
            for i in np.flatnonzero(s.bara[:, k]):
                q = int(w[i])
                if q in pl: x = b.get(q); b[q] = (float(s.c[i, k]), (x[1] if x else 0.) + float(s.v[i, k]))
            D[s.nume[k]] = {q * 7 * ZI: x for q, x in b.items()}
        return D, sorted(q * 7 * ZI for q in pl)


def motor(S, tinta, joi, CT, FM):
    """tinta[d]: ponderea dorita la deschiderea zilei d; se tranzactioneaza joia, numai unde exista bara; la disparitie se iese la ultima inchidere"""
    V = np.zeros((S.n, S.m), np.float32); TR = np.zeros_like(V); v = np.zeros(S.m)
    for d in range(S.n):
        nou = np.where(S.bara[d], tinta[d], v) if joi[d] else v; nou = np.where(S.viu[d], nou, 0.); TR[d] = nou - v; V[d] = nou; v = nou * (1 + S.r[d])
    return V, TR, (V * S.r).sum(1), (np.abs(TR) * CT).sum(1), fin_plata(V, FM)


def scrie(nume, idx, b, c, f, e, de):
    k = idx >= pd.Timestamp(de); x = pd.Series(b, idx)[k]; d = flux(FX + nume + '.csv', x, pd.Series(c, idx)[k], pd.Series(f, idx)[k], pd.Series(e, idx)[k]); return d


def trenduri():
    S = Spot(); D, T = S.saptamani(); ix = {s: i for i, s in enumerate(S.nume)}; tg = np.zeros((S.n, S.m)); tb = np.zeros_like(tg); volr = np.full((S.n, S.m), np.nan); prim = None
    C_ = np.full((len(T), S.m), np.nan)
    for i, t in enumerate(T):
        a = t // ZI + 7 - S.z0; x = tinte(D, t)
        if a >= S.n: continue
        if x and prim is None: prim = a
        for k, (s, q) in enumerate(x.items()): tg[a:a + 7, ix[s]] = q['pondere']; volr[a:a + 7, ix[s]] = 1e9 - k
        for s, j in ix.items():
            if t in D[s]: C_[i, j] = D[s][t][0]
    R = np.full_like(C_, np.nan); R[1:] = C_[1:] / C_[:-1] - 1
    for s in ('BTC', 'ETH'):
        j = ix[s]
        for i in range(25, len(T)):
            a = T[i] // ZI + 7 - S.z0; y = R[i - 11:i + 1, j]; y = y[np.isfinite(y)]
            if np.isfinite(C_[i - 25:i + 1, j]).all() and len(y) >= 10 and a < S.n: tb[a:a + 7, j] = np.mean([np.sign(C_[i, j] / C_[i - k, j] - 1) for k in (2, 4, 8, 16)]) * min(1, .10 / y.std()) / 2
    joi = (S.zile % 7 == 0); CT = cost_matrice(S.sim, np.where(np.isfinite(volr), volr, 0)); FM = fin_matrice(S.sim, np.nan_to_num(S.v), S.idx); out = {}
    for nume, t in (('trend_saptamanal', tg), ('trend_btc_eth', tb)):
        V, TR, b, c, f = motor(S, t, joi, CT, FM); de = S.idx[np.flatnonzero(np.abs(V).sum(1) > 0)[0]]; out[nume] = scrie(nume, S.idx, b, c, f, np.abs(V).sum(1), de)
        V1, T1 = np.vstack([V[:1] * 0, V[:-1]]), np.vstack([TR[:1] * 0, TR[:-1]]); out[nume + '_rulaj'] = pd.Series(np.abs(TR).sum(1), S.idx); out[nume + '_intarziat'] = pd.Series((V1 * S.r).sum(1) - (np.abs(T1) * CT).sum(1) + fin_plata(V1, FM), S.idx)
        k = np.flatnonzero((V != 0).any(0)); np.savez_compressed(L + f'poz_{nume}.npz', V=V[:, k].astype(np.float32), sim=np.array(S.sim)[k], nume=np.array(S.nume)[k], idx=S.idx.values.astype('datetime64[D]').astype(str), r=S.r[:, k].astype(np.float32), bara=S.bara[:, k], ct=np.nanmean(CT[:, k], 0))
    return out


# ---------------------------------------------------------------- 2. modelul zilnic A si martorul volatilitate mica
def ponderi(S, el, vm, v60, top=40, minim=15, frac=.2):
    """decise la inchiderea zilei d; brut 1 (0,5 pe sens), ca in studiu"""
    n, N = S.shape; W = np.zeros((n, N))
    for d in range(n):
        j = np.flatnonzero(el[d] & np.isfinite(S[d]))
        if len(j) < minim: continue
        j = j[np.argsort(-vm[d, j], kind='stable')][:top]; q = int(frac * len(j)); o = j[np.argsort(S[d, j], kind='stable')]
        for s, a in ((.5, o[-q:]), (-.5, o[:q])): iv = 1 / v60[d, a]; W[d, a] += s * iv / iv.sum()
    return W


def carte(W, P, are, CT, FM, intarz=0, tine=7):
    """transe zilnice de 1/7 din capital constant, unitati = suma/pretul de intrare; transele se compenseaza (cost numai pe unitatile nete schimbate)"""
    n, N = W.shape; e = 1 + intarz; Pn = np.where(np.isfinite(P), P, 0.); q = np.zeros((n, N)); ok = are[e:] & (Pn[e:] > 0); q[e:] = np.where(ok, W[:n - e] / tine / np.where(ok, Pn[e:], 1), 0)
    cs = np.cumsum(q, 0); Q = cs.copy(); Q[tine:] -= cs[:-tine]; Q[np.abs(Q) < 1e-12 * np.maximum(np.abs(cs), 1e-300)] = 0
    dP = np.zeros((n, N)); dP[:-1] = np.where((Pn[1:] > 0) & (Pn[:-1] > 0), Pn[1:] - Pn[:-1], 0); b = (Q * dP).sum(1); no = Q * Pn; tr = np.abs(np.diff(np.vstack([np.zeros(N), Q]), axis=0)) * Pn
    return b, (tr * CT).sum(1), fin_plata(no, FM), np.abs(no).sum(1), no, tr


def modele():
    import studiu_zilnic as Z
    W = Z.date(); ultim = W['c'].iloc[-1].to_numpy(float); F, el, volm, v60, P, intra, y, yb = Z.trasaturi(W); del F, y, yb; are = W['o'].notna().to_numpy(); bc = W['c'].to_numpy(float); del W
    sc = np.load('/home/claude/orch/antrenare/lucru/scor_zilnic.npz')['A'].astype(float); idx = pd.to_datetime(P.index, unit='ms'); col = np.array(P.columns); sim = np.array([c.split('#')[0] for c in col]); out = {}
    # reproducerea cartii lui: aceeasi serie zilnica
    T0 = int(np.searchsorted(P.index, pd.Timestamp('2018-10-01').value // 10**6)); s, _, _ = Z.carti(pd.DataFrame(sc, P.index, col), el, volm, v60, P, intra, T0, reps=1); e = pd.read_csv('/home/claude/orch/antrenare/lucru/serie_A.csv', index_col=0, parse_dates=True)
    out['repro'] = {'abatere_zilnica_maxima_fata_de_seria_lui': float((s.net - e.net).abs().max()), 'net_an_DEV_lui': round(36500 * float(e.net[:DEV_PANA].mean()), 1), 'net_an_DEV_refacut': round(36500 * float(s.net[:DEV_PANA].mean()), 1)}
    curat = np.array([not C.cu_levier(x) and moneda(x) not in C.STABILE | C.NEMONEDE for x in sim]); prim = np.array([np.flatnonzero(np.isfinite(bc[:, i]))[0] for i in range(len(sim))])
    curat &= ~np.array([x[:-4].endswith('B') and idx[p] >= pd.Timestamp('2025-06-01') and x[:-4] not in ('BB', 'YB') for x, p in zip(sim, prim)])       # actiuni tokenizate
    E, vm, v6, Pv = el.to_numpy() & curat, volm.to_numpy(float), v60.to_numpy(float), P.to_numpy(float).copy(); Pv = np.vstack([Pv, ultim])                  # ultima zi iese la ultima inchidere
    CT = cost_matrice(sim, vm)
    rang = (-np.nan_to_num(vm, nan=-1)).argsort(1).argsort(1); vechi = np.where(rang < 5, 10.5e-4, 18e-4)
    FM = fin_matrice(sim, vm, idx); F2 = np.vstack([FM, FM[-1:]])
    def ruleaza(sc_, ct, z=0): W_ = ponderi(sc_, E, vm, v6); a = np.vstack([are, np.zeros((1, are.shape[1]), bool)]); W2 = np.vstack([W_, W_[:1] * 0]); c2 = np.vstack([ct, ct[-1:]]); return [x[:-1] for x in carte(W2, Pv, a, c2, F2, z)]
    b, c, f, x, no, tr = ruleaza(sc, vechi); out['A_costuri_vechi_DEV'] = round(36500 * float(pd.Series(b - c + f, idx)['2018-10-02':DEV_PANA].mean()), 1)
    for nume, s_ in (('model_A', sc), ('vol_mica', np.where(np.isfinite(sc), -v6, np.nan))):
        b, c, f, x, no, tr = ruleaza(s_, CT); out[nume] = scrie(nume, idx, b, c, f, x, '2018-10-02'); out[nume + '_rulaj'] = pd.Series(tr.sum(1), idx)
        z = ruleaza(s_, CT, 1); out[nume + '_intarziat'] = pd.Series(z[0] - z[1] + z[2], idx); k = np.flatnonzero((no != 0).any(0)); r = np.nan_to_num(np.where(Pv[:-1] > 0, Pv[1:] / Pv[:-1] - 1, 0))
        np.savez_compressed(L + f'poz_{nume}.npz', V=no[:, k].astype(np.float32), sim=sim[k], nume=col[k], idx=idx.values.astype('datetime64[D]').astype(str), r=r[:, k].astype(np.float32), bara=are[:, k], ct=np.nanmean(CT[:, k], 0))
    np.savez_compressed(L + 'binance_pentru_kraken.npz', sc=sc, vm=vm, v6=v6, E=E, bc=bc, sim=sim); return out


# ---------------------------------------------------------------- 3. Kraken: numai contractele care existau atunci (kraken_zilnic() le are si pe cele scoase)
LICHID, SPREAD_MAX = 50_000., 60.                         # hotararea coordonatorului pentru faza 2: volum median pe 30 de zile de cel putin 50.000 USD pe zi si spread de cel mult 60 pb


class Kraken:
    """Contractele Kraken pe calendarul lung (index Binance): preturi, viata, lichiditate de atunci, cost (masurat pentru cele de azi; dupa rangul volumului de atunci pentru cele scoase)"""
    def __init__(s, idx, complet=True):
        K = kraken_zilnic(complet=complet); s.idx = idx; n = len(idx); s.nume = list(K['c'].columns); m = len(s.nume); s.mon = [moneda(x) for x in s.nume]; kk = idx.get_indexer(K['c'].index); assert (kk >= 0).all()
        g = lambda k: (lambda x: (x.__setitem__(kk, K[k].to_numpy(float)), x)[1])(np.full((n, m), np.nan)); s.o, s.c = g('o'), g('c'); s.usd = g('vol') * s.c; s.n, s.m = n, m; s.bara = np.isfinite(s.o) & np.isfinite(s.c)
        cf = pd.DataFrame(s.c).ffill().to_numpy(); s.P = np.full((n + 1, m), np.nan); s.P[:-1] = np.where(s.bara, s.o, np.vstack([np.full(m, np.nan), cf[:-1]])); s.P[-1] = cf[-1]; s.r = np.nan_to_num(np.where(s.P[:-1] > 0, s.P[1:] / s.P[:-1] - 1, 0))
        s.med = pd.DataFrame(s.usd).rolling(30, min_periods=20).median().to_numpy(); s.lichid = s.bara & (s.med >= LICHID); ult = np.array([np.flatnonzero(s.bara[:, j])[-1] if s.bara[:, j].any() else -1 for j in range(m)]); s.viu = np.arange(n)[:, None] <= ult[None]
        sp = np.array([(C._C.get(x) or {}).get('spread_pb', np.nan) for x in s.nume]); rg = (-np.nan_to_num(np.where(s.bara, s.med, -1), nan=-1)).argsort(1).argsort(1) + 1; rg = np.vstack([rg[:1], rg[:-1]]); tr, ct = np.array([t[0] for t in C._TREPTE]), np.array([t[1] for t in C._TREPTE])
        s.spread = np.where(np.isfinite(sp), sp, ct[np.searchsorted(tr, rg)]); si = C.spread_istoric_pb().reindex(index=idx, columns=s.nume); s.spread = si.fillna(si.median()).fillna(pd.DataFrame(s.spread, idx, s.nume)).clip(0, 400).to_numpy(float); s.lichid &= s.spread <= SPREAD_MAX; s.FM = fin_matrice(s.nume, s.med, idx); s.CT = (6 + s.spread / 2) * 1e-4; lr = np.log(pd.DataFrame(s.c)).diff(); vo = .137 * lr.rolling(30, min_periods=10).std().shift(1).fillna(.06).to_numpy() * 1e4
        s.CTA = np.where(s.spread > 18, s.CT, np.minimum(s.CT, (2.85 + .40 * s.spread + .0065 * vo) * 1e-4))          # ordin care asteapta (formula EXECUTIE, ca in cost_latura)


def model_aplicatie(S, B, z=0):
    """modelul A exact cu regula inghetata din pariuai/model_zilnic: contracte cu volum Kraken de cel putin 250.000 USD pe zi, primele 40 dupa volumul Kraken (minimum 15), SHORT cele mai slabe 20% din primele 30, LONG cele mai bune 20% din restul celor 40.
    Scorurile sunt cele invatate mergand inainte pe Binance: modelul inghetat a vazut si anii acestia, deci nu poate fi masurat pe ei."""
    n, m = S.n, S.m; sc, vm, v6, E, bc, sim = (B[k] for k in ('sc', 'vm', 'v6', 'E', 'bc', 'sim')); dupa = {}; W = np.zeros((n + 1, m)); SV, VM, V6 = (np.full((n, m), np.nan) for _ in range(3)); EL = np.zeros((n, m), bool)
    for i, x in enumerate(sim): dupa.setdefault(moneda(str(x)), []).append(i)
    for j, x in enumerate(S.mon):
        for i in dupa.get(x, []): ra = np.min([np.abs(np.log(S.c[:, j] / bc[:, i] / 10.0**p)) for p in (-6, -3, 0, 3, 6)], 0); u = E[:, i] & S.bara[:, j] & (ra < .05) & ~(VM[:, j] >= vm[:, i]) & (S.med[:, j] >= 250_000.); SV[u, j], VM[u, j], V6[u, j], EL[u, j] = sc[u, i], vm[u, i], v6[u, i], True
    for d in range(n):
        j = np.flatnonzero(EL[d] & np.isfinite(SV[d]))
        if len(j) < 15: continue
        j = j[np.argsort(-S.med[d, j], kind='stable')][:40]; s = j[:30]; sh = s[np.argsort(SV[d, s], kind='stable')][:int(.2 * len(s))]; r = j[~np.isin(j, sh)]; lo = r[np.argsort(-SV[d, r], kind='stable')][:int(.2 * len(j))]
        for g, a in ((.5, lo), (-.5, sh)): iv = 1 / V6[d, a]; W[d, a] += g * iv / iv.sum()
    b, c, f, x, no, tr = [q[:-1] for q in carte(W, S.P, np.vstack([S.bara, np.zeros((1, m), bool)]), np.vstack([S.CT, S.CT[-1:]]), np.vstack([S.FM, S.FM[-1:]]), z)]
    return pd.DataFrame({'brut': b, 'cost': c, 'finantare': f, 'net': b - c + f, 'expunere': x, 'rotatie': tr.sum(1)}, S.idx), EL, no


def aplicatie():
    """fluxul model_A_aplicatie: numai in lucru/, ca motorul sa nu-l ia automat ca sursa noua"""
    B = np.load(L + 'binance_pentru_kraken.npz'); S = Kraken(Spot().idx); d, EL, no = model_aplicatie(S, B); z = model_aplicatie(S, B, 1)[0]; de = d.index[np.flatnonzero(d.expunere.to_numpy() > 0)[0]]; d.assign(net_intarziat=z.net)[de:].round(9).to_csv(L + 'model_A_aplicatie.csv', index_label='zi'); _salveaza_poz('model_A_aplicatie', S, no, [x + 'USDT' for x in S.mon])
    m = C.masoara(d.net[de:])['dev_total']; print('model_A_aplicatie din', de.date(), {k: m[k] for k in ('zile', 'net_an_pct', 'sharpe', 't', 'scadere_max_pct')}, {k: v['net_an_pct'] for k, v in C.pe_regim(d.net[de:]).items()})


def _salveaza_poz(nume, S, V, sim): k = np.flatnonzero((V != 0).any(0)); np.savez_compressed(L + f'poz_{nume}.npz', V=V[:, k].astype(np.float32), sim=np.array(sim)[k], nume=np.array(S.nume)[k], idx=S.idx.values.astype('datetime64[D]').astype(str), r=S.r[:, k].astype(np.float32), bara=S.bara[:, k], ct=np.nanmean(S.CT[:, k], 0))


def model_kraken(S, B, scor='A', filtru=True, cost='CT', z=0):
    """cartea modelului A pe contractele Kraken: scorurile Binance ale aceleiasi monede (pret la cel mult 5%), primele 40 dupa volumul Binance, minimum 15"""
    n, m = S.n, S.m; sc, vm, v6, E, bc, sim = (B[k] for k in ('sc', 'vm', 'v6', 'E', 'bc', 'sim')); dupa = {}
    for i, x in enumerate(sim): dupa.setdefault(moneda(str(x)), []).append(i)
    SV, VM, V6, EL = np.full((n, m), np.nan), np.full((n, m), np.nan), np.full((n, m), np.nan), np.zeros((n, m), bool)
    for j, x in enumerate(S.mon):
        for i in dupa.get(x, []):
            ra = np.min([np.abs(np.log(S.c[:, j] / bc[:, i] / 10.0**p)) for p in (-6, -3, 0, 3, 6)], 0); u = E[:, i] & S.bara[:, j] & (ra < .05) & ~(VM[:, j] >= vm[:, i]) & (S.lichid[:, j] | (not filtru)); SV[u, j], VM[u, j], V6[u, j], EL[u, j] = sc[u, i], vm[u, i], v6[u, i], True
    X = SV if scor == 'A' else np.where(np.isfinite(SV), -V6, np.nan); W_ = np.vstack([ponderi(X, EL, VM, V6), np.zeros((1, m))]); b, c, f, x, no, tr = [q[:-1] for q in carte(W_, S.P, np.vstack([S.bara, np.zeros((1, m), bool)]), np.vstack([getattr(S, cost), getattr(S, cost)[-1:]]), np.vstack([S.FM, S.FM[-1:]]), z)]
    d = pd.DataFrame({'brut': b, 'cost': c, 'finantare': f, 'net': b - c + f, 'expunere': x, 'rotatie': tr.sum(1)}, S.idx); return d, EL, no


def trend_kraken(S, B2, filtru=True, cost='CT', numai_kraken=False):
    """regula inghetata, numai pe contractele care existau atunci pe Kraken: istoricul si volumul monedei din Binance (sau de pe Kraken, daca nu e pe Binance), executie si preturi Kraken; SHORT numai acolo"""
    D, T = B2.saptamani(); mb = {}; tg = np.zeros((S.n, S.m)); npi = {}
    for i, x in enumerate(B2.sim): mb.setdefault(moneda(x), []).append(i)
    z = B2.zile; Dk = []
    for j in range(S.m):                                     # saptamanile Kraken, pentru monedele fara pereche Binance
        b = {}
        for i in np.flatnonzero(S.bara[:, j]): q = int(z[i] // 7) * 7 * ZI; x = b.get(q); b[q] = (float(S.c[i, j]), (x[1] if x else 0.) + float(S.usd[i, j]))
        Dk.append(b)
    for t in T:
        a = t // ZI + 7 - B2.z0
        if a >= S.n or a < 1: continue
        u = {}
        for j in np.flatnonzero(S.lichid[a - 1] if filtru else S.bara[a - 1]):
            v = [i for i in mb.get(S.mon[j], []) if B2.bara[a - 1, i] and min(abs(np.log(S.c[a - 1, j] / B2.c[a - 1, i] / 10.0**p)) for p in (-6, -3, 0, 3, 6)) < .05]
            if S.nume[j] in u: continue
            u[S.nume[j]] = D[B2.nume[v[0]]] if v and not numai_kraken else Dk[j]
        w = tinte(u, t); npi[S.idx[a]] = len(w); ix = {x: j for j, x in enumerate(S.nume)}
        for x, q in w.items(): tg[a:a + 7, ix[x]] = q['pondere']
    V, TR, b, c, f = motor(S, tg, z % 7 == 0, getattr(S, cost), S.FM); d = pd.DataFrame({'brut': b, 'cost': c, 'finantare': f, 'net': b - c + f, 'expunere': np.abs(V).sum(1), 'rotatie': np.abs(TR).sum(1)}, S.idx)
    V1, T1 = np.vstack([V[:1] * 0, V[:-1]]), np.vstack([TR[:1] * 0, TR[:-1]]); d['net_intarziat'] = (V1 * S.r).sum(1) - (np.abs(T1) * getattr(S, cost)).sum(1) + fin_plata(V1, S.FM); return d, pd.Series(npi), V


def kraken():
    B2 = Spot(); B = np.load(L + 'binance_pentru_kraken.npz'); S = Kraken(B2.idx); S0 = Kraken(B2.idx, complet=False); o, aj = {}, {}
    f = lambda d: {**{k: C.masoara(d.net)['dev_total'][k] for k in ('zile', 'net_an_pct', 'vol_an_pct', 'sharpe', 't', 'scadere_max_pct')}, 'ani': C.masoara(d.net)['ani_net_pct'], 'regimuri': {a: (b['net_an_pct'], b['t']) for a, b in C.pe_regim(d.net).items()}, **{k + '_an': round(36500 * float(d[k][:DEV_PANA].mean()), 1) for k in ('brut', 'cost', 'finantare')}, 'net_cost_x1_5': round(36500 * float((d.net - .5 * d.cost)[:DEV_PANA].mean()), 1), 'rotatie_pe_zi': round(float(d.rotatie[:DEV_PANA].mean()), 3), 'expunere': round(float(d.expunere[:DEV_PANA].mean()), 2)}
    de0 = lambda d: d.index[np.flatnonzero(d.expunere.to_numpy() > 0)[0]]; sim = [x + 'USDT' for x in S.mon]
    d, EL, no = model_kraken(S, B); de = de0(d); scrie('model_A_kraken', S.idx, *[d[k].to_numpy() for k in ('brut', 'cost', 'finantare', 'expunere')], de); _salveaza_poz('model_A_kraken', S, no, sim); o['model_A_kraken'] = {'de_la': str(de.date()), **f(d[de:]), 'eligibile_pe_an': {y: round(float(EL[S.idx.year == y].sum(1).mean()), 1) for y in (2022, 2023, 2024)}}
    z = model_kraken(S, B, z=1)[0]; o['model_A_kraken, o zi intarziere'] = f(z[de:]); aj['model_A_kraken_intarziat'] = z.net; q = model_kraken(S, B, cost='CTA')[0]; o['model_A_kraken, ordine care asteapta'] = f(q[de:]); aj['model_A_kraken_asteptare'] = q.net
    o['martor vol_mica pe Kraken'] = f(model_kraken(S, B, 'vol')[0][de:]); o['sensibil: fara pragul de lichiditate'] = f(model_kraken(S, B, filtru=False)[0][de:]); o['sensibil: numai contractele vii azi (gresit)'] = f(model_kraken(S0, B)[0][de:]); b = pd.read_csv(FX + 'model_A.csv', index_col=0, parse_dates=True); b['rotatie'] = 0; o['model_A Binance, aceleasi zile'] = f(b[de:])
    t, npi, V = trend_kraken(S, B2); de = de0(t); scrie('trend_saptamanal_kraken', S.idx, *[t[k].to_numpy() for k in ('brut', 'cost', 'finantare', 'expunere')], de); _salveaza_poz('trend_saptamanal_kraken', S, V, sim); np_ = npi[de:DEV_PANA]; o['trend_saptamanal_kraken'] = {'de_la': str(de.date()), **f(t[de:]), 'piete_pe_an': np_.groupby(np_.index.year).mean().round(1).to_dict()}; aj['trend_saptamanal_kraken_intarziat'] = t.net_intarziat; o['trend_saptamanal_kraken, o zi intarziere'] = f(t.assign(net=t.net_intarziat)[de:])
    q = trend_kraken(S, B2, cost='CTA')[0]; o['trend_saptamanal_kraken, ordine care asteapta'] = f(q[de:]); aj['trend_saptamanal_kraken_asteptare'] = q.net; o['trend sensibil: numai contractele vii azi (gresit)'] = f(trend_kraken(S0, B2)[0][de:]); b = pd.read_csv(FX + 'trend_saptamanal.csv', index_col=0, parse_dates=True); b['rotatie'] = 0; o['trend Binance, aceleasi zile'] = f(b[de:])
    q, _, Vk = trend_kraken(S, B2, numai_kraken=True); o['trend ca in aplicatie: semnal, istoric si volum numai din barele Kraken'] = {'de_la': str(de0(q).date()), **f(q[de0(q):])}; o['trend oficial, aceleasi zile'] = f(t[de0(q):]); aj['trend_numai_bare_kraken'] = q.net; o['corelatie saptamanala trend oficial - trend ca in aplicatie'] = round(float(pd.concat([q.net, t.net], axis=1)[de0(q):DEV_PANA].resample('W-WED').sum().corr().iloc[0, 1]), 2)
    w = lambda a, b: round(float(pd.concat([a, b], axis=1)[de:DEV_PANA].resample('W-WED').sum().corr().iloc[0, 1]), 2); o['corelatii saptamanale Kraken-Binance'] = {'trend': w(t.net, b.net), 'model': w(d.net, pd.read_csv(FX + 'model_A.csv', index_col=0, parse_dates=True).net)}
    dub = [x for x in set(S.mon) if S.mon.count(x) > 1]; o['contracte'] = {'total': S.m, 'monede cu doua contracte': dub, 'vii': {y: int(S.bara[S.idx <= f'{y}-12-31'][-1].sum()) for y in (2022, 2023, 2024)}, 'lichide': {y: int(S.lichid[S.idx <= f'{y}-12-31'][-1].sum()) for y in (2022, 2023, 2024)}}; return o, aj


if __name__ == '__main__' and 'aplicatie' in sys.argv: aplicatie()
elif __name__ == '__main__':
    t0 = time.time(); a = trenduri(); print('trenduri', round(time.time() - t0), flush=True); b = modele(); print('modele', round(time.time() - t0), flush=True); kr, aj = kraken(); print('kraken', round(time.time() - t0), flush=True); o = {**a, **b}
    pd.DataFrame({**{k: v for k, v in o.items() if k.endswith(('_intarziat', '_rulaj'))}, **aj}).to_csv(L + 'serii_ajutatoare.csv'); rez = {k: o[k] for k in ('repro', 'A_costuri_vechi_DEV')}
    for k in ('trend_saptamanal', 'trend_btc_eth', 'model_A', 'vol_mica'):
        d = o[k]; q = d[:DEV_PANA]; r = o.get(k + '_rulaj'); rez[k] = {'de_la': str(d.index[0].date()), 'brut_an_DEV': round(36500 * q.brut.mean(), 1), 'cost_an_DEV': round(36500 * q.cost.mean(), 1), 'finantare_an_DEV': round(36500 * q.finantare.mean(), 1), 'expunere_DEV': round(float(q.expunere.mean()), 2), **C.fise(k, d.net), 'intarziere_o_zi': C.masoara(o[k + '_intarziat'])['dev_total'], 'rotatie_pe_zi_DEV': round(float(r[d.index[0]:DEV_PANA].mean()), 3), 'net_an_cost_x1_5_DEV': round(36500 * float((q.brut - 1.5 * q.cost + q.finantare).mean()), 1)}
    rez['kraken'] = kr; json.dump(rez, open(L + 'fluxuri_baza.json', 'w'), indent=1, ensure_ascii=False, default=float)
    for k, v in kr.items(): print(k, json.dumps(v, ensure_ascii=False, default=float))
    print('timp', round(time.time() - t0))
