"""Creierele (pariuai/creiere): aceleași intrări din istoric și pe viu, socoteala brațelor, fișierele orare, rețelele, examenul, fabrica și paznicul. Fără internet.
Rulare: python tests/test_creiere.py (sub un minut)."""
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import types
from pathlib import Path

RAD = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAD))
import numpy as np  # noqa: E402

from pariuai import creiere as C  # noqa: E402
from pariuai.creiere import examen as E, fabrica as F, hrana as H, intrari as I, neuroni as N, retea as R  # noqa: E402

TMP = Path(tempfile.mkdtemp(prefix="creiere_"))
PROBA = RAD / "tests/date_creiere/proba_intrari.npz"


def _proba():
    with np.load(PROBA, allow_pickle=False) as z:
        d = {k: z[k] for k in z.files}
    d["fisa"] = I.fisa_piete([str(x) for x in d["piete"]], dict(zip(map(str, d["piete"]), map(str, d["clase"]))), [str(p) for p, b in zip(d["piete"], d["binance"]) if b])
    d["Z"] = np.concatenate([d["flux"], d["stare"]], -1)
    return d


def test_fluxurile_din_istoric():
    """`aduna` pe toată perioada = fluxurile din tabelul de învățare."""
    d = _proba()
    x, n = d["tranzactii"], len(d["Z"])
    for j in range(len(d["piete"])):
        q = x[x[:, 0] == j]
        o = I.aduna(q[:, 1] + d["T0"] * 1000, q[:, 2], q[:, 3], q[:, 4], q[:, 5], q[:, 6], int(d["T0"]) * 1000, n)
        assert np.allclose(o, d["flux"][:, j], rtol=1e-9, atol=1e-9), str(d["piete"][j])
    # un val făcut de mână: trei vânzări în 6 ms, apoi una la 30 ms; adâncimea 20 pb, 300 USD la peste 7 pb
    o = I.aduna([1000, 1003, 1006, 1036], [-1] * 4, [100.0, 99.95, 99.8, 99.9], [100, 100, 300, 50], [100.0] * 4, [0, 0, 1, 0], 0, 1)[0]
    f = dict(zip(I.FLUX, o))
    assert f["us"] == 550 and f["ns"] == 2 and f["as"] == 300 and abs(f["ds"] - 20) < 1e-9 and f["ls"] == 300 and abs(f["es"] - 10) < 1e-9 and f["ub"] == f["nb"] == f["db"] == 0, f


def test_viu_ca_in_istoric():
    """Colectorul viu, hrănit tranzacție cu tranzacție (unele sosite târziu), dă aceleași intrări ca funcția din istoric, minut cu minut."""
    d = _proba()
    fisa, T0, n = d["fisa"], int(d["T0"]), len(d["Z"])
    c = I.Colector(fisa, d["trecut"])
    x = d["tranzactii"][np.argsort(d["tranzactii"][:, 1], kind="stable")]
    S, i, dif = fisa["simboluri"], 0, 0.0
    for m in range(n):
        T = T0 + 60 * m
        while i < len(x) and x[i, 1] < m * 60000:
            c.tranzactie(S[int(x[i, 0])], T0 * 1000 + x[i, 1], x[i, 2], x[i, 3], x[i, 4], x[i, 5], x[i, 6])
            i += 1
        X = c.minut(T, {s: tuple(d["stare"][m, j]) for j, s in enumerate(S)}, *d["btc_eth"][m])
        if m in (0, 1, 7, 61, 300, 1439, 1440, 1441, 1500, n - 1):
            Y = I.calculeaza(d["Z"], d["btc_eth"], T0, fisa, d["trecut"], m)[0]
            dif = max(dif, float(np.abs(X - Y).max()))
    assert dif < 1e-5, dif
    assert c.minute == I.MEMORIE and len(c.Z) == I.MEMORIE + 1
    # intrările nu văd minutul care începe: dacă schimb fluxurile lui, nu se mișcă nimic
    Z = d["Z"].copy()
    m = n - 1
    Z[m, :, :I.NF] = 1e6
    assert np.array_equal(I.calculeaza(Z, d["btc_eth"], T0, fisa, d["trecut"], m), I.calculeaza(d["Z"], d["btc_eth"], T0, fisa, d["trecut"], m))
    # repornire: continuă din starea salvată
    e = I.Colector(fisa, d["trecut"])
    f = TMP / "colector.npz"
    np.savez(f, **c.stare())
    with np.load(f, allow_pickle=False) as z:
        assert e.reia({k: z[k] for k in z.files})
    st = {s: tuple(d["stare"][m, j]) for j, s in enumerate(S)}
    assert np.allclose(c.minut(T0 + 60 * n, st, 7e4, 2500.0), e.minut(T0 + 60 * n, st, 7e4, 2500.0), atol=1e-6) and np.isfinite(c.X).all()


def test_tranzactii_intarziate_si_pauze():
    """O tranzacție sosită după începutul minutului intră la minutul ei; o pauză a gazdei lasă minute goale, nu erori."""
    fisa = I.fisa_piete(["PF_A", "PF_B"], {"PF_A": "monede", "PF_B": "actiuni"}, ["PF_A"])
    c = I.Colector(fisa)
    st = {"PF_A": (10.0, 0.0, 12.0, 8.0, 0.0, 1e6)}
    c.minut(0, st)
    c.tranzactie("PF_A", 1000, 1, 10.0, 500, 10.0, False)
    c.minut(60, st)
    c.tranzactie("PF_A", 59990, -1, 10.0, 70, 10.0, True)    # târzie
    c.tranzactie("PF_A", 61000, -1, 10.0, 30, 10.0, False)
    c.minut(120, st)
    u = c.Z[:, 0, :I.NF]
    assert u[0][I.FLUX.index("ub")] == 500 and u[0][I.FLUX.index("us")] == 70 and u[0][I.FLUX.index("ls")] == 70 and u[1][I.FLUX.index("us")] == 30
    X = c.minut(600, st)                                     # 8 minute sărite
    assert len(c.Z) == 11 and c.T0 == 0 and np.isfinite(X).all() and np.isfinite(c.Z[2:10, :, :I.NF]).all()
    assert c.minut(600, st) is X                             # același minut a doua oară: nimic nou
    c.minut(600 + 2 * 86400, st)
    assert len(c.Z) == 1                                     # pauză de peste o zi: de la zero


def test_partile_sunt_oglinda():
    """Dacă întorc piața (prețul invers, cumpărătorii în locul vânzătorilor), rândul de vânzare devine rândul de cumpărare."""
    d = _proba()
    Z, be = d["Z"][:200].copy(), d["btc_eth"][:200]
    O = Z.copy()
    for a in range(0, I.NF, 2):
        O[:, :, a], O[:, :, a + 1] = Z[:, :, a + 1], Z[:, :, a]
    O[:, :, I.NF], O[:, :, I.NF + 1], O[:, :, I.NF + 4] = 1 / Z[:, :, I.NF], -Z[:, :, I.NF + 1], -Z[:, :, I.NF + 4]
    a = I.calculeaza(Z, be, int(d["T0"]), d["fisa"], d["trecut"], 150)
    b = I.calculeaza(O, 1 / be, int(d["T0"]), d["fisa"], d["trecut"], 150)
    assert np.allclose(a[:, :, 0], b[:, :, 1], atol=1e-4) and np.allclose(a[:, :, 1], b[:, :, 0], atol=1e-4)
    assert not np.allclose(a[:, :, 0], a[:, :, 1])


def test_ora_bursei_din_new_york():
    t = lambda s: int(time.mktime(time.strptime(s + " UTC", "%Y-%m-%d %H:%M %Z")) - time.timezone)
    assert I.bursa_sua(t("2026-10-30 13:30"))[0] and not I.bursa_sua(t("2026-10-30 13:29"))[0]        # ora de vară
    assert not I.bursa_sua(t("2026-11-02 13:30"))[0] and I.bursa_sua(t("2026-11-02 14:30")) == (True, 0)  # de la 1 noiembrie, ora de iarnă
    assert I.bursa_sua(t("2026-11-02 20:59"))[0] and not I.bursa_sua(t("2026-11-02 21:00"))[0] and not I.bursa_sua(t("2026-11-07 16:00"))[0]


def test_trecutul_bratelor():
    x = np.full((1, 6, 14), np.nan)
    u = np.zeros((1, 6, 14))
    x[0, 0], u[0, 0] = 1.0, 5
    x[0, 1, -3:], u[0, 1, -3:] = 2.0, 50                     # numai 3 zile: scorul tace, ultimele zile vorbesc
    r = I.trecut(x, u)[0]
    assert abs(r[0] - np.tanh(28 / 3)) < 1e-9 and r[1] == 0 and abs(r[6 + 1] - 2 / 2.5) < 1e-9 and abs(r[12] - .5) < 1e-9 and r[2] == r[8] == r[14] == 0 and len(r) == 18


