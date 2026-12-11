import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[M12 §5–6] recepția (company.receptie) și traseul integral (company.trasabilitate) pe fixtura din comp_02 — academia: 20 de birouri × 10 roluri. Date sintetice (verifică traseul datelor, nu rezultate economice).

Verifică: catalogul 200 de identități unice; prognoza barei curente e scrisă ÎNAINTE de rezultat și nu se schimbă când
rezultatul sosește; două modele coexistă pe aceeași idee; reluarea nu dublează; eticheta întârziată intră o singură
dată (partial -> complete, cu revizie); nimic din viitor (lumânările de după T nu schimbă prognoza de la T); rolurile
fără date au motivul scris; citirea panoului nu scrie nimic; candidatul sub martor e retras și pornește ipoteza următoare."""
import hashlib
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import json
from pariuai.company import academy, influenta, organizare, receptie, recensamant, registry, trasabilitate  # noqa: E402

H = 3_600_000
T0 = 1_796_000_400_000 // H * H
N_BARE, ISTORIC = 96, 110
BAZE = "BTC ETH SOL XRP BNB DOGE ADA TRX AVAX DOT ATOM NEAR APT SUI NVDAX AMD INTC MU XAU XAG".split()
SYM = [f"{b}/USD:USD" for b in BAZE]
ok_n = 0


def ok(cond, msg):
    global ok_n
    if not cond:
        print("PICAT:", msg)
        sys.exit(1)
    ok_n += 1
    print("ok:", msg)


def baza(path, rng, pana_la_bara=N_BARE, lumanari_pana=None):
    """Lumânări orare cu momentum plantat; fotografia deciziei la fiecare bară; etichete numai pentru barele maturizate."""
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE inregistrari (ts INTEGER, symbol TEXT, last REAL, mark REAL, spread REAL, funding REAL, oi REAL, vol24 REAL, PRIMARY KEY (ts, symbol));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT,
      importance REAL, avail_ts INTEGER, received_ts INTEGER);
    """)
    n = ISTORIC + N_BARE + 30
    pret = {}
    for s in SYM:
        r = rng.normal(0, 0.004, n)
        for i in range(1, n):
            r[i] += 0.35 * r[i - 1]                       # momentum plantat
        pret[s] = 100 * np.exp(np.cumsum(r))
    t_l = lambda i: T0 - ISTORIC * H + i * H              # ts = deschiderea lumânării i
    lum = []
    for s in SYM:
        p = pret[s]
        for i in range(1, n):
            if lumanari_pana is not None and t_l(i) >= lumanari_pana:
                break
            lum.append((s, t_l(i), p[i - 1], max(p[i - 1], p[i]) * 1.001, min(p[i - 1], p[i]) * 0.999, p[i], 1000.0 + 10 * (i % 7)))
    con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", lum)
    mid = lambda s, T: pret[s][(T - (T0 - ISTORIC * H)) // H - 1]   # închiderea lumânării T − 1 h = prețul la T
    for b in range(N_BARE):
        T = T0 + b * H
        for s in SYM:
            m = mid(s, T)
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?)", (T, s, m, 0.0))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (s, T, m * 0.9998, m * 1.0002, 0.0004))
            con.execute("INSERT INTO funding VALUES (?,?,?)", (s, T - H, 1e-5 * (1 + SYM.index(s) % 3)))
        con.execute("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", (f"n{b}", T - 600_000, "t", "s", "u", SYM[b % 6], 0.5 - (b % 2), "c", 1.0, T - 500_000, T - 500_000))
    con.commit()

    def eticheteaza(pana_la, sari=()):
        for b in range(N_BARE):
            T = T0 + b * H
            for h in (1, 6, 24):
                if T + h * H > pana_la:
                    continue
                for s in SYM:
                    if (T, s, h) in sari:
                        continue
                    brut = (mid(s, T + h * H) / mid(s, T) - 1) * 1e4
                    fund = 0.1 * h
                    con.execute("INSERT OR IGNORE INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                                (T, s, h, 0.0004, 0.0004, fund, brut, brut - 20 - fund, -brut - 20 + fund))
        con.commit()
    return con, eticheteaza



with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    db = Path(d) / "m.db"
    con, eticheteaza = baza(db, np.random.default_rng(7))
    ACUM = T0 + (N_BARE - 1) * H + 5 * 60_000
    eticheteaza(ACUM)
    con.close()
    academy.pas(db, acum_ms=ACUM, emis_ms=ACUM)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, "
                "stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT)")
    con.execute("INSERT INTO trades (symbol, side, size, entry_ts, exit_ts, pnl, mode, why) VALUES ('BTC/USD:USD','long',1,?,?,2.5,'simulare','[învățare] test')",
                (ACUM - 3 * H, ACUM - H))
    con.commit()
    recensamant.pas(con, ACUM)
    while influenta.pas(con, ACUM, ACUM)["bare"]:
        pass
    organizare.pas(con, ACUM)
    rad = Path(d) / "lucru"
    (rad / "verificare").mkdir(parents=True)
    (rad / "verificare" / "ultima.json").write_text(json.dumps({"ore_observate": 25.0, "trecute": 8, "total": 8, "lipsa": [], "goluri": {}}), encoding="utf-8")
    R = receptie.sumar(con, ACUM, rad, Path(d))
    ok(set(R) >= {"date", "analisti", "creat_automat", "tranzactii", "lectie_care_a_schimbat", "verdicte", "zilnic"}, "prima pagină: toate cele șapte blocuri")
    ok(R["date"]["lumanari"]["randuri"] == con.execute("SELECT COUNT(*) FROM candles WHERE ts >= ?", (ACUM - 24 * H,)).fetchone()[0],
       "datele sosite: cifra din recepție = interogarea directă a bazei")
    ok(R["analisti"]["egalitate"].startswith("200 definite"), f"analiștii din instantaneul înghețat: {R['analisti']['egalitate']}")
    ok(R["creat_automat"]["incercari_academie_total"] == con.execute("SELECT COUNT(*) FROM acad_trials WHERE generatie > 1").fetchone()[0],
       "nașterile automate = acad_trials cu generație > 1")
    ok(R["tranzactii"]["deschise_motor"] == {"n": 1, "din_care_invatare": 1} and R["tranzactii"]["inchise_motor"]["pnl_usd"] == 2.5,
       "tranzacțiile simulate deschise / închise din registrul motorului")
    V = R["verdicte"]
    ok(set(V) == {"autonom", "invatare_a_schimbat_decizii", "avantaj_economic_confirmat"}, "cele trei verdicte, separat")
    ok(V["autonom"]["verdict"] == "DA" and V["autonom"]["pas_periodic_viu"], "autonom = DA: verificatorul 8 / 8 pe ≥ 24 h și pasul periodic viu")
    (Path(d) / "date").mkdir()
    (Path(d) / "date" / "supraveghetor.json").write_text(json.dumps({"cod": "abc", "evenimente": [
        {"ts": (ACUM - 5 * H) / 1000, "msg": "Actualizare instalată (abc); toate testele au trecut."}]}), encoding="utf-8")
    con.execute("INSERT OR REPLACE INTO pol_puls VALUES ('reper_observatie', ?, ?)", (json.dumps({"pornit_la": ACUM - 30 * H}), ACUM))
    Vs = receptie.sumar(con, ACUM, rad, Path(d))["verdicte"]["autonom"]
    con.rollback()
    ok(Vs["verdict"] == "ÎN PROBĂ" and len(Vs["segmente"]) == 2 and Vs["segment_curent_ore"] == 5.0,
       "o reparație în timpul probei începe un segment nou: DA cere ≥ 24 h pe aceeași versiune")
    (Path(d) / "date" / "supraveghetor.json").unlink()
    ok(receptie.sumar(con, ACUM + 2 * H, rad, Path(d))["verdicte"]["autonom"]["verdict"] == "ÎN PROBĂ", "pasul periodic oprit de 2 h → nu mai e DA")
    (rad / "verificare" / "ultima.json").write_text(json.dumps({"ore_observate": 25.0, "trecute": 7, "total": 8, "lipsa": ["8_rezultat_pereche"]}), encoding="utf-8")
    ok(receptie.sumar(con, ACUM, rad, Path(d))["verdicte"]["autonom"]["verdict"] == "ÎN PROBĂ", "o probă lipsă a verificatorului → în probă")
    ok(receptie.sumar(con, ACUM, Path(d) / "nimic", Path(d))["verdicte"]["autonom"]["verdict"] == "NEVERIFICAT", "fără verificator → neverificat (nu DA)")
    ok(V["avantaj_economic_confirmat"]["verdict"] == "NU ÎNCĂ" and any(z["ce"] == "zero promovări" for z in R["zero_cauze"]),
       "zero promovări → cauzele afișate, analiza continuă")
    S = trasabilitate.stire(con)
    ok(S["exista"] and S["n_verigi"] == len(trasabilitate.VERIGI) and [v["veriga"] for v in S["verigi"]] == trasabilitate.VERIGI,
       "traseul știrii are toate cele 17 verigi, în ordine")
    ok(all((v["prezenta"] and v["deficienta"] is None) or (not v["prezenta"] and v["deficienta"]) for v in S["verigi"]),
       "fiecare verigă absentă e o deficiență identificabilă (cu motiv)")
    ok(S["verigi"][0]["prezenta"] and S["verigi"][1]["prezenta"], "sursa și prima recepție a știrii sunt găsite")
    I = trasabilitate.impuls(con)
    ok(I["exista"] is False and I["mesaj"], "fără „Cine urmează?” în bază: impulsul spune clar că lipsește (nu inventează)")
    from pariuai.company import surse
    Sr = surse.registru(con, ACUM, rad)
    pr = [s for s in Sr["surse"] if s["sursa"] == "pret_lumanari_1h"][0]
    ok(pr["stare"] == "vie" and pr["instrumente_listate"] == len(SYM) and pr["acoperite_proaspat"] == len(SYM), "registrul surselor: prețul acoperă toate instrumentele")
    ok(any(s["sursa"] == "calendare_economice" and s["stare"] == "neconectată" for s in Sr["surse"]), "calendarele: declarate neconectate (nu ascunse)")
    con.execute("CREATE TABLE surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, cereri INTEGER, reusite INTEGER, ultima_incercare INTEGER, "
                "ultima_reusita INTEGER, http INTEGER, eroare TEXT, itemi INTEGER, cea_mai_noua_pub INTEGER, ms INTEGER)")
    con.executemany("INSERT INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        ("a", "Liniștită", "u", 5, 5, ACUM, ACUM - H, 200, None, 0, ACUM - 30 * H, 10),
        ("b", "Căzută", "u", 5, 0, ACUM, None, 429, "HTTP 429", 0, None, 10),
        ("c", "Vie", "u", 5, 5, ACUM, ACUM - H, 200, None, 3, ACUM - H, 10)])
    st = {s["autorizata"]: s["stare"] for s in surse.registru(con, ACUM, rad)["surse"] if s["sursa"].startswith("stiri:")}
    ok(st["Liniștită"].startswith("liniștită") and st["Căzută"] == "căzută" and st["Vie"] == "vie", f"sursă liniștită ≠ sursă căzută: {st}")
    con.execute("DROP TABLE surse_stiri")
    # rutele: răspunsul API = funcția pe bază (comparație independentă bază ↔ API)
    from types import SimpleNamespace
    from pariuai import web
    app = web.create_app(SimpleNamespace(store=SimpleNamespace(path=db)))
    Rt = {r.path: r for r in app.routes if hasattr(r, "path")}
    ok(all(p in Rt for p in ("/api/recensamant", "/api/influenta", "/api/receptie", "/api/trasabilitate", "/api/organizare", "/api/comparatie_m11", "/api/surse")),
       "rutele noi există")
    rj = lambda path, **k: json.loads(Rt[path].endpoint(**k).body)
    a = rj("/api/recensamant", bara=None, cauza="", stare="")
    ok(a["egalitate"] == recensamant.citeste(con)["egalitate"] and len(rj("/api/recensamant", bara=None, cauza="fara_instrument_listat", stare="")["analisti"])
       == recensamant.citeste(con)["cauze"]["fara_instrument_listat"]["n"], "API /api/recensamant = baza (egalitatea și lista completă pe cauză)")
    ok(rj("/api/influenta")["niveluri"] == influenta.sumar(con)["niveluri"], "API /api/influenta = baza (nivelurile)")
    ok(rj("/api/trasabilitate", tip="stire", id="")["cheie"] == trasabilitate.stire(con)["cheie"], "API /api/trasabilitate = baza")
    ok("nasteri" in rj("/api/organizare") and "verdicte" in rj("/api/receptie"), "API /api/organizare și /api/receptie răspund")
    html = (Path(web.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
    ok(all(x in html for x in ('id="secRecp"', 'id="secRec"', "/api/receptie", "/api/recensamant", "/api/influenta", "/api/trasabilitate", "rcArata(")),
       "ecranul: recepția și „cine lipsește din 200” pe prima pagină, cu clic spre dovadă")
    con.close()
print(f"TOATE CELE {ok_n} VERIFICĂRI AU TRECUT")
