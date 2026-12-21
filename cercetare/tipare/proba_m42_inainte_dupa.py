"""Mandatul „Tipare” 21.12 §2 — aceeași probă sintetică pe M42 (vechi) și pe finanțarea v2 (nou). Numai directoare temporare,
numai biblioteca standard, fără rețea. Din rădăcina depozitului:  python -B cercetare/tipare/proba_m42_inainte_dupa.py
Aserțiunile de la final eșuează pe versiunea veche și trec pe cea nouă."""
import json, sqlite3, sys, tempfile
from contextlib import closing
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.cwd()))
from pariuai import finantare_m42 as vechi, finantare_v2 as nou

H, ZI = 3_600_000, 86_400_000
Z = 20400 * ZI
RATE = {f"S{i}": (0.0005 if i == 0 else -0.0005 if i == 1 else i * 1e-8) for i in range(20)}


def baza(cale, fara_pret_zi=None):
    with closing(sqlite3.connect(cale)) as c:
        c.executescript("""CREATE TABLE candles(symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL);
            CREATE TABLE funding(symbol TEXT, ts INTEGER, rate REAL);
            CREATE TABLE spread_istoric(symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL);""")
        for h in range(-16 * 24, 4 * 24):
            t = Z + h * H
            if fara_pret_zi is None or not (fara_pret_zi - H <= t < fara_pret_zi + ZI):
                c.executemany("INSERT INTO candles VALUES(?,?,100,100,100,100,1)", [(s, t) for s in RATE])
            c.executemany("INSERT INTO funding VALUES(?,?,?)", [(s, t, r) for s, r in RATE.items()])
            c.executemany("INSERT INTO spread_istoric VALUES(?,?,99.99,100.01,0.0002)", [(s, t) for s in RATE])
        c.commit()


def inainte():
    out = {}
    with tempfile.TemporaryDirectory() as d:
        db, reg = Path(d) / "p.db", Path(d) / "r.db"; baza(db)
        vechi.pas(db, reg, acum_ms=Z + 21 * H); vechi.pas(db, reg, acum_ms=Z + ZI + H)
        with closing(sqlite3.connect(reg)) as r:
            pnl, pret, fin, cost = r.execute("SELECT pnl, pret, finantare, cost FROM fin_zile WHERE zi=? AND strategie='histerezis'", (Z // ZI,)).fetchone()
        out["ziua_pornirii_numarata"] = True; out["pnl_ziua_pornirii"] = round(pnl, 4); out["diferenta_componente"] = round(pret + fin - cost - pnl, 6)
        db2, reg2 = Path(d) / "p2.db", Path(d) / "r2.db"; baza(db2, fara_pret_zi=Z + 2 * ZI)       # pozițiile există; ziua următoare n-are prețuri
        vechi.pas(db2, reg2, acum_ms=Z + 21 * H); vechi.pas(db2, reg2, acum_ms=Z + 3 * ZI + H)
        with closing(sqlite3.connect(reg2)) as r:
            out["zi_fara_preturi"] = r.execute("SELECT pnl, pret, piete FROM fin_zile WHERE zi=? AND strategie='histerezis'", ((Z + 2 * ZI) // ZI,)).fetchone()
    return out


def dupa():
    out = {}
    def ruleaza(db, reg, pana):
        t = Z + 21 * H
        while t <= pana: nou.pas(db, reg, acum_ms=t, proprietar="proba"); t += 5 * 60_000
    with tempfile.TemporaryDirectory() as d:
        db, reg = Path(d) / "p.db", Path(d) / "r.db"; baza(db); ruleaza(db, reg, Z + 2 * ZI + 10 * 60_000)
        with closing(sqlite3.connect(reg)) as r:
            zile = r.execute("SELECT zi, stare, capital_inceput, capital_sfarsit, pret, finantare, cost FROM f2_zile WHERE strategie='A2' ORDER BY zi").fetchall()
            num = r.execute("SELECT numerar FROM f2_cont WHERE strategie='A2'").fetchone()[0]
            poz = r.execute("SELECT SUM(cantitate * pret_marcat) FROM f2_pozitii WHERE strategie='A2'").fetchone()[0] or 0
        out["ziua_pornirii_numarata"] = any(z[0] == Z for z in zile)
        z1 = [z for z in zile if z[0] == Z + ZI][0]
        out["prima_zi"] = {"stare": z1[1], "rezultat": round(z1[3] - z1[2], 4), "finantare": round(z1[5], 4), "cost": round(z1[6], 4)}
        out["diferenta_componente"] = round(z1[4] + z1[5] - z1[6] - (z1[3] - z1[2]), 6)
        out["diferenta_cont_vs_zile"] = round(num + poz - zile[-1][3], 6)
        db2, reg2 = Path(d) / "p2.db", Path(d) / "r2.db"; baza(db2, fara_pret_zi=Z + 2 * ZI); ruleaza(db2, reg2, Z + 3 * ZI + 10 * 60_000)
        with closing(sqlite3.connect(reg2)) as r:
            out["zi_fara_preturi"] = r.execute("SELECT stare, lacune FROM f2_zile WHERE zi=? AND strategie='A2' ORDER BY revizie DESC", (Z + 2 * ZI,)).fetchone()
        db3, reg3 = Path(d) / "p3.db", Path(d) / "r3.db"; baza(db3, fara_pret_zi=Z + ZI); ruleaza(db3, reg3, Z + 2 * ZI + 10 * 60_000)
        with closing(sqlite3.connect(reg3)) as r:
            out["executie_fara_cotatii"] = r.execute("SELECT stare FROM f2_zile WHERE zi=? AND strategie='A2'", (Z + ZI,)).fetchone()
    return out


if __name__ == "__main__":
    a, b = inainte(), dupa()
    print("ÎNAINTE (finantare_m42):", json.dumps(a, ensure_ascii=False))
    print("DUPĂ    (finantare_v2): ", json.dumps(b, ensure_ascii=False)[:600])
    verificari = {
        "ziua pornirii nu se numără": (not a["ziua_pornirii_numarata"], not b["ziua_pornirii_numarata"]),
        "componentele = rezultatul, la cent": (abs(a["diferenta_componente"]) < 0.01, abs(b["diferenta_componente"]) < 0.01 and abs(b["diferenta_cont_vs_zile"]) < 0.01),
        "zi fără prețuri ≠ rezultat final": (a["zi_fara_preturi"] is None, b["zi_fara_preturi"] is not None and b["zi_fara_preturi"][0] == "provizoriu"
                                              and b["executie_fara_cotatii"][0] == "date insuficiente"),
    }
    for k, (v_vechi, v_nou) in verificari.items():
        print(f"  {k}: vechi {'TRECE' if v_vechi else 'EȘUEAZĂ'} | nou {'TRECE' if v_nou else 'EȘUEAZĂ'}")
    assert all(v for _, v in verificari.values()), "versiunea nouă nu trece"
    assert not any(v for v, _ in verificari.values()), "versiunea veche ar trebui să eșueze"
    print("OK: toate constatările eșuează pe M42 și trec pe v2")
