import numpy as np, pandas as pd
from motor import *
dc = daily_close()
LDC = np.log(dc)
VOL = R0.rolling(24 * 30, min_periods=24 * 7).std()                  # volatilitatea orară pe 30 de zile
VOLD = VOL[ORA == 23]
def var_zilnic(sem, u):
    return ruleaza(pondere_zilnica(sem.where(dc.notna()), u))
def topbot(x, q=0.2):
    r = x.rank(axis=1, pct=True)
    return (r >= 1 - q).astype(float) - (r <= q).astype(float)
REZ = {}
def adauga(nume, z, unitate="pct"):
    REZ[nume] = (z, unitate)
# F1 trend pe serie
for L in (1, 3, 7, 14, 28):
    ret = LDC - LDC.shift(L)
    for un, u in (("toate", None), ("lichide", LICHIDE)):
        adauga(f"F1 trend L={L}z {un} egal", var_zilnic(np.sign(ret), u))
        adauga(f"F1 trend L={L}z {un} vol", var_zilnic(np.sign(ret) / VOLD, u))
# F2 trend transversal
for L in (1, 3, 7, 14):
    ret = LDC - LDC.shift(L)
    for un, u in (("toate", None), ("lichide", LICHIDE)):
        rr = ret[[c for c in ret.columns if u is None or c in u]]
        tb = topbot(rr)
        adauga(f"F2 transversal L={L}z continuare {un}", var_zilnic(tb, u))
        adauga(f"F2 transversal L={L}z revenire {un}", var_zilnic(-tb, u))
# F4 finanțare: media pe 24 h la închiderea zilei
F24 = F.rolling(24, min_periods=12).mean()[ORA == 23]
for un, u in (("toate", None), ("lichide", LICHIDE)):
    ff = F24[[c for c in F24.columns if u is None or c in u]]
    tb = topbot(ff)
    adauga(f"F4 finantare incaseaza (SHORT la finantare mare) {un}", var_zilnic(-tb, u))
    adauga(f"F4 finantare cu multimea (LONG la finantare mare) {un}", var_zilnic(tb, u))
# F7 spargere (la închiderea zilei, față de maximul/minimul orar precedent)
for N in (24, 72):
    mx = C.shift(1).rolling(N, min_periods=N // 2).max()[ORA == 23]; mn = C.shift(1).rolling(N, min_periods=N // 2).min()[ORA == 23]
    sem = (dc > mx).astype(float) - (dc < mn).astype(float)
    for un, u in (("toate", None), ("lichide", LICHIDE)):
        adauga(f"F7 spargere {N}h {un}", var_zilnic(sem, u))
# evenimente orare: F3 șoc, F6 BTC conduce — poziție de 1 unitate pe eveniment
def W_evenimente(dirm, h):
    """dirm: DataFrame ore×piețe cu ±1 la bara evenimentului (decis la închiderea ei) → poziții pe barele t+1..t+h."""
    W = sum(dirm.shift(k) for k in range(1, h + 1)).fillna(0.0)
    return W.where(C.notna(), 0.0)
Z = R0 / R0.rolling(24 * 7, min_periods=48).std().shift(1)
n = pd.read_csv(D + "news.csv.gz")
n["bar"] = (n["avail_ts"] // H) * H
nm = pd.DataFrame(0.0, index=C.index, columns=C.columns)
for b, ss in zip(n["bar"], n["symbols"].fillna("")):
    for s in ss.split(","):
        if s in nm.columns and b in nm.index: nm.at[b, s] = 1.0
STIRE = nm.rolling(2, min_periods=1).max() > 0                   # știre disponibilă în bara evenimentului sau în cea dinainte
for k in (2, 3):
    soc = (Z.abs() > k)
    for h in (1, 3, 6):
        for cu_nume, masca in (("cu stire", STIRE), ("fara stire", ~STIRE)):
            ev = (soc & masca) * np.sign(R0)
            adauga(f"F3 soc>{k}σ {cu_nume} pe dos {h}h", ruleaza(W_evenimente(-ev, h)), "unit")
            adauga(f"F3 soc>{k}σ {cu_nume} continuare {h}h", ruleaza(W_evenimente(ev, h)), "unit")
zb = Z["BTC/USD:USD"]
alt = [c for c in LICHIDE if c != "BTC/USD:USD"]
for k in (1.5, 2, 3):
    e = (zb.abs() > k) * np.sign(R0["BTC/USD:USD"])
    M = pd.DataFrame(0.0, index=C.index, columns=C.columns); M[alt] = np.repeat(e.values[:, None], len(alt), axis=1)
    for h in (1, 3):
        adauga(f"F6 BTC>{k}σ altele urmeaza {h}h", ruleaza(W_evenimente(M, h)), "unit")
        adauga(f"F6 BTC>{k}σ altele pe dos {h}h", ruleaza(W_evenimente(-M, h)), "unit")
# F5 sezonalitate pe coșul lichid (semnul ales pe descoperire)
cos = pd.DataFrame(0.0, index=C.index, columns=C.columns); cos[list(LICHIDE)] = 1.0 / len(LICHIDE)
r_cos = (R0[list(LICHIDE)].mean(axis=1))
desc = C.index < SPLIT
zi_sapt = ((C.index // 86_400_000) + 4) % 7                     # 0 = luni
for d in range(7):
    m = (zi_sapt == d)
    sgn = np.sign(r_cos[desc & m].sum()) or 1.0
    W = cos.mul(np.where(m, sgn, 0.0), axis=0)
    adauga(f"F5 ziua {['luni','marti','miercuri','joi','vineri','sambata','duminica'][d]} ({'LONG' if sgn>0 else 'SHORT'})", ruleaza(W))
for o in range(24):
    m = (ORA == o)
    sgn = np.sign(r_cos[desc & m].mean()) or 1.0
    W = cos.mul(np.where(m, sgn, 0.0), axis=0)
    adauga(f"F5 ora {o:02d} UTC ({'LONG' if sgn>0 else 'SHORT'})", ruleaza(W))
