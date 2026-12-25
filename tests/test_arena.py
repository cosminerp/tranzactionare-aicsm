"""Arena (pariuai/arena): motorul (C și Python curat dau același lucru), regulile de umplere, lumea din fișierele brute, scara, învățarea cu frână, creierul trecut în fabrică, noaptea. Fără internet.
Rulare: python tests/test_arena.py (sub un minut)."""
import json
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
from pariuai.arena import noapte as N  # noqa: E402 — întâi ea: pune un singur fir

import numpy as np  # noqa: E402

from pariuai.arena import invatare as In, minte as Mi, motor as Mo, motor_lent as ML, pregatire as Pr, proba as Pb, scara as Sc  # noqa: E402
from pariuai.creiere import intrari as I, retea as R  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="arena_"))
P5 = tuple(f"PF_{x}USD" for x in ("AAA", "BBB", "CCC", "DDD"))
_L = {}


def lume(nz=30):
    if nz not in _L:
        d = TMP / f"lume{nz}"
        pasi = Pb.fisiere(d / "brut", P5, nz=nz, pe_zi=600)
        n = None if not _L else tuple(np.array(_L[next(iter(_L))].fisa[k]) for k in ("med", "ab"))      # aceeași normalizare în toate lumile, ca pe stație
        _L[nz] = Pr.construieste(d / "brut", d / "lume", Pb.T0, nz, pasi, {}, norma=n, noteaza=lambda m: None)
    return _L[nz]


def test_motorul_c_si_python():
    """Biblioteca C (dacă se încarcă aici) = varianta Python, pe o piață inventată, cu tot cu starea contului, umpleri stricate și lichidare. Fără bibliotecă, varianta Python trebuie să meargă singură."""
    ok, text = Pb.verifica_motorul(TMP / "proba")
    assert ok or Mo.C is None, text
    L = Mo.Lume(TMP / "proba/lume") if Mo.C is not None else Pb.lume_mica(TMP / "proba")
    C, Mo.C = Mo.C, None
    try:
        r = Mo.traieste(L, Pb.creier_la_intamplare(L), 1, 3, umpleri=5000)
    finally:
        Mo.C = C
    assert r["umpleri"] > 10


def test_banii_ies_la_socoteala():
    """Din lista umplerilor se reface contul: bani, comision, poziția rămasă închisă la sfârșit; nicio umplere nu e mai mare decât tranzacția și niciun plafon nu e trecut cu mai mult de o tranzacție."""
    L = lume()
    r = Mo.traieste(L, Pb.creier_la_intamplare(L, 3), 15, 20, umpleri=100000, pe_piete=True, minute=True)
    f = r["fil"]
    assert len(f) == r["umpleri"] and len(f) > 100
    u = f["p"] * f["q"]
    com = u * np.where(f["fel"] == 4, 5e-4, 2e-4)
    bani = -(f["sens"] * u).sum() - com.sum() + r["finantare"]
    poz = np.zeros(L.M)
    np.add.at(poz, f["m"], f["sens"] * f["q"])
    fin = 20 * 1440
    cost = np.abs(poz) * np.asarray(L.V[fin]) * (np.asarray(L.hs[fin - 1]) + 1 + 5) * 1e-4
    assert abs(bani + (poz * np.asarray(L.V[fin])).sum() - cost.sum() - r["net"]) < 1e-6 * max(1, u.sum()), (bani, r["net"])
    assert abs(r["zile"].sum() - r["net"]) < 1e-6 and abs(r["piete"].sum() - r["net"]) < 1e-6 and abs(r["eq"][-1] - r["net"]) < 1e-9
    assert r["stoc_max"] <= Mo.BAZA["parte"] + Mo.BAZA["Q"]


def test_umplerile_sunt_cinstite():
    """Intrăm numai când prețul trece STRICT prin ordinul nostru, la cel puțin 7 pb de începutul valului, și niciodată cu mai mult decât s-a tranzacționat."""
    L = lume()
    r = Mo.traieste(L, Pb.creier_la_intamplare(L, 4), 15, 20, umpleri=100000)
    ev = np.asarray(L.ev)
    ch = {}
    for e in ev:
        ch.setdefault((int(e["m"]), int(e["t"])), []).append(e)
    for x in r["fil"][::7]:
        if x["fel"] == 4 or x["inch"]:
            continue
        s, ip = 0 if x["sens"] > 0 else 1, round(float(x["p"] / L.tick[x["m"]]))
        c = [e for e in ch[(int(x["m"]), int(x["t"]))] if (e["fl"] & 1) == s and x["q"] <= e["q"] + 1e-3 and ((ip > e["pr"] if s == 0 else ip < e["pr"]) or (e["fl"] & 2 and (ip >= e["pr"] if s == 0 else ip <= e["pr"])))]
        assert c, x
        e = c[0]
        assert (e["ep0"] - ip if s == 0 else ip - e["ep0"]) >= e["ep0"] * 7e-4 - 1.01, (x, e)


