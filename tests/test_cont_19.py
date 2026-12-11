import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] Fundingul Kraken pe perioada lui, continuu (protocolul, „Cazuri de regresie ale simulatorului”).

Kraken: rata perioadei [L, L + 1 h) e stabilită la L (tickerul o arată în perioadă, istoricul o etichetează L), iar
fundingul se acumulează continuu cât timp poziția e deschisă. Simularea plătea la fiecare bară nouă B poziția întreagă
cu rata tickerului de la B (rata orei care ABIA începe) pentru ora încheiată, iar fracțiunile de oră erau plătite ca
oră întreagă sau deloc. Pe cele 51 de tranzacții demo (10.12): eroare absolută 5,80 USD din 58,85 față de formula Kraken.

Testul folosește brokerul real (`PaperBroker`) și funcția reală `Engine._finantare_bara`:
  1. cazul din protocol: 1.000 USD noțional, +1 pb/oră, 15 minute → −0,025 USD LONG, +0,025 USD SHORT (vechi: 0);
  2. o poziție ținută de la B − 30 min la B + 30 min, cu rata −0,5%/h în ora [B − 1 h, B) și −0,1%/h în [B, B + 1 h):
     se plătește jumătate din fiecare (vechi: ora întreagă la −0,1%/h);
  3. repornirea: brokerul reîncărcat din simulare.json nu plătește a doua oară aceeași oră;
  4. acoperirea BTC acumulează la fel, iar o ajustare a ei decontează întâi fundingul cantității vechi;
  5. o poziție deschisă cu codul vechi (fără `fund_ts`) plătește de la începutul perioadei de acum;
  6. registrul: 10.000 + Σ jurnal_contabil = numerarul (abatere ≤ 0,01 USD).
