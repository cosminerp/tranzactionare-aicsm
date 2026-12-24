"""Familia C: relativ. C1 revenire si C2 trend pe raportul a doua active legate; C3 SHORT pe SOXL si SOXS; C4 acelasi activ pe doua perpetue (diferenta de finantare)."""
from baza_trad import *
from familia_a import panou_preturi, bani, rezumat
PERECHI = [('aur/argint', 'GC=F', 'SI=F'), ('WTI/Brent', 'USO', 'BNO'), ('US100/SPY', '^NDX', '^GSPC'), ('NVDA/AMD', 'NVDA', 'AMD'), ('NVDA/MU', 'NVDA', 'MU'), ('AMD/MU', 'AMD', 'MU'), ('MSTR/BTC', 'MSTR', 'BTC-USD'), ('COIN/BTC', 'COIN', 'BTC-USD')]

def perechi(P, fel, perechi=PERECHI, tinta=.10, plafon=1.0, banda=.20, intarziere=1, zi_decizie=2, pana=None):
    """Ponderi pe PICIOARE (coloane 'pereche|simbol') detinute in fiecare zi. fel='revenire' (z pe 60 zile, intra la 2, iese la 0) sau 'trend' (1/3/12 luni)."""
    per = [p for p in perechi if p[1] in P and p[2] in P]; sim = sorted({s for _, a, b in per for s in (a, b)}); X, bara = panou_preturi({s: P[s] for s in sim}, pana); R = X.pct_change(fill_method=None); idx = X.index
    sg = R.where(R.notna()).rolling(60, min_periods=50).std(); W, RR, info = {}, {}, {}
    gata = {}
    for nume, a, b in per:
        ra, rb, sa, sb = R[a], R[b], sg[a], sg[b]; ok = sa.notna() & sb.notna() & sa.gt(1e-5) & sb.gt(1e-5); wa = (1 / sa) / (1 / sa + 1 / sb); wb = 1 - wa            # picioare invers volatilitatii, brut 1
        e = (ra / sa.shift(1) - rb / sb.shift(1)); x = e.fillna(0).cumsum().where(sa.shift(1).notna() & sb.shift(1).notna()); unit = (wa.shift(1) * ra - wb.shift(1) * rb); sp = unit.rolling(60, min_periods=50).std() * 252 ** .5
        if fel == 'revenire': semnal = ((x - x.rolling(60, min_periods=60).mean()) / x.rolling(60, min_periods=60).std())
        else: semnal = sum(np.sign(x - x.shift(L)) for L in (21, 63, 252)) / 3; semnal = semnal.where(x.shift(252).notna())
        gata[nume] = (a, b, wa.to_numpy(), wb.to_numpy(), sp.to_numpy(), semnal.to_numpy(), (ok & X[a].notna() & X[b].notna()).to_numpy())
    n = len(idx); nume = list(gata); k = len(nume); Q = np.zeros((n, k, 2)); q = np.zeros((k, 2)); st = np.zeros(k); asteapta = []
    for i in range(n):
        while asteapta and asteapta[0][0] <= i - 1: q = asteapta.pop(0)[1]
        Q[i] = q; vechi = asteapta[-1][1] if asteapta else q; nou = vechi.copy(); activ = [j for j in range(k) if gata[nume[j]][6][i] and np.isfinite(gata[nume[j]][5][i]) and np.isfinite(gata[nume[j]][4][i])]; schimbat = False
        for j in range(k):
            a, b, wa, wb, sp, se, ok = gata[nume[j]]
            if j not in activ:
                if np.abs(vechi[j]).sum() > 0: nou[j] = 0; st[j] = 0; schimbat = True
                continue
            m = min(1.0, tinta / max(len(activ), 1) ** .5 / max(sp[i], .01))                                                                                                  # notional pe pereche, risc egal
            if fel == 'revenire':
                z = se[i]; s0 = st[j]; s1 = s0
                if s0 == 0 and abs(z) >= 2: s1 = -np.sign(z)
                elif s0 != 0 and (z * s0 >= 0): s1 = 0
                if s1 != s0: st[j] = s1; nou[j] = [s1 * m * wa[i], -s1 * m * wb[i]]; schimbat = True
            elif idx[i].weekday() == zi_decizie:
                t = np.array([se[i] * m * wa[i], -se[i] * m * wb[i]]); v = vechi[j]
                if np.abs(t - v).max() > banda * max(np.abs(t).max(), np.abs(v).max()) or np.sign(t[0]) != np.sign(v[0]): nou[j] = t; schimbat = True
        if schimbat: g = np.abs(nou).sum(); asteapta.append((i + intarziere, nou * min(1.0, plafon / g) if g > plafon else nou))
    col = [f'{nm}|{gata[nm][t]}' for nm in nume for t in (0, 1)]; W = pd.DataFrame(Q.reshape(n, -1), index=idx, columns=col); RR = pd.DataFrame({c: R[c.split('|')[1]].fillna(0) for c in col})
    return W, RR
