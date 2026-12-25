"""Execuția pe tranzacții publice reale (numai pe TEST): imediat = prima tranzacție a unui client grăbit de aceeași parte cu noi; în așteptare = umplut numai când o tranzacție trece strict prin prețul nostru."""
from incarca5 import *
from incarca5 import _cale
class Tranz:
    def __init__(s, simb):
        x = pd.read_csv(_cale(simb, 'executii'), usecols=['ts', 'pret', 'taker']).sort_values('ts', kind='stable'); s.t = x.ts.to_numpy() / 1000.; s.p = x.pret.to_numpy(float); B = (x.taker == 'B').to_numpy(); s.tb, s.pb, s.ts, s.ps = s.t[B], s.p[B], s.t[~B], s.p[~B]
    def imediat(s, cump, t0, lim=300.):
        """Prețul primei tranzacții grăbite de partea noastră după t0 (s); None dacă nu e niciuna în `lim` secunde."""
        T, P = (s.tb, s.pb) if cump else (s.ts, s.ps); k = np.searchsorted(T, t0, 'left'); return (P[k], T[k]) if k < len(T) and T[k] - t0 <= lim else None
    def prin(s, cump, pret, t0, t1):
        """Clipa primei tranzacții care trece STRICT prin ordinul nostru care așteaptă la `pret`, în (t0, t1]."""
        T, P = (s.ts, s.ps) if cump else (s.tb, s.pb); a, b = np.searchsorted(T, t0, 'right'), np.searchsorted(T, t1, 'right')
        if b <= a: return None
        ok = P[a:b] < pret * (1 - 1e-7) if cump else P[a:b] > pret * (1 + 1e-7); k = np.flatnonzero(ok); return T[a + k[0]] if len(k) else None
def fila(simb, cump, t0, TR, B, tg, i, lat=1.0):
    """Execuție imediată a unui picior după clipa t0. Rezervă: prima cotație fotografiată după t0."""
    r = TR[simb].imediat(cump, t0 + lat)
    if r: return r[0], r[1], 'tranz'
    q = i + 1
    while q < len(tg) and not (np.isfinite(B[simb][0][q]) and tg[q] > t0): q += 1
    if q >= len(tg): return np.nan, t0, 'lipsa'
    return (B[simb][1][q] if cump else B[simb][0][q]), float(tg[q]), 'cotatie'
def asteptare(simboluri, cump, i, tg, B, TR, iesire, max_fara=900., max_dupa=300., lat=1.0):
    """Ordin la cel mai bun preț pe toate picioarele de la clipa tg[i]; prețul se mută la fiecare fotografie nouă. Întoarce listă de (preț, clipă, fel) sau None dacă la intrare nu s-a umplut nimic."""
    n = len(simboluri); rez = [None] * n; t0 = tg[i] + lat; prim = None; q = i
    while True:
        t1 = tg[q + 1] + lat if q + 1 < len(tg) else t0 + 300; lim = (t0 + max_fara) if prim is None else (prim + max_dupa); t1 = min(t1, lim); a = max(t0, tg[q] + lat); ev = []
        for j, s in enumerate(simboluri):
            if rez[j] is None:
                p = B[s][0][q] if cump[j] else B[s][1][q]
                if np.isfinite(p):
                    z = TR[s].prin(cump[j], p, a, t1)
                    if z is not None: ev.append((z, j, p))
        ev.sort()
        if ev and prim is None: prim = ev[0][0]; lim2 = prim + max_dupa; ev = [e for e in ev if e[0] <= lim2]
        for z, j, p in ev: rez[j] = (p, z, 'asteptare')
        if all(r is not None for r in rez): return rez
        lim = (t0 + max_fara) if prim is None else (prim + max_dupa)
        if q + 1 >= len(tg) or tg[q + 1] + lat >= lim:
            if prim is None and not iesire: return None
            for j, s in enumerate(simboluri):
                if rez[j] is None: rez[j] = fila(s, cump[j], lim, TR, B, tg, min(q, len(tg) - 2), 0.)
            return rez
        q += 1
def repretuieste(T, L, simb, tg, B, TR, mod, stres=1.0):
    """T = tranzacțiile motorului (momente); le execută din nou pe tranzacții reale. mod: 'imediat' sau 'asteptare'. Netul = mijlocul la mijloc (motor) − alunecările reale față de mijloc − comisioane − readuceri + finanțare."""
    R = []
    for r in T.itertuples():
        p = r.p; w = np.array([float(q.w[r.e]) for q in L]); semn = np.sign(w) * p; cu = semn > 0; me = np.array([q.mij[r.e] for q in L]); mq = np.array([q.mij[r.q] for q in L])
        if mod == 'imediat': a = [fila(s, bool(cu[j]), tg[r.i], TR, B, tg, r.i) for j, s in enumerate(simb)]; z = [fila(s, not bool(cu[j]), tg[r.j], TR, B, tg, r.j) for j, s in enumerate(simb)]
        else:
            a = asteptare(simb, [bool(c) for c in cu], r.i, tg, B, TR, False)
            if a is None: continue
            z = asteptare(simb, [not bool(c) for c in cu], r.j, tg, B, TR, True)
        pa, pz = np.array([q[0] for q in a]), np.array([q[0] for q in z]); al = 1e4 * float((np.abs(w) * (semn * (pa / me - 1) - semn * (pz / mq - 1))).sum()); com = sum(abs(w[j]) * (COM_ASTEPT if q[2] == 'asteptare' else COM_IMEDIAT + ALUN) for e in (a, z) for j, q in enumerate(e))
        c = al + com + r.readucere_pb; R.append(dict(t_intrare=r.t_intrare, t_iesire=r.t_iesire, p=p, brut_pb=r.brut_pb, finantare_pb=r.finantare_pb, alunecare_pb=al, comision_pb=com, cost_pb=c, net_pb=r.brut_pb + r.finantare_pb - stres * c, ore=r.ore, cel_mai_rau_pb=r.cel_mai_rau_pb, z=r.z, motiv=r.motiv, felul=','.join(q[2][0] for q in a) + '|' + ','.join(q[2][0] for q in z), dt_picioare=max(q[1] for q in a) - min(q[1] for q in a)))
    return pd.DataFrame(R)
