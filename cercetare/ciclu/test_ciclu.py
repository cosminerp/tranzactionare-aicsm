"""Regresie pentru corecțiile contraauditului din 22.12 seara (punctele A și B), pe baze sintetice; scripturile rulează neschimbate.
A: 19 volume de 100 și unul LIPSĂ, vârf 290 → v1 detectează (prag 285), v2 = fereastră incompletă; cu 0 OBSERVAT, v2 detectează.
B: o piață care dispare la mijloc → v1 o scoate din univers pe baza viitorului, v2 o alege cât există și îi urmărește ieșirea;
   nicio poziție nu trece granița perioadei; variantele neevaluabile sunt numite, nu trecute la „negative”."""
import json, math, os, random, shutil, sqlite3, subprocess, sys, tempfile
AICI = os.path.dirname(os.path.abspath(__file__)); H = 3600000; T0 = 1_780_000_000_000 // H * H


def ruleaza(script, piete, rezultat):
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(os.path.join(d, "inst_final")); f = shutil.copy(script, d)
        c = sqlite3.connect(os.path.join(d, "inst_final", "instantaneu.db"))
        c.executescript("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL); CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL);")
        for s, rr in piete.items(): c.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", [(s, *r) for r in rr])
        c.commit(); c.close()
        p = subprocess.run([sys.executable, f], capture_output=True, text=True, timeout=600); assert p.returncode == 0, p.stderr[-1500:]
        with open(os.path.join(d, rezultat), encoding="utf-8") as g: return json.load(g)


def serie(n, samanta, pana=None):
    r = random.Random(samanta); p = 100.0; out = []
    for i in range(pana or n):
        q = p * math.exp(r.gauss(0, 0.01)); out.append((T0 + i * H, p, max(p, q) * 1.001, min(p, q) * 0.999, q, r.uniform(50, 150))); p = q
    return out


def t_a_volum_lipsa():
    def piete(gol):
        def linie(varf):
            x = [(T0 + i * H, 100.0, 100.5, 99.5, 100.1, 100.0) for i in range(400)]
            if varf: x[290] = (*x[290][:5], gol); x[300] = (T0 + 300 * H, 100.0, 103.0, 99.0, 102.0, 290.0)
            return x
        return {"BTC/USD:USD": linie(False), "AAA/USD:USD": linie(True)}
    v1, v2 = os.path.join(AICI, "h3_extrem.py"), os.path.join(AICI, "h3_extrem_v2.py")
    assert ruleaza(v1, piete(None), "ciclu_h3_rezultat.json")["evenimente_total"] == 1            # greșeala veche, reprodusă
    r = ruleaza(v2, piete(None), "ciclu_h3_v2_rezultat.json"); assert r["numaratoare"] == {"detectii": 0, "interval_extrem_dar_fereastra_de_volum_incompleta": 1}, r["numaratoare"]
    r = ruleaza(v2, piete(0.0), "ciclu_h3_v2_rezultat.json"); assert r["numaratoare"]["detectii"] == 1, r["numaratoare"]
    print("OK   A: volum lipsă = fereastră incompletă (v1 îl lua drept 0 și detecta); zero observat rămâne valid")


def t_b_fara_viitor():
    n = 2400; piete = {"BTC/USD:USD": serie(n, 0)}
    for k in range(24): piete[f"A{k:02d}/USD:USD"] = serie(n, k + 1)
    piete["MOARTA/USD:USD"] = serie(n, 99, pana=1500)
    v1 = ruleaza(os.path.join(AICI, "..", "rev2", "scan_piata.py"), piete, "scan_piata_rezultat.json")
    v2 = ruleaza(os.path.join(AICI, "scan_piata_v2.py"), piete, "scan_piata_v2_rezultat.json")
    assert v1["piete"] == 25 and v2["piete"] == 26                                              # v1 știe din viitor că piața dispare
    assert sum(x["iesire_la_ultima_inchidere"] for x in v2["dezvoltare_toate"].values()) > 0
    for x in v2["control_granita_72h"].values(): assert x is None or x["iesire"] is None or x["iesire"] < x["sfarsit_perioada"], x
    t = v2["toate_pe_cele_trei_perioade"]; assert v2["neevaluabile_in_cel_putin_o_perioada"] == sorted(k for k, v in t.items() if None in v) and any("h72" in k for k in v2["neevaluabile_in_cel_putin_o_perioada"])
    print("OK   B: universul nu folosește viitorul; piața dispărută e urmărită până la ultima închidere; granițe respectate; neevaluabilele sunt numite")


if __name__ == "__main__":
    t_a_volum_lipsa(); t_b_fara_viitor(); print("REZULTAT: TOATE OK")
