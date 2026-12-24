"""Metodele inghetate ale laboratorului. Fiecare intoarce un DataFrame pe zile UTC: brut, cost, finantare, expunere (fractii din capital; randamente adunate, nu compuse).
Ziua d = de la 00:00 UTC la 00:00 UTC; tot ce se hotaraste la deschiderea lui d foloseste numai zile incheiate. Costul = spreadul Kraken de atunci (mediana pe 30 de zile) / 2 + 5 pb comision + 1 pb; finantarea = cea reala Kraken, cu semnul ei."""
import math, os
import numpy as np, pandas as pd
from .clase import *
from .memorie import citeste_json
ZI, AN = pd.Timedelta(days=1), 365
FIN_REALA_DIN = pd.Timestamp('2025-12-17'); A_FIN, B_FIN = -0.00018711748751609633, 1.0            # inainte de 17.12.2025 finantarea Kraken e estimata din Binance (studiul FINANTARE)
FIN_LONG_INAINTE = {'SI=F': .257, 'HG=F': .153}                                                    # inainte de listarea pe Kraken LONG plateste max(10%, media 2026), SHORT nu incaseaza nimic (studiul TRADITIONAL)
VOL_TRANZACTIONABIL = 5e4                                                                          # USD pe zi, mediana pe 10 zile: sub atat, o piata ne-crypto nu se tranzactioneaza

def tabel(idx, brut, cost, fin, exp): return pd.DataFrame({'brut': brut, 'cost': cost, 'finantare': fin, 'expunere': exp}, index=idx).fillna(0.0)
class Lume:
    """Toate panourile, taiate la `pana`, pe calendar complet."""
    def __init__(s, M, pana):
        s.M, s.pana = M, pd.Timestamp(pana); V = M.panou('kraken_viu', s.pana); X = M.panou('kraken_scos', s.pana) or {}; inst = citeste_json(os.path.join(M.d, 'kraken_instrumente.json'), []); s.inst = {x['symbol'].upper(): x for x in inst if x['symbol'].upper().startswith('PF_')}
        nou = [c for c in X['c'].columns if c not in V['c'].columns] if X else []; idx = V['c'].index.union(X['c'].index) if X else V['c'].index; idx = pd.date_range(idx[0], idx[-1]); sc = {}
        f = os.path.join(M.d, 'kraken_scoase.csv')
        if os.path.exists(f): sc = {l.split(',')[0]: l.strip().split(',')[1] for l in open(f, encoding='utf-8') if l.startswith('PF_') and ',' in l}
        P = {c: V[c].reindex(idx) for c in ('o', 'h', 'l', 'c', 'vol')}
        if nou:
            v = X['vol'][nou].reindex(idx); ult = (v > 0)[::-1].cummax()[::-1]
            for k in nou:
                if k in sc: ult.loc[idx > pd.Timestamp(sc[k]), k] = False
            P = {c: pd.concat([P[c], X[c][nou].reindex(idx).where(ult)], axis=1) for c in P}
        pl = [k for k in V['c'].columns if s.inst and k not in s.inst]                             # scoase de cand exista laboratorul: traiesc pana la ultima zi cu volum
        if pl: viu = (P['vol'][pl] > 0)[::-1].cummax()[::-1]; P = {c: x.assign(**{k: x[k].where(viu[k]) for k in pl}) for c, x in P.items()}
        s.zile, s.S = idx, list(P['c'].columns); s.clasa = {k: clasa(k, (s.inst.get(k) or {}).get('category', '')) for k in s.S}; s.usd = (P['vol'].astype('float64') * P['c'].astype('float64')); s.Y = M.yahoo(s.pana); s.impartiri = {}; s.P = s._unitati(P)
        F = M.panou('kraken_fin', s.pana); s.fk = F['f'].where(F['ore'] >= 20).reindex(idx) if F else pd.DataFrame(index=idx); E = M.panou('kraken_fin_estimata', s.pana); s.fe = E['f'].reindex(idx) if E else pd.DataFrame(index=idx)
        H = M.panou('kraken_ora', s.pana); s.so = H['s'] if H else None
        B = M.panou('binance_fin', s.pana); s.fb = B['f'] if B else pd.DataFrame(); s._spread = None
    def _unitati(s, P):
        """Actiunile se impart (split): perpetuul Kraken ramane in unitati vechi pana in ziua impartirii, pretul de pe bursa e deja refacut. Se compara cu bursa si se aduc zilele vechi la unitatile de azi."""
        P = {c: x.copy() for c, x in P.items()}
        for k in s.S:
            y = yahoo(k) if s.clasa[k] in ('actiuni_sua', 'actiuni_asia', 'indici') or baza(k) in LEVIER else None; g = s.Y.get(y) if y else None
            if g is None or P['c'][k].notna().sum() < 10: continue
            ref = g.c[~g.c.index.duplicated()].reindex(s.zile).ffill(); q = (P['c'][k] / ref).dropna(); u = float(q.tail(5).median()) if len(q) else np.nan
            if not np.isfinite(u) or not ((q / u > 1.4) | (q / u < .7)).sum() >= 3: continue
            fact = {}
            for c in ('o', 'c'):
                r = (P[c][k] / (ref.shift(1) if c == 'o' else ref) / u).to_numpy('float64'); f = np.ones(len(r))
                with np.errstate(all='ignore'):
                    for v in (1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12, 15, 20, 25, 30, 40, 50):
                        for w in (v, 1 / v): f = np.where(np.abs(r / w - 1) < np.abs(r / f - 1), w, f)
                    f = np.where(((r > 1.4) | (r < .7)) & (np.abs(r / f - 1) < .2), f, 1.0)
                fact[c] = f
            o, c_, h, l = (P[c][k].to_numpy('float64') / fact['c' if c in 'hl' else c] for c in ('o', 'c', 'h', 'l')); mx, mn = np.fmax(o, c_), np.fmin(o, c_); P['o'][k], P['c'][k] = o.astype('float32'), c_.astype('float32'); P['h'][k] = np.where(h > 1.4 * mx, mx, np.fmax(h, mx)).astype('float32'); P['l'][k] = np.where(l < .7 * mn, mn, np.fmin(l, mn)).astype('float32')
            if (fact['c'] != 1).any(): i = np.flatnonzero(fact['c'] != 1)[-1]; s.impartiri[k] = (str(s.zile[i].date()), float(fact['c'][i]))
        return P
    def spread(s):
        if s._spread is None:
            Q = s.M.panou('kraken_spread', s.pana)
            if not Q: s._spread = pd.DataFrame(index=s.zile); return s._spread
            a, b = Q['ask'], Q['bid']; x = (a - b) / ((a + b) / 2) * 1e4; x = x.where((x >= 0) & (x < 2000)); m = x.rolling(30, min_periods=5).median().shift(1); m = m.reindex(pd.date_range('2022-03-23', max(m.index[-1], s.zile[-1]))).ffill(limit=30).bfill(); s._spread = m.astype('float32')
        return s._spread
    def cost(s, S, zile=None):
        """cost pe latura, fractie, zi x simbol (executie imediata)"""
        z = s.zile if zile is None else zile; q = s.spread().reindex(index=z, columns=S); q = q.fillna(q.median()).fillna(7.8).clip(0, 400); return ((6 + q / 2) / 1e4).to_numpy('float64')
    def fin_kraken(s, S):
        """fractia platita de LONG in ziua d: Kraken real, altfel estimarea studiului (numai monede), altfel NaN"""
        a = s.fk.reindex(index=s.zile, columns=S); b = s.fe.reindex(index=s.zile, columns=S); return a.where(a.notna(), b).to_numpy('float64')
    def randament(s, S):
        """deschidere -> deschidere; in ultima zi a unui contract, pana la inchidere"""
        o, c = (s.P[k][S].to_numpy('float64') for k in ('o', 'c')); r = np.full(o.shape, np.nan)
        with np.errstate(all='ignore'): r[:-1] = o[1:] / o[:-1] - 1; ult = np.isnan(r) & np.isfinite(c) & np.isfinite(o); r[ult] = (c / o - 1)[ult]
        return r, s._iesiri(ult, S)
    def intarziere(s, S):
        """In barele Kraken deschiderea zilei e ultima tranzactie DINAINTE de semnal. Schimbarea unei pozitii se executa la inchiderea primei bare orare cu volum: aici e miscarea dintre ele, care se scade din castig (schimbarea pozitiei x ea). Fara bara orara: inchiderea zilei."""
        if s.so is None: raise RuntimeError('lipsește prima bară orară cu volum (kraken_ora)')
        o, h, l, c = (s.P[k][S].to_numpy('float64') for k in 'ohlc'); x = s.so.reindex(index=s.zile, columns=S).to_numpy('float64')
        with np.errstate(all='ignore'): e = o * (1 + x); x = np.where((e >= .97 * l) & (e <= 1.03 * h), x, c / o - 1)      # un pret in afara zilei (ziua unei impartiri) nu e bun
        return np.where(np.isfinite(x), x, 0.0)
    def _iesiri(s, ult, S):
        """iesirea la ultimul pret e numai pentru contractele scoase; in ultima zi a datelor, pietele vii raman deschise (altfel fiecare rulare ar scrie in arhiva un cost de iesire care nu exista)"""
        ult = ult.copy(); ult[-1] &= np.array([bool(s.inst) and k not in s.inst for k in S]); return ult
    def simboluri(s, cl): return [k for k in s.S if s.clasa[k] == cl]
    def tranzactionabil(s, S):
        """zi x simbol: la deschiderea zilei d piata avea volum destul (numai pentru pietele ne-crypto)"""
        return (s.usd[S].fillna(0).rolling(10, min_periods=5).median().shift(1) >= VOL_TRANZACTIONABIL).to_numpy() & np.isfinite(s.P['o'][S].to_numpy('float64'))

