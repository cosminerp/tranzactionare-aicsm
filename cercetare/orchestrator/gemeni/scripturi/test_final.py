"""TESTUL (1.10–23.12.2026), deschis o singură dată. H1 = regula unică, W 48 h, k 2, toate familiile, imediat și în așteptare, pe tranzacții reale. H2 = purtarea finanțării (C4 neschimbată).
Cu --proba rulează pe DEV (nimic din TEST), ca să prindă greșelile de cod."""
from masuri import *
from executie import *
from incarca5 import _cale
import purtare_lung as PL, hashlib, sys
W0, K0 = 48, 2; GR, fisa, preturi = PL.GR, PL.fisa, PL.preturi
T0, T1 = pd.Timestamp('2026-10-01'), TEST_FIN; T0K = pd.Timestamp('2026-11-15')
def pregateste_test(fam, a, b, t0, t1, incalz=10):
    """Grila cu încălzire înaintea perioadei; tranzacțiile se numără numai dacă semnalul e în [t0, t1)."""
    q = pregateste(fam, a, b, t0 - pd.Timedelta(days=incalz + (22 if fam in ('5_coreea', '7_mstr', '8_coin') else 0)), t1); q['luni'] = (t1 - t0).days / 30.4; m, s = q['MS'][W0]; lim = (t0 - pd.Timestamp(0)).total_seconds(); q['t0s'] = lim; return q
def ruleaza_test(q, W, k, cost, mod=None, TR=None, stres=1.0):
    m, s = q['MS'][W]; x = np.where(q['t'] >= q['t0s'], q['x'], np.nan) if False else q['x']; mm = np.where(q['t'] >= q['t0s'], m, np.nan); T = ruleaza(q['t'], x, q['L'], W, k, 300, cost=cost, m=mm, s=s, resetari=q['rd'], stres=stres)
    if mod and TR is not None and len(T): return T, repretuieste(T, q['L'], q['S'], q['t'], q['B'], TR, mod, stres)
    return T, None
def h2(S, a, b, fel, stres=1.0, fin=TEST_FIN):
    """C4 cu prețul = marcajul de la 00:00 și costul din fotografia zilnică de cotații."""
    P = preturi(S, a, b); _, SPR = PL.preturi_bbo(S, a - pd.Timedelta(days=40), b, fin); return PL.c4(S, a, b, fel, stres, P=P, SPR=SPR.reindex(P.index).ffill(limit=5), fin=fin)
def traseu_orar(r, S, b):
    """Banii oră cu oră ai purtării (marcaj la minut 59 + finanțarea orei), pe expunere totală 1: pentru riscul din timpul zilei."""
    F = finantare(S); F.columns = [c[3:-3] for c in F.columns]; h = pd.date_range(r.index[0], b, freq='h'); P = {s: marcaj(s, r.index[0] - pd.Timedelta(days=1), b + pd.Timedelta(days=1)) for s in S}; q = ((h - pd.Timestamp(0)).total_seconds() - 60).astype('int64'); M = pd.DataFrame({s: P[s].reindex(q).to_numpy() for s in S}, index=h).ffill(); g = pd.Series(0., index=h[1:])
    for d, per in r.per.items():
        if not per: continue
        s, l = per.split('/'); k = h[(h >= d) & (h <= d + pd.Timedelta(days=1))]; x = M.loc[k]; v = .5 * (x[l] / x[l].iloc[0] - 1) - .5 * (x[s] / x[s].iloc[0] - 1); f = .5 * (F[s].reindex(k[:-1]) - F[l].reindex(k[:-1])).fillna(0); f.index = k[1:]; g[k[1:]] = v.diff().iloc[1:] + f
    return g
