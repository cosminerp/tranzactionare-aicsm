"""Perechea neutră cu prețul spot xStock real: rulările R1-R7 din protocol_neutru.json. Câștig = unități × (mișcarea spotului - mișcarea perpetuului) + finanțare - costuri, ca parte din tot contul (capital constant)."""
from neutru_date import *
from semnal_neutru import FARA_RISC, ZILE_AMORTIZARE
A0, PLAF, LOC, MRJ, BANDA_M = .35, .10, 5, .25, .30
SPLIT = {'PF_SNDKUSD': ('2026-11-20', 8.)}                              # split 8:1: perpetuul e în unități vechi până în această zi; spotul e deja ajustat
def date_curate():
    Z = zilnic()
    for pf, (zi, k) in SPLIT.items():
        for c in ('po', 'pc', 'ph', 'pl'): x = Z[c][pf]; m = (x.index < zi) | ((x.index == pd.Timestamp(zi)) & (x > 300)); Z[c].loc[m, pf] = x[m] / k
    return Z
def univers(Z, lista=None):
    sp = spread_spot(); u = (Z['sv'].fillna(0).rolling(30, min_periods=20).median().shift(1) >= 5e4) & (Z['pv'].fillna(0).rolling(30, min_periods=20).median().shift(1) >= 1e5) & Z['sc'].shift(1).notna() & Z['pc'].shift(1).notna()
    for pf in u.columns: u[pf] &= (sp[pf] <= 20) and (lista is None or pf in lista)
    return u
def ruleaza(Z, U, cost, fmul=1., A=A0, frane=False, mereu=False, prag=FARA_RISC):
    """Întoarce: serie zilnică (câștig pe picioare, finanțare, cost), pozițiile (spot, parte din cont), jurnalul."""
    z, C = Z['z'], list(Z['so'].columns); fr = (Z['fr'] * fmul); m30 = (fr.rolling(30, min_periods=30).mean().shift(1) * 365).to_numpy(); m14 = (fr.rolling(14, min_periods=14).mean().shift(1) * 365).to_numpy(); fr = fr.fillna(0).to_numpy(); so, sc, po, pc, sn = (Z[k].to_numpy() for k in ('so', 'sc', 'po', 'pc', 'sn')); u = U.to_numpy(); N = len(C); cs = np.array([cost[p][0] for p in C]); cp = np.array([cost[p][1] for p in C]); cdi = 2 * (cs + cp)
    q = np.zeros(N); tin = np.zeros(N, bool); R = []; W = np.zeros((len(z), N)); PS = np.zeros((len(z), N)); jur = []; oprit = False
    lsc = pd.DataFrame(sc).ffill().shift(1).to_numpy(); lpc = pd.DataFrame(pc).ffill().shift(1).to_numpy(); pn = np.zeros((len(z), N))
    for t in range(len(z)):
        g0 = np.where(q != 0, q * (np.nan_to_num(so[t] - lsc[t]) - np.nan_to_num(po[t] - lpc[t])), 0.); sh0 = np.where(q != 0, -q * np.nan_to_num(po[t] - lpc[t]), 0.); des = sn[t] > 0                                     # spotul s-a tranzacționat în ziua t (piața e deschisă)
        m = m30[t]; v = u[t] & ~np.isnan(m)
        if mereu: vr = u[t]
        else:
            vr = np.where(tin, ~np.isnan(m) & (m >= prag) & u[t], v & (m > prag + cdi * 365 / ZILE_AMORTIZARE))
            if frane:
                x14 = np.nan_to_num(m14[t], nan=-1.); vr = np.where(tin, vr & (x14 >= 0), vr & (x14 > prag)); d_ = tin & (q != 0)
                if d_.any() and np.nanmean(m14[t][d_]) < prag: oprit = True
                elif oprit and vr.any() and np.nanmean(m14[t][v & (m > prag)]) > prag: oprit = False
                if oprit: vr = np.zeros(N, bool)
        nou = np.where(des, vr, tin).astype(bool); n = nou.sum(); cap = min(PLAF, A / max(LOC, n)) if n else 0.; w = cap / (1 + MRJ); val = q * np.nan_to_num(so[t]); tr = np.zeros(N)
        for i in np.where(des)[0]:
            if nou[i] and (q[i] == 0 or abs(val[i] / w - 1) > BANDA_M): tr[i] = w / so[t, i] - q[i]
            elif not nou[i] and q[i] != 0: tr[i] = -q[i]
            if nou[i] != tin[i]: jur.append((str(z[t].date()), C[i], 'intră' if nou[i] else 'iese', round(100 * float(m[i]), 1) if np.isfinite(m[i]) else None))
        co = np.abs(tr) * (np.nan_to_num(so[t]) * cs + np.nan_to_num(po[t]) * cp); q = q + tr; tin = nou; act = q != 0
        lso, lpo = np.where(np.isnan(so[t]), lsc[t], so[t]), np.where(np.isnan(po[t]), lpc[t], po[t]); esc, epc = np.where(np.isnan(sc[t]), lso, sc[t]), np.where(np.isnan(pc[t]), lpo, pc[t])
        g1 = np.where(act, q * ((esc - lso) - (epc - lpo)), 0.); fi = np.where(act, q * (lpo + epc) / 2 * fr[t], 0.); s1 = np.where(act, -q * (epc - lpo), 0.); bz = g0 + g1; pn[t] = bz + fi - co; PS[t] = sh0 + s1; W[t] = np.where(act, q * esc, 0.)
        R.append((bz.sum(), fi.sum(), co.sum(), act.sum(), W[t].sum(), (sh0 + s1).sum()))
    d = pd.DataFrame(R, index=z, columns=['baza', 'fin', 'cost', 'perechi', 'spot', 'short_pl']); d['net'] = d.baza + d.fin - d.cost; return d, pd.DataFrame(W, index=z, columns=C), pd.DataFrame(pn, index=z, columns=C), pd.DataFrame(PS, index=z, columns=C), jur
