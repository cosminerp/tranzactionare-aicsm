import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Culoarul Știri, rularea 35 (11.12.2026): M2 / mandatul 07 §2.1 și §5 — a doua și a treia etichetare a lotului 1 și
lotul 2 cu examen preînregistrat.

Verifică, fără model și fără rețea:
1. etichetările 2 și 3: 205 clase valide; acordul (Cohen κ binar 1-2 = 0,889, Fleiss κ binar 0,915) și majoritatea
   (A 146 / C 47 / D 8 / I 4) reproduse; pe majoritate regula actuală are 0,811 / 0,545 (pe etichetatorul 1: 0,861 / 0,484,
   neschimbat);
2. examenul cu 3 etichetatori: pe similarități construite, verdictul și reperul se mută cu etichetele; examenul vechi
   (etichetatorul 1, verdictul preînregistrat în rularea 34) rămâne identic;
3. scriptul lucrării: al doilea argument = numele raportului (lotul 2), implicit lotul 1;
4. lotul 2: fereastra după T0 (nimic de dinainte), aceeași piață, ≤ 24 h, cotele 45 / 70 / 60 / 30, ≤ 3 pe poveste și pe
   titlu, determinist; fișierul pentru etichetare nu are strat, similaritate sau decizie;
5. pasul lotului 2: așteaptă fereastra → construiește o dată → așteaptă etichetele → abia cu etichete pune lucrarea
   MiniLM (validă pentru executant) → examenul preînregistrat scris o dată; „trece” / „nu trece” după criteriile fixate;
   o bază temporară nu atinge stația.
