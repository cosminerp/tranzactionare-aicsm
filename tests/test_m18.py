"""Mandatul 18 — probele auditului (reproduse) și remediile: rotația la orizont, conflictul știri / reevaluare, idempotența,
finanțarea până la stop, capitalul la lichidare, verdictul pe capitalul întreg, continuarea fără execuție (politica m18),
blocarea reintrării, martorul de volatilitate. Numai SQLite temporar, fără rețea și fără conturi."""
import math
import sqlite3
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import politici_m17 as p  # noqa: E402

H = 3_600_000
T = 1_767_225_600_000
SYM = "PF_XBTUSD"
OK = True


def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m)
    OK = OK and bool(c)


def db():
    con = sqlite3.connect(":memory:")
    p.initializeaza(con, T)
    return con


def bare(t, n=240, sym=SYM, c=100.0):
    return pd.DataFrame({"symbol": [sym] * n, "c": [c] * n, "ts": [t + i * H for i in range(-n, 0)]})


def tick(t, sym=SYM, bid=99.98, ask=100.02, funding=0.0):
    return {sym: dict(bid=bid, ask=ask, spread=(ask - bid) / ((ask + bid) / 2), vol24=10_000_000, mid=(ask + bid) / 2, funding=funding, ts=t / 1000)}


def dec(t, el, es, stiri=0.0, sym=SYM):
    return pd.DataFrame([dict(symbol=sym, ts=t, e_long_pb=el, e_short_pb=es, cost_pb=20, stiri=stiri, atr_pct=.02, vol24=.002)])


S = {"orizont_bare": 6, "tinere_max_bare": 24}

# 1) proba auditului: știre pozitivă neschimbată, reevaluarea generală contrară → înainte: 6 închideri + 6 reintrări (−0,32724)
c = db()
ii = []
for i in range(7):
    t = T + i * H
    o = p.pas(c, acum_ms=t, bara_ts=t, decided=dec(t, -66, 26, 0.5), candles=bare(t), tickers=tick(t), markets=[], s=S)
    ii.append((o["stiri"]["intrari"], o["stiri"]["iesiri"]))
I = c.execute("SELECT motiv, COUNT(*), ROUND(SUM(net), 6) FROM m17_inchise WHERE politica = 'stiri' GROUP BY motiv").fetchall()
ok(I == [("orizont", 1, -0.05454)], f"știri: teza închisă o singură dată, la orizont, costul controlului (−0,05454): {I}")
ok(sum(a for a, _ in ii) == 1, f"știri: o singură intrare în 7 bare (înainte 7): {ii}")
# după orizont, aceeași știre nu redeschide teza
t = T + 7 * H
o = p.pas(c, acum_ms=t, bara_ts=t, decided=dec(t, -66, 26, 0.5), candles=bare(t), tickers=tick(t), markets=[], s=S)
ok(o["stiri"]["intrari"] == 0, "știri: aceeași dovadă (aceeași valoare a știrii) nu redeschide teza după închidere")
t = T + 8 * H
o = p.pas(c, acum_ms=t, bara_ts=t, decided=dec(t, -66, 26, 0.9), candles=bare(t), tickers=tick(t), markets=[], s=S)
ok(o["stiri"]["intrari"] == 1, "știri: o știre nouă (altă valoare) poate deschide din nou")
# știrea se inversează → invalidare reală
t = T + 9 * H
o = p.pas(c, acum_ms=t, bara_ts=t, decided=dec(t, -66, 26, -0.6), candles=bare(t), tickers=tick(t), markets=[], s=S)
ok(c.execute("SELECT COUNT(*) FROM m17_inchise WHERE politica = 'stiri' AND motiv = 'invalidare știre'").fetchone()[0] == 1,
   "știri: inversarea știrii invalidează teza (invalidare reală, nu scor general)")

# 2) m18: același semnal la orizont → zero execuții; vârsta nu se resetează; durata maximă închide și blochează reintrarea
c = db()
log = []
for i in range(26):
    t = T + i * H
    o = p.pas(c, acum_ms=t, bara_ts=t, decided=dec(t, 26, -66), candles=bare(t), tickers=tick(t), markets=[], s=S)
    log.append((o["m18"]["intrari"], o["m18"]["iesiri"], o["m18"]["pastrate_fara_executie"], o["m18"]["deschise"]))
