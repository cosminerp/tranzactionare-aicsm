"""Grila de 5 minute: cotațiile fotografiate (bid/ask) + marcajul la minut. Implicit numai DEV; TESTUL se dă cu test=True."""
from perechi import *
import glob
SPREAD_MAX = 100.0      # pb: peste atât cotația nu e piață (adăugat după ce DEV a arătat cotații absurde la GLDX și US100)
def _cale(s, fel):
    for d in (G, FO):
        f = d + f'{PF(s)}_{fel}.csv.gz'
        if os.path.exists(f): return f
    return None
_MC = {}
def cotatii(s, a, b):
    """Cotațiile (ts minut, bid, ask) din toate fișierele, între a și b."""
    if s not in _MC:
        o = [pd.read_csv(f)[['ts', 'bid', 'ask']] for f in (_cale(s, 'minut_dev'), _cale(s, 'minut')) if f]
        if not o: return None
        x = pd.concat(o).dropna().drop_duplicates('ts').sort_values('ts'); x['ts'] = np.where(x.ts > 1e11, x.ts // 1000, x.ts).astype('int64'); _MC[s] = x[(x.bid > 0) & (x.ask >= x.bid)].set_index('ts')
    x = _MC[s]; q = lambda z: int((z - pd.Timestamp(0)).total_seconds()); return x[(x.index >= q(a)) & (x.index < q(b))]
_MK = {}
def marcaj(s, a, b, fel='mark_1m'):
    if (s, fel) not in _MK:
        f = _cale(s, fel)
        if not f: return None
        x = pd.read_csv(f); x['ts'] = np.where(x.ts > 1e11, x.ts // 1000, x.ts).astype('int64'); _MK[s, fel] = x.drop_duplicates('ts').set_index('ts').sort_index()['c'].astype(float)
    x = _MK[s, fel]; q = lambda z: int((z - pd.Timestamp(0)).total_seconds()); return x[(x.index >= q(a)) & (x.index < q(b))]
def faza(S, a, b):
    """Minutele la care se reînnoiesc cotațiile: pe fiecare oră, restul la 5 cu cele mai multe schimbări, din toate simbolurile date."""
    ch = {}
    for s in S:
        x = cotatii(s, a, b)
        if x is None or len(x) < 10: continue
        c = np.array((x.bid.diff() != 0) | (x.ask.diff() != 0)); c[0] = False; ts = x.index.to_numpy()[c]
        for h, r, n in pd.DataFrame({'h': ts // 3600, 'r': (ts // 60) % 5}).value_counts().reset_index().itertuples(index=False): ch.setdefault(h, np.zeros(5))[r] += n
    H = np.arange(int((a - pd.Timestamp(0)).total_seconds()) // 3600, int((b - pd.Timestamp(0)).total_seconds()) // 3600); g = []; ult = 0
    for h in H:
        if h in ch and ch[h].sum() >= 3: ult = int(np.argmax(ch[h]))
        g += [h * 3600 + 60 * (ult + 5 * k) for k in range(12)]
    return np.array(g, 'int64')
def grila(S, a, b, faza_cu=None, foloseste_marcaj=True):
    """t = clipa în care totul e cunoscut (sfârșitul minutului fotografiei), P = prețul semnalului, B = (bid, ask), sursa semnalului pe simbol."""
    T = faza(sorted(set(S) | set(faza_cu or [])), a, b); P, B, sursa = {}, {}, {}
    for s in S:
        x = cotatii(s, a, b); x = x.reindex(T) if x is not None else pd.DataFrame(index=T, columns=['bid', 'ask'], dtype=float); bi, as_ = x.bid.to_numpy(float), x.ask.to_numpy(float); rau = ~((as_ - bi) / ((as_ + bi) / 2) <= SPREAD_MAX / 1e4); bi, as_ = np.where(rau, np.nan, bi), np.where(rau, np.nan, as_); B[s] = (bi, as_); mij = (B[s][0] + B[s][1]) / 2; m = marcaj(s, a, b) if foloseste_marcaj else None
        if m is not None: y = m.reindex(T).to_numpy(float); P[s] = np.where(np.isfinite(mij), y, np.nan); sursa[s] = 'marcaj'
        else: P[s] = mij; sursa[s] = 'mijloc'
    return T + 60, P, B, sursa
