"""26.12.2026. Toate cele 13 rețele gândesc pe viu (pariuai/straturi/observatori.py, texte.py), iar contul curajos aude exact ce auzea fără ele. Procesul e cel adevărat, pe toate piețele, cu modelele care
pleacă odată cu codul; numai prețurile, ordinele, evenimentele și pozițiile sunt inventate. Fără internet."""
import json
import os
import re
import shutil
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
RAD = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAD), str(RAD / "tests")]
TMP = Path(tempfile.mkdtemp(prefix="observatori_"))
os.environ.setdefault("PARIUAI_DATA", str(TMP / "date_nefolosite"))
import numpy as np  # noqa: E402

from pariuai.creiere import intrari as I  # noqa: E402
from pariuai.oracol.baza import Baza  # noqa: E402
from pariuai.oracol.cititori import ev  # noqa: E402
from pariuai.straturi import bare_vii as V, comun as K, indoiala as In, legatura as G, observatori as Ob, proces as Pr, retea as R, texte as Te, trecere as Tr  # noqa: E402

Baza.SINCRON = "OFF"
T0 = 1798372800 + 3 * 3600                                   # 27.12.2026 15:00 UTC: un sfert de oră întreg, în fereastra ceasului (ora fixă e 16:00)
AZI = ("burse", "multime", "lume", "iesirea", "plasa")       # ce gândea pe viu înainte de observatori
TREISPREZECE = (*K.SIMTURI, *K.STRAT2, "plasa", "iesirea", "sageata", "ceasul")
_piata: dict = {}