"""
import json
import os
import random
import shutil
import sqlite3
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT))

from pariuai import stiri_lot as L  # noqa: E402
from pariuai import stiri_lot2 as S  # noqa: E402
from pariuai import stiri_minilm as M  # noqa: E402
from pariuai.company import lucrari  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _rez(sim_real, sim_sint):
    per = [{"cheie": f"r{r[0]}", "sim": float(sim_real(r))} for r in L.REAL]
    per += [{"cheie": f"s{i}", "sim": float(sim_sint(i, s))} for i, s in enumerate(L.SINTETIC)]
    return {"versiune": M.VERSIUNE, "amprenta_lot": M.date_lot()["amprenta_lot"], "perechi": per,
            "model": M.MODEL, "revizie_gasita": M.REVIZIE, "eroare": None}


def test_etichetari_si_acord():
    assert len(L.ETICHETE_2) == len(L.ETICHETE_3) == len(L.REAL) == 205
    assert set(L.ETICHETE_2) <= set("DCKAI") and set(L.ETICHETE_3) <= set("DCKAI")
    assert [r[0] for r in L.REAL] == list(range(1, 206))
    ac = L.acord()
    assert ac["cohen"]["1-2"]["binar"]["kappa"] == 0.889 and ac["cohen"]["1-3"]["binar"]["kappa"] == 0.854
    assert ac["cohen"]["2-3"]["binar"]["kappa"] == 0.987 and ac["fleiss_binar"] == 0.915
    assert ac["clase"]["majoritate"] == {"A": 146, "C": 47, "D": 8, "I": 4}
    assert L._vot(["C", "A", "I"]) == "I" and L._vot(["D", "D", "A"]) == "D" and L._vot(["K", "A", "C"]) == "A"
    m = L.examen_etichetator(cine="majoritate")["metode"]["actual"]["real"]
    assert (m["precizie"], m["acoperire"]) == (0.811, 0.545)
    v = L.examen()["metode"]["actual"]["real"]                      # etichetatorul 1, neschimbat
    assert (v["precizie"], v["acoperire"]) == (0.861, 0.484)
    ok("etichetările 2 și 3: acordul (κ 0,889 / 0,854 / 0,987; Fleiss 0,915) și majoritatea reproduse")


def test_examen_3et():
    # similaritate „perfectă” după MAJORITATE: MiniLM + stare unește exact D/C ale majorității
    maj = L.majoritate()
    perf = _rez(lambda r: 0.9 if maj[r[0]] in "DC" else 0.5, lambda i, s: 0.3 if s[2] == "K" else 0.9)
    e = M.examen_3et(perf)
    assert e["stare"] == "calculat" and e["influenta_pe_ordine"] == 0
    pm = e["pe_etichetator"]["majoritate"]
    assert pm["reper"] == {"precizie": 0.811, "acoperire": 0.545}
    assert pm["metode"]["minilm_vi+stare"]["real"]["precizie"] == 1.0
    assert pm["metode"]["minilm_vi+stare"]["real"]["acoperire"] == 1.0
    assert pm["minilm_bate_reperul"] is True and e["verdict"].startswith("MiniLM + stare BATE")
    assert e["pe_etichetator"]["1"]["reper"] == {"precizie": 0.861, "acoperire": 0.484}
    assert e["acord"]["fleiss_binar"] == 0.915 and "3 etichetatori" in e["statut"]
    # aceleași similarități, examenul vechi (etichetatorul 1) nu se schimbă: reperele și forma verdictului
    ex = M.examen(perf)
    assert ex["metode"]["actual"]["real"]["precizie"] == 0.861 and ex["statut"].startswith("provizoriu")
    # similaritate fără informație → nu bate pe niciun etichetator
    plat = _rez(lambda r: 0.6, lambda i, s: 0.6)
    e2 = M.examen_3et(plat)
    assert e2["minilm_bate_pe"] == [] and e2["verdict"].startswith("MiniLM + stare NU")
    assert M.examen_3et({"perechi": []})["stare"] == "fara_similaritati"
    ok("examenul cu 3 etichetatori: reperul se mută cu etichetele, verdictul pe majoritate; examenul vechi neschimbat")


def test_script_iesire():
    compile(M.SCRIPT, M.SCRIPT_NUME, "exec")
    assert "sys.argv[2]" in M.SCRIPT and '"stiri_minilm_lot.json"' in M.SCRIPT and '"rezultate_" + out_nume' in M.SCRIPT
    assert 'os.environ["HF_HUB_OFFLINE"] = "1"' in M.SCRIPT
    for interzis in ("download(", "requests", "urllib", "http://", "https://", "subprocess"):
        assert interzis not in M.SCRIPT, interzis
    ok("scriptul: al doilea argument = raportul (lotul 2), implicit lotul 1; tot numai din cache")


def _randuri(n_extra=0, seed=3):
    """Titluri reale ale lotului 1 + sinteticele, puse în fereastra lotului 2 pe 3 piețe; plus titluri din afara ei."""
    rng = random.Random(seed)
    tit = []
    for r in L.REAL:
        tit += [r[3], r[4]]
    for a, b, _ in L.SINTETIC:
        tit += [a, b]
    rows = []
    for k, t in enumerate(tit):
        sym = "BTC/USD:USD" if ("itcoin" in t or "BTC" in t) else ("NVDAX/USD:USD" if ("vidia" in t or "Huang" in t)
                                                                  else "MACRO")
        rows.append((f"id{k}", S.T0_MS + rng.randint(0, 30 * S.ORA_MS), t, f"sursa{k % 7}", sym))
    rows.append(("inainte", S.T0_MS - 1, "Bitcoin title received before the lot 2 window", "x", "BTC/USD:USD"))
    rows.append(("fara_piata", S.T0_MS + 5, "Unlinked headline about nothing in particular", "x", ""))
    return rows


def test_construieste():
    rows = _randuri()
    t1 = S.T0_MS + 30 * S.ORA_MS
    pub, intern = S.construieste(rows, S.T0_MS, t1)
    assert pub["n"] == 205 and pub["complet"] and intern["ales"] == S.COTE, intern
    assert pub["amprenta"] == intern["amprenta"] == S.amprenta(pub["perechi"])
    ids = {r[0]: r for r in rows}
    from collections import Counter
    pe_art = Counter()
    for p in pub["perechi"]:
        a, b = ids[p["id_a"]], ids[p["id_b"]]
        assert S.T0_MS <= a[1] <= b[1] < t1 and b[1] - a[1] <= S.DISTANTA_MAX_MS
        assert S._chei(a[4]) & S._chei(b[4])
        assert "inainte" not in (p["id_a"], p["id_b"]) and "fara_piata" not in (p["id_a"], p["id_b"])
        assert set(p) == {"nr", "id_a", "id_b", "titlu_a", "titlu_b", "sursa_a", "sursa_b", "ore"}
        pe_art[p["id_a"]] += 1
        pe_art[p["id_b"]] += 1
    assert max(pe_art.values()) <= S.MAX_PE_ARTICOL
    assert sorted(p["nr"] for p in pub["perechi"]) == list(range(1, 206))
    txt = json.dumps(pub, ensure_ascii=False)
    for interzis in ('"strat', '"sim', '"poveste"', '"doua_cuvinte"', '"un_cuvant"', '"stare"', "contrazic"):
        assert interzis not in txt, interzis
    assert intern["stare_contra_alese"] > 0                   # negativele grele / contradicțiile intră primele
    pub2, _ = S.construieste(list(reversed(rows)), S.T0_MS, t1)
    assert pub2["amprenta"] == pub["amprenta"]                # determinist, indiferent de ordinea rândurilor
    # o fereastră prea scurtă: puține perechi, completarea nu inventează nimic
    mic, im = S.construieste(rows[:40], S.T0_MS, t1)
    assert mic["n"] < S.MIN_PERECHI and not mic["complet"] and sum(im["ales"].values()) == mic["n"]
    ok("lotul 2: fereastra după T0, aceeași piață, ≤ 24 h, cotele 45/70/60/30, ≤ 3 pe titlu, orb, determinist")


class _Store:
    def __init__(self, path, rows):
        self.path = path
        c = sqlite3.connect(str(path))
        try:
            c.execute("CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, "
                      "symbols TEXT, sentiment REAL, category TEXT, importance REAL, avail_ts INTEGER, received_ts INTEGER)")
            c.executemany("INSERT INTO news (id, ts, title, source, symbols, avail_ts) VALUES (?,?,?,?,?,?)",
                          [(r[0], r[1], r[2], r[3], r[4], r[1]) for r in rows])
            c.commit()
        finally:
            c.close()

    def query(self, sql, params=()):
        c = sqlite3.connect(str(self.path))
        try:
            return c.execute(sql, params).fetchall()
        finally:
            c.close()


def test_pas_lot2():
    tmp = Path(tempfile.mkdtemp(prefix="stiri31_"))
    mod = "pariuai.stiri_lot2_etichete"
    try:
        rad, rap = tmp / "AITrading_lucru", tmp / "rapoarte"
        rap.mkdir(parents=True)
        st = _Store(tmp / "news.db", _randuri())
        assert S.pas(None, rad, rap)["stare"] == "fara_baza"
        acum = (S.T0_MS + S.MIN_FEREASTRA_MS - 1000) / 1000
        assert S.pas(st, rad, rap, acum)["stare"] == "asteapta_fereastra"
        assert not (rap / S.PERECHI_NUME).exists()
        acum = (S.T0_MS + 31 * S.ORA_MS) / 1000
        r = S.pas(st, rad, rap, acum)
        assert r["stare"] == "lot_construit" and r["n"] == 205, r
        pub = json.loads((rap / S.PERECHI_NUME).read_text(encoding="utf-8"))
        t = (rap / S.PERECHI_NUME).stat().st_mtime_ns
        # (rularea 39) modulul real `stiri_lot2_etichete` există acum (lotul de pe stație): aici simulăm lipsa lui
        _sys.modules[mod] = None
        assert S.pas(st, rad, rap, acum + 500)["stare"] == "asteapta_etichete"
        assert (rap / S.PERECHI_NUME).stat().st_mtime_ns == t            # construit o singură dată
        # fără etichete nu se pune nicio lucrare MiniLM (etichetarea rămâne oarbă)
        assert not (rad / "lucrari").exists()
        # etichete: clasele „adevărate” = aceeași poveste dacă titlurile au venit din aceeași pereche a lotului 1
        perechi_l1 = {frozenset((r[3], r[4])): r[5] for r in L.REAL}
        perechi_l1.update({frozenset((a, b)): c for a, b, c in L.SINTETIC})
        cls = "".join(perechi_l1.get(frozenset((p["titlu_a"], p["titlu_b"])), "A") for p in pub["perechi"])
        _sys.modules[mod] = types.SimpleNamespace(AMPRENTA="altlot000000", ETICHETE={"1": cls, "2": cls, "3": cls})
        assert S.pas(st, rad, rap, acum + 600)["stare"] == "etichete_invalide"
        _sys.modules[mod] = types.SimpleNamespace(AMPRENTA=pub["amprenta"], ETICHETE={"1": cls, "2": cls, "3": cls[:-1]})
        assert S.pas(st, rad, rap, acum + 650)["stare"] == "etichete_invalide"
        _sys.modules[mod] = types.SimpleNamespace(AMPRENTA=pub["amprenta"], ETICHETE={"1": cls, "2": cls, "3": cls})
        assert S.pas(st, rad, rap, acum + 700)["stare"] == "fara_mediu_text"
        exe = rad / "modele" / "env_text" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        r = S.pas(st, rad, rap, acum + 800)
        assert r == {"stare": "pus_in_coada", "id": S.LUCRARE}, r
        job = json.loads((rad / "lucrari" / "coada" / f"{S.LUCRARE}.json").read_text(encoding="utf-8"))
        cmd, motiv = lucrari.valideaza(rad, job)
        assert motiv is None and cmd[2:] == [S.DATE_NUME, S.REZULTAT_NUME]
        d = json.loads((rad / "modele" / S.DATE_NUME).read_text(encoding="utf-8"))
        assert d["amprenta_lot"] == pub["amprenta"] and len(d["perechi"]) == 205
        assert S.pas(st, rad, rap, acum + 900)["stare"] == "in_coada"
        # similarități în care uniunea câștigă: D/C ale lotului 1 la 0,85 (peste 0,80), restul jos
        per = [{"cheie": f"r{p['nr']}", "sim": 0.85 if cls[p["nr"] - 1] in "DC" else 0.3} for p in pub["perechi"]]
        (rap / S.REZULTAT_NUME).write_text(json.dumps({"amprenta_lot": pub["amprenta"], "perechi": per}),
                                           encoding="utf-8")
        r = S.pas(st, rad, rap, acum + 1000)
        assert r["stare"] == "examen_scris", r
        ex = json.loads((rap / S.EXAMEN_NUME).read_text(encoding="utf-8"))
        c, ref = ex["pe_etichetator"]["majoritate"]["uniune_080+stare"], ex["pe_etichetator"]["majoritate"]["stare"]
        assert c["acoperire"] == 1.0 and c["acoperire"] > ref["acoperire"]
        assert ex["trece"] is all(ex["criterii"].values()) and ex["prereg"]["prag_minilm"] == 0.80
        assert ex["influenta_pe_ordine"] == 0 and ex["acord_binar"]["1-2"]["kappa"] == 1.0
        t = (rap / S.EXAMEN_NUME).stat().st_mtime_ns
        assert S.pas(st, rad, rap, acum + 1100)["stare"] == "examen_gata"
        assert (rap / S.EXAMEN_NUME).stat().st_mtime_ns == t
        # similarități fără informație: uniunea = reperul → criteriul a) pică → „NU trece”
        plat = S.examen(pub, {k: {i + 1: cls[i] for i in range(205)} for k in "123"},
                        {"perechi": [{"cheie": f"r{p['nr']}", "sim": 0.1} for p in pub["perechi"]]})
        assert plat["trece"] is False and plat["criterii"]["a_acoperire"] is False
        # poarta: prin stiri_minilm.pas, o bază temporară nu ajunge la lotul 2 de pe stație
        falsa = types.SimpleNamespace(path=tmp / "date" / "memorie.db")
        assert M.pas(falsa, fortat=True)["stare"] == "nu_e_baza_aplicatiei"
        # pasul MiniLM cheamă lotul 2 (fără bază → „fara_baza”) și nu-și schimbă starea lotului 1
        rad1, rap1 = tmp / "l1" / "AITrading_lucru", tmp / "l1" / "rapoarte"
        rad1.mkdir(parents=True)
        r1 = M.pas(rad=rad1, rapoarte=rap1, acum=10.0, fortat=True)
        assert r1["stare"] == "fara_mediu_text" and r1["lot2"] == {"stare": "fara_baza"}
    finally:
        _sys.modules.pop(mod, None)
        shutil.rmtree(tmp, ignore_errors=True)
    ok("pasul lotului 2: fereastră → lot o dată → etichete → lucrare MiniLM → examen preînregistrat o dată; poarta")


if __name__ == "__main__":
    test_etichetari_si_acord()
    test_examen_3et()
    test_script_iesire()
    test_construieste()
    test_pas_lot2()
    print(f"\nTOATE TESTELE AU TRECUT ({len(PASSED)}/5)")
