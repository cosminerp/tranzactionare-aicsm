"""H16: filtrul de refuz, funcții pure, numai biblioteca standard. Decide ACCEPTĂ / REFUZĂ pe intenții existente; nu schimbă direcția,
mărimea sau ieșirea și nu înlocuiește intențiile refuzate. E = p·G − (1 − p)·L, pe rezultate deja NETE (costurile nu se scad din nou)."""
from __future__ import annotations
import math
VERSIUNE = "filtru30-1"; LAMBDA = 1.0; PLAFON = 5.0; MIN_CLASA = 30


def _rezolva(A, b):
    n = len(b); M = [r[:] + [v] for r, v in zip(A, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(M[k][i])); M[i], M[p] = M[p], M[i]
        for k in range(i + 1, n):
            f = M[k][i] / M[i][i]
            if f: M[k] = [a - f * q for a, q in zip(M[k], M[i])]
    x = [0.0] * n
    for i in reversed(range(n)): x[i] = (M[i][n] - sum(M[i][k] * x[k] for k in range(i + 1, n))) / M[i][i]
    return x


def logistica(X, y, lam=LAMBDA, pasi=25):
    """Newton cu L2 (interceptul nepenalizat). → [w..., b]."""
    d = len(X[0]) + 1; w = [0.0] * d; Z = [list(x) + [1.0] for x in X]
    for _ in range(pasi):
        g = [lam * a for a in w[:-1]] + [0.0]; Hs = [[0.0] * d for _ in range(d)]
        for x, t in zip(Z, y):
            s = max(-30.0, min(30.0, sum(a * q for a, q in zip(w, x)))); p = 1 / (1 + math.exp(-s)); e = p - t; v = p * (1 - p)
            for i in range(d):
                g[i] += e * x[i]; vi = v * x[i]; Hi = Hs[i]
                for k in range(i + 1): Hi[k] += vi * x[k]
        for i in range(d):
            for k in range(i): Hs[k][i] = Hs[i][k]
            Hs[i][i] += (lam if i < d - 1 else 0.0) + 1e-9
        dx = _rezolva(Hs, g); w = [a - q for a, q in zip(w, dx)]
        if max(map(abs, dx)) < 1e-8: break
    return w


class Model:
    """Antrenat numai pe rândurile date. rând = (x: listă cu None la lipsă, r: rezultat net pe unitatea de risc)."""
    def __init__(self, antren, calib):
        self.stare = "ok"; d = len(antren[0][0]); self.m, self.s = [], []
        for j in range(d):
            v = [x[j] for x, _ in antren if x[j] is not None]; m = math.fsum(v) / len(v) if v else 0.0
            self.m.append(m); self.s.append(math.sqrt(math.fsum((a - m) ** 2 for a in v) / len(v)) if len(v) > 1 else 0.0)
        self.lip = [j for j in range(d) if any(x[j] is None for x, _ in antren)]
        self.w = logistica([self.vec(x) for x, _ in antren], [1.0 if r > 0 else 0.0 for _, r in antren]); self.platt = None
        if len(calib) >= 20 and 5 <= sum(r > 0 for _, r in calib) <= len(calib) - 5:
            self.platt = logistica([[self.scor(x)] for x, _ in calib], [1.0 if r > 0 else 0.0 for _, r in calib])
        tot = [r for _, r in list(antren) + list(calib)]; P = [r for r in tot if r > 0]; N = [-r for r in tot if r <= 0]
        self.G = math.fsum(P) / len(P) if len(P) >= MIN_CLASA else None; self.L = math.fsum(N) / len(N) if len(N) >= MIN_CLASA else None

    def vec(self, x):
        z = [max(-PLAFON, min(PLAFON, (x[j] - self.m[j]) / self.s[j])) if x[j] is not None and self.s[j] > 0 else 0.0 for j in range(len(self.m))]
        return z + [1.0 if x[j] is None else 0.0 for j in self.lip]

    def scor(self, x): return math.fsum(a * q for a, q in zip(self.w, self.vec(x) + [1.0]))

    def p(self, x):
        s = self.scor(x)
        if self.platt: s = self.platt[0] * s + self.platt[1]
        return 1 / (1 + math.exp(-max(-30.0, min(30.0, s))))


def estimeaza(id_, p, G, L, costuri_pb=None, versiune=VERSIUNE):
    """→ dict cu decizia și motivul. Date insuficiente → estimare indisponibilă → fără intrare (REFUZĂ), motivul spune asta."""
    ok = all(isinstance(v, (int, float)) and math.isfinite(v) for v in (p, G, L)) and 0 <= p <= 1 and G >= 0 and L >= 0
    E = p * G - (1 - p) * L if ok else None
    return {"id": id_, "p": p, "G": G, "L": L, "E": E, "costuri_pb": costuri_pb, "versiune": versiune, "incredere": "calibrată pe trecut" if ok else "indisponibilă",
            "decizie": "ACCEPTĂ" if ok and E > 0 else "REFUZĂ", "motiv": ("valoare netă estimată pozitivă" if E > 0 else "valoare netă estimată nepozitivă") if ok else "estimare indisponibilă"}


def decide(model: Model, id_, x, costuri_pb=None): return estimeaza(id_, model.p(x), model.G, model.L, costuri_pb)
