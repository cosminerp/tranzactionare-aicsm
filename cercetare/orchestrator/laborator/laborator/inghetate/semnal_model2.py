"""MODEL2: clasamentul zilnic al perpetuelor Kraken, neutru fata de piata. Functii pure: date brute -> trasaturi -> antrenare -> ponderi tinta.
Folosire:  w = tinte(date, zi, detinut=None, model=None)            -> {PF_simbol: pondere}
           w, stare = calculeaza(date, zi, detinut, model)          -> si starea: expunere, beta, scoruri, modelul lunii (de salvat cu salveaza_model)
  date   = {'spot': {o,h,l,c,vol_usd}, 'perp': {o,h,l,c,vol_usd,cumparari_usd}, 'kraken': {o,h,l,c,vol}, 'prima': {o,h,l,c}, 'fin_binance': suma platilor pe zi, 'extra': {'fng': Series, 'stab30': Series}, 'spread': DataFrame zi x PF_ (pb)}
           toate DataFrame zi (UTC) x simbol, din 2017; tot ce e dupa `zi` se taie inainte de orice calcul
  zi     = ultima zi UTC incheiata; ponderile se executa de la deschiderea zilei urmatoare
  detinut= {PF_simbol: ponderea de acum a sursei, fractie din capital, la preturile de acum}: se muta numai ce iese din banda de cost, ca in studiu.
           None = tinta intreaga, fara banda (cine cheama asa trebuie sa aiba banda lui, altfel rotatia creste de circa 3 ori)
  model  = ce intoarce antreneaza(); daca lipseste sau e din alta luna, se antreneaza acum (circa un minut, un singur fir)
Suma |ponderilor| e aproape 1; suma ponderilor, beta la BTC, la ETH, la media pietei si la factorul comun al monedelor sunt aproape 0. Se muta numai pietele care ies din banda de cost. Se executa in prima ora dupa miezul noptii UTC (o zi intarziere pierde aproape tot castigul pe Kraken).
Merge cu numpy, pandas si lightgbm (fara sklearn), pe Windows si Linux; nu citeste si nu scrie nimic singur, in afara de salveaza_model / citeste_model.
Regula inghetata: vezi protocol.json. ARB = LightGBM pe 7 zile; LIN = model liniar care cauta castig stabil; scorul = media lor."""
import numpy as np, pandas as pd
STABILE = set("USDT USDC BUSD TUSD USDP DAI FDUSD USDS UST USTC EUR GBP AUD TRY BRL RUB PAX SUSD USDSB USD1 XUSD BFUSD USDE RLUSD AEUR EURI PYUSD USDG USDD USDQ USDR EURT EURC EURQ EURR EUROP FRAX GUSD CHF JPY CAD ZAR UAH NGN IDRT BIDR BVND VAI".split())
FARA = STABILE | set("PAXG XAUT XAU XAG XCU XPT XPD XALLOY WTIOIL BRENTOIL NATGAS OIL BTCDOM DEFI ALL MOONSHOTX OURAX".split())   # nu sunt monede: stabile, metale, energie, indici, actiuni pre-IPO
_ACT = set("AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPC NFLX AMD PLTR AVGO TQQQ SLV IWM VTI TBLL OPENAI ANT".split())
_TRAD = set("AAPL NVDA TSLA GOOGL AMZN META MSFT SPY QQQ GLD MSTR COIN HOOD CRCL SPCX NFLX AMD PLTR AVGO MU SNDK SKHY SAMSUNG NBIS SOXL SOXS EWY EWZ EWJ EWT INTC ORCL US100 US500 US30 DE40 JP225 EUR GBP JPY CHF AUD CAD ANTX OPENAIX SPCXX KORU TSM ARM ASML BABA MRVL SMCI RKLB CRWV IREN LITE HYUNDAI DRAM USO SLV".split())
INGHETAT = pd.Timestamp('2026-12-23')                                            # o piata Kraken noua, fara pereche pe Binance, poate fi actiune tokenizata: nu intra
def kraken_moneda(m): return m not in FARA | _TRAD and not (m.endswith('X') and m[:-1] in _ACT)
_PREF = (('1000000', 1e6), ('10000', 1e4), ('1000', 1e3), ('1M', 1e6))
def baza_mult(s):
    """'1000SHIBUSDT' -> ('SHIB', 1000); 'PF_XBTUSD' -> ('BTC', 1)"""
    s = s.upper()
    if s.startswith('PF_'): s = {'XBT': 'BTC', 'XDG': 'DOGE'}.get(s[3:-3], s[3:-3])
    elif s.endswith('USDT'): s = s[:-4]
    for p, v in _PREF:
        if s.startswith(p) and len(s) > len(p) + 1: return s[len(p):], v
    return s, 1.
def _levier(s): return any(s.endswith(x) for x in ('UPUSDT', 'DOWNUSDT', 'BULLUSDT', 'BEARUSDT')) and s not in ('JUPUSDT', 'SUPUSDT', 'SYRUPUSDT')

