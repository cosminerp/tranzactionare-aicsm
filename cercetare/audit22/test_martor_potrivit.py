"""Martorul potrivit: păstrează direcția, ziua și grupele; fără înlocuire; grupele fără alegere sunt numărate ca forțate;
un filtru care alege chiar cele mai bune intrări iese peste martor, unul fără informație nu. python cercetare/audit22/test_martor_potrivit.py"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import martor_potrivit as M


def t01():
    rnd = random.Random(1); op = []
    for z in range(20):
        for k in range(6):
            op.append({"id": len(op), "zi": z, "sens": 1 if k % 2 else -1, "spread_pb": 3.0, "distanta_pct": 0.5, "R": rnd.gauss(0, 1)})
    bune = set()
    for z in range(20):
        for sens in (1, -1):
            g = [e for e in op if e["zi"] == z and e["sens"] == sens]; bune.add(max(g, key=lambda e: e["R"])["id"])
    r = M.martor(op, bune)
    assert r["acceptate"] == 40 and r["grupe"] == 40 and r["grupe_cu_alegere_reala"] == 40 and r["grupe_fortate"] == 0 and r["evaluabil"]
    assert r["suma_HV1"] > r["martor_p97_5"] and len(r["sume"]) == 1000
    fara = {e["id"] for e in op if e["id"] % 3 == 0}                              # fără informație despre rezultat
    r2 = M.martor(op, fara); assert r2["martor_p2_5"] <= r2["suma_HV1"] <= r2["martor_p97_5"]
    tot = M.martor(op, {e["id"] for e in op}); assert tot["grupe_cu_alegere_reala"] == 0 and not tot["evaluabil"]      # tot acceptat: nimic de ales
    op[0]["spread_pb"] = None; assert M.grupa(op[0])[2] == "necunoscut"
    assert M.martor(op, bune)["sume"] == M.martor(op, bune)["sume"]                # semințe predeterminate: reproductibil
    print("OK   martorul potrivit: direcție, zi și grupe păstrate, fără înlocuire, 1.000 de semințe fixe; grupele forțate numărate; lipsa = necunoscut")


if __name__ == "__main__":
    t01(); print("REZULTAT: TOATE OK")