def test_lichidarea_si_plafonul():
    L = lume()
    c = Pb.creier_la_intamplare(L, 0)
    r = Mo.traieste(L, c, 15, 25, capital=40.0, mm=.05)
    assert r["lichidat_la"] >= 0 and r["zile"][int(r["lichidat_la"]) // 1440 - 15 + 1:].sum() == 0
    a, b = Mo.traieste(L, c, 15, 25), Mo.traieste(L, c, 15, 25, parte=500.0)
    assert b["ordine_med"] < a["ordine_med"] and b["stoc_max"] <= 500 + Mo.BAZA["Q"]
    assert Mo.traieste(L, c, 15, 25, rateaza=.5, samanta=1)["umpleri"] < a["umpleri"]


def test_ordinea_si_viitorul():
    """Ce hotărăște creierul în ziua 16 nu se schimbă dacă zilele de după ar fi altele; intrările unui minut vin numai din minutele dinainte."""
    L, c = lume(), Pb.creier_la_intamplare(lume(), 2)
    a, b = Mo.traieste(L, c, 15, 18, umpleri=50000)["fil"], Mo.traieste(L, c, 15, 25, umpleri=50000)["fil"]
    n = int((a["minut"] < 17 * 1440).sum())
    assert n > 20 and np.array_equal(a[:n], b[:n])


def test_luna_inchisa():
    """Luna de probă a fabricii nu intră nici în întregime, nici pe jumătate."""
    for T0, nz in ((1790812800, 54), (1795392000, 1), (1798070400 - 86400, 3)):
        try:
            Pr.verifica_zile(T0, nz)
        except ValueError:
            continue
        raise AssertionError((T0, nz))
    Pr.verifica_zile(1790812800, 53)
    Pr.verifica_zile(1790812800, 90, luna_deschisa=True)     # numai după ce o deschide fabrica
    Pr.verifica_zile(1798070400, 5)


def test_multe_piete():
    """O lume cu 141 de piețe (aceleași trei, de 47 de ori): fiecare copie trăiește exact ca în lumea mică. O lume mai mare decât poate ține motorul e refuzată, nu citită pe jumătate."""
    d, n = TMP / "multe", 47
    if not (TMP / "mica").exists():
        Pb.lume_mica(TMP / "mica")
    L = Mo.Lume(next((TMP / "mica").rglob("fisa.json")).parent)
    d.mkdir(exist_ok=True)
    ro, M = np.asarray(L.ro), L.M
    r = np.concatenate([np.tile(np.arange(a, b), n) for a, b in zip(ro[:-1], ro[1:])])
    k = np.concatenate([np.repeat(np.arange(n), b - a) for a, b in zip(ro[:-1], ro[1:])])
    for x in ("F", "V", "hs", "on", "rata", "adv"):
        np.save(d / f"{x}.npy", np.tile(np.asarray(getattr(L, x)), (1, n)))
    ev = np.repeat(np.asarray(L.ev), n)
    ev["m"] += (M * np.tile(np.arange(n), len(L.ev))).astype("i2")
    for x, v in (("tick", np.tile(L.tick, n)), ("ev", ev), ("gs", np.asarray(L.gs) * n), ("ia", np.asarray(L.ia)), ("ro", ro * n), ("rm", (np.asarray(L.rm)[r] + M * k).astype("i2")), ("X", np.asarray(L.X)[r]), ("lat", np.asarray(L.lat)[r])):
        np.save(d / f"{x}.npy", v)
    (d / "fisa.json").write_text(json.dumps({**L.fisa, "piete": [f"{p}{j}" for j in range(n) for p in L.piete], "M": M * n}), encoding="utf-8")
    B, kw = Mo.Lume(d), dict(pe_piete=True, parte=1e12, capital=1e9, cap=3000.0)
    h = Pr._fix(L, 1)
    a, b = Mo.traieste(L, None, 0, L.NZ, dat=h, **kw), Mo.traieste(B, None, 0, L.NZ, dat=h[r], **kw)
    assert a["umpleri"] > 10 and b["umpleri"] == n * a["umpleri"]
    assert np.array_equal(b["piete"], np.tile(a["piete"], (n, 1)))
    (d / "fisa.json").write_text(json.dumps({**L.fisa, "M": Mo.M_MAX + 1}), encoding="utf-8")
    try:
        Mo.Lume(d)
    except ValueError:
        return
    raise AssertionError("o lume prea mare trebuia refuzată")


def test_marcajul_de_acum_o_secunda():
    t, ef, em = np.array([0, 500, 1500, 1600, 4000]), np.array([0, 1, 0, 2, 1]), np.array([10., 11., 12., 12., 20.])
    f = Pr.marcaj_vechi(t, ef, em)
    assert np.isnan(f[0]) and np.isnan(f[1]) and abs(f[2] - 11.0) < 1e-12 and f[3] == 12.0 and abs(f[4] - (12 + 8 * 1500 / 2500)) < 1e-12, f


def test_scara():
    """Fără destule zile sau fără câștig, treapta de sus e goală; Bătrânul urcă numai dacă îl bate pe martor; un creier numai dacă îl bate și pe Bătrânul, cu pragul care crește cu numărul lor."""
    g = np.random.default_rng(0)
    z = lambda m, s, n=40: {str(d): float(v) for d, v in enumerate(m + s * (np.arange(n) % 2 * 2 - 1.0))}
    J = lambda b, c, **k: [{"id": "martorul", "nume": "M", "fel": "martor", "zile": z(0, 0)}, {"id": "batranul", "nume": "B", "fel": "regula", "zile": b}, {"id": "g1", "nume": "G", "fel": "creier", "zile": c, **k}]
    assert Sc.urca(J(z(-1, 5), z(-2, 5)))["sus"] is None and "goală" in Sc.urca(J(z(-1, 5), z(-2, 5)))["de_ce"]
    assert Sc.urca(J(z(5, 5, 10), z(9, 5, 10)))["sus"] is None                      # 10 zile nu ajung, oricât de bine arată
    assert Sc.urca(J(z(5, 5), z(5.1, 9)))["sus"] == "batranul"
    assert Sc.urca(J(z(5, 5), z(9, 4)))["sus"] == "g1"
    assert Sc.urca(J(z(5, 5), z(9, 4), lichidari=1))["sus"] == "batranul"
    zg = {str(d): float(v) for d, v in enumerate(5 + 2.2 + g.normal(0, 6, 40))}
    r = Sc.urca(J(z(5, 0), zg))
    t = r["trepte"][0 if r["trepte"][0]["id"] == "g1" else 1]["t_batran"]
    assert (r["sus"] == "g1") == (t >= 2) and Sc.prag(20) > 3 > Sc.prag(2) > Sc.prag(1) - 1e-9 == 2.0 - 1e-9
    v = [(Pb.T0 + 10 * 86400, Pb.T0 + 20 * 86400)]
    assert Sc.zile_nevazute(Pb.T0, 30, v) == list(range(9)) + list(range(21, 30))


def test_frana():
    """Un parametru care chiar ajută se mută în direcția bună; din zgomot curat nu se învață aproape nimic; nimeni nu sare mai departe decât s-a uitat."""
    g, n, N = np.random.default_rng(1), 12, 60
    pas, grup = np.full(n, .2), np.zeros(n, int)

    def date(b, zg):
        z = g.normal(0, zg, (N, n))
        F0 = g.normal(20, 30, N)
        k = 8.0
        return F0, F0[:, None] + (b + z) - k / 2, F0[:, None] - (b + z) - k / 2
    b = np.zeros(n)
    b[0], b[1] = 5.0, -5.0
    d, fr, pr = In.pas_cu_frana(*date(b, 6.0), pas, grup)
    assert fr is not None and d[0] > .02 and d[1] < -.02 and np.abs(d).max() <= .2 + 1e-12 and pr > 0
    s = [np.abs(In.pas_cu_frana(*date(np.zeros(n), 20.0), pas, grup)[0]).sum() for _ in range(20)]
    assert np.median(s) < .15 * n * .2, s


def test_evolutia():
    """Populația găsește vârful unui deal simplu, iar frâna o ține aproape de naștere."""
    v = np.array([.3, -.2, .1, 0, 0])
    f = lambda x, i: -((x - v) ** 2).sum() * 100
    assert np.abs(In.evolueaza(f, np.zeros(5), 40, copii=16, sigma=.1) - v).max() < .03
    assert np.abs(In.evolueaza(f, np.zeros(5), 40, copii=16, sigma=.1, frana=np.full(5, 1e4))).max() < .02


def test_trecerea_in_fabrica():
    """Creierul scris pentru fabrică hotărăște la fel ca în Arenă, din aceleași intrări; se scrie și se citește fără pierderi."""
    L = lume()
    with np.load(L.dosar / "randuri.npz", allow_pickle=False) as z:
        T = {k: z[k] for k in ("X", "usd", "gre", "minut", "piata")}
    med, ab = np.array(L.fisa["med"], "f4"), np.array(L.fisa["ab"], "f4")
    M = Mi.invata_simturi(T, {**Mi.GENE, "treceri": 3, "seminte": 2}, samanta=1, norma=(med, ab))
    F, g = Mi.Forma(), np.random.default_rng(2)
    t = np.r_[g.normal(0, .1, 11), g.normal(0, .05, F.n - 11)]
    t[Mi.GLOBALE.index("a0")] = .5
    f = TMP / "g.npz"
    R.salveaza(f, Mi.spre_fabrica(F, t, M), id="g1")
    m = R.incarca(f)
    X = T["X"][:4000].astype("f4")
    k, pret, suma = R.calculeaza(m, X, T["piata"][:4000])
    W, B, sr, su, _ = F.greutati(t, med, ab)
    x = np.clip((X - med) / ab, -5, 5)                       # ce vede Arena, fără rotunjirea la întregi mici
    e = (x[:, F.ix] @ W[:len(F.ix)] + B)[:, 8:14] * 100
    ra, u = [sum(R._treci(w, x[:, M["ix"]]) for w in M[c]) / len(M[c]) for c in ("rata", "suma")]
    v = 1000 * np.exp(np.clip(ra * sr, -20, 1.5)) * e * 1e-4
    k2 = np.where(v.max(1) > 0, v.argmax(1), -1)
    assert (k == k2).mean() > .995, (k == k2).mean()
    q = (k >= 0) & (k == k2)
    assert q.sum() > 300 and np.median(np.abs(suma[q] / (1000 * np.exp(np.clip(u * su + B[16], -6, 1))[q, k[q]]) - 1)) < 1e-4
    X0 = X[:500].copy()                                      # nicio umplere în ultimele 14 zile: scorul e 0, câștigul e 0, deci un nou-născut nu pune nimic, oricum s-ar rotunji
    X0[:, np.r_[Mi.IX14, Mi.IX3, Mi.IX1]] = 0
    N0 = Mi.spre_fabrica(F, np.zeros(F.n), M)
    assert (R.calculeaza(N0, X0, T["piata"][:500])[0] == -1).all() and (R.calculeaza(N0, X, T["piata"][:4000])[0] >= 0).any()
    z = np.clip((X0[:, N0["ix"]].astype("f8") - N0["med"]) / N0["ab"], -5, 5)
    (w1, _), (w2, b2) = N0["castig"][0]
    assert (np.tanh(z @ w1.astype("f8")) @ w2 + b2 < 0).all()       # la fel când socotește pagina, cu alte rotunjiri
    Mi.scrie_creier(TMP / "c.npz", F, t, M, id="g1", vazut=[[1, 2]])
    F2, t2, M2, fi = Mi.citeste_creier(TMP / "c.npz")
    assert np.array_equal(t, t2) and F2.nume == F.nume and fi["vazut"] == [[1, 2]] and np.array_equal(Mi.simte(L, M, [(15, 16)]), Mi.simte(L, M2, [(15, 16)]))


class Ceas:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        self.t += .01
        return self.t

    def dormi(self, s):
        self.t += s


def test_cand_are_voie():
    c = Ceas(N.PV0 + 3600)
    v = N.Voie(c.t + 40000, TMP / "OPRESTE", TMP / "sup.json", ceas=c, dormi=c.dormi)
    v()
    assert c.t < N.PV0 + 3601
    c.t = N.PV0 + N.PV_CICLU - 100                           # cu 100 de secunde înainte de decizie: tace până la 15 minute după
    v()
    assert N.PV0 + N.PV_CICLU + 900 < c.t < N.PV0 + N.PV_CICLU + 930
    c.t = N.PV0 + 2 * N.PV_CICLU - 300                       # un pas de cinci minute nu mai încape
    v(300)
    assert c.t > N.PV0 + 2 * N.PV_CICLU + 900
    (TMP / "sup.json").write_text(json.dumps({"evenimente": [{"ts": c.t, "msg": "Cod nou detectat (abc). Rulez toate testele"}]}), encoding="utf-8")
    a = c.t
    v.dormi = lambda s: (c.dormi(s), (TMP / "sup.json").write_text(json.dumps({"evenimente": [{"ts": c.t, "msg": "Actualizare instalată"}]}), encoding="utf-8") if c.t > a + 600 else None)
    v._t = -1e9
    v()
    assert a + 600 < c.t < a + 700, c.t - a
    (TMP / "OPRESTE").write_text("")
    try:
        v()
        raise AssertionError("trebuia să se oprească")
    except N.Gata:
        pass


def test_orele_noptii():
    """Pornită ziua, așteaptă ora 22:30; pornită noaptea, lucrează până dimineața; trece bine și peste miezul nopții."""
    la = lambda z, h, m: time.mktime((2026, 12, z, h, m, 0, 0, 0, -1))
    assert N.noaptea_asta(la(26, 15, 0)) == (la(26, 22, 30), la(27, 7, 0))
    assert N.noaptea_asta(la(26, 23, 10)) == (la(26, 23, 10), la(27, 7, 0))
    assert N.noaptea_asta(la(27, 2, 0)) == (la(27, 2, 0), la(27, 7, 0))
    assert N.noaptea_asta(la(27, 7, 0)) == (la(27, 22, 30), la(28, 7, 0))
    c = Ceas(la(26, 15, 0))
    v = N.Voie(la(27, 7, 0), None, None, ceas=c, dormi=c.dormi, de_la=la(26, 22, 30))
    v()
    assert c.t >= la(26, 22, 30)


def test_noaptea():
    """Două nopți pe o piață inventată: rețetele dau examen, cel mai bun creier se îngheață și ajunge la ușa fabricii numai cu nota pe plus, a doua noapte continuă; pe zile noi urcă scara."""
    L, d = lume(), TMP / "noapte"
    try:                                                     # o lume cu altă normalizare nu se amestecă
        Mi.verifica_norma(L, {"norma": (np.zeros(I.D), np.ones(I.D))})
        raise AssertionError("trebuia refuzată")
    except ValueError:
        pass
    c = Ceas(N.PV0 + 3600)
    for noapte in (1, 2):
        v = N.Voie(c.t + 9000, d / "OPRESTE", None, ceas=c, dormi=c.dormi)
        A = N.Noapte(d / "date", d / "lucru", v, noteaza=lambda m: None, creiere=d / "creiere", samanta=noapte)
        nou = [(lume(24), "nou")] if noapte == 2 else []     # aceeași piață, alte zile? nu: lumea de 24 de zile are aceleași date calendaristice, deci creierul le-a văzut și nu are voie să fie judecat pe ele
        A.ruleaza([(L, "vechi"), *nou], max_retete=2)
    s = json.loads((d / "date/stare.json").read_text("utf-8"))
    assert s["stare"] == "gata" and s["noaptea"]["nascute"] >= 1 and len(s["retete"]) >= 2 and s["zile_traite"] > 300, s
    assert s["scara"]["sus"] is None and "goală" in s["scara"]["de_ce"]
    J = json.loads((d / "date/arena.json").read_text("utf-8"))["jucatori"]
    assert J and all((d / "date/jucatori" / f"{i}.npz").exists() for i in J)
    for i, j in J.items():
        assert (d / "creiere/din_arena" / f"{i}.json").exists() == (j["examen"]["nota"] > 0)
    # pe zile de după, scara îl judecă
    M = json.loads((d / "date/arena.json").read_text("utf-8"))
    L2 = lume(24)
    L2.T0 = L2.fisa["T0"] = Pb.T0 + 60 * 86400
    A = N.Noapte(d / "date", d / "lucru", N.Voie(c.t + 9000, None, None, ceas=c, dormi=c.dormi), noteaza=lambda m: None)
    A.urca_pe_scara([L2])
    r = {x["id"]: x for x in A.S["scara"]["trepte"]}
    assert r[next(iter(M["jucatori"]))]["zile"] == 24 - N.ZI0 == r["batranul"]["zile"] == r["martorul"]["zile"] and r["martorul"]["usd_zi"] == 0


def test_usa_fabricii():
    """Un creier crescut în Arenă dă examenul fabricii numai pe zile pe care nu le-a văzut; trece sau e respins, o singură dată; un model schimbat după semnare e refuzat; nu face copii în fabrică."""
    sys.path.insert(0, str(RAD / "tests"))
    import hashlib

    import test_creiere as tc
    from pariuai.creiere import fabrica as Fb
    d, t = tc._dosar_fabrica("arena")
    tc._comenzi(d, pornit=True, putere="mica", vii_max=6)
    ceas = [t]
    f = Fb.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=2)
    f.pas()
    T = f.hrana.felie(0, 1 << 62)
    M = Mi.invata_simturi(T, {**Mi.GENE, "treceri": 3, "seminte": 1}, samanta=1, norma=(T["X"].astype("f8").mean(0), np.maximum(T["X"].astype("f8").std(0), 1e-3)))
    F = Mi.Forma(("val_n5",))                                # pe piața făcută de mână, lățimea 2 câștigă când „val_n5” e mare, iar lățimea 1 pierde mereu: creierul bun știe asta, cel rău e pe dos
    p = np.zeros(F.n)
    p[Mi.GLOBALE.index("a1")], p[F.nume.index("b_val_n5")] = 3.0, 2.0
    u = d / "creiere/din_arena"
    u.mkdir()
    zi = f.ferestre()[0]

    def lasa(n, sens, vazut, strica=False):
        q = p.copy()
        q[F.nume.index("b_val_n5")] *= sens
        R.salveaza(u / f"{n}.npz", Mi.spre_fabrica(F, q, M), id=n)
        (u / f"{n}.json").write_text(json.dumps({"id": n, "nume": "Gladiatorul " + n[1:], "model": f"{n}.npz", "sha256": "0" * 64 if strica else hashlib.sha256((u / f"{n}.npz").read_bytes()).hexdigest(), "vazut": vazut, "grupuri": ["ora"], "straturi": [24]}), encoding="utf-8")
    bun, rau = [[0, (zi[0] - 1) * 86400]], [[0, (zi[2]) * 86400]]
    lasa("g1", 1, bun)
    lasa("g2", 1, rau)                                       # a văzut zile de examen: așteaptă
    lasa("g3", -1, bun)
    lasa("g4", 1, bun, strica=True)
    for _ in range(12):
        ceas[0] += 120
        f.pas()
    assert set(f.sositi) == {"din_arena/g1", "din_arena/g3", "din_arena/g4"}, (f.sositi, f.ev)
    x = f.B["arena-g1"]
    assert x["cerut_de"] == "arena" and x["examen"]["zile"] == 7 and x["examen"]["trecut"] and x["stare"] == "viu", x
    assert f.B["arena-g3"]["stare"] == "respins" and "arena-g4" not in f.B and any("nu se poate folosi" in e["text"] for e in f.ev)
    v = json.loads((d / "creiere/vii.json").read_text("utf-8"))
    q = next(k for k in v["vii"] if k["id"] == "arena-g1")
    assert hashlib.sha256((d / "creiere" / q["model"]).read_bytes()).hexdigest() == q["sha256"] and all(f.parintele() != "arena-g1" for _ in range(30))
    assert R.calculeaza(R.incarca(d / "creiere" / q["model"]), np.zeros((68, 2, I.D), "f4"))[0].shape == (68, 2)
    g = Fb.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=2)      # după repornire nu îl mai examinează o dată
    assert set(g.sositi) == {"din_arena/g1", "din_arena/g3", "din_arena/g4"}
    shutil.rmtree(tc.TMP, ignore_errors=True)