LOCURI = {'monede': (1, 100), 'monede_mari': (1, 20), 'monede_mici': (21, 100)}
def univers_monede(L, cl, S=None):
    """Universul studiului FINANTARE: dupa volumul median pe 30 de zile (minimum 25.000 USD), minimum 30 de zile de istoric, intrare la locurile clasei si iesire la 20% mai departe. Numai monede cu perpetuu pe Binance."""
    k = '_u_' + cl
    if hasattr(L, k): return getattr(L, k)
    P = _pregateste(L) if not hasattr(L, '_pf') else L._pf; el, med = P['el'], P['med']; a, b = LOCURI[cl]; a2, b2 = (a if a == 1 else int(a * .8)), int(b * 1.2); T, N = el.shape; U = np.zeros((T, N), bool); inn = np.zeros(N, bool)
    for t in range(T): m = np.where(el[t], med[t], -1); rg = np.empty(N, int); rg[np.argsort(-m, kind='stable')] = np.arange(1, N + 1); inn = el[t] & (((rg >= a) & (rg <= b)) | (inn & (rg >= a2) & (rg <= b2))); U[t] = inn
    setattr(L, k, U); return U
def _binance_cripto(L):
    info = {x['symbol']: x for x in citeste_json(os.path.join(L.M.d, 'binance_perp_info.json'), [])}; B = L.M.panou('binance_perp', L.pana); S = B['c'].columns if B else L.fb.columns
    return {moneda(x): x for x in S if x.endswith('USDT') and info.get(x, {}).get('underlyingType', 'COIN') == 'COIN' and moneda(x) not in STABILE | NEMONEDE | _TRAD_ and x not in ('BTCDOMUSDT', 'DEFIUSDT', 'ALLUSDT', '1000000BOBUSDT')}
