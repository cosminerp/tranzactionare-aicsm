"""Semnalele celor doua trenduri de baza, ca functii pure: tinte(date, zi) -> {moneda: pondere cu semn}. Numai biblioteca standard.
date = {moneda: [(zi, o, h, l, c, volum USD), ...]}, bare zilnice INCHISE, crescator; zi = ziua UTC (numar de la epoca) la a carei deschidere se executa.
Ponderile se schimba numai joia (zi % 7 == 0). Intre joi, sursa isi pastreaza UNITATILE, nu ponderile: nicio tranzactie. Modelul A are functia lui in pariuai/model_zilnic."""
import statistics
W = 604_800


def _saptamani(bare, zi):
    """{inceput de saptamana (secunde): (inchidere, volum)}; numai saptamani incheiate inainte de `zi`"""
    b, lim = {}, zi // 7
    for z, o, h, l, c, v in bare:
        q = z // 7
        if q < lim and c > 0: x = b.get(q * W); b[q * W] = (float(c), (x[1] if x else 0.) + float(v))
    return b


def trend_saptamanal(date, zi, tinte=None):
    """regula inghetata din pariuai/directia_lenta.py (functia ei, neschimbata)"""
    if tinte is None: from pariuai.directia_lenta import tinte
    return {s: x['pondere'] for s, x in tinte({s: _saptamani(b, zi) for s, b in date.items()}, (zi // 7 - 1) * W).items() if x['pondere']}


def trend_btc_eth(date, zi):
    """media semnelor pe 2/4/8/16 saptamani x min(1; 0,10/abaterea saptamanala pe 12 saptamani) / 2, numai BTC si ETH"""
    o, t = {}, (zi // 7 - 1) * W
    for s in ('BTC', 'ETH'):
        b = _saptamani(date.get(s, []), zi); c = [b[t - k * W][0] if t - k * W in b else None for k in range(26)]
        if any(x is None for x in c): continue
        sd = statistics.pstdev(c[k] / c[k + 1] - 1 for k in range(12)); o[s] = sum((c[0] > c[k]) - (c[0] < c[k]) for k in (2, 4, 8, 16)) / 4 * min(1., .10 / sd) / 2
    return {s: w for s, w in o.items() if w}


SURSE = {'trend_saptamanal': trend_saptamanal, 'trend_btc_eth': trend_btc_eth}


def tinte(date, zi, sursa='trend_saptamanal'): return SURSE[sursa](date, zi)
