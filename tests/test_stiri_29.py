import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[ȘTIRI] 29 — Sănătatea fiecărei surse de știri (mandatul 10 §2.1; rularea 33, 11.12.2026).

Pe stație, la 11.12 07:06 UTC, verificarea autonomiei avea 42 de incidente „sursă fără citire reușită”: 28 erau chei
care nu mai sunt în configurație (grupuri Yahoo vechi, căutări Bing pe o singură monedă, CoinDesk oficial scos în
rularea 30), 12 grupuri GDELT blocate (429 / timeout), plus Decrypt și CoinJournal, „niciodată” doar pentru că
repornirea rescria ultima reușită cu NULL. Tabelul vechi nu putea spune care sursă e sănătoasă fără noutăți, care e
blocată și care e retrasă. Verificări:
1) așteptarea progresivă: o eroare izolată se reîncearcă la interval; de la a doua, pauza se dublează (plafon);
   429 ca înainte (15 min) și apoi 30 / 60 min; o reușită șterge erorile; cheia sursei e pe fiecare titlu;
2) registrul pe cheie: știri noi / cursor / latență; „fără noutăți” după 6 h fără nimic nou; „blocată” la 3 erori;
   „retrasă” pentru o cheie din afara configurației necerută de 6 h; golul după o întrerupere fără suprapunere;
3) după o repornire: erorile și pauza continuă; ultima reușită din `surse_stiri` nu mai devine NULL;
   instantaneul rapoarte/stiri_surse.json;
4) deduplicarea înaintea inferenței: același rezultat scris, fără ton pentru titlurile deja văzute și legate.
Pică pe codul vechi (lipsește stiri_sanatate) și trece pe cel nou.
Rulează: python tests/test_stiri_29.py"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_stiri29_")
os.environ["PARIUAI_DATA"] = str(Path(TMP) / "date")
(Path(TMP) / "date").mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import config  # noqa: E402,F401
from pariuai import news as N  # noqa: E402
from pariuai import stiri_surse as ss  # noqa: E402
from pariuai import stiri_sanatate as SAN  # noqa: E402
from pariuai.store import Store  # noqa: E402

H = 3_600_000
n_ok = 0


def ok(cond, msg):
    global n_ok
    if not cond:
        print("PICAT:", msg)
        sys.exit(1)
    n_ok += 1
    print("ok:", msg)


def rss(titluri):
    """titluri: [(titlu, pub_ms)] -> RSS 2.0."""
    it = "".join(f"<item><title>{t}</title><link>https://a.test/{i}</link>"
                 f"<pubDate>{time.strftime('%a, %d %b %Y %H:%M:%S +0000', time.gmtime(p / 1000))}</pubDate></item>"
                 for i, (t, p) in enumerate(titluri))
    return f'<?xml version="1.0"?><rss version="2.0"><channel><title>x</title>{it}</channel></rss>'.encode()


class Retea:
    def __init__(self):
        self.raspuns = {}  # url -> (cod, bytes) sau excepție
        self.cereri = []

    def __call__(self, url, timeout=None):
        self.cereri.append(url)
        r = self.raspuns.get(url, (404, b""))
        if isinstance(r, Exception):
            raise r
        return r[0], r[1], "application/rss+xml"


class Ceas:
    def __init__(self, t):
        self.t = t

    def time(self):
        return self.t

    def __getattr__(self, n):
        return getattr(time, n)


# ---------- 1) așteptarea progresivă în Cititor ----------
ok(SAN.TABEL == "surse_sanatate" and ss.asteptare_s(120, 1) == 0 and ss.asteptare_s(120, 2) == 240
   and ss.asteptare_s(120, 3) == 480 and ss.asteptare_s(120, 20) == ss.PAUZA_MAX_S,
   "eroare izolată: fără pauză; apoi 240, 480 s… cel mult PAUZA_MAX_S")
ok(ss.asteptare_s(120, 1, 429) == ss.PAUZA_429_S and ss.asteptare_s(120, 2, 429) == 2 * ss.PAUZA_429_S
   and ss.asteptare_s(120, 9, 429) == ss.PAUZA_429_MAX_S, "429: 15 → 30 → 60 min")

vechi_desc, vechi_time = ss.descarca, ss.time
retea = Retea()
UA_ = "https://a.test/rss"
UB = "https://b.test/rss"
T0 = int(time.time() * 1000) - 30 * 60_000
retea.raspuns[UA_] = (200, rss([("Alpha coin rallies after listing", T0 - 50 * 60_000),
                               ("Bitcoin steadies near support", T0 - 40 * 60_000)]))