def test_socoteala_bratelor():
    """Primul intrat, primul ieșit; comisioanele, finanțarea și marcajul la 30 de minute ajung la minutul care a umplut ordinul."""
    s = H.Socoteala(["PF_A", "PF_B"], 500)
    s.minut(0, {"PF_A": 100.0, "PF_B": 50.0}, {"PF_A": 0.001})
    s.umplere(0, "PF_A", 10_000, 1, 99.0, 2, .04)            # minutul 0: cumpără 2 la 99
    s.umplere(0, "PF_A", 70_000, 1, 98.0, 1, .02)            # minutul 1: încă 1 la 98
    s.minut(60, {"PF_A": 100.0}, {"PF_A": 0.001})
    s.umplere(0, "PF_A", 90_000, -1, 100.0, 2.5, .05)        # iese din 2,5: 2 din primul lot, 0,5 din al doilea
    s.umplere(3, "PF_B", 95_000, -1, 51.0, 4, .04)           # alt braț, altă piață: vinde 4 la 51
    a = s.ia(0)
    fin = 100 * .001 / 60                                    # finanțarea plătită de o unitate cumpărată, în minutul 0–1
    assert abs(a["usd"][0, 0, 0, 0] - 198) < 1e-4 and abs(a["usd"][1, 0, 0, 0] - 98) < 1e-4 and abs(a["usd"][1, 1, 1, 3] - 204) < 1e-4
    assert abs(a["rez"][0, 0, 0, 0] - (2 * 1.0 - .04 - .04 - 2 * fin)) < 1e-4, a["rez"][0, 0, 0, 0]
    assert abs(a["rez"][1, 0, 0, 0] - (.5 * 2 - .02 - .01 - .5 * fin + .5 * (100 - 98) - .5 * fin)) < 1e-4      # jumătatea rămasă, la marcajul de acum
    assert a["deschise"] == 2 and not s.gata(0)
    d = H.Socoteala(["PF_A", "PF_B"], 500)
    import json
    assert d.reia(json.loads(json.dumps(s.stare())))         # repornire la mijloc: același rezultat
    for q in (s, d):
        for m in range(2, 160):
            q.minut(60 * m, {"PF_A": 101.0, "PF_B": 49.0}, {})
        q.umplere(0, "PF_A", 9_600_000, -1, 101.0, .5, .01)
        q.umplere(3, "PF_B", 9_600_000, 1, 49.0, 4, .04)
    x, y = s.ia(0), d.ia(0)
    assert all(np.array_equal(x[k], y[k]) for k in ("usd", "rez", "rez30")) and x["deschise"] == 0 and s.gata(0) and not s.gata(0, True)
    assert abs(x["rez30"][0, 0, 0, 0] - (2 * 2.0 - .08)) < 1e-4 and abs(x["rez30"][1, 1, 1, 3] - (4 * 2.0 - .08)) < 1e-4 and abs(x["rez"][1, 1, 1, 3] - (8 - .08)) < 1e-4
    tot = x["rez"].sum()
    bani = -2 * 99 - 98 + 2.5 * 100 + .5 * 101 - .04 - .02 - .05 - .01 + 4 * 51 - 4 * 49 - .08 - (3 * fin)              # aceiași bani, numărați simplu
    assert abs(tot - bani) < 2e-3, (tot, bani)
    s.ia(0, sterge=True)
    assert not s.rez


def _ora(ora, M=3, samanta=0):
    g = np.random.default_rng(samanta)
    s = ["PF_A", "PF_B", "PF_C"][:M]
    usd = np.zeros((60, M, 2, H.K), "f4")
    usd[g.integers(0, 60, 9), g.integers(0, M, 9), g.integers(0, 2, 9), g.integers(0, H.K, 9)] = 100
    ok = np.ones((60, M))
    ok[5, 1] = 0
    return I.fisa_piete(s, {}, []), g.normal(0, 1, (60, M, 2, I.D)), ok, {"usd": usd, "rez": usd * .01, "rez30": usd * .02, "deschise": 0}


