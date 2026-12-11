import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] N2 (Mandatul 03) — puntea „Azi” se închide la cent: motorul fotografiază reperul zilei.

Motorul fixa referința zilei (`capital_inceput_zi`) fără oră, fără numerar și fără prețurile cu care a evaluat
pozițiile și acoperirea BTC. Puntea ghicea ora (prima măsurare din `equity`), reevalua pozițiile cu închiderea lumânării
orare și nu evalua deloc acoperirea, deci rămânea o diferență «neatribuită». Pe baza reală (10.12): −0,41 USD.

Testul folosește brokerul real (`PaperBroker`) și funcția reală `Engine._risk_gate`: o zi nouă cu 2 poziții, o poziție
fără preț de marcaj și o acoperire BTC; prețurile de marcaj diferă de închiderea lumânării (ca pe stație). După reper:
o închidere, o deschidere, funding și o ajustare a acoperirii. Puntea trebuie să fie reconciliată la cent, cu ora
fotografiei. Pică pe codul vechi (fără fotografie; pe aceleași date metoda veche lasă +6,20 USD neatribuiți). Rulează: python tests/test_cont_17.py"""
import json
import os
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont17_")
os.environ["PARIUAI_DATA"] = TMP

from pariuai import istoric  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}


def ok(cond, name):
    if not cond:
        print("  ✘ PICAT:", name)
        sys.exit(1)
    PASSED.append(name)
    print("  ✔", name)


def motor(d):
    st = Store(os.path.join(d, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    stare = {"f": os.path.join(d, "stare.json")}

    def salveaza():
        with open(stare["f"], "w", encoding="utf-8") as fh:
            json.dump(eng.state, fh, ensure_ascii=False)
    eng = SimpleNamespace(broker=b, paper=b, store=st, s=dict(SETARI), prices={}, state={}, say=lambda *a, **k: None,
                          _save_state=salveaza)
    return st, b, eng, stare


def gate(eng):
    return Engine._risk_gate(eng)


def punte(st, eng, acum):
    inst = istoric.instantaneu(eng)
    return istoric.citeste(st.path, "simulare", "azi", inst=inst, acum_ms=acum)["punte"]


print("[CONT] N2 — reperul zilei fotografiat; puntea „Azi” la cent")
d = tempfile.mkdtemp(dir=TMP)
st, b, eng, stare = motor(d)
ieri = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
# pozițiile reportate din ziua de ieri (deschise înainte de reper) și acoperirea BTC
A, B, C, BTC = "AAA/USD:USD", "BBB/USD:USD", "CCC/USD:USD", "BTC/USD:USD"
b.open(A, 1, 10.0, 100.0, 95.0, 3, "test A", 60.0, spread=0.001)
b.open(B, -1, 40.0, 50.0, 52.0, 3, "test B", 90.0, spread=0.002)
b.open(C, 1, 3.0, 20.0, 19.0, 3, "test C fără preț de marcaj", 5.0)
b.set_hedge(BTC, -0.02, 90000.0, 0.0001)
b.apply_funding(A, 0.0001, 100.0)
eng.state = {"zi": ieri, "capital_inceput_zi": 9990.0, "maxim_simulare": 10000.0}
# prețurile de marcaj de la reper (C nu are preț: brokerul îl evaluează la intrare, ca înainte)
eng.prices = {A: 101.37, B: 49.21, BTC: 91234.5}
acum0 = int(time.time() * 1000)
t0 = acum0 - acum0 % 86_400_000
# lumânarea orară încheiată înainte de reper: alt preț decât marcajul (ca pe stație: închiderea de la :00 ≠ marcajul)
for sym, c in ((A, 100.90), (B, 49.60), (C, 20.40), (BTC, 90800.0)):
    for k in range(0, 30):
        ts = t0 - 26 * H + k * H
        st.execute("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", (sym, ts, c, c, c, c, 1.0))
time.sleep(1.05)          # `equity` ține secunde: reperul cade după operațiile de ieri, ca pe stație
g = gate(eng)
ref = eng.state["capital_inceput_zi"]
azi = datetime.now(timezone.utc).strftime("%Y-%m-%d")
ok(eng.state["zi"] == azi and abs(ref - b.equity(eng.prices)) < 1e-9 and g.day_start == ref,
   f"referința zilei e capitalul brokerului ({ref:.2f} USD), neschimbată de fotografie")
st.execute("INSERT OR REPLACE INTO equity VALUES (?,?,?)", (int(time.time()), "simulare", ref))   # ca motorul, la minut

foto = eng.state.get("reper_zi_detaliu")
ok(isinstance(foto, dict) and isinstance(eng.state.get("reper_zi_ts"), int) and foto["zi"] == azi,
   "motorul scrie ORA reperului în stare (`reper_zi_ts`) și fotografia completă (`reper_zi_detaliu`)")
ok(abs(foto["capital"] - foto["numerar"] - foto["evaluare_pozitii"] - foto["evaluare_acoperiri"]) <= 0.006
   and abs(foto["numerar"] - float(b.cash)) < 1e-9,
   f"identitatea la reper: capital = numerar + poziții + acoperire (abatere {foto['abatere_usd']:+.4f} USD ≤ rotunjirea la cent)")
tipuri = {p["symbol"]: p for p in foto["pozitii"]}
ok(set(tipuri) == {A, B, C, BTC} and tipuri[BTC]["tip"] == "acoperire" and tipuri[C]["sursa_pret"] != "marcaj"
   and abs(tipuri[C]["evaluare_usd"]) < 1e-12 and tipuri[A]["pret"] == 101.37,
   "fiecare poziție și acoperirea BTC, cu prețul de marcaj folosit; poziția fără preț = la intrare (0), ca brokerul")
with open(stare["f"], encoding="utf-8") as fh:
    ok(json.load(fh)["reper_zi_detaliu"]["ts"] == foto["ts"], "fotografia e salvată în stare.json (reluată la repornire)")
con = sqlite3.connect(st.path)
rand = con.execute("SELECT zi, ts, capital, jurnal_id_max FROM reper_zi WHERE mod='simulare'").fetchall()
ok(len(rand) == 1 and rand[0][0] == azi and rand[0][1] == foto["ts"] and abs(rand[0][2] - ref) < 1e-9
   and rand[0][3] == con.execute("SELECT MAX(id) FROM jurnal_contabil").fetchone()[0],
   "un rând append-only în `reper_zi`, cu ultimul rând din registru inclus în numerar")
try:
    con.execute("UPDATE reper_zi SET capital=0")
    con.commit()
    modificat = True
except sqlite3.DatabaseError:
    modificat = False
ok(not modificat, "`reper_zi` refuză modificarea (append-only)")
con.close()
gate(eng)
ok(st.query("SELECT COUNT(*) FROM reper_zi")[0][0] == 1, "a doua verificare de risc din aceeași zi nu fotografiază din nou")

# ziua continuă: prețuri noi, A închisă, D deschisă, funding pe B, acoperirea redusă (profit realizat)
time.sleep(1.05)
eng.prices = {A: 102.10, B: 48.75, BTC: 91900.0, "DDD/USD:USD": 7.5}
b.close(A, 102.10, "timp", spread=0.001)
b.open("DDD/USD:USD", -1, 100.0, 7.5, 7.8, 3, "test D", 30.0, spread=0.003)
b.apply_funding(B, -0.0002, 48.75)
b.set_hedge(BTC, -0.01, 91900.0, 0.0001)
eng.prices = {A: 102.10, B: 48.3, BTC: 92050.0, "DDD/USD:USD": 7.41, C: 20.0}
P = punte(st, eng, int(time.time() * 1000) + 5)
ok(P["disponibil"] and P["reper_fotografie"] and P["reper_la"] == foto["ts"] and "fotografia" in P["reper_sursa"],
   "puntea folosește ora și evaluarea din fotografie, nu prima măsurare din `equity`")
ok(abs(P["neatribuit_usd"]) <= 0.01 and P["reconciliat_la_cent"],
   f"puntea „Azi” e reconciliată la cent (neatribuit {P['neatribuit_usd']:+.4f} USD; reper {P['reper_usd']:.2f} → "
   f"capital {P['capital_acum_usd']:.2f})")
comp = sum(c["suma_usd"] for c in P["componente"])
ok(abs(P["reper_usd"] + comp + P["variatie_evaluare_usd"] + P["neatribuit_usd"] - P["capital_acum_usd"]) < 1e-9
   and not any("acoperirii la reper" in n for n in P["note"]),
   "reper + registru + variația evaluării = capital acum; acoperirea nu mai e «neatribuită»")
# fără fotografie (așa lucra codul vechi): pe aceleași date rămâne o diferență neatribuită
eng.state.pop("reper_zi_detaliu")
con = sqlite3.connect(st.path)
con.execute("DROP TABLE reper_zi")
con.commit()
con.close()
V = punte(st, eng, int(time.time() * 1000) + 5)
print(f"     fără fotografie (metoda veche): neatribuit {V['neatribuit_usd']:+.4f} USD, reconciliat: {V['reconciliat_la_cent']}")
ok(not V["reper_fotografie"] and abs(V["neatribuit_usd"]) > 1.0,
   "fără fotografie puntea cade pe metoda veche (ora din `equity`, lumânări, fără acoperire), cu diferența ei")
# după „Repornește simularea” referința se schimbă: fotografia veche nu mai e valabilă (nu se folosește greșit)
eng.state["reper_zi_detaliu"] = foto
eng.state["capital_inceput_zi"] = 10000.0
R = punte(st, eng, int(time.time() * 1000) + 5)
ok(R["disponibil"] and not R["reper_fotografie"], "referința schimbată (resetare): fotografia veche e ignorată, fără eroare")
# pe modul real nu se fotografiază (capitalul vine de la bursă)
real = SimpleNamespace(mode="real", cash=1.0, positions={}, hedges={})
from pariuai.contabilitate_reper import fotografiaza  # noqa: E402
ok(fotografiaza(st, real, {}, "real", azi, 1.0) is None, "pe modul real nu se scrie nicio fotografie")
print(f"OK: {len(PASSED)} verificări")
