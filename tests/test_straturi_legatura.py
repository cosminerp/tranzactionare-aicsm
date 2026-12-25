"""Straturile, legăturile și îndoiala, pe simțuri inventate: unul are dreptate numai pe furtună, unul numai ziua, unul e mort, trei lipsesc. Greutățile trebuie să o arate. Fără internet, sub două minute."""
import sys
import tempfile
import types
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
sys.path.insert(0, str(RAD / "tests"))
import numpy as np  # noqa: E402

from pariuai.straturi import comun as C, examen as E, indoiala as D, legatura as G, retea as R  # noqa: E402
from test_straturi_invatare import _ar, _intamplator  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="straturi_"))
MICA = {"straturi": [8, 4], "straturi_ls": [6, 4], "seminte": 2, "treceri": 2, "treceri_ls": 2, "felii": 5}


def lume(zile=191, piete=14, cor=0.06, de_la="2026-05-16", zar=0):
    """Mișcarea = zgomot cu cozi groase și volatilitate schimbătoare + două împingeri mici: una numai pe furtună (volatilitate peste cea obișnuită), una numai ziua (8–20 UTC). Fiecare e văzută de câte
    un simț, care nu știe când are dreptate și spune mereu la fel de tare; al treilea simț inventează."""
    g = np.random.default_rng(zar)
    n, N = zile * 288, zile * 288 + 289
    st = _ar(g, N, piete, 288 * 2)
    sig = 0.001 * np.exp(0.5 * st)
    t0 = C.t_utc(de_la)
    ora = (t0 + np.arange(N) * 300) % 86400 / 3600
    furtuna, ziua = st > 0, ((ora >= 8) & (ora < 20))[:, None] & np.ones((1, piete), bool)
    u = [_ar(g, N, piete, 24) for _ in range(2)]
    k = cor * np.sqrt(12) / sum((0.5 ** (1 / 24)) ** i for i in range(12))
    r = sig * ((g.standard_t(4, (N, piete)) / np.sqrt(2)).astype("f4") + k * (u[0] * furtuna + u[1] * ziua))
    P = np.concatenate([np.zeros((1, piete)), np.cumsum(r.astype("f8"), 0)])
    i, hp = np.arange(0, n, 3), np.array(C.ORIZONTURI) // 5
    K = len(i)
    pl = lambda x: np.asarray(x).reshape(-1)
    f = lambda L: np.stack([pl(x) for x in L], 1).astype("f4")
    s = f([sig[i] * np.sqrt(h) for h in hp])
    T = {"t": np.repeat(t0 + np.arange(K) * 900, piete), "piata": np.tile(np.arange(piete), K), "r0": f([P[i + h] - P[i] for h in hp]), "r1": f([P[i + 1 + h] - P[i + 1] for h in hp]), "s": s,
         "beta": np.zeros((K * piete, 5), "f4"), "f": np.zeros((K * piete, 5), "f4"), "sf": np.full((K * piete, 5), 0.001, "f4"), "e1": np.zeros(K * piete, "f4")}
    y = T["r0"] / s
    ef = [[float((pl(u[a][i]) * np.nan_to_num(y[:, j])).mean()) for j in range(5)] for a in range(2)]      # cât înseamnă, în medie, părerea fiecăruia: calibrată, dar fără „când”
    z = _ar(g, K, piete, 8)
    spus = {"grafic": np.outer(pl(u[0][i]), ef[0]), "burse": np.outer(pl(u[1][i]), ef[1]), "multime": np.outer(pl(z), np.abs(ef[0]))}
    return {"T": T, "spus": {x: v.astype("f4") for x, v in spus.items()}, "furtuna": pl(furtuna[i]), "ziua": pl(ziua[i]), "clasa": np.zeros(piete, int)}


