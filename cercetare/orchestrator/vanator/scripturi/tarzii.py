"""Loviturile târzii (350–5000 ms după săritură) la preț încă bun: ce sunt? Ieșirea se judecă și pe tranzacții adevărate, nu numai pe F."""
from ist import *
def lista(J0=20, w=1000, m=0, lo=350, hi=5000):
    L = []
    for n in sorted({os.path.basename(f)[3:].split('USD_')[0] for f in glob.glob(B1 + '*_b100.csv.gz')}):
        e = exec_(n); Sz = np.nanmedian(e['sp'])
        for z in zile_b100(n):
            tb, pb = b100(n, z); a = zi_ms(z); k = (e['t'] >= a) & (e['t'] < a + 86400000); t, p, s, usd, mk, fe = e['t'][k], e['p'][k], e['s'][k], e['usd'][k], e['mk'][k], e['fel'][k]
            if len(t) < 50: continue
            x = 1e4 * np.log(mk / la(tb, pb, t)); base = ema_t(t, x, 600); J = 1e4 * np.log(pb / la(tb, pb, tb - w)); c = np.flatnonzero(np.abs(J) >= J0); u = -10**15
            for i in c:
                if not (tb[i] - u >= 5000 and tb[i] > a + 1800000 and tb[i] < a + 86400000 - 400000): continue
                u = tb[i]; te, sj = tb[i], np.sign(J[i]); F0 = pb[i] * np.exp(base(te) / 1e4)
                i0, i1 = np.searchsorted(t, te + lo), np.searchsorted(t, te + hi)
                for q in range(i0, i1):
                    if s[q] != sj: continue
                    F1 = la(tb, pb, np.array([t[q]]))[0] * np.exp(base(t[q]) / 1e4); dif = sj * 1e4 * np.log(F1 / p[q]) - 12 - Sz / 2
                    if dif < m: continue
                    # ieșire pe tranzacții adevărate: prima tranzacție de sens opus după 10 s / 60 s (cel mult 10 minute mai târziu)
                    o = []
                    for h in (10000, 60000, 300000):
                        j0 = np.searchsorted(t, t[q] + h); j = j0 + np.argmax(s[j0:j0 + 5000] == -sj) if (s[j0:j0 + 5000] == -sj).any() else -1; o.append(sj * 1e4 * np.log(p[j] / p[q]) - 12 if j >= 0 and t[j] - t[q] - h < 600000 else np.nan)
                    V = la(tb, pb, np.array([t[q] + 60000]))[0] * np.exp(base(t[q] + 60000) / 1e4); L.append(dict(n=n, z=z, t=int(t[q]), dt=int(t[q] - te), J=float(sj * abs(J[i])), dif=float(dif), usd=float(usd[q]), nF=float(sj * 1e4 * np.log(V / p[q]) - 12 - Sz / 2), n10=o[0], n60=o[1], n300=o[2], mk=float(sj * 1e4 * np.log(mk[q] / p[q])), fel=e['nume_fel'][fe[q]])); break
    return L
if __name__ == "__main__":
    import pandas as pd; pd.set_option("display.width", 220); pd.set_option("display.max_rows", 200)
    D = pd.DataFrame(lista()); D["ora"] = pd.to_datetime(D.t, unit="ms").dt.strftime("%d %H:%M:%S"); print(len(D), "ocazii (una pe săritură)"); print(D.groupby("n").agg(k=("t", "size"), dif=("dif", "median"), nF=("nF", "mean"), n10=("n10", "mean"), n60=("n60", "mean"), n300=("n300", "mean"), usd=("usd", "median")).round(1)); print(D[["nF", "n10", "n60", "n300"]].describe().round(1)); print(D.groupby("z")[["nF", "n10", "n60", "n300"]].agg(["mean", "size"]).round(1).iloc[:, [0, 1, 2, 4, 6]])
    D.to_pickle("<lucru>/s_vanator/lucru/tarzii.pkl")
