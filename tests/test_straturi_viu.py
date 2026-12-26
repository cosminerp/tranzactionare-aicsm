"""25.12.2026. Straturile pe viu (pariuai/straturi): barele la fel ca în T1 pe orice drum ar veni (flux, REST, arhivă, fișier T1), clipa, oracolul din memorie, trecerea creierelor, dovada vie,
citirea pentru contul curajos, procesul separat. Internetul e fals (fals_binance.py), ceasul e fals unde contează."""
import base64
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
RAD = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAD), str(RAD / "tests")]
TMP = Path(tempfile.mkdtemp(prefix="straturi_"))
os.environ.setdefault("PARIUAI_DATA", str(TMP / "date_nefolosite"))
import numpy as np  # noqa: E402

import fals_binance as Fb  # noqa: E402
import pariuai.straturi as St  # noqa: E402
from pariuai.oracol.baza import Baza  # noqa: E402
from pariuai.oracol.net import Net  # noqa: E402
from pariuai.straturi import bare_vii as V, citire, comun as K, ecran as Ec, lumanari as Lu, proces as Pr, retea as R, scor as Sc, trecere as Tr, viu as Vi  # noqa: E402

Baza.SINCRON = "OFF"
T0 = 1798221600                                              # 25.12.2026 18:00 UTC


class Ceas:
    def __init__(self, t):
        self.t = float(t)

    def __call__(self):
        return self.t


def piete(baze=("BTC", "ETH", "XMR")):
    return [dict(simbol=f"PF_{b}USD", baza=b, binance=b + "USDT", clasa="moneda", are_spot=b != "XMR", spot=b + "USDT", scoasa=0) for b in baze] + [
        dict(simbol="PF_EURUSD", baza="EUR", binance=None, clasa="indice", are_spot=False, spot=None, scoasa=0), dict(simbol="PF_VECHEUSD", baza="VECHE", binance="VECHEUSDT", clasa="moneda", are_spot=False, spot=None, scoasa=1)]


def minutele(s, a, b):
    """[7, b − a] lumânările adevărate ale minutelor [a, b)."""
    return np.array([[float(x[i]) for i in (1, 2, 3, 4, 7, 8, 10)] for x in (Fb.lumanare(s, m) for m in range(a, b))]).T


def aduna5_t1(M):
    """Copia lui `date_t1.aduna5` (o singură piață), scrisă aici ca martor: numai cifrele, fără împachetare."""
    n5 = M.shape[1] // 5
    o, h, lo, c, q, n, b = M
    ok = np.isfinite(c) & (c > 0)
    cf = np.where(ok, c, np.nan)
    i = np.maximum.accumulate(np.where(np.isfinite(cf), np.arange(len(cf)), -1))
    cf = np.where(i >= 0, cf[np.maximum(i, 0)], np.nan)
    pc = np.concatenate([[np.nan], cf[:-1]])
    o1, h1, l1 = np.where(ok, o, cf), np.where(ok, h, cf), np.where(ok, lo, cf)
    q1, n1, b1 = np.where(ok, q, 0.0), np.where(ok, n, 0.0), np.where(ok, b, 0.0)
    X = lambda x: x.reshape(n5, 5)
    q16 = lambda x, s, a=-32767, z=32767: np.clip(np.rint(np.nan_to_num(np.asarray(x, "f8") * s, nan=0.0, posinf=z, neginf=a)), a, z)
    with np.errstate(all="ignore"):
        r1 = np.log(cf / np.where(np.isfinite(pc), pc, cf))
        C, Q, B = X(cf), X(q1), X(b1)
        ce, sq, viu = C[:, 4], Q.sum(1), np.isfinite(C[:, 4])
        H, L, op = np.nanmax(np.where(np.isfinite(X(h1)), X(h1), -np.inf), 1), np.nanmin(np.where(np.isfinite(X(l1)), X(l1), np.inf), 1), X(o1)[:, 0]
        pce = X(np.where(np.isfinite(pc), pc, cf))[:, 0]
        return {"c": np.where(viu, np.rint(np.log(np.where(viu, ce, 1.0)) * 1e6), -2e9), "ok": X(ok).sum(1), "o": q16(np.log(op / pce), 1e5), "h": q16(np.log(H / ce), 5e4, 0), "l": q16(np.log(ce / L), 5e4, 0), "v": q16(np.log1p(sq), 200, 0),
                "b": q16(np.where(sq > 0, B.sum(1) / sq, .5), 250, 0, 250), "n": q16(np.log1p(X(n1).sum(1)), 50, 0), "s": q16(np.log1p(1e5 * np.sqrt(np.nansum(X(r1) ** 2, 1))), 100, 0), "r1": q16(X(r1)[:, 4], 1e5),
                "v1": q16(np.where(sq > 0, Q[:, 4] / sq, .2), 250, 0, 250), "b1": q16(np.where(Q[:, 4] > 0, B[:, 4] / Q[:, 4], .5), 250, 0, 250), "vx": q16(np.where(sq > 0, Q.max(1) / sq, .2), 250, 0, 250), "m1": q16(np.log(C[:, 0] / op), 1e5)}


# ---------- barele ----------
def test_barele_ca_in_t1():
    """Pe toate piețele deodată, cu goluri, minute fără tranzacții și piețe care apar târziu: aceleași numere întregi ca în T1."""
    g, M, n = np.random.default_rng(0), 5, 1500
    P = np.full((7, n, M), np.nan)
    for j in range(M):
        c = np.exp(np.cumsum(g.normal(0, 8e-4, n)) + g.normal())
        o = np.r_[c[0], c[:-1]] * np.exp(g.normal(0, 1e-4, n))
        q = np.where(g.random(n) < .1, 0.0, np.exp(g.normal(8, 2, n)))
        P[:, :, j] = [o, np.maximum(o, c) * 1.0004, np.minimum(o, c) * .9995, c, q, np.where(q > 0, g.integers(1, 400, n), 0), q * g.random(n)]
        P[:, g.random(n) < (0, .02, .3, .9, 0)[j], j] = np.nan
    P[:, :777, 4] = np.nan
    A = V.aduna5(P)
    for j in range(M):
        for x, v in aduna5_t1(P[:, :, j]).items():
            assert (A[x][:, j].astype("i8") == v.astype("i8")).all(), (j, x)


def test_ferestrele():
    """Ferestrele alunecă fără să piardă sau să amestece rânduri; pe disc, o repornire le găsește la loc, iar ce e după ultima scriere se golește; o listă nouă de piețe păstrează coloanele știute."""
    w = V._Fereastra(10, 4, 2, {"a": ("i4", -1)})
    w.pana(100)
    for p in range(95, 160):
        w.pana(p + 1)
        i, k = w.rand([p])
        assert k.all()
        w.A["a"][i] = p
        a = w.felie("a", p - 4, p + 1)
        assert (a[:, 0] == (np.arange(p - 4, p + 1) if p >= 99 else np.where(np.arange(p - 4, p + 1) >= 95, np.arange(p - 4, p + 1), -1))).all() and not a.flags.writeable
    w.pana(200)
    assert (w.felie("a", 190, 200) == -1).all()              # un salt mai mare decât fereastra: totul e gol
    d = TMP / "ferestre"
    p = V.Pastrare(d, ["A", "B"])
    p.minute.pana(5000)
    p.cinci.pana(1000)
    p.minute.pune([4998, 4999], 1, ("c",), [[7.0, 8.0]])
    p.cinci.pune(np.array([999]), {"ok": np.array([5])}, 1)
    p.cinci.scari[:] = [1, 1000]
    p.scrie()
    p.minute.pana(5001)
    p.minute.pune([5000], 1, ("c",), [[9.0]])                # după ultima scriere: curentul „se întrerupe”
    p.minute.scrie_pe_disc()
    q = V.Pastrare(d, ["A", "B"])
    assert (q.minute.cap, q.cinci.cap) == (5000, 1000) and q.minute.A["c"][5000 - q.minute.baza - 2:5000 - q.minute.baza, 1].tolist() == [7.0, 8.0]
    q.minute.pana(5001)
    assert np.isnan(q.minute.A["c"][5000 - q.minute.baza]).all() and q.cinci.scari.tolist() == [1, 1000]
    q.scrie()
    del p, q
    r = V.Pastrare(d, ["B", "C", "A"])
    assert r.cinci.A["ok"][999 - r.cinci.baza].tolist() == [5, 0, 0] and r.cinci.scari.tolist() == [1000, 0, 1] and r.minute.A["c"][4999 - r.minute.baza, 0] == 8.0
    r.inchide()


def _asteapta(p, sec=600):
    t = time.monotonic()
    while p.umplere.lucrari or not p.umplere.grabite.empty() or p.umplere.facute < p.umplere.total:
        p.goleste_coada(.02)
        assert time.monotonic() - t < sec, (p.umplere.facute, p.umplere.total, p.umplere.ultima_eroare)
    time.sleep(.1)
    p.goleste_coada(.1)


_aduce, _livrate = Tr.aduce_modelele, Tr.livrate
Tr.aduce_modelele = lambda dosar, pachet=None, noteaza=print: _aduce(dosar, pachet, noteaza) if pachet else []      # procesele din teste pornesc fără modelele livrate cu codul, oricare ar fi ele


def proces(nume, C, H=None, zile=5, **k):
    k = {"simturi": {}, "legatura": types.SimpleNamespace(), "hotarari": {}, "noteaza": lambda m: None, "urls": ("ws://127.0.0.1:9/contracte", "ws://127.0.0.1:9/spot"), "umple": H is not None, "piete": piete(), **k}
    p = Pr.Proces(TMP / nume / "straturi", ceas=C, net=Net(Lu.GAZDE, proba=H.url, ceas=C) if H else None, **k)
    p.umplere.zile, p.umplere._ritm = zile, lambda *a: None
    return p