retea.raspuns[UB] = (502, b"")
ss.descarca = retea
ceas = Ceas(T0 / 1000.0)
ss.time = ceas
try:
    cit = ss.Cititor()
    surse = [("Sursa A", UA_, 120, None), ("Sursa B", UB, 120, None)]
    items, chei = cit.citeste(surse, termen_s=5.0, now=ceas.t)
    ok(all(it.get("cheie") == "Sursa A" for it in items) and len(items) == 2, "cheia sursei e pe fiecare titlu")
    ok(cit.stare["Sursa B"]["erori_consecutive"] == 1 and not cit.stare["Sursa B"].get("pauza_pana"),
       "prima eroare: fără pauză")
    ceas.t += 120
    cit.citeste(surse, termen_s=5.0, now=ceas.t)
    pb = cit.stare["Sursa B"]
    ok(pb["erori_consecutive"] == 2 and pb["pauza_pana"] == int((ceas.t + 240) * 1000), "a doua eroare: pauză 240 s")
    ceas.t += 120
    cit.citeste(surse, termen_s=5.0, now=ceas.t)
    ok(retea.cereri.count(UB) == 2 and retea.cereri.count(UA_) == 3, "în pauză, B nu e cerută; A merge mai departe")
    retea.raspuns[UB] = (200, rss([("Beta network upgrade goes live", T0 - 20 * 60_000)]))
    ceas.t += 120
    cit.citeste(surse, termen_s=5.0, now=ceas.t)
    ok(cit.stare["Sursa B"]["erori_consecutive"] == 0 and not cit.stare["Sursa B"].get("pauza_pana")
       and cit.stare["Sursa B"]["eroare"] == "", "reușita șterge erorile și pauza")
finally:
    ss.descarca, ss.time = vechi_desc, vechi_time

# ---------- 2) registrul pe cheie (unități) ----------
R = SAN.Registru()
acum = T0
d = R.dupa_citire("Sursa A", {"sursa": "Sursa A", "ultima_incercare": acum, "ultima_reusita": acum},
                  [("i1", acum - 50 * 60_000), ("i2", acum - 40 * 60_000)], [("i2", acum - 40 * 60_000)], acum,
                  interval_s=120, live=True)
ok(d["noi_ultima"] == 1 and d["ultima_noua"] == acum and d["cursor_pub"] == acum - 40 * 60_000
   and d["latenta_med_ms"] == 40 * 60_000, "știri noi, cursor, latența (recepție − publicare)")
R.marcheaza({"Sursa A"}, acum)
ok(SAN.stare(R.r["Sursa A"], acum)[0] == "sanatoasa", "răspunde și aduce noutăți: sănătoasă")
R.dupa_citire("Sursa A", {"ultima_incercare": acum + 7 * H, "ultima_reusita": acum + 7 * H},
              [("i1", acum - 50 * 60_000), ("i2", acum - 40 * 60_000)], [], acum + 7 * H, interval_s=120)
s7, m7 = SAN.stare(R.r["Sursa A"], acum + 7 * H)
ok(s7 == "fara_noutati" and "nicio știre nouă" in m7, "răspunde, nimic nou de 7 h: fără noutăți (nu blocată)")
for i in range(3):
    R.dupa_citire("Sursa C", {"sursa": "Sursa C", "ultima_incercare": acum + i * 120_000, "eroare": "HTTP 429",
                              "http": 429, "erori_consecutive": i + 1}, [], [], acum + i * 120_000, interval_s=120)
R.marcheaza({"Sursa A", "Sursa C"}, acum + 400_000)
ok(SAN.stare(R.r["Sursa C"], acum + 400_000)[0] == "blocata", "3 erori consecutive: blocată")
R.r["Yahoo Finance (OLD)"] = {**{c: None for c in SAN.COLOANE}, "cheie": "Yahoo Finance (OLD)", "tip": "yahoo",
                               "ultima_incercare": acum - 70 * H, "ultima_reusita": acum - 70 * H, "activa": 1}
R.marcheaza({"Sursa A", "Sursa C"}, acum)
ok(SAN.stare(R.r["Yahoo Finance (OLD)"], acum)[0] == "retrasa", "cheie scoasă din configurație, necerută de 70 h: retrasă")
# golul: după 2 erori, citirea întoarce numai titluri necunoscute, toate mai noi decât cursorul
R.dupa_citire("Sursa A", {"ultima_incercare": acum + 8 * H, "eroare": "ReadTimeout", "erori_consecutive": 1}, [], [],
              acum + 8 * H, interval_s=120)
cur = R.r["Sursa A"]["cursor_pub"]
noi = [("j1", cur + H), ("j2", cur + 2 * H)]
R.dupa_citire("Sursa A", {"ultima_incercare": acum + 9 * H, "ultima_reusita": acum + 9 * H}, noi, noi, acum + 9 * H,
              interval_s=120)