def panou_comun(date, minim_vol=5e5):
    """O moneda = o coloana. Perpetuul Binance cand exista (numai zile cu volum > 0), altfel spotul, altfel Kraken. Gol > 1 zi sau nepotrivire spot/perpetuu > 3% = activ separat.
    date: {'spot': {o,h,l,c,vol_usd}, 'perp': {o,h,l,c,vol_usd,cumparari_usd}, 'kraken': {o,h,l,c,vol}, optional 'prima': {o,h,l,c}, 'fin_binance': DataFrame suma pe zi, 'fin_kraken': idem, 'oi','ls',...}"""
    S, B, K = date['spot'], date['perp'], date['kraken']
    t0 = min(x['c'].index[0] for x in (S, B, K)); t1 = max(x['c'].index[-1] for x in (S, B, K)); T = pd.date_range(t0, t1, freq='D'); n = len(T)
    def ia(P, camp): x = P[camp]; return x.reindex(T).to_numpy(np.float64), {c: i for i, c in enumerate(x.columns)}
    so, sc_ = ia(S, 'o'); sh = ia(S, 'h')[0]; sl = ia(S, 'l')[0]; scl = ia(S, 'c')[0]; sv = ia(S, 'vol_usd')[0]
    bo, bc_ = ia(B, 'o'); bh = ia(B, 'h')[0]; bl = ia(B, 'l')[0]; bcl = ia(B, 'c')[0]; bv = ia(B, 'vol_usd')[0]; bb = ia(B, 'cumparari_usd')[0]
    ko, kc_ = ia(K, 'o'); kh = ia(K, 'h')[0]; kl = ia(K, 'l')[0]; kcl = ia(K, 'c')[0]; kv = ia(K, 'vol')[0]
    gr = {}
    for et, D in (('s', sc_), ('p', bc_), ('k', kc_)):
        for s, i in D.items():
            if et == 's' and _levier(s): continue
            m, f = baza_mult(s)
            if m in FARA or (et == 'k' and not kraken_moneda(m)): continue
            gr.setdefault(m, {}).setdefault(et, []).append((i, f, s))
    cols, out = [], []
    nan = np.full(n, np.nan)
    def adauga(nume, o, h, l, c, vs, vp, by, ip, ps, k):
        ok = np.isfinite(c) & (c > 0); z = np.flatnonzero(ok)
        if len(z) < 30: return
        rup = np.flatnonzero(np.diff(z) > 1); cap = np.r_[0, rup + 1, len(z)]
        for q in range(len(cap) - 1):
            a, b = z[cap[q]], z[cap[q + 1] - 1]
            if b - a < 30: continue
            m = np.zeros(n, bool); m[a:b + 1] = True; cols.append(nume + ('#%d' % q if q else '')); out.append([np.where(m, x, np.nan) for x in (o, h, l, c, vs, vp, by)] + [ps if ps is not None else '', k, a, b])
    for m, g in sorted(gr.items()):
        s = g.get('s', [None])[0]; ps = g.get('p', []); k = g.get('k', [None])[0]
        if s is not None: so1, sh1, sl1, sc1, sv1 = so[:, s[0]] / s[1], sh[:, s[0]] / s[1], sl[:, s[0]] / s[1], scl[:, s[0]] / s[1], sv[:, s[0]]
        folosit = False
        for j, (i, f, nm) in enumerate(ps):
            va = bv[:, i] > 0; o, h, l, c = (np.where(va, x[:, i] / f, np.nan) for x in (bo, bh, bl, bcl)); vp = np.where(va, bv[:, i], np.nan); by = np.where(va, bb[:, i], np.nan)
            if s is not None and not folosit:
                am = va & np.isfinite(sc1); r = np.abs(np.log(c[am] / sc1[am])) if am.any() else np.array([])
                if len(r) and np.median(r) <= .03:
                    folosit = True; g_ = lambda x, y: np.where(va, x, y)
                    adauga(m, g_(o, so1), g_(h, sh1), g_(l, sl1), g_(c, sc1), sv1, vp, by, i, nm, k); continue
            adauga(m if j == 0 else m + '~%d' % j, o, h, l, c, nan, vp, by, i, nm, k)
        if s is not None and not folosit: adauga(m if not ps else m + '~s', so1, sh1, sl1, sc1, sv1, nan, nan, None, None, k)
        if s is None and not ps and k is not None:
            i, f, nm = k; z = np.flatnonzero(np.isfinite(kcl[:, i]))
            if len(z) and T[z[0]] <= INGHETAT: adauga(m, ko[:, i] / f, kh[:, i] / f, kl[:, i] / f, kcl[:, i] / f, kv[:, i] * kcl[:, i], nan, nan, None, None, k)
    P = {q: np.stack([x[j] for x in out], 1) for j, q in enumerate(('o', 'h', 'l', 'c', 'vs', 'vp', 'by'))}
    # Kraken: fiecare piata merge la activul cu care se potriveste la pret
    N = len(cols)
    for q in ('ko', 'kc', 'kv'): P[q] = np.full((n, N), np.nan)
    ks = np.array([''] * N, dtype=object)
    for j, x in enumerate(out):
        k = x[8]
        if k is None: continue
        i, f, nm = k; a = np.isfinite(kcl[:, i]) & np.isfinite(P['c'][:, j]) & (kcl[:, i] > 0)
        if a.sum() < 5: continue
        lr = np.log(kcl[a, i] / P['c'][a, j]); med = np.median(lr); f2 = 10. ** np.round(med / np.log(10))          # unitati de cotare diferite (1000x)
        if abs(med - np.log(f2)) > .03: continue
        w = np.zeros(n, bool); z = np.flatnonzero(a); w[z[0]:z[-1] + 1] = True
        P['ko'][:, j] = np.where(w, ko[:, i], np.nan); P['kc'][:, j] = np.where(w, kcl[:, i], np.nan); P['kv'][:, j] = np.where(w, kv[:, i] * kcl[:, i], np.nan); ks[j] = nm
    P['T'] = T; P['nume'] = np.array(cols, dtype=object); P['kraken'] = ks; P['perp'] = np.array([x[7] for x in out], dtype=object)
    # actiuni tokenizate pe spot (nume + 'B', numai spot, aparute din vara 2025): afara
    pr = np.array([x[9] for x in out]); act = np.array([c.split('#')[0].endswith('B') and P['perp'][i] == '' and ks[i] == '' and T[pr[i]] >= pd.Timestamp('2025-06-01') for i, c in enumerate(cols)])
    vt = np.nan_to_num(P['vs']) + np.nan_to_num(P['vp']); mare = np.zeros(N, bool)
    for j in range(N):
        x = vt[np.isfinite(P['c'][:, j]), j]; mare[j] = pd.Series(x).rolling(30, min_periods=20).median().max() >= minim_vol
    tin = (mare | (ks != '')) & ~act
    for q in ('o', 'h', 'l', 'c', 'vs', 'vp', 'by', 'ko', 'kc', 'kv'): P[q] = P[q][:, tin]
    for q in ('nume', 'kraken', 'perp'): P[q] = P[q][tin]
    P['scoase_actiuni'] = [c for c, a in zip(cols, act) if a]
    for q in ('o', 'h', 'l', 'c', 'vs', 'vp', 'by', 'ko', 'kc', 'kv'): P[q] = P[q].astype(np.float32)
    # serii pe simbol de perpetuu Binance
    idx = {c: i for i, c in enumerate(P['perp']) if c}
    def aseaza(df, dupa=idx):
        m = np.full((n, len(P['nume'])), np.nan, np.float32); d = df.reindex(T)
        for c in d.columns:
            if c in dupa: m[:, dupa[c]] = d[c].to_numpy(np.float64)
        return m
    if 'prima' in date:
        q = date['prima']; pm = (q['o'] + q['h'] + q['l'] + q['c']) / 4; P['prima'] = np.where(np.isfinite(P['vp']), aseaza(pm), np.nan)
    if 'fin_binance' in date: P['fb'] = np.where(np.isfinite(P['vp']), aseaza(date['fin_binance']), np.nan)
    if 'fin_kraken' in date: P['fk'] = aseaza(date['fin_kraken'], {c: i for i, c in enumerate(P['kraken']) if c})
    return P