def _scrie(W, d):
    C.scrie_tinte(d / "tinte", **W["T"])
    g = np.random.default_rng(1)
    for x, m in W["spus"].items():
        n = len(m)
        C.scrie_iesiri(d / "iesiri", x, W["T"]["t"], W["T"]["piata"], m, 0.1 * g.normal(size=(n, 5)), g.random(n) > (0.1 if x == "burse" else 0), C.T_INCEPUT)


def test_greutatile_arata_cand():
    W = lume(piete=10)
    d = TMP / "a"
    _scrie(W, d)
    r = G.legatura("legatura_scurta", d / "tinte", d / "iesiri", W["clasa"], MICA, model=d / "scurta.npz", spune=None)
    T, S, g = r["date"]["T"], r["date"]["S"], r["greutati"]
    k = C.aliniaza(T["t"], T["piata"], W["T"]["t"], W["T"]["piata"])
    fu, zi, tot = W["furtuna"][k], W["ziua"][k], S["ok"][2, :, 2]
    med = lambda s, q, j=2: float(g[C.SIMTURI.index(s), q & tot, j].mean())
    x = {"grafic pe furtună": med("grafic", fu), "grafic pe liniște": med("grafic", ~fu), "burse ziua": med("burse", zi), "burse noaptea": med("burse", ~zi), "mulțimea (mort)": med("multime", tot)}
    print("greutățile la 60 de minute:", {a: round(b, 2) for a, b in x.items()})
    assert x["grafic pe furtună"] > x["grafic pe liniște"] + 0.12 and x["burse ziua"] > x["burse noaptea"] + 0.12 and x["mulțimea (mort)"] < 0.2
    assert np.allclose(g[:, r["iesiri"]["ok"][:, 2], 2].sum(0), 1, atol=1e-5) and (g[:, :, 2][~S["ok"][:, :, 2]] == 0).all() and not r["iesiri"]["ok"][:, 3:].any()
    e = r["examen"]["alegere"]
    for c, v in e["fata_de"].items():
        print("față de", c, {o: (round(a["scor"][0], 2), round(a["scor"][1], 1)) for o, a in v.items()})
        assert v["60"]["scor"][0] > 0 and v["60"]["scor"][1] > 1.5
    # pe disc: modelul întreg numai de la 15.10; cel pe felii separat
    O, X = C.citeste_iesiri(d / "iesiri", "legatura_scurta"), C.citeste_iesiri(d / "iesiri", "legatura_scurta_x")
    assert O["t"].min() == C.T_HOTARARE and X["t"].max() < C.T_HOTARARE and X["t"].min() == C.T_ALEGERE
    # pe viu: același minut, aceleași cifre
    c = R.incarca(d / "scurta.npz")
    t = C.t_utc("2026-11-03 14:15")
    q = np.flatnonzero(T["t"] == t)
    clipa = types.SimpleNamespace(t=t, clasa=W["clasa"][T["piata"][q]], s=T["s"][q], beta=T["beta"][q], sf=T["sf"][q], dreptate=r["date"]["tabel"])
    S = G.aduna_simturile(T, d / "iesiri", C.T_ALEGERE, C.T_PROBA)      # părerile brute, cum vin pe viu: media lor o scoate legătura
    v = G.pas({"legatura_scurta": c}, {a: b[:, q] for a, b in S.items()}, clipa)["legatura_scurta"]
    i = np.flatnonzero(O["t"] == t)
    assert set(c["parti"]["greutati"]["intrari"]) <= set(G.VALORI["greutati"]) and np.array_equal(v["X"], r["date"]["X"][q], equal_nan=True) and v["incredere"] is None
    j = [c["parti"]["greutati"]["intrari"].index(f"varsta_{x}") for x in C.SIMTURI]      # vârsta nu se știa la învățat: mută, oricât ar fi pe viu
    clipa.varsta = np.full((6, len(q)), 3000.0)
    v2 = G.pas({"legatura_scurta": c}, {a: b[:, q] for a, b in S.items()}, clipa)["legatura_scurta"]
    assert np.isfinite(v2["X"][:, j]).all() and np.array_equal(v2["m"], v["m"]) and np.array_equal(v2["greutati"], v["greutati"])
    assert np.abs(v["m"] - O["m"][i]).max() < 1e-4 and np.abs(v["ls"] - O["ls"][i]).max() < 1e-3 and (v["ok"] == (O["ok"][i] != 0)).all() and np.abs(v["greutati"] - g[:, q]).max() < 1e-5


