"""Înjumătățirea bazei: după eroarea de calcul a mijlocului Kraken peste 10 s, nu după câștig."""
from baza import *
F = Flux(AICI / "flux_dev.npz"); HS = [120, 300, 900, 1800, 3600]; S = {}
for n in F.nume:
    if n in FARA_B: continue
    e = {}
    for H in HS:
        b, y, mid, r = baza(F, n, H); fut = np.r_[y[10:], np.full(10, np.nan)] + 1e4 * np.log(np.r_[r[10:], np.full(10, np.nan)] / r); e[H] = fut - b     # ln(mid(t+10)/B(t)) - baza(t)
    k = np.all([np.isfinite(v) for v in e.values()], axis=0); e0 = 1e4 * np.log(np.r_[mid[10:], np.full(10, np.nan)] / mid)
    k &= np.isfinite(e0); S[n] = [np.mean(np.abs(e[H][k])) for H in HS] + [np.mean(np.abs(e0[k])), k.sum()]
A = np.array([v for v in S.values()]); print("eroare medie |ln(mijloc Kraken la +10 s) - calculat| pb, media pe piețe:", dict(zip([str(h//60)+"m" for h in HS] + ["mijlocul de acum"], np.round(A[:, :-1].mean(0), 3))))
print("mediana pe piețe:", np.round(np.median(A[:, :-1], 0), 3)); print("câte piețe au minimul la:", dict(zip([str(h//60)+"m" for h in HS], np.bincount(np.argmin(A[:, :5], 1), minlength=5))))
