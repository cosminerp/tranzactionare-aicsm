"""Judecata laboratorului: masuratori, pragul care creste cu numarul de incercari, verdictul in patru cuvinte, registrul care numai creste, ce s-a schimbat.
Regula e scrisa in protocol.json INAINTE de primul tabel si nu se schimba dupa rezultate; amprenta ei intra in fiecare rand din registru."""
import hashlib, json, math, os, time
from statistics import NormalDist
import numpy as np, pandas as pd
N01 = NormalDist()
REGULA = {'versiune': 'lab-1', 'zile_nevazute_min': 730, 't_min': 3.0, 'sansa_falsa_totala': .05, 'cost_stres': 1.5, 'zile_putine': 180, 't_urmarit_nevazut': 1.0, 't_urmarit_vazut': 2.0, 'z_stricat': 1.64, 'scadere_stricat': 1.5, 'zile_an': 365}
VERDICTE = ('nu', 'de urmărit', 'de propus', 's-a stricat')

def nw_t(x, L=10):
    """t cu erori Newey-West (zilele vecine nu sunt independente)."""
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x)
    if n < 20: return None
    e = x - x.mean(); v = (e @ e) / n
    for i in range(1, L + 1): v += 2 * (1 - i / (L + 1)) * (e[i:] @ e[:-i]) / n
    return float(x.mean() / math.sqrt(max(v, 1e-18) / n)) if (x != 0).any() else 0.0
def prag_t(n_incercari, r=REGULA):
    """t cerut pentru «de propus»: sansa de 5% de a propune vreodata un noroc se imparte la TOATE incercarile din registru, dar niciodata sub 3."""
    return max(r['t_min'], N01.inv_cdf(1 - r['sansa_falsa_totala'] / max(int(n_incercari), 1)))
def net(d, stres=1.0): return d['brut'] - stres * d['cost'] + d['finantare']
def _pct(x): return None if x is None or not np.isfinite(x) else round(100 * float(x), 2)
def fisa(d, nevazut_de_la, pornit_la, r=REGULA):
    """Toate cifrele unei casute (metoda x clasa) din fluxul zilnic d (brut, cost, finantare, expunere), pana la ultima zi din d."""
    d = d[d.index >= d.index[np.flatnonzero(d.expunere.to_numpy() > 0)[0]]] if (d.expunere > 0).any() else d.iloc[:0]
    if not len(d): return None
    n, s, u = net(d), net(d, r['cost_stres']), d.index[-1]; nev = n[n.index >= pd.Timestamp(nevazut_de_la)]; ns = s[s.index >= pd.Timestamp(nevazut_de_la)]; c = n.cumsum(); vf = c.cummax().clip(lower=0); an = n[n.index > u - pd.Timedelta(days=r['zile_an'])]
    luna = (u + pd.Timedelta(days=1)).to_period('M') - 1; l0, l1 = luna.start_time, luna.end_time.normalize(); lu = n[(n.index >= l0) & (n.index <= l1)]; cr = n[n.index > l1]; po = n[n.index >= pd.Timestamp(pornit_la)]; k = len(nev) // 2; sd = float(n.std()); dan = d[d.index.isin(an.index)]; ani = max(len(an), 1) / 365
    return {'din': str(d.index[0].date()), 'pana': str(u.date()), 'zile': len(n), 'luna': str(luna), 'luna_pct': _pct(lu.sum()) if len(lu) else None, 'luna_zile': len(lu), 'luna_in_curs_pct': _pct(cr.sum()) if len(cr) else None, 'an_pct': _pct(an.sum()), 'an_zile': len(an), 'pornire_pct': _pct(po.sum()) if len(po) else None, 'pornire_zile': len(po),
            'an_cost_pct': _pct(dan.cost.sum()), 'an_finantare_pct': _pct(dan.finantare.sum()), 'an_cost_x15_pct': _pct(s[s.index.isin(an.index)].sum()), 'tot_pe_an_pct': _pct(365 * n.mean()), 't_tot': _r(nw_t(n)), 'sharpe_tot': _r(float(n.mean() / sd * 365 ** .5) if sd > 0 else None), 'tot_x15_pe_an_pct': _pct(365 * s.mean()),
            'nevazut_de_la': str(pd.Timestamp(nevazut_de_la).date()), 'nevazut_zile': len(nev), 'nevazut_pe_an_pct': _pct(365 * nev.mean()) if len(nev) else None, 't_nevazut': _r(nw_t(nev)), 'nevazut_x15_pe_an_pct': _pct(365 * ns.mean()) if len(ns) else None, 'jumatati_pct': [_pct(nev.iloc[:k].sum()), _pct(nev.iloc[k:].sum())] if k else None,
            'scadere_max_pct': _pct((vf - c).max()), 'scadere_acum_pct': _pct((vf - c).iloc[-1]), 'expunere_medie': _r(float(d.expunere.mean()))}
