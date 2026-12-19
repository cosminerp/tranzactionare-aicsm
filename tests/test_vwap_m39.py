"""M39: registrul „VWAP + trend, stop și țintă fixe” — nimic retroactiv, pas cu pas = dintr-o bucată, rânduri care nu se rescriu, martor corect."""
import random
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import vwap_m39 as vw  # noqa: E402

T0 = 20_000 * vw.ZI


def baza(cale, zile, piete=8, samanta=5, trend=True, strica_de_la=None, numai_in_sus=False):
    """Lumânări de 1 minut sintetice; cu trend=True fiecare zi are o direcție."""
    con = sqlite3.connect(cale)
    con.execute("CREATE TABLE IF NOT EXISTS candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    rnd = random.Random(samanta)
    rows = []
    for i in range(piete):
        p = 100.0
        for d in range(zile):
            drift = rnd.choice((-1, 1)) * 0.00008 if trend else 0.0
            for m in range(1440):
                o = p
                if numai_in_sus:                           # preț care doar urcă, fără fitile: un ordin limită de cumpărare nu se mai execută
                    p *= 1 + 0.0005 + abs(rnd.gauss(0, 0.00005))
                    h, l, c = p, o, p
                else:
                    p *= 1 + drift + rnd.gauss(0, 0.0008)
                    h, l, c = max(o, p) * 1.0002, min(o, p) * 0.9998, p
                ts = T0 + (d * 1440 + m) * vw.MIN
                if strica_de_la is not None and ts >= strica_de_la:
                    o, h, l, c = o * 3, h * 3, l * 3, c * 3
                rows.append((f"S{i}/USD:USD", ts, o, h, l, c, 1.0 + rnd.random()))
    con.executemany("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)", rows)
    con.commit(); con.close()


def tranzactii(reg):
    con = sqlite3.connect(reg)
    r = con.execute("SELECT carte, simbol, sens, ts_intrare, ts_iesire, round(intrare, 8), round(iesire, 8), round(net_usd, 6), cum FROM vwap_tranzactii ORDER BY id").fetchall()
    con.close()
    return r


def main():
    d = Path(tempfile.mkdtemp())
    mem = d / "memorie.db"
    baza(mem, 6)
    start = T0 + 2 * vw.ZI + 37 * vw.MIN
    sfarsit = T0 + 6 * vw.ZI - 5 * vw.MIN

    # 1. pornirea nu scrie nimic retroactiv
    a = d / "a.db"
    assert vw.pas(mem, a, start).get("pornit") is True
    assert tranzactii(a) == [], "la pornire nu există tranzacții"
    assert vw.pas(mem, a, start)["tranzactii_noi"] == 0, "al doilea apel în același minut nu face nimic"

    # 2. dintr-o bucată
    vw.pas(mem, a, sfarsit)
    ta = tranzactii(a)
    assert len(ta) > 40, f"prea puține tranzacții în probă: {len(ta)}"
    assert all(x[3] >= start for x in ta), "nicio intrare înainte de pornire"
    assert vw.pas(mem, a, sfarsit)["tranzactii_noi"] == 0 and tranzactii(a) == ta, "idempotent"

    # 3. pas cu pas (din 17 în 17 minute, apoi neregulat) dă exact aceleași tranzacții
    b = d / "b.db"
    vw.pas(mem, b, start)
    t = start
    rnd = random.Random(1)
    while t < sfarsit:
        t = min(sfarsit, t + rnd.choice((1, 2, 17, 30, 61, 240, 1500)) * vw.MIN)
        vw.pas(mem, b, t)
    assert tranzactii(b) == ta, "adus la zi pe bucăți = adus la zi dintr-o dată"

    # 4. fără privire în viitor: schimbarea prețurilor de după un moment nu atinge ce s-a închis înainte
    mem2 = d / "memorie2.db"
    taie = T0 + 4 * vw.ZI + 600 * vw.MIN
    baza(mem2, 6, strica_de_la=taie)
    c = d / "c.db"
    vw.pas(mem2, c, start); vw.pas(mem2, c, sfarsit)
    inainte = [x for x in ta if x[4] < taie]
    assert inainte and [x for x in tranzactii(c) if x[4] < taie] == inainte, "trecutul nu depinde de viitor"

    # 5. regulile: cel mult MAX_POZ odată, mărime cel mult cât capitalul, raport 1 la 1,5, martorul e oglinda
    con = sqlite3.connect(a)
    for carte in vw.CARTI:
        ev = []
        for ti, te in con.execute("SELECT ts_intrare, ts_iesire FROM vwap_tranzactii WHERE carte = ?", (carte,)):
            ev += [(ti, 1), (te, -1)]
        deschise = varf = 0
        for _t, k in sorted(ev, key=lambda x: (x[0], x[1])):
            deschise += k; varf = max(varf, deschise)
        assert varf <= vw.MAX_POZ, f"{carte}: {varf} poziții odată"
    for sens, intr, ies, notional, cum in con.execute("SELECT sens, intrare, iesire, notional, cum FROM vwap_tranzactii WHERE carte = 'clip'"):
        assert notional <= vw.CAPITAL * 1.5, "mărimea nu depășește capitalul registrului"
    st = con.execute("SELECT AVG(ABS(iesire / intrare - 1)) FROM vwap_tranzactii WHERE cum = 'stop'").fetchone()[0]
    ti = con.execute("SELECT AVG(ABS(iesire / intrare - 1)) FROM vwap_tranzactii WHERE cum = 'țintă'").fetchone()[0]
    assert st and ti and abs(ti / st - 1.5) < 0.2, f"raport țintă/stop {ti / st:.2f}"
    # cartea „pe dos, cu limită”: aceleași semnale, sens opus față de cartea cu limită
    n_il = con.execute("SELECT COUNT(*) FROM vwap_tranzactii WHERE carte = 'invers_limita'").fetchone()[0]
    assert n_il > 20, f"prea puține tranzacții pe dos cu limită: {n_il}"
    for sym, sens, ts_i, intr in con.execute("SELECT simbol, sens, ts_intrare, intrare FROM vwap_tranzactii WHERE carte = 'invers_limita'").fetchall():
        mc = sqlite3.connect(mem)
        o, h, l = mc.execute("SELECT o, h, l FROM candles_1m WHERE symbol = ? AND ts = ?", (sym, ts_i)).fetchone()
        mc.close()
        assert (l < intr) if sens > 0 else (h > intr), "și pe dos, ordinul limită se execută numai dacă prețul trece de el"
    prima_clip = con.execute("SELECT simbol, sens, ts_intrare FROM vwap_tranzactii WHERE carte = 'clip' ORDER BY ts_intrare, simbol LIMIT 1").fetchone()
    prima_inv = con.execute("SELECT simbol, sens, ts_intrare FROM vwap_tranzactii WHERE carte = 'invers' ORDER BY ts_intrare, simbol LIMIT 1").fetchone()
    assert prima_clip[0] == prima_inv[0] and prima_clip[2] == prima_inv[2] and prima_clip[1] == -prima_inv[1], "martorul intră odată cu regula, pe dos"
    con.close()

    # 5b. cartea cu ordine limită: intră numai la prețul ordinului, după ce a fost pus, și plătește costul mic unde se cuvine
    con = sqlite3.connect(a)
    lim = con.execute("SELECT simbol, sens, ts_intrare, intrare, iesire, notional, cost_usd, cum FROM vwap_tranzactii WHERE carte = 'limita'").fetchall()
    assert len(lim) > 20, f"prea puține tranzacții cu ordin limită: {len(lim)}"
    mem_con = sqlite3.connect(mem)
    for sym, sens, ts_i, intr, ies, notional, cost, cum in lim:
        o, h, l = mem_con.execute("SELECT o, h, l FROM candles_1m WHERE symbol = ? AND ts = ?", (sym, ts_i)).fetchone()
        assert (l < intr) if sens > 0 else (h > intr), "ordinul limită se execută numai dacă prețul trece de el"
        semnal = mem_con.execute("SELECT 1 FROM candles_1m WHERE symbol = ? AND ts < ? AND ts >= ? AND ABS(c - ?) < 1e-9 AND (ts / 60000) % 30 = 29",
                                 (sym, ts_i, ts_i - vw.VALABIL_MIN * vw.MIN, intr)).fetchone()
        assert semnal, "prețul de intrare este închiderea minutului de semnal, cu cel mult 5 minute înainte"
        asteptat = notional * (vw.COST_LIMITA + (vw.COST_LIMITA if cum == "țintă" else vw.COST))
        assert abs(cost - asteptat) < 1e-6, "cost mic la limită, cost întreg la stop și la sfârșit de zi"
    mem_con.close()
    meta = dict(con.execute("SELECT cheie, valoare FROM vwap_meta").fetchall())
    assert int(meta["limita_puse"]) >= int(meta["limita_executate"]) >= len(lim), "nu orice ordin pus se execută"
    con.close()
    # un preț care fuge de ordin: cartea la piață intră, cartea cu limită rămâne pe dinafară (și nu inventează execuții)
    mem3 = d / "memorie3.db"
    baza(mem3, 4, piete=3, numai_in_sus=True)
    f = d / "f.db"
    vw.pas(mem3, f, T0 + 2 * vw.ZI + 37 * vw.MIN); vw.pas(mem3, f, T0 + 4 * vw.ZI - 5 * vw.MIN)
    rf = vw.rezumat(f)
    assert next(x for x in rf["carti"] if x["id"] == "clip")["tranzactii"] > 0, "la piață se intră"
    assert rf["limita_puse"] > 0 and rf["limita_executate"] == 0, (rf["limita_puse"], rf["limita_executate"])
    assert next(x for x in rf["carti"] if x["id"] == "limita")["tranzactii"] == 0, "ordin neatins = nicio tranzacție"

    # 6. pe zile cu trend plantat regula iese pe plus brut, iar martorul pe minus; costul se scade
    r = vw.rezumat(a)
    cl = next(x for x in r["carti"] if x["id"] == "clip"); inv = next(x for x in r["carti"] if x["id"] == "invers")
    assert cl["brut_usd"] > 0 > inv["brut_usd"], (cl["brut_usd"], inv["brut_usd"])
    assert cl["cost_usd"] > 0 and abs(cl["net_usd"] - (cl["brut_usd"] - cl["cost_usd"])) < 0.05
    assert abs(cl["capital"] - (vw.CAPITAL + cl["net_usd"])) < 0.05, "capitalul = start + net"
    assert cl["dovedit"] is False, "4 zile nu sunt dovadă"

    # 7. fără tabelul de minute: nu crapă, nu inventează
    gol = d / "gol.db"; sqlite3.connect(gol).close()
    e = d / "e.db"
    vw.pas(gol, e, start); assert vw.pas(gol, e, sfarsit)["tranzactii_noi"] == 0
    print("OK test_vwap_m39")


if __name__ == "__main__":
    main()
