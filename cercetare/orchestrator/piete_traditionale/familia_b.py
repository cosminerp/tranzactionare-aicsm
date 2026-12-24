"""Familia B: noapte si weekend la actiunile tokenizate (perpetue Kraken). Alegere: pana la 31.08.2026. Seiful (septembrie-decembrie 2026) NU se afiseaza aici."""
from baza_trad import *
UNI_ALEGERE = ['AAPLX', 'NVDAX', 'TSLAX', 'GOOGLX', 'MSTRX', 'CRCLX', 'HOODX', 'SPYX', 'QQQX', 'COINX', 'METAX', 'AMZNX']; UNI_SEIF = UNI_ALEGERE + ['SNDK', 'MU', 'INTC', 'NBIS', 'AMD', 'MRVL', 'PLTR', 'EWY', 'EWZ']
K = orar_kraken(); F = finantare_orara().reindex(K['o'].index); SED = sedinte_sua(); H = pd.Timedelta(hours=1)
S = ['PF_%sUSD' % x for x in UNI_SEIF]; O = K['o'][S]; V = K['vol'][S]; CC = K['c'][S]; USD = (V * CC)
VZI = USD.resample('D').sum(min_count=1).rolling(10, min_periods=5).median().shift(1)          # volum median pe 10 zile INCHEIATE inainte de zi
FC = F[S].fillna(0.0).cumsum()
def lichid(t): d = t.floor('D'); return (VZI.loc[d] >= 50_000) if d in VZI.index else pd.Series(False, index=S)
def pret(t):                                                                                  # pret la ora t = deschiderea barei t; valabil numai daca bara t are volum
    p = O.loc[t].where(V.loc[t] > 0) if t in O.index else pd.Series(np.nan, index=S); return p
def iesire(t, n=6):                                                                           # prima bara cu volum de la t incolo (cel mult n ore), altfel ultimul pret cunoscut
    p = pd.Series(np.nan, index=S); q = pd.Series(pd.NaT, index=S, dtype='datetime64[ns]')
    for k in range(n):
        u = t + k * H
        if u not in O.index: break
        m = p.isna() & (V.loc[u] > 0); p[m] = O.loc[u][m]; q[m] = u
    m = p.isna()
    if t in O.index: p[m] = O.loc[t][m]; q[m] = t
    return p, q
def finant(t0, t1): a = FC.loc[t0 - H]; return pd.Series({s: (FC.at[t1[s] - H, s] - a[s]) if pd.notna(t1[s]) else 0.0 for s in S})  # suma ratelor orare in [t0, t1)
COST = pd.Series({s: cost_latura(s) / 1e4 for s in S}); COST_A = pd.Series({s: cost_latura(s, fel='asteptare') / 1e4 for s in S})

def evenimente():
    """Un rand = o noapte (sau un weekend) x o piata: pretul la inchidere, la semnal, la executie, la iesire, finantarea pe fiecare parte."""
    R = []; z = list(SED.index)
    for a, b in zip(z[:-1], z[1:]):
        ti = SED.inch[a].floor('h'); te = (SED.desch[b] + pd.Timedelta(minutes=30)).ceil('h'); wk = (b - a).days >= 3 or b.weekday() < a.weekday()
        if ti not in O.index or te not in O.index: continue
        ts = (b - pd.Timedelta(days=1)) + 21 * H if wk else a + pd.Timedelta(days=1)           # duminica 21:00 UTC (sau ajunul zilei de luni libere) / 00:00 UTC
        L = lichid(ti); pin = pret(ti); pex, tex = iesire(te); inch = O.loc[ti]                 # pretul perpetuului la inchiderea oficiala
        f1 = finant(ti, tex)
        psem = CC.loc[ts - H].where(V.loc[ts - H] > 0); pint = pret(ts); f2 = finant(ts, tex)
        for s in S: R.append((a, b, wk, s, bool(L[s]), ti, ts, tex[s], pin[s], inch[s], psem[s], pint[s], pex[s], f1[s], f2[s]))
    return pd.DataFrame(R, columns='zi_in zi_out weekend simbol lichid t_inch t_sem t_ies p_in p_inch p_sem p_int p_ies fin_noapte fin_sem'.split())
def B1(E, cost=COST):
    x = E[E.lichid & E.p_in.notna() & E.p_ies.notna()].copy(); x['w'] = 1.0 / x.groupby('zi_out').simbol.transform('count')
    return pd.DataFrame({'brut': (x.w * (x.p_ies / x.p_in - 1)).groupby(x.zi_out).sum(), 'cost': (x.w * 2 * x.simbol.map(cost)).groupby(x.zi_out).sum(), 'finantare': -(x.w * x.fin_noapte).groupby(x.zi_out).sum(), 'expunere': x.w.groupby(x.zi_out).sum(), 'n': x.groupby('zi_out').size()}), x
