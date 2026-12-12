import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 42 — S4, reparația alegerii backendului (rularea 45).
Pe stație, după a doua repornire, proba de o singură rundă (12 loturi, sub concurență) a ales `einsum`, iar antrenarea
orară a crescut de la 7,0 la 15,7 s (aceleași rezultate, doar mai lent). Acum: 3 runde intercalate, mediana, și referința
(numpy) se părăsește numai pentru un backend mai rapid cu ≥ 10%. Verificări:
- `decide`: 5% mai rapid → rămâne numpy; 20% mai rapid → candidatul; cel mai rapid, dar peste toleranță → numpy;
- `proba`: 3 timpi pe backend, timpul = mediana, abaterea din prima rundă;
- o rundă zgomotoasă a referinței (ca pe stație) nu mai mută antrenarea pe un backend mai lent;
- memoria procesului (working set / RSS) intră în profilul pasului (vârful de 2.066 MB din 16:15 UTC nu era atribuit)."""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import neuronal, neuronal_backend as nb  # noqa: E402


def _retea_date(n=8000, k=6, seed=3):
    rng = np.random.default_rng(seed)
    X = rng.normal(0, 1, (n, 13))
    y = np.clip(np.tanh(X[:, 0]) + rng.normal(0, 0.5, n), -3, 3)
    net = neuronal.Retea(13, seed=seed)
    for _ in range(k - 1):
        net.adauga_neuron()
    net.a = rng.normal(0, 0.2, net.neuroni)
    net.mu, net.sd = X.mean(axis=0), X.std(axis=0) + 1e-9
    return net, net.norm(X), y


def test_decizia_cu_marja():
    r = lambda b, ms, t=1: {"backend": b, "ms_lot": ms, "trecut": t}           # noqa: E731
    assert nb.decide([r("numpy", 10.0), r("einsum", 9.5)]) == "numpy"           # 5%: nu merită
    assert nb.decide([r("numpy", 10.0), r("numpy_bucati", 8.0)]) == "numpy_bucati"
    assert nb.decide([r("numpy", 10.0), r("einsum", 2.0, t=0)]) == "numpy"      # cel mai rapid, dar greșit
    assert nb.decide([r("numpy", None), r("einsum", 3.0), r("numpy_bucati", 4.0)]) == "einsum"
    assert nb.decide([]) == "numpy"
    print(f"  ✔ decizia: referința se părăsește numai pentru ≥ {nb.MARJA_SCHIMBARE:.0%} mai rapid și în toleranță")


def test_proba_in_runde():
    net, Z, y = _retea_date()
    rez = {r["backend"]: r for r in nb.proba(net, Z, y, backenduri=["numpy", "numpy_bucati", "einsum"], loturi=3)}
    for b in ("numpy", "numpy_bucati", "einsum"):
        r = rez[b]
        assert len(r["ms_runde"]) == nb.RUNDE and nb.RUNDE >= 3, r      # rularea 46: 7 runde scurte (era 3)
        assert abs(r["ms_lot"] - float(np.median(r["ms_runde"]))) < 1e-3, r
        assert r["trecut"] == 1 and r["abatere"] <= nb.TOL_F64, r
    print(f"  ✔ proba: {nb.RUNDE} runde intercalate pe backend, timpul = mediana, toleranța verificată")


def test_o_runda_zgomotoasa_nu_muta_backendul():
    net, Z, y = _retea_date()
    vechi = dict(nb.EPOCI)
    apeluri = {"n": 0}

    def numpy_zgomot(*a):                                # prima rundă a referinței: procesorul ocupat de altcineva
        apeluri["n"] += 1
        if apeluri["n"] == 1:
            time.sleep(0.25)
        return vechi["numpy"](*a)

    def mai_lent(*a):                                    # candidatul: aceleași formule, mereu cu 30% mai lent
        t = time.perf_counter()
        vechi["numpy"](*a)
        time.sleep(0.3 * (time.perf_counter() - t) + 0.002)

    try:
        nb.EPOCI["numpy"] = numpy_zgomot
        nb.EPOCI["einsum"] = mai_lent
        rez = nb.proba(net, Z, y, backenduri=["numpy", "einsum"], loturi=3)
        o_runda = {r["backend"]: r["ms_runde"][0] for r in rez}
        assert o_runda["numpy"] > o_runda["einsum"], o_runda   # cu o singură rundă s-ar fi ales candidatul mai lent
        assert nb.decide(rez) == "numpy", rez
    finally:
        nb.EPOCI.clear(); nb.EPOCI.update(vechi)
    print(f"  ✔ o rundă zgomotoasă a referinței ({o_runda['numpy']:.1f} față de {o_runda['einsum']:.1f} ms/lot) "
          f"nu mai mută antrenarea pe backendul mai lent (mediana pe 3 runde)")


def test_memoria_in_profil():
    import os
    m = nb.rss_mb()
    if m is None:                                        # nu oprește actualizarea; profilul arată None
        print(f"  ! memoria procesului nu se poate citi pe {os.name}")
    else:
        assert m > 0
    c = nb.Cronometru()
    with c("alocare"):
        a = np.ones((1500, 1500))
    r = c.rezumat()
    assert "rss_mb" in r and set(r["rss_mb"]) == {"inceput", "sfarsit", "max"} and "fereastra_mb" in r, r
    assert "rss_delta_mb" in r["etape"]["alocare"], r
    del a
    print(f"  ✔ memoria procesului în profil: {m} MB acum; pe etapă Δ {r['etape']['alocare']['rss_delta_mb']} MB")


if __name__ == "__main__":
    teste = [test_decizia_cu_marja, test_proba_in_runde, test_o_runda_zgomotoasa_nu_muta_backendul, test_memoria_in_profil]
    for t in teste:
        t()
    print(f"test_ai_42: OK ({len(teste)} verificări)")
