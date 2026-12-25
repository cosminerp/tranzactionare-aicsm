"""E deschiderea zilnică un preț vechi? Și cât rămâne dacă ordinele se execută la prețuri din aceeași clipă pe amândouă părțile. Hotărârea rămâne la 00:00 UTC, din zile încheiate; pragul de refacere se socotește la ultima închidere știută.
 'deschidere' = ca în studiu; 'inchidere' = amândouă la închiderea aceleiași zile (24 h mai târziu); 'mediu' = prețul mediu al zilei: spot VWAP Kraken, perpetuu VWAP din bare orare; 'ora' = prima oră cu volum pe amândouă (numai din 25.11)."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from pereche_mea import *
def pregateste():
    B = date_brute(); K = kraken(); S = spot('xstocks_zilnic.csv.gz'); z = B['z']; r = lambda x: x.reindex(index=z, columns=TOATE).astype(float); v = K['vol'].copy(); tip = K['c'].copy()
    for p, (d, k) in AMP.items(): m = (tip.index < d + pd.Timedelta(days=1)) & (tip[p] > 300); tip.loc[m, p] /= k; v.loc[m, p] *= k
    B['pv'] = r((tip * v).resample('D').sum(min_count=1) / v.resample('D').sum().replace(0, np.nan)); vw = r(S['vwap']); B['sv'] = vw.where(vw > 0); B['tip'], B['vh'] = tip, v; H = spot('xstocks_orar.csv.gz'); B['H'] = H; return B
def ruleaza2(B, exec_='deschidere', com_spot=10., marja=.35, parte=.35, plafon=.10, sp_mult=1., fmul=1., div='A', nmin=5, fara=(), de_la=None):
    z = B['z']; so, sc, po, pc, sv, pv = (B[k].to_numpy() for k in ('so', 'sc', 'po', 'pc', 'sv', 'pv')); fa = B['fa'].fillna(0).to_numpy() * fmul; m = B['fr'] * fmul; m30 = 365 * m.rolling(30, min_periods=30).mean().shift(1).to_numpy(); m14 = 365 * m.rolling(14, min_periods=14).mean().shift(1).to_numpy(); N = len(TOATE); n = B['n'].to_numpy()
    lich = ((B['su'].rolling(30, min_periods=30).median().shift(1) >= 5e4) & (B['pu'].rolling(30, min_periods=30).median().shift(1) >= 1e5) & B['sc'].shift(1).notna() & B['pc'].shift(1).notna()).to_numpy(); cs = np.array([com_spot + sp_mult * B['ss'][p] / 2 for p in TOATE]) / 1e4; cp = np.array([5 + sp_mult * B['sp'][p] / 2 + 1 for p in TOATE]) / 1e4; larg = np.array([B['ss'][p] > 20 or p in fara for p in TOATE]); prag = .04 + 2 * (cs + cp) * 365 / 90; ev = {}
    for d, p, x, fi in evenimente(B): ev.setdefault(d, []).append((TOATE.index(p), x, fi))
    q = np.zeros(N); us, up = np.full(N, np.nan), np.full(N, np.nan); stop = False; R, P, Q, L_ = [], [], [], []
    for t in range(31, len(z)):
        o1, o2 = np.where(np.isfinite(so[t]), so[t], us), np.where(np.isfinite(po[t]), po[t], up); c1, c2 = np.where(np.isfinite(sc[t]), sc[t], o1), np.where(np.isfinite(pc[t]), pc[t], o2); tin = q > 0; elig = lich[t] & ~larg & np.isfinite(m30[t]); x = np.nan_to_num(m14[t], nan=-1.); vrea = np.where(tin, elig & (m30[t] >= .04) & (x >= 0), elig & (m30[t] > prag) & (x > .04))
        if tin.any() and np.nanmean(m14[t][tin]) < .04: stop = True
        elif stop and vrea.any() and np.nanmean(m14[t][elig & (m30[t] > prag)]) > .04: stop = False
        if stop: vrea[:] = False
        if exec_ == 'deschidere': e1, e2, merge, ref = o1, o2, n[t] > 0, o1
        elif exec_ == 'inchidere': e1, e2, merge, ref = c1, c2, n[t] >= nmin, us
        elif exec_ == 'mediu': e1, e2, merge, ref = sv[t], pv[t], (n[t] >= nmin) & np.isfinite(sv[t]) & np.isfinite(pv[t]), us
        else:
            e1, e2, merge, ref = np.full(N, np.nan), np.full(N, np.nan), np.zeros(N, bool), us
            for i, p in enumerate(TOATE):
                h = B['H']['c'].index; h = h[(h >= z[t]) & (h < z[t] + pd.Timedelta(hours=24))]; ok = [a for a in h if B['H']['n'][p].get(a, 0) > 0 and B['vh'][p].get(a, 0) > 0]
                if ok: e1[i], e2[i], merge[i] = B['H']['c'][p][ok[0]], B['tip'][p][ok[0]], True
        ref = np.where(np.isfinite(ref), ref, e1); tine = np.where(merge, vrea, tin).astype(bool); k = tine.sum(); w = min(plafon, parte / max(5, k)) / (1 + marja) if k else 0.; nou = q.copy()
        for i in np.flatnonzero(merge):
            if tine[i]:
                if not tin[i] or abs(q[i] * ref[i] / w - 1) > .30: nou[i] = w / ref[i]
            else: nou[i] = 0.
        dq = nou - q; E1, E2 = np.nan_to_num(np.where(dq != 0, e1, 0.)), np.nan_to_num(np.where(dq != 0, e2, 0.)); g = np.nan_to_num(q * ((c1 - us) - (c2 - up))) if q.any() else np.zeros(N); g = g + np.nan_to_num(dq * ((np.where(dq != 0, c1, 0) - E1) - (np.where(dq != 0, c2, 0) - E2))); cost = np.abs(dq) * (E1 * cs + E2 * cp); parte_zi = {'deschidere': 1., 'inchidere': 0., 'mediu': .5, 'ora': .95}[exec_]; f = (q + dq * parte_zi) * fa[t]; dd = np.zeros(N); tin_ex = nou if exec_ in ('deschidere',) else q
        for i, y, fi in ev.get(z[t], []):
            if div: dd[i] -= tin_ex[i] * {'A': y, 'B': (1 - (.3 if fi == .7 else .5)) * y, 'C': y + fi * y}[div]
        for i in np.flatnonzero(dq): L_.append((z[t], TOATE[i], dq[i] * E1[i], 1e4 * (E2[i] / E1[i] - 1), 'intra' if not tin[i] else 'iese' if not tine[i] else 'ajusteaza'))
        q = nou; us, up = c1, c2; pl = g + f - cost + dd; R.append((g.sum(), f.sum(), cost.sum(), dd.sum(), pl.sum(), (q * np.nan_to_num(c1)).sum(), (q > 0).sum())); P.append(pl); Q.append(q * np.nan_to_num(c1))
    I = z[31:]; return pd.DataFrame(R, index=I, columns=['baza', 'fin', 'cost', 'div', 'net', 'spot', 'perechi']), pd.DataFrame(P, index=I, columns=TOATE), pd.DataFrame(Q, index=I, columns=TOATE), pd.DataFrame(L_, columns=['zi', 'pf', 'val', 'baza_pb', 'fel'])
if __name__ == '__main__':
    B = pregateste(); a, b = B['so'].iloc[1:], B['sc'].shift(1).iloc[1:]; m = (B['n'].iloc[1:] > 0) & a.notna() & b.notna(); print('spot: deschiderea zilei = inchiderea de ieri in %.1f%% din zilele cu tranzactii' % (100 * float(((a / b - 1).abs() < 1e-9)[m].stack().mean()))); a, b = B['po'].iloc[1:], B['pc'].shift(1).iloc[1:]; m = a.notna() & b.notna(); print('perpetuu: %.1f%%' % (100 * float(((a / b - 1).abs() < 1e-9)[m].stack().mean()))); R = {}
    for e in ('deschidere', 'inchidere', 'mediu'):
        for nm in ((5,) if e == 'deschidere' else (5, 50)):
            d, P, Q, J = ruleaza2(B, e, nmin=nm); f = {k: float(v) for k, v in fisa(d, .35).items()}; R[f'{e}, min {nm} tranzactii'] = f; g = J[J.zi >= '2026-08-01']; c = (np.sign(g.val) * g.baza_pb * g.val.abs()).groupby(g.fel).sum() / 1e4 * 100; print(f"{e:11s} n>={nm:3d} pe cont {f['pe_cont_an']:5.2f} | pe capital {f['pe_capital_folosit_an']:5.1f} | fin {f['fin']:.2f} baza {f['baza']:5.2f} cost {f['cost']:.2f} div {f['dividende']:.2f} | scadere {f['scadere']:.2f} | 8 sapt {f['cele_mai_slabe_8_sapt']:5.2f} | ordine {len(g)} {g.fel.value_counts().to_dict()} | baza prinsa la ordine, % din cont {c.round(3).to_dict()}", '| luni', {i.strftime('%m'): round(100 * v, 2) for i, v in d.net['2026-07':].resample('ME').sum().items()})
    x = {}
    for e in ('deschidere', 'inchidere', 'mediu', 'ora'):
        d, P, Q, J = ruleaza2(B, e); x[e] = d['2026-11-25':'2026-12-23']; print('25.11-23.12', e, 'net pe an pe cont %.2f' % (36500 * x[e].net.mean()), 'baza %.2f' % (36500 * x[e].baza.mean()), 'fin %.2f' % (36500 * x[e].fin.mean()))
    json.dump(R, open(LP + 'rez_exec.json', 'w'), indent=1)
