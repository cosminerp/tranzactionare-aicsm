"""M42: registrul prospectiv al încasării finanțării — semnul finanțării corect, histerezis, cost din spreadul trecut,
fără privire în viitor, rânduri care nu se rescriu, martori."""
import json
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import finantare_m42 as fm  # noqa: E402

H = fm.H
Z0 = 20_400                                   # o zi UTC oarecare


def baza(cale, zile, piete=20, samanta=5, strica_dupa_zi=None, rata_mare=0.0005):
    """Lumânări orare plate (prețul nu se mișcă) + finanțare: piața S0 are rată foarte pozitivă (longurile plătesc), S1 foarte
    negativă, restul aproape zero; spread 2 pb peste tot. Cu strica_dupa_zi, „viitorul” se schimbă după acea zi."""
    con = sqlite3.connect(cale)
    con.executescript("""CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE IF NOT EXISTS funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));""")
    rnd = random.Random(samanta); c_rows, f_rows, s_rows = [], [], []
    for i in range(piete):
        for h in range(zile * 24):
            ts = (Z0 * 24 + h) * H
            zi = ts // fm.ZI
            p = 100.0 * (3 if strica_dupa_zi is not None and zi > Z0 + strica_dupa_zi else 1)
            c_rows.append((f"S{i}", ts, p, p, p, p, 1.0))
            r = rata_mare if i == 0 else -rata_mare if i == 1 else i * 1e-8          # restul: aproape zero, ordine fixă
            f_rows.append((f"S{i}", ts, r))
            s_rows.append((f"S{i}", ts, 99.99, 100.01, 0.0002))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", c_rows)
    con.executemany("INSERT OR REPLACE INTO funding VALUES (?,?,?)", f_rows)
    con.executemany("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", s_rows)
    con.commit(); con.close()


def randuri(reg):
    con = sqlite3.connect(reg)
    r = con.execute("SELECT strategie, zi, capital, pnl, pret, finantare, cost FROM fin_zile ORDER BY strategie, zi").fetchall()
    con.close(); return r


def t01_semnul_si_histerezisul():
    f = {f"S{i}": 0.0 for i in range(20)}; f["S0"] = 5e-4; f["S1"] = -5e-4
    p = fm.decide("histerezis", f, {})
    assert p["S0"] < 0 and p["S1"] > 0, p                      # SHORT unde longurile plătesc, LONG unde shorturile plătesc
    assert abs(sum(abs(x) for x in p.values()) - 1) < 1e-9
    f2 = dict(f); f2["S0"] = 0.0; f2["S5"] = 4e-4                 # S0 coboară, dar rămâne în primele 30%? nu: egalitate la 0 → rang ~mijloc → iese
    p2 = fm.decide("histerezis", f2, p)
    assert "S0" not in p2 and p2["S5"] < 0
    g = {f"S{i}": i * 1e-6 for i in range(20)}                    # rang 0,85 → în primele 30% → rămâne SHORT; nu intră nimic nou la 0,85
    ramane = fm.decide("histerezis", g, {"S16": -0.5, "S3": 0.5})
    assert ramane.get("S16", 0) < 0 and ramane.get("S3", 0) > 0
    assert fm.decide("numerar", f, {}) == {}
    z = fm.decide("zilnic", g, {}); assert sum(1 for x in z.values() if x < 0) == 5 and sum(1 for x in z.values() if x > 0) == 4   # rang ≥ 0,8 și ≤ 0,2, ca în studiu
    print("OK   semnul: SHORT la finanțare mare, LONG la finanțare negativă; histerezis: iese abia sub 70% / peste 30%")


