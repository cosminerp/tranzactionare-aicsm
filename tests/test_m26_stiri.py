"""M26: instantaneul versionat al știrilor (disponibilitate, credibilitate, corecții) și E26-M25…M28, M40."""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m26s_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pariuai import stiri_m26 as sm  # noqa: E402
from pariuai.store import SCHEMA  # noqa: E402

H = 3_600_000
OK = []


def ok(n):
    OK.append(n)
    print("  ✔", n)


def test_instantaneu():
    db = Path(TMP) / "memorie.db"
    c = sqlite3.connect(db)
    c.executescript(SCHEMA)
    T = 1_800_000_000_000
    rows = [
        ("n1", T, "Bitcoin ETF approved by SEC after long review", "rss", "BTC/USD:USD", 0.6, "reg", 1.0, T + 60_000, T + 60_000),
        ("n2", T + 600_000, "SEC approves bitcoin ETF after long review", "rss2", "BTC/USD:USD", 0.5, "reg", 1.0, T + 660_000, T + 660_000),
        ("n3", T + 900_000, "SEC approves bitcoin ETF after long review, $2bn inflows", "rss3", "BTC/USD:USD", 0.5, "reg", 1.0, T + 960_000, T + 960_000),
        ("n4", T, "Hack drains 40m from protocol", "x", "OP/USD:USD", -0.8, "inc", 1.0, None, None),   # fără recepție
        ("n5", T + 3 * H, "OP stock rallies in Tokyo", "y", "OP/USD:USD", 0.3, "x", 1.0, T + 3 * H, T + 3 * H - 60_000),
    ]
    c.executemany("INSERT INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  [(i, ts, t, s, "", sy, se, ca, im, av, rc) for i, ts, t, s, sy, se, ca, im, av, rc in rows])
    c.commit()
    acum = T + 4 * H
    r = sm.actualizeaza(db, Path(TMP) / "m26", acum)
    assert r["noi"] == 5 and r["excluse"] == 1, r
    w = sqlite3.connect(Path(TMP) / "m26" / "stiri.db")
    d = {i: (disp, cred, g, nou, e) for i, disp, cred, g, nou, e in w.execute("SELECT id, disponibil, credibil, grup, noutate, entitati FROM stire")}
    assert all(v[0] == acum for v in d.values())                          # prima rulare: disponibile ACUM, nu retroactiv
    assert d["n4"][1] == 0 and d["n5"][1] == 1
    assert d["n2"][2] == "n1" and d["n2"][3] == 0                          # aceeași poveste, republicare fără noutate
    assert d["n3"][2] == "n1" and d["n3"][3] == 1, d["n3"]                 # aceeași poveste, cifră nouă ($2bn) → nouă
    assert '"incredere": "mica"' in d["n5"][4]                             # OP = ticker ambiguu, fără context crypto
    n = sm.numara(Path(TMP) / "m26", "PF_XBTUSD", T - H, acum - 1)
    assert n["n"] == 0, n                                                  # înainte de procesare: nimic disponibil
    n = sm.numara(Path(TMP) / "m26", "PF_XBTUSD", T - H, acum)
    assert n["n"] == 1 and n["instantaneu"] == 1, n                        # o poveste = o dată (nu trei confirmări)
    ok("disponibilitatea = max(publicare, recepție, procesare): istoricul nu devine disponibil retroactiv; o poveste se numără o dată")
    assert sm.clase("SEC approves bitcoin ETF") == ["reglementare"] and "incident" in sm.clase("Hack drains 40m")
    assert sm.clase("nothing here") == ["necunoscut"]
    ok("clase multietichetă cu „necunoscut”; tickerul ambiguu fără context are încredere mică (entitate necunoscută)")
    # corecție: titlul n1 se schimbă în baza principală → versiune nouă, cea veche rămâne
    c.execute("UPDATE news SET title = 'Bitcoin ETF approval delayed by SEC' WHERE id = 'n1'")
    c.commit()
    acum2 = acum + H
    r2 = sm.actualizeaza(db, Path(TMP) / "m26", acum2)
    assert r2["corectii"] == 1 and r2["noi"] == 0, r2
    v = w.execute("SELECT versiune, titlu, disponibil, corectie_de FROM stire WHERE id = 'n1' ORDER BY versiune").fetchall()
    assert len(v) == 2 and v[0][1].startswith("Bitcoin ETF approved") and v[1][2] == acum2 and v[1][3] == 0, v
    r3 = sm.actualizeaza(db, Path(TMP) / "m26", acum2 + 60_000)
    assert r3["noi"] == 0 and r3["corectii"] == 0
    ok("corecția creează o versiune nouă, disponibilă de la procesare; versiunea veche rămâne; rerularea nu dublează")
    vec = sm.vector(Path(TMP) / "m26", acum2, 2 * H)
    assert vec.get("BTC", (0,))[0] >= 1 and "OP" not in vec, vec
    ok("vectorul de text (E26-M40): numai povești noi, credibile, cu entitate de încredere mare")


if __name__ == "__main__":
    test_instantaneu()
    print(f"\nTOATE TESTELE M26 ȘTIRI AU TRECUT ({len(OK)})")
