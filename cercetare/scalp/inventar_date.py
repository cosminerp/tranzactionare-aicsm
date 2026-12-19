"""TAI-SCALP-01 secț. 5 — ce date există efectiv pe stație. Numai citire (toate bazele deschise mode=ro, interogări scurte)."""
import glob, json, os, sqlite3, time, zlib
from collections import defaultdict
AICI = os.path.dirname(os.path.abspath(__file__))
RAD = "D:/AITrading/date"
ZI = 86_400_000
out = {"generat": time.time(), "baze": [], "note": []}

def ro(p):
    c = sqlite3.connect(f"file:{p.replace(os.sep, '/')}?mode=ro", uri=True, timeout=5)
    c.execute("PRAGMA query_only=ON")
    return c

fis = []
for rad, dirs, files in os.walk(RAD):
    if rad[len(RAD):].count(os.sep) > 3: dirs[:] = []; continue
    for f in files:
        if f.endswith(".db"): fis.append(os.path.join(rad, f))
out["numar_baze"] = len(fis)
for p in sorted(fis, key=lambda x: -os.path.getsize(x))[:40]:
    b = {"cale": os.path.relpath(p, RAD), "mb": round(os.path.getsize(p) / 1e6, 1), "tabele": {}}
    try:
        c = ro(p)
        for (t,) in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            cols = [r[1] for r in c.execute(f"PRAGMA table_info('{t}')")]
            d = {"coloane": cols[:14]}
            try:
                d["randuri_aprox"] = c.execute(f"SELECT MAX(rowid) FROM '{t}'").fetchone()[0]
            except Exception: pass
            b["tabele"][t] = d
        c.close()
    except Exception as e:
        b["eroare"] = repr(e)[:120]
    out["baze"].append(b)

