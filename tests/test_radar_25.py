import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 25 — M6, ultima parte (mandatul 08 §5 și §2): birourile virtuale și departamentele, ce decizii a schimbat coordonarea.

Pe registre sintetice cu schema reală (`company/organizare.py`, `company/influenta.py`, `company/academy.py`, `company/generatia.py`):
- biroul virtual VB-R10 (C01-R10, C02-R10): perechile cu / fără din inf_decizii — 6 perechi, 4 decizii schimbate (3 poziții,
  1 mărime), 3 maturate: +10 / −2,5 / −30 pb → −22,50 pb = −22,50 USD la 10.000 USD; reluare 3 / 2 / 2 (−20,00), în timp
  real 3 / 2 / 1 (−2,50); de la înființare = în timp real; bară cu bară media membrilor (0 / −10 / −1,25 / în așteptare) =
  −11,25 pb, 3 bare cu schimbări din 4; cea mai bună schimbare +10 (C01, SHORT ETH → CASH), contraexemplul −30 (C02, CASH →
  SHORT SOL); istoricul append-only; refuzul misiunii;
- departamentul DP (2 birouri virtuale): decizia comună față de traseul direct, zi cu zi — în organizare-1 cele două formule
  (media / suma împărțită la numărul birourilor) dau aceeași cifră → 0 zile diferite (constatare transmisă sesiunii principale);
- fișa membrului: motivul nașterii, părintele (generația 1), deciziile datate (cele mai noi întâi), contraexemplul (−2,5 pb,
  schimbarea de mărime), efectul față de control, examenul (inf_examen); cheie greșită = „nu există”;
- numărătorile 08 §2 (ipoteze 4, născute automat 2, birouri virtuale 2, departamente 1) și în arborele generațiilor
  (`radar_arbore`: birouri_virtuale / departamente din registru, nu scrise fix);
- controlul DB = API 8/8; o decizie neschimbată cu net diferit (stricată în copie) e prinsă de două verificări;
- numai citire: baza identică octet cu octet; fără registre = „nu există încă”, fără tabele create; bază lipsă refuzată;
- rutele fără chei; blocul din pagină; CSS fără culori fixe; nicio funcție declarată de două ori; pornirea întârziată a
  blocurilor lente (traseul, arborele, organizarea).
