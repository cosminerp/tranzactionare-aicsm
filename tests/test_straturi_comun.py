"""Straturile, forma comună: împărțirea timpului din contract, lacătul lunii de probă, fișierele de ținte și de ieșiri. Fără internet, câteva secunde."""
import json
import sys
import tempfile
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai.straturi import comun as C  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="straturi_"))


def _pica(f, fel=Exception):
    try:
        f()
    except fel:
        return True
    return False


def _tinte(g, de_la, pana_la, piete=3):
    t = np.repeat(np.arange(de_la, pana_la, C.PAS_S), piete)
    n = len(t)
    return {"t": t, "piata": np.tile(np.arange(piete), n // piete), **{c: g.normal(size=(n, C.H)).astype("f4") for c in ("r0", "r1", "f")}, "s": np.full((n, C.H), 0.01, "f4"),
            "beta": np.ones((n, C.H), "f4"), "sf": np.full((n, C.H), 0.008, "f4"), "e1": np.zeros(n, "f4")}


def test_impartirea_din_contract():
    assert C.ORIZONTURI == (5, 15, 60, 240, 1440) and C.SIMTURI == ("grafic", "ordine", "burse", "multime", "evenimente", "lume")
    zi = lambda t: C.time.strftime("%d.%m.%Y %H:%M", C.time.gmtime(t))
    assert [zi(C.PERIOADE[p][0]) for p in ("invatat", "alegere", "hotarare", "proba")] == ["01.01.2024 00:00", "01.07.2026 00:00", "15.10.2026 00:00", "23.11.2026 00:00"]
    assert zi(C.T_VIU) == "24.12.2026 00:00" and all(C.PERIOADE[a][1] == C.PERIOADE[b][0] for a, b in (("invatat", "alegere"), ("alegere", "hotarare"), ("hotarare", "proba")))
    assert sorted(i for v in C.LEGATURI.values() for i in v) == list(range(C.H))
    assert C.luni(C.t_utc("2025-11-20"), C.t_utc("2026-02-01")) == ["2025-11", "2025-12", "2026-01"] and C.margini_luna("2025-12") == (C.t_utc("2025-12-01"), C.t_utc("2026-01-01"))


def test_lacatul():
    d = TMP / "lacat"
    prot = TMP / "protocol.json"
    a, b = C.t_utc("2026-11-21"), C.t_utc("2026-12-25")
    T = _tinte(np.random.default_rng(0), a, b)
    f = {x.name for x in C.scrie_tinte(d, **T)}
    assert f == {"2026-11.npz", "2026-11_proba.npz", "2026-12_proba.npz", "2026-12_viu.npz"}
    # fără amprentă: nimic de la 23.11 încolo, nici tăiat pe tăcute
    x = C.citeste_tinte(d)
    assert x["t"].max() == C.T_PROBA - C.PAS_S and len(x["t"]) == 2 * 96 * 3
    for kw in ({"pana_la": C.T_PROBA + 1}, {"pana_la": C.T_VIU}, {"de_la": C.T_PROBA, "pana_la": C.T_VIU}, {"pana_la": b}, {"pana_la": b, "viu": True}, {"pana_la": C.T_VIU, "deschide": "alta"}):
        assert _pica(lambda: C.citeste_tinte(d, protocol=prot, **kw), C.Sigilat), kw
    # protocolul nescris: nicio amprentă nu e bună, nici „None”
    assert C.amprenta(prot) is None and _pica(lambda: C.citeste_tinte(d, pana_la=C.T_VIU, deschide="None", protocol=prot), C.Sigilat)
    prot.write_text(json.dumps({"creier": "abc"}))
    am = C.amprenta(prot)
    y = C.citeste_tinte(d, pana_la=C.T_VIU, deschide=am, protocol=prot)
    assert y["t"].max() == C.T_VIU - C.PAS_S and (d / "LUNA_DESCHISA.json").exists()
    assert len(C.citeste_tinte(d, de_la=C.T_PROBA, pana_la=C.T_VIU, deschide=am, protocol=prot)["t"]) == 31 * 96 * 3      # același protocol mai poate citi
    assert _pica(lambda: C.citeste_tinte(d, de_la=C.T_PROBA, pana_la=b, deschide=am, protocol=prot), C.Sigilat)            # 24.12 e numai pentru viu
    assert C.citeste_tinte(d, de_la=C.T_VIU, pana_la=b, viu=True)["t"].min() == C.T_VIU
    prot.write_text(json.dumps({"creier": "altul"}))                                                                  # alt protocol: a doua deschidere e refuzată
    assert _pica(lambda: C.citeste_tinte(d, pana_la=C.T_VIU, deschide=C.amprenta(prot), protocol=prot), C.Sigilat)
    # un rând sigilat rătăcit într-un fișier obișnuit
    with np.load(d / "2026-11_proba.npz") as z:
        C.scrie_npz(TMP / "ratacit/2026-11.npz", {k: z[k] for k in z.files})
    assert _pica(lambda: C.citeste_tinte(TMP / "ratacit"), C.Sigilat)


def test_tintele_care_trec_in_luna_de_proba():
    """O țintă la 24 de ore pusă pe 22.11 se termină pe 23.11: NaN, chiar dacă rândul e de dinainte."""
    d = TMP / "trece"
    T = _tinte(np.random.default_rng(1), C.t_utc("2026-11-21"), C.T_PROBA)
    C.scrie_tinte(d, **T)
    x = C.citeste_tinte(d)
    for i, h in enumerate(C.H_S):
        for c, plus in (("r0", 0), ("f", 0), ("r1", 300)):
            assert (np.isnan(x[c][:, i]) == (x["t"] + h + plus > C.T_PROBA)).all(), (c, h)
    assert np.isfinite(x["s"]).all() and np.isfinite(x["beta"]).all()
    with np.load(d / "2026-11.npz") as z:                    # nici în fișier nu au rămas
        assert np.isnan(z["r0"][-1, -1])


def test_dus_intors_si_potrivire():
    g = np.random.default_rng(2)
    a, b = C.t_utc("2026-07-30"), C.t_utc("2026-08-03")
    T = _tinte(g, a, b)
    o = g.permutation(len(T["t"]))
    C.scrie_tinte(TMP / "t", **{k: v[o] for k, v in T.items()})      # în orice ordine
    x = C.citeste_tinte(TMP / "t", h=(0, 3))
    assert (x["t"] == T["t"]).all() and (x["piata"] == T["piata"]).all() and np.array_equal(x["r0"], T["r0"][:, [0, 3]]) and x["orizonturi"] == [5, 240]
    assert np.allclose(C.y_propriu(x) * x["s"] + x["beta"] * C.y_factor(x) * x["sf"], x["r0"], atol=1e-5)
    y = C.citeste_tinte(TMP / "t", de_la=a + 7200, pana_la=C.t_utc("2026-08-01"), campuri=("r1",))
    assert set(y) == {"t", "piata", "r1", "orizonturi"} and y["t"].min() == a + 7200 and y["t"].max() == C.t_utc("2026-08-01") - 900
    i = C.aliniaza(T["t"], T["piata"], T["t"][o[:500]], T["piata"][o[:500]])
    assert (i >= 0).sum() == 500 and (o[:500][i[i >= 0]] == np.flatnonzero(i >= 0)).all()
    assert (C.aliniaza([1], [2], [], []) == -1).all()
    assert _pica(lambda: C.scrie_tinte(TMP / "dublu", **{k: np.concatenate([v[:3], v[:3]]) for k, v in T.items()}), ValueError)
    assert len(C.citeste_tinte(TMP / "gol")["t"]) == 0


def test_primul_minut():
    """r0 și f vin fără primul minut de după t; dacă el lipsește de pe disc, e eroare."""
    g = np.random.default_rng(4)
    T = _tinte(g, C.t_utc("2026-05-01"), C.t_utc("2026-05-03"))
    T["e1"], T["fe1"] = g.normal(size=len(T["t"])).astype("f4"), g.normal(size=len(T["t"])).astype("f4")
    C.scrie_tinte(TMP / "pm", **T)
    x, y = C.citeste_tinte(TMP / "pm"), C.citeste_tinte(TMP / "pm", primul_minut=False)
    assert np.allclose(x["r0"], T["r0"] - T["e1"][:, None]) and np.allclose(x["f"], T["f"] - T["fe1"][:, None]) and np.array_equal(x["r1"], T["r1"]) and np.array_equal(y["r0"], T["r0"])
    # scris de altcineva, cu alte rânduri în plus și fără versiune
    with np.load(TMP / "pm/primul_minut/2026-05.npz") as z:
        d = {k: z[k] for k in ("t", "piata", "e1", "fe1")}
    C.scrie_npz(TMP / "pm/primul_minut/2026-05.npz", {k: np.concatenate([v, v[-1:] + (1 if k == "piata" else 0)]) for k, v in d.items()})
    assert np.allclose(C.citeste_tinte(TMP / "pm")["r0"], x["r0"])
    del T["e1"], T["fe1"]
    C.scrie_tinte(TMP / "fara", **T)
    assert _pica(lambda: C.citeste_tinte(TMP / "fara"), ValueError) and len(C.citeste_tinte(TMP / "fara", campuri=("s",))["t"]) == len(T["t"])


def test_randurile_de_invatat():
    g = np.random.default_rng(5)
    t = np.repeat(np.arange(C.t_utc("2026-05-30"), C.t_utc("2026-06-02"), 900), 3)
    X = g.normal(size=(len(t), 4)).astype("f4") * np.where(t < C.t_utc("2026-06-01"), 1, 5)[:, None]      # altă mărime în a doua lună: scări diferite
    X[7, 2] = np.nan
    C.scrie_randuri(TMP / "r", "grafic", "propriu", t, np.tile(np.arange(3), len(t) // 3), X, ["a", "b", "c", "d"], ["g"] * 4, ok=np.arange(len(t)) % 5 > 0)
    r = C.citeste_randuri(TMP / "r", "grafic")
    x = np.where(r["X"] == -32768, np.nan, r["X"] * r["scara"])
    assert np.array_equal(r["t"], t) and np.isnan(x[7, 2]) and np.nanmax(np.abs(x - X)) < 2e-3 and r["nume"] == ["a", "b", "c", "d"] and (r["ok"] == (np.arange(len(t)) % 5 > 0)).all()
    assert C.citeste_randuri(TMP / "r", "burse") is None and "clasa" in (C.scrie_randuri(TMP / "r", "grafic", "factor", t[::3], np.zeros(len(t) // 3), X[::3], list("abcd"), ["g"] * 4) and C.citeste_randuri(TMP / "r", "grafic", "factor"))
    assert C.bucati_timp(C.t_utc("2026-11-10"), C.t_utc("2026-12-30")) == [(C.t_utc(a), C.t_utc(b)) for a, b in (("2026-11-10", "2026-11-23"), ("2026-11-23", "2026-12-01"), ("2026-12-01", "2026-12-24"), ("2026-12-24", "2026-12-30"))]


def test_iesirile():
    g = np.random.default_rng(3)
    a, b = C.t_utc("2026-07-01"), C.t_utc("2026-07-05")
    t = np.repeat(np.arange(a, b, 900), 4)
    p = np.tile(np.arange(4), len(t) // 4)
    m, ls = g.normal(0, .05, (len(t), 5)), g.normal(0, .3, (len(t), 5))
    m[5, 2] = np.nan
    C.scrie_iesiri(TMP / "i", "grafic", t, p, m, ls, np.ones(len(t)), a - 86400, incercari=3)
    x = C.citeste_iesiri(TMP / "i", "grafic")
    assert x["m"].dtype == np.float32 and np.nanmax(np.abs(x["m"] - m)) < 1e-4 and x["ok"].sum() == len(t) * 5 - 1 and x["ok"][5, 2] == 0 and x["m"][5, 2] == 0
    with np.load(TMP / "i/grafic/2026-07.npz") as z:
        assert json.loads(str(z["meta"])) == {"creier": "grafic", "incercari": 3}
    # un model care a văzut rândul: nu se poate scrie, nu se poate citi
    assert _pica(lambda: C.scrie_iesiri(TMP / "i", "burse", t, p, m, ls, np.ones(len(t)), a + 900), ValueError)
    with np.load(TMP / "i/grafic/2026-07.npz") as z:
        d = {k: z[k] for k in z.files}
    d["invatat_pana"] = d["t"] + 1
    C.scrie_npz(TMP / "i/burse/2026-07.npz", d)
    assert _pica(lambda: C.citeste_iesiri(TMP / "i", "burse"), ValueError)


def test_pietele():
    f = TMP / "piete.json"
    f.write_text(json.dumps([{"simbol": "PF_XBTUSD", "clasa": "moneda"}, {"simbol": "PF_SPXUSD", "clasa": "indice", "scoasa": 1}]))
    assert C.clase(C.citeste_piete(f)).tolist() == [0, 3]
    f.write_text(json.dumps([{"simbol": "PF_XBTUSD", "clasa": "valuta"}]))
    assert _pica(lambda: C.citeste_piete(f), ValueError)


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_"):
            f()
            print("bine:", n)
