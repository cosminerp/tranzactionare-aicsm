"""Partea 3: reacția prețului după RECEPȚIE (protocol.json). Rulare: greu python3 pret.py   Scrie pret.json"""
import json, sqlite3, sys, os, tempfile
import numpy as np, pandas as pd
os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp())
sys.path.insert(0, "/home/claude/orch/stiri/copie")
from pariuai.stiri_poveste import povesti
from pariuai.stiri_miscari import e_comentariu
from pariuai.exchange import asset_class as _clasa_app
# asset_class din aplicație pune petrolul, cuprul, aurul tokenizat și acțiunile fără „X” la crypto; protocolul cere numai
# crypto față de BTC, deci le mutăm (corectură făcută după prima rulare; cifrele primei rulări sunt în README)
NECRYPTO = set("BRENTOIL WTIOIL XCU PAXG XAUT NBIS SAMSUNG SKHY SNDK SOXL SOXS SPCXX OPENAIX ANTX OURAX AMD MRVL INTC MU PLTR EWY EWZ MSFTX".split())
def asset_class(b): return "actiuni" if b.upper() in NECRYPTO else _clasa_app(b)
from pariuai.news import lexicon_sentiment
import importlib.util
DB = "/home/claude/orch/date/extras.db"; L = "/home/claude/orch/stiri/lucru/"
H = 3_600_000; CUT = 1798070400000; NC = 500; OR = (1, 6, 24)

def modul(cale):
    s = importlib.util.spec_from_file_location("ton_x", cale); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m.ton
TON = {"umbra": modul(L + "stiri_ton_vechi.py"), "reparat": modul("/home/claude/orch/stiri/copie/pariuai/stiri_ton.py")}

def incarca(live=True):
    c = sqlite3.connect(f"file:{DB}?mode=ro&immutable=1", uri=True)
    n = pd.read_sql("SELECT id,ts,title,source,symbols,sentiment,category,avail_ts,received_ts FROM news WHERE avail_ts<? AND avail_ts"
                    + ("=" if live else "<") + "received_ts ORDER BY avail_ts,id", c, params=(CUT,))
    n["pov"] = povesti(n.id.tolist(), n.avail_ts.tolist(), n.title.tolist(), n.symbols.fillna("").tolist())
    t0 = int(n.avail_ts.min()) - 9 * 24 * H
    k = pd.read_sql("SELECT symbol,ts,o,c,v FROM candles WHERE ts>=? AND ts<?", c, params=(t0, CUT))
    P = k.pivot_table(index="ts", columns="symbol", values="o", aggfunc="last")
    P = P.reindex(np.arange(int(P.index.min()), int(P.index.max()) + H, H))
    vol = (k.v * k.c).groupby(k.symbol).sum().sort_values(ascending=False)
    return n, P, vol

def evenimente(n, P):
    r, vaz, mom = [], set(), {}
    for x in n.itertuples(index=False):
        for s in str(x.symbols or "").split(","):
            if not s or s == "MACRO" or s not in P.columns: continue
            mom.setdefault(s, []).append(x.avail_ts)
            if (x.pov, s) in vaz: continue
            vaz.add((x.pov, s))
            r.append(dict(id=x.id, s=s, av=x.avail_ts, pub=x.ts, titlu=x.title, cat=x.category or "altele", src=x.source,
                          vechi=x.sentiment or 0.0, umbra=TON["umbra"](x.title), reparat=TON["reparat"](x.title), com=e_comentariu(x.title)))
    return pd.DataFrame(r), mom

def t_zile(x, zi):
    g = pd.Series(x).groupby(np.asarray(zi)).mean()
    return float(g.mean() / (g.std(ddof=1) / np.sqrt(len(g)))) if len(g) > 2 and g.std(ddof=1) > 0 else None

