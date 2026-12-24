"""Reluarea serviciului pe un interval. python3 -B reluare.py <de la> <zile> <nume> [reporniri pe zi]"""
from lume_reluare import *
import shutil, random, traceback
from pariuai import cont_ai as CA
from pariuai.cont_ai import calcul, cotatii as Q, m2, cont as CT
def ruleaza(de_la, zile, nume, reporniri=0.0, setari=None, M=None, surse=None, strica=None, stare_zilnica=True, vorbeste=True):
    dosar = LCA + nume; shutil.rmtree(dosar, ignore_errors=True); os.makedirs(dosar + '/cont_ai'); json.dump(surse or {'finantare': 'oprita', 'model': 'oprita'}, open(dosar + '/cont_ai/surse.json', 'w')); M = M or Piata(); baza_piete(M, dosar + '/cont_ai/piete.db')
    m2.pentru_calcul = model2_din_scoruri(M); m2.istoricul = lambda d: d; m2.capat = lambda p: 10 ** 6; m2.adu = lambda *a, **k: None; zi0 = (pd.Timestamp(de_la) - E0).days; T = {'t': zi0 * ZI + 300.0}; jur, V, erori = [], [], []
    def fise_la(cale): zi = int(T['t'] // ZI); return {'instruments': [M.fise[x] for x in M.vii(zi)]}
    def cot():
        t = M.tickere(T['t']); t = strica(t, T['t']) if strica else t; return Q.din_kraken(t, T['t']), T['t']
    class Copil:
        def __init__(s, d, a, comanda=None, ce='calcul'): s.a, s.ce, s.la = a, ce, T['t']
        def stare(s, acum):
            if s.ce != 'calcul': return 1, 'fara antrenare in reluare'
            if acum - s.la < 60: return None
            return 0, json.loads(json.dumps(calcul.calculeaza(s.a, kraken=fise_la, binance=None, dormi=lambda x: None, ceas=lambda: T['t'], http=None)))
        def opreste(s): pass
    def rate_ist(x): h = int(T['t'] // ORA); return {k * ORA: r for k in range(h - 200, h + 1) for r in [M.rata(x, k, M.pret(x, k * ORA) or 0.)] if r is not None}
    def nou(): s = CA.Serviciu(dosar, setari=lambda: setari or {'stop_total_pct': 50.0, 'stop_zilnic_pct': 10.0, 'levier_global': 10, 'risc_pe_tranzactie_pct': 1.0}, cotatii=cot, motor=lambda: {}, porneste=Copil, rate_istorice=rate_ist, ceas=lambda: T['t'], jurnal=lambda m: jur.append((T['t'], str(m))), dormi=lambda x: None); return s
    vechi = CA.Serviciu._scrie_stare; CA.Serviciu._scrie_stare = lambda s, la: None; rnd = random.Random(5); s = nou(); nr_rep = 0; ult_zi = None
    while T['t'] < (zi0 + zile) * ZI:
        try: w = s.pas()
        except Exception as ex:
            erori.append((T['t'], repr(ex)[:300], traceback.format_exc().splitlines()[-3][:200])); w = 30.0
            if s.stricat: s.inchide(); s = nou()
            if len(erori) > 50: break
        t = T['t']; zi = int(t // ZI); activ = s._grabit(t) or s.copil is not None
        if zi != ult_zi and s.cont.ultima and int(s.cont.ultima // 86400000) == zi and not s.executori:
            ult_zi = zi; c = s.cont; V.append({'zi': zi, 'la': t, 'valoare': s.valoare(), 'brut': sum(abs(z['u']) * s._mij(x) for x, z in c.poz.items() if x in s.cot), 'poz': len(c.poz), 'm': dict(c.m), 'scala': dict(c.scala), 'cost': c.exec['cost'], 'com': c.exec['comisioane'], 'fin': c.exec['finantare'], 'tr': c.exec['tranzactii'], 'umbra': {k: c.valoare_umbra(k, s._preturi(b['u'])) for k, b in c.umbra.items()}, 'castig': {k: c.castig_sursa(k, s._preturi(c.poz)) for k in c.surse}, 'refuz': len(c.refuzuri)})
            if stare_zilnica and len(V) % 10 == 1: vechi(s, t)
            if vorbeste and len(V) % 20 == 0: print(E0 + pd.Timedelta(days=zi), round(V[-1]['valoare'], 1), 'poz', V[-1]['poz'], 'erori', len(erori), flush=True)
        if reporniri and rnd.random() < reporniri / 60: s.inchide(); s = nou(); nr_rep += 1; T['t'] += rnd.choice([8, 40, 700, 4000, 30000]); continue
        if activ: T['t'] += max(w, 1.0) if w < 20 else (61.0 if s.copil is not None else w)
        else: u = (int(t // ORA) + (t % ORA >= 16 * 60)) * ORA + 16 * 60 + 5; T['t'] = float(max(u, t + 20))
    CA.Serviciu._scrie_stare = vechi; s.cont.verifica(); return s, V, erori, jur, nr_rep, dosar, M
if __name__ == '__main__':
    t0 = time.time(); de, n, nume = sys.argv[1], int(sys.argv[2]), sys.argv[3]; rp = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0; s, V, er, jur, nr, dosar, M = ruleaza(de, n, nume, rp); pd.to_pickle({'V': V, 'erori': er, 'jurnal': jur, 'reporniri': nr, 'exec': s.cont.exec, 'ore_lipsa': s.cont.ore_lipsa}, LCA + nume + '.pkl')
    print('zile', len(V), 'valoare', round(V[-1]['valoare'], 2) if V else None, 'exec', {k: round(v, 2) for k, v in s.cont.exec.items()}, 'ore lipsa', round(s.cont.ore_lipsa, 1), 'reporniri', nr, '| erori', len(er), er[:3], '| jurnal', jur[:3], '| timp', round(time.time() - t0, 1))