def test_ziua_de_prabusire():
    """O lume de două zile, din două dosare: prețul cade cu 45% într-o oră. Nu are trecut, deci plasa e întinsă peste tot; scara vede cât pierde fiecare și cine e lichidat."""
    d = TMP / "cadere"
    a, b = Pb.fisiere(d / "z1", P5, nz=1, pe_zi=1500, samanta=8), Pb.fisiere(d / "z2", P5, nz=1, pe_zi=1500, samanta=9, T=Pb.T0 + 86400, cadere=.45)
    n = tuple(np.array(lume().fisa[k]) for k in ("med", "ab"))
    tr = np.full(18, .2)
    L = Pr.construieste([d / "z1", d / "z2"], d / "lume", Pb.T0, 2, a, {}, norma=n, invata=False, trecut_fix=tr, noteaza=lambda m: None)
    z = np.load(L.dosar / "batran.npz")
    assert a == b and L.NZ == 2 and (z["A"] == 2).all() and sorted(z["loc"][:, 0]) == list(range(L.M)) and np.allclose(np.load(L.dosar / "trecut.npy"), .2)
    x, ora, _u, lich = Sc.traieste_pe(L, Pr.batran_dat(L, z["A"], z["loc"]), [0, 1])
    assert x[1] < -100 and lich == 0, x                      # doare, dar contul de 10.000 rămâne în viață
    m = Mo.traieste(L, None, 0, 2, dat=Pr.batran_dat(L, z["A"], z["loc"]), samanta=1, **Sc.ASPRU)["minim"]
    assert m < x[1] / 2 and Sc.traieste_pe(L, Pr.batran_dat(L, z["A"], z["loc"]), [0, 1], capital=-m * .8)[3] >= 1, m      # unul mai mic decât pierderea din vârf e lichidat


