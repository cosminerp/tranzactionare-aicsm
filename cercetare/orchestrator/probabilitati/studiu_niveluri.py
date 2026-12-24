"""Nivelurile atinse: volatilitate + reflexie + corectie empirica, mers inainte, fata de frecventa de baza. Protocol: protocol.json"""
import numpy as np, pandas as pd, json
from scipy.stats import norm
from baza import LUCRU, PRAG
LIV = "/home/claude/orch/probabilitati/livrare/"
GRID = np.round(np.arange(0, 10.001, .05), 2)
XV = {"V2": ["lv1", "lv7", "lv30", "lv90", "ls2"], "V3": ["lv1", "lv7", "lv30", "lv90", "ls2", "bv1", "bv7"]}
PCT = [.03, .05, .1, .2]

def wls(X, y, w):
    A = np.column_stack([np.ones(len(X)), X]); W = w[:, None]
    b = np.linalg.solve(A.T @ (A * W), A.T @ (y * w)); e = y - A @ b
    return b, float((w * e * e).sum() / w.sum())
def volh(D, V, h, b=None, s2=0.):
    if V == "V1": return D.s.values.astype("f8") * h**.5
    return np.exp((b[0] + D[XV[V]].values.astype("f8") @ b[1:] + s2 / 2) / 2) * h**.5
def surv(z, w):                                  # P(Z >= g) pe grila
    o = np.argsort(z); z = z[o]; cw = np.r_[0, np.cumsum(w[o])]
    return 1 - cw[np.searchsorted(z, GRID, side="left")] / cw[-1]
def wq(z, w, q):
    o = np.argsort(z); return float(np.interp(q, (np.cumsum(w[o]) - w[o] / 2) / w.sum(), z[o]))
def potriveste(A, V, h):
    """parametrii pe tabelul de antrenare A"""
    w = A.w.values; b, s2 = (None, 0.) if V == "V1" else wls(A[XV[V]].values.astype("f8"), A[f"fpk{h}"].values.astype("f8"), w)
    v = volh(A, V, h, b, s2); u = A[f"mx{h}"].values / v; d = -A[f"mn{h}"].values / v
    P = dict(b=None if b is None else b.tolist(), s2=s2, Gs=surv(u, w), Gj=surv(d, w), Gb=surv(np.minimum(u, d), w),
             qs=[wq(u, w, .1), wq(u, w, .5), wq(u, w, .9)], qj=[wq(d, w, .1), wq(d, w, .5), wq(d, w, .9)])
    lo, hi = .8, .999                            # banda: aceeasi cuantila marginala pe ambele parti, 80% impreuna
    for _ in range(30):
        m = (lo + hi) / 2; ins = ((u <= wq(u, w, m)) & (d <= wq(d, w, m))) @ w / w.sum()
        lo, hi = (m, hi) if ins < .8 else (lo, m)
    P["banda"] = [wq(d, w, m), wq(u, w, m)]; return P

def nw(x, k=4):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; n = len(x); e = x - x.mean(); g = e @ e / n
    for i in range(1, k + 1): g += 2 * (1 - i / (k + 1)) * (e[i:] @ e[:-i]) / n
    return x.mean(), x.mean() / (g / n)**.5
def sapt(s): return s.resample("7D").mean().dropna()

MET = ["y", "p", "p0", "pb", "b", "b0", "bb", "ll", "llb"]
def strange(T, y, p, p0, pb, et, ZI, GR, DEC):
    """un bloc (an, orizont, varianta, sens, prag) -> medii pe zi, pe grup, pe decile"""
    pc, pq = np.clip(p, .001, .999), np.clip(pb, .001, .999)
    r = pd.DataFrame({"y": y, "p": p, "p0": p0, "pb": pb, "b": (p - y)**2, "b0": (p0 - y)**2, "bb": (pb - y)**2,
                      "ll": -np.where(y > 0, np.log(pc), np.log(1 - pc)), "llb": -np.where(y > 0, np.log(pq), np.log(1 - pq))}).astype("f4")
    r["zi"] = T.zi.values; r["g"] = T.g.values; r["tv"] = T.tv.values; ok = ~np.isnan(pb); r = r[ok]
    pr = r[r.g < 3]; ZI.append(pr.groupby("zi")[MET].mean().astype("f4").reset_index().assign(**et))
    GR.append(r.groupby("g")[MET].mean().assign(n=r.groupby("g").size()).reset_index().assign(**et))
    GR.append(pr.groupby("tv")[MET].mean().assign(n=pr.groupby("tv").size()).reset_index().assign(**et))
    w = 1 / pr.groupby("zi").y.transform("size"); dc = np.minimum((pr.p * 10).astype("i1"), 9)
    DEC.append(pd.DataFrame({"dec": dc, "w": w, "wy": w * pr.y, "wp": w * pr.p}).groupby("dec").sum().assign(n=dc.value_counts()).reset_index().assign(**et))

