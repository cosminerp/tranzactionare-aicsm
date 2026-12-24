"""Teste de avarie pe codul din aplicatie, pornind din starea unei reluari scurte: (1) cadere intre alegere si ordine, (2) cadere cu ordine in asteptare, (3) o cotatie gresita o singura data la ora evaluarii, (4) piata fara cotatie, (5) oprire la -20% si repornire, (6) aplicatia oprita 3 zile, (7) schimbarea marimii din surse.json."""
from reluare import *
import shutil
M = Piata(); BAZA = LCA + 'av_baza'
class Banc:
    """un serviciu pe ceasul meu, pornit dintr-o copie a dosarului de baza"""
    def __init__(b, dosar, t, setari=None): b.dosar, b.T, b.setari, b.strica, b.jur, b.er = dosar, {'t': t}, setari or {'stop_total_pct': 50.0, 'stop_zilnic_pct': 10.0, 'levier_global': 10, 'risc_pe_tranzactie_pct': 1.0}, None, [], []; b.s = b.nou()
    def nou(b):
        T = b.T
        def cot(): t = M.tickere(T['t']); t = b.strica(t, T['t']) if b.strica else t; return Q.din_kraken(t, T['t']), T['t']
        class C:
            def __init__(s, d, a, comanda=None, ce='calcul'): s.a, s.ce, s.la = a, ce, T['t']
            def stare(s, acum):
                if s.ce != 'calcul': return 1, 'x'
                return None if acum - s.la < 60 else (0, json.loads(json.dumps(calcul.calculeaza(s.a, kraken=lambda c: {'instruments': [M.fise[x] for x in M.vii(int(T['t'] // ZI))]}, binance=None, dormi=lambda x: None, ceas=lambda: T['t'], http=None))))
            def opreste(s): pass
        ri = lambda x: {k * ORA: r for k in range(int(T['t'] // ORA) - 200, int(T['t'] // ORA) + 1) for r in [M.rata(x, k, M.pret(x, k * ORA) or 0.)] if r is not None}
        return CA.Serviciu(b.dosar, setari=lambda: b.setari, cotatii=cot, motor=lambda: {}, porneste=C, rate_istorice=ri, ceas=lambda: T['t'], jurnal=lambda m: b.jur.append(str(m)), dormi=lambda x: None)
    def mergi(b, pana, reface=True):
        while b.T['t'] < pana:
            try: w = b.s.pas()
            except Exception as ex:
                b.er.append(repr(ex)[:160]); w = 30.
                if b.s.stricat and reface: b.s.inchide(); b.s = b.nou()
            t = b.T['t']; activ = b.s._grabit(t) or b.s.copil is not None or b.s.alarma is not None; b.T['t'] = t + (61. if b.s.copil is not None else w) if activ else float(max((int(t // ORA) + (t % ORA >= 965)) * ORA + 965, t + 20))
        return b
    def stare(b): c = b.s.cont; return dict(valoare=round(b.s.valoare(), 2), varf=round(c.varf, 2), poz=len(c.poz), ordine=len(c.ordine), executori=len(b.s.executori), oprit=bool(c.oprit), zile=dict(list(c.zile.items())[-4:]), tr=c.exec['tranzactii'])
def pregateste():
    m2.pentru_calcul = model2_din_scoruri(M); m2.istoricul = lambda d: d; m2.capat = lambda p: 10 ** 6; m2.adu = lambda *a, **k: None; CA.Serviciu._scrie_stare = lambda s, la: None
    shutil.rmtree(BAZA, ignore_errors=True); os.makedirs(BAZA + '/cont_ai'); json.dump({'finantare': 'oprita', 'model': 'oprita'}, open(BAZA + '/cont_ai/surse.json', 'w')); baza_piete(M, BAZA + '/cont_ai/piete.db'); z = (pd.Timestamp('2025-02-04') - E0).days; b = Banc(BAZA, z * ZI + 300.).mergi((z + 1) * ZI + 60); print('baza, dupa prima zi:', b.stare(), b.er); return z + 1
def copie(n): d = LCA + 'av_' + n; shutil.rmtree(d, ignore_errors=True); shutil.copytree(BAZA, d); return d
if __name__ == '__main__':
    t0 = time.time(); z = pregateste(); teste = sys.argv[1:] or ['1', '2', '3', '4']
    if '1' in teste:                                                             # caderea exact dupa ce alegerea e scrisa, inainte de ordine
        b = Banc(copie('1'), z * ZI + 60.); orig = CA.Serviciu._trimite; CA.Serviciu._trimite = lambda s, la, inchide_tot=False: (_ for _ in ()).throw(SystemError('cadere simulata')); b.mergi(z * ZI + 1500); CA.Serviciu._trimite = orig; print('1. cadere intre alegere si ordine:', b.stare(), b.er[:2]); b.s.inchide(); b.s = b.nou(); b.mergi((z + 1) * ZI - 600); a = b.stare(); b.mergi((z + 1) * ZI + 3000); print('   in restul zilei:', a, '| a doua zi:', b.stare())
    if '2' in teste:
        b = Banc(copie('2'), z * ZI + 60.); b.mergi(z * ZI + 1140); a = b.stare(); b.s.inchide(); b.s = b.nou(); b.T['t'] += 5; b.mergi(z * ZI + 3500); print('2. cadere cu ordine in asteptare: inainte', a, '| dupa', b.stare(), b.er[:2]); b.s.cont.verifica()
    if '3' in teste:
        for ce, f in (('BTC x1,5 o singura citire', lambda t, la: [{**x, 'bid': x['bid'] * 1.5, 'ask': x['ask'] * 1.5} if x['symbol'] == 'PF_XBTUSD' else x for x in t]), ('toate pietele LONG x2 si SHORT la fel', None), ('fisa goala: 5 piete', lambda t, la: t[:5])):
            b = Banc(copie('3'), z * ZI + 60.); b.mergi(z * ZI + 5 * ORA + 900); v0 = b.stare(); lg = {s for s, q in b.s.cont.poz.items() if q['u'] > 0}; g = f or (lambda t, la: [{**x, 'bid': x['bid'] * 2, 'ask': x['ask'] * 2} if x['symbol'] in lg else x for x in t]); b.strica = g; b.mergi(z * ZI + 5 * ORA + 966); b.strica = None; b.mergi(z * ZI + 9 * ORA); print('3.', ce, ': inainte', v0['valoare'], v0['varf'], '| dupa', b.stare(), b.er[:1])
    if '4' in teste:
        b = Banc(copie('4'), z * ZI + 60.); x0 = max(b.s.cont.poz, key=lambda s: abs(b.s.cont.poz[s]['u'] * b.s.cont.pret[s])); b.strica = lambda t, la: [x for x in t if x['symbol'] != x0]; b.mergi((z + 1) * ZI); print('4. fara cotatie o zi pe', x0, b.stare(), '| pozitia ramane', x0 in b.s.cont.poz, b.er[:1]); b.strica = None; b.mergi((z + 2) * ZI); b.s.cont.verifica(); print('   dupa ce revine', b.stare())
    if '5' in teste:
        b = Banc(copie('5'), z * ZI + 60.); b.mergi(z * ZI + 5 * ORA + 1200); sh = {s: (1 if q['u'] > 0 else -1) for s, q in b.s.cont.poz.items()}; b.strica = lambda t, la: [{**x, **{k: x[k] * (1 - .75 * sh[x['symbol']] * (.5 if sh[x['symbol']] > 0 else 1)) for k in ('bid', 'ask', 'last')}} if x['symbol'] in sh else x for x in t]; b.mergi(z * ZI + 8 * ORA); print('5. prabusire de peste 20%:', b.stare(), b.s.cont.oprit, b.er[:1]); b.mergi((z + 1) * ZI + 5000); print('   a doua zi, oprit:', b.stare()); open(b.dosar + '/cont_ai/reporneste', 'w').close(); b.strica = None; b.mergi((z + 1) * ZI + 4 * ORA); print('   dupa repornire:', b.stare(), os.path.exists(b.dosar + '/cont_ai/reporneste')); b.mergi((z + 2) * ZI + 4 * ORA); b.s.cont.verifica(); print('   ziua urmatoare:', b.stare())
    if '6' in teste:
        b = Banc(copie('6'), (z + 3) * ZI + 7 * ORA); b.mergi((z + 3) * ZI + 9 * ORA); print('6. oprita 3 zile, pornita la 07:00:', b.stare(), 'ore finantare lipsa', b.s.cont.ore_lipsa, b.er[:1]); b.mergi((z + 4) * ZI + 3500); b.s.cont.verifica(); print('   ziua urmatoare:', b.stare())
    if '7' in teste:
        b = Banc(copie('7'), z * ZI + 60.); b.mergi(z * ZI + 3500); e = lambda: round(sum(abs(q['u']) * b.s.cont.pret[s] for s, q in b.s.cont.poz.items())); e0 = e(); json.dump({'finantare': 'oprita', 'model': 'oprita', 'model2': 'in_exercitiu'}, open(b.dosar + '/cont_ai/surse.json', 'w')); b.mergi((z + 1) * ZI + 3500); print('7. model2 scos din cont: expunere', e0, '->', e(), b.stare(), 'umbra model2 merge', len(b.s.cont.umbra['model2']['u'])); b.s.cont.verifica()
    print('timp', round(time.time() - t0, 1))
