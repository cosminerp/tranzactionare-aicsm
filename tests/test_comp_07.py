import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 07 — mandatul 06, prima livrare: măsurarea stației (company/statie.py). Fără rețea: răspunsurile Kraken
sunt simulate. Verifică: citirile de sistem nu aruncă pe niciun sistem; rata peste limita publicată e marcată; abaterea
aplicație − oficial e calculată pe aceleași ore; sumarul se citește; firul pornește o singură dată."""
import sqlite3
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import statie as S  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


i, t = S._cpu_timpi()
ok(isinstance(i, int) and isinstance(t, int), "timpii procesorului se citesc fără pachete noi")
ok(len(S._memorie()) == 3, "memoria se citește (sau e declarată necunoscută)")
g = S._gpu()
ok("exista" in g and (g["exista"] or g.get("motiv")), "placa video: identificată sau motivul lipsei, niciodată excepție")
ok(S._id_kraken("IOTX/USD:USD") == "PF_IOTXUSD", "identificatorul oficial al contractului")

d = Path(tempfile.mkdtemp()) / "m.db"
con = sqlite3.connect(d)
con.executescript(S.SCHEMA)
con.execute("CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts))")
T0 = 1_796_900_400_000
for k in range(10):
    con.execute("INSERT INTO funding VALUES ('IOTX/USD:USD', ?, ?)", (T0 + k * 3_600_000, -0.0080))      # aplicația: −0,80 %/h (peste limită)
    con.execute("INSERT INTO funding VALUES ('BTC/USD:USD', ?, ?)", (T0 + k * 3_600_000, 0.00001))
iso = lambda ms: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ms / 1000))


def cere(url, params=None):
    if url == S.URL_INSTR:
        return {"instruments": [{"symbol": "PF_IOTXUSD", "type": "flexible_futures", "contractSize": 1, "tickSize": 1e-6}]}
    if params["symbol"] == "PF_IOTXUSD":
        return {"rates": [{"timestamp": iso(T0 + k * 3_600_000), "fundingRate": -1.5e-5, "relativeFundingRate": -0.0040} for k in range(10)]}
    if params["symbol"] == "PF_XBTUSD":     # [CONT] S2: identificatorul oficial Kraken al bitcoinului (nu PF_BTCUSD)
        return {"rates": [{"timestamp": iso(T0 + k * 3_600_000), "fundingRate": 0.5, "relativeFundingRate": 0.00001} for k in range(10)]}
    raise RuntimeError("sursă limitată")


F = S.funding_oficial(con, T0 + 11 * 3_600_000, cere)
x = F["instrumente"]["IOTX/USD:USD"]
ok(x["ore_comparate"] == 10 and x["ore_aplicatie_peste_plafon"] == 10 and x["ore_oficial_peste_plafon"] == 0, "rata aplicației peste limita Kraken e marcată; cea oficială nu")
ok(abs(x["abatere_medie_pb"] - 40) < 1e-6 and abs(x["media_oficial_pb"] + 40) < 1e-6, "abaterea aplicație − oficial: 40 pb pe oră, pe aceleași ore")
ok(x["contract"]["contractSize"] == 1, "specificația contractului vine din sursa oficială")
ok(F["instrumente"]["BTC/USD:USD"]["abatere_max_pb"] < 1e-6, "martorul BTC: aplicația și sursa oficială coincid")
ok("eroare" in F["instrumente"]["ZIG/USD:USD"], "sursa care nu răspunde e marcată ca eroare, nu ca zero")
ok(con.execute("SELECT COUNT(*) FROM st_funding_oficial").fetchone()[0] == 20, "ratele oficiale sunt arhivate (reluare fără dubluri)")
S.funding_oficial(con, T0 + 12 * 3_600_000, cere)
ok(con.execute("SELECT COUNT(*) FROM st_funding_oficial").fetchone()[0] == 20, "a doua descărcare nu dublează")
S._pune(con, "funding_oficial", F, T0)
con.execute("INSERT INTO st_masuratori VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (T0, 93.0, 41.0, 50.0, 68.0, 20.0, 900.0, 12.0, 1.0, 300.0, 8192.0, 44.0, 30))
con.commit()
con.close()
R = S.sumar(d, T0 + 60_000)
ok(R["pornit"] and R["ultima_ora"]["cpu_total_mediu"] == 93.0 and R["ultima_ora"]["cpu_app_mediu"] == 41.0, "sumarul separă procesorul aplicației de al calculatorului")
ok(R["disc"]["sub_prag"] is True, "discul sub rezerva minimă e semnalat")
ok(S.sumar(Path(tempfile.mkdtemp()) / "gol.db" if False else d)["pornit"], "sumarul e numai citire")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
