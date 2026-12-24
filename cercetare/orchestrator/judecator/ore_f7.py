"""F7: executia la 01:00 si 02:00 cu orarul complet (si contractele scoase)."""
from rapid import *
X = Date(); P = pregateste(X); z = np.load(L + 'ore.npz')['o'].astype(float); fin = finantare_tinere(X); sp = np.where(np.isfinite(X.sp), X.sp, 7.8); c = (6 + np.clip(sp, 0, 400) / 2) / 1e4; R = {}; b, H = teren_kraken(X, P).fa('2022-03-23', '2026-12-23', H=True)
for h in (1, 2): cov = np.isfinite(z[h]) & np.isfinite(X.o); print('acoperire la 0%d:00: %.1f%% din expunerea 2025-26' % (h, 100 * np.abs(H[-722:][cov[-722:]]).sum() / np.abs(H[-722:]).sum())); r = Teren(X, P, fin, c, np.where(cov, z[h], X.o), 25e3).fa('2022-03-23', '2026-12-23'); R[f'0{h}:00'] = {'2025-26': masura(r.net['2025':]), 'tot': masura(r.net['2022-04-22':])}; print(h, R[f'0{h}:00'])
print('00:00', masura(b.net['2025':])); json.dump(R, open(L + 'rez_ore_f7.json', 'w'), default=float, indent=1)
