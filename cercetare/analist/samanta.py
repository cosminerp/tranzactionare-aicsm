"""Sămânța analistului: trecutul întreg de la Kraken, 20.04.2022–23.12.2026, cu contractele scoase între timp, trecut prin exact codul care merge pe viu (pariuai/analist). Scrie pariuai/analist/samanta.npz și cifrele examenului.
Datele sunt cele publice adunate pentru studiile contului (nu stau pe GitHub).   OPENBLAS_NUM_THREADS=2 python3 -W ignore cercetare/analist/samanta.py"""
import json, sys, time
from pathlib import Path
RAD = Path(__file__).resolve().parents[2]; sys.argv = ["x"]; sys.path[:0] = ["/home/claude/orch/s_pensie", str(RAD)]
from prudent3 import *  # noqa: E402,F403 — datele, ținta contului prudent și proba ei
import comun as C, pandas as pd  # noqa: E402
import pariuai; pariuai.__path__.insert(0, str(RAD / "pariuai"))      # studiul contului vine cu o copie mai veche a pachetului; analistul se ia de aici
from pariuai.analist import motor as MO, unghiuri as UN  # noqa: E402
t0 = time.time(); Q = C.kraken_zilnic(["o", "h", "l", "c", "vol"]); al = lambda x: x.reindex(index=B.iq, columns=B.sim).to_numpy(float); o_, h_, l_, c_ = (al(Q[k]) for k in "ohlc"); u_ = c_ * al(Q["vol"]); btc = B.ps["PF_XBTUSD"]
varsta = np.vstack([np.zeros((1, B.N)), np.cumsum(np.isfinite(c_), 0)]); a0 = B.iq.get_loc(pd.Timestamp("2022-06-01")); zf = B.d0 + B.n; CAZ = []
c2 = c_.copy()                                                       # ultimul preț știut, ca un contract scos în cele 7 zile să fie socotit la prețul lui de la urmă, nu uitat
for d in range(1, len(c2)): c2[d] = np.where(np.isfinite(c2[d]), c2[d], c2[d - 1])
for d in range(a0, zf + 1):
    F = slice(d - UN.ZILE, d); U, ok, vol, med = UN.o_zi(o_[F], h_[F], l_[F], c_[F], u_[F], {s: B.W[s][d] if d < zf else np.zeros(B.N) for s in UN.SURSE}, btc, varsta[d]); j = np.flatnonzero(ok)
    if len(j) < 8: continue
    misc = c2[d + MO.H - 1, j] / c2[d - 1, j] - 1 if d + MO.H <= len(c2) and d + MO.H - 1 < zf else np.full(len(j), np.nan); CAZ.append((d, j, U[j], misc, vol[j]))
print("zile", len(CAZ), "piete-zile", sum(len(x[1]) for x in CAZ), round(time.time() - t0), "s", flush=True)
zi = np.concatenate([np.full(len(x[1]), x[0]) for x in CAZ]); pi = np.concatenate([x[1] for x in CAZ]); U = np.concatenate([x[2] for x in CAZ]); misc = np.concatenate([x[3] for x in CAZ]); vol = np.concatenate([x[4] for x in CAZ]); gata = np.isfinite(misc)
Y = np.full((len(zi), 2), np.nan); margini = np.cumsum([0] + [len(x[1]) for x in CAZ])
for a, b in zip(margini, margini[1:]):
    if gata[a:b].any(): Y[a:b, 0], Y[a:b, 1] = MO.rezultate(misc[a:b], vol[a:b])
# examenul: în fiecare lună, numai cu ce se încheiase cu o zi înainte de ea; pragurile, tot din trecut
luni = np.array([(B.iq[min(z, len(B.iq) - 1)].year - 2022) * 12 + B.iq[min(z, len(B.iq) - 1)].month for z in range(zf + 1)]); s = np.full((len(zi), 2), np.nan)
for m in np.unique(luni[zi]):
    te = np.flatnonzero(luni[zi] == m); tr = np.flatnonzero((zi <= zi[te].min() - MO.H - 1) & gata)
    if len(tr) < 5000: continue
    pr = MO.praguri(U[tr]); XX, Xy = np.zeros((MO.K, MO.K)), np.zeros(MO.K)
    for k, y in ((1, 0), (-1, 1)): x = MO.trepte(U[tr], k, pr); XX += x.T @ x; Xy += x.T @ Y[tr, y]
    co = MO.rezolva(XX, Xy); s[te, 0], s[te, 1] = MO.trepte(U[te], 1, pr) @ co, MO.trepte(U[te], -1, pr) @ co
print("examenul gata", round(time.time() - t0), "s", flush=True)
zile = np.array([x[0] for x in CAZ]); E0 = B.E0; ic = np.full(len(zile), np.nan); icu = np.full((len(zile), MO.NU), np.nan)
for n, (a, b) in enumerate(zip(margini, margini[1:])):
    if not gata[a:b].any(): continue
    ic[n] = MO.ordine(s[a:b, 0], Y[a:b, 0]); icu[n] = [MO.ordine(U[a:b, j].astype(float), Y[a:b, 0]) for j in range(MO.NU)]
