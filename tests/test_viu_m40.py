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
    CREATE TABLE neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, PRIMARY KEY (ts, symbol));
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
            con.execute("INSERT INTO predictions (ts, symbol, voice, signal) VALUES (?,?,?,?)", (ts, sym, "ansamblu_rang", 0.3))
    for sym, pred in (("A/USD:USD", 0.002), ("B/USD:USD", -0.001), ("Q/USD:USD", 0.004)):
        con.execute("INSERT INTO neuronal_pred VALUES (?,?,?,NULL)", (ACUM - 1_800_000, sym, pred))
    con.execute("INSERT INTO neuronal_pred VALUES (?,?,?,NULL)", (ACUM - 9_000_000, "C/USD:USD", 0.009))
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
    leg = {"ora": {"intrari": retea["retele"]["ora"]["intrari"], "a": [0.5, -0.25, 0.0], "W": [[0.1, -0.2, 0.3]] * 9}, "minut": {"eroare": "lipsă"}}
    r = viu.raspuns(mem, d, retea, ACUM, leg)
    # rețelele: familiile adună importanța intrărilor, nimic inventat pentru rețeaua care lipsește
    ora = next(x for x in r["retele"] if x["id"] == "ora")
    assert ora["neuroni"] == 64 and ora["incercari"] == 285 and ora["acceptata"] is False
    assert ora["familii"] == {"pret": .5, "volatilitate": .1, "volum": .15, "piata": .15, "ora": .1}, ora["familii"]
    assert abs(sum(ora["familii"].values()) - 1) < 1e-9
    # fiecare intrare și fiecare neuron vin cu legăturile lor: 9 intrări × 3 neuroni, greutățile spre ieșire neschimbate
    assert [x["familie"] for x in ora["intrari"]] == ["pret", "pret", "volatilitate", "volum", "volum", "piata", "piata", "ora", "ora"]
    assert ora["intrari"][0] == {"nume": "Randament 1 h (față de piață)", "familie": "pret", "importanta": .3}
    assert ora["a"] == [0.5, -0.25, 0.0] and len(ora["W"]) == 9 and all(len(w) == 3 for w in ora["W"]) and ora["legaturi_lipsa"] is None
    assert next(x for x in r["retele"] if x["id"] == "minut").get("eroare") and "neuroni" not in next(x for x in r["retele"] if x["id"] == "minut")
    # vocile: numai ultima bară; ansamblul separat
    v = {x["id"]: x for x in r["voci"]["lista"]}
    assert set(v) == {"trend", "retea"}
    assert {k: v["trend"][k] for k in ("id", "nume", "piete", "sus", "jos", "putere")} == {"id": "trend", "nume": "Trend", "piete": 3, "sus": 3, "jos": 0, "putere": .4}
    # un punct pentru fiecare piață: semnalul fiecărei voci pe fiecare piață, aliniat la lista de simboluri
    assert r["voci"]["simboluri"] == ["A/USD:USD", "B/USD:USD", "C/USD:USD"]
    assert v["trend"]["semnale"] == [.4, .4, .4] and v["retea"]["semnale"] == [-.2, -.2, -.2] and r["voci"]["ansamblu"]["semnale"] == [.1, -.1, -.1]
    assert v["retea"]["jos"] == 3 and r["voci"]["ansamblu"]["sus"] == 1 and r["voci"]["ansamblu"]["jos"] == 2
    assert r["voci"]["ts"] == ACUM / 1000
    # „ansamblu_rang” e alt fel de a aduna vocile, nu o voce: nu apare printre voci
    assert [x["id"] for x in r["voci"]["variante_ansamblu"]] == ["ansamblu_rang"]
    # prognoza rețelei care crește singură: citită din tabelul ei, numai ultima scriere, aliniată la piețe; „retea” e voce aici → intră în decizie
    um = r["voci"]["umbra"]
    assert len(um) == 1 and um[0]["id"] == "ora" and um[0]["semnale"] == [0.002, -0.001, None] and um[0]["piete_prezise"] == 3
    assert um[0]["sus"] == 1 and um[0]["jos"] == 1 and um[0]["intra_in_decizie"] is True and um[0]["ts"] == (ACUM - 1_800_000) / 1000
    assert not any("în umbră" in x["text"] for x in r["probleme"])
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
    # problemele se citesc din aceleași date: fiecare cu locul și măsura ei, nimic inventat
    pb = [(x["grav"], x["unde"], x["text"]) for x in r["probleme"]]
    are = lambda unde, bucata: any(u == unde and bucata in t for _g, u, t in pb)
    assert are("Rețeaua „ora”", "neuroni fără efect la ieșire (sub 2% din cel mai puternic): 1 din 3"), pb
    assert are("Rețeaua „ora”", "legătura cu realitatea pe date nevăzute este -0.011")
    assert are("Rețeaua „ora”", "ultima încercare de creștere a fost respinsă")
    assert are("Rețeaua „minut”", "nu poate fi citită")
    assert are("Pozițiile", "poziții fără preț recent (nu pot fi evaluate acum): 1")
    assert not any("pe o singură parte" in t or "nu deosebește" in t for _g, _u, t in pb), "3 piețe sunt prea puține pentru verdictul „o singură parte”"
    assert not any("fără stop" in t for _g, _u, t in pb)
    # o voce care spune același lucru pe 19 din 20 de piețe e semnalată; ansamblul, cu roșu
    v20 = {"ts": ACUM / 1000, "lista": [{"id": "trend", "nume": "Trend", "piete": 20, "sus": 1, "jos": 19, "putere": .3},
                                       {"id": "ml", "nume": "Model complet", "piete": 8, "sus": 4, "jos": 4, "putere": .01}],
           "ansamblu": {"id": "ansamblu", "nume": "Ansamblu", "piete": 20, "sus": 20, "jos": 0, "putere": .2}}
    p20 = {"lista": [{"simbol": "X/USD:USD", "sens": 1, "intrare": 100.0, "stop": None, "pret": 101.0},
                     {"simbol": "Y/USD:USD", "sens": -1, "intrare": 100.0, "stop": 102.0, "pret": 101.9}], "total": {"fara_pret": 0}}
    pb2 = {(x["grav"], x["unde"]): x["text"] for x in viu.probleme({"retele": [], "voci": v20, "pozitii": p20}, ACUM + 3 * 3_600_000)}
    # rețele care există, dar fără voce în ansamblu → spus pe față; rețea la plafonul de neuroni → spus pe față
    pb3 = [(x["grav"], x["unde"], x["text"]) for x in viu.probleme({"retele": [{"id": "minut", "neuroni": 256, "incercari": 1077, "acceptata": False, "intrari": []}],
                                                                  "voci": v20, "pozitii": {"lista": [], "total": {}}}, ACUM)]
    assert ("rosu", "Rețelele neuronale", "lucrează în umbră: prognoza lor nu intră în decizie (la ultima bară nu există nicio voce a rețelei în ansamblu)") in pb3
    assert any(g == "rosu" and u == "Rețeaua „minut”" and "plafonul de 256 de neuroni" in t for g, u, t in pb3)
    assert "în jos” pe 95% din piețe (19 din 20)" in pb2[("galben", "Vocea „Trend”")]
    assert "în sus” pe 100% din piețe" in pb2[("rosu", "Decizia (ansamblul)")]
    assert "ultima prognoză are 3.0 ore" in pb2[("rosu", "Vocile")]
    assert "poziții fără stop: 1 — X" in pb2[("rosu", "Pozițiile")]
    assert any(u == "Pozițiile" and "poziții aproape de stop (sub o cincime din drum): 1 — Y" in t for (_g, u), t in pb2.items())
    assert any(u == "Vocea „Model complet”" for (_g, u) in pb2)
    # baza fără tabele: răspunde, spune ce lipsește, nu crapă și nu scrie nimic
    gol = d / "gol.db"; sqlite3.connect(gol).close()
    g = viu.raspuns(gol, d, {"retele": {}}, ACUM, {})
    assert g["retele"] == [] and g["voci"]["lista"] == [] and g["pozitii"]["total"]["pozitii"] == 0 and len(g["lipsuri"]) == 2
    try:
        viu._ro(mem).execute("DELETE FROM trades")
        raise AssertionError("conexiunea trebuie să fie numai-citire")
    except sqlite3.OperationalError:
        pass
    # pagina nu așteaptă: primul apel pornește calculul în fundal și răspunde pe loc; al doilea, după calcul, are datele
    import time as _t
    viu._cache.update(t=0.0, d=None)
    r0 = viu.raspuns(mem, d)
    assert r0.get("se_calculeaza") is True
    for _ in range(100):
        if viu._cache["d"] is not None:
            break
        _t.sleep(0.05)
    r1 = viu.raspuns(mem, d)
    assert "pozitii" in r1 and r1["pozitii"]["total"]["pozitii"] == 3 and "total" in r1["durate_s"], r1.get("lipsuri")
    print("OK test_viu_m40")


if __name__ == "__main__":
    main()
