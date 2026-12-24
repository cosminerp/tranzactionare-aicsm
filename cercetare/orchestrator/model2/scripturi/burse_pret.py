"""Doua burse, partea 2: pretul de executie (inchiderea primei bare orare cu volum de dupa 00:00 UTC) pe fiecare bursa, volumele si finantarea OKX. Scrie lucru/burse_pret.npz"""
import sys; sys.path.insert(0, '/home/claude/orch/s_model2/cod')
from evalueaza import *
t0 = time.time(); M = Lume('v4', '2026-12-23'); T = M.T; n, N = len(T), M.N; z0 = int(np.searchsorted(T, pd.Timestamp('2026-01-01'))); zi = T[z0:]; m = len(zi)
def prima_bara(ts, c, v):
    """ts orar (ms), inchidere, volum -> (pret, are) pe zilele din `zi`: inchiderea primei bare cu volum care incepe in ziua aceea"""
    h = (ts - int((zi[0] - pd.Timestamp(0)) // pd.Timedelta(milliseconds=1))) // 3600000; p, a = np.full(m, np.nan), np.zeros(m, bool); k = (h >= 0) & (h < m * 24) & (v > 0) & np.isfinite(c) & (c > 0); d = h[k] // 24; u, i = np.unique(d, return_index=True); p[u] = c[k][i]; a[u] = True; return p, a
PK, BK, PO, BO, VO, OK, FO = (np.full((m, N), np.nan) for _ in range(7)); BK[:] = 0; BO[:] = 0
poz = {k: j for j, k in enumerate(M.kraken) if k}
for f in ('kraken_orar.csv.gz', 'kraken_scoase_orar.csv.gz'):
    X = panou(f, ['c', 'vol']); C, V = X['c'], X['vol']; q = C.index >= zi[0]; C, V = C[q], V[q]; ts = ((C.index - pd.Timestamp(0)) // pd.Timedelta(milliseconds=1)).to_numpy()
    for s in C.columns:
        if s in poz and not np.isfinite(PK[:, poz[s]]).any(): j = poz[s]; o = np.argsort(ts); PK[:, j], a = prima_bara(ts[o], C[s].to_numpy(float)[o], V[s].to_numpy(float)[o]); BK[:, j] = a
    print(f, C.shape, round(time.time() - t0, 1), flush=True)
from nucleu2 import baza_mult
idx = {}
for j, a in enumerate(M.activ):
    if np.isfinite(M.v60[-30:, j]).any(): idx.setdefault(a.split('#')[0].split('~')[0], []).append(j)
print('activele cu mai multe serii vii', [k for k, v in idx.items() if len(v) > 1][:10]); z = np.load(L + 'aux_v4.npz'); lips, rau = [], []
C0 = panou('binance_perp_zilnic.csv.gz', ['c', 'vol_usd']); S0 = spot_zilnic(['c'])['c']
def pret_binance(j):
    a = M.activ[j].split('#')[0].split('~')[0]; o = None
    for df in ((C0['c'].where(C0['vol_usd'] > 0)), S0):
        for s in df.columns:
            b, k = baza_mult(s)
            if b == a: x = df[s].reindex(zi) / k; o = x if o is None else o.fillna(x)
    return o
for x in json.load(open(D + 'okx/instrumente.json')):
    if x['instCategory'] != '1': continue
    b = x['ctValCcy'].upper(); js = idx.get(b, [])
    if not js: lips.append(b); continue
    j = js[-1]; h = pd.read_csv(D + f"okx/{x['instFamily'].split('-')[0]}_ora.csv.gz").sort_values('ts'); d = pd.read_csv(D + f"okx/{x['instFamily'].split('-')[0]}_zi.csv.gz").sort_values('ts'); f = pd.read_csv(D + f"okx/{x['instFamily'].split('-')[0]}_fin.csv.gz").sort_values('ts')
    p, a = prima_bara(h.ts.to_numpy(), h.inchidere.to_numpy(float), h.usd.to_numpy(float)); d.index = pd.to_datetime(d.ts, unit='ms'); d = d.reindex(zi); pb = pret_binance(j)
    if pb is not None:
        r = np.log(d.inchidere / pb).dropna(); med = r.median() if len(r) else np.nan
        if not abs(med) < .03: rau.append((b, round(float(med), 3), len(r))); continue
    PO[:, j], BO[:, j] = p, a; VO[:, j] = d.usd.to_numpy(float); OK[:, j] = d.inchidere.notna().to_numpy(float)
    if len(f): g = f.assign(zi=(pd.to_datetime(f.ts, unit='ms') - pd.Timedelta(hours=1)).dt.floor('D')).groupby('zi').realizat.sum(); FO[:, j] = g.reindex(zi).to_numpy(float)
print('OKX fara scor (nu exista pe Binance)', lips, '| pret nepotrivit', rau, '| luate', int(np.isfinite(PO).any(0).sum()), round(time.time() - t0, 1))
np.savez(L + 'burse_pret.npz', zi=zi.values.astype('datetime64[D]'), PK=PK, BK=BK, PO=PO, BO=BO, VO=VO, OK=OK, FO=FO, z0=z0)