from .clase import _TRAD as _TRAD_
def _masuri(o, c, v, btc, prag=.5, vmin=25000., minist=30):
    """baza.pregateste din studiul FINANTARE, neschimbata: tot ce se stie la deschiderea zilei d"""
    T, N = c.shape; r = np.full((T, N), np.nan)
    with np.errstate(all='ignore'):
        r[:-1] = o[1:] / o[:-1] - 1; ultim = np.isnan(r) & ~np.isnan(c) & ~np.isnan(o); r[ultim] = (c / o - 1)[ultim]; salt = np.zeros((T, N), bool); salt[1:] = np.nan_to_num(np.abs(np.log(o[1:] / c[:-1])) > math.log(1 + prag), nan=0).astype(bool); rd = r.copy(); rd[:-1][salt[1:]] = (c / o - 1)[:-1][salt[1:]]; r = rd; rc = np.full((T, N), np.nan); rc[1:] = c[1:] / c[:-1] - 1; rc[salt] = np.nan
    RC = pd.DataFrame(rc); sig = RC.rolling(30, min_periods=20).std().shift(1).to_numpy(); b = RC[btc]; var = b.rolling(90, min_periods=30).var(); beta = (RC.rolling(90, min_periods=30).cov(b).div(var, axis=0)).shift(1).to_numpy(); beta = np.clip(.5 + .5 * np.where(np.isnan(beta), 1., beta), .3, 2.); beta[:, btc] = 1.
    med = pd.DataFrame(np.nan_to_num(v)).rolling(30, min_periods=20).median().shift(1).to_numpy(); ist = pd.DataFrame(~np.isnan(c)).rolling(minist + 1, min_periods=1).sum().shift(1).to_numpy(); bar = np.zeros((T, N), bool); bar[1:] = ~np.isnan(c[:-1]) & (np.nan_to_num(v[:-1]) > 0); sr = pd.DataFrame(salt).rolling(30, min_periods=1).max().shift(1).fillna(0).to_numpy() > 0
    with np.errstate(all='ignore'): el = bar & (ist >= minist) & (med >= max(vmin, 1.)) & ~np.isnan(o) & (sig > 0) & ~sr
    return {'r': r, 'sig': sig, 'beta': beta, 'med': med, 'el': el, 'ultim': ultim, 'btc': btc, 'rc': rc}
def _pregateste(L):
    bn = _binance_cripto(L); S = [k for k in L.S if e_moneda(k) and moneda(k) in bn]; L._pf = _masuri(*(L.P[k][S].to_numpy('float64') for k in ('o', 'c')), L.usd[S].to_numpy('float64'), S.index('PF_XBTUSD')); L._pf.update(S=S, sb=[bn[moneda(k)] for k in S], ultim=L._iesiri(L._pf['ultim'], S)); return L._pf

# ---------- 1. finantarea F7 (studiul FINANTARE, varianta 3_F7) ----------
def _rang(X, U, minp=10):
    Z = np.full(X.shape, np.nan)
    for t in range(len(X)):
        m = U[t] & ~np.isnan(X[t]); n = m.sum()
        if n >= minp: Z[t, m] = (pd.Series(X[t, m]).rank(method='average').to_numpy() - (n + 1) / 2) / n
    return Z
def _ponderi_f7(Z, sig, beta, plafon=.10, minp=10):
    T, N = Z.shape; W = np.zeros((T, N))
    for t in range(T):
        m = ~np.isnan(Z[t])
        if m.sum() < minp: continue
        i = np.where(m)[0]; q = sig[t, i]; md = np.median(q); q = np.clip(q, .5 * md, 3 * md); x = -Z[t, i] / q; be = beta[t, i]
        for _ in range(3):
            l, sh = x > 0, x < 0; bl, bs = (x[l] * be[l]).sum(), (-x[sh] * be[sh]).sum()
            if bl <= 0 or bs <= 0: x = x * 0; break
            x = np.where(l, x / bl, x / bs); x = np.clip(x / np.abs(x).sum(), -plafon, plafon)
        W[t, i] = x
    return W
def _simuleaza_f7(P, U, W, Fp, K, D, banda=.5):
    r0, f0, be, ib = np.nan_to_num(P['r']), np.nan_to_num(Fp), np.nan_to_num(P['beta'], nan=1.), P['btc']; T, N = W.shape; n = np.zeros(N); h = 0.; O = np.zeros((T, 4))
    for t in range(T):
        w = W[t]; ban = banda / max(int(U[t].sum()), 1); d = w - n; ies = (~U[t]) & (n != 0); dn = np.where(ies, -n, np.where((np.abs(d) > ban) & U[t], d, 0.)); n = n + dn; c = (np.abs(dn) * K[t]).sum(); x = (dn * D[t]).sum(); ht = -(n * be[t]).sum()
        if abs(ht - h) > .01: c += abs(ht - h) * K[t, ib]; x += (ht - h) * D[t, ib]; h = ht
        O[t, 0] = (n * r0[t]).sum() + h * r0[t, ib] - x; O[t, 2] = (-n * f0[t]).sum() - h * f0[t, ib]; O[t, 3] = np.abs(n).sum() + abs(h); n = n * (1 + r0[t]); h *= 1 + r0[t, ib]; u = P['ultim'][t] & (n != 0)
        if u.any(): c += (np.abs(n[u]) * K[t, u]).sum(); n[u] = 0.
        O[t, 1] = c
    return O
NORMA_F7 = {'monede': 1.01169}
def finantare(L, cl):
    if cl == 'actiuni_sua':                                                                        # aceeasi regula; semnalul e finantarea Kraken a perpetuului, acoperirea e Nasdaq-ul (QQQX)
        S = L.simboluri(cl) + ['PF_QQQXUSD']; S = [k for k in S if k in L.S]
        if 'PF_QQQXUSD' not in S or len(S) < 11: return None
        P = _masuri(*(L.P[k][S].to_numpy('float64') for k in ('o', 'c')), L.usd[S].to_numpy('float64'), S.index('PF_QQQXUSD')); P['ultim'] = L._iesiri(P['ultim'], S); F = L.fk.reindex(columns=S).to_numpy('float64'); U = P['el'] & L.tranzactionabil(S); Fp = F; g = 1.0; din = L.zile[0]
    else:
        P = L._pf if hasattr(L, '_pf') else _pregateste(L); S = P['S']; F = L.fb.reindex(index=L.zile, columns=P['sb']).to_numpy('float64'); U = univers_monede(L, cl); FK = L.fk.reindex(columns=S).to_numpy('float64'); Fp = np.where(np.isnan(FK), A_FIN + B_FIN * F, FK); din = pd.Timestamp('2022-04-22'); g = NORMA_F7.get(cl)
    x = pd.DataFrame(F); v = x.notna().rolling(7, min_periods=1).sum(); cs = x.fillna(0).cumsum(); m7 = np.round(((cs - cs.shift(7).fillna(0)) / v).where(v >= 7).shift(1).to_numpy(), 9); W = _ponderi_f7(_rang(m7, U), P['sig'], P['beta']); O = _simuleaza_f7(P, U, W, Fp, L.cost(S), L.intarziere(S)); d = tabel(L.zile, *O.T)
    if g is None: e = d.expunere[din:'2024-12-31']; e = e[e > 0]; g = float(e.mean()) if len(e) > 100 else 1.0      # expunere bruta medie 1, socotita numai pana in 2024
    return (d / g)[din:]