def test_doua_jumatati():
    """Un simț alege bine între piețe, dar spune tare și la întâmplare ceva despre toată piața. Legătura trebuie să-i creadă numai prima jumătate: ce știe el nu se pierde în zgomotul celeilalte."""
    W = lume(piete=12, zar=5)
    K = len(W["T"]["t"]) // 12
    z = np.repeat(_ar(np.random.default_rng(9), K, 1, 24)[:, 0], 12)[:, None]
    W["spus"] = {"grafic": (W["spus"]["grafic"] + 4 * W["spus"]["grafic"].std(0) * z).astype("f4"), "multime": W["spus"]["multime"]}
    d, x = TMP / "j", {}
    _scrie(W, d)
    for desfacut in (True, False):
        r = G.legatura("legatura_scurta", d / "tinte", d / "iesiri", W["clasa"], {**MICA, "treceri": 1, "treceri_ls": 1, "felii": 3, "pasi_min": 60, "desfacut": desfacut}, scrie=False, spune=None)
        e = r["examen"]["alegere"]["ea"]["orizonturi"]["60"]
        x[desfacut] = e["cor"]
        print("desfăcut" if desfacut else "întreg", f"la 60: corelația {e['cor']:+.4f} (t {e['t_cor']:.1f}), între piețe {e['intre_piete']['cor']:+.4f}, clasa {e['clasa_intreaga']['cor']:+.3f}; iesiri {len(r['creier']['parti']['greutati']['iesiri'])}")
    S = r["date"]["S"]
    D2 = G.desface_parerile(S, r["date"]["T"]["t"], np.zeros(S["m"].shape[1], int))
    assert np.abs(D2["m"][:6] + D2["m"][6:] - S["m"]).max() < 1e-5 and x[True] > 1.3 * x[False] and x[True] > 0.012


