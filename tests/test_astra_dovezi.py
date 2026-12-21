"""ASTRA 02 secț. 10 — probele obligatorii 1–5 (proba 6 se face în browser, pe aplicația instalată).

1. drumul complet, cu ceas controlat: prognoză → adaptor simulat → poziție virtuală închisă → calcul economic → lecție → elevi →
   salvare → repornire fără rețea → decizie pe un caz nou; un refuz care evită o pierdere și unul care ratează un câștig;
2. viitor schimbat, trecut identic → aceeași decizie și aceleași intrări în model; simboluri reordonate; revizie de finanțare;
3. două procese, oprire în timpul scrierii, fără dublarea pozițiilor, lecțiilor, costului sau antrenării;
4. motorul nu depinde de modul: modulul defect nu oprește pornirea; Astra nu scrie nimic în afara date/astra; din flux doar citește;
5. poarta spre bani reali neatinsă: cerințele 90 de zile / 620 de tranzacții / MDD < 7% / 3% / 10% sunt în versiunea activă,
   iar niciun modul Astra nu le atinge."""
import hashlib, json, os, socket, sqlite3, sys, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from pariuai import astra_adaptor as AD, astra_baza as B, astra_cheie as K, astra_cititor as CI, astra_comparatie as CM, astra_elevi as EL, astra_m41 as A
from pariuai import model_m26 as MM
from test_astra_m41 import FICTIV, SIM, m26_fals

E1 = 1797879600                     # 21.12.2026 22:00 ora României (20:00 UTC) — în perioada preînregistrată
RAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ALEGERE = (1, -1, 0, 0, -1, 0, 1, 1)                       # SOL, XRP, DOGE refuzate de aplicație
DERIVA = {"PF_XBTUSD": 0.004, "PF_ETHUSD": -0.002, "PF_SOLUSD": -0.006, "PF_XRPUSD": -0.006, "PF_ADAUSD": 0.003, "PF_DOGEUSD": 0.001, A.BTC: 0.002}


def istoric(d, ore=20):
    """Cohorte trecute în aceeași zi, cu etichete economice mature (net LONG / SHORT după cost) pentru antrenarea elevilor."""
    for h in range(ore, 0, -1):
        E = E1 - h * 3600
        m26_fals(d, E=E, alegere=ALEGERE)
        f = os.path.join(d, "m26", "zi", "2026-12-21.db"); c = sqlite3.connect(f)
        c.execute("""CREATE TABLE IF NOT EXISTS economic (forecast_id TEXT, revizie INTEGER, simbol TEXT, emitted_at INTEGER, net_long REAL, net_short REAL,
                     disponibil_la REAL, data_quality TEXT, PRIMARY KEY (forecast_id, revizie))""")
        for i, s in enumerate(SIM):
            mis = 40.0 * np.sin(h + i)
            c.execute("INSERT OR REPLACE INTO economic VALUES (?,?,?,?,?,?,?,?)", (f"{E}:{s}", 0, s, E, mis - 16, -mis - 16, E + 3601, "complet"))
        c.commit(); c.close()
    return m26_fals(d, E=E1, alegere=ALEGERE)


def apel_simulat(dd, corp):
    """Adaptorul simulat: furnizorul determinist pus în forma unui răspuns Responses API, cu consum de tokeni."""
    sid = corp["text"]["format"]["schema"]["properties"]["snapshot_id"]["enum"][0]
    dos = json.loads(B.baza(dd).execute("SELECT dosar FROM instantaneu WHERE id=?", (sid,)).fetchone()[0])
    r = AD.FurnizorSintetic().raspunde(sid, dos, E1 + 30)
    return {"ok": True, "raspuns": r["raspuns"], "model": "gpt-6.3-astra", "consum": {"input_tokens": 5600, "output_tokens": 1800}, "latenta_ms": 15000}


def piata(d, E, pana):
    cap = A.Captura(d); simb = set(DERIVA)
    for t in range(E + 25, pana, 5):
        cap.simboluri = simb
        cap.pas({s: {"bid": 100 * (1 + DERIVA[s] * (t - E) / 3600), "ask": 100 * (1 + DERIVA[s] * (t - E) / 3600) * 1.0002, "funding": 0.00001, "funding_cunoscut": True}
                 for s in simb}, t)


