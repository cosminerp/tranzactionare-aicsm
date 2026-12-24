"""Compune livrare/semnal.py (un singur fisier, fara dependinta de comun.py) din nucleu2.py + portofoliu.py + functia tinte()."""
D = '/home/claude/orch/s_model2/'
import os
n = open(D + ('cod/nucleu2_nou.py' if os.path.exists(D + 'cod/nucleu2_nou.py') else 'cod/nucleu2.py')).read(); p = open(D + 'cod/portofoliu.py').read()
cap = '''"""MODEL2: clasamentul zilnic al perpetuelor Kraken, neutru fata de piata. Functii pure: date brute -> trasaturi -> antrenare -> ponderi tinta.
Folosire:  w = tinte(date, zi, detinut=None, model=None)            -> {PF_simbol: pondere}
           w, stare = calculeaza(date, zi, detinut, model)          -> si starea: expunere, beta, scoruri, modelul lunii (de salvat cu salveaza_model)
  date   = {'spot': {o,h,l,c,vol_usd}, 'perp': {o,h,l,c,vol_usd,cumparari_usd}, 'kraken': {o,h,l,c,vol}, 'prima': {o,h,l,c}, 'fin_binance': suma platilor pe zi, 'extra': {'fng': Series, 'stab30': Series}, 'spread': DataFrame zi x PF_ (pb)}
           toate DataFrame zi (UTC) x simbol, din 2017; tot ce e dupa `zi` se taie inainte de orice calcul
  zi     = ultima zi UTC incheiata; ponderile se executa de la deschiderea zilei urmatoare
  detinut= {PF_simbol: ponderea de acum a sursei, fractie din capital, la preturile de acum}: se muta numai ce iese din banda de cost, ca in studiu.
           None = tinta intreaga, fara banda (cine cheama asa trebuie sa aiba banda lui, altfel rotatia creste de circa 3 ori)
  model  = ce intoarce antreneaza(); daca lipseste sau e din alta luna, se antreneaza acum (circa un minut, un singur fir)
Suma |ponderilor| e aproape 1; suma ponderilor, beta la BTC, la ETH, la media pietei si la factorul comun al monedelor sunt aproape 0. Se muta numai pietele care ies din banda de cost. Se executa in prima ora dupa miezul noptii UTC (o zi intarziere pierde aproape tot castigul pe Kraken).
Merge cu numpy, pandas si lightgbm (fara sklearn), pe Windows si Linux; nu citeste si nu scrie nimic singur, in afara de salveaza_model / citeste_model.
Regula inghetata: vezi protocol.json. ARB = LightGBM pe 7 zile; LIN = model liniar care cauta castig stabil; scorul = media lor."""
'''
n = n[n.index('import numpy as np'):]; p = p[p.index('IC0 = '):]
coada = '''
# ---------- semnalul zilei ----------
PAUZA, ORIZONT, TOP, MINIM = 9, 7, 100, 20
def pregateste(date, zi):
    """Taie tot ce e dupa `zi`, construieste panoul si trasaturile."""
    zi = pd.Timestamp(zi); taie = lambda x: {k: v[v.index <= zi] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= zi]
    d = {k: taie(v) for k, v in date.items() if k not in ('extra', 'spread')}; P = panou_comun(d); ex = {k: v[v.index <= zi] for k, v in (date.get('extra') or {}).items()}
    del d; nume, G, X, rows, C, CZ, A = trasaturi(P, ex); R, _ = randamente(P); R = R.astype(np.float32); N = len(P['nume']); P = {k: P[k] for k in ('T', 'nume', 'kraken', 'kc', 'fb') if k in P}         # restul nu mai foloseste
    return {'P': P, 'nume': nume, 'G': G, 'X': X, 'rows': rows, 'zi': rows // N, 'C': C, 'A': A, 'R': R, 'N': N, 'w': greutati(rows, N, X[:, nume.index('rangvol')])}
def matrice_arb(q):
    j, cx = alege_coloane(q['nume'], q['G'], list(q['G']) + ['G6_context'], list(q['C'].columns)); return np.concatenate([q['X'][:, j], q['C'].to_numpy(np.float32)[q['zi']][:, cx]], 1)
def antreneaza(q, luna=None, seminte=(1, 2), fire=1):
    """Modelele lunii care contine ultima zi din q (sau `luna`): invata numai din ce era cunoscut in prima zi a lunii."""
    T = q['P']['T']; luna = pd.Timestamp(luna) if luna is not None else T[-1].replace(day=1); t0 = int(np.searchsorted(T, luna)); y = tinta(q['P'], q['A'], q['R'], ORIZONT).ravel()[q['rows']]; A = q['A']; a = list(q['P']['nume'])
    f = np.flatnonzero((q['zi'] <= t0 - PAUZA) & np.isfinite(y) & (q['zi'] % 2 == 0)); g, k = invata_arb(matrice_arb({**q, 'X': q['X'][f], 'zi': q['zi'][f]}), y[f], q['w'][f], q['zi'][f], t0, PAUZA, seminte, fire); vol = np.maximum(A['v60'], .01); e = rezidual_zi(q['R'], vol, A['b1'], A['b2'], A['gama'], a.index('BTC'), a.index('ETH'), q['P'].get('fb'))
    F, nz = portofolii_trasaturi(q['X'], q['rows'], q['N'], len(T), e, q['w'], A['b1'], A['bm']); b = invata_lin_s(F, nz, int(np.searchsorted(T, pd.Timestamp(LIN_S_DE_LA))), t0); return {'luna': luna, 'arb': g, 'lin': b, 'randuri': k, 'nume': q['nume']}
def rang_descrescator(x): y = np.where(np.isfinite(x), -x, np.inf); r = (y.argsort().argsort() + 1).astype(float); r[~np.isfinite(x)] = np.nan; return r
def cost_din_spread(s): return (6 + np.clip(s, 0, 400) / 2) / 1e4                                    # 5 pb comision + jumatate de spread + 1 pb alunecare (executie imediata)
def calculeaza(date, zi, detinut=None, model=None, q=None, top=TOP):
    q = pregateste(date, zi) if q is None else q; P, A = q['P'], q['A']; T = P['T']; d = len(T) - 1
    if T[d] != pd.Timestamp(zi): raise ValueError('Lipsesc datele zilei %s' % zi)
    if model is None or pd.Timestamp(model['luna']) != T[d].replace(day=1): model = antreneaza(q)
    r = q['zi'] == d; ac = q['rows'][r] % q['N']; sA = np.full(q['N'], np.nan); sL = sA.copy(); sA[ac] = np.mean([g.predict(matrice_arb({**q, 'X': q['X'][r], 'zi': q['zi'][r]})) for g in model['arb']], 0).astype(np.float32); sL[ac] = np.nan_to_num(q['X'][r]) @ model['lin']; sL = sL.astype(np.float32)
    kr = A['E'][d] & np.isfinite(P['kc'][d]) & (A['kvarsta'][d] >= 30) & (A['kviu'][d] >= 20); rk = rang_descrescator(np.where(kr, A['kvm'][d], np.nan)); poz = {k: i for i, k in enumerate(P['kraken']) if k}
    w = np.zeros(q['N']); straine = {}
    for k, v in (detinut or {}).items():
        if k in poz: w[poz[k]] = v
        else: straine[k] = v                                                                       # piata disparuta din date: se inchide
    ux = np.nan_to_num(rk, nan=1e9) <= 1.3 * top; i = np.flatnonzero(ux & np.isfinite(sA + sL)); st = {'zi': str(T[d].date()), 'piete': int(kr.sum()), 'model': str(model['luna'].date()), 'straine': straine}
    if len(i) < 5: return {}, {**st, 'motiv': 'prea putine piete', 'model_obiect': model}
    z = np.full(q['N'], np.nan); z[i] = standard(amesteca(sA[i].astype(float), sL[i].astype(float))); u = np.flatnonzero(np.isfinite(z) & ((np.nan_to_num(rk, nan=1e9) <= top) | (w != 0)))
    if len(u) < MINIM: return {}, {**st, 'motiv': 'sub %d de piete' % MINIM, 'model_obiect': model}
    s = date.get('spread'); sp = np.full(q['N'], 11.4)
    if s is not None:
        s = s[s.index <= pd.Timestamp(zi)].iloc[-1] if len(s[s.index <= pd.Timestamp(zi)]) else pd.Series(dtype=float); v = np.array([s.get(k, np.nan) if k else np.nan for k in P['kraken']], float); sp = np.where(np.isfinite(v), v, sp)
    vol = np.maximum(A['v60'][d, u], .01).astype(float); a = list(P['nume']); e = np.clip(rezidual_zi(q['R'][-125:], np.maximum(A['v60'], .01)[-125:], A['b1'][-125:], A['b2'][-125:], A['gama'][-125:], a.index('BTC'), a.index('ETH')), -5, 5); j = np.flatnonzero(np.nan_to_num(rk, nan=1e9) <= 1.3 * top)
    inc = np.zeros(q['N']); inc[j] = factor_rezidual(e, j, len(e) - 1, np.maximum(A['v60'], .01)[-125:]); wt, k = pondere_tinta(standard(z[u]), vol, conditii(A['b1'][d, u], A['bm'][d, u], A['b2'][d, u], inc[u])); wn = wt if detinut is None else pas(wt, k, w[u], cost_din_spread(sp[u]), vol, float(ORIZONT))
    return {P['kraken'][j]: float(x) for j, x in zip(u, wn) if x != 0}, {**st, 'expunere': float(np.abs(wn).sum()), 'net': float(wn.sum()), 'beta_btc': float((wn * np.nan_to_num(A['b1'][d, u])).sum()), 'mutat': float(np.abs(wn - w[u]).sum()), 'scor': {P['kraken'][j]: round(float(z[j]), 3) for j in u}, 'model_obiect': model}
def tinte(date, zi, detinut=None, model=None): return calculeaza(date, zi, detinut, model)[0]
def salveaza_model(m, cale):
    import json, os; t = cale + '.tmp'; open(t, 'w', encoding='utf-8').write(json.dumps({'luna': str(m['luna'].date()), 'arb': [g.model_to_string() for g in m['arb']], 'lin': [float(x) for x in m['lin']], 'randuri': int(m['randuri']), 'nume': [str(x) for x in m['nume']]})); os.replace(t, cale)
def citeste_model(cale):
    import json, lightgbm as lgb; j = json.loads(open(cale, encoding='utf-8').read()); return {'luna': pd.Timestamp(j['luna']), 'arb': [lgb.Booster(model_str=x) for x in j['arb']], 'lin': np.array(j['lin']), 'randuri': j['randuri'], 'nume': j['nume']}
'''
open(D + 'livrare/semnal.py', 'w').write(cap + n + '\n# ---------- portofoliul ----------\n' + p[:p.index('def taie_20_20')] + coada)
print('scris')
