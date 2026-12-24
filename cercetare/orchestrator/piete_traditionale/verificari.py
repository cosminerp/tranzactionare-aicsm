"""Verificari care NU aleg nimic (scrise in protocol). A pana la 31.12.2024; C3 si B4 dupa deschiderea seifului."""
from ruleaza_a import *
from familia_c import *
from ruleaza_c import preturi
def scurt(r): return {k: r[k] for k in ('net_an_pct', 'sharpe', 't', 'brut_an_pct', 'cost_an_pct', 'finantare_an_pct', 't_brut', 'scadere_max_pct')}
def verifica_a(parte):
    Y = yahoo(None); PL, CL = univers_lung(Y); PK, CK = kraken(Y); ck, fk = date_cost_kraken(PK); o = {}; rf = dobanzi(PL, Y)
    for et, k in () if parte == 2 else (('fara intarziere', dict(intarziere=0)), ('intarziere 1 zi (protocol)', {}), ('intarziere 3 zile', dict(intarziere=3)), ('decizie luni', dict(zi_decizie=0)), ('decizie vineri', dict(zi_decizie=4)), ('fara banda', dict(banda=0.0))):
        for nm, fel in (('A1', 'semn'), ('A2', 'tarie')): W, _, R = ponderi(PL, CL, fel, plafon=3.0, min_clase=3, min_piete=8, pana=DEV_PANA, **k); o[f'{nm} {et}'] = scurt(rezumat(bani(W, R, 5e-4, dobanda=rf)[0]))
        for nm, fel in (('A3', 'semn'), ('A4', 'tarie')): W, _, R = ponderi(PK, CK, fel, pana=DEV_PANA, **k); o[f'{nm} {et}'] = scurt(rezumat(bani(W, R, ck, fk, 0.0)[0]))
    if parte == 1: return o
    W, _, R = ponderi(PK, CK, 'tarie', pana=DEV_PANA); d0, _ = bani(W, R, ck, 0.0, 0.0); o['A4 LONG'] = scurt(rezumat(bani(W.clip(lower=0), R, ck, fk, 0.0)[0])); o['A4 SHORT'] = scurt(rezumat(bani(W.clip(upper=0), R, ck, fk, 0.0)[0]))
    for f in (0, .03, .05, .08, .10): o[f'A4 daca LONG plateste {int(100 * f)}% pe an'] = scurt(rezumat(bani(W, R, ck, f, 0.0)[0]))
    o['A4 finantare 2026 pe ambele parti (SHORT incaseaza)'] = scurt(rezumat(bani(W, R, ck, fk, fk)[0]))
    _, det = bani(W, R, ck, fk, 0.0); b = (W * R); o['A4 pe piata: brut % pe an'] = {s: round(100 * float(b[s]['2001-09-07':].sum()) / 23.3, 2) for s in W}
    W, _, R = ponderi(PL, CL, 'tarie', plafon=3.0, min_clase=3, min_piete=8, pana=DEV_PANA); r = R - rf.reindex(R.index).ffill()[R.columns] / 261; b = (W * r).T.groupby(CL).sum().T; o['A2 pe clasa: brut % pe an'] = {c: round(100 * float(x['1988-09-16':].sum()) / 36.3, 2) for c, x in b.items()}
    n = pe_zile(bani(W, R, 5e-4, dobanda=rf)[0].net)['1988-09-16':]; w = n.resample('W').sum().sort_values(ascending=False); o['A2 fara cele mai bune 10 saptamani, % pe an'] = round(100 * float(w.iloc[10:].sum()) / 36.3, 2); o['A2 regimuri crypto'] = pe_regim(n['2017-09-01':]); o['A2 fata de BTC'] = fata_de_btc(n)
    # scurgere: viitorul stricat dupa 10.06.2015 nu schimba nicio pondere dinainte
    g = np.random.default_rng(7); T = pd.Timestamp('2015-06-10'); P2 = {}
    for s, x in PK.items(): x = x[:DEV_PANA].copy(); m = x.index > T; x[m] = x[m] * np.exp(np.cumsum(g.standard_normal(m.sum()) * .05)); P2[s] = x
    W1, _, _ = ponderi(PK, CK, 'tarie', pana=DEV_PANA); W2, _, _ = ponderi(P2, CK, 'tarie', pana=DEV_PANA); o['viitor stricat: ponderi identice pana la 10.06.2015'] = bool(np.allclose(W1[:T], W2.reindex_like(W1)[:T]))
    # CL=F lipit fata de USO: cat falsifica
    a, u = Y['CL=F'].c.where(lambda v: v > 0).dropna(), Y['USO'].adj; j = pd.concat([a, u], axis=1, keys=['CL', 'USO']).dropna()[:DEV_PANA]; an = (j.index[-1] - j.index[0]).days / 365.25; o['petrol 2006-2024'] = {'CL=F lipit, % pe an': round(100 * float((j.CL.iloc[-1] / j.CL.iloc[0]) ** (1 / an) - 1), 1), 'USO (cu rostogolire), % pe an': round(100 * float((j.USO.iloc[-1] / j.USO.iloc[0]) ** (1 / an) - 1), 1)}
    return o
if __name__ == '__main__':
    parte = int(sys.argv[1]); o = verifica_a(parte); json.dump(o, open(LU + f'verificari_a{parte}.json', 'w'), ensure_ascii=False, indent=1, default=float)
    for k, v in o.items(): print(k, v)
