import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 40 — S4 (mandatul 06 §2): profilul rețelei care crește singură și backendurile calculelor dominante.
- pasul rețelei scrie profilul pe etape (ceas + procesorul firului) în `neuronal_profil`;
- referința numpy din `neuronal_backend` e bit cu bit bucla de până acum;
- fiecare backend CPU (numpy_bucati, einsum) dă aceiași parametri în toleranța declarată, pe aceleași loturi;
- un backend mai rapid care greșește e prins de toleranță și NU e activat;
- IC-ul vectorizat = referința (bare mici, egalități, valori lipsă → referința);
- lucrarea pe placa video: o singură lucrare (fără dubluri), numai cu env_kronos, niciodată de pe o bază de test;
  scriptul ei rulează (numpy; torch dacă există) și scrie rezultatul cu toleranțele."""
import json
import os
import pickle
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import neuronal  # noqa: E402

H = 3_600_000


def _db(d: Path, S: int = 30, zile: int = 26, seed: int = 4) -> tuple:
    rng = np.random.default_rng(seed)
    T = zile * 24
    T0 = 1_796_000_000_000 // H * H
    mid = 100 * np.exp(np.cumsum(rng.normal(0, 0.003, (T, 1)) + rng.normal(0, 0.006, (T, S)), axis=0))
    db = d / "m.db"
    con = sqlite3.connect(db)
    try:
        con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
        con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j], mid[i, j], mid[i, j], mid[i, j], 5000.0)
                         for i in range(T) for j in range(S)])
        con.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)",
                        [(f"S{j}/USD:USD", T0 + i * H, mid[i, j] * 0.9998, mid[i, j] * 1.0002, 0.0004)
                         for i in range(T) for j in range(S)])
        con.commit()
    finally:
        con.close()
    return db, T0 + (T - 1) * H


def _epoca_veche(net, Z, y, ordine):
    """Bucla din `Retea.invata` de dinainte de S4 (copiată literal), pentru comparația bit cu bit."""
    LOT, LR, L2 = neuronal.LOT, neuronal.LR, neuronal.L2
    A = net._adam
    n = len(Z)
    for i in range(0, n, LOT):
        j = ordine[i:i + LOT]
        z, t = Z[j], y[j]
        h = np.tanh(z @ net.W + net.b)
        e = (h @ net.a + net.c - t) / len(j)
        ga = h.T @ e + L2 * net.a
        gc = np.array([e.sum()])
        dh = np.outer(e, net.a) * (1 - h * h)
        gW = z.T @ dh + L2 * net.W
        gb = dh.sum(axis=0)
        A[4] += 1
        k = A[4]
        noi = []
        for (m, s), g in zip(A[:4], (gW, gb, ga, gc)):
            m *= 0.9; m += 0.1 * g
            s *= 0.999; s += 0.001 * g * g
            noi.append(LR * (m / (1 - 0.9 ** k)) / (np.sqrt(s / (1 - 0.999 ** k)) + 1e-8))
        net.W -= noi[0]; net.b -= noi[1]; net.a -= noi[2]; net.c -= float(noi[3][0])


def _retea(d=13, k=9, seed=3):
    net = neuronal.Retea(d, seed=seed)
    for _ in range(k - 1):
        net.adauga_neuron()
    net.a = np.random.default_rng(seed).normal(0, 0.2, net.neuroni)
    return net


def _date(n=9000, d=13, seed=7):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, d))
    y = np.clip(np.tanh(X[:, 0] - 0.5 * X[:, 3]) + rng.normal(0, 0.5, n), -3, 3)
    return X, y


def test_referinta_bit_cu_bit_si_backendurile_cpu():
    from pariuai import neuronal_backend as nb
    X, y = _date()
    net = _retea()
    net.mu, net.sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    a, b = nb._clona(net), nb._clona(net)
    a.invata(X, y, 2)                                       # noul cod, backend implicit = referința
    Z = b.norm(X)
    b._adam = [[np.zeros_like(p), np.zeros_like(p)] for p in (b.W, b.b, b.a, np.zeros(1))] + [0]
    for _ in range(2):
        _epoca_veche(b, Z, y, b.rng.permutation(len(Z)))
    assert np.array_equal(nb._params(a), nb._params(b)), "referința nu mai e bit cu bit bucla veche"
    for bk in ("numpy_bucati", "einsum"):
        c = nb._clona(net)
        c.invata(X, y, 2, backend=bk)
        ab = float(np.max(np.abs(nb._params(c) - nb._params(a)) / np.maximum(1.0, np.abs(nb._params(a)))))
        assert ab <= nb.TOL_F64, (bk, ab)
    # proba nu consumă din generatorul rețelei (ordinea loturilor de după rămâne aceeași)
    s0 = net.rng.bit_generator.state
    r = nb.proba(net, net.norm(X), y, loturi=3)
    assert net.rng.bit_generator.state == s0
    pe = {x["backend"]: x for x in r}
    assert pe["numpy"]["trecut"] == 1 and pe["numpy_bucati"]["trecut"] == 1 and pe["einsum"]["trecut"] == 1, r
    assert pe["torch_cpu"]["disponibil"] in (0, 1) and "torch_cuda" in pe
    print(f"  ✔ referința = bucla veche bit cu bit; numpy_bucati / einsum în toleranța {nb.TOL_F64:g} "
          f"(abateri {pe['numpy_bucati']['abatere']:.1e} / {pe['einsum']['abatere']:.1e}); proba nu atinge generatorul rețelei")


def test_backend_rapid_dar_gresit_nu_e_activat():
    from pariuai import neuronal_backend as nb
    X, y = _date(6000)
    net = _retea(k=5)
    net.mu, net.sd = X.mean(axis=0), X.std(axis=0) + 1e-9

    def gresit(net_, Z, y_, ordine, LOT, LR, L2):          # „foarte rapid”, dar sare peste jumătate din loturi
        nb.epoca_numpy(net_, Z[: len(Z) // 2], y_[: len(Z) // 2], ordine[ordine < len(Z) // 2], LOT, LR, L2)

    vechi = dict(nb.EPOCI)
    try:
        nb.EPOCI["gresit"] = gresit
        orig = nb.disponibile
        nb.disponibile = lambda: {**orig(), "gresit": (True, "")}
        nb._ales.clear()
        x = nb.alege("test_gresit", net, net.norm(X), y, fortat=True, loturi=3)
    finally:
        nb.EPOCI.clear(); nb.EPOCI.update(vechi)
        nb.disponibile = orig
        nb._ales.clear()
    pe = {r["backend"]: r for r in x["probe"]}
    assert pe["gresit"]["trecut"] == 0 and pe["gresit"]["abatere"] > nb.TOL_F64, pe["gresit"]
    assert x["backend"] != "gresit" and x["backend"] in ("numpy", "numpy_bucati", "einsum"), x["backend"]
    print(f"  ✔ un backend care sare loturi (abatere {pe['gresit']['abatere']:.2e}) e respins; activ: {x['backend']}")


def test_ic_vectorizat_egal_cu_referinta():
    from pariuai import neuronal_backend as nb
    rng = np.random.default_rng(11)
    n_bare, piete = 120, 25
    ts = np.repeat(np.arange(n_bare) * H, piete)
    p = np.round(rng.normal(0, 1, len(ts)), 1)              # egalități multe (rang mediu)
    y = rng.normal(0, 1, len(ts)) + 0.2 * p
    mic = ts < 5 * H                                        # 5 bare cu < 10 piețe → excluse de ambele
    keep = ~mic | (np.tile(np.arange(piete), n_bare) < 6)
    p, y, ts = p[keep], y[keep], ts[keep]
    r, v = neuronal.ic_ref(p, y, ts), nb.ic_vect(p, y, ts)
    assert abs(r - v) <= nb.TOL_IC, (r, v)
    # bară constantă (fără variație) → NaN la ambele, deci exclusă din medie
    p2 = p.copy(); p2[ts == 10 * H] = 1.0
    assert abs(neuronal.ic_ref(p2, y, ts) - nb.ic_vect(p2, y, ts)) <= nb.TOL_IC
    # valori lipsă → vectorizatul refuză, selectorul folosește referința
    p3 = p.copy(); p3[3] = np.nan
    assert nb.ic_vect(p3, y, ts) is None
    assert neuronal.ic(p3, y, ts) == neuronal.ic_ref(p3, y, ts) or (np.isnan(neuronal.ic(p3, y, ts)) and np.isnan(neuronal.ic_ref(p3, y, ts)))
    assert np.isnan(nb.ic_vect(p[:30], y[:30], ts[:30]))
    print(f"  ✔ IC vectorizat = referința ({v:+.6f} față de {r:+.6f}); bare mici / constante excluse la fel; lipsă → referința")


def test_pasul_scrie_profilul_si_rezultatul_e_acelasi():
    from pariuai import neuronal_backend as nb
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        d = Path(t)
        db, last = _db(d)
        nb._ales.clear()
        r = neuronal.pas(db, d, acum_ms=last - H, zile_validare=5)
        assert "neuroni" in r and r.get("backend") and r.get("profil"), r
        assert r.get("placa") is None, r                    # baza de test: nicio lucrare pe stație
        con = sqlite3.connect(db)
        try:
            pr = con.execute("SELECT retea, etape, backend, ic_backend, randuri FROM neuronal_profil").fetchall()
            bk = con.execute("SELECT backend, trecut, activ, disponibil FROM neuronal_backend WHERE sarcina = 'ora'").fetchall()
        finally:
            con.close()
        assert len(pr) == 1 and pr[0][0] == "ora", pr
        e = json.loads(pr[0][1])
        for k in ("citire", "trasaturi", "filtru", "pregatire", "antrenare", "ic", "scriere"):
            assert k in e["etape"] and e["etape"][k]["ms"] >= 0 and e["etape"][k]["cpu_ms"] >= 0, (k, e["etape"].keys())
        assert e["dominanta"] in e["etape"] and e["total_ms"] > 0
        assert sum(x[2] for x in bk) == 1 and {x[0] for x in bk} >= {"numpy", "numpy_bucati", "einsum"}, bk
        assert all(x[1] == 1 for x in bk if x[3] == 1), bk
        # același pas cu referința forțată: aceeași cifră (în toleranță)
        net0 = (d / "neuronal.pkl").read_bytes()
        rez = {}
        for bk_ in ("numpy", "einsum"):
            (d / "neuronal.pkl").write_bytes(net0)
            nb._ales["ora"] = {"backend": bk_, "la": 4e18, "probe": [], "scris": 1}
            rez[bk_] = neuronal.pas(db, d, acum_ms=last, zile_validare=5)
        nb._ales.clear()
        a, b = rez["numpy"], rez["einsum"]
        assert a["backend"] == "numpy" and b["backend"] == "einsum", (a, b)
        assert a["neuroni"] == b["neuroni"] and abs(a["ic_validare"] - b["ic_validare"]) <= 1e-9, (a, b)
        con = sqlite3.connect(db)
        try:
            n = con.execute("SELECT COUNT(*) FROM neuronal_profil").fetchone()[0]
        finally:
            con.close()
        assert n == 2, n                                     # (retea, ts): același ts rescris, nu dublat
    print(f"  ✔ profilul pe 7 etape în neuronal_profil (dominanta: {e['dominanta']}, {e['total_ms']:.0f} ms); proba scrisă, "
          f"un singur backend activ; cu numpy / einsum aceeași IC ({a['ic_validare']:+.6f})")


def test_lucrarea_pe_placa():
    from pariuai import neuronal_backend as nb
    X, y = _date(5000)
    net = _retea(k=4)
    net.mu, net.sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    net.invata(X, y, 1)
    Z = net.norm(X)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        rad, rap = Path(t) / "AITrading_lucru", Path(t) / "AITrading" / "rapoarte"
        (rad / "modele").mkdir(parents=True)
        assert nb.pune_lucrarea_gpu(rad, rap, net, Z, y)["stare"] == "fara_env_kronos"
        (rad / "modele" / "env_kronos").mkdir()
        s1 = nb.pune_lucrarea_gpu(rad, rap, net, Z, y)
        assert s1["stare"] == "pus_in_coada", s1
        j = json.loads((rad / "lucrari" / "coada" / f"{nb.LUCRARE_GPU}.json").read_text(encoding="utf-8"))
        assert j["python"] == "kronos" and j["script"] == nb.SCRIPT_GPU and j["resursa"] == "gpu_neuronal", j
        assert nb.pune_lucrarea_gpu(rad, rap, net, Z, y)["stare"] == "in_coada"       # fără dubluri
        assert len(list((rad / "lucrari" / "coada").glob("*.json"))) == 1
        # scriptul rulează (aici cu interpretorul testelor: numpy; torch numai dacă există) și scrie rezultatul
        env = dict(os.environ, AITRADING_PROIECT=str(Path(t) / "AITrading"), PYTHONIOENCODING="utf-8")
        p = subprocess.run([sys.executable, str(rad / "modele" / nb.SCRIPT_GPU), nb.DATE_GPU], cwd=str(rad / "modele"),
                           env=env, capture_output=True, text=True, timeout=600)
        assert p.returncode == 0, p.stdout[-2000:] + p.stderr[-2000:]
        rez = nb.citeste_banc(rap)
        assert rez.get("rezultate") and rez["rezultate"][0]["backend"] == "numpy" and rez["rezultate"][0]["trecut"] == 1, rez
        assert rez["randuri"] == 5000 and rez["neuroni"] == 4 and rez["toleranta_f64"] == nb.TOL_F64
        tc = [x for x in rez["rezultate"] if x["backend"] == "torch_cpu"]
        if tc and "s_epoca" in tc[0]:                        # cu torch: aceleași actualizări în toleranța float64
            assert tc[0]["trecut"] == 1 and tc[0]["abatere_param"] <= nb.TOL_F64, tc
        assert nb.pune_lucrarea_gpu(rad, rap, net, Z, y)["stare"] == "rezultat_gata"
        # o bază care nu e a aplicației nu pune lucrări pe stație
        assert nb.dosare(Path(t) / "m.db") == (None, None)
    print(f"  ✔ lucrarea pe placă: o singură lucrare în env_kronos (gpu_neuronal), scriptul scrie rezultatul "
          f"({', '.join(x['backend'] + ('✔' if x.get('trecut') else '✘') for x in rez['rezultate'])}); bazele de test nu pun lucrări")


if __name__ == "__main__":
    teste = [test_referinta_bit_cu_bit_si_backendurile_cpu, test_backend_rapid_dar_gresit_nu_e_activat,
             test_ic_vectorizat_egal_cu_referinta, test_pasul_scrie_profilul_si_rezultatul_e_acelasi, test_lucrarea_pe_placa]
    for t in teste:
        t()
    print(f"test_ai_40: OK ({len(teste)} verificări)")
