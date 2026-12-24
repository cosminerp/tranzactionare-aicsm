"""FINANȚARE: portofoliu relativ LONG finanțare mică / SHORT finanțare mare, beta zero față de BTC. Funcție pură, fără fișiere, fără stare ascunsă.
date = {'deschidere','inchidere','volum' (unități): DataFrame zi UTC × 'PF_…'; 'finantare': DataFrame zi × 'PF_…' = finanțarea BINANCE a aceleiași monede, suma plăților din (zi 00:00, zi+1 00:00], fracție plătită de LONG;
        'pozitii' (opțional): {simbol: pondere} pozițiile de acum, după mișcarea prețului; 'acoperire' (opțional): partea de BTC ținută numai ca acoperire}
tinte(date, zi): tot ce folosește e dinainte de zi 00:00 UTC; se execută la deschiderea zilei zi. Suma |ponderi| ≈ 1. Fără 'pozitii' dă ținta curată; cu 'pozitii' dă pozițiile noi, după banda fără tranzacții."""
import numpy as np, pandas as pd
VARIANTA = '3_F7'; BTC = 'PF_XBTUSD'; VMIN, NMAX, NIESIRE, MINIST, PLAFON, BANDA, MINP = 25000., 100, 120, 30, .10, .5, 10

def _rang(x, m):
    z = np.full(len(x), np.nan); n = int(m.sum())
    if n >= MINP: z[m] = (pd.Series(x[m]).rank(method='average').to_numpy() - (n + 1) / 2) / n
    return z
def _ponderi(z, sig, be):
    w = np.zeros(len(z)); i = np.where(~np.isnan(z))[0]
    if len(i) < MINP: return w
    q = sig[i]; md = np.median(q); x = -z[i] / np.clip(q, .5 * md, 3 * md); b = be[i]
    for _ in range(3):
        l, s = x > 0, x < 0; bl, bs = (x[l] * b[l]).sum(), (-x[s] * b[s]).sum()
        if bl <= 0 or bs <= 0: return w
        x = np.where(l, x / bl, x / bs); x = np.clip(x / np.abs(x).sum(), -PLAFON, PLAFON)
    w[i] = x; return w
def _stare(date, zi):
    c = date['inchidere']; S = list(c.columns); z = pd.date_range(c.index[0], zi - pd.Timedelta(days=1), freq='D'); C, O, V = (date[k].reindex(index=z, columns=S).to_numpy('float64') for k in ('inchidere', 'deschidere', 'volum')); V = np.nan_to_num(V * C)
    T, N = C.shape; salt = np.zeros((T, N), bool); salt[1:] = np.nan_to_num(np.abs(np.log(O[1:] / C[:-1])) > np.log(1.5), nan=0).astype(bool); R = np.full((T, N), np.nan); R[1:] = C[1:] / C[:-1] - 1; R[salt] = np.nan
    return S, z, C, V, R, salt
def _univers(C, V, R, salt):
    """Universul la deschiderea fiecărei zile de după prima (rândul t = ce se știe după închiderea zilei t), cu intrare la locul 100 și ieșire la 120."""
    r = pd.DataFrame(R); sig = r.rolling(30, min_periods=20).std().to_numpy(); med = pd.DataFrame(V).rolling(30, min_periods=20).median().to_numpy(); ist = pd.DataFrame(~np.isnan(C)).rolling(MINIST + 1, min_periods=1).sum().to_numpy(); sr = pd.DataFrame(salt).rolling(30, min_periods=1).max().to_numpy() > 0
    el = ~np.isnan(C) & (V > 0) & (ist >= MINIST) & (med >= VMIN) & (sig > 0) & ~sr; U = np.zeros(el.shape, bool); inn = np.zeros(el.shape[1], bool)
    for t in range(len(el)):
        m = np.where(el[t], med[t], -1); rg = np.empty(len(m), int); rg[np.argsort(-m, kind='stable')] = np.arange(1, len(m) + 1); inn = el[t] & ((rg <= NMAX) | (inn & (rg <= NIESIRE))); U[t] = inn
    return U, sig
def tinte(date, zi, varianta=VARIANTA):
    zi = pd.Timestamp(zi).normalize(); S, z, C, V, R, salt = _stare(date, zi); ib = S.index(BTC); U, sig = _univers(C, V, R, salt); u, s = U[-1], sig[-1]
    r = pd.DataFrame(R[-90:]); b = r[ib]; ok = b.notna().sum() >= 30; be = (r.apply(lambda x: x.cov(b) if (x.notna() & b.notna()).sum() >= 30 else np.nan) / b.var()).to_numpy() if ok else np.full(len(S), np.nan); be = np.clip(.5 + .5 * np.where(np.isnan(be), 1., be), .3, 2.); be[ib] = 1.
    F = date['finantare'].reindex(index=z, columns=S).to_numpy('float64'); m = lambda k: np.round(F[-k:].mean(axis=0), 9)              # NaN dacă lipsește o zi
    def rg(x): return _rang(x, u & ~np.isnan(x))
    if varianta == '5_FM':
        Rk = [rg(m(k)) for k in (1, 3, 7, 14)]; zz = rg(np.round(sum(Rk) / 4, 9))
    elif varianta == '6_FS7': zz = rg(np.round(m(7) - m(60), 9))
    else: zz = rg(m({'1_F1': 1, '2_F3': 3, '3_F7': 7, '4_F14': 14}[varianta]))
    w = _ponderi(zz, s, be); poz = date.get('pozitii')
    if poz is None:
        h = -(w * be).sum(); w = w.copy(); w[ib] += h if abs(h) > .01 else 0; return {k: float(x) for k, x in zip(S, w) if x != 0}
    h0 = float(date.get('acoperire', 0.)); n = np.array([float(poz.get(k, 0.)) for k in S]); n[ib] -= h0; ban = BANDA / max(int(u.sum()), 1); d = w - n; ies = ~u & (n != 0); n = n + np.where(ies, -n, np.where((np.abs(d) > ban) & u, d, 0.)); ht = -(n * be).sum(); h = ht if abs(ht - h0) > .01 else h0
    date['acoperire_noua'] = h; n[ib] += h; return {k: float(x) for k, x in zip(S, n) if x != 0}
