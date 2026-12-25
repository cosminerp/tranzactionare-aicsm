"""Judecătorul unei ocazii pe fluxul înregistrat: intrare la δ ms după hotărâre, ieșirile din protocol, costurile din protocol. Ore: ceasul nostru, ms."""
from baza import *
from bisect import bisect_right, bisect_left
C_I, C_A, ALU = 5.0, 2.0, 1.0                      # pb: comision imediat, în așteptare, alunecare la imediat
class Piata:
    def __init__(s, F, n, H=120):
        x = F.P[n]; s.n, s.F, s.pas = n, F, x["pas"]; k = x["qok"]; s.tq, s.bid, s.ask, s.ok = x["tq"], x["bid"], x["ask"], k; s.tt, s.pt, s.st, s.qt = x["tt"], x["pt"], x["st"], x["qt"]; s.are_b = n not in FARA_B
        s.tr, s.r = (x["tb"], x["bi"]) if s.are_b else (x["tm"], x["mk"]); s.tm, s.mk = x["tm"], x["mk"]
        s.b, s.y, s.mid, _ = baza(F, n, H, "bi" if s.are_b else "mk"); s.bm = baza(F, n, H, "mk")[0]
        g = np.arange(0, F.T // 1000 + 1) * 1000; sp = (la(s.tq, s.ask, g) - la(s.tq, s.bid, g)) / s.mid * 1e4; import pandas as pd
        s.S = np.r_[np.nan, pd.Series(sp).rolling(1800, min_periods=60).median().to_numpy()[:-1]]
        s.ltq = s.tq.tolist(); s.ltt = s.tt.tolist(); s.ltr = s.tr.tolist()
    def F_la(s, t, marcaj=False):
        """Prețul corect la ora t (ms), din ce știm la t."""
        i = min(int(t) // 1000, len(s.b) - 1)
        if marcaj: j = bisect_right(s.tm, t) - 1; return s.mk[j] * np.exp(s.bm[i] / 1e4) if j >= 0 else np.nan
        j = bisect_right(s.ltr, t) - 1; return s.r[j] * np.exp(s.b[i] / 1e4) if j >= 0 else np.nan
    def bbo(s, t):
        j = bisect_right(s.ltq, t) - 1; return (s.bid[j], s.ask[j], bool(s.ok[j])) if j >= 0 else (np.nan, np.nan, False)
    # ---------- intrarea ----------
    def intra(s, t, sens, d, limita=None):
        """Ordin imediat cu limita = cel mai bun preț văzut la hotărâre. -> (ora, preț) sau None (ratată)."""
        if limita is None: b, a, ok = s.bbo(t); limita = a if sens > 0 else b
        b, a, ok = s.bbo(t + d)
        if not ok: return None
        p = a if sens > 0 else b
        return (t + d, p) if (p <= limita * (1 + 1e-12) if sens > 0 else p >= limita * (1 - 1e-12)) else None
    # ---------- ieșirile ---------- întorc (net pb, durată s)
    def net(s, sens, pi, po, com): return sens * 1e4 * np.log(po / pi) - com
    def ies_timp(s, t, sens, pi, H, ci=C_I + ALU):
        b, a, ok = s.bbo(t + H); return s.net(sens, pi, b if sens > 0 else a, ci + C_I + ALU), H / 1000
    def ies_intoarcere(s, t, sens, pi, Hmax, d, marcaj=False, ci=C_I + ALU):
        """Imediat, după ce mijlocul Kraken a ajuns la F."""
        i, j = bisect_right(s.ltq, t), bisect_right(s.ltq, t + Hmax); tx = t + Hmax
        L = [t] + [int(v) for v in s.tq[i:j]]
        for u in L[:4000]:
            b, a, ok = s.bbo(u)
            if ok and sens * np.log((a + b) / 2 / s.F_la(u, marcaj)) >= 0: tx = min(u + d, t + Hmax); break
        b, a, ok = s.bbo(tx); return s.net(sens, pi, b if sens > 0 else a, ci + C_I + ALU), (tx - t) / 1000
    def ies_asteptare(s, t, sens, pi, Hmax, d, egal=False, ci=C_I + ALU):
        """Ordin în așteptare la cel mai bun preț al părții opuse, mutat cel mult o dată pe secundă; umplut când o tranzacție trece strict prin el sau partea opusă ajunge la el."""
        tf = t + Hmax; u = t; pret = None; act = None
        while u < tf:
            b, a, ok = s.bbo(u); nou = a if sens > 0 else b
            if ok and (pret is None or abs(nou - pret) > s.pas / 2): urm = nou; ta = u + d
            else: urm = None; ta = None
            v = u + 1000                                     # până la următoarea hotărâre
            # intervalul (u, v]: prețul vechi până la ta, cel nou după
            for (x0, x1, P) in ([(u, min(ta, v), pret), (min(ta, v), v, urm)] if urm is not None else [(u, v, pret)]):
                if P is None or x1 <= x0: continue
                i, j = bisect_right(s.ltt, x0), bisect_right(s.ltt, x1)
                tu = None
                for k in range(i, j):
                    if s.st[k] == sens and ((s.pt[k] > P + s.pas / 2 if sens > 0 else s.pt[k] < P - s.pas / 2) or (egal and abs(s.pt[k] - P) <= s.pas / 2)): tu = int(s.tt[k]); break
                i, j = bisect_right(s.ltq, x0), bisect_right(s.ltq, x1)
                w = s.bid[i:j] >= P - s.pas / 2 if sens > 0 else s.ask[i:j] <= P + s.pas / 2; w &= s.ok[i:j]
                if w.any(): q = int(s.tq[i + int(np.argmax(w))]); tu = q if tu is None else min(tu, q)
                if tu is not None and tu <= tf: return s.net(sens, pi, P, ci + C_A), (tu - t) / 1000
            if urm is not None: pret = urm                    # confirmat (post-only respins = rămâne de reașezat la secunda următoare)
            u = v
        b, a, ok = s.bbo(tf); return s.net(sens, pi, b if sens > 0 else a, ci + C_I + ALU), Hmax / 1000
