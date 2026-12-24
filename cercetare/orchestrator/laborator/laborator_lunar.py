"""LABORATORUL PERMANENT (Electric Wall TAI). O data pe luna, sau la cerere, reia aceleasi metode inghetate pe toate pietele Kraken si spune ce s-a schimbat.
Numai propune: nu trimite ordine, nu schimba nicio sursa din cont, nu citeste nimic din planul P+V. Numai date publice, fara chei.

  python laborator_lunar.py                      aduce zilele lipsa, calculeaza, scrie stare.json + arhiva lunii
  python laborator_lunar.py --fara-retea         numai calcul, pe ce exista in memorie
  python laborator_lunar.py --pana 2026-12-23    pana la o zi anume (implicit: ieri, UTC)
  --numai-date                                   aduce datele si se opreste: nu masoara, nu numara incercari (proba retelei)
  --de-la-zero                                   nu continua registrul si tabelul din prima_rulare/ (numai pentru probe)
  --radacina D:/AITrading_lucru/laborator   --date D:/AITrading_lucru/date_piata;D:/AITrading_lucru/modele/lent   --fara-model2   --minute 30
Intrerupt: se porneste din nou la fel si continua de unde a ramas. Pauza in jurul ferestrelor P+V. Prioritate mica."""
import argparse, json, os, subprocess, sys, time, traceback
def _mediu():
    """daca interpretorul n-are numpy/pandas, se reporneste singur cu python-ul aplicatiei"""
    try: import numpy, pandas; return                                                                # noqa: F401
    except ImportError: pass
    p = os.environ.get('AITRADING_PROIECT', 'D:/AITrading'); e = os.path.join(p, '.venv', 'Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if os.path.isfile(e) and os.path.abspath(e) != os.path.abspath(sys.executable): sys.exit(subprocess.call([e, *sys.argv], creationflags=0x08004000 if os.name == 'nt' else 0))
    sys.exit('Lipsesc numpy si pandas, iar python-ul aplicatiei nu a fost gasit.')
_mediu()
os.environ.setdefault('OMP_NUM_THREADS', '1')
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from laborator import aduce, judeca as J, memorie as mem, metode as me
from laborator.clase import CLASE, NUME_CLASA, baza, clasa, moneda, yahoo, TREND_TRAD, XSPOT
from laborator.model2 import model2
PORNIT = '2026-12-24'                                                                                # prima zi pe care niciun studiu n-a vazut-o
METODE = [('trend', 'Trend pe fiecare piață', 'Cumpără ce urcă și vinde ce coboară, după mișcarea pe 1, 3 și 12 luni.', 'studiul TRADIȚIONAL'), ('trend_cont', 'Trendul din cont', 'Regula de trend care rulează acum în cont, o dată pe săptămână.', 'regula aplicației'),
          ('ordonare', 'Ordonare după 28 de zile', 'Cumpără piețele care au urcat cel mai mult într-o lună și le vinde pe cele care au scăzut cel mai mult.', 'studiul STRATEGII'), ('finantare', 'Finanțarea F7', 'Cumpără piețele unde LONG plătește puțin și vinde pe cele unde plătește mult.', 'studiul FINANȚARE'),
          ('revenire', 'Revenire după șoc', 'După o zi cu mișcare neobișnuit de mare, stă 1–5 zile contra ei.', 'studiile REZIDUURI și STRATEGII'), ('model2', 'Modelul zilnic 2', 'Ordonează monedele după câștigul calculat pe 7 zile și stă neutru față de piață.', 'studiul MODEL2'),
          ('neutru', 'Perechea neutră', 'Ține acțiunea spot și vinde perpetuul ei: câștigă din finanțare, prețul nu contează.', 'studiul FINANȚARE'), ('c3', 'SOXL + SOXS', 'Vinde amândouă fondurile cu levier pe semiconductori, care pierd din salturile zilnice.', 'studiul TRADIȚIONAL'), ('listari', 'Listări noi', 'Vinde monedele listate de 14–90 de zile, acoperit cu Bitcoin și Ethereum.', 'studiul LISTĂRI')]
NUME_METODA = {m[0]: m[1] for m in METODE}
SCURT = {'metale': 'Metale', 'energie': 'Energie', 'indici': 'Indici', 'actiuni_sua': 'Acț. SUA', 'actiuni_asia': 'Acț. Asia', 'valute': 'Valute', 'monede_mari': 'Mari', 'monede_mici': 'Mici', 'monede': 'Toate'}      # antete inguste, ca tabelul sa incapa pe ecran
TOATE = [c for c, _ in CLASE]
SE_APLICA = {'trend': ['metale', 'energie', 'indici', 'actiuni_sua', 'actiuni_asia', 'valute', 'monede_mari', 'monede_mici'], 'trend_cont': ['monede_mari', 'monede'], 'ordonare': ['actiuni_sua', 'monede_mari', 'monede_mici'], 'finantare': ['actiuni_sua', 'monede_mari', 'monede_mici', 'monede'],
             'revenire': ['metale', 'energie', 'indici', 'actiuni_sua', 'actiuni_asia', 'valute', 'monede_mari', 'monede_mici'], 'model2': ['monede'], 'neutru': ['actiuni_sua'], 'c3': ['actiuni_sua'], 'listari': ['monede_mici']}
DE_CE_NU = {'trend': 'se măsoară separat pe monede mari și mici', 'trend_cont': 'regula din cont e numai pentru monede', 'ordonare': 'cere cel puțin 10 piețe în clasă', 'finantare': 'cere cel puțin 10 piețe în clasă', 'revenire': 'se măsoară separat pe monede mari și mici', 'model2': 'e antrenat numai pe monede, toate deodată', 'neutru': 'cere acțiuni care există și ca token spot pe Kraken', 'c3': 'e făcută numai din SOXL și SOXS', 'listari': 'e făcută numai pentru monede tinere'}
NEVAZUT = {'trend|monede_mari': PORNIT, 'trend|monede_mici': PORNIT, 'ordonare|monede_mari': PORNIT, 'ordonare|monede_mici': PORNIT, 'revenire|monede_mari': PORNIT, 'revenire|monede_mici': PORNIT, 'trend_cont|monede': PORNIT, 'trend_cont|monede_mari': PORNIT, 'neutru|actiuni_sua': PORNIT, 'c3|actiuni_sua': PORNIT}
STARI = {'trend_cont|monede': 'in_cont', 'trend_cont|monede_mari': 'in_cont', 'model2|monede': 'in_cont', 'finantare|monede': 'in_exercitiu'}
SURSE_APP = {'trend_saptamanal': 'trend_cont|monede', 'trend_btc_eth': 'trend_cont|monede_mari', 'model2': 'model2|monede', 'finantare': 'finantare|monede', 'neutru': 'neutru|actiuni_sua', 'neutru_actiuni': 'neutru|actiuni_sua', 'listari': 'listari|monede_mici', 'c3': 'c3|actiuni_sua'}
OPRIRE = {'finantare|monede': 13.0}                                                                  # pragul de scadere din protocolul ei; la restul: 1,5 x scaderea maxima din istoric
ISTORIC_INCERCARI = [('traditional_relativ', '24.12.2026'), ('traditional_noapte', '24.12.2026'), ('reziduuri', '24.12.2026'), ('listari', '24.12.2026'), ('finantare', '24.12.2026'), ('model2', '24.12.2026')]      # seifurile deschise pana acum

def prioritate_mica():
    try:
        if os.name == 'nt': import ctypes; k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)
        else: os.nice(10)
    except Exception: pass                                                                            # noqa: BLE001