def t01_drumul_complet_cu_ceas_controlat():
    d = tempfile.mkdtemp(); istoric(d); K.salveaza(d, FICTIV)
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 2.0}, open(os.path.join(d, "astra", "config.json"), "w"))
    lec = A.clasa_elevilor(d, E1 + 10, os.path.join(d, "m26"))                            # lecția + 10 elevi pe etichetele mature
    assert lec and len(lec["elevi"]) == 10 and lec["lectie_stiri"]["validare"]["aplicabila"]
    r = A.ciclu(d, E1 + 60, apel=apel_simulat); assert r["facut"] == "api" and r["lot_ok"], r
    piata(d, E1, E1 + 3600 + 60)
    n = A.matureaza(d, E1 + 3600 + 200); assert n >= 1
    cp = A.comparatie_periodica(d, E1 + 3600 + 300)
    c = B.baza(d)
    ins = c.execute("SELECT id FROM instantaneu WHERE E=?", (E1,)).fetchone()[0]
    poz = c.execute("SELECT p.id, p.sens, r.net_usd FROM pozitie_virtuala p JOIN rezultat r ON r.pozitie_id=p.id AND r.revizie=1 WHERE r.stare='REALIZAT'").fetchall()
    cost = c.execute("SELECT cost_usd FROM cerere WHERE instantaneu_id=?", (ins,)).fetchone()[0]
    assert poz and abs(cost - (5600 * 8 + 1800 * 40) / 1e6) < 1e-9
    rf = cp["refuzuri"]
    assert rf["pierderi_evitate_usd"] > 0 and rf["castiguri_ratate_usd"] > 0, rf                # un refuz evită o pierdere, unul ratează un câștig
    el = json.loads(c.execute("SELECT v FROM masurare WHERE k=?", (f"elevi_decizie:{ins}",)).fetchone()[0])
    assert el["decizii"]                                                                        # elevii au decis la instantaneu
    # repornire fără rețea și fără cheie, decizie pe un caz nou (cohorta următoare)
    m26_fals(d, E=E1 + 3600, alegere=ALEGERE)
    vechi_s, vechi_k = socket.socket, K.citeste
    def interzis(*a, **k): raise AssertionError("rețea sau cheie la repornire")
    socket.socket = interzis; K.citeste = interzis
    try:
        nume, rand = EL.trasaturi_la(os.path.join(d, "m26"), E1 + 3600)
        nou = {e: EL.decide(EL.incarca_ck(os.path.join(A.dosar_elevi(d), e + ".json")), [rand["PF_ETHUSD"]], nume)[0] for e in ("E01_martor", "E02_instruit", "E03_trend")}
    finally:
        socket.socket, K.citeste = vechi_s, vechi_k
    assert set(nou.values()) <= {-1, 0, 1}
    print("  instantaneu", ins, "| cerere", c.execute("SELECT id FROM cerere WHERE instantaneu_id=?", (ins,)).fetchone()[0], f"| cost API {cost:.4f} USD")
    for pid, s, u in poz: print(f"  poziție {pid} {'LONG' if s > 0 else 'SHORT'} net {u:+.3f} USD")
    print(f"  refuzuri: pierderi evitate {rf['pierderi_evitate_usd']:.3f} USD, câștiguri ratate {rf['castiguri_ratate_usd']:.3f} USD")
    print("  lecția", lec["lectie_stiri"]["lectie"], "| elevi decizie la instantaneu", el["decizii"], "| caz nou după repornire offline", nou)