ok(R.r["Sursa A"]["goluri"] == 1 and R.r["Sursa A"]["gol_de"] == cur and R.r["Sursa A"]["gol_pana"] == cur + H,
   "gol marcat: întrerupere și niciun titlu suprapus cu cursorul")
R.dupa_citire("Bing (x)", {"ultima_incercare": acum, "ultima_reusita": acum}, noi, noi, acum, rotatie=True)
ok(not R.r["Bing (x)"].get("goluri"), "căutările (Bing, GDELT) nu marchează goluri")

# (rularea 33b) prima instantanee de pe stație (11.12 08:00 UTC) arăta 20 de grupuri GDELT (429, nicio reușită) și 46 de
# căutări Bing ca „fara_noutati”: erorile nu erau preluate din surse_stiri, iar lipsa istoricului de noutăți era luată drept
# „nimic nou de 6 h”.
ok(SAN.stare({"activa": 1, "ultima_incercare": acum, "ultima_reusita": None, "erori_consecutive": 0}, acum)[0] == "noua",
   "cerută, nicio reușită cunoscută, nicio eroare numărată: nouă (nu „fără noutăți”)")
ok(SAN.stare({"activa": 1, "ultima_incercare": acum, "ultima_reusita": acum, "ultima_noua": None,
              "prima_observare": acum - H, "erori_consecutive": 0}, acum)[0] == "noua"
   and SAN.stare({"activa": 1, "ultima_incercare": acum, "ultima_reusita": acum, "ultima_noua": None,
                  "prima_observare": acum - 7 * H, "erori_consecutive": 0}, acum)[0] == "fara_noutati",
   "fără istoric de noutăți: nouă sub 6 h de urmărire, apoi „fără noutăți”")
import sqlite3 as _sql  # noqa: E402


class _St:  # un Store minimal peste sqlite3, pentru tabelul vechi (fără prima_observare)
    def __init__(self):
        self.c = _sql.connect(":memory:")

    def execute(self, q, p=()):
        r = self.c.execute(q, p)
        self.c.commit()
        return r

    def executemany(self, q, rows):
        self.c.executemany(q, rows)
        self.c.commit()

    def query(self, q, p=()):
        return self.c.execute(q, p).fetchall()


m = _St()
m.execute(SAN.SCHEMA.replace(", prima_observare INTEGER", ""))
m.execute(f"INSERT INTO {SAN.TABEL} (cheie, sursa, tip, activa, erori_consecutive, actualizat) VALUES ('X', 'X', 'rss', 1, 0, ?)",
          (acum,))
m.execute("CREATE TABLE surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, cereri INTEGER, reusite INTEGER, "
          "ultima_incercare INTEGER, ultima_reusita INTEGER, http INTEGER, eroare TEXT, itemi INTEGER, cea_mai_noua_pub INTEGER, ms INTEGER)")
m.execute("INSERT INTO surse_stiri VALUES ('GDELT (a OR b)', 'GDELT', 'u', 3, 0, ?, NULL, 429, 'HTTP 429', NULL, NULL, 9000)", (acum,))
m.execute("CREATE TABLE stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, titlu TEXT, simboluri TEXT, legata INTEGER)")
SAN.creeaza(m)
R2 = SAN.Registru()
ok(R2.incarca(m) == 1 and R2.r["X"]["prima_observare"] == acum and "prima_observare" in
   {r[1] for r in m.query(f"PRAGMA table_info({SAN.TABEL})")}, "tabelul de la prima instalare primește coloana nouă")
R2.initializeaza(m)
R2.marcheaza({"X", "GDELT (a OR b)"}, acum)
ok(R2.r["GDELT (a OR b)"]["erori_consecutive"] == 3 and R2.r["GDELT (a OR b)"]["stare"] == "blocata",
   "erorile din surse_stiri sunt preluate: GDELT cu 429 la 3 cereri din 3 e blocată")
m.c.close()

# ---------- 3) NewsBrain cap-coadă, repornire, instantaneu ----------
st = Store(Path(TMP) / "date" / "memorie.db")
st.execute("CREATE TABLE IF NOT EXISTS surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, cereri INTEGER, "
           "reusite INTEGER, ultima_incercare INTEGER, ultima_reusita INTEGER, http INTEGER, eroare TEXT, itemi INTEGER, "
           "cea_mai_noua_pub INTEGER, ms INTEGER)")
acum_s = int(time.time() * 1000)
st.execute("INSERT INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
           ("Yahoo Finance (VECHI)", "Yahoo Finance", "u", 2, 2, acum_s - 70 * H, acum_s - 70 * H, 200, "", 19, None, 900))
