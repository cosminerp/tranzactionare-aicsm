"""De unde vine finanțarea: prima marcajului față de indicele propriu, la gemeni. DEV și TEST (după deschidere), descriptiv."""
from incarca5 import *
A, Z = pd.Timestamp('2026-08-06'), TEST_FIN
F = finantare(['GLDX', 'XAU', 'XAUT', 'PAXG', 'US100', 'QQQX', 'SPYX', 'SOXL', 'SOXS'])
for s in ('GLDX', 'XAU', 'XAUT', 'PAXG', 'US100', 'QQQX', 'SPYX', 'SOXL', 'SOXS'):
    m, i = marcaj(s, A, Z), marcaj(s, A, Z, 'spot_1m'); x = 1e4 * np.log(m / i.reindex(m.index)); x.index = pd.to_datetime(x.index, unit='s'); h = x.resample('h').mean(); f = 1e4 * F[PF(s)]; d = pd.concat([h.shift(1).rename('p'), f.rename('f')], axis=1).dropna(); mij = (d.p.abs() < 200) & (d.f.abs() < 49)
    b = np.polyfit(d.p[mij], d.f[mij], 1); print(f"{s:6s} prima față de indice, pb: DEV median {x[:'2026-09-30'].median():+5.1f} medie {x[:'2026-09-30'].clip(-300, 300).mean():+5.1f} | TEST median {x['2026-10-01':].median():+5.1f} medie {x['2026-10-01':].clip(-300, 300).mean():+5.1f} | rata orei ≈ {b[0]:.3f} × prima orei dinainte {b[1]:+.2f} (corelație {np.corrcoef(d.p[mij], d.f[mij])[0, 1]:.2f}) | finanțare medie % pe an DEV {f['2026-08-06':'2026-09-30'].mean() * 87.6:+.0f}, oct {f['2026-10'].mean() * 87.6:+.0f}, nov {f['2026-11'].mean() * 87.6:+.0f}, dec {f['2026-12-01':'2026-12-23'].mean() * 87.6:+.0f}")
# indicele GLDX fata de aur
for a, b in (('GLDX', 'XAU'), ('US100', 'QQQX')):
    ia, ib, ma, mb = (marcaj(a, A, Z, 'spot_1m'), marcaj(b, A, Z, 'spot_1m'), marcaj(a, A, Z), marcaj(b, A, Z)); r = 1e4 * np.log(ia / ib.reindex(ia.index)); q = 1e4 * np.log(ma / mb.reindex(ma.index)); r.index = q.index = pd.to_datetime(r.index, unit='s'); r0 = r.rolling('7D').median(); we = r.index.weekday >= 5
    print(a, b, 'indicele A față de B, abaterea de la mediana pe 7 zile: zile lucrătoare median |.|', round((r - r0)[~we].abs().median(), 1), 'weekend', round((r - r0)[we].abs().median(), 1), '| marcajele: lucrătoare', round((q - q.rolling('7D').median())[~we].abs().median(), 1), 'weekend', round((q - q.rolling('7D').median())[we].abs().median(), 1))