Pică pe codul vechi (nu există `contabilitate_finantare` / `Engine._finantare_bara`). Rulează: python tests/test_cont_19.py"""
import os
import sys
import tempfile
import time
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
TMP = tempfile.mkdtemp(prefix="pariuai_cont19_")
os.environ["PARIUAI_DATA"] = TMP

from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
B = 1796914800000                 # 10.12.2026 07:00 UTC, o graniță de oră
_ACUM = [B / 1000]
_time_real = time.time
time.time = lambda: _ACUM[0]      # ceasul testului (brokerul și ratele citesc time.time())


def la(ms):
    _ACUM[0] = ms / 1000


def ok(cond, name):
    if not cond:
        print("  ✘ PICAT:", name)
        sys.exit(1)
    PASSED.append(name)
    print("  ✔", name)


def broker(d, rate=None, fisier_propriu=True):
    os.makedirs(d, exist_ok=True)
    st = Store(os.path.join(d, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    if fisier_propriu:
        b.file = type(b.file)(os.path.join(d, "simulare.json"))
    b.mijloc_fn = lambda s: None
    try:
        from pariuai.contabilitate_finantare import RateFinantare
    except ImportError as e:
        ok(False, f"modulul contabilitate_finantare există ({e})")
    b.finantare = RateFinantare(st)
    for (s, L), r in (rate or {}).items():
        st.execute("INSERT OR REPLACE INTO funding VALUES (?,?,?)", (s, int(L), float(r)))
    return st, b


def registru_ok(st, b):
    s = st.query("SELECT COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE mod = 'simulare' AND tip != 'capital_initial'")[0][0]
    return abs(10000.0 + s - float(b.cash)) <= 0.01


def finantare(st, sym):
    return st.query("SELECT COALESCE(SUM(suma_usd), 0), COUNT(*) FROM jurnal_contabil WHERE tip = 'finantare' AND simbol = ?",
                    (sym,))[0]


def motor(b, tickers):
    return SimpleNamespace(paper=b, tickers=tickers, bar_ms=H, s={"mod": "simulare"})


print("1) cazul din protocol: 1.000 USD, +1 pb/oră, 15 minute")
st, b = broker(os.path.join(TMP, "c1"), {("L/USD:USD", B): 0.0001, ("S/USD:USD", B): 0.0001})
la(B + 10 * 60_000)
b.open("L/USD:USD", 1, 10.0, 100.0, 95.0, 1, "test", 10.0)
b.open("S/USD:USD", -1, 10.0, 100.0, 105.0, 1, "test", 10.0)
b.positions["L/USD:USD"]["entry"] = b.positions["S/USD:USD"]["entry"] = 100.0  # noțional exact 1.000 USD
la(B + 25 * 60_000)
b.close("L/USD:USD", 100.0, "test")
b.close("S/USD:USD", 100.0, "test")
fl, fs = finantare(st, "L/USD:USD")[0], finantare(st, "S/USD:USD")[0]
print(f"     LONG {fl:+.4f} USD, SHORT {fs:+.4f} USD (vechi: 0 și 0, nicio bară trecută)")
ok(abs(fl - (-0.025)) < 1e-9, "LONG 15 minute la +1 pb/h pe 1.000 USD plătește 0,025 USD")
ok(abs(fs - 0.025) < 1e-9, "SHORT 15 minute la +1 pb/h pe 1.000 USD încasează 0,025 USD")
ok(registru_ok(st, b), "registrul = numerarul după cazul din protocol")

print("2) eticheta perioadei: ora încheiată se plătește la rata ei, nu la rata orei care începe")
X = "IOTX/USD:USD"
st, b = broker(os.path.join(TMP, "c2"), {(X, B - H): -0.005, (X, B): -0.001})
la(B - 30 * 60_000)
b.open(X, 1, 1000.0, 1.0, 0.9, 1, "test", 10.0)
b.positions[X]["entry"] = 1.0
b.finantare.curente[X] = (-0.005, B - H)
la(B)                                 # bara nouă: tickerul arată deja rata perioadei [B, B + 1 h)
tick = {X: {"last": 1.0, "funding": -0.001}}
Engine._finantare_bara(motor(b, tick), B - H)
f_bara = finantare(st, X)[0]
print(f"     la bară: {f_bara:+.4f} USD (vechi: +1,0000 = ora întreagă la −0,1%/h; Kraken: 0,5 h × 0,5% = +2,5000)")
ok(abs(f_bara - 2.5) < 1e-9, "la bara nouă se plătește jumătatea de oră ținută, la rata −0,5%/h a perioadei ei")
ok(b.finantare.curente[X] == (-0.001, B), "după bară se reține rata perioadei care începe, cu eticheta ei")
la(B + 30 * 60_000)
b.close(X, 1.0, "test")
f_tot, n = finantare(st, X)
print(f"     total: {f_tot:+.4f} USD în {n} rânduri (vechi: +1,0000; Kraken: 2,5 + 0,5 h × 0,1% = +3,0000)")
ok(abs(f_tot - 3.0) < 1e-9 and n == 2, "la ieșire se plătește jumătatea de oră din perioada nouă (−0,1%/h)")
ok(registru_ok(st, b), "registrul = numerarul după eticheta perioadei")

print("3) repornirea: aceeași oră nu se plătește de două ori")
d3 = os.path.join(TMP, "c3")
st, b = broker(d3, {(X, B - H): -0.002}, fisier_propriu=False)   # simulare.json implicit, ca pe stație
la(B - 20 * 60_000)
b.open(X, -1, 500.0, 2.0, 2.1, 1, "test", 10.0)
la(B + 3_000)
Engine._finantare_bara(motor(b, {X: {"last": 2.0, "funding": 0.0}}), B - H)
f1 = finantare(st, X)[0]
st2 = Store(os.path.join(d3, "memorie.db"))
b2 = PaperBroker(st2, 10000.0)        # procesul nou: reîncarcă pozițiile din simulare.json
ok(b2.positions[X].get("fund_ts") == B + 3_000, "fund_ts (ora până la care s-a plătit) e salvat în simulare.json")
from pariuai.contabilitate_finantare import RateFinantare  # noqa: E402
b2.finantare = RateFinantare(st2)
Engine._finantare_bara(motor(b2, {X: {"last": 2.0, "funding": 0.0}}), B - H)
f2 = finantare(st2, X)[0]
print(f"     înainte de repornire {f1:+.4f}, după {f2:+.4f} USD (SHORT 1.000 USD, 20 min la −0,2%/h = −0,6667)")
ok(abs(f1 - (-1000 * 0.002 / 3)) < 1e-9, "SHORT plătește când rata e negativă, proporțional cu cele 20 de minute")
ok(abs(f2 - f1) < 1e-12, "după repornire bara deja plătită nu se plătește a doua oară (fund_ts în simulare.json)")
os.remove(os.path.join(TMP, "simulare.json"))   # cazurile următoare pornesc de la zero

print("4) acoperirea BTC")
BTC = "BTC/USD:USD"
st, b = broker(os.path.join(TMP, "c4"), {(BTC, B - H): 0.0002, (BTC, B): 0.0004})
la(B - 45 * 60_000)
b.set_hedge(BTC, -0.1, 50000.0)
la(B)
Engine._finantare_bara(motor(b, {BTC: {"last": 50000.0, "funding": 0.0004}}), B - H)
fh = st.query("SELECT COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE tip = 'acoperire_finantare'")[0][0]
ok(abs(fh - 0.1 * 50000 * 0.0002 * 0.75) < 1e-9, f"acoperirea SHORT încasează 45 min la +2 pb/h: {fh:+.4f} USD")
la(B + 15 * 60_000)
b.set_hedge(BTC, -0.05, 50000.0)
fh2 = st.query("SELECT COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE tip = 'acoperire_finantare'")[0][0]
ok(abs(fh2 - fh - 0.1 * 50000 * 0.0004 * 0.25) < 1e-9,
   f"ajustarea decontează întâi cantitatea veche (15 min la +4 pb/h): {fh2 - fh:+.4f} USD")
ok(b.hedges[BTC].get("fund_ts") == B + 15 * 60_000, "acoperirea ajustată curge de la ora ajustării")
ok(registru_ok(st, b), "registrul = numerarul cu acoperire")

print("5) poziția deschisă cu codul vechi (fără fund_ts)")
st, b = broker(os.path.join(TMP, "c5"), {(X, B): 0.001})
la(B - 3 * H)
b.open(X, 1, 100.0, 1.0, 0.9, 1, "test", 10.0)
b.positions[X].pop("fund_ts", None)   # ca o poziție scrisă de codul vechi, plătită până la bara B
b.positions[X]["entry"] = 1.0
la(B + 20 * 60_000)
b.close(X, 1.0, "test")
f5 = finantare(st, X)[0]
ok(abs(f5 - (-100 * 0.001 / 3)) < 1e-9, f"plătește doar de la începutul perioadei de acum (20 min): {f5:+.4f} USD")

print("6) fără `finantare` (banii reali, testele vechi): plata veche neschimbată")
st, b = broker(os.path.join(TMP, "c6"))
b.finantare = None
la(B)
b.open(X, 1, 100.0, 1.0, 0.9, 1, "test", 10.0)
b.positions[X]["entry"] = 1.0
Engine._finantare_bara(motor(b, {X: {"last": 1.0, "funding": 0.001}}), B - H)
ok(abs(finantare(st, X)[0] - (-0.1)) < 1e-9 and "fund_ts" not in b.positions[X], "ramura veche: ora întreagă cu rata tickerului")

time.time = _time_real
print(f"\nTOATE VERIFICĂRILE AU TRECUT ({len(PASSED)})")