intr = sum(x[0] for x in log)
ies = c.execute("SELECT motiv, COUNT(*), ROUND(SUM(net), 6) FROM m17_inchise WHERE politica = 'm18' GROUP BY motiv").fetchall()
cor = c.execute("SELECT COUNT(*), ROUND(SUM(net), 6) FROM m17_inchise WHERE politica = 'corectat'").fetchone()
ok(intr == 1 and ies and ies[0][0] == "durata maximă" and ies[0][1] == 1,
   f"m18: o intrare, continuare fără execuție până la durata maximă (24 h): intrări {intr}, ieșiri {ies}")
ok(cor[0] >= 3 and ies[0][2] > cor[1],
   f"m18 vs corectat pe aceleași cotații: costul unei rotații ({ies[0][2]}) față de {cor[0]} rotații ({cor[1]})")
ok(sum(x[2] for x in log) >= 18, f"m18: continuări fără execuție înregistrate ({sum(x[2] for x in log)})")
pr = c.execute("SELECT decizie, COUNT(*) FROM m18_predictii WHERE politica = 'm18' GROUP BY decizie").fetchall()
ok(dict(pr).get("continuă", 0) >= 18, f"m18: predicțiile încheiate la orizont sunt arhivate separat ({pr})")
ok(log[24][0] == 0 and log[25][0] == 0, "m18: după durata maximă, reintrarea în același sens e blocată bara curentă și următoarea")

# 3) m18: inversare → închidere confirmată, fără intrare opusă în aceeași bară
c = db()
for i in range(7):
    t = T + i * H
    d = dec(t, 26, -66) if i < 6 else dec(t, -66, 26)
    o = p.pas(c, acum_ms=t, bara_ts=t, decided=d, candles=bare(t), tickers=tick(t), markets=[], s=S)
ok(o["m18"]["deschise"] == 0 and c.execute("SELECT motiv FROM m17_inchise WHERE politica = 'm18'").fetchone()[0] in ("inversare", "închisă de reevaluare"),
   f"m18: semnalul opus la orizont închide poziția și nu deschide sensul opus în aceeași bară ({o['m18']})")

# 4) idempotența primitivelor
c = db()
ok(p.deschide(c, "stiri", "X", 1, .4, 100, .0004, 98, T, T, 1, "t", 0) is True, "prima deschidere: debitată")
n0 = p._numerar(c, "stiri")
ok(p.deschide(c, "stiri", "X", 1, .4, 100, .0004, 98, T, T, 1, "t", 0) is False and p._numerar(c, "stiri") == n0,
   "a doua deschidere identică: INSERT ignorat, comision zero")
row = p._poz(c, "stiri")["X"]
r1 = p.inchide(c, "stiri", row, 101, .0004, T + H, "t")
n1 = p._numerar(c, "stiri")
r2 = p.inchide(c, "stiri", row, 101, .0004, T + H, "t")
ok(r1 is not None and r2 is None and p._numerar(c, "stiri") == n1 and c.execute("SELECT COUNT(*) FROM m17_inchise").fetchone()[0] == 1,
   "închiderea repetată a aceleiași copii: nicio a doua închidere, numerar neschimbat")
p.deschide(c, "stiri", "X", 1, .4, 100, .0004, 98, T + 2 * H, T + 2 * H, 1, "t", 0)
ok(p.inchide(c, "stiri", row, 101, .0004, T + 3 * H, "t") is None and "X" in p._poz(c, "stiri"),
   "o copie veche nu poate închide poziția nouă de pe același simbol")

# 5) finanțarea integrată până la stopul dintre bare
c = db()
p.deschide(c, "m18", SYM, 1, 1.0, 100, .0004, 99, T, T, 1, "t", 0)
p.pas_tick(c, tick(T + 3 * H, bid=98.9, ask=98.92, funding=0.0001), T + 3 * H)
f = c.execute("SELECT finantare FROM m17_inchise WHERE politica = 'm18'").fetchone()[0]
ok(abs(f - (-1 * 0.0001 * 1.0 * 98.91 * 3)) < 1e-9, f"stop între bare: finanțarea pe 3 h inclusă, LONG plătește rata pozitivă ({f:.6f})")
ok(p._blocat(c, "m18", SYM, 1, T + 3 * H), "după stop, reintrarea în același sens e blocată")

