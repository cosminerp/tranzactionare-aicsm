"""O2: LONG noaptea bursei SUA pe QQQX și SPYX (de la închiderea oficială la deschidere). O3: contra mișcării de weekend (vineri la închidere → duminică 22:00 UTC), ținut până luni 15:00 UTC, pe QQQX, SPYX, XAU. Marcaj la minut, finanțare reală."""
from perechi import *
from incarca5 import marcaj
from ore_btc import seria
import sys
SPD = {k[3:-3]: x.get('spread_pb') for k, x in C._C.items()}
def cost(s, fel, v=15.): return 2 * (6 + SPD[s] / 2) if fel == 'imediat' else 2 * (2.85 + .4 * SPD[s] + .0065 * v)
def la(m, t): k = int((t - pd.Timestamp(0)).total_seconds()) - 60; return float(m.get(k, np.nan))
def ruleaza_ore(a, b, test):
    R = []; F = finantare(['QQQX', 'SPYX', 'XAU'], test=test); I = inchideri_sua(a, b)
    for s in ('QQQX', 'SPYX', 'XAU'):
        m = marcaj(s, a - pd.Timedelta(days=4), b + pd.Timedelta(days=4)); f = F[PF(s)]
        for c0, c1 in zip(I[:-1], I[1:]):
            o1 = c1.normalize() + ((pd.Timestamp('2026-01-01 09:30') - pd.Timestamp('2026-01-01')) + (c1 - (c1.tz_localize('UTC').tz_convert('America/New_York').tz_localize(None)))) if False else (pd.Timestamp(c1.tz_localize('UTC').tz_convert('America/New_York').date()) + pd.Timedelta(hours=9, minutes=30)).tz_localize('America/New_York').tz_convert('UTC').tz_localize(None)
            if s != 'XAU': g = la(m, o1) / la(m, c0) - 1; fz = f[(f.index >= c0) & (f.index < o1)].sum(); R.append(('O2 noaptea', s, c0, 1e4 * g, -1e4 * fz))
            if c0.weekday() == 4:
                d = c0.normalize() + pd.Timedelta(days=2, hours=22); l = c0.normalize() + pd.Timedelta(days=3, hours=15)
                if l > b: continue
                mv = la(m, d) / la(m, c0) - 1; p = -np.sign(mv); g = p * (la(m, l) / la(m, d) - 1); fz = f[(f.index >= d) & (f.index < l)].sum(); R.append(('O3 lunea contra weekendului', s, c0, 1e4 * g, -1e4 * p * fz))
    return pd.DataFrame(R, columns=['regula', 's', 'cand', 'brut', 'fin']).dropna()
def arata(R):
    for (r, s), x in R.groupby(['regula', 's']): n = len(x); y = x.brut + x.fin; print(f"{r:28s} {s:5s} n={n:3d} brut {x.brut.mean():+6.1f} pb (t {x.brut.mean() / x.brut.std() * n ** .5:+.2f}) finanțare {x.fin.mean():+5.1f} | net în așteptare {y.mean() - cost(s, 'a'):+6.1f} (t {(y.mean() - cost(s, 'a')) / y.std() * n ** .5:+.2f}) | net imediat {y.mean() - cost(s, 'imediat'):+6.1f} | pe plus {100 * (y > cost(s, 'a')).mean():.0f}%")
if __name__ == '__main__':
    test = '--test' in sys.argv; a, b = (pd.Timestamp('2026-10-01'), TEST_FIN) if test else (pd.Timestamp('2026-08-05 12:00'), DEV_FIN); arata(ruleaza_ore(a, b, test))
    r = seria(test); r = r['2026-10-01':] if test else r['2026-01-01':]; t = lambda x: x.mean() / x.std() * len(x) ** .5
    for s in r: k = 6.4 if 'XBT' in s else 6.8; print(f"O1 21–23 UTC {s[3:6]} n={len(r)} brut {r[s].mean():+.1f} pb (t {t(r[s]):+.2f}) net în așteptare {r[s].mean() - k:+.1f} net imediat {r[s].mean() - (12.2 if 'XBT' in s else 12.6):+.1f}")