# ---------- 2. trendul pe serie proprie (studiul TRADITIONAL, trei orizonturi, varianta TARIE) ----------
def _ponderi_trend(R, S, V, viu, tr, tinta=.10, plafon=1.0, banda=.20, fer=126, an=252, decizie=2, zile=None):
    """risc egal pe piata, volatilitate 10% pe an, expunere cel mult 1; decizie miercuri dupa inchidere, executie cu o zi intreaga intarziere, banda 20%"""
    n, k = R.shape; W = np.zeros((n, k)); w = np.zeros(k); ast = []
    for i in range(n):
        while ast and ast[0][0] <= i - 1: w = ast.pop(0)[1]
        W[i] = w
        if zile[i].weekday() != decizie: continue
        a = viu[i] & tr[i] & np.isfinite(S[i]) & (np.nan_to_num(V[i]) > 1e-5); t = np.zeros(k)
        if a.any():
            t = np.where(a, np.nan_to_num(S[i]) / a.sum() / np.where(a, V[i], 1.0) / an ** .5, 0.0); sp = (R[max(0, i - fer + 1):i + 1] @ t).std() * an ** .5; t = t * min(tinta / sp if sp > 1e-9 else 0.0, plafon / max(np.abs(t).sum(), 1e-12))
        vechi = ast[-1][1] if ast else w; sch = (np.abs(t - vechi) > banda * np.maximum(np.abs(t), np.abs(vechi))) | (np.sign(t) != np.sign(vechi)); nou = np.where(sch, t, vechi); g = np.abs(nou).sum(); ast.append((i + 1, nou * min(1.0, plafon / g) if g > plafon else nou))
    return W
def _semnal_trend(x, luni):
    r = x.pct_change(fill_method=None); v = np.maximum(r.rolling(60, min_periods=50).std(), .5 * r.rolling(luni[-1], min_periods=int(.8 * luni[-1])).std()); y = sum(((x / x.shift(l) - 1) / (v * l ** .5)).clip(-2, 2) / 2 for l in luni) / len(luni); ok = x.shift(luni[-1]).notna(); return y.where(ok), v.where(ok)
def pret_yahoo(L, y):
    g = L.Y.get(y)
    if g is None: return None
    x = g.adj if not y.startswith('^') and '=' not in y else g.c; x = x[~x.index.duplicated()]; x = x[x.index.weekday < 5]; return 1.0 / x if y in INVERS else x
def _voie(L, p, cl):
    """zi: are voie piata sa fie in portofoliu? Dupa ce a devenit tranzactionabila pe Kraken (sau la 30 de zile de la listare), numai cat are volum; inainte, numai clasele masurate si pe istoricul bursei."""
    n = len(L.zile); inainte = cl in ISTORIC_INAINTE
    if any(k not in L.S for k in p): return np.full(n, inainte)
    t = L.tranzactionabil([p[0]])[:, 0] & L.tranzactionabil([p[1]])[:, 0]; viu = np.isfinite(L.P['c'][list(p)].to_numpy('float64')).all(1); l0 = int(np.argmax(viu)) + 30 if viu.any() else n; d0 = min(int(np.argmax(t)) if t.any() else n, l0); return np.where(np.arange(n) < d0, inainte, t)
def _bani_trad(L, W, lista, cl):
    """Ponderi pe sedinte (zile lucratoare) -> bani pe calendar: pretul, costul si finantarea perpetuului de cand se poate tranzactiona; inainte, pretul de pe bursa cu presupunerea aspra (LONG plateste, SHORT nu incaseaza)."""
    z = L.zile; n, m = len(z), len(lista); B, C, F, E = np.zeros(n), np.zeros(n), np.zeros(n), np.zeros(n); w = W.reindex(z).ffill().fillna(0.0).to_numpy(); lista_ = list(lista.items())
    for j, (y, (pl, ps)) in enumerate(lista_):
        x = pret_yahoo(L, y); ry = x.pct_change(fill_method=None).reindex(z).fillna(0.0).to_numpy(); are = pl in L.S and ps in L.S; tr = L.tranzactionabil([pl])[:, 0] & L.tranzactionabil([ps])[:, 0] if are else np.zeros(n, bool); d0 = int(np.argmax(tr)) if tr.any() else n; dupa = np.arange(n) >= d0
        rk = np.nan_to_num(L.randament([pl])[0][:, 0]) if are else ry; r = np.where(dupa, rk, ry); fl = L.fk[pl].to_numpy('float64') if are and pl in L.fk else np.full(n, np.nan); fs = L.fk[ps].to_numpy('float64') if are and ps in L.fk else np.full(n, np.nan); pres = max(.10, FIN_LONG_INAINTE.get(y, .10)) / AN
        fl = np.where(dupa & np.isfinite(fl), fl, pres); fs = np.where(dupa & np.isfinite(fs), fs, 0.0); q = w[:, j] * (dupa | (cl in ISTORIC_INAINTE)); k = np.maximum(L.cost([pl])[:, 0], L.cost([ps])[:, 0]) if are else np.full(n, .001); dq = np.diff(q, prepend=0.0)
        B += q * r - (np.where(dupa, dq * L.intarziere([pl])[:, 0], 0.0) if are else 0.0); F += -np.clip(q, 0, None) * fl + np.clip(-q, 0, None) * fs; C += np.abs(dq) * k; E += np.abs(q)
    return tabel(z, B, C, F, E)
def _lista_trad(L, cl):
    if cl in TREND_TRAD: return {y: p for y, p in TREND_TRAD[cl].items() if y in L.Y}
    return {yahoo(k): (k, k) for k in L.simboluri(cl) if yahoo(k) in L.Y}
