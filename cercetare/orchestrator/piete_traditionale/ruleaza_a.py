"""Ruleaza A1-A4 pe perioada de alegere (pana la 31.12.2024). Seiful nu se calculeaza si nu se afiseaza aici."""
from familia_a import *
CLASA = {}
def adauga(c, l): CLASA.update({s: c for s in l.split()})
adauga('indici', '^GSPC ^NDX ^RUT ^DJI ^IXIC ^GDAXI ^N225 ^HSI ^FTSE ^FCHI ^STOXX50E ^STOXX ^AXJO ^KS11 ^BVSP ^BSESN ^NSEI ^TWII ^SSMI ^IBEX ^AEX ^GSPTSE ^MXX ^STI ^JKSE ^NZ50 ^SOX EWY EWZ EWJ EWT EWG EWU EWA EWC EWH EWS EWW EWP EWI EWQ EWL EEM EFA FXI INDA SMH SOXX XLE XLF XLK XLV XLU XLP XLI XLY XLB IWM SPY QQQ DIA VTI VGK ARKK KWEB')
adauga('metale', 'GC=F SI=F HG=F PL=F PA=F GLD SLV CPER PPLT PALL GDX')
adauga('energie', 'USO BNO UNG UGA'); adauga('agricole', 'DBA CORN WEAT SOYB CANE JO NIB DBB DBC')
adauga('valute', 'EURUSD=X GBPUSD=X CHF=X JPY=X AUDUSD=X CAD=X NZDUSD=X SEK=X NOK=X MXN=X ZAR=X BRL=X KRW=X INR=X TRY=X CNY=X SGD=X PLN=X DX-Y.NYB'); adauga('obligatiuni', 'TLT IEF SHY HYG LQD AGG TIP EMB BND ZN=F ZB=F ZF=F OBL10')
RET_TOTAL = set('^GDAXI ^BVSP'.split())                                     # indici cu dividende incluse
DUBLURI = [('^GSPC', 'SPY'), ('^NDX', 'QQQ'), ('^RUT', 'IWM'), ('^DJI', 'DIA'), ('GC=F', 'GLD'), ('SI=F', 'SLV'), ('HG=F', 'CPER'), ('PL=F', 'PPLT'), ('PA=F', 'PALL'), ('^GSPC', 'VTI'), ('^NDX', '^IXIC'), ('^GSPC', '^DJI'), ('^N225', 'EWJ'), ('^GDAXI', 'EWG'), ('^FTSE', 'EWU'), ('^HSI', 'EWH'), ('^KS11', 'EWY'), ('^BVSP', 'EWZ'), ('^TWII', 'EWT'), ('^FCHI', 'EWQ'), ('^AXJO', 'EWA'), ('^GSPTSE', 'EWC'), ('^SSMI', 'EWL'), ('^IBEX', 'EWP'), ('^MXX', 'EWW'), ('^STI', 'EWS'), ('^STOXX50E', '^STOXX'), ('^STOXX50E', 'VGK'), ('IEF', 'ZN=F'), ('OBL10', 'IEF'), ('TLT', 'ZB=F'), ('SMH', 'SOXX'), ('^SOX', 'SMH'), ('AGG', 'BND'), ('^NSEI', 'INDA'), ('DBA', 'DBC')]
KRAKEN = {'GC=F': 'metale', 'SI=F': 'metale', 'HG=F': 'metale', 'USO': 'energie', 'UNG': 'energie', '^NDX': 'indici', '^GSPC': 'indici', 'EWY': 'indici', 'EWZ': 'indici'}
PF_LONG = {'GC=F': 'PF_XAUTUSD', 'SI=F': 'PF_XAGUSD', 'HG=F': 'PF_XCUUSD', 'USO': 'PF_WTIOILUSD', 'BNO': 'PF_BRENTOILUSD', 'UNG': 'PF_NATGASUSD', '^NDX': 'PF_QQQXUSD', '^GSPC': 'PF_SPYXUSD', 'EWY': 'PF_EWYUSD', 'EWZ': 'PF_EWZUSD'}
PF_SHORT = {**PF_LONG, 'GC=F': 'PF_XAUUSD'}
def obl10(y, durata=8.0):
    """Obligatiune pe 10 ani calculata din randamentul ^TNX (%): castig = dobanda zilei - durata x schimbarea + convexitate."""
    y = y / 100.0; dy = y.diff(); r = y.shift(1) / 252 - durata * dy + .5 * 80 * dy ** 2; return (100 * (1 + r.fillna(0)).cumprod()).rename('OBL10')
SCOASE = {'^BVSP': 'indice in reali, cu hiperinflatia din 1993-94 in pret (profit fals); ramane EWZ in dolari', 'BRL=X': 'dobanda locala mult peste cea a dolarului: fara diferenta de dobanda trendul e profit fals', 'TRY=X': 'la fel', 'ZAR=X': 'la fel', 'MXN=X': 'la fel',
          'ZN=F': 'futures lipit; ramane obligatiunea calculata din ^TNX', 'ZB=F': 'futures lipit; ramane TLT', 'ZF=F': 'futures lipit', '^DJI': 'dublura ^GSPC', '^VIX': 'nu e o piata de trend'}
def curata(x, prag=.03):
    """Scoate barele cu pret gresit: salt de peste 3% si de peste 8 abateri obisnuite, intors a doua zi in proportie de peste 70%."""
    l = np.log(x); r = l.diff(); s = r.abs().rolling(120, min_periods=20).median().shift(1) * 1.48; u = r.shift(-1); rau = (r.abs() > prag) & (r.abs() > 8 * s) & (np.sign(u) == -np.sign(r)) & (u.abs() > .7 * r.abs()); return x[~rau], int(rau.sum())
