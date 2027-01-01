"""Analistul tranzacțiilor: învață din toate, lansate sau nu; nu vede viitorul; nu mută bani până nu trece examenul; nu șterge nimic."""
import json, re, shutil, sqlite3, sys, tempfile
from pathlib import Path

import numpy as np

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from pariuai import minim  # noqa: E402
from pariuai.analist import motor as MO, serviciu as SE, unghiuri as UN  # noqa: E402

Z0, N, ZILE = 20_000, 40, 260
g = np.random.default_rng(3)


def lume(d):
    """260 de zile, 40 de piețe: cele agitate rămân în urmă, restul e întâmplare"""
    (d / "cont_ai").mkdir(parents=True); (d / "curajos").mkdir(); c = sqlite3.connect(d / "cont_ai" / "piete.db"); c.execute("CREATE TABLE bare (sim TEXT, zi INTEGER, o REAL, h REAL, l REAL, c REAL, usd REAL, PRIMARY KEY (sim, zi)) WITHOUT ROWID")
    ag = np.linspace(.01, .06, N); sim = ["PF_XBTUSD"] + [f"PF_M{i:02d}USD" for i in range(1, N)]; r = g.normal(0, 1, (ZILE, N)) * ag - .12 * (ag - ag.mean()); p = 100 * np.exp(np.cumsum(r, 0)); o = np.vstack([np.full((1, N), 100.), p[:-1]])
    c.executemany("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", [(sim[j], Z0 + i, o[i, j], max(o[i, j], p[i, j]) * 1.005, min(o[i, j], p[i, j]) * .995, p[i, j], 1e6 * (1 + j)) for i in range(ZILE) for j in range(N)]); c.commit(); c.close(); return sim, p


def alege(d, zi, tine=()):
    """starea contului prudent: a ales azi și ține pozițiile date"""
    (d / "cont_ai" / "stare.json").write_text(json.dumps({"decizia": {"la": (zi * 86400 + 1500) * 1000}, "pozitii": [{"simbol": s, "sens": "LONG" if u > 0 else "SHORT", "valoare_usd": abs(u)} for s, u in tine]}), encoding="utf-8")


def goala():
    S = REALA(); zero = dict(XX=np.zeros((MO.K, MO.K)), Xy=np.zeros(MO.K), zile=np.arange(18_000, 18_030), ic=np.zeros(30), icu=np.zeros((30, MO.NU)), ci=np.full((30, 2, MO.NU), 50.)); return {**S, **zero}


REALA = SE.samanta
T = Path(tempfile.mkdtemp(prefix="analist_"))
# 1. sămânța: întreagă, din cod, cu exact unghiurile de acum
S = REALA(); assert S["XX"].shape == (MO.K, MO.K) and S["praguri"].shape == (MO.NU, 4) and S["ci"].shape[1:] == (2, MO.NU) and S["fapte"]["cazuri"] > 250_000 and np.allclose(S["XX"], S["XX"].T, rtol=1e-3) and np.isfinite(MO.rezolva(S["XX"].astype(float), S["Xy"].astype(float))).all()
# 2. învață din tot, zi de zi, cu o repornire la mijloc; găsește regula ascusă în piețe
d = T / "a"; sim, p = lume(d); SE.samanta = goala; a = SE.Analist(d); a.co = MO.rezolva(a.XX, a.Xy)
for k in range(120, ZILE + 1):
    zi = Z0 + k; alege(d, zi, [(sim[3], 250.), (sim[5], -300.)]); acum = zi * 86400 + 3000
    if k == 180: a.inchide(); a = SE.Analist(d)
    assert a.minut(acum) and not a.minut(acum + 10), "o dată pe zi; apoi numai ce țin conturile, din când în când"
