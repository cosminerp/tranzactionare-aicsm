"""Q3: diferențe de preț între burse la oră. Intrare la deschiderea orei următoare, numai ore în care s-au tranzacționat amândouă; ieșire la revenire sau după 48 de ore; cost imediat pe 4 execuții."""
from doua_burse_date import *
def tranzactii(M, B, k=1.5, stres=1., pana=None, din=DEV0):
    h = M['ko'].index; R = []; zf = {b: (M['fo'][b] - M['fk'][b]).fillna(0) for b in B}
    for b in B:
        if not (SPO[b] <= 20 and SPK[b] <= 20): continue
        kv, ov = np.nan_to_num(M['kv'][b].to_numpy()), np.nan_to_num(M['ov'][b].to_numpy()); viu = (kv > 0) & (ov > 0); x = np.where(viu, np.log(M['oc'][b].to_numpy() / M['kc'][b].to_numpy()), np.nan); s = pd.Series(x); ref = s.rolling(168, min_periods=72).median().to_numpy(); zz = x - ref; C = 2 * (cost_pf(SPO[b]) + cost_pf(SPK[b])) * stres; prag = k * 2 * (cost_pf(SPO[b]) + cost_pf(SPK[b])); med = pd.Series(np.where(viu, 1., 0.)).rolling(168).mean().to_numpy(); vol = (pd.Series(np.minimum(kv, ov)).rolling(168).sum() / 7).to_numpy(); lo, lk = np.log(M['oo'][b].to_numpy()), np.log(M['ko'][b].to_numpy()); i = max(h.get_indexer([din])[0], 72); fin = len(h) - 2 if pana is None else h.get_indexer([pana + pd.Timedelta(hours=23)])[0] - 1
        while i <= fin:
            if np.isfinite(zz[i]) and abs(zz[i]) > prag and viu[i + 1] and vol[i] >= 1e5:
                sg = -np.sign(zz[i]); e = i + 1; j = e; prag_ies = .25 * 2 * (cost_pf(SPO[b]) + cost_pf(SPK[b]))
                while j < len(h) - 2 and not (np.isfinite(zz[j]) and zz[j] * -sg <= prag_ies) and j - e < 48: j += 1
                x_ = j + 1
                while x_ < len(h) - 1 and not viu[x_]: x_ += 1
                g = sg * ((lo[x_] - lo[e]) - (lk[x_] - lk[e])); d = h[e].floor('D'); f = -sg * float(zf[b].get(d, 0.)) * (x_ - e) / 24
                R.append((h[i], b, 1e4 * zz[i], 1e4 * g, 1e4 * f, 1e4 * C, x_ - e, 1e4 * (g + f - C), 1e4 * abs(zz[i]) - 1e4 * abs((lo[e] - lk[e]) - ref[i]))); i = x_
            else: i += 1
    return pd.DataFrame(R, columns=['semnal', 'baza', 'abatere_pb', 'brut_pb', 'finantare_pb', 'cost_pb', 'ore', 'net_pb', 'pierdut_pana_la_executie_pb'])
def sumar(T, a, b):
    x = T[(T.semnal >= a) & (T.semnal < b + pd.Timedelta(days=1))]
    if not len(x): return {'tranzactii': 0}
    g = x.groupby(x.semnal.dt.floor('D')).net_pb.sum().reindex(pd.date_range(a, b), fill_value=0.); return {'tranzactii': len(x), 'piete': int(x.baza.nunique()), 'abatere_medie_pb': round(float(x.abatere_pb.abs().mean()), 1), 'brut_mediu_pb': round(float(x.brut_pb.mean()), 1), 'cost_mediu_pb': round(float(x.cost_pb.mean()), 1), 'net_mediu_pb': round(float(x.net_pb.mean()), 1), 'net_median_pb': round(float(x.net_pb.median()), 1), 'castigatoare_pct': round(100 * float((x.net_pb > 0).mean())), 'ore_medii': round(float(x.ore.mean()), 1), 't_pe_zile': round(nw_t(g, 3), 2), 'pierdut_pana_la_executie_pb': round(float(x.pierdut_pana_la_executie_pb.mean()), 1)}

