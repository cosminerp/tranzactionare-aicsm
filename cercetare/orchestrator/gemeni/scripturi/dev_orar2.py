"""DEV pe bare orare de tranzacții pentru familiile 4, 5, 7, 8 (și restul): provizoriu, până vin cotațiile. A doua coloană = executat la ora următoare."""
from perechi import *
SP = {k: (x.get('spread_pb') or 20) for k, x in C._C.items()}
def date_orare(S, fin):
    H = orar(test=(fin > DEV_FIN)); c, v = H['c'], H['vol']; y = {s: c[PF(s)][c.index < fin] for s in S}; vv = {s: v[PF(s)][v.index < fin] for s in S}; i0 = max(q.first_valid_index() for q in y.values()); ix = y[S[0]][i0:].index; ix = ix[ix < fin]; t = (ix - pd.Timestamp(0)).total_seconds().to_numpy().astype('int64') + 3600
    bun = np.all([(vv[s].reindex(ix) > 0).to_numpy() for s in S], axis=0); P = {s: np.where(bun, y[s].reindex(ix).to_numpy(float), np.nan) for s in S}; B = {s: (P[s] * (1 - SP[PF(s)] / 2e4), P[s] * (1 + SP[PF(s)] / 2e4)) for s in S}; return t, P, B
if __name__ == '__main__':
    import warnings; warnings.simplefilter('ignore')
    for fam, a, b in FAM:
        S = [a] + b.split('+'); t, P, B = date_orare(S, DEV_FIN_COREEA if fam == '5_coreea' else DEV_FIN); x, L, rd = construieste(fam, a, b, t, P, B, 3600); luni = len(t) / 24 / 30.4
        for W in (12, 48, 168):
            m, s = reper(t, x, W, 3600)
            for k in (2, 4):
                r = []
                for cost, pe in (('imediat', 0), ('imediat', 1), ('formula', 1)):
                    q = sumar(ruleaza(t, x, L, W, k, 3600, cost=cost, m=m, s=s, resetari=rd, pas_exec=pe, max_intarziere_s=4 * 3600), luni); r.append(f"{cost[:4]}{'/vechi' if pe == 0 else ''}: n{q['n']} brut {q.get('brut', '-')} net {q.get('net', '-')} t {q.get('t', '-')} plus {q.get('plus', '-')}%")
                print(f'{fam:11s} {a}-{b} W{W} k{k} | ' + ' | '.join(r))