c = a.c; tot, inc, tinute = c.execute("SELECT COUNT(*), COUNT(misc), COUNT(prudent) FROM cazuri").fetchone(); assert tot == N * (ZILE - 119) and inc == N * (ZILE - 119 - 7) and tinute == 2 * (ZILE - 119), (tot, inc, tinute)
assert round(a.XX[0, 0]) == 2 * inc, "fiecare tranzacție încheiată, lansată sau nu, în fiecare sens, a intrat în învățare o singură dată, și peste repornire"
s = json.loads((d / "analist" / "stare.json").read_text("utf-8")); C = {x["cheie"]: x for x in s["concluzii"]}; assert C["agitatie"]["stare"] == "ține" and not C["agitatie"]["bine"] and C["agitatie"]["sus"] + 8 < C["agitatie"]["jos"], C["agitatie"]
v = s["examen"]["viu"]; assert v["zile"] == ZILE - 126 and v["ordine"] > .04 and v["t"] > 2 and not v["dovedit"] and SE.scoruri(d, Z0 + ZILE) == {}, v      # ordonează bine, dar banii pe hârtie nu sunt încă o dovadă: contul prudent nu a ales nimic în proba asta
assert s["studiate"] == s["pe_viu"] + S["fapte"]["cazuri"] and s["lansate"]["viu"]["prudent"][0] == 2 * (ZILE - 126) and s["lansate"]["viu"]["nelansate"][0] == inc - 2 * (ZILE - 126)
# 3. nu vede viitorul: cu lumânările de după ziua aceea schimbate, spune exact același lucru
z = Z0 + 200; x0 = c.execute("SELECT piata, unghiuri FROM cazuri WHERE zi=? ORDER BY piata", (z,)).fetchall(); q = sqlite3.connect(d / "cont_ai" / "piete.db"); q.execute("UPDATE bare SET c=c*3, h=h*3, usd=usd*9 WHERE zi>=?", (z,)); q.commit(); q.close()
b = a._bare(z); U = UN.o_zi(*b[1], {}, b[0].index("PF_XBTUSD"), b[2])[0]; assert all(np.array_equal(U[b[0].index(s)], np.frombuffer(u, np.float32), equal_nan=True) for s, u in x0)
# 4. o greșeală la mijlocul zilei nu lasă nimic pe jumătate
n0 = c.execute("SELECT COUNT(*) FROM cazuri").fetchone(); h0 = a._ia("model"); vechi, a._hartie = a._hartie, lambda *k: 1 / 0
try: a.zi(Z0 + ZILE); raise SystemExit("trebuia să cadă")
except ZeroDivisionError: pass
assert c.execute("SELECT COUNT(*) FROM cazuri").fetchone() == n0 and a._ia("model") == h0; a._hartie = vechi
# 5. examenul: trece numai cu destule zile, ordine bună și bani în plus; iese la fel; părerile vechi nu se folosesc
def zile(n, o, bani):
    c.execute("DELETE FROM zile"); c.executemany("INSERT INTO zile VALUES (?,?,?,?,?,?)", [(Z0 + i, 40, o + .05 * (-1) ** (i // 7), None, 0., bani + 2 * (-1) ** (i // 7)) for i in range(n)]); c.commit(); return a.examenul()["dovedit"]
assert zile(120, .06, 3.) and not zile(80, .06, 3.) and not zile(120, .0, 3.) and not zile(120, .06, -3.) and not zile(120, .06, .1)
f = d / "analist" / "scoruri.json"; f.write_text(json.dumps({"zi": Z0, "dovedit": True, "scor": {"A": [.1, -.1]}}), "utf-8"); assert SE.scoruri(d, Z0) == SE.scoruri(d, Z0 + 1) == {"A": (.1, -.1)} and SE.scoruri(d, Z0 + 2) == {} == SE.scoruri(d, Z0 - 1) == SE.scoruri(T, Z0); f.write_text(f.read_text().replace("true", '"da"')); assert SE.scoruri(d, Z0) == {}
# 6. cum intră în mărimi: aceiași bani pe fiecare parte, cel mult dublu la una; mai mult la cele mai bune
D = {f"L{i}": 300. for i in range(6)} | {f"S{i}": -400. for i in range(4)}; sc = {p: (i * .1, -i * .1) for i, p in enumerate(D)}; F = minim.factori(D, sc); lg, sh = ([abs(D[p]) * F[p] for p in D if p[0] == q] for q in "LS")
assert abs(sum(lg) - 1800) < 1e-6 and abs(sum(sh) - 1600) < 1e-6 and lg == sorted(lg) and sh == sorted(sh, reverse=True) and max(F.values()) < 2.6 and min(F.values()) >= 0 and minim.factori(D, {}) == {} and set(minim.factori({"a": 1., "b": 2., "c": 3.}, {p: (1., 1.) for p in "abc"}).values()) == {1.0}
from pariuai.cont_ai import plan, regula  # noqa: E402
from pariuai.cont_ai.cont import Cont  # noqa: E402
ids = [f"PF_{i}USD" for i in range(5)]; k = Cont([(1, 0, "start", {"capital": 10000., "amprenta": "t", "m": {"a": 0.}, "surse": {"a": {"nume": "a", "familie": "f", "stare": "in_cont", "parte": 1., "reducere": 1.}}})]); k.scala = {"a": 1.}; k.umbra["a"]["u"] = {s: 3. + i / 100 for i, s in enumerate(ids)}; k.piete = {s: {"vol": .04, "volum": 1e6} for s in ids}
cot, ct, lim = {s: {"bid": 99.98, "ask": 100.02, "oprita": False} for s in ids}, {s: {"tickSize": .01, "contractValueTradePrecision": 2, "tradeable": True} for s in ids}, regula.limite({}); m = lambda sc_: {o["sim"]: o["du"] * o["mij"] for o in plan.ordine(k, cot, ct, lim, 20_000, scor=sc_)[0]}
x, y = m(None), m({s: (i * 1., 0.) for i, s in enumerate(ids)}); assert m({}) == x and abs(sum(x.values()) - sum(y.values())) < 15 and y[ids[4]] > 1.4 * x[ids[4]] and ids[0] not in y, (x, y)
# 7. istoricul rămâne: analistul nu are niciun DELETE, iar contul curajos păstrează pentru totdeauna fiecare oră
assert "DELETE" not in (RAD / "pariuai" / "analist" / "serviciu.py").read_text("utf-8")
from pariuai.curajos.registru import Registru  # noqa: E402
r = Registru(T / "c.db"); [r.adauga("minute", 60 * i, "curajos", 10_000. + i, 10_000., 0, 0., 0., 0., 0.) for i in range(0, 181)]; r.adauga("evenimente", 5, "x", "rămâne"); r.scrie(); r.curata(200 * 86400); r.scrie(); assert [t for t, in r.c.execute("SELECT t FROM minute ORDER BY t")] == [0, 3600, 7200, 10800] and r.c.execute("SELECT COUNT(*) FROM evenimente").fetchone()[0] == 1
from pariuai.curajos.ecran import _de_la_inceput  # noqa: E402
L = _de_la_inceput(r.c); assert L[0] == [0, 10_000.0] and L[-1] == [10800, 10_180.0]; r.inchide(); a.inchide()
# 8. în procesul lecțiilor: o greșeală a lui nu le atinge, se scrie și se reia mai târziu
from pariuai.lectii.serviciu import Vecin  # noqa: E402
w = Vecin(T / "b"); vechi, SE.Analist.minut = SE.Analist.minut, lambda *k: 1 / 0; w.minut(1000.); assert "ZeroDivisionError" in (T / "b" / "analist" / "ultima_eroare.txt").read_text("utf-8") and w.a is None and w.urm == 1900.; SE.Analist.minut = vechi; w.minut(1500.); assert w.a is None; w.minut(2000.); assert w.a is not None; w.inchide()
# 9. pagina: cu date, fără date; nimic nedefinit
node = shutil.which("node")
if node:
    import subprocess
    JS = r"""const fs=require('fs'),vm=require('vm'),[A,F]=process.argv.slice(-2);const el=()=>({addEventListener(){},dataset:{},style:{},setAttribute(){},getAttribute(){},children:[],childNodes:[]});
const doc={...el(),documentElement:el(),createElement:()=>({...el(),content:el()}),getElementById:()=>null,querySelectorAll:()=>[],hidden:false};
const w={document:doc,addEventListener(){},matchMedia:()=>({matches:false,addEventListener(){}}),setInterval(){},setTimeout(){},localStorage:{getItem(){},setItem(){}},location:{hash:''},Intl,Date,Math,Number,String,Object,Array,Set,Map,JSON,console,isNaN};w.window=w;vm.createContext(w);
vm.runInContext(fs.readFileSync(A,'utf8'),w);const c=w.contAI,G=JSON.parse(fs.readFileSync(F,'utf8')),d={stare:'ruleaza',surse:[],cont:{}};
const cu=x=>{if(x)c.LUAT.analist={t:Date.now(),d:x};else delete c.LUAT.analist;c.S.d=d;const h=c.FA.scoala(d);return h.includes('id="s-analist"')?h.split('id="s-analist"')[1].split('</section>')[0].replace(/<[^>]*>/g,' ').replace(/\s+/g,' '):''};
console.log(JSON.stringify([cu(G),cu(null),cu({concluzii:G.concluzii}),cu({...G,examen:{...G.examen,viu:{dovedit:true}}}),cu({concluzii:[]})]));"""
    o = subprocess.run([node, "-", str(RAD / "pariuai" / "static" / "ai" / "ai.js"), str(d / "analist" / "stare.json")], input=JS, capture_output=True, text=True, encoding="utf-8"); assert o.returncode == 0, o.stderr[-900:]
    A, B, G2, E, G3 = json.loads(o.stdout); assert "Piețele mai agitate decât celelalte rămân mai des în urmă" in A and "Încă nu mută bani" in A and B == G3 == "" and "A trecut examenul" in E, A[:900]
    assert not any(re.search(r"undefined|NaN|\[object", x) for x in (A, B, G2, E)), [re.findall(r".{60}(?:undefined|NaN|\[object).{20}", x) for x in (A, G2, E)]
SE.samanta = REALA; shutil.rmtree(T, ignore_errors=True); print("OK analistul tranzacțiilor")
