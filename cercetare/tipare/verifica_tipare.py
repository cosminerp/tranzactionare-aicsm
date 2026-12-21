"""Recalculare pe agregatele GitHub și probe pe baze sintetice, doar în directoare temporare.
Din rădăcina copiei de studiu c72bc697, python -B ../verifica_tipare.py
Python 3.10+, numai biblioteca standard. Nu pornește aplicația.
"""
import csv
import hashlib
import json
import math
import sqlite3
import sys
import tempfile
from collections import defaultdict
from contextlib import closing
from pathlib import Path

ROOT = Path.cwd()
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT))
from pariuai import finantare_m42 as m


def citeste(nume):
    p = ROOT / "cercetare" / nume
    print(nume, hashlib.sha256(p.read_bytes()).hexdigest())
    with p.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f)) if p.suffix == ".csv" else json.load(f)


def rezumat():
    d = citeste("scalp/comparatie.csv")
    raw = citeste("scalp/studiu_dovada_rezultat.json")
    test = citeste("strategii/descoperire.csv")
    print("Rânduri:", len(d), "| Variante etapa 1:", len(test), "| t maxim:", max(float(x["t"]) for x in test))
    print("Tabel istoric. Ordine: dezvoltare, [calibrare la crypto], evaluare, final.")
    for scara in ("1_minut", "5_minute", "1_ora", "nasdaq_1h", "nasdaq_5m"):
        fer = ["dezvoltare", "evaluare", "final"]
        if not scara.startswith("nasdaq"):
            fer.insert(1, "calibrare")
        grup = defaultdict(dict)
        for r in d:
            p = r["perioada"]
            if r["scara"] != scara or p not in fer:
                continue
            k = (r["regula_sau_politica"], r["directie"], r["executie_sau_martor"])
            assert p not in grup[k]
            grup[k][p] = r
        bune = {}
        for k, g in grup.items():
            if all(p in g and g[p]["net_pb"] != "" and math.isfinite(float(g[p]["net_pb"])) for p in fer):
                bune[k] = [float(g[p]["net_pb"]) for p in fer]
        print(scara, "complete", len(bune), "medie >0 în toate", sum(min(v)>0 for v in bune.values()),
              "și după încă 5 pb", sum(min(v)>5 for v in bune.values()))
        if scara not in ("1_ora", "nasdaq_1h"):
            continue
        for cod, h in [("H1V", 1), ("H1", 1), ("H1V", 5), ("R04", 2)]:
            k = (cod, "SHORT", "orizont_" + str(h))
            rr = [grup[k][p] for p in fer]
            n = sum(int(r["tranzactii"]) for r in rr)
            avg = sum(float(r["net_total_pb"]) for r in rr)/n
            print("  ", k, "n", [r["tranzactii"] for r in rr], "net pb", bune[k], "medie ponderată pb", round(avg, 3))
            if scara == "nasdaq_1h" and cod == "H1V" and h == 1:
                for r in rr:
                    a = raw["reguli_cu_final"][scara]["reguli"][cod][r["perioada"]]["S"]["orizont_1"]
                    assert [float(r[c]) for c in ("tranzactii", "brut_pb", "net_pb", "corecte_pct", "t_pe_zile", "net_total_pb")] == a
                print("   Procent BRUT pozitiv", [r["corecte_pct"] for r in rr], "t pe zile", [r["t_pe_zile"] for r in rr])
                print("   1 pb cost inițial. La +5 pb suplimentar:", round(avg-5, 3), "pb. La +10 pb:", round(avg-10, 3), "pb.")
    print("Atenție: selecție retrospectivă pe agregate. Costuri modelate. Fără concluzie de tranzacționare.")
    print("Reconciliere aritmetică pe cifrele rotunjite din cercetare/strategii/raport.md:")
    print("M42 66 zile: componente", 1313-42-926, "USD. 2,89% din 10.000 =", round(m.CAPITAL*.0289,2),
          "USD. Diferență neexplicată", round(1313-42-926-m.CAPITAL*.0289,2), "USD.")
    print("Cont 6–21 decembrie: rezultate LONG + SHORT", -869+32,
          "USD. Grupe estimare netă", -607+6, "USD. De reconciliat:", abs((-869+32)-(-607+6)), "USD.")