def test_fisierul_orar():
    d = TMP / "invatare"
    fisa, X, ok, soc = _ora(3600)
    X[7, 2, 0, 3] = np.nan                                   # un rând fără intrări bune nu se învață
    f = H.scrie(d, 3600, fisa, X, ok, soc, 500)
    assert f.name == "1970-01-01_01.npz" and H.verifica(f) == [] and not list(d.glob("*.tmp"))
    z = H.citeste(f)
    assert z["X"].dtype == np.float16 and int(z["final"]) == 1 and z["ok"][5, 1] == 0 and z["ok"][7, 2] == 0 and z["ok"].sum() == 178
    r = H.randuri(z, .1)
    n = len(r["gre"])
    assert (r["gre"][r["usd"].max(1) > 0] == 1).all() and (r["usd"].max(1) > 0).sum() == ((z["usd"].max(-1) > 0) & (z["ok"][:, :, None] > 0)).sum()
    assert abs(r["gre"].sum() / 356 - 1) < .5 and 10 < n < 90 and set(r["piata"]) <= {"PF_A", "PF_B", "PF_C"}
    r2 = H.randuri(H.citeste(f), .1)
    assert all(np.array_equal(r[k], r2[k]) for k in r)       # aceleași rânduri goale de fiecare dată
    fisa, X, ok, soc = _ora(7200, samanta=1)
    H.scrie(d, 7200, fisa, X, ok, soc, 500)
    note = []
    (d / "1970-01-01_05.npz").write_bytes(b"rupt")
    T = H.tabel(d, rata_goale=.1, noteaza=note.append)
    assert len(T["gre"]) > n and len(note) == 1 and set(np.unique(T["minut"] // 3600)) == {1, 2}
    assert len(H.tabel(d, 7200, rata_goale=.1, noteaza=note.append)["gre"]) == len(T["gre"]) - n
    try:
        H.scrie(d, 10800, fisa, X[:59], ok, soc, 500)
        raise SystemExit("o formă greșită trebuia refuzată")
    except ValueError:
        pass
    assert H.verifica(d / "1970-01-01_05.npz") and H.curata(d, acum=62 * 86400) == 3 and H.curata(d) == 0


def test_randurile_goale_sunt_alese_drept():
    x = H._la_sorti(60 * np.arange(200000), 123, 1)
    assert abs(x.mean() - .5) < .005 and abs((x < .02).mean() - .02) < .002 and x.min() >= 0 and x.max() < 1
    assert len({H.cifra_piata(s) for s in ("PF_XBTUSD", "PF_ETHUSD", "PF_SOLUSD")}) == 3


def main():
    t0 = time.time()
    for nume, f in [(n, f) for n, f in globals().items() if n.startswith("test_") and callable(f)]:
        t = time.time()
        f()
        print(f"OK   {nume}  ({time.time() - t:.1f} s)", flush=True)
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
    print(f"test_creiere: toate testele trec ({time.time() - t0:.0f} s)")



def test_mai_multe_piete_nu_schimba_intrarile():
    """Gazda urmărește și alte piețe decât cele din studiu: pentru cele vechi, toate intrările rămân aceleași."""
    g = np.random.default_rng(5)
    S = sorted(I.REPER)[:40]
    n, T0 = 80, 1790812800
    Z = np.concatenate([np.exp(g.normal(3, 2, (n, 60, I.NF))) * (g.random((n, 60, I.NF)) < .3), np.exp(g.normal(0, .01, (n, 60, I.NS))) * [100, 1, 20, 10, 1e-5, 1e6]], -1)
    BE = np.exp(g.normal(8, .01, (n, 2)))
    tr = g.normal(size=(60, 18))
    noi = S + [f"PF_NOU{j}USD" for j in range(20)]
    a = I.calculeaza(Z[:, :40], BE, T0, I.fisa_piete(S, {}, S), tr[:40], 60)
    b = I.calculeaza(Z, BE, T0, I.fisa_piete(noi, {}, S), tr, 60)
    assert len(I.REPER) == 68 and np.allclose(a, b[:, :40], atol=1e-6) and not np.allclose(a[:, 0, 0, I.IX["toate_n5"]], 0)
    assert np.allclose(b[:, 45, :, I.IX["toate_n5"]], a[:, 0, :, I.IX["toate_n5"]])      # și piețele noi văd aceleași „toate piețele”


# ---------- rețelele ----------
def _tabel_facut(n=6000, samanta=0, zi0=20000, zile=1, piete=4, castig=60.0):
    """Rânduri făcute de mână, cu un semnal știut: brațul k = 2 câștigă când „val_n5” e mare și pierde când e mic; brațul k = 1 pierde mereu."""
    g = np.random.default_rng(samanta)
    X = np.zeros((n, I.D), "f4")
    X[:, I.IX["val_n5"]] = g.normal(size=n)
    X[:, I.IX["toate_n5"]] = g.normal(size=n)
    X[:, I.IX["ln_volum"]] = np.log(50.0)                    # 50 de milioane pe zi: limita de 5% nu strânge
    usd, rez = np.zeros((n, 6), "f4"), np.zeros((n, 6), "f4")
    plin = g.random(n) < .5
    usd[plin, 0], usd[plin, 2] = 400, 200
    rez[plin, 0] = -400 * 20e-4 + g.normal(size=plin.sum()) * .5
    rez[plin, 2] = 200 * castig * 1e-4 * np.sign(X[plin, I.IX["val_n5"]]) + g.normal(size=plin.sum()) * .5
    m = np.sort(g.integers(0, 1440 * zile, n))
    return {"X": X, "usd": usd, "rez": rez, "rez30": rez.copy(), "gre": np.where(plin, 1, 1).astype("f4"), "minut": zi0 * 86400 + 60 * m, "parte": g.integers(0, 2, n).astype("i1"),
            "piata": np.array([f"PF_{chr(65 + j)}USD" for j in g.integers(0, piete, n)])}


GENE = {"grupuri": ["valuri"], "straturi": [8], "rata": 5e-3, "treceri": 60, "dec_rata": .01, "dec_castig": .03, "taie_pb": 300, "amestec": 0.0, "renunta": 0.0, "seminte": 1, "zile": 30}


def test_reteaua_invata():
    """Dintr-un semnal pus de mână, creierul stă cu brațul bun când merită și nu stă deloc când nu merită; pe rânduri noi."""
    M = R.antreneaza(_tabel_facut(), GENE, samanta=3)
    T = _tabel_facut(samanta=9)
    k, pret, suma = R.calculeaza(M, T["X"])
    x = T["X"][:, I.IX["val_n5"]]
    assert (k[x > .4] == 2).mean() > .97 and (k[x < -.4] == -1).mean() > .97, ((k[x > .4] == 2).mean(), (k[x < -.4] == -1).mean())
    assert (pret[k >= 0] > 0).all() and (pret[k < 0] == 0).all()
    v, r, e, u = R.valori(M, T["X"])
    assert v.shape == (len(x), 6) and abs(u[:, 2].mean() - 200) < 20 and abs(r[:, 2].mean() - 100) < 15, (u[:, 2].mean(), r[:, 2].mean())
    assert abs(e[x > 1, 2].mean() - 60) < 20 and abs(e[x < -1, 2].mean() + 60) < 20
    k3, p3, s3 = R.calculeaza(M, T["X"].reshape(-1, 2, I.D))      # forma de pe viu: [piețe, 2, D]
    assert k3.shape == (len(x) // 2, 2) and (k3.ravel() == k).all()
    assert R.parametri(M) == sum(w.size + b.size for ce in R.RETELE for W in M[ce] for w, b in W)


def test_impartirea_plafonului():
    """Sub plafon stau toate întregi; peste plafon, ultimul USD valorează la fel la toți cei tăiați, iar suma e plafonul."""
    pret, suma, loc = np.array([4.0, 2.0, 1.0, 0.0, 3.0]), np.array([300.0, 500.0, 800.0, 400.0, 200.0]), np.array([1000.0, 1000.0, 1000.0, 1000.0, 0.0])
    assert R.imparte(pret, suma, loc, 5000).tolist() == [1000, 1000, 1000, 0, 0]
    q = R.imparte(pret, suma, loc, 900)
    assert abs(q.sum() - 900) < 1 and q[3] == q[4] == 0 and q[0] > q[2], q
    mu = [p * np.exp(-x / u) for p, u, x in zip(pret, suma, q) if 10 < x < 1000]
    assert len(mu) >= 2 and max(mu) - min(mu) < 1e-6 * max(mu), mu
    assert R.imparte(pret, suma, loc, 5).sum() == 0 and R.imparte(pret * 0, suma, loc, 5000).sum() == 0


def test_pastrarea_si_mostenirea():
    T = _tabel_facut()
    M = R.antreneaza(T, {**GENE, "seminte": 2}, samanta=1)
    cale = TMP / "m.npz"
    R.salveaza(cale, M, id="ada-1")
    N = R.incarca(cale)
    assert N["meta"]["id"] == "ada-1" and all((a == b).all() for a, b in zip(R.calculeaza(M, T["X"][:500]), R.calculeaza(N, T["X"][:500])))
    # copilul cu aceleași gene și fără învățare răspunde ca părintele; cu un grup în plus, aproape la fel
    C = R.antreneaza(T, {**GENE, "seminte": 2, "treceri": 0}, samanta=5, parinte=N)
    assert np.allclose(R.valori(C, T["X"][:500])[2], R.valori(N, T["X"][:500])[2], atol=1e-3)
    D = R.antreneaza(T, {**GENE, "seminte": 1, "treceri": 0, "grupuri": ["valuri", "ora"], "straturi": [12]}, samanta=5, parinte=N)
    a, b = R.valori(D, T["X"][:500])[2][:, 2], R.valori(R.antreneaza(T, {**GENE, "treceri": 0}, samanta=5), T["X"][:500])[2][:, 2]
    e = R.valori(N, T["X"][:500])[2][:, 2]
    assert np.corrcoef(a, e)[0, 1] > .95 and b.std() < 1e-3, (np.corrcoef(a, e)[0, 1], b.std())
    # pe o piață din care nu a învățat nu stă
    T7 = {**T, "minut": 20000 * 86400 + 60 * np.arange(len(T["X"])) * 2, "piata": np.where(np.arange(len(T["X"])) < 5000, T["piata"], "PF_NOUAUSD")}      # piața nouă: o singură zi și ceva
    P = R.antreneaza(T7, {**GENE, "treceri": 20}, samanta=1)
    assert list(P["piete"]) == ["PF_AUSD", "PF_BUSD", "PF_CUSD", "PF_DUSD"] and N["piete"].tolist() == [], (P["piete"], N["piete"])
    R.salveaza(cale, P)
    X, pf = T["X"][:400].reshape(200, 2, I.D), np.array(["PF_AUSD", "PF_NOUAUSD"] * 100)
    k0, (k1, p1, _s) = R.calculeaza(P, X)[0], R.calculeaza(R.incarca(cale), X, pf)
    assert (k1[::2] == k0[::2]).all() and (k1[1::2] == -1).all() and (p1[1::2] == 0).all() and (k0[1::2] >= 0).any()
    S = R.sfat([N, D])
    R.salveaza(cale, S)
    assert np.allclose(R.valori(R.incarca(cale), T["X"][:50])[2], .5 * (R.valori(N, T["X"][:50])[2] + R.valori(D, T["X"][:50])[2]), atol=1e-3)
    z = dict(np.load(cale))
    z["intrari"] = np.array(99)
    np.savez(cale, **z)
    try:
        R.incarca(cale)
        raise AssertionError("trebuia refuzat")
    except ValueError:
        pass


# ---------- examenul ----------
def test_examenul():
    """Banii se socotesc din umplerile brațului ales: ordinul mic ia partea lui, plafonul se împarte în fiecare minut, ce ținem ocupă loc, iar după 5% din volumul zilnic nu se mai deschide."""
    zi = 20000 * 86400

    def rand(minute, parti, piete, usd, rez, volum=1e9):
        n = len(minute)
        T = {"X": np.zeros((n, I.D), "f4"), "usd": np.zeros((n, 6), "f4"), "rez": np.zeros((n, 6), "f4"), "minut": zi + 60 * np.array(minute), "parte": np.array(parti), "piata": np.array(piete)}
        T["X"][:, I.IX["ln_volum"]] = np.log(volum / 1e6)
        T["usd"][:, 2], T["rez"][:, 2] = usd, rez
        return T
    k = lambda n: (np.full(n, 2), np.ones(n), np.full(n, 1e6))
    T = rand([0, 5, 9, 12], [0] * 4, ["PF_AUSD"] * 4, [500, 1000, 1000, 1000], [5, 10, -4, 7], volum=70000)      # 3.500 USD de rulaj, adică 1.750 USD de intrări
    net, v = E.socoteste(T, *k(4))
    assert np.allclose(net, [5, 10, -4, 0]) and np.allclose(v, [500, 1000, 1000, 0]), (net, v)
    net, v = E.socoteste(T, *k(4), q_max=250)                # ordinul mic ia partea lui din umplere și din câștig
    assert np.allclose(v, 250) and np.allclose(net, [2.5, 2.5, -1, 1.75])
    # plafon de 1.500 pe parte: în minutul 0 încap o piață și jumătate; peste 5 minute locul e ocupat de ce ținem, peste 40 e liber; vânzarea are plafonul ei
    T = rand([0, 0, 0, 5, 45], [0, 0, 1, 0, 0], ["PF_AUSD", "PF_BUSD", "PF_AUSD", "PF_CUSD", "PF_CUSD"], [1000] * 5, [10] * 5)
    net, v = E.socoteste(T, np.full(5, 2), np.exp([-.25, -.5, -.25, -.25, -.25]), np.full(5, 1e6), plafon=1500)
    assert np.allclose(v, [1000, 500, 1000, 0, 1000], atol=1) and np.allclose(net, v / 100, atol=.02), v
    # împărțirea pe grupuri = `retea.imparte`, grup cu grup
    g = np.random.default_rng(4)
    gr, pret, suma, loc = np.sort(g.integers(0, 40, 900)), np.exp(g.normal(size=900)) * (g.random(900) < .8), g.uniform(20, 900, 900), np.where(g.random(900) < .9, 1000.0, 0.0)
    plaf = g.uniform(0, 15000, 40)
    q = E.imparte_multe(gr, 40, pret, suma, loc, plaf)
    for j in range(40):
        assert np.allclose(q[gr == j], R.imparte(pret[gr == j], suma[gr == j], loc[gr == j], plaf[j]), atol=.5), j
    # Bătrânul: piețele lui, în ordinea locului
    kb, pb, _ = E.hotarari_batran(T, {20000: {"PF_BUSD": (2.0, 1), "PF_AUSD": (3.5, 2)}})
    assert kb.tolist() == [4, 2, 4, -1, -1] and pb[1] > pb[0] > 0 == pb[3]
    M = R.antreneaza(_tabel_facut(zile=8), GENE, samanta=3)
    T = _tabel_facut(samanta=9)
    x = E.da_examen(M, T, [20000], {20000: {"PF_AUSD": (1.0, 1)}})
    assert x["usd_zi"] > 0 > x["usd_zi_batran"] and x["zile"] == 1 and x["umplut_zi"] > 0, x


# ---------- fabrica ----------
def _dosar_fabrica(nume, zile=16):
    d = TMP / nume
    (d / "creiere/samanta").mkdir(parents=True)
    (d / "dirijor").mkdir()
    zi0, L = 20000, []
    for z in range(zile):
        L.append(_tabel_facut(n=700, samanta=z, zi0=zi0 + z, piete=4))
    T = H.uneste(L)
    pf = np.array(sorted(set(T["piata"])))
    k = T["minut"] >= (zi0 + zile - 7) * 86400
    np.savez_compressed(d / "creiere/samanta/examen.npz", rol="examen", intrari=I.VERSIUNE, nume=np.array(I.NUME), brate=np.array(I.BRATE), piete=pf, X=T["X"][k].astype("f2"),
                        m=np.searchsorted(pf, T["piata"][k]).astype("i2"), parte=T["parte"][k], minut=T["minut"][k], usd=T["usd"][k], rez=T["rez"][k])
    np.savez_compressed(d / "creiere/samanta/istoric.npz", rol="istoric", intrari=I.VERSIUNE, nume=np.array(I.NUME), brate=np.array(I.BRATE), q_usd=1000.0, piete=pf, X=T["X"].astype("f2"),
                        m=np.searchsorted(pf, T["piata"]).astype("i2"), parte=T["parte"], minut=T["minut"], gre=T["gre"], usd=T["usd"], rez=T["rez"], rez30=T["rez30"],
                        bat_zi=zi0 + np.arange(zile), bat_k=np.full((zile, 4), 2.0, "f4"), bat_loc=np.tile(np.arange(1, 5), (zile, 1)).astype("i2"))
    return d, (zi0 + zile) * 86400 + 4800.0                  # imediat după o decizie P+V


def _comenzi(d, ales="automat", **c):
    H.inlocuieste(_scrie(d / "dirijor/c.tmp", {"versiune": 1, "curajos": {"campion": ales}, "creiere": c}), d / "dirijor/comenzi.json")
    os.utime(d / "dirijor/comenzi.json", ns=(time.time_ns(), time.time_ns()))


def _scrie(f, x):
    f.write_text(json.dumps(x), encoding="utf-8")
    return f


def _curajos(d, zile: dict, umbre=(), conduce=None):
    """Un registru al contului curajos cu zilele umbrelor: {ziua: {cont: net}}; conduce = creierul care conduce acum plasa mare."""
    (d / "curajos").mkdir(exist_ok=True)
    c = sqlite3.connect(d / "curajos/curajos.db")
    c.executescript("CREATE TABLE IF NOT EXISTS zile_umbre (zi TEXT, cont TEXT, piata TEXT, net REAL, umpleri INTEGER, rulaj REAL, comision REAL, finantare REAL, PRIMARY KEY (zi, cont, piata)) WITHOUT ROWID;"
                    "CREATE TABLE IF NOT EXISTS acoperire (zi TEXT, piata TEXT, ms_total INTEGER, ms_fara_date INTEGER, S REAL, sigma REAL, adv REAL, PRIMARY KEY (zi, piata)) WITHOUT ROWID;"
                    "CREATE TABLE IF NOT EXISTS alegeri (zi TEXT, piata TEXT, k REAL, scor REAL, loc INTEGER, activ INTEGER, PRIMARY KEY (zi, piata)) WITHOUT ROWID;")
    for z, u in zile.items():
        c.execute("INSERT OR REPLACE INTO acoperire VALUES (?,?,?,?,1,1,1)", (z, "PF_AUSD", 86400000, 0))
        for cont, net in u.items():
            c.execute("INSERT OR REPLACE INTO zile_umbre VALUES (?,?,?,?,30,1,1,0)", (z, cont, "PF_AUSD", net))
    c.commit()
    c.close()
    _scrie(d / "curajos/stare.json", {"umbre": list(umbre), "conduce": {"creier": conduce, "nume": "?", "de_la": 1}})


def test_fabrica_naste_si_tine_minte():
    """Prima pornire: se nasc creiere unul după altul; `vii.json` și `stare.json` au forma din contract, modelele se încarcă, iar după repornire totul e la loc."""
    d, t = _dosar_fabrica("nasteri")
    ceas = [t]
    _comenzi(d, pornit=True, ritm_ore=6, putere="mica", vii_max=4)
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=1)
    for _ in range(14):
        f.pas()
        ceas[0] += 120
        if len(f.vii()) == 4:
            break
    assert len(f.vii()) == 4, f.ev
    v, s = json.loads((d / "creiere/vii.json").read_text("utf-8")), json.loads((d / "creiere/stare.json").read_text("utf-8"))
    assert v["campion"] == s["campion"] == "batranul" and len(v["vii"]) == 4 and len({x["id"] for x in v["vii"]}) == 4
    for x in v["vii"]:
        m = d / "creiere" / x["model"]
        assert hashlib.sha256(m.read_bytes()).hexdigest() == x["sha256"] and re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,39}", x["id"])
        k, _p, _s = R.calculeaza(R.incarca(m), np.zeros((68, 2, I.D), "f4"))
        assert k.shape == (68, 2)
    for x in s["creiere"]:
        assert {"id", "nume", "specie", "generatie", "parinti", "copii", "nascut_la", "plecat_la", "stare", "motiv", "grupuri", "straturi", "parametri", "invatat", "examen", "viu", "cerut_de"} <= set(x)
        assert x["invatat"]["pana_la"] <= (20000 + 16 - 8) * 86400 and x["examen"]["zile"] == 7, x      # examenul nu atinge ce a învățat
        assert x["nume"].endswith(" " + F.roman(x["generatie"])) or x["stare"] == "respins"
    assert s["date"]["umpleri"] > 1000 and s["specii"][0]["vii"] == 4 and s["simulare"] is True and s["evenimente"]
    copii = [x for x in s["creiere"] if x["parinti"]]
    assert all(next(y for y in s["creiere"] if y["id"] == x["parinti"][0])["generatie"] == x["generatie"] - 1 for x in copii)
    # locurile sunt pline cu creiere tinere: nu se mai naște nimeni, dar nici nu pleacă nimeni
    ceas[0] += 7 * 3600
    n = f.nr
    f.pas()
    assert len(f.vii()) == 4 and f.nr == n
    g = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None)
    assert g.vii() == f.vii() and g.nr == f.nr and g.familii == f.familii and g.campion == "batranul"
    (d / "creiere" / g.B[g.vii()[0]]["model"]).write_bytes(b"stricat")
    h = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None)
    assert len(h.vii()) == 3                                 # un model stricat nu mai e viu


