"""ARBITRAJ DE FINANȚARE KRAKEN - OKX EUROPE (varianta 8_A14L). Modul pentru aplicație, numai bani virtuali, numai în umbră: varianta a fost adăugată după DEV. Funcții pure: fără fișiere, fără rețea, fără stare ascunsă.

tinte(date, zi) hotărăște la zi 00:00 UTC, numai din zile dinainte de zi. date (coloane = moneda sau acțiunea: 'BTC', 'NVDA', …):
  'fin_kraken', 'fin_okx'      DataFrame zi UTC × bază: finanțarea plătită de LONG în ziua d (Kraken: suma ratelor orare relative; OKX: suma ratelor realizate din (d 00:00, d+1 00:00])
  'volum_kraken_usd', 'volum_okx_usd'   DataFrame zi × bază (NaN înainte de listare)
  'spread_kraken_pb', 'spread_okx_pb'   {bază: pb}        'zile_listate' {bază: cele mai puține zile de la listare pe cele două burse}
  'deschise' {bază: parte din cont, cu semn: + = LONG Kraken / SHORT OKX}        'oprit' (din răspunsul de ieri)
  opționale: 'pret_departat' {bază: True dacă bursele stau de 24 de ore la peste 3% una de alta}, 'executabil' {bază: False dacă una din burse nu tranzacționează acum}, 'exclude' (implicit contractele dinainte de listare la bursă)
Răspuns: {'perechi': {bază: {'kraken', 'okx' (părți din cont, semne opuse), 'marja_kraken', 'marja_okx', 'actiune', 'diferenta_14z_an'}}, 'inchide': {bază: motiv}, 'oprit', 'capital_folosit'}"""
import numpy as np, pandas as pd
N, H, CAP, RISC, PARTE, NMAX, PMAX, LOCURI, BANDA = 14, 30, .8, .04, .25, 25, .05, 8, .30
VMIN, SPREAD_MAX, ZILE_LISTARE, COMISION, ALUNECARE = 1e5, 20., 14, 5., 1.
EXCLUSE = ('ANTHROPIC', 'OPENAI')                                        # contracte dinainte de listare: indicele diferă între burse (a stat și cu 18% diferență)
def cost_latura(spread_pb): return (COMISION + spread_pb / 2 + ALUNECARE) / 1e4
def tinte(date, zi):
    zi = pd.Timestamp(zi).normalize(); fk, fo = date['fin_kraken'], date['fin_okx']; excl = date.get('exclude', EXCLUSE); B = [b for b in fk.columns if b in fo.columns and b not in excl]; desc = {b: float(v) for b, v in date.get('deschise', {}).items() if v}; zile = pd.date_range(zi - pd.Timedelta(days=N), periods=N)
    d = fo.reindex(index=zile, columns=B).to_numpy('float64') - fk.reindex(index=zile, columns=B).to_numpy('float64'); m = np.where(np.isnan(d).any(0), np.nan, np.nan_to_num(d).mean(0) * 365); z30 = pd.date_range(zi - pd.Timedelta(days=30), periods=30)
    def lichid(x): x = x.reindex(index=z30, columns=B).to_numpy('float64'); return np.array([np.isfinite(c).sum() >= 10 and np.median(c[np.isfinite(c)]) >= VMIN for c in x.T])
    sk, so = (np.array([date[k].get(b, np.inf) for b in B], float) for k in ('spread_kraken_pb', 'spread_okx_pb')); sk, so = np.nan_to_num(sk, nan=np.inf), np.nan_to_num(so, nan=np.inf); U = lichid(date['volum_kraken_usd']) & lichid(date['volum_okx_usd']) & (sk <= SPREAD_MAX) & (so <= SPREAD_MAX) & np.array([date['zile_listate'].get(b, 0) >= ZILE_LISTARE for b in B]); ok = U & ~np.isnan(m)
    q = np.array([desc.get(b, 0.) for b in B]); s = np.sign(q); sg = np.where(s != 0, s, np.sign(np.nan_to_num(m))); v = sg * m; ies = RISC * CAP; prag = ies + 2 * (cost_latura(sk) + cost_latura(so)) * 365 / H; rau = np.array([bool(date.get('pret_departat', {}).get(b, False)) for b in B]); exe = np.array([bool(date.get('executabil', {}).get(b, True)) for b in B])
    with np.errstate(invalid='ignore'): tine = (s != 0) & ok & (v >= 0) & ~rau; cand = (s == 0) & ok & (v > prag) & ~rau
    oprit = bool(date.get('oprit', False)); x = (s * m)[s != 0]
    if len(x) and np.isfinite(x).any() and np.nanmean(x) < ies: oprit = True
    if oprit and cand.any() and np.nanmean(v[cand]) > ies and not (s != 0).any(): oprit = False
    motiv = {}
    for j in np.where((s != 0) & ~tine)[0]: motiv[B[j]] = 'date lipsă' if np.isnan(m[j]) else 'lichiditate sau spread' if not U[j] else 'prețurile celor două burse s-au depărtat' if rau[j] else 'diferența medie pe 14 zile s-a întors'
    if oprit:
        for j in np.where(tine)[0]: motiv[B[j]] = 'frâna pe tot: diferența medie pe 14 zile sub 3,2% pe an'
        tine[:] = False; cand[:] = False
    i = np.where(cand)[0]; i = i[np.argsort(-(v - prag)[i], kind='stable')[:max(NMAX - int(tine.sum()), 0)]]; tinta = tine.copy(); tinta[i] = True; n = int(tinta.sum()); w = min(PMAX, PARTE / max(LOCURI, n)) / CAP if n else 0.; R = {}
    for j in np.where(tinta)[0]:
        if q[j] == 0 and not exe[j]: continue
        muta = q[j] == 0 or (exe[j] and abs(abs(q[j]) / w - 1) > BANDA); p = sg[j] * w if muta else q[j]
        R[B[j]] = {'kraken': p, 'okx': -p, 'marja_kraken': .4 * abs(p), 'marja_okx': .4 * abs(p), 'actiune': 'deschide' if q[j] == 0 else 'ajustează' if muta else 'ține', 'diferenta_14z_an': float(m[j])}
    for b in desc:
        if b not in B: motiv[b] = 'piață exclusă sau fără date'
    return {'perechi': R, 'inchide': motiv, 'oprit': oprit, 'capital_folosit': sum(abs(x['kraken']) * CAP for x in R.values())}