Rulează: python tests/test_radar_25.py"""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from collections import Counter
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar25_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
ZI = 24 * H
T0 = 1_796_000_000_000 // ZI * ZI + 9 * H
DB = Path(TMP) / "memorie.db"
ETH, BTC, SOL, XRP = "ETH/USD:USD", "BTC/USD:USD", "SOL/USD:USD", "XRP/USD:USD"
M1, M2, M3 = "C01-R10|birou-g1", "C02-R10|birou-g1", "E03-R06|comun-g1"


def ok(msg):
    PASSED.append(msg)
    print("OK  ", msg)


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _p(sym=None, sens=0, w=0.10):
    return json.dumps([] if sym is None else [{"symbol": sym, "sens": sens, "voturi": 3, "p": 0.6, "cost": 20, "fund": 0, "w_cio": w}])


def construieste(db: Path) -> None:
    from pariuai.company import academy, generatia, influenta, organizare
    con = sqlite3.connect(db)
    try:
        con.executescript(academy.SCHEMA)
        con.executescript(influenta.SCHEMA)
        con.executescript(organizare.SCHEMA)
        con.executescript(generatia.SCHEMA)
        tr = "INSERT INTO acad_trials (trial_id, analyst_id, desk, rol, model, parinte, generatie, ipoteza, motiv, creat_la, stare) VALUES (?,?,?,?,?,?,?,?,?,?,?)"
        con.execute(tr, ("p1", "C01-R10", "C01", "R10", "comun-g1", None, 1, "versiunea comună a rolului", None, T0 - 5 * ZI, "retras"))
        con.execute(tr, ("t1", "C01-R10", "C01", "R10", "birou-g1", "p1", 2, "model propriu al biroului",
                         "eroarea măsurată la comun-g1: diferența față de martor -0.20", T0 - 3 * ZI, "in_examinare"))
        con.execute(tr, ("t2", "C02-R10", "C02", "R10", "birou-g1", None, 1, "model propriu al biroului", None, T0 - 3 * ZI, "in_examinare"))
        con.execute(tr, ("t3", "E03-R06", "E03", "R06", "comun-g1", "p1", 2, "știri comune", "eroare", T0 - 3 * ZI, "in_examinare"))
        rows = []

        def baza(ts, desk, poz, net, stare, prov):
            rows.append((ts, desk, "-", "-", "baza", "x", poz, prov, net, 1, stare, ts + H // 4))

        def cu(ts, desk, mbr, poz, net, stare, prov):
            a, m = mbr.split("|")
            rows.append((ts, desk, a, m, "cu", "x", poz, prov, net, 1, stare, ts + H // 4))
        R, S = "replay", "shadow_prospectiv"
        # C01-R10 pe biroul C01
        baza(T0, "C01", _p(), 0.0, "complete", R);                 cu(T0, "C01", M1, _p(), 0.0, "complete", R)             # aceeași (CASH)
        baza(T0 + H, "C01", _p(ETH, -1), -10.0, "complete", R);    cu(T0 + H, "C01", M1, _p(), 0.0, "complete", R)         # poziții: +10
        baza(T0 + 2 * H, "C01", _p(BTC, 1), 5.0, "complete", S);   cu(T0 + 2 * H, "C01", M1, _p(BTC, 1, 0.05), 2.5, "complete", S)  # mărime: −2,5
        baza(T0 + 3 * H, "C01", _p(), None, "pending", S);         cu(T0 + 3 * H, "C01", M1, _p(ETH, -1), None, "pending", S)  # în așteptare
        # C02-R10 pe biroul C02
        baza(T0 + H, "C02", _p(), 0.0, "complete", R);             cu(T0 + H, "C02", M2, _p(SOL, -1), -30.0, "complete", R)  # poziții: −30
        baza(T0 + 2 * H, "C02", _p(XRP, 1), 4.0, "complete", S);   cu(T0 + 2 * H, "C02", M2, _p(XRP, 1), 4.0, "complete", S)  # aceeași
        # E03-R06 (al doilea birou virtual), numai în timp real
        baza(T0 + 2 * H, "E03", _p(), 0.0, "complete", S);         cu(T0 + 2 * H, "E03", M3, _p(BTC, 1), 6.0, "complete", S)   # poziții: +6
        # un candidat care NU e membru: nu intră nicăieri
        cu(T0 + H, "C01", "C01-R01|comun-g1", _p(BTC, 1), 50.0, "complete", R)
        con.executemany("INSERT INTO inf_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        con.execute("INSERT INTO inf_examen VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (T0 // ZI, "C01-R10", "birou-g1", 1, -2.5, None, None, None, None, None, "zile prospective pereche 1 din 14", T0 + 14 * ZI, 0.0))
        vb1, vb2 = "VB-R10-aaaa0001", "VB-R06-bbbb0002"
        u = "INSERT INTO org_unitati VALUES (?,?,?,?,?,?,?,?,?,?)"
        con.execute(u, (vb1, "birou_virtual", "rol R10 pe birouri diferite", "specialist SHORT pe toate piețele (misiune distinctă de birourile pe sectoare)",
                        json.dumps([M1, M2]), T0 + 2 * H, "activ", T0 + 3 * H, "2 candidați utili și complementari", None))
        con.execute(u, (vb2, "birou_virtual", "rol R06 pe birouri diferite", "știri pe toate piețele (misiune distinctă de birourile pe sectoare)",
                        json.dumps([M3]), T0 + H, "creat", T0 + H, "1 candidat", None))
        con.execute(u, ("DP-cccc0003", "departament", None, "specialist SHORT: coordonează 2 birouri virtuale", json.dumps([vb1, vb2]), T0 + 3 * H,
                        "suspendat", T0 + 3 * H, "decizia comună nu bate traseul direct la CIO: birourile rămân directe",
                        json.dumps({"comun_pb_zi": -1.0, "direct_pb_zi": -1.0, "zile": 1})))
        ist = "INSERT INTO org_istoric (unitate_id, ts, stare, motiv) VALUES (?,?,?,?)"
        con.execute(ist, (vb1, T0 + 2 * H, "creat", "membri"))
        con.execute(ist, (vb1, T0 + 3 * H, "activ", "prima zi cu rezultate mature"))
        con.execute(ist, (vb2, T0 + H, "creat", "membri"))
        con.execute(ist, ("DP-cccc0003", T0 + 3 * H, "creat", "2 birouri"))
        con.execute("INSERT INTO org_refuzuri VALUES (?,?,?,?)", (T0 // ZI, "specialist SHORT", "E03-R10|birou-g1",
                                                                  "duplicat: corelație 0.95 ≥ 0.9 cu un membru ales"))
        # un agent gen-1 minim, ca arborele generațiilor să existe
        con.execute("INSERT INTO gen_candidati (cand_id, familie, parinte, generatie, ipoteza, semnatura, stare, creat_la) VALUES (?,?,?,?,?,?,?,?)",
                    ("G1-DIR", "directie", "R1 frecvențe", 1, "direcția", "s1", "activ_umbra", T0))
        con.commit()
    finally:
        con.close()


def test_birou_virtual():
    from pariuai import radar_organizare as ro
    sha = _sha(DB)
    O = ro.organizare_db(DB)
    assert O["exista"] is True and O["capital_ref_usd"] == 10_000.0
    V = {u["unitate_id"]: u for u in O["birouri_virtuale"]}
    assert list(V) == ["VB-R10-aaaa0001", "VB-R06-bbbb0002"], list(V)            # cele mai noi întâi
    u = V["VB-R10-aaaa0001"]
    C = u["coordonare"]["toate_barele"]
    assert C["toate"] == {"perechi": 6, "schimbate": 4, "pozitii": 3, "marime": 1, "schimbate_mature": 3, "mai_bune": 1, "mai_proaste": 2,
                          "dif_pb": -22.5, "dif_usd": -22.5, "neschimbate_cu_diferenta": 0}, C["toate"]
    assert (C["replay"]["perechi"], C["replay"]["schimbate"], C["replay"]["schimbate_mature"], C["replay"]["dif_pb"]) == (3, 2, 2, -20.0), C["replay"]
    P = C["shadow_prospectiv"]
    assert (P["perechi"], P["schimbate"], P["schimbate_mature"], P["dif_pb"], P["marime"]) == (3, 2, 1, -2.5, 1), P
    assert u["coordonare"]["de_la_infiintare"]["toate"] == P, "de la înființare (T0 + 2 h) = numai barele în timp real"
    pm = u["coordonare"]["pe_membru"]
    assert pm[M1]["toate"]["schimbate"] == 3 and pm[M1]["toate"]["dif_pb"] == 7.5 and pm[M2]["toate"]["dif_pb"] == -30.0
    B = u["bare"]
    assert (B["total"], B["cu_schimbari"], B["birou_virtual_pb"], B["birou_virtual_usd"]) == (4, 3, -11.25, -11.25), B
    assert [(b["ts"], b["membri"], b["schimbate"], b["birou_virtual_pb"]) for b in B["ultimele"]] == \
        [(T0 + 3 * H, 1, 1, None), (T0 + 2 * H, 2, 1, -1.25), (T0 + H, 2, 2, -10.0)], B["ultimele"]
    S = u["decizii_schimbate"]
    assert [(d["ts"], d["desk"], d["schimbare"]) for d in S] == [(T0 + 3 * H, "C01", "pozitii"), (T0 + 2 * H, "C01", "marime"),
                                                                  (T0 + H, "C02", "pozitii"), (T0 + H, "C01", "pozitii")], S
    assert S[1]["pozitii_baza"] == [{"symbol": BTC, "sens": 1, "w": 0.1}] and S[1]["pozitii_cu"] == [{"symbol": BTC, "sens": 1, "w": 0.05}]
    assert S[0]["matur"] is False and S[0]["dif_pb"] is None
    assert u["reusita"]["dif_pb"] == 10.0 and u["reusita"]["pozitii_baza"][0]["symbol"] == ETH and u["reusita"]["pozitii_cu"] == []
    assert u["contraexemplu"]["dif_pb"] == -30.0 and u["contraexemplu"]["desk"] == "C02" and u["contraexemplu"]["pozitii_cu"][0]["symbol"] == SOL
    assert [x["stare"] for x in u["istoric"]] == ["creat", "activ"]
    assert len(u["refuzuri"]) == 1 and "duplicat" in u["refuzuri"][0]["motiv"]
    assert "C01-R01|comun-g1" not in json.dumps(O), "un candidat care nu e membru nu intră în biroul virtual"
    assert _sha(DB) == sha
    ok("biroul virtual: 6 perechi cu / fără, 4 decizii schimbate (3 poziții, 1 mărime), 3 maturate = −22,50 pb = −22,50 USD "
       "(reluare −20,00, în timp real −2,50); bară cu bară −11,25 pb (3 bare cu schimbări din 4); reușita +10, contraexemplul −30")


def test_departament_si_numaratori():
    from pariuai import radar_arbore as ra, radar_organizare as ro
    O = ro.organizare_db(DB)
    N = O["numaratori"]
    assert N == {"ipoteze_academie": 4, "nascute_automat": 2, "birouri_virtuale": 2, "birouri_virtuale_pe_stare": {"activ": 1, "creat": 1},
                 "departamente": 1, "departamente_calificate": 0, "refuzuri": 1, "decizii_perechi": 7, "decizii_schimbate": 5,
                 "decizii_schimbate_mature": 4}, N
    D = O["departamente"]
    assert len(D) == 1 and D[0]["unitate_id"] == "DP-cccc0003" and D[0]["stare"] == "suspendat"
    # o zi în timp real cu ambele birouri: VB-R10 −1,25 pb, VB-R06 +6 pb → comun = direct = 2,375 (aceeași formulă în organizare-1)
    assert D[0]["zile"] == [{"zi": T0 // ZI * ZI, "comun_pb": 2.375, "direct_pb": 2.375, "diferit": False}], D[0]["zile"]
    assert D[0]["zile_diferite"] == 0
    A = ra.arbore_db(DB)
    assert A["exista"] and A["numaratori"]["birouri_virtuale"] == 2 and A["numaratori"]["departamente"] == 1, A["numaratori"]
    assert A["control"]["ok"] == A["control"]["total"], A["control"]
    assert any(v["verificare"].startswith("departamente") for v in A["control"]["verificari"])
    ok("departamentul: comun = direct zi cu zi (2,375 pb, 0 zile diferite: în organizare-1 cele două formule coincid); numărătorile 08 §2 "
       "(ipoteze 4, născute automat 2, birouri virtuale 2, departamente 1) și în arborele generațiilor, din registru")


def test_membru():
    from pariuai import radar_organizare as ro
    F = ro.membru_db(DB, M1)
    assert F["exista"] and F["nastere"]["trial_id"] == "t1" and F["nastere"]["generatie"] == 2 and "comun-g1" in F["nastere"]["motiv"]
    assert F["nastere"]["parinte_detalii"]["trial_id"] == "p1" and F["nastere"]["parinte_detalii"]["generatie"] == 1
    assert F["unitati"] == ["VB-R10-aaaa0001"]
    assert [d["ts"] for d in F["decizii"]] == [T0 + 3 * H, T0 + 2 * H, T0 + H, T0], "deciziile datate, cele mai noi întâi"
    assert F["contraexemplu"]["dif_pb"] == -2.5 and F["contraexemplu"]["schimbare"] == "marime"
    E = F["efect"]
    assert (E["toate"]["schimbate"], E["toate"]["dif_pb"], E["replay"]["dif_usd"], E["shadow_prospectiv"]["dif_usd"]) == (3, 7.5, 10.0, -2.5), E
    assert F["examen"]["criteriu_picat"].startswith("zile prospective") and F["examen"]["urmatoarea_proba"] == T0 + 14 * ZI
    assert ro.membru_db(DB, "fara-bara")["exista"] is False
    G = ro.membru_db(DB, "X99-R01|nimic")
    assert G["exista"] and G["nastere"] is None and G["decizii"] == [] and G["efect"]["toate"]["perechi"] == 0
    ok("fișa membrului: nașterea (generația 2, din comun-g1), părintele, 4 decizii datate, contraexemplul −2,5 pb (mărimea), "
       "efectul +10,00 / −2,50 USD față de control, examenul la T0 + 14 zile; cheile greșite nu cad")


def test_control():
    from pariuai import radar_organizare as ro
    O = ro.organizare_db(DB)
    K = O["control"]
    assert K["ok"] == K["total"] == 8, K
    stricat = Path(TMP) / "stricat.db"
    shutil.copy(DB, stricat)
    c = sqlite3.connect(stricat)
    try:   # C02 la T0 + 2 h: aceeași decizie (XRP LONG), dar netul cu membrul scris altfel → diferență fără schimbare
        c.execute("UPDATE inf_decizii SET net_pb = 9.0 WHERE ts = ? AND desk = 'C02' AND varianta = 'cu'", (T0 + 2 * H,))
        c.commit()
    finally:
        c.close()
    K2 = ro.organizare_db(stricat)["control"]
    picat = [v["verificare"] for v in K2["verificari"] if not v["ok"]]
    assert len(picat) == 2 and any("neschimbate" in x for x in picat) and any("diferența maturată" in x for x in picat), picat
    ok("controlul DB = API 8/8; o decizie neschimbată cu net diferit e prinsă de două verificări (diferența și „neschimbate cu diferență”)")


def test_fara_registre():
    from pariuai import radar_organizare as ro
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).close()
    sha = _sha(gol)
    O = ro.organizare_db(gol)
    assert O["exista"] is False and "nu există încă" in O["motiv"]
    F = ro.membru_db(gol, M1)
    assert F["exista"] and F["nastere"] is None and F["decizii"] == [] and F["unitati"] == []
    c = sqlite3.connect(gol)
    try:
        n_tab = c.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0]
    finally:
        c.close()
    assert _sha(gol) == sha and n_tab == 0
    lipsa = Path(TMP) / "lipsa.db"
    for f in (lambda: ro.organizare_db(lipsa), lambda: ro.membru_db(lipsa, M1)):
        try:
            f()
            raise AssertionError("baza lipsă ar fi trebuit refuzată")
        except FileNotFoundError:
            pass
    assert not lipsa.exists()
    ok("bază fără registre = „nu există încă”, fără tabele create; bază lipsă refuzată și necreată")


def test_panoul():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for r in ('"/api/radar/organizare"', '"/api/radar/membru"'):
        assert r in web, r
    src = (APP / "pariuai" / "radar_organizare.py").read_text(encoding="utf-8")
    assert "mode=ro" in src and "INSERT" not in src.upper() and "UPDATE " not in src and "DELETE " not in src
    assert "api_key" not in src.lower() and "secret" not in src.lower() and "keyring" not in src
    bloc = web[web.index('"/api/radar/organizare"'):web.index('"/api/academie/evenimente"')]
    assert "api_key" not in bloc.lower() and "keyring" not in bloc and "secret" not in bloc.lower()
    for i in ('id="orBox"', 'id="orDet"', 'id="orVer"', 'id="orVerD"', "function orRender", "function orMb", "function orVerUI",
              "Birouri virtuale și departamente: ce a schimbat coordonarea"):
        assert i in html, i
    css = html[html.index("/* [RADAR] M6 (mandatul 08 §5): birourile virtuale"):html.index("/* M6 / N1:")]
    assert not re.search(r":[^;{}]*#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(", css), "CSS-ul nou folosește numai variabilele TEMA-2"
    sc = "".join(re.findall(r"<script>(.*?)</script>", html, re.S))
    dub = [k for k, v in Counter(re.findall(r"(?<![\w$.])(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(", sc)).items() if v > 1]
    assert dub == [], f"funcții declarate de două ori: {dub}"
    for i in ("setTimeout(arLoad, 3000)", "setTimeout(orLoad, 4000)", "setTimeout(()=>trLoad('',''), 3500)"):
        assert i in html, i
    assert "arLoad(); setInterval" not in html and "\ntrLoad('','');" not in html
    ok("rutele /api/radar/organizare și /membru fără chei, modul read-only; blocul din pagină; CSS fără culori fixe; nicio funcție dublă; "
       "blocurile lente pornesc după panourile de bază (3–4 s)")


if __name__ == "__main__":
    construieste(DB)
    test_birou_virtual()
    test_departament_si_numaratori()
    test_membru()
    test_control()
    test_fara_registre()
    test_panoul()
    print(f"\n{len(PASSED)} verificări trecute (Radar 25).")
