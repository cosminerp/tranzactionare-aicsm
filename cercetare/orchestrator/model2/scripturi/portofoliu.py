"""Portofoliul PROP al Model2: ponderi proportionale cu scorul, invers volatilitatii, neutru in dolari, la beta BTC si la beta pietei, cu banda dupa costul real. Functii pure."""
import numpy as np
IC0 = .05                                              # corelatia presupusa DINAINTE (protocol), folosita numai pentru latimea benzii
def standard(s, tai=2.5):
    z = (s - s.mean()) / (s.std() + 1e-12); z = np.clip(z, -tai, tai); return z - z.mean()
def amesteca(*S):                                      # media scorurilor standardizate in zi (MIX)
    return sum(standard(s) for s in S)
def factor_rezidual(e, i, d, vol, zile=120, minim=45):
    """Primul factor comun al reziduurilor (dupa BTC, ETH si media pietelor) pe ultimele 120 de zile; incarcatura fiecarei piete in unitati de randament. e = rezidual_zi(..) taiat la +-5. Piete cu mai putin de 45 de zile: 0."""
    x = e[max(0, d - zile + 1):d + 1][:, i]; ok = np.isfinite(x).sum(0) >= minim; o = np.zeros(len(i))
    if ok.sum() < 20: return o
    x = np.nan_to_num(x[:, ok]).astype(float); x = x - x.mean(1, keepdims=True); v = np.linalg.svd(x, full_matrices=False)[2][0]; o[ok] = v * np.sqrt(ok.sum()); return o * vol[d, i]
def conditii(b1, bm, b2, inc):
    """coloanele fata de care portofoliul e neutru: dolari, beta BTC, beta pietei, beta ETH (partea independenta de BTC), factorul comun al reziduurilor"""
    return np.stack([np.ones(len(b1)), np.nan_to_num(b1, nan=1.), np.nan_to_num(bm, nan=1.), np.nan_to_num(b2), inc], 1).astype(float)
def pondere_tinta(z, vol, G, plafon=3.):
    """w = (z - G t)/vol, cu G'w = 0; |w| <= plafon/n; expunere bruta 1. Intoarce (w, k): k = cat valoreaza o unitate de z x (1/vol)."""
    n = len(z); D = 1 / vol; GD = G * D[:, None]; A = G.T @ GD; A = A + 1e-9 * np.trace(A) * np.eye(G.shape[1]); w = D * (z - G @ np.linalg.solve(A, GD.T @ z)); g = np.abs(w).sum()
    if g <= 0: return w * 0, 0.
    k = 1 / g; w = w * k; cap = plafon / n
    for _ in range(4):
        w = np.clip(w, -cap, cap); w = w - GD @ np.linalg.solve(A, G.T @ w); g = np.abs(w).sum(); w = w / g; k = k / g
    return np.clip(w, -cap * 1.05, cap * 1.05), k
S2 = .016                                              # cat se misca pe zi (varianta) un scor mediat pe 7 zile
def latime_banda(cost, vol, H): return (1.5 * cost * S2 / (vol * IC0 / np.sqrt(H))) ** (1 / 3)      # jumatate de banda, in unitati de z (legea radacinii cubice)
def netezeste(Z, k=7):
    """media pe ultimele k zile a scorului standardizat (zilele lipsa se sar)"""
    ok = np.isfinite(Z); a = np.cumsum(np.where(ok, Z, 0), 0, dtype=float); b = np.cumsum(ok, 0); a[k:] -= a[:-k].copy(); b[k:] -= b[:-k].copy(); return np.where(ok, a / np.maximum(b, 1), np.nan)
def pas(w_tinta, k, w_det, cost, vol, H):
    """Muta numai ce iese din banda, pana la marginea ei. cost = fractie pe latura."""
    b = latime_banda(cost, vol, H) * k / vol; d = w_tinta - w_det; return np.where(np.abs(d) > b, w_tinta - np.sign(d) * b, w_det)
def taie_20_20(z, vol, q=.2):                           # portofoliul modelului A: 20% sus LONG, 20% jos SHORT, invers volatilitatii
    n = len(z); m = max(1, int(round(q * n))); o = np.argsort(z, kind='stable'); w = np.zeros(n); L, S = o[-m:], o[:m]; w[L] = .5 / vol[L] / (1 / vol[L]).sum(); w[S] = -.5 / vol[S] / (1 / vol[S]).sum(); return w

def simuleaza(Z, U, UX, R, vol, b1, bm, cost, d0, d1, H=13., f=None, mod='PROP', minim=20, banda=True, plafon=3., intarziere=0, felii=7, b2=None, inc=None):
    """Z(d, idx) -> scoruri; U = universul la decizia d; UX = universul largit pentru pozitiile deja detinute. Randul t = d+1 (executie la deschiderea lui t).
    f = finantarea zilnica platita de LONG (matrice), NaN = necunoscuta (atunci 10% pe an LONG, 0 SHORT)."""
    n, N = R.shape; w = np.zeros(N); O = np.zeros((n, 12)); W = np.zeros((n, N), np.float32); ist = []
    for d in range(d0, d1):
        t = d + 1 + intarziere
        if t >= n: break
        ex = np.isfinite(R[t]); idx = np.flatnonzero((U[d] | (UX[d] & (w != 0))) & ex); wn = np.zeros(N)
        if len(idx) >= minim:
            z = Z(d, idx); ok = np.isfinite(z)
            if ok.sum() >= minim:
                idx = idx[ok]; z = z[ok]; v = vol[d, idx]
                if mod == 'PROP':
                    z = standard(z); wt, k = pondere_tinta(z, v, conditii(b1[d, idx], bm[d, idx], b2[d, idx], inc[d, idx]), plafon); wn[idx] = pas(wt, k, w[idx], cost[d, idx], v, H) if banda else wt
                else:
                    x = np.zeros(N); x[idx] = taie_20_20(z, v); ist.append(x); ist = ist[-felii:]; wn = np.sum(ist, 0) / felii; wn[~ex] = 0
        dw = np.abs(wn - w); c = np.nansum(dw * np.where(np.isfinite(cost[d]), cost[d], .0025)); r = np.where(ex, R[t], 0.); p = wn * r
        ff = f[t] if f is not None else np.full(N, np.nan); nec = ~np.isfinite(ff); fin = -(np.where(nec, 0, ff) * wn).sum() - (np.maximum(wn, 0) * nec).sum() * .10 / 365; fin0 = -np.maximum(wn, 0).sum() * .10 / 365
        O[t] = p.sum(), c, fin, dw.sum(), np.abs(wn).sum(), wn.sum(), np.nansum(wn * np.nan_to_num(b1[d])), p[wn > 0].sum(), p[wn < 0].sum(), (wn != 0).sum(), fin0, (dw > 0).sum(); W[t] = wn; w = wn * (1 + r); w[~ex] = 0
    return O, W
COL = ['brut', 'cost', 'fin', 'rotatie', 'expunere', 'net_usd', 'beta_ex', 'brut_long', 'brut_short', 'piete', 'fin_fix', 'ordine']