def _umple(p, C):
    m = int(C() // 60)
    p.minute.pana(m)
    p.cinci.pana(m // 5 + 1)
    p.umplere.planuieste(p.cinci.pline(p.umplere.zile, m // 5))
    if not p.umplere.is_alive():
        p.umplere.start()
    _asteapta(p)


def test_umplerea_si_fluxul():
    """De la zero: REST pentru ultimele două zile, arhiva pentru cele dinainte. Apoi minute din flux, cu încheieri lipsă și minute fără tranzacții. Orice drum dă aceleași bare ca socoteala directă din
    lumânări; o bară care se termină la un minut oarecare e și ea cea adevărată; un gol din flux se cere din urmă."""
    C = Ceas(T0 + 30)
    H = Fb.Http(C)
    p = proces("umplere", C, H)
    _umple(p, C)
    t = T0 // 60 * 60
    p.pas(t)
    cereri = len(H.cereri)
    n5, p0 = 4 * 288 - 1, t // 300 - 4 * 288 + 1             # ultimele patru zile; prima bară a ferestrei nu are închiderea dinainte
    for j, s in enumerate(("BTCUSDT", "ETHUSDT", "XMRUSDT")):
        A = aduna5_t1(minutele(s, p0 * 5 - 60, t // 60))
        i, k = p.cinci.rand(np.arange(p0, p0 + n5))
        assert k.all()
        for x, v in A.items():
            rau = np.flatnonzero(p.cinci.A[x][i, j].astype("i8") != v[12:].astype("i8"))
            zi = (p0 + rau) % 288
            assert not len(rau) or (x in ("o", "s") and (zi == 0).all() and len(rau) <= 1), (s, x, len(rau), zi[:5])      # numai prima zi adusă din arhivă nu știe închiderea dinaintea ei
        r = [Fb.raport(s, q) for q in range(p0, p0 + n5)]
        assert np.abs(p.cinci.A["oi"][i, j] - np.rint(np.log([v[0] for v in r]) * 1e5)).max() == 0 and np.abs(p.cinci.A["ga"][i, j] - np.rint(np.log([v[1] for v in r]) * 2000)).max() == 0
        assert np.abs(p.cinci.A["pc"][i, j] - np.rint(np.array([float(Fb.prima(s, q)[4]) for q in range(p0, p0 + n5)]) * 1e5)).max() == 0 and p.cinci.A["pr_ok"][i, j].all()
        if j < 2:
            sp, c = [Fb.lumanare5("spot:" + s, q) for q in range(p0, p0 + n5)], np.array([Fb.inchidere(s, 5 * q + 4) for q in range(p0, p0 + n5)])
            sc = np.rint(np.log(np.array([float(x[4]) for x in sp]) * p.cinci.scari[j] / c) * 1e5)
            assert np.abs(p.cinci.A["sc"][i, j] - sc).max() == 0 and np.abs(p.cinci.A["sv"][i, j] - np.rint(np.log1p([float(x[7]) for x in sp]) * 200)).max() == 0, s
        else:
            assert (p.cinci.A["sc"][i, j] == V.FARA).all()
    f = Vi.Clipa(t, p.piete, p.cinci, p.minute, p.fin).finantare[0]
    assert len(f) == 3 and len(f[0]) == 90 and set(f[1]) == {8} and f[0].max() <= t
    assert not (p.cinci.A["ok"][:, 3]).any() and (p.cinci.A["c"][:, 3] == V.MORT).all()      # euro nu are contract pe Binance
    # fluxul: 13 minute; încheierea pentru BTC întârzie uneori, minutele goale nu vin deloc
    sita = {n: s for n, (s, _f) in p.fluxuri.items()}
    for s in sita.values():
        s.put((s.nume, None, "sus", ""))
        s.sus_la -= 1000                                     # legat de mult
    g = np.random.default_rng(1)
    for q in range(1, 14):
        m = t // 60 + q - 1
        for nume, L in (("contracte", ("BTCUSDT", "ETHUSDT", "XMRUSDT", "ALTAUSDT")), ("spot", ("BTCUSDT", "ETHUSDT"))):
            for s in L:
                d = Fb.mesaj(s, m, nume == "spot")
                if not Fb.goala(("spot:" if nume == "spot" else "") + s, m):
                    sita[nume].put((nume, Fb.text(Fb.mesaj(s, m, nume == "spot", inchisa=False) if s == "BTCUSDT" and g.random() < .5 else d)))
        C.t = (m + 1) * 60 + 2.6
        p.goleste_coada()
        p.pas((m + 1) * 60)
        if (m + 1) % 5 == 3:                                 # o bară terminată la un minut oarecare, din minute
            b = Vi.Clipa((m + 1) * 60, p.piete, p.cinci, p.minute).bare(700)
            assert len(b) == 700 and b.t[-1] == (m + 1) * 60 and b["c"].shape == (700, 4) and (np.diff(b.t)[-570:] == 300).all() and 300 <= np.diff(b.t).max() < 600
            for j, s in enumerate(("BTCUSDT", "ETHUSDT")):
                for x, v in aduna5_t1(minutele(s, m + 1 - 5 * 570, m + 1)).items():
                    assert (b[x][-569:, j].astype("i8") == v[1:].astype("i8")).all(), (s, x)
    a = p.cinci.rand(np.arange(t // 300, C.t // 300, dtype=int))[0]
    for j, s in enumerate(("BTCUSDT", "ETHUSDT", "XMRUSDT")):
        for x, v in aduna5_t1(minutele(s, t // 60 - 60, int(C.t) // 300 * 5)).items():
            assert (p.cinci.A[x][a, j].astype("i8") == v[12:].astype("i8")).all(), (s, x)
    grabite = [c for c in H.cereri[cereri:] if "/klines" in c]
    assert not grabite, grabite[:3]                          # fluxul a fost viu: nimic nu s-a cerut din urmă
    _asteapta(p)                                             # cele 13 minute au trecut aici într-o clipă; pe viu, întrebările lor (prima, pozițiile) s-au terminat de mult
    # legătura cade trei minute, apoi revine
    for s in sita.values():
        s.put((s.nume, None, "jos", "probă"))
    for q in range(3):
        C.t += 60
        p.goleste_coada()
        p.pas(int(C.t) // 60 * 60)
    _asteapta(p)
    p.cinci.din_minute(p.minute, p.minute.cap)
    m = int(C.t) // 60
    assert [round(math.log(Fb.inchidere("ETHUSDT", m - 1)), 9)] == np.round(np.log(p.minute.A["c"][m - 1 - p.minute.baza, [1]]), 9).tolist()
    assert np.isfinite(p.minute.A["c"][m - 4 - p.minute.baza:m - p.minute.baza, :3]).all() and np.isfinite(p.minute.A["sc"][m - 4 - p.minute.baza:m - p.minute.baza, :2]).all()
    # repornire: nimic de adus din nou în afară de ultimele ore
    p.inchide()
    n = len(H.cereri)
    p2 = proces("umplere", C, H)
    _umple(p2, C)
    assert not [c for c in H.cereri[n:] if "data.binance.vision" in c.split("?")[0] and "daily" in c] and p2.cinci.pline(4, m // 5)[:3].min() > .97, [c for c in H.cereri[n:] if "daily" in c][:3]
    p2.inchide()
    H.inchide()


def test_barele_t1_de_pe_calculator():
    """Fișierul T1 (octeți pe planuri, diferențe) se citește întreg; zilele pe care le are nu se mai cer din arhivă."""
    C = Ceas(T0 + 30)
    H, d = Fb.Http(C), TMP / "momente"
    p0 = T0 // 300 - T0 // 300 % 288 - 3 * 288               # până la miezul nopții de acum o zi
    for s in ("BTCUSDT", "ETHUSDT", "XMRUSDT"):
        A, o = aduna5_t1(minutele(s, p0 * 5, (p0 + 2 * 288) * 5)), {}
        r = [Fb.raport(s, q) for q in range(p0, p0 + 576)]
        A.update(oi=np.rint(np.log([v[0] for v in r]) * 1e5), oi_ok=np.ones(576), ga=np.rint(np.log([v[1] for v in r]) * 2000), ta=np.zeros(576))
        for x, v in A.items():
            tip = {"c": "<i4", "oi": "<i4", "ga": "<i4", "ta": "<i4"}.get(x) or ("u1" if V.TIPURI[x][0] == "u1" else "<i2")
            dif = tip == "<i4"
            v = (np.diff(v.astype("i8"), prepend=0) if dif else v).astype(tip)
            o[f"{x}|{'d' if dif else 'n'}|{v.dtype.str[1:]}"] = v.view("u1").reshape(-1, v.dtype.itemsize).T.copy() if v.dtype.itemsize > 1 else v
        o.update({"t0|n|i8": np.array([p0 * 300000], "<i8"), "fin_t|n|i8": np.array([p0 * 300000 + 3], "<i8"), "fin_h|n|f4": np.array([8], "<f4"), "fin_r|n|f8": np.array([1e-4], "<f8")})
        (d / "b5T").mkdir(parents=True, exist_ok=True)
        np.savez_compressed(d / "b5T" / f"{s}.npz", **o)
    p = proces("t1", C, H, zile=4, t1=d)
    _umple(p, C)
    i = p.cinci.rand(np.arange(p0, p0 + 576))[0]
    for x, v in aduna5_t1(minutele("ETHUSDT", p0 * 5, (p0 + 576) * 5)).items():
        assert (p.cinci.A[x][i, 1].astype("i8") == v.astype("i8")).all(), x
    zile = {c.rsplit("-", 3)[-3] + "-" + c.rsplit("-", 2)[-2] + "-" + c.rsplit("-", 1)[-1][:2] for c in H.cereri if "/daily/klines" in c}
    assert zile <= {time.strftime("%Y-%m-%d", time.gmtime((p0 - 288 * k) * 300)) for k in (1, 0, -2)} and (p.cinci.A["oi_ok"][i, 1] == 1).all(), zile
    p.inchide()
    H.inchide()


def test_umplerea_nu_se_opreste():
    """O piață fără răspuns, o gazdă care cere răgaz, un fișier stricat: ceilalți merg mai departe, iar eroarea se vede."""
    C = Ceas(T0 + 30)
    H = Fb.Http(C, fara=("ETHUSDT",))
    H.strica = lambda cale, n=[0]: 500 if "openInterestHist" in cale and "XMR" in cale else None
    p = proces("greseli", C, H, zile=3)
    _umple(p, C)
    p.pas(T0)
    assert p.umplere.erori >= 2 and p.umplere.ultima_eroare and p.cinci.pline(2, T0 // 300)[0].min() > .97 and p.cinci.pline(2, T0 // 300)[1].max() == 0
    p.inchide()
    H.inchide()
    # răgazul: 429 → lucrarea rămâne la rând și se reia
    u = Lu.Umplere(queue.SimpleQueue(), piete(), types.SimpleNamespace(), ceas=lambda: 1000.0)
    facut, prima = [], [True]

    def f(j):
        if prima[0]:
            prima[0] = False
            raise Lu.Pauza("fapi.binance.com", 1000.5)
        facut.append(j)
    u.lucrari.extend([(f, (7,)), (facut.append, (8,))])
    u.total = 2
    u.start()
    t = time.monotonic()
    while len(facut) < 2 and time.monotonic() - t < 10:
        time.sleep(.02)
    u.oprire.set()
    assert facut == [7, 8] and u.erori == 0


def test_ritmul():
    """Umplerea nu trece de punctele pe minut îngăduite; costul crește cu câte lumânări se cer."""
    u = Lu.Umplere(queue.SimpleQueue(), piete(), types.SimpleNamespace())
    assert [u._cost(n) for n in (50, 100, 499, 500, 1000, 1500)] == [1, 2, 2, 5, 5, 10] and sum(Lu.PUNCTE_MIN.values()) <= 2400
    asteptari = []
    u.oprire = types.SimpleNamespace(is_set=lambda: len(asteptari) >= 3, wait=asteptari.append)
    for _ in range(80):
        u._ritm("fapi.binance.com", 10, 800)
    assert not asteptari
    try:
        u._ritm("fapi.binance.com", 10, 800)
        raise AssertionError("trebuia să aștepte")
    except Lu.Oprit:
        assert len(asteptari) == 3 and all(0 < a <= 5 for a in asteptari)


# ---------- clipa ----------
def _oracol(d):
    b = Baza(d)
    for i in range(10):
        t = T0 - 7200 + 600 * i
        b.scrie([("s", t, [], [("dvol", "BTC", t - 5, 50.0 + i), ("kraken_pozitii", "ETH", t - 5, 1e6 * (i + 1)), ("binance_pozitii", "BTC", t // 300 * 300, 2e6 + i), ("binance_long_short", "BTC", t // 300 * 300, 1.2)], {})])
    b.scrie([("s", T0 - 100, [{"fel": "știre", "titlu": "veche", "cheie": 1, "piete": ["BTC"]}], [], {}), ("s", T0 + 50, [{"fel": "anunț", "titlu": "nouă", "cheie": 2, "piete": []}], [("dvol", "BTC", T0, 99.0)], {})])
    b.inchide()


def test_oracolul_din_memorie():
    """Se vede numai ce s-a aflat până la clipa cerută; ce vine după se adaugă din mers; o bază lipsă nu e o eroare."""
    d = TMP / "oracol"
    o = Vi.OracolViu(TMP / "nu_exista", ["BTC", "ETH"])
    o.la_zi(T0)
    assert o.la("dvol", "BTC") is None and np.isnan(o.vector("dvol")).all() and o.evenimente() == [] and o.zile == 0 and o.eroare
    _oracol(d)
    o = Vi.OracolViu(d, ["BTC", "ETH", "EUR"])
    o.la_zi(T0)
    assert o.la("dvol", "BTC") == 59.0 and o.la("dvol", "BTC", inapoi_s=3600) == 56.0 and o.la("dvol", "BTC", cel_mult_s=600) is None and o.la("dvol", "BTC", cel_mult_s=2000) == 59.0
    v = o.vector("kraken_pozitii")
    assert np.isnan(v[[0, 2]]).all() and v[1] == 1e7
    t, x = o.serie("dvol", "BTC", ore=1)
    assert t.tolist() == [T0 - 7200 + 600 * i for i in range(7, 10)] and x.tolist() == [57, 58, 59]
    assert [e["titlu"] for e in o.evenimente()] == ["veche"] and o.evenimente(feluri=["anunț"]) == []
    o.la_zi(T0 + 60)
    assert o.la("dvol", "BTC") == 99.0 and [e["titlu"] for e in o.evenimente()] == ["veche", "nouă"] and 0 < o.zile < .2 and o.eroare is None


def test_seriile_vechi_se_raresc():
    """O serie scrisă la minut, 45 de zile: în memorie rămân ultimele două zile întregi și câte o cifră la cinci minute mai în urmă; la clipele din cinci în cinci minute răspunsul e același."""
    g, n = np.random.default_rng(2), 45 * 1440
    t = T0 - 60 * n + 60 * np.arange(n) + g.integers(-20, 20, n)
    v = g.normal(size=n)
    S, tot = Vi._Serie([(int(a), None, float(b)) for a, b in zip(t[:n // 2], v[:n // 2])]), Vi._Serie()
    for a, b in zip(t[n // 2:].tolist(), v[n // 2:].tolist()):
        S.adauga(a, b)
    S._strange()
    assert S.n < 2 * 1440 + 41 * 288 and len(S.t) < 1.3 * S.n + 64 and S.t[S.n - 1] == t[-1] and S.t[0] > t[-1] - 41 * 86400
    for u in (T0 // 300 * 300 - g.integers(0, 39 * 288, 400) * 300).tolist() + (T0 - g.integers(0, 2 * 1440 - 5, 100) * 60).tolist():
        assert S.la(u) == v[np.searchsorted(t, u, "right") - 1]
    rar = Vi._Serie([(T0 - 86400 * i, None, float(i)) for i in range(30, 0, -1)])
    rar._strange()
    assert rar.n == 30 and tot.la(T0) is None and rar.la(T0 - 86400 * 7) == 7.0      # o serie zilnică nu pierde nimic


def test_minutul_kraken():
    """Intrările contului curajos se pun pe lista de piețe a straturilor, numai dacă sunt chiar din minutul cerut."""
    d = TMP / "curajos"
    d.mkdir()
    o = Vi.OrdineVii(d, ["PF_BTCUSD", "PF_ETHUSD", "PF_EURUSD"])
    assert o.la(T0) is None and "nu a scris" in o.eroare
    X = np.arange(3 * 2 * 4, dtype="f4").reshape(3, 2, 4)
    np.savez(d / "ordine_minut.npz", t=T0, piete=np.array(["PF_ETHUSD", "PF_XUSD", "PF_BTCUSD"]), X=X, ok=np.array([1, 1, 0], "u1"))
    x, ok = o.la(T0)
    assert (x[1] == X[0]).all() and (x[0] == X[2]).all() and np.isnan(x[2]).all() and ok.tolist() == [False, True, False] and o.la(T0 + 60) is None and o.eroare


# ---------- trecerea ----------
def creier_fals(id_, intrari, h=(0, 1, 2, 3, 4), samanta=0, meta=None):
    g = np.random.default_rng(samanta)
    retele = []
    for _ in range(2):
        W = R.retea_noua(g, len(intrari), (8,), 2 * len(h))
        W[-1] = (g.normal(size=W[-1][0].shape).astype("f4") * .1, W[-1][1])
        retele.append(W)
    return R.creier(id_, "simt", {"propriu": R.parte(intrari, ["a"] * len(intrari), np.zeros(len(intrari)), np.ones(len(intrari)), retele, h=h)}, **(meta or {}))


def simt(id_, f, nume=("x1", "x2")):
    return types.SimpleNamespace(ID=id_, CE="probă", INTRARI={"propriu": list(nume)}, BARE=0, intrari=f)


def clipa(M=4, t=T0):
    c = types.SimpleNamespace(t=t, M=M, piete=piete()[:M], clasa=K.clase(piete()[:M]), s=np.full((M, 5), .01, "f4"), beta=np.full((M, 5), np.nan, "f4"), sf=np.full((M, 5), np.nan, "f4"))
    return c


def test_trecerea():
    """Un simț = un fișier și un model. Fără model: „învață”; căzut sau fără date: ok = 0 și motivul, restul merge; un model nou intră din mers; unul făcut pentru alte intrări e refuzat."""
    d, jurnal, x = TMP / "trecere", [], np.array([[.1, .2], [.3, np.nan], [1, -1], [0, 0]], "f4")
    stari = {"cade": True}

    def cade(c):
        if stari["cade"]:
            raise RuntimeError("stricat")
        return {"X": x, "ok": np.ones(4)}
    M = {"grafic": simt("grafic", lambda c: {"X": x, "ok": np.array([1, 1, 0, 1])}), "ordine": simt("ordine", cade), "lume": simt("lume", lambda c: None), "burse": simt("burse", lambda c: {"X": x, "ok": np.ones((4, 5)), "varsta": np.array([0, 90, 0, 0])})}
    leg = types.SimpleNamespace()
    T = Tr.Trecere(d, 4, M, leg, {}, jurnal.append)
    E = T.treci(clipa())
    assert not E["S"]["ok"].any() and E["L"] == {} and {c.id: c.stare for c in T.simturi} == {"grafic": "neinvatat", "ordine": "neinvatat", "burse": "neinvatat", "multime": "lipseste", "evenimente": "lipseste", "lume": "neinvatat"}
    for i, h in (("grafic", range(5)), ("ordine", (0, 1, 2)), ("lume", range(5)), ("burse", range(5))):
        R.salveaza(d / f"{i}.npz", creier_fals(i, ["x1", "x2"], h, samanta=len(i)))
    c = clipa()
    E = T.treci(c)
    S, ix = E["S"], {i: k for k, i in enumerate(K.SIMTURI)}
    assert S["m"].shape == (6, 4, 5) and S["ok"][ix["grafic"]].all(1).tolist() == [True, True, False, True] and (S["m"][ix["grafic"], 2] == 0).all()
    assert {q.id: q.stare for q in T.simturi if q.modul} == {"grafic": "gandeste", "ordine": "eroare", "lume": "fara_date", "burse": "gandeste"} and sum("stricat" in m for m in jurnal) == 1
    assert c.varsta[ix["burse"]].tolist() == [0, 90, 0, 0] and np.isnan(c.varsta[ix["ordine"]]).all() and np.array_equal(c.varsta[ix["grafic"]], [0, 0, np.nan, 0], equal_nan=True)
    m, ls, _ = R.calculeaza(R.incarca(d / "grafic.npz"), x, np.ones(4), beta=c.beta, s=c.s, sf=c.sf)
    assert np.allclose(m[[0, 1, 3]], S["m"][ix["grafic"]][[0, 1, 3]]) and np.allclose(ls[[0, 1, 3]], S["ls"][ix["grafic"]][[0, 1, 3]])
    stari["cade"] = False
    T.treci(clipa())
    assert T.simturi[ix["ordine"]].stare == "gandeste" and T.simturi[ix["ordine"]].text == "" and sum("stricat" in m for m in jurnal) == 1
    v = T.treci(clipa())["S"]["ok"][ix["ordine"]]
    assert v[:, :3].all() and not v[:, 3:].any()             # „ordine” nu are voie să vorbească despre 4 ore și o zi
    sha = T.simturi[0].sha
    R.salveaza(d / "grafic.npz", creier_fals("grafic", ["x1", "x2"], samanta=99))
    T.treci(clipa())
    assert T.simturi[0].sha != sha and T.simturi[0].stare == "gandeste"
    R.salveaza(d / "grafic.npz", creier_fals("grafic", ["alta", "x2"]))
    E = T.treci(clipa())
    assert T.simturi[0].stare == "neinvatat" and "alte intrări" in T.simturi[0].text and not E["S"]["ok"][0].any()
    (d / "grafic.npz").unlink()
    T.treci(clipa())
    assert T.simturi[0].stare == "neinvatat"


def test_ordinele():
    """Simțul „Ordinele”: din cele două fețe ale fiecărei piețe ies diferența și suma; oglindită, piața dă aceeași sumă și diferența cu semn schimbat; factorul se uită numai la lista fixă; fără minutul
    Kraken tace; pe o piață din care nu a învățat, la fel."""
    from pariuai.creiere import intrari as I
    from pariuai.straturi.simturi import ordine as O
    g, M = np.random.default_rng(2), 6
    X = g.normal(size=(M, 2, I.D)).astype("f4")
    ix = {n: O.PROPRIU.cod.index(n) for n in O.PROPRIU.cod}
    x, y = O.propriu(X), O.propriu(X[:, ::-1])
    k = len(O.PERECHI)
    assert x.shape == (M, len(O.PROPRIU)) and np.allclose(x[:, :k], -y[:, :k]) and np.allclose(x[:, k:2 * k], y[:, k:2 * k])
    assert np.allclose(x[:, ix["val_n5_dif"]], X[:, 1, I.IX["val_n5"]] - X[:, 0, I.IX["val_n5"]]) and np.allclose(x[:, ix["dez5"]], -X[:, 0, I.IX["dez5"]]) and np.allclose(x[:, ix["misc5"]], X[:, 0, I.IX["misc5"]])
    # pe intrări adevărate (făcute de Colector), semnele spun ce trebuie: numai cumpărări grăbite, prețul urcă
    col = I.Colector(I.fisa_piete(["PF_XBTUSD", "PF_FETUSD"], {"PF_XBTUSD": "monede", "PF_FETUSD": "monede"}, ["PF_XBTUSD", "PF_FETUSD"]))
    col.pune_trecut(np.zeros((2, 18)))
    T, R_ = T0 // 60 * 60, None
    for i in range(80):
        p = 100 * (1 + 1e-4 * i)
        R_ = col.minut(T + 60 * i, {s: (p, 0.0, 6.0, 5.0, 1e-5, 1e7) for s in ("PF_XBTUSD", "PF_FETUSD")}, p, p)
        for s in ("PF_XBTUSD", "PF_FETUSD"):
            for q in range(3):
                col.tranzactie(s, (T + 60 * i + 10 * q) * 1000, 1, p * (1 + 1e-3 * (q == 2)), 5000.0, p, False)
    v = O.propriu(R_)[1]
    assert all(v[ix[n]] > 0 for n in ("val_n5_dif", "usd_n1_dif", "dez5", "dez60", "misc5", "misc60", "fin_primita")), {n: float(v[ix[n]]) for n in ("val_n5_dif", "usd_n1_dif", "dez5", "dez60", "misc5", "misc60", "fin_primita")}
    P = [{"simbol": s, "clasa": q} for s, q in (("PF_FETUSD", "moneda"), ("PF_NOUUSD", "moneda"), ("PF_NVDAXUSD", "actiune"), ("PF_XAGUSD", "marfa"), ("PF_TAOUSD", "moneda"), ("PF_SEIUSD", "moneda"))]
    c = types.SimpleNamespace(piete=P, clasa=K.clase(P), ordine=(X, np.array([1, 1, 1, 1, 1, 0], bool)))
    d = O.intrari(c)
    F, fx = d["Xf"], {n: O.FACTOR.cod.index(n) for n in O.FACTOR.cod}
    assert d["ok"].tolist() == [True] * 5 + [False] and F.shape == (4, len(O.FACTOR)) and np.isfinite(F).all()
    assert np.isclose(F[0, fx["f_medie_dez5"]], -X[[0, 4], 0, I.IX["dez5"]].mean()) and np.isclose(F[1, fx["f_medie_misc5"]], X[2, 0, I.IX["misc5"]]) and (F[1, :fx["f_medie_dez1"]] == F[3, :fx["f_medie_dez1"]]).all()      # nici cea nouă, nici cea fără date
    assert np.isclose(F[0, fx["f_btc5"]], np.median(X[[0, 2, 3, 4], 0, I.IX["btc5"]])) and O.intrari(types.SimpleNamespace(ordine=None)) is None and np.isnan(O.factor(X, np.zeros(6), c.clasa, np.ones(6, bool))).all()
    dd = TMP / "ordine_modele"
    dd.mkdir()
    n = {"propriu": len(O.PROPRIU), "factor": len(O.FACTOR)}
    parti = {}
    for q in n:
        W = R.retea_noua(g, n[q], (8,), 6)
        W[-1] = (g.normal(size=W[-1][0].shape).astype("f4") * .1, W[-1][1])
        parti[q] = R.parte(O.INTRARI[q], ["a"] * n[q], np.zeros(n[q]), np.ones(n[q]), [W], h=(0, 1, 2))
    R.salveaza(dd / "ordine.npz", R.creier("ordine", "simt", parti, piete=["PF_FETUSD", "PF_XAGUSD", "PF_SEIUSD"]))
    TT = Tr.Trecere(dd, M, {"ordine": O}, types.SimpleNamespace(), {}, print)
    c.t, c.M, c.s, c.beta, c.sf = T0, M, np.full((M, 5), .01), np.ones((M, 5)), np.full((M, 5), .01)
    ok = TT.treci(c)["S"]["ok"][K.SIMTURI.index("ordine")]
    assert ok[[0, 3], :3].all() and ok.sum() == 6, (TT.simturi[1].stare, TT.simturi[1].text, ok.sum())


def test_contul_curajos_scrie_minutul():
    """Contul curajos scrie intrările minutului pentru straturi, numai când ele există; exact cele pe care le folosesc creierele plasei."""
    import test_curajos as cu
    d = cu.dosar()
    C = cu.CeasFals(cu.T0 // 3600000 * 3600000 + 1800000)
    pi = {s: cu.piata(s) for s in ("PF_FETUSD", "PF_XBTUSD")}
    for p in pi.values():
        p.date_bune = True
    P = cu.Proces(d / "curajos", piete=pi, ceas=C, jucatori=())
    P.flux.k_sus = True
    for p in pi.values():
        p.S_studiu, p.S, p.sigma, p.baza = 20., 20., 10., 0.
        P.marimi(p, C.t)

    def minut():
        C.t += 60000
        for p in P.piete.values():
            p.t_marcaj = C.t
        P.secunda(C.t)
        P.minut(C.t)
        P.inv.fir.submit(lambda: None).result()
    minut()
    f = d / "curajos" / "ordine_minut.npz"
    assert not f.exists()
    (d / "straturi").mkdir()
    minut()
    o = Vi.OrdineVii(d / "curajos", ["PF_XBTUSD", "PF_ALTAUSD", "PF_FETUSD"])
    X, ok = o.la(C.t // 1000)
    assert np.array_equal(X[[2, 0]], P.inv.X[[P.inv.simboluri.index(s) for s in ("PF_FETUSD", "PF_XBTUSD")]].astype("f4")) and np.isnan(X[1]).all() and ok.tolist() == [bool(P.inv.bune[P.inv.simboluri.index("PF_XBTUSD")]), False, bool(P.inv.bune[P.inv.simboluri.index("PF_FETUSD")])] and P.n_erori == 0
    P.inchide()


def test_straturile_2_si_3():
    """Legătura primește tot ce au spus simțurile; hotărârea, și ce a spus legătura. O legătură care cade nu ia simțurile cu ea."""
    d, x = TMP / "straturi23", np.ones((4, 2), "f4")
    d.mkdir()
    for i in ("grafic", "legatura_scurta", "legatura_lunga"):
        R.salveaza(d / f"{i}.npz", creier_fals(i, ["x1", "x2"]))
    vazut = {}

    def pas(modele, S, c):
        assert np.isfinite(S["m"]).all() and np.isfinite(S["ls"]).all() and (S["m"][~S["ok"]] == 0).all() and S["ok"].any() and not S["ok"].all()      # un simț care tace nu strică suma celorlalte
        vazut.update(modele=sorted(modele), ok=S["ok"].sum(), varsta=c.varsta.shape)
        if vazut.get("cade"):
            raise ValueError("legătura cade")
        o = {"m": S["m"][0] * .5, "ls": S["ls"][0], "ok": S["ok"][0], "greutati": np.ones((6, 4, 5)) / 6, "incredere": np.full((4, 5), .7), "X": np.arange(12.).reshape(4, 3)}
        return {"legatura_scurta": o, "legatura_lunga": {**o, "incredere": None, "X": None}}

    def plasa(modele, S, L, c):
        return {"mod": vazut.get("mod", "umbra"), "text": "un ordin", "asculta": {"legatura_scurta": np.float32(.7), "legatura_lunga": 0, "alta": 1}, "motive": {1: "nu trece de cost", 3: "nu trece de cost"},
                "randuri": [{"piata": np.int64(0), "parte": 1, "fapta": "asteapta", "pb": np.float32(98.123456), "usd": 500.0, "levier": np.nan, "extra": "x"}, {"piata": 0, "parte": -1, "fapta": "asteapta", "pb": None}]} if L else None
    H = {"plasa": types.SimpleNamespace(NUME="Plasa", pas=plasa), "sageata": types.SimpleNamespace(pas=lambda *a: [])}
    T = Tr.Trecere(d, 4, {"grafic": simt("grafic", lambda c: {"X": x, "ok": np.array([1, 1, 1, 0])})}, types.SimpleNamespace(pas=pas), H, lambda m: None)
    c = clipa()
    E = T.treci(c)
    L = Tr.aduna_legaturile(E["L"], 4)
    assert vazut["modele"] == ["legatura_lunga", "legatura_scurta"] and vazut["varsta"] == (6, 4) and L["ok"][:3].all() and not L["ok"][3].any() and np.allclose(L["m"][:3], .5 * E["S"]["m"][0, :3])
    assert np.allclose(L["incredere"][:3, :3], .7) and (L["incredere"][:3, 3:] == 1).all() and (L["incredere"][3] == 0).all() and {q.id: q.cate for q in T.hotarari} == {"plasa": 1, "sageata": 0}
    b = json.loads(Ec.minut(c, E, T.toate, L))
    assert b["hotarari"] == {"plasa": {"mod": "umbra", "text": "un ordin", "coloane": ["piata", "parte", "fapta", "pb", "usd", "levier", "extra"], "randuri": [[0, 1, "asteapta", 98.123, 500.0, None, "x"], [0, -1, "asteapta", None, None, None, None]],
                                       "motive": {"nu trece de cost": [1, 3]}}, "sageata": {"mod": "umbra", "text": "", "coloane": [], "randuri": [], "motive": {}}}
    # intrările legăturii ajung pe pagină; linia spre hotărâre, numai când hotărârea joacă pe bani
    q = {x.id: x for x in T.legaturi}
    i = json.loads(Ec.intrari(c, q["legatura_scurta"]))
    assert i["X"]["forma"] == [4, 3] and i["Xf"] is None and np.allclose(np.frombuffer(base64.b64decode(i["X"]["b64"]), "<i2").reshape(4, 3) * i["X"]["scara"], np.arange(12.).reshape(4, 3), atol=2e-4) and Ec.intrari(c, q["legatura_lunga"]) is None
    p = types.SimpleNamespace(d=TMP / "fara_noapte", trecere=T, ultimul=E, scor=Sc.Scor(d / "scor.json"), M=4, t_ult=c.t, stare="merge", text=lambda: "", hrana=lambda a: {}, proces=lambda: {})
    linii = lambda: [x for x in Ec.harta(p, c.t)["legaturi"] if x["in"] == "plasa"]
    assert linii() == []
    vazut["mod"] = "bani"
    p.ultimul = T.treci(clipa())
    assert linii() == [{"din": "legatura_scurta", "in": "plasa", "greutate": .7}]
    assert set(b["creiere"]) == {"grafic", "legatura_scurta", "legatura_lunga"} and b["asculta"]["legatura_scurta"]["greutati"]["forma"] == [20, 6]
    vazut["cade"] = True
    E = T.treci(clipa())
    assert E["L"] == {} and E["S"]["ok"][0, 0].all() and {q.id: q.stare for q in T.legaturi} == {"legatura_scurta": "eroare", "legatura_lunga": "eroare", "indoiala": "neinvatat"} and Tr.aduna_legaturile(E["L"], 4) is None


def test_stratul_2_adevarat():
    """Legăturile și îndoiala, cu codul lor adevărat și greutăți la întâmplare: capătul stratului 2 e ce spune îndoiala; fără ea, cele două legături; „cât a avut dreptate fiecare” vine din ce s-a spus pe viu."""
    from pariuai.straturi import indoiala as I, legatura as G
    d, M, g = TMP / "strat2", 4, np.random.default_rng(4)
    d.mkdir()
    x = g.normal(size=(M, 2)).astype("f4")
    ok = np.array([1, 1, 1, 0])
    for i in ("grafic", "burse", "ordine"):
        R.salveaza(d / f"{i}.npz", creier_fals(i, ["x1", "x2"], h=(0, 1, 2) if i == "ordine" else range(5), samanta=len(i)))
    c = clipa(M)
    c.spread, c.beta, c.sf = np.full(M, 8.0), np.full((M, 5), .5, "f4"), np.full((M, 5), .008, "f4")
    Q = Sc.Trecut([*K.SIMTURI, *K.LEGATURI, "indoiala"], M, np.zeros(M, int))
    for i in range(4 * 96):
        Q.adauga(T0 - 900 * (4 * 96 - i), ["a"] * 9, g.normal(0, .05, (9, M, 5)), g.random((9, M, 1)) < .8, c.s, c.beta, c.sf)
    Q.A["r"][:Q.n], Q.A["e"][:Q.n] = g.normal(0, .01, (Q.n, M, 5)), g.normal(0, .001, (Q.n, M))
    c.trecut, c.trecut_legaturi = Q.v(K.SIMTURI), Q.v(K.LEGATURI)
    S0 = {k: np.zeros((6, M, 5), bool if k == "ok" else "f4") for k in ("m", "ls", "ok")}

    def retele(d_, k):
        W = R.retea_noua(g, d_, (8,), k)
        return [[W[0], (g.normal(size=W[1][0].shape).astype("f4") * .3, W[1][1])]]
    for leg, h in K.LEGATURI.items():
        X, nume, grup, om = G.intrari(leg, c.t, c.clasa, c.s, c.beta, c.sf, S0)
        R.salveaza(d / f"{leg}.npz", R.creier(leg, "legatura", {"greutati": R.parte(nume, grup, np.zeros(len(nume)), np.ones(len(nume)), retele(len(nume), 7 * len(h)), h=h, om=om, iesiri=[f"i{j}" for j in range(7 * len(h))])}))
    simturi = {i: simt(i, lambda c: {"X": x, "ok": ok}) for i in ("grafic", "burse", "ordine")}
    T = Tr.Trecere(d, M, simturi, G, {}, lambda m: None)
    E = T.treci(c)
    assert {q.id: q.stare for q in T.legaturi} == dict.fromkeys(K.STRAT2, "gandeste") and set(E["L"]) == set(K.LEGATURI)
    assert T.legaturi[2].regula and set(E["O"]) == {"indoiala"}      # fără model, îndoiala gândește ca observator, după o regulă fixă: capătul stratului 2 nu o ascultă
    L = Tr.aduna_legaturile(E["L"], M)
    assert L["ok"].any(1).tolist() == [True] * 3 + [False] and (L["incredere"][:3] == 1).all() and np.array_equal(L["m"][:, 3:], E["L"]["legatura_lunga"]["m"][:, 3:])
    n = Q.n * M                                              # tabelul: aceeași funcție, chemată o dată pe tot
    v, y = Q.v(K.SIMTURI), (Q.A["r"][:Q.n] - Q.A["e"][:Q.n][..., None]).reshape(n, 5)
    m = np.moveaxis(v["m"], 1, 0).reshape(6, n, 5).astype("f4")
    tot = G.tabel_dreptate({"t": np.repeat(v["t"], M), "clasa": np.tile(c.clasa, Q.n), "r0": y, "s": np.tile(c.s, (Q.n, 1))}, {"m": np.nan_to_num(m), "ok": np.isfinite(m)})
    assert c.dreptate["zile"].tolist() == tot["zile"].tolist() and np.allclose(c.dreptate["sume"], tot["sume"], rtol=1e-4, atol=1e-6)
    # media scoasă din fiecare părere, dusă pe pagină: din ea și din greutăți se reface suma legăturii
    P0, me = T.legaturi[0].C["parti"]["greutati"], np.asarray(E["L"]["legatura_scurta"]["medii"])
    assert me.shape == (6, 5, 4) and np.allclose(me, 0)      # patru zile: încă nu se crede nicio medie
    for i in range(12 * 96):                                 # trei săptămâni mai încolo, „grafic” zice de zile întregi SHORT la toate
        m9 = g.normal(0, .01, (9, M, 5))
        m9[0] -= .2
        Q.adauga(T0 + 900 * i, ["a"] * 9, m9, np.ones((9, M, 5), bool), c.s, c.beta, c.sf)
    c2 = clipa(M, T0 + 900 * 12 * 96)
    c2.spread, c2.beta, c2.sf, c2.trecut, c2.trecut_legaturi = c.spread, c.beta, c.sf, Q.v(K.SIMTURI), Q.v(K.LEGATURI)
    E4 = T.treci(c2)
    d4 = E4["L"]["legatura_scurta"]
    me = np.asarray(d4["medii"])
    assert -.21 < me[0, :, c.clasa[0]].mean() < -.1 and np.abs(me[1:]).max() < .06
    y4 = R.brut(P0, d4["X"])[:, :18].reshape(M, 6, 3).transpose(1, 0, 2)
    cc = np.where(E4["S"]["ok"][:, :, :3], np.exp(np.clip(y4, -8, 3)), 0)
    mm = P0["a"] * (cc * (E4["S"]["m"][:, :, :3] - np.moveaxis(me[:, :3][:, :, c.clasa], 1, 2))).sum(0) + P0["b"]
    assert np.allclose(mm[:3], d4["m"][:3, :3], atol=1e-6) and np.allclose(json.loads(Ec.minut(c2, E4, T.toate, None))["asculta"]["legatura_scurta"]["medii"], me, atol=1e-6)
    X, nume, grup, om = I.intrari(c.t, c.clasa, c.s, c.beta, c.sf, S0, I._impreuna({}, M))
    R.salveaza(d / "indoiala.npz", R.creier("indoiala", "indoiala", {"incredere": R.parte(nume, grup, np.zeros(len(nume)), np.ones(len(nume)), retele(len(nume), 10), om=om, iesiri=[f"i{j}" for j in range(10)])}))
    E2 = T.treci(c)
    L2 = Tr.aduna_legaturile(E2["L"], M)
    assert T.legaturi[2].stare == "gandeste" and T.legaturi[2].cate == 3 and c.dreptate_legaturi["sume"].shape[1] == 1 and ((L2["incredere"][:3] > 0) & (L2["incredere"][:3] < 1)).all()
    assert np.allclose(L2["m"], L2["incredere"] * L["m"], atol=1e-6) and np.abs(L2["m"]).max() > 0 and (np.abs(L2["m"]) <= np.abs(L["m"])).all()      # semnul nu se schimbă, tăria numai scade
    I.pas, bun = lambda *a: 1 / 0, I.pas
    try:
        E3 = T.treci(c)
    finally:
        I.pas = bun
    assert T.legaturi[2].stare == "eroare" and T.legaturi[0].stare == "gandeste" and np.array_equal(Tr.aduna_legaturile(E3["L"], M)["m"], L["m"])      # îndoiala cade: legăturile rămân
    b = json.loads(Ec.minut(c, E2, T.toate, L2))
    assert set(b["creiere"]) == {"grafic", "burse", "ordine", "legatura_scurta", "legatura_lunga", "indoiala"} and set(b["asculta"]) == set(K.LEGATURI)


def test_dreptatea_pe_zile():
    """Tabelul din care legătura află cât a avut dreptate fiecare simț: ținut la zi din sfert în sfert de oră, dă același lucru ca socotit o dată din tot ce s-a spus."""
    M, g, cereri = 3, np.random.default_rng(5), []

    def tabel(T, S):
        assert T["clasa"].shape == T["t"].shape and (T["clasa"].reshape(-1, M) == [0, 1, 0]).all()
        z = np.unique(T["t"] // K.ZI)
        cereri.append(len(z))
        y = T["r0"] / T["s"]
        return {"zile": z, "sume": np.stack([[(np.where(S["ok"][i], S["m"][i] * np.nan_to_num(y), 0) * (T["t"] // K.ZI == d)[:, None]).sum(0) for i in range(6)] for d in z])}

    def lipeste(A, B):
        q = ~np.isin(A["zile"], B["zile"])
        z, x = np.concatenate([A["zile"][q], B["zile"]]), np.concatenate([A["sume"][q], B["sume"]])
        return {"zile": z[np.argsort(z)], "sume": x[np.argsort(z)]}
    leg = types.SimpleNamespace(tabel_dreptate=tabel, lipeste_tabele=lipeste)
    Q, D = Sc.Trecut([*K.SIMTURI, *K.LEGATURI], M, [0, 0, 0]), Tr.Dreptate(leg)
    cl = np.array([0, 1, 0])
    assert D(Q.v(K.SIMTURI), cl) is None and Tr.Dreptate(types.SimpleNamespace())(Q.v(K.SIMTURI), cl) is None
    x = T0 // K.ZI * K.ZI
    pret = lambda t: np.sin(np.asarray(t)[..., None] / 7e4 + np.arange(M))
    for i in range(1, 6 * 96, 5):
        t = x + 900 * i
        m = g.normal(0, .05, (8, M, 5)).astype("f4")
        Q.adauga(t, ["a"] * 8, m, g.random((8, M, 5)) < .8, np.full((M, 5), .01), np.zeros((M, 5)), np.full((M, 5), .01))
        n = Q.n                                              # ce a urmat, unde orizontul s-a încheiat
        for h in range(5):
            q = Q.t[:n] + K.H_S[h] <= t
            Q.A["r"][:n][q, :, h] = pret(Q.t[:n][q] + K.H_S[h]) - pret(Q.t[:n][q])
        Q.A["e"][:n] = pret(Q.t[:n] + 60) - pret(Q.t[:n])
        T = D(Q.v(K.SIMTURI), cl)
        assert D(Q.v(K.SIMTURI), cl) is T                        # aceeași clipă: nu se socotește de două ori
    tot = Tr.Dreptate(leg)(Q.v(K.SIMTURI), cl)
    assert T["zile"].tolist() == tot["zile"].tolist() and len(tot["zile"]) == 6 and np.allclose(T["sume"], tot["sume"]) and set(cereri) == {1}
    assert np.abs(tot["sume"][:-1]).min() > 0 and (tot["sume"][-1][:, 4] == 0).all()      # ultima zi: ce urmează în 24 de ore încă nu se știe


def test_cifra_cu_unitatea_ei():
    """`valoare`: fiecare intrare a „Ordinelor” are forma ei; din diferență și sumă ies înapoi cumpărările și vânzările; unitățile ajung pe pagină lângă numele intrărilor."""
    from pariuai.straturi.simturi import ordine as O
    X = np.abs(np.random.default_rng(1).normal(0, 2, (7, 2, len(O.I.NUME)))).astype("f4")
    P = O.propriu(X)
    fel = {"exp": 3, "ln1p": 3, "lin": 3, "semn": 3, "raport": 3, "scor": 3, "miscare": 3, "spread": 4, "da_nu": 1, "ora": 1, "zi": 1}
    for parte, L in O.LISTE.items():
        assert set(O.VALORI[parte]) == set(L.cod)
        for n, v in O.VALORI[parte].items():
            assert (v[0] == "doua" and len(v) == 6 and v[2] in L.cod and v[3] in L.cod and n in v[2:4] and len(v[1]) == fel[v[1][0]]) or len(v) == fel[v[0]], (n, v)
    for n in ("adanc_n15", "lichid_n60", "piete_n5"):
        d, s = (P[:, O.PROPRIU.cod.index(x)] for x in O.VALORI["propriu"][n + "_dif"][2:4])
        assert np.allclose((s + d) / 2, X[:, 1, O.I.IX[n]], atol=1e-5) and np.allclose((s - d) / 2, X[:, 0, O.I.IX[n]], atol=1e-5)      # coloana SHORT = cumpărările
    d = TMP / "unitati"
    (d / "modele").mkdir(parents=True)
    R.salveaza(d / "modele" / "ordine.npz", creier_fals("ordine", O.PROPRIU.cod, h=(0, 1, 2)))
    T = Tr.Trecere(d / "modele", 4, {"ordine": O}, types.SimpleNamespace(VALORI={"greutati": {"ln_s": ("exp", .6738, "%")}, "incredere": {"cate5": ("lin", 1, "simțuri")}}), {}, lambda m: None)
    J = json.loads(Ec.raspuns_retea(d, "ordine")[1])
    assert not any("valoare" in q for q in J["parti"]["propriu"]["intrari"])
    Ec.scrie(d / "valori.json", Ec._json(Ec.valori(T)))
    V, J = json.loads((d / "valori.json").read_bytes())["valori"], json.loads(Ec.raspuns_retea(d, "ordine")[1])
    assert set(V) == {"ordine", "legatura_scurta", "legatura_lunga", "indoiala"} and V["legatura_scurta"] == {"greutati": {"ln_s": ["exp", .6738, "%"]}} and V["indoiala"] == {"incredere": {"cate5": ["lin", 1, "simțuri"]}} and all(q["valoare"] == O.VALORI["propriu"][q["nume"]] for q in J["parti"]["propriu"]["intrari"])


# ---------- dovada ----------
def test_dovada_vie():
    """Ce s-a spus se păstrează; se judecă numai după ce orizontul s-a încheiat; un creier care știe ceva se vede, unul care aruncă banul nu; un model nou începe de la zero; o repornire nu judecă de două ori."""
    d, M, g = TMP / "dovada", 12, np.random.default_rng(3)
    sim = [f"PF_{j}USD" for j in range(M)]
    cinci = V.Cinci(M)
    zi0, n = T0 // 86400 * 86400 - 10 * 86400, 9 * 96
    cinci.pana((zi0 + 11 * 86400) // 300)
    c = np.cumsum(g.normal(0, 1e-3, (11 * 288 + 1, M)), 0)
    cinci.pune(np.arange(zi0 // 300 - 1, zi0 // 300 + 11 * 288), {"c": np.rint(c * 1e6).astype("i4"), "ok": np.full((11 * 288 + 1, M), 5, "u1")})
    I, T, S = Sc.Iesiri(d / "iesiri", sim), Sc.Trecut(["grafic", "lume"], M, np.zeros(M, int)), Sc.Scor(d / "scor.json")
    s = np.sqrt(np.array(K.ORIZONTURI) / 5) * 1e-3 * np.ones((M, 1))
    judecate = 0
    for i in range(n):
        t = zi0 + 900 * i
        k = i * 3
        r = np.stack([c[k + h // 5] - c[k] for h in K.ORIZONTURI], 1) / s
        m = np.stack([.5 * r + g.normal(0, 1.5, r.shape), g.normal(0, 1, r.shape)])
        ok = np.ones((2, M, 5), bool)
        ok[1, :, :2] = False                                 # „lume” nu vorbește despre 5 și 15 minute
        sha = ["a" * 64, "b" * 64 if i < n // 2 else "c" * 64]
        I.scrie(t, list(zip(("grafic", "lume"), sha)), m, np.zeros_like(m), ok, s, s, s)
        T.adauga(t, sha, m, ok, s, s, s)
        T.completeaza(cinci, t)
        judecate += S.judeca(T, t)
    S.scrie()
    F = {x["orizont"]: x for x in S.fisa("grafic", "a" * 64)}
    assert set(F) == set(K.ORIZONTURI) and F[5]["zile"] == 9 and F[5]["dreptate_pct"] > 56 and F[5]["sigur_pct"] > F[5]["dreptate_pct"] and F[5]["t"] > 5 and F[5]["dovada"] == "bună" and (n - 1) * M - 30 < F[5]["cazuri"] <= (n - 1) * M, F[5]
    L = S.fisa("lume")
    assert [x["orizont"] for x in L] == [60, 240, 1440] and abs(L[0]["dreptate_pct"] - 50) < 4 and L[0]["zile"] == 5 and S.C["lume"]["sha"] == "c" * 16 and len(S.C["lume"]["inainte"]) == 1 and S.fisa("lume", "x" * 64) == []
    v = T.v(["grafic"])
    assert v["m"].shape == (n, 1, M, 5) and np.isfinite(v["r"][:-96]).all() and np.isnan(v["r"][-1]).all() and not v["r"].flags.writeable
    f = np.nansum(v["r"][5, :, 0] / s[:, 0]) / (1 / s[:, 0]).sum()
    assert np.allclose(v["f"][5, :, 0], f, atol=1e-7)
    # zilele încheiate într-un fișier; repornirea reface trecutul și nu mai judecă nimic
    assert I.inchide_zile(zi0 + 9 * 86400) == 9 and len(list((d / "iesiri").glob("*.npz"))) == 10 and not I._zile()      # ziua în care s-a schimbat un model are două fișiere
    T2, S2 = Sc.Trecut(["grafic", "lume"], M, np.zeros(M, int)), Sc.Scor(d / "scor.json")
    T2.reia(I, sim, zi0 + 900 * n)
    T2.completeaza(cinci, zi0 + 900 * (n - 1))
    assert T2.n == T.n and (T2.sha[:n] == T.sha[:n]).all() and np.array_equal(np.nan_to_num(T2.A["m"][:n]), np.nan_to_num(T.A["m"][:n])) and np.allclose(np.nan_to_num(T2.A["r"][:n]), np.nan_to_num(T.A["r"][:n]))
    assert S2.judeca(T2, zi0 + 900 * (n - 1)) == 0 and S2.fisa("grafic") == S.fisa("grafic")
    T3 = Sc.Trecut(["lume", "grafic"], 2, np.zeros(2, int))      # altă ordine a creierelor, altă listă de piețe
    T3.reia(I, [sim[7], "PF_NOUUSD"], zi0 + 900 * n)
    assert np.array_equal(T3.A["m"][:n, 1, 0], T.A["m"][:n, 0, 7]) and np.isnan(T3.A["m"][:n, :, 1]).all()


def test_saritura_ultimei_tranzactii():
    """Ultima tranzacție cade când pe prețul de cumpărare, când pe cel de vânzare. Un creier care știe numai atât ar avea dreptate judecat de la t; cu intrare la un minut după t, nu mai are."""
    M, n, g = 20, 6 * 96, np.random.default_rng(8)
    zi0, B = T0 // 86400 * 86400 - 10 * 86400, 7 * 288
    mij = np.cumsum(g.normal(0, 2e-4, (5 * B + 1, M)), 0)    # mijlocul, din minut în minut
    p = mij + 4e-4 * g.choice([-1, 1], mij.shape)            # ultima tranzacție a fiecărui minut
    c, dupa = p[:-1:5], p[1::5]                              # la fiecare cinci minute; un minut mai târziu
    cinci = V.Cinci(M)
    cinci.pana((zi0 + 8 * 86400) // 300)
    e = np.zeros((B, M))
    e[1:] = (dupa - c)[:-1]                                  # bara care începe la t: deschiderea și primul ei minut
    o = np.rint(e * .4 * 1e5)
    cinci.pune(np.arange(zi0 // 300 - 1, zi0 // 300 - 1 + B), {"c": np.rint(c * 1e6).astype("i4"), "ok": np.full((B, M), 5, "u1"), "o": o.astype("i2"), "m1": (np.rint(e * 1e5) - o).astype("i2")})
    T, S, s = Sc.Trecut(["grafic"], M, np.zeros(M, int)), Sc.Scor(TMP / "saritura.json"), np.sqrt(np.array(K.ORIZONTURI)) * 4e-4 * np.ones((M, 1))
    for i in range(n):
        m = (mij[::5][3 * i] - c[3 * i])[None, :, None] / s[None]      # știe unde e mijlocul față de ultima tranzacție, nimic altceva
        T.adauga(zi0 + 900 * i, ["a"], m, np.ones((1, M, 5), bool), s, s, s)
    T.completeaza(cinci, zi0 + 900 * n + 90000)
    assert np.allclose(T.A["e"][:n], (dupa - c)[:3 * n:3], atol=1.1e-5) and S.judeca(T, zi0 + 900 * n + 90000) == 5 * n
    x = S.fisa("grafic")[0]
    de_la_t = np.mean([np.corrcoef(T.A["m"][i, 0, :, 0], T.A["r"][i, :, 0])[0, 1] for i in range(n)])
    assert x["orizont"] == 5 and de_la_t > .35 and abs(x["dreptate_pct"] - 50) < 1.5 and abs(x["legatura"]) < .03 and x["dovada"] == "prea devreme", (de_la_t, x)


def test_masura_scorului():
    """Cifrele unei clipe: direcția, partea cea mai sigură, legătura; zilele, nu rândurile, fac dovada."""
    m, y = np.array([1, -2, .1, np.nan, 0, 3.]), np.array([1, -1, -1, 1, 1, np.nan])
    v = Sc.masoara(m, y)
    assert v[:4] == [3, 2, 1, 1] and v[9] == 4
    assert Sc.pe_zile([.5]) == (.5, None, None) and Sc.pe_zile([None, None])[0] is None
    a, e, t = Sc.pe_zile([.1, -.1, .1, -.1] * 5)
    assert abs(a) < 1e-12 and abs(t) < 1e-9 and 0 < e < .05
    g = np.random.default_rng(0)
    x = g.normal(size=5000)
    y = .1 * x + g.normal(size=5000)
    assert abs(Sc.corelatie(Sc.masoara(x, y)) - np.corrcoef(x, y)[0, 1]) < 1e-9


# ---------- citirea și ecranul ----------
def test_citirea_pentru_cont():
    """`citire.acum()`: None fără fișier sau când e vechi; altfel cifrele, cu piețele după nume."""
    d = TMP / "citire"
    assert citire.acum(d) is None
    L = {"m": np.full((2, 5), .2), "ls": np.zeros((2, 5)), "ok": np.array([[1] * 5, [0] * 5]), "incredere": np.full((2, 5), .5)}
    citire.scrie(d, T0, ["PF_BTCUSD", "PF_ETHUSD"], L, np.full((2, 5), .01))
    a = citire.acum(d, ceas=lambda: T0 + 30)
    assert a.t == T0 and a.ix["PF_ETHUSD"] == 1 and not a.dovedit and a.pb(1, 15) is None and np.allclose(a.pb(0, 15), (20, 100), rtol=1e-5) and a.ok.tolist() == [[True] * 5, [False] * 5]
    assert citire.acum(d, ceas=lambda: T0 + 600) is None and citire.acum(d, ceas=lambda: T0 + 31) is a


def test_parerea_scrisa_pentru_cont():
    """`parere.npz`: ce spune ieșirea în fiecare minut, pentru contul curajos; când ieșirea cade sau n-are model, fișierul rămâne cel vechi, cu clipa lui."""
    C, spune = Ceas(T0 + 30), {}

    def pas(modele, S, L, c):
        if spune.get("cade"):
            raise ValueError("ieșirea cade")
        return {"mod": "umbra", "text": "", "randuri": [], "mu_pb": np.array([3.5, -1.25, 0.0, 9.0]), "ok": np.array([True, True, True, False])}
    p = proces("parere", C, None, simturi={}, hotarari={"iesirea": types.SimpleNamespace(pas=pas)})
    citeste = lambda: {k: v.tolist() for k, v in np.load(p.d / "parere.npz", allow_pickle=False).items()}
    p.pas(T0)
    a = citeste()
    assert a["versiune"] == 1 and a["t"] == T0 and a["piete"] == p.simboluri and a["mu"] == [3.5, -1.25, 0.0, 9.0] and a["ok"] == [1, 1, 1, 0] and a["model"] == ""
    R.salveaza(p.trecere.d / "iesirea.npz", creier_fals("iesirea", ["x1", "x2"]))
    p.pas(T0 + 60)
    assert citeste()["t"] == T0 + 60 and citeste()["model"] == p.trecere.hotarari[0].sha[:12]
    spune["cade"] = True
    p.pas(T0 + 120)
    assert citeste()["t"] == T0 + 60
    # forma nouă a ieșirii: m, ls, ok pe orizonturi; contul primește tot un `ok` pe piață, iar părerea se păstrează ca a oricărui creier, ca să fie judecată pe viu
    ok5 = np.zeros((4, 5), bool)
    ok5[[0, 2], 3] = True
    p.trecere.hotarari[0].modul = types.SimpleNamespace(pas=lambda *a: {"mod": "umbra", "randuri": [], "mu_pb": np.array([3.5, 0, 0, 0]), "m": np.where(ok5, .1, 0), "ls": np.zeros((4, 5)), "ok": ok5})
    p.pas(T0 + 900)
    x = list(p.iesiri.citeste(T0, T0 + 901))[-1]
    i = x["creiere"].tolist().index("iesirea")
    assert citeste()["ok"] == [1, 0, 1, 0] and x["t"].tolist() == [T0 + 900] and np.array_equal(x["ok"][0, i] != 0, ok5) and abs(x["m"][0, i, 2, 3] - .1) < 1e-4 and str(x["sha"][i]) == p.trecere.hotarari[0].sha[:16]
    p.inchide()


def test_modelele_pleaca_odata_cu_codul():
    """Modelele din pachet ajung singure în date la pornire; o versiune nouă a codului le înlocuiește pe cele venite din cod, nu pe unul crescut pe calculator. Un model de strat 3 livrat cu codul se
    folosește și fără amprenta intrărilor; același fișier schimbat cu un octet, nu."""
    P, d, jurnal = TMP / "pachet", TMP / "modele_livrate", []
    (P / "modele").mkdir(parents=True)
    (P / "hotarare" / "modele").mkdir(parents=True)
    R.salveaza(P / "modele" / "grafic.npz", creier_fals("grafic", ["x1", "x2"]))
    R.salveaza(P / "hotarare" / "modele" / "iesirea.npz", {**creier_fals("iesirea", ["x1", "x2"]), "fel": "hotarare"})
    aduce = lambda: Tr.aduce_modelele(d, P, jurnal.append)
    assert sorted(aduce()) == ["grafic", "iesirea"] and aduce() == [] and (d / "grafic.npz").read_bytes() == (P / "modele" / "grafic.npz").read_bytes()
    R.salveaza(P / "modele" / "grafic.npz", creier_fals("grafic", ["x1", "x2"], samanta=1))      # cod nou, creier nou
    assert aduce() == ["grafic"] and (d / "grafic.npz").read_bytes() == (P / "modele" / "grafic.npz").read_bytes() and jurnal == []
    R.salveaza(d / "grafic.npz", creier_fals("grafic", ["x1", "x2"], samanta=2))      # crescut noaptea, pe calculator
    al_lui = (d / "grafic.npz").read_bytes()
    R.salveaza(P / "modele" / "grafic.npz", creier_fals("grafic", ["x1", "x2"], samanta=3))
    assert aduce() == [] and (d / "grafic.npz").read_bytes() == al_lui and len(jurnal) == 1 and "rămâne al lui" in jurnal[0]
    (d / "iesirea.npz").unlink()
    assert aduce() == ["iesirea"]
    # fără amprentă: numai fișierul livrat, întocmai
    f = P / "hotarare" / "modele" / "iesirea.npz"
    with np.load(f) as z:
        x = {k: z[k] for k in z.files if not k.endswith((".fise", ".amprenta"))}
    np.savez(f, **x)
    shutil.copy(f, d / "iesirea.npz")
    bun, Tr.livrate = Tr.livrate, lambda pachet=P: {"iesirea": f}
    try:
        c = Tr.Creier("iesirea", "Ieșirea", 3, types.SimpleNamespace())
        c.incarca(d)
        assert c.C is not None and c.stare == "gandeste"
        x["propriu.med"] = x["propriu.med"] + 1
        np.savez(d / "iesirea.npz", **x)
        os.utime(d / "iesirea.npz", (T0, T0))
        c.incarca(d)
        assert c.C is None and c.stare == "neinvatat" and "se învață din nou" in c.text
        s = Tr.Creier("grafic", "Graficul", 1, simt("grafic", lambda c: None))      # la un simț, amprenta se cere mereu
        shutil.copy(f, d / "grafic.npz")
        s.incarca(d)
        assert s.C is None
    finally:
        Tr.livrate = bun


def test_un_cititor_nu_blocheaza_minutul():
    """Pe Windows un fișier ținut deschis nu se poate înlocui. O clipă: se reia și se scrie. Ținut mult: rămâne cel vechi, cu clipa lui, iar celelalte fișiere ale minutului se scriu; se spune o dată."""
    C, jurnal, tinut, dormit = Ceas(T0 + 30), [], {}, []
    H = {"iesirea": types.SimpleNamespace(pas=lambda modele, S, L, c: {"mod": "umbra", "randuri": [], "mu_pb": np.arange(4.) + c.t % 7, "ok": np.ones(4, bool)})}
    p = proces("blocat", C, None, simturi={}, hotarari=H, noteaza=jurnal.append)
    t_scris = lambda f: int(np.load(p.d / f)["t"]) if f.endswith("npz") else json.loads((p.d / f).read_bytes())["t"]
    bun, somn = K.os.replace, K.time.sleep

    def replace(a, b):
        n = Path(b).name
        if tinut.get(n, 0) > 0:
            tinut[n] -= 1
            raise PermissionError(13, "Access is denied", str(b))
        return bun(a, b)
    K.os.replace, K.time.sleep = replace, dormit.append
    try:
        p.pas(T0)
        tinut["parere.npz"] = 3                              # contul citește chiar atunci: trei încercări, apoi merge
        p.pas(T0 + 60)
        assert t_scris("parere.npz") == T0 + 60 and len(dormit) == 3 and jurnal == [] and p.nescrise == {}
        tinut.update({"parere.npz": 10 ** 9, "minut.json": 10 ** 9})      # ținute la nesfârșit
        dormit.clear()
        p.pas(T0 + 120)
        p.pas(T0 + 180)
        assert t_scris("parere.npz") == T0 + 60 and t_scris("minut.json") == T0 + 60 and t_scris("acum.npz") == T0 + 180 and p.t_ult == T0 + 180
        assert p.nescrise == {"parere.npz": 2, "minut.json": 2} and len(jurnal) == 2 and sum(dormit) < 4 * 2.01      # cel mult două secunde pe fișier
        tinut.clear()
        p.pas(T0 + 240)
        assert t_scris("parere.npz") == t_scris("minut.json") == T0 + 240 and p.nescrise == {}
    finally:
        K.os.replace, K.time.sleep = bun, somn
    t = time.perf_counter()
    for i in range(20):
        citire.scrie_parere(p.d, T0, [f"PF_{j}USD" for j in range(200)], np.arange(200.), np.ones(200), "x")
    assert (time.perf_counter() - t) / 20 < .1               # câteva miimi de secundă: minutul nu așteaptă după el
    print("parere.npz, 200 de piețe: %.1f ms" % (1000 * (time.perf_counter() - t) / 20))
    p.inchide()


def test_ecranul_reface_calculul():
    """Din ce primește pagina (greutăți în base64, intrări în întregi) se reface exact ce a spus creierul; aceleași greutăți se trimit o singură dată."""
    import base64
    d, g = TMP / "ecran", np.random.default_rng(5)
    (d / "modele").mkdir(parents=True)
    C = creier_fals("grafic", [f"x{i}" for i in range(12)], samanta=4)
    R.salveaza(d / "modele" / "grafic.npz", C)
    X = (g.normal(size=(4, 12)) * np.exp(g.normal(size=12) * 2)).astype("f4")
    X[1, 3] = np.nan
    T = Tr.Trecere(d / "modele", 4, {"grafic": simt("grafic", lambda c: {"X": X, "ok": np.ones(4)}, [f"x{i}" for i in range(12)])}, types.SimpleNamespace(), {}, print)
    c = clipa()
    E = T.treci(c)
    Ec.scrie(d / "intrari" / "grafic.json", Ec.intrari(c, T.simturi[0]))
    Ec.scrie(d / "minut.json", Ec.minut(c, E, T.toate))
    cod, corp, antete = Ec.raspuns_retea(d, "grafic")
    J, I = json.loads(corp), json.loads(Ec.raspuns_minut(d, "grafic")[1])
    ia = lambda q: (lambda x: np.where(x == Ec.LIPSA, np.nan, x * np.array(q["scara"])))(np.frombuffer(base64.b64decode(q["b64"]), "<i2").reshape(q["forma"]))
    P, x = J["parti"]["propriu"], ia(I["X"])
    z = np.nan_to_num(np.clip((x - P["med"]) / np.array(P["ab"]), -P["taie"], P["taie"]))
    y = 0
    for retea in P["retele"]:
        h = z
        for l, (W, b) in enumerate(retea):
            W, b = (np.frombuffer(base64.b64decode(q["b64"]), "<f4").reshape(q["forma"]) for q in (W, b))
            h = h @ W + b
            h = np.tanh(h) if l < len(retea) - 1 else h
        y = y + h / len(P["retele"])
    assert cod == 200 and np.abs(y[:, :5] - E["S"]["m"][0]).max() < 1e-3 and np.isnan(x[1, 3])
    mj = json.loads(Ec.raspuns_minut(d)[1])
    q = mj["creiere"]["grafic"]["m"]
    assert np.abs(ia(q).reshape(4, 5) - E["S"]["m"][0]).max() < 1e-3 and mj["t"] == T0
    assert Ec.raspuns_retea(d, "grafic", antete["ETag"])[0] == 304 and Ec.raspuns_retea(d, "lume")[0] == 404 and Ec.raspuns_retea(d, "../x")[0] == 400 and Ec.raspuns_minut(d, "lume")[0] == 404 and Ec.raspuns_minut(TMP / "gol")[1] == b'{"stare":"nepornit"}'


def _legatura_de_pe_pagina(d, leg):
    """Socoteala paginii, numai din ce primește ea (`/minut`, `/minut?id=`, `/retea?id=`), cu formula scrisă în VIU.md. → (greutățile, m, ls, ce a scris aplicația)."""
    def tab(x):
        a = np.frombuffer(base64.b64decode(x["b64"]), "<i2").reshape(x["forma"]).astype(float)
        a[a == -32768] = np.nan
        return a * np.array(x["scara"])
    f32 = lambda x: np.frombuffer(base64.b64decode(x["b64"]), "<f4").reshape(x["forma"]).astype(float)
    J, I, N = json.loads(Ec.raspuns_minut(d)[1]), json.loads(Ec.raspuns_minut(d, leg)[1]), json.loads(Ec.raspuns_retea(d, leg)[1])["parti"]["greutati"]
    M, O, A = len(J["piete"]), J["orizonturi"], J["asculta"][leg]
    x = tab(I["X"])[:, [q["i"] for q in N["intrari"]]]
    x = np.nan_to_num(np.clip((x - np.array(N["med"])) / np.array(N["ab"]), -N["taie"], N["taie"]))
    y = 0
    for R_ in N["retele"]:
        z = x
        for k, (W, b) in enumerate(R_):
            z = z @ f32(W) + f32(b)
            z = np.tanh(z) if k < len(R_) - 1 else z
        y = y + z / len(N["retele"])
    y, cl, o = {n: y[:, j] for j, n in enumerate(N["iesiri"])}, np.array(J["clasa"]), []
    spus = lambda id_, c: tab(J["creiere"][id_][c]).reshape(M, 5) if id_ in J["creiere"] else np.full((M, 5), np.nan)
    for j, h in enumerate(N["orizonturi"]):
        q, tot, suma, g = O.index(h), 0, 0, []
        for i, sm in enumerate(A["simturi"]):
            m = spus(sm, "m")[:, q] - np.array([A["medii"][i][q][["moneda", "actiune", "marfa", "indice"].index(k)] for k in cl])
            are = np.isfinite(m) & (sm not in J["umbra"])
            c, m = np.where(are, np.exp(np.clip(y[f"{sm}@{h}"], -8, 3)), 0), np.where(are, m, 0)
            c2 = mu = np.zeros(M)
            if f"{sm}/clasa@{h}" in y:                       # părerea desfăcută: media clasei în clipa asta, cu încrederea ei
                n = np.array([(are & (cl == k)).sum() for k in cl])
                mu = np.where(are & (n >= 5), np.array([m[are & (cl == k)].mean() if (are & (cl == k)).any() else 0 for k in cl]), 0)
                c2 = np.where(are & (n >= 5), np.exp(np.clip(y[f"{sm}/clasa@{h}"], -8, 3)), 0)
            suma, tot = suma + c * (m - mu) + c2 * mu, tot + c + c2
            g.append(c + c2)
        o.append((np.stack(g, 1) / np.maximum(tot, 1e-9)[:, None], N["a"][j] * suma + N["b"][j], np.clip(N["c"][j] + N["d"][j] * y[f"ls{h}"], *N["ls_lim"]), tab(A["greutati"]).reshape(M, 5, 6)[:, q], spus(leg, "m")[:, q], spus(leg, "ls")[:, q]))
    return o


def test_pagina_reface_legatura():
    """Din ce primește pagina se refac greutățile și părerea fiecărei legături, și când părerea fiecărui simț e întreagă, și când e desfăcută în două; un simț din umbră nu intră în sumă."""
    from pariuai.straturi import legatura as G
    g, P = np.random.default_rng(6), piete(tuple(f"M{i}" for i in range(9)))
    X = g.normal(size=(len(P) - sum(p["scoasa"] for p in P), 2)).astype("f4")
    M = len(X)
    for doua in (False, True):
        ok = np.arange(M) != 2
        p = proces(f"pagina_{doua}", Ceas(T0 + 3), None, simturi={i: simt(i, lambda c: {"X": X, "ok": ok}) for i in ("grafic", "burse", "lume")}, legatura=G, piete=P)
        for k, i in enumerate(("grafic", "burse", "lume")):
            C = creier_fals(i, ["x1", "x2"], samanta=k)
            C["meta"].update({"umbra": "probă"} if i == "lume" else {})
            R.salveaza(p.trecere.d / f"{i}.npz", C)
        S0, u = {k: np.zeros((6, M, 5), bool if k == "ok" else "f4") for k in ("m", "ls", "ok")}, np.ones((M, 5), "f4")
        for leg, h in K.LEGATURI.items():
            iesiri = [f"{x}{y}@{K.ORIZONTURI[j]}" for y in ("", "/clasa")[:1 + doua] for x in K.SIMTURI for j in h] + [f"ls{K.ORIZONTURI[j]}" for j in h]
            _, nume, grup, om = G.intrari(leg, T0, p.clasa, u, u, u, S0)
            W = R.retea_noua(g, len(nume), (8,), len(iesiri))
            W[-1] = (g.normal(size=W[-1][0].shape).astype("f4") * .5, g.normal(size=len(iesiri)).astype("f4") * .5)
            medii = np.zeros((6, 5, len(K.CLASE)))
            medii[0] = .03
            R.salveaza(p.trecere.d / f"{leg}.npz", R.creier(leg, "legatura", {"greutati": R.parte(nume, grup, np.zeros(len(nume)), np.ones(len(nume)), [W], h=h, om=om, iesiri=iesiri, cal={"b": np.full(len(h), .01), "c": np.full(len(h), -.1), "d": np.full(len(h), .9)})}, medii=medii.tolist()))
        p.pas(T0)
        assert {c.id: c.stare for c in p.trecere.legaturi[:2]} == dict.fromkeys(K.LEGATURI, "gandeste"), [c.text for c in p.trecere.legaturi]
        for leg in K.LEGATURI:
            for gr, m, ls, gr0, m0, ls0 in _legatura_de_pe_pagina(p.d, leg):
                k = np.isfinite(m0)
                assert k.sum() == M - 1 and np.abs(gr[k] - gr0[k]).max() < 1e-3 and np.abs(m[k] - m0[k]).max() < 2e-4 and np.abs(ls[k] - ls0[k]).max() < 1e-3 and gr0[k][:, K.SIMTURI.index("lume")].max() == 0 and gr0[k][:, 0].min() > 0, (doua, leg, np.abs(gr[k] - gr0[k]).max(), np.abs(m[k] - m0[k]).max(), np.abs(ls[k] - ls0[k]).max())
        p.inchide()


def test_din_ce_a_invatat():
    """Pe pagină: până când a învățat un creier și din câte rânduri. Fișa lui are întâietate; altfel, din mersul înainte. Ce nu se știe nu se spune."""
    pasi = [{"de_la": T0 - 60 * K.ZI, "randuri": 100}, {"de_la": T0, "pana_la": T0 + 5 * K.ZI, "randuri": 250}]
    assert Ec._invatat({"pasi": {"propriu": pasi, "factor": []}, "incercari": 2, "gene": {}}) == {"incercari": 2, "pana_la": T0 - K.ZI, "randuri": 250}
    assert Ec._invatat({"pasi": pasi, "pana_la": "2026-10-13", "de_la": "2026-07-01"}) == {"de_la": "2026-07-01", "pana_la": "2026-10-13", "randuri": 250}
    assert Ec._invatat({}) == Ec._invatat({"pasi": {}}) == Ec._invatat({"pasi": {"propriu": []}}) == Ec._invatat({"pasi": [None]}) == {}
    d = TMP / "fisa_creier"
    d.mkdir(exist_ok=True)
    c = Tr.Creier("grafic", "Graficul", 1, simt("grafic", lambda c: None))
    x = creier_fals("grafic", ["x1", "x2"])
    x["meta"].update(nascut_la=T0, pasi={"propriu": pasi})
    R.salveaza(d / "grafic.npz", x)
    c.incarca(d)
    y = Ec.fisa_creier(c, Sc.Scor(d / "scor.json"), 4)
    assert y["nascut_la"] == T0 and y["invatat"]["pana_la"] == T0 - K.ZI and y["invatat"]["randuri"] == 250


def test_un_simt_in_umbra():
    """Un simț care nu și-a trecut examenul vorbește pe ecran și e judecat pe viu, dar legăturile și hotărârea nu îl aud; pagina spune de ce și îl are în lista `umbra`."""
    d, auzit = TMP / "umbra", {}
    x = {i: creier_fals(i, ["x1", "x2"], samanta=k) for k, i in enumerate(("grafic", "lume"))}
    x["lume"]["meta"].update(umbra="nu a trecut examenul din iulie–octombrie", nascut_la=T0 - 3600)
    for i, C in x.items():
        R.salveaza(d / "modele" / f"{i}.npz", C)
    R.salveaza(d / "modele" / "legatura_scurta.npz", {**creier_fals("legatura_scurta", ["y1"]), "fel": "legatura"})
    leg = types.SimpleNamespace(pas=lambda modele, S, c: auzit.update(S=S, varsta=c.varsta) or {"legatura_scurta": {"m": S["m"].sum(0), "ls": S["ls"].sum(0), "ok": S["ok"].any(0), "greutati": S["ok"] * 1.0}})
    X = np.ones((4, 2), "f4")
    da = lambda c: {"X": X, "ok": np.ones(4, bool), "varsta": np.full(4, 60.0)}
    T = Tr.Trecere(d / "modele", 4, {i: simt(i, da) for i in x}, leg, {"plasa": types.SimpleNamespace(pas=lambda modele, S, L, c: auzit.update(H=S) or {"randuri": []})}, lambda m: None)
    c = clipa(4)
    E = T.treci(c)
    g, l_ = K.SIMTURI.index("grafic"), K.SIMTURI.index("lume")
    h = list(K.ORIZONTURI_SIMT.get("lume", range(5)))
    assert T.simturi[l_].stare == "gandeste" and E["S"]["ok"][l_][:, h].all() and np.abs(E["S"]["m"][l_][:, h]).min() > 0
    for S in (auzit["S"], auzit["H"]):
        assert not S["ok"][l_].any() and not S["m"][l_].any() and not S["ls"][l_].any() and np.array_equal(S["m"][g], E["S"]["m"][g]) and S["ok"][g].any()
    assert np.isnan(auzit["varsta"][l_]).all() and np.isfinite(auzit["varsta"][g]).all()
    y = Ec.fisa_creier(T.simturi[l_], Sc.Scor(d / "scor.json"), 4)
    assert y["umbra"].startswith("nu a trecut") and "în umbră: nu a trecut examenul" in y["text"] and y["nascut_la"] == T0 - 3600 and "umbra" not in Ec.fisa_creier(T.simturi[g], Sc.Scor(d / "scor.json"), 4)
    J = json.loads(Ec.minut(c, E, T.toate))
    assert J["umbra"] == ["lume"] and set(J["creiere"]) == {"grafic", "lume", "legatura_scurta"}


def test_copilul_de_pe_ecran():
    """Cine îi dă târcoale unui creier: copilul care învață acum, altfel ultimul judecat; unul care a câștigat e chiar creierul. Data nașterii se ia din fișă, oricum ar fi scrisă."""
    d = TMP / "copiii"
    assert Ec.copiii(d, T0) == {}
    f = d / "noapte" / "stare.json"
    f.parent.mkdir(parents=True)
    u = [{"creier": "grafic", "nr": 1, "castigat": False}, {"creier": "burse", "nr": 4, "castigat": False, "eroare": "x"}, {"creier": "multime", "nr": 2, "castigat": False}, {"creier": "multime", "nr": 3, "castigat": True}]
    f.write_text(json.dumps({"t": T0, "text": "lume: copilul 5 (mai mulți neuroni, fără grupul ora)", "ultimele": u}), encoding="utf-8")
    o = Ec.copiii(d, T0 + 60)
    assert set(o) == {"grafic", "burse", "lume"} and o["lume"] == {"nume": "copilul 5", "text": "învață acum: mai mulți neuroni, fără grupul ora"} and o["grafic"]["nume"] == "copilul 1" and "nu l-a întrecut" in o["grafic"]["text"]
    assert "lume" not in Ec.copiii(d, T0 + 7 * 3600)          # noaptea s-a oprit de mult: nu mai învață nimeni
    f.write_text("{rupt", encoding="utf-8")
    assert Ec.copiii(d, T0) == {}
    assert Ec._nascut({"facut_la": "25.12.2026"}) == "2026-12-25" and Ec._nascut({"nascut_la": 5, "facut_la": "25.12.2026"}) == 5 and Ec._nascut({}) is None and Ec._nascut({"facut_la": "ieri"}) is None


def test_modelele_din_pachet_se_folosesc():
    """Fiecare model care pleacă odată cu codul se încarcă și gândește în codul acesta: aceleași intrări, cu același înțeles."""
    for i, f in _livrate().items():
        T = Tr.Trecere(TMP / "din_pachet" / i, 4, noteaza=lambda m: None)
        shutil.copy(f, T.d / f"{i}.npz")
        c = next(x for x in T.toate if x.id == i)
        c.incarca(T.d)
        assert c.C is not None and c.stare == "gandeste", (i, c.stare, c.text)


def test_adresele():
    """Cele trei adrese ale paginii: harta, minutul (cu `id`: intrările unui creier), greutățile (304 la aceleași). Fără date: „nepornit”, nu eroare."""
    from pariuai import config, web
    d, vechi = TMP / "web", config.DATA_DIR
    (d / "straturi" / "modele").mkdir(parents=True)
    try:
        config.DATA_DIR = d
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=d / "x.db")))
        r = {q.path: q.endpoint for q in app.routes if getattr(q, "path", "").startswith("/api/straturi")}
        cere = lambda i, e="": r["/api/straturi/retea"](types.SimpleNamespace(headers={"if-none-match": e} if e else {}), i)
        assert set(r) == {"/api/straturi", "/api/straturi/minut", "/api/straturi/retea"} and json.loads(r["/api/straturi"]().body) == {"stare": "nepornit"} == json.loads(r["/api/straturi/minut"]("").body) and cere("grafic").status_code == 404
        R.salveaza(d / "straturi" / "modele" / "grafic.npz", creier_fals("grafic", ["x1", "x2"]))
        Ec.scrie(d / "straturi" / "stare.json", b'{"stare":"merge"}')
        Ec.scrie(d / "straturi" / "intrari" / "grafic.json", b'{"id":"grafic"}')
        q = cere("grafic")
        assert json.loads(r["/api/straturi"]().body)["stare"] == "merge" and json.loads(r["/api/straturi/minut"]("grafic").body) == {"id": "grafic"} and r["/api/straturi/minut"]("..x").status_code == 400
        assert q.status_code == 200 and json.loads(q.body)["id"] == "grafic" and cere("grafic", q.headers["etag"]).status_code == 304
        from pariuai import web_cache
        assert all(p.startswith(web_cache.NU_PASTRA) for p in r)
    finally:
        config.DATA_DIR = vechi


# ---------- procesul ----------
def test_un_minut_intreg():
    """Un minut, cap la cap, cu un simț pe bare: scrie ce vede contul, pagina și dovada; sub 150 KB; ceasul dat înapoi și un minut pierdut nu strică nimic."""
    C = Ceas(T0 + 30)

    def intrari(c):
        b = c.bare(13)
        x = (b["c"][-1] - b["c"][-2]).astype("f4")
        return {"X": np.stack([x, c.s[:, 0] * 1e4], 1), "ok": b["ok"][-1] > 0}
    p = proces("minut", C, None, simturi={"grafic": simt("grafic", intrari)})
    R.salveaza(p.trecere.d / "grafic.npz", creier_fals("grafic", ["x1", "x2"]))
    p.minute.pana(T0 // 60)
    for j, s in enumerate(("BTCUSDT", "ETHUSDT")):
        p.primeste(("minute", j, V.CONTRACT, np.arange(T0 // 60 - 2000, T0 // 60), minutele(s, T0 // 60 - 2000, T0 // 60)))
    C.t = T0 + 4.6
    p.urm = T0
    p.bataie()
    a, st = citire.acum(p.d, ceas=C), json.loads((p.d / "stare.json").read_text("utf-8"))
    mj = (p.d / "minut.json").stat().st_size
    assert p.t_ult == T0 and a.t == T0 and not a.ok.any() and a.fel == "niciuna" and p.urm == T0 + 60      # fără stratul 2, contul nu primește nimic de crezut
    g = next(c for c in st["creiere"] if c["id"] == "grafic")
    assert st["stare"] == "merge" and g["stare"] == "gandeste" and g["piete"] == 2 and g["din"] == 4 and g["parametri"] and "1 creier gândește" not in st["text"] and mj < 20000 and (p.d / "intrari/grafic.json").exists(), st["text"]
    assert len(list((p.d / "iesiri").glob("*/*.npz"))) == 1 and p.trecut.n == 1 and st["hrana"]["ordine"] != "la zi" and len(st["creiere"]) == 9
    C.t = T0 + 60 + 200                                      # calculatorul a dormit: minutele pierdute se sar
    p.bataie()
    assert p.t_ult == T0 + 240 and p.urm == T0 + 300
    C.t = T0 - 3600                                          # ceasul dat înapoi
    p.bataie()
    assert p.urm == T0 - 3540
    p.coada.put(("contracte", "{stricat"))
    n = p.erori
    p.goleste_coada()
    assert p.erori == n + 1
    p.inchide()


def test_minutul_asteapta_ultimele_lumanari():
    """Binance trimite lumânarea încheiată la 0,1–3 s după minut: minutul se socotește îndată ce au venit toate (și intrările contului curajos), dar nu mai târziu de 4,5 s; o piață tăcută nu ține pe loc."""
    from pariuai.creiere import intrari as I
    C = Ceas(T0 + 30)
    p = proces("asteapta", C, None, simturi={})
    assert p.fluxuri.keys() == {"contracte", "spot"}
    (p.date / "curajos").mkdir(exist_ok=True)
    cont = lambda t: np.savez(p.date / "curajos" / "ordine_minut.npz", t=t, piete=np.array(p.simboluri), X=np.zeros((p.M, 2, len(I.NUME)), "f2"), ok=np.ones(p.M, "u1"))
    p.minute.pana(T0 // 60)
    for j, s in enumerate(("BTCUSDT", "ETHUSDT")):
        p.primeste(("minute", j, V.CONTRACT, np.arange(T0 // 60 - 500, T0 // 60), minutele(s, T0 // 60 - 500, T0 // 60)))
        p.primeste(("minute", j, V.SPOT, np.arange(T0 // 60 - 500, T0 // 60 - (400 if j else 0)), np.ones((3, 100 if j else 500))))      # spotul ETH tace de mult
    cont(T0)
    C.t, p.urm = T0 + 4.6, T0
    p.bataie()
    assert p.t_ult == T0
    t = T0 + 60

    def da(j, spot=False):
        p.coada.put(("spot" if spot else "contracte", Fb.text(Fb.mesaj(("BTCUSDT", "ETHUSDT")[j], t // 60 - 1, spot))))      # pe drumul adevărat: mesajul fluxului
    C.t = t + 1.2
    p.bataie()
    assert p.t_ult == T0                                     # nimic încă
    da(0), da(1)
    p.bataie()
    assert p.t_ult == T0                                     # lipsește spotul BTC
    da(0, True)
    p.bataie()
    assert p.t_ult == T0                                     # contul curajos nu și-a scris minutul
    cont(t)
    C.t = t + .6
    p.bataie()
    assert p.t_ult == T0                                     # prea devreme
    C.t = t + 1.3
    p.bataie()
    assert p.t_ult == t and p.ordine.t == t
    t += 60                                                  # la minutul următor ETH nu mai vine: se așteaptă cel mult 4,5 s
    da(0), da(0, True), cont(t)
    C.t = t + 4.4
    p.bataie()
    assert p.t_ult == t - 60
    C.t = t + 4.5
    p.bataie()
    assert p.t_ult == t
    p.inchide()


def test_creier_cu_alte_intrari():
    """Un creier învățat când o intrare avea altă unitate nu vorbește: scrie că se învață din nou, iar ceilalți merg. Unul care vede numai o parte din intrări își alege coloanele. O intrare ajunsă
    departe de ce a văzut la învățat se spune pe ecran."""
    from pariuai.straturi.simturi import ordine as O
    d, nume = TMP / "amprenta", O.PROPRIU.cod
    d.mkdir()
    X = np.zeros((4, len(nume)), "f4")
    X[:, 3], X[:, 7] = [1, 2, 3, 4], .5
    m = types.SimpleNamespace(ID="ordine", INTRARI=O.INTRARI, VALORI=O.VALORI, intrari=lambda c: {"X": X, "ok": np.ones(4)})
    f = d / "ordine.npz"
    T = Tr.Trecere(d, 4, {"ordine": m, "grafic": simt("grafic", lambda c: {"X": np.ones((4, 2), "f4"), "ok": np.ones(4)})}, types.SimpleNamespace(), {}, lambda m: None)
    R.salveaza(d / "grafic.npz", creier_fals("grafic", ["x1", "x2"]))
    q = {c.id: c for c in T.simturi}
    p = types.SimpleNamespace(d=TMP / "fara_noapte", trecere=T, ultimul={}, scor=Sc.Scor(d / "scor.json"), M=4, t_ult=T0, stare="merge", text=lambda: "", hrana=lambda a: {}, proces=lambda: {})
    fisa = lambda: next(c for c in Ec.harta(p, T0)["creiere"] if c["id"] == "ordine")
    P = creier_fals("ordine", nume, h=(0, 1, 2))["parti"]
    vechi = {"propriu": {**O.VALORI["propriu"], nume[0]: ["lin", 1, "%"]}}
    R.salveaza(f, R.creier("ordine", "simt", P, valori=vechi))
    E = T.treci(clipa())
    assert q["ordine"].stare == "neinvatat" and "se învață din nou" in q["ordine"].text and nume[0] in q["ordine"].text and not E["S"]["ok"][1].any() and E["S"]["ok"][0].all() and "încă nu spune nimic" in fisa()["text"]
    assert Ec.raspuns_retea(d.parent / "nimic", "ordine")[0] == 404
    # numai trei coloane din optzeci, cu amprenta bună
    P3 = creier_fals("ordine", [nume[1], nume[3], nume[7]], h=(0, 1, 2), samanta=5)["parti"]
    R.salveaza(f, R.creier("ordine", "simt", P3))
    os.utime(f, (T0, T0))
    E = T.treci(clipa())
    tot, _ = R.spune(P3["propriu"], X[:, [1, 3, 7]])
    assert q["ordine"].stare == "gandeste" and np.allclose(E["S"]["m"][1][:, :3], tot[:, :3], atol=1e-6) and q["ordine"].straine == [] and "straine" not in fisa()
    (d / "x" / "modele").mkdir(parents=True)
    shutil.copy(f, d / "x" / "modele" / "ordine.npz")
    Ec.scrie(d / "x" / "valori.json", Ec._json(Ec.valori(T)))
    assert [x["i"] for x in json.loads(Ec.raspuns_retea(d / "x", "ordine")[1])["parti"]["propriu"]["intrari"]] == [1, 3, 7]
    X = np.repeat(X, 2, 0)
    X[:, 3] = 40.0
    m.intrari = lambda c: {"X": X[:c.M], "ok": np.ones(c.M)}
    T.treci(clipa())
    assert q["ordine"].straine == [] and R.intrari_straine(q["ordine"].C["parti"]["propriu"], X) == [nume[3]]      # sub cinci piețe nu se spune nimic
    q["ordine"].straine = [nume[3]]
    assert "o intrare e departe" in fisa()["text"], fisa()["text"]


def test_intrarile_kraken_se_pastreaza():
    """Ce a strâns contul curajos se scrie din 5 în 5 minute, exact, numai când e proaspăt; ziua încheiată se strânge într-un fișier; după 30 de zile rămâne grila de 15 minute; ochii simțului văd la fel."""
    from pariuai.creiere import intrari as I
    from pariuai.straturi.simturi import ordine as O
    C, g = Ceas(T0 + 30), np.random.default_rng(6)
    p = proces("kraken", C)
    (p.date / "curajos").mkdir(exist_ok=True)
    p.minute.pana(T0 // 60)
    p.primeste(("minute", 0, V.CONTRACT, np.arange(T0 // 60 - 200, T0 // 60), minutele("BTCUSDT", T0 // 60 - 200, T0 // 60)))
    scris = {}
    for t in range(T0, T0 + 1300, 60):
        if t != T0 + 600:                                    # la minutul acesta contul curajos nu a scris: nu se inventează nimic
            X, ok = g.normal(0, 2, (p.M, 2, len(I.NUME))).astype("f2"), g.random(p.M) < .8
            np.savez(p.date / "curajos" / "ordine_minut.npz", t=t, piete=np.array(p.simboluri), X=X, ok=ok.astype("u1"))
            scris[t] = X, ok
        C.t = t + 2.6
        p.pas(t)
    L = list(p.kraken.citeste(T0 - 60, T0 + 9999))
    assert [int(x["t"][0]) for x in L] == [T0, T0 + 300, T0 + 900, T0 + 1200] and L[0]["X"].dtype == np.float16
    for x in L:
        X, ok = scris[int(x["t"][0])]
        assert np.array_equal(x["X"][0], X) and np.array_equal(x["ok"][0], ok) and np.array_equal(O.propriu(x["X"][0]), O.propriu(X))
    assert p.kraken.inchide_zile(T0 + 86400) == 1 and p.kraken._zile() == []
    Z = list(p.kraken.citeste(T0 - 60, T0 + 9999))
    assert len(Z) == 1 and Z[0]["t"].tolist() == [T0, T0 + 300, T0 + 900, T0 + 1200] and np.array_equal(Z[0]["X"][2], scris[T0 + 900][0])
    f = next((p.d / "kraken").glob("20*.npz"))
    os.utime(f, (T0, T0))
    p.kraken._rareste(T0 + 40 * 86400)
    assert next(p.kraken.citeste(T0 - 60, T0 + 9999))["t"].tolist() == [T0, T0 + 900]
    p.inchide()


def test_ordinele_de_invatat_sunt_cele_de_pe_viu():
    """Rândurile pentru noapte, din zilele păstrate, sunt bit cu bit ce a văzut simțul pe viu, oricare ar fi ordinea piețelor în fișier; luna de probă nu se citește, zilele vii numai la cerere."""
    from pariuai.creiere import intrari as I
    from pariuai.straturi.simturi import ordine as O
    P = K.citeste_piete(RAD / "pariuai/straturi/piete.json")
    rep = [i for i, p in enumerate(P) if p["simbol"] in I.REPER and not p.get("scoasa")][:9]
    alese = sorted(rep + [next(i for i, p in enumerate(P) if p["simbol"] not in I.REPER and not p.get("scoasa"))])
    g, d = np.random.default_rng(3), TMP / "ordine_istoric"
    lista = [P[i]["simbol"] for i in g.permutation(alese)] + ["PF_NECUNOSCUTAUSD"]
    k = Sc.IntrariKraken(d / "kraken", lista)
    T = [K.T_PROBA - 3600, K.T_PROBA + 3600, K.T_VIU + 900, K.T_VIU + 1200]
    vazut = {}
    for t in T:
        X, ok = g.normal(0, 2, (len(lista), 2, len(I.NUME))).astype("f2"), g.random(len(lista)) < .8
        X[2, 1, 5] = np.nan
        k.scrie(t, X, ok)
        j = [lista.index(P[i]["simbol"]) for i in alese]
        c = types.SimpleNamespace(ordine=(X[j].astype("f4"), ok[j]), clasa=K.clase([P[i] for i in alese]), piete=[P[i] for i in alese])
        vazut[t] = O.intrari(c)
    assert O.istoric(d, 0, K.T_PROBA - 7200) == (None, None)
    for viu, cate, pas in ((False, T[:1], 900), (True, [T[0], T[2]], 900), (True, [T[0], T[2], T[3]], 300)):
        A, B = O.istoric(d, 0, 2 ** 33, viu, pas)
        assert sorted(set(A["t"].tolist())) == cate == sorted(set(B["t"].tolist())) and (np.diff(K.cheie(A["t"], A["piata"])) > 0).all() and A["nume"] == O.PROPRIU.cod and B["nume"] == O.FACTOR.cod
        for t in cate:
            v, q, r = vazut[t], A["t"] == t, B["t"] == t
            assert A["piata"][q].tolist() == [i for i, o in zip(alese, v["ok"]) if o] and np.array_equal(A["X"][q], v["X"][v["ok"]]) and np.array_equal(B["X"][r], v["Xf"][np.isfinite(v["Xf"]).any(1)])


def test_pozitiile_din_oracol():
    """Pozițiile în dolari din colector devin contracte, la bara orei lor, și se duc înainte; raportul conturilor la fel."""
    C = Ceas(T0 + 30)
    p = proces("rapoarte", C)
    _oracol(p.date / "oracol")
    p.minute.pana(T0 // 60)
    p.primeste(("minute", 0, V.CONTRACT, np.arange(T0 // 60 - 200, T0 // 60), minutele("BTCUSDT", T0 // 60 - 200, T0 // 60)))
    p.pas(T0)
    tp = (T0 - 7200 + 5400) // 300 * 300
    i = tp // 300 - p.cinci.baza
    assert p.cinci.A["oi_ok"][i, 0] == 1 and p.cinci.A["oi"][i, 0] == round(math.log((2e6 + 9) / Fb.inchidere("BTCUSDT", tp // 60 - 1)) * 1e5) and p.cinci.A["oi"][i + 3, 0] == p.cinci.A["oi"][i, 0] and p.cinci.A["oi_ok"][i + 1, 0] == 0
    assert p.cinci.A["ga"][i, 0] == round(math.log(1.2) * 2000) and p.cinci.A["ga"][i, 1] == V.FARA
    p.inchide()


def test_procesul_separat():
    """Procesul adevărat, cu servere false: se leagă la cele două fluxuri, umple, scrie starea; un al doilea nu intră peste el; se oprește ordonat când i se închide conducta."""
    H, W, d = Fb.Http(time.time), Fb.Ws(), TMP / "proces"
    (d / "straturi" / "modele").mkdir(parents=True)
    env = dict(os.environ, STRATURI_PROBA=f"{W.url} {H.url}", PYTHONUTF8="1", PYTHONPATH=str(RAD))
    cmd = [sys.executable, "-m", "pariuai.straturi", "--dosar", str(d / "straturi"), "--parinte", str(os.getpid())]
    p = subprocess.Popen(cmd, cwd=str(RAD), env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        t = time.monotonic()
        while time.monotonic() - t < 60:
            s = Vi.citeste_json(d / "straturi" / "stare.json") or {}
            if len(W.leg) == 2 and (s.get("hrana") or {}).get("legaturi") == {"contracte": "sus", "spot": "sus"} and len(H.cereri) > 20:
                break
            m = int(time.time()) // 60
            W.trimite("/contracte", Fb.mesaj("BTCUSDT", m, inchisa=False))
            W.trimite("/spot", Fb.mesaj("BTCUSDT", m, True, inchisa=False))
            time.sleep(.5)
        else:
            raise AssertionError((len(W.leg), s, len(H.cereri)))
        assert all(x[0].startswith(("/contracte?streams=", "/spot?streams=")) and "btcusdt@kline_1m" in x[0] for x in W.leg) and not any("vecheusdt" in x[0] for x in W.leg)
        assert not [c for c in H.cereri if not c.startswith(("/fapi.binance.com/", "/data-api.binance.vision/", "/data.binance.vision/"))]
        p.stdin.close()
        out = p.stdout.read().decode("utf-8", "replace")
        assert p.wait(30) == 0 and "oprit, cod 0" in out and Vi.citeste_json(d / "straturi" / "stare.json")["stare"] == "oprit" and (d / "straturi" / "bare" / "fisa.json").exists(), out[-1500:]
    finally:
        if p.poll() is None:
            p.kill()
        W.inchide()
        H.inchide()


def test_paznicul():
    """Fără steag nu pornește; cu el, da; un proces mort se repornește cu pauză; steagul „0” îl oprește. Importul nu încarcă numpy: motorul nu plătește nimic."""
    r = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);import pariuai.straturi;sys.exit('numpy' in sys.modules)", str(RAD)], timeout=60)
    assert r.returncode == 0
    rad, jurnal, nascute = TMP / "rad", [], []
    rad.mkdir()

    class P:
        def __init__(self):
            self.cod, self.returncode, self.stdin = None, None, types.SimpleNamespace(close=lambda: self._gata(0))

        def _gata(self, c):
            self.cod = self.returncode = c

        def poll(self):
            return self.cod

        def wait(self, _t=None):
            return self.cod

        def kill(self):
            self._gata(-9)
    opr = threading.Event()
    f = threading.Thread(target=St.supravegheaza, args=(rad, rad / "d", opr, jurnal.append, lambda *_a: nascute.append(P()) or nascute[-1], (.05, .1)), kwargs={"pas_s": .01}, daemon=True)
    f.start()

    def pana(c, ce):
        t = time.monotonic()
        while not c():
            assert time.monotonic() - t < 120, ce
            time.sleep(.005)
    time.sleep(.05)
    assert not nascute
    (rad / "STRATURI").write_text("1")
    pana(lambda: len(nascute) == 1, "pornirea")
    nascute[0]._gata(1)
    pana(lambda: len(nascute) == 2, "repornirea")
    (rad / "STRATURI").write_text("0 oprit")
    pana(lambda: nascute[1].cod == 0, "oprirea din steag")
    opr.set()
    f.join(5)
    assert any("repornesc" in m for m in jurnal) and any("oprite din steagul" in m for m in jurnal)
    (rad.parent / "rad_lucru" / "date_piata" / "momente" / "b5T").mkdir(parents=True)
    assert "--t1" in St.comanda(rad / "d", radacina=rad) and "--t1" not in St.comanda(rad / "d", radacina=TMP / "altul")


def main():
    t0, n = time.time(), 0
    try:
        for nume, f in list(globals().items()):
            if nume.startswith("test_") and callable(f) and (len(sys.argv) < 2 or any(a in nume for a in sys.argv[1:])):
                t = time.time()
                f()
                n += 1
                print(f"  {nume}: {time.time() - t:.1f} s", flush=True)
        print(f"test_straturi_viu: {n} teste trec ({time.time() - t0:.0f} s)")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    main()