def mutare_bani(marja_kraken, marja_okx, valoare_kraken, valoare_okx, prag=.20):
    """Câți bani se mută și încotro când marja unei burse scade sub 20% din valoarea picioarelor ei: (direcție, sumă) sau None. Se egalează cele două."""
    rk, ro = marja_kraken / max(valoare_kraken, 1e-9), marja_okx / max(valoare_okx, 1e-9)
    if min(rk, ro) >= prag: return None
    x = (marja_kraken + marja_okx) / 2; return ('OKX -> Kraken', x - marja_kraken) if rk < ro else ('Kraken -> OKX', x - marja_okx)
def finantare_okx_pe_zi(raspuns):
    """Răspunsul public OKX funding-rate-history ({'data': [{'fundingTime', 'realizedRate'}, …]}) -> serie zi UTC: suma plăților din (d 00:00, d+1 00:00]."""
    x = [(int(a['fundingTime']), float(a['realizedRate'])) for a in raspuns.get('data', []) if a.get('realizedRate') not in (None, '')]
    if not x: return pd.Series(dtype=float)
    s = pd.Series([b for _, b in x], index=pd.to_datetime([a for a, _ in x], unit='ms')).sort_index(); s = s[~s.index.duplicated()]; return s.groupby((s.index.round('min') - pd.Timedelta(minutes=1)).floor('D')).sum()
