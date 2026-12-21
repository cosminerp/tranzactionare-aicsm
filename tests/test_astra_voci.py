"""ASTRA 02, sesiunea în plus — (1) vocile Wall TAI în dosar: numai ce era cunoscut ÎNAINTE de ora cohortei, cu ID de probă și
originea rândului; ce lipsește rămâne lipsă (null), cu motiv. (2) proveniența știrilor: adresa canonică și originalul din
memorie.db/news.url, textul din stiri_vazute.rezumat, fără a atinge colectorul. Fără rețea."""
import hashlib, json, os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_astra_m41 import E0, SIM, m26_fals
from pariuai import astra_adaptor as AD, astra_cititor as CI, astra_evaluator as EV, astra_lectii as L

H = 3_600_000
VOCI = CI.VOCI


def memorie_falsa(d, E=E0, cu_tarzii=True):
    """memorie.db cu schema motorului (numai ce citește Astra): cicluri + predictions + news + stiri_vazute."""
    p = os.path.join(d, "memorie.db"); c = sqlite3.connect(p)
    c.executescript("""CREATE TABLE cicluri (ciclu_id TEXT PRIMARY KEY, ts_bara INTEGER, scris_la INTEGER, cale TEXT, analizate INTEGER,
        listate INTEGER, eligibile INTEGER, iesire_anticipata TEXT, rezumat TEXT);
        CREATE TABLE predictions (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, symbol TEXT, voice TEXT, horizon INTEGER, signal REAL,
        expected REAL, price REAL, realized REAL, evaluated INTEGER DEFAULT 0, regime INTEGER DEFAULT -1);
        CREATE INDEX ix_pred_eval ON predictions(evaluated, ts);
        CREATE TABLE news (id TEXT PRIMARY KEY, ts INTEGER, title TEXT, source TEXT, url TEXT, symbols TEXT, sentiment REAL, category TEXT,
        importance REAL, avail_ts INTEGER, received_ts INTEGER);
        CREATE TABLE stiri_vazute (id TEXT PRIMARY KEY, sursa TEXT, ts INTEGER, first_seen INTEGER, titlu TEXT, simboluri TEXT, legata INTEGER, rezumat TEXT);""")
    e = E * 1000
    T1, T2, T3 = e - 3 * H, e - 2 * H, e - H                     # T2 = ultima bară decisă înainte de E; T3 se decide la E + 61 s
    for T, scris, cale in ((T1, T1 + H + 70_000, "bara"), (T2, T2 + H + 61_000, "bara"), (T2, T2 + H + 900_000, "stire"), (T3, e + 61_000, "bara")):
        c.execute("INSERT INTO cicluri VALUES (?,?,?,?,0,0,0,NULL,'{}')", (f"{T}:{scris}:{cale}", T, scris, cale))
    def scrie(T, sim, voci, sig):
        for s in sim:
            for v in voci:
                c.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, price) VALUES (?,?,?,?,?,1)", (T, s, v, 6, sig(s, v)))
            c.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, price) VALUES (?,?,?,?,?,1)", (T, s, "ansamblu", 6, 0.9))
    universul = SIM[:6]                                            # PF_LTCUSD, PF_DOTUSD nu sunt în universul motorului
    fara_kronos = [v for v in VOCI if v != "kronos"]
    scrie(T1, universul, VOCI, lambda s, v: -0.5)
    scrie(T2, universul, fara_kronos, lambda s, v: round(0.01 * (VOCI.index(v) + 1) * (1 + SIM.index(s)), 4))
    c.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, price) VALUES (?,?,?,?,?,1)", (T2, SIM[0], "kronos", 6, 0.33))
    if cu_tarzii:
        scrie(T3, universul, VOCI, lambda s, v: 0.77)              # bara următoare, scrisă după E → nu intră
        c.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, price) VALUES (?,?,?,?,?,1)", (T2, SIM[1], "kronos", 6, 0.99))
        c.execute("UPDATE predictions SET evaluated=1, realized=0.05 WHERE ts=?", (T2,))   # evaluarea ulterioară nu schimbă semnalul
    c.commit(); c.close()
    return p


