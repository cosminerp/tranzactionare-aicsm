"""Regula gemenilor ca funcție pură, pentru UMBRĂ (nicio pereche nu a trecut pragul TESTULUI; vezi README.md). Fără fișiere, fără rețea, fără ceas.
p = +1: cumperi A și vinzi B; p = −1: vinzi A și cumperi B; aceeași valoare pe picioare. Toate cifrele în pb din valoarea unui picior.
Probele de preț: una la 5 minute, (t în secunde, ln marcaj A − ln marcaj B), numai din clipele cu spread sub 100 pb pe amândouă."""
import numpy as np
W_ORE, K, PRAG_NET, PAZA, SPREAD_MAX, STOP_MIN, STOP_MULT = 48, 2.0, 5.0, 500.0, 100.0, 150.0, 3.0
COMISION, ALUNECARE = 5.0, 1.0
PERECHI = {('PF_GLDXUSD', 'PF_XAUUSD'): {'sd_pb': 122.0, 'orizont_s': 33 * 3600, 'n_dovezi': 26, 'usd_max': 10_000}, ('PF_US100USD', 'PF_QQQXUSD'): {'sd_pb': 103.0, 'orizont_s': 27 * 3600, 'n_dovezi': 19, 'usd_max': 2_000}}   # abaterea și durata de pe TEST; usd_max = pe picior
def reper(t, x, acum):
    """Mediana și abaterea (MAD × 1,4826) pe ultimele 48 h, refăcute la fiecare oră întreagă din probele de dinaintea ei. None dacă sunt sub jumătate din probe."""
    h = int(acum // 3600) * 3600; t, x = np.asarray(t, float), np.asarray(x, float); w = x[(t >= h - W_ORE * 3600) & (t < h) & np.isfinite(x)]
    if len(w) < W_ORE * 6: return None
    m = float(np.median(w)); return m, 1.4826 * float(np.median(np.abs(w - m)))
def finantare_asteptata(rate_a, rate_b):
    """Câți pb aduce p = +1 în 48 h dacă ratele rămân ca în ultimele 24 h. rate_* = ratele relative orare, ultima = ora în curs (LONG plătește plus)."""
    f = lambda r: float(np.nanmean(r[-24:])) if np.isfinite(np.asarray(r[-24:], float)).sum() >= 6 else 0.0
    return -(f(np.asarray(rate_a, float)) - f(np.asarray(rate_b, float))) * 1e4 * W_ORE
def intrare(t, x, acum, x_acum, jum_a, jum_b, rate_a, rate_b, spread_a, spread_b, perechea=('PF_GLDXUSD', 'PF_XAUUSD')):
    """O oportunitate (dicționar) sau None. jum_* = jumătatea obișnuită de spread (mediana pe 24 h, pb); spread_* = spreadul de acum (pb)."""
    r = reper(t, x, acum)
    if r is None or not np.isfinite(x_acum) or spread_a > SPREAD_MAX or spread_b > SPREAD_MAX: return None
    m, s = r; d = 1e4 * (x_acum - m); p = -1 if d > 0 else 1; castig = abs(d) + p * finantare_asteptata(rate_a, rate_b); cost = 2 * (2 * (COMISION + ALUNECARE) + jum_a + jum_b)
    if abs(d) < K * 1e4 * s or castig - cost < PRAG_NET or abs(d) > PAZA: return None
    q = PERECHI.get(perechea, {}); return {'perechea': perechea, 'p': p, 'mu_pb': castig - cost, 'sd_pb': q.get('sd_pb'), 'orizont_s': q.get('orizont_s'), 'stop_pb': max(STOP_MIN, STOP_MULT * castig), 'cost_pb': cost, 'abatere_pb': d, 'finantare_pb': castig - abs(d), 'n_dovezi': q.get('n_dovezi'), 'usd_max': q.get('usd_max'), 'intrare': 'imediat',
                                       'de_ce': f"{'vinde' if p < 0 else 'cumpără'} {perechea[0]}, {'cumpără' if p < 0 else 'vinde'} {perechea[1]}: depărtare {abs(d):.0f} pb, finanțare așteptată {castig - abs(d):+.0f} pb, cost {cost:.0f} pb"}
def iesire(t, x, acum, x_acum, p, rate_a, rate_b, pierdere_pb, stop_pb):
    """'stop', 'tinta' (nu mai e nimic de așteptat) sau None. pierdere_pb = rezultatul de acum la mijloc, cu finanțarea, fără costuri."""
    if pierdere_pb <= -stop_pb: return 'stop'
    r = reper(t, x, acum)
    if r is None or not np.isfinite(x_acum): return None
    return 'tinta' if -p * 1e4 * (x_acum - r[0]) + p * finantare_asteptata(rate_a, rate_b) <= 0 else None