def rezumat(d, din='2026-01-17'):
    x = d[din:]; n = x.net; c = n.cumsum(); lu = n.resample('ME').sum(); cap = x.spot * (1 + MRJ); f = lambda s: round(36500 * float(s.mean()), 2); s180 = d.tail(180); s90 = d.tail(90)
    return {'zile': len(x), 'net_pe_cont_an_pct': f(n), 'din_finantare': f(x.fin), 'din_baza': f(x.baza), 'cost': f(x.cost), 'capital_folosit_mediu_pct': round(100 * float(cap.mean()), 1), 'net_pe_capital_folosit_an_pct': round(36500 * float(n.mean()) / (100 * float(cap.mean())) * 100, 1) if cap.mean() > 0 else None, 'vol_pe_cont_an_pct': round(100 * float(n.std()) * 365 ** .5, 2), 'scadere_max_pe_cont_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 3), 'perechi_medii': round(float(x.perechi.mean()), 1), 't': round(nw_t(n, 10), 2), 'ultimele_180z_an_pct': f(s180.net), 'ultimele_90z_an_pct': f(s90.net), 'ultimele_90z_pe_capital_folosit_an_pct': round(36500 * float(s90.net.mean()) / float((s90.spot * (1 + MRJ)).mean()), 1) if s90.spot.mean() > 0 else None, 'cea_mai_rea_zi_pct': round(100 * float(n.min()), 3), 'cea_mai_rea_zi_short_pct': round(100 * float(x.short_pl.min()), 2), 'luni_pct': {k.strftime('%y-%m'): round(100 * float(v), 3) for k, v in lu.items()}}
if __name__ == '__main__':
    Z = date_curate(); U = univers(Z); C1, C2, C3 = costuri_perechi(), costuri_perechi('asteptare'), costuri_perechi(mult=3.); R = {}; print('perechi eligibile pe luni', U.sum(axis=1).resample('ME').mean().round(1).set_axis(U.resample('ME').sum().index.strftime('%y-%m')).to_dict()); print('cost dus-intors pb', {k: round(2e4 * (v[0] + v[1]), 1) for k, v in C1.items() if spread_spot()[k] <= 20})
    RU = {'R1_de_baza': dict(U=U, cost=C1), 'R2_cele_13': dict(U=univers(Z, VECHI13), cost=C1), 'R3_ordin_care_asteapta': dict(U=U, cost=C2), 'R4_spread_x3': dict(U=U, cost=C3), 'R5_finantare_la_jumatate': dict(U=U, cost=C1, fmul=.5), 'R6_cu_frane': dict(U=U, cost=C1, frane=True), 'R7_tinute_mereu': dict(U=U, cost=C1, mereu=True), 'R1_A30': dict(U=U, cost=C1, A=.30), 'R1_A40': dict(U=U, cost=C1, A=.40), 'R5_A40': dict(U=U, cost=C1, fmul=.5, A=.40), 'R5_A30': dict(U=U, cost=C1, fmul=.5, A=.30)}
    for k, v in RU.items():
        d, W, pn, PS, jur = ruleaza(Z, **v); R[k] = rezumat(d); y = R[k]; print(f"{k:26s}", {a: y[a] for a in ('net_pe_cont_an_pct', 'din_finantare', 'din_baza', 'cost', 'capital_folosit_mediu_pct', 'net_pe_capital_folosit_an_pct', 'scadere_max_pe_cont_pct', 't', 'ultimele_180z_an_pct', 'ultimele_90z_an_pct', 'ultimele_90z_pe_capital_folosit_an_pct', 'perechi_medii')}); print('     luni', y['luni_pct'])
        if k in ('R1_de_baza', 'R6_cu_frane'): pd.to_pickle({'d': d, 'W': W, 'pn': pn, 'PS': PS, 'jur': jur}, L + f'neutru_{k}.pkl'); R[k]['pe_actiune_pct_din_cont'] = {a: round(100 * float(b), 3) for a, b in pn.sum().sort_values(ascending=False).items() if b != 0}; R[k]['jurnal'] = jur; print('     pe acțiune', R[k]['pe_actiune_pct_din_cont'])
    json.dump(R, open(L + 'neutru_spot.json', 'w'), ensure_ascii=False, indent=1)
