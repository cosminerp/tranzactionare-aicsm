import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 29 — U1 (rularea 31): examenul complet al „Cine urmează?” (`validare_urmeaza`, u1-1), pe adevăr cunoscut.
Lumea 1: A sare și B scade în a DOUA oră după (relație reală) — relațiile bat toate cele patru repere la 3 h, peste
ambele placebo (momente mutate, ținte permutate în familie), iar direcția anunțată e nimerită. Lumea 2: B scade la
momente independente de A (nicio relație) — verdictul nu poate fi „adaugă valoare”. Plus: zile întregi la reeșantionare
(rândurile duplicate în aceeași zi nu strâmtează intervalul), fereastra știrilor (T − 6 h, T], fără viitor (lumânările de
după `acum` nu schimbă nimic), Holm pe versiune, verdictul numai pe setul preînregistrat, preînregistrarea o singură
dată, laboratorul rulează examenul la fiecare bară. Pică pe codul vechi: `validare_urmeaza` nu există."""
import ast
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import validare_urmeaza as V  # noqa: E402
from pariuai.company import urmeaza as U  # noqa: E402

H = 3_600_000
T0 = 1_793_000_000_000 // H * H
NB = 40 * 24
SIM = ["A", "B", "C", "D", "E", "F", "G", "K"]
START = 25 * 24
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def lume(relatie=True, seed=7):
    g = np.random.default_rng(seed)
    f = g.normal(0, 0.003, NB)
    r = {s: f + g.normal(0, 0.003, NB) for s in SIM}
    g2 = np.random.default_rng(11)
    ev_a, t = [], 100
    while t < NB - 10:
        ev_a.append(t); t += int(g2.integers(9, 20))
    for t in ev_a:
        r["A"][t] += 0.03
    if relatie:
        for t in ev_a:
            r["B"][t + 2] -= 0.025
    else:                                              # aceleași scăderi ale lui B, la momente fără legătură cu A
        ocupat = {x + k for x in ev_a for k in range(-1, 8)}
        libere = [i for i in range(100, NB - 10) if i not in ocupat]
        for t in g2.choice(libere, len(ev_a), replace=False):
            r["B"][int(t)] -= 0.025
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    con.execute("CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT, "
                "importance REAL, avail_ts INTEGER, received_ts INTEGER)")
    for s in SIM:
        c = 100 * np.exp(np.cumsum(r[s]))
        o = np.concatenate([[100.0], c[:-1]])
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(s, T0 + i * H, float(o[i]), float(max(o[i], c[i]) * 1.0002), float(min(o[i], c[i]) * 0.9998), float(c[i]), 1000.0)
                         for i in range(NB)])
    con.executescript(U.SCHEMA)
    con.execute("INSERT INTO uf_puls VALUES ('ultima_bara', ?, 0)", (str(T0 + START * H),))
    return con, ev_a


def reluare(con, pana_la_bara):
    acum = T0 + (pana_la_bara + 1) * H
    U.pas(con, acum, acum + 60_000, simboluri=SIM)
    return acum


# ---------------------------------------------------------------- 1. lumea cu relație reală
con, ev_a = lume(True)
acum = reluare(con, NB - 1)
rz = V.calculeaza(con, acum, None)
t = rz["toate"]
ok(t["cu_relatie"] > 0 and t["zile"] >= 14, f"examenul vede {t['prognoze']} prognoze, {t['cu_relatie']} cu relație, {t['zile']} zile")
o3 = t["pe_orizont"]["3"]
av = {k: o3["repere"][k]["avantaj_relatii"] for k in V.REPERE}
ok(all(av[k]["medie"] is not None and av[k]["medie"] > 0 for k in V.REPERE),
   "la 3 h relațiile au Brier mai mic decât toate cele 4 repere: " + ", ".join(f"{k} +{av[k]['medie']:.3f}" for k in V.REPERE))
ok(av["frecvente"]["jos"] > 0 and av["proprie_factor"]["jos"] > 0,
   f"avantajul față de frecvențe și de dinamica proprie × factor are limita de jos > 0 ({av['frecvente']['jos']:.3f}, {av['proprie_factor']['jos']:.3f})")
pl = t["placebo"]["3"]
ok(pl["momente_mutate"]["percentila_real"] >= 95 and pl["tinte_permutate"]["percentila_real"] >= 95,
   f"avantajul real e peste ambele placebo: momente mutate p{pl['momente_mutate']['percentila_real']}, ținte permutate p{pl['tinte_permutate']['percentila_real']}")
ok(pl["momente_mutate"]["medie"] < pl["avantaj_real"] and pl["tinte_permutate"]["medie"] < pl["avantaj_real"],
   f"placebo: {pl['momente_mutate']['medie']:.3f} / {pl['tinte_permutate']['medie']:.3f} față de real {pl['avantaj_real']:.3f}")
sa = o3["sens_anuntat"]
ok(sa["in_sens"] > 0.6 and sa["in_sens_minus_invers"]["medie"] > 0.5,
   f"direcția anunțată (B jos) e nimerită: în sens {sa['in_sens']:.2f}, în sens − invers {sa['in_sens_minus_invers']['medie']:.2f}")
nh = sum(len(o.get("repere", {})) for o in t["pe_orizont"].values())
ok(t["familie_holm"] == nh >= 8 and all("p_holm" in o3["repere"][k] for k in V.REPERE),
   f"familia examenului: toate reperele × orizonturile cu date ({nh}), ajustată Holm")
ok(t["versiuni"] >= 5 and t["relatii_testate"] >= 1, f"pe versiune: {t['versiuni']} versiuni, {t['relatii_testate']} relații testate")
ok(V._verdict(t) == "relatiile_adauga_valoare_h3", f"pe acest set, criteriul ar da „adaugă valoare” la 3 h ({V._verdict(t)})")
ok(rz["prospectiv"].get("stare") == "fara_date" and rz["verdict"] == "fara_date",
   "dar reluarea nu e prospectivă: verdictul oficial (setul preînregistrat) rămâne „fara_date”")

# ---------------------------------------------------------------- 2. fără viitor
acum_x = T0 + (NB - 5 * 24) * H
con2, _ = lume(True)
reluare(con2, NB - 5 * 24 - 1)
r1 = V.calculeaza(con2, acum_x, None)
con2.execute("UPDATE candles SET c = c * 1.07, h = h * 1.07, l = l * 0.93 WHERE ts + ? > ?", (H, acum_x))
con2.execute("INSERT INTO news VALUES ('viitor', ?, 'A după', 's', '', 'B', 0, 'x', 0, ?, ?)", (acum_x + H, acum_x + H, acum_x + H))
r2 = V.calculeaza(con2, acum_x, None)
ok(json.dumps(r1, sort_keys=True, default=str) == json.dumps(r2, sort_keys=True, default=str),
   "lumânările și știrile de după `acum` nu schimbă nimic în examen")

# ---------------------------------------------------------------- 3. lumea fără relație
con3, _ = lume(False)
acum3 = reluare(con3, NB - 1)
r3 = V.calculeaza(con3, acum3, None)
ok(V._verdict(r3["toate"]) != "relatiile_adauga_valoare_h3" and not str(V._verdict(r3["toate"])).startswith("relatiile_adauga"),
   f"fără relație reală, criteriul nu dă „adaugă valoare” ({V._verdict(r3['toate'])}, {r3['toate'].get('cu_relatie', 0)} prognoze cu relație)")

# ---------------------------------------------------------------- 4. zile întregi la reeșantionare
g = np.random.default_rng(3)
zi = np.repeat(np.arange(20), 5)
x = g.normal(0.01, 0.05, 100)
a = V._boot_zile(zi, x, 1)
b = V._boot_zile(np.repeat(zi, 10), np.repeat(x, 10), 1)
ok(a["jos"] == b["jos"] and a["sus"] == b["sus"],
   f"rândurile duplicate de 10 ori în aceeași zi nu strâmtează intervalul ([{a['jos']}; {a['sus']}] = [{b['jos']}; {b['sus']}])")

# ---------------------------------------------------------------- 5. Holm pe versiune și verdictul
ok(V.holm_pas(np.array([0.001, 0.02, 0.5]), 3) == 2 and V.holm_pas(np.array([0.001, 0.02, 0.5]), 100) == 0
   and V.holm_pas(np.array([0.0004, 0.0004]), 100) == 2 and V.holm_pas(np.array([0.01]), 100) == 0,
   "Holm pe versiune: m = toate relațiile active, nu doar cele cu rezultate")
ok(V.bh(np.array([0.001, 0.02, 0.5]), 3) == 2 and V.bh(np.array([0.01]), 100) == 0, "Benjamini–Hochberg pe versiune")
s_ok = json.loads(json.dumps(t, default=str))
s_ok["zile"] = 13
ok(V._verdict(s_ok) == "insuficient", "sub 14 zile: „insuficient”")
s_ok["zile"] = 20
for h_ in s_ok["placebo"]:
    s_ok["placebo"][h_]["tinte_permutate"]["percentila_real"] = 90.0
ok(V._verdict(s_ok) == "neconcludent", "un placebo sub percentila 95 la fiecare orizont: „neconcludent”, oricât de bune ar fi reperele")
s_ok["placebo"]["3"]["tinte_permutate"]["percentila_real"] = 99.0
s_ok["pe_orizont"]["3"]["repere"]["leadlag"]["p_holm"] = 0.2
ok(V._verdict(s_ok) == "neconcludent", "un singur reper nebătut (p Holm 0,2) la singurul orizont cu placebo trecut: „neconcludent”")

# ---------------------------------------------------------------- 6. știrile: fereastra (T − 6 h, T]


class _P:
    grid = np.array([T0 + i * H for i in range(30)])


cs = sqlite3.connect(":memory:")
cs.execute("CREATE TABLE news (id TEXT, ts INTEGER, symbols TEXT, avail_ts INTEGER, received_ts INTEGER)")
Tb = T0 + 20 * H + H                                      # T al barei 20
for i, r_ in enumerate((Tb, Tb - 6 * H, Tb - 6 * H + 1)):
    cs.execute("INSERT INTO news VALUES (?,?,?,?,?)", (f"s{i}", r_, "B,X", r_, r_))
st = V._stiri_pe_bare(cs, _P, ["A", "B"])
ok(st[20, 1] == 2 and st[20, 0] == 0, f"bara 20 vede știrile primite în (T − 6 h, T]: {st[20, 1]} (cea de la T − 6 h exact nu)")
ok(st[19, 1] == 2 and st[14, 1] == 1 and st[13, 1] == 0 and st[21, 1] == 1 and st[25, 1] == 1 and st[26, 1] == 0,
   "fiecare știre e văzută exact 6 bare, de la bara care se închide după recepție")

# ---------------------------------------------------------------- 7. preînregistrarea o dată; laboratorul rulează examenul
cp = sqlite3.connect(":memory:")
c1 = V.preinregistreaza(cp, 1000)
c2 = V.preinregistreaza(cp, 5000)
ok(c1 == c2 == 1000 and cp.execute("SELECT COUNT(*) FROM acad_experimente WHERE id = ?", (V.ID,)).fetchone()[0] == 1,
   "rândul U1 din `acad_experimente` se scrie o singură dată (creat_la neschimbat)")
con.execute(V.DDL)
rp = V._pas(con, acum)
rp2 = V._pas(con, acum)
row = con.execute("SELECT creat_la, rezultat FROM acad_experimente WHERE id = ?", (V.ID,)).fetchone()
ok(rp is rp2 and json.loads(row[1])["versiune"] == V.VERSIUNE and row[0] == acum,
   "pasul scrie rezultatul în rândul U1 și nu recalculează fără rezultate noi")
src = (Path(__file__).resolve().parent.parent / "pariuai" / "laborator.py").read_text(encoding="utf-8")
arb = ast.parse(src)
step = [f for f in ast.walk(arb) if isinstance(f, ast.FunctionDef) and f.name == "step"]
apeluri = {n_.func.attr for f in step for n_ in ast.walk(f) if isinstance(n_, ast.Call) and isinstance(n_.func, ast.Attribute)}
ok("_u1_pas" in apeluri and "validare_urmeaza" in src and '"u1": self._u1' in src, "laboratorul rulează U1 la fiecare bară și îl pune în raport")
print(f"\n{n} verificări trecute")
