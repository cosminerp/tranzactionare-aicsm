"""Audit 22.12, punctul 2: percentila cu rang mediu; „neevaluabil” fără intrări sau cu distribuție constantă; selectie() din grup500
pe 9 refuzuri → percentilă nulă cu motiv (înainte: 100). Rulare: python cercetare/rev2/test_statistici.py"""
import collections, math, os, random, statistics, sys, textwrap
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, AICI)
import statistici as ST


def t01_rang_mediu_si_neevaluabil():
    assert ST.percentila_rang([0.0] * 200, 0.0, 0) is None and ST.percentila_rang([0.0] * 200, 0.0, 5) is None
    assert ST.percentila_rang([-1, 0, 0, 1], 0, 2) == 50
    assert ST.percentila_rang([1, 2, 3, 4], 5, 3) == 100 and ST.percentila_rang([1, 2, 3, 4], 0, 3) == 0
    assert ST.motiv_neevaluabil([0.0] * 200, 0).startswith("nicio intrare") and ST.motiv_neevaluabil([0.0, 0.0], 3).startswith("distribuția")
    print("OK   rang mediu la egalități ([−1, 0, 0, +1] față de 0 → 50); fără intrări sau distribuție constantă → neevaluabil")


def t02_selectie_grup500_pe_9_refuzuri():
    src = open(os.path.join(AICI, "grup500.py"), encoding="utf-8").read()
    a, b = src.index("def selectie(sub):"), src.index("def ferestre(sub):")
    sc = dict(collections=collections, math=math, random=random, statistics=statistics, ST=ST, ZI=86_400_000, vol=lambda e: 0,
              accB=lambda e: e["est_vechi"] is None or e["est_vechi"] >= -15.0)
    exec(compile(textwrap.dedent(src[a:b]), "grup500.py", "exec"), sc)
    r = sc["selectie"]([dict(est_vechi=-25, net=-1, R_C=-1, t_intrare=1000, sens=1) for _ in range(9)])
    assert r["B_pastrate"] == 0 and r["aleator_200"]["B_percentila"] is None and r["aleator_200"]["neevaluabil"].startswith("nicio intrare"), r
    print("OK   grup500.selectie pe 9 refuzuri: percentila nulă, cu motivul „nicio intrare selectată” (formula veche afișa 100)")


if __name__ == "__main__":
    t01_rang_mediu_si_neevaluabil(); t02_selectie_grup500_pe_9_refuzuri()
    print("REZULTAT: TOATE OK")
