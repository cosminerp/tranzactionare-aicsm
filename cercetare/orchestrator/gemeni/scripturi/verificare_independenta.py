"""Al doilea calcul, scris separat: citește fișierele brute, nu folosește motor.py / perechi.py / incarca5.py. GLDX–XAU și US100–QQQX, W 48 h, k 2, imediat, la cotația următoare. Contabilitate în USD: 10.000 USD pe picior, unități fixe, comision 6 pb, finanțare oră cu oră."""
import pandas as pd, numpy as np, sys
G, F0 = '<lucru>/date/formator_gemeni/', '<lucru>/date/formator/'
import os
def cot(s):
    r = []
    for d, f in ((G, f'PF_{s}USD_minut_dev.csv.gz'), (G, f'PF_{s}USD_minut.csv.gz'), (F0, f'PF_{s}USD_minut.csv.gz')):
        if os.path.exists(d + f): r.append(pd.read_csv(d + f))
    x = pd.concat(r).drop_duplicates('ts').set_index('ts').sort_index(); return x[~x.index.duplicated()]
def mk(s): x = pd.read_csv(G + f'PF_{s}USD_mark_1m.csv.gz').drop_duplicates('ts').set_index('ts'); return x.c
fin = pd.read_csv('<lucru>/date/kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa']); fin = fin[fin.simbol.isin(['PF_GLDXUSD', 'PF_XAUUSD', 'PF_US100USD', 'PF_QQQXUSD'])]; fin['h'] = (pd.to_datetime(fin.ts, utc=True) - pd.Timestamp(0, tz='UTC')).dt.total_seconds().astype('int64') // 3600
def ruleaza(A, B, t0, t1, faza_simb=('XBT', 'XAU', 'QQQX', 'MSTRX', 'SOXL')):
    q = {s: cot(s) for s in {A, B, *faza_simb}}; a, b = mk(A), mk(B); rA = fin[fin.simbol == f'PF_{A}USD'].drop_duplicates('h').set_index('h').rata_relativa; rB = fin[fin.simbol == f'PF_{B}USD'].drop_duplicates('h').set_index('h').rata_relativa
    i0, i1 = [int((pd.Timestamp(z) - pd.Timestamp(0)).total_seconds()) for z in (pd.Timestamp(t0) - pd.Timedelta(days=10), t1)]; start = int((pd.Timestamp(t0) - pd.Timestamp(0)).total_seconds())
    # minutele de reînnoire: pe fiecare oră, restul la 5 cel mai des schimbat
    sch = []
    for s, x in q.items():
        x = x[(x.index >= i0) & (x.index < i1)]; c = (x.bid != x.bid.shift()) | (x.ask != x.ask.shift()); c.iloc[0] = False; k = x.index[c]; sch.append(pd.DataFrame({'h': k // 3600, 'r': (k // 60) % 5}))
    c = pd.concat(sch).value_counts().rename('n').reset_index(); tot = c.groupby('h').n.sum(); c = c[c.h.map(tot) >= 3].sort_values(['h', 'n', 'r'], ascending=[True, False, True]).drop_duplicates('h').set_index('h').r; H = np.arange(i0 // 3600, i1 // 3600); f = c.reindex(H).ffill().fillna(0).astype(int); T = np.array([h * 3600 + 60 * (f[h] + 5 * j) for h in H for j in range(12)])
    Q = pd.DataFrame({'ab': q[A].bid.reindex(T), 'aa': q[A].ask.reindex(T), 'bb': q[B].bid.reindex(T), 'ba': q[B].ask.reindex(T)}, index=T); bunA = (Q.aa - Q.ab) / ((Q.aa + Q.ab) / 2) <= .01; bunB = (Q.ba - Q.bb) / ((Q.ba + Q.bb) / 2) <= .01; ok = np.array(bunA & bunB & (Q.ab > 0) & (Q.bb > 0)); x = (np.log(a.reindex(T)) - np.log(b.reindex(T))).to_numpy(); ok &= np.isfinite(x); xs = np.where(ok, x, np.nan); cun = T + 60
    med, sig = {}, {}
    def reper(h):
        if h not in med:
            w = xs[(cun >= h * 3600 - 48 * 3600) & (cun < h * 3600)]; w = w[np.isfinite(w)]; med[h] = np.median(w) if len(w) >= 288 else np.nan; sig[h] = 1.4826 * np.median(np.abs(w - med[h])) if len(w) >= 288 else np.nan
        return med[h], sig[h]
    jA, jB = [((Q[k2] - Q[k1]) / (Q[k2] + Q[k1]) * 1e4).where(bn) for k1, k2, bn in (('ab', 'aa', bunA), ('bb', 'ba', bunB))]; hsA, hsB = [j.rolling(288, min_periods=6).median().shift(1).bfill().to_numpy() for j in (jA, jB)]
    m24 = lambda r, h: float(np.nan_to_num(r.reindex(range(h - 23, h + 1)).mean())) if r.reindex(range(h - 23, h + 1)).notna().sum() >= 6 else 0.
    Qv = Q.to_numpy(); i = int(np.searchsorted(cun, start)); n = len(T); R = []; varfuri = 0.; totf = 0.
    while i < n - 1:
        h = cun[i] // 3600; m, s = reper(h)
        if not ok[i] or not np.isfinite(m) or not np.isfinite(s): i += 1; continue
        d = 1e4 * (xs[i] - m); p = -1 if d > 0 else 1; Fp = -p * (m24(rA, h) - m24(rB, h)) * 48e4; C = 2 * (12 + hsA[i] + hsB[i]); ast = abs(d) + Fp
        if abs(d) < 2 * s * 1e4 or ast - C < 5 or abs(d) > 500: i += 1; continue
        e = i + 1
        while e < n and not ok[e]: e += 1
        if e >= n - 1: break
        if T[e] - T[i] > 3600: i = e; continue
        ab, aa, bb, ba = Qv[e]; pa, pb = (aa, bb) if p > 0 else (ab, ba); uA, uB = 1e4 / ((aa + ab) / 2), 1e4 / ((ba + bb) / 2); cash = -6e-4 * (uA * pa + uB * pb); f = 0.; j = e; ies = None; stop = max(150, 3 * ast)
        while j < n - 1:
            j += 1; hh = cun[j - 1] // 3600; fr = (cun[j] - cun[j - 1]) / 3600; k_ = -p * (rA.get(hh, 0.) - rB.get(hh, 0.)) * fr * 1e4; f += k_; totf += k_; varfuri += k_ if abs(rA.get(hh, 0.)) >= .002 or abs(rB.get(hh, 0.)) >= .002 else 0.
            if not ok[j]: continue
            ma, mb_ = (Qv[j][0] + Qv[j][1]) / 2, (Qv[j][2] + Qv[j][3]) / 2; g = p * (uA * (ma - (aa + ab) / 2) - uB * (mb_ - (ba + bb) / 2)); h = cun[j] // 3600; m, s = reper(h)
            if g + f <= -stop: ies = 'stop'; break
            if np.isfinite(m) and -p * 1e4 * (xs[j] - m) - p * (m24(rA, h) - m24(rB, h)) * 48e4 <= 0: ies = 'tinta'; break
        z = j
        if ies:
            z = min(j + 1, n - 1)
            while z < n - 1 and not ok[z]: z += 1
            hh = cun[j] // 3600; f += -p * (rA.get(hh, 0.) - rB.get(hh, 0.)) * (cun[z] - cun[j]) / 3600 * 1e4
        while z > e and not ok[z]: z -= 1
        ab2, aa2, bb2, ba2 = Qv[z]; qa, qb = (ab2, ba2) if p > 0 else (aa2, bb2); usd = p * (uA * (qa - pa) - uB * (qb - pb)) + cash - 6e-4 * (uA * qa + uB * qb) + f; R.append((T[i], p, usd, f, (cun[z] - cun[e]) / 3600)); i = z + 1 if z > i else i + 1
    r = pd.DataFrame(R, columns=['t', 'p', 'usd', 'fin', 'ore']); return r, varfuri, totf
if __name__ == '__main__':
    sys.path.insert(0, '<lucru>/s_gemeni/lucru'); import warnings; warnings.simplefilter('ignore'); rez, QS = pd.read_pickle('<lucru>/s_gemeni/lucru/test.pkl')
    for A, B, k in (('GLDX', 'XAU', '2_aur_fond|GLDX-XAU'), ('US100', 'QQQX', '3_nasdaq|US100-QQQX')):
        r, v, tf = ruleaza(A, B, '2026-10-01', '2026-12-24'); T = rez['H1'][k]['imediat_T'][0]; print(A, B, 'al doilea calcul:', len(r), 'tranzacții,', round(r.usd.mean(), 1), 'USD la 10.000 pe picior (= pb); motorul:', len(T), round(T.net_pb.mean(), 1), '| suma', round(r.usd.sum()), 'față de', round(T.net_pb.sum()), '| aceleași momente:', int((r.t.to_numpy()[:min(len(r), len(T))] + 60 == T.t_semnal.to_numpy()[:min(len(r), len(T))]).sum())); print('    partea din finanțare adusă de orele cu rata de peste 20 pb pe oră:', round(v), 'din', round(tf))