def trend(L, cl):
    if cl.startswith('monede'):
        P = L._pf if hasattr(L, '_pf') else _pregateste(L); S = P['S']; U = univers_monede(L, cl); c = L.P['c'][S].astype('float64'); Sg, V = _semnal_trend(c, (30, 91, 365)); U1 = np.vstack([U[1:], U[-1:]]); r = np.nan_to_num(P['r']); W = _ponderi_trend(np.nan_to_num(P['rc']), Sg.to_numpy(), V.to_numpy(), np.isfinite(c.to_numpy()), U1, fer=180, an=365, zile=L.zile)
        W = np.where(np.isfinite(L.P['o'][S].to_numpy('float64')), W, 0.0); F = np.nan_to_num(L.fin_kraken(S)); dW = np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1]))); return tabel(L.zile, (W * r - dW * L.intarziere(S)).sum(1), (np.abs(dW) * L.cost(S)).sum(1), -(W * F).sum(1), np.abs(W).sum(1))
    lista = _lista_trad(L, cl)
    if not lista: return None
    X = pd.DataFrame({y: pret_yahoo(L, y) for y in lista}); X = X.reindex(pd.date_range(X.index.min(), L.pana, freq='B')).ffill(limit=5); X = X[X.index >= L.zile[0] - 900 * ZI]; sv = {y: _semnal_trend(pret_yahoo(L, y), (21, 63, 252)) for y in lista}; Sg, V = (pd.DataFrame({y: q[i] for y, q in sv.items()}).reindex(X.index).ffill(limit=5) for i in (0, 1))
    tr = np.column_stack([pd.Series(_voie(L, p, cl).astype(float), L.zile).shift(-1).ffill().reindex(X.index).fillna(1.0 if cl in ISTORIC_INAINTE else 0.0).to_numpy() > 0 for p in lista.values()])            # voia de la deschiderea urmatoare, stiuta la inchiderea de acum
    W = _ponderi_trend(X.pct_change(fill_method=None).fillna(0.0).to_numpy(), Sg.to_numpy(), V.to_numpy(), X.notna().to_numpy(), tr, zile=X.index); return _bani_trad(L, pd.DataFrame(W, X.index, list(lista)), lista, cl)

# ---------- 3. ordonarea dupa miscarea pe 28 de zile (studiul STRATEGII, S1) ----------
def _cincimi(x, U, minp=10):
    o = np.zeros(len(x)); j = np.flatnonzero(U & np.isfinite(x))
    if len(j) < minp: return o
    k = max(1, round(len(j) / 5)); q = j[np.argsort(x[j], kind='stable')]; o[q[-k:]] = .5 / k; o[q[:k]] = -.5 / k; return o
def _tine(T, sch, r, K, F, ultim, D):
    """tinte T[d] atinse numai in zilele sch[d]; intre ele pozitia creste cu pretul; la scoaterea contractului se iese la ultimul pret"""
    n, m = T.shape; v = np.zeros(m); O = np.zeros((n, 4)); r, F = np.nan_to_num(r), np.nan_to_num(F)
    for d in range(n):
        nou = T[d] if sch[d] else v; O[d, 1] = (np.abs(nou - v) * K[d]).sum(); O[d, 0] = (nou * r[d]).sum() - ((nou - v) * D[d]).sum(); O[d, 2] = -(nou * F[d]).sum(); O[d, 3] = np.abs(nou).sum(); v = nou * (1 + r[d]); u = ultim[d] & (v != 0)
        if u.any(): O[d, 1] += (np.abs(v[u]) * K[d, u]).sum(); v = np.where(u, 0.0, v)
    return O
def _serie_lipita(L, S):
    """pretul fiecarui perpetuu ne-crypto, continuat inapoi cu randamentele bursei (numai pentru semnale)"""
    o = {}
    for k in S:
        c = L.P['c'][k].astype('float64'); y = yahoo(k); x = pret_yahoo(L, y) if y else None; t0 = c.first_valid_index()
        if x is not None and t0 is not None and (x.index < t0).any():
            a = x[x.index < t0]; a = a.reindex(pd.date_range(L.zile[0], t0 - ZI)).ffill(); c = pd.concat([a / a.iloc[-1] * float(L.P['o'][k][t0]), c[t0:]]).reindex(L.zile) if np.isfinite(a.iloc[-1]) else c
        o[k] = c
    return pd.DataFrame(o)[S]
def ordonare(L, cl):
    if cl.startswith('monede'): P = L._pf if hasattr(L, '_pf') else _pregateste(L); S, U, r, ul = P['S'], univers_monede(L, cl), P['r'], P['ultim']; c = L.P['c'][S].astype('float64'); vechime = c.notna().cumsum().shift(1).to_numpy() >= 182
    else:
        S = L.simboluri(cl)
        if len(S) < 10: return None
        U = L.tranzactionabil(S); r, ul = L.randament(S); c = _serie_lipita(L, S); vechime = c.notna().cumsum().shift(1).to_numpy() >= 182                                                     # 26 de saptamani de istoric, ca in studiu
    r28 = (c / c.shift(28) - 1).shift(1).to_numpy(); joi = L.zile.weekday == 3; T = np.zeros(U.shape)
    for d in np.flatnonzero(joi): T[d] = _cincimi(r28[d], U[d] & vechime[d])
    return tabel(L.zile, *_tine(T, joi, r, L.cost(S), L.fin_kraken(S), ul, L.intarziere(S)).T)

# ---------- 4. revenirea dupa soc: 1-5 zile contra unei miscari de peste 2 abateri ----------
SOC, PAS_SOC, PLAF_SOC = 2.0, (1.0, .8, .6, .4, .2), .20                                            # pragul 2 si fereastra de 30 de zile: din studiile REZIDUURI (A1) si STRATEGII (S2); media tinerilor de 1, 2, 3, 4 si 5 zile
def _pozitii_soc(z, n):
    s = np.where(np.abs(z) >= SOC, -np.sign(np.nan_to_num(z)), 0.0); W = np.zeros((n, z.shape[1]))
    for k, a in enumerate(PAS_SOC): W[k + 1:] += a * s[:n - k - 1]
    return np.clip(W, -1, 1) * PLAF_SOC