def test_fabrica_asculta_comenzile():
    d, t = _dosar_fabrica("comenzi")
    ceas = [t]
    _comenzi(d, pornit=False)
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=2)
    f.pas()
    s = json.loads((d / "creiere/stare.json").read_text("utf-8"))
    assert s["stare"] == "oprit" and f.nr == 0
    _comenzi(d, pornit=False, asteapta_pagina=True)          # „cât e pagina închisă”, iar pagina e deschisă: așteaptă, deci Dirijorul nu o socotește defectă
    f.pas()
    s = json.loads((d / "creiere/stare.json").read_text("utf-8"))
    assert s["stare"] == "asteapta" and "Așteaptă să fie închisă pagina" in s["text"] and f.nr == 0
    cer = {"id": "c-1", "specie": "pescar", "nume": "Ștefan", "parinte": None, "grupuri": ["valuri", "ora"], "ascuns": [12, 6], "zile": 30, "rata": .004, "seminte": 2, "cerut_de": "cosmin", "de_ce": "încercare"}
    _comenzi(d, pornit=True, putere="mica", vii_max=5, surse={"binance": False}, nasteri=[cer])
    f.pas()
    s = json.loads((d / "creiere/stare.json").read_text("utf-8"))
    x = next(x for x in s["creiere"] if x["cerut_de"] == "cosmin")
    assert "c-1" in s["preluate"] and x["straturi"] == [12, 6] and x["grupuri"] == ["valuri", "ora"] and (x["stare"] == "respins" or (x["id"], x["nume"]) == ("stefan-1", "Ștefan I")), x
    for _ in range(12):
        ceas[0] += 120
        f.pas()
    assert len(f.vii()) == 5 and f.preluate == ["c-1"] and all("binance" not in b["grupuri"] for b in f.B.values())
    cer2 = {**cer, "id": "c-2", "nume": None, "parinte": f.vii()[0]}      # toate locurile sunt pline, dar unul cerut are loc peste număr
    _comenzi(d, pornit=True, putere="mica", vii_max=5, nasteri=[cer, cer2])
    ceas[0] = ceas[0] // 18000 * 18000 + 19000
    f.pas()
    x = next(b for b in f.B.values() if b["cerut_de"] == "cosmin" and b["parinti"])
    assert f.preluate == ["c-1", "c-2"] and x["generatie"] == 2 and len(f.vii()) == 5 + (x["stare"] == "viu") and (x["stare"] == "viu" or "examen" in x["motiv"]), x["motiv"]
    f._pleaca(f.vii()[-1], "curățenie în test")
    if len(f.vii()) > 5:
        f._pleaca(f.vii()[-1], "curățenie în test")
    a = f.vii()[1]
    _comenzi(d, pornit=True, vii_max=5, nasteri=[cer], pensionari=[a, "nu-exista"])
    ceas[0] += 60
    f.pas()
    assert a not in f.vii() and f.B[a]["stare"] == "pensionat" and a not in [x["id"] for x in json.loads((d / "creiere/vii.json").read_text("utf-8"))["vii"]]
    # strămoșii celor vii nu se șterg din registru, oricâți candidați au trecut între timp
    i = f.vii()[0]
    f.B["bunic"], f.B["tata"] = ({**f.B[a], "nascut_la": 1, "parinti": p} for p in ([], ["bunic"]))
    f.B[i] = {**f.B[i], "parinti": ["tata"]}
    f.B |= {f"vechi-{n}": {**f.B[a], "nascut_la": 2 + n, "parinti": []} for n in range(250)}
    f.salveaza()
    assert {"bunic", "tata"} <= set(f.B) and "vechi-0" not in f.B and "vechi-249" in f.B and len(f.B) < 200
    f.com["pensionari"] = f.vii()                            # rămân mereu cel puțin trei
    f.pensioneaza_cerute()
    assert len(f.vii()) == 3
    assert F.comenzi_bune({"creiere": {"ritm_ore": 99, "putere": "uriașă", "vii_max": True, "surse": "x", "nasteri": [1], "pensionari": 5 * ["a"]}})["ritm_ore"] == 6
    assert F.comenzi_bune(None)["surse"] == list(F.SURSE) and F.comenzi_bune([])["pornit"] is True


