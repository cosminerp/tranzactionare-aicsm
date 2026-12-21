import sys; sys.path.insert(0, "/home/claude/strat")
from familii import *
E2 = {}
F7d = F.rolling(24 * 7, min_periods=24 * 3).mean()[ORA == 23]
F24d = F.rolling(24, min_periods=12).mean()[ORA == 23]
# A1 săptămânal
tb = topbot(F7d); zi_idx = np.arange(len(tb)); tbw = tb[(zi_idx % 7) == 0].reindex(tb.index).ffill()
E2["A1"] = ("pct", var_zilnic(-tbw, None))
# A2 histerezis
r = F24d.rank(axis=1, pct=True); poz = pd.DataFrame(0.0, index=r.index, columns=r.columns); cur = pd.Series(0.0, index=r.columns)
for t in r.index:
    x = r.loc[t]
    cur = cur.where(~((cur == -1) & (x < 0.7)), 0.0); cur = cur.where(~((cur == 1) & (x > 0.3)), 0.0)
    cur = cur.where(~(x >= 0.9), -1.0); cur = cur.where(~(x <= 0.1), 1.0)
    cur = cur.where(x.notna(), 0.0); poz.loc[t] = cur
E2["A2"] = ("pct", var_zilnic(poz, None))
# A3 lichide zilnic
ffl = F24d[[c for c in F24d.columns if c in LICHIDE]]
E2["A3"] = ("pct", var_zilnic(-topbot(ffl), LICHIDE))
# A4 pe piață, după cost
exp = F7d.abs() * 168; cst = COST.reindex(F7d.columns)
poz = pd.DataFrame(0.0, index=F7d.index, columns=F7d.columns); cur = pd.Series(0.0, index=F7d.columns)
for t in F7d.index:
    e = exp.loc[t]; sgn = -np.sign(F7d.loc[t])
    iese = (cur != 0) & ((e < 0.5 * cst) | (sgn != cur))
    cur = cur.where(~iese, 0.0)
    intra = (cur == 0) & (e > 1.5 * cst)
    cur = cur.where(~intra, sgn); cur = cur.where(F7d.loc[t].notna(), 0.0); poz.loc[t] = cur
E2["A4"] = ("pct", var_zilnic(poz, None))
# B: revenire după șoc fără știre
ieftine = COST[COST <= COST.median()].index
def B(k, h, cols):
    ev = ((Z.abs() > k) & ~STIRE) * np.sign(R0)
    ev = ev * np.asarray(C.columns.isin(cols), float)
    return ("unit", ruleaza(W_evenimente(-ev, h)))
E2["B1"] = B(3, 6, LICHIDE); E2["B2"] = B(3, 24, LICHIDE); E2["B3"] = B(3, 12, ieftine); E2["B4"] = B(2, 12, LICHIDE)
def stres(z, pb):
    y = z.copy(); y["net"] = y["net"] - y["rot"] * pb * 1e-4 / 2; return y
if __name__ == "__main__":
    for k, (un, z) in E2.items():
        a, _ = imparte(z)
        s = stat(a); s5 = stat(stres(a, 5))
        g = (a.brut - a.fin); tg = g.mean() / g.std(ddof=1) * np.sqrt(len(g))
        ok = s.get("pe_zi_pct", -1) > 0 and s.get("t", 0) >= 2 and s5.get("pe_zi_pct", -1) > 0
        print(k, un, "net/zi", s.get("pe_zi_pct"), "t", s.get("t"), "+5pb", s5.get("pe_zi_pct"), "brut t", round(tg, 2), "dd", s.get("dd_pct"), "rot", s.get("rotatie_zi"), "→", "ALES" if ok else "nu")
