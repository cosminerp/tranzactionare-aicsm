"""Motorul pentru două burse: registru de numerar și unități pe FIECARE bursă separat, ca marja să se vadă pe bursă. Decizie la 00:00 UTC, execuție la prima oră tranzacționată (cel mult 6 ore)."""
from doua_burse_date import *
CAP_ARB = .8                                                          # capital la 1 USD de pereche: 40% marjă pe fiecare bursă
def zile_ore(M):
    z = pd.date_range(DEV0 - pd.Timedelta(days=0), INCH1, freq='D'); return z
def executie(o, v, z, ore=6):
    """Prețul (coloana o dată) al primei ore cu volum din [z, z + ore)."""
    P = np.full((len(z), o.shape[1]), np.nan); O, V, ix = o.to_numpy(), np.nan_to_num(v.to_numpy()), o.index
    for i, d in enumerate(z):
        k = ix.get_loc(d)
        for j in range(ore): m = np.isnan(P[i]) & (V[k + j] > 0) & ~np.isnan(O[k + j]); P[i, m] = O[k + j, m]
    return P
def lichid(v, z, prag=1e5, fer=30, minim=10):
    """Volum median zilnic pe ultimele 30 de zile (minimum 10 de la listare), până la d-1, peste prag."""
    q = v.resample('D').sum(min_count=1); inceput = q.notna().cummax(); q = q.fillna(0).where(inceput); return (q.rolling(fer, min_periods=minim).median().shift(1).reindex(z) >= prag).to_numpy()
def pregateste_arb(M, B):
    z = zile_ore(M); fk, fo = (M[k].reindex(index=pd.date_range(z[0] - pd.Timedelta(days=45), z[-1]), columns=B) for k in ('fk', 'fo')); d = fo - fk
    med = {n: (d.rolling(n, min_periods=n).mean().shift(1) * 365).reindex(z).to_numpy() for n in (7, 14, 30)}
    listat = lambda b, ex: pd.Timestamp(int(XP[b]['listTime']), unit='ms') if ex == 'o' else M['kc'][b].first_valid_index(); vo = np.array([[(x - listat(b, 'o')).days for b in B] for x in z]); vk = np.array([[(x - (listat(b, 'k') or x)).days if listat(b, 'k') is not None and listat(b, 'k') > INCEPUT else 99 for b in B] for x in z])
    sp = np.array([(SPO[b] <= 20) and (SPK[b] <= 20) for b in B]); U = lichid(M['kv'][B], z) & lichid(M['ov'][B], z) & (vo >= 14) & (vk >= 14) & sp[None]
    ambele = M['kv'][B].where((M['kv'][B] > 0) & (M['ov'][B] > 0), 0.); ek, eo = executie(M['kc'][B], ambele, z), executie(M['oc'][B], ambele, z); ck, co = np.array([cost_pf(SPK[b]) for b in B]), np.array([cost_pf(SPO[b]) for b in B])
    bz = (M['oc'][B] / M['kc'][B] - 1).where((M['ov'][B] > 0) & (M['kv'][B] > 0)); rau = (bz.abs() > .03).where(bz.notna()).ffill(limit=6).fillna(False).rolling(24).min().shift(1).reindex(z).fillna(0).to_numpy() > 0
    return {'z': z, 'B': B, 'med': med, 'U': U, 'ek': ek, 'eo': eo, 'ck': ck, 'co': co, 'fk': fk.reindex(z).to_numpy(), 'fo': fo.reindex(z).to_numpy(), 'rau': rau, 'hk': M['kc'][B].ffill(), 'ho': M['oc'][B].ffill()}
