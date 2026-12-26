"""Lecțiile stau alături: cu ele pornite sau nu, contul face exact aceleași ordine, la aceleași ore, cu aceiași bani. Aceeași înregistrare Kraken (FET și MON, 81 de minute), fără rețea."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("EWT_SIMULARE", "1")
RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from flux_curajos import CeasFals, Flux, reia  # noqa: E402
from test_curajos import gazda  # noqa: E402


def ruleaza(rad, cu):
    d = rad / ("cu" if cu else "fara")
    (d / "lectii").mkdir(parents=True)
    if cu:
        (d / "lectii" / "activ").touch()
    F = Flux()
    C = CeasFals(F.t0)
    P = gazda(d, F, C)
    assert Path(P.date).resolve() == d.resolve() or not cu, P.date
    t = time.perf_counter()
    try:
        reia(P, F, C)
        dt = time.perf_counter() - t
        P.reg.scrie()
        U = P.reg.c.execute("SELECT cont, jucator, piata, t, sens, cum, pret, cant, comision, net FROM umpleri ORDER BY cont, nr").fetchall()
        v = round(P.casa.cont.evalueaza(), 6)
        assert (P.casa.captura is not None) == cu and not P.erori, list(P.erori)
    finally:
        P.inchide()
    return U, v, dt, d


def main():
    with tempfile.TemporaryDirectory(prefix="lectii_alaturi_", ignore_cleanup_errors=True) as tmp:
        A, va, ta, _ = ruleaza(Path(tmp), False)
        B, vb, tb, d = ruleaza(Path(tmp), True)
        assert len(A) > 20 and A == B and va == vb, (len(A), len(B), va, vb)
        L = sorted((d / "lectii" / "intrari").glob("*.json"))
        assert len(L) == 81 and any(json.loads(f.read_text("utf-8"))["evenimente"] for f in L)
        print(f"{len(A)} umpleri și {va:.2f} USD, la fel cu lecții și fără; bucla: {ta:.1f} s fără, {tb:.1f} s cu")
    print("Lecțiile alături de cont: trec")


if __name__ == "__main__":
    main()
