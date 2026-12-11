import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] M4 (mandatul 08 §2), partea a doua: registrul organizației — stările candidaților generației.

1. Pe o bază sintetică cu adevăr cunoscut (gen-1 real: `inregistreaza` + `planifica`, apoi emisii / rezultate scrise de test):
   G1-STI mult mai bun decât R1 pe 12 zile → calificat_simulare; G1-DIR mai slab decât fluxul pe 12 zile → suspendat;
   G1-EXE cu 3 zile → in_evaluare (cu data celui mai devreme examen); G1-ACT fără rezultate mature → activ_umbra;
   G1-STI-QWEN „indisponibil” → in_coada; un candidat nou fără loc → in_coada (4/4 locuri), cu loc liber → propus.
   Proba pe reluare (`prov='replay'`) folosește numai emiterile din reluare și nu schimbă starea prospectivă.
   Toate cele 7 stări minime din 08 §2 sunt atinse (arhivat la pasul 3).
2. Idempotent și append-only: pasul următor sub o oră e sărit; pasul forțat și o conexiune nouă („repornire”) nu adaugă
   istoric; registrul generației (gen_candidati / gen_locuri / gen_emisii / gen_rezultate) rămâne neschimbat.
3. Fără viitor și arhivare: rezultatele scrise după `acum` nu intră în examen; suspendat ≥ 14 zile → arhivat (terminal);
   un candidat cu loc care nu mai emite (48 h) deși există evenimente noi → suspendat.
