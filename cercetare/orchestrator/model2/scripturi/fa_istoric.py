"""Istoricul de pornire pentru aplicatie, modelul lunii 12.2026 si reperul de paritate. nice -n 5 python3 fa_istoric.py"""
import os, sys, json, time, hashlib; sys.path.insert(0, '/home/claude/orch/s_model2/livrare'); sys.path.insert(1, '/home/claude/orch/s_model2/cod')
import numpy as np, pandas as pd, semnal, date_zilnice as Z
from date_m2 import incarca_date, spread_istoric_pb, D; from context_m2 import context_extra
V = '/home/claude/orch/s_model2/livrare/'; t = time.time(); d = incarca_date(); d.pop('fin_kraken', None); d['extra'] = context_extra(); d['spread'] = spread_istoric_pb()
f = json.load(open(D + 'fng.json'))['data']; s = pd.Series({pd.Timestamp(int(x['timestamp']), unit='s').normalize(): float(x['value']) for x in f}).sort_index(); d['fng_brut'] = s[s.index <= '2026-12-23']
Z.salveaza(d, V + 'istoric_model2.npz'); print('istoric MB', os.path.getsize(V + 'istoric_model2.npz') // 2**20, round(time.time() - t), 's', flush=True); del d
d = Z.citeste(V + 'istoric_model2.npz'); zi = '2026-12-23'; q = semnal.pregateste(d, zi); m = semnal.antreneaza(q); semnal.salveaza_model(m, V + 'model_2026-12.json'); w, st = semnal.calculeaza(d, zi, None, m, q); sc = st.pop('scor'); st.pop('model_obiect'); h = lambda f: hashlib.sha256(open(V + f, 'rb').read()).hexdigest()
json.dump({'zi': zi, 'nota': 'tinta intreaga (detinut=None) calculata din istoric_model2.npz; pe alta masina diferentele trebuie sa fie sub 0,001 pe piata', 'stare': st, 'ponderi': {k: round(v, 6) for k, v in sorted(w.items())}, 'scoruri': sc, 'randuri_antrenare': m['randuri'], 'sha256': {'semnal.py': h('semnal.py'), 'istoric_model2.npz': h('istoric_model2.npz'), 'model_2026-12.json': h('model_2026-12.json')}, 'versiuni': {'numpy': np.__version__, 'pandas': pd.__version__, 'lightgbm': __import__('lightgbm').__version__}}, open(V + 'reper_2026-12-23.json', 'w'), indent=1, default=str)
z = np.load('/home/claude/orch/s_model2/lucru/aux_v4.npz'); a = list(z['activ']); N = len(a); t1 = len(z['T']) - 1; e = 0.
for k, n in (('s4v_ARB_7', None),): x = np.load(f'/home/claude/orch/s_model2/lucru/{k}.npz'); r = x['rows'] // N == t1; print('scoruri ultima zi in studiu', int(r.sum()))
print('piete', len(w), 'expunere', round(st['expunere'], 3), 'net', round(st['net'], 5), round(time.time() - t), 's')
