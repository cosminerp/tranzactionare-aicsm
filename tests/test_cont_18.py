import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[CONT] 18 — P1 (mandatul 04 §3, restul „integrității riscului”):
  (a) portofoliul v2 (specialist-v2-h1 / h6 / h24) e judecat din contul LUI virtual (`comp_registru_candidati`),
      nu cu pierderi zero; registrul necitit = stare necunoscută = nicio creștere de expunere;
  (b) fiecare verdict (v1 și v2) salvează setul EFECTIV de limite: valorile, sursa (certificat / proprietar), ce ceruse
      proprietarul, de unde și când (setari.json + mtime), starea contului și intrările verdictului;
  (c) reconstituirea după repornire: fără setari.json, limitele nu cad pe cele certificate (mai largi), ci pe ultimul
      set salvat; fiecare verdict se reface din rândul lui, identic.
Pe codul vechi pică: ciclul nu ține conturile v2, deci v2 aprobă și o intrare cu −4% realizat în ziua lui (pierderi zero)."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import config  # noqa: E402
from pariuai import experiment_scenarii as es  # noqa: E402
from pariuai.company import orchestration as orc, risk_control as cro  # noqa: E402
from pariuai.company import finance as cfo  # noqa: E402
from pariuai.company import desks as dk  # noqa: E402
from pariuai.company.contracts import Opportunity  # noqa: E402