zep = np.array([E0[z] if z < len(E0) else E0[-1] + z - len(E0) + 1 for z in zile]); an = zep < 20089                                      # 01.01.2025
for et, f in (("tot", np.isfinite(ic)), ("pana la 2025", np.isfinite(ic) & an), ("2025-26", np.isfinite(ic) & ~an)): print(et, "potrivirea ordinii %.4f" % ic[f].mean(), "t %.2f" % MO.t_saptamani(zep[f], ic[f]), int(f.sum()), "zile")
# contul prudent cu el si fara el, pe aceeasi istorie
F = np.ones_like(T); lin = {}
for n, (a, b) in enumerate(zip(margini, margini[1:])):
    d = zile[n] - B.d0
    if 0 <= d < B.n and np.isfinite(s[a:b]).any():
        sc = {int(p): (x, y) for p, x, y in zip(pi[a:b], s[a:b, 0], s[a:b, 1])}
        for p, f in MO.factori({int(p): float(T[d, p]) for p in np.flatnonzero(T[d])}, sc).items(): F[d, p] = f
b0, b1 = ruleaza3(1.7), ruleaza3(1.7, Tt=T * F); arata("contul prudent, fara analist", b0); arata("contul prudent, cu analist", b1); dx = b1["net"] - b0["net"]; zb = E0[B.d0:B.d0 + B.n]; BANI = {}
for et, f in (("tot", np.ones(B.n, bool)), ("pana_2024", zb < 20089), ("2025_26", zb >= 20089)): BANI[et] = dict(pe_an_pct=round(float(dx[f].mean()) * 36500, 1), t=round(MO.t_saptamani(zb[f], dx[f]), 2)); print("in plus cu el", et, BANI[et])
# lansate si nelansate: ce ar fi tinut contul prudent si ce ar fi lasat afara, in aceleasi zile
VAL = {"lansate": [], "studiate": []}; h = {}
for n, (a, b) in enumerate(zip(margini, margini[1:])):
    d = zile[n] - B.d0
    if not (0 <= d < B.n) or not gata[a:b].any(): continue
    t = {int(p): float(T[d, p] * 1.7e4) for p in np.flatnonzero(T[d])}; h = MN.tinte(t, h, {}, 200.); y = {int(p): m for p, m in zip(pi[a:b], misc[a:b])}
    for p, u in t.items():
        if p in y: VAL["lansate" if p in h else "studiate"].append((np.sign(u) * y[p] * 100 - .2))
print({k: (len(v), round(float(np.mean(v)), 3)) for k, v in VAL.items()})
# starea de pornire: tot trecutul incheiat
i = np.flatnonzero(gata); pr = MO.praguri(U[i]); XX, Xy = np.zeros((MO.K, MO.K)), np.zeros(MO.K); CI = np.full((len(zile), 2, MO.NU), np.nan)
for n, (a, b) in enumerate(zip(margini, margini[1:])):
    if gata[a:b].any(): CI[n] = MO.cincimi(U[a:b].astype(float), misc[a:b])
for k, y in ((1, 0), (-1, 1)): x = MO.trepte(U[i], k, pr); XX += x.T @ x; Xy += x.T @ Y[i, y]
fapte = dict(de_la=int(zep[0]), pana_la=int(zep[np.isfinite(ic)][-1]), cazuri=int(2 * gata.sum()), piete=int(len(set(pi[i]))), examen=dict(ordine=round(float(np.nanmean(ic)), 4), t=round(MO.t_saptamani(zep, ic), 2), t_2025_26=round(MO.t_saptamani(zep[~an], ic[~an]), 2), bani=BANI, luni=int(len(np.unique(luni[zi][np.isfinite(s[:, 0])])))),
    lansate=[len(VAL["lansate"]), round(float(np.mean(VAL["lansate"])), 3)], studiate=[len(VAL["studiate"]), round(float(np.mean(VAL["studiate"])), 3)])
f = RAD / "pariuai" / "analist" / "samanta.npz"; ok = np.isfinite(icu).any(1)
np.savez_compressed(f, XX=XX.astype(np.float32), Xy=Xy.astype(np.float32), praguri=pr.astype(np.float32), ci=CI[ok].astype(np.float32), zile=zep[ok].astype(np.int32), ic=ic[ok].astype(np.float32), icu=icu[ok].astype(np.float32), fapte=np.frombuffer(json.dumps(fapte, ensure_ascii=False).encode(), np.uint8))
print("samanta", f.stat().st_size, json.dumps(fapte, ensure_ascii=False)); print(round(time.time() - t0), "s")
for j, (k, _, cine) in enumerate(UN.UNGHIURI): print(f"{k:18s} t tot {MO.t_saptamani(zep, icu[:, j]):+.1f}  t 2025-26 {MO.t_saptamani(zep[~an], icu[~an, j]):+.1f}  bat mijlocul: sus {np.nanmean(CI[:, 0, j]):.1f}%, jos {np.nanmean(CI[:, 1, j]):.1f}%")
