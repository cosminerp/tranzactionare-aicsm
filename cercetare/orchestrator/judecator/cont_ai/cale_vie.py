"""P2b. Calea vie a MODEL2 din aplicatie, pe care reluarea mare n-o acopera: istoricul livrat taiat la 03.12.2026, zilele de dupa scrise in piete.db in forma in care le scrie m2.adu; apoi m2.pentru_calcul + functia inghetata (codul lor) fata de scorurile studiului, pe trei zile din decembrie. Fara retea."""
from lume_reluare import *
from pariuai.cont_ai import m2; from pariuai.cont_ai.date import deschide; from pariuai.cont_ai.surse import model2_date as DZ, model2_semnal as S
import hashlib, shutil
IST, DOS, CAP = '/home/claude/orch/s_model2/livrare/istoric_model2.npz', LCA + 'cale_vie/', pd.Timestamp('2026-12-03'); sha = lambda f: hashlib.sha256(open(f, 'rb').read()).hexdigest(); nr = lambda t: (pd.Timestamp(t) - E0).days
if __name__ == '__main__':
    t0 = time.time(); shutil.rmtree(DOS, ignore_errors=True); os.makedirs(DOS + 'model2'); R = {'istoricul livrat are amprenta din protocol': sha(IST) == m2.P['istoric_model2_sha256'], 'prima zi de dupa istoric': str(m2.ziua(m2.capat(IST)).date())}; print(R)
    H = DZ.citeste(IST); taie = lambda x: x[x.index < CAP]; B = {k: ({a: taie(b) for a, b in v.items()} if k in DZ.CAMP else v if k == 'extra' else taie(v)) for k, v in H.items()}; c0 = np.savez_compressed; np.savez_compressed = np.savez; DZ.salveaza(B, DOS + 'model2/istoric.npz'); np.savez_compressed = c0; m2.P['istoric_model2_sha256'] = sha(DOS + 'model2/istoric.npz'); db = DOS + 'piete.db'
    with deschide(db) as c:
        m2._baza(c); L = []
        for f in ('spot', 'perp', 'prima'):
            P = [H[f][k] for k in DZ.CAMP[f]]; u = P[0].index[P[0].index >= CAP]
            for t in u:
                x = np.stack([p.loc[t].reindex(P[0].columns).to_numpy(float) for p in P], 1); L += [(f, s, nr(t), json.dumps([float(q) for q in v])) for s, v in zip(P[0].columns, x) if np.isfinite(v).all()]
        F = H['fin_binance']; L += [('fin', s, nr(t), json.dumps([float(v)])) for t in F.index[F.index >= CAP] for s, v in F.loc[t].items() if v == v]; K = [H['kraken'][k] for k in DZ.CAMP['kraken']]; B_ = []
        for t in K[0].index[K[0].index >= CAP]:
            x = np.stack([p.loc[t].reindex(K[0].columns).to_numpy(float) for p in K], 1); B_ += [(s, nr(t), *map(float, v[:4]), float(v[4] * v[3])) for s, v in zip(K[0].columns, x) if np.isfinite(v).all()]
        with c: c.executemany('INSERT OR REPLACE INTO m2 VALUES (?,?,?,?)', L); c.executemany('INSERT OR REPLACE INTO bare VALUES (?,?,?,?,?,?,?)', B_)
    del H, B; print('randuri noi', len(L), len(B_), round(time.time() - t0), 's'); M = Piata(); ref = model2_din_scoruri(M); R['zile'] = {}
    for zi in ('2026-12-06', '2026-12-13', '2026-12-20'):
        z = nr(zi); a = m2.pentru_calcul(DOS + 'model2', db, z); w1, s1 = S.calculeaza({'spread': a['spread']}, a['ziua'], {}, a['model'], q=a['q']); b = ref(None, None, z); w2, s2 = S.calculeaza({'spread': a['spread']}, b['ziua'], {}, b['model'], q=b['q']); x = pd.concat([pd.Series(s1['scor']), pd.Series(s2['scor'])], axis=1); y = pd.concat([pd.Series(w1), pd.Series(w2)], axis=1).fillna(0.)
        R['zile'][zi] = {'model': a['luna_model'], 'piete': [int(s1['piete']), int(s2['piete'])], 'scoruri comune': int(x.dropna().shape[0]), 'corelatie scoruri': round(float(x.dropna().corr().iloc[0, 1]), 6), 'pozitii': [len(w1), len(w2)], 'corelatie ponderi': round(float(y.corr().iloc[0, 1]), 6), 'suma diferentelor de pondere': round(float((y[0] - y[1]).abs().sum()), 5), 'expunere': round(float(y[0].abs().sum()), 3)}; print(zi, R['zile'][zi], round(time.time() - t0), 's', flush=True)
    json.dump(R, open(LCA + 'rez_cale_vie.json', 'w'), indent=1); print('gata')