H = 3_600_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def _db(d: Path, T=60):
    """Ca test_cont_12: scenarii de 6 h (+ 1 h și 24 h, ca să existe toate orizonturile v2), cotații la fiecare bară."""
    db = d / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,
      relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    """)
    rng = np.random.default_rng(18)
    t0 = 1_790_000_000_000 // (24 * H) * (24 * H)
    for i in range(T):
        ts = t0 + i * H
        for b in ["BTC", "ETH", "SOL", "XRP", "ADA", "DOGE", "NVDAX", "AMD", "MU", "INTC"]:
            sym = f"{b}/USD:USD"
            x = float(rng.normal(0, 0.15))
            sp, fund = 0.0004, 2.0
            con.execute("INSERT INTO lab_scenarii_decizie (ts, symbol, mid0, ansamblu, rang, retea) VALUES (?,?,?,?,?,?)",
                        (ts, sym, 100.0, x, x, None))
            for h in (1, 6, 24):
                brut = 300.0 * x + float(rng.normal(0, 25))
                nl, ns = es.net_pb(100.0, 100.0 * (1 + brut / 1e4), sp, sp, fund / 1e4)
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, sym, h, sp, sp, fund, brut, float(nl), float(ns)))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
    con.commit()
    con.close()
    return db, t0


tmp = Path(tempfile.mkdtemp())
setari = tmp / "setari.json"
setari.write_text(json.dumps({"stop_zilnic_pct": 2.0, "stop_total_pct": 100.0, "mod": "simulare"}), encoding="utf-8")
config.SETTINGS_FILE = setari                       # numai cele două stopuri sunt citite (fără seif, fără chei)
db, t0 = _db(tmp)

# o idee v2 sigură (ca intenția să nu fie goală): 50 pb așteptat, incertitudine 100 pb -> pondere 0,10; pe toată
# istoria (ca toate cele trei conturi v2 să aibă poziții maturizate) și pe barele de test
T_TEST = {"ts": None, "istorie_pana_la": t0 + 30 * H}
_propune = dk.propune_v2


def _propune_test(desk, rows, rg, sp, ts, prag):
    if (ts == T_TEST["ts"] or ts <= T_TEST["istorie_pana_la"]) and len(rows) and desk == sorted(set(rows["desk"]))[0]:
        return [Opportunity(desk_id=desk, instrument_id=str(rows["symbol"].iloc[0]), decision_ts=int(ts), direction=1,
                            horizon_h=sp.h, expected_net_bps=50.0, q05_bps=-100.0, q95_bps=200.0,
                            probability_net_positive=0.7, uncertainty_bps=100.0, evidence_n=99,
                            model_id=dk.MODEL_V2.format(h=sp.h), experiment=False, spread=0.0004)]
    return _propune(desk, rows, rg, sp, ts, prag)


orc._desks.propune_v2 = _propune_test

# 1) istoricul: v1 + v2, contul v2 ținut la zi
acum = t0 + 40 * H
r = orc.ciclu(db, acum_ms=acum)
ok("candidat_v2" in r and "eroare" not in r["candidat_v2"] and "conturi" in r["candidat_v2"],
   f"ciclul companiei rulează v1 + v2 și ține conturile v2 la zi: {r['candidat_v2'].get('conturi')}")
con = sqlite3.connect(db)
nv = con.execute("SELECT COUNT(*) FROM comp_verdicte_risc").fetchone()[0]
n1 = con.execute("SELECT COUNT(*) FROM comp_cicluri").fetchone()[0]
n2 = con.execute("SELECT COUNT(*) FROM comp_candidati_cicluri").fetchone()[0]
ok(nv == n1 + n2 and n1 > 0 and n2 > 0, f"(b) fiecare verdict are rândul lui: {nv} = {n1} (v1) + {n2} (v2)")
rand = con.execute("SELECT limite, versiune_limite, stare_risc, equity FROM comp_verdicte_risc WHERE model = 'specialist-v2-h6' "
                   "ORDER BY ts DESC LIMIT 1").fetchone()
L = json.loads(rand[0])
ok(set(L["valori"]) == set(cro.LIMITE) and L["valori"]["stop_zilnic_pct"] == 2.0 and L["valori"]["stop_total_pct"] == 10.0
   and L["surse"]["stop_zilnic_pct"] == "proprietar" and L["surse"]["stop_total_pct"] == "certificat"
   and L["proprietar"] == {"stop_zilnic_pct": 2.0, "stop_total_pct": 100.0},
   "(b) setul complet: valorile tuturor limitelor, sursa fiecăreia (2% al proprietarului, 10% certificat; 100% cerut = ignorat)")
ok(L["sursa_citire"] == "setari.json" and L["citit_la"] == acum and L["setari_mtime"] == int(setari.stat().st_mtime * 1000)
   and rand[1] == L["versiune"] == cro.versiune_limite({"stop_zilnic_pct": 2.0, "stop_total_pct": 10.0}),
   "(b) momentul și sursa: setari.json, ora citirii, mtime-ul fișierului; versiunea = amprenta setului aplicat")
ok(rand[2] == "cunoscuta" and rand[3] is not None, f"(a) verdictul v2 are starea contului lui (equity {rand[3]:.2f})")
for h in (1, 6, 24):
    vc = cfo.verifica_candidat(con, f"specialist-v2-h{h}")
    nr = con.execute("SELECT COUNT(*) FROM comp_candidati_portofoliu WHERE model = ? AND w_cro > 0 AND ts + ? <= ?",
                     (f"specialist-v2-h{h}", h * H, acum)).fetchone()[0]
    ok(vc["ok"] and vc["pozitii"] == nr > 0 and abs(vc["equity"] - (10_000 + float(cfo.registru(con, None, f"specialist-v2-h{h}")["suma_usd"].sum()))) < 1e-3,
       f"(a) contul v2-h{h}: {vc['pozitii']} poziții maturizate = {nr} în portofoliu, Σ pe poziție = noțional × realizat "
       f"(abatere {vc['abatere_max_usd']:.1e} USD), tranșa 10.000/{h}, equity {vc['equity']:.2f}")
ok(con.execute("SELECT COUNT(*) FROM comp_registru_candidati WHERE ts_realizare > ?", (acum,)).fetchone()[0] == 0,
   "(a) nimic din viitor: niciun rând realizat după momentul ciclului")
reg_cfo = con.execute("SELECT COUNT(*) FROM comp_registru WHERE model != ?", (cfo.MODEL,)).fetchone()[0]
ok(reg_cfo == 0, "registrul v1 (comp_registru) rămâne numai al lui v1: conturile v2 sunt separate")
for sql in ("UPDATE comp_verdicte_risc SET verdict = 'approved'", "DELETE FROM comp_verdicte_risc",
            "UPDATE comp_registru_candidati SET suma_usd = 0", "DELETE FROM comp_registru_candidati"):
    try:
        con.execute(sql)
        ok(False, "acceptă: " + sql)
    except sqlite3.DatabaseError as e:
        assert "append-only" in str(e), e
ok(True, "comp_verdicte_risc și comp_registru_candidati sunt append-only (UPDATE / DELETE refuzate)")
con.close()

# 2) (a) o pierdere realizată de 4% în contul v2-h6, azi, înaintea barei următoare: CRO trebuie să o vadă
T = acum + H
con = sqlite3.connect(db)
cfo.asigura(con)
con.execute("INSERT INTO comp_registru_candidati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (T - 7 * H, T - H, "specialist-v2-h6", 6, "C01", "TEST/USD:USD", 1, "brut", -2400.0, 1.0, 1666.67, -400.0, T))
con.commit()
st = cro.stare_cont(con, T, {"stop_zilnic_pct": 100, "stop_total_pct": 100}, model="specialist-v2-h6", h=6)
st1 = cro.stare_cont(con, T, {}, model="specialist-v2-h1", h=1)
ok(st["pierdere_zi_pct"] < -3.0 and st["stop_zi"] and st1["pierdere_zi_pct"] > -3.0 and not st1["stop_zi"],
   f"(a) conturile v2 sunt independente: h6 {st['pierdere_zi_pct']:+.2f}% (stop), h1 {st1['pierdere_zi_pct']:+.2f}%")
con.close()
T_TEST["ts"] = T
r = orc.ciclu(db, acum_ms=T)
con = sqlite3.connect(db)
v6 = con.execute("SELECT verdict, brut_cio, brut_cro FROM comp_candidati_cicluri WHERE ts = ? AND model = 'specialist-v2-h6'", (T,)).fetchone()
v1h = con.execute("SELECT verdict, brut_cio, brut_cro FROM comp_candidati_cicluri WHERE ts = ? AND model = 'specialist-v2-h1'", (T,)).fetchone()
ok(v6 is not None and v6[1] > 0 and v6[0] == "veto" and v6[2] == 0.0,
   f"(a) v2-h6 cu −4% azi: verdictul {v6} (pe codul vechi: aprobat, CRO primea pierderi zero)")
mot = json.loads(con.execute("SELECT motive FROM comp_verdicte_risc WHERE ts = ? AND model = 'specialist-v2-h6'", (T,)).fetchone()[0])
ok("stopul companiei" in mot[0] and "-2%" in mot[0], f"(a) motivul scris: {mot[0][:90]}…")
ok(v1h is not None and v1h[0] in ("approved", "reduced") and v1h[2] > 0, f"(a) v2-h1, fără pierdere: aprobat ({v1h})")
con.close()

# 3) (a) registrul v2 necitit = stare necunoscută: nicio creștere de expunere
T2 = T + H
T_TEST["ts"] = T2
_inreg = orc._cfo.inregistreaza_candidat
orc._cfo.inregistreaza_candidat = lambda *a, **kw: (_ for _ in ()).throw(sqlite3.OperationalError("database is locked"))
try:
    orc.ciclu(db, acum_ms=T2)
finally:
    orc._cfo.inregistreaza_candidat = _inreg
con = sqlite3.connect(db)
x = con.execute("SELECT verdict, stare_risc, motive, brut_cio FROM comp_verdicte_risc WHERE ts = ? AND model = 'specialist-v2-h1'", (T2,)).fetchone()
ok(x is not None and x[3] > 0 and x[0] == "veto" and x[1] == "necunoscuta" and "necunoscut" in x[2],
   "(a) registrul v2 nu a putut fi actualizat: stare necunoscută, veto pe orice creștere, motivul scris")
con.close()

# 4) (c) repornire fără setari.json: limitele nu cad pe cele certificate (3%), ci pe ultimul set salvat (2%)
setari.unlink()
con = sqlite3.connect(db)
prop, meta = cro.citeste_limite(con, T2 + H)
ok(prop.get("stop_zilnic_pct") == 2.0 and cro.limite_efective(prop)["stop_zilnic_pct"] == 2.0 and "reconstituit" in meta["sursa_citire"],
   f"(c) după repornire, fără setari.json: stopul zilnic rămâne 2% ({meta['sursa_citire'][:60]}…), nu 3%")
con.close()
T3 = T2 + H
T_TEST["ts"] = None
orc.ciclu(db, acum_ms=T3)
con = sqlite3.connect(db)
L3 = json.loads(con.execute("SELECT limite FROM comp_verdicte_risc WHERE ts = ? AND model = ?", (T3, cfo.MODEL)).fetchone()[0])
ok(L3["valori"]["stop_zilnic_pct"] == 2.0 and "reconstituit" in L3["sursa_citire"],
   "(c) verdictul de după repornire folosește și salvează setul reconstituit (2%, sursa „reconstituit”)")
rows = con.execute("SELECT ts, model FROM comp_verdicte_risc").fetchall()
rec = [cro.reconstituie_verdict(con, t, m) for t, m in rows]
ident = sum(1 for z in rec if z["identic"])
ok(ident == len(rec) and len(rec) >= nv + 6,
   f"(c) reconstituirea din rânduri: {ident}/{len(rec)} verdicte identice (stare, ponderi aprobate, versiunea limitelor)")
con.close()
print(f"\nTOATE TESTELE [CONT] 18 AU TRECUT ({n})")