def ruleaza_tot(proba):
    rez = {'proba_pe_DEV': proba, 'H1': {}, 'H2': {}}; TR = {}; QS = {}
    for fam, a, b in FAM:
        if proba: t0, t1 = pd.Timestamp('2026-08-20') if fam != '4_sox' else pd.Timestamp('2026-09-12'), DEV_FIN
        else: t0, t1 = (T0K if fam == '5_coreea' else T0), T1
        S = [a] + b.split('+')
        if proba and fam == '5_coreea': continue
        try: q = pregateste_test(fam, a, b, t0, t1)
        except Exception as e: print(fam, a, b, 'NU SE POATE:', repr(e)[:200]); continue
        QS[a + '-' + b] = q
        if not proba:
            for s in S:
                if s not in TR and _cale(s, 'executii'): TR[s] = Tranz(s)
        are = all(s in TR for s in S); r = {'momente': int(np.isfinite(q['x']).sum()), 'zile_in_sapt': None}
        for nume, cost, mod in (('imediat', 'imediat', 'imediat'), ('in_asteptare', 'formula', 'asteptare')):
            T, X = ruleaza_test(q, W0, K0, cost, mod if are else None, TR); r[nume + '_motor'] = fisa_fam(T, q)
            if X is not None and len(X):
                X2 = X.copy(); s = dict(n=len(X), pe_luna=round(len(X) / q['luni'], 1), brut=round(float(X.brut_pb.mean()), 1), fin=round(float(X.finantare_pb.mean()), 1), cost=round(float(X.cost_pb.mean()), 1), net=round(float(X.net_pb.mean()), 1), sd=round(float(X.net_pb.std()), 1), med=round(float(X.net_pb.median()), 1), plus=round(100 * float((X.net_pb > 0).mean())), t=round(t_pe_zile(X), 2), ore=round(float(X.ore.median()), 1), rau=round(float(X.cel_mai_rau_pb.min())), fara_cea_mai_buna_zi=fara_cea_mai_buna_zi(X), net_cost_x1_5=round(float((X.brut_pb + X.finantare_pb - 1.5 * X.cost_pb).mean()), 1), suma=round(float(X.net_pb.sum())), felul=X.felul.value_counts().head(6).to_dict(), nerealizate=len(T) - len(X)); r[nume + '_real'] = s
            r[nume + '_T'] = (T, X)
        rez['H1'][fam + '|' + a + '-' + b] = r
    for g, S in GR.items():
        a, b = (pd.Timestamp('2026-08-06'), pd.Timestamp('2026-09-30')) if proba else (T0, T1 - pd.Timedelta(days=0)); d = {}
        for fel in ('imediat', 'asteptare'):
            r, J = h2(S, a, b, fel, fin=DEV_FIN if proba else TEST_FIN); r15, _ = h2(S, a, b, fel, 1.5, fin=DEV_FIN if proba else TEST_FIN); d[fel] = dict(fisa(r), luni={str(k): round(100 * float(v), 2) for k, v in r.net.groupby(r.index.to_period('M')).sum().items()}, net_an_cost_x1_5=round(36500 * float(r15.net.mean()), 1), jurnal=J, zile=r); h = traseu_orar(r, S, b); c = h.cumsum(); d[fel]['orar'] = {'cea_mai_rea_ora_pct': round(100 * float(h.min()), 2), 'cele_mai_rele_24h_pct': round(100 * float(h.rolling(24).sum().min()), 2), 'scadere_orara_pct': round(100 * float((c.cummax() - c).max()), 2)}
        rez['H2'][g] = d
    return rez, QS
def arata(rez):
    for k, r in rez['H1'].items():
        print('\n' + k, '| momente', r['momente'])
        for m in ('imediat_motor', 'imediat_real', 'in_asteptare_motor', 'in_asteptare_real'):
            if m in r: print('  ', f'{m:20s}', {a: v for a, v in r[m].items() if a not in ('med', 'zmax', 't_brut')})
    for g, d in rez['H2'].items():
        print('\nH2', g)
        for fel in d: print('  ', fel, {a: (float(v) if isinstance(v, np.floating) else v) for a, v in d[fel].items() if a not in ('jurnal', 'zile')}); print('      ', d[fel]['jurnal'][:14])
if __name__ == '__main__':
    proba = '--proba' in sys.argv
    if not proba:
        f = LU + 'test_deschis.json'
        if os.path.exists(f) and '--reia' not in sys.argv: sys.exit('TESTUL a fost deja deschis: ' + open(f).read())
        json.dump({'cand': time.strftime('%d.%m.%Y %H:%M:%S UTC', time.gmtime()), 'cod': {x: hashlib.sha256(open(LU + x, 'rb').read()).hexdigest()[:16] for x in ('motor.py', 'perechi.py', 'incarca5.py', 'executie.py', 'masuri.py', 'purtare_lung.py', 'test_final.py')}, 'varianta': 'W48 k2; H2 = C4'}, open(f, 'w'))
    rez, QS = ruleaza_tot(proba); arata(rez); pd.to_pickle((rez, QS), LU + ('proba.pkl' if proba else 'test.pkl'))
