from binance_teren import *
Q = pd.read_pickle(L + 'binance_teren.pkl'); X, K, o = Q['X'], Q['K'], Q['o']; b = pd.read_pickle(L + 'baza_c.pkl')['baza']; XK = Date(); PK = pregateste(XK); KK = teren_kraken(XK, PK)
print('Binance 2020-2026', masura(o.net['2020':]), '\nBinance 04.2022-2026', masura(o.net['2022-04-22':]), '\nKraken 04.2022-2026', masura(b.net['2022-04-22':])); print('corelatie zilnica Kraken-Binance: tot', round(b.net['2022-04-22':].corr(o.net), 3), '2025-26', round(b.net['2025':].corr(o.net), 3))
def imp(K, sem, top=100):
    r = []
    for k in range(K.T):
        u = np.flatnonzero(K.el[k]); 
        if len(u) < 10: r.append((np.nan,) * 3); continue
        u = u[np.argsort(-K.vm[k, u])[:top]]; s = np.clip(sem[k, u], -.01, .01) * 36500; r.append((np.std(s), np.quantile(s, .9) - np.quantile(s, .1), np.quantile(s, .1)))
    return pd.DataFrame(r, K.zile, ['abatere', 'p90-p10', 'p10'])
a = imp(K, K.sem); c = imp(KK, KK.sem); print('imprastierea finantarii, % pe an, pe ani:'); print(pd.concat([a.groupby(a.index.year).mean().add_prefix('Bin_'), c.groupby(c.index.year).mean().add_prefix('Kra_')], axis=1).round(1).to_string())
# castigul pe chintile de finantare, piata cu piata (fara portofoliu): randamentul de a doua zi fata de media zilei
def chint(K, a, z, el=None):
    e = K.el if el is None else el; R = []; 
    for k in range(K.zile.get_loc(pd.Timestamp(a)), K.zile.get_loc(pd.Timestamp(z)) + 1):
        u = np.flatnonzero(e[k]); 
        if len(u) < 15: continue
        u = u[np.argsort(-K.vm[k, u])[:100]]; r = pd.Series(K.sem[k, u]).rank(pct=True).to_numpy(); q = np.minimum((r * 5).astype(int), 4); x = K.rz[k, u] - K.rz[k, u].mean(); R.append([x[q == j].mean() if (q == j).any() else 0 for j in range(5)] + [-(K.fin[k, u][q == j].mean()) if (q == j).any() else 0 for j in range(5)])
    R = np.array(R); return (R.mean(0) * 36500).round(0), [round(nw_t(R[:, j]), 1) for j in range(5)]
for nume, T in (('Kraken', KK), ('Binance', K)):
    for a_, z_ in (('2022-04-22', '2023-12-31'), ('2024-01-01', '2024-12-31'), ('2025-01-01', '2025-12-31'), ('2026-01-01', '2026-12-22')): m, t = chint(T, a_, z_); print(f'{nume:8s} {a_[:4]}-{z_[:4]} pret fata de media pietei pe cincimi (finantare mica -> mare), % pe an: {m[:5]} t {t} | finantare incasata de LONG {m[5:]}')
