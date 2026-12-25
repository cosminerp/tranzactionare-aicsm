"""Motorul pur de cotare „plasă adâncă” (varianta R5). Stare + eveniment -> ordine dorite. NU trimite nimic nicăieri și nu ține bani; aplicația îl hrănește cu fluxurile publice.

Regula: nu stăm niciodată la cel mai bun preț la intrare. Cumpărăm la min(cel mai bun bid · (1 − 7 pb), F · (1 − S/2 − k·sigma)), vindem simetric; prindem numai valurile de ordine
grăbite și lichidările; ieșim cu ordin care așteaptă la cel mai bun preț al părții opuse, dar nu sub F. F = prețul Binance × exp(diferența obișnuită față de marcajul Kraken).

Evenimente (dict): fel, piata, t (ms UTC) și:
  cotatie     bid, ask, ad_bid, ad_ask   cel mai bun preț Kraken și adâncimea în USD la 20 pb de el, pe fiecare parte
  binance     pret                       ultimul preț Binance Futures
  marime      S, sigma, baza             la începutul minutului: spreadul obișnuit (24 h, pb), abaterea pe 1 minut (pb), diferența obișnuită (pb)
  confirmare  parte                      cel mai vechi mesaj trimis pe partea aceea a avut efect; respins=True și pret=None dacă bursa l-a refuzat (post-only)
  umplere     parte, pret, cant          ni s-a umplut un ordin
Piețele fără Binance: se trimite prețul de marcaj Kraken ca eveniment 'binance' și baza=0.
Alegerea pe piață (o dată pe zi, 00:00 UTC): alege_k() pe câștigurile din umbră ale ultimelor 14 zile; rezultatul se pune în Formator.k_piata (None = numai închideri).
Pentru valul general: plafon_parte_usd = suma ordinelor de intrare pe o parte, plafon_net_usd = netul pozițiilor.
la_eveniment(ev) întoarce o listă de acțiuni: {'piata','parte':'B'/'S','fel':'pune'/'muta'/'anuleaza','pret','cant','inchide':bool}; toate ordinele sunt post-only."""
import math
PARAM = dict(Q=100.0, plafon=300.0, sub_cel_mai_bun_pb=7.0, k=2.0, a=1.0, tol_departare_pb=1.0, tol_apropiere_pb=3.0, retragere_pb=5.0, retragere_sigma=1.0, retragere_ms=3000,
             gol=0.0, pauza_apropiere_ms=1000, inclinare=1.0, varsta_la_F_min=240.0, varsta_imediat_min=1440.0, minim_usd=10.0, w_min_pb=5.0,
             plafon_parte_usd=None, plafon_net_usd=3000.0)
# gol (0,4 = nu intrăm când adâncimea de partea noastră scade sub 40% din media ei) e oprit: pe cele 5 zile cu registru adevărat tăia și umplerile bune.
# Rar, pentru limita de mesaje Kraken: tol_departare_pb=5, tol_apropiere_pb=15, pauza_apropiere_ms=15000 (de ~7 ori mai puține mesaje, câștig apropiat).
JOS, SUS = 'B', 'S'
K_POSIBIL = (1.0, 2.0, 3.5)

def scor(zile, umpleri):
    """Scorul din ultimele 14 zile: suma / (abaterea pe zi · radical din zile + 0,5 USD); -1 dacă sunt sub 7 zile, sub 20 de umpleri sau sub 3 zile cu umpleri."""
    z, u = list(zile)[-14:], list(umpleri)[-14:]; n = len(z)
    if n < 7 or sum(u) < 20 or sum(1 for x in u if x > 0) < 3: return -1.0
    m = sum(z) / n; return sum(z) / (math.sqrt(sum((x - m) ** 2 for x in z) / n) * math.sqrt(n) + 0.5)
def alege_k(umbra):
    """umbra: {k: (câștig pe zile, umpleri pe zile)} din simularea fiecărui k, numai din trecut. Întoarce k sau None (numai închideri)."""
    s = {k: scor(*v) for k, v in umbra.items()}; k = max(s, key=lambda a: s[a]); return k if s[k] > 0 else None