def test_campionul_numai_din_zile_vii():
    """Conduce Bătrânul până când un creier îl bate pe destule zile vii întregi; ziua nașterii nu se numără; la note proaste conducerea se întoarce la Bătrânul."""
    d, t = _dosar_fabrica("campion")
    ceas = [t]
    _comenzi(d, pornit=True, putere="mica", vii_max=4)
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=1)
    while len(f.vii()) < 4:
        f.pas()
        ceas[0] += 120
    a, b = f.vii()[:2]
    z0 = 20000 + 16
    zile = {F.zi_text(z0): {"batranul": 10.0, "c:" + a: 5000.0}}      # ziua nașterii: nu contează
    for n in range(1, 7):
        zile[F.zi_text(z0 + n)] = {"batranul": 10.0 + n, "c:" + a: 30.0 + 3 * n, "c:" + b: 12.0 + n}
    _curajos(d, zile, [{"id": "c:" + a, "net_usd": 5.0, "umpleri": 7}])
    ceas[0] = (z0 + 7) * 86400 + 120.0
    f.pas()
    assert f.campion == "batranul" and len(f.dosar_viu(a)) == 6      # șase zile vii nu ajung
    zile[F.zi_text(z0 + 7)] = {"batranul": 11.0, "c:" + a: 40.0, "c:" + b: 14.0}
    _curajos(d, zile)
    ceas[0] += 86400
    f.pas()
    v = json.loads((d / "creiere/vii.json").read_text("utf-8"))
    assert f.campion == a == v["campion"] and f.B[a]["stare"] == "campion", f.ev[:3]
    s = next(x for x in json.loads((d / "creiere/stare.json").read_text("utf-8"))["creiere"] if x["id"] == a)
    assert s["stare"] == "campion" and s["viu"] == {"zile": 7, "net_usd": 283.0, "usd_zi": 40.43, "umpleri": 210, "usd_zi_batran": 13.14}, s["viu"]
    for n in range(8, 11):
        zile[F.zi_text(z0 + n)] = {"batranul": 10.0, "c:" + a: -200.0, "c:" + b: 12.0 + n}
    _curajos(d, zile)
    ceas[0] = (z0 + 11) * 86400 + 4800.0
    f.pas()
    assert f.campion == b, (f.campion, f.ev[:3])             # celălalt îl bate în continuare pe Bătrânul
    x = next(x for x in json.loads((d / "creiere/stare.json").read_text("utf-8"))["creiere"] if x["id"] == a)
    assert x["plecat_la"] == f.B[a]["plecat_la"] > x["nascut_la"] and all(y["plecat_la"] is None for y in json.loads((d / "creiere/stare.json").read_text("utf-8"))["creiere"] if y["stare"] in ("viu", "campion"))
    # locul: în același pas s-a născut altul, iar cel mai slab cu destule zile vii i-a lăsat locul
    assert f.B[a]["stare"] == "pensionat" and "USD pe zi față de Bătrânul" in f.B[a]["motiv"] and b in f.vii() and len(f.vii()) == 4, f.ev[:3]


def test_creierul_ales_de_cosmin_ramane():
    """Cel pus de Cosmin să conducă nu își pierde locul, oricât de slab ar fi, și nu iese la pensie nici la cerere, cât e ales. La fel cel care conduce acum plasa mare din altă hotărâre."""
    d, t = _dosar_fabrica("ales")
    ceas = [t]
    _comenzi(d, pornit=True, putere="mica", vii_max=4)
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=3)
    while len(f.vii()) < 4:
        f.pas()
        ceas[0] += 120
    slab, al2 = f.vii()[:2]
    _curajos(d, {F.zi_text(20016 + n): {"batranul": 10.0, **{"c:" + i: (-500.0 if i == slab else -20.0 if i == al2 else 5.0) for i in f.vii()}} for n in range(1, 6)})
    _comenzi(d, ales=slab, pornit=True, putere="mica", vii_max=4, pensionari=[slab])
    ceas[0] = 20022 * 86400 + 3600.0
    for _ in range(30):                                      # se nasc alții; pleacă al doilea cel mai slab, nu cel ales
        f.pas()
        ceas[0] += 3600
        if f.B[al2]["stare"] != "viu":
            break
    assert f.com["ales"] == slab and slab in f.vii() and f.B[al2]["stare"] == "pensionat" and f.campion == "batranul", [(i, f.B[i]["stare"]) for i in f.B]
    _curajos(d, {}, conduce=slab)                            # nu mai e ales din pagină, dar conduce din hotărârea coordonatorului
    _comenzi(d, ales="automat", pornit=True, putere="mica", vii_max=4, pensionari=[slab])
    ceas[0] += 60
    f.pas()
    assert slab in f.vii() and f.la_carma == slab and f.com["ales"] is None and f.campion == "batranul"
    f.com["vii_max"] = len(f.vii())
    assert f.loc_liber(True) and slab in f.vii() and len(f.vii()) == f.com["vii_max"] - 1      # toate locurile pline: pleacă altul
    _curajos(d, {})
    f.com["vii_max"], ceas[0] = 4, ceas[0] + 60
    f.B[al2]["stare"] = "viu"                                # ca să rămână destule: sub trei nu pleacă nimeni la cerere
    f.pas()
    assert slab not in f.vii()                               # nu mai conduce: cererea se îndeplinește
    assert F.comenzi_bune({"curajos": {"campion": "batranul"}})["ales"] is None and F.comenzi_bune({"curajos": 3})["ales"] is None