def _r(x, k=2): return None if x is None or not np.isfinite(x) else round(float(x), k)

def verdict(f, n_incercari, stare='afara', dovada=None, tranzactionabila=True, r=REGULA):
    """(cuvantul, motivul). stare: 'in_cont' | 'in_exercitiu' | 'afara'. dovada = {'pe_an_pct','vol_an_pct','scadere_max_pct'}: ce promitea metoda cand a fost primita."""
    if not tranzactionabila: return 'nu', 'piețele din clasa asta nu se pot tranzacționa pe Kraken: aproape fără volum'
    if f is None: return 'nu', 'încă nu are nicio zi măsurată'
    if stare in ('in_cont', 'in_exercitiu') and dovada:
        z = (f['an_pct'] / 100 - dovada['pe_an_pct'] / 100 * f['an_zile'] / 365) / (dovada['vol_an_pct'] / 100 * (f['an_zile'] / 365) ** .5) if f['an_zile'] >= 90 else 0.0
        if f['an_pct'] < 0 and z <= -r['z_stricat']: return 's-a stricat', f"pierde pe ultimele 12 luni ({_ro(f['an_pct'])}%), mult sub cei {_ro(dovada['pe_an_pct'])}% pe an din dovada ei"
        if f['scadere_acum_pct'] is not None and f['scadere_acum_pct'] > dovada.get('scadere_oprire_pct', r['scadere_stricat'] * dovada['scadere_max_pct']): return 's-a stricat', f"e cu {_ro(f['scadere_acum_pct'])}% sub vârf; dovada ei avea cel mult {_ro(dovada['scadere_max_pct'])}%"
    p = prag_t(n_incercari, r); t = f['t_nevazut']
    if f['nevazut_zile'] >= r['zile_nevazute_min'] and t is not None and t >= p and f['nevazut_x15_pe_an_pct'] > 0 and min(f['jumatati_pct']) > 0 and f['an_pct'] > 0: return 'de propus', f"t {_ro(t)} pe {f['nevazut_zile']} de zile nevăzute (cerut {_ro(p)}), pe plus și la cost ×1,5, în ambele jumătăți"
    if f['nevazut_zile'] >= r['zile_putine']:
        if f['nevazut_x15_pe_an_pct'] <= 0: return 'nu', 'pe zilele nevăzute pierde la cost ×1,5' if f['nevazut_pe_an_pct'] > 0 else 'pe zilele nevăzute pierde după costuri'
        if t is None or t < r['t_urmarit_nevazut']: return 'nu', f"câștigul nevăzut nu se deosebește de noroc (t {_ro(t)})"
        return 'de urmărit', f"pe plus pe {f['nevazut_zile']} de zile nevăzute, t {_ro(t)}; pentru propunere trebuie {r['zile_nevazute_min']} de zile și t {_ro(p)}"
    if f['tot_x15_pe_an_pct'] <= 0: return 'nu', 'pierde după costuri pe tot ce s-a măsurat'
    if stare in ('in_cont', 'in_exercitiu'): return 'de urmărit', f"{'e în cont' if stare == 'in_cont' else 'e în exercițiu'} și merge în limitele istoricului ei; {f['nevazut_zile']} zile nevăzute"
    if f['t_tot'] is None or f['t_tot'] < r['t_urmarit_vazut']: return 'nu', f"prea puține zile nevăzute ({f['nevazut_zile']}), iar istoricul nu convinge (t {_ro(f['t_tot'])})"
    return 'de urmărit', f"istoric bun (t {_ro(f['t_tot'])}), dar numai {f['nevazut_zile']} zile nevăzute"
