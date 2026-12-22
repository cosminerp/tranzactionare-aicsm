"""TAI-10H H09: exemplul sintetic al proprietarului — 10 zile; zilnic B acceptă −0,1 și −0,2 R și refuză două pierderi de câte 1 R.
B bate proporționalul, dar nu numerarul → „avantaj absolut nedovedit”. Plus: fără zile suficiente → „insuficient”;
un caz care bate ambii martori în toate scenariile → „merită confirmare prospectivă”. Rulare: python cercetare/rev2/test_infirmare_b_v2.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import infirmare_b_v2 as I

ZI = I.ZI


def episoade(zile, valori):
    out, k = [], 0
    for d in range(zile):
        for v, acc in valori:
            out.append({"id": k, "t_intrare": d * ZI + 1000 * k, "simbol": f"S{k % 3}", "net": v * 10.0, "risc_C": 10.0, "notional_C": 1000.0, "acc": acc}); k += 1
    return out


def t01_exemplul_proprietarului():
    eps = episoade(10, [(-0.1, True), (-0.2, True), (-1.0, False), (-1.0, False)])
    r = I.analiza(eps, lambda e: e["acc"], lambda e: 0.5)
    b = r["scenarii"]["baza"]
    assert b["fata_de_proportional"]["total_R"] > 0 and b["fata_de_numerar"]["total_R"] < 0, b
    assert all(x["proportional"] for x in r["limite_inferioare_pozitive"].values()), r["limite_inferioare_pozitive"]
    assert r["verdict"].startswith("avantaj absolut nedovedit"), r["verdict"]
    print("OK   exemplul sintetic: B bate proporționalul (%+.1f R) dar pierde față de numerar (%+.1f R) → avantaj absolut nedovedit"
          % (b["fata_de_proportional"]["total_R"], b["fata_de_numerar"]["total_R"]))


def t02_insuficient_si_confirmare():
    r = I.analiza(episoade(3, [(0.5, True), (-1.0, False)]), lambda e: e["acc"], lambda e: 0.0)
    assert r["verdict"].startswith("insuficient"), r["verdict"]
    r = I.analiza(episoade(12, [(0.5 + 0.01 * k, True) for k in range(3)] + [(-1.0, False)]), lambda e: e["acc"], lambda e: 0.0)
    assert r["verdict"] == "merită confirmare prospectivă", r
    assert I.analiza([], lambda e: True, lambda e: 0.0)["verdict"].startswith("insuficient")
    print("OK   sub 10 zile sau fără intrări mature → insuficient; peste ambii martori în toate scenariile → merită confirmare prospectivă")


def t03_fals_pozitiv_zile_norocoase_H10():
    """TAI-10H H10: 12 zile, două simboluri identice; în zilele 1, 5 și 9 B acceptă +2 R și refuză +1,8 R, în rest acceptă −0,1 R și
    refuză −1 R (noțional 100 R, cost de execuție 0,05 R). Fără cele 3 zile cu cel mai mare net al lui B: +8,1 R față de proporțional,
    −1,8 R față de numerar → „avantaj absolut nedovedit”."""
    eps, k = [], 0
    for d in range(12):
        bun = d in (1, 5, 9)
        for sym in ("A", "B"):
            for v, acc in (((2.0, True), (1.8, False)) if bun else ((-0.1, True), (-1.0, False))):
                eps.append({"id": k, "t_intrare": d * ZI + 1000 * k, "simbol": sym, "net": v, "risc_C": 1.0, "notional_C": 100.0, "acc": acc}); k += 1
    r = I.analiza(eps, lambda e: e["acc"], lambda e: 0.05)
    x = r["scenarii"]["fara_cele_3_zile_cu_cel_mai_mare_net_B"]
    assert x["zile"] == 9 and abs(x["fata_de_proportional"]["total_R"] - 8.1) < 1e-9 and abs(x["fata_de_numerar"]["total_R"] + 1.8) < 1e-9, x
    assert r["scenarii"]["fara_cele_mai_bune_3_zile"]["fata_de_numerar"]["total_R"] > 0            # proba veche lăsa falsul pozitiv
    assert r["verdict"].startswith("avantaj absolut nedovedit"), r["verdict"]
    print("OK   H10: fără cele 3 zile cu cel mai mare net al lui B: +8,1 R față de proporțional, −1,8 R față de numerar → avantaj absolut nedovedit")


if __name__ == "__main__":
    t01_exemplul_proprietarului(); t02_insuficient_si_confirmare(); t03_fals_pozitiv_zile_norocoase_H10()
    print("REZULTAT: TOATE OK")