def univers_lung(Y):
    P = {}; BARE = {}
    for s, g in Y.items():
        if s in CLASA and s not in SCOASE: P[s] = g.adj if not s.startswith('^') and '=' not in s and s != 'DX-Y.NYB' else g.c
    if '^TNX' in Y: P['OBL10'] = obl10(Y['^TNX'].c)
    for tin, scot in DUBLURI:
        if tin in P and scot in P: P.pop(scot if P[tin].index.min() <= P[scot].index.min() else tin)
    for s in list(P):
        if '=X' in s or s in ('PL=F', 'PA=F'): P[s], BARE[s] = curata(P[s])                       # numai valutele si platina/paladiu au preturi gresite; miscarile mari ale indicilor sunt adevarate
        if s in ('CHF=X', 'JPY=X', 'CAD=X', 'SEK=X', 'NOK=X', 'KRW=X'): P[s] = 1.0 / P[s]             # toate valutele: USD pentru o unitate
    if 'DX-Y.NYB' in P: P['DX-Y.NYB'] = P['DX-Y.NYB'][:'2004-12-31']                              # indicele dolarului numai pana cand exista perechile (din 12.2003 + un an)
    P = {s: x for s, x in P.items() if (x[:DEV_PANA].shape[0] > 300)}; univers_lung.bare = {s: n for s, n in BARE.items() if n and s in P}; return P, {s: CLASA[s] for s in P}
SUA = set('^GSPC ^NDX ^RUT'.split())
def dobanzi(P, Y):
    """Ce se scade pe an din randamentul pietei ca sa ramana randamentul peste dobanda: indici de pret SUA = dobanda - 2% dividend; indici de pret straini = 0 (dobanda locala ~ dividend); valute = 0; restul = dobanda ^IRX."""
    i = pd.date_range(min(x.index.min() for x in P.values()), TAIERE, freq='B'); rf = (Y['^IRX'].c / 100).clip(lower=0).reindex(i).ffill().bfill()
    return pd.DataFrame({s: (0 * rf if CLASA[s] == 'valute' or (s.startswith('^') and s not in SUA | RET_TOTAL) else rf - (.02 if s in SUA else 0.0)) for s in P})
def finantare_medie_2026(): return (finantare_orara().mean() * 24 * 365).to_dict()
def kraken(Y): return {s: (Y[s].adj if s in ('USO', 'BNO', 'UNG', 'EWY', 'EWZ') else Y[s].c) for s in KRAKEN if s in Y}, {s: c for s, c in KRAKEN.items() if s in Y}
def date_cost_kraken(S): m = finantare_medie_2026(); return {s: max(cost_latura(PF_LONG[s]), cost_latura(PF_SHORT[s])) / 1e4 for s in S}, {s: max(.10, m.get(PF_LONG[s], .10) if s not in ('USO', 'BNO', 'UNG') else .10) for s in S}
if __name__ == '__main__':
    Y = yahoo(None); out = {}; PL, CL = univers_lung(Y); PK, CK = kraken(Y); ck, fk = date_cost_kraken(PK)
    json.dump({'scris': time.strftime('%d.%m.%Y %H:%M') + ', inainte de primul calcul pe istoria lunga', 'scoase': SCOASE | {'CL=F NG=F BZ=F HO=F RB=F ZC=F ZW=F ZS=F KC=F CT=F SB=F LE=F': 'futures lipite la expirare: saltul de rostogolire si sezonul falsifica trendul (protocol)', 'Brent': 'nu exista fondul BNO in date, iar BZ=F e lipit; Brentul merge aproape identic cu WTI'}, 'bare_gresite_scoase': univers_lung.bare, 'lung': {s: [CL[s], str(PL[s].index.min())[:10]] for s in PL}, 'kraken': {s: [CK[s], str(PK[s].index.min())[:10], round(ck[s] * 1e4, 1), round(100 * fk[s], 1)] for s in PK}}, open(LI + 'univers.json', 'w'), ensure_ascii=False, indent=1); print('lung', len(PL), {s: str(PL[s].index.min())[:7] for s in PL}); print('bare gresite scoase', univers_lung.bare); print('kraken', {s: (str(PK[s].index.min())[:7], round(ck[s] * 1e4, 1), round(100 * fk[s], 1)) for s in PK})
    for nume, fel in (('A1', 'semn'), ('A2', 'tarie')):
        W, _, R = ponderi(PL, CL, fel, plafon=3.0, min_clase=3, min_piete=8, pana=DEV_PANA); d, _ = bani(W, R, 5e-4, dobanda=dobanzi(PL, Y)); out[nume] = rezumat(d); out[nume]['net_cost_x1.5'] = rezumat(d, stres=1.5)['net_an_pct']; d.to_pickle(LU + nume + '_dev.pkl'); print(nume, out[nume])
    for nume, fel in (('A3', 'semn'), ('A4', 'tarie')):
        W, _, R = ponderi(PK, CK, fel, plafon=1.0, pana=DEV_PANA); d, _ = bani(W, R, ck, fk, 0.0); out[nume] = rezumat(d); x = d.copy(); x.finantare *= 1.5; out[nume]['net_cost_x1.5'] = rezumat(d, stres=1.5)['net_an_pct']; out[nume]['t_cost_x1.5'] = rezumat(d, stres=1.5)['t']; d.to_pickle(LU + nume + '_dev.pkl'); print(nume, out[nume])
    json.dump(out, open(LU + 'rez_a_alegere.json', 'w'), ensure_ascii=False, indent=1)