def _ro(x): return '—' if x is None else f'{x:.2f}'.rstrip('0').rstrip('.').replace('.', ',')

# ---------- registrul incercarilor: numai creste ----------
def _amprenta(x): return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]
class Registru:
    """Fisier jsonl la care numai se adauga. Fiecare rand poarta amprenta celui dinainte: un rand sters sau schimbat se vede."""
    def __init__(s, cale):
        s.cale = str(cale); s.randuri = []; ult = 'inceput'
        if os.path.exists(s.cale):
            for i, l in enumerate(open(s.cale, encoding='utf-8')):
                if not l.strip(): continue
                x = json.loads(l); a = x.pop('amprenta')
                if x.get('dupa') != ult or _amprenta(x) != a: raise RuntimeError(f'Registrul încercărilor a fost modificat la rândul {i + 1}: {s.cale}')
                ult = a; s.randuri.append({**x, 'amprenta': a})
        s.ult = ult
    @property
    def total(s): return len(s.randuri)
    def are(s, cheie): return any(x.get('cheie') == cheie for x in s.randuri)
    def adauga(s, lista):
        """O casuta masurata pana in aceeasi zi se numara o singura data, oricate reluari are rularea."""
        chei = {x.get('cheie') for x in s.randuri}; noi = [x for x in lista if x['cheie'] not in chei]
        with open(s.cale, 'a', encoding='utf-8') as h:
            for x in noi:
                x = {'nr': s.total + 1, **x, 'dupa': s.ult}; a = _amprenta(x); h.write(json.dumps({**x, 'amprenta': a}, ensure_ascii=False) + '\n'); h.flush(); s.ult = a; s.randuri.append({**x, 'amprenta': a})
        return len(noi)

def schimbari(nou, vechi, piete_nou=None, piete_vechi=None):
    """Lista de propozitii scurte: verdicte schimbate, semnul pe 12 luni intors, piete aparute si disparute. La prima rulare: goala."""
    o = []
    if vechi:
        v = {(c['metoda'], c['clasa']): c for c in vechi.get('casute', [])}
        for c in nou:
            a = v.get((c['metoda'], c['clasa']))
            if a is None: o.append({'fel': 'casuta_noua', 'metoda': c['metoda'], 'clasa': c['clasa'], 'text': f"{c['nume']}: măsurată pentru prima dată, „{c['verdict']}”."}); continue
            if a['verdict'] != c['verdict']: o.append({'fel': 'verdict', 'metoda': c['metoda'], 'clasa': c['clasa'], 'din': a['verdict'], 'in': c['verdict'], 'text': f"{c['nume']}: din „{a['verdict']}” în „{c['verdict']}”: {c['motiv']}."})
            elif a.get('an_pct') is not None and c.get('an_pct') is not None and a['an_pct'] * c['an_pct'] < 0: o.append({'fel': 'semn', 'metoda': c['metoda'], 'clasa': c['clasa'], 'text': f"{c['nume']}: pe 12 luni a trecut de la {_ro(a['an_pct'])}% la {_ro(c['an_pct'])}%."})
    if piete_nou is not None and piete_vechi is not None:
        ap, di = sorted(set(piete_nou) - set(piete_vechi)), sorted(set(piete_vechi) - set(piete_nou))
        if ap: o.append({'fel': 'piete_noi', 'piete': ap[:40], 'text': f"Piețe noi pe Kraken: {', '.join(x[3:-3] for x in ap[:12])}{'…' if len(ap) > 12 else ''}."})
        if di: o.append({'fel': 'piete_scoase', 'piete': di[:40], 'text': f"Piețe scoase de Kraken: {', '.join(x[3:-3] for x in di[:12])}{'…' if len(di) > 12 else ''}."})
    ord_ = {'verdict': 0, 'piete_noi': 1, 'piete_scoase': 2, 'semn': 3, 'casuta_noua': 4}; return sorted(o, key=lambda x: ord_[x['fel']])
