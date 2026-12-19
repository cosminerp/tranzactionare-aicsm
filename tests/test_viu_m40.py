"""M40: datele „rețelei vii” — numai citire, numai valori măsurate, fără să crape când lipsește ceva."""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import viu_m40 as viu  # noqa: E402

ACUM = 1_797_700_000_000


def baza(cale):
    con = sqlite3.connect(cale)
    con.executescript("""
    CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE predictions (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, symbol TEXT, voice TEXT, horizon INTEGER, signal REAL,
      expected REAL, price REAL, realized REAL, evaluated INTEGER DEFAULT 0, regime INTEGER DEFAULT -1);
    CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL,
      stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
    """)
    for i in range(240):
        t = ACUM - (240 - i) * 60_000
        con.execute("INSERT INTO candles_1m VALUES ('A/USD:USD',?,?,?,?,?,1)", (t, 100 + i * .01, 100.2 + i * .01, 99.9 + i * .01, 100 + (i + 1) * .01))
    for i in range(96):
        con.execute("INSERT INTO candles VALUES ('B/USD:USD',?,50,51,49,?,1)", (ACUM - (96 - i) * 3_600_000, 50 - i * .05))
    con.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode) VALUES ('A/USD:USD','long',10,1,?,100,98,NULL,'simulare')", (ACUM - 3_600_000,))
    con.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode) VALUES ('B/USD:USD','short',4,3,?,50,52,46,'simulare')", (ACUM - 7_200_000,))
    con.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, mode) VALUES ('C/USD:USD','long',1,1,?,10,9,NULL,'simulare')", (ACUM - 600_000,))
    con.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, exit_ts, exit, pnl, mode) VALUES ('Z/USD:USD','long',1,1,10,2,11,1,'simulare')")
    con.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, mode) VALUES ('R/USD:USD','long',1,1,10,'real')")
    for ts, lot in ((ACUM - 3_600_000, 1), (ACUM, 2)):
        for sym in ("A/USD:USD", "B/USD:USD", "C/USD:USD"):
            con.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (ts, sym, "trend", 0.4 if lot == 2 else -0.4))
            con.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (ts, sym, "retea", -0.2))
            con.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (ts, sym, "ansamblu", 0.1 if sym.startswith("A") else -0.1))
    con.commit(); con.close()


def main():
    d = Path(tempfile.mkdtemp())
    mem = d / "memorie.db"
    baza(mem)
    retea = {"retele": {"ora": {"nume": "ora", "orizont": "6 h", "neuroni": 64, "incercari": 285,
                                "intrari": ["Randament 1 h (față de piață)", "Randament 24 h", "Volatilitate", "Volum față de obișnuit", "Piață „moartă”",
                                            "Piața pe 6 h", "Dispersia pieței", "Ora (sin)", "Ora (cos)"],
                                "importanta": [.3, .2, .1, .1, .05, .1, .05, .05, .05],
                                "istoric": [{"ts": 1, "neuroni": 64, "acceptat": 0, "ic_validare": -0.011, "ic_live": 0.0}],
                                "diagnostic": {"neuroni_fara_efect": 3}},
                        "minut": {"nume": "minut", "eroare": "rețeaua nu poate fi citită: lipsă"}}}
    r = viu.raspuns(mem, d, retea, ACUM)
    # rețelele: familiile adună importanța intrărilor, nimic inventat pentru rețeaua care lipsește
    ora = next(x for x in r["retele"] if x["id"] == "ora")
    assert ora["neuroni"] == 64 and ora["incercari"] == 285 and ora["acceptata"] is False
    assert ora["familii"] == {"pret": .5, "volatilitate": .1, "volum": .15, "piata": .15, "ora": .1}, ora["familii"]
    assert abs(sum(ora["familii"].values()) - 1) < 1e-9
    assert next(x for x in r["retele"] if x["id"] == "minut").get("eroare") and "neuroni" not in next(x for x in r["retele"] if x["id"] == "minut")
    # vocile: numai ultima bară; ansamblul separat
    v = {x["id"]: x for x in r["voci"]["lista"]}
    assert set(v) == {"trend", "retea"} and v["trend"] == {"id": "trend", "nume": "Trend", "piete": 3, "sus": 3, "jos": 0, "putere": .4}
    assert v["retea"]["jos"] == 3 and r["voci"]["ansamblu"]["sus"] == 1 and r["voci"]["ansamblu"]["jos"] == 2
    assert r["voci"]["ts"] == ACUM / 1000
    # pozițiile: numai cele deschise, din simulare; rezultatul în USD din prețul de acum; fără preț → fără rezultat inventat
    p = {x["simbol"]: x for x in r["pozitii"]["lista"]}
    assert set(p) == {"A/USD:USD", "B/USD:USD", "C/USD:USD"}
    assert abs(p["A/USD:USD"]["pret"] - 102.40) < 1e-6 and abs(p["A/USD:USD"]["pnl_usd"] - 24.0) < 1e-6 and p["A/USD:USD"]["usd"] == 1000
    assert abs(p["B/USD:USD"]["pret"] - 45.25) < 1e-6 and abs(p["B/USD:USD"]["pnl_usd"] - 19.0) < 1e-6      # short câștigă la scădere
    assert p["C/USD:USD"]["pret"] is None and p["C/USD:USD"]["pnl_usd"] is None
    t = r["pozitii"]["total"]
    assert t == {"pozitii": 3, "long": 2, "short": 1, "expunere_usd": 1210.0, "pnl_usd": 43.0, "fara_pret": 1}, t
    des = {x["simbol"]: x for x in r["pozitii"]["desenate"]}
    assert des["A/USD:USD"]["bara"] == "1 minut" and len(des["A/USD:USD"]["bare"]) >= 60
    assert des["B/USD:USD"]["bara"] == "1 oră" and len(des["B/USD:USD"]["bare"]) == 96
    assert all(b[0] < ACUM / 1000 + 1 for b in des["A/USD:USD"]["bare"]) and des["A/USD:USD"]["bare"][0][0] < des["A/USD:USD"]["bare"][-1][0]
    assert r["lipsuri"] == []
    # baza fără tabele: răspunde, spune ce lipsește, nu crapă și nu scrie nimic
    gol = d / "gol.db"; sqlite3.connect(gol).close()
    g = viu.raspuns(gol, d, {"retele": {}}, ACUM)
    assert g["retele"] == [] and g["voci"]["lista"] == [] and g["pozitii"]["total"]["pozitii"] == 0 and len(g["lipsuri"]) == 2
    try:
        viu._ro(mem).execute("DELETE FROM trades")
        raise AssertionError("conexiunea trebuie să fie numai-citire")
    except sqlite3.OperationalError:
        pass
    print("OK test_viu_m40")


if __name__ == "__main__":
    main()
