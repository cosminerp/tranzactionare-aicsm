"""TAI-SCALP-01 §5: colectorul pasiv de cotații — dezactivat implicit, izolat, fără date inventate, goluri vizibile."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import scalp_colector as sc  # noqa: E402

T = 1_797_700_000.0


def cot(bid, ask, last=None, vol=1e6, **k):
    x = {"bid": bid, "ask": ask, "bid_size": 3.0, "ask_size": 4.0, "last": last if last is not None else (bid + ask) / 2, "vol24": vol,
         "ts_server": k.pop("srv", None), "ts_primit": k.pop("primit", None), "ts_cotatie": None, "ts_tranzactie": None}
    x.update(k)
    return x


def randuri(d):
    f = sorted((Path(d) / "scalp" / "zi").glob("*.db"))
    out = []
    for p in f:
        c = sqlite3.connect(p)
        out += c.execute("SELECT sec, simbol, bid, ask, control FROM l1 ORDER BY sec, simbol").fetchall()
        c.close()
    return out


def main():
    d = Path(tempfile.mkdtemp())
    # 1. dezactivat implicit; pornește numai cu fișierul-semn
    assert sc.activ(d) is False
    (d / "SCALP_COLECTOR").write_text("da", encoding="utf-8")
    assert sc.activ(d) is True

    c = sc.Colector(d / "scalp", n_piete=2)
    # 2. alege cele mai tranzacționate piețe cu cotație pe ambele părți; restul nu se scriu
    s0 = {"A": cot(100, 100.1, vol=9e6), "B": cot(50, 50.05, vol=8e6), "C": cot(10, 10.01, vol=1e3),
          "D": {"bid": None, "ask": None, "last": 5.0, "vol24": 9e9}}
    assert c.pas(s0, T) == 2 and c.piete == ["A", "B"]
    # 3. cotație neschimbată: nimic până la rândul de control de la 10 s
    for k in range(1, 10):
        assert c.pas(s0, T + k) == 0
    assert c.pas(s0, T + 10) == 2
    r = randuri(d)
    assert [x[4] for x in r] == [0, 0, 1, 1], r
    # 4. schimbare de cotație: un rând; a doua schimbare în aceeași secundă nu rescrie
    s1 = dict(s0, A=cot(100.2, 100.3, vol=9e6))
    assert c.pas(s1, T + 11) == 1
    assert c.pas(dict(s0, A=cot(100.4, 100.5, vol=9e6)), T + 11.5) == 0
    # 5. respinse și numărate: încrucișată, fără preț, ceas în viitor, mesaj mai vechi decât ultimul acceptat
    assert c.pas(dict(s0, A=cot(101, 100, vol=9e6)), T + 12) == 0 and c.numaratori["incrucisate"] == 1
    assert c.pas(dict(s0, A=cot(100, 100.1, last=0, vol=9e6)), T + 13) == 0 and c.numaratori["fara_pret"] == 1
    assert c.pas(dict(s0, A=cot(100.6, 100.7, vol=9e6, srv=T + 14 + 60)), T + 14) == 0 and c.numaratori["ceas_viitor"] == 1
    assert c.pas(dict(s0, A=cot(100.6, 100.7, vol=9e6, srv=T + 15)), T + 15) == 1
    assert c.pas(dict(s0, A=cot(100.8, 100.9, vol=9e6, srv=T + 9)), T + 16) == 0 and c.numaratori["vechi"] == 1
    # 6. o oprire lasă un gol scris, nu rânduri inventate
    assert c.pas(s0, T + 100) >= 1
    c.inchide()
    con = sqlite3.connect(sorted((d / "scalp" / "zi").glob("*.db"))[0])
    gol = con.execute("SELECT de_la, pana_la, motiv FROM goluri").fetchall()
    con.close()
    assert gol == [(int(T) + 17, int(T) + 99, "colectorul nu a rulat")], gol
    r = randuri(d)
    assert all(b <= a for _s, _sy, b, a, _c in r), "nicio cotație încrucișată pe disc"
    assert not any(sy in ("C", "D") for _s, sy, *_ in r), "numai piețele alese"
    assert len({(s, sy) for s, sy, *_ in r}) == len(r), "cel mult un rând pe secundă și piață"
    # 7. trecerea zilei deschide altă bază; se păstrează cel mult ZILE_PASTRATE
    c2 = sc.Colector(d / "scalp", n_piete=1)
    for z in range(sc.ZILE_PASTRATE + 3):
        c2.pas({"A": cot(100 + z, 100.1 + z, vol=9e6)}, T + z * 86_400)
    c2.inchide()
    assert len(list((d / "scalp" / "zi").glob("*.db"))) <= sc.ZILE_PASTRATE + 1
    # 8. firul nu oprește nimic din aplicație dacă fluxul aruncă o eroare
    import threading

    class Flux:
        def __init__(self): self.n = 0
        def snapshot(self, cine):
            self.n += 1
            if self.n == 2:
                raise RuntimeError("flux căzut")
            return {"A": cot(100 + self.n, 100.1 + self.n, vol=9e6)}

    class Motor:
        def __init__(self): self._stop = threading.Event(); self.feed = Flux()
    m = Motor()
    f = threading.Thread(target=sc.ruleaza, args=(m, d / "x", 0.01), daemon=True)
    f.start()
    import time
    for _ in range(200):
        if m.feed.n >= 5:
            break
        time.sleep(0.01)
    m._stop.set(); f.join(2)
    assert not f.is_alive() and m.feed.n >= 5 and m._scalp_colector.numaratori.get("erori") == 1
    print("OK test_scalp_colector")


if __name__ == "__main__":
    main()
