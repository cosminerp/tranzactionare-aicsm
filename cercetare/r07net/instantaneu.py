"""Mandat R07/Net 21.12 — instantaneu coerent al memoriei, NUMAI CITIRE din sursă (SQLite backup dintr-o conexiune read-only,
într-un singur pas = o singură tranzacție de citire), plus extrasele pentru M43-net. Nu scrie în D:\\AITrading."""
import csv, gzip, hashlib, json, os, sqlite3, time
AICI = os.path.dirname(os.path.abspath(__file__)); R = "D:/AITrading"
rap = {"pornit_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "fus": "UTC (ora României = UTC+2)"}
def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()
# 1) versiunea codului instalat
try:
    s = json.load(open(R + "/date/supraveghetor.json", encoding="utf-8")); rap["cod_instalat"] = {k: s.get(k) for k in ("cod", "versiune_buna", "versiune_noua")}
except Exception as ex: rap["cod_instalat"] = repr(ex)
rap["amprente_cod"] = {f: sha(f"{R}/pariuai/{f}") for f in ("selectie_m43.py", "net_episod.py", "scalp_reguli.py", "portofoliu_m15.py", "broker.py", "contabilitate.py", "marime_ai.py")
                       if os.path.exists(f"{R}/pariuai/{f}")}
# 2) instantaneul: backup într-un singur pas dintr-o conexiune read-only
dst = os.path.join(AICI, "instantaneu.db")
for x in (dst, dst + "-wal", dst + "-shm", dst + "-journal"):
    if os.path.exists(x): os.remove(x)
t0 = time.time()
src = sqlite3.connect("file:" + R + "/date/memorie.db?mode=ro", uri=True, timeout=60)
d = sqlite3.connect(dst)
rap["ora_instantaneu_utc_ms_inainte"] = int(time.time() * 1000)
src.backup(d, pages=-1)
rap["ora_instantaneu_utc_ms_dupa"] = int(time.time() * 1000)
src.close(); d.execute("PRAGMA journal_mode=DELETE"); d.commit(); d.close()
rap["backup_s"] = round(time.time() - t0, 1)
rap["instantaneu_octeti"] = os.path.getsize(dst); rap["instantaneu_sha256"] = sha(dst)
c = sqlite3.connect("file:" + dst.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON")
rap["integritate"] = c.execute("PRAGMA quick_check").fetchone()[0]
tab = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
rap["disponibil"] = {}
for t, col in (("trades", "COALESCE(exit_ts, entry_ts)"), ("jurnal_contabil", "ts"), ("executii", "ts"), ("m15_intentii", "ts"), ("m23_enet", "ts"),
               ("m43_legatura", "ts"), ("funding", "ts"), ("candles", "ts"), ("candles_1m", "ts"), ("spread_istoric", "ts"), ("equity", "ts"),
               ("reconciliere", "ts"), ("executii_cotatie", "ts"), ("m20_cronologie", "decizie_ts"), ("m19_decizii", "ts")):
    if t in tab: rap["disponibil"][t] = c.execute(f"SELECT COUNT(*), MIN({col}), MAX({col}) FROM {t}").fetchone()
for t in ("executii", "jurnal_contabil", "m15_intentii", "m43_legatura", "executii_cotatie", "reconciliere", "equity", "m19_decizii"):
    r = c.execute("SELECT sql FROM sqlite_master WHERE name=?", (t,)).fetchone(); rap["schema_" + t] = r[0] if r else None
def scrie(nume, sql, *a):
    t1 = time.time(); cur = c.execute(sql, a); antet = [x[0] for x in cur.description]; n = 0
    with gzip.open(os.path.join(AICI, nume), "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(antet)
        for r in cur: w.writerow([repr(v) if isinstance(v, float) else v for v in r]); n += 1
    rap[nume] = {"randuri": n, "s": round(time.time() - t1, 1)}
scrie("n_trades.csv.gz", "SELECT * FROM trades ORDER BY id")
scrie("n_jurnal.csv.gz", "SELECT * FROM jurnal_contabil WHERE mod='simulare' ORDER BY id")
scrie("n_executii.csv.gz", "SELECT rowid AS rid, * FROM executii WHERE mod='simulare' ORDER BY rowid")
scrie("n_intentii.csv.gz", "SELECT * FROM m15_intentii ORDER BY ts")
scrie("n_m23.csv.gz", "SELECT * FROM m23_enet ORDER BY ts")
if "m43_legatura" in tab: scrie("n_m43.csv.gz", "SELECT * FROM m43_legatura ORDER BY ts")
scrie("n_equity.csv.gz", "SELECT * FROM equity WHERE mode='simulare' ORDER BY ts")
scrie("n_reconciliere.csv.gz", "SELECT * FROM reconciliere WHERE mod='simulare' ORDER BY ts")
syms = [r[0] for r in c.execute("SELECT DISTINCT symbol FROM trades WHERE mode='simulare'")]
ph = ",".join("?" * len(syms))
scrie("n_funding.csv.gz", f"SELECT symbol, ts, rate FROM funding WHERE ts >= 1796000000000 AND symbol IN ({ph}) ORDER BY symbol, ts", *syms)
if "executii_cotatie" in tab: scrie("n_executii_cotatie.csv.gz", "SELECT * FROM executii_cotatie WHERE mod='simulare' ORDER BY ts")
c.close()
rap["gata_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
json.dump(rap, open(os.path.join(AICI, "instantaneu_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