def B23(E, sens, prag=.01, cost=COST):
    x = E[E.lichid & E.p_sem.notna() & E.p_int.notna() & E.p_ies.notna()].copy(); x['d'] = x.p_sem / x.p_inch - 1; x = x[x.d.abs() >= prag]; x['poz'] = sens * np.sign(x.d); n = x.groupby('zi_out').simbol.transform('count'); x['w'] = np.minimum(.2, 1.0 / n)
    r = x.p_ies / x.p_int - 1
    return pd.DataFrame({'brut': (x.w * x.poz * r).groupby(x.zi_out).sum(), 'cost': (x.w * 2 * x.simbol.map(cost)).groupby(x.zi_out).sum(), 'finantare': -(x.w * x.poz * x.fin_sem).groupby(x.zi_out).sum(), 'expunere': x.w.groupby(x.zi_out).sum(), 'n': x.groupby('zi_out').size()}), x
def B4(E, cost=COST, prag=None):                                                              # numai weekend, contra abaterii, prag = dublul costului dus-intors
    x = E[E.weekend & E.lichid & E.p_sem.notna() & E.p_int.notna() & E.p_ies.notna()].copy(); x['d'] = x.p_sem / x.p_inch - 1; x = x[x.d.abs() >= (4 * x.simbol.map(COST) if prag is None else prag)]; x['poz'] = -np.sign(x.d); n = x.groupby('zi_out').simbol.transform('count'); x['w'] = np.minimum(.2, 1.0 / n)
    r = x.p_ies / x.p_int - 1
    return pd.DataFrame({'brut': (x.w * x.poz * r).groupby(x.zi_out).sum(), 'cost': (x.w * 2 * x.simbol.map(cost)).groupby(x.zi_out).sum(), 'finantare': -(x.w * x.poz * x.fin_sem).groupby(x.zi_out).sum(), 'expunere': x.w.groupby(x.zi_out).sum(), 'n': x.groupby('zi_out').size()}), x
def zilnic(d, dela='2026-02-06', pana=None): i = pd.date_range(dela, pana or '2026-12-23', freq='D'); return d.reindex(i).fillna(0.0)
def sumar(d, pana=SFARSIT_ALEGERE_B, stres=1.0):
    d = zilnic(d)[:pana]; a = d.index[d.expunere > 0]; d = d.loc[a.min():] if len(a) else d; n = d.brut - stres * d.cost + d.finantare; sd = n.std(); c = n.cumsum()
    return {'zile': len(d), 'evenimente': int(d.n.sum()), 'brut_an_pct': round(36500 * d.brut.mean(), 1), 'cost_an_pct': round(36500 * stres * d.cost.mean(), 1), 'finantare_an_pct': round(36500 * d.finantare.mean(), 1), 'net_an_pct': round(36500 * n.mean(), 1), 'sharpe': round(float(n.mean() / sd * 365 ** .5), 2) if sd > 0 else None, 't': round(nw_t(n), 2), 't_brut': round(nw_t(d.brut), 2), 'scadere_max_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 1), 'rotatie_zi': round(float((d.expunere * 2).mean()), 3)}
if __name__ == '__main__':
    E = evenimente(); E.to_pickle(LU + 'evenimente_b.pkl'); A = E[E.zi_out <= SFARSIT_ALEGERE_B]; out = {}
    print('evenimente pana la 31.08:', len(A), 'lichide', int(A.lichid.sum()))
    for nume, (d, x) in {'B1': B1(A), 'B2': B23(A, -1), 'B3': B23(A, +1), 'B4': B4(A)}.items(): out[nume] = sumar(d); out[nume]['net_cost_x1.5'] = sumar(d, stres=1.5)['net_an_pct']; print(nume, out[nume])
    d, _ = B1(A, COST_A); out['B1_ordine_care_asteapta'] = sumar(d); print('B1 asteptare', out['B1_ordine_care_asteapta'])
    x = A[A.lichid & A.p_sem.notna() & A.p_int.notna() & A.p_ies.notna()].copy(); x['d'] = x.p_sem / x.p_inch - 1; x['r'] = x.p_ies / x.p_int - 1
    for et, q in (('toate', x), ('noapte', x[~x.weekend]), ('weekend', x[x.weekend])):
        q = q[(q.d.abs() < .3)]; 
        if len(q) < 20: continue
        X = q.d - q.d.groupby(q.zi_out).transform('mean') * 0; b = float((X * q.r).sum() / (X ** 2).sum()); e = q.r - b * X; g = (X * e).groupby(q.zi_out).sum(); se = float((g ** 2).sum() ** .5 / (X ** 2).sum())
        out['panta_' + et] = {'n': len(q), 'nopti': int(q.zi_out.nunique()), 'panta': round(b, 3), 't': round(b / se, 2), 'abatere_medie_abs_pct': round(100 * float(q.d.abs().mean()), 2)}; print(et, out['panta_' + et])
    json.dump(out, open(LU + 'rez_b_alegere.json', 'w'), ensure_ascii=False, indent=1)