def test_intemeietorii_adusi_la_instalare():
    """O fișă pusă în `intemeietori/` aduce creierul în familie o singură dată, fără să atingă registrul celor de acolo; nu conduce, nu face copii singur, iar un copil cerut din el e un creier obișnuit."""
    d, t = _dosar_fabrica("intemeietori")
    ceas, jurnal = [t], []
    _comenzi(d, pornit=True, putere="mica", vii_max=3)
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=jurnal.append, samanta_zar=1)
    while len(f.vii()) < 3:
        f.pas()
        ceas[0] += 120
    vechi = json.loads(json.dumps({i: f.B[i] for i in f.vii()}))
    T = f.hrana.felie(0, 1 << 62)
    M = R.antreneaza(T, {**GENE, "straturi": [24]}, samanta=7)
    M["gene"]["arena"], W = 1, np.zeros((len(M["ix"]), 6), "f4")
    W[list(M["ix"]).index(I.IX["val_n5"]), 2] = 5e-3         # forma din Arenă: câștigul e o socoteală fixă, scrisă ca strat liniar
    M["castig"] = [[[W, np.zeros(6, "f4")], [np.eye(6, dtype="f4") * 100, np.zeros(6, "f4")]]]
    u = d / "creiere/intemeietori"
    u.mkdir()
    R.salveaza(u / "vera-1.npz", M, id="vera-1", nume="Vera I")
    sha = hashlib.sha256((u / "vera-1.npz").read_bytes()).hexdigest()
    fisa = {"nume": "Vera", "model": "vera-1.npz", "sha256": "0" * 64, "vazut": [[1, 2]], "grupuri": ["valuri"], "straturi": [24], "examen": {"zile": 39, "usd_zi": 50.5, "usd_zi_batran": 32.6, "t": 1.9, "trecut": True, "fata_pe_zile": [-22.1, 57.9, 17.9] * 13}, "motiv": "Vine din Arenă."}
    _scrie(u / "vera-1.json", fisa)
    for _ in range(3):                                       # fișierele se copiază încă: se așteaptă, iar jurnalul nu se umple
        f.pas()
        ceas[0] += 5
    assert len(f.vii()) == 3 and sum("intemeietori/vera-1" in m for m in jurnal) == 1
    _scrie(u / "vera-1.json", {**fisa, "sha256": sha})
    n0, muta_ = f.numarate["nascuti"], F.H.inlocuieste
    F.H.inlocuieste = lambda a, b: (_ for _ in ()).throw(PermissionError("fișier ținut de altcineva"))
    try:
        f.pas()
        raise AssertionError("copierea trebuia să cadă")
    except PermissionError:                                  # în buclă se scrie în jurnal și se reia; până atunci nu e nici viu, nici numărat
        assert "vera-1" not in f.B and f.numarate["nascuti"] == n0 and not f.sositi
    finally:
        F.H.inlocuieste = muta_
    ceas[0] += 5
    assert f.pas() and f.vii()[-1] == "vera-1" and len(f.vii()) == 4 and f.numarate["nascuti"] == n0 + 1      # are loc și peste vii_max
    x = next(x for x in json.loads((d / "creiere/stare.json").read_text("utf-8"))["creiere"] if x["id"] == "vera-1")
    assert (x["nume"], x["stare"], x["generatie"], x["cerut_de"], x["motiv"]) == ("Vera I", "viu", 1, "arena", "Vine din Arenă.") and x["examen"] == {**{k: v for k, v in fisa["examen"].items() if k != "fata_pe_zile"}, "din_studiu": True} and x["viu"]["zile"] == 0, x
    assert f._dif("vera-1") == fisa["examen"]["fata_pe_zile"] and f._dif("vera-1", False) == [] and 10 < F.nota(f._dif("vera-1"), F.ZILE_LOC) < 17.9      # examenul din studiu intră în nota de la locuri; pentru conducere, numai zilele vii
    v = json.loads((d / "creiere/vii.json").read_text("utf-8"))
    assert v["campion"] == "batranul" and v["vii"][-1] == {"id": "vera-1", "nume": "Vera I", "specie": "pescar", "model": "modele/vera-1.npz", "sha256": sha} and hashlib.sha256((d / "creiere/modele/vera-1.npz").read_bytes()).hexdigest() == sha
    assert {i: json.loads(json.dumps(f.B[i])) for i in vechi} == vechi and all(f.parintele() != "vera-1" for _ in range(40))
    g = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=1)
    g.pas()
    assert g.vii().count("vera-1") == 1 and [i for i in g.B if i.startswith("vera")] == ["vera-1"]
    _comenzi(d, pornit=True, putere="mica", vii_max=3, nasteri=[{"id": "c-1", "parinte": "vera-1", "grupuri": ["valuri", "ora"], "ascuns": [24], "seminte": 2, "cerut_de": "cosmin"}])
    ceas[0] = ceas[0] // 18000 * 18000 + 19000
    g.pas()
    c = next(b for b in g.B.values() if b["cerut_de"] == "cosmin")
    assert c["parinti"] == ["vera-1"] and c["generatie"] == 2 and (c["stare"] == "respins" or c["nume"] == "Vera II"), c
    N1 = R.antreneaza(T, {**GENE, "straturi": [24], "seminte": 2}, samanta=3, parinte=M)
    assert max(np.abs(w).max() for W in N1["castig"] for w, b in W) < 5 and np.isfinite(R.valori(N1, T["X"][:200])[0]).all()      # nu moștenește greutățile de 100
    g._pleaca("vera-1", "curățenie în test")
    ceas[0] += 60
    g.pas()
    assert "vera-1" not in g.vii()                           # cine a plecat nu se întoarce din fișă
    g.B["vera-1"]["nume"] = "Vera I"
    assert g._nume(None, "Vera")[0] != "Vera I"              # un nume luat nu se dă de două ori


def test_protocolul():
    """Numerele din program sunt cele din protocolul scris înainte de prima zi vie; un protocol schimbat nu trece."""
    p = json.loads((RAD / "pariuai/creiere/protocol.json").read_text("utf-8"))
    assert (F.ZILE_CAMPION, F.UMPLERI_CAMPION, F.EXAMEN, F.PAUZA) == (7, 50, 7, 1) == (p["campion"]["zile_vii_intregi"], p["campion"]["umpleri"], p["examen"]["zile"], p["examen"]["pauza_zile"])
    assert (F.LA_INCEPUT, F.MIN_VII, F.ZILE_LOC) == (8, 3, 4) and "7 zile vii" in p["pe_ecran"]
    d = TMP / "protocol"
    d.mkdir()
    for n in ("protocol.json", "protocol.sha256"):
        (d / n).write_bytes((RAD / "pariuai/creiere" / n).read_bytes())
    assert F._protocol(d)["amprenta"] == F.PROT["amprenta"]
    (d / "protocol.json").write_text((d / "protocol.json").read_text("utf-8").replace('"zile_vii_intregi": 7', '"zile_vii_intregi": 1'), "utf-8")
    try:
        F._protocol(d)
        raise AssertionError("trebuia refuzat")
    except RuntimeError:
        pass