def test_indoiala():
    """O legătură care adună părerile fără să știe când sunt bune: îndoiala trebuie să afle că, pe liniște și noaptea, nu merită crezută, și să nu-i schimbe niciodată semnul."""
    W = lume(cor=0.08, piete=10, zar=3)
    d = TMP / "b"
    _scrie(W, d)
    m = W["spus"]["grafic"] + W["spus"]["burse"]
    t, p = W["T"]["t"], W["T"]["piata"]
    for leg, h in C.LEGATURI.items():
        ok = np.zeros((len(t), 5), bool)
        ok[:, list(h)] = True
        for nume, q in ((leg + "_x", (t >= C.T_ALEGERE) & (t < C.T_HOTARARE)), (leg, t >= C.T_HOTARARE)):
            C.scrie_iesiri(d / "iesiri", nume, t[q], p[q], m[q], np.zeros((q.sum(), 5)), ok[q], t[q])
    r = D.indoiala(d / "tinte", d / "iesiri", W["clasa"], MICA, model=d / "indoiala.npz", spune=None)
    O, L2 = r["iesiri"], r["legaturi"]
    k = C.aliniaza(O["t"], O["piata"], t, p)
    bun, rau = W["furtuna"][k] & W["ziua"][k], ~W["furtuna"][k] & ~W["ziua"][k]
    q = O["incredere"][:, 2]
    print(f"încrederea la 60 de minute: pe furtună, ziua {q[bun].mean():.2f}; pe liniște, noaptea {q[rau].mean():.2f}")
    x = r["examen"]["alegere"]["fata_de"]["legătura singură"]
    print("față de legătura singură:", {o: (round(v["scor"][0], 2), round(v["scor"][1], 1)) for o, v in x.items()})
    assert q[bun].mean() > q[rau].mean() + 0.1 and x["60"]["scor"][0] > 0 and 0 <= q.min() and q.max() <= 1
    n1 = int((O["t"] < C.T_HOTARARE).sum())
    a, b = O["m"][n1:, :4], L2["m"][n1:, :4]
    assert np.corrcoef(a[:, 2], b[:, 2])[0, 1] > 0.8 and np.abs(a).max() <= np.abs(b).max() + 1e-3
    # pe viu, același minut
    T, S = r["T"], r["S"]
    q = np.flatnonzero(T["t"] == C.t_utc("2026-11-10 09:30"))
    clipa = types.SimpleNamespace(t=int(T["t"][q[0]]), clasa=W["clasa"][T["piata"][q]], s=T["s"][q], beta=T["beta"][q], sf=T["sf"][q], dreptate_legaturi=r["tabel"])
    leg = {x: {c: v[q] for c, v in L2.items()} for x in C.LEGATURI}
    v = D.pas({"indoiala": R.incarca(d / "indoiala.npz")}, {a: b[:, q] for a, b in S.items()}, leg, clipa)
    assert np.abs(v["m"] - O["m"][q]).max() < 1e-5 and np.abs(v["incredere"] - O["incredere"][q]).max() < 1e-5
    assert set(r["creier"]["parti"]["incredere"]["intrari"]) <= set(G.VALORI["incredere"])
    v = D.pas({}, {a: b[:, q] for a, b in S.items()}, leg, clipa)      # fără model: legăturile, neatinse
    assert np.array_equal(v["m"], np.where(L2["ok"][q], L2["m"][q], 0)) and (v["incredere"] == 1).all()


def test_pretul_intamplator_da_zero():
    """Pe prețuri pur întâmplătoare, cu factor comun, trei simțuri spun despre piața întreagă „se întoarce ce a fost” și „merge mai departe”. Stratul 2 nu trebuie să scoată din ele nicio știință, iar
    media lui să rămână mică: tot drumul (greutăți, „când”, calibrare, examen) fără să se uite înainte."""
    piete, zile, h, t_c = 8, 191, np.array([1, 1, 4, 16, 96]), []
    for zar in range(2):
        Lf, P = _intamplator(np.random.default_rng(40 + zar), zile, piete)
        r = np.arange(10 * 96, (10 + zile) * 96)
        n, s = len(r) * piete, np.sqrt(h) * 1.6e-3
        t, p = np.repeat(C.t_utc("2026-05-16") + np.arange(len(r)) * 900, piete), np.tile(np.arange(piete), len(r))
        T = {"t": t, "piata": p, "r0": np.stack([(P[r + k] - P[r]).reshape(-1) for k in h], 1).astype("f4"), "s": np.tile(s, (n, 1)).astype("f4"), "beta": np.ones((n, 5), "f4"), "f": np.zeros((n, 5), "f4"),
             "sf": np.tile(s * .8, (n, 1)).astype("f4"), "e1": np.zeros(n, "f4")}
        T["r1"] = T["r0"]
        z = lambda w: np.repeat((Lf[r] - Lf[r - w]) / np.sqrt(w) / 1.3e-3, piete)[:, None] * 0.02 * np.ones(5)
        d = TMP / f"i{zar}"
        _scrie({"T": T, "spus": {"grafic": -z(16).astype("f4"), "burse": -z(96).astype("f4"), "multime": z(480).astype("f4")}}, d)
        x = G.legatura("legatura_lunga", d / "tinte", d / "iesiri", np.zeros(piete, int), MICA, scrie=False, spune=None)
        t_c += [v["t_cor"] for v in x["examen"]["alegere"]["ea"]["orizonturi"].values()]
        assert not x["examen"]["alegere"]["ea"]["trece"] and np.abs(x["iesiri"]["m"][:, 3:]).mean() < 0.02
    print("stratul 2 pe preț întâmplător: t", np.round(t_c, 1))
    assert abs(np.mean(t_c)) < 1.8


