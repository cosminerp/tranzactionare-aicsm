import pickle, sys, numpy as np
from collections import defaultdict
O = pickle.load(open(sys.argv[1], "rb")); G = defaultdict(list)
for o in O: G[(o["v"], o["ies"], o["R"])].append(o)
def t_grup(L, w=300000):
    """Media pe ocazie și t, cu erori pe ferestre de 5 minute."""
    y = np.array([o["net"] for o in L]); g = np.array([o["t"] // w for o in L]); m = y.mean(); u, i = np.unique(g, return_inverse=True); s = np.bincount(i, y - m); se = np.sqrt((s ** 2).sum()) / len(y) * np.sqrt(len(u) / max(len(u) - 1, 1)); return m, m / se if se > 0 else 0, len(u)
print("%-4s %-11s %5s %7s %7s %6s %9s %6s %9s %8s %6s" % ("var", "ieșire", "R ms", "ocazii", "umplute", "grup.", "net/ocaz", "t", "net/umpl", "median", "%plus"))
for k in sorted(G, key=lambda k: (k[0], k[1], int(k[2]))):
    L = G[k]; U = [o["net"] for o in L if o["umplut"]]; m, t, g = t_grup(L); print("%-4s %-11s %5s %7d %7d %6d %9.2f %6.1f %9.2f %8.2f %6.0f" % (*k, len(L), len(U), g, m, t, np.mean(U) if U else np.nan, np.median(U) if U else np.nan, 100 * np.mean(np.array(U) > 0) if U else np.nan))
