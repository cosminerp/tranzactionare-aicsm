import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 21 — pagina CEO, clic pe un birou (MANDAT_04 §6, PLAN P5 partea a treia + N7).

Verifică pe registre sintetice, cifră cu cifră:
- academia, pe rol: varianta care conduce (cea mai bună diferență față de martor pe aceleași bare COMPLETE; scorul în așteptare și
  cel de după „acum” excluse), barele / zilele mature, diferența, eroarea standard pe zile și intervalul ±95%, jumătățile,
  ce lipsește (48 bare / 14 zile), ultima ipoteză cu eroarea care a pornit-o, ultima decizie, ce a învățat, ultima reantrenare;
- un candidat care bate campionul promovat pe aceleași bare conduce, cu diferența față de campion;
- R10: reperul e prevalența (ctl-prev), nu inversarea; fără scoruri mature ale reperului = „lipsă” cu motivul, nu zero;
- specialistul biroului: ultima zi evaluată (nu prima), verdictul, zilele lipsă, avantajul față de campion = diferența lor față de
  aceeași regulă simplă, cine conduce;
- lista: 20 de birouri, încercările pe stări, candidații peste martor, verdictul campionului;
- controlul DB = API pe date corecte = total; o diferență scrisă stricată e prinsă exact o dată;
- numai citire: baza identică octet cu octet; baza goală = „lipsă” fără tabele create; birou necunoscut = motiv;
- rutele /api/ceo/birouri și /api/ceo/birou fără chei; panoul are rândul și fișa; CSS-ul nou fără culori fixe.
Rulează: python tests/test_radar_21.py"""
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar21_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
ZI = 24 * H
Z0 = 1_796_860_800_000 // ZI * ZI          # începutul unei zile UTC
ACUM = Z0 + 3 * ZI + 10 * H
DB = Path(TMP) / "memorie.db"


def ok(nume):
    PASSED.append(nume)
    print("OK  ", nume)


def _baza():
    con = sqlite3.connect(DB)
    con.executescript("""
    CREATE TABLE acad_trials (trial_id TEXT PRIMARY KEY, analyst_id TEXT, desk TEXT, rol TEXT, model TEXT, parinte TEXT,
      generatie INTEGER, ipoteza TEXT, motiv TEXT, spec TEXT, versiuni TEXT, seed INTEGER, creat_ts INTEGER, creat_la INTEGER,
      stare TEXT, decizie TEXT, decizie_ts INTEGER, rezultat TEXT);
    CREATE TABLE acad_scor (analyst_id TEXT, model TEXT, h INTEGER, ts INTEGER, valoare REAL, aux REAL, n_prognoze INTEGER,
      n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER, PRIMARY KEY (analyst_id, model, h, ts)) WITHOUT ROWID;
    CREATE TABLE acad_modele (analyst_id TEXT, model TEXT, h INTEGER, antrenat_ts INTEGER, n INTEGER, bare INTEGER,
      coef TEXT, scris_la INTEGER, PRIMARY KEY (analyst_id, model, h, antrenat_ts)) WITHOUT ROWID;
    CREATE TABLE acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
    CREATE TABLE comp_trials (trial_id TEXT PRIMARY KEY, parent_trial TEXT, model TEXT, desk TEXT, h INTEGER, rol TEXT, ipoteza TEXT,
      hiperparametri TEXT, cod_sha TEXT, config_sha TEXT, date_def TEXT, reguli TEXT, seed INTEGER, de_la INTEGER, inregistrat_la INTEGER);
    CREATE TABLE comp_trial_evaluari (trial_id TEXT, zi TEXT, calculat_la INTEGER, de_la INTEGER, pana_la INTEGER, zile INTEGER,
      bare INTEGER, idei INTEGER, date_sha TEXT, metrici TEXT, verdict TEXT, motiv TEXT, PRIMARY KEY (trial_id, zi));
    """)

    def tr(tid, a, model, gen, ip, motiv, creat, stare, dec=None, dts=None, rez=None):
        d, r = a.split("-")
        con.execute("INSERT INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, a, d, r, model, None, gen, ip, motiv, "{}", "{}", 1, creat, creat, stare, dec, dts, json.dumps(rez) if rez else None))

    def sc(a, model, ts, v, stare="complete"):
        con.execute("INSERT INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", (a, model, 6, ts, v, None, 1, 1, stare, 0, ts))

    # C01-R01: martorul 0 peste tot; g1 retras; g2 în examen pe 3 zile × 4 bare (+ 1 în așteptare + 1 după „acum”: excluse)
    a = "C01-R01"
    vals = {0: [10, 14, 6, 10], 1: [20, 24, 16, 20], 2: [-2, 2, 6, 10]}     # media pe zi: 10, 20, 4 → media 34/3 = 11,333…
    for z, vs in vals.items():
        for k, v in enumerate(vs):
            ts = Z0 + z * ZI + k * H
            sc(a, "ctl", ts, 0.0)
            sc(a, "comun-g2-tare", ts, float(v))
            sc(a, "birou-g1", ts, -5.0)
    sc(a, "ctl", Z0 + 2 * ZI + 5 * H, 0.0, "pending"); sc(a, "comun-g2-tare", Z0 + 2 * ZI + 5 * H, 999.0, "pending")
    sc(a, "ctl", ACUM + H, 0.0); sc(a, "comun-g2-tare", ACUM + H, 999.0)                       # din viitor
    tr("t1", a, "birou-g1", 1, "modelul comun adaptat pe datele biroului", "generația 1", Z0, "retras",
       "sub martor după 48 bare (3 zile): -5.00", Z0 + ZI, {"diferenta": -5.0, "bare": 48})
    tr("t2", a, "comun-g2-tare", 2, "încredere excesivă: regularizare de 10 ori mai puternică",
       "eroarea măsurată la birou-g1: diferența față de martor -5.00", Z0 + ZI + H, "in_examinare", None, None,
       {"bare": 12, "zile": 3, "candidat": 34 / 3, "martor": 0.0, "diferenta": 34 / 3, "de_la": Z0, "pana_la": Z0 + 2 * ZI + 3 * H,
        "verdict": "in_examinare", "incercari": 2})
    con.execute("INSERT INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", ("*-R01", "comun-g2-tare", 6, Z0 + 2 * ZI, 500, 40, "{}", 0))
    con.execute("INSERT INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", ("*-R01", "comun-g2-tare", 6, Z0 + 3 * ZI, 700, 50, "{}", 0))
    con.execute("INSERT INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", ("*-R01", "birou-g1", 6, Z0 + 3 * ZI + H, 9, 9, "{}", 0))
    # C01-R02: campion promovat (+1) și un candidat (+3) pe aceleași 2 bare → candidatul conduce, +2 față de campion
    a = "C01-R02"
    for k in range(2):
        ts = Z0 + k * H
        sc(a, "ctl", ts, 0.0); sc(a, "camp", ts, 1.0); sc(a, "cand", ts, 3.0)
    tr("t3", a, "camp", 1, "campionul", "generația 1", Z0, "promovat_cercetare", "bate martorul peste marjă", Z0 + 2 * H)
    tr("t4", a, "cand", 2, "candidatul", "eroare", Z0 + H, "in_examinare")
    # C01-R10: reperul ctl-prev există, dar numai în așteptare → lipsă, nu zero (ctl complet ar da altceva)
    a = "C01-R10"
    sc(a, "ctl", Z0, 0.0); sc(a, "comun-g1", Z0, 0.5); sc(a, "ctl-prev", Z0, 0.1, "pending")
    tr("t5", a, "comun-g1", 1, "modelul comun", "generația 1", Z0, "in_examinare")
    con.execute("INSERT INTO acad_puls VALUES ('puls', ?, 0)", (json.dumps({"urmatoarea_bara": ACUM + H, "urmatoarea_reantrenare": ACUM + 6 * H}),))
    # specialistul C01: campion + candidat; două zile evaluate (se ia ULTIMA)
    for tid, rol, m in (("s1", "campion", "specialist-ridge-v1"), ("s2", "candidat", "specialist-v2-h6")):
        con.execute("INSERT INTO comp_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, None, m, "C01", 6, rol, f"ipoteza {m}", "{}", "abc", "def", "d", "r", 7, Z0, Z0))
    def ev(tid, zi, zile, dif, net):
        met = {"net_pb_idee": net, "net_pb_bara": net, "cost_pb": 20.0, "simplu": {"dif": dif, "lim_jos": dif - 10, "p_holm": 0.5},
               "aleator": {"dif": 1.0, "percentila": 50.0}, "cash": {"dif": net}}
        con.execute("INSERT INTO comp_trial_evaluari VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (tid, zi, Z0 + zile * ZI, Z0, Z0 + zile * ZI - H, zile, zile * 20, zile * 80, "x", json.dumps(met), "insuficient", f"{zile}/14 zile"))
    ev("s1", "2026-12-07", 2, 50.0, 1.0); ev("s1", "2026-12-09", 4, 9.0, -30.0)
    ev("s2", "2026-12-07", 2, -50.0, -9.0); ev("s2", "2026-12-09", 4, 34.0, -15.0)
    con.commit()
    con.close()


def _sha():
    return hashlib.sha256(DB.read_bytes()).hexdigest()


def test_academie():
    from pariuai import radar_ceo_birou as R
    F = R.fisa(DB, "C01", ACUM)
    assert F["exista"] and F["desk"] == "C01" and F["nume"] == "Crypto majors", F
    rol = {r["rol"]: r for r in F["academie"]["roluri"]}
    assert len(rol) == 10, len(rol)
    r = rol["R01"]
    c = r["conduce"]
    assert c["model"] == "comun-g2-tare" and c["stare"] == "in_examinare", c
    fm = c["fata_martor"]
    assert fm["bare"] == 12 and fm["zile"] == 3, fm                          # în așteptare și din viitor: excluse
    assert abs(fm["dif"] - 34 / 3) < 1e-3, fm
    se = math.sqrt(((10 - 34 / 3) ** 2 + (20 - 34 / 3) ** 2 + (4 - 34 / 3) ** 2) / 2) / math.sqrt(3)
    assert abs(fm["se_zi"] - se) < 1e-3, (fm["se_zi"], se)
    assert abs(fm["int95"][0] - (34 / 3 - 1.96 * se)) < 1e-3 and abs(fm["int95"][1] - (34 / 3 + 1.96 * se)) < 1e-3, fm
    assert abs(fm["jumatati"][0] - 84 / 6) < 1e-3 and abs(fm["jumatati"][1] - 52 / 6) < 1e-3, fm        # primele / ultimele 6 bare
    assert fm["de_la"] == Z0 and fm["pana_la"] == Z0 + 2 * ZI + 3 * H, fm
    assert c["peste_marja"] is True and r["marja"] == 2.0 and r["unitate"] == "pb", (c["peste_marja"], r["marja"])
    assert r["lipsesc"] == {"bare_verdict": 36, "zile_promovare": 11, "min_bare": 48, "min_zile": 14}, r["lipsesc"]
    assert r["ultima_ipoteza"]["model"] == "comun-g2-tare" and "birou-g1" in r["ultima_ipoteza"]["motiv"], r["ultima_ipoteza"]
    assert r["ultima_decizie"]["model"] == "birou-g1" and r["ultima_decizie"]["stare"] == "retras" and r["ultima_decizie"]["la"] == Z0 + ZI
    assert r["invatat"][0]["model"] == "birou-g1" and r["invatat"][0]["dif"] == -5.0, r["invatat"]
    assert r["ultima_modificare_model"] == {"ultima": Z0 + 3 * ZI, "reantrenari": 2, "n_max": 700}, r["ultima_modificare_model"]
    assert r["urmatoarea_evaluare"] == ACUM + H and r["martor"].startswith("momentum"), r["martor"]
    assert r["campion"] is None and c["fata_campion"] is None
    ok("academia R01: conduce g2 +11,33 pb pe 12 bare / 3 zile (scorul în așteptare și cel din viitor excluse), SE pe zile, ±95%, lipsesc 36 b / 11 z")
    r = rol["R02"]
    assert r["campion"]["model"] == "camp" and r["conduce"]["model"] == "cand", r
    assert r["conduce"]["fata_campion"] == {"dif": 2.0, "bare": 2, "zile": 1, "campion": "camp"}, r["conduce"]["fata_campion"]
    assert abs(r["conduce"]["fata_martor"]["dif"] - 3.0) < 1e-9
    ok("academia R02: candidatul +3 bate campionul promovat +1 pe aceleași bare → conduce, +2 față de campion")
    r = rol["R10"]
    assert r["reper"] == "ctl-prev" and r["conduce"] is None and "ctl-prev" in (r["reper_lipsa"] or ""), r
    assert r["unitate"] == "Brier"
    ok("academia R10: reperul e prevalența (ctl-prev); fără scoruri mature = lipsă cu motivul, nu zero și nu inversarea LONG")
    Z = F["academie"]["rezumat"]
    assert Z["roluri_cu_rezultat"] == 2 and Z["peste_martor"] == 2 and Z["campioni"] == 1 and Z["retrase"] == 1 and Z["promovate"] == 1, Z
    assert F["academie"]["urmatoarea_bara"] == ACUM + H


def test_specialist_lista_control():
    from pariuai import radar_ceo_birou as R
    F = R.fisa(DB, "C01", ACUM)
    S = F["specialist"]
    assert S["exista"] and [x["rol"] for x in S["incercari"]] == ["campion", "candidat"], S
    c, k = S["incercari"]
    assert c["evaluare"]["zi"] == "2026-12-09" and c["evaluare"]["zile"] == 4 and c["lipsesc_zile"] == 10, c
    assert c["evaluare"]["fata_de"]["simplu"]["dif"] == 9.0 and c["evaluare"]["verdict"] == "insuficient"
    assert c["urmatoarea_evaluare"] == Z0 + 5 * ZI, c["urmatoarea_evaluare"]
    assert k["fata_campion"] == {"dif_pb": 25.0, "net_pb_idee": 15.0, "aceeasi_perioada": True}, k["fata_campion"]
    assert S["conduce"] == "s2", S["conduce"]
    ok("specialistul: ultima zi evaluată (4/14, lipsesc 10), candidatul +25 pb față de campion pe aceeași regulă simplă, conduce")
    K = F["control"]
    assert K["ok"] == K["total"] and K["total"] == 10 + 1 + 2, K               # 10 roluri, 1 diferență scrisă, 2 ultime zile
    con = sqlite3.connect(DB)
    r = json.loads(con.execute("SELECT rezultat FROM acad_trials WHERE trial_id = 't2'").fetchone()[0])
    r["diferenta"] += 0.5
    con.execute("UPDATE acad_trials SET rezultat = ? WHERE trial_id = 't2'", (json.dumps(r),))
    con.commit(); con.close()
    K2 = R.fisa(DB, "C01", ACUM)["control"]
    rau = [v for v in K2["verificari"] if not v["ok"]]
    assert len(rau) == 1 and "R01" in rau[0]["cifra"] and rau[0]["bare_db"] == 12, rau
    con = sqlite3.connect(DB)
    r["diferenta"] -= 0.5
    con.execute("UPDATE acad_trials SET rezultat = ? WHERE trial_id = 't2'", (json.dumps(r),))
    con.commit(); con.close()
    ok(f"controlul DB = API {K['ok']}/{K['total']}; o diferență scrisă stricată e prinsă exact o dată")
    L = R.lista(DB, ACUM)
    assert L["exista"] and len(L["birouri"]) == 20, L
    b = next(x for x in L["birouri"] if x["desk"] == "C01")
    assert b["incercari"] == 5 and b["in_examinare"] == 3 and b["retrase"] == 1 and b["promovate"] == 1, b
    assert b["candidati_peste_martor"] == 1 and abs(b["dif_max"] - 11.33) < 1e-9 and b["zile_max"] == 3, b
    assert b["specialist"] == {"zile": 4, "verdict": "insuficient"}, b["specialist"]
    e = next(x for x in L["birouri"] if x["desk"] == "E04")
    assert e["incercari"] == 0 and e["specialist"] is None
    ok("lista: 20 de birouri; C01 5 încercări (3 în examen, 1 retrasă, 1 promovată), 1 peste martor, specialistul 4/14")


def test_numai_citire_si_lipsa():
    from pariuai import radar_ceo_birou as R
    h0 = _sha()
    R.fisa(DB, "C01", ACUM); R.lista(DB, ACUM); R.fisa(DB, "R03", ACUM)
    assert _sha() == h0, "baza s-a schimbat"
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    F = R.fisa(gol, "C01", ACUM)
    assert F["exista"] is False and F["academie"]["motiv"].startswith("lipsă") and F["specialist"]["motiv"].startswith("lipsă"), F
    assert R.lista(gol, ACUM)["exista"] is False
    assert sqlite3.connect(gol).execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    nu = Path(TMP) / "nu_exista.db"
    assert R.fisa(nu, "C01", ACUM)["exista"] is False and not nu.exists()
    assert "necunoscut" in R.fisa(DB, "X99", ACUM)["motiv"]
    F = R.fisa(DB, "E04", ACUM)
    assert F["exista"] is False and "E04" in F["specialist"]["motiv"], F
    ok("numai citire: baza identică octet cu octet; baza goală = lipsă fără tabele; nicio bază creată; birou necunoscut = motiv")


def test_rute_si_panou():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    i = web.index('@app.get("/api/ceo/birouri")')
    bloc = web[i:web.index("@app.get", web.index('@app.get("/api/ceo/birou")') + 10)]
    assert "radar_ceo_birou.lista" in bloc and "radar_ceo_birou.fisa" in bloc, bloc[:200]
    for interzis in ("api_key", "secret", "keyring", "chei"):
        assert interzis not in bloc.lower().replace("nicio cheie", "").replace("fără chei", ""), interzis
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for anc in ('id="cbH"', 'id="cbD"', "/api/ceo/birouri", "/api/ceo/birou?desk=", "function cbOpen", 'id="ciD"', 'id="ceoV"'):
        assert anc in html, anc
    css = html[html.index("/* [RADAR] P5 partea a treia"):html.index(".g84{")]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", css.replace("#cbD", "")), "culoare fixă în CSS-ul nou"
    ok("rutele /api/ceo/birouri și /api/ceo/birou fără chei; panoul: rândul de birouri și fișa; CSS-ul nou fără culori fixe")


if __name__ == "__main__":
    _baza()
    test_academie()
    test_specialist_lista_control()
    test_numai_citire_si_lipsa()
    test_rute_si_panou()
    print(f"\n{len(PASSED)} verificări trecute (Radar 21).")