vechi = (N.SURSE, N.SURSE_BURSE, N.surse_yahoo)
N.SURSE = [("Sursa A", UA_, 120, None), ("Sursa B", UB, 120, None)]
N.SURSE_BURSE = []
N.surse_yahoo = lambda baze: []
retea2 = Retea()
pub0 = acum_s - 30 * 60_000
retea2.raspuns[UA_] = (200, rss([("Alpha coin rallies after listing", pub0), ("Bitcoin steadies near support", pub0 + 1)]))
retea2.raspuns[UB] = (200, rss([("Beta network upgrade goes live", pub0)]))
ss.descarca = retea2
try:
    nb = N.NewsBrain(st, lambda: {})
    nb.set_markets([{"base": "BTC", "symbol": "BTC/USD:USD"}, {"base": "ALPHA", "symbol": "ALPHA/USD:USD"}])
    nb.collect()
    rows = {r[0]: r for r in st.query("SELECT cheie, stare, noi_ultima, ultima_reusita, activa FROM surse_sanatate")}
    ok(set(rows) >= {"Sursa A", "Sursa B", "Yahoo Finance (VECHI)"}, "surse_sanatate: o linie pe cheie")
    ok(rows["Sursa A"][2] == 2 and rows["Sursa A"][4] == 1, "prima citire: 2 titluri noi la A")
    ok(rows["Yahoo Finance (VECHI)"][1] == "retrasa" and rows["Yahoo Finance (VECHI)"][4] == 0,
       "cheia veche din surse_stiri: retrasă (nu incident)")
    f = Path(TMP) / "rapoarte" / "stiri_surse.json"
    ok(f.exists(), "instantaneul rapoarte/stiri_surse.json")
    rap = json.loads(f.read_text(encoding="utf-8"))
    ok(rap["pe_stare"]["retrasa"] == 1 and rap["n_active"] == 2 and "deduplicare" in rap, "instantaneul: stări și deduplicare")
    # al doilea ciclu: aceleași titluri -> nimic nou, ton numai pentru titlurile noi
    tonuri = []
    _lex = N.lexicon_sentiment
    N.lexicon_sentiment = lambda t: tonuri.append(t) or _lex(t)
    try:
        for k in ("Sursa A", "Sursa B"):  # intervalul de 120 s a trecut
            nb.cititor.stare[k]["ultima_incercare"] -= 200_000
        n_inainte = st.query("SELECT COUNT(*) FROM news")[0][0]
        nb.collect()
    finally:
        N.lexicon_sentiment = _lex
    ok(st.query("SELECT COUNT(*) FROM news")[0][0] == n_inainte and not tonuri and nb.dedup["deja_vazute"] == 1
       and n_inainte == 1,
       "deduplicare: titlurile deja văzute și legate nu mai primesc ton; nimic nou scris")
    ok(st.query("SELECT noi_ultima FROM surse_sanatate WHERE cheie='Sursa A'")[0][0] == 0, "al doilea ciclu: 0 noi la A")
    # B cade de 3 ori -> blocată; ultima reușită din surse_stiri rămâne după repornire
    retea2.raspuns[UB] = (502, b"")
    for _ in range(3):
        nb.cititor.stare["Sursa B"]["ultima_incercare"] -= 4_000_000
        nb.cititor.stare["Sursa B"]["pauza_pana"] = 0
        nb.collect()
    ok(st.query("SELECT stare, erori_consecutive FROM surse_sanatate WHERE cheie='Sursa B'")[0] == ("blocata", 3),
       "3 erori consecutive pe B: blocată")
    ur_b = st.query("SELECT ultima_reusita FROM surse_stiri WHERE cheie='Sursa B'")[0][0]
    nb2 = N.NewsBrain(st, lambda: {})  # repornirea
    nb2.set_markets([{"base": "BTC", "symbol": "BTC/USD:USD"}, {"base": "ALPHA", "symbol": "ALPHA/USD:USD"}])
    ok(nb2.cititor.stare.get("Sursa B", {}).get("erori_consecutive") == 3, "după repornire: erorile lui B continuă")
    nb2.collect()
    ok(st.query("SELECT ultima_reusita FROM surse_stiri WHERE cheie='Sursa B'")[0][0] == ur_b and ur_b,
       "surse_stiri: ultima reușită nu devine NULL după o repornire cu erori")
    ok(st.query("SELECT erori_consecutive FROM surse_sanatate WHERE cheie='Sursa B'")[0][0] >= 3,
       "surse_sanatate: erorile nu se resetează la repornire")
finally:
    N.SURSE, N.SURSE_BURSE, N.surse_yahoo = vechi
    ss.descarca = vechi_desc
    try:
        st.conn.close()
    except Exception:
        pass

print(f"test_stiri_29: toate cele {n_ok} verificări au trecut")
