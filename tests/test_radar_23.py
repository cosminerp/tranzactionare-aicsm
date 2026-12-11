import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 23 — U4 (mandatul 05, „Cine urmează?”): pagina legăturii dintre două piețe și controlul DB = API = UI al blocului.

Verifică pe registre `uf_*` sintetice (schema reală din `company/urmeaza.py`), cifră cu cifră:
- pagina legăturii AAA urcă → BBB în 1 h: sensul (din ultima versiune), istoricul versiunilor (cea mai nouă întâi), bilanțul pe
  episoadele în care legătura era activă la emitere și pe toate (în sens / invers / nemișcat / ambigue / în așteptare), suma
  frecvențelor obișnuite din versiunea folosită la emitere, scorul Brier al prognozei scrise și al frecvenței obișnuite
  (calculate de mână), favorabilele lângă contraexemple, de câte ori a fost pe ecran; alte surse nu se amestecă;
- controlul legăturii (renumărare SQL) = 6/6;
- controlul blocului: examenul (în timp real și cu reluare) și evenimentele refăcute cu pandas = `urmeaza.sumar` (toate);
  o cifră stricată în răspunsul API (o țintă „în sens” în plus; rezultatul unui eveniment schimbat) e prinsă exact o dată;
- numai citire: baza identică octet cu octet; bază fără `uf_*` = „nu a pornit”, fără tabele create; bază lipsă nu e creată;
- rutele /api/radar/legatura și /api/radar/urmeaza_control fără chei; panoul are pagina legăturii și insigna de control;
  CSS-ul nou fără culori fixe.
