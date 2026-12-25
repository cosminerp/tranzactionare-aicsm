"""A treia măsură, cu zgomot mai mic: câștigul din bază = suma pe ordine a (valoare x baza la ordin), cu baza luată ca mediana pe 5 zile din jur (închideri în aceeași clipă, zile cu cel puțin 20 de tranzacții spot), în loc de un singur preț. Și ora primei tranzacții a tokenului."""
import sys; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/pereche_neutra'); from executie_cinstita import *
B = pregateste(); R = {}
if __name__ == '__main__':
    b = 1e4 * np.log(B['pc'] / B['sc']).where(B['n'] >= 20); med = b.rolling(5, center=True, min_periods=2).median(); H = B['H']; O = []
    for p in TOATE:
        n = H['n'][p].fillna(0) if p in H['n'] else None
        if n is None: continue
        for z, x in n.groupby(n.index.normalize()):
            k = np.flatnonzero(x.to_numpy() > 0)
            if len(k) and len(x) == 24: O.append((p[3:-3], z, k[0]))
    T = pd.DataFrame(O, columns=['pf', 'zi', 'ora']); print('prima ora cu tranzactie pe spot (24.11-23.12): in prima ora %.0f%%, dupa ora 3 %.0f%%, dupa ora 8 %.0f%% din zilele-piata' % tuple(100 * q for q in ((T.ora == 0).mean(), (T.ora >= 3).mean(), (T.ora >= 8).mean())), {k: round(v, 1) for k, v in T.groupby('pf').ora.mean().sort_values().items()})
    for e in ('deschidere', 'inchidere', 'mediu'):
        d, P, Q, J = ruleaza2(B, e); g = J[(J.zi >= '2026-08-01')].copy(); g['b'] = [med.at[z, p] if np.isfinite(med.at[z, p]) else np.nan for z, p in zip(g.zi, g.pf)]; lipsa = int(g.b.isna().sum()); g['b'] = g.b.fillna(0.); st = Q.loc['2026-07-31']; fin = Q.iloc[-1]; m0 = -(st * med.loc['2026-07-31'].fillna(0)).sum() * -1; m1 = -(fin * med.iloc[-1].fillna(0)).sum(); s = float((g.val * g.b).sum() + m0 + m1) / 1e4; x = d['2026-08-01':]; an = 36500 / len(x); baza_an = s * an; net = 36500 * float((x.fin - x.cost + x['div']).mean()) + baza_an; cap = 100 * 1.35 * float(x.spot.mean()); R[e] = dict(baza_robusta_an=round(baza_an, 2), net_pe_cont_an=round(net, 2), net_pe_capital_an=round(100 * net / cap, 1)); print(e, 'ordine', len(g), 'fara baza', lipsa, '| baza robusta %.2f pe an (masurata direct %.2f)' % (baza_an, 36500 * x.baza.mean()), '| net pe cont %.2f, pe capital %.1f' % (net, 100 * net / cap), '| baza medie la intrare %.1f, la iesire %.1f pb' % ((g.val * g.b)[g.val > 0].sum() / g.val[g.val > 0].sum(), (g.val * g.b)[g.val < 0].sum() / g.val[g.val < 0].sum()))
    json.dump(R, open(LP + 'rez_baza_robusta.json', 'w'), indent=1); print('zgomotul bazei pe o zi (abatere fata de mediana), pb:', {p[3:-3]: round(float((b[p] - med[p])['2026-08':].abs().median()), 1) for p in TOATE if b[p]['2026-08':].notna().sum() > 40})
