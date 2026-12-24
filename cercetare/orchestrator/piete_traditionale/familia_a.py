"""Familia A: trend pe mai multe piete traditionale (metoda clasica 1, 3, 12 luni). Totul in panouri zi lucratoare x piata.
Ponderile hotarate miercuri dupa inchidere se executa la inchiderea de joi (o zi intreaga intarziere) si lucreaza de vineri."""
from baza_trad import *
LUNI = (21, 63, 252)

def panou_preturi(P, pana=None):
    """dict simbol->Series (calendar propriu) -> (preturi pe zile lucratoare, umplute cel mult 5 zile; masca zilelor cu bara)."""
    X = pd.DataFrame({s: x[~x.index.duplicated()] for s, x in P.items()}).sort_index(); X = X[X.index.weekday < 5]; X = X[:pana] if pana is not None else X
    X = X.reindex(pd.date_range(X.index.min(), X.index.max(), freq='B')); return X.ffill(limit=5), X.notna()
def semnale(P, fel):
    """Semnal in [-1, 1] si volatilitate zilnica, calculate pe calendarul propriu al fiecarei piete; numai trecutul (inclusiv ziua d)."""
    S, V = {}, {}
    for s, x in P.items():
        x = x[x.index.weekday < 5]; r = x.pct_change(); v60 = r.rolling(60, min_periods=50).std(); v252 = r.rolling(252, min_periods=200).std(); v = np.maximum(v60, .5 * v252); g = []
        for L in LUNI: m = x / x.shift(L) - 1; g.append(np.sign(m) if fel == 'semn' else (m / (v * L ** .5)).clip(-2, 2) / 2)
        y = sum(g) / len(g); ok = x.shift(252).notna(); S[s] = y.where(ok); V[s] = v.where(ok)
    return pd.DataFrame(S), pd.DataFrame(V)
def ponderi(P, clase, fel, tinta=.10, plafon=1.0, banda=.20, zi_decizie=2, intarziere=1, min_clase=2, min_piete=2, pana=None):
    """Matricea ponderilor DETINUTE in fiecare zi (aplicate randamentului acelei zile) si ponderile decise."""
    X, _ = panou_preturi(P, pana); idx = X.index; col = list(X.columns); R = X.pct_change(fill_method=None).fillna(0.0).to_numpy(); S, V = semnale({s: P[s][:pana] if pana is not None else P[s] for s in col}, fel)
    S = S.reindex(idx).ffill(limit=5)[col].to_numpy(); V = V.reindex(idx).ffill(limit=5)[col].to_numpy(); viu = X.notna().to_numpy(); cl = np.array([clase[s] for s in col]); n, k = R.shape
    W = np.zeros((n, k)); w = np.zeros(k); dec = {}; asteapta = []
    for i in range(n):
        while asteapta and asteapta[0][0] <= i - 1: w = asteapta.pop(0)[1]         # executat la inchiderea zilei j -> lucreaza din ziua j+1
        W[i] = w
        if idx[i].weekday() != zi_decizie: continue
        a = viu[i] & np.isfinite(S[i]) & np.isfinite(V[i]) & (np.nan_to_num(V[i]) > 1e-5); C = sorted(set(cl[a]))
        if len(C) < min_clase or a.sum() < min_piete: continue
        b = np.zeros(k)
        for c in C: m = a & (cl == c); b[m] = 1.0 / (len(C) * m.sum())
        t = np.where(a, np.nan_to_num(S[i]) * b / np.where(a, V[i], 1.0) / 252 ** .5, 0.0)
        h = R[max(0, i - 125):i + 1] @ t; sp = h.std() * 252 ** .5; t = t * min(tinta / sp if sp > 1e-9 else 0.0, plafon / max(np.abs(t).sum(), 1e-12))
        vechi = asteapta[-1][1] if asteapta else w; schimba = (np.abs(t - vechi) > banda * np.maximum(np.abs(t), np.abs(vechi))) | (np.sign(t) != np.sign(vechi))
        nou = np.where(schimba, t, vechi); g = np.abs(nou).sum(); nou = nou * min(1.0, plafon / g) if g > plafon else nou
        asteapta.append((i + intarziere, nou)); dec[idx[i]] = nou
    return pd.DataFrame(W, index=idx, columns=col), pd.DataFrame(dec, index=col).T, pd.DataFrame(R, index=idx, columns=col)