def _df(x): return pd.DataFrame(np.asarray(x, np.float64))
def randamente(P):
    """R[t] = randamentul simplu de la deschiderea zilei t la deschiderea t+1 (ultima zi a unui activ: pana la inchidere). RK = la fel, pe preturile Kraken."""
    o, c = P['o'].astype(float), P['c'].astype(float); n = len(o); on = np.vstack([o[1:], np.full((1, o.shape[1]), np.nan)]); fin = np.where(np.isfinite(on), on, c)
    R = np.where(np.isfinite(o), fin / o - 1, np.nan); k = P['ko'].astype(float); kn = np.vstack([k[1:], np.full((1, k.shape[1]), np.nan)]); kf = np.where(np.isfinite(kn), kn, P['kc'])
    with np.errstate(all='ignore'): RK = np.where(np.isfinite(k) & (k > 0), kf / k - 1, np.nan)
    return R, RK

@np.errstate(all='ignore')
def trasaturi(P, extra=None):
    """Intoarce (lista de nume, dict grup -> nume, matrice de ranguri pe randuri eligibile, context, auxiliare). Rangul e in (-0,5; 0,5) intre activele eligibile ale zilei."""
    T = P['T']; n, N = P['c'].shape; c, h, l = _df(P['c']), _df(P['h']), _df(P['l']); vs, vp, by = _df(P['vs']), _df(P['vp']), _df(P['by']); lc = np.log(c); r = lc.diff()
    vt = vs.fillna(0) + vp.fillna(0); vt = vt.where(c.notna()); rol = lambda x, w, m: x.rolling(w, min_periods=m)
    v7, v30, v60 = rol(r, 7, 5).std(), rol(r, 30, 20).std(), rol(r, 60, 45).std(); volm = rol(vt, 30, 20).median(); varsta = c.notna().cumsum().where(c.notna())
    el = (varsta >= 60) & (volm >= 1e6) & (v60 >= .01) & c.notna(); E = el.to_numpy()
    b = list(P['nume']).index('BTC'); e_ = list(P['nume']).index('ETH')
    rm = r.where(el.shift(1, fill_value=False)); piata = rm.clip(-1, 1).mean(axis=1)                       # media egala a pietelor eligibile
    rb, re = r[b], r[e_]
    def cov(x, y, w, m):
        ok = x.notna() & np.isfinite(y.to_numpy())[:, None]; X = x.where(ok); Y = pd.DataFrame(np.where(ok, y.to_numpy()[:, None], np.nan)); mx, my = rol(X, w, m).mean(), rol(Y, w, m).mean()
        return rol(X * Y, w, m).mean() - mx * my, rol(Y * Y, w, m).mean() - my * my
    W, M = 90, 45; g = (rb.rolling(W, min_periods=M).cov(re) / rb.rolling(W, min_periods=M).var()).fillna(1.); eo = re - g * rb
    def bet(y):
        a, v = cov(r, y, W, M); q = (a / v).where(el); return q.mul(2 / 3).add(q.mean(axis=1) / 3, axis=0)
    b1, b2, bm = bet(rb), bet(eo), bet(piata)
    ep = r - b1.mul(rb, axis=0) - b2.mul(eo.fillna(0), axis=0); iv = rol(ep, 60, 45).std()
    XL, nume, G = [], [], {}; rows = np.flatnonzero(E.ravel()); nz = el.sum(axis=1).to_numpy()[:, None]
    def pune(gr, nm, x):                                # rangul din ziua respectiva, pastrat numai pe randurile eligibile (economie de memorie)
        x = x.where(np.isfinite(x) & el).rank(axis=1, pct=True).to_numpy(np.float32).ravel()[rows]; XL.append(x); nume.append(nm); G.setdefault(gr, []).append(nm)
    for k in (1, 3, 7, 14, 30, 90): pune('G0', f'r{k}', lc.diff(k) / (v60 * np.sqrt(k)))
    pune('G0', 'rb7', lc.diff(7)); pune('G0', 'rb30', lc.diff(30)); pune('G0', 'vol7', v7); pune('G0', 'vol30', v30); pune('G0', 'vol60', v60); pune('G0', 'volr', v7 / v30)
    dd = c.diff(); up = dd.clip(lower=0).ewm(alpha=1/14, adjust=False).mean(); dn = (-dd.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean(); pune('G0', 'rsi14', up / (up + dn))
    for k in (20, 50, 200): pune('G0', f'ema{k}', (c / c.ewm(span=k, adjust=False, min_periods=min(k // 2, 60)).mean() - 1) / v60)
    pc = c.shift(); tr = np.maximum(np.maximum(h - l, (h - pc).abs()), (l - pc).abs()); pune('G0', 'atr', rol(tr, 14, 7).mean() / c)
    for k in (20, 100): lo, hi = rol(l, k, k // 2).min(), rol(h, k, k // 2).max(); pune('G0', f'poz{k}', (c - lo) / (hi - lo).replace(0, np.nan))
    lv = np.log(vt.clip(lower=1)); pune('G0', 'volz', (lv - rol(lv, 30, 20).mean()) / rol(lv, 30, 20).std().replace(0, np.nan)); pune('G0', 'rangvol', volm)
    pune('G0', 'amihud', np.log(rol(r.abs() / vt.replace(0, np.nan), 30, 20).mean())); pune('G0', 'max30', rol(r, 30, 20).max()); pune('G0', 'varsta', varsta)
    del dd, up, dn, tr, pc, lo, hi, lv, l, c, v7, v30
    # G1 flux agresiv
    im = 2 * by / vp - 1
    def imb(k, m): return 2 * rol(by, k, m).sum() / rol(vp, k, m).sum() - 1
    i3, i7 = imb(3, 3), imb(7, 5); pune('G1_flux', 'im1', im); pune('G1_flux', 'im3', i3); pune('G1_flux', 'im7', i7); pune('G1_flux', 'im30', imb(30, 20)); pune('G1_flux', 'imz', (i3 - rol(im, 60, 30).mean()) / rol(im, 60, 30).std())
    pune('G1_flux', 'imdiv', i7.where(el).rank(axis=1, pct=True) - lc.diff(7).where(el).rank(axis=1, pct=True))
    for k in (14, 60): pune('G1_flux', f'im{k}', imb(k, k * 2 // 3))
    mi, mr = rol(im, 60, 30).mean(), rol(r, 60, 30).mean(); lamb = (rol(im * r.where(im.notna()), 60, 30).mean() - mi * mr) / rol(im, 60, 30).var().replace(0, np.nan); expl = lamb.shift() * (im - mi.shift()); nex = r - expl     # impactul e estimat pana ieri
    for k in (3, 7, 14): pune('G1_flux', f'fu{k}', rol(nex, k, k * 2 // 3).sum() / (v60 * np.sqrt(k)))
    for k in (7, 30): pune('G1_flux', f'fx{k}', rol(expl, k, k * 2 // 3).sum() / (v60 * np.sqrt(k)))
    del mi, mr, lamb, expl, nex, im, i3, i7
    # G2 perpetuu
    pune('G2_perpetuu', 'pvarsta', vp.notna().cumsum().where(vp.notna())); ps = np.log(rol(vp, 7, 5).sum() / rol(vs, 7, 5).sum().replace(0, np.nan)); pune('G2_perpetuu', 'ps7', ps)
    pune('G2_perpetuu', 'psd', ps - np.log(rol(vp, 60, 30).sum() / rol(vs, 60, 30).sum().replace(0, np.nan))); pune('G2_perpetuu', 'v7_60', np.log(rol(vt, 7, 5).mean() / rol(vt, 60, 30).mean()))
    del vp, by, ps
    # G3 prima si finantare
    if 'prima' in P:
        p = _df(P['prima']); p7, p30 = rol(p, 7, 5).mean(), rol(p, 30, 15).mean()
        for a_, x in (('pr1', p), ('pr7', p7), ('pr30', p30), ('prd', p7 - p30)): pune('G3_prima', a_, x.round(7))                 # rotunjit: valorile egale raman egale la rang
        pr_med = p7.where(el).median(axis=1); del p, p7, p30, x
    if 'fb' in P:
        f = _df(P['fb']); f7, f30 = rol(f, 7, 5).mean(), rol(f, 30, 15).mean()
        for a_, x in (('fn1', f), ('fn7', f7), ('fn30', f30), ('fnd', f7 - f30)): pune('G3_prima', a_, x.round(7))
        del f, f7, f30, x
    # G5 risc
    pune('G5_risc', 'beta', b1); pune('G5_risc', 'betam', bm); pune('G5_risc', 'ivol', iv)
    for k in (7, 30, 90): pune('G5_risc', f'rz{k}', rol(ep, k, int(k * .7)).sum() / (iv * np.sqrt(k)))
    pune('G5_risc', 'skew60', rol(r, 60, 45).skew()); mx = np.full((n, N), np.nan); rv = r.to_numpy()
    for t in range(29, n):
        w = rv[t - 29:t + 1]; ok = np.isfinite(w).sum(0) >= 20
        if ok.any(): z = np.where(np.isfinite(w[:, ok]), w[:, ok], -9); mx[t, ok] = np.partition(z, 25, axis=0)[25:].mean(0)
    pune('G5_risc', 'max5', _df(mx)); pune('G5_risc', 'min30', rol(r, 30, 20).min()); pune('G5_risc', 'dmax180', lc - np.log(rol(h, 180, 60).max())); pune('G5_risc', 'r180', lc.diff(180) / (v60 * 180 ** .5))
    pune('G5_risc', 'ac30', (rol(r * r.shift(), 30, 20).mean() - rol(r, 30, 20).mean() ** 2) / rol(r, 30, 20).var())
    del mx, rv, h, ep
    # G6 context (o valoare pe zi)
    C = {}; cb = lc[b]; m7 = lc.diff(7).where(el).median(axis=1); m30 = lc.diff(30).where(el).median(axis=1)
    C['piata7'], C['piata30'], C['disp7'] = m7, m30, lc.diff(7).where(el).std(axis=1); C['btc30'], C['btc90'] = cb.diff(30), cb.diff(90); vb = rb.rolling(30, min_periods=20).std(); C['vpiata'] = vb.rolling(365, min_periods=90).rank(pct=True); C['dom30'] = cb.diff(30) - m30
    if 'prima' in P: C['pr_med'] = pr_med
    for k, s in (extra or {}).items(): C[k] = pd.Series(s).reindex(T).ffill(limit=7).reset_index(drop=True)
    C = pd.DataFrame({k: np.asarray(v, float) for k, v in C.items()})
    CZ = np.tanh((C - C.rolling(365, min_periods=120).mean()) / C.rolling(365, min_periods=120).std().replace(0, np.nan) / 1.5).fillna(0.)
    X = np.stack(XL, 1); XL.clear(); X -= .5 + (.5 / nz[rows // N]).astype(np.float32)
    A = {'E': E, 'v60': v60.to_numpy(np.float32), 'volm': volm.to_numpy(np.float32), 'volm_s': rol(vs, 30, 20).median().to_numpy(np.float32), 'b1': b1.to_numpy(np.float32), 'b2': b2.to_numpy(np.float32), 'bm': bm.to_numpy(np.float32), 'gama': g.to_numpy(np.float32), 'ivol': iv.to_numpy(np.float32), 'r30': lc.diff(30).to_numpy(np.float32),
         'kvm': rol(_df(P['kv']), 30, 20).median().to_numpy(np.float32), 'kviu': rol((_df(P['kv']) > 0).astype(float).where(_df(P['kc']).notna()), 30, 1).sum().to_numpy(np.float32), 'kvarsta': _df(P['kc']).notna().cumsum().where(_df(P['kc']).notna()).to_numpy(np.float32)}
    return nume, G, X, rows, C, CZ, A

def E_ok(A): return A['E'] & (A['v60'] > 0)
def tinta(P, A, R, H, fin=True, taie=3.):
    """Suma randamentelor zilnice simple pe zilele d+1..d+H, fara partea BTC / ETH si fara finantarea platita de LONG, minus media pietelor eligibile, / (vol60 x radical(H)), taiata la +-3."""
    n, N = R.shape; b = list(P['nume']).index('BTC'); e = list(P['nume']).index('ETH'); r0 = np.nan_to_num(R).clip(-1, 3); rb = r0[:, b]; g = np.nan_to_num(A['gama'], nan=1.)
    f = np.nan_to_num(P['fb']) if fin and 'fb' in P else np.zeros_like(r0)
    def fwd(x): cs = np.cumsum(np.vstack([np.zeros((1,) + x.shape[1:]), x]), 0); o = np.full(x.shape, np.nan); o[:n - H - 1 + 0] = cs[H + 1:n] - cs[1:n - H]; return o      # randul d: suma x[d+1..d+H]
    y = fwd(r0 - f); yb = fwd(rb[:, None])[:, 0]; ye = fwd(r0[:, e][:, None])[:, 0]
    y = y - A['b1'] * yb[:, None] - A['b2'] * (ye - g * yb)[:, None]; are = np.vstack([np.isfinite(R[1:]), np.zeros((1, N), bool)]); y = np.where(A['E'] & are, y, np.nan)
    k = np.isfinite(y); y = (y - np.where(k, y, 0).sum(1, keepdims=True) / np.maximum(k.sum(1, keepdims=True), 1)) / (np.where(E_ok(A), A['v60'], np.nan) * np.sqrt(H))
    return np.clip(y, -taie, taie).astype(np.float32)

# ---------- invatarea, mergand inainte ----------
INTER = ('r7', 'r30', 'vol60', 'beta', 'pr7', 'im7')                          # semnalele inmultite cu starea pietei (modelul liniar)
def greutati(rows, N, rangvol):
    """0,25 + 0,75 x rangul lichiditatii; suma pe zi = radical(numarul de piete)"""
    zi = rows // N; w = .25 + .75 * (np.nan_to_num(rangvol) + .5); s = np.bincount(zi, w); k = np.bincount(zi); return (w * np.sqrt(k[zi]) / s[zi]).astype(np.float32)
def luni(T, de_la='2020-01-01', pana=None):
    """prima zi a fiecarei luni (index in T) + capatul"""
    z = [i for i, d in enumerate(T) if d.day == 1 and d >= pd.Timestamp(de_la) and (pana is None or d <= pd.Timestamp(pana))]; f = len(T) if pana is None else int(np.searchsorted(T, pd.Timestamp(pana), side='right')); return z + [f]
def alege_coloane(nume, G, grupuri, Cn):
    j = [i for i, k in enumerate(nume) if any(k in G.get(g, []) for g in grupuri)]; cx = [i for i, k in enumerate(Cn) if ('G6_context' in grupuri) or k in ('piata7', 'piata30', 'disp7')]
    if 'G3_prima' not in grupuri: cx = [i for i in cx if Cn[i] != 'pr_med']
    return j, cx
def matrice_lin(X, zi, nume, CZ, j, cx):
    A = np.nan_to_num(X[:, j]); it = [A]
    for k in INTER:
        if k in nume and nume.index(k) in j: it.append(np.nan_to_num(X[:, nume.index(k)])[:, None] * CZ[zi][:, cx])
    return np.concatenate(it, 1).astype(np.float32)
def scor_lin(M, y, w, zi, capete, pauza, lam=.3):
    """Ridge cu sume care se aduna luna de luna; pentru luna [t0,t1) invata numai din zilele <= t0 - pauza."""
    F = M.shape[1]; S2, Sy, sw = np.zeros((F, F)), np.zeros(F), 0.; out = np.full(len(M), np.nan, np.float32); ok = np.isfinite(y); a = 0; co = None
    for t0, t1 in zip(capete[:-1], capete[1:]):
        b = int(np.searchsorted(zi, t0 - pauza, side='right')); m = slice(a, b); k = ok[m]
        if b > a: Q = M[m][k].astype(np.float64); W = w[m][k].astype(np.float64); S2 += (Q * W[:, None]).T @ Q; Sy += (Q * W[:, None]).T @ y[m][k]; sw += W.sum(); a = b
        d = np.sqrt(np.maximum(np.diag(S2) / sw, 1e-12)); co = np.linalg.solve(S2 / sw / np.outer(d, d) + lam * np.eye(F), Sy / sw / d) / d; p = slice(int(np.searchsorted(zi, t0)), int(np.searchsorted(zi, t1))); out[p] = M[p] @ co
    return out, co
PAR_ARB = {'num_leaves': 15, 'learning_rate': .03, 'min_data_in_leaf': 500, 'bagging_fraction': .7, 'bagging_freq': 1, 'feature_fraction': .5, 'lambda_l2': 5., 'max_bin': 63, 'verbose': -1, 'deterministic': True, 'force_row_wise': True, 'objective': 'regression'}
def invata_arb(M, y, w, zi, t0, pauza, seminte=(1, 2), fire=2):
    """LightGBM pentru luna care incepe in t0: numai randuri cu ziua <= t0 - pauza, zile alternate."""
    import lightgbm as lgb
    b = int(np.searchsorted(zi, t0 - pauza, side='right')); k = np.flatnonzero(np.isfinite(y[:b]) & (zi[:b] % 2 == 0)); D_ = lgb.Dataset(M[k], y[k], weight=w[k], params={'max_bin': 63, 'verbose': -1}, free_raw_data=False)
    return [lgb.train({**PAR_ARB, 'num_threads': fire, 'seed': sd}, D_, 300) for sd in seminte], len(k)
def scor_arb(M, y, w, zi, capete, pauza, seminte=(1, 2), fire=2, vorbeste=None):
    import time
    out = np.full(len(M), np.nan, np.float32)
    for t0, t1 in zip(capete[:-1], capete[1:]):
        t = time.time(); g, k = invata_arb(M, y, w, zi, t0, pauza, seminte, fire); p = slice(int(np.searchsorted(zi, t0)), int(np.searchsorted(zi, t1))); out[p] = np.mean([m.predict(M[p], num_threads=fire) for m in g], 0)
        if vorbeste: vorbeste(t0, k, time.time() - t)
    return out
def portofolii_trasaturi(X, rows, N, n, e, w, b1, bm, k=7, taie=4.):
    """LIN-S, pasul 1: castigul zilnic al fiecarei trasaturi = suma (rang mediat pe k zile pana ieri) x (reziduul de azi / volatilitate, fara medie si fara beta). e = rezidual_zi(...)."""
    F = X.shape[1]; Wm = np.zeros((n, N)); Wm.ravel()[rows] = w; Wl = np.vstack([np.zeros((1, N)), Wm[:-1]]); E = np.zeros((n, N)); nz = np.zeros(n)
    for t in range(1, n):
        i = np.flatnonzero((Wl[t] > 0) & np.isfinite(e[t])); nz[t] = len(i)
        if len(i) < 8: continue
        G = np.stack([np.ones(len(i)), np.nan_to_num(b1[t - 1, i], nan=1.), np.nan_to_num(bm[t - 1, i], nan=1.)], 1).astype(float); y = np.clip(e[t, i], -taie, taie); W = Wl[t, i]; y = y - G @ np.linalg.solve(G.T @ (G * W[:, None]) + 1e-9 * np.eye(3), G.T @ (W * y)); E[t, i] = W * y / W.sum()
    P = np.zeros((n, F))
    for j in range(F):
        m = np.full((n, N), np.nan, np.float32); m.ravel()[rows] = np.nan_to_num(X[:, j]); ok = np.isfinite(m); a = np.cumsum(np.where(ok, m, 0), 0, dtype=float); c = np.cumsum(ok, 0); a[k:] -= a[:-k].copy(); c[k:] -= c[:-k].copy(); m = np.where(ok, a / np.maximum(c, 1), 0); P[1:, j] = (E[1:] * m[:-1]).sum(1)
    return P, nz
def invata_lin_s(P, nz, z0, t0, sr=2.):
    """LIN-S, pasul 2: ponderile care maximizeaza castigul pe risc, micsorate puternic (Sharpe asteptat `sr` pe an, fixat dinainte). Foloseste zilele z0..t0-1."""
    q = P[z0:t0]; h = np.sqrt(nz[z0:t0]) * (nz[z0:t0] >= 8); h = h / h.sum(); mu = h @ q; S = (q - mu).T @ ((q - mu) * h[:, None]); return np.linalg.solve(S + np.trace(S) / (sr ** 2 / 365 * (t0 - z0)) * np.eye(P.shape[1]), mu)
LIN_S_DE_LA = '2018-06-01'
def scor_lin_s(X, rows, N, T, e, w, b1, bm, capete, k=7, sr=2., taie=4.):
    P, nz = portofolii_trasaturi(X, rows, N, len(T), e, w, b1, bm, k, taie); zi = rows // N; z0 = int(np.searchsorted(T, pd.Timestamp(LIN_S_DE_LA))); out = np.full(len(rows), np.nan, np.float32); B = []
    for t0, t1 in zip(capete[:-1], capete[1:]): b = invata_lin_s(P, nz, z0, t0, sr); p = slice(int(np.searchsorted(zi, t0)), int(np.searchsorted(zi, t1))); out[p] = np.nan_to_num(X[p]) @ b; B.append(b)
    return out, np.array(B), P
def rezidual_zi(R, vol, b1, b2, gama, ib, ie, f=None):
    """reziduul zilei t (fara BTC, ETH si finantare) / volatilitatea cunoscuta la t-1"""
    r = np.nan_to_num(R).clip(-1, 3); rb = r[:, ib]; g = np.nan_to_num(gama, nan=1.); q = r - (np.nan_to_num(f) if f is not None else 0); e = np.full(R.shape, np.nan)
    e[1:] = (q[1:] - np.nan_to_num(b1[:-1]) * rb[1:, None] - np.nan_to_num(b2[:-1]) * (r[1:, ie] - g[:-1] * rb[1:])[:, None]) / vol[:-1]; e[~np.isfinite(R)] = np.nan; return e

# ---------- portofoliul ----------
IC0 = .05                                              # corelatia presupusa DINAINTE (protocol), folosita numai pentru latimea benzii
def standard(s, tai=2.5):
    z = (s - s.mean()) / (s.std() + 1e-12); z = np.clip(z, -tai, tai); return z - z.mean()
def amesteca(*S):                                      # media scorurilor standardizate in zi (MIX)
    return sum(standard(s) for s in S)
def factor_rezidual(e, i, d, vol, zile=120, minim=45):
    """Primul factor comun al reziduurilor (dupa BTC, ETH si media pietelor) pe ultimele 120 de zile; incarcatura fiecarei piete in unitati de randament. e = rezidual_zi(..) taiat la +-5. Piete cu mai putin de 45 de zile: 0."""
    x = e[max(0, d - zile + 1):d + 1][:, i]; ok = np.isfinite(x).sum(0) >= minim; o = np.zeros(len(i))
    if ok.sum() < 20: return o
    x = np.nan_to_num(x[:, ok]).astype(float); x = x - x.mean(1, keepdims=True); v = np.linalg.svd(x, full_matrices=False)[2][0]; o[ok] = v * np.sqrt(ok.sum()); return o * vol[d, i]
def conditii(b1, bm, b2, inc):
    """coloanele fata de care portofoliul e neutru: dolari, beta BTC, beta pietei, beta ETH (partea independenta de BTC), factorul comun al reziduurilor"""
    return np.stack([np.ones(len(b1)), np.nan_to_num(b1, nan=1.), np.nan_to_num(bm, nan=1.), np.nan_to_num(b2), inc], 1).astype(float)
def pondere_tinta(z, vol, G, plafon=3.):
    """w = (z - G t)/vol, cu G'w = 0; |w| <= plafon/n; expunere bruta 1. Intoarce (w, k): k = cat valoreaza o unitate de z x (1/vol)."""
    n = len(z); D = 1 / vol; GD = G * D[:, None]; A = G.T @ GD; A = A + 1e-9 * np.trace(A) * np.eye(G.shape[1]); w = D * (z - G @ np.linalg.solve(A, GD.T @ z)); g = np.abs(w).sum()
    if g <= 0: return w * 0, 0.
    k = 1 / g; w = w * k; cap = plafon / n
    for _ in range(4):
        w = np.clip(w, -cap, cap); w = w - GD @ np.linalg.solve(A, G.T @ w); g = np.abs(w).sum(); w = w / g; k = k / g
    return np.clip(w, -cap * 1.05, cap * 1.05), k
S2 = .016                                              # cat se misca pe zi (varianta) un scor mediat pe 7 zile
def latime_banda(cost, vol, H): return (1.5 * cost * S2 / (vol * IC0 / np.sqrt(H))) ** (1 / 3)      # jumatate de banda, in unitati de z (legea radacinii cubice)
def netezeste(Z, k=7):
    """media pe ultimele k zile a scorului standardizat (zilele lipsa se sar)"""
    ok = np.isfinite(Z); a = np.cumsum(np.where(ok, Z, 0), 0, dtype=float); b = np.cumsum(ok, 0); a[k:] -= a[:-k].copy(); b[k:] -= b[:-k].copy(); return np.where(ok, a / np.maximum(b, 1), np.nan)
def pas(w_tinta, k, w_det, cost, vol, H):
    """Muta numai ce iese din banda, pana la marginea ei. cost = fractie pe latura."""
    b = latime_banda(cost, vol, H) * k / vol; d = w_tinta - w_det; return np.where(np.abs(d) > b, w_tinta - np.sign(d) * b, w_det)

# ---------- semnalul zilei ----------
PAUZA, ORIZONT, TOP, MINIM = 9, 7, 100, 20
def pregateste(date, zi):
    """Taie tot ce e dupa `zi`, construieste panoul si trasaturile."""
    zi = pd.Timestamp(zi); taie = lambda x: {k: v[v.index <= zi] for k, v in x.items()} if isinstance(x, dict) else x[x.index <= zi]
    d = {k: taie(v) for k, v in date.items() if k not in ('extra', 'spread')}; P = panou_comun(d); ex = {k: v[v.index <= zi] for k, v in (date.get('extra') or {}).items()}
    del d; nume, G, X, rows, C, CZ, A = trasaturi(P, ex); R, _ = randamente(P); R = R.astype(np.float32); N = len(P['nume']); P = {k: P[k] for k in ('T', 'nume', 'kraken', 'kc', 'fb') if k in P}         # restul nu mai foloseste
    return {'P': P, 'nume': nume, 'G': G, 'X': X, 'rows': rows, 'zi': rows // N, 'C': C, 'A': A, 'R': R, 'N': N, 'w': greutati(rows, N, X[:, nume.index('rangvol')])}
def matrice_arb(q):
    j, cx = alege_coloane(q['nume'], q['G'], list(q['G']) + ['G6_context'], list(q['C'].columns)); return np.concatenate([q['X'][:, j], q['C'].to_numpy(np.float32)[q['zi']][:, cx]], 1)
def antreneaza(q, luna=None, seminte=(1, 2), fire=1):
    """Modelele lunii care contine ultima zi din q (sau `luna`): invata numai din ce era cunoscut in prima zi a lunii."""
    T = q['P']['T']; luna = pd.Timestamp(luna) if luna is not None else T[-1].replace(day=1); t0 = int(np.searchsorted(T, luna)); y = tinta(q['P'], q['A'], q['R'], ORIZONT).ravel()[q['rows']]; A = q['A']; a = list(q['P']['nume'])
    f = np.flatnonzero((q['zi'] <= t0 - PAUZA) & np.isfinite(y) & (q['zi'] % 2 == 0)); g, k = invata_arb(matrice_arb({**q, 'X': q['X'][f], 'zi': q['zi'][f]}), y[f], q['w'][f], q['zi'][f], t0, PAUZA, seminte, fire); vol = np.maximum(A['v60'], .01); e = rezidual_zi(q['R'], vol, A['b1'], A['b2'], A['gama'], a.index('BTC'), a.index('ETH'), q['P'].get('fb'))
    F, nz = portofolii_trasaturi(q['X'], q['rows'], q['N'], len(T), e, q['w'], A['b1'], A['bm']); b = invata_lin_s(F, nz, int(np.searchsorted(T, pd.Timestamp(LIN_S_DE_LA))), t0); return {'luna': luna, 'arb': g, 'lin': b, 'randuri': k, 'nume': q['nume']}
def rang_descrescator(x): y = np.where(np.isfinite(x), -x, np.inf); r = (y.argsort().argsort() + 1).astype(float); r[~np.isfinite(x)] = np.nan; return r
def cost_din_spread(s): return (6 + np.clip(s, 0, 400) / 2) / 1e4                                    # 5 pb comision + jumatate de spread + 1 pb alunecare (executie imediata)
def calculeaza(date, zi, detinut=None, model=None, q=None, top=TOP):
    q = pregateste(date, zi) if q is None else q; P, A = q['P'], q['A']; T = P['T']; d = len(T) - 1
    if T[d] != pd.Timestamp(zi): raise ValueError('Lipsesc datele zilei %s' % zi)
    if model is None or pd.Timestamp(model['luna']) != T[d].replace(day=1): model = antreneaza(q)
    r = q['zi'] == d; ac = q['rows'][r] % q['N']; sA = np.full(q['N'], np.nan); sL = sA.copy(); sA[ac] = np.mean([g.predict(matrice_arb({**q, 'X': q['X'][r], 'zi': q['zi'][r]})) for g in model['arb']], 0).astype(np.float32); sL[ac] = np.nan_to_num(q['X'][r]) @ model['lin']; sL = sL.astype(np.float32)
    kr = A['E'][d] & np.isfinite(P['kc'][d]) & (A['kvarsta'][d] >= 30) & (A['kviu'][d] >= 20); rk = rang_descrescator(np.where(kr, A['kvm'][d], np.nan)); poz = {k: i for i, k in enumerate(P['kraken']) if k}
    w = np.zeros(q['N']); straine = {}
    for k, v in (detinut or {}).items():
        if k in poz: w[poz[k]] = v
        else: straine[k] = v                                                                       # piata disparuta din date: se inchide
    ux = np.nan_to_num(rk, nan=1e9) <= 1.3 * top; i = np.flatnonzero(ux & np.isfinite(sA + sL)); st = {'zi': str(T[d].date()), 'piete': int(kr.sum()), 'model': str(model['luna'].date()), 'straine': straine}
    if len(i) < 5: return {}, {**st, 'motiv': 'prea putine piete', 'model_obiect': model}
    z = np.full(q['N'], np.nan); z[i] = standard(amesteca(sA[i].astype(float), sL[i].astype(float))); u = np.flatnonzero(np.isfinite(z) & ((np.nan_to_num(rk, nan=1e9) <= top) | (w != 0)))
    if len(u) < MINIM: return {}, {**st, 'motiv': 'sub %d de piete' % MINIM, 'model_obiect': model}
    s = date.get('spread'); sp = np.full(q['N'], 11.4)
    if s is not None:
        s = s[s.index <= pd.Timestamp(zi)].iloc[-1] if len(s[s.index <= pd.Timestamp(zi)]) else pd.Series(dtype=float); v = np.array([s.get(k, np.nan) if k else np.nan for k in P['kraken']], float); sp = np.where(np.isfinite(v), v, sp)
    vol = np.maximum(A['v60'][d, u], .01).astype(float); a = list(P['nume']); e = np.clip(rezidual_zi(q['R'][-125:], np.maximum(A['v60'], .01)[-125:], A['b1'][-125:], A['b2'][-125:], A['gama'][-125:], a.index('BTC'), a.index('ETH')), -5, 5); j = np.flatnonzero(np.nan_to_num(rk, nan=1e9) <= 1.3 * top)
    inc = np.zeros(q['N']); inc[j] = factor_rezidual(e, j, len(e) - 1, np.maximum(A['v60'], .01)[-125:]); wt, k = pondere_tinta(standard(z[u]), vol, conditii(A['b1'][d, u], A['bm'][d, u], A['b2'][d, u], inc[u])); wn = wt if detinut is None else pas(wt, k, w[u], cost_din_spread(sp[u]), vol, float(ORIZONT))
    return {P['kraken'][j]: float(x) for j, x in zip(u, wn) if x != 0}, {**st, 'expunere': float(np.abs(wn).sum()), 'net': float(wn.sum()), 'beta_btc': float((wn * np.nan_to_num(A['b1'][d, u])).sum()), 'mutat': float(np.abs(wn - w[u]).sum()), 'scor': {P['kraken'][j]: round(float(z[j]), 3) for j in u}, 'model_obiect': model}
def tinte(date, zi, detinut=None, model=None): return calculeaza(date, zi, detinut, model)[0]
def salveaza_model(m, cale):
    import json, os; t = cale + '.tmp'; open(t, 'w', encoding='utf-8').write(json.dumps({'luna': str(m['luna'].date()), 'arb': [g.model_to_string() for g in m['arb']], 'lin': [float(x) for x in m['lin']], 'randuri': int(m['randuri']), 'nume': [str(x) for x in m['nume']]})); os.replace(t, cale)
def citeste_model(cale):
    import json, lightgbm as lgb; j = json.loads(open(cale, encoding='utf-8').read()); return {'luna': pd.Timestamp(j['luna']), 'arb': [lgb.Booster(model_str=x) for x in j['arb']], 'lin': np.array(j['lin']), 'randuri': j['randuri'], 'nume': j['nume']}
