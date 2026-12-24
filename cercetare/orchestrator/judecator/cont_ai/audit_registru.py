"""Audit independent al registrului: refac banii numai din randuri, cu formulele mele, si verific fiecare umplere fata de piata din clipa ei, finantarea ora de ora, lantul de amprente, ordinele ramase si unitatile."""
import sys, sqlite3, json, hashlib; sys.path.insert(0, '/home/claude/orch/s_judecator/livrare/cont_ai'); from lume_reluare import *
def audit(dosar, M, vorbeste=True):
    c = sqlite3.connect(f'file:{dosar}/cont_ai/cont_ai.db?mode=ro', uri=True); R = c.execute('SELECT nr, la, tip, date, prec, sha FROM evenimente ORDER BY nr').fetchall(); prec = ''; rupt = 0
    for nr, la, tip, t, p, s in R: rupt += p != prec or hashlib.sha256('\n'.join((prec, str(nr), str(la), tip, t)).encode()).hexdigest() != s; prec = s
    cash, poz, fin, com = 10000.0, {}, 0.0, 0.0; ord_, V, prob, fin_la, ore = {}, [], [], None, {}; umpl = 0; dub = 0; asimetrie = []; pret = {}; tip_n = {}; sl = []
    for nr, la, tip, t, *_ in R:
        d = json.loads(t); tip_n[tip] = tip_n.get(tip, 0) + 1
        if tip == 'start': fin_la = la; cash = d['capital']
        elif tip == 'ordin':
            for o in d['ordine']:
                dub += o['id'] in ord_ or any(x['sim'] == o['sim'] for x in ord_.values()); ord_[o['id']] = {**o, 'la': la}
        elif tip == 'anulare': ord_.pop(d['id'])
        elif tip == 'umplere':
            o = ord_.pop(d['id']); u, p = o['du'], d['pret']; umpl += 1; cash -= u * p + d['comision']; com += d['comision']; h = poz.get(o['sim'], 0.0) + u
            if abs(h) * p < 1e-6: poz.pop(o['sim'], None)
            else: poz[o['sim']] = h
            if d['fel'] != 'decontare':
                m = M.pret(o['sim'], la / 1000); z = E0 + pd.Timedelta(days=la // 86400000); s = M.sp.loc[z].get(o['sim'], np.nan) if z in M.sp.index else np.nan; s = min(max(float(s) if s == s else float(np.nanmedian(M.sp.loc[z])), .05), 400.); best = m * (1 + (1 if u > 0 else -1) * s / 2e4); av = (best - p) / m * 1e4 * (1 if u > 0 else -1); tick = o['tick'] / m * 1e4; sl.append(((p - m) / m * 1e4 * (1 if u > 0 else -1), d['comision_pb'], abs(u) * p, d['fel']))
                if av > 1.5 * tick + .05 and d['fel'] != 'umplut': prob.append((nr, o['sim'], round(av, 2), round(tick, 2), d['fel']))       # mai bun decat cel mai bun pret al partii opuse
                if d['fel'] == 'umplut' and (p - m) * (1 if u > 0 else -1) < -(s / 2 + 1.5 * tick) * m / 1e4 - 1e-12: prob.append((nr, o['sim'], 'pasiv sub piata', round((p - m) / m * 1e4, 2), round(s, 1)))
        elif tip == 'finantare':
            h = (d['pana_la'] - fin_la) / 3.6e6; x = sum(-u * d['rate'][s] * h for s, u in poz.items() if s in d['rate']); cash += x; fin += x; ore[int(fin_la // 3600000)] = ore.get(int(fin_la // 3600000), 0) + h
            if h < -1e-9: prob.append((nr, 'timp inapoi', h))
            fin_la = d['pana_la']
        elif tip == 'evaluare': pret.update(d['pret']); V.append((la, cash + sum(u * pret[s] for s, u in poz.items())))
        elif tip == 'decizie': pret.update(d['pret'])
    q = [x for x in ore.values()]; rez = {'randuri': len(R), 'lant_rupt': rupt, 'tipuri': tip_n, 'umpleri': umpl, 'ordine_ramase': len(ord_), 'ordine_dublate': dub, 'umpleri_imposibile': len(prob), 'exemple': prob[:5], 'finantare': fin, 'comisioane': com, 'ore_finantare_peste_o_ora': sum(x > 1 + 1e-6 for x in q), 'pozitii': len(poz)}
    S = pd.DataFrame(sl, columns=['pb', 'com', 'usd', 'fel']); rez['cost_mediu_pb'] = float(((S.pb + S.com) * S.usd).sum() / S.usd.sum()) if len(S) else None; rez['pasive_pct'] = float(100 * (S.fel == 'umplut').mean()) if len(S) else None; return rez, pd.Series({pd.Timestamp(a, unit='ms'): b for a, b in V}), poz, cash
if __name__ == '__main__':
    M = Piata(); from pariuai.cont_ai.registru import Registru; from pariuai.cont_ai.cont import Cont
    for nume in sys.argv[1:]:
        r, V, poz, cash = audit(LCA + nume, M); C = Cont(Registru(LCA + nume + '/cont_ai/cont_ai.db').citeste()); r['valoare_mea'], r['valoare_lui'] = float(V.iloc[-1]), C.valoare(); r['finantare_lui'], r['com_lui'] = C.exec['finantare'], C.exec['comisioane']; k = set(poz) | set(C.poz); r['dif_unitati_usd'] = max([abs(poz.get(s, 0) - C.poz.get(s, {}).get('u', 0)) * C.pret.get(s, 0) for s in k] or [0]); r['ore_lipsa_lui'] = C.ore_lipsa
        c1 = pd.Series({pd.Timestamp(a, unit='ms'): b for a, b, _ in C.curba}); r['dif_max_curba'] = float((V.reindex(c1.index) - c1).abs().max()); print(nume, json.dumps(r, ensure_ascii=False, default=float, indent=0)); json.dump(r, open(LCA + 'audit_' + nume + '.json', 'w'), default=float, ensure_ascii=False, indent=1)