# ---------- varianta corectă: în datele Kraken deschiderea barei = închiderea precedentă, deci prețul de execuție trebuie luat din tranzacții de DUPĂ semnal ----------
def executii(b):
    """Tranzacțiile reale Kraken ale pieței (formator/): timp ms, preț, partea agresorului (B = a cumpărat, S = a vândut), marcaj."""
    f = D + f'formator/{KR[b]}_executii.csv.gz'
    if not os.path.exists(f): return None
    t = pd.read_csv(f, usecols=['ts', 'pret', 'taker', 'marcaj']).sort_values('ts', kind='stable'); t = t[t.ts < TAIERE.value // 10**6]
    if b in SPLITURI: k, tk, _ = SPLITURI[b]; m = t.ts < tk.value // 10**6; t.loc[m, ['pret', 'marcaj']] /= k
    return t
def executie_reala(T, M, stres=1., asteapta_min=60):
    """Pentru fiecare semnal din T: pe Kraken intrăm la prețul primei tranzacții reale de după semnal, făcute de un agresor de aceeași parte cu noi (plătim deci spreadul), pe OKX la prima tranzacție a orei următoare + jumătate de spread. Ieșirea la fel."""
    R = []; h = M['ko'].index
    for b, G in T.groupby('baza'):
        e = executii(b)
        if e is None or not len(e): continue
        t, p = e.ts.to_numpy(), e.pret.to_numpy(); mk = e.marcaj.to_numpy(); ib, is_ = np.where(e.taker.to_numpy() == 'B')[0], np.where(e.taker.to_numpy() == 'S')[0]; tb, ts_ = t[ib], t[is_]; cf = (5 + 1) / 1e4 * stres; co = cost_pf(SPO[b], stres); oo = M['oo'][b].to_numpy()
        for r in G.itertuples():
            t0 = (r.semnal + pd.Timedelta(hours=1)); t1 = t0 + pd.Timedelta(hours=int(r.ore)); a, z = t0.value // 10**6, t1.value // 10**6
            if a < t[0]: continue
            sg = 1 if r.abatere_pb < 0 else -1                      # +1: LONG OKX / SHORT Kraken (OKX e ieftin)
            def prima(cand, cump):
                X, I = (tb, ib) if cump else (ts_, is_); k = np.searchsorted(X, cand); return (p[I[k]], (X[k] - cand) / 6e4) if k < len(X) and X[k] - cand <= asteapta_min * 6e4 else (np.nan, np.nan)
            k_in, d1 = prima(a, sg < 0); k_out, d2 = prima(z, sg > 0); i0, i1 = h.get_loc(t0), h.get_loc(t1) if t1 in h else -1; o_in, o_out = oo[i0], oo[i1] if i1 >= 0 else np.nan; j = np.searchsorted(t, a) - 1; m_in = mk[j] if j >= 0 else np.nan
            if not np.isfinite(k_in * k_out * o_in * o_out): R.append((r.semnal, b, r.abatere_pb, np.nan, np.nan, np.nan, np.nan, np.nan)); continue
            g = sg * (np.log(o_out / o_in) - np.log(k_out / k_in)); R.append((r.semnal, b, r.abatere_pb, 1e4 * g, 1e4 * (g - 2 * cf - 2 * co), d1, d2, 1e4 * sg * (np.log(k_in / o_in) + 0)))
    return pd.DataFrame(R, columns=['semnal', 'baza', 'abatere_pb', 'brut_pb', 'net_pb', 'asteptare_intrare_min', 'asteptare_iesire_min', 'x'])
def la_inchiderea_urmatoare(M, B, k=1.5, pana=None, din=DEV0):
    """Aceeași regulă, dar intrarea și ieșirea la ÎNCHIDEREA orei de după semnal, pe amândouă bursele (o tranzacție de după semnal pe fiecare)."""
    X = dict(M); X['ko'] = M['kc'].where(M['kv'] > 0).bfill(limit=6); X['oo'] = M['oc'].where(M['ov'] > 0).bfill(limit=6); return tranzactii(X, B, k, pana=pana, din=din)