# memoria principală: lumânări, fotografii de cotații, finanțare
try:
    c = ro(os.path.join(RAD, "memorie.db"))
    def acoperire(tabel, pas_ms, zile):
        mx = c.execute(f"SELECT MAX(ts) FROM {tabel}").fetchone()[0]
        if not mx: return {"gol": True}
        mn = c.execute(f"SELECT MIN(ts) FROM {tabel}").fetchone()[0]
        r = {"prima": mn / 1000, "ultima": mx / 1000, "zile_total": round((mx - mn) / ZI, 1)}
        t0 = mx - zile * ZI
        pe_zi = c.execute(f"SELECT ts / {ZI} AS zi, COUNT(DISTINCT symbol), COUNT(*) FROM {tabel} WHERE ts >= ? GROUP BY zi ORDER BY zi", (t0,)).fetchall()
        r["pe_zi"] = [{"zi": z * 86400, "piete": n, "randuri": k, "acoperire_pct": round(100 * k / (n * ZI / pas_ms), 1) if n else 0} for z, n, k in pe_zi]
        return r
    out["candles_1h"] = acoperire("candles", 3_600_000, 14)
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='candles_1m'").fetchone():
        out["candles_1m"] = acoperire("candles_1m", 60_000, 14)
        mx = c.execute("SELECT MAX(ts) FROM candles_1m").fetchone()[0]
        top = c.execute("SELECT symbol, COUNT(*), MIN(ts), MAX(ts), SUM(v <= 0 OR v IS NULL), SUM(h < l), SUM(c <= 0) FROM candles_1m WHERE ts >= ? GROUP BY symbol ORDER BY 2 DESC", (mx - 7 * ZI,)).fetchall()
        out["candles_1m"]["piete_7z"] = len(top)
        out["candles_1m"]["exemple"] = [{"simbol": s, "bare": n, "acoperire_pct": round(100 * n / max(1, (b - a) / 60000 + 1), 1), "fara_volum": fv, "h_sub_l": hl, "pret_nepozitiv": pn} for s, n, a, b, fv, hl, pn in top[:6] + top[-3:]]
        # goluri: diferențe > 1 minut între bare consecutive, pe cele mai lichide 10 piețe
        gol = defaultdict(int); dup = 0
        for s, *_ in top[:10]:
            prev = None
            for (ts,) in c.execute("SELECT ts FROM candles_1m WHERE symbol = ? AND ts >= ? ORDER BY ts", (s, mx - 7 * ZI)):
                if prev is not None:
                    dlt = (ts - prev) // 60000
                    if dlt > 1: gol["2-5 min" if dlt <= 5 else "6-60 min" if dlt <= 60 else "peste 1 oră"] += 1
                    if dlt == 0: dup += 1
                prev = ts
        out["candles_1m"]["goluri_top10_7z"] = dict(gol); out["candles_1m"]["duplicate_top10_7z"] = dup
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='inregistrari'").fetchone():
        mx = c.execute("SELECT MAX(ts) FROM inregistrari").fetchone()[0]
        if mx:
            mn = c.execute("SELECT MIN(ts) FROM inregistrari").fetchone()[0]
            r = c.execute("SELECT COUNT(DISTINCT ts), COUNT(DISTINCT symbol), COUNT(*), SUM(spread IS NULL), SUM(spread = 0), SUM(spread < 0), AVG(spread), SUM(funding IS NULL), SUM(oi IS NULL OR oi = 0) FROM inregistrari WHERE ts >= ?", (mx - 7 * ZI,)).fetchone()
            ts2 = [x[0] for x in c.execute("SELECT DISTINCT ts FROM inregistrari WHERE ts >= ? ORDER BY ts DESC LIMIT 400", (mx - 7 * ZI,))]
            pasi = sorted(abs(ts2[i] - ts2[i + 1]) / 1000 for i in range(len(ts2) - 1))
            out["inregistrari"] = {"prima": mn / 1000, "ultima": mx / 1000, "momente_7z": r[0], "piete_7z": r[1], "randuri_7z": r[2], "spread_lipsa": r[3], "spread_zero": r[4],
                                   "spread_negativ": r[5], "spread_mediu_pb": round(1e4 * (r[6] or 0), 2), "finantare_lipsa": r[7], "oi_lipsa_sau_zero": r[8],
                                   "pas_median_s": pasi[len(pasi) // 2] if pasi else None, "pas_p10_s": pasi[len(pasi) // 10] if pasi else None, "pas_p90_s": pasi[9 * len(pasi) // 10] if pasi else None}
    if c.execute("SELECT 1 FROM sqlite_master WHERE name='funding'").fetchone():
        r = c.execute("SELECT COUNT(*), COUNT(DISTINCT symbol), MIN(ts), MAX(ts) FROM funding").fetchone()
        out["funding"] = {"randuri": r[0], "piete": r[1], "prima": (r[2] or 0) / 1000, "ultima": (r[3] or 0) / 1000}
    c.close()
except Exception as e:
    out["note"].append("memorie.db: " + repr(e)[:160])

# observatorul la secundă M26: ce rămâne pe disc (o bază pe zi, un rând pe minut cu tablouri comprimate)
for nume in ("m26", "m26_spot"):
    zile = sorted(glob.glob(os.path.join(RAD, nume, "zi", "*.db")))
    d = {"zile": len(zile), "fisiere": [os.path.basename(z) for z in zile[:2] + zile[-3:]], "pe_zi": []}
    for z in zile[-8:]:
        try:
            c = ro(z)
            n, a, b = c.execute("SELECT COUNT(*), MIN(minut), MAX(minut) FROM bare").fetchone()
            r = c.execute("SELECT minut, simboluri_v, forma, LENGTH(blob) FROM bare ORDER BY minut DESC LIMIT 1").fetchone()
            x = {"zi": os.path.basename(z), "minute": n, "acoperire_pct": round(100 * n / 1440, 1), "forma_ultimului_minut": r[2] if r else None, "octeti": r[3] if r else None}
            for t in ("prognoza", "eticheta", "economic", "alerta"):
                try: x[t] = c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                except Exception: pass
            if z == zile[-1] and r:
                try:
                    import numpy as np
                    arr = np.frombuffer(zlib.decompress(c.execute("SELECT blob FROM bare WHERE minut = ?", (r[0],)).fetchone()[0]), np.float32).reshape(json.loads(r[2]))
                    x["exemplu_prima_piata"] = [None if not np.isfinite(v) else round(float(v), 6) for v in arr[0][:16]]
                    x["canale_cu_valori_pct"] = [round(100 * float(np.isfinite(arr[:, k]).mean()), 1) for k in range(arr.shape[1])]
                except Exception as e:
                    x["exemplu_eroare"] = repr(e)[:120]
            c.close()
            d["pe_zi"].append(x)
        except Exception as e:
            d["pe_zi"].append({"zi": os.path.basename(z), "eroare": repr(e)[:120]})
    meta = os.path.join(RAD, nume)
    d["alte_fisiere"] = sorted(f for f in os.listdir(meta) if not os.path.isdir(os.path.join(meta, f)))[:20] if os.path.isdir(meta) else []
    out[nume] = d
json.dump(out, open(os.path.join(AICI, "inventar_date_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