def _plafoneaza(W): g = np.abs(W).sum(1, keepdims=True); return W / np.maximum(g, 1.0)
def revenire(L, cl):
    z = L.zile; n = len(z)
    if cl.startswith('monede'):
        P = L._pf if hasattr(L, '_pf') else _pregateste(L); S, U = P['S'], univers_monede(L, cl); rc = pd.DataFrame(P['rc']); s = (rc / rc.rolling(30, min_periods=20).std().shift(1)).to_numpy(); W = _pozitii_soc(np.where(np.vstack([U[1:], U[-1:]]), s, np.nan), n); W = _plafoneaza(np.where(U, W, 0.0)); r, F, K = np.nan_to_num(P['r']), np.nan_to_num(L.fin_kraken(S)), L.cost(S)
        dW = np.diff(W, axis=0, prepend=np.zeros((1, W.shape[1]))); return tabel(z, (W * r - dW * L.intarziere(S)).sum(1), (np.abs(dW) * K).sum(1), -(W * F).sum(1), np.abs(W).sum(1))
    lista = _lista_trad(L, cl)
    if not lista: return None
    X = pd.DataFrame({y: pret_yahoo(L, y) for y in lista}); X = X[X.index >= z[0] - 100 * ZI]; k = X.shape[1]; Ws, Rp = {}, {}
    for y in lista:                                                                                 # socul se socoteste pe sedintele fiecarei burse; pozitia se deschide dupa inchidere
        x = pret_yahoo(L, y); x = x[x.index >= z[0] - 100 * ZI]; rr = x.pct_change(fill_method=None); s = (rr / rr.rolling(30, min_periods=20).std().shift(1)).to_numpy()[:, None]; w = _pozitii_soc(s, len(x))[:, 0]; g = L.Y[y]; o = (1.0 / g.o if y in INVERS else g.o * g.adj / g.c if not y.startswith('^') and '=' not in y else g.o).reindex(x.index)
        nou = np.where(np.sign(w) != np.sign(np.r_[0.0, w[:-1]]), w, np.where(np.abs(w) > np.abs(np.r_[0.0, w[:-1]]), w - np.r_[0.0, w[:-1]], 0.0)); prima = (x / o - 1).where(o > 0).fillna(rr).to_numpy(); Rp[y] = pd.Series((np.nan_to_num(rr) * (w - nou) + np.nan_to_num(prima) * nou), x.index); Ws[y] = pd.Series(w, x.index)
    W = pd.DataFrame(Ws); wc = W.reindex(z).ffill(limit=4).fillna(0.0).to_numpy(); g = np.maximum(np.abs(wc).sum(1), 1.0); B, C, F, E = (np.zeros(n) for _ in range(4))
    for j, (y, (pl, ps)) in enumerate(lista.items()):
        are = pl in L.S; tr = L.tranzactionabil([pl])[:, 0] if are else np.zeros(n, bool); d0 = int(np.argmax(tr)) if tr.any() else n; dupa = np.arange(n) >= d0; q = wc[:, j] / g * _voie(L, (pl, ps), cl); rk = np.nan_to_num(L.randament([pl])[0][:, 0]) if are else np.zeros(n); by = Rp[y].reindex(z).fillna(0.0).to_numpy() / g * (_voie(L, (pl, ps), cl) & (cl in ISTORIC_INAINTE))
        f = L.fk[pl].to_numpy('float64') if are and pl in L.fk else np.full(n, np.nan); real = dupa & np.isfinite(f); K = L.cost([pl])[:, 0] if are else np.full(n, .001); dq = np.diff(q, prepend=0.0); B += np.where(dupa, q * rk - (dq * L.intarziere([pl])[:, 0] if are else 0.0), by); F += np.where(real, -q * np.nan_to_num(f), -np.clip(q, 0, None) * max(.10, FIN_LONG_INAINTE.get(y, .10)) / AN); C += np.abs(dq) * K; E += np.abs(q)
    return tabel(z, B, C, F, E)

# ---------- 5. C3: SHORT SOXL + SHORT SOXS, in 5 transe (studiul TRADITIONAL, ipoteza de dupa seif) ----------
def c3(L, cl='actiuni_sua'):
    a, b = L.Y.get('SOXL'), L.Y.get('SOXS'); pf = ['PF_SOXLUSD', 'PF_SOXSUSD']
    if a is None or b is None: return None
    X = pd.concat([a.adj, b.adj], axis=1).dropna(); X = X[X.index.weekday < 5]; X = X.reindex(pd.date_range(X.index[0], X.index[-1], freq='B')).ffill(limit=5).dropna(); R = X.pct_change().fillna(0.0).to_numpy(); are = all(k in L.S for k in pf); kr0 = pd.Timestamp('2026-09-05'); cc = np.array([.001339, .001456]); out = {}
    def pune(t, g, c, f, e): x = out.setdefault(t, np.zeros(4)); x += np.array([g, c, f, e]) / 5
    lim = kr0 if are else pd.Timestamp.max; Rk = np.nan_to_num(L.randament(pf)[0]) if are else None; Fk = np.nan_to_num(L.fk.reindex(columns=pf).to_numpy('float64')) if are else None; Kk = L.cost(pf) if are else None; Dk = L.intarziere(pf) if are else None
    for zi in range(5):
        w = np.array([-.5, -.5]); ieri = w; dw = np.abs(w)
        for i in range(1, len(X)):
            t = X.index[i]
            if t >= lim: break
            g = float(w @ R[i]); pune(t, g, float(dw @ cc), 0.0, np.abs(w).sum()); dw = np.zeros(2); nou = w * (1 + R[i])
            if t.weekday() == zi and np.abs(ieri + .5).max() > .1: dw = np.abs(nou + .5); nou = np.array([-.5, -.5])
            ieri = w = nou
        if are:                                                                                     # de la listare: perpetuele reale, 24/7; sedinta zilei zi se incheie inainte de 00:00 UTC al zilei urmatoare
            for i in np.flatnonzero(L.zile >= kr0):
                t = L.zile[i]; x = 0.0
                if t.weekday() == (zi + 1) % 7 and np.abs(w + .5).max() > .1: dw = dw + np.abs(w + .5); x = float((-.5 - w) @ Dk[i]); w = np.array([-.5, -.5])
                pune(t, float(w @ Rk[i]) - x, float(dw @ Kk[i]), float(-w @ Fk[i]), np.abs(w).sum()); dw = np.zeros(2); w = w * (1 + Rk[i])
    d = pd.DataFrame.from_dict(out, orient='index', columns=['brut', 'cost', 'finantare', 'expunere']).sort_index(); d = d.reindex(pd.date_range(d.index[0], L.pana)); d['expunere'] = d.expunere.ffill(); return d.fillna(0.0)