Rulează: python tests/test_radar_23.py"""
import copy
import hashlib
import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_radar23_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

PASSED = []
H = 3_600_000
T0 = 1_796_000_000_000 // H * H
A, B, C, D = "AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "DDD/USD:USD"
V1, V2 = f"rel-{T0}", f"rel-{T0 + 24 * H}"
DB = Path(TMP) / "memorie.db"


def ok(msg):
    PASSED.append(msg)
    print("OK  ", msg)


def _sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _baza():
    from pariuai.company import urmeaza
    con = sqlite3.connect(DB)
    con.executescript(urmeaza.SCHEMA)
    con.executemany("INSERT INTO uf_versiuni VALUES (?,?,?,?,?,?,?,?,?,?)", [
        (V1, T0, T0 - 60 * 24 * H, 4, 10, 3, 7, T0 + 24 * H, T0, "{}"),
        (V2, T0 + 24 * H, T0 - 59 * 24 * H, 4, 10, 3, 7, T0 + 48 * H, T0 + 24 * H, "{}")])
    # legătura AAA +1 → BBB 1 h: activă, sens „sus”, în ambele versiuni; AAA +1 → CCC 3 h respinsă numai în V2
    con.executemany("INSERT INTO uf_relatii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", [
        (V1, A, 1, B, 1, 20, 9, 0.60, 0.20, 0.30, 0.30, 0.30, 3.5, 1, "activa"),
        (V2, A, 1, B, 1, 22, 10, 0.65, 0.15, 0.30, 0.30, 0.35, 3.9, 1, "activa"),
        (V2, A, 1, C, 3, 16, 8, 0.30, 0.30, 0.25, 0.25, 0.05, 1.0, 1, "respinsa"),
        (V2, D, -1, B, 1, 18, 9, 0.10, 0.70, 0.30, 0.30, 0.40, 4.0, 2, "activa")])
    con.executemany("INSERT INTO uf_baze VALUES (?,?,?,?,?,?)", [
        (V1, B, 1, 0.30, 0.30, 500), (V2, B, 1, 0.30, 0.30, 520), (V1, C, 3, 0.25, 0.25, 500), (V2, C, 3, 0.25, 0.25, 520)])
    af = lambda p: json.dumps([{"tinta": B, "h": 1, "directie": 1, "p": p, "obisnuit": 0.30, "abatere": 0.3, "prag_pb": 50.0}])
    # 6 șocuri AAA +1: e1 (legătura încă inactivă la emitere, abținere), e2–e4 cu rezultat, e5 ambiguu, e6 în așteptare
    ev = [  # (i, versiune, provenienta, abtinere, afisate, p_sus, p_jos, cu_relatie, clasa)
        (1, V1, "replay", 1, "[]", 0.30, 0.30, 0, 1),
        (2, V1, "replay", 0, af(0.60), 0.60, 0.20, 1, 1),
        (3, V1, "replay", 0, af(0.60), 0.60, 0.20, 1, 2),
        (4, V2, "replay", 0, af(0.65), 0.65, 0.15, 1, 0),
        (5, V2, "shadow_prospectiv", 0, af(0.65), 0.65, 0.15, 1, 3),
        (6, V2, "shadow_prospectiv", 0, af(0.65), 0.65, 0.15, 1, None)]
    for i, v, prov, abt, afis, ps, pj, cr, cl in ev:
        ts = T0 + 24 * H + i * 3 * H
        eid = f"{ts}:{A}:1"
        con.execute("INSERT INTO uf_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (eid, ts, ts + H, A, 1, 3.0 + i / 10, 150.0 + i, 20.0, 130.0 + i, ts + H, prov, v, 4, 3, 0, 0, afis, abt,
                     "nimeni" if abt else None, "[]", "cauză necunoscută"))
        con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, B, 1, ps, pj, max(0.0, 1 - ps - pj), 50.0, 100.0, cr))
        con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, C, 3, 0.25, 0.25, 0.50, 80.0, 10.0, 0))
        if cl is not None:
            con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (eid, B, 1, cl, 1 if cl in (1, 2, 3) else 0,
                                                                            {1: 60.0, 2: -55.0, 0: 5.0, 3: 1.0}[cl], ts + 3 * H))
            con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (eid, C, 3, 0, 0, 2.0, ts + 5 * H))
    # altă sursă cu aceeași țintă: nu se amestecă în legătura AAA → BBB
    ts = T0 + 24 * H + 20 * H
    eid = f"{ts}:{D}:-1"
    con.execute("INSERT INTO uf_evenimente VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (eid, ts, ts + H, D, -1, -3.2, -150.0, -10.0, -140.0, ts + H, "replay", V2, 4, 3, 0, 0,
                 json.dumps([{"tinta": B, "h": 1, "directie": 2, "p": 0.70, "obisnuit": 0.30, "abatere": 0.4, "prag_pb": 50.0}]), 0, None, "[]", "x"))
    con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, B, 1, 0.10, 0.70, 0.20, 50.0, 100.0, 1))
    con.execute("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", (eid, B, 1, 2, 1, -70.0, ts + 3 * H))
    con.execute("INSERT INTO uf_puls VALUES ('puls', ?, ?)", (json.dumps({"piete": 4}), T0))
    con.commit()
    con.close()


def _brier(p, cl):
    ps, pj = p
    return (ps - (cl == 1)) ** 2 + (pj - (cl == 2)) ** 2 + ((1 - ps - pj) - (cl == 0)) ** 2


def test_legatura():
    from pariuai import radar_urmeaza as ru
    acum = T0 + 60 * H
    L = ru.legatura(DB, A, 1, B, 1, acum)
    assert L["exista"] and L["directie"] == 1 and L["directie_nume"] == "sus", L
    assert L["nr_versiuni"] == 2 and [v["versiune"] for v in L["versiuni"]] == [V2, V1] and L["activa_in_versiuni"] == 2
    assert L["acum"]["versiune"] == V2 and L["in_ultima_versiune"] and abs(L["acum"]["p_dir"] - 0.65) < 1e-9 and abs(L["acum"]["b_dir"] - 0.30) < 1e-9
    T, Ac = L["bilant_tot"], L["bilant_activa"]
    assert (T["episoade"], T["cu_rezultat"], T["in_sens"], T["invers"], T["fara_miscare"], T["ambigue"], T["indisponibile"], T["in_asteptare"]) == (6, 4, 2, 1, 1, 1, 0, 1), T
    assert (Ac["episoade"], Ac["cu_rezultat"], Ac["in_sens"], Ac["invers"], Ac["fara_miscare"], Ac["ambigue"], Ac["in_asteptare"]) == (5, 3, 1, 1, 1, 1, 1), Ac
    assert abs(Ac["obisnuit_asteptat"] - 0.90) < 1e-9 and abs(T["obisnuit_asteptat"] - 1.20) < 1e-9
    b_scris = (_brier((0.60, 0.20), 1) + _brier((0.60, 0.20), 2) + _brier((0.65, 0.15), 0)) / 3          # e2, e3, e4
    b_obis = (_brier((0.30, 0.30), 1) + _brier((0.30, 0.30), 2) + _brier((0.30, 0.30), 0)) / 3
    assert abs(Ac["brier_scris"] - b_scris) < 1e-6 and abs(Ac["brier_obisnuit"] - b_obis) < 1e-6, (Ac, b_scris, b_obis)
    assert abs(b_scris - 0.788333333) < 1e-6 and abs(b_obis - 0.673333333) < 1e-6
    t = lambda i: T0 + 24 * H + i * 3 * H
    assert [x["ts"] for x in L["favorabile"]] == [t(2), t(1)] and [x["ts"] for x in L["contraexemple"]] == [t(4), t(3)]
    assert [x["ts"] for x in L["in_asteptare"]] == [t(6)] and L["in_asteptare"][0]["scadenta"] == t(6) + H + H
    assert L["nr_favorabile"] == 2 and L["nr_contraexemple"] == 2 and L["afisata_de"] == 5
    assert L["favorabile"][1]["cu_relatie"] == 0 and abs(L["favorabile"][0]["p_dir"] - 0.60) < 1e-9 and abs(L["favorabile"][0]["b_dir"] - 0.30) < 1e-9
    K = L["control"]
    assert K["ok"] == K["n"] == 6, K
    # altă sursă: legătura D −1 → B (sens jos), un singur episod, favorabil; nu se amestecă
    L2 = ru.legatura(DB, D, -1, B, 1, acum)
    assert L2["directie"] == 2 and L2["bilant_tot"]["episoade"] == 1 and L2["nr_favorabile"] == 1 and L2["control"]["ok"] == 6
    # legătura respinsă (C în 3 h): sensul din versiune, episoadele toate nemișcate = contraexemple
    L3 = ru.legatura(DB, A, 1, C, 3, acum)
    assert L3["acum"]["stare"] == "respinsa" and L3["activa_in_versiuni"] == 0 and L3["nr_contraexemple"] == 5 and L3["control"]["ok"] == 6
    # legătura care nu există
    L4 = ru.legatura(DB, C, 1, A, 6, acum)
    assert not L4["exista"] and L4["control"]["ok"] == L4["control"]["n"]
    ok("pagina legăturii: sens, versiuni, bilanț (activă / toate), obișnuit, Brier de mână, favorabile lângă contraexemple; control 6/6")


def test_control_bloc():
    from pariuai import radar_urmeaza as ru
    from pariuai.company import urmeaza
    acum = T0 + 60 * H
    api = urmeaza.sumar(DB, acum_ms=acum, n=14)
    C = ru.control_bloc(DB, api, acum, 14)
    assert C["exista"] and C["n"] == 29 and C["ok"] == C["n"], [v for v in C["verificari"] if not v["ok"]]
    d = {v["ce"]: v["db"] for v in C["verificari"]}
    # cifrele refăcute pe alt drum, de mână: e2 în sens, e3 invers, e4 nemișcat, e5/e6 fără rezultat; D: în sens
    assert d["cu reluare: ținte afișate · afisate"] == 4 and d["cu reluare: ținte afișate · in sens"] == 2
    assert d["cu reluare: ținte afișate · invers"] == 1 and d["cu reluare: ținte afișate · fara miscare"] == 1 and d["cu reluare: ținte afișate · fara rezultat"] == 2
    assert d["în timp real: ținte afișate · afisate"] == 0 and d["în timp real: ținte afișate · fara rezultat"] == 2
    assert d["cu reluare: declansatoare"] == 7 and d["cu reluare: abtineri"] == 1 and d["în timp real: declansatoare"] == 2
    assert d["evenimente: sursă, oră, șoc, ținte, rezultat"] == "7/7"
    rau = copy.deepcopy(api)
    rau["examen_tot"]["afisate"]["in_sens"] += 1
    C2 = ru.control_bloc(DB, rau, acum, 14)
    assert C2["ok"] == C2["n"] - 1 and [v["ce"] for v in C2["verificari"] if not v["ok"]] == ["cu reluare: ținte afișate · in sens"], C2
    rau = copy.deepcopy(api)
    for e in rau["evenimente"]:
        if e["afisate"] and e["afisate"][0].get("rezultat"):
            e["afisate"][0]["rezultat"]["clasa"] = 9 - e["afisate"][0]["rezultat"]["clasa"]
            break
    C3 = ru.control_bloc(DB, rau, acum, 14)
    assert C3["ok"] == C3["n"] - 1 and [v["ce"] for v in C3["verificari"] if not v["ok"]] == ["evenimente: sursă, oră, șoc, ținte, rezultat"], C3
    leg = ru.legaturi_afisate(api)
    assert {(x["sursa"], x["sens"], x["tinta"], x["h"]) for x in leg} == {(A, 1, B, 1), (D, -1, B, 1)}
    ok(f"controlul blocului: DB = API {C['ok']}/{C['n']}; o țintă „în sens” în plus și un rezultat schimbat sunt prinse exact o dată")


def test_numai_citire():
    from pariuai import radar_urmeaza as ru
    from pariuai.company import urmeaza
    h0 = _sha(DB)
    ru.legatura(DB, A, 1, B, 1)
    ru.control_bloc(DB, urmeaza.sumar(DB, n=14), None, 14)
    assert _sha(DB) == h0
    gol = Path(TMP) / "gol.db"
    sqlite3.connect(gol).execute("CREATE TABLE candles (symbol TEXT)").connection.close()
    hg = _sha(gol)
    L = ru.legatura(gol, A, 1, B, 1)
    assert not L["exista"] and "uf_" in L["motiv"]
    Cg = ru.control_bloc(gol, {"pornit": True}, None, 14)
    assert not Cg["exista"]
    assert _sha(gol) == hg
    t = {r[0] for r in sqlite3.connect(f"file:{gol.as_posix()}?mode=ro", uri=True).execute("SELECT name FROM sqlite_master")}
    assert t == {"candles"}, t
    lipsa = Path(TMP) / "nu_exista.db"
    assert not ru.legatura(lipsa, A, 1, B, 1)["exista"] and not ru.control_bloc(lipsa, {"pornit": True})["exista"]
    assert not lipsa.exists()
    ok("numai citire: baza identică octet cu octet; fără uf_* = nu a pornit, fără tabele create; baza lipsă nu e creată")


def test_rute_si_panou():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    for r, f in (('@app.get("/api/radar/legatura")', "radar_urmeaza.legatura"), ('@app.get("/api/radar/urmeaza_control")', "radar_urmeaza.control_bloc")):
        i = web.index(r)
        j = web.find("@app.get", i + 10)
        bloc = web[i:j if j > 0 else len(web)]
        assert f in bloc, (r, bloc[:200])
        for interzis in ("api_key", "secret", "keyring"):
            assert interzis not in bloc.lower(), interzis
    src = (APP / "pariuai" / "radar_urmeaza.py").read_text(encoding="utf-8")
    assert "mode=ro" in src and "keyring" not in src
    cod = re.sub(r'"""[\s\S]*?"""', "", src)
    for w in ("INSERT", "UPDATE ", "DELETE", "CREATE", "DROP"):
        assert w not in cod.upper(), w
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for anc in ('id="ufLeg"', 'id="ufVer"', 'id="ufVerD"', "/api/radar/legatura", "/api/radar/urmeaza_control", "function ufLegR", "function ufVerUI",
                'data-uf="${k}-af"', "ufLk(e.sursa,e.sens,a.tinta"):
        assert anc in html, anc
    css = html[html.index("/* [RADAR] U4 (mandatul 05)"):html.index(".g84{")]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", css) and "rgb" not in css, "culoare fixă în CSS-ul nou"
    ok("rutele /api/radar/legatura și /api/radar/urmeaza_control fără chei, modul read-only; panoul: pagina legăturii, insigna; CSS fără culori fixe")


if __name__ == "__main__":
    try:
        _baza()
        test_legatura()
        test_control_bloc()
        test_numai_citire()
        test_rute_si_panou()
        print(f"\n{len(PASSED)} verificări trecute (Radar 23).")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