class Amanat(Exception):
    """o casuta care ramane la cifrele vechi dintr-un motiv stiut (date lipsa), nu dintr-o greseala de cod"""
mic = lambda n: n[0].lower() + n[1:]
CAMPURI = ('luna_pct', 'luna_in_curs_pct', 'an_pct', 'an_zile', 'pornire_pct', 'pornire_zile', 'an_cost_pct', 'an_finantare_pct', 'an_cost_x15_pct', 'nevazut_de_la', 'nevazut_zile', 'nevazut_pe_an_pct', 't_nevazut', 'tot_pe_an_pct', 't_tot', 'scadere_max_pct', 'scadere_acum_pct', 'din', 'pana')      # aceleasi in fiecare casuta; None = nu stim
class Rulare:
    def __init__(s, a):
        s.a = a; s.rad = os.path.abspath(a.radacina); [os.makedirs(os.path.join(s.rad, d), exist_ok=True) for d in ('', 'fluxuri', 'arhiva', 'calcule', 'model2')]; s.t0 = time.time(); s.av = []; s.M = mem.Memorie(s.rad); s.f_stare = os.path.join(s.rad, 'stare.json'); s.vechi = mem.citeste_json(s.f_stare)
        s.pana = pd.Timestamp(a.pana) if a.pana else pd.Timestamp(time.time(), unit='s').normalize() - pd.Timedelta(days=1); s.log = open(os.path.join(s.rad, 'jurnal.txt'), 'a', encoding='utf-8')
    def j(s, t): l = f'{time.strftime("%d.%m %H:%M:%S")} {t}'; print(l, flush=True); s.log.write(l + '\n'); s.log.flush()
    def spune(s, mesaj, stare='ruleaza'):
        """in timpul rularii ecranul pastreaza tabelul vechi; se schimba numai starea si mesajul"""
        d = dict(s.vechi or {'schema': 'laborator-1', 'casute': [], 'clase': [], 'metode': [], 'schimbari': []}); d.update(la=int(time.time() * 1000), stare=stare, mesaj=mesaj); mem.scrie_json(s.f_stare, d); s.j(mesaj)
    def date_noi(s):
        baze = [x for x in (s.a.date or '').split(';') if x] + [os.path.join(AICI, 'laborator', 'samanta')]; lipsa = mem.importa(s.M, baze, s.j)
        if lipsa: s.j('fisiere de baza lipsa: ' + ', '.join(lipsa))
        f = os.path.join(s.rad, 'adus.json'); ad = mem.citeste_json(f, {}) or {}
        if s.a.fara_retea or ad.get('pana') == str(s.pana.date()) and ad.get('complet'): return
        if ad.get('pana') != str(s.pana.date()): ad = {'pana': str(s.pana.date()), 'gata': []}
        A = aduce.Aduce(s.M, s.pana, jurnal=s.j); inst = [k for k in (s.M.panou('kraken_viu') or {'c': pd.DataFrame()})['c'].columns]; Y = {'SOXL', 'SOXS'} | {y for c in TREND_TRAD.values() for y in c}
        def ya(): I = {x['symbol'].upper(): x.get('category', '') for x in mem.citeste_json(os.path.join(s.M.d, 'kraken_instrumente.json'), []) or []}; A.yahoo(sorted((Y | {yahoo(k) for k, c in I.items() if clasa(k, c) in ('actiuni_sua', 'actiuni_asia')}) - {None}))
        pasi = [('kraken', 'prețurile, finanțarea și spreadurile Kraken', A.kraken), ('yahoo', 'prețurile de pe bursă', ya), ('xspot', 'acțiunile spot de pe Kraken', A.xspot), ('binance', 'contractele și finanțarea Binance', lambda: A.binance(not s.a.fara_model2))]
        for i, (n, t, g) in enumerate(pasi):
            if n in ad['gata']: continue
            aduce.liniste(); s.spune(f'Aduce {t} ({i + 1} din {len(pasi)}).')
            try: g(); ad['gata'].append(n); mem.scrie_json(f, ad)
            except Exception as e: s.av.append(f'{t}: nu s-au putut aduce acum ({type(e).__name__}); s-au folosit datele mai vechi.'); s.j(traceback.format_exc()[-800:])          # noqa: BLE001
        for n, e in A.erori.items(): s.av.append(f"{n}: {e['cate']} cereri fără răspuns, de exemplu {e['exemple'][0]}.")
        ad['complet'] = len(ad['gata']) == len(pasi); mem.scrie_json(f, ad); s.M.uita()
    def stari(s):
        """ce e in cont si ce e in exercitiu: din fisierul contului AI, daca se poate citi; altfel lista de mai sus"""
        o = dict(STARI); f = s.a.stare_cont or os.path.join(os.environ.get('AITRADING_PROIECT', ''), 'date', 'cont_ai', 'stare.json'); d = mem.citeste_json(f) if f else None
        if d and d.get('surse'):
            o = {}
            for x in d['surse']:
                k = SURSE_APP.get(x.get('id'))
                if k and x.get('stare') in ('in_cont', 'in_exercitiu'): o[k] = x['stare']
        return o
    def flux(s, cheie, f):
        """calculeaza o casuta (sau o reia din `calcule`), apoi o lipeste la arhiva: zilele deja scrise nu se mai schimba"""
        n = cheie.replace('|', '__'); c = os.path.join(s.rad, 'calcule', f'{n}_{s.pana.date()}.csv')
        if os.path.exists(c): d = pd.read_csv(c, index_col=0, parse_dates=True)
        else:
            t = time.time(); d = f(); d = d if d is not None and (d.expunere > 0).any() else None
            if d is None: return None
            d = d[d.index <= s.pana][['brut', 'cost', 'finantare', 'expunere']]; d.index.name = 'zi'; d.to_csv(c + '.tmp', float_format='%.9f'); mem.pune_in_loc(c + '.tmp', c); s.j(f'  {cheie}: {time.time() - t:.1f} s, {len(d)} zile'); d = pd.read_csv(c, index_col=0, parse_dates=True)      # citit inapoi: o rulare reluata da exact acelasi tabel ca una intreaga
        a = os.path.join(s.rad, 'fluxuri', n + '.csv')
        if os.path.exists(a):
            v = pd.read_csv(a, index_col=0, parse_dates=True); com = d.index.intersection(v.index)[-365:]
            if len(com) >= 30:
                dif = 365 * float((J.net(d).reindex(com) - J.net(v).reindex(com)).mean())
                if abs(dif) > .005: s.av.append(f"{NUME_METODA[cheie.split('|')[0]]}, {mic(NUME_CLASA[cheie.split('|')[1]])}: trecutul recalculat diferă de arhivă cu {J._ro(round(100 * dif, 1))} puncte pe an; rămâne arhiva.")
            d = pd.concat([v, d[d.index > v.index[-1]]])
        d.to_csv(a + '.tmp', float_format='%.9f'); mem.pune_in_loc(a + '.tmp', a); return d[d.index <= s.pana]
    def clase(s, L):
        o = []; z30 = L.zile[-30:]; spr = L.spread().iloc[-1]; med = L.usd.tail(30).median(); vii = [k for k in L.S if k in L.inst] if L.inst else L.S; rg = med.reindex([k for k in vii if L.clasa[k] == 'monede']).rank(ascending=False)
        for c, n in CLASE:
            S = [k for k in vii if L.clasa[k] == c] if not c.startswith('monede') else [k for k in rg.index if me.LOCURI[c][0] <= rg[k] <= me.LOCURI[c][1]]; prag = me.VOL_TRANZACTIONABIL if not c.startswith('monede') else 25000; tr = [k for k in S if np.nan_to_num(med.get(k)) >= prag]; f = L.fk.reindex(columns=S).reindex(z30).mean() * 365; q = tr or S; pe = lambda x: J._r(100 * float(np.nanmedian([x.get(k, np.nan) for k in q])), 1) if q and np.isfinite([x.get(k, np.nan) for k in q]).any() else None; sp = [spr.get(k, np.nan) for k in q]
            o.append({'id': c, 'nume': n, 'scurt': SCURT[c], 'piete': len(S), 'tranzactionabile': len(tr), 'lista': [moneda(k) if c.startswith('monede') else baza(k) for k in sorted(S, key=lambda k: -np.nan_to_num(med.get(k)))][:20], 'finantare_long_an_pct': pe(f), 'cost_latura_pb': J._r(6 + float(np.nanmedian(sp)) / 2, 1) if q and np.isfinite(sp).any() else None})
        return o
    def ultima_zi_buna(s):
        """ultima zi in care au venit si preturile, si finantarea Kraken, si finantarea Binance la cel putin jumatate din pietele vii; o zi incompleta nu intra in arhiva, care nu se mai schimba"""
        inst = [x['symbol'].upper() for x in mem.citeste_json(os.path.join(s.M.d, 'kraken_instrumente.json'), []) or [] if x['symbol'].upper().startswith('PF_')]; bn = [x['symbol'] for x in mem.citeste_json(os.path.join(s.M.d, 'binance_perp_info.json'), []) or [] if x.get('status') == 'TRADING' and x.get('quoteAsset') == 'USDT' and x.get('contractType') == 'PERPETUAL']; u = s.pana
        for nume, camp, vii, cond in (('kraken_viu', 'c', inst, lambda x: x.notna()), ('kraken_ora', 's', inst, lambda x: x.notna()), ('kraken_fin', 'ore', inst, lambda x: x >= 20), ('binance_fin', 'f', bn, lambda x: x.notna())):
            P = s.M.panou(nume, s.pana)
            if not P or not vii: continue
            x = P[camp].tail(400); x = x[[k for k in vii if k in x.columns]]
            if x.shape[1]: b = cond(x).mean(axis=1); b = b[b >= .5]; u = min(u, b.index[-1]) if len(b) else u
        return u
    def ruleaza(s):
        verifica_amprente(); a = s.a; s.date_noi()
        if a.numai_date: s.j('avertismente: ' + ('; '.join(s.av) or 'niciunul')); s.spune(f'Datele sunt aduse până la {s.ultima_zi_buna():%d.%m.%Y}. Nu s-a măsurat nimic; tabelul e cel dinainte.', 'gata'); return
        aduce.liniste() if not a.fara_retea else None; s.spune('Calculează metodele pe toate clasele.'); buna = s.ultima_zi_buna()
        if buna < s.pana: s.av.append(f'Datele complete se opresc la {buna:%d.%m.%Y}; s-a calculat până acolo.'); s.pana = buna
        L = me.Lume(s.M, s.pana); yv = max((x.index[-1] for k, x in L.Y.items() if k in ('^GSPC', 'GC=F')), default=pd.Timestamp(0)); bursa = yv >= s.pana - pd.Timedelta(days=5); xs = s.M.panou('xspot', s.pana); spot = bool(xs) and xs['c'].index[-1] >= s.pana - pd.Timedelta(days=1)
        reg = J.Registru(os.path.join(s.rad, 'registru.jsonl')); reg.adauga([{'cheie': f'seif|{t}', 'fel': 'seif deschis inainte de laborator', 'tema': t, 'cand': z} for t, z in ISTORIC_INCERCARI]); am = J._amprenta({'regula': J.REGULA, 'protocol': _protocol(), 'cod': amprente()}); st = s.stari(); cl = s.clase(L); tr = {c['id']: c['tranzactionabile'] > 0 for c in cl}; fx, erori = {}, {}
        for m, _, _, _ in METODE:
            for c in SE_APLICA[m]:
                if not a.fara_retea: aduce.liniste()
                k = f'{m}|{c}'
                if m == 'model2':
                    g = lambda: model2(L, os.path.join(s.rad, 'model2'), s.j, liniste=aduce.liniste if not a.fara_retea else (lambda: None))
                    if not a.fara_model2 and time.time() - s.t0 - aduce.PAUZA[0] > 60 * a.minute * .7: a.fara_model2 = True; s.av.append('Modelul zilnic 2 rămâne la ultima lui zi: nu mai încăpea în timpul rulării. Îl reia rularea următoare.')
                    if a.fara_model2: g = lambda: model2(_Taiat(L), os.path.join(s.rad, 'model2'), s.j)
                else: g = lambda m=m, c=c: getattr(me, m)(L, c)
                try:
                    if not bursa and (not c.startswith('monede')) and m != 'neutru': raise Amanat(f'prețurile de pe bursă se opresc la {yv:%d.%m.%Y}')
                    if not spot and m == 'neutru': raise Amanat('lipsesc prețurile spot ale acțiunilor')
                    fx[k] = s.flux(k, g)
                except Exception as e:                                                                 # noqa: BLE001
                    st_ = isinstance(e, Amanat); erori[k] = type(e).__name__; s.av.append(f'{NUME_METODA[m]}, {mic(NUME_CLASA[c])}: rămâne la cifrele vechi; ' + (f'{e}.' if st_ else f'calculul a dat o eroare ({type(e).__name__}: {str(e)[:80]}).')); s.j(f'  {k}: amânat, {e}' if st_ else traceback.format_exc()[-900:]); v = os.path.join(s.rad, 'fluxuri', k.replace('|', '__') + '.csv'); fx[k] = pd.read_csv(v, index_col=0, parse_dates=True) if os.path.exists(v) else None
        fd = os.path.join(s.rad, 'dovezi.json'); dov = mem.citeste_json(fd, {}) or {}
        for k, d in fx.items():                                                                      # ce promitea fiecare metoda: istoricul ei pana la pornirea laboratorului, inghetat la prima rulare
            if k not in dov and d is not None and (d[d.index < PORNIT].expunere > 0).sum() > 180: n = J.net(d[d.index < PORNIT]); n = n[n.ne(0).idxmax():]; q = n.cumsum(); dd = float((q.cummax().clip(lower=0) - q).max()); dov[k] = {'pe_an_pct': J._pct(365 * n.mean()), 'vol_an_pct': J._pct(n.std() * 365 ** .5), 'scadere_max_pct': J._pct(dd), 'zile': len(n)} | ({'scadere_oprire_pct': OPRIRE[k]} if k in OPRIRE else {})
        mem.scrie_json(fd, dov); fise = {k: J.fisa(d, NEVAZUT.get(k, '2025-01-01'), PORNIT) if d is not None and tr.get(k.split('|')[1], True) else None for k, d in fx.items()}
        noi = reg.adauga([{'cheie': f"{k}|{f['pana']}|{am}", 'fel': 'casuta', 'casuta': k, 'pana': f['pana'], 'cand': time.strftime('%d.%m.%Y %H:%M'), 'regula': am, 't_nevazut': f['t_nevazut'], 'nevazut_zile': f['nevazut_zile'], 'an_pct': f['an_pct']} for k, f in fise.items() if f]); cas = []
        def casute(F, cu_luni=True):
            o = []
            for k, f in F.items():
                m, c = k.split('|'); v, mo = J.verdict(f, reg.total, st.get(k, 'afara'), dov.get(k), tr.get(c, True)); x = {'metoda': m, 'clasa': c, 'nume': f'{NUME_METODA[m]} · {NUME_CLASA[c]}', 'verdict': v, 'motiv': mo, 'stare': st.get(k, 'afara')}
                if f: n = J.net(fx[k]); lu = n.groupby(n.index.to_period('M')).sum().tail(13); x.update({q: f[q] for q in CAMPURI}); x['luni_pct'] = [[str(p), J._pct(q)] for p, q in lu.items()] if cu_luni else None
                else: x.update({q: None for q in CAMPURI}); x['luni_pct'] = []
                if k in erori: x['neactualizata'] = True
                o.append(x)
            return o
        cas = casute(fise)
        V = s.vechi if s.vechi and s.vechi.get('casute') and s.vechi.get('date_pana_la') != str(s.pana.date()) else mem.citeste_json(os.path.join(s.rad, 'precedenta.json')); vii = sorted(L.inst); sch = J.schimbari(cas, V, vii, V.get('piete_kraken') if V else None)
        if s.vechi and s.vechi.get('casute') and s.vechi.get('date_pana_la') != str(s.pana.date()): mem.scrie_json(os.path.join(s.rad, 'precedenta.json'), s.vechi)
        cmpr = {'pana': V['date_pana_la'], 'refacut': False} if V else None
        if not V:                                                                                    # prima rulare: comparatia se face cu tabelul de acum 30 de zile, refacut cu aceleasi reguli (nu se numara ca incercare si nu poate propune nimic)
            z30 = s.pana - pd.Timedelta(days=30); vechi = {k: J.fisa(d[d.index <= z30], NEVAZUT.get(k, '2025-01-01'), PORNIT) if d is not None and tr.get(k.split('|')[1], True) and len(d[d.index <= z30]) else None for k, d in fx.items()}; V30 = {'casute': [x for x in casute(vechi, False) if vechi[x['metoda'] + '|' + x['clasa']]]}; sch = [x for x in J.schimbari(cas, V30) if x['fel'] != 'casuta_noua']; cmpr = {'pana': str(z30.date()), 'refacut': True}
            ap = [k for k, x in L.inst.items() if x.get('openingDate') and pd.Timestamp(x['openingDate'][:10]) > z30 and clasa(k, x.get('category', ''))]; f = os.path.join(s.M.d, 'kraken_scoase.csv'); di = [l.split(',')[0] for l in open(f, encoding='utf-8') if l.startswith('PF_') and ',' in l and z30 < pd.Timestamp(l.strip().split(',')[1]) <= s.pana] if os.path.exists(f) else []; sch += J.schimbari([], {'casute': []}, ap, di) if ap or di else []
        luna = next((f['luna'] for f in fise.values() if f), None); rz = {v: sum(c['verdict'] == v for c in cas) for v in J.VERDICTE}; prag = J.prag_t(reg.total)
        o = {'schema': 'laborator-1', 'la': int(time.time() * 1000), 'stare': 'gata', 'mesaj': f'Laboratorul a terminat. Date până la {s.pana:%d.%m.%Y}.', 'pornit_la': PORNIT, 'date_pana_la': str(s.pana.date()), 'luna': luna, 'urmatoarea': str((s.pana + pd.offsets.MonthBegin(1) + pd.Timedelta(days=1)).date()), 'pe_scurt': _pe_scurt(cas, rz, sch, V, s.pana), 'comparat_cu': cmpr, 'schimbari': sch, 'rezumat_verdicte': rz, 'clase': cl, 'metode': [{'id': m, 'nume': n, 'ce_face': f, 'sursa': q} for m, n, f, q in METODE], 'casute': cas,
             'nu_se_aplica': [{'metoda': m, 'clasa': c, 'motiv': DE_CE_NU[m]} for m, _, _, _ in METODE for c in TOATE if c not in SE_APLICA[m]], 'incercari': {'total': reg.total, 'luna': noi, 'prag_t': J._r(prag), 'zile_nevazute_cerute': J.REGULA['zile_nevazute_min']}, 'avertismente': s.av, 'piete_kraken': vii, 'minute': J._r((time.time() - s.t0) / 60, 1)}
        mem.scrie_json(s.f_stare, o); mem.scrie_json(os.path.join(s.rad, 'arhiva', f'{s.pana.date()}.json'), o); s.vechi = o; s.j(o['mesaj'] + ' ' + o['pe_scurt']); [mem.sterge(os.path.join(s.rad, 'calcule', f)) for f in os.listdir(os.path.join(s.rad, 'calcule')) if str(s.pana.date()) not in f]; return o
