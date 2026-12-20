"""TAI-SCALP-01 secț. 7 — regulile din bibliotecă: fără privit în viitor, fără drum spre ordine, stopul întâi, limita cinstită."""
import ast, math, os, random, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import scalp_reguli as R


def bare(n, samanta=7, sig=0.001):
    random.seed(samanta); p = 100.0; ts, o, h, l, c, v = [], [], [], [], [], []
    for i in range(n):
        a = p * math.exp(random.gauss(0, sig / 3)); p = a * math.exp(random.gauss(0, sig)); w = abs(random.gauss(0, sig / 2))
        ts.append(1797000000 + i * 60); o.append(a); c.append(p); h.append(max(a, p) * (1 + w)); l.append(min(a, p) * (1 - w)); v.append(random.random() * 10)
    return R.Bare(ts, o, h, l, c, v)


def taie(b, n):
    return R.Bare(b.ts[:n], b.o[:n], b.h[:n], b.l[:n], b.c[:n], b.v[:n], b.pas)


def t01_fara_viitor():
    """semnalele și rezultatele lor nu se schimbă când apar bare noi"""
    b = bare(5000); b0 = taie(b, 3000); I, I0 = R.Ind(b), R.Ind(b0)
    total = 0
    for reg, (f, raport, _) in R.REGULI.items():
        s = [x for x in R.semnale(b, I, reg) if x[0] < 3000 - 2]; s0 = R.semnale(b0, I0, reg)
        assert s == s0, reg
        m = {x["ts"]: x for x in R.masoara(b, s, raport)}; m0 = R.masoara(b0, s0, raport)
        for x in m0:
            if x["ts"] < b0.ts[-1] - (R.MAX_BARE + 6) * 60: assert m[x["ts"]] == x, reg
        total += len(s0)
    assert total > 200, total


def t02_fara_drum_spre_ordine():
    """modulul nu importă nimic din aplicație, din rețea sau din sistemul de fișiere"""
    arb = ast.parse(open(R.__file__, encoding="utf-8").read())
    imp = set()
    for n in ast.walk(arb):
        if isinstance(n, ast.Import): imp |= {a.name.split(".")[0] for a in n.names}
        if isinstance(n, ast.ImportFrom): imp.add((n.module or ".").split(".")[0])
    assert imp <= {"math", "collections"}, imp


def t03_stopul_intai():
    """stop și țintă în aceeași bară → se socotește stopul; deschidere dincolo de stop → ieșire la deschidere"""
    b = R.Bare([0, 60, 120], [100, 100, 100], [103, 100, 100], [97, 100, 100], [100, 100, 100], [1, 1, 1])
    r = R.iesire(b, 0, 100.0, 1, 2.0, 1.0); assert r[1] == "stop" and abs(r[0] + 200) < 1e-6, r
    r = R.iesire(b, 0, 100.0, -1, 2.0, 1.0); assert r[1] == "stop" and abs(r[0] + 200) < 1e-6, r
    b = R.Bare([0, 60], [100, 95], [100.5, 96], [99.5, 94], [100, 95], [1, 1])
    r = R.iesire(b, 0, 100.0, 1, 2.0, 1.0); assert r[1] == "stop" and abs(r[0] + 500) < 1e-6, r


def t04_limita_cinstita():
    """limita atinsă, dar netrecută, nu se execută; cea executată nu primește ținta în bara execuției"""
    n = 120; ts = [i * 60 for i in range(n)]; c = [100.0 + 0.01 * i for i in range(n)]
    b = R.Bare(ts, [x - 0.01 for x in c], [x + 0.02 for x in c], [x - 0.01 for x in c], c, [1.0] * n)
    m = R.masoara(b, [(100, 1, 0.5)], 1.5)[0]
    assert m["pa"] is None and m["im"] is not None, m          # prețul fuge în sus: minimul barei următoare = limita, fără trecere
    assert m["pa_dos"] is not None                             # pe dos (vânzare la limită) se execută
    b2 = R.Bare([0, 60, 120, 180], [100] * 4, [100, 103, 100, 100], [100, 99.9, 100, 100], [100] * 4, [1] * 4)
    r = R.iesire(b2, 1, 100.0, 1, 2.0, 1.0, pasiv=True); assert r[1] != "tinta", r


def t05_stop_mutat():
    """R32: după un avans cât stopul, stopul urcă la intrare — ieșirea de după e la zero, nu la pierdere"""
    b = R.Bare([0, 60, 120, 180], [100, 100, 102, 101], [100, 102.5, 102, 101], [100, 100, 99.5, 97], [100, 102, 101, 98], [1] * 4)
    r0 = R.iesire(b, 1, 100.0, 1, 2.0, 5.0, mutat=False); r1 = R.iesire(b, 1, 100.0, 1, 2.0, 5.0, mutat=True)
    assert r1[1] == "prag" and abs(r1[0]) < 1e-6 and r0[0] < 0, (r0, r1)


def t06_agregare():
    b = bare(600); b5 = R.agrega(b, 5)
    assert b5.pas == 300 and abs(sum(b5.v) - sum(b.v)) < 1e-6 and max(b5.h) == max(b.h) and b5.c[-1] == b.c[-1]


def t07_direct_si_pe_dos():
    """la aceleași momente, direcția la întâmplare (media celor două) nu poate câștiga înainte de cost mai mult decât pierde"""
    b = bare(8000, 11); I = R.Ind(b); s = R.semnale(b, I, "TREND"); m = R.masoara(b, s, 1.5)
    assert len(m) > 100
    med = sum((x["im"] + x["im_dos"]) / 2 for x in m) / len(m)
    assert abs(med) < 15, med


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