4. Intrarea reală: `coordinator.pas` scrie `organizatie_puls` fără `eroare_organizatie`; ruta `/api/organizatie`.
Pe codul vechi modulul `pariuai.company.organizatie` nu există."""
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
import time

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_000_000 // ZI * ZI           # o zi întreagă (UTC), ca reper


def _baza(p):
    from pariuai.company import generatia as G
    con = sqlite3.connect(p)
    con.executescript(G.SCHEMA)
    con.execute("CREATE TABLE IF NOT EXISTS uf_evenimente (event_id TEXT PRIMARY KEY, ts INTEGER, emis_la INTEGER)")
    os.environ["AITRADING_LUCRU"] = os.path.join(os.path.dirname(p), "lucru_inexistent")
    G.inregistreaza(con, T0)
    G.planifica(con, T0)
    con.commit()
    return con


def _emite(con, cid, zile, p_fn, ref_col, ref_fn, y_fn, seed, scris_la=None, actiune="semnal", net_fn=None, n_pe_zi=12, h=3, pref="", prov="shadow_prospectiv"):
    rng = np.random.default_rng(seed)
    em, rz = [], []
    for z in zile:
        for k in range(n_pe_zi):
            ts = T0 + z * ZI + k * H
            y = int(y_fn(rng))
            p = float(p_fn(y, rng))
            ref = float(ref_fn(y, rng))
            cheie = f"{pref}{cid}:{z}:{k}"
            em.append((cid, cheie, "AAA", h, ts, ts + H, ts + H + 60_000, prov, p,
                       ref if ref_col == "ref_r2" else None, ref if ref_col == "ref_flux" else None, 0, actiune, "{}", None))
            net = float(net_fn(rng)) if net_fn else None
            rz.append((cid, cheie, "AAA", h, ts + (h + 1) * H, y, 1, 10.0, net, None, scris_la if scris_la is not None else ts + (h + 2) * H))
    con.executemany("INSERT OR IGNORE INTO gen_emisii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", em)
    con.executemany("INSERT OR IGNORE INTO gen_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?)", rz)
    con.commit()


def _amprenta(con):
    h = hashlib.sha256()
    for t in ("gen_candidati", "gen_locuri", "gen_emisii", "gen_rezultate"):
        for r in con.execute(f"SELECT * FROM {t} ORDER BY 1, 2"):
            h.update(repr(r).encode())
    return h.hexdigest()


def _date(con):
    # G1-STI: mult mai bun decât R1 pe 12 zile → calificat
    _emite(con, "G1-STI", range(12), lambda y, r: 0.85 if y else 0.15, "ref_r2", lambda y, r: 0.5, lambda r: r.random() < 0.4, 1)
    # G1-DIR: mai slab decât fluxul pe 12 zile → suspendat
    _emite(con, "G1-DIR", range(12), lambda y, r: 0.2 if y else 0.8, "ref_flux", lambda y, r: 0.5, lambda r: r.random() < 0.5, 2,
           actiune="propune_long", net_fn=lambda r: -20.0)
    # G1-EXE: 3 zile → în evaluare
    _emite(con, "G1-EXE", range(9, 12), lambda y, r: 0.7 if y else 0.3, None, lambda y, r: 0.5, lambda r: r.random() < 0.5, 3, actiune="executa")
    # G1-ACT: emite (h = 0, eveniment fără ținte), fără niciun rezultat matur → activ în umbră
    con.execute("INSERT INTO gen_emisii VALUES ('G1-ACT', 'ev-act', '-', 0, ?, NULL, ?, 'replay', NULL, NULL, NULL, 0, 'fara_tinte', '{}', NULL)",
                (T0 + 11 * ZI, T0 + 12 * ZI))
    con.execute("INSERT INTO uf_evenimente VALUES ('ev-ultim', ?, ?)", (T0 + 12 * ZI, T0 + 12 * ZI))
    con.commit()


def test_starile_pe_adevar_cunoscut():
    from pariuai.company import organizatie as O
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "m.db")
        con = _baza(p)
        _date(con)
        acum = T0 + 12 * ZI + 6 * H
        rez = {r["cand_id"]: r for r in O.evalueaza(con, acum)}
        st = {k: v["stare"] for k, v in rez.items()}
        assert st == {"G1-ACT": "activ_umbra", "G1-DIR": "suspendat", "G1-STI": "calificat_simulare", "G1-EXE": "in_evaluare",
                      "G1-STI-QWEN": "in_coada"}, st
        c_sti = rez["G1-STI"]["examen"]["conditii"][0]
        assert c_sti["stare"] == "trece" and c_sti["zile"] == 12 and c_sti["limita_inferioara_holm"] > 0, c_sti
        c_dir = {c["cheie"]: c["stare"] for c in rez["G1-DIR"]["examen"]["conditii"]}
        assert c_dir == {"brier_vs_flux": "pica", "net_propuneri": "pica"}, c_dir
        assert rez["G1-EXE"]["examen"]["zile"] == 3 and rez["G1-EXE"].get("examen_cel_mai_devreme") == (acum // ZI + 7) * ZI
        assert "neevaluabile aici: filtrare_net" in rez["G1-EXE"]["motiv"], rez["G1-EXE"]["motiv"]
        assert "serviciul" in rez["G1-STI-QWEN"]["motiv"]
        # proba pe reluare (nu e dovadă): emiteri „replay” proaste ale lui G1-STI → suspendat numai în probă
        _emite(con, "G1-STI", range(12), lambda y, r: 0.1 if y else 0.9, "ref_r2", lambda y, r: 0.5, lambda r: r.random() < 0.4, 4,
               pref="reluare:", prov="replay")
        rr = {r["cand_id"]: r["stare"] for r in O.evalueaza(con, acum, "replay")}
        assert rr["G1-STI"] == "suspendat" and rr["G1-DIR"] == "activ_umbra", rr
        assert {r["cand_id"]: r["stare"] for r in O.evalueaza(con, acum)}["G1-STI"] == "calificat_simulare"
        # un candidat nou al generației 2: 4/4 locuri ocupate → în coadă; cu un loc liber → propus
        con.execute("INSERT INTO gen_candidati (cand_id, familie, parinte, generatie, stare, creat_la) VALUES ('G2-X', 'activitate', 'G1-ACT', 2, 'propus', ?)", (acum,))
        r = {x["cand_id"]: x for x in O.evalueaza(con, acum)}["G2-X"]
        assert r["stare"] == "in_coada" and "4/4" in r["motiv"], r
        con.execute("DELETE FROM gen_locuri WHERE cand_id = 'G1-EXE'")
        r = {x["cand_id"]: x for x in O.evalueaza(con, acum)}
        assert r["G2-X"]["stare"] == "propus", r["G2-X"]
        assert r["G1-EXE"]["stare"] == "in_coada"                # fără loc (eliberat de planificator) → așteaptă
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_idempotent_append_only_si_numai_citire():
    from pariuai.company import organizatie as O
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "m.db")
        con = _baza(p)
        _date(con)
        a0 = _amprenta(con)
        acum = T0 + 12 * ZI + 6 * H
        puls = O.pas(con, acum, acum)
        assert puls["candidati"] == 5 and puls["schimbari"] == 5, puls
        assert puls["pe_stare"]["calificat_simulare"] == 1 and puls["pe_stare"]["suspendat"] == 1, puls
        assert O.pas(con, acum + 60_000, acum + 60_000).get("sarit") == "pas recent"
        assert O.pas(con, acum + 120_000, acum + 120_000, fortat=True)["schimbari"] == 0
        n0 = con.execute("SELECT COUNT(*) FROM organizatie_istoric").fetchone()[0]
        con.close()
        con = sqlite3.connect(p)                                 # „repornirea”: aceeași bază, conexiune nouă
        assert O.pas(con, acum + 2 * H, acum + 2 * H)["schimbari"] == 0
        assert con.execute("SELECT COUNT(*) FROM organizatie_istoric").fetchone()[0] == n0 == 5
        assert con.execute("SELECT COUNT(*) FROM organizatie_stari").fetchone()[0] == 5
        assert _amprenta(con) == a0                              # registrul generației neatins
        s = O.stare(con, acum + 2 * H)
        sr = O.stare(con, acum + 2 * H, reluare=True)
        assert sr["proba_pe_reluare"] is True and con.execute("SELECT COUNT(*) FROM organizatie_istoric").fetchone()[0] == n0
        assert s["stari_definite"] == list(O.STARI) and len(s["istoric"]) == 5 and s["ultimul_pas"]["versiune"] == O.VERSIUNE
        con.close()
        s = O.stare_db(p)                                        # citirea pentru API, numai citire
        assert s["pe_stare"]["in_coada"] == 1 and s["pe_stare"]["activ_umbra"] == 1
        json.dumps(s, default=str)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_fara_viitor_arhivare_si_oprire():
    from pariuai.company import organizatie as O
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "m.db")
        con = _baza(p)
        _date(con)
        acum = T0 + 12 * ZI + 6 * H
        # rezultate scrise DUPĂ `acum` (care ar face G1-STI să pice): nu intră în examen
        _emite(con, "G1-STI", range(12), lambda y, r: 0.0 if y else 1.0, "ref_r2", lambda y, r: 0.5, lambda r: r.random() < 0.4, 9,
               scris_la=acum + H, n_pe_zi=1, h=3, pref="viitor:")
        rez = {r["cand_id"]: r for r in O.evalueaza(con, acum)}
        assert rez["G1-STI"]["stare"] == "calificat_simulare", rez["G1-STI"]["motiv"]
        rez2 = {r["cand_id"]: r for r in O.evalueaza(con, acum + 2 * H)}
        assert rez2["G1-STI"]["examen"]["randuri_mature"] > rez["G1-STI"]["examen"]["randuri_mature"]
        # suspendat ≥ 14 zile → arhivat (terminal)
        O.pas(con, acum, acum)
        assert con.execute("SELECT stare FROM organizatie_stari WHERE cand_id = 'G1-DIR'").fetchone()[0] == "suspendat"
        t2 = acum + 15 * ZI
        con.execute("INSERT INTO uf_evenimente VALUES ('ev-t2', ?, ?)", (t2, t2))
        for cid in ("G1-ACT", "G1-STI", "G1-EXE", "G1-DIR"):   # toți emit în continuare (nu sunt opriți)
            con.execute("INSERT INTO gen_emisii VALUES (?, 'ev-t2', '-', 0, ?, NULL, ?, 'replay', NULL, NULL, NULL, 0, 'fara_tinte', '{}', NULL)", (cid, t2, t2))
        con.commit()
        O.pas(con, t2, t2)
        assert con.execute("SELECT stare FROM organizatie_stari WHERE cand_id = 'G1-DIR'").fetchone()[0] == "arhivat"
        O.pas(con, t2 + 2 * H, t2 + 2 * H)
        assert con.execute("SELECT stare FROM organizatie_stari WHERE cand_id = 'G1-DIR'").fetchone()[0] == "arhivat"
        ist = con.execute("SELECT din_stare, stare FROM organizatie_istoric WHERE cand_id = 'G1-DIR' ORDER BY la").fetchall()
        assert ist == [(None, "suspendat"), ("suspendat", "arhivat")], ist
        # toate cele 7 stări minime au fost atinse în aceste scenarii
        vazute = {r[0] for r in con.execute("SELECT DISTINCT stare FROM organizatie_istoric")} | {"propus", "in_coada"}
        assert vazute >= set(O.STARI), vazute
        # un candidat cu loc care nu mai emite deși există evenimente noi (48 h) → suspendat
        t3 = t2 + 3 * ZI
        con.execute("INSERT INTO uf_evenimente VALUES ('ev-t3', ?, ?)", (t3, t3))
        con.commit()
        rez3 = {r["cand_id"]: r for r in O.evalueaza(con, t3)}
        assert rez3["G1-ACT"]["stare"] == "suspendat" and "nu emite" in rez3["G1-ACT"]["motiv"], rez3["G1-ACT"]
        assert rez3["G1-STI"]["stare"] == "calificat_simulare"   # știrile nu depind de evenimentele uf
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_intrarea_reala_si_ruta():
    from pariuai.store import Store
    from pariuai.company import academy as A, coordinator as C
    d = tempfile.mkdtemp()
    try:
        os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru_inexistent")
        p2 = os.path.join(d, "n.db")
        Store(p2)
        con = sqlite3.connect(p2)
        con.executescript(A.SCHEMA)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        acum = int(time.time() * 1000)
        C.pas(con, E, acum, acum)
        C.pas(con, E, acum + 1000, acum + 1000)
        assert con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_organizatie'").fetchone()[0] == 0, \
            con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_organizatie'").fetchone()
        f = con.execute("SELECT valoare FROM organizatie_puls WHERE cheie = 'puls'").fetchall()
        assert len(f) == 1 and json.loads(f[0][0])["candidati"] == 5, f
        st = dict(con.execute("SELECT cand_id, stare FROM organizatie_stari").fetchall())
        assert st["G1-STI-QWEN"] == "in_coada" and st["G1-ACT"] == "activ_umbra", st
        con.close()
        src = open(os.path.join(ROOT, "pariuai", "web.py"), encoding="utf-8").read()
        assert '@app.get("/api/organizatie")' in src and "organizatie.stare_db" in src
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_starile_pe_adevar_cunoscut()
    test_idempotent_append_only_si_numai_citire()
    test_fara_viitor_arhivare_si_oprire()
    test_intrarea_reala_si_ruta()
    print("test_ai_39: OK (4 verificări)")