def test_nicio_nastere_langa_deciziile_pv():
    from pariuai.company import orar
    assert (F.PV_CICLU, F.PV_DE_LA, F.PV_PANA_LA) == (orar.PV_CICLU, orar.PV_DE_LA, orar.PV_PANA_LA)
    c = 18000 * 100000
    assert [F.libera(c + x) for x in (-300, 0, 899, 900, 17000, 17001)] == [False, False, False, True, True, False]
    assert [F.prima_libera(c + x) - c for x in (-300, 0, 900, 5000, 17001)] == [900, 900, 900, 5000, 18900]
    d, t = _dosar_fabrica("pv")
    ceas = [t // 18000 * 18000 + 18000 - 600.0]
    _comenzi(d, pornit=True, putere="mica", vii_max=3, nasteri=[{"id": "c-9", "grupuri": ["ora"]}])
    f = F.Fabrica(d / "creiere", acum=lambda: ceas[0], noteaza=lambda m: None, samanta_zar=1)
    while f.nr == 0:
        f.pas()
        ceas[0] += 60
    assert ceas[0] - 60 >= ceas[0] // 18000 * 18000 + 900 and f.preluate == ["c-9"], ceas[0] % 18000


def test_hrana_vie_intra_in_tabel():
    """Orele scrise de contul curajos se adună la sămânță; o oră rescrisă se citește din nou."""
    d, t = _dosar_fabrica("hrana")
    fisa = I.fisa_piete(["PF_AUSD", "PF_BUSD"], {}, [])
    X, ok = np.zeros((60, 2, 2, I.D), "f4"), np.ones((60, 2), "u1")
    soc = {c: np.zeros((60, 2, 2, 6), "f4") for c in ("usd", "rez", "rez30")} | {"deschise": 1}
    soc["usd"][5, 1, 0, 2] = 700
    ora = (20000 + 17) * 86400
    H.scrie(d / "curajos/invatare", ora, fisa, X, ok, soc, 1000)
    h = F.Hrana(d / "creiere/samanta", d / "curajos/invatare")
    assert h.aduna() and not h.aduna() and h.zile()[-1] == 20000 + 15
    T = h.felie(ora, ora + 3600)
    assert (T["usd"] > 0).sum() == 1 and T["piata"][T["usd"].max(1) > 0] == ["PF_BUSD"]
    soc["usd"][9, 0, 1, 0] = 300
    H.scrie(d / "curajos/invatare", ora, fisa, X, ok, {**soc, "deschise": 0}, 1000)
    os.utime(d / "curajos/invatare" / H.nume_fisier(ora), ns=(time.time_ns(), time.time_ns() + 10 ** 9))
    assert h.aduna() and (h.felie(ora, ora + 3600)["usd"] > 0).sum() == 2
    X = h.examen([20000 + 14, 20000 + 17])                   # o zi din sămânță și ora vie: numai minutele cu umpleri, toate piețele, ambele părți
    k = X["minut"] >= ora
    assert k.sum() == 2 * 2 * 2 and set(X["minut"][k]) == {ora + 300, ora + 540} and (np.diff(X["minut"]) >= 0).all() and set(X["minut"][~k] // 86400) == {20014}
    r = h.rezumat(ora + 3600)
    assert r["azi_umpleri"] == 2 and r["pana_la"] <= ora + 3600 and r["umpleri"] > 1000


# ---------- creierul la vedere ----------
FORMULA_JS = """
const fs = require('fs'), d = JSON.parse(fs.readFileSync(process.argv[2])), n = JSON.parse(fs.readFileSync(process.argv[3]));
const oct = b => { const o = Buffer.from(b, 'base64'); return o.buffer.slice(o.byteOffset, o.byteOffset + o.length); };
const X = new Int16Array(oct(n.X)), C = 89, st = (v, [a, b]) => Math.min(Math.max(v, a), b), f = d.formula;
const membru = m => { const R = {}; for (const c in m.retele) R[c] = m.retele[c].map(S => S.map(([W, b]) => ({ f: W.forma, W: new Float32Array(oct(W.b64)), b: new Float32Array(oct(b.b64)) }))); return { ix: m.intrari.map(q => q.i), med: m.med, ab: m.ab, R }; };
const M = (d.membri || [d]).map(membru);
const trece = (S, z) => { S.forEach((s, l) => { const [a, b] = s.f, y = new Array(b).fill(0); for (let j = 0; j < b; j++) { let t = s.b[j]; for (let i = 0; i < a; i++) t += z[i] * s.W[i * b + j]; y[j] = l < S.length - 1 ? Math.tanh(t) : t; } z = y; }); return z; };
const k = [], v = []; n.piete.forEach((pf, p) => [0, 1].forEach(s => {
  const r = 178 * p + C * s, x = i => X[r + i] === n.lipsa ? 0 : X[r + i] * n.scara[i], y = { rata: [0, 0, 0, 0, 0, 0], castig: [0, 0, 0, 0, 0, 0], suma: [0, 0, 0, 0, 0, 0] };
  for (const m of M) { const z = m.ix.map((i, j) => st((x(i) - m.med[j]) / m.ab[j], [-f.taie, f.taie])); for (const c in y) for (const S of m.R[c]) trece(S, z).forEach((q, j) => y[c][j] += q / m.R[c].length / M.length); }
  const val = y.rata.map((q, j) => d.q_usd * Math.exp(st(q, f.rata_lim)) * y.castig[j] * f.castig_pb / 1e4), b = val.indexOf(Math.max(...val));
  k.push(val[b] > 0 && (d.piete === null || d.piete.includes(pf)) && !(pf in n.motive) ? b : -1); v.push(val);
}));
console.log(JSON.stringify({ k, v }));"""


def _pagina(d, n):
    """Formula, scrisă a doua oară numai din textul contractului și din cele două răspunsuri, cu numere duble, ca în pagină."""
    import base64
    X, C = np.frombuffer(base64.b64decode(n["X"]), "<i2").reshape(len(n["piete"]), 2, 89), d["formula"]
    lat = lambda q: np.frombuffer(base64.b64decode(q["b64"]), "<f4").reshape(q["forma"]).astype("f8")
    K, V, M = [], [], d.get("membri") or [d]
    for p, pf in enumerate(n["piete"]):
        for s in (0, 1):
            x = [0.0 if v == n["lipsa"] else int(v) * c for v, c in zip(X[p, s], n["scara"])]
            y = {ce: [0.0] * 6 for ce in ("rata", "castig", "suma")}
            for m in M:
                z0 = [min(max((x[q["i"]] - a) / b, -C["taie"]), C["taie"]) for q, a, b in zip(m["intrari"], m["med"], m["ab"])]
                for ce in y:
                    for S in m["retele"][ce]:
                        z = np.array(z0)
                        for l, (W, b) in enumerate(S):
                            z = z @ lat(W) + lat(b)
                            z = np.tanh(z) if l < len(S) - 1 else z
                        y[ce] = [a + b / len(m["retele"][ce]) / len(M) for a, b in zip(y[ce], z)]
            v = [d["q_usd"] * np.exp(min(max(r, C["rata_lim"][0]), C["rata_lim"][1])) * e * C["castig_pb"] / 1e4 for r, e in zip(y["rata"], y["castig"])]
            b = int(np.argmax(v))
            K.append(b if v[b] > 0 and (d["piete"] is None or pf in d["piete"]) and pf not in n["motive"] else -1)
            V.append(v)
    return K, np.array(V)


def test_pagina_reface_hotararea():
    """Din cele două răspunsuri ale serverului, o formulă scrisă separat dă același braț ca `retea.calculeaza`, pe toate piețele, iar valorile diferă cu mai puțin de o miime. La un creier și la un „sfat”."""
    d = _proba()
    Z, fisa = d["Z"], d["fisa"]
    n0 = len(Z) - 30
    X = I.calculeaza(Z, d["btc_eth"], int(d["T0"]), fisa, d["trecut"], n0).reshape(-1, 2, I.D)      # 30 de minute × 5 piețe adevărate, puse ca 150 de piețe
    pf = np.array([f"PF_{j}USD" for j in range(len(X))])
    T = _tabel_facut(n=9000, zile=8)
    T["X"] = np.nan_to_num(X.reshape(-1, I.D)[np.arange(9000) % (2 * len(X))]) + np.random.default_rng(1).normal(size=(9000, I.D)) * .1
    T["piata"] = pf[(np.arange(9000) // 2) % 130]            # 20 de piețe rămân necunoscute
    T["minut"] = np.sort(T["minut"])[np.random.default_rng(2).permutation(9000)]
    for b, nume in enumerate(("val_n15", "misc15", "ln_S", "ora_sin", "btc15", "activitate")):      # fiecare braț câștigă din altceva, ca hotărârile să fie amestecate
        x = T["X"][:, I.IX[nume]]
        T["usd"][:, b] = 100 + 60 * b
        T["rez"][:, b] = T["rez30"][:, b] = T["usd"][:, b] * 60e-4 * np.tanh((x - x.mean()) / (x.std() + 1e-6))
    G = {**GENE, "grupuri": list(F.SURSE), "seminte": 2, "treceri": 20}
    A, B = R.antreneaza(T, {**G, "straturi": [24, 12]}, samanta=1), R.antreneaza(T, G, samanta=2)
    g = np.random.default_rng(3)                             # ca la cele din Arenă: rețeaua câștigului are alt număr de neuroni, cu greutăți foarte mici, apoi foarte mari
    AR = {**B, "gene": {**B["gene"], "arena": 1}, "castig": [[[(g.normal(size=(len(B["ix"]), 6)) * 1e-3).astype("f4"), np.zeros(6, "f4")], [np.eye(6, dtype="f4") * 100, g.normal(size=6).astype("f4") * .1]]] * 2}
    noduri = shutil.which("node")
    for nume, M in (("ada-1", A), ("sfat-1", R.sfat([A, B])), ("arena-1", AR)):
        cale = TMP / "neuroni" / f"{nume}.npz"
        cale.parent.mkdir(exist_ok=True)
        R.salveaza(cale, M, id=nume, nume=nume)
        bune = np.arange(len(X)) % 17 != 3
        k, _pret, _suma = R.calculeaza(M, np.nan_to_num(X), pf)
        k = np.where(bune[:, None], k, -1)
        c = N.minut(1234567890, pf, X, bune, {nume: (k, np.zeros(k.shape), None)}, motive={p: "încă se adună date despre ea" for p in pf[~bune]})
        r, n = json.loads(json.dumps(N.retea(cale))), json.loads(c)
        assert n["piete"] == pf.tolist() and n["conduce"] == "batran" and len(set(k.ravel())) >= 5 and .1 < (k >= 0).mean() < .95
        K, V = _pagina(r, n)
        v = R.valori(M, np.nan_to_num(X))[0].reshape(-1, 6)
        assert K == k.ravel().tolist() == n["creiere"][nume]["k"], sum(a != b for a, b in zip(K, k.ravel()))
        assert np.abs(V - v).max() < 1e-3 and np.abs(V - v).max() < 1e-3 * np.abs(v).max(), np.abs(V - v).max()
        if noduri:                                           # și în JavaScript, exact ca pagina
            for f, x in (("r.json", json.dumps(r)), ("n.json", c.decode()), ("f.js", FORMULA_JS)):
                (TMP / "neuroni" / f).write_text(x, "utf-8")
            o = json.loads(subprocess.run([noduri, *(str(TMP / "neuroni" / f) for f in ("f.js", "r.json", "n.json"))], capture_output=True, timeout=60, check=True).stdout)
            assert o["k"] == K and np.abs(np.array(o["v"]) - v).max() < 1e-3


def test_numele_intrarilor():
    """Fiecare din cele 89 are un nume pe înțeles, altul pe fiecare parte, fără vorbe de laborator; iar valoarea arătată e cea adevărată."""
    L = N.intrari_om()
    assert [x["nume"] for x in L] == I.NUME and {x["grup"] for x in L} == {g for g, _n in N.GRUPURI} and [x["i"] for x in L] == list(range(89))
    for parte in ("om_long", "om_short"):
        assert len({x[parte] for x in L}) == 89 and all(8 < len(x[parte]) <= 100 and not re.search(r"ghic|garant|softmax|neuron|sigma|spread|_|[şţ{}]", x[parte]) for x in L), parte
    for a, b in (("val_n5", "val_o5"), ("adanc_n15", "adanc_o15"), ("lichid_n15", "lichid_o15"), ("toate_n5", "toate_o5"), ("platit_n", "platit_o")):
        assert N.OM[a][1] == N.OM[b][2] and N.OM[a][2] == N.OM[b][1] != N.OM[a][1]      # ce vine spre LONG e de partea cealaltă la SHORT
    d = _proba()
    m = len(d["Z"]) - 1
    x = I.calculeaza(d["Z"], d["btc_eth"], int(d["T0"]), d["fisa"], d["trecut"], m)[0].astype(float)
    zis = lambda n, p, s: _arata(N.OM[n][3], x[p, s, I.IX[n]], x[p, s])
    ultim = d["Z"][m - 5:m]
    for p in range(len(d["piete"])):
        vandut, cumparat = ultim[:, p, I.FLUX.index("ns")].sum(), ultim[:, p, I.FLUX.index("nb")].sum()
        assert abs(zis("val_n5", p, 0) - vandut) < 1e-2 and abs(zis("val_n5", p, 1) - cumparat) < 1e-2 and abs(zis("val_o5", p, 0) - cumparat) < 1e-2
        S, sig, F_ = d["Z"][m, p, I.NF + 2], d["Z"][m, p, I.NF + 3], d["Z"][:, p, I.NF]
        assert abs(zis("ln_S", p, 0) - S / 100) < 1e-4 and abs(zis("ln_sigma", p, 1) - sig / 100) < 1e-4
        misc = 100 * np.log(F_[m] / F_[m - 5])               # în procente; la SHORT, semnul e întors
        if abs(misc) < 5.9 * sig * 5 ** .5 / 100:
            assert abs(zis("misc5", p, 0) - misc) < 1e-3 and abs(-zis("misc5", p, 1) - misc) < 1e-3 and N.OM["misc5"][4] == 1
    assert abs(_arata(N.OM["fin_primita"][3], -np.log1p(2.5), None) + .025) < 1e-9 and abs(_arata(N.OM["ieri_k2"][3], -3 / 4, None) + 3) < 1e-9 and abs(_arata(N.OM["scor14_k2"][3], np.tanh(2 / 3), None) - 2) < 1e-9


def _arata(val, x, rand):
    """Regulile din contract pentru „valoarea pe înțeles”."""
    fel, a = val[0], val[1]
    S, sig = (10 * np.exp(rand[0]), 10 * np.exp(rand[1])) if rand is not None else (0, 0)
    return {"exp": lambda: a * np.exp(x), "ln1p": lambda: a * np.expm1(x), "lin": lambda: a * x, "semn": lambda: np.sign(x) * a * np.expm1(abs(x)), "raport": lambda: a * x / (1 - abs(x)), "scor": lambda: a * np.arctanh(x),
            "miscare": lambda: a * x * sig, "spread": lambda: a * (x * max(S / 2, 2.5) + val[3] * S / 2)}[fel]()


def test_minutul_pentru_pagina():
    """`neuroni.json` rămâne sub 80 KB și la 195 de piețe cu 12 creiere; păstrează piețele pe care se stă; lipsurile și motivele sunt scrise; intrările se citesc înapoi aproape exact."""
    import base64
    g = np.random.default_rng(0)
    pf, X = np.array([f"PF_PIATA{j}USD" for j in range(195)]), g.normal(size=(195, 2, I.D)).astype("f4") * np.exp(g.normal(size=I.D))
    bune = np.arange(195) % 10 != 0
    X[190] = np.nan
    X[:, :, :2] = np.log([2.0, .8])                          # S = 20 pb, sigma = 8 pb
    X[190] = np.nan
    bune[190] = False
    C = {}
    for j in range(12):
        k = np.where((np.arange(195) < 60)[:, None] & bune[:, None], g.integers(0, 6, (195, 2)), -1)
        C[f"ada-{j}"] = (k, np.where(k >= 0, 273.4, 0), pf[:100] if j else None)
    t = time.perf_counter()
    c = N.minut(1766666640, pf, X, bune, C, "ada-3", {"PF_XUSD"}, {"PF_PIATA10USD": "piața e suspendată"})
    ms = 1000 * (time.perf_counter() - t)
    n = json.loads(c)
    ix = [int(re.search(r"\d+", p).group()) for p in n["piete"]]
    assert len(c) < 80_000 and ms < 500 and len(ix) >= 80 and set(j for j in range(60) if bune[j]) <= set(ix) and ix == sorted(ix), (len(c), ms, len(ix))
    q = np.frombuffer(base64.b64decode(n["X"]), "<i2").reshape(len(ix), 2, I.D)
    vad = [i for i, j in enumerate(ix) if j != 190]
    assert np.abs(q[vad] * np.array(n["scara"]) - X[ix][vad]).max() < 1e-3 and (q[vad] != N.LIPSA).all()
    assert n["conduce"] == "ada-3" and n["piete_oprite"] == ["PF_XUSD"] and set(n["motive"]) == {p for p, j in zip(n["piete"], ix) if not bune[j]} and (10 not in ix or n["motive"]["PF_PIATA10USD"] == "piața e suspendată")
    a = n["creiere"]["ada-1"]
    assert len(a["k"]) == len(a["usd"]) == len(a["pb"]) == 2 * len(ix) and all((k < 0) == (u == 0) == (p == 0) for k, u, p in zip(a["k"], a["usd"], a["pb"]))
    assert all(abs(p - max(5, 10 + I.BRATE[k] * 8)) < .06 for k, p in zip(a["k"], a["pb"]) if k >= 0)      # S/2 + k · sigma, cel puțin 5 pb
    gol = json.loads(N.minut(60, pf, X, bune, {}, text="Niciun creier nu trăiește încă."))
    assert gol["creiere"] == {} and gol["text"] and gol["conduce"] == "batran" and len(gol["piete"]) >= 100
    d = TMP / "minut"
    d.mkdir()
    assert json.loads(N.raspuns_minut(d))["stare"] == "oprit"      # niciun minut scris încă
    N.scrie(d / "neuroni.json", 1766666640, pf, X, bune, C)
    r, v = json.loads(N.raspuns_minut(d, 1766666640 + 70)), json.loads(N.raspuns_minut(d, 1766666640 + 999))
    assert r["stare"] == "merge" and v["stare"] == "oprit" and v["t"] == r["t"] == 1766666640 and r["X"] == v["X"] and not list(d.glob("*.tmp"))
    (d / "neuroni.json").write_text('{"versiune":1,"t":17', "utf-8")
    assert json.loads(N.raspuns_minut(d))["stare"] == "oprit"


def test_rutele():
    """Cele două adrese răspund prin aplicație, pe loc (fără memoria paginilor), cu 304 la aceeași etichetă și fără să iasă din dosarul creierelor."""
    from pariuai import config, web, web_cache
    vechi, config.DATA_DIR = config.DATA_DIR, TMP / "web"
    try:
        M = R.antreneaza(_tabel_facut(), GENE, samanta=1)
        (TMP / "web/creiere/modele").mkdir(parents=True)
        R.salveaza(TMP / "web/creiere/modele/ada-1.npz", M, id="ada-1", nume="Ada I")
        (TMP / "web/creiere/modele/stricat.npz").write_bytes(b"x")
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=TMP / "web/x.db")))
        r = {x.path: x.endpoint for x in app.routes if getattr(x, "path", "").startswith("/api/creiere")}
        cer = lambda i, e="": r["/api/creiere/retea"](types.SimpleNamespace(headers={"if-none-match": e} if e else {}), i)
        a = cer("ada-1")
        d = json.loads(a.body)
        assert a.status_code == 200 and d["nume"] == "Ada I" and d["sha"] in a.headers["etag"] and a.headers["cache-control"] == "no-cache" and d["parametri"] == R.parametri(M)
        b = cer("ada-1", a.headers["etag"])
        assert b.status_code == 304 and b.body == b"" and cer("ada-1", '"alta"').status_code == 200
        assert [cer(i).status_code for i in ("", "../registru", "Ada-1", "nu-exista", "stricat")] == [400, 400, 400, 404, 503]
        q = r["/api/creiere/neuroni"]()
        assert q.status_code == 200 and json.loads(q.body)["stare"] == "oprit" and all(p.startswith(web_cache.NU_PASTRA) for p in r)
    finally:
        config.DATA_DIR = vechi


# ---------- paznicul ----------
def test_paznicul():
    """Pornește numai cu steagul, repornește ce moare, oprește la „0”; importul nu încarcă numpy."""
    r = subprocess.run([sys.executable, "-c", "import sys;sys.path.insert(0,sys.argv[1]);import pariuai.creiere;sys.exit('numpy' in sys.modules)", str(RAD)], timeout=60)
    assert r.returncode == 0
    d, note, stop, porniri = TMP / "paznic", [], threading.Event(), []
    d.mkdir()

    def porneste(rad, dos):
        porniri.append(time.monotonic())
        prog = "import sys;sys.exit(4)" if len(porniri) == 1 else "import sys;sys.stdin.read()"
        return C.porneste_copil(rad, dos, [sys.executable, "-c", prog])
    fir = threading.Thread(target=C.supravegheaza, args=(d, d / "date/creiere", stop, note.append, porneste, (.05, .1), .03), daemon=True)
    fir.start()
    time.sleep(.3)
    assert not porniri
    (d / "CREIERE").write_text("1\n")
    _asteapta(lambda: len(porniri) >= 2)
    assert any("s-a oprit (cod 4)" in m for m in note), note
    (d / "CREIERE").write_text("0 până luni\n")
    _asteapta(lambda: any("oprite din steagul CREIERE" in m for m in note))
    n = len(porniri)
    time.sleep(.3)
    assert len(porniri) == n
    stop.set()
    fir.join(10)
    assert not fir.is_alive()


def _asteapta(f, s=300):                              # cât să prindă și un calculator ocupat; se întoarce de îndată ce s-a întâmplat
    t = time.monotonic()
    while not f():
        assert time.monotonic() - t < s, "a durat prea mult"
        time.sleep(.02)


def test_procesul_intreg():
    """`python -m pariuai.creiere` pornit ca pe stație, cu trei candidați în trei procese ajutătoare: scrie starea, naște, iar la închiderea conductei iese ordonat și nu lasă nimic în urmă."""
    d, _t = _dosar_fabrica("proces")
    _comenzi(d, pornit=True, putere="medie")
    pv = time.time() % 18000                                 # lângă o decizie P+V nu se naște nimeni: atunci se verifică numai pornirea și oprirea
    p = subprocess.Popen([sys.executable, "-X", "utf8", "-m", "pariuai.creiere", "--dosar", str(d / "creiere"), "--date", str(d), "--parinte", str(os.getpid())], cwd=str(RAD), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, env=dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1"))
    f, naste = d / "creiere/stare.json", 900 <= pv <= 16900
    _asteapta(lambda: p.poll() is not None or (f.exists() and (not naste or json.loads(f.read_text("utf-8"))["specii"][0]["vii"] > 0)), 60)
    assert (d / "creiere/vii.json").exists()
    p.stdin.close()
    cod = p.wait(60)
    text = p.stdout.read().decode("utf-8")
    assert cod == 0 and "oprit, cod 0" in text and "încarc modulele" in text and "bucla merge" in text and (d / "creiere/proces.viu").exists(), text
    s = json.loads((d / "creiere/stare.json").read_text("utf-8"))
    assert s["stare"] == "oprit" and s["regula"] and s["protocol"] == F.PROT["amprenta"][:12] and "nu merg" not in text, text
    assert not naste or (any(x["stare"] == "viu" for x in s["creiere"]) and len(s["creiere"]) >= 3), text


if __name__ == "__main__":
    main()
