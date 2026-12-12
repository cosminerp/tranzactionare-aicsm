"""[M15 §5.2–5.3, §9] Reanaliza autonomă: traseul netului realizabil, protecția câștigului executată la PRIMA cotație de după
semnal (maximul văzut ulterior nu declanșează nimic), saltul nefavorabil, câștigul mare tăiat (penalizat), istoricul
incomplet / revizuit, apoi circuitul complet: eroare repetată → remediu în umbră → activ pe episoade noi → decizie schimbată →
măsurată → degradare → retras automat, regula precedentă restaurată."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import reanaliza as ra  # noqa: E402
from pariuai.contabilitate import SCHEMA as CSCHEMA  # noqa: E402
from pariuai.neuronal import SCHEMA_1M  # noqa: E402
from pariuai.store import SCHEMA  # noqa: E402

MIN, H, ZI = 60_000, 3_600_000, 86_400_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# 1) funcțiile pure: exemplul din mandat (R = 2 USD)
P = [(1, 0.25), (2, 1.40), (3, 2.10), (4, 1.20), (5, 0.80), (6, -0.30135)]
x = ra.protectie(P, 2.0, 0.5, 0.40)
ok(x == (0.80, 5), f"retragerea detectată la +1,20, executată la prima cotație de după: +0,80 ({x})")
ok(round(x[0] - (-0.30135), 5) == 1.10135, "diferența simulată +1,10135 USD")
Ps = [(1, 0.25), (2, 1.40), (3, 2.10), (4, 1.20), (5, -2.0), (6, -0.30135)]
ok(ra.protectie(Ps, 2.0, 0.5, 0.40)[0] == -2.0, "salt nefavorabil: se folosește prețul mai slab de la execuție (−2)")
Pc = [(1, 0.25), (2, 1.40), (3, 2.10), (4, 1.20), (5, 0.80), (6, 3.0), (7, 5.0)]
ok(ra.protectie(Pc, 2.0, 0.5, 0.40)[0] - 5.0 == -4.20, "câștigul mare tăiat: −4,20 USD sacrificați, penalizați")
Pf = [(1, 0.1), (2, 0.2), (3, 0.3), (4, 5.0)]
ok(ra.protectie(Pf, 2.0, 0.5, 0.40) is None, "un maxim cunoscut numai ulterior nu poate declanșa ieșirea")

# 1b) short: intrarea cu o oră mai târziu păstrează semnul (stația 12.12, v1: +9e14 USD din max(1e-12, sens·q))
_c = sqlite3.connect(":memory:")
Ts = {"sens": -1, "unitati": 10.0, "intrare": 100.0, "iesire": 98.0, "net": 15.0, "risc_usd": 20.0, "ts_intrare": 0,
      "comision_intrare": -0.5, "comision_iesire": -0.49, "finantare": 0.0, "trade_id": 1, "simbol": "X/USD:USD"}
_a = ra.alternative(_c, Ts, {"puncte": [(0, 0.0), (ra.H, 10.0), (2 * ra.H, 15.0)], "jumatate_spread": 0.0005})
ok(abs(_a["intrare_intarziata_1h"] - (10.0 - (99.0 + 98.0) * 10 * ra.FEE)) < 1e-6,
   f"short: intrare la 99 după o oră → +10 brut minus comisioane ({_a['intrare_intarziata_1h']})")

# 2) baza: tranzacții cu registru, execuții și lumânări de 1 minut
con = sqlite3.connect(":memory:")
con.executescript(SCHEMA)
for q in CSCHEMA:
    con.execute(q)
con.executescript(SCHEMA_1M)
FEE, SLIP, HS = 0.0005, 0.0003, 0.0001
T0 = 20_000 * ZI


def tranzactie(tid, t0, drum, iesire_dupa=None, q=10.0, p0=100.0, stop=98.0, dupa=None):
    """drum: prețurile de mijloc pe minut; ieșirea la ultimul (sau după `iesire_dupa` minute); `dupa`: prețurile de după ieșire."""
    e = p0 * (1 + HS + SLIP)
    k = len(drum) if iesire_dupa is None else iesire_dupa
    xm = drum[k - 1]
    xe = xm * (1 - HS - SLIP)
    t1 = t0 + k * MIN
    con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (tid, "A/USD:USD", "long", q, t0, e, stop, t1, xe, q * (xe - e) - xe * q * FEE, "x", "simulare", "test"))
    for tip, s in (("comision_intrare", -e * q * FEE), ("pnl_realizat", q * (xe - e)), ("comision_iesire", -xe * q * FEE)):
        con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", (t1, "simulare", "A/USD:USD", tip, s, tid))
    con.execute("INSERT INTO executii (ts, mod, simbol, trade_id, faza, sens, cantitate, pret_ref, pret_executie, spread, cost_usd, cost_model_usd) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (t0, "simulare", "A/USD:USD", tid, "intrare", 1, q, p0, e, 2 * HS, q * p0 * (HS + SLIP), q * p0 * (HS + SLIP)))
    for i, c in enumerate(drum + (dupa or [])):
        con.execute("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)", ("A/USD:USD", t0 + (i + 1) * MIN, c, c, c, c, 1))
    con.commit()


urca_coboara = [100.0 + 0.1 * i for i in range(30)] + [102.9 - 0.12 * i for i in range(30)]   # +2,9% apoi înapoi sub intrare
tid = 1
for zi in range(3):
    for j in range(2):
        tranzactie(tid, T0 + zi * ZI + j * 3 * H, urca_coboara)
        tid += 1
r = ra.pas(con, T0 + 4 * ZI)
c = con.execute("SELECT clasa, verdict, traseu, alternative FROM rean_cazuri WHERE trade_id = 1 AND activ = 1").fetchone()
tr, alt = json.loads(c[2]), json.loads(c[3])
ok(c[0] == "pierdere" and tr["profit_cedat"] and tr["sursa"] == "1m" and tr["acoperire"] >= 0.8,
   f"pierdere după profit atins: max net {tr['max_net']:+.2f}, cedat {tr['cedat_de_la_max']:.2f}")
ok(alt["protectie_p05_40"] > 0,
   f"protecția ar fi închis pe plus: {alt['protectie_p05_40']:+.2f}")
ok(c[1].startswith("determinată: iesire"), f"cauza atribuită ieșirii, cu dovadă: {c[1]}")
rem = con.execute("SELECT stare FROM rean_remedii WHERE id = 'protectie_castig:p05_40'").fetchone()
ok(rem and rem[0] == "umbra", "tiparul repetat (6 cazuri, 3 zile) creează remediul în umbră, nu direct activ")
ok(not ra.parametri_activi(con), "în umbră motorul nu își schimbă încă decizia")
ok(ra.pas(con, T0 + 4 * ZI + MIN)["noi"] == 0, "a doua trecere: nicio lecție dublă, niciun caz dublu")

# 3) istoric revizuit: un rând nou în registru = revizie nouă; vechea iese din antrenare
con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", (T0 + 4 * ZI, "simulare", "A/USD:USD", "finantare", -0.05, 1))
con.commit()
ra.pas(con, T0 + 4 * ZI + 2 * MIN)
rv = con.execute("SELECT COUNT(*), SUM(activ) FROM rean_cazuri WHERE trade_id = 1").fetchone()
ok(rv == (2, 1), f"revizia contabilă nouă: două versiuni, una activă pentru antrenare {rv}")
# istoric incomplet: fără comisionul de ieșire -> în reconciliere, se reia
con.execute("INSERT INTO trades (id, symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, reason, mode, why) VALUES (99,'A/USD:USD','long',1,?,100,98,?,99,-1,'x','simulare','t')",
            (T0 + 4 * ZI, T0 + 4 * ZI + H))
con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id) VALUES (?,?,?,?,?,?)", (T0 + 4 * ZI, "simulare", "A/USD:USD", "comision_intrare", -0.05, 99))
con.commit()
ra.pas(con, T0 + 5 * ZI)
c = con.execute("SELECT stare_contabila, stare, verdict FROM rean_cazuri WHERE trade_id = 99 AND activ = 1").fetchone()
ok(c[0] == "in_reconciliere" and c[1] == "incomplet" and "nedeterminată" in c[2], f"istoric incomplet: {c}")

# 4) episoade NOI după crearea remediului -> activ
creat = con.execute("SELECT creat FROM rean_remedii WHERE id = 'protectie_castig:p05_40'").fetchone()[0]
for zi in range(3):
    for j in range(4):
        tranzactie(tid, creat + (zi + 1) * ZI + j * 3 * H, urca_coboara)
        tid += 1
ra.pas(con, creat + 5 * ZI)
ok(con.execute("SELECT stare FROM rean_remedii WHERE id = 'protectie_castig:p05_40'").fetchone()[0] == "activ",
   "pe 12 episoade noi din 3 zile, îmbunătățirea rezistă: remediul devine activ în simulare")
prm = ra.parametri_activi(con)
ok(prm.get("protectie_castig", (None,))[0] == {"activare_R": 0.5, "retragere": 0.4}, f"parametrul aprobat ajunge la motor: {prm}")

# 5) decizii schimbate de remediu, apoi degradare: după fiecare ieșire protejată prețul a continuat să urce (regula veche câștiga)
act = con.execute("SELECT activat FROM rean_remedii WHERE id = 'protectie_castig:p05_40'").fetchone()[0]
urca = [100.0 + 0.1 * i for i in range(20)] + [101.9 - 0.05 * i for i in range(8)]
dupa = [101.6 + 0.2 * i for i in range(330)]
for k in range(ra.DEGRADARE_FEREASTRA):
    t0 = act + ZI + k * 7 * H
    tranzactie(tid, t0, urca, dupa=dupa, stop=90.0)
    ra.lectie_folosita(con, tid, "protectie_castig:p05_40", "ieșire protejată (test)", 1.0)
    tid += 1
ra.pas(con, act + 5 * ZI)
st = con.execute("SELECT stare, motiv FROM rean_remedii WHERE id = 'protectie_castig:p05_40'").fetchone()
ok(st[0] == "retras" and "degradare" in st[1], f"degradarea măsurată retrage remediul automat: {st}")
ok("protectie_castig" not in ra.parametri_activi(con), "regula precedentă e restaurată (parametrul scos)")
ra.pas(con, act + 6 * ZI)
v = con.execute("SELECT id, stare FROM rean_remedii ORDER BY creat").fetchall()
ok(("protectie_castig:p05_40", "retras") in v, f"versiunile remediilor rămân păstrate (cea retrasă nu e suprascrisă): {v}")
rp = ra.raport(con)
ok(rp["reanalizate"] >= 29 and rp["lectii_folosite"] == ra.DEGRADARE_FEREASTRA, f"raportul intern: {rp['clase']} / lecții {rp['lectii_folosite']}")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
