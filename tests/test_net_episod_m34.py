"""[M34 §02] Netul pe episod din registru: cazul din mandat (închiderea pare +0,70, episodul e −0,20), 100 de episoade →
−20 USD și k nu crește (pe trades.pnl ar fi crescut); jurnal incomplet → fără credit; fluxurile postate ulterior nu intră
într-un raport istoric; monitorul, mărirea M15 și alocarea M32 dau aceeași cifră."""
import sqlite3, sys, tempfile
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import net_episod as N, marime_ai as R, statistici_monitor as S, alocare_m32 as A

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

T = 1797500000 // 86400 * 86400            # miezul unei zile UTC, în secunde
db = sqlite3.connect(":memory:")
db.executescript("""create table trades(id integer primary key, symbol text, side text, size real, leverage real, entry_ts integer, entry real,
  stop real, target real, exit_ts integer, exit real, pnl real, reason text, mode text, why text);
create table m15_intentii(trade_id integer, risc_usd real, cantitate real, stare text);
create table jurnal_contabil(id integer primary key, ts integer, mod text, simbol text, tip text, suma_usd real, trade_id integer, nota text);
create table executii(id integer primary key, trade_id integer, mod text, faza text, cantitate real, pret_executie real);""")
def episod(tid, ex_s, fluxuri, pnl_inchidere, simbol="S", m15=True, ts_flux=None):
    db.execute("insert into trades values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (tid, simbol, "long", 1.0, 1, ex_s * 1000 - 3600000, 100, 99, None, ex_s * 1000, 101, pnl_inchidere, "x", "simulare", ""))
    for tip, suma in fluxuri:
        db.execute("insert into jurnal_contabil(ts,mod,simbol,tip,suma_usd,trade_id) values(?,?,?,?,?,?)", ((ts_flux or {}).get(tip, ex_s * 1000), "simulare", simbol, tip, suma, tid))
    if m15:
        db.execute("insert into m15_intentii values(?,?,?,?)", (tid, 1.0, 1.0, "executat"))
MANDAT = [("comision_intrare", -0.50), ("pnl_realizat", 1.20), ("comision_iesire", -0.50), ("finantare", -0.40)]
for i in range(100):
    episod(i + 1, T - 86400 * (1 + i % 20) - i, MANDAT, 0.70)
acum = T * 1000
ep = N.episoade(db.execute, "simulare", acum - 30 * 86400000, acum, acum)
v(len(ep) == 100 and all(e["complet"] and abs(e["net"] + 0.20) < 1e-9 for e in ep), "închiderea izolată pare +0,70 USD; episodul din registru este −0,20 USD")
v(abs(sum(e["net"] for e in ep) + 20.0) < 1e-6 and abs(sum(e["brut"] for e in ep) - 120) < 1e-6, f"100 de episoade: net {sum(e['net'] for e in ep):+.2f} USD (brut +120,00, comisioane −100,00, finanțare −40,00)")
vechi = [p for (p,) in db.execute("select pnl from trades")]
v(sum(vechi) > 0, f"măsura veche (trades.pnl) arăta {sum(vechi):+.2f} USD: un câștig aparent")
# mărirea M15: cu măsura veche ar fi crescut; cu netul din registru rămâne la bază
base = Path(tempfile.mkdtemp())
eng = NS(s={"mod": "simulare"}, broker=NS(equity=lambda _: 100.0), prices={}, store=NS(query=lambda sql, a: db.execute(sql, a).fetchall()))
def k_la(t, interval=0.0):
    with patch.object(R.time, "time", return_value=t):
        return R.factor(eng, base, interval)
ex, nel = R.exemple(eng.store, acum)
v(len(ex) == 100 and all(abs(r + 0.20) < 1e-9 for _, _, r in ex), "mărirea M15 primește −0,20 R pe episod, nu +0,70 R")
k0 = k_la(T - 86400 * 25); k1 = k_la(T + 10)
d_vechi = R.decide(R.statistica(vechi), R.statistica(vechi), 1.0, 0.0)
v(k0 == 1.0 and k1 == 1.0 and d_vechi[0] > 1.0, f"k rămâne 1 (pe măsura veche regula ar fi dat k = {d_vechi[0]})")
# starea veche (v2) nu se refolosește
(base / R.FISIER).write_text('{"versiune": "marime-ai-2", "k": 3.375, "ultim_id": 0, "crestere_ts": 0, "varf": 100.0}')
eng._marime_ai = None
v(k_la(T + 20, 1e9) == 1.0 and eng._marime_ai["versiune"] == R.VERSIUNE, "starea k calculată pe măsura veche (v2, k = 3,375) e invalidată: pornire de la bază")
# jurnal incomplet → fără credit; flux postat ulterior → nu intră în raportul istoric
episod(201, T - 3600, [("pnl_realizat", 5.0), ("comision_iesire", -0.1)], 4.9)                     # fără comision de intrare
episod(202, T - 3500, [("comision_intrare", -0.1), ("pnl_realizat", 5.0)], 5.0)                   # fără comision de ieșire
episod(203, T - 3400, [("comision_intrare", -0.1), ("pnl_realizat", 5.0), ("comision_iesire", -0.1)], 4.9, simbol="X")
db.execute("update jurnal_contabil set simbol='ALT' where trade_id=203 and tip='pnl_realizat'")
episod(204, T - 3300, [("comision_intrare", -0.1), ("pnl_realizat", 1.0), ("comision_iesire", -0.1), ("finantare", -2.0)], 0.9, ts_flux={"finantare": (T + 7200) * 1000})
e = {x["id"]: x for x in N.episoade(db.execute, "simulare", acum - 86400000, acum, acum)}
v(all(not e[i]["complet"] and e[i]["net"] is None for i in (201, 202, 203)), "fără comision de intrare, fără comision de ieșire sau cu simbol necorelat: episodul nu primește net (" + "; ".join(e[i]["motiv"] for i in (201, 202, 203)) + ")")
tarziu = {x["id"]: x for x in N.episoade(db.execute, "simulare", acum - 86400000, acum, (T + 86400) * 1000)}
v(abs(e[204]["net"] - 0.8) < 1e-9 and abs(tarziu[204]["net"] + 1.2) < 1e-9, "finanțarea postată după momentul raportului nu intră în raportul istoric (+0,80), dar intră în cel de după (−1,20)")
ex2, nel2 = R.exemple(eng.store, acum)
v(len(ex2) == 101 and sum(n for m, n in nel2.items() if m.startswith("jurnal contabil incomplet")) == 3, "mărirea M15 nu numără episoadele cu jurnal incomplet: " + str(nel2))
# aceeași cifră în monitor, în mărirea M15 și în alocarea M32
zile = S.rezultat_zile(db, acum, "simulare")
tot = sum(z["net_usd"] or 0 for z in zile); n = sum(z["tranzactii"] for z in zile); ex_j = sum(z["excluse_jurnal"] for z in zile)
ref = [x for x in N.episoade(db.execute, "simulare", (acum // 86400000 - S.ZILE + 1) * 86400000, acum, acum)]
v(n == sum(1 for x in ref if x["complet"]) and abs(tot - sum(x["net"] for x in ref if x["complet"])) < 1e-9 and ex_j == sum(1 for x in ref if not x["complet"]),
  f"monitorul: {n} episoade, net {tot:+.2f} USD, {ex_j} excluse — identic cu funcția comună")
al = {t["id"]: t for t in A.inchideri(db)}
comune = [i for i in al if i in e or i <= 100]
tot_ref = {x["id"]: x for x in N.episoade(db.execute, "simulare", 0, acum, (T + 86400) * 1000)}   # alocarea citește tot ce e postat până la citire
v(all((al[i]["pnl"] is None) == (tot_ref[i]["net"] is None) and (al[i]["pnl"] is None or abs(al[i]["pnl"] - tot_ref[i]["net"]) < 1e-9) for i in al if i != 203),
  f"alocarea M32 (ultimele {len(al)} închideri) dă același net pe episod ca funcția comună")
print("TOATE OK" if ok else "EȘEC"); sys.exit(0 if ok else 1)