def test_dreptatea():
    """Nimic din ce nu se știa încă: la t, ziua D intră numai după ce s-a încheiat orizontul ei; tabelul strâns zi cu zi e același cu cel făcut deodată."""
    W = lume(zile=60, piete=4)
    T = W["T"]
    S = {"m": np.zeros((6, len(T["t"]), 5), "f4"), "ok": np.zeros((6, len(T["t"]), 5), bool)}
    S["m"][0], S["ok"][0] = W["spus"]["grafic"], True
    tab = G.tabel_dreptate(T, S)
    z0 = int(tab["zile"][0])
    t = (z0 + 40) * C.ZI + 3600
    d = G.dreptate_la([t], tab)[0, 0]
    for j in range(5):
        for k, w in enumerate((7, 30)):
            ultima = (t - C.H_S[j]) // C.ZI - 1
            q = (T["t"] // C.ZI <= ultima) & (T["t"] // C.ZI > ultima - w) & np.isfinite(T["r0"][:, j])
            assert (T["t"][q] + C.H_S[j]).max() <= t
            y, m = np.clip(T["r0"][q, j] / T["s"][q, j], -12, 12), S["m"][0, q, j].astype(float)
            zi = T["t"][q] // C.ZI
            med = np.array([S["m"][0, (T["t"] // C.ZI < x) & (T["t"] // C.ZI >= x - 30), j].mean(dtype=float) if x - z0 >= G.ZILE_MEDIE else 0 for x in np.unique(zi)])      # cele 30 de zile dinaintea fiecăreia
            m = m - med[np.unique(zi, return_inverse=True)[1]]
            assert abs(d[j, k] - np.clip((y * m).sum() / np.sqrt((y * y).sum() * (m * m).sum()) / 0.05, -3, 3)) < 2e-3
    assert (G.dreptate_la([t], tab)[0, 1:] == 0).all() and (G.dreptate_la([z0 * C.ZI], tab) == 0).all()
    # un simț care zice mereu SHORT la o clasă: părerea lui constantă dispare, ce se schimbă rămâne
    cl = np.asarray(T["piata"]) % 2
    S2 = {"m": S["m"] - 0.05 * cl[None, :, None].astype("f4"), "ok": S["ok"], "ls": S["m"] * 0}
    tab2 = G.tabel_dreptate({**T, "clasa": cl}, S2)
    q = T["t"] // C.ZI == z0 + 45
    x = G.centreaza({a: b[:, q] for a, b in S2.items()}, T["t"][q], cl[q], tab2)["m"][0]
    assert abs(x[cl[q] == 1].mean() - S["m"][0, q][cl[q] == 1].mean()) < 0.01 and np.corrcoef(x[:, 2], S["m"][0, q, 2])[0, 1] > 0.9
    x = G.centreaza({a: b[:, q] for a, b in S2.items()}, T["t"][q], cl[q], None, np.full((6, 5, 4), 0.01))["m"]      # la prima pornire: mediile ținute minte de model
    assert np.allclose(x[0], S2["m"][0, q] - 0.01, atol=1e-6) and (x[1:] == 0).all()
    u = {"zile": np.zeros(0, np.int64), "sume": np.zeros((0, 6, 5, 4, 6))}
    for z in np.unique(T["t"] // C.ZI):
        q = T["t"] // C.ZI == z
        u = G.lipeste_tabele(u, G.tabel_dreptate({k: v[q] for k, v in T.items()}, {k: v[:, q] for k, v in S.items()}))
    assert (u["zile"] == tab["zile"]).all() and np.allclose(u["sume"], tab["sume"])


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("bine:", n)