def main():
    D = pd.read_pickle(LUCRU + "D.pkl"); D["ls2"] = np.log(D.s.astype("f8")**2 + 1e-7).astype("f4")
    tin = ["zi", "seg", "an", "principal", "actiune", "vusd", "rang_vol", "s", "ls2", "lv1", "lv7", "lv30", "lv90", "bv1", "bv7", "fpk1", "fpk7", "mx1", "mn1", "mx7", "mn7"]
    tin += [c for c in D if c[:2] in ("pr", "fp") and "_" in c]
    D = D[D.mx7.notna()][tin].reset_index(drop=True); D["w"] = np.where(D.principal, 1 / D.principal.groupby(D.zi).transform("sum"), 0)
    D["g"] = np.select([D.actiune, ~D.principal, D.rang_vol <= 5, D.rang_vol <= 50], [4, 3, 0, 1], 2).astype("i1")
    ZI, GR, DEC, QZ, QG, PF = [], [], [], [], [], []
    for Y in range(2020, 2027):
        A = D[D.principal & (D.zi <= pd.Timestamp(Y - 1, 12, 22))]; T = D[D.an == Y].copy()
        assert A.zi.max() + pd.Timedelta(days=8) < pd.Timestamp(Y, 1, 1)
        T["tv"] = np.digitize(T.s, A.s.quantile([1 / 3, 2 / 3])).astype("i1")
        for h in (1, 7):
            baz = {}; su = A.s.values.astype("f8") * h**.5; st1 = T.s.values.astype("f8") * h**.5
            for V in ("V1", "V2", "V3"):
                P = potriveste(A, V, h); v = volh(T, V, h, None if P["b"] is None else np.array(P["b"]), P["s2"])
                m, d = T[f"mx{h}"].values, -T[f"mn{h}"].values
                for sg, tinta, atr, G in (("sus", m, A[f"mx{h}"].values, "Gs"), ("jos", d, -A[f"mn{h}"].values, "Gj")):
                    for fel, x in [("vol", x) for x in PRAG] + ([("pct", q) for q in PCT] if V != "V1" else []):
                        if fel == "vol":
                            lv = x * st1
                            if (sg, x) not in baz: baz[sg, x] = float(((atr >= x * su) @ A.w.values) / A.w.sum())
                            pb = np.full(len(T), baz[sg, x])
                        else: lv = np.full(len(T), np.log(1 + x) if sg == "sus" else -np.log(1 - x)); pb = T[f"fp{sg[0]}{h}_{x}"].values
                        z = lv / v; strange(T, (tinta >= lv).astype("f4"), np.interp(z, GRID, P[G]), 2 * (1 - norm.cdf(z)), pb,
                                            dict(an=Y, h=h, V=V, sg=sg, x=x, fel=fel), ZI, GR, DEC)
                qs, qj, bd = P["qs"], P["qj"], P["banda"]
                q = pd.DataFrame({"cs": (m >= qs[0] * v) & (m <= qs[2] * v), "cj": (d >= qj[0] * v) & (d <= qj[2] * v), "cb": (d <= bd[0] * v) & (m <= bd[1] * v),
                                  "s_sub": m < qs[0] * v, "s_peste": m > qs[2] * v, "j_sub": d < qj[0] * v, "j_peste": d > qj[2] * v}).astype("f4")
                q["zi"] = T.zi.values; q["g"] = T.g.values; k = [c for c in q if c not in ("zi", "g")]
                QZ.append(q[q.g < 3].groupby("zi")[k].mean().reset_index().assign(an=Y, h=h, V=V)); QG.append(q.groupby("g")[k].mean().reset_index().assign(an=Y, h=h, V=V))
                for x in PRAG:
                    z = x * st1 / v; pb = np.interp(z, GRID, P["Gb"]); st = T[f"pr{h}_{x}"].values
                    f = pd.DataFrame({"ps": np.interp(z, GRID, P["Gs"]) - pb / 2, "pj": np.interp(z, GRID, P["Gj"]) - pb / 2, "os": st == 1, "oj": st == 2, "on": st == 0, "neclar": st == 3}).astype("f4")
                    f["zi"] = T.zi.values; f = f[T.g.values < 3]; PF.append(f.groupby("zi").mean().reset_index().assign(an=Y, h=h, V=V, x=x))
        print(Y, flush=True)
    pd.to_pickle({k: pd.concat(v, ignore_index=True) for k, v in dict(ZI=ZI, GR=GR, DEC=DEC, QZ=QZ, QG=QG, PF=PF).items()}, LUCRU + "niv.pkl")
if __name__ == "__main__": main()