class Piata:
    def __init__(s, pas, nume=''):
        s.pas = pas; s.nume = nume; s.cota = float('inf'); s.bid = s.ask = None; s.ad = {JOS: 0.0, SUS: 0.0}; s.ad_med = {JOS: None, SUS: None}; s.ad_t = None
        s.bin = None; s.ist = []; s.S = s.sigma = None; s.baza = 0.0; s.poz = 0.0; s.t_poz = 0; s.oprit = {JOS: 0, SUS: 0}; s.rulat = 0.0; s.zi = None
        s.cred = {JOS: None, SUS: None}; s.zbor = {JOS: [], SUS: []}; s.ult = {JOS: -10**12, SUS: -10**12}      # cred = ultima stare trimisă (preț în pași, cantitate rămasă, inchide); zbor = mesajele plecate și neconfirmate, în ordine

class Formator:
    def __init__(s, pasi, param=None, cota_usd_zi=None):
        """pasi: {piata: pasul de preț}; cota_usd_zi: {piata: cel mult 5% din volumul mediu zilnic pe 14 zile}."""
        s.p = {**PARAM, **(param or {})}; s.P = {k: Piata(v, k) for k, v in pasi.items()}; s.cota = cota_usd_zi or {}; s.k_piata = {}; s.beta = {}; s.deschide = True      # deschide=False: numai închideri (plafoane pe total, ținute de cont)

    # ---------- prețul corect și țintele ----------
    def F(s, x): return x.bin * math.exp(x.baza * 1e-4) if x.bin else None
    def _plin(s, x, parte, q_usd):
        """Plafoanele pe total: netul pozițiilor (cu beta) și suma ordinelor de intrare pe o parte."""
        c = s.p; sg = 1 if parte == JOS else -1
        if c['plafon_net_usd'] and sum(y.poz * (s.F(y) or 0) * s.beta.get(k, 1.0) for k, y in s.P.items()) * sg >= c['plafon_net_usd']: return True
        if c['plafon_parte_usd']: return q_usd + sum(y.cred[parte][1] * (s.F(y) or 0) for y in s.P.values() if y is not x and y.cred[parte] and not y.cred[parte][2]) > c['plafon_parte_usd']
        return False
    def tinta(s, x, parte, t):
        """(pret în pași, cantitate, inchide) sau None."""
        c = s.p; F = s.F(x)
        if not F or not x.bid or not x.ask or x.ask <= x.bid or not x.S or not x.sigma: return None
        sg = 1 if parte == JOS else -1; pas = x.pas; b, a = round(x.bid / pas), round(x.ask / pas); varsta = (t - x.t_poz) / 60000 if x.poz else 0.0
        rot = (lambda v: math.floor(v / pas + 1e-6)) if parte == JOS else (lambda v: math.ceil(v / pas - 1e-6))
        if x.poz * sg < 0:                                                       # partea care închide
            v = F if varsta >= c['varsta_la_F_min'] else (min(b * pas, F) if parte == JOS else max(a * pas, F)); P = rot(v)
            P = min(P, a - 1) if parte == JOS else max(P, b + 1); return P, abs(x.poz), True
        pu = abs(x.poz) * F; k = s.k_piata.get(x.nume, c['k']); w = max(c['w_min_pb'], c['a'] * x.S / 2 + (k or 0) * x.sigma); w *= 1 + c['inclinare'] * min(pu / c['plafon'], 1)
        q = min(c['Q'], c['plafon'] - pu)
        if q < c['minim_usd'] or k is None or not s.deschide or t < x.oprit[parte] or x.rulat >= x.cota or s._plin(x, parte, q): return None
        if c['gol'] and x.ad_med[parte] and x.ad[parte] < c['gol'] * x.ad_med[parte]: return None      # registrul de partea noastră s-a golit
        cel = b if parte == JOS else a; v1 = cel * pas * (1 - sg * c['sub_cel_mai_bun_pb'] * 1e-4); v2 = F * (1 - sg * w * 1e-4)
        return rot(min(v1, v2) if parte == JOS else max(v1, v2)), q / F, False

    # ---------- evenimente ----------
    def la_eveniment(s, ev):
        x = s.P[ev['piata']]; t = ev['t']; fel = ev['fel']; x.cota = s.cota.get(ev['piata'], float('inf')); zi = t // 86400000
        if zi != x.zi: x.zi = zi; x.rulat = 0.0
        if fel == 'cotatie':
            x.bid, x.ask = ev['bid'], ev['ask']; x.ad = {JOS: ev['ad_bid'], SUS: ev['ad_ask']}
            if 'ad_med_bid' in ev: x.ad_med = {JOS: ev['ad_med_bid'], SUS: ev['ad_med_ask']}
            else:
                g = 0.0 if x.ad_t is None else 0.5 ** ((t - x.ad_t) / 1800000.0)
                for k in (JOS, SUS): x.ad_med[k] = x.ad[k] if x.ad_med[k] is None else g * x.ad_med[k] + (1 - g) * x.ad[k]
                x.ad_t = t
        elif fel == 'binance':
            x.bin = ev['pret']; x.ist.append((t, ev['pret'])); r = s.p['retragere_ms']
            while len(x.ist) > 1 and x.ist[1][0] <= t - r: x.ist.pop(0)
        elif fel == 'marime': x.S, x.sigma, x.baza = ev['S'], ev['sigma'], ev['baza']; return []
        elif fel == 'confirmare':
            k = ev['parte']
            if x.zbor[k]: x.zbor[k].pop(0)
            if ev.get('pret', 0) is None and ev.get('respins') and not x.zbor[k]: x.cred[k] = None      # post-only respins și nimic altceva pe drum
        elif fel == 'umplere':
            k = ev['parte']; sg = 1 if k == JOS else -1; q = ev['cant']; v = abs(x.poz); acel = x.poz * sg >= 0
            if acel: x.t_poz = (x.t_poz * v + t * q) / (v + q)
            elif q > v: x.t_poz = t
            x.poz += sg * q; x.rulat += q * ev['pret']
            if abs(x.poz) * ev['pret'] < 1e-6: x.poz = 0.0
            if x.cred[k]:
                P, r, i = x.cred[k]; x.cred[k] = (P, r - q, i) if (r - q) * ev['pret'] > 1e-6 else None
        if fel in ('cotatie', 'binance') and x.bin and x.ist and x.ist[0][0] <= t - s.p['retragere_ms'] and x.sigma:
            r3 = (x.bin / x.ist[0][1] - 1) * 1e4; prag = max(s.p['retragere_pb'], s.p['retragere_sigma'] * x.sigma)
            if r3 < -prag: x.oprit[JOS] = t + s.p['retragere_ms']
            if r3 > prag: x.oprit[SUS] = t + s.p['retragere_ms']
        return [a for k in (JOS, SUS) for a in s._decide(ev['piata'], x, k, t)]

    def _decide(s, nume, x, k, t):
        c = s.p; T = s.tinta(x, k, t); o = x.cred[k]; sg = 1 if k == JOS else -1
        def trimite(fel, P, q, inch): x.zbor[k].append(fel); x.ult[k] = t; return [dict(piata=nume, parte=k, fel=fel, pret=None if P is None else P * x.pas, cant=q, inchide=inch)]
        if T is None:
            if o is None: return []
            x.cred[k] = None; return trimite('anuleaza', None, 0.0, False)
        P, q, inch = T; pauza = t - x.ult[k] < c['pauza_apropiere_ms']
        if o is None:
            if pauza: return []
        elif o[2] == inch:
            d = (o[0] - P) * x.pas / s.F(x) * 1e4 * sg                            # > 0: stăm prea aproape de piață, deci plecăm imediat
            ajunge = o[1] >= 0.5 * q
            if ajunge and (d <= c['tol_departare_pb'] if d >= 0 else -d <= (c['tol_departare_pb'] if inch else c['tol_apropiere_pb'])): return []
            if ajunge and d < 0 and pauza: return []                              # apropierea se face cel mult o dată pe secundă
        x.cred[k] = (P, q, inch); return trimite('muta' if o else 'pune', P, q, inch)

    def iese_imediat(s, nume, t):
        """Cantitatea (cu semn) de închis imediat fiindcă poziția e prea veche; 0 dacă nu e cazul."""
        x = s.P[nume]; return -x.poz if x.poz and (t - x.t_poz) / 60000 >= s.p['varsta_imediat_min'] else 0.0
