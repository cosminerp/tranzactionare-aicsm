import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 26 — S6 (mandatul 06 §6): „Ce învață acum” în blocul „Stația de învățare”.

Pe registre sintetice cu schema reală (store, neuronal, neuronal_backend, academy, generatia, urmeaza, statie, ciclu), cu cifre
știute dinainte, pe fiecare flux de învățare: sarcina, dispozitivul, simbolurile, observațiile valide pe minut (60 de minute),
rata golurilor, ultima prognoză matură, ultimul model comparat, următoarea rulare:
- Kronos: pulsul serviciului din `cicluri` (un ciclu de știri repetă pulsul barei → numărat o dată). Golurile din vederea
  MOTORULUI (piețe decise fără prognoză Kronos pe bara curentă): pe ultima bară serviciul a pornit la 1,6 s după închidere,
  cu numai 4 piețe care aveau bara → pulsul lui spune „deficit 0”, dar motorul a avut 4 proaspete și 174 expirate → goluri
  174 / 178 (24 h: 182 / 356; prima formă citea deficitul serviciului și arăta 0 — cazul real de pe stație, 11.12 19:00),
  4 prognoze în 60 de minute, următoarea rulare = bara următoare + întârzierea mediană (24 s);
  prognoza matură = vocea „kronos” evaluată de motor: sensul 2 / 4 (o mișcare zero nu are sens), față de AI 3 / 4 și
  „toate LONG” 2 / 4 pe aceleași piețe; o voce mai nouă, dar a altui model, nu e luată;
- rețeaua la minut: 109 lumânări valide din 120 (o lumânare cu preț 0 și 10 minute lipsă) → 1,82 / minut, goluri 11 / 120;
  o piață oprită de 2 zile nu e „urmărită”; procesorul (numpy activ; placa: motivul scris de S4); prognoza matură 1 / 3 cu
  sens din 4, IC Spearman; +1 neuron aruncat; următorul pas la 10 minute;
- rețeaua orară: 2 bare valide din 4 piețe urmărite (una lipsă, una cu preț 0) → goluri 2 / 4; +1 neuron păstrat;
- academia: 5.000 de prognoze în 60 de minute, 4 bare lipsă din 24, ultima bară completă (3 analiști × modele, 60 de
  etichete), ultima ipoteză decisă;
- generația: 6 probabilități emise în 60 de minute (4 în timp real, 2 reluări de bare vechi; și ale unui emițător care nu e
  în gen_candidati — prima formă le pierdea, controlul a prins-o pe registrul mare de probă), 3 piețe pe ultima bară,
  goluri = rezultate de clasa 9 (1 / 4), ultima prognoză matură (p 0,60 față de reper 0,40 → „sus”), Brier 0,1118 față de
  R1 / R2 0,1421;
- „Cine urmează?”: 4 prognoze în 60 de minute, goluri 16 / 220, ultimul eveniment matur: clasa nimerită 2 / 3, versiunea
  relațiilor;
- lucrările: ce rulează pe placă, coada, ultima terminată;
- controlul DB = API (toate ✓; o cifră stricată în API e prinsă), numai citire (octet cu octet), bază goală fără excepții
  și fără tabele create, bază lipsă refuzată; ruta, blocul din pagină, CSS fără culori fixe, nicio funcție dublă, pornirea
  întârziată.
