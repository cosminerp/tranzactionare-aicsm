"""Capacitatea L1 (TAI-10H H07): ultima cotație din [T − 60 s, T]; nicio cotație de după intrare; fără cotație → necunoscută."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import capacitate_l1 as C  # noqa: E402

T = 1_797_000_000_000


def t01_ultima_cotatie_din_fereastra():
    for sens in (1, -1):
        cot = [(T - 59_000, 12.0, 12.0), (T - 1_000, 3.0, 3.0)]                    # 12 disponibile la T − 59 s, 3 la T − 1 s
        assert C.incape(cot, T, sens, 10.0) == {0.25: True, 0.50: False, 1.00: False}
        assert C.incape([(T + 1_000, 50.0, 50.0)], T, sens, 10.0) is None            # o singură cotație la T + 1 s: necunoscută
        assert C.incape([(T - 60_001, 50.0, 50.0)], T, sens, 10.0) is None           # prea veche
        assert C.incape([(T - 60_000, 50.0, 50.0), (T + 1, 1.0, 1.0)], T, sens, 10.0) == {0.25: True, 0.50: True, 1.00: True}   # capătul inclus
        assert C.incape([(T, 3.0, 3.0)], T, sens, 10.0) == {0.25: True, 0.50: False, 1.00: False}                               # T inclus
    assert C.incape([(T - 1_000, 100.0, 1.0)], T, 1, 10.0)[0.25] is False and C.incape([(T - 1_000, 100.0, 1.0)], T, -1, 10.0)[1.00] is True   # LONG = ask, SHORT = bid
    assert C.incape([(T - 1_000, None, None)], T, 1, 10.0) is None
    print("OK   ultima cotație din [T − 60 s, T]: 12 la T − 59 s și 3 la T − 1 s → încape doar 0,25×; o cotație la T + 1 s → necunoscută; LONG și SHORT")


if __name__ == "__main__":
    t01_ultima_cotatie_din_fereastra()
    print("REZULTAT: TOATE OK")