def bani(W, R, cost, fin_long=0.0, fin_short=0.0, dobanda=None):
    """brut, cost, finantare pe zi. cost = fractie pe latura (dict sau numar); fin_long = platit de LONG pe an, fin_short = incasat de SHORT pe an (numar, dict sau DataFrame pe zile);
    dobanda = DataFrame pe an de scazut din randamentul pietei (randament peste dobanda), pentru varianta lunga."""
    zile = pd.Series(W.index, index=W.index).diff().dt.days.fillna(1).to_numpy()[:, None] / 365.0; c = pd.Series(cost, index=W.columns, dtype=float).to_numpy() if isinstance(cost, dict) else cost
    def m(f): return f.reindex(W.index)[W.columns].to_numpy() if isinstance(f, pd.DataFrame) else (pd.Series(f).reindex(W.columns).to_numpy(dtype=float)[None, :] if isinstance(f, dict) else f)
    w = W.to_numpy(); r = R.to_numpy() - (m(dobanda) * zile if dobanda is not None else 0.0); dw = np.abs(np.diff(w, axis=0, prepend=np.zeros((1, w.shape[1]))))
    fl = -np.clip(w, 0, None) * m(fin_long) * zile; fs = np.clip(-w, 0, None) * m(fin_short) * zile
    d = pd.DataFrame({'brut': (w * r).sum(1), 'cost': (dw * c).sum(1), 'finantare': (fl + fs).sum(1), 'expunere': np.abs(w).sum(1), 'neta': w.sum(1), 'rotatie': dw.sum(1)}, index=W.index); d['net'] = d.brut - d.cost + d.finantare
    return d, w * r - dw * c + fl + fs
def rezumat(d, pana=DEV_PANA, stres=1.0):
    """Numai perioada de alegere. Anualizare pe 365 de zile calendaristice."""
    x = d[:pana]; a = x.index[x.expunere > 0]; x = x[a.min():]; an = (x.index[-1] - x.index[0]).days / 365.25; n = pe_zile(x.brut - stres * x.cost + x.finantare); f = lambda s: round(100 * float(s.sum()) / an, 2)
    m = masoara(n); T = m['dev_total']; e = lambda a, b: (lambda y: {'net_an_pct': round(36500 * float(y.mean()), 1), 't': round(nw_t(y), 2)} if len(y) > 60 else None)(n[a:b])
    return {'din': str(x.index[0])[:10], 'pana': str(x.index[-1])[:10], 'ani': round(an, 1), 'brut_an_pct': f(x.brut), 'cost_an_pct': f(stres * x.cost), 'finantare_an_pct': f(x.finantare), 'net_an_pct': T['net_an_pct'], 'vol_an_pct': T['vol_an_pct'], 'sharpe': T['sharpe'], 't': T['t'], 't_brut': round(nw_t(pe_zile(x.brut)), 2), 'scadere_max_pct': T['scadere_max_pct'],
            'expunere_medie': round(float(x.expunere.mean()), 2), 'neta_medie': round(float(x.neta.mean()), 2), 'rotatie_zi': round(float(x.rotatie.sum() / (an * 365.25)), 4), 'pana_1999': e(None, '1999-12-31'), '2000_2009': e('2000', '2009'), '2010_2019': e('2010', '2019'), '2020_2024': e('2020', '2024'), 'sapt_plus_pct': T['sapt_plus_pct']}