class _Taiat:
    """aceeasi lume, oprita la ultima zi a modelului 2 (cand modelul nu se continua acum)"""
    def __init__(s, L): s.L = L; st = mem.citeste_json(os.path.join(L.M.rad, 'model2', 'stare.json')); s.pana = min(L.pana, pd.Timestamp(st['zi']) if st else pd.Timestamp('2026-12-23'))
    def __getattr__(s, k): return getattr(s.L, k)
AICI = os.path.dirname(os.path.abspath(__file__))
def _sha(f): import hashlib; return hashlib.sha256(open(f, 'rb').read().replace(b'\r\n', b'\n')).hexdigest()[:16]
def _protocol():
    f = os.path.join(AICI, 'protocol.json'); return _sha(f) if os.path.exists(f) else 'fara protocol'
INGHETATE = ['laborator/metode.py', 'laborator/judeca.py', 'laborator/model2.py', 'laborator/clase.py', *('laborator/inghetate/' + x for x in ('semnal_model2.py', 'neutru_actiuni.py', 'semnal_listari.py', 'trend_lent.py', 'nasteri.json', 'flux_model2.csv', 'model2_pozitii.json'))]
def amprente(): return {f: _sha(os.path.join(AICI, f)) for f in INGHETATE}
class ReguliSchimbate(Exception): pass
def verifica_amprente():
    """o regula inghetata nu se schimba pe tacute: daca un fisier difera de AMPRENTE.json, laboratorul se opreste"""
    a = mem.citeste_json(os.path.join(AICI, 'AMPRENTE.json')); dif = [f for f, h in amprente().items() if a and a.get(f) != h]
    if dif: raise ReguliSchimbate('Laboratorul nu a pornit: reguli înghețate modificate (' + ', '.join(dif) + '). O regulă nouă cere protocol nou și AMPRENTE.json refăcut.')
