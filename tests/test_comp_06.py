import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 06 — mandatul 05 „Cine urmează?” (company/urmeaza.py), pe adevăr cunoscut:
A precedă scăderea lui B cu două ore; factor comun simultan (nu e „A apoi B”); feed înghețat al lui B (indisponibil, nu
„fără mișcare”); aceeași știre republicată de zece ori; corecție sosită după eveniment; două ținte care ating pragul în
aceeași oră; A se mișcă și nu urmează nimeni; prognozele emise până la T nu depind de datele de după T; repornire fără
dubluri; prognoza scrisă nu se rescrie."""
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import urmeaza as U  # noqa: E402

H = 3_600_000
T0 = 1_793_000_000_000 // H * H
NB = 40 * 24
SIM = ["A", "B", "C", "D", "E", "F", "G", "K"]
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def lume(seed=7, strica_dupa=None):
    """Randamente orare: factor comun + zgomot propriu. A sare +3 % de ~60 de ori; B scade 2,5 % în a DOUA oră după;
    E sare la fel de des și nu-l urmează nimeni; de 30 de ori toată piața sare 2 % în ACEEAȘI oră (factor comun)."""
    g = np.random.default_rng(seed)
    f = g.normal(0, 0.003, NB)
    r = {s: f + g.normal(0, 0.003, NB) for s in SIM}
    g2 = np.random.default_rng(11)                      # momentele: aleatoare și independente (o lume periodică ar avea relații reale)
    ev_a, t = [], 100
    while t < NB - 10:
        ev_a.append(t); t += int(g2.integers(9, 20))
    ocupat = {x + k for x in ev_a for k in range(-1, 8)}
    ev_e = sorted(int(x) for x in g2.choice([i for i in range(100, NB - 10) if i not in ocupat or g2.random() < 0.5], 60, replace=False))
    com = sorted(int(x) for x in g2.choice([i for i in range(100, NB - 10) if i not in ocupat and i not in ev_e], 30, replace=False))
    for t in ev_a:
        r["A"][t] += 0.03
        r["B"][t + 2] -= 0.025
    for t in ev_e:
        r["E"][t] += 0.03
    for t in com:
        for s in SIM:
            r[s][t] += 0.02
    dublu = ev_a[-3]                                   # două ținte ating pragul în aceeași oră: B și C scad în ora imediat următoare
    r["B"][dublu + 1] -= 0.03; r["C"][dublu + 1] -= 0.03
    inghet = ev_a[-5]                                  # feedul lui B îngheață după acest declanșator
    if strica_dupa is not None:                        # altă lume după bara dată (proba de invariabilitate)
        for s in SIM:
            r[s][strica_dupa + 1:] = g.normal(0, 0.02, NB - strica_dupa - 1)
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    con.execute("CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT, "
                "importance REAL, avail_ts INTEGER, received_ts INTEGER)")
    for s in SIM:
        c = 100 * np.exp(np.cumsum(r[s]))
        o = np.concatenate([[100.0], c[:-1]])
        rows = []
        for i in range(NB):
            hi, lo, v = max(o[i], c[i]) * 1.0002, min(o[i], c[i]) * 0.9998, 1000.0
            if s == "B" and strica_dupa is None and inghet < i <= inghet + 6:
                o_, c_ = c[inghet], c[inghet]
                rows.append((s, T0 + i * H, o_, o_, o_, c_, 0.0))
                continue
            rows.append((s, T0 + i * H, float(o[i]), float(hi), float(lo), float(c[i]), v))
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    return con, ev_a, ev_e, com, dublu, inghet


START = 25 * 24                                         # reluarea pornește din ziua 25


def porneste(con, pana_la_bara, emis=None):
    U_ = U
    con.executescript(U_.SCHEMA)
    if not con.execute("SELECT 1 FROM uf_puls WHERE cheie = 'ultima_bara'").fetchone():
        con.execute("INSERT INTO uf_puls VALUES ('ultima_bara', ?, 0)", (str(T0 + START * H),))
    acum = T0 + (pana_la_bara + 1) * H
    return U_.pas(con, acum, acum + 60_000 if emis is None else emis, simboluri=SIM)


con, ev_a, ev_e, com, dublu, inghet = lume()
# știri: același comunicat despre A republicat de zece ori înaintea unui declanșator; o corecție sosită DUPĂ închiderea barei
t_st = [t for t in ev_a if t > START + 30][2]
T_st = T0 + (t_st + 1) * H
for k in range(10):
    con.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"n{k}", T_st - 40 * 60_000 + k * 60_000, "Exchange A announces surprise token burn program today",
                                                                    f"s{k}", "", "A", 0.5, "x", 0.5, T_st - 40 * 60_000 + k * 60_000, T_st - 40 * 60_000 + k * 60_000))
con.execute("INSERT INTO news VALUES ('corectie', ?, 'Correction: exchange A denies the token burn program', 's', '', 'A', -0.5, 'x', 0.5, ?, ?)", (T_st - 30 * 60_000, T_st + 20 * 60_000, T_st + 20 * 60_000))
r1 = porneste(con, NB - 1)
ok(r1["evenimente"] > 20 and r1["prognoze"] > 0, f"reluarea a emis {r1['evenimente']} declanșatoare și {r1['prognoze']} prognoze")
q = lambda s, *a: con.execute(s, a).fetchall()
v_ult = q("SELECT versiune FROM uf_versiuni ORDER BY antrenat_pana DESC LIMIT 1")[0][0]

# 1. A precedă scăderea lui B cu două ore
rel = {(s, sn, tg, h): (st, d, ab) for s, sn, tg, h, st, d, ab in q("SELECT sursa, sens, tinta, h, stare, directie, abatere FROM uf_relatii WHERE versiune = ?", v_ult)}
ok(rel.get(("A", 1, "B", 3), ("",))[0] == "activa" and rel[("A", 1, "B", 3)][1] == 2, "A sus → B jos în 3 h: relație activă, sensul „jos”")
ok(rel.get(("A", 1, "B", 6), ("",))[0] == "activa", "aceeași relație e activă și la 6 h")
ok(rel.get(("A", 1, "B", 1), ("respinsa",))[0] == "respinsa", "la 1 h relația NU există (B scade abia în a doua oră) — rămâne scrisă ca respinsă")
creste = lambda k: k in rel and rel[k][0] == "activa" and rel[k][2] > 0          # relație care anunță „mai probabil decât de obicei”
ok(not any(creste(("B", -1, "A", h)) for h in (1, 3, 6)), "sensul invers (B → A) nu anunță nimic: direcția contează")
alte = [k for k in rel if creste(k) and not (k[0] == "A" and k[2] == "B")]
ok(len(alte) == 0, f"nicio altă relație nu anunță o mișcare în afara celei construite (găsite: {alte[:3]})")
ok(sum(1 for x in rel.values() if x[0] == "respinsa") > 20, "candidatele respinse rămân în registru, nu dispar")
# prognoza pentru un declanșator A de după învățare: B afișat, jos, cu scadență; la termen: B a scăzut în ora a doua
tA = [t for t in ev_a if t > START + 60 and t not in (dublu, inghet)][-1]
e = q("SELECT afisate, abtinere, t_emitere, emis_la FROM uf_evenimente WHERE event_id = ?", f"{T0 + tA * H}:A:1")[0]
import json
af = json.loads(e[0])
ok(e[1] == 0 and af and af[0]["tinta"] == "B" and af[0]["directie"] == 2 and af[0]["p"] >= 0.4 and af[0]["p"] > af[0]["obisnuit"] + 0.08,
   f"declanșator A: ținta afișată e B, în jos, p = {af[0]['p']:.2f} față de obișnuit {af[0]['obisnuit']:.2f}")
ok(e[2] == T0 + (tA + 1) * H, "prognoza poartă momentul T = închiderea barei declanșatorului")
rz = q("SELECT clasa, prima_ora FROM uf_rezultate WHERE event_id = ? AND tinta = 'B' AND h = 3", f"{T0 + tA * H}:A:1")[0]
ok(rz == (2, 2), "la termen: B a atins pragul de jos în ora a doua — rezultatul e scris separat de prognoză")
c1h = q("SELECT r.clasa, COUNT(*) FROM uf_rezultate r JOIN uf_evenimente e ON e.event_id = r.event_id WHERE e.sursa = 'A' AND e.sens = 1 AND r.tinta = 'B' AND r.h = 1 GROUP BY 1")
ok(dict(c1h).get(2, 0) <= 0.25 * sum(x[1] for x in c1h), "la 1 h B de regulă încă nu scăzuse: scăderea vine în ora a doua")

# 2. factor comun simultan: nu naște declanșatoare și nu naște relații
com_ev = sum(q("SELECT COUNT(*) FROM uf_evenimente WHERE ts = ?", T0 + t * H)[0][0] for t in com if t > START)
ok(com_ev == 0, "saltul simultan al întregii piețe (factor comun) nu e declanșator pentru nimeni")

# 3. feed înghețat al lui B: rezultat indisponibil, nu „fără mișcare”
rz = q("SELECT clasa FROM uf_rezultate WHERE event_id = ? AND tinta = 'B' AND h = 3", f"{T0 + inghet * H}:A:1")
ok(rz and rz[0][0] == 9, "feedul înghețat al lui B dă rezultat „indisponibil”, nu „fără mișcare”")
ex = U._examen(con, False)
ok(ex["afisate"]["fara_rezultat"] >= 1, "ținta afișată fără rezultat valid e numărată separat, nu ca reușită sau alarmă falsă")

# 4. aceeași știre republicată de zece ori = o singură poveste; 5. corecția de după eveniment nu e în prognoză
st = json.loads(q("SELECT stiri FROM uf_evenimente WHERE event_id = ?", f"{T0 + t_st * H}:A:1")[0][0])
ok(len(st) == 1 and st[0]["preluari"] == 10, "zece preluări ale aceluiași comunicat = o poveste cu 10 preluări, nu zece dovezi")
ok(all(x["id"] != "corectie" for x in st), "corecția recepționată după T nu apare în prognoza de la T")
ok("asociere" in q("SELECT explicatie FROM uf_evenimente WHERE event_id = ?", f"{T0 + t_st * H}:A:1")[0][0], "știrea e trecută ca asociere, nu drept cauză dovedită")
ok("necunoscut" in q("SELECT explicatie FROM uf_evenimente WHERE event_id = ?", f"{T0 + tA * H}:A:1")[0][0], "fără știre: „cauză necunoscută”")

# 6. două ținte ating pragul în aceeași oră
d = U.eveniment_con(con, f"{T0 + dublu * H}:A:1")
pr = [m["tinta"] for m in d["primele_miscate_6h"] if m["prima_ora"] == 1]
ok(set(pr) >= {"B", "C"} and d["egalitate_la_prima_ora"], "B și C ating pragul în aceeași oră: egalitate declarată, nu un „prim” inventat")

# 7. A se mișcă și nu urmează nimeni
eE = q("SELECT abtinere, motiv FROM uf_evenimente WHERE sursa = 'E' AND ts > ?", T0 + (START + 60) * H)
ok(len(eE) >= 5 and all(x[0] == 1 and "nimeni cu probabilitate suficientă" in x[1] for x in eE), f"E se mișcă de {len(eE)} ori și răspunsul e de fiecare dată „nimeni cu probabilitate suficientă”")
ok(ex["abtineri"] >= len(eE), "abținerile sunt numărate în examen")

# 8. examenul: pe prognozele cu relație, scorul bate frecvențele obișnuite; ținta afișată merge în sens
ok(ex["pe_relatii"]["prognoze"] > 0 and ex["pe_relatii"]["brier_relatii"] < ex["pe_relatii"]["brier_frecvente"], "pe adevărul construit, relațiile bat frecvențele obișnuite la scorul Brier")
ok(ex["afisate"]["in_sens"] > 3 * (ex["afisate"]["invers"] + ex["afisate"]["fara_miscare"]), "țintele afișate merg în sensul anunțat (pe adevărul construit)")

# 9. repornire fără dubluri; prognoza scrisă nu se rescrie
am = U.amprenta(con, T0 + NB * H)
nr = q("SELECT COUNT(*) FROM uf_prognoze")[0][0], q("SELECT COUNT(*) FROM uf_rezultate")[0][0], q("SELECT COUNT(*) FROM uf_evenimente")[0][0]
r2 = porneste(con, NB - 1)
ok(r2["evenimente"] == 0 and r2["rezultate"] == 0 and nr == (q("SELECT COUNT(*) FROM uf_prognoze")[0][0], q("SELECT COUNT(*) FROM uf_rezultate")[0][0], q("SELECT COUNT(*) FROM uf_evenimente")[0][0]),
   "al doilea pas pe aceleași date nu adaugă nimic")
ok(U.amprenta(con, T0 + NB * H) == am, "amprenta prognozelor e neschimbată după repornire")

# 10. invariabilitate: prognozele emise până la T nu depind de datele de după T
MID = START + 8 * 24
c1, *_ = lume()
porneste(c1, MID)
a_mid = U.amprenta(c1, T0 + (MID + 1) * H)
n_mid = c1.execute("SELECT COUNT(*) FROM uf_prognoze").fetchone()[0]
porneste(c1, NB - 1)
ok(n_mid > 0 and U.amprenta(c1, T0 + (MID + 1) * H) == a_mid, "după ce sosesc datele ulterioare, prognozele de până la T rămân bit cu bit aceleași")
c2, *_ = lume(strica_dupa=MID)
porneste(c2, NB - 1)
ok(U.amprenta(c2, T0 + (MID + 1) * H) == a_mid, "altă lume după T (alte prețuri) → aceleași prognoze până la T: nicio informație din viitor")
vv = c2.execute("SELECT COUNT(*) FROM uf_relatii r JOIN uf_versiuni v ON v.versiune = r.versiune WHERE v.antrenat_pana <= ?", (T0 + MID * H,)).fetchone()[0]
v1 = c1.execute("SELECT COUNT(*) FROM uf_relatii r JOIN uf_versiuni v ON v.versiune = r.versiune WHERE v.antrenat_pana <= ?", (T0 + MID * H,)).fetchone()[0]
ok(vv == v1 and vv > 0, "registrul de relații antrenat până la T e același în cele două lumi")

# 11. proveniența după momentul emiterii
c3, *_ = lume()
porneste(c3, START + 80, emis=T0 + (START + 81) * H + 5 * 60_000)
pv = dict(c3.execute("SELECT provenienta, COUNT(*) FROM uf_evenimente GROUP BY 1").fetchall())
ult = c3.execute("SELECT provenienta FROM uf_evenimente WHERE ts = (SELECT MAX(ts) FROM uf_evenimente WHERE ts = ?)", (T0 + (START + 80) * H,)).fetchall()
ok(pv.get("replay", 0) > 0 and all(x[0] == "shadow_prospectiv" for x in ult), "numai prognoza emisă în 30 de minute de la T e prospectivă; restul reluării e marcat „replay”")
ok(len(U.CLASE) == 5 and U.REGULI["versiune"] == "urmeaza-1", "regulile sunt versionate")
print(f"TOATE {n} VERIFICĂRILE AU TRECUT")
