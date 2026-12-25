"""O1: LONG BTC și ETH de la 21:00 la 23:00 UTC, zilnic. Preț: ultima tranzacție a orei pe Kraken (lichid, deci nu e preț vechi). DEV aici = tot ce e până la 30.09.2026; 2021–2024 a fost folosit la alegere de studiul REZIDUURI."""
from baza import *
def seria(test=False, h0=21, h1=23):
    c = orar(test)['c'][['PF_XBTUSD', 'PF_ETHUSD']]; f = finantare(['XBT', 'ETH'], test=True).reindex(c.index).fillna(0); o = {}
    for s in c:
        p = c[s]; a = p[p.index.hour == h0 - 1]; b = p[p.index.hour == (h1 - 1) % 24]; a.index = a.index.floor('D'); b.index = b.index.floor('D'); fz = f[s][(f.index.hour >= h0) & (f.index.hour < h1)].groupby(lambda x: x.floor('D')).sum()
        o[s] = 1e4 * (b / a - 1) - 1e4 * fz.reindex(b.index).fillna(0)
    return pd.DataFrame(o).dropna()
if __name__ == '__main__':
    r = seria(); t = lambda x: x.mean() / x.std() * len(x) ** .5
    for a, b in (('2022-04-01', '2022-12-31'), ('2023-01-01', '2023-12-31'), ('2024-01-01', '2024-12-31'), ('2025-01-01', '2025-12-31'), ('2026-01-01', '2026-09-30'), ('2025-01-01', '2026-09-30')):
        x = r[a:b]; print(a, b, len(x), ' | '.join(f"{s[3:6]} brut {x[s].mean():+.1f} pb (t {t(x[s]):+.2f}) net asteptare {x[s].mean() - 6.4 - (0.4 if 'ETH' in s else 0):+.1f} net imediat {x[s].mean() - 12.2 - (.4 if 'ETH' in s else 0):+.1f}" for s in x))
    print('toate orele, 2025-01..2026-09, media pe ora (BTC, pb):'); c = orar()['c']['PF_XBTUSD']['2025':]; d = 1e4 * c.pct_change(); print(d.groupby(d.index.hour).agg(['mean', lambda x: x.mean() / x.std() * len(x) ** .5]).round(2).T.to_string())