def _pe_scurt(cas, rz, sch, V, pana):
    p = [c['nume'] for c in cas if c['verdict'] == 'de propus']; r = [c['nume'] for c in cas if c['verdict'] == 's-a stricat']; u = [c['nume'] for c in cas if c['verdict'] == 'de urmărit']; t = f'{len(cas)} de combinații măsurate până la {pana:%d.%m.%Y}. '
    t += ('De propus: ' + ', '.join(p) + '. ') if p else 'Nimic de propus. '
    if r: t += 'S-au stricat: ' + ', '.join(r) + '. '
    t += f'De urmărit: {len(u)}; nu: {rz["nu"]}. '; k = [x for x in sch if x['fel'] == 'verdict']; n = len(k); v = 'nu s-a schimbat niciun verdict' if n == 0 else 's-a schimbat un verdict' if n == 1 else f's-au schimbat {n} verdicte'; return t + (f'Față de rularea trecută {v}.' if V else f'E prima rulare; față de acum o lună (tabel refăcut cu aceleași reguli) {v}.')
def argumente(x=None):
    l = os.environ.get('AITRADING_LUCRU', 'D:/AITrading_lucru'); p = argparse.ArgumentParser(description='Laboratorul permanent'); p.add_argument('--radacina', default=os.path.join(l, 'laborator')); p.add_argument('--date', default=';'.join(os.path.join(l, d) for d in ('date_piata', 'modele/lent', 'date'))); p.add_argument('--pana'); p.add_argument('--fara-retea', action='store_true'); p.add_argument('--fara-model2', action='store_true'); p.add_argument('--stare-cont'); p.add_argument('--de-la-zero', action='store_true'); p.add_argument('--numai-date', action='store_true'); p.add_argument('--minute', type=float, default=30); return p.parse_args(x)
