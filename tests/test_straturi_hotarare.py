"""Stratul 3, hotărârea (pariuai/straturi/hotarare): ce spun straturile intră în motorul Arenei la fel în C și în Python; fără ele (m = 0 sau ok = 0) totul rămâne ca azi, bit cu bit; frânele țin.
Fără internet. Rulare: python tests/test_straturi_hotarare.py (sub un minut)."""
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from pariuai.arena import noapte as _N  # noqa: E402, F401 — întâi ea: pune un singur fir

import numpy as np  # noqa: E402

from pariuai.arena import motor as Mo, pregatire as Pr, proba as Pb, scara as Sc  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="hotarare_"))
P4 = tuple(f"PF_{x}USD" for x in ("AAA", "BBB", "CCC", "DDD"))
_L = {}
EL = ("net", "comision", "finantare", "rulaj", "scadere", "ora_rea", "stoc_max", "umpleri", "intrat")


def lume():
    if not _L:
        pasi = Pb.fisiere(TMP / "brut", P4, nz=18, pe_zi=600)
        _L[0] = Pr.construieste(TMP / "brut", TMP / "lume", Pb.T0, 18, pasi, {}, noteaza=lambda m: None)
    return _L[0]


def parere(L, sam=1, pb=6.0):
    """Ce ar spune niște straturi inventate: mu [minute, piețe] și av [minute, piețe, 2], ținute câte un sfert de oră."""
    g = np.random.default_rng(sam)
    mu = np.repeat(g.standard_normal((L.NM // 15 + 1, L.M)) * pb, 15, 0)[:L.NM].astype("f4")
    return np.ascontiguousarray(mu), np.ascontiguousarray(np.stack([mu, -mu], 2) - np.float32(1.0))


def in_python(f):
    C, Mo.C = Mo.C, None
    try:
        return f()
    finally:
        Mo.C = C


def test_motorul_cu_straturi_c_si_python():
    """Partea, așteptarea, ieșirea imediată, ordinul de ieșire mai departe și frânele: aceleași umpleri și aceiași bani în C și în Python curat."""
    if Mo.C is None:
        return
    L = lume()
    mu, av = parere(L)
    B = Pb.creier_la_intamplare(L, 3)
    dst = np.where(np.random.default_rng(2).random((2, L.NM // 5, L.M, 2)) < .3, 1e5, np.random.default_rng(3).random((2, L.NM // 5, L.M, 2)) * 8).astype("f4")
    for kw in (dict(dst=dst, vst=np.array([0, 20], "f4"), fr_stoc=1500.0, mu=mu, mu_e=.5), dict(mu=mu, mu_e=.5, mu_h=0.0), dict(mu=mu, av=av, mu_e=1.0, mu_h=2.0, ies_hs=2.0, ies_tau=120.0), dict(mu=mu, mu_h=0.0, mu_x=.3, ies_pb=3.0), dict(av=av, mu_h=0.0, fr_stoc=1500.0, fr_net=1000.0),
               dict(mu=mu, mu_h=0.0, fr_ora=15.0, fr_min=45.0, ies_av=.7, ies_hs=1.0), dict(mu=mu, mu_h=0.0, y=1, **Sc.ASPRU, samanta=4)):
        a = Mo.traieste(L, B, 15, 18, umpleri=50000, **kw)
        b = in_python(lambda: Mo.traieste(L, B, 15, 18, umpleri=50000, **kw))
        nume = {k: v for k, v in kw.items() if k not in ("mu", "av", "dst", "vst")}
        assert a["umpleri"] == b["umpleri"] > 50, (nume, a["umpleri"], b["umpleri"])
        for k in EL:
            assert abs(a[k] - b[k]) < 1e-3 * (1 + 1e-3 * abs(b[k])), (nume, k, a[k], b[k])
        assert (a["fil"]["minut"] == b["fil"]["minut"]).all() and np.abs(a["fil"]["p"] / b["fil"]["p"] - 1).max() < 1e-7


def test_iesirea_pe_varste():
    """`dst`: distanța ordinului de ieșire pe piață, parte și vârstă. Aceeași regulă scrisă ca tablou dă aceleași umpleri ca formula; 1e5 = ordinul se retrage."""
    if Mo.C is None:
        return
    L = lume()
    B = Pb.creier_la_intamplare(L, 3)
    vst = np.array([0, 60], "f4")
    dst = np.zeros((2, L.NM // 5, L.M, 2), "f4")
    dst[0] = 4.0
    a, b = Mo.traieste(L, B, 15, 18, umpleri=50000, dst=dst, vst=vst), Mo.traieste(L, B, 15, 18, umpleri=50000)
    iesiri = lambda r: r["fil"][(r["fil"]["inch"] == 1) & (r["fil"]["fel"] != 4)]
    assert set(np.unique(iesiri(a)["w"])) <= {0.0, 4.0} and (iesiri(a)["w"] == 4.0).any() and (iesiri(b)["w"] == 0).all()
    dst[:] = 1e5
    assert len(iesiri(Mo.traieste(L, B, 15, 18, umpleri=50000, dst=dst, vst=vst))) == 0


def test_urmarile():
    """Ce s-ar fi întâmplat la fiecare distanță: un ordin mai departe se umple cel mult la fel de mult, iar partea umplută câștigă cel puțin distanța lui."""
    if Mo.C is None:
        return
    L = lume()
    f = Mo.traieste(L, Pb.creier_la_intamplare(L, 3), 15, 18, umpleri=50000)["fil"]
    f = f[f["inch"] == 0]
    dh = [0, 1, 3, 8]
    U = Mo.urmari(L, f["m"], f["sens"] < 0, f["t"], f["q"] * f["p"], [0, 10, 30, 120], dh)
    ok = np.isfinite(U["df"])
    assert ok.mean() > .8 and (np.diff(U["fr"][ok], axis=1) <= 1e-6).all() and 0 < U["fr"][ok].mean() < 1 and (U["fr"] <= 1 + 1e-6).all()
    k = ok[:, 0] & (U["fr"][:, 0, 2] > 0)
    hs = np.asarray(L.hs)[f["minut"][k] + 1, f["m"][k]]
    assert k.sum() > 5 and np.median(U["cs"][k, 0, 2] / U["fr"][k, 0, 2] - 3 * hs) > -30


def test_fara_parere_totul_e_ca_azi():
    """m = 0 peste tot, sau niciun strat cu date: exact contul de azi, bit cu bit, în condiții obișnuite și aspre."""
    L = lume()
    B = Pb.creier_la_intamplare(L, 3)
    zero, z2 = np.zeros((L.NM, L.M), "f4"), np.zeros((L.NM, L.M, 2), "f4")
    for st in ({}, {**Sc.ASPRU, "samanta": 2}):
        a = Mo.traieste(L, B, 15, 18, umpleri=50000, **st)
        for kw in (dict(mu=zero, mu_e=.5, mu_h=0.0, fr_ora=250.0, fr_net=5000.0), dict(mu=zero, av=z2, mu_e=2.0, mu_h=0.0, mu_x=1.0, ies_av=1.0)):
            b = Mo.traieste(L, B, 15, 18, umpleri=50000, **st, **kw)
            assert a["zile"].tobytes() == b["zile"].tobytes() and a["fil"].tobytes() == b["fil"].tobytes()


def test_asteptarea_si_franele():
    """Cu o părere de partea poziției, ordinul de ieșire se retrage (nicio ieșire în repaus); plafonul de net îl pune la loc; frâna pe ora rea face straturile să tacă."""
    L = lume()
    B = Pb.creier_la_intamplare(L, 3)
    da = np.full((L.NM, L.M, 2), 5.0, "f4")
    ies = lambda r: int(((r["fil"]["inch"] == 1) & (r["fil"]["fel"] != 4)).sum())
    a, b = Mo.traieste(L, B, 15, 18, umpleri=50000), Mo.traieste(L, B, 15, 18, umpleri=50000, av=da, mu_h=0.0)
    assert ies(a) > 50 and ies(b) == 0 and b["stoc_med"] > a["stoc_med"]
    c = Mo.traieste(L, B, 15, 18, umpleri=50000, av=da, mu_h=0.0, fr_stoc=500.0)
    assert 0 < ies(c) and c["stoc_med"] < b["stoc_med"]
    d = Mo.traieste(L, B, 15, 18, umpleri=50000, av=da, mu_h=0.0, fr_ora=1.0, fr_min=1e6)      # după primul dolar pierdut într-o oră, straturile tac până la sfârșit
    assert ies(d) > 0


# ---------- părerea și creierele de pe ecran ----------
def _straturi():
    """Arhiva inventată a SIMȚURILOR (tests/test_straturi_simturi.py), o mulțime cu greutăți la întâmplare și creierul plasei tot la întâmplare."""
    if "s" not in _L:
        import test_straturi_simturi as TS
        from pariuai.creiere import intrari as I, retea as RC
        from pariuai.straturi import retea as R
        from pariuai.straturi.hotarare import plasa
        from pariuai.straturi.simturi import multime
        g, d = np.random.default_rng(7), len(multime.PROPRIU)
        W = R.retea_noua(g, d, (12, 8), 10)
        W[-1] = (g.normal(0, .02, W[-1][0].shape).astype("f4"), W[-1][1])
        (TMP / "modele").mkdir(exist_ok=True)
        R.salveaza(TMP / "modele/iesirea.npz", R.creier("iesirea", "hotarare", {"multime": R.parte(multime.PROPRIU.cod, multime.PROPRIU.grup, np.zeros(d), np.ones(d), [W])}))
        ix = np.arange(I.D)
        m = {"ix": ix, "med": np.zeros(I.D, "f4"), "ab": np.ones(I.D, "f4"), "q_usd": 1000.0, "piete": [p["simbol"] for p in Clipa_piete(TS)], "rata": [RC.retea_noua(g, I.D, [8], 6, np.full(6, -4.0))], "suma": [RC.retea_noua(g, I.D, [8], 6, np.full(6, -1.0))],
             "castig": [RC.retea_noua(g, I.D, [8], 6, np.full(6, .05))]}
        plasa.model_din_fabrica(m, TMP / "modele/plasa.npz")
        _L["s"] = TS, {n: R.incarca(TMP / f"modele/{n}.npz") for n in ("iesirea", "plasa")}
    return _L["s"]


def Clipa_piete(TS):
    return [TS.PIETE[i] for i in TS.ALESE]


def _clipa(TS, t, ordine=True):
    from pariuai.creiere import intrari as I
    c = TS.Clipa(t)
    c.clasa = TS.C.clase(c.piete)
    X = np.random.default_rng(t % 1000).normal(0, .3, (c.M, 2, I.D)).astype("f4")
    X[:, 1, I.IX["ln_S"]], X[:, 1, I.IX["ln_sigma"]] = X[:, 0, I.IX["ln_S"]], X[:, 0, I.IX["ln_sigma"]]
    c.ordine = (X, np.ones(c.M, bool)) if ordine else None
    return c


def test_parerea_pe_viu_ca_in_istoric():
    """Aceeași funcție la istoric și pe viu: aceleași cifre, piață cu piață; suratele vorbesc numai despre monede."""
    from pariuai.straturi.hotarare import parere
    TS, mod = _straturi()
    P, a = mod["iesirea"]["parti"]["multime"], TS.T_B - 2 * 86400
    D = parere.istoric(TS.IST, P, a, a + 86400)
    assert (np.diff(D["t"]) == 300).all() and D["ok"].mean() > .5 and np.abs(D["mu_surate"]).max() > 1 and np.abs(D["mu_multime"]).max() > .1
    loc, comparate = {s: j for j, s in enumerate(D["simbol"])}, 0
    for t in (a + 300 * 7, a + 3600 * 5, a + 3600 * 17 + 900):
        c = _clipa(TS, t)
        o, r = parere.acum(c, P), int(np.flatnonzero(D["t"] == t)[0])
        for i, p in enumerate(c.piete):
            j = loc.get(p["simbol"])
            if j is None or not D["ok"][r, j]:
                assert not o["ok"][i] and o["mu"][i] == 0
                continue
            comparate += 1
            for k in ("mu", "mu_multime", "mu_surate"):
                assert abs(o[k][i] - D[k][r, j]) < 1e-3 * (1 + abs(D[k][r, j])), (t, p["simbol"], k, o[k][i], D[k][r, j])
            assert p["clasa"] == "moneda" or o["mu_surate"][i] == 0
    assert comparate > 30


def test_ceasul():
    """Ceasul de 4 ore: în afara ferestrei rămâne numai mulțimea; în fereastră suratele se adaugă cu panta scrisă; pe viu = în istoric; `pas` arată, nu pune ordine."""
    from pariuai.straturi import ecran
    from pariuai.straturi.hotarare import ceasul, parere
    assert ceasul.fereastra(np.arange(0, 14400, 60)).sum() == 120 and list(ceasul.fereastra([0, 3599, 3600, 10799, 10800, 14399, 14400])) == [True, True, False, False, True, True, True]
    TS, mod = _straturi()
    P, a = mod["iesirea"]["parti"]["multime"], TS.T_B - 2 * 86400
    D, O = ceasul.istoric(TS.IST, P, a, a + 86400), parere.istoric(TS.IST, P, a, a + 86400)
    f = ceasul.fereastra(D["t"])
    assert np.array_equal(D["t"], O["t"]) and np.array_equal(D["simbol"], O["simbol"]) and np.array_equal(D["mu_multime"], O["mu_multime"])
    assert np.array_equal(D["mu"][~f], O["mu_multime"][~f]) and not D["mu_ceas"][~f].any() and np.abs(D["mu_ceas"][f]).max() > 1
    k = f[:, None] & (O["mu_surate"] != 0)                   # același semn ca suratele rețetei, niciodată altă parte
    assert k.any() and np.array_equal(np.sign(D["mu_ceas"][k]), np.sign(O["mu_surate"][k])) and not (D["mu_ceas"][f] != 0)[O["mu_surate"][f] == 0].any()
    loc, n = {s: j for j, s in enumerate(D["simbol"])}, 0
    for t in (a + 3600 * 8 - 1500, a + 3600 * 8 + 900, a + 3600 * 10 + 300):
        c = _clipa(TS, t)
        o, r, q = ceasul.acum(c, P), int(np.flatnonzero(D["t"] == t)[0]), ceasul.pas(mod, {}, {}, c)
        for i, p in enumerate(c.piete):
            j = loc.get(p["simbol"])
            if j is not None and D["ok"][r, j]:
                n += 1
                assert abs(o["mu"][i] - D["mu"][r, j]) < 1e-3 * (1 + abs(D["mu"][r, j])) and abs(o["mu_ceas"][i] - D["mu_ceas"][r, j]) < 1e-3 * (1 + abs(D["mu_ceas"][r, j])), (t, p["simbol"])
        inauntru = bool(ceasul.fereastra(t))
        assert ecran.hotarare(q)["mod"] == "umbra" and bool(q["randuri"]) == inauntru and ("fereastra orei" in q["text"]) == inauntru and q["ok"].any() == inauntru
        assert all(x["fapta"] == "tine" and 0 < x["tine_min"] <= 120 and x["asteptat_pb"] > 0 for x in q["randuri"])
        assert np.allclose(q["m"][:, 2] * o["s60"], np.where(q["ok"][:, 2], o["mu_ceas"], 0), atol=1e-3) and not q["ok"][:, [0, 1, 3, 4]].any()
    assert n > 20 and ceasul.pas({}, {}, {}, c) is None


def _proba_unitatilor():
    """Părerea creierului înghețat (cel care pleacă pe stație) pe arhiva inventată a SIMȚURILOR: (amprenta arhivei, m15, m60 la patru clipe)."""
    import hashlib
    from pariuai.straturi import retea as R
    from pariuai.straturi.hotarare import parere
    TS = _straturi()[0]
    P = R.incarca(RAD / "pariuai/straturi/hotarare/modele/iesirea.npz", valori=None)["parti"]["multime"]      # fișier sigilat înainte de amprenta intrărilor: unitățile le păzește chiar testul acesta
    h = hashlib.sha256(b"".join(np.asarray(x[k], "f8").tobytes() for x, _, _ in TS.BRUT.values() for k in sorted(TS.TIP))).hexdigest()
    q = TS.IST.zi(TS.T_B - 3 * 86400)
    return h, np.stack(parere.multimea(q, P))[:, ::24]


def test_unitatile_intrarilor():
    """Creierul înghețat al mulțimii spune și azi exact ce spunea când a fost făcut. Dacă cineva schimbă unitatea unei intrări fără să îi schimbe numele, el s-ar încărca și ar greși pe tăcute: aici se vede."""
    f = RAD / "tests/straturi_hotarare_unitati.npz"
    h, m = _proba_unitatilor()
    if not f.exists():
        np.savez_compressed(f, h=np.array(h), m=m)
    with np.load(f, allow_pickle=False) as z:
        if str(z["h"]) != h:
            print("    arhiva inventată a SIMȚURILOR s-a schimbat: cifrele de comparat se refac (șterge tests/straturi_hotarare_unitati.npz numai după ce ai verificat unitățile)")
            return
        assert (np.isfinite(z["m"]) == np.isfinite(m)).all() and np.isfinite(m).mean() > .3
        d = float(np.nanmax(np.abs(z["m"] - m)))
        assert d < 1e-5, f"intrările mulțimii nu mai înseamnă același lucru: părerea s-a schimbat cu {d:.4f} abateri"


def test_greutatile_nu_au_vazut_proba():
    """Cu ce se judecă iulie–septembrie nu a văzut lunile acelea; o piață mare primește mai puțin decât una mică, niciodată cu semn schimbat."""
    from pariuai.straturi.hotarare import parere as Pa
    assert "29.06.2026" in Pa.GREUTATI["iulie"]["din"]
    for g in Pa.GREUTATI.values():
        w = Pa.greutate(np.array([1e5, 1e6, 1e7, 1e8, 1e9, 1e12]), g["g240"])
        assert (np.diff(w) <= 0).all() and w[0] > 0 and (w >= 0).all() and abs(w[2] - g["g240"][0]) < 1e-12 and (Pa.greutate(np.array([1e5, 1e9]), g["g60"]) == g["g60"][0]).all()


def test_iesirea():
    """Așteaptă numai când părerea e de partea poziției; altfel ordinul pornește la 3 jumătăți de spread și ajunge la prețul corect în două ore."""
    from pariuai.straturi.hotarare import iesirea as E
    assert E.hotaraste(2.0, 1, 5.0, 0)[0] and E.hotaraste(-2.0, -1, 5.0, 0)[0]
    assert E.hotaraste(2.0, -1, 5.0, 0) == (False, 15.0) and E.hotaraste(0.0, 1, 5.0, 60) == (False, 7.5) and E.hotaraste(0.0, -1, 5.0, 500) == (False, 0.0)


def test_creierele_de_pe_ecran():
    """`pas` pentru ieșire, plasă și săgeată, chemate de trecere ca pe viu: forma din VIU.md, JSON curat, repede; fără date, plasa e exact cea de azi."""
    import json
    from pariuai.creiere import retea as RC
    from pariuai.straturi import ecran, trecere
    from pariuai.straturi.hotarare import iesirea, parere, plasa, sageata
    TS, mod = _straturi()
    c = _clipa(TS, TS.T_B - 86400)
    T = trecere.Trecere(TMP / "modele", c.M, simturi={}, legatura=False)
    assert {x.id for x in T.hotarari} == {"ceasul", "iesirea", "plasa", "sageata"}
    for x in T.hotarari:
        x.incarca(T.d)
    t = time.perf_counter()
    H = {x.id: T._strat3(x, {}, {}, c) for x in T.hotarari}
    ms = 1000 * (time.perf_counter() - t)
    assert all(x.stare == "gandeste" for x in T.hotarari), [(x.id, x.text) for x in T.hotarari]
    assert ms < 1500, ms
    for i, r in H.items():
        e = ecran.hotarare(r)
        json.dumps(e)
        assert e["mod"] == "umbra" and e["text"], (i, e)
    o = parere.acum(c, mod["iesirea"]["parti"]["multime"])
    r = H["iesirea"]
    assert r["m"].shape == r["ls"].shape == r["ok"].shape == (c.M, 5) and not r["ok"][:, [0, 1, 2, 4]].any() and np.allclose(r["m"][:, 3] * o["s240"], np.where(r["ok"][:, 3], o["mu"], 0), atol=1e-3)
    m, (X, ok), mu = plasa.model_creiere(mod["plasa"]), c.ordine, o["mu"]
    k, pret, suma = RC.calculeaza(m, X, [p["simbol"] for p in c.piete])
    a, b = plasa.valoare(m, X), plasa.valoare(m, X, np.zeros(c.M))
    assert (a[0] == k).all() and np.abs(a[1] - pret).max() < 1e-9 and all(np.allclose(x, y, rtol=1e-6, atol=1e-12) for x, y in zip(a, b))
    sus, jos = plasa.valoare(m, X, np.full(c.M, 20.0)), plasa.valoare(m, X, np.full(c.M, -20.0))
    assert (sus[1][:, 0] >= jos[1][:, 0]).all() and (sus[1][:, 1] <= jos[1][:, 1]).all() and np.abs(mu).max() > 0
    w, usd, _ = plasa.ordine(m, X, ok, mu)
    assert usd.sum(0).max() <= plasa.PE_PARTE + 1 and usd.max() <= plasa.Q and np.isfinite(w[usd > 0]).all()
    # fără nimic de la Binance: nicio părere, plasa rămâne cea de azi
    c2 = _clipa(TS, TS.T_B - 86400)
    c2._parere = ((c2.t, "viu"), {**{x: np.zeros(c.M, "f4") for x in ("mu", "mu_multime", "mu_surate", "s240")}, "ok": np.zeros(c.M, bool)})
    r = plasa.pas(mod, {}, {}, c2)
    assert r["randuri"] and not any("fara_usd" in x for x in r["randuri"]) and "0 altfel" in r["text"]
    assert "cea de azi" in iesirea.pas(mod, {}, {}, c2)["text"] and sageata.pas(mod, {}, {}, c2)["randuri"] == []
    # cu pozițiile contului: fiecare primește o hotărâre
    c2.pozitii = [{"piata": 1, "parte": 1, "usd": 500.0, "varsta_min": 30, "jumatate_pb": 6.0}]
    x = iesirea.pas(mod, {}, {}, c2)["randuri"][0]
    assert x["fapta"] == "inchide" and abs(x["ordin_la_pb"] - 13.5) < 1e-9
    assert iesirea.pas({}, {}, {}, c) is None and plasa.pas({}, {}, {}, c) is None


def main():
    t0, n = time.time(), 0
    for k, f in list(globals().items()):
        if k.startswith("test_") and (len(sys.argv) < 2 or any(a in k for a in sys.argv[1:])):
            t = time.time()
            f()
            n += 1
            print(f"ok  {k}  {time.time() - t:.1f} s", flush=True)
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"toate cele {n} teste au trecut, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