def pregateste(E, mom, P, vol, lider_de):
    """rel[h]: (n,) și mart[h]: (n, NC) randamente relative nesemnate; brut[h]; înainte."""
    A = np.log(P.to_numpy(float)); ix = {s: i for i, s in enumerate(P.columns)}; t0 = int(P.index[0]); T = len(A)
    rng = np.random.default_rng(20261224)
    j = np.array([ix[s] for s in E.s]); l = np.array([ix[lider_de(s)] if lider_de(s) and lider_de(s) != s else -1 for s in E.s])
    i0 = -(-(E.av.to_numpy(np.int64) - t0) // H)
    def dif(a, b, jj, ll):
        ok = (a >= 0) & (b < T) & (b >= 0) & (a < T); aa, bb = np.clip(a, 0, T - 1), np.clip(b, 0, T - 1)
        r = A[bb, jj] - A[aa, jj]; m = np.where(ll >= 0, A[bb, ll] - A[aa, ll], 0.0)
        return np.where(ok, r, np.nan), np.where(ok, r - m, np.nan)
    D = {}
    for h in OR: D["brut", h], D["rel", h] = dif(i0, i0 + h, j, l)
    for h in (6, 24): D["inainte", h] = dif(i0 - h, i0, j, l)[1]
    ip = (E["pub"].to_numpy(np.int64) - t0) // H
    D["pub_rec"] = dif(ip, i0, j, l)[1]
    prima = -(-(E.av.min() - t0) // H)
    liber = {}
    for s in E.s.unique():
        z = np.ones(T, bool)
        for m in mom[s]:
            q = int(-(-(m - t0) // H)); z[max(0, q - 6):q + 7] = False
        liber[s] = z
    K = np.zeros((len(E), NC), int)
    for n_, (s, q) in enumerate(zip(E.s, i0)):
        a, b = max(prima, q - 168), min(T - 25, q + 169)
        a = min(a, max(b - 1, 0)); w = np.arange(a, max(b, a + 1)); f = w[liber[s][w]]
        K[n_] = rng.choice(f if len(f) >= 12 else w, NC)
    for h in OR:
        D["mart", h] = dif(K, K + h, np.repeat(j[:, None], NC, 1), np.repeat(l[:, None], NC, 1))[1]
    return D

def directie(nume, E, D, semn, cost, f):
    out = []
    for h in OR:
        x = semn * D["rel", h]; ok = f & (semn != 0) & np.isfinite(x)
        if ok.sum() < 5: out.append(dict(v=nume, h=h, n=int(ok.sum()))); continue
        c = cost + np.where(semn > 0, 0.10 * h / 8760, 0)
        M = np.nanmean(semn[ok, None] * D["mart", h][ok], axis=0); m = float(np.mean(x[ok])); zi = E.zi[ok]
        out.append(dict(v=nume, h=h, n=int(ok.sum()), zile=int(zi.nunique()), brut_rel_pb=round(1e4 * m, 1),
             brut_absolut_pb=round(1e4 * float(np.mean((semn * D["brut", h])[ok])), 1), net_pb=round(1e4 * float(np.mean((x - c)[ok])), 1),
             t_zile_brut=t_zile(x[ok], zi), t_zile_net=t_zile((x - c)[ok], zi), acord_pct=round(100 * float(np.mean(x[ok] > 0)), 1),
             martor_pb=round(1e4 * float(M.mean()), 1), peste_martori_pct=round(100 * float(np.mean(m > M)), 1)))
    return out

def marime(nume, E, D, f):
    out = []
    for h in OR:
        x = np.abs(D["rel", h]); ok = f & np.isfinite(x)
        if ok.sum() < 5: out.append(dict(v=nume, h=h, n=int(ok.sum()))); continue
        M0 = np.nanmean(np.abs(D["mart", h][ok]), axis=1); M = np.nanmean(np.abs(D["mart", h][ok]), axis=0); m = float(np.mean(x[ok]))
        out.append(dict(v=nume, h=h, n=int(ok.sum()), abs_pb=round(1e4 * m, 1), martor_abs_pb=round(1e4 * float(M.mean()), 1),
             raport=round(m / float(M.mean()), 2), t_zile=t_zile((x[ok] - M0), E.zi[ok]), peste_martori_pct=round(100 * float(np.mean(m > M)), 1)))
    return out

def studiu(live, clasa):
    n, P, vol = incarca(live); E, mom = evenimente(n, P)
    btc = next(s for s in P.columns if s.startswith(("BTC/", "XBT/"))); spy = next((s for s in P.columns if s.startswith("SPYX/")), None)
    cr = E.s.map(lambda s: asset_class(s.split("/")[0]) == "crypto"); E = E[cr if clasa == "crypto" else ~cr].reset_index(drop=True)
    E["zi"] = E.av // (24 * H)
    D = pregateste(E, mom, P, vol, (lambda s: btc) if clasa == "crypto" else (lambda s: spy or btc))
    top5 = set(vol.index[:5]); cost = np.array([0.0021 if s in top5 else 0.0036 for s in E.s])
    toate = np.ones(len(E), bool); R = dict(n_ev=len(E), piete=int(E.s.nunique()), zile=int(E.zi.nunique()), top5=sorted(top5))
    dr = []
    for k in ("vechi", "umbra", "reparat"): dr += directie("toate/" + k, E, D, np.sign(E[k].to_numpy()), cost, toate)
    sr = np.sign(E.reparat.to_numpy()); cats = sorted(E.cat.unique())
    for c in cats: dr += directie("cat/" + c, E, D, sr, cost, (E.cat == c).to_numpy())
    dr += directie("tip/eveniment", E, D, sr, cost, ~E.com.to_numpy(bool)); dr += directie("tip/comentariu", E, D, sr, cost, E.com.to_numpy(bool))
    if live and clasa == "crypto" and os.path.exists(L + "etichete_mele.json"):
        et = json.load(open(L + "etichete_mele.json")); dr += directie("etichetele_mele", E, D, np.array([float(et.get(i, 0)) for i in E.id]), cost, toate)
    mr = marime("toate", E, D, toate)
    for c in cats: mr += marime("cat/" + c, E, D, (E.cat == c).to_numpy())
    from math import erfc, sqrt
    tot = [(d, "t_zile_net") for d in dr] + [(d, "t_zile") for d in mr]; pv = []
    for d, k in tot:
        t = d.get(k); d["p"] = 1.0 if t is None else 0.5 * erfc(t / sqrt(2)); pv.append(d["p"])
    m = max(75, len(pv)); mx = 0
    for r, i in enumerate(np.argsort(pv)):
        mx = max(mx, min(1, pv[i] * (m - r))); tot[i][0]["p_holm"] = round(mx, 4)
    mis = {}
    for k in ("vechi", "umbra", "reparat"):
        s = np.sign(E[k].to_numpy()); g = {}
        for nm, a, b in (("6h", ("inainte", 6), ("rel", 6)), ("24h", ("inainte", 24), ("rel", 24))):
            x, y = s * D[a], s * D[b]; ok = (s != 0) & np.isfinite(x) & np.isfinite(y); i, d = 1e4 * x[ok].mean(), 1e4 * y[ok].mean()
            g[nm] = dict(n=int(ok.sum()), inainte_pb=round(i, 1), t_inainte=t_zile(x[ok], E.zi[ok]), dupa_pb=round(d, 1), cota_deja_facuta_pct=round(100 * i / (i + d), 1) if i > 0 and i + d > 0 else None)
        x = s * D["pub_rec"]; ok = (s != 0) & np.isfinite(x); g["publicare_receptie_pb"] = round(1e4 * x[ok].mean(), 1); mis[k] = g
    q = (E.av - E["pub"]) / 60000
    R.update(directie=dr, marime=mr, deja_miscat=mis, intarziere_min=dict(mediana=round(float(q.median()), 1), p75=round(float(q.quantile(.75)), 1), p90=round(float(q.quantile(.9)), 1)))
    return R
if __name__ == "__main__":
    out = {"live_crypto": studiu(True, "crypto"), "live_actiuni_traditionale_secundar": studiu(True, "alt")}
    try: out["arhiva_crypto_descriptiv"] = studiu(False, "crypto")
    except Exception as e: out["arhiva_crypto_descriptiv"] = repr(e)
    json.dump(out, open("/home/claude/orch/stiri/livrare/pret.json", "w"), ensure_ascii=False, indent=1, default=float)