def test_zilele_noi():
    """Descărcătorul e chemat o singură dată pentru fiecare zi încheiată care lipsește; lumea zilelor noi se face din dosarele lor, crește și le înlocuiește pe cele mai scurte."""
    d = TMP / "viu"
    P, C = d / "date_piata", d / "lucru"
    P.mkdir(parents=True)
    f = d / "date_m_fals.py"
    f.write_text("import sys, json, pathlib\nn, a, b, l = sys.argv[1:5]\np = pathlib.Path(__file__).parent / 'date_piata'\nopen(p / 'cereri.txt', 'a').write(' '.join(sys.argv[1:]) + chr(10))\n"
                 "json.dump({'GATA': 'da'}, open(p / f'stare_m_{n}.json', 'w'))\n", encoding="utf-8")
    c = Ceas(N.VIU0 + 16 * 86400 + 50000)
    v = N.Voie(c.t + 10 ** 7, None, None, ceas=c, dormi=c.dormi)
    assert N.descarca_zilele(P, v, lambda m: None, script=f) == 16 and N.descarca_zilele(P, v, lambda m: None, script=f) == 0
    q = (P / "cereri.txt").read_text().split("\n")
    assert q[0] == "arena_2026-12-24 2026-12-24 2026-12-25 toate" and q[15].startswith("arena_2027-01-08") and len(q) == 17
    n = tuple(np.array(lume().fisa[k]) for k in ("med", "ab"))
    for i in range(16):
        pasi = Pb.fisiere(P / f"arena_{N.zi_text(N.VIU0 + i * 86400)}", P5[:3], nz=1, pe_zi=500, samanta=i, T=N.VIU0 + i * 86400)
    (C / "lumi/viu_9").mkdir(parents=True)
    L, rol = N.lumea_vie(P, C, pasi, {}, n, v, lambda m: None)
    assert L.NZ == 16 and rol == "nou" and L.fisa["T0"] == N.VIU0 and not (C / "lumi/viu_9").exists() and Sc.zile_nevazute(L.T0, L.NZ, [[N.VIU0 - 86400, N.VIU0]])[0] == 1
    (P / f"stare_m_arena_{N.zi_text(N.VIU0 + 10 * 86400)}.json").unlink()
    assert N.lumea_vie(P, C, pasi, {}, n, v, lambda m: None) is None


def test_copiii():
    g = np.random.default_rng(3)
    a, b = N.gene_noi(g), N.gene_noi(g)
    for _ in range(200):
        c = N.copil(g, a, b if g.random() < .5 else None)
        assert set(c) == set(a) and set(c["simturi"]) == set(a["simturi"]) and len(c["simturi"]["grupuri"]) >= 2 and all(c["simturi"][k] in v for k, v in N.GENE_S.items()) and all(c[k] in v for k, v in N.GENE_J.items())
        a = c


def main():
    t0 = time.time()
    alese = sys.argv[1:]
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f) and (not alese or n[5:] in alese):
            t = time.time()
            f()
            print(f"{n}: bun ({time.time() - t:.1f} s)", flush=True)
    _L.clear()
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"toate bune, {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
