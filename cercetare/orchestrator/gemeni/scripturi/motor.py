"""Motorul temei GEMENI: o pereche (două sau trei picioare), o grilă de timp, regula unică din protocol. Fără citire de fișiere; numai tablouri.
Poziția p = +1: LONG piciorul A, SHORT restul (după semnul ponderii); −1 invers. Totul în pb din valoarea piciorului A la intrare (N)."""
import numpy as np, pandas as pd
COM_IMEDIAT, ALUN, COM_ASTEPT = 5.0, 1.0, 2.0            # pb pe latură

def reper(t, x, W_ore, pas_s):
    """m și sigma pe ultimele W ore, refăcute la fiecare oră întreagă, numai din x cu t < ora aceea. t în secunde. Întoarce tablouri pe grilă."""
    n = len(t); m = np.full(n, np.nan); s = np.full(n, np.nan); ok = np.isfinite(x); tt, xx = t[ok], x[ok]
    if len(tt) == 0: return m, s
    ore = np.arange((t[0] // 3600) * 3600, t[-1] + 3600, 3600); a = np.searchsorted(tt, ore - W_ore * 3600, 'left'); b = np.searchsorted(tt, ore, 'left'); mo = np.full(len(ore), np.nan); so = mo.copy(); nmin = max(8, int(.5 * W_ore * 3600 / pas_s))
    for i in range(len(ore)):
        if b[i] - a[i] < nmin: continue
        w = xx[a[i]:b[i]]; q = np.median(w); mo[i] = q; so[i] = 1.4826 * np.median(np.abs(w - q))
    k = np.clip(((t - ore[0]) // 3600).astype(int), 0, len(ore) - 1); return mo[k], so[k]

def finantare_la(t, ore, rata):
    """Rata orei în curs la fiecare t (lipsă = 0) și media ultimelor 24 h, ambele cunoscute la t."""
    s = pd.Series(np.asarray(rata, float), index=ore); med = s.rolling(24, min_periods=6).mean().to_numpy(); k = np.searchsorted(ore, t, 'right') - 1; ok = k >= 0; r = np.zeros(len(t)); f = np.zeros(len(t)); r[ok] = np.nan_to_num(s.to_numpy()[k[ok]]); f[ok] = np.nan_to_num(med[k[ok]]); return r, f

class Picior:
    """bid, ask pe grilă (NaN = fără cotație), rata = finanțarea orei, fmed = media 24 h, w = ponderea față de N la fiecare moment (semn: + LONG când p=+1), vol_ora = volatilitatea pe oră (pb)."""
    def __init__(s, nume, bid, ask, rata, fmed, w, vol_ora=100.0, pas_s=300):
        s.nume, s.bid, s.ask, s.rata, s.fmed = nume, np.asarray(bid, float), np.asarray(ask, float), rata, fmed; s.w = np.broadcast_to(np.asarray(w, float), len(s.bid)); s.mij = (s.bid + s.ask) / 2
        jum = (s.ask - s.bid) / (s.ask + s.bid) * 1e4; s.jum = jum; z = int(max(12, 86400 // pas_s)); s.hs = pd.Series(jum).rolling(z, min_periods=6).median().shift(1).bfill().to_numpy(); s.vol = np.broadcast_to(np.asarray(vol_ora, float), len(s.bid))
def formula(hs, vol): return 2.85 + .40 * 2 * hs + .0065 * vol                                   # pb pe latură: ordin care așteaptă, măsurat de EXECUȚIE

def ruleaza(t, x, L, W, k, pas_s, cost='imediat', stres=1.0, prag_net=5.0, stop_min=150.0, stop_mult=3.0, paza=500.0, pas_exec=1, m=None, s=None, bun=None, resetari=None, max_intarziere_s=3600, intrari=None):
    """Regula unică din protocol. x = semnalul pe grilă; L = lista picioarelor (primul = A, w=1). resetari = indicii de grilă la care ponderile se aduc din nou la w (oglinda SOX; coșurile nu).
    cost: 'imediat' = bid/ask + 6 pb; 'formula' = la mijloc + formula de așteptare. Execuția pe tranzacții reale se face după aceea, în executie.py, pe aceleași momente.
    intrari: listă de (i, p, durata_pasi) pentru martorul M1 (intră fără semnal, iese după durata dată)."""
    n = len(t)
    if m is None: m, s = reper(t, x, W, pas_s)
    d, sg = 1e4 * (x - m), 1e4 * s; viu = np.isfinite(x)
    for q in L: viu &= np.isfinite(q.mij) & (q.bid > 0)
    if bun is not None: viu &= bun
    F = -sum(q.w * q.fmed for q in L) * 1e4 * W                                                   # finanțarea așteptată pe W ore pentru p=+1
    if cost == 'formula': CT = 2 * stres * sum(np.abs(q.w) * formula(q.hs, q.vol) for q in L)
    else: CT = 2 * stres * sum(np.abs(q.w) * (COM_IMEDIAT + ALUN + q.hs) for q in L)
    R = []; i = 0; liber = -1; rs = np.zeros(n, bool)
    if resetari is not None: rs[np.asarray(resetari, int)] = True
    lista = None if intrari is None else list(intrari); kk = 0
    while i < n - 1:
        if lista is None:
            if not (viu[i] and np.isfinite(d[i]) and np.isfinite(sg[i]) and t[i] >= liber): i += 1; continue
            p = -1 if d[i] > 0 else 1; castig = abs(d[i]) + p * F[i]
            if abs(d[i]) < k * sg[i] or castig - CT[i] < prag_net or abs(d[i]) > paza: i += 1; continue
        else:
            if kk >= len(lista): break
            i, p, dur = lista[kk]; kk += 1; castig = 1e9
            if i >= n - 2: continue
        e = i + pas_exec
        while e < n and not viu[e]: e += 1
        if e >= n - 1: break
        if t[e] - t[i] > max_intarziere_s and lista is None: i = e; continue
        w = [float(q.w[e]) for q in L]; P0 = [q.mij[e] for q in L]
        if cost == 'imediat': cin = stres * sum(abs(w[a]) * (COM_IMEDIAT + ALUN + L[a].jum[e]) for a in range(len(L)))
        else: cin = stres * sum(abs(w[a]) * formula(L[a].hs[e], L[a].vol[e]) for a in range(len(L)))
        stop = max(stop_min, stop_mult * castig) if lista is None else 1e12; rau = 0.; rauz = np.nan; fin = 0.; real = 0.; creb = 0.; j = e; motiv = 'final'; pend = False
        while j < n - 1:
            j += 1; dt = (t[j] - t[j - 1]) / 3600.0; fin += -p * sum(w[a] * L[a].rata[j - 1] for a in range(len(L))) * dt * 1e4
            pend = pend or bool(rs[j])                                                            # o readucere căzută pe o clipă fără cotație se face la prima cotație bună
            if not viu[j]: continue
            g = real + p * sum(w[a] * (L[a].mij[j] / P0[a] - 1) for a in range(len(L))) * 1e4
            if pend:                                                                              # readucere la ponderile de acum
                pend = False; wn = [float(q.w[j]) for q in L]; creb += stres * sum(abs(wn[a] - w[a] * L[a].mij[j] / P0[a]) * (COM_IMEDIAT + ALUN + L[a].jum[j]) for a in range(len(L))); real = g; w = wn; P0 = [q.mij[j] for q in L]
            if g < rau: rau = g; rauz = abs(d[j]) / sg[j] if np.isfinite(d[j]) and sg[j] > 0 else np.nan
            if lista is not None:
                if j - e >= dur: motiv = 'durata'; break
                continue
            if g + fin <= -stop: motiv = 'stop'; break
            if np.isfinite(d[j]) and (-p * d[j]) + p * F[j] <= 0: motiv = 'tinta'; break
        q = j
        if motiv != 'final':
            q = min(j + pas_exec, n - 1)
            while q < n - 1 and not viu[q]: q += 1
            fin += -p * sum(w[a] * L[a].rata[j] for a in range(len(L))) * (t[q] - t[j]) / 3600.0 * 1e4
        while q > e and not viu[q]: q -= 1
        g = real + p * sum(w[a] * (L[a].mij[q] / P0[a] - 1) for a in range(len(L))) * 1e4
        if cost == 'imediat': cou = stres * sum(abs(w[a]) * (COM_IMEDIAT + ALUN + L[a].jum[q]) for a in range(len(L)))
        else: cou = stres * sum(abs(w[a]) * formula(L[a].hs[q], L[a].vol[q]) for a in range(len(L)))
        R.append((t[i], t[e], t[q], p, d[i], abs(d[i]) / max(sg[i], 1e-9), castig, CT[i], g, fin, cin + cou + creb, g + fin - cin - cou - creb, (t[q] - t[e]) / 3600.0, rau, rauz, motiv, i, e, q, j, creb)); i = (q + 1 if q > i else i + 1) if lista is None else i
        if motiv == 'stop': liber = t[q] + W * 3600
    return pd.DataFrame(R, columns=['t_semnal', 't_intrare', 't_iesire', 'p', 'abatere_pb', 'z', 'asteptat_pb', 'cost_ast_pb', 'brut_pb', 'finantare_pb', 'cost_pb', 'net_pb', 'ore', 'cel_mai_rau_pb', 'z_rau', 'motiv', 'i', 'e', 'q', 'j', 'readucere_pb'])

def t_pe_zile(T, col='net_pb'):
    """t al mediei pe tranzacție, cu tranzacțiile strânse pe ziua intrării."""
    if len(T) < 3: return np.nan
    z = pd.to_datetime(T.t_intrare, unit='s').dt.floor('D'); m = T[col].mean(); e = (T[col] - m).groupby(z).sum(); G = len(e)
    if G < 3: return np.nan
    v = (e ** 2).sum() * G / (G - 1); return float(m * len(T) / np.sqrt(v)) if v > 0 else np.nan
def sumar(T, luni):
    if not len(T): return dict(n=0)
    return dict(n=len(T), pe_luna=round(len(T) / luni, 1), brut=round(T.brut_pb.mean(), 1), fin=round(T.finantare_pb.mean(), 1), cost=round(T.cost_pb.mean(), 1), net=round(T.net_pb.mean(), 1), sd=round(T.net_pb.std(), 1), med=round(T.net_pb.median(), 1), plus=round(100 * (T.net_pb > 0).mean()), t=round(t_pe_zile(T), 2), t_brut=round(t_pe_zile(T, 'brut_pb'), 2), ore=round(T.ore.median(), 1), rau=round(T.cel_mai_rau_pb.min(), 0), zmax=round(T.z.max(), 1), suma=round(T.net_pb.sum(), 0), stopuri=int((T.motiv == 'stop').sum()))
