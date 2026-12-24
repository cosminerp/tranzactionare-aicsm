"""Pasul final, dupa ce varianta e scrisa in protocol. 1) python3 final.py flux <cheia variantei din runda.py>  -> fluxul (fara sa arate nimic de dupa 2024); 2) python3 final.py seif <cheia> -> deschide seiful o singura data."""
from runda import *
CH = '2026-12-23'
def scoruri(M, nume):                               # DEV din s4_, 2025-2026 din s4v_
    o = []
    for k in nume:
        a, = M.scor(f's4_{k}.npz', et='v4'); b, = M.scor(f's4v_{k}.npz', et='v4'); t = int(np.searchsorted(M.T, pd.Timestamp('2025-01-01'))); a[t:] = b[t:]; o.append(a)
    return o
def construieste(k):
    M0, S0 = incarca(); V0 = variante(M0, S0); nm, _, q = V0[k]; nume = {'1': ('ARB_7L', 'LIN_S'), '3': ('ARB_7L',), '4': ('LIN_S',), '5': ('LIN_7',), '6': ('ARB_7',), '9': ('ARB_7_G0', 'LIN_S_G0')}.get(k, ('ARB_7L', 'LIN_S') if k.endswith('L') else ('ARB_7', 'LIN_S'))
    M = Lume('v4', CH); s = scoruri(M, nume); q = {a: (b if a != 'curata' else [M.vol, M.r30, M.bm]) for a, b in q.items()}; dk, Wk = M.ruleaza(s, 'kraken', neted=1, **q); db, Wb = M.ruleaza(s, 'binance', neted=1, **q)
    # acelasi DEV ca in runda?
    for pn, d in (('kraken', dk), ('binance', db)): d0, _ = ruleaza(M0, V0, k, pn); x = (d.net.reindex(d0.index) - d0.net).abs().max(); print('DEV identic cu runda', pn, 'dif maxima', float(x))
    z = dk.index[0]; o = pd.concat([db[db.index < z], dk]); return M, nm, nume, q, o, dk, db, Wk, Wb
if __name__ == '__main__':
    fel, k = sys.argv[1:3]; M, nm, nume, q, o, dk, db, Wk, Wb = construieste(k); np.savez(L + 'W_final.npz', W=Wk, T=M.T.values.astype('datetime64[D]'), kraken=M.kraken.astype(str), activ=M.activ.astype(str), RK=M.RK.astype(np.float32)); FX = '/home/claude/orch/comun/fluxuri/'
    flux(FX + 'model2.csv', dk.brut, dk.cost, dk.fin, dk.expunere); b = db.loc[:DEV_PANA]; flux(FX + 'model2_binance_dev.csv', b.brut, b.cost, b.fin, b.expunere)      # Kraken complet (toata istoria) si, separat, dovada lunga Binance, numai DEV
    a_, _ = M.ruleaza(scoruri(M, nume), 'kraken', neted=1, **{**q, 'fel': 'asteptare'}); a_.to_csv(L + 'flux_kraken_asteptare.csv', float_format='%.7f'); db.to_csv(L + 'flux_binance_tot.csv', float_format='%.7f'); dk.to_csv(L + 'flux_kraken_tot.csv', float_format='%.7f')
    print('fluxuri scrise:', len(dk), 'zile Kraken de la', dk.index[0].date(), '|', len(b), 'zile Binance DEV; DEV Kraken:', json.dumps(masoara(dk.net)['dev_total']), 'DEV Binance:', json.dumps(masoara(b.net)['dev_total']))
    if fel == 'seif':
        d = {'id': k, 'nume': nm, 'scoruri': list(nume), 'universul': 'primele %d piete Kraken dupa volumul Kraken pe 30 de zile, univers complet' % q.get('top', 100), 'portofoliu': 'PROP: scor/volatilitate, neutru la dolari, BTC, ETH, media pietei si primul factor comun; banda radacina cubica', 'cost': q.get('fel', 'imediat') + ', spread istoric Kraken', 'finantare': 'finantare_zilnica_kraken', 'antrenare': 'lunar, mergand inainte'}
        r = deschide_seiful('model2', d, dk.net, motiv='varianta aleasa pe DEV dupa nota din protocol, scrisa inainte'); json.dump({'varianta': d, 'rezultat': r}, open(L + 'seif_model2.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(r, ensure_ascii=False))
