import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[CONT] 30 — mandatul 10 §4: repornirea din checkpoint pe registrele contului firmei (`pm_*`), fără ordine dublate.

Adevăr cunoscut, pe o bază sintetică (2 politici × 4 birouri × 30 de bare orare, idei pe 6 h, funding pe fiecare oră):
  1. oprire forțată între ordine și decizie pe o conexiune în AUTOCOMMIT, apoi repornire: registrele = referința (pe codul
     vechi ordinele rămâneau scrise fără decizie și contul se bloca la repornire / dubla ținta);
  2. două instanțe care rulează deodată pe aceeași bază: o singură finanțare pe oră (pe codul vechi: decontată de două ori);
  3. proba `contabilitate_repornire.proba`: 24 de bare, opriri în toate cele 5 puncte, livrări duble, ore oprite → 0 abateri
     pe ambele conexiuni; o probă cu o „repornire” care dublează ordinele e prinsă (verdict „pică”);
  4. `control` pe registre reale construite cu defecte cunoscute: ordin dublat, execuție peste ordin, comision dublu,
     finanțare dublă, bară sărită, oră deținută fără finanțare → fiecare numărat exact; pe registrele curate: 0;
  5. `pas` din coordonator: un rând în `cont_repornire`, al doilea pas în 6 ore nu scrie nimic; `/api/firma` și ruta.