Rulează: python tests/test_radar_26.py"""
import copy
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar26_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
MIN = 60_000
H = 3_600_000
ZI = 24 * H
T = 1_796_000_000_000 // ZI * ZI + 15 * H          # bara orară încheiată cel mai recent (deschiderea ei)
ACUM = T + H + 30 * MIN
DB = Path(TMP) / "memorie.db"
A_, B_, C_, D_, E_ = "BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "ADA/USD:USD"
LUCRARI = {"pornit": True, "coada": [{"id": "q1"}],
           "in_lucru": [{"id": "kronos_svc_1", "resursa": "gpu_kronos", "pornit_la": (ACUM - H) / 1000, "descriere": "serviciul kronos"}],
           "gata": [{"id": "vechi", "resursa": "cpu", "cod": 0, "terminat_la": (ACUM - 5 * H) / 1000, "descriere": "x"},
                    {"id": "neuronal_banc_1", "resursa": "gpu_neuronal", "cod": 0, "terminat_la": (ACUM - 2 * H) / 1000,
                     "descriere": "S4: numpy față de PyTorch", "pus_de": "culoarul AI", "ultimele_randuri": ["a", "gata torch_cuda 1,57×"]}]}


def ok(msg):
    PASSED.append(msg)
    print("OK  ", msg)


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def construieste(db: Path) -> None:
    from pariuai import store, neuronal, neuronal_backend
    from pariuai.company import academy, generatia, urmeaza, statie
    c = sqlite3.connect(db)
    c.executescript(store.SCHEMA)
    c.executescript(neuronal.SCHEMA_1M)
    c.executescript(neuronal.SCHEMA)
    c.executescript(neuronal.SCHEMA.replace("neuronal_pred", "neuronal_pred_1m").replace("neuronal_istoric", "neuronal_istoric_1m"))
    c.executescript(neuronal_backend.SCHEMA)
    c.executescript(academy.SCHEMA)
    c.executescript(generatia.SCHEMA)
    c.executescript(urmeaza.SCHEMA)
    c.executescript(statie.SCHEMA)
    c.execute("CREATE TABLE IF NOT EXISTS cicluri (ciclu_id TEXT PRIMARY KEY, ts_bara INTEGER, scris_la INTEGER, cale TEXT, "
              "analizate INTEGER, listate INTEGER, eligibile INTEGER, iesire_anticipata TEXT, rezumat TEXT)")
    # --- stația: hardware + placa ocupată
    c.execute("INSERT INTO st_cheie VALUES ('hardware', ?, ?)", (json.dumps({"cpu": [{"Name": "Intel Xeon E5-1650 v3", "NumberOfCores": 6}],
                                                                             "gpu": {"exista": True, "model": "Quadro M4000"}}), ACUM))
    for i, u in enumerate((10.0, 20.0, 30.0)):
        c.execute("INSERT INTO st_masuratori (ts, gpu_util) VALUES (?, ?)", (ACUM - (i + 1) * 10 * MIN, u))
    c.execute("INSERT INTO st_masuratori (ts, gpu_util) VALUES (?, ?)", (ACUM - 3 * H, 99.0))      # în afara ferestrei
    # --- lumânările de 1 minut: A toate 60 (una cu preț 0), B 50 din 60, C oprită de 2 zile
    t_max = ACUM - 5 * MIN
    rows = []
    for k in range(60):
        t = t_max - k * MIN
        rows.append((A_, t, 1, 1, 1, 0.0 if k == 7 else 100.0, 1))
        if k >= 10:
            rows.append((B_, t, 1, 1, 1, 50.0, 1))
    for k in range(60, 300):
        rows.append((A_, t_max - k * MIN, 1, 1, 1, 100.0, 1))
        rows.append((B_, t_max - k * MIN, 1, 1, 1, 50.0, 1))
    rows.append((C_, t_max - 2 * ZI, 1, 1, 1, 10.0, 1))
    c.executemany("INSERT INTO candles_1m VALUES (?,?,?,?,?,?,?)", rows)
    # --- lumânările de 1 h: A, B la T; C la T − 1 h (lipsă); E la T cu preț 0; D oprită de 3 zile
    c.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                  [(A_, T, 1, 1, 1, 100.0, 1), (A_, T - H, 1, 1, 1, 99.0, 1), (B_, T, 1, 1, 1, 50.0, 1), (C_, T - H, 1, 1, 1, 10.0, 1),
                   (E_, T, 1, 1, 1, 0.0, 1), (E_, T - H, 1, 1, 1, 0.5, 1), (D_, T - 3 * ZI, 1, 1, 1, 0.6, 1)])
    # --- rețeaua la minut
    tm = ACUM - 10 * MIN
    c.executemany("INSERT INTO neuronal_pred_1m VALUES (?,?,?,?)",
                  [(tm, A_, 0.1, None), (tm, B_, -0.2, None),
                   (tm - 80 * MIN, A_, 0.5, 0.2), (tm - 80 * MIN, B_, -0.3, 0.1), (tm - 80 * MIN, C_, 0.2, -0.4), (tm - 80 * MIN, D_, 0.1, 0.0),
                   (tm - 85 * MIN, A_, 0.5, 0.9)])
    c.execute("INSERT INTO neuronal_istoric_1m VALUES (?,?,?,?,?,?,?,?,?,?)", (tm - 5 * MIN, 61, 39, 1, 0.01, 0.02, 100, 0.5, 40000, 6.5))
    c.execute("INSERT INTO neuronal_istoric_1m VALUES (?,?,?,?,?,?,?,?,?,?)", (tm, 62, 40, 0, 0.0123, 0.0456, 120, 0.55, 40864, 7.1))
    c.execute("INSERT INTO neuronal_profil VALUES ('minut', ?, ?, 7.13, '{}', 'numpy', 'vectorizat', 40864, 62, 1, 'nn-s4-1')", (tm, ACUM - 4 * MIN))
    c.execute("INSERT INTO neuronal_backend VALUES ('minut', 'numpy', ?, 1, '', 4.2, 484217, 0, 1e-9, 1, 1, 40519, 60, 'nn-s4-1')", (ACUM - H,))
    c.execute("INSERT INTO neuronal_backend VALUES ('minut', 'torch_cuda', ?, 0, 'torch lipsește din interpretorul aplicației', "
              "NULL, NULL, NULL, 0.002, 0, 0, 40519, 60, 'nn-s4-1')", (ACUM - H,))
    # --- rețeaua orară
    c.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)",
                  [(T, A_, 0.3, None), (T, B_, 0.1, None), (T, E_, -0.1, None),
                   (T - 7 * H, A_, 0.3, 0.5), (T - 7 * H, B_, -0.2, -0.1), (T - 7 * H, C_, 0.4, -0.3)])
    c.execute("INSERT INTO neuronal_istoric VALUES (?,?,?,?,?,?,?,?,?,?)", (T, 28, 12, 1, 0.035, -0.01, 500, 0.48, 174452, 38.1))
    c.execute("INSERT INTO neuronal_profil VALUES ('ora', ?, ?, 38.07, '{}', 'numpy', 'vectorizat', 174452, 28, 1, 'nn-s4-1')", (T, ACUM - 25 * MIN))
    c.execute("INSERT INTO neuronal_backend VALUES ('ora', 'numpy', ?, 1, '', 7.2, 284586, 0, 1e-9, 1, 1, 174452, 28, 'nn-s4-1')", (ACUM - 2 * H,))
    # --- Kronos: pulsul în cicluri (bara T scrisă de două ori: ciclul barei și un ciclu de știri)
    p1 = {"ts_sursa": T - H, "eligibile": 178, "prezise": 170, "deficit": 8, "excluse_calitate": 0, "inceput": T + 24_000, "sfarsit": T + 44_000, "durata_s": 20.0}
    # bara T: serviciul a pornit la 1,6 s după închidere, când numai 4 piețe aveau bara → „deficit 0” în pulsul lui, dar motorul
    # a decis 174 de piețe fără Kronos (cazul găsit pe stație la 19:00 RO, 11.12)
    p2 = {"ts_sursa": T, "eligibile": 4, "prezise": 4, "deficit": 0, "excluse_calitate": 0, "inceput": T + H + 1_600, "sfarsit": T + H + 2_700, "durata_s": 1.1}
    for cid, tb, sc, p, fr, ex in (("c1", T - H, T + MIN, p1, 170, 8), ("c2", T, T + H + MIN, p2, 4, 174), ("c3", T, T + H + 9 * MIN, p2, 4, 174)):
        c.execute("INSERT INTO cicluri VALUES (?,?,?,?,0,0,0,NULL,?)",
                  (cid, tb, sc, "bara", json.dumps({"kronos": {"versiune": "kronos-small@901c26c13326", "sursa": "serviciul de pe placa video", "puls": p,
                                                               "proaspete": fr, "expirate": ex}})))
    tk = T - 6 * H
    rows = []
    for sym, sk, sa, re_ in ((A_, 0.4, 0.2, 0.01), (B_, 0.3, -0.1, -0.02), (C_, -0.2, -0.3, -0.03), (D_, -0.5, -0.1, 0.04), (E_, 0.1, 0.2, 0.0)):
        rows.append((tk, sym, "kronos", 6, sk, None, 1.0, re_, 1, -1))
        rows.append((tk, sym, "ansamblu", 6, sa, None, 1.0, re_, 1, -1))
    rows.append((T - 5 * H, A_, "trend", 6, 0.5, None, 1.0, 0.01, 1, -1))       # mai nouă, dar alt model
    rows.append((T - H, A_, "kronos", 6, 0.5, None, 1.0, None, 0, -1))         # încă nematură
    c.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    # --- academia: 20 de bare în 24 h (4 lipsă)
    for k in range(20):
        ts = T - k * H
        sc = ACUM - 20 * MIN if k == 0 else ACUM - (k + 1) * H
        c.execute("INSERT INTO acad_bare VALUES (?, 'shadow', ?, 60000, 180, 170, ?, 200, 38000, 1)", (ts, sc, 5000 if k == 0 else 4800))
    c.execute("INSERT INTO acad_bare VALUES (?, 'shadow', ?, 60000, 180, 170, 4800, 200, 38000, 1)", (T - 30 * H, ACUM - 31 * H))
    for aid, net in (("C01-R01", 10), ("C01-R02", 20), ("C02-R10", 30)):
        c.execute("INSERT INTO acad_scor VALUES (?, 'ctl', 6, ?, 0.1, NULL, 5, ?, 'complete', 0, ?)", (aid, T - 7 * H, net, ACUM - H))
    c.execute("INSERT INTO acad_scor VALUES ('C01-R01', 'ctl', 6, ?, NULL, NULL, 5, 0, 'pending', 0, ?)", (T - H, ACUM - H))
    c.execute("INSERT INTO acad_trials (trial_id, analyst_id, model, parinte, stare, decizie, decizie_ts, generatie) VALUES "
              "('t1', 'C01-R10', 'birou-g1', 'ctl', 'respins', 'vechi', ?, 1)", (ACUM - 5 * H,))
    c.execute("INSERT INTO acad_trials (trial_id, analyst_id, model, parinte, stare, decizie, decizie_ts, generatie) VALUES "
              "('t2', 'E03-R06', 'comun-g1', 'ctl', 'promovat_cercetare', 'bate controlul pe 14 zile', ?, 1)", (ACUM - 2 * H,))
    c.execute("INSERT INTO acad_trials (trial_id, analyst_id, model, stare, generatie) VALUES ('t3', 'X', 'y', 'in_examinare', 2)")
    # --- generația
    for cid in ("G1-ACT", "G1-DIR"):
        c.execute("INSERT INTO gen_candidati (cand_id, familie, stare) VALUES (?, 'f', 'activ_umbra')", (cid,))
    em = [("G1-ACT", "k1", s, 3, T, ACUM - 10 * MIN, "shadow_prospectiv") for s in (A_, B_, C_)]
    em += [("G1-DIR", "k0", s, 3, T - 48 * H, ACUM - 5 * MIN, "replay") for s in (A_, D_)]
    em += [("G1-DIR", "k9", A_, 3, T - H, ACUM - 2 * H, "replay"), ("G1-ACT", "k2", A_, 3, T - 4 * H, ACUM - 4 * H, "shadow_prospectiv")]
    em += [("G1-STI", "s1", B_, 1, T - H, ACUM - MIN, "shadow_prospectiv")]        # emițător absent din gen_candidati
    c.executemany("INSERT INTO gen_emisii (cand_id, cheie, symbol, h, ts_bara, emis_la, provenienta, p, ref_r2, actiune) "
                  "VALUES (?,?,?,?,?,?,?,0.5,0.5,'-')", em)
    c.execute("UPDATE gen_emisii SET p = 0.6, ref_r2 = 0.4, actiune = 'LONG' WHERE cand_id = 'G1-ACT' AND cheie = 'k2'")
    c.executemany("INSERT INTO gen_rezultate (cand_id, cheie, symbol, h, matur_la, y, clasa, r_pb, net_pb, scris_la) VALUES (?,?,?,?,?,?,?,?,?,?)",
                  [("G1-ACT", "k2", A_, 3, ACUM - 30 * MIN, 1, 1, 55.0, 40.0, ACUM - 30 * MIN),
                   ("G1-DIR", "k9", A_, 3, ACUM - 20 * MIN, 0, 9, None, None, ACUM - 20 * MIN),
                   ("G1-DIR", "k8", B_, 3, ACUM - 3 * H, 0, 0, 2.0, -10.0, ACUM - 3 * H),
                   ("G1-DIR", "k7", C_, 3, ACUM - 5 * H, 0, 2, -40.0, 20.0, ACUM - 5 * H),
                   ("G1-DIR", "k6", C_, 3, ACUM - 30 * H, 0, 2, -40.0, 20.0, ACUM - 30 * H)])
    c.execute("INSERT INTO gen_modele VALUES ('G1-DIR', 3, ?, 300, '{}', ?)", (T - 2 * H, ACUM - 3 * H))
    c.execute("INSERT INTO gen_modele VALUES ('G1-ACT', 3, ?, 500, '{}', ?)", (T, ACUM - 15 * MIN))
    c.execute("INSERT INTO gen_puls VALUES ('evaluare', ?, ?)",
              (json.dumps({"toate": {"G1-ACT": {"pe_orizont": {"3": {"brier": 0.1118, "brier_r2": 0.1421, "n": 800}}}}}), ACUM - 3 * MIN))
    c.execute("INSERT INTO gen_puls VALUES ('puls', ?, ?)", (json.dumps({"durata_ms": 1500, "activi": ["G1-ACT", "G1-DIR"]}), ACUM - 3 * MIN))
    # --- „Cine urmează?”
    for eid, ts, emis, nu, nf in (("e1", T - 7 * H, ACUM - 6 * H, 100, 10), ("e2", T, ACUM - 20 * MIN, 120, 6), ("e3", T - 30 * H, ACUM - 30 * H, 90, 9)):
        c.execute("INSERT INTO uf_evenimente (event_id, ts, sursa, sens, emis_la, n_universe, n_fara_date) VALUES (?,?,?,?,?,?,?)",
                  (eid, ts, A_, 1, emis, nu, nf))
    c.executemany("INSERT INTO uf_prognoze (event_id, tinta, h, p_sus, p_jos, p_fara) VALUES (?,?,?,?,?,?)",
                  [("e1", B_, 1, 0.6, 0.1, 0.3), ("e1", C_, 1, 0.2, 0.1, 0.7), ("e1", D_, 3, 0.5, 0.2, 0.3),
                   ("e2", B_, 1, .3, .3, .4), ("e2", C_, 1, .3, .3, .4), ("e2", D_, 1, .3, .3, .4), ("e2", E_, 1, .3, .3, .4),
                   ("e3", B_, 1, 0.6, 0.1, 0.3)])
    c.executemany("INSERT INTO uf_rezultate (event_id, tinta, h, clasa, prima_ora, r_pb, scris_la) VALUES (?,?,?,?,?,?,?)",
                  [("e1", B_, 1, 1, 1, 30.0, ACUM), ("e1", C_, 1, 0, 0, 1.0, ACUM), ("e1", D_, 3, 2, 2, -40.0, ACUM), ("e3", B_, 1, 1, 1, 9.0, ACUM)])
    c.execute("INSERT INTO uf_versiuni (versiune, antrenat_pana, piete, candidati, active, respinse, expira_la, creat_la) VALUES "
              "('rel-1', ?, 150, 400, 10, 300, ?, ?)", (T - 3 * ZI, ACUM - ZI, ACUM - 3 * ZI))
    c.execute("INSERT INTO uf_versiuni (versiune, antrenat_pana, piete, candidati, active, respinse, expira_la, creat_la) VALUES "
              "('rel-2', ?, 152, 410, 13, 320, ?, ?)", (T - ZI, ACUM + 2 * ZI, ACUM - 5 * H))
    c.execute("UPDATE uf_versiuni SET schimbari = ? WHERE versiune = 'rel-2'", (json.dumps({'aparute': 5, 'disparute': 2, 'pastrate': 8}),))
    c.execute("INSERT INTO uf_puls VALUES ('puls', ?, ?)", (json.dumps({"piete": 150, "durata_ms": 900}), ACUM - 2 * MIN))
    c.commit()
    c.close()


def _api():
    from pariuai import radar_invata as ri
    return ri.invata_db(DB, acum_ms=ACUM, stare_lucrari=copy.deepcopy(LUCRARI))


def _rand(A, rid):
    return next(r for r in A["randuri"] if r["id"] == rid)


def test_kronos():
    A = _api()
    k = _rand(A, "kronos")
    assert k["stare"] == "activ"
    assert k["dispozitiv"]["tip"] == "placa" and "Quadro M4000" in k["dispozitiv"]["text"] and "kronos_svc_1" in k["dispozitiv"]["detaliu"]
    assert k["dispozitiv"]["gpu_util_medie_1h"] == 20.0
    assert k["simboluri"]["procesate"] == 4 and k["simboluri"]["asteptate"] == 178 and k["simboluri"]["ts"] == T
    sv = k["simboluri"]["serviciu"]
    assert (sv["eligibile"], sv["prezise"], sv["deficit"], sv["dupa_inchidere_s"]) == (4, 4, 0, 1.6)
    assert k["obs_min"]["n"] == 4 and k["obs_min"]["valoare"] == round(4 / 60, 2)
    g = k["goluri"]
    assert (g["lipsa"], g["asteptate"], g["rata"], g["rata_24h"]) == (174, 178, round(174 / 178, 4), round(182 / 356, 4))
    assert k["urmatoarea"]["ts"] == T + 2 * H + 24_000 and k["urmatoarea"]["intarziat"] is False
    p = k["prognoza"]
    assert (p["ts"], p["matur_la"], p["n"], p["cu_sens"], p["nimerite"], p["rata"]) == (T - 6 * H, T + H, 5, 4, 2, 0.5)
    r = k["comparat"]["rezultat"]
    assert r == {"kronos": [2, 4], "ansamblu": [3, 4], "toate_long": [2, 4]}, r
    ok("Kronos: 4 / 178 piețe cu prognoză proaspătă, goluri 174 / 178 din vederea motorului (serviciul: deficit 0, pornit la 1,6 s), "
       "24 h 182 / 356, ciclul de știri numărat o dată, "
       "următoarea = bara următoare + 24 s; matură: sensul 2 / 4 față de AI 3 / 4 și „toate LONG” 2 / 4; placa video")


def test_retele():
    A = _api()
    m = _rand(A, "retea_minut")
    assert m["dispozitiv"]["tip"] == "procesor" and m["dispozitiv"]["backend"] == "numpy" and "Xeon" in m["dispozitiv"]["text"]
    assert "torch lipsește" in m["dispozitiv"]["motiv_placa"] and m["dispozitiv"]["ales_la"] == ACUM - H
    assert m["obs_min"]["n"] == 109 and m["obs_min"]["valoare"] == round(109 / 60, 2)
    assert (m["goluri"]["lipsa"], m["goluri"]["asteptate"]) == (11, 120)
    assert m["simboluri"]["urmarite"] == 2 and m["simboluri"]["procesate"] == 2 and m["simboluri"]["asteptate"] == 2
    p = m["prognoza"]
    tm = ACUM - 10 * MIN
    assert (p["ts"], p["n"], p["cu_sens"], p["nimerite"], p["matur_la"]) == (tm - 80 * MIN, 4, 3, 1, tm - 80 * MIN + 65 * MIN)
    from scipy.stats import spearmanr
    assert p["ic"] == round(float(spearmanr([0.5, -0.3, 0.2, 0.1], [0.2, 0.1, -0.4, 0.0])[0]), 3)
    cm = m["comparat"]
    assert (cm["acceptat"], cm["neuroni"], cm["incercari"], cm["ic_validare"]) == (0, 62, 40, 0.0123)
    assert m["urmatoarea"]["ts"] == ACUM - 4 * MIN + 10 * MIN and m["stare"] == "activ"
    o = _rand(A, "retea_ora")
    assert (o["obs_min"]["n"], o["goluri"]["lipsa"], o["goluri"]["asteptate"]) == (2, 2, 4)
    assert o["simboluri"]["procesate"] == 3 and o["simboluri"]["ts"] == T
    p = o["prognoza"]
    assert (p["ts"], p["n"], p["cu_sens"], p["nimerite"], p["matur_la"]) == (T - 7 * H, 3, 3, 2, T)
    assert o["comparat"]["acceptat"] == 1 and o["urmatoarea"]["ts"] == ACUM - 25 * MIN + H
    ok("rețelele: la minut 109 lumânări valide / 120 (1,82 / minut, goluri 11), piața oprită exclusă, numpy pe procesor cu "
       "motivul plăcii, matură 1 / 3 cu sens + IC, +1 neuron aruncat, pasul următor la 10 minute; orară goluri 2 / 4, neuron păstrat")


def test_academie_generatie_urmeaza():
    A = _api()
    a = _rand(A, "academie")
    assert a["obs_min"]["n"] == 5000 and (a["goluri"]["lipsa"], a["goluri"]["asteptate"]) == (4, 24)
    assert a["simboluri"] == {"procesate": 170, "asteptate": 180, "ts": T, "analisti": 200}
    assert (a["prognoza"]["ts"], a["prognoza"]["n"], a["prognoza"]["etichete"], a["prognoza"]["matur_la"]) == (T - 7 * H, 3, 60, T)
    assert a["comparat"]["trial_id"] == "t2" and a["comparat"]["stare"] == "promovat_cercetare"
    assert a["urmatoarea"]["ts"] == ACUM - 20 * MIN + H and a["stare"] == "activ"
    g = _rand(A, "generatia")
    assert g["obs_min"]["n"] == 6 and g["obs_min"]["in_timp_real"] == 4
    assert g["simboluri"]["procesate"] == 3 and g["simboluri"]["ts"] == T and g["simboluri"]["specialisti"] == 3
    assert (g["goluri"]["lipsa"], g["goluri"]["asteptate"]) == (1, 4)
    p = g["prognoza"]
    assert (p["specialist"], p["symbol"], p["clasa"], p["p"], p["ref"], p["ts"], p["actiune"]) == ("G1-ACT", A_, 1, 0.6, 0.4, T - 4 * H, "LONG")
    cm = g["comparat"]
    assert (cm["specialist"], cm["n_antrenare"], cm["brier"], cm["brier_reper"], cm["reper"]) == ("G1-ACT", 500, 0.1118, 0.1421, "R1 / R2")
    assert g["urmatoarea"]["ts"] == ACUM + 2 * MIN
    u = _rand(A, "urmeaza")
    assert u["obs_min"]["n"] == 4 and (u["goluri"]["lipsa"], u["goluri"]["asteptate"]) == (16, 220)
    p = u["prognoza"]
    assert (p["event_id"], p["n"], p["nimerite"], p["miscate"], p["matur_la"]) == ("e1", 3, 2, 2, T - 7 * H + 4 * H)
    assert u["urmatoarea"]["ts"] == ACUM - 2 * MIN + H and u["urmatoarea"]["intarziat"] is False
    assert u["comparat"]["versiune"] == "rel-2" and u["comparat"]["active"] == 13 and (u["comparat"]["aparute"], u["comparat"]["disparute"]) == (5, 2) and u["simboluri"]["procesate"] == 150
    L = A["lucrari"]
    assert L["in_lucru"][0]["dispozitiv"] == "placa video" and L["coada"] == 1 and L["ultima"]["id"] == "neuronal_banc_1"
    assert A["activ"] == 6, [r["stare"] for r in A["randuri"]]
    ok("academia (5.000 de prognoze / h, 4 bare lipsă, ultima bară completă, ultima ipoteză decisă), generația (6 emise, 4 în timp "
       "real, inclusiv emițătorul din afara gen_candidati, goluri clasa 9 = 1 / 4, Brier 0,1118 față de 0,1421), „Cine urmează?” (goluri 16 / 220, clasa nimerită 2 / 3), lucrările")


def test_control_si_citire():
    from pariuai import radar_invata as ri
    sha = _sha(DB)
    A = _api()
    K = A["control"]
    assert K["total"] == 10 and K["ok"] == K["total"], [x for x in K["verificari"] if not x["ok"]]
    B = copy.deepcopy(A)
    _rand(B, "retea_minut")["obs_min"]["n"] += 1
    _rand(B, "kronos")["prognoza"]["nimerite"] -= 1
    _rand(B, "kronos")["goluri"]["lipsa"] = 2                       # deficitul serviciului în locul vederii motorului
    con = sqlite3.connect(DB)
    try:
        K2 = ri.control_db(con, B)
    finally:
        con.close()
    assert K2["total"] - K2["ok"] == 3, K2
    assert _sha(DB) == sha
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    s0 = _sha(gol)
    G = ri.invata_db(gol, acum_ms=ACUM, stare_lucrari={})
    assert all(r["stare"] == "fara_date" for r in G["randuri"]), [r.get("eroare") for r in G["randuri"]]
    assert G["activ"] == 0 and G["control"]["total"] == 0
    c = sqlite3.connect(gol)
    try:
        assert c.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    finally:
        c.close()
    assert _sha(gol) == s0
    lipsa = Path(TMP) / "lipsa.db"
    try:
        ri.invata_db(lipsa, acum_ms=ACUM, stare_lucrari={})
        raise AssertionError("baza lipsă ar fi trebuit refuzată")
    except FileNotFoundError:
        pass
    assert not lipsa.exists()
    ok(f"controlul DB = API {K['ok']}/{K['total']}; trei cifre stricate în API prinse (și deficitul serviciului pus în locul golurilor motorului); numai citire (octet cu octet); bază goală fără "
       "excepții și fără tabele; bază lipsă refuzată")


def test_panoul():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    assert '"/api/radar/invata"' in web
    bloc = web[web.index('"/api/radar/invata"'):web.index('"/api/radar/membru"')]
    assert "api_key" not in bloc.lower() and "keyring" not in bloc and "secret" not in bloc.lower()
    src = (APP / "pariuai" / "radar_invata.py").read_text(encoding="utf-8")
    assert "mode=ro" in src and "INSERT" not in src.upper() and "UPDATE " not in src.upper() and "DELETE " not in src.upper()
    assert "api_key" not in src.lower() and "keyring" not in src and "secret" not in src.lower()
    for i in ('id="invBox"', 'id="invVer"', 'id="invVerD"', 'id="invH"', "function invRender", "function invVerUI", "function invVerT",
              ">Ce învață acum <", "setTimeout(invLoad, 4500)"):
        assert i in html, i
    assert html.index('id="stBox"') < html.index('id="invBox"') < html.index('id="lcBox"')
    for k in ("Sarcina", "Dispozitivul", "Simbolurile procesate", "Observații valide / minut", "Rata golurilor", "Ultima prognoză matură",
              "Ultimul model comparat", "Următoarea rulare"):
        assert f"<th>{k}</th>" in html, k
    css = [ln for ln in html.splitlines() if "#invBox" in ln and "{" in ln and "<" not in ln]
    assert css and not any(re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", ln) for ln in css), "CSS numai cu variabilele temei"
    sc = "".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    dub = [k for k, v in Counter(re.findall(r"(?<![\w$.])(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", sc)).items() if v > 1]
    assert dub == [], f"funcții declarate de două ori: {dub}"
    assert "\ninvLoad();" not in html
    ok("ruta /api/radar/invata fără chei, modulul read-only; blocul „Ce învață acum” sub stație, cu cele 8 coloane ale mandatului; "
       "CSS fără culori fixe; nicio funcție dublă; pornire întârziată (4,5 s)")


if __name__ == "__main__":
    construieste(DB)
    test_kronos()
    test_retele()
    test_academie_generatie_urmeaza()
    test_control_si_citire()
    test_panoul()
    print(f"\n{len(PASSED)} verificări trecute (Radar 26).")
