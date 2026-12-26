"""Paritatea (pariuai/straturi/paritate.py): ce gândește procesul viu dintr-un minut iese la fel din codul de învățare, iar când nu iese, scriptul spune de unde vine diferența. Și decontările: se țin toate, se
cer la vreme. Fără internet, date inventate.
Rulare: python tests/test_straturi_paritate.py (câteva secunde)."""
import atexit
import io
import json
import os
import shutil
import sys
import tempfile
import time
import types
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

os.environ.setdefault("OMP_NUM_THREADS", "1")
RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
TMP = Path(tempfile.mkdtemp(prefix="paritate_test_"))
atexit.register(shutil.rmtree, TMP, True)
os.environ.setdefault("PARIUAI_DATA", str(TMP / "date_nefolosite"))
import numpy as np  # noqa: E402

from pariuai.straturi import bare_vii as V, comun as C, lumanari as Lu, paritate as Pa, proces as Pr  # noqa: E402
from pariuai.straturi.simturi import bare as B, burse, multime  # noqa: E402

T = C.t_utc("2026-11-12") + 6 * 3600                         # înaintea lunii închise
ZILE, DUPA = 32, 60                                          # zile de trecut; minute de după T, pe care numai Binance le știe
M0, N = T // 60 - ZILE * 1440, ZILE * 1440 + DUPA
_B = [p for p in B.piete() if p.get("binance") and not p.get("scoasa") and "dublura" not in p and (p.get("de_la") or "") < "2026-09-01"]
P = [p for p in _B if p["clasa"] == "moneda"][:9] + [p for p in _B if p["clasa"] == "moneda" and not p.get("are_spot")][:1] + [p for p in _B if p["clasa"] == "actiune"][:3]


