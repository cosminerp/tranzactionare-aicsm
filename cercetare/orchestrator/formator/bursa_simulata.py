"""Bursă simulată pentru motorul din formator.py: ține ordinele în zbor (latență), refuză post-only, umple după tranzacțiile publice. Numai pentru simulare; nu trimite nimic.
Umplere: tranzacție care trece STRICT prin prețul nostru; la preț egal numai dacă ordinul executat a fost așezat după al nostru (dacă ora așezării nu se știe live, nu se umple);
un ordin real de sens opus ajuns la prețul nostru ne umple."""
from formator import JOS, SUS
INF = 1 << 62
class Bursa:
    def __init__(s, motor, piata, pas, latenta_ms=250): s.M, s.pf, s.pas, s.lat = motor, piata, pas, latenta_ms; s.viu = {JOS: None, SUS: None}; s.zb = {JOS: [], SUS: []}; s.bid = s.ask = None; s.umpleri = []
    def _trimite(s, A, t):
        for c in A: s.zb[c['parte']].append([t + s.lat, c, 0.0])
    def _ev(s, t, **k): s._trimite(s.M.la_eveniment(dict(piata=s.pf, t=t, **k)), t)
    def _umple(s, parte, q, t, fel):
        P, rem, tpl, inch = s.viu[parte]; q = min(rem, q); s.viu[parte] = (P, rem - q, tpl, inch) if (rem - q) * P * s.pas > 1e-6 else None
        s.umpleri.append((t, 1 if parte == JOS else -1, fel, P * s.pas, q, int(inch)))
        for y in s.zb[parte]: y[2] += q
        s._ev(t, fel='umplere', parte=parte, pret=P * s.pas, cant=q)
    def urmatorul(s): return min([v[0][0] for v in s.zb.values() if v], default=INF)
    def pana_la(s, t):
        """Lasă mesajele în zbor să ajungă până la ora t inclusiv."""
        while s.urmatorul() <= t:
            k = min((JOS, SUS), key=lambda z: s.zb[z][0][0] if s.zb[z] else INF); ta, c, um = s.zb[k].pop(0); resp = False; pr = None
            if c['fel'] == 'anuleaza': s.viu[k] = None
            else:
                P = round(c['pret'] / s.pas); rem = c['cant'] - um; trece = P >= s.ask if k == JOS else P <= s.bid
                if trece or rem <= 1e-12: s.viu[k] = None; resp = True
                else: s.viu[k] = (P, rem, ta, c['inchide']); pr = c['pret']
            s._ev(ta, fel='confirmare', parte=k, pret=pr, respins=resp)
    def tranzactie(s, t, parte_grabita, pret, cant, asezat=None):
        """parte_grabita: 'S' a lovit bidul, 'B' a lovit askul; pret în pași."""
        s.pana_la(t); k = JOS if parte_grabita == 'S' else SUS; o = s.viu[k]
        if not o or t <= o[2]: return
        if (o[0] > pret) if k == JOS else (o[0] < pret): s._umple(k, cant, t, 0)
        elif o[0] == pret and asezat is not None and asezat > o[2]: s._umple(k, cant, t, 1)
    def cotatie(s, t, bid, ask, ad_bid, ad_ask, **med):
        """bid, ask în pași."""
        s.pana_la(t); s.bid, s.ask = bid, ask
        if bid > 0 and ask > bid:
            for k in (JOS, SUS):
                o = s.viu[k]
                if o and t > o[2] and ((ask <= o[0]) if k == JOS else (bid >= o[0])): s._umple(k, o[1], t, 2)
        s._ev(t, fel='cotatie', bid=bid * s.pas if bid > 0 else None, ask=ask * s.pas if ask > 0 else None, ad_bid=ad_bid, ad_ask=ad_ask, **med)
    def binance(s, t, pret): s.pana_la(t); s._ev(t, fel='binance', pret=pret)
    def marime(s, t, S, sigma, baza): s.M.la_eveniment(dict(piata=s.pf, t=t, fel='marime', S=S, sigma=sigma, baza=baza))