Baza de test e în folderul temporar al sistemului; nimic din `date\\` nu se atinge. Nicio conexiune nu rămâne deschisă."""
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pariuai.company import positions as P          # noqa: E402
from pariuai import contabilitate_repornire as R     # noqa: E402

H = 3_600_000
T0 = 1_764_547_200_000          # 1.12.2025 00:00 UTC (în trecut la orice oră a rulării)
TMP = Path(tempfile.mkdtemp(prefix="test_cont_30_"))
PASSED = []
SIMB = ["AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "DDD/USD:USD", "EEE/USD:USD"]
DESKS = ["C01", "C02", "C03", "C04"]


def ok(msg):
    PASSED.append(msg)
    print("  ok:", msg)


def _pret(s, i):
    b = 100.0 + 10 * SIMB.index(s)
    return b * (1 + 0.004 * ((i * (3 + SIMB.index(s))) % 7 - 3))


def construieste(cale: Path, bare: int = 30):
    """Baza sintetică: deciziile coordonatorilor, cotațiile și ratele; registrele pm_* goale."""
    con = sqlite3.connect(str(cale))
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("CREATE TABLE acad_decizii (ts INTEGER, desk TEXT, model TEXT, pozitii TEXT, PRIMARY KEY (ts, desk, model));"
                          "CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));"
                          "CREATE TABLE st_funding_oficial (symbol TEXT, ts INTEGER, absolut REAL, relativ REAL, PRIMARY KEY (symbol, ts));")
        P.migreaza(con)
        for i in range(bare):
            T = T0 + i * H
            for s in SIMB:
                px = _pret(s, i)
                con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?)", (s, T, px * 0.9995, px * 1.0005))
                con.execute("INSERT INTO funding VALUES (?,?,?)", (s, T, 0.0001 * (1 + SIMB.index(s) % 3)))
            for model in P.CONTURI:
                for k, d in enumerate(DESKS):
                    poz = []
                    if (i + k) % 3 == 0:
                        s = SIMB[(i + k) % len(SIMB)]
                        sens = 1 if (i + k + (model == "coord-g1")) % 2 == 0 else -1
                        poz.append({"symbol": s, "sens": sens, "w_cro": 0.03 + 0.01 * k})
                    con.execute("INSERT INTO acad_decizii VALUES (?,?,?,?)", (T, d, model, json.dumps(poz)))
        con.commit()
    finally:
        con.close()


def _ruleaza_toate(cale: Path, autocommit=False, de_la=0, pana=None):
    con = sqlite3.connect(str(cale), timeout=30)
    if autocommit:
        con.isolation_level = None
    try:
        ts = [r[0] for r in con.execute("SELECT DISTINCT ts FROM acad_decizii ORDER BY ts")]
        for T in ts[de_la:pana]:
            P.pas(con, T, T)
        return R.instantaneu(con)
    finally:
        con.close()


def test_oprire_in_autocommit():
    base = TMP / "b1.db"
    construieste(base)
    ref = TMP / "ref1.db"
    shutil.copyfile(base, ref)
    a = _ruleaza_toate(ref)
    assert all(len(x["ordine"]) > 5 and x["jurnal"].get("finantare", (0, 0))[0] > 5 for x in a.values()), \
        {c: (len(x["ordine"]), x["jurnal"].get("finantare")) for c, x in a.items()}
    rep = TMP / "rep1.db"
    shutil.copyfile(base, rep)
    con = sqlite3.connect(str(rep), timeout=30)
    con.isolation_level = None                                   # autocommit: fiecare instrucțiune se scrie imediat
    ts = [r[0] for r in con.execute("SELECT DISTINCT ts FROM acad_decizii ORDER BY ts")]
    opriri, erori = 0, []
    try:
        for i, T in enumerate(ts):
            if i % 4 == 2:                                        # oprire după ordine / execuții, înaintea deciziei
                try:
                    P.pas(R._ConProba(con, "inainte_de_decizie", 1), T, T)
                except R._Prabusire:
                    opriri += 1
                    con.close()
                    con = sqlite3.connect(str(rep), timeout=30)
                    con.isolation_level = None
            try:
                P.pas(con, T, T)
            except Exception as e:                                # pe codul vechi: cheie duplicată la repornire
                erori.append(repr(e)[:120])
                con.rollback() if con.in_transaction else None
        b = R.instantaneu(con)
    finally:
        con.close()
    cmp = R.compara(a, b)
    assert opriri >= 6, opriri
    assert not erori, erori[:3]
    assert cmp["abateri"] == 0, json.dumps(cmp, default=str)[:1500]
    n_ord = sum(len(x["ordine"]) for x in a.values())
    ok(f"autocommit + {opriri} opriri între ordine și decizie, apoi repornire: 0 erori, 0 abateri față de referință "
       f"({n_ord} ordine, {sum(len(x['decizii']) for x in a.values())} decizii, capitalul la cent)")


class _Instanta(threading.Thread):
    """O instanță a aplicației care rulează `positions.pas` pe aceeași bază, cu puncte de întâlnire deterministe."""

    def __init__(self, cale, T, cine, ev):
        super().__init__(daemon=True)
        self.cale, self.T, self.cine, self.ev, self.eroare = cale, T, cine, ev, None

    def run(self):
        con = sqlite3.connect(str(self.cale), timeout=30)
        try:
            P.pas(_Sincron(con, self.cine, self.ev), self.T, self.T)
        except Exception as e:                                    # noqa: BLE001
            self.eroare = repr(e)
        finally:
            con.close()


class _Sincron(R._ConProba):
    """A: așteaptă (cel mult 2 s) ca B să fi verificat finanțarea înainte să scrie; B: după verificare, așteaptă commitul lui A."""

    def __init__(self, con, cine, ev):
        super().__init__(con)
        self.cine, self.ev = cine, ev

    def execute(self, sql, par=()):
        u = " ".join(sql.split()).upper()
        if self.cine == "A" and u.startswith("INSERT INTO PM_JURNAL (CONT, TS, TIP, SYMBOL, SUMA_USD) VALUES"):
            self.ev["b_a_verificat"].wait(2.0)
        r = self._c.execute(sql, par)
        if self.cine == "B" and u.startswith("SELECT 1 FROM PM_JURNAL WHERE CONT = ? AND TS = ? AND TIP = 'FINANTARE'"):
            self.ev["b_a_verificat"].set()
            self.ev["a_comis"].wait(5.0)
        return r

    def commit(self):
        r = self._c.commit()
        if self.cine == "A":
            self.ev["a_comis"].set()
        return r


def test_doua_instante_deodata():
    base = TMP / "b2.db"
    construieste(base)
    _ruleaza_toate(base, pana=12)                                # pozițiile deschise până la bara 12
    ts = None
    con = sqlite3.connect(str(base))
    try:
        ts = [r[0] for r in con.execute("SELECT DISTINCT ts FROM acad_decizii ORDER BY ts")]
        poz = con.execute("SELECT COUNT(*) FROM pm_pozitii WHERE ABS(cantitate) > 1e-12").fetchone()[0]
    finally:
        con.close()
    assert poz >= 2, poz
    T = ts[12]
    ev = {"b_a_verificat": threading.Event(), "a_comis": threading.Event()}
    a, b = _Instanta(base, T, "A", ev), _Instanta(base, T, "B", ev)
    a.start()
    b.start()
    a.join(30)
    b.join(30)
    assert not a.is_alive() and not b.is_alive()
    assert a.eroare is None and b.eroare is None, (a.eroare, b.eroare)
    con = sqlite3.connect(str(base))
    try:
        st = R.instantaneu(con)
        dec = {c: len(x["decizii"]) for c, x in st.items()}
        fin_T = con.execute("SELECT COUNT(*) FROM pm_jurnal WHERE tip = 'finantare' AND ts = ?", (T,)).fetchone()[0]
    finally:
        con.close()
    dubl = sum(x["fin_dublate"] for x in st.values())
    assert dubl == 0, (dubl, fin_T)
    assert all(n == 13 for n in dec.values()), dec
    ok(f"două instanțe deodată pe bara 13: {fin_T} finanțări pe ora ei, 0 dublate (pe codul vechi: decontate de două ori), "
       f"o singură decizie pe cont")


def test_proba_controlata():
    base = TMP / "b3.db"
    construieste(base)
    con = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
    try:
        r = R.proba(con, ore=24, director=str(TMP))
    finally:
        con.close()
    assert r["stare"] == "ok" and r["bare"] == 24, r
    assert r["verdict"] == "trece", json.dumps(r, default=str)[:2000]
    for v in ("implicita", "autocommit"):
        x = r["variante"][v]
        assert x["opriri_efective"] >= 5 and set(x["pe_punct"]) == set(R.PUNCTE), (v, x["pe_punct"], x["opriri_efective"])
        assert x["livrari_duble"] >= 1 and x["ore_oprit"] >= 1, x
        assert x["ordine_dublate"] == 0 and x["executii_dublate"] == 0 and x["finantari_dublate"] == 0 and x["decizii_pierdute"] == 0, x
        assert all(abs(c["capital_final_dif"]) < 1e-9 for c in x["conturi"].values()), x["conturi"]
    ref = r["referinta"]
    assert all(c["ordine"] > 5 and c["finantari"] > 5 for c in ref.values()), ref
    assert not any(TMP.glob("repornire_*")), list(TMP.glob("repornire_*"))     # copia temporară e ștearsă
    vi = r["variante"]["implicita"]
    ok(f"proba pe 24 de bare: {vi['opriri_efective']} opriri în toate cele 5 puncte, {vi['livrari_duble']} livrări duble, "
       f"{vi['ore_oprit']} ore oprite → implicit și autocommit: 0 ordine / execuții / finanțări dublate, 0 decizii pierdute, "
       f"capitalul identic; copia temporară ștearsă")

    # o „repornire” care dublează ordinele (pasul refăcut fără idempotență) e prinsă
    def pas_stricat(con, acum, emis, max_bare=400):
        n = P.pas(con, acum, emis, max_bare)
        try:
            c = con._c if isinstance(con, R._ConProba) else con
            if c.in_transaction:
                c.commit()
            for oid, did, cont, s, fel, q, ts_ in c.execute("SELECT ordin_id, decizie_id, cont, symbol, fel, cantitate, creat_ts FROM pm_ordine "
                                                              "WHERE creat_ts = ? AND ordin_id NOT LIKE '%#bis'", (int(acum),)).fetchall():
                c.execute("INSERT INTO pm_ordine VALUES (?,?,?,?,?,?,0,'activ',?,NULL)", (oid + "#bis", did, cont, s, fel, q, ts_))
            c.commit()
        except Exception:                                          # noqa: BLE001
            pass
        return n

    con = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
    try:
        r2 = R.proba(con, ore=12, director=str(TMP), variante=("implicita",), ref_pas=None)
        rs = R.proba(con, ore=12, director=str(TMP), variante=("implicita",), ref_pas=pas_stricat)
    finally:
        con.close()
    assert r2["verdict"] == "trece", r2["verdict"]
    # cu pasul stricat și referința stricată ar fi identice; comparăm stricatul cu referința corectă
    con = sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True)
    d = Path(tempfile.mkdtemp(prefix="repornire_", dir=str(TMP)))
    try:
        bare, _ = R._baza_probei(con, d / "b.db", 12, None)
        shutil.copyfile(d / "b.db", d / "r.db")
        shutil.copyfile(d / "b.db", d / "s.db")
        bun = R._ruleaza(d / "r.db", bare, None, False)
        rau = R._ruleaza(d / "s.db", bare, R._plan(len(bare), 32), False, pas_stricat)
        cmp = R.compara(bun["stare"], rau["stare"])
    finally:
        con.close()
        R._sterge(str(d))
    nd = sum(c["ordine_dublate"] for c in cmp["conturi"].values())
    assert nd > 0 and cmp["abateri"] > 0, cmp
    ok(f"o repornire care dublează ordinele e prinsă: {nd} ordine dublate față de referință (verdict „pică”)")
    _ = rs


def _registre_cu_defecte(cale: Path):
    """Registrele curate (8 bare), apoi defecte cunoscute, scrise direct."""
    construieste(cale, bare=10)
    _ruleaza_toate(cale, pana=8)
    con = sqlite3.connect(str(cale))
    try:
        cont = "firma:regula-simpla"
        curat = R.control(con, rep=[])
        # 1 ordin dublat (aceeași decizie și instrument, încă o dată)
        o = con.execute("SELECT ordin_id, decizie_id, cont, symbol, fel, cantitate, creat_ts FROM pm_ordine WHERE cont = ? ORDER BY creat_ts LIMIT 1", (cont,)).fetchone()
        con.execute("INSERT INTO pm_ordine VALUES (?,?,?,?,?,?,0,'activ',?,NULL)", (o[0] + "#bis", o[1], o[2], o[3], o[4], o[5], o[6]))
        # 1 execuție peste ordin (+ comisionul ei, dublat)
        e = con.execute("SELECT exec_id, ordin_id, cont, symbol, ts, cantitate, pret, mijloc, comision_usd, pnl_realizat_usd FROM pm_executii "
                        "WHERE cont = ? ORDER BY ts DESC LIMIT 1", (cont,)).fetchone()
        con.execute("INSERT INTO pm_executii VALUES (?,?,?,?,?,?,?,?,?,?)", (e[0] + "#bis", *e[1:]))
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd, ordin_id, exec_id) VALUES (?,?,?,?,?,?,?)",
                    (cont, e[4], "comision", e[3], -e[8], e[1], e[0]))
        # 1 finanțare dublă
        f = con.execute("SELECT cont, ts, tip, symbol, suma_usd FROM pm_jurnal WHERE cont = ? AND tip = 'finantare' ORDER BY ts LIMIT 1", (cont,)).fetchone()
        con.execute("INSERT INTO pm_jurnal (cont, ts, tip, symbol, suma_usd) VALUES (?,?,?,?,?)", f)
        # 1 oră deținută nedecontată (rata există)
        g = con.execute("SELECT id, ts, symbol FROM pm_jurnal WHERE cont = ? AND tip = 'finantare' ORDER BY ts DESC LIMIT 1", (cont,)).fetchone()
        con.execute("DELETE FROM pm_jurnal WHERE id = ?", (g[0],))
        # 1 bară sărită: decizia coordonatorului există, decizia contului nu (ultima bară scoasă din mijloc)
        ts = [r[0] for r in con.execute("SELECT ts FROM pm_decizii WHERE cont = ? ORDER BY ts", (cont,))]
        mij = ts[len(ts) // 2]
        con.execute("DELETE FROM pm_decizii WHERE cont = ? AND ts = ?", (cont, mij))
        # 1 oră fără nicio decizie a coordonatorului (aplicația oprită), lângă o repornire
        gol = ts[2]
        con.execute("DELETE FROM acad_decizii WHERE ts = ? AND model = 'coord-ctl-1'", (gol,))
        con.execute("DELETE FROM pm_decizii WHERE cont = ? AND ts = ?", (cont, gol))
        con.commit()
        return curat, {"ordin": o[0], "exec": e[0], "fin": f[1], "nedecontat": g[1], "sarita": mij, "gol": gol}
    finally:
        con.close()


def test_controlul_registrelor():
    cale = TMP / "c4.db"
    curat, defecte = _registre_cu_defecte(cale)
    for x in curat["conturi"]:
        assert x["dubluri_total"] == 0 and x["reconciliere"]["ok"], x
        assert x["goluri"]["bare_sarite_cu_cotatie"] == 0 and x["goluri"]["ore_fara_decizia_coordonatorului"] == 0, x["goluri"]
        assert x["finantare"]["nedecontate_cu_rata"] == 0 and x["finantare"]["fara_pozitie"] == 0, x["finantare"]
        assert x["finantare"]["ore_detinute"] > 5 and x["finantare"]["decontate"] == x["finantare"]["ore_detinute"], x["finantare"]
    con = sqlite3.connect(f"file:{cale.as_posix()}?mode=ro", uri=True)
    try:
        rep = [{"ts": defecte["gol"] + 10 * 60_000, "mesaj": "Actualizare instalată (abc); toate testele au trecut."}]
        c = R.control(con, rep=rep)
    finally:
        con.close()
    x = {k["cont"]: k for k in c["conturi"]}["firma:regula-simpla"]
    y = {k["cont"]: k for k in c["conturi"]}["firma:candidat"]
    assert x["ordine"]["dublate"] == 1, x["ordine"]
    assert x["executii"]["peste_ordin"] == 1 and x["executii"]["comision_dublu"] == 1, x["executii"]
    assert x["finantare"]["dublate"] == 1 and x["finantare"]["nedecontate_cu_rata"] == 1, x["finantare"]
    assert x["goluri"]["bare_sarite_cu_cotatie"] == 1, x["goluri"]
    assert x["goluri"]["ore_fara_decizia_coordonatorului"] == 1 and x["goluri"]["intervale"][0]["repornire_aproape"], x["goluri"]
    assert not x["reconciliere"]["ok"], x["reconciliere"]
    assert x["dubluri_total"] == 4, x["dubluri_total"]
    assert y["dubluri_total"] == 0 and y["reconciliere"]["ok"], y
    assert c["dubluri_total"] == 4 and c["reporniri_supraveghetor"]["in_fereastra"] == 1, c["reporniri_supraveghetor"]
    ok("controlul registrelor: curat = 0 dubluri / 0 goluri / toate orele deținute decontate; cu defecte cunoscute: ordin dublat 1, "
       "execuție peste ordin 1, comision dublu 1, finanțare dublă 1, oră nedecontată 1, bară sărită 1, oră fără coordonator 1 "
       "(lângă repornire), reconcilierea pică — exact; celălalt cont: 0")


def test_pas_coordonator_si_ruta():
    cale = TMP / "c5.db"
    construieste(cale, bare=30)
    _ruleaza_toate(cale)
    con = sqlite3.connect(str(cale), timeout=30)
    try:
        u = con.execute("SELECT MAX(ts) FROM pm_decizii").fetchone()[0]
        r = R.pas(con, u, u + 60_000)
        assert r is not None and r["verdict"] == "trece", (r or {}).get("verdict")
        assert R.pas(con, u, u + 120_000) is None                  # al doilea pas în 6 ore: nimic
        n = con.execute("SELECT COUNT(*) FROM cont_repornire").fetchone()[0]
        assert n == 1, n
        assert "proba:" in r["text"] and "trece" in r["text"], r["text"]
    finally:
        con.close()
    s = P.sumar(cale, u)
    assert s["repornire"]["verdict"] == "trece", s.get("repornire")

    class _St:
        path = cale

    class _Eng:
        store = _St()
    d = R.din_motor(_Eng(), proba_acum=False)
    assert d["ultimul"]["verdict"] == "trece" and d["acum"]["verdict"] == "trece" and "proba" not in d["acum"], d["acum"].get("verdict")
    from pariuai import contabilitate_schema as cs
    cols = [c[0] for c in cs.TABELE["cont_repornire"]["coloane"]]
    con = sqlite3.connect(str(cale))
    try:
        assert cols == [r[1] for r in con.execute("PRAGMA table_info(cont_repornire)")], cols
    finally:
        con.close()
    src = (Path(__file__).resolve().parent.parent / "pariuai" / "web.py").read_text(encoding="utf-8")
    assert '"/api/repornire"' in src
    src = (Path(__file__).resolve().parent.parent / "pariuai" / "company" / "coordinator.py").read_text(encoding="utf-8")
    assert "contabilitate_repornire.pas(con, acum, emis)" in src
    ok(f"pas din coordonator: un rând în cont_repornire (verdict {r['verdict']}, {r['durata_ms']} ms), al doilea în 6 h nimic; "
       f"/api/firma → repornire; /api/repornire (ultimul + controlul de acum); schema documentată")


if __name__ == "__main__":
    print("[CONT] 30 — mandatul 10 §4: repornirea din checkpoint pe registrele pm_* fără ordine dublate")
    try:
        test_oprire_in_autocommit()
        test_doua_instante_deodata()
        test_proba_controlata()
        test_controlul_registrelor()
        test_pas_coordonator_si_ruta()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK — {len(PASSED)} verificări")