def arbitraj(G, N=14, H=30, A=.25, nmax=25, pmax=.05, stres=1., fmul=1., banda=.30, pana=None, iesire=None, frana7=True, din=None):
    """Întoarce serii zilnice (parte din cont) și registrul orar pe fiecare bursă. pana = ultima zi simulată."""
    z, B = G['z'], G['B']; T = len(z) if pana is None else int((z <= pana).sum()); n = len(B); ck, co = G['ck'] * stres, G['co'] * stres; prag_i = .04 * CAP_ARB + 2 * (ck + co) * 365 / H; prag_o = .04 * CAP_ARB; ies = prag_o if iesire is None else iesire
    m, m7, m14 = G['med'][N] * fmul, G['med'][7] * fmul, G['med'][14] * fmul; q = np.zeros(n); kk = np.zeros(n); oo = np.zeros(n); HK, HO = G['hk'], G['ho']; ix = HK.index; oprit = False; Z = []; ore = []; jur = []; C1 = np.zeros((T, n)); FN = np.zeros((T, n)); QQ = np.zeros((T, n)); ultk = uo = None
    for t in range(T):
        k0 = ix.get_loc(z[t]); s = np.sign(q); mt = m[t]; sg = np.where(s != 0, s, np.sign(np.nan_to_num(mt))); v = sg * mt; ok = G['U'][t] & ~np.isnan(mt); exe = ~np.isnan(G['ek'][t]) & ~np.isnan(G['eo'][t])
        tine = (s != 0) & ok & (v >= ies) & ((np.nan_to_num(s * m7[t], nan=-1) >= 0) | (not frana7)) & ~G['rau'][t]; d_ = s != 0
        if d_.any() and np.nanmean((s * m14[t])[d_]) < prag_o: oprit = True
        cand = (s == 0) & ok & (v > prag_i) & ~G['rau'][t]
        if oprit and cand.any() and np.nanmean((sg * m14[t])[cand]) > prag_o and not d_.any(): oprit = False
        if oprit: tine[:] = False; cand[:] = False
        loc = max(nmax - int(tine.sum()), 0); i = np.where(cand)[0]; i = i[np.argsort(-(v - prag_i)[i], kind='stable')[:loc]]; tinta = tine.copy(); tinta[i] = True; nn = int(tinta.sum()); w = min(pmax, A / max(8, nn)) / CAP_ARB if nn else 0.
        pk = np.where(np.isnan(G['ek'][t]), HK.iloc[k0 - 1].to_numpy(), G['ek'][t]); po = np.where(np.isnan(G['eo'][t]), HO.iloc[k0 - 1].to_numpy(), G['eo'][t]); val = np.abs(q) * pk; dq = np.zeros(n)
        for j in np.where(exe | ((s != 0) & ~tinta & ~np.isnan(pk) & ~np.isnan(po)))[0]:
            if tinta[j] and (q[j] == 0 or abs(val[j] / w - 1) > banda): dq[j] = sg[j] * w / pk[j] - q[j]
            elif not tinta[j] and q[j] != 0: dq[j] = -q[j]
            if (q[j] != 0) != bool(q[j] + dq[j] != 0): jur.append((str(z[t].date()), B[j], ('LONG Kraken / SHORT OKX' if (sg[j] if q[j] == 0 else s[j]) > 0 else 'LONG OKX / SHORT Kraken') if q[j] == 0 else 'iese', round(100 * float(v[j]), 1) if np.isfinite(v[j]) else None))
        cst = np.abs(dq) * (np.nan_to_num(pk) * ck + np.nan_to_num(po) * co); kk -= dq * np.nan_to_num(pk) + np.abs(dq) * np.nan_to_num(pk) * ck; oo += dq * np.nan_to_num(po) - np.abs(dq) * np.nan_to_num(po) * co; q = q + dq
        bk, bo = HK.iloc[k0:k0 + 24].to_numpy(), HO.iloc[k0:k0 + 24].to_numpy(); act = q != 0; ek = kk[act].sum() + (q * np.nan_to_num(bk))[:, act].sum(1); eo_ = oo[act].sum() - (q * np.nan_to_num(bo))[:, act].sum(1); rk = kk[~act].sum(); ro = oo[~act].sum()
        fk = -q * np.nan_to_num(pk) * np.nan_to_num(G['fk'][t]) * fmul; fo = q * np.nan_to_num(po) * np.nan_to_num(G['fo'][t]) * fmul; ore.append(np.column_stack([ek + rk, eo_ + ro, np.full(24, (np.abs(q) * np.nan_to_num(pk)).sum()), np.full(24, (np.maximum(q, 0) * np.nan_to_num(pk)).sum())])); kk += fk; oo += fo; FN[t] = fk + fo; C1[t] = cst; QQ[t] = q
        Z.append((kk.sum() + (q * np.nan_to_num(bk[-1])).sum(), oo.sum() - (q * np.nan_to_num(bo[-1])).sum(), cst.sum(), (fk + fo).sum(), int((q != 0).sum()), (np.abs(q) * np.nan_to_num(pk)).sum(), np.abs(dq * np.nan_to_num(pk)).sum()))
    d = pd.DataFrame(Z, index=z[:T], columns=['kraken', 'okx', 'cost', 'fin', 'perechi', 'notional', 'rot']); d['net'] = (d.kraken + d.okx).diff().fillna(d.kraken + d.okx); d['pret'] = d.net - d.fin + d.cost; h = pd.DataFrame(np.concatenate(ore), index=pd.date_range(z[0], periods=24 * T, freq='h'), columns=['kraken', 'okx', 'notional', 'long_kraken']); return d, h, {'jurnal': jur, 'fin': pd.DataFrame(FN, z[:T], B), 'cost': pd.DataFrame(C1, z[:T], B), 'q': pd.DataFrame(QQ, z[:T], B)}
def rezumat(d, a, b, cap=CAP_ARB, banda=None):
    x = d[a:b]; n = x.net; ca = float((x.notional * cap).mean()); c = n.cumsum(); f = lambda s: round(36500 * float(s.mean()), 2)
    return {'zile': len(x), 'net_pe_cont_pct': round(100 * float(n.sum()), 3), 'net_pe_cont_an_pct': f(n), 'finantare_an': f(x.fin), 'pret_an': f(x.pret), 'cost_an': f(x.cost), 'capital_folosit_mediu_pct': round(100 * ca, 1), 'net_pe_capital_folosit_an_pct': round(36500 * float(n.mean()) / ca, 1) if ca > 0 else None, 't': round(nw_t(n, 5), 2), 'perechi_medii': round(float(x.perechi.mean()), 1), 'rotatie_zi': round(float(x.rot.mean()), 4), 'scadere_max_pct': round(100 * float((c.cummax().clip(lower=0) - c).max()), 3), 'net_an_cost_x1.5': f(n - .5 * x.cost)}