# ---------- 6. listarile noi: SHORT pe monedele de 14-90 de zile, acoperit (studiul LISTARI, F14_90) ----------
def listari(L, cl='monede_mici'):
    from .inghetate import semnal_listari as sl
    EX = STABILE | NEMONEDE | _TRAD_ | NU_MONEDA; S = [k for k in L.S if e_moneda(k) and moneda(k) not in EX]; o, c = (L.P[k][S].to_numpy('float64') for k in ('o', 'c')); v = np.nan_to_num(L.usd[S].to_numpy('float64')); viu = (v > 0) & np.isfinite(c); c = np.where(viu, c, np.nan); T, N = c.shape; z = L.zile
    t = np.arange(T)[:, None]; pr = np.maximum.accumulate(np.where(viu, t, -10**6), axis=0); ur = np.minimum.accumulate(np.where(viu, t, 10**6)[::-1], axis=0)[::-1]; ex = viu | ((pr >= 0) & (ur < T) & (ur - pr - 1 < 7)); Cf = pd.DataFrame(c).ffill().to_numpy(); Oe = np.where(viu & np.isfinite(o), o, np.vstack([np.full((1, N), np.nan), Cf[:-1]])); O1 = np.vstack([Oe[1:], np.full((1, N), np.nan)]); e1 = np.vstack([ex[1:], np.zeros((1, N), bool)])
    with np.errstate(all='ignore'): R = np.nan_to_num(np.where(ex, np.where(e1 & np.isfinite(O1), O1, Cf) / Oe - 1, 0.0))
    nast = dict((citeste_json(os.path.join(os.path.dirname(__file__), 'inghetate', 'nasteri.json'), {}) or {}).get('nasteri', {})); prim = {}
    for nume in ('binance_spot', 'binance_perp'):                                                   # monedele aparute dupa studiu: prima zi in care s-au tranzactionat oriunde
        B = L.M.panou(nume, L.pana)
        if B:
            for k in B['c'].columns:
                m = moneda(k)
                if m not in nast: q = B['c'][k].first_valid_index(); prim[m] = min(prim.get(m, q), q) if q is not None else prim.get(m)
    for j, k in enumerate(S):
        m = moneda(k)
        if m not in nast and viu[:, j].any(): q = z[int(np.argmax(viu[:, j]))]; prim[m] = min(prim[m], q) if prim.get(m) is not None else q
    na = {k: pd.Timestamp(nast.get(moneda(k), prim.get(moneda(k)) or '2018-01-01')) for k in S}; Cd, Vd = pd.DataFrame(c, z, S), pd.DataFrame(np.where(viu, v, np.nan), z, S); K = L.cost(S); D = L.intarziere(S); FK = L.fk.reindex(columns=S).to_numpy('float64'); fb = L.fb.reindex(z) if len(L.fb) else pd.DataFrame(index=z); mb = {}
    for x in fb.columns: mb.setdefault(moneda(x), x)
    Fb = np.column_stack([fb[mb[moneda(k)]].to_numpy('float64') if moneda(k) in mb else np.full(T, np.nan) for k in S]); F = np.where(np.isfinite(FK), FK, Fb); poz = {}; loc = {k: i for i, k in enumerate(S)}; O = np.zeros((T, 4)); i0 = int(np.searchsorted(z, pd.Timestamp('2022-03-24')))
    for i in range(i0, T):
        zi = z[i]
        if poz or zi.weekday() == 0:
            h = {'c': Cd.iloc[max(0, i - 100):i], 'vol_usd': Vd.iloc[max(0, i - 100):i], 'nasteri': na, 'btc': 'PF_XBTUSD', 'eth': 'PF_ETHUSD'}; nou = {k: a for k, a in sl.pas(h, zi, poz).items() if ex[i, loc[k]]}
        else: nou = {}
        O[i, 1] = sum(abs(nou.get(k, 0) - poz.get(k, 0)) * K[i, loc[k]] for k in set(nou) | set(poz)); O[i, 0] = sum(a * R[i, loc[k]] for k, a in nou.items()) - sum((nou.get(k, 0) - poz.get(k, 0)) * D[i, loc[k]] for k in set(nou) | set(poz)); O[i, 2] = -sum(a * (F[i, loc[k]] if np.isfinite(F[i, loc[k]]) else (.10 / AN if a > 0 else 0.0)) for k, a in nou.items()); O[i, 3] = sum(abs(a) for a in nou.values()); poz = {k: a * (1 + R[i, loc[k]]) for k, a in nou.items()}
    return tabel(z, *O.T).iloc[i0:]