def _lumea():
    """Lumânările la un minut [7, N, M] și [3, N, M], prima [3, N/5, M], pozițiile și raportul [N/5, M], decontările: ce știe Binance."""
    g, M = np.random.default_rng(3), len(P)
    c = np.exp(np.log(20 + 100 * g.random(M)) + np.cumsum(.0003 * g.standard_t(5, (N, 1)) + .0006 * g.standard_t(5, (N, M)), 0))
    gol = g.random((N, M)) < .05                             # minute fără nicio tranzacție: prețul dinainte, volum zero
    gol[0] = False
    c = V.umple(np.where(gol, np.nan, c))
    o = np.concatenate([c[:1], c[:-1]])
    q = np.where(gol, 0, np.round(np.exp(g.normal(9, 1, (N, M))), 2))
    h, l = np.maximum(o, c) * (1 + np.where(gol, 0, 3e-4 * g.random((N, M)))), np.minimum(o, c) * (1 - np.where(gol, 0, 3e-4 * g.random((N, M))))
    X = np.stack([o, h, l, c, q, np.where(gol, 0, 1 + np.rint(q / 500)), np.round(q * g.random((N, M)), 2)])
    S = np.stack([c * (1 + 2e-4 * g.normal(size=(N, M))), q / 3, q / 7])
    pc = 3e-4 * g.normal(size=(N // 5, M))
    pr = np.stack([pc + 1e-4 * g.random(pc.shape), pc - 1e-4 * g.random(pc.shape), pc])
    oi, ga = 1e5 * np.exp(np.cumsum(.002 * g.normal(size=(N // 5, M)), 0)), np.exp(np.clip(np.cumsum(.004 * g.normal(size=(N // 5, M)), 0), -1, 1))
    fin = []
    for j in range(M):
        t = np.arange((M0 * 60 // 28800 + 1) * 28800, (M0 + N) * 60, 14400 if j % 2 else 28800)
        fin.append(np.stack([t + .001, np.full(len(t), 4.0 if j % 2 else 8.0), np.round(1e-4 * g.normal(size=len(t)), 8)], 1))
    k = np.searchsorted(fin[-1][:, 0], T - 7200) - 1          # dividendul unei acțiuni: a doua decontare în același minut
    fin[-1] = np.insert(fin[-1], k + 1, [fin[-1][k, 0] + 1.001, fin[-1][k, 1], -7.5e-4], 0)
    return X, S, pr, oi, ga, fin


X, S, PRIMA, OI, GA, FIN = _lumea()
SPOT = np.array([bool(p.get("are_spot")) for p in P])


def _bare5():
    """Barele T1 ale lumii: {câmp: [N/5, M]}."""
    d = V.aduna5(X)
    d.update(V.aduna_spot(V.spot5(np.where(SPOT, S, np.nan)), d.pop("_ce"), np.ones(len(P))), **V.prima(*PRIMA), **V.pozitii(OI, GA))
    return d


T5 = _bare5()


def _scrie_t1(pana):
    """Fișierele T1 de pe disc, care se termină la clipa `pana`."""
    d, n = TMP / "momente" / "b5T", (pana // 60 - M0) // 5
    d.mkdir(parents=True, exist_ok=True)
    for j, p in enumerate(P):
        f = FIN[j][FIN[j][:, 0] <= pana]
        np.savez(d / f"{p['binance']}.npz", **{f"{x}|n|{v.dtype.str[1:]}": v[:n, j] for x, v in T5.items() if x != "_ga_ok" and (SPOT[j] or x not in ("sc", "sv", "sb"))}, **{"t0|n|i8": np.array([M0 * 60000], "<i8"),
                 "fin_t|n|i8": np.rint(f[:, 0] * 1000).astype("<i8"), "fin_h|n|f4": f[:, 1].astype("<f4"), "fin_r|n|f8": f[:, 2]})
    return TMP / "momente"


class Net:
    """Răspunsurile publice, din lumea de mai sus; ceasul lor e cu DUPA minute după T: ce s-a întâmplat între timp vine și el, iar scriptul nu are voie să îl folosească."""
    proba = True

    def __init__(self):
        self.cereri = []

    def ia(self, url):
        """Arhiva zilnică: ziua de ieri e publicată, cele de după ea nu."""
        self.cereri.append(url)
        f, zi = url.split("/")[-1], url[-14:-4]
        a = C.t_utc(zi) // 60 - M0
        if a + 1440 > T // 60 - M0:
            raise Lu.Eroare("HTTP 404")
        j, i5 = next(j for j, p in enumerate(P) if f.startswith((p["binance"] + "-", (p.get("spot") or "?") + "-"))), range(a // 5, a // 5 + 288)
        if "/metrics/" in url:
            L = ["create_time,symbol,a,b,c,d,e,f"] + [f"{time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime((M0 // 5 + i) * 300))},{f[:6]},{float(OI[i, j])!r},1,1,1,{float(GA[i, j])!r},1" for i in i5]
        elif "/premiumIndexKlines/" in url:
            L = [",".join([str((M0 // 5 + i) * 300000), "0", *map(repr, PRIMA[:, i, j].tolist())]) for i in i5]
        elif "/spot/" in url:
            L = [",".join([str((M0 // 5 + i) * 300000000), "0", "0", "0", repr(float(S[0, 5 * i + 4, j])), "0", "0", repr(float(S[1, 5 * i:5 * i + 5, j].sum())), "0", "0", repr(float(S[2, 5 * i:5 * i + 5, j].sum()))]) for i in i5]
        else:
            L = [",".join([str((M0 + i) * 60000), *map(repr, X[:4, i, j].tolist()), "0", "0", repr(float(X[4, i, j])), str(int(X[5, i, j])), "0", repr(float(X[6, i, j]))]) for i in range(a, a + 1440)]
        o = io.BytesIO()
        with zipfile.ZipFile(o, "w") as z:
            z.writestr("x.csv", "\n".join(L))
        return o.getvalue()

    def json(self, url):
        self.cereri.append(url)
        u = urlsplit(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        j, n = next(j for j, p in enumerate(P) if q["symbol"] in (p["binance"], p.get("spot"))), int(q["limit"])
        if u.path.endswith("/klines"):
            a, b = int(q["startTime"]) // 60000, int(q["endTime"]) // 60000
            Y = X[:, :, j] if "/fapi/" in u.path else np.stack([S[0, :, j]] * 4 + [S[1, :, j], S[1, :, j], S[2, :, j]])
            return [[m * 60000, *map(repr, Y[:4, i].tolist()), "0", m * 60000 + 59999, repr(float(Y[4, i])), int(Y[5, i]), "0", repr(float(Y[6, i])), "0"] for m in range(a, min(b, a + n - 1) + 1) if 0 <= (i := m - M0) < N]
        if u.path.endswith("/premiumIndexKlines"):
            return [[(M0 // 5 + i) * 300000, "0", *map(repr, PRIMA[:, i, j].tolist()), "0", (M0 // 5 + i) * 300000 + 299999] for i in range(N // 5 - n, N // 5)]
        if "/futures/data/" in u.path:
            a, b, oi = int(q["startTime"]) // 300000 - M0 // 5, int(q["endTime"]) // 300000 - M0 // 5, "openInterestHist" in u.path
            return [{"timestamp": (M0 // 5 + i) * 300000, "sumOpenInterest" if oi else "longShortRatio": repr(float((OI if oi else GA)[i, j]))} for i in range(max(a, 0), min(b, N // 5 - 1) + 1)]
        assert u.path.endswith("/fundingRate"), url
        return [{"fundingTime": int(round(a * 1000)), "fundingRate": repr(float(r))} for a, _h, r in FIN[j][-n:]]


def _proces(nume, stricat=None):
    """Un proces viu care a primit luna de dinainte și trece prin ultimele zece minute de până la T; `stricat(m, j, lumânarea)` schimbă ce vine prin flux. Lasă pe disc ce lasă pe stație."""
    ceas = [float(T - 600)]
    p = Pr.Proces(TMP / nume / "straturi", TMP / nume, piete=P, ceas=lambda: ceas[0], umple=False, simturi={"burse": burse, "multime": multime}, hotarari={}, noteaza=lambda m: None)
    a, k5 = T // 60 - 10 - M0, (T // 60 - 10 - 2880 - M0) // 5 + 1
    p.minute.pana(T // 60 - 10)
    p.cinci.pana((T - 600) // 300 + 1)
    for j in range(len(P)):
        p.primeste(("bare", j, M0 // 5 + np.arange(k5), {x: v[:k5, j] for x, v in T5.items()}))
        i = np.arange(a - 2881, a)
        p.primeste(("minute", j, V.CONTRACT, M0 + i, X[:, i, j]))
        if SPOT[j]:
            p.primeste(("minute", j, V.SPOT, M0 + i, S[:, i, j]))
        b = np.arange(k5 - 1, a // 5)
        p.primeste(("bare", j, M0 // 5 + b, {x: T5[x][b, j] for x in ("oi", "oi_ok", "ga", "_ga_ok", "pr_ok", "ph", "pl", "pc")}))
        p.primeste(("finantare", j, FIN[j][FIN[j][:, 0] <= T - 600]))
    for t in range(T - 540, T + 1, 60):
        ceas[0], i = t + 2.0, t // 60 - 1 - M0
        p.minute.pana(t // 60)
        for j in range(len(P)):
            v = X[:, i, j].copy()
            p.primeste(("minute", j, V.CONTRACT, [M0 + i], (stricat(t, j, v) if stricat else v)[:, None]))
            if SPOT[j]:
                p.primeste(("minute", j, V.SPOT, [M0 + i], S[:, [i], j]))
            if t % 300 == 120:                               # fotografia pozițiilor și prima vin după vreo două minute
                b = np.array([(i + 1) // 5 - 1, (i + 1) // 5])
                p.primeste(("bare", j, M0 // 5 + b[1:], {x: T5[x][b[1:], j] for x in ("oi", "oi_ok", "ga", "_ga_ok")}))
                p.primeste(("bare", j, M0 // 5 + b[:1], {x: T5[x][b[:1], j] for x in ("pr_ok", "ph", "pl", "pc")}))
        p.pas(t, t + 2.0)
    p.scrie_stare(T + 2.0)
    p.inchide()
    assert p.erori == 0
    return TMP / nume / "straturi"


def test_paritatea():
    """Aceleași bare: toate intrările la fel, și cu T1 întreg, și cu T1 oprit acum 40 de ore: două zile din arhiva publică, restul din răspunsurile Binance. O lumânare greșită pe stație: diferență „din date”, la piața ei. O intrare schimbată: „din cod”."""
    d = _proces("bun")
    net = Net()
    for pana, n in ((T, None), (T - 40 * 3600, net)):
        r = Pa.fa(d, _scrie_t1(pana), n, rabdare=1, spune=lambda *_: None)
        assert not r["greseli"] and not r["bare"]["lipsesc_procesului"]["piete"] and r["t"] == T, r["greseli"]
        for s, q in r["simturi"].items():
            assert q["intrari_la_fel"] == 1 and q["vorbesc_pe_viu"] == q["vorbesc_la_invatat"] >= len(P) - 1 and not q["tac_numai_pe_viu"] + q["tac_numai_la_invatat"], (s, q)
            assert all(x["seamana"] > .99999 and x["alt_semn"] == x["ok_altfel"] == 0 and x["ls_diferenta_cea_mai_mare"] < .002 for x in q["pareri"].values()) and len(q["pareri"]) >= 3, q["pareri"]
        assert all(q["altele"] == 0 or x in ("pr_ok", "ph", "pl", "pc", "oi_ok") for L in r["bare"]["campuri"].values() for x, q in L.items()), r["bare"]["campuri"]
    assert set(r["simturi"]) == {"burse", "multime"} and len([c for c in net.cereri if "/daily/klines/" in c and "/um/" in c]) == 2 * len(P) and all(sum(x in c for c in net.cereri) for x in ("/fapi/v1/klines", "/api/v3/klines", "fundingRate", "/metrics/"))
    # o intrare scrisă altfel de proces, din aceleași bare
    f = d / "intrari" / "burse.json"
    q = json.loads(f.read_text(encoding="utf-8"))
    from pariuai.straturi import ecran
    Y, k = Pa.desfa(q["X"]), burse.PROPRIU.cod.index("gr_60")
    Y[2, k] += 1.0
    f.write_text(json.dumps({**q, "X": ecran.intregi(Y)}), encoding="utf-8")
    b = Pa.fa(d, _scrie_t1(T), None, rabdare=1, spune=lambda *_: None)["simturi"]["burse"]
    assert set(b["intrari"]) == {"gr_60"} and b["intrari"]["gr_60"]["din_cod"] == 1 and b["intrari"]["gr_60"]["unde"] == [P[2]["simbol"]], b["intrari"]
    # ultima lumânare a unei piețe, venită greșit prin flux
    d = _proces("stricat", lambda t, j, v: v * np.array([1, 1.01, 1, 1.01, 1, 1, 1]) if j == 4 and t == T else v)
    r = Pa.fa(d, TMP / "momente", None, rabdare=1, spune=lambda *_: None)
    b, c = r["simturi"]["burse"], r["bare"]["campuri"]["ultima ora"]["c"]
    assert c["unde"] == {P[4]["simbol"]: 1} and next(iter(b["piete_altfel"])) == P[4]["simbol"] and b["intrari"]["dep_5"]["unde"][0] == P[4]["simbol"] and all(x["din_date"] == x["altfel"] for x in b["intrari"].values()) and not sum(x["din_cod"] for x in b["intrari"].values()), (c, b["piete_altfel"], b["intrari"])
    assert any("din date" in x for x in r["text"])


def test_fotografia_cere_acelasi_minut():
    d = TMP / "foto"
    (d / "intrari").mkdir(parents=True)
    (d / "minut.json").write_text(json.dumps({"t": T}), encoding="utf-8")
    for t, bun in ((T - 60, False), (T, True)):
        (d / "intrari" / "burse.json").write_text(json.dumps({"t": t}), encoding="utf-8")
        try:
            assert Pa.fotografie(d, rabdare=0)["t"] == T and bun
        except SystemExit:
            assert not bun


def test_decontarile():
    """Două decontări în același minut se țin amândouă, cu același interval; un răspuns venit din nou nu strică nimic; se cer la două și la patru minute după oră, numai cui îi lipsesc."""
    t = T // 14400 * 14400
    vechi = np.array([[t - 28800 + .001, 8, 1e-4], [t - 14400 + .001, 4, 2e-4]])
    nou = np.array([[t - 14400 + .002, 1, 2e-4], [t + .001, 4, 0.0], [t + 1.002, 4, -7e-4]])
    a = V.decontari(vechi, nou)
    assert a[:, 2].tolist() == [1e-4, 2e-4, 0.0, -7e-4] and a[1, 1] == 4 and V.decontari(a, nou).tolist() == a.tolist() and V.decontari(np.zeros((0, 3)), np.zeros((0, 3))).shape == (0, 3)
    assert [float(x[0]) for x in B.finantare_la(*a.T, [t + 240, t + 300])[:1][0][:, None]] == [200, -700]
    q = []
    u = Lu.Umplere(types.SimpleNamespace(put=q.append), P, types.SimpleNamespace())
    u._json = lambda *_a, **_k: [{"fundingTime": int(x * 1000), "fundingRate": str(r)} for x, _h, r in np.concatenate([vechi, nou[1:]])]
    u.finantare(0)
    assert q[0][2][:, 1].tolist() == [4, 4, 4, 4], q[0][2]
    p = types.SimpleNamespace(umple=True, jc={"A": [0], "B": [1], "C": [2], "D": [3]}, umplere=types.SimpleNamespace(finantare="f", cere=lambda f, j, n: cerute.append(j)),
                              fin=[np.array([[t - 28800., 8, 0]]), np.array([[t - 14400., 8, 0]]), np.array([[t - 3600., 1, 0]]), np.zeros((0, 3))])
    o = {}
    for dt in (0, 60, 120, 180, 240, 300, 3600 + 120, 3600 + 240, 4 * 3600 + 120):
        cerute = []
        Pr.Proces._decontari(p, t + dt)
        o[dt] = cerute
    assert o == {0: [], 60: [], 120: [0, 1, 2, 3], 180: [], 240: [0, 2, 3], 300: [], 3720: [0, 2, 3], 3840: [0, 2, 3], 14520: [0, 1, 2, 3]}, o
    p.fin[0] = np.array([[t + .001, 8, 0]])                  # a venit: nu se mai cere
    cerute = []
    Pr.Proces._decontari(p, t + 240)
    assert cerute == [2, 3]


def test_pozitiile_pe_care_colectorul_nu_le_citeste():
    """Monedele le aduce colectorul; celelalte piețe își cer singure pozițiile, la două minute după fiecare fotografie, întâi cele mai vechi, cel mult 30 odată."""
    L = [{**P[i % len(P)], "simbol": f"PF_X{i}USD", "binance": f"X{i}USDT", "are_spot": False} for i in range(45)]
    p, q = Pr.Proces(TMP / "poz", TMP / "poz_date", piete=L, ceas=lambda: float(T), umple=False, simturi={}, hotarari={}, noteaza=lambda m: None), []
    p.umplere.cere = lambda f, j, n: q.append((f.__name__, j, n))
    p.cinci.pana(T // 300 + 1)
    for j in range(45):                                      # piața j are ultima fotografie acum j bare; ultima, niciuna
        if j < 44:
            p.cinci.pune([T // 300 - j], V.pozitii(np.array([1e6]), np.array([2.0])), j)
    p._pozitii(T + 120)
    assert not q                                             # fără umplere nu se cere nimic
    p.umple = True
    for t in (T, T + 60, T + 180, T + 240):
        p._pozitii(t)
    assert not q
    p._pozitii(T + 120)
    assert q == [("rapoarte", j, 12) for j in [44, *range(43, 14, -1)]], q
    q.clear()
    p.din_oracol[5:] = T                                     # colectorul le știe pe toate, în afară de primele cinci
    p._pozitii(T + 120)
    assert [x[1] for x in q] == [4, 3, 2, 1, 0]
    p.inchide()


if __name__ == "__main__":
    for n, f in list(globals().items()):
        if n.startswith("test_") and callable(f):
            t0 = time.time()
            f()
            print(n, f"{time.time() - t0:.1f} s", flush=True)
    print("toate bune")
