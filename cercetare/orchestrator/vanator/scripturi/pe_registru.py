"""Variantele A, D (și B unde se poate) pe registrul întreg: 5 zile-piață din DEV, ore de bursă, reacția R direct. Aceleași funcții ca pe flux."""
import glob, json, sys, pickle
import ist
import variante_flux as V
from lovitura import *
import tabel_f
I = {a["symbol"]: a["tickSize"] for a in json.load(open("<lucru>/date/kraken_instrumente.json"))}
class Reg(Flux):
    """Aceeași formă ca Flux, dintr-o zi de registru."""
    def __init__(s, f):
        z = np.load(f); n = f.split("PF_")[1].split("USD_")[0]; zi = f[-14:-4]; pas = I["PF_%sUSD" % n]; e = ist.exec_(n); a = ist.zi_ms(zi); t = z["rt"]; T0 = max(int(t[0]), int(z["nt"][0]), a); T1 = min(int(t[-1]), int(z["nt"][-1]), a + 86400000 - 1); s.t0 = T0 // 1000 * 1000; s.T = T1 - s.t0
        ok = (z["bb"] > 0) & (z["ba"] > z["bb"]); k = (t >= s.t0) & (t <= T1); x = dict(tq=t[k] - s.t0, bid=z["bb"][k] * pas, ask=z["ba"][k] * pas, qok=ok[k], pas=pas); j = (z["nt"] >= s.t0) & (z["nt"] <= T1); x["tb"], x["bi"] = z["nt"][j] - s.t0, z["np"][j]; x["bA"] = np.zeros(j.sum(), bool)
        q = (e["t"] >= s.t0) & (e["t"] <= T1); x["tt"], x["pt"], x["qt"], x["st"], x["tm"], x["mk"] = e["t"][q] - s.t0, e["p"][q], e["q"][q], e["s"][q], e["t"][q] - s.t0, e["mk"][q]; x["tn"], x["n"] = np.array([0]), np.array([1]); x["qa"], x["qb"] = z["qa"][k] * x["ask"], z["qb"][k] * x["bid"]; s.P = {n: x}; s.nume = [n]; s.inceput, s.sfarsit, s.gol = [0], [s.T], []; s.zi = zi
V.DELTA = {"AC": {"50": 50, "150": 150, "250": 250, "500": 500, "1000": 1000}, "BD": {"50": 50, "250": 250, "278": 278, "500": 500, "1000": 1000}}
if __name__ == "__main__":
    O = []
    for f in sorted(glob.glob("<lucru>/s_formator/lucru/ordine/PF_*.npz")):
        F = Reg(f); n = F.nume[0]; p = Piata(F, n); x = F.P[n]; print(n, F.zi, "USD la cel mai bun preț: mediana cumpărare %.0f, vânzare %.0f" % (np.median(x["qb"][x["qok"]]), np.median(x["qa"][x["qok"]])), flush=True)
        for v in ("A1", "A2", "A3", "D1", "D2", "D3"):
            for o in V.joaca(p, v): o["t"] += F.t0; o["zi"] = F.zi; O.append(o)
    pickle.dump(O, open("<lucru>/s_vanator/lucru/ocazii_reg.pkl", "wb")); tabel_f.arata(O)