def t02_incaseaza_finantarea_si_plateste_costul():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"
    baza(mem, 25)
    fm.pas(mem, reg, acum_ms=(Z0 + 18) * fm.ZI + 5 * H)            # pornire: prima zi = Z0+18, nimic retroactiv
    assert randuri(reg) == []
    fm.pas(mem, reg, acum_ms=(Z0 + 21) * fm.ZI + 5 * H)
    r = {(k, z): (cap, pnl, pret, fn, cst) for k, z, cap, pnl, pret, fn, cst in randuri(reg)}
    assert sorted({z for _, z in r}) == [Z0 + 18, Z0 + 19, Z0 + 20]
    cap, pnl, pret, fn, cst = r[("histerezis", Z0 + 18)]
    assert pret == 0 and fn > 0 and cst > 0                         # prețul plat; finanțarea încasată; costul intrării
    con = sqlite3.connect(reg); w = json.loads(con.execute("SELECT ponderi FROM fin_ponderi WHERE strategie='histerezis' AND zi=?", (Z0 + 18,)).fetchone()[0]); con.close()
    asteptat = fm.CAPITAL * (abs(w["S0"]) + abs(w["S1"])) * 24 * 5e-4     # numai S0 și S1 au rată mare; restul ≈ 0
    assert w["S0"] < 0 and w["S1"] > 0 and abs(fn - asteptat) < 0.5, (fn, asteptat, w)   # restul piețelor: zgomot de ~1e-6/h
    assert abs(cst - fm.CAPITAL * (0.0016 + 0.0002) / 2) < 0.05, cst   # intrarea pe 1× din capital: (16 + 2) pb / 2 = 9 USD
    assert r[("histerezis", Z0 + 19)][4] == 0                       # a doua zi: aceleași poziții, fără cost
    assert all(v[1] == 0 for (k, _), v in r.items() if k == "numerar")
    print(f"OK   încasează {fn:.2f} USD/zi pe 10.000 din cele 2 piețe extreme, plătește intrarea o dată ({cst:.2f} USD), apoi fără cost")


def t03_fara_privire_in_viitor_si_randuri_neschimbate():
    d = tempfile.mkdtemp(); a, b = d + "/a.db", d + "/b.db"
    baza(a, 30); baza(b, 30, strica_dupa_zi=22)
    ra, rb = d + "/ra.db", d + "/rb.db"
    for mem, reg in ((a, ra), (b, rb)):
        fm.pas(mem, reg, acum_ms=(Z0 + 18) * fm.ZI + H)
        fm.pas(mem, reg, acum_ms=(Z0 + 22) * fm.ZI + 2 * H)        # zilele 18–21 scrise înainte de „viitorul” schimbat
    assert randuri(ra) == randuri(rb)
    inainte = randuri(rb)
    fm.pas(b, rb, acum_ms=(Z0 + 26) * fm.ZI + H)
    assert randuri(rb)[:len(inainte)] == inainte or set(inainte) <= set(randuri(rb))   # rândurile scrise nu se rescriu
    con = sqlite3.connect(rb); n = con.execute("SELECT COUNT(*) FROM fin_zile").fetchone()[0]; con.close()
    fm.pas(b, rb, acum_ms=(Z0 + 26) * fm.ZI + 3 * H)
    con = sqlite3.connect(rb); assert con.execute("SELECT COUNT(*) FROM fin_zile").fetchone()[0] == n; con.close()
    print("OK   zilele scrise nu depind de date de după ele și nu se rescriu; al doilea pas în aceeași zi nu scrie nimic")


def t04_fara_spread_nu_intra_si_rezumatul():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"
    baza(mem, 25)
    con = sqlite3.connect(mem); con.execute("DELETE FROM spread_istoric WHERE symbol = 'S0'"); con.commit(); con.close()
    fm.pas(mem, reg, acum_ms=(Z0 + 18) * fm.ZI + H); fm.pas(mem, reg, acum_ms=(Z0 + 21) * fm.ZI + H)
    con = sqlite3.connect(reg); p = json.loads(con.execute("SELECT ponderi FROM fin_ponderi WHERE strategie='histerezis' ORDER BY zi DESC").fetchone()[0]); con.close()
    assert "S0" not in p and p.get("S1", 0) > 0                     # fără cost cunoscut, piața nu intră (nu se ghicește costul)
    rz = fm.rezumat(reg)
    h = [x for x in rz["strategii"] if x["id"] == "histerezis"][0]
    assert h["zile"] == 3 and h["finantare_usd"] > 0 and h["dovedit"] is False and rz["prima_zi"] == (Z0 + 18) * 86400
    print("OK   piață fără spread măsurat nu intră; rezumatul: zile, finanțare, cost, „dovedit” abia după 60 de zile cu t ≥ 2")


def t05_fara_ordine_sau_broker():
    src = Path(fm.__file__).read_text(encoding="utf-8")
    for interzis in ("import requests", "ccxt", "broker", "create_order", "urllib", "socket"):
        assert interzis not in src, interzis
    print("OK   registrul nu are drum spre bursă, broker sau rețea")


if __name__ == "__main__":
    for f in (t01_semnul_si_histerezisul, t02_incaseaza_finantarea_si_plateste_costul, t03_fara_privire_in_viitor_si_randuri_neschimbate,
              t04_fara_spread_nu_intra_si_rezumatul, t05_fara_ordine_sau_broker):
        f()
    print("REZULTAT: TOATE OK")