# 6) capitalul la lichidare
c = db()
p.deschide(c, "corectat", "A", 1, 1.0, 100, 0.0004, 90, T, T, 1, "t", 0)
p.deschide(c, "corectat", "B", -1, 1.0, 100, 0.0004, 110, T, T, 1, "t", 0)
v, comp = p.valoare_lichidare(c, "corectat", {"A": {"bid": 101, "ask": 101.04}, "B": {"bid": 99, "ask": 99.04}})
px0a, px0b = p.px_intrare(100, 1, .0004), p.px_intrare(100, -1, .0004)
pa, pb = 101 * (1 - p.SLIP), 99.04 * (1 + p.SLIP)
exp = p.CAPITAL0 - px0a * p.FEE - px0b * p.FEE + (pa - px0a) - pa * p.FEE + -(pb - px0b) - pb * p.FEE
ok(comp and abs(v - exp) < 1e-9, f"lichidare: LONG la bid, SHORT la ask, alunecare și comision de ieșire, o singură dată ({v:.6f})")
v2, comp2 = p.valoare_lichidare(c, "corectat", {"A": {"bid": 101, "ask": 101.04}})
ok(not comp2, "cotație lipsă: capitalul e marcat incomplet (nu se evaluează la prețul de intrare)")

# 7) verdictul pe capitalul întreg: câștiguri închise + pierdere deschisă → fără confirmare
c = db()
for i in range(35):
    t = T + (24 * (i // 5) + 3 * (i % 5)) * H
    for a, b in [("stiri", 100.30), ("m16_inghetat", 100.05), ("aleator_risc_egal", 99.98)]:
        p.deschide(c, a, "TEST", 1, .4, 100, .0004, 98, t, t, 1, "sonda", 0)
        p.inchide(c, a, p._poz(c, a)["TEST"], b, .0004, t + H, "test")
R = p.raport(c, {})
ok(not R["verdict"]["stare"].startswith("avantaj confirmat"), f"fără serie de capital completă: niciun avantaj confirmat ({R['verdict']['stare']})")
# serie sintetică: candidatul crește zilnic, martorii plat; lacunele blochează verdictul
c = db()
p.initializeaza(c, T)
zile = 12
for pol in p.CANDIDATE + p.MARTORI:
    if pol == "numerar":
        continue
    for k in range(zile * 24):
        t = T + 86_400_000 + k * H
        cap = 10_000 + (5.0 * (k // 24) + (0.3 if (k // 24) % 3 else -0.2) if pol == "m18" else 0.0)
        c.execute("INSERT INTO m18_capital VALUES (?,?,?,?,?,?)", (pol, t, cap, 1, 0, cap))
V = p.verdict_capital(c)
ok(V["stare"] == "avantaj confirmat: m18" and V["comparatii"]["m18"]["bate_toti_martorii_holm"],
   f"serie de capital crescătoare față de martori plați: confirmat după Holm ({V['stare']})")
c.execute("UPDATE m18_capital SET complet = 0 WHERE politica = 'm18' AND ts BETWEEN ? AND ?", (T + 3 * 86_400_000, T + 5 * 86_400_000))
V2 = p.verdict_capital(c)
ok(V2["stare"].startswith("fără verdict"), f"lacune peste 10%: fără verdict ({V2['stare']})")
# testul centrat: zgomot fără medie nu trece
rng = np.random.default_rng(3)
tp = p._test_pereche(rng.normal(0, 1, 30))
ok(tp["p_unilateral"] > 0.05, f"testul centrat: zgomot cu media 0 nu e semnificativ (p = {tp['p_unilateral']})")
tp2 = p._test_pereche(rng.normal(1, 1, 30))
ok(tp2["p_unilateral"] < 0.01, f"testul centrat: o medie reală de 1σ pe 30 zile e semnificativă (p = {tp2['p_unilateral']})")

# 8) statistici pe închideri
c = db()
for i, (px1) in enumerate([101, 102, 99, 103, 98, 100.5, 104]):
    t = T + i * 2 * H
    p.deschide(c, "corectat", "S", 1, 1.0, 100, .0004, 95, t, t, 1, "t", 0)
    p.inchide(c, "corectat", p._poz(c, "corectat")["S"], px1, .0004, t + H, "orizont")
st = p.statistici_inchise(c, "corectat")
I = pd.read_sql("SELECT net FROM m17_inchise", c)["net"]
ok(abs(st["profit_factor"] - I[I > 0].sum() / -I[I < 0].sum()) < 1e-3 and st["net_fara_top5_usd"] == round(I.sum() - I.nlargest(5).sum(), 2),
   f"statistici: profit factor {st['profit_factor']}, net fără top 5 {st['net_fara_top5_usd']}")
ok(st["reintrari_acelasi_sens"]["bara_urmatoare"] == 6, f"reintrări în același sens la bara următoare: {st['reintrari_acelasi_sens']}")

# 9) martorul de volatilitate: cele mai volatile piețe, în sensul ultimelor 6 h
c = db()
syms = [f"V{i}/USD:USD" for i in range(15)]
t = T
cs = pd.concat([pd.DataFrame({"symbol": s_, "ts": [t + k * H for k in range(-240, 0)],
                              "c": 100 * np.exp(np.cumsum(np.full(240, (0.001 if i % 2 else -0.001)) + np.random.default_rng(i).normal(0, 0.001 * (1 + i), 240)))})
                for i, s_ in enumerate(syms)])
d = pd.DataFrame({"symbol": syms, "ts": t, "e_long_pb": -5.0, "e_short_pb": -6.0, "cost_pb": 18.0, "atr_pct": 0.01,
                  "vol24": [0.001 * (1 + i) for i in range(15)], "stiri": 0.0})
tk = {s_: {"bid": 99.99, "ask": 100.01, "mid": 100.0, "spread": 0.0002, "vol24": 5e6, "ts": time.time(), "funding": 0.0} for s_ in syms}
o = p.pas(c, acum_ms=t, bara_ts=t, decided=d, candles=cs, tickers=tk, markets=[], s=S)
V = {r[0]: r[1] for r in c.execute("SELECT simbol, sens FROM m17_poz WHERE politica = 'vol_simplu'").fetchall()}
c6 = {s_: math.log(g["c"].iloc[-1] / g["c"].iloc[-7]) for s_, g in cs.groupby("symbol")}
ok(len(V) == 10 and set(V) == set(syms[5:]) and all(V[k] == (1 if c6[k] >= 0 else -1) for k in V),
   f"vol_simplu: cele 10 mai volatile, în sensul ultimelor 6 h ({len(V)} poziții)")

# 10) auditul rotației contului principal: costul ambelor execuții, numai pe perechile în același sens
from pariuai import audit_m18  # noqa: E402
c = sqlite3.connect(":memory:")
c.executescript("""CREATE TABLE trades (id INTEGER, mode TEXT, symbol TEXT, side TEXT, entry_ts INTEGER, exit_ts INTEGER, reason TEXT);
CREATE TABLE jurnal_contabil (mod TEXT, trade_id INTEGER, tip TEXT, suma_usd REAL);
CREATE TABLE executii (mod TEXT, trade_id INTEGER, faza TEXT, cost_usd REAL);""")
c.executemany("INSERT INTO trades VALUES (?,?,?,?,?,?,?)", [
    (1, "simulare", "A", "long", T, T + 6 * H, "timp expirat"), (2, "simulare", "A", "long", T + 6 * H + 5000, T + 12 * H, "timp expirat"),
    (3, "simulare", "A", "short", T + 12 * H + 5000, None, None), (4, "simulare", "B", "long", T, T + 2 * H, "stop-loss"),
    (5, "simulare", "B", "long", T + 9 * H, None, None)])
c.executemany("INSERT INTO jurnal_contabil VALUES (?,?,?,?)", [("simulare", 1, "comision_iesire", -0.04), ("simulare", 2, "comision_intrare", -0.04)])
c.executemany("INSERT INTO executii VALUES (?,?,?,?)", [("simulare", 1, "iesire", 0.01), ("simulare", 2, "intrare", 0.01)])
ra = audit_m18.rotatii(c)
ok(ra["perechi"] == 1 and ra["in_60s"] == 1 and abs(ra["cost_consumat_usd"] - 0.10) < 1e-9,
   f"rotația principalului: o pereche în același sens, cost 0,10 USD (inversarea și reintrarea după 7 h nu se numără): {ra['perechi']}, {ra['cost_consumat_usd']}")

# 11) 13.12: actualizare peste o bază cu schema veche — stopul dintre bare nu mai lasă tranzacția deschisă (database is locked)
import tempfile, os  # noqa: E402
fp = os.path.join(tempfile.mkdtemp(), "vechi.db")
c = sqlite3.connect(fp)
c.executescript(p.SCHEMA.split("CREATE TABLE IF NOT EXISTS m18_blocari")[0])
c.execute("ALTER TABLE m17_inchise RENAME TO m17_inchise_x")
c.execute("CREATE TABLE m17_inchise AS SELECT id, politica, simbol, sens, cant, ts0, ts1, px0, px1, brut, comisioane, finantare, net, motiv, tip, "
          "e_net_pb, risc, notional, bara_ts FROM m17_inchise_x")
c.execute("INSERT INTO m17_cont VALUES ('m18', 10000, 10000, 0, 'v')")
c.execute("INSERT INTO m17_poz VALUES ('m18', 'A', 1, 1.0, 100, 100, 99, 0, 0, 1, 100, 't', 0, 0, 0, 0.05)")
c.commit()
p._MIGRAT.clear()
n = p.pas_tick(c, {"A": {"bid": 98.9, "ask": 98.92, "funding": 0}}, 3_600_000)
c2 = sqlite3.connect(fp, timeout=1)
try:
    c2.execute("CREATE TABLE IF NOT EXISTS proba (x)"); c2.commit(); liber = True
except sqlite3.OperationalError:
    liber = False
ok(n == 1 and liber and not c.in_transaction, "schema veche + stop între bare: schema adusă la zi, stopul închis, baza liberă pentru alți scriitori")
# o eroare în mijlocul pasului face rollback (nu ține lacătul)
c3 = sqlite3.connect(fp)
c3.execute("DELETE FROM m17_poz")
try:
    p.pas(c3, acum_ms="x")      # argument greșit → eroare după ce s-a scris
except Exception:  # noqa: BLE001
    pass
ok(not c3.in_transaction, "eroare în pas: rollback, nicio tranzacție lăsată deschisă")

# 12) alocarea proporțională: numerar fără avantaj conservator; risc ∝ avantaj, plafonat, din același buget
c = db()
syms = [f"P{i}/USD:USD" for i in range(6)]
el = [60.0, 30.0, 12.0, 5.0, -10.0, 8.0]          # cost 18 pb → conservator: 51, 21, 3, −4, —, −1
dd = pd.DataFrame({"symbol": syms, "ts": T, "e_long_pb": el, "e_short_pb": -40.0, "cost_pb": 18.0, "atr_pct": 0.01, "vol24": 0.004, "stiri": 0.0})
tk = {s_: {"bid": 99.99, "ask": 100.01, "mid": 100.0, "spread": 0.0002, "vol24": 5e7, "ts": time.time(), "funding": 0.0} for s_ in syms}
cs = pd.concat([pd.DataFrame({"symbol": s_, "ts": [T + k * H for k in range(-240, 0)], "c": 100 * np.exp(np.cumsum(np.random.default_rng(i).normal(0, 0.002, 240)))})
                for i, s_ in enumerate(syms)])
p.pas(c, acum_ms=T, bara_ts=T, decided=dd, candles=cs, tickers=tk, markets=[], s=dict(S, levier_global=3, risc_pe_tranzactie_pct=1.0))
R_ = {r[0]: r[1] for r in c.execute("SELECT simbol, risc FROM m17_poz WHERE politica = 'proportional'").fetchall()}
baza = p.CAPITAL0 * p.BUGET_PCT / 100 / 100
ok(set(R_) == set(syms[:3]), f"proporțional: intră numai cu avantaj conservator pozitiv ({sorted(R_)})")
ok(R_[syms[0]] > R_[syms[1]] > R_[syms[2]] and R_[syms[0]] <= 2 * baza + 1e-9, f"risc ∝ avantaj, plafonat la 2× baza: {[round(R_[k], 3) for k in syms[:3]]}")
c = db()
dd2 = dd.assign(e_long_pb=-5.0, e_short_pb=-6.0)
o = p.pas(c, acum_ms=T, bara_ts=T, decided=dd2, candles=cs, tickers=tk, markets=[], s=S)
ok(o["proportional"]["intrari"] == 0 and abs(p._numerar(c, "proportional") - p.CAPITAL0) < 1e-12, "proporțional: fără avantaj, numerar (0 ordine, 0 cost)")

print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