# ---------- 7. perechea neutra: LONG actiunea spot tokenizata, SHORT perpetuul ei (studiul FINANTARE, neutru_actiuni.py) ----------
def neutru(L, cl='actiuni_sua', parte=.35):
    from .inghetate import neutru_actiuni as na
    Q = L.M.panou('xspot', L.pana)
    if not Q: return None
    z = L.zile[L.zile >= pd.Timestamp('2025-12-18')]; C = list(na.PERECHI); inv = na.PERECHI; sp = lambda k: pd.DataFrame({p: Q[k][s] if s in Q[k].columns else np.nan for p, s in inv.items()}).reindex(z)[C].astype('float64'); kr = lambda k: L.P[k].reindex(index=z, columns=C).astype('float64'); so, sc, sn, sv = sp('o'), sp('c'), sp('n'), sp('vol') * sp('c'); po, pc = kr('o'), kr('c'); pv = L.usd.reindex(index=z, columns=C); fr = L.fk.reindex(index=z, columns=C)
    tk = citeste_json(os.path.join(L.M.d, 'xstocks_ticker.json'), {}); ss, _ = na.spread_din_ticker(tk) if tk else ({}, {}); pi = L.spread().iloc[-1]; ck = (citeste_json(os.path.join(L.M.d, 'cost_kraken.json'), {}) or {}).get('piete', {}); spp = {p: (ck.get(p) or {}).get('spread_pb') or (float(pi[p]) if p in pi and np.isfinite(pi[p]) else 20.) for p in C}; ss = {p: ss.get(p, 1e9) for p in C}
    kc = {p: ((8 + ss[p] / 2) / 1e4, (5 + spp[p] / 2 + 1) / 1e4) for p in C}; baza_ = {'finantare': fr, 'volum_spot_usd': sv, 'volum_perp_usd': pv, 'spread_spot_pb': ss, 'spread_perp_pb': spp, 'parte_capital': parte}; q = np.zeros(len(C)); opr = False; O = np.zeros((len(z), 4)); f0 = fr.fillna(0).to_numpy(); aso, asc, apo, apc, an = (x.to_numpy() for x in (so, sc, po, pc, sn)); lsc, lpc = sc.ffill().shift(1).to_numpy(), pc.ffill().shift(1).to_numpy(); cs, cp = np.array([kc[p][0] for p in C]), np.array([kc[p][1] for p in C])
    for t in range(len(z)):
        s0 = np.nan_to_num(np.where(np.isnan(aso[t]), lsc[t], aso[t])); g0 = np.where(q != 0, q * (np.nan_to_num(aso[t] - lsc[t]) - np.nan_to_num(apo[t] - lpc[t])), 0.0)
        r = na.tinte({**baza_, 'deschise': {p: q[i] * s0[i] for i, p in enumerate(C) if q[i]}, 'oprit': opr, 'spot_deschis': {p: bool(np.nan_to_num(an[t, i]) > 0) for i, p in enumerate(C)}}, z[t]); opr = r['oprit']; nou = np.array([r['perechi'][p]['long_spot'] / s0[i] if p in r['perechi'] and s0[i] else 0.0 for i, p in enumerate(C)]); vechi, q, act = q, nou, q != 0                                                         # hotararea se ia la deschidere, dar ambele parti se executa la inchiderea zilei (barele orare ale actiunilor spot exista numai pe 30 de zile)
        ls, lp = np.where(np.isnan(aso[t]), lsc[t], aso[t]), np.where(np.isnan(apo[t]), lpc[t], apo[t]); es, ep = np.where(np.isnan(asc[t]), ls, asc[t]), np.where(np.isnan(apc[t]), lp, apc[t]); co = float((np.abs(q - vechi) * (np.nan_to_num(es) * cs + np.nan_to_num(ep) * cp)).sum()); O[t] = float((g0 + np.where(act, vechi * ((es - ls) - (ep - lp)), 0.0)).sum()), co, float(np.where(act, vechi * (lp + ep) / 2 * f0[t], 0.0).sum()), float(np.where(q != 0, q * es, 0.0).sum()) * 1.25
    d = tabel(z, *O.T); return d / parte                                                              # pe capitalul dat perechilor (35% din cont in aplicatie)

# ---------- 8. trendurile care sunt acum in cont (regula din aplicatie), masurate pe perpetuele Kraken ----------
def _saptamani(L, S):
    """{contract: {inceputul saptamanii (joi): (inchidere, volum USD)}} numai din saptamani incheiate, din barele Kraken"""
    W = 604_800; z = ((L.zile - pd.Timestamp(0)) // ZI).to_numpy(); q = z // 7; pline = {int(k) for k in np.unique(q) if k * 7 >= z[0] and k * 7 + 6 <= z[-1]}; D = {}; c = L.P['c'][S].to_numpy('float64'); v = np.nan_to_num(L.usd[S].to_numpy('float64'))
    for j, k in enumerate(S):
        b = {}
        for i in np.flatnonzero(np.isfinite(c[:, j]) & (c[:, j] > 0)):
            if int(q[i]) in pline: x = b.get(int(q[i])); b[int(q[i])] = (float(c[i, j]), (x[1] if x else 0.0) + float(v[i, j]))
        D[k] = {k7 * W: x for k7, x in b.items()}
    return D, sorted(k * W for k in pline)
def trend_cont(L, cl):
    from .inghetate.trend_lent import tinte
    z = L.zile; n = len(z); r_, ul = None, None
    if cl == 'monede_mari':                                                                         # numai Bitcoin si Ethereum: media semnelor pe 2, 4, 8, 16 saptamani
        S = ['PF_XBTUSD', 'PF_ETHUSD']; D, Ts = _saptamani(L, S); T = np.zeros((n, 2)); C = np.array([[D[k].get(t, (np.nan,))[0] for k in S] for t in Ts]); R = np.full_like(C, np.nan); R[1:] = C[1:] / C[:-1] - 1
        for i in range(25, len(Ts)):
            d = Ts[i] // 86400 + 7 - int((z[0] - pd.Timestamp(0)) // ZI)
            for j in range(2):
                y = R[i - 11:i + 1, j]; y = y[np.isfinite(y)]
                if np.isfinite(C[i - 25:i + 1, j]).all() and len(y) >= 10 and d < n: T[d:d + 7, j] = np.mean([np.sign(C[i, j] / C[i - k, j] - 1) for k in (2, 4, 8, 16)]) * min(1, .10 / y.std()) / 2
    else:
        S = [k for k in L.S if e_moneda(k) and moneda(k) not in NU_MONEDA]; D, Ts = _saptamani(L, S); ix = {k: j for j, k in enumerate(S)}; T = np.zeros((n, len(S))); med = L.usd[S].rolling(30, min_periods=20).median().to_numpy(); q = L.cost(S); viu = np.isfinite(L.P['c'][S].to_numpy('float64'))
        for t in Ts:
            d = t // 86400 + 7 - int((z[0] - pd.Timestamp(0)) // ZI)
            if d < 1 or d >= n: continue
            ok = viu[d - 1] & (np.nan_to_num(med[d - 1]) >= 5e4) & (q[d - 1] <= .0036); w = tinte({k: D[k] for k in S if ok[ix[k]]}, t)         # lichiditate: 50.000 USD pe zi si spread de cel mult 60 pb, ca in aplicatie
            for k, x in w.items(): T[d:d + 7, ix[k]] = x['pondere']
    r, ul = L.randament(S); return tabel(z, *_tine(T, z.weekday == 3, r, L.cost(S), L.fin_kraken(S), ul, L.intarziere(S)).T)
