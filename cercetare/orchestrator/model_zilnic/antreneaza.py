"""Antrenarea unică a variantei A (o dată, fără reglaje), exact ca în studiu_zilnic.py: tot istoricul, zile alternate, purjare 9 zile, semințele 1 și 2.
Rulează: greu python3 antreneaza.py <dosar de lucru>. Scrie pariuai/model_zilnic/model.json și, în dosarul de lucru, modelele LightGBM pentru paritate."""
import hashlib, json, sys
from pathlib import Path
import numpy as np, lightgbm as lgb
R = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(R / "cercetare/orchestrator/antrenare"))
import studiu_zilnic as Z  # noqa: E402

L = Path(sys.argv[1]); W = Z.date(); F, el, volm, v60, P, intra, y, _ = Z.trasaturi(W); nume = list(F); del W
n, m = P.shape; E, Y = el.values, y.values; X = np.empty((int(E.sum()), len(nume)), np.float32)
for i, k in enumerate(nume): X[:, i] = F.pop(k).values[E]
X[~np.isfinite(X)] = np.nan
hi = n - Z.PURJ; tr = np.zeros((n, m), bool); tr[:hi + 1] = E[:hi + 1] & np.isfinite(Y[:hi + 1]); tr[1::2] = False
zi = lambda d: str(np.datetime64(int(P.index[d]), "ms"))[:10]


def arbore(t):
    """Nodurile interne în ordine; copilul >= 0 e nod intern, copilul negativ -1-k e frunza k."""
    f, p, s, d, st, dr, v = [], [], [], [], [], [], []
    def pune(x):
        if "split_index" not in x: v.append(x["leaf_value"]); return -len(v)
        assert x["decision_type"] == "<="
        i = len(f); f.append(x["split_feature"]); p.append(float(x["threshold"])); s.append(int(x["default_left"])); d.append({"None": 0, "Zero": 1, "NaN": 2}[x["missing_type"]]); st.append(0); dr.append(0)
        st[i] = pune(x["left_child"]); dr[i] = pune(x["right_child"]); return i
    pune(t); return [f, p, s, d, st, dr, v]


A = []
for sd in (1, 2):
    b = lgb.LGBMRegressor(**Z.PAR, random_state=sd).fit(X[tr[E]], Y[tr]).booster_; b.save_model(str(L / f"model_{sd}.txt")); D = b.dump_model()
    A.append([arbore(t["tree_structure"]) for t in D["tree_info"]])
antet = {"varianta": "A", "trasaturi": nume, "parametri": Z.PAR, "seminte": [1, 2], "randuri": int(tr.sum()), "piete": m, "prima_zi": zi(np.where(tr.any(1))[0][0]), "ultima_zi_antrenare": zi(np.where(tr.any(1))[0][-1]),
         "ultima_zi_date": zi(n - 1), "purjare_zile": Z.PURJ, "date_sha256": hashlib.sha256(Path("/home/claude/orch/date/zilnic.csv.gz").read_bytes()).hexdigest(), "lightgbm": lgb.__version__}
f = R / "pariuai/model_zilnic/model.json"
f.write_text('{"antet":' + json.dumps(antet, ensure_ascii=False) + ',\n"paduri":[\n' + ",\n".join("[" + ",\n".join(json.dumps(t, separators=(",", ":")) for t in p) + "]" for p in A) + "]}\n", encoding="utf-8", newline="\n")
j = np.random.default_rng(0).choice(len(X), 20000, replace=False); np.save(L / "X.npy", X[np.sort(j)]); print(json.dumps(antet, ensure_ascii=False), f.stat().st_size)
import resource; print("varf MB", resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024)