def t01_vocile_cunoscute_inainte_de_ora_cohortei():
    d = tempfile.mkdtemp(); m = m26_fals(d); memorie_falsa(d)
    vv = CI.voci_la(os.path.join(d, "memorie.db"), E0, SIM)
    assert vv["T"] == E0 * 1000 - 2 * H and vv["folosibile_de_la_ms"] <= E0 * 1000, vv
    assert vv["semnale"][SIM[0]]["kronos"][1] == 0.33
    assert "kronos" not in vv["semnale"][SIM[1]]                   # scris după ce bara următoare a început → exclus
    assert all(v[1] != 0.77 and v[1] != -0.5 for s in vv["semnale"].values() for v in s.values())
    assert set(vv["semnale"]) == set(SIM[:6]) and "ansamblu" not in vv["semnale"][SIM[0]]
    ins = CI.instantaneu(m, E0, E0 + 30)
    assert not ins["eroare"]
    for c in ins["dosar"]["cazuri"]:
        dv = {x["nume"]: x for x in c["dovezi"] if x["nume"].startswith("voce_")}
        assert set(dv) == {"voce_" + v for v in VOCI}
        assert all(x["id"] == f"{c['case_id']}.{n}" for n, x in dv.items())
        ab = {a["voce"]: a["motiv"] for a in c["voci_absente"]}
        if c["piata"] in SIM[:6]:
            assert dv["voce_trend"]["valoare"] == round(0.01 * 1 * (1 + SIM.index(c["piata"])), 4)
            assert dv["voce_trend"]["origine"].startswith("memorie.db/predictions#")
            if c["piata"] != SIM[0]:
                assert dv["voce_kronos"]["valoare"] is None and "Kronos" in ab["kronos"] and "voce_kronos" in c["lipsuri"]
        else:
            assert all(x["valoare"] is None for x in dv.values()) and "universul motorului" in ab["trend"]
        assert "ansamblu" not in json.dumps(c["dovezi"])
    assert ins["dosar"]["voci"]["bara_ts_ms"] == E0 * 1000 - 2 * H
    print("OK   vocile: bara T−2 h (decisă la T−59 min), prima copie, fără bara următoare, fără rândul scris târziu, fără ansamblu")


def t02_viitorul_nu_schimba_dosarul():
    d1 = tempfile.mkdtemp(); m1 = m26_fals(d1); memorie_falsa(d1, cu_tarzii=False)
    d2 = tempfile.mkdtemp(); m2 = m26_fals(d2); memorie_falsa(d2, cu_tarzii=True)
    a, b = CI.instantaneu(m1, E0, E0 + 30), CI.instantaneu(m2, E0, E0 + 400)
    assert a["sha"] == b["sha"] and a["id"] == b["id"], "datele scrise după ora cohortei au schimbat dosarul"
    print("OK   bara următoare, un rând scris târziu și evaluarea ulterioară nu schimbă id-ul și amprenta dosarului")


def t03_fara_baza_motorului_absente_cu_motiv():
    d = tempfile.mkdtemp(); m = m26_fals(d)
    ins = CI.instantaneu(m, E0, E0 + 30)
    assert {v["voce"] for v in ins["dosar"]["voci_absente"]} == set(VOCI)
    assert all("memorie.db" in v["motiv"] for v in ins["dosar"]["voci_absente"])
    assert all(x["valoare"] is None for c in ins["dosar"]["cazuri"] for x in c["dovezi"] if x["nume"].startswith("voce_"))
    print("OK   fără baza motorului: toate vocile absente, cu motiv, valoare null (nu 0)")


def t04_probele_vocilor_trec_in_cerere_si_in_schema():
    d = tempfile.mkdtemp(); m = m26_fals(d); memorie_falsa(d)
    ins = CI.instantaneu(m, E0, E0 + 30)
    corp = AD.corp_cerere(ins["id"], ins["dosar"]); txt = corp["input"]
    c1 = ins["dosar"]["cazuri"][0]["case_id"]
    assert f'"{c1}.voce_trend"' in txt and '"voci":' in txt and "ansamblu" not in txt
    sch = json.dumps(corp["text"]["format"]["schema"])
    assert f"{c1}.voce_trend" in sch
    n_lip = max(len(c["lipsuri"]) for c in ins["dosar"]["cazuri"])
    assert n_lip <= EV.MAX_LIPSURI, n_lip
    print(f"OK   cererea conține probele vocilor (ID {c1}.voce_trend), schema le acceptă, lipsurile încap ({n_lip} ≤ {EV.MAX_LIPSURI})")