def dublu_short(P, a='SOXL', b='SOXS', banda=.20, zi=3, pana=None, fin=(0.0, 0.0), intarziere=1):
    """SHORT 0,5 + 0,5 pe cele doua fonduri cu levier opus; unitatile raman fixe intre readuceri (pozitia deriva cu pretul). Randament pe capital 1.
    Joi la inchidere se readuce la 0,5/0,5 daca la inchiderea DINAINTE (miercuri; cunoscuta) un picior derivase cu peste 20%. fin = cat incaseaza SHORT pe an (negativ = plateste): numere sau serii zilnice."""
    X, _ = panou_preturi({a: P[a], b: P[b]}, pana); X = X.dropna(); R = X.pct_change().fillna(0).to_numpy(); n = len(X); w = np.array([-.5, -.5]); out = np.zeros((n, 6)); dw = np.array([.5, .5]); ca, cb = COST_SOX; ist = [w]
    zile = np.r_[1, np.diff(X.index.values).astype('timedelta64[D]').astype(int)] / 365.0; FN = np.column_stack([(f.reindex(X.index).to_numpy() if isinstance(f, pd.Series) else np.full(n, f) * zile) for f in fin])
    for i in range(1, n):
        g = w * R[i]; out[i] = [g.sum(), dw[0] * ca + dw[1] * cb, (-w * FN[i]).sum(), np.abs(w).sum(), w.sum(), dw.sum()]; dw = np.zeros(2); w = w * (1 + R[i]); ist.append(w)
        if X.index[i].weekday() == zi and np.abs(ist[max(0, len(ist) - 1 - intarziere)] + .5).max() > banda * .5: dw = np.abs(w + .5); w = np.array([-.5, -.5]); ist[-1] = w
    d = pd.DataFrame(out, index=X.index, columns=['brut', 'cost', 'finantare', 'expunere', 'neta', 'rotatie']).iloc[1:]; d['net'] = d.brut - d.cost + d.finantare; return d
COST_SOX = (cost_latura('PF_SOXLUSD') / 1e4, cost_latura('PF_SOXSUSD') / 1e4)

GRUPE = {'aur': ['PF_XAUUSD', 'PF_XAUTUSD', 'PF_PAXGUSD', 'PF_GLDXUSD'], 'nasdaq': ['PF_US100USD', 'PF_QQQXUSD']}
def acelasi_activ(grupe=GRUPE, fereastra=14, orizont=30, plafon=1.0, stres=1.0):
    """C4: zilnic la 00:00 UTC, SHORT pe perpetuul cu finantarea medie cea mai mare, LONG pe cel cu cea mai mica, 0,5 fiecare; fiecare grupa primeste expunere 1/numarul de grupe."""
    K = orar_kraken(); F = finantare_orara(); o, c, v = K['o'], K['c'], K['vol']; zile = pd.date_range(F.index.min().ceil('D'), TAIERE, freq='D'); toate = [s for g in grupe.values() for s in g]
    pret = o[toate].where(v[toate] > 0).combine_first(c[toate].shift(1).ffill()).reindex(zile); FZ = F[toate].reindex(pd.date_range(zile[0], TAIERE - pd.Timedelta(hours=1), freq='h')).fillna(0.0).resample('D').sum()                 # pretul la 00:00; finantarea zilei d = suma ratelor ei orare
    are = F[toate].notna().resample('D').sum().reindex(zile).fillna(0) >= 20; med = FZ.where(are.reindex(FZ.index)).rolling(fereastra, min_periods=fereastra).mean().shift(1)     # media pe zile incheiate
    C = {s: cost_latura(s, stres=stres) / 1e4 for s in toate}; ng = len(grupe); rez = {}; jurnal = []
    for nume, g in grupe.items():
        st = None; r = []
        for d0, d1 in zip(zile[:-1], zile[1:]):
            m = med.loc[d0, g].where(pret.loc[d0, g].notna()).dropna() if d0 in med.index else pd.Series(dtype=float); cost = 0.0
            if st is not None and (st[0] not in m.index or st[1] not in m.index or m[st[0]] - m[st[1]] < 0): cost += .5 * (C[st[0]] + C[st[1]]); jurnal.append((nume, 'iese', str(d0)[:10], st)); st = None
            if len(m) >= 2:
                s, l = m.idxmax(), m.idxmin(); dif = m[s] - m[l]
                if s != l and .5 * dif * orizont > (C[s] + C[l]) and (st is None or ((s, l) != st and .5 * (dif - (m[st[0]] - m[st[1]])) * orizont > sum(C[x] for x in {s, l} ^ set(st)))):
                    if st is not None: cost += .5 * sum(C[x] for x in {s, l} ^ set(st)); jurnal.append((nume, 'schimba', str(d0)[:10], (s, l)))
                    else: cost += .5 * (C[s] + C[l]); jurnal.append((nume, 'intra', str(d0)[:10], (s, l), round(dif * 36500, 1)))
                    st = (s, l)
            if st is None: r.append((d0, 0.0, cost, 0.0, 0.0)); continue
            s, l = st; b = .5 * (pret.at[d1, l] / pret.at[d0, l] - 1) - .5 * (pret.at[d1, s] / pret.at[d0, s] - 1) if d1 in pret.index and pd.notna(pret.at[d1, l]) and pd.notna(pret.at[d1, s]) else 0.0
            f = .5 * (FZ.at[d0, s] - FZ.at[d0, l]); r.append((d0, b, cost, f, 1.0))
        rez[nume] = pd.DataFrame(r, columns=['zi', 'brut', 'cost', 'finantare', 'expunere']).set_index('zi') / ng
    d = sum(rez.values()); d['net'] = d.brut - d.cost + d.finantare; return d, rez, jurnal