def proba_m42():
    # Instalare la 21 UTC. Preț constant. Rata orară a fiecărui contract e aceeași toată ziua.
    # Timpul pentru care puteam primi finanțare după pornire este cel mult 3 h.
    with tempfile.TemporaryDirectory() as d:
        db, reg = Path(d)/"piata.db", Path(d)/"sim.db"
        z = 20400
        rate = {f"S{i}": (0.0005 if i==0 else -0.0005 if i==1 else i*1e-8) for i in range(20)}
        with closing(sqlite3.connect(db)) as c:
            c.executescript("""
            CREATE TABLE candles(symbol TEXT,ts INTEGER,c REAL);
            CREATE TABLE funding(symbol TEXT,ts INTEGER,rate REAL);
            CREATE TABLE spread_istoric(symbol TEXT,ts INTEGER,spread REAL);
            """)
            for h in range(-72, 72):
                t = z*m.ZI + h*m.H
                c.executemany("INSERT INTO candles VALUES(?,?,100)", [(s,t) for s in rate])
                c.executemany("INSERT INTO funding VALUES(?,?,?)", [(s,t,r) for s,r in rate.items()])
                c.executemany("INSERT INTO spread_istoric VALUES(?,?,0.0002)", [(s,t) for s in rate])
            c.commit()
        m.pas(db, reg, acum_ms=z*m.ZI + 21*m.H)
        m.pas(db, reg, acum_ms=(z+1)*m.ZI + m.H)
        with closing(sqlite3.connect(reg)) as r:
            w = json.loads(r.execute("SELECT ponderi FROM fin_ponderi WHERE zi=? AND strategie='histerezis'", (z,)).fetchone()[0])
            row = r.execute("SELECT pnl, pret, finantare, cost FROM fin_zile WHERE zi=? AND strategie='histerezis'", (z,)).fetchone()
        print("SINTETIC. M42, 10.000 USD, preț plat, pornire 21:00 UTC, numai intrarea este taxată.")
        if row:
            pnl, pret, fin, cost = row
            taxa = m.CAPITAL * sum(abs(x) for x in w.values()) * (m.COST_FIX+.0002)/2
            flux_ora = -m.CAPITAL*sum(x*rate[s] for s,x in w.items())
            print("Înregistrat", round(pnl,4), "USD. 24h", round(24*flux_ora-taxa,4), "USD. 3h accesibile", round(3*flux_ora-taxa,4), "USD.")
            print("Diferența componentelor față de PnL:", round(pret+fin-cost-pnl,6), "USD.")
            print("Expunere netă la preț", round(sum(w.values())*100,3), "% din capital, brută", round(sum(map(abs,w.values()))*100,3), "%.")
            print("Componente reconciliate la cent:", abs(pret+fin-cost-pnl) < 0.01)
            print("Ore dinaintea pornirii incluse:", abs(pnl-(24*flux_ora-taxa)) < 1e-5)
        else:
            print("Prima zi parțială nu a fost decontată.")
        # O zi completă cu rate, dar fără niciun preț. Un rezultat definitiv ar fi neverificabil.
        with closing(sqlite3.connect(db)) as c:
            c.execute("DELETE FROM candles WHERE ts>=? AND ts<?", ((z+1)*m.ZI,(z+2)*m.ZI))
            c.commit()
        m.pas(db, reg, acum_ms=(z+2)*m.ZI+m.H)
        with closing(sqlite3.connect(reg)) as r:
            row=r.execute("SELECT pnl, pret, piete FROM fin_zile WHERE zi=? AND strategie='histerezis'",(z+1,)).fetchone()
        print("Zi fără prețuri, rezultat înscris (pnl, componenta de preț, piețe):", row)
        print("Nicio cifră din această probă sintetică nu reprezintă profitul contului.")


if __name__ == "__main__":
    rezumat()
    proba_m42()