def t02_viitor_schimbat_trecut_identic_si_simboluri_reordonate():
    d = tempfile.mkdtemp(); m = istoric(d, ore=3)
    a = CI.instantaneu(m, E1, E1 + 30); intr_a = EL.trasaturi_la(m, E1)
    f = os.path.join(m, "zi", "2026-12-21.db"); c = sqlite3.connect(f)                        # viitorul se schimbă:
    c.execute("INSERT OR REPLACE INTO econ_viu VALUES (?,?,?,NULL)", (f"{E1 + 3600}:PF_XBTUSD", E1 + 3600, json.dumps({"s": "PF_XBTUSD", "E": E1 + 3600, "a": -1})))
    c.execute("INSERT OR REPLACE INTO economic VALUES (?,?,?,?,?,?,?,?)", (f"{E1 - 3600}:PF_XBTUSD", 1, "PF_XBTUSD", E1 - 3600, 999, -999, E1 + 7200, "complet"))  # finanțare revizuită
    p = c.execute("SELECT * FROM prognoza WHERE minut=?", (E1,)).fetchone(); c.execute("INSERT OR REPLACE INTO prognoza VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (E1 + 60,) + tuple(p[1:]))
    c.commit(); c.close()
    b = CI.instantaneu(m, E1, E1 + 90); intr_b = EL.trasaturi_la(m, E1)
    assert a["id"] == b["id"] and a["sha"] == b["sha"] and a["decizii_locale"] == b["decizii_locale"]
    assert json.dumps(intr_a, sort_keys=True) == json.dumps(intr_b, sort_keys=True)               # aceleași intrări în model (lipsa = NaN, comparată ca text)
    # aceleași piețe, altă ordine (altă versiune a listei): aceeași selecție și aceleași dovezi pe piață
    d2 = tempfile.mkdtemp(); m2 = m26_fals(d2, E=E1, alegere=ALEGERE)
    o = sqlite3.connect(os.path.join(m2, "observator.db")); perm = list(reversed(range(len(SIM))))
    o.execute("INSERT INTO simboluri VALUES (4, ?, ?)", (E1, json.dumps([SIM[i] for i in perm]))); o.commit(); o.close()
    c = sqlite3.connect(os.path.join(m2, "zi", "2026-12-21.db")); p = c.execute("SELECT f_forma, f, o_forma, o, alegere, motiv, prag, calitate FROM prognoza WHERE minut=?", (E1,)).fetchone()
    import zlib
    def re(bl, dt, forma=None):
        x = np.frombuffer(zlib.decompress(bl), dt); x = x.reshape(json.loads(forma)) if forma else x
        return zlib.compress(np.ascontiguousarray(x[perm]).tobytes(), 1)
    c.execute("UPDATE prognoza SET simboluri_v=4, f=?, o=?, alegere=?, motiv=?, prag=?, calitate=? WHERE minut=?", (re(p[1], np.float32, p[0]), re(p[3], np.float32, p[2]),
              re(p[4], np.int8), re(p[5], np.int8), re(p[6], np.float32), re(p[7], np.int8), E1)); c.commit(); c.close()
    r1 = CI.instantaneu(os.path.join(d, "m26"), E1, E1 + 30); r2 = CI.instantaneu(m2, E1, E1 + 30)
    k = lambda ins: sorted((x["piata"], json.dumps(x["dovezi"], sort_keys=True)) for x in ins["dosar"]["cazuri"])     # noqa: E731
    assert [x["simbol"] for x in r1["decizii_locale"]] == [x["simbol"] for x in r2["decizii_locale"]] and k(r1) == k(r2)


def t03_doua_procese_oprire_in_timpul_scrierii_fara_dublari():
    d = tempfile.mkdtemp(); istoric(d, ore=3); K.salveaza(d, FICTIV)
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 2.0}, open(os.path.join(d, "astra", "config.json"), "w"))
    # oprire în timpul scrierii instantaneului: nimic parțial
    ins = CI.instantaneu(os.path.join(d, "m26"), E1, E1 + 30); con = B.baza(d)
    class Rupt:
        def __init__(s, c): s.c, s.n = c, 0
        def execute(s, q, *a):
            if q.startswith("INSERT OR IGNORE INTO instantaneu"): s.n += 1
            r = s.c.execute(q, *a)
            if s.n and q.startswith("INSERT OR IGNORE INTO instantaneu"): raise RuntimeError("curent căzut")
            return r
        def executemany(s, *a): return s.c.executemany(*a)
    try: CI.salveaza(Rupt(con), ins, E1 + 30); raise AssertionError("trebuia să cadă")
    except RuntimeError: pass
    assert con.execute("SELECT COUNT(*) FROM instantaneu").fetchone()[0] == 0 and con.execute("SELECT COUNT(*) FROM decizie_locala").fetchone()[0] == 0
    # două procese care rulează același ciclu în același timp: un singur instantaneu, o singură cerere, un singur cost
    apeluri = []
    def apel(dd, corp): apeluri.append(1); return apel_simulat(dd, corp)
    th = [threading.Thread(target=lambda: A.ciclu(d, E1 + 60, apel=apel)) for _ in range(4)]
    [t.start() for t in th]; [t.join() for t in th]
    c = B.baza(d)
    assert c.execute("SELECT COUNT(*) FROM instantaneu").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM cerere").fetchone()[0] == 1 and len(apeluri) == 1
    n_poz = c.execute("SELECT COUNT(*) FROM pozitie_virtuala").fetchone()[0]
    A.ciclu(d, E1 + 70, apel=apel); assert c.execute("SELECT COUNT(*) FROM pozitie_virtuala").fetchone()[0] == n_poz and len(apeluri) == 1
    # antrenarea și lecția: o dată pe bloc de 6 ore, oricâte ori ar rula
    A.clasa_elevilor(d, E1 + 100, os.path.join(d, "m26")); A.clasa_elevilor(d, E1 + 200, os.path.join(d, "m26"))
    assert c.execute("SELECT COUNT(DISTINCT rulare) FROM elev_rezultat").fetchone()[0] == 1 and c.execute("SELECT COUNT(*) FROM lectie").fetchone()[0] == 1
    assert abs(B.cheltuit_azi(c, B.zi_utc(E1 + 60)) - (5600 * 8 + 1800 * 40) / 1e6) < 1e-9      # costul socotit o dată