def piata(M, binance):
    """Aceleași prețuri inventate pentru fiecare proces: două zile de minute, 30 de zile de bare."""
    if not _piata:
        g, n, z = np.random.default_rng(11), V.N1 + 9, V.N5 + 9
        w = np.exp(g.normal(0, .5, M))
        c = np.exp(np.cumsum(g.normal(0, 4e-4, n))[:, None] + np.cumsum(g.normal(0, 5e-4, (n, M)) * w, 0) + g.normal(0, 2, M))
        q = np.exp(g.normal(9, 1.5, (n, M)))
        m = dict(zip(V.CONTRACT + V.SPOT, (np.r_[c[:1], c[:-1]], c * 1.0004, c * .9996, c, q, np.rint(q / 50) + 1, q * g.random((n, M)), c * (1 + 1e-4 * g.normal(size=(n, M))), q * .4, q * .2)))
        r = g.normal(0, 1.1e-3, (z, 1)) + g.normal(0, 1.4e-3, (z, M)) * w
        b = {"c": np.rint(1e6 * (np.log(c[0]) + np.cumsum(r, 0) - r.sum(0))), "oi": np.rint(1e5 * (10 + np.cumsum(g.normal(0, 1e-3, (z, M)), 0)))}
        b.update({x: np.rint(v * (1 + .2 * g.normal(size=(z, M)))) for x, v in (("h", 20), ("l", 20), ("v", 2200), ("n", 300), ("s", 500), ("sc", 3), ("sv", 2000), ("pc", 5), ("ph", 9), ("pl", 1), ("b", 125), ("sb", 125))})
        b.update({x: np.full((z, M), v) for x, v in (("ok", 5), ("pr_ok", 1), ("oi_ok", 1), ("ga", 300), ("_ga_ok", 1))})
        for x in m.values():                                 # o piață fără contract pe Binance nu are lumânări
            x[:, ~binance] = np.nan
        b["c"][:, ~binance], b["ok"][:, ~binance] = V.MORT, 0
        X = g.normal(0, 1, (M, 2, len(I.NUME))).astype("f4")
        X[:, :, I.IX["ln_S"]], X[:, :, I.IX["ln_sigma"]] = 0.0, -.5
        for x in ("adanc_n60", "lichid_n60"):
            X[:, :, I.IX[x]] = np.abs(X[:, :, I.IX[x]]) * 3
        _piata.update(minute=m, bare=b, X=X, fin=[np.array([[T0 // 28800 * 28800 - 28800 * k, 8, 1e-4 * (.4 + g.normal())] for k in range(90, -1, -1)]) for _ in range(M)])
    return _piata


def scena(nume, modele=None, pozitii=(), cont=True, kraken=True, oracol=True, fara=()):
    """Un proces adevărat, gata să socotească minutul T0. modele = numai acestea pleacă odată cu codul (None = toate)."""
    d, bun = TMP / nume, Tr.livrate
    (d / "curajos").mkdir(parents=True)
    if oracol:
        b = Baza(d / "oracol")
        g, P, L = np.random.default_rng(3), {"PAXG": 4000.0, "WTIOIL": 71.0, "SPYX": 690.0, "US100": 25500.0, "EUR": 1.17, "BTC": 88000.0, "ETH": 2950.0}, []
        for i in range(24 * 36):
            t, P = T0 - 3600 * (24 * 36 - i) + 3540, {k: v * np.exp(g.normal(0, .003)) for k, v in P.items()}
            L.append(("s", t, [], [("dvol", "BTC", t, 44.0 + g.normal()), ("dvol", "ETH", t, 61.0 + g.normal()), ("frica_lacomie", "TOATE", t, 38.0), ("coinbase_prima", "BTC", t, 1e-4 * g.normal()), *(("kraken_pret", k, t, v) for k, v in P.items())], {}))
        b.scrie(L)
        b.scrie([("stiri", T0 - 60, [ev("anunț", "Upbit va lista ZEC pe piața coreeană", ["ZEC"], 1, 5, T0 - 11000, "a1", ce="spot_krw", bursa="upbit"), ev("calendar", "peste o zi: inflația din SUA", [], None, 4, T0 - 700, "c1", ce="cpi", t_punct=T0 + 76000)], [], {})])
        b.inchide()
    Tr.livrate = lambda pachet=Tr.PACHET: {i: f for i, f in bun(pachet).items() if (modele is None or i in modele) and i not in fara}
    jurnal = []
    try:
        p = Pr.Proces(d / "straturi", date=d, ceas=lambda: T0 + 3.0, umple=False, noteaza=jurnal.append)
    finally:
        Tr.livrate = bun
    L = piata(p.M, np.array([bool(x.get("binance")) for x in p.piete]))
    m = T0 // 60
    p.minute.pana(m)
    p.cinci.pana(m // 5 + 1)
    n, z = m - p.minute.baza, p.cinci.cap - p.cinci.baza
    for x, v in L["minute"].items():
        p.minute.A[x][:n] = v[-n:]
    for x, v in L["bare"].items():
        p.cinci.A[x][:z] = v[-z:]
    p.minute.murdar = set(range(p.minute.baza // 5 + 1, m // 5))
    p.fin = [f.copy() for f in L["fin"]]
    if kraken:
        np.savez(d / "curajos/ordine_minut.npz", t=T0, piete=np.array(p.simboluri), X=L["X"], ok=np.ones(p.M, "u1"))
    if cont:
        (d / "curajos/stare.json").write_text(json.dumps({"scris_la": T0, "pozitii": list(pozitii), "reteta": {"mod": "umbra"}, "ultimele": [{"t": T0 - 600, "piata": "PF_NEARUSD", "sens": "SHORT", "ce": "inchide", "usd": 400, "net": 1.2, "jucator": "plasa"}]}), encoding="utf-8")
    p.jurnal = jurnal
    return p


def auzit(p):
    """Un minut, notând tot ce primesc hotărârile."""
    A, bun = [], p.trecere._strat3

    def strat3(cr, S, L, c):
        A.append((cr.id, {k: v.copy() for k, v in S.items()}, dict(L), sorted(p.trecere.modele())))
        return bun(cr, S, L, c)
    p.trecere._strat3 = strat3
    c, E = p.pas(T0)
    p.scrie_stare(T0 + 4)
    return c, E, A


ia = lambda p, f: dict(np.load(p.d / f, allow_pickle=False).items())
stare = lambda p: {x["id"]: x for x in json.loads((p.d / "stare.json").read_text(encoding="utf-8"))["creiere"]}


def test_contul_aude_exact_ca_azi():
    """Cu toți observatorii pe viu sau fără niciunul: aceleași fișiere pentru cont, aceleași hotărâri, același auz al straturilor 2 și 3, cifră cu cifră."""
    poz = [{"piata": "PF_FETUSD", "sens": "LONG", "usd": 800.0, "jucator": "plasa", "deschisa_la": T0 - 4200, "net": 3.1}]
    a, b = scena("azi", AZI, poz), scena("toate", None, poz)
    (_, Ea, Aa), (_, Eb, Ab) = auzit(a), auzit(b)
    for f in ("parere.npz", "acum.npz"):                     # ce citește contul curajos (`curajos/reteta.py`) și ce scrie stratul 2 pentru celelalte procese
        x, y = ia(a, f), ia(b, f)
        assert set(x) == set(y) and all(np.array_equal(x[k], y[k], equal_nan=x[k].dtype.kind == "f") for k in x if k != "scris_la"), f
    x = ia(b, "acum.npz")
    assert str(x["fel"]) == "niciuna" and not x["ok"].any() and not x["m"].any() and int(x["dovedit"]) == 0, "observatorii nu ajung în acum.npz"
    assert Ea["L"] == Eb["L"] == {} and set(Eb["O"]) == set(K.STRAT2)
    assert [q[0] for q in Aa] == [q[0] for q in Ab]
    for (i, S1, L1, M1), (_, S2, L2, M2) in zip(Aa, Ab):
        assert L1 == L2 == {} and all(np.array_equal(S1[k], S2[k]) for k in S1), i
        assert not set(M2) & set(K.STRAT2) and set(M2) - set(M1) == {"grafic", "ordine", "evenimente"}      # modelele simțurilor sunt acolo, ca la Lumea; părerile lor, nu
    au = [k for k, i in enumerate(K.SIMTURI) if Ab[0][1]["ok"][k].any()]
    assert [K.SIMTURI[k] for k in au] == ["burse", "multime"], "hotărârile aud numai simțurile care și-au trecut examenul"
    for i in ("plasa", "iesirea", "sageata", "ceasul"):
        assert json.dumps(Tr_curat(Ea["H"][i])) == json.dumps(Tr_curat(Eb["H"][i])), i
    assert Eb["H"]["iesirea"]["randuri"] and len(ia(b, "parere.npz")["piete"]) == b.M
    # ce ține plasa schimbă numai ce se vede la Ieșirea, nu părerea scrisă pentru cont
    c = scena("fara_pozitii", AZI, cont=False)
    Ec_ = c.pas(T0)[1]
    assert np.array_equal(ia(c, "parere.npz")["mu"], ia(a, "parere.npz")["mu"]) and len(Ec_["H"]["iesirea"]["randuri"]) != len(Ea["H"]["iesirea"]["randuri"]) == 1


def Tr_curat(x):
    from pariuai.straturi.ecran import curat
    return curat(x)


def test_toate_gandesc():
    """Toate cele 13 gândesc, sub cinci secunde, fiecare cu o etichetă cinstită; simțurile și legăturile neascultate sunt spuse pe nume; scorul viu le judecă pe toate."""
    p = scena("gandesc")
    t = time.perf_counter()
    c, E, _ = auzit(p)
    dt = time.perf_counter() - t
    S, m = stare(p), json.loads((p.d / "minut.json").read_text(encoding="utf-8"))
    print(f"   minutul întreg, primul: {1000 * dt:.0f} ms; {p.M} piețe; minut.json {(p.d / 'minut.json').stat().st_size // 1024} KB, stare.json {(p.d / 'stare.json').stat().st_size // 1024} KB")
    assert dt < 5 and len(S) == 13 and not {i: (x["stare"], x["text"]) for i, x in S.items() if x["stare"] != "gandeste"}, {i: (x["stare"], x["text"]) for i, x in S.items() if x["stare"] != "gandeste"}
    assert m["umbra"] == ["grafic", "ordine", "evenimente", "lume"] and m["observa"] == list(K.STRAT2) and m["impreuna"]["proba"] == 1 and set(m["creiere"]) == {*K.SIMTURI, *K.STRAT2}
    for i in ("grafic", "ordine", "evenimente", *K.STRAT2):
        e = S[i]["eticheta"]
        assert e.startswith("Creier învățat; la examen nu a ") and e.endswith("Se vede ce crede, nu îl ascultă nimeni.") and len(e) < 170, e
    assert all("și-a trecut examenul" in S[i]["eticheta"] and "umbra" not in S[i] for i in ("burse", "multime")) and "(" not in S["lume"]["eticheta"]
    assert len(json.dumps(S["burse"]["invatat"])) < 3000 and S["burse"]["invatat"]["examen"]["alegere"]["trece"] is True      # din examen, numai cât se vede
    # liniile dintre creiere: legăturile ascultă numai simțurile ascultate
    leg = json.loads((p.d / "stare.json").read_text(encoding="utf-8"))["legaturi"]
    assert {(x["din"], x["in"]) for x in leg if x["greutate"] > 0} == {(a, b) for a in ("burse", "multime") for b in K.LEGATURI}
    f = next((p.d / "iesiri").rglob("*.npz"))
    with np.load(f) as z:
        cine = [str(x) for x in z["creiere"]]
        ok = z["ok"][0]
        assert cine == [*K.SIMTURI, *K.STRAT2, "iesirea", "ceasul"] and all(ok[k].any() for k in range(len(cine))), "fiecare își are părerea păstrată, ca să fie judecată"
        assert str(z["sha"][cine.index("ceasul")]) == "regula:ceasul:1" and str(z["sha"][cine.index("legatura_scurta")]) == S["legatura_scurta"]["sha"][:16]
    assert not p.jurnal[1:], p.jurnal


def test_modelul_sau_regula():
    """Legătura învățată merge numai lângă simțurile din care a învățat. Alt model la „Celelalte burse”: adunarea simplă, iar îndoiala măsoară cât se contrazic simțurile; pe față, cu scor separat."""
    p = scena("regula")
    c, E = p.pas(T0)
    cr = {x.id: x for x in p.trecere.toate}
    assert all(cr[i].regula is None and cr[i].X is not None and cr[i].amprenta == cr[i].sha for i in K.STRAT2)
    f, bun = p.d / "modele" / "burse.npz", (p.d / "modele" / "burse.npz").read_bytes()
    x = R.incarca(f)
    x["meta"]["incercari"] = 99                              # același creier, alt fișier: noaptea ar pune aici un copil
    R.salveaza(f, x)
    os.utime(f, (T0, T0))
    c, E = p.pas(T0)
    p.scrie_stare(T0 + 4)
    S = stare(p)
    assert E["L"] == {} and all(cr[i].regula and cr[i].stare == "gandeste" for i in K.STRAT2)
    for i in K.STRAT2:
        assert S[i]["sha"] is None and S[i]["regula"] and S[i]["eticheta"].startswith("Regulă fixă: ") and "a învățat din alte creiere decât cele de acum" in S[i]["eticheta"] and "nu îl ascultă nimeni" in S[i]["eticheta"], S[i]
        assert cr[i].amprenta.startswith("regula:") and len(cr[i].amprenta) == 16
    # adunarea și contrazicerea, socotite aici din nou
    A = {k: np.where(np.array([i in ("burse", "multime") for i in K.SIMTURI])[:, None, None], E["S"][k], 0) for k in ("m", "ls", "ok")}
    P = G.centreaza(A, c.t, c.clasa, c.dreptate)
    n = (A["ok"] != 0).sum(0)
    for i, h in K.LEGATURI.items():
        h, d = list(h), E["O"][i]
        assert np.allclose(d["m"][:, h], P["m"].sum(0)[:, h]) and np.array_equal(d["ok"][:, h], n[:, h] > 0) and not np.delete(d["ok"], h, 1).any()
        g = d["greutati"][:, :, h]
        assert np.allclose(g.sum(0)[n[:, h] > 0], 1) and np.allclose(g[g > 0], (1 / np.maximum(n, 1))[:, h][None].repeat(6, 0)[g > 0])
    d, L2 = E["O"]["indoiala"], In._impreuna(E["O"], p.M)
    q = np.abs(P["m"].sum(0)) / np.maximum(np.abs(P["m"]).sum(0), 1e-12)
    assert np.allclose(d["incredere"][L2["ok"]], q[L2["ok"]], atol=1e-6) and np.allclose(d["m"], d["incredere"] * L2["m"]) and 0 <= d["incredere"].min() and d["incredere"].max() <= 1 and .05 < d["incredere"][L2["ok"]].mean() < .95
    doua = (A["m"] > 0).any(0) & (A["m"] < 0).any(0) & L2["ok"]
    assert doua.any() and d["incredere"][doua].mean() < d["incredere"][~doua & L2["ok"]].mean(), "unde se contrazic, crede mai puțin"
    f.write_bytes(bun)                                       # s-a întors creierul din care au învățat: din minutul următor gândesc din nou modelele
    os.utime(f, (T0 + 60, T0 + 60))
    p.pas(T0)
    assert all(cr[i].regula is None for i in K.STRAT2)
    # un observator care cade la socotit nu ia nimic cu el; se spune o singură dată
    bun_, G.calculeaza = G.calculeaza, lambda *a: 1 / 0
    try:
        for _ in range(2):
            E = p.pas(T0)[1]
    finally:
        G.calculeaza = bun_
    assert all(cr[i].regula and cr[i].stare == "gandeste" for i in K.LEGATURI) and "eroare" in Ob.eticheta(cr["legatura_scurta"]) and sum("Legătura scurtă, modelul învățat" in x for x in p.jurnal) == 1
    # fără niciun model de legătură: tot regula; fără niciun simț ascultat: nu au ce lega
    q = scena("fara_legaturi", ("burse", "multime"))
    q.pas(T0)
    assert all(x.regula and not x.de_ce and x.stare == "gandeste" for x in q.trecere.legaturi)
    q = scena("fara_simturi", ("grafic", "lume"))
    assert q.pas(T0)[1]["O"] == {} and all(x.stare == "neinvatat" for x in q.trecere.legaturi)


def test_doua_simturi_care_se_contrazic():
    """Cu cifre de mână: +0,03 și −0,01 dau 0,02 crezut pe jumătate; un singur simț nu are cu cine se contrazice."""
    c = types.SimpleNamespace(t=T0, clasa=np.zeros(3, int), s=np.full((3, 5), .01), dreptate=None)
    S = {k: np.zeros((6, 3, 5), bool if k == "ok" else "f4") for k in ("m", "ls", "ok")}
    S["m"][2, :2], S["m"][3, 0], S["ok"][2, :2], S["ok"][3, 0], S["ls"][2, :2], S["ls"][3, 0] = .03, -.01, True, True, .4, .2
    L = {i: Ob.adunarea(i, S, c) for i in K.LEGATURI}
    d = Ob.contrazicerea(S, L, c)
    assert np.allclose(L["legatura_scurta"]["m"][:, 0], [.02, .03, 0]) and np.allclose(L["legatura_scurta"]["ls"][:, 0], [.3, .4, 0]) and L["legatura_scurta"]["greutati"][2, :, 0].tolist() == [.5, 1, 0]
    assert np.allclose(d["incredere"][:, 0], [.5, 1, 0]) and np.allclose(d["m"][:, 4], [.01, .03, 0]) and d["ok"][:, 2].tolist() == [True, True, False]


def test_modelele_livrate_se_potrivesc():
    """Fiecare model de observator spune de ce nu e ascultat; legăturile livrate au învățat chiar din simțurile livrate, iar îndoiala, din legăturile livrate."""
    F = Tr.livrate()
    fisa = lambda i: R.incarca(F[i], valori=None)["meta"]
    sha = {i: Tr.hashlib.sha256(f.read_bytes()).hexdigest() for i, f in F.items()}
    assert {i for i in F if i in (*K.SIMTURI, *K.STRAT2) and fisa(i).get("umbra")} == {"grafic", "ordine", "evenimente", "lume", *K.STRAT2} and not fisa("burse").get("umbra") and not fisa("multime").get("umbra")
    for i in K.LEGATURI:
        assert Ob.se_potriveste({"meta": fisa(i)}, {x: sha[x] for x in ("burse", "multime")}) and not Ob.se_potriveste({"meta": fisa(i)}, {x: sha[x] for x in ("burse", "multime", "lume")})
    assert Ob.se_potriveste({"meta": fisa("indoiala")}, {x: sha[x] for x in K.LEGATURI}) and not Ob.se_potriveste({"meta": {}}, {}) and not Ob.se_potriveste(None, {})


def test_textele():
    """Fiecare rețea spune la ce se uită și ce a văzut, cu cifre; ce nu se știe se spune; ce trebuie ținut minte trece peste o repornire."""
    poz = [{"piata": "PF_FETUSD", "sens": "LONG", "usd": 800.0, "jucator": "plasa", "deschisa_la": T0 - 4200, "net": 3.1}, {"piata": "PF_XBTUSD", "sens": "LONG", "usd": 3000.0, "jucator": "directia", "deschisa_la": T0, "net": 0}]
    p = scena("texte", None, poz)
    c, E = p.pas(T0)
    p.scrie_stare(T0 + 4)
    X, S = p.texte_acum, stare(p)
    for i in TREISPREZECE:
        v = X[i]["vede"]
        print(f"   {i}: [{X[i]['scurt']}] {v}")
        assert re.search(r"\d", v) and v != Te.NU and v.endswith(".") and len(v) < 420 and len(X[i]["scurt"]) < 48 and S[i]["vede"] == v and "ghic" not in v.lower() and ".." not in v and not re.search(r"\bnan\b|\binf\b", v.lower()), (i, X[i])
    assert json.loads((p.d / "minut.json").read_text(encoding="utf-8"))["texte"] == X
    assert "„Upbit va lista ZEC pe piața coreeană”" in X["evenimente"]["vede"] and "inflația din SUA" in X["evenimente"]["vede"] and "38 din 100 (teamă)" in X["lume"]["vede"]
    assert X["iesirea"]["scurt"] == "păzește o poziție" and "LONG pe FET, de o oră și 10 minute" in X["iesirea"]["vede"], "numai pozițiile plasei, nu și ale celorlalți jucători"
    # ceasul: 15:00 UTC = 17:00 la noi; decontarea la 18:00, fereastra tocmai s-a deschis
    assert "Următoarea decontare e la 18:00, peste o oră." in X["ceasul"]["vede"] and "deschisă până la 19:00" in X["ceasul"]["vede"] and "0 din 30 de zile" in X["ceasul"]["vede"] and re.search(r"ar ține [1-9]\d* LONG și [1-9]\d* SHORT", X["ceasul"]["vede"])
    T, cr = p.texte, {x.id: x for x in p.trecere.toate}
    c2 = types.SimpleNamespace(**{**{k: getattr(c, k) for k in ("piete", "clasa", "s", "M")}, "t": T0 + 7200 + 600, "pozitii": None})      # 17:10 UTC: între ferestre
    scor = types.SimpleNamespace(fisa=lambda i, a: [{"orizont": 60, "zile": 9, "dreptate_pct": 53.4}] if (i, a) == ("ceasul", "regula:ceasul:1") else [])
    s, v = T.ceasul(c2, {"H": {}}, {}, cr["ceasul"], scor)
    assert s == "decontare la 22:00" and "peste 2 ore și 50 de minute. Fereastra se deschide la 21:00." in v and "Proba: 9 din 30 de zile; s-a potrivit direcția de 53 de ori din 100." in v
    # săgeata ține minte ultima intrare, și după o repornire
    assert X["sageata"]["scurt"].startswith("pândește ") and "Nicio intrare de când ține minte" in X["sageata"]["vede"]
    E2 = {"H": {"sageata": {"randuri": [{"piata": 5, "parte": -1, "fapta": "intra", "asteptat_pb": 41.0, "cost_pb": 22.0}], "aproape": None}}}
    assert "ar intra pe o piață, fără bani" in T.sageata(c, E2, {}, cr["sageata"], None)[1]
    nou = Te.Texte(p.d, p.date)
    v = nou.sageata(c, E, {}, cr["sageata"], None)[1]
    assert f"Ultima intrare: SHORT pe {Te.Texte._nume(c, 5)}, 17:00, aștepta +0,41%." in v, v
    # fără poziții: ultima; contul oprit, minutul Kraken lipsă, colectorul nepornit: se spune, nu se inventează
    p = scena("nicio_pozitie")
    p.pas(T0)
    assert p.texte_acum["iesirea"]["scurt"] == "nicio poziție acum" and "Ultima: SHORT pe NEAR, închisă la 16:50, cu +1,20 USD." in p.texte_acum["iesirea"]["vede"]
    p = scena("goala", cont=False, kraken=False, oracol=False)
    p.pas(T0)
    X = p.texte_acum
    assert all("nu a scris" in X[i]["vede"] or "nu se știe" in X[i]["vede"].lower() for i in ("ordine", "iesirea", "sageata", "plasa", "lume")) and not [x for x in p.jurnal if "textul" in x or "textele" in x], ({i: X[i]["vede"] for i in X}, p.jurnal)
    # un text care cade nu le ia pe celelalte și nici minutul
    p.texte.grafic = lambda *a: 1 / 0
    for _ in range(2):
        p.pas(T0)
    assert p.texte_acum["grafic"]["vede"] == Te.NU and p.texte_acum["burse"]["vede"] != Te.NU and sum("Graficul: ZeroDivisionError" in x for x in p.jurnal) == 1


def test_claude_stie_ca_sunt_in_proba():
    """În raportul lui Claude, observatorii sunt spuși pe față: în probă, nu îi ascultă nimeni; ce spun împreună nu ajunge la plasă."""
    from pariuai.dirijor import straturile as Sd
    p = scena("claude")
    p.pas(T0)
    p.scrie_stare(T0 + 4)
    m = Sd.Minut(json.loads((p.d / "minut.json").read_text(encoding="utf-8")))
    r = Sd.pentru_claude(json.loads((p.d / "stare.json").read_text(encoding="utf-8")), m, T0 + 5, 1.0)
    de = lambda nume: next(x for x in r if x.startswith(nume))
    assert all("în probă, nu îl ascultă nimeni" in de(x) for x in ("Graficul", "Ordinele", "Știri și evenimente", "Lumea")) and not any("în probă" in de(x) for x in ("Celelalte burse", "Banii mulțimii"))
    assert all("în probă, nu o ascultă nimeni" in de(x) for x in ("Legătura scurtă", "Legătura lungă", "Îndoiala")) and "(în probă: nu ajunge la plasă)" in de("Ce spun toate împreună") and de("Ceasul de 4 ore")


def main():
    t0, n = time.time(), 0
    try:
        for k, f in list(globals().items()):
            if k.startswith("test_") and callable(f):
                t = time.time()
                f()
                n += 1
                print(f"  {k}: {time.time() - t:.1f} s", flush=True)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"test_straturi_observatori: {n} teste trec ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
