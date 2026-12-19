"""M38: registrul prospectiv al portofoliului de trend — fără privire în viitor, rânduri care nu se rescriu, martori corecți."""
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import trend_m38 as tr  # noqa: E402

ORA = 3_600_000
T0 = 20_000 * tr.ZI            # o zi UTC oarecare


def baza(cale, zile, piete=24, samanta=3, trend=True, strica_dupa=None):
    """Lumânări orare sintetice; cu trend=True fiecare piață are tendințe de ~25 de zile."""
    con = sqlite3.connect(cale)
    con.execute("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    rnd = random.Random(samanta)
    rows = []
    for i in range(piete):
        p, drift = 100.0, 0.0
        for h in range(zile * 24):
            if h % (24 * 25) == 0:
                drift = rnd.choice((-1, 1)) * 0.0006 if trend else 0.0
            p *= 1 + drift + rnd.gauss(0, 0.004)
            c = p
            if strica_dupa is not None and h >= strica_dupa * 24:
                c = p * 3                                  # „viitorul” schimbat, pentru proba fără privire înainte
            rows.append((f"S{i}", T0 + h * ORA, c, c, c, c, 1.0))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()


def zile_scrise(reg):
    con = sqlite3.connect(reg)
    r = con.execute("SELECT strategie, zi, capital, pnl FROM trend_zile ORDER BY strategie, zi").fetchall()
    con.close()
    return r


def main():
    with tempfile.TemporaryDirectory() as d:
        mem, reg = Path(d) / "m.db", Path(d) / "t.db"
        baza(mem, 200)
        zi = lambda n: (T0 // tr.ZI + n) * tr.ZI + 5 * ORA          # ora 05:00 UTC a zilei n
        # 1. pornirea nu scrie nimic retroactiv: prima zi numărată e cea în curs
        r = tr.pas(mem, reg, zi(100))
        assert r["scrise"] == 0 and not zile_scrise(reg), r
        rez = tr.rezumat(reg)
        assert rez["prima_zi"] == (T0 // tr.ZI + 100) * 86400 and all(s["zile"] == 0 for s in rez["strategii"]), rez["prima_zi"]
        assert next(s for s in rez["strategii"] if s["id"] == "trend")["pozitii"] > 0, "pozițiile de acum se văd din prima zi"
        assert next(s for s in rez["strategii"] if s["id"] == "numerar")["pozitii"] == 0
        # fiecare strategie ține tot capitalul în poziții
        for s in rez["strategii"]:
            if s["id"] != "numerar":
                assert abs(s["expunere_usd"] - tr.CAPITAL) < 1, (s["id"], s["expunere_usd"])
        # o versiune nouă a regulilor reface pozițiile afișate, fără să atingă zilele scrise
        con = sqlite3.connect(reg); con.execute("UPDATE trend_meta SET valoare = 'veche' WHERE cheie = 'versiune'")
        con.execute("UPDATE trend_ponderi SET ponderi = '{}'"); con.commit(); con.close()
        tr.pas(mem, reg, zi(100))
        assert next(s for s in tr.rezumat(reg)["strategii"] if s["id"] == "trend")["pozitii"] > 0
        # 2. zilele se scriu pe măsură ce se încheie; un rând scris nu se mai schimbă
        tr.pas(mem, reg, zi(101))
        a = zile_scrise(reg)
        assert {x[1] for x in a} == {T0 // tr.ZI + 100} and len(a) == len(tr.STRATEGII), a
        tr.pas(mem, reg, zi(101))
        assert zile_scrise(reg) == a, "idempotent"
        tr.pas(mem, reg, zi(190))
        b = zile_scrise(reg)
        assert [x for x in b if x[1] == T0 // tr.ZI + 100] == a, "rândul vechi a rămas neschimbat"
        assert len({x[1] for x in b}) == 90, len({x[1] for x in b})
        # 3. martorii: numerarul rămâne fix; pe piețe cu trend adevărat, trendul câștigă și bate „mereu LONG”
        rez = {s["id"]: s for s in tr.rezumat(reg)["strategii"]}
        assert rez["numerar"]["capital"] == tr.CAPITAL and rez["numerar"]["total_pct"] == 0
        assert rez["trend"]["total_pct"] > 5 and rez["trend"]["total_pct"] > rez["long"]["total_pct"], (rez["trend"]["total_pct"], rez["long"]["total_pct"])
        assert rez["trend"]["scor_t"] and rez["trend"]["dovedit"], rez["trend"]
        # 4. fără privire în viitor: schimb toate prețurile de după ziua 150 și refac registrul de la zero până la ziua 150
        mem2, reg2, reg3 = Path(d) / "m2.db", Path(d) / "t2.db", Path(d) / "t3.db"
        baza(mem2, 200, strica_dupa=150)
        for n in (100, 150):
            tr.pas(mem, reg3, zi(n))
            tr.pas(mem2, reg2, zi(n))
        x, y = zile_scrise(reg3), zile_scrise(reg2)
        assert len(x) == 50 * len(tr.STRATEGII) and [(s, z, round(c, 6)) for s, z, c, _ in x] == [(s, z, round(c, 6)) for s, z, c, _ in y], "rezultatele până în ziua 150 nu depind de ce urmează"
    # 5. pe zgomot fără trend nu apare „dovedit”
    with tempfile.TemporaryDirectory() as d:
        mem, reg = Path(d) / "m.db", Path(d) / "t.db"
        baza(mem, 200, trend=False, samanta=11)
        zi = lambda n: (T0 // tr.ZI + n) * tr.ZI + 5 * ORA
        tr.pas(mem, reg, zi(100)); tr.pas(mem, reg, zi(195))
        rez = {s["id"]: s for s in tr.rezumat(reg)["strategii"]}
        assert not rez["trend"]["dovedit"], rez["trend"]
    print("OK test_trend_m38")


if __name__ == "__main__":
    main()