def incuie(cale):
    """lacat tinut de sistem: se elibereaza singur cand procesul moare, oricum ar muri. None = alt laborator ruleaza chiar acum"""
    h = open(cale, 'a+b')
    try:
        if os.name == 'nt': import msvcrt; os.lseek(h.fileno(), 0, 0); msvcrt.locking(h.fileno(), msvcrt.LK_NBLCK, 1)
        else: import fcntl; fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return h
    except OSError: h.close(); return None
def porneste_de_la(prima, rad):
    """prima pornire pe stație continuă laboratorul de aici: registrul încercărilor, tabelul și dovezile; dacă există deja un registru, nu atinge nimic"""
    if os.path.exists(os.path.join(rad, 'registru.jsonl')) or not os.path.exists(os.path.join(prima, 'registru.jsonl')): return False
    for f in ('dovezi.json', 'stare.json', 'registru.jsonl'): d = open(os.path.join(prima, f), 'rb').read(); t = os.path.join(rad, f); h = open(t + '.tmp', 'wb'); h.write(d); h.close(); mem.pune_in_loc(t + '.tmp', t)      # registrul ultimul: o intrerupere aici se reia
    return True
def main(x=None):
    a = argumente(x); prioritate_mica(); os.makedirs(a.radacina, exist_ok=True); lacat = incuie(os.path.join(os.path.abspath(a.radacina), 'lacat'))
    if lacat is None: print('Laboratorul rulează deja.', flush=True); return 0
    if not a.de_la_zero: porneste_de_la(os.path.join(AICI, 'prima_rulare'), a.radacina)
    R = Rulare(a)
    try: R.ruleaza(); return 0
    except ReguliSchimbate as e: R.spune(str(e), 'eroare'); return 1
    except Exception as e: R.j(traceback.format_exc()); R.spune(f'Laboratorul s-a oprit: {str(e)[:160]}. Se poate porni din nou, continuă de unde a rămas.', 'eroare'); return 1      # noqa: BLE001
    finally: lacat.close()
if __name__ == '__main__': sys.exit(main())