def t05_proveninta_din_adresa_si_rezumat():
    d = tempfile.mkdtemp(); memorie_falsa(d); os.makedirs(os.path.join(d, "m26"), exist_ok=True)
    s = sqlite3.connect(os.path.join(d, "m26", "stiri.db"))
    s.execute("CREATE TABLE stire (id TEXT, versiune INTEGER, publicat INTEGER, receptie INTEGER, procesare INTEGER, disponibil INTEGER, sursa TEXT, "
              "titlu TEXT, entitati TEXT, grup TEXT, noutate INTEGER, clase TEXT, ton REAL, corectie_de INTEGER, credibil INTEGER, motiv TEXT, hash TEXT, "
              "instantaneu INTEGER, PRIMARY KEY (id, versiune))")
    m = sqlite3.connect(os.path.join(d, "memorie.db"))
    com = "Compania X anunta listarea tokenului Y pe bursa Z incepand de luni, cu perechi in USD si EUR si depuneri deschise imediat"
    art = [("a1", "PR Newswire", "https://www.prnewswire.com/news-releases/x-listeaza-y-302612345.html?utm_source=rss", com),
           ("a2", "Yahoo Finance", "https://finance.yahoo.com/news/x-listeaza-y-120000.html?.tsrc=rss", com + " ."),
           ("a3", "Bing", "https://finance.yahoo.com/news/x-listeaza-y-120000.html", None),
           ("a4", "Investing.com", "https://www.investing.com/news/x-5097000", None),
           ("a5", "Anunț Bitget", "https://www.bitget.com/en/support/articles/12560603903902", None),
           ("a6", "Fără adresă", "", None)]
    e = E0 * 1000
    for k, (i, src, u, rz) in enumerate(art):
        s.execute("INSERT INTO stire VALUES (?,0,?,?,?,?,?,?,'[]',?,1,'[]',0,NULL,1,'ok','h',1)", (i, e - 600_000, e - 590_000, e - 580_000, e - 580_000 + k, src, "X listează Y", i))
        m.execute("INSERT INTO news VALUES (?,?,?,?,?,'',0,'',0,?,?)", (i, e - 600_000, "X listează Y", src, u, e - 580_000, e - 590_000))
        if rz: m.execute("INSERT INTO stiri_vazute VALUES (?,?,?,?,?,'',1,?)", (i, src, e - 600_000, e - 590_000, "X listează Y", rz))
    s.execute("INSERT INTO stire VALUES ('dupa',0,?,?,?,?,'Târziu','t','[]','dupa',1,'[]',0,NULL,1,'ok','h',1)", (e + 5_000, e + 6_000, e + 7_000, e + 7_000))
    s.commit(); m.commit(); s.close(); m.close()
    st = os.path.join(d, "m26", "stiri.db"); h_st = hashlib.md5(open(st, "rb").read()).hexdigest()
    a = L.amprente_stiri(st, E0 - 3600, E0)                         # SECUNDE; stiri.db ține ms
    assert {x["id"] for x in a} == {"a1", "a2", "a3", "a4", "a5", "a6"}, [x["id"] for x in a]
    x = {r["id"]: r for r in a}
    assert x["a1"]["original"] == "prnewswire:302612345" and x["a1"]["url"] == "prnewswire.com/news-releases/x-listeaza-y-302612345.html"
    assert x["a2"]["url"] == x["a3"]["url"] == "finance.yahoo.com/news/x-listeaza-y-120000.html"
    assert x["a5"]["original"] == "bitget:12560603903902" and x["a4"]["original"] is None and x["a6"]["url"] is None
    r = L.surse_independente(a)
    assert r["brut"] == 6 and r["articole_unice"] == 5                     # a2 și a3: aceeași adresă → un articol
    assert r["independente"] == 2                                          # {a1, a2+a3} prin textul comunicatului; {a5} anunțul Bitget
    assert set(r["articole_necunoscute"]) == {"a4", "a6"}                  # adresă fără original și fără text: nu se ghicește
    assert hashlib.md5(open(st, "rb").read()).hexdigest() == h_st          # colectorul (stiri.db) neatins
    print("OK   știri: adresa canonică + originalul (PR Newswire, Bitget) din news.url, textul din rezumat; 6 articole → 5 unice → 2 surse, 2 necunoscute")


def t06_exemplele_sintetice_neschimbate():
    ex = L.exemple_sintetice()
    assert ex["comunicat"]["independente"] == 1 and ex["titlu_identic"]["independente"] == 2 and ex["fara_proveninta"]["necunoscute"] == 1
    assert L.url_canonic("javascript:alert(1)") is None and L.original_din_url("https://example.com/a") is None
    print("OK   exemplele lecției rămân: 5 din același comunicat = 1, titlu identic = 2, fără proveniență = necunoscută")


if __name__ == "__main__":
    for f in (t01_vocile_cunoscute_inainte_de_ora_cohortei, t02_viitorul_nu_schimba_dosarul, t03_fara_baza_motorului_absente_cu_motiv,
              t04_probele_vocilor_trec_in_cerere_si_in_schema, t05_proveninta_din_adresa_si_rezumat, t06_exemplele_sintetice_neschimbate):
        f()
    print("REZULTAT: TOATE OK")