def _amprenta_in_afara(d):
    h = {}
    for r, _, fs in os.walk(d):
        if os.path.relpath(r, d).split(os.sep)[0] == "astra": continue
        for f in fs: h[os.path.relpath(os.path.join(r, f), d)] = hashlib.md5(open(os.path.join(r, f), "rb").read()).hexdigest()
    return h


def t04_motorul_nu_depinde_de_modul_si_astra_nu_scrie_in_afara_lui():
    from pariuai import engine as EN, config
    class Jurnal:
        def __init__(s): s.r = []
        def log(s, m, n="info"): s.r.append((m, n))
    class Motor:
        def __init__(s): s.store = Jurnal()
    vechi_root, vechi_imp = config.ROOT, __import__("importlib").import_module
    tmp = tempfile.mkdtemp(); open(os.path.join(tmp, "ASTRA_LUCRU"), "w").write("x")
    import importlib
    def imp(n, p=None):
        if n.endswith("astra_m41"): raise SyntaxError("modul defect (probă)")
        return vechi_imp(n, p)
    config.ROOT = __import__("pathlib").Path(tmp); importlib.import_module = imp
    try:
        mo = Motor(); EN.Engine._porneste_studii_separate(mo)                                   # defect: nu aruncă, se notează local
        assert mo.store.r and "astra_m41 nu a pornit" in mo.store.r[0][0] and mo.store.r[0][1] == "warn"
    finally:
        config.ROOT = vechi_root; importlib.import_module = vechi_imp
    # Astra nu scrie nimic în afara date/astra: trades, equity, campion și registrul M26 rămân identice
    d = tempfile.mkdtemp(); m = istoric(d, ore=3); K.salveaza(d, FICTIV)
    for f in ("trades.db", "equity.json", os.path.join("m26", "model_curent.json")): open(os.path.join(d, f), "w").write("neatins")
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 2.0}, open(os.path.join(d, "astra", "config.json"), "w"))
    inainte = _amprenta_in_afara(d)
    A.clasa_elevilor(d, E1 + 10, m); A.ciclu(d, E1 + 60, apel=apel_simulat); piata(d, E1, E1 + 3700)
    A.matureaza(d, E1 + 3600 + 200); A.comparatie_periodica(d, E1 + 3600 + 300)
    assert _amprenta_in_afara(d) == inainte                                                     # nicio scriere în afara date/astra
    # din flux numai citește (vederea numai-citire), nimic altceva
    chemate = []
    class Flux:
        def __getattr__(s, n): chemate.append(n); return (lambda: {}) if n == "vedere" else None
    class M2:
        _stop = threading.Event(); feed = Flux()
    t = threading.Thread(target=A.captura, args=(M2(), d, 0.01)); t.start(); __import__("time").sleep(0.1); M2._stop.set(); t.join()
    assert set(chemate) == {"vedere"}, chemate


def t05_poarta_spre_bani_reali_neatinsa():
    from pariuai import contabilitate_poarta as CP, validare_poarta as VP
    src = open(os.path.join(RAD, "pariuai", "engine.py"), encoding="utf-8").read()
    g = src[src.index("def _gate_real"): src.index("def ", src.index("def _gate_real") + 10)]
    for cer in ("Minimum 90 de zile", "620", "MDD < 7%", "stop zilnic ≤ 3%", "stop total ≤ 10%", "SURSA_EQUITY"): assert cer in g, cer
    assert CP.MIN_PRIMARE == 620 and VP.T_TINTA == 90
    for f in ("astra_baza", "astra_cititor", "astra_evaluator", "astra_adaptor", "astra_m41", "astra_executie", "astra_lectii", "astra_elevi", "astra_comparatie", "astra_pagina"):
        s = open(os.path.join(RAD, "pariuai", f + ".py"), encoding="utf-8").read()
        for interzis in ("_gate_real", "contabilitate_poarta", "validare_poarta", "SURSA_EQUITY", "promoveaza", "mod\"] = \"real", "'real'"):
            assert interzis not in s, (f, interzis)
    assert "astra" not in g.lower()                                                             # niciun exercițiu Astra creditat la validare


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
