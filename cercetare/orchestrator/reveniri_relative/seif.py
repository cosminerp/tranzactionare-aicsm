"""O singura rulare: varianta aleasa (C1) pe tot istoricul, proba ca viitorul adaugat nu schimba deciziile din DEV, fluxul zilnic si seiful 2025-2026."""
from variante import *
Xd = incarca(); Wd = C1(Xd); X = incarca(pana='2027-01-01'); assert X['idx'][-1] < TAIERE; W = C1(X); n = len(Xd['idx']); s = [X['S'].index(c) for c in Xd['S']]
assert np.array_equal(W[:n][:, s], Wd), 'deciziile din DEV s-au schimbat dupa ce am adaugat viitorul'; print('deciziile din DEV: identice bit cu bit dupa adaugarea viitorului')
z, pm = ruleaza(X, W); z = z[z.expunere.ne(0).idxmax():]; f = flux('/home/claude/orch/comun/fluxuri/reziduuri.csv', z.brut, z.cost, z.finantare, z.expunere); print('flux scris:', len(f), 'zile, de la', f.index[0].date())
rez = deschide_seiful('reziduuri', {'id': 'C1', 'regula': 'dupa o cadere orara BTC+ETH de peste 5 sigma robuste cu volum de peste 5x, LONG 50/50 BTC si ETH la deschiderea urmatoare, 24 h de la ultimul semnal', 'cost': 'imediat', 'finantare': '10% pe an pe LONG'}, f.net, 'documentare; verdictul NU a fost scris in protocol inainte'); print(json.dumps(rez, ensure_ascii=False)); json.dump(rez, open(LUCRU + 'seif.json', 'w'), ensure_ascii=False)
