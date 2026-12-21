import sys; sys.path.insert(0, "/home/claude/strat")
from familii import *
rows = []
for nume, (z, un) in REZ.items():
    a, _ = imparte(z)
    g = (a.brut - a.fin)                                     # înainte de cost (cu finanțarea)
    tg = g.mean() / g.std(ddof=1) * np.sqrt(len(g)) if g.std() > 0 else 0
    rows.append({"varianta": nume, "brut_zi": round(g.mean() * (100 if un == "pct" else 1), 4), "t_brut": round(tg, 2),
                 "cost_zi": round(a.cost.mean() * (100 if un == "pct" else 1), 4), "fin_zi": round(-a.fin.mean() * (100 if un == "pct" else 1), 4),
                 "net_zi": round(a.net.mean() * (100 if un == "pct" else 1), 4), "unit": un, "rot": round(a.rot.mean(), 2)})
df = pd.DataFrame(rows).sort_values("t_brut", ascending=False)
df.to_csv("/home/claude/strat/descoperire_brut.csv", index=False)
pd.set_option('display.width', 250)
print(df.head(25).to_string(index=False))
