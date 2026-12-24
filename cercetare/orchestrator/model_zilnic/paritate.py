"""Paritate pe date reale: evaluatorul propriu față de LightGBM (< 1e-9) și trăsăturile proprii față de pandas (< 1e-7), pe toate piețele eligibile.
Rulează: greu python3 paritate.py <dosarul de lucru al antrenării>. Scrie și mostra folosită de tests/test_model_zilnic.py."""
import json, sys
from pathlib import Path
import numpy as np, lightgbm as lgb
R = Path(__file__).resolve().parents[3]; sys.path[:0] = [str(R), str(R / "cercetare/orchestrator/antrenare")]
import studiu_zilnic as Z  # noqa: E402
from pariuai.model_zilnic import trasaturi as T  # noqa: E402

L = Path(sys.argv[1]); M = T.incarca(); nume = M["antet"]["trasaturi"]; B = [lgb.Booster(model_file=str(L / f"model_{s}.txt")) for s in (1, 2)]
X = np.load(L / "X.npy")[:5000]; ref = sum(b.predict(X) for b in B) / 2; e1 = max(abs(T.scor(M, list(map(float, x))) - r) for x, r in zip(X, ref)); print("LightGBM:", len(X), "rânduri, diferența maximă", e1)
W = Z.date(); F, el, *_ = Z.trasaturi(W); c = W["c"].values; n = len(c); zile = (W["c"].index.values // Z.Z).tolist(); e2 = 0; nr = 0
A = {a: [(zile[i], W["o"].values[i, j], W["h"].values[i, j], W["l"].values[i, j], c[i, j], W["vol_usd"].values[i, j]) for i in np.where(np.isfinite(c[:, j]))[0]] for j, a in enumerate(W["c"].columns)}
rau = {}
for d in (400, 900, 1700, 2400, 2900, n - 200, n - 40, n - 1):
    t = T.calculeaza(A, zile[d], 1e6); E = list(el.columns[el.values[d]]); assert sorted(t) == sorted(E), (d, set(t) ^ set(E))
    for k in nume:
        v = F[k].iloc[d][E].astype(float).values; m = np.array([t[a][k] for a in E]); f = np.isfinite(v); assert (f == np.isfinite(m)).all(), (d, k); x = float(np.abs(v[f] - m[f]).max()) if f.any() else 0; rau[k] = max(rau.get(k, 0), x); nr += int(f.sum())
print("pandas:", nr, "valori, diferența maximă", max(rau.values()), {k: v for k, v in rau.items() if v > 1e-10})
assert e1 < 1e-9 and max(rau.values()) < 1e-7
(R / "tests/date_model_zilnic.json").write_text(json.dumps({"x": [[None if v != v else float(v) for v in x] for x in X[::50]], "lightgbm": [float(v) for v in ref[::50]]}, separators=(",", ":")), encoding="utf-8", newline="\n")
