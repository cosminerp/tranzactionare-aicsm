"""Straturile, învățatul și examenul, pe o lume făcută de noi: cozi groase, volatilitate schimbătoare, factor comun. Mașina trebuie să găsească un semnal plantat, să dea zero pe zgomot și să prindă
o scurgere din viitor. Fără internet, vreo două minute. (Dovada mare, cu aceeași lume: două milioane de
rânduri × 40 de intrări, corelație plantată 0,02; a prins 98,7% din semnal, iar pe 181 de zile nevăzute corelația a fost 0,0158, t 6,1.)"""
import json
import sys
import tempfile
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai.straturi import comun as C, examen as E, invatare as L, retea as R  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="straturi_"))
PAS = 300                                                    # lumea merge din 5 în 5 minute


def _ar(g, n, m, viata, tip="f4"):
    """Procese care uită jumătate în `viata` pași, cu abaterea 1: [n, m]."""
    a = 0.5 ** (1 / viata)
    x = g.standard_normal((n, m), tip) * np.sqrt(1 - a * a).astype(tip)
    x[0] = g.standard_normal(m)
    for i in range(1, n):
        x[i] += a * x[i - 1]
    return x


def lume(zile=165, piete=20, cor=0.05, de_la="2026-02-10", zar=0, intrari=20, viata=(12, 288), neliniar=False, cor_factor=0.0, cu_factor=False, comun=False):
    """O piață inventată. Mișcarea fiecărui pas = beta · factor + partea proprie; amândouă cu volatilitate care se schimbă și cozi Student(4). În partea proprie e plantată o împingere mică, proporțională
    cu un semnal care se vede în intrări: `cor` = corelația ei cu mișcarea proprie la 60 de minute. viata = (cât trăiește semnalul, cât trăiesc celelalte intrări), în pași de 5 minute.
    comun = și capcanele pieței adevărate: o zguduitură comună rămasă în partea proprie, o alunecare a fiecărei piețe, intrări care sunt aceleași la toate piețele (ora, ziua, ceva lent).
    → {T: țintele pe grila de 15 minute, X: intrările, nume, grup, clasa, semnal, Xf…}."""
    g = np.random.default_rng(zar)
    n, inainte = zile * 288, 288 * 3
    N = n + inainte + 289
    lv = 0.45 * _ar(g, N, piete, 288) + 0.35 * _ar(g, N, 1, 288 * 4)
    ceas = np.arange(N) % 288 / 288 * 2 * np.pi
    lv += 0.25 * np.sin(ceas)[:, None].astype("f4")
    sig = 0.0012 * np.exp(lv) * np.exp(g.normal(0, .3, piete)).astype("f4")
    sf5 = 0.0010 * np.exp(0.45 * _ar(g, N, 1, 288 * 2) + 0.25 * np.sin(ceas)[:, None].astype("f4"))
    sem = _ar(g, N, piete, viata[0])
    alt = _ar(g, N, piete, viata[0]) if neliniar else None
    brut = sem if not neliniar else sem * alt
    # corelația la 60 de minute: 12 pași la rând, împingerea scade odată cu semnalul
    r = 0.5 ** (1 / viata[0]) ** (2 if neliniar else 1)
    ad = sum(r ** k for k in range(12))
    k5 = cor * np.sqrt(12) / ad
    e = (g.standard_t(4, (N, piete)) / np.sqrt(2)).astype("f4")
    ef = (g.standard_t(4, (N, 1)) / np.sqrt(2)).astype("f4")
    sem_f = _ar(g, N, 1, 288)
    fac = sf5 * (ef + cor_factor * np.sqrt(12) / 12 * sem_f)
    pr = sig * (e + k5 * brut)
    if comun:
        pr = pr + sig * (0.5 * (g.standard_t(4, (N, 1)) / np.sqrt(2)).astype("f4") + g.normal(0.004, 0.004, piete).astype("f4"))
    be = g.uniform(.6, 1.4, piete).astype("f4")
    ret = be * fac + pr                                      # mișcarea pasului (i, i+1]
    cs = lambda x: np.concatenate([np.zeros((1, x.shape[1])), np.cumsum(x.astype("f8"), 0)])
    P, Pf, V, Vf = cs(ret), cs(fac), cs(ret ** 2), cs(fac ** 2)
    i = np.arange(inainte, inainte + n, 3)                   # la i se știu pașii dinainte
    vol = np.sqrt((V[i] - V[i - 288]) / 288)                 # abaterea pe pas, din ultima zi
    volf = np.sqrt((Vf[i] - Vf[i - 288]) / 288)
    vh = np.sqrt((V[i] - V[i - 24]) / 24)
    hp = np.array(C.ORIZONTURI) // 5
    t0 = C.t_utc(de_la)
    K = len(i)
    f3 = lambda x: np.stack(x, -1).reshape(K * piete, -1).astype("f4")
    T = {"t": np.repeat(t0 + np.arange(K) * 900, piete), "piata": np.tile(np.arange(piete), K), "r0": f3([P[i + h] - P[i] for h in hp]), "r1": f3([P[i + 1 + h] - P[i + 1] for h in hp]),
         "s": f3([vol * np.sqrt(h) for h in hp]), "f": f3([np.repeat(Pf[i + h] - Pf[i], piete, 1) for h in hp]), "sf": f3([np.repeat(volf * np.sqrt(h), piete, 1) for h in hp]),
         "beta": np.repeat(np.tile(be, K)[:, None], C.H, 1).astype("f4"), "e1": np.zeros(K * piete, "f4")}
    zg = [_ar(g, N, piete, viata[1] if j % 2 else 24)[i] for j in range(intrari - 4 - (1 if neliniar else 0))]
    col = [sem[i]] + ([alt[i]] if neliniar else []) + [np.log(vh / vol), np.log(vol) + 6.5, (P[i] - P[i - 12]) / (vol * np.sqrt(12))] + zg
    X = f3(col)
    if comun:
        ora, lent = (t0 + i * 300) % 86400 / 86400 * 2 * np.pi, _ar(g, K, 1, 96 * 5)[:, 0]
        col[-6:] = [np.repeat(x[:, None], piete, 1).astype("f4") for x in (np.sin(ora), np.cos(ora), ((t0 + i * 300) // 86400 + 3) % 7 >= 5, lent)] + [np.tile((np.arange(piete) % 3 == q).astype("f4"), (K, 1)) for q in (0, 1)]
    nume = ["semnal"] + (["semnal2"] if neliniar else []) + ["vol_scurta", "vol_lunga", "misc60"] + [f"zgomot{j}" for j in range(len(zg))]
    o = {"T": T, "X": X, "nume": nume, "grup": ["grafic" if "zgomot" not in x else "alte" for x in nume], "clasa": np.zeros(piete, int), "semnal": brut[i].reshape(-1), "lv": np.log(sig[i] / vol).reshape(-1),
         "lv_tot": (0.5 * np.log(sig[i] ** 2 + (be * sf5[i]) ** 2) - np.log(vol)).reshape(-1)}
    if cu_factor:
        tf = t0 + np.arange(K) * 900
        o["factor"] = {"t": tf, "clasa": np.zeros(K, int), "X": np.concatenate([sem_f[i], _ar(g, K, 7, 96)], 1).astype("f4"), "nume": ["semnal_f"] + [f"z{j}" for j in range(7)], "grup": ["piata"] * 8}
    return o


def ca_int16(X):
    """Forma mică: int16 cu scară, −32768 = lipsă."""
    sc = np.nanmax(np.abs(X), 0) / 32000
    q = np.rint(X / sc)
    return np.where(np.isfinite(q), q, -32768).astype("i2"), sc.astype("f4")


MICA = {"straturi": [16, 8], "straturi_ls": [8, 6], "seminte": 2, "treceri": 3}


def _simt(W, **kw):
    d = TMP / f"t{abs(hash(str(sorted((k, str(v)) for k, v in kw.items())))) % 10 ** 8}"
    C.scrie_tinte(d / "tinte", **W["T"])
    q, sc = ca_int16(W["X"])
    pr = {"t": W["T"]["t"], "piata": W["T"]["piata"], "X": q, "scara": sc, "nume": W["nume"], "grup": W["grup"]}
    return d, pr, L.simt("grafic", pr, d / "tinte", W["clasa"], factor=W.get("factor"), dosar_iesiri=d / "iesiri", model=d / "grafic.npz", gene=MICA, prima=C.t_utc("2026-05-01"), refa=2,
                         spune=None, **kw)


def test_gaseste_semnalul_plantat():
    """Corelație 0,05 la 60 de minute, într-o parte proprie cu cozi groase: găsit, bine măsurat, scris pe disc, și pe perioada de alegere, judecată de modelul înghețat la 30.06."""
    W = lume(cor=0.05, zar=1)
    d, pr, r = _simt(W)
    for p in ("invatat", "alegere"):
        x = r["examen"][p]["orizonturi"]["60"]
        print(f"plantat 0,05: {p}: corelația {x['cor']:.4f} (t {x['t_cor']:.1f}), amestecat {x['control']['cor']:.4f}")
    a = r["examen"]["alegere"]
    print(E.raport(a, "alegere"))
    assert a["trece"] and a["orizonturi"]["60"]["t_cor"] > 3 and a["orizonturi"]["60"]["cor"] > 0.02 and a["orizonturi"]["60"]["scor"] > 0 and not a["suspect"]
    x = r["examen"]["invatat"]["orizonturi"]["60"]
    assert abs(x["panta"] - 1) < 3 * x["panta_eroare"] + 0.2 and x["panta"] > 0.4      # „1” spus înseamnă cam 1, pe zile nevăzute
    # cât din semnal a prins: corelația mediei cu semnalul adevărat
    O = C.citeste_iesiri(d / "iesiri", "grafic")
    k = C.aliniaza(O["t"], O["piata"], W["T"]["t"], W["T"]["piata"])
    prins = np.corrcoef(O["m"][:, 2], W["semnal"][k])[0, 1]
    abat = np.corrcoef(O["ls"][:, 0], W["lv_tot"][k])[0, 1]
    print(f"din semnalul adevărat a prins {prins:.2f}; abaterea spusă față de cea adevărată: {abat:.2f}")
    assert prins > 0.7 and abat > 0.2 and O["t"].min() == C.t_utc("2026-05-01") and (O["invatat_pana"] <= C.T_ALEGERE).all()
    # niciun model nu a văzut nimic mai târziu de un orizont întreg înaintea lunii judecate
    for a, b in L.ferestre(C.t_utc("2026-05-01"), 2):
        q = (O["t"] >= a) & (O["t"] < b)
        assert not q.any() or O["invatat_pana"][q].max() <= a - 86400
    # creierul salvat, cu aceleași intrări, dă aceleași ieșiri ca cele scrise pentru perioada înghețată
    c = R.incarca(d / "grafic.npz", {"propriu": W["nume"]})
    assert c["meta"]["de_la"] == C.t_utc("2026-02-10") and 135 <= c["meta"]["zile"] <= 141      # 10.02 – 30.06, fără ultimele zile, ale căror urmări nu se încheiaseră
    q = np.flatnonzero(O["t"] >= C.T_ALEGERE)[:2000]
    m, ls, _ = R.calculeaza(c, W["X"][k[q]], beta=W["T"]["beta"][k[q]], s=W["T"]["s"][k[q]], sf=W["T"]["sf"][k[q]])
    assert np.abs(m - O["m"][q]).max() < 2e-3 and np.abs(ls - O["ls"][q]).max() < 5e-3


def test_lipirea():
    """Părțile învățate separat și rețeaua lipită din ele dau aceleași cifre, la unul, două și trei straturi ascunse."""
    g = np.random.default_rng(5)
    X = g.normal(size=(500, 9)).astype("f4")
    for sus in ([12], [12, 6], [12, 6, 5]):
        k, S = 3, 2
        blocuri = [(L.Bloc(g, S, 9, sus, k, 0.03, 0.0), L.Bloc(g, S, 9, [8, 4, 3][:len(sus)], k, 0.3, np.array([-.3, -.2, -.1])))]
        for B in blocuri[0]:
            B.p[:] += 0.2 * g.standard_normal(len(B.p)).astype("f4")
        lin = np.where(g.random((9, k)) < .5, g.normal(0, .02, (9, k)), 0).astype("f4")
        M = {"liniar": lin, "perechi": [(0, 1), (2, 2), (3, 7)], "produse": g.normal(0, .02, (3, k)).astype("f4"), "retele": [(blocuri[0][0].retele(s), blocuri[0][1].retele(s)) for s in range(S)],
             "med": np.zeros(9, "f4"), "ab": np.ones(9, "f4"), "ix": None, "h": [0, 1, 2], "gene": {"straturi": sus}}
        a = {"drept": np.array([.5, 1, 0.]), "perechi": np.array([1., .3, .8]), "liber": np.array([0., 1.2, .4])}
        x = L.brut(M, X)
        P = R.parte([f"i{j}" for j in range(9)], ["g"] * 9, M["med"], M["ab"], [L._lipeste(M, s, a) for s in range(S)], [0, 1, 2])
        y = R.brut(P, X)
        assert np.abs(y[:, :3] - sum(x[u] * a[u].astype("f4") for u in L.PARTI)).max() < 1e-5 and np.abs(y[:, 3:] - x["l"]).max() < 1e-5, sus
    p = _panta_numerica()
    assert p < 2e-2, p


def _panta_numerica():
    """Panta socotită de `Bloc.inapoi` față de una măsurată prin încercare."""
    g = np.random.default_rng(6)
    B = L.Bloc(g, 2, 5, [6, 4], 2, 0.5, 0.1)
    B.p[:] += 0.3 * g.standard_normal(len(B.p)).astype("f4")
    z, c = g.normal(size=(40, 5)).astype("f4"), g.normal(size=(40, 2, 2)).astype("f4")
    tine = []
    y = B.inainte(z, tine)
    B.inapoi(tine, 2 * y * c)
    q, rau = B.g.copy(), 0.0
    for i in g.choice(len(B.p), 40, replace=False):
        v = B.p[i]
        d = []
        for s in (1, -1):
            B.p[i] = v + s * 1e-2
            d.append(float((B.inainte(z).astype("f8") ** 2 * c).sum()))
        B.p[i] = v
        rau = max(rau, abs((d[0] - d[1]) / 2e-2 - q[i]) / (np.abs(q).max() + 1e-9))
    return rau


def test_gaseste_numai_cand():
    """Un semnal care se vede numai în produsul a două intrări: niciuna nu spune nimic singură. O rețea care coboară orbește îl ratează; perechile îl găsesc."""
    W = lume(cor=0.07, zar=1, neliniar=True, zile=130, de_la="2026-02-10")
    Y, t = C.y_propriu(W["T"]), W["T"]["t"]
    a = t[0] + 100 * 86400
    r, j = np.flatnonzero(t < a - 2 * 86400), np.flatnonzero(t >= a)
    M = L.invata(W["X"], Y, t, MICA, randuri=r)
    x = L.brut(M, W["X"], None, j)
    prins = np.corrcoef(sum(x[u] for u in L.PARTI)[:, 2], W["semnal"][j])[0, 1]
    print(f"„numai când”: a prins {prins:.2f} din semnal; perechile: {[(W['nume'][p], W['nume'][q]) for p, q in M['perechi']]}")
    assert prins > 0.6 and (0, 1) in M["perechi"]


def test_miscarile_mari():
    """Gena „cozi”. Prima intrare: după ea prețul urcă puțin de obicei, dar cade mult din când în când, în total zero. A doua: de obicei nimic, din când în când o mișcare mare în sensul ei, deci bani.
    Cine iartă mișcările mari (4) crede mai mult în prima; cine le cântărește (20), în a doua."""
    g = np.random.default_rng(3)
    zile, M = 90, 20
    n = zile * 24 * M
    t = np.repeat(C.t_utc("2026-01-01") + 3600 * np.arange(zile * 24), M)
    X = g.standard_normal((n, 6)).astype("f4")
    y = g.standard_t(4, n) / 2 ** 0.5 + 0.15 * X[:, 0] - 3 * X[:, 0] * (g.random(n) < 0.05) + 3 * X[:, 1] * (g.random(n) < 0.05)
    Y = np.repeat(y[:, None], 5, 1).astype("f4")
    w = {}
    for c in (4, 20):
        M_ = L.invata(X, Y, t, {**MICA, "treceri": 1, "treceri_ls": 1, "pasi_min": 60, "perechi": 0, "pas_s": 3600, "cozi": c}, randuri=None, zar=1, h=[2])
        w[c] = M_["liniar"][:, 0]
        m = X @ w[c]
        print(f"cozi {c}: greutățile {np.round(w[c][:3], 3)}, corelația cu mișcarea întreagă {np.corrcoef(m, y)[0, 1]:.3f}")
    assert w[4][0] > 0.05 and w[20][0] < 0.6 * w[4][0] and w[20][1] > 1.3 * w[4][1] and np.corrcoef(X @ w[20], y)[0, 1] > np.corrcoef(X @ w[4], y)[0, 1]


def test_pe_zgomot_da_zero():
    """Fără semnal: corelația nu trece pragul, media rămâne aproape de zero (strânsă), examenul nu trece. La fel cu semnal, dar cu zilele țintelor amestecate."""
    _d, _p, r = _simt(lume(cor=0.0, zar=2))
    a = r["examen"]["alegere"]
    print("pe zgomot: t", [round(x["t_cor"], 1) for x in a["orizonturi"].values()], "mărimea mediei", np.round(r["iesiri"]["m"].std(0), 4))
    assert not a["trece"] and np.abs(r["iesiri"]["m"]).max() < 0.05
    _d, _p, r = _simt(lume(cor=0.05, zar=1), amestec=True)
    print("amestecat: t", [round(x["t_cor"], 1) for x in r["examen"]["alegere"]["orizonturi"].values()])
    assert not r["examen"]["alegere"]["trece"]


def test_aceeasi_dovada_de_multe_ori():
    """Capcanele pieței adevărate, fără niciun semnal: rândurile unei ore se mișcă împreună, piețele alunecă, ora din zi e aceeași la toate. Mașina trebuie să vadă că dovada e repetată și să nu
    creadă nimic: nicio pereche făcută din ore, nicio legătură pe zile nevăzute."""
    W = lume(cor=0.0, zar=8, comun=True, piete=16)
    _d, _p, r = _simt(W)
    P = r["pasi"]["propriu"]
    print("de câte ori e numărată dovada (în medie, cel mult):", [p["drum"]["repetat"] for p in P], "la abatere:", [p["drum"]["repetat_ls"] for p in P], "perechi:", [p["perechi"] for p in P])
    print("t", [round(x["t_cor"], 1) for x in r["examen"]["alegere"]["orizonturi"].values()], "cea mai mare medie", float(np.abs(r["iesiri"]["m"]).max()))
    assert min(p["drum"]["repetat"][1] for p in P) > 1.5 and sum(len(p["perechi"]) for p in P) <= 1 and not r["examen"]["alegere"]["trece"] and np.abs(r["iesiri"]["m"]).max() < 0.1


def _intamplator(g, zile, piete):
    """Prețuri pur întâmplătoare, cu factor comun: nimic din trecut nu spune nimic despre ce urmează. → (factorul, piețele): logaritmul prețului pe grila de 15 minute."""
    n = (zile + 12) * 96
    f = g.standard_t(5, n) * 1e-3
    return np.cumsum(f), np.cumsum(f[:, None] + g.standard_t(5, (n, piete)) * 8e-4, 0)


def test_pretul_intamplator_da_zero():
    """„Se întoarce ce a fost”, spus despre piața întreagă, pe un preț pur întâmplător: media corelațiilor pe zi ar da 0,05 cu t de 4 la 240 de minute. Examenul nostru trebuie să dea zero, la corelație
    și la decile, iar partea clasei să nu învețe nimic din mișcările trecute."""
    g, zile, piete, h = np.random.default_rng(12), 120, 12, np.array([1, 1, 4, 16, 96])
    t_c, t_d, vechi = [], [], []
    for lume_ in range(10):
        Lf, P = _intamplator(g, zile, piete)
        r = np.arange(10 * 96, (10 + zile) * 96)
        t = C.t_utc("2026-05-01") + np.repeat(np.arange(len(r)), piete) * 900
        s = np.sqrt(h) * 1.6e-3
        T = {"t": t, "piata": np.tile(np.arange(piete), len(r)), "r0": np.stack([(P[r + k] - P[r]).reshape(-1) for k in h], 1).astype("f4"), "s": np.tile(s, (len(t), 1)).astype("f4")}
        for w in (4, 16, 96):
            m = np.repeat(-(Lf[r] - Lf[r - w]) / np.sqrt(w) / 1e-3 * 0.02, piete)
            S = E.serii(T, {"t": t, "piata": T["piata"], "m": np.repeat(m[:, None], 5, 1).astype("f4"), "ls": np.zeros((len(t), 5), "f4"), "ok": np.ones((len(t), 5), bool)}, h=[2, 3])
            t_c += [E.t_zile(S[j]["cor"])[1] for j in (2, 3)]
            t_d += [E.t_zile(S[j]["brut"])[1] for j in (2, 3)]
            i, y = (t - t[0]) // 86400, T["r0"][:, 3]
            a, b, c = (np.bincount(i, x) for x in (m * y, m * m, y * y))
            vechi.append(E.t_zile(a / np.sqrt(b * c))[1])
    print(f"preț întâmplător, „se întoarce ce a fost”: t la corelație {np.mean(t_c):+.2f} ± {np.std(t_c):.2f}, la decile {np.mean(t_d):+.2f} ± {np.std(t_d):.2f}; cu media corelațiilor pe zi, la 240: {np.mean(vechi):+.2f}")
    # zece lumi: media lui t are eroarea 0,25; pe 150 de lumi e între 0 și 0,26 (cine mizează pe întoarcere câștigă des puțin și pierde rar mult, deci t stă o idee sus), iar abaterea lui e 1
    assert -0.7 < np.mean(t_c) < 0.9 and -0.7 < np.mean(t_d) < 0.9 and np.std(t_c) < 1.4 and np.std(t_d) < 1.4 and np.mean(vechi) > np.mean(t_c) + 1
    # învățatul: intrări = mișcările trecute ale factorului; pe zile noi nu trebuie să știe nimic, iar pe bucățile lăsate afară să nu creadă că știe
    afara, urma = [], []
    for lume_ in range(8):
        Lf, _P = _intamplator(g, 200, 1)
        r = np.arange(10 * 96, 210 * 96)
        X = np.stack([(Lf[r] - Lf[r - w]) / np.sqrt(w) / 1e-3 for w in (4, 16, 48, 96, 288, 672)] + [(Lf[r] - np.convolve(Lf, np.ones(w) / w)[r]) / np.sqrt(w) / 1e-3 for w in (96, 672)], 1).astype("f4")
        Y = np.stack([(Lf[r + k] - Lf[r]) / np.sqrt(k) / 1.3e-3 for k in h], 1).astype("f4")
        t = C.t_utc("2026-01-01") + np.arange(len(r)) * 900
        a = np.flatnonzero(t < t[0] + 110 * 86400)
        M = L.invata(X, Y, t, {**MICA, "seminte": 1, "pasi_min": 60}, randuri=a, zar=lume_)
        x, j = L.brut(M, X), np.flatnonzero(t >= t[0] + 114 * 86400)
        i = (t[j] - t[j[0]]) // 86400
        m = sum(x[u] for u in L.PARTI)[j]
        urma += [E.t_zile(E.corelatii(i, i[-1] + 1, E.fara_trecut(m[:, q].astype(float), i, i[-1] + 1), Y[j, q].astype(float)))[1] for q in (2, 3) if m[:, q].std() > 0]
        afara.append(M["drum"]["drept_t"])
    print(f"partea clasei: t pe bucățile lăsate afară {np.mean(afara):+.2f} ± {np.std(afara):.2f}, pe zile noi {np.mean(urma):+.2f} ± {np.std(urma):.2f}")
    assert np.mean(afara) < 0.7 and abs(np.mean(urma)) < 0.8


def test_aceeasi_parte():
    """Un creier care spune SHORT la toate, în toate zilele, e arătat cu degetul; unul care schimbă partea cu toată piața deodată, nu, dar se vede că toată știința lui e despre clasă; unul care alege
    între piețe are legătura între piețe."""
    g = np.random.default_rng(2)
    zile, M = 60, 40
    t = np.repeat(C.t_utc("2026-05-01") + 3600 * np.arange(zile * 24), M)
    n = len(t)
    f, e = np.repeat(g.standard_normal(zile * 24), M), g.standard_normal(n)
    T = {"t": t, "piata": np.tile(np.arange(M), zile * 24), "r0": np.repeat((f + e)[:, None], 5, 1), "s": np.ones((n, 5))}
    for m, constanta, piete, intre, clasa in ((-.05 + .005 * g.standard_normal(n), True, 100, 0, 0), (.05 * f, False, 100, 0, 1), (.05 * e, False, 58, 1, 0)):
        r = E.examineaza(T, {"t": t, "piata": T["piata"], "m": np.repeat(m[:, None], 5, 1), "ls": np.zeros((n, 5)), "ok": np.ones((n, 5), bool)}, np.zeros(M, int), h=[2], amestecuri=0)
        json.dumps(r)                                        # examenul intră întreg în fișa creierului: numai numere obișnuite
        x = r["orizonturi"]["60"]
        p = x["spune"]["moneda"]
        assert p["constanta"] == constanta == any("SHORT la 100%" in s for s in r["suspect"]) and abs(p["piete_pct"] - piete) < 3, (p, r["suspect"])
        assert (x["intre_piete"]["cor"] > .9) == bool(intre) and (x["clasa_intreaga"]["cor"] > .9) == bool(clasa) and abs(x["intre_piete"]["cor"]) + abs(x["clasa_intreaga"]["cor"]) < 1.3


def test_partea_clasei():
    """Un semnal care se vede numai în factorul clasei ajunge în media întreagă."""
    W = lume(cor=0.0, cor_factor=0.12, cu_factor=True, zar=3, piete=12)
    _d, _p, r = _simt(W)
    x = r["examen"]["alegere"]["orizonturi"]["240"]
    print(f"partea clasei, 240 min: corelația {x['cor']:.3f} (t {x['t_cor']:.1f})")
    assert "factor" in r["creier"]["parti"] and x["cor"] > 0 and x["t_cor"] > 1.5


def test_scurgerea_din_viitor():
    """Trei intrări care știu ce nu aveau de unde: toate prinse; cele cinstite, niciuna."""
    W = lume(cor=0.05, zar=4, zile=90)
    y = W["T"]["r0"] / W["T"]["s"]
    g = np.random.default_rng(0)
    rau = np.stack([0.2 * y[:, 0] + g.normal(size=len(y)), 0.06 * np.clip(y[:, 0], -5, 5) + g.normal(size=len(y)), 0.5 * y[:, 3] + g.normal(size=len(y))], 1).astype("f4")
    X = np.concatenate([W["X"], rau], 1)
    nume = [*W["nume"], "scurgere_mare", "scurgere_mica", "scurgere_4_ore"]
    s = L.cauta_scurgeri(X, y, W["T"]["t"], W["T"]["piata"], nume)
    print("scurgeri:", [(x["intrare"], x["orizont"], x["cor"], x["cu_15_minute_mai_veche"]) for x in s])
    assert {x["intrare"] for x in s} == {"scurgere_mare", "scurgere_mica", "scurgere_4_ore"}
    # și la examen: ieșiri care știu primele cinci minute par bune la o oră, dar nu dacă intrăm cu cinci minute mai târziu
    m = (0.05 * y[:, 0] + 0.05 * g.normal(size=len(y))).astype("f4")
    O = {"t": W["T"]["t"], "piata": W["T"]["piata"], "m": np.repeat(m[:, None], 5, 1), "ls": np.zeros((len(m), 5), "f4"), "ok": np.ones((len(m), 5), bool)}
    e = E.examineaza(W["T"], O, amestecuri=0)
    print("la examen:", e["suspect"])
    assert any(x.startswith("60 min") for x in e["suspect"])


def _spus(W, tarie, zar, zgomot=0.03):
    """Ieșiri inventate, cu o parte din semnalul adevărat: `tarie` = cât știe creierul."""
    g, n = np.random.default_rng(zar), len(W["T"]["t"])
    m = 0.03 * tarie * W["semnal"][:, None] + zgomot * 0.2 * g.normal(size=(n, 5))
    return {"t": W["T"]["t"], "piata": W["T"]["piata"], "m": m.astype("f4"), "ls": np.full((n, 5), 0.0, "f4"), "ok": np.ones((n, 5), bool)}


def test_noaptea():
    """Mașina de noapte, cu învățătura înlocuită: cine e cu adevărat mai bun ia locul, cine nu, nu; pragul crește; se reia după o oprire; tace în ferestrele P+V."""
    from pariuai.straturi import noapte as N
    W = lume(zile=112, piete=10, cor=0.2, de_la="2026-06-25", zar=6)
    d = TMP / "noapte"
    C.scrie_tinte(d / "tinte", **W["T"])
    (d / "piete.json").write_text(json.dumps([{"simbol": f"PF_{i}", "clasa": "moneda"} for i in range(10)]))
    C.scrie_randuri(d / "randuri", "grafic", "propriu", W["T"]["t"], W["T"]["piata"], W["X"], W["nume"], W["grup"])
    urm, facute = [], []

    class Fals(N.Noapte):
        def _istoric(self, id_):                             # numai rândurile de pe disc, chiar dacă simțurile din cod au și ele `istoric`
            return None

        def invata(self, id_, gene, unde, zar):
            facute.append((id_, dict(gene)))
            t = urm.pop(0) if urm else 1.0
            if isinstance(t, Exception):
                raise t
            C.scrie_iesiri(unde / "iesiri", id_, **_spus(W, t, zar % 1000), invatat_pana=C.T_INCEPUT)
            P = R.parte(W["nume"], ["a", "b", "c"] * 6 + ["a", "b"], np.zeros(20), np.ones(20), [R.retea_noua(np.random.default_rng(0), 20, (4,), 10)])
            R.salveaza(unde / "modele" / f"{id_}.npz", R.creier(id_, "simt", {"propriu": P}, gene=gene, tarie=t))
    tarie = lambda: R.incarca(d / "modele/grafic.npz")["meta"]["tarie"]
    n = Fals(d, zar=1, spune=lambda m: None)
    urm[:] = [1.0, 1.0, 3.0, ValueError("nu se poate"), 3.0]
    assert n.tipuri() == ["grafic"] and n.ruleaza(5) == 5
    J = n.jurnal
    print("noaptea:", [(x["nr"], x["castigat"], x.get("eroare") or [round(x["media"][1], 1), round(x["prag"], 2)]) for x in J])
    assert [x["castigat"] for x in J] == [False, True, False, False] and tarie() == 3.0 and (d / "noapte/rezerva/grafic-0.npz").exists() and "eroare" in J[2]
    assert J[0]["prag"] < J[1]["prag"] < J[3]["prag"] and n.F["grafic"]["incercari"] == 4 and n.F["grafic"]["schimbari"] == 1 and n.F["grafic"]["gene"] == facute[2][1]
    # oprită între mutarea ieșirilor vechi și a celor noi: la pornire se întorc
    (d / "noapte/vechi").mkdir(parents=True, exist_ok=True)
    (d / "iesiri/grafic").rename(d / "noapte/vechi/grafic")
    n2 = Fals(d, zar=2, spune=lambda m: None)
    assert (d / "iesiri/grafic").is_dir() and n2.F == n.F and n2.rand == n.rand and n2.ruleaza(1) == 1 and n2.F["grafic"]["incercari"] == 5
    # un simț fără din ce învăța (sau cu modulul stricat) e sărit numai el
    C.scrie_randuri(d / "randuri", "burse", "propriu", W["T"]["t"][:10], W["T"]["piata"][:10], W["X"][:10], W["nume"], W["grup"])
    n3, spus = None, []

    class Stricat(Fals):
        def invata(self, id_, gene, unde, zar):
            if id_ == "burse":
                raise FileNotFoundError("istoric.npz")
            return super().invata(id_, gene, unde, zar)
    n3 = Stricat(d, zar=3, spune=spus.append)
    k = n3.F["grafic"]["incercari"]
    assert n3.tipuri() == ["grafic", "burse"] and n3.ruleaza(3) == 3 and n3.F["grafic"]["incercari"] == k + 3 and list(n3.sarite) == ["burse"] and any("burse: sărit" in x for x in spus)
    # doi simți: legăturile intră la rând; după un simț schimbat, se refac
    n2.F["legatura_lunga"], n2.F["indoiala"] = {"gene": {}, "incercari": 0, "schimbari": 0}, {"gene": {}, "incercari": 0, "schimbari": 0}
    n2._dupa("grafic")
    assert n2.F["legatura_lunga"]["de_refacut"] and n2.F["indoiala"]["de_refacut"]
    # din noroc nu se trece: doi creiere la fel de buni, de multe ori
    T = C.citeste_tinte(d / "tinte", *C.PERIOADE["alegere"], ("r0", "s"))
    t = [N.duel(T, _spus(W, 1, 2 * i), _spus(W, 1, 2 * i + 1), [1, 2, 3])["media"][1] for i in range(40)]
    print(f"doi la fel de buni, de 40 de ori: abaterea lui t {np.std(t):.2f}, cel mai mare {np.max(t):.1f}")
    assert 0.5 < np.std(t) < 1.6 and N.prag_t(1) > 2 and N.prag_t(40) > 3
    # cine nimerește multe mișcări mici și le greșește pe cele mari are verosimilitate bună, dar nu ia locul nimănui: banii vin din mișcarea întreagă
    y = np.nan_to_num(T["r0"] / T["s"])
    B = {"t": T["t"], "piata": T["piata"], "m": np.random.default_rng(1).normal(0, 1e-3, y.shape).astype("f4"), "ls": np.zeros(y.shape, "f4"), "ok": np.ones(y.shape, bool)}
    x, inv, bun = (N.duel(T, {**B, "m": (0.03 * np.sign(y) * np.where(np.abs(y) < 2, a, b)).astype("f4")}, B, [1, 2, 3]) for a, b in ((1, -4), (-1, 4), (1, 1)))
    for n_, q in (("mici bine, mari rău", x), ("mici rău, mari bine", inv), ("toate bine", bun)):
        print(f"{n_}:", {k: round(q[k][1], 1) for k in ("media", "cor", "tot", "abatere")}, N.castiga(q, 1))
    assert x["media"][1] > 4 and x["cor"][1] < 0 and not N.castiga(x, 1) and N.castiga(bun, 1) and abs(bun["abatere"][1]) < 1e-9
    # ceasul: în ferestrele P+V doarme, la oprire iese curat
    ceas = [N.PV0 + 18000 * 3 - 170.0]
    v = N.Voie(N.PV0 + 18000 * 9, d / "OPRESTE", ceas=lambda: ceas[0], dormi=lambda s: ceas.__setitem__(0, ceas[0] + s))
    v()
    assert N.PV0 + 18000 * 3 + 900 < ceas[0] <= N.PV0 + 18000 * 3 + 930 and N.aproape_de_pv(N.PV0 - 100) and not N.aproape_de_pv(N.PV0 - 200)
    (d / "OPRESTE").write_text("")
    ceas[0] += 5
    try:
        v()
        raise AssertionError("nu s-a oprit")
    except N.Gata:
        pass


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("bine:", n)
