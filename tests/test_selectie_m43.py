"""Selecția intrărilor A / B / C și copia de stop (mandatul „Tipare” §3): estimarea dinaintea plafonului, refuzuri decontate
ipotetic, calibrarea C înghețată, copia de stop cu risc inițial egal, calcul o singură dată, citire fără efecte, fir fără browser."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import portofoliu_m15 as P  # noqa: E402
from pariuai import selectie_m43 as S  # noqa: E402

H, M = S.H, S.M
T0 = 1_797_000_000_000 // H * H
ERORI = []
threading.excepthook = lambda a: ERORI.append(repr(a.exc_value))


def baza(cale, n=200, est=None, pnl=None, cu_m43=True, cu_1m=True, sens=1):
    c = sqlite3.connect(cale)
    c.executescript("""CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL,
        target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
        CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));""")
    P.migreaza(c)                                                                 # m23_enet și m43_legatura, ca în aplicație
    for i in range(n):
        e = est[i] if est else -20.0 + (i % 10)
        p = pnl[i] if pnl else (1.0 if i % 2 else -1.5)
        t = T0 + i * H
        why = f"[învățare] [portofoliu] [{'explorare' if i % 3 else 'avantaj'}] LONG (crește): E_net {min(0, e):+.1f} pb, spread 2.0 pb, risc 1 USD"
        c.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i + 1, f"S{i % 5}", "long" if sens > 0 else "short", 1.0, 1, t, 100.0,
                  100.0 * (1 - 0.01 * sens), None, t + 6 * H, 100.0, p, "timp expirat", "simulare", why))
        if cu_m43 and i % 4 == 0:
            c.execute("INSERT INTO m43_legatura VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (f"k{i}", i + 1, f"S{i % 5}", t, t, 1, 1, e, -e, None, None, e, min(0, e), "explorare", 1, t))
        elif i % 4 == 1:
            c.execute("INSERT INTO m23_enet VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (f"m{i}", i + 1, f"S{i % 5}", 1, "explorare", e, None, None, None, None, 0.0002, t))
    if cu_1m:
        for s in range(5):
            for k in range(n * 60 + 7 * 60):
                ts = T0 + k * M
                c.execute("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,1)", (f"S{s}", ts, 100.0, 100.3, 99.7, 100.0))
    c.commit(); c.close()


def t01_estimarea_dinaintea_plafonului_si_lipsurile():
    d = tempfile.mkdtemp(); mem = d + "/m.db"; baza(mem, n=40, cu_1m=False)
    tr = S.tranzactii(sqlite3.connect(mem))
    surse = {t["sursa_est"] for t in tr}
    assert surse == {"înainte de plafon (m43)", "înainte de plafon (m23)", "după plafon (motiv)"}, surse
    t0 = [t for t in tr if t["id"] == 1][0]; assert t0["est_pb"] == -20.0 and t0["sursa_est"].endswith("(m43)")
    t5 = [t for t in tr if t["id"] == 10][0]                                     # i = 9: estimare +… — plafonată la 0 în motiv, m23 o știe
    c = sqlite3.connect(mem); c.execute("UPDATE trades SET why = 'fără estimare' WHERE id = 3"); c.commit(); c.close()
    tr = S.tranzactii(sqlite3.connect(mem)); assert [t for t in tr if t["id"] == 3][0]["est_pb"] is None
    r = S.variante(tr, {"margini": [], "grupe": []})
    assert r["B"]["estimare_lipsa"] == 1 and r["B"]["estimare_dupa_plafon"] > 0
    print("OK   estimarea: m43 → m23 → motiv (marcat „după plafon”); lipsa rămâne lipsă și se numără separat")


def t02_refuzurile_decontate_ipotetic_fara_mutarea_bugetului():
    d = tempfile.mkdtemp(); mem = d + "/m.db"
    est = [-30.0 if i % 2 == 0 else -5.0 for i in range(60)]; pnl = [-2.0 if i % 2 == 0 else 0.5 for i in range(60)]
    baza(mem, n=60, est=est, pnl=pnl, cu_1m=False)
    tr = S.tranzactii(sqlite3.connect(mem))
    for t in tr: t["est_pb"] = est[t["id"] - 1]                                 # toate cu estimarea dinaintea plafonului
    r = S.variante(tr, {"margini": [], "grupe": []})
    A, B = r["A"], r["B"]
    assert B["refuzate"] == 30 and abs(B["pierderi_evitate_usd"] - 60.0) < 1e-9 and B["castiguri_ratate_usd"] == 0
    assert abs((A["net_usd"] + B["efect_fata_de_A_usd"]) - B["net_usd"]) < 1e-6           # B = A fără refuzuri; nimic mutat
    assert B["volum"]["pastrate"] == 30 and B["calitate"]["net_mediu_pb_pastrate"] > B["calitate"]["net_mediu_pb_refuzate"]
    assert r["A"]["exercitii"]["tranzactii"] + r["A"]["avantaj"]["tranzactii"] == 60
    print("OK   B: refuză sub −15 pb; refuzurile decontate cu rezultatul real (evitat 60 USD); B = A − refuzuri; volum și calitate separate")


def t03_calibrarea_c_inghetata_si_testul_dupa_inghetare():
    d = tempfile.mkdtemp(); mem = d + "/m.db"
    est = [float(i % 50) - 25 for i in range(400)]; pnl = [3.0 if e >= 15 else -1.0 for e in est]
    baza(mem, n=400, est=est, pnl=pnl, cu_1m=False)
    F = T0 + 300 * H
    r1 = S.scrie(mem, d, acum_ms=F)
    cal = json.load(open(os.path.join(d, S.CALIBRARE)))
    assert cal["inghetat_la_ms"] == F and cal["grupe"][-1]["accepta"] and not cal["grupe"][0]["accepta"]
    c = sqlite3.connect(mem); c.execute("UPDATE trades SET pnl = -50 WHERE id > 300"); c.commit(); c.close()   # viitorul se schimbă
    r2 = S.scrie(mem, d, acum_ms=F + 200 * H)
    assert json.load(open(os.path.join(d, S.CALIBRARE))) == cal                                 # calibrarea nu se recalculează
    p = r2["ferestre"]["PROSPECTIV"]["variante"]
    assert r2["inghetat_la"] == F and p["A"]["tranzactii"] == 100 and 0 < p["C"]["tranzactii"] < 100
    assert r2["ferestre"]["ISTORIC"]["variante"]["A"]["tranzactii"] == 300
    gol = tempfile.mkdtemp(); baza(gol + "/m.db", n=20, cu_1m=False)
    assert S.scrie(gol + "/m.db", gol, acum_ms=T0 + 30 * H)["ferestre"]["ISTORIC"]["variante"]["C"]["tranzactii"] == 0   # prea puține → numerar
    print("OK   C: calibrarea scrisă o dată, cu ora înghețării; nu se schimbă când se schimbă viitorul; fără destule cazuri → numerar")


def t04_copia_de_stop_risc_egal_si_iesiri():
    t = {"id": 1, "simbol": "S0", "sens": 1, "notional": 1000.0, "intrare": 100.0, "stop": 99.0, "spread": 0.0002}
    drum = [(T0 + k * M, 100.2, 99.5, 100.0) for k in range(10)] + [(T0 + 10 * M, 100.0, 98.9, 99.0)] + [(T0 + k * M, 101.0, 100.0, 101.0) for k in range(11, 360)]
    a, b = S.simuleaza(t, drum, 1.0), S.simuleaza(t, drum, 1.25)
    assert abs(a["risc_initial"] - b["risc_initial"]) < 1e-9 and b["notional"] < a["notional"]
    assert a["motiv"] == "stop" and b["motiv"] == "6 h"                         # 98,9 atinge stopul la 99, nu și la 98,75
    cst = 2 * (S.FEE + S.SLIP) + 0.0002
    assert abs(a["pnl"] - (1000 * (99 * (1 - S.SLIP) / 100 - 1) - 1000 * cst)) < 1e-9
    assert abs(b["pnl"] - (b["notional"] * (101 / 100 - 1) - b["notional"] * cst)) < 1e-9
    d = tempfile.mkdtemp(); mem = d + "/m.db"; baza(mem, n=30)
    r = S.scrie(mem, d, acum_ms=T0 + 40 * H); n1 = r["ferestre"]["ISTORIC"]["stop"]["tranzactii"]
    c = sqlite3.connect(mem); c.execute("UPDATE candles_1m SET l = 50"); c.commit(); c.close()
    r2 = S.scrie(mem, d, acum_ms=T0 + 41 * H)
    assert n1 > 0 and r2["ferestre"]["ISTORIC"]["stop"]["original_usd"] == r["ferestre"]["ISTORIC"]["stop"]["original_usd"]   # calculat o singură dată
    print("OK   copia de stop: risc inițial egal, mărime redusă; stop la primul minut care îl atinge (cu alunecare), altfel 6 h; păstrată după calcul")


def t05_citirea_paginii_fara_efecte_si_firul():
    d = tempfile.mkdtemp()
    assert "în așteptare" in S.raspuns(d)["stare"] and not os.listdir(d)
    mem = d + "/m.db"; baza(mem, n=30, cu_1m=False)
    class St:
        path = mem; jurnal = []
        def log(self, m, n): self.jurnal.append((m, n))
    class Mot: store = St()
    o = threading.Event(); f = threading.Thread(target=S.ruleaza, args=(Mot(), d), kwargs={"perioada_s": 0.05, "oprire": o}, daemon=True)
    f.start(); o.wait(0.5); o.set(); f.join(5)
    assert os.path.exists(os.path.join(d, S.FISIER)) and S.raspuns(d)["versiune"] == S.VERSIUNE
    Mot.store.path = d + "/lipsa.db"; o2 = threading.Event()
    f2 = threading.Thread(target=S.ruleaza, args=(Mot(), d), kwargs={"perioada_s": 0.05, "oprire": o2}, daemon=True)
    f2.start(); o2.wait(0.3); o2.set(); f2.join(5)
    assert Mot.store.jurnal and Mot.store.jurnal[0][1] == "warn" and not f2.is_alive()
    print("OK   pagina doar citește; firul scrie fără browser; o eroare se notează local, firul nu cade")


def t06_notarea_deciziei_si_fara_drum_spre_bursa():
    c = sqlite3.connect(":memory:"); P.migreaza(c)
    col = [r[1] for r in c.execute("PRAGMA table_info(m43_legatura)")]
    src = Path(P.__file__).read_text(encoding="utf-8")
    assert len(col) == 16 and src.count("INSERT OR IGNORE INTO m43_legatura VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)") == 1
    assert "self._propus = {(x.symbol, int(x.bara_ts)): int(x.side)" in src
    e = (Path(P.__file__).parent / "engine.py").read_text(encoding="utf-8"); assert '("selectie_m43", "SELECTIE_M43", "selectie-m43")' in e
    s = Path(S.__file__).read_text(encoding="utf-8")
    for x in ("ccxt", "create_order", "urllib", "socket", "requests", "b.open(", "INSERT INTO trades", "UPDATE trades"):
        assert x not in s, x
    print("OK   legătura deciziei: 16 câmpuri, cheia intenției; modulul nu scrie în trades și nu are drum spre bursă")


if __name__ == "__main__":
    for f in (t01_estimarea_dinaintea_plafonului_si_lipsurile, t02_refuzurile_decontate_ipotetic_fara_mutarea_bugetului,
              t03_calibrarea_c_inghetata_si_testul_dupa_inghetare, t04_copia_de_stop_risc_egal_si_iesiri, t05_citirea_paginii_fara_efecte_si_firul,
              t06_notarea_deciziei_si_fara_drum_spre_bursa):
        f()
    assert not ERORI, ERORI
    print("REZULTAT: TOATE OK")
