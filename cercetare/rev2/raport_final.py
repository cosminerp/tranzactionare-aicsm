"""R07/Net §5 + Tipare S7 + rev. 2 FINAL: raportul unic TAI_rezultat_<data>.json în copia izolată, fără date sensibile (fără ID-uri,
solduri ale contului, chei, căi). Sursa: un instantaneu SQLite NOU (backup dintr-o conexiune read-only, un pas) + rutele numai citire
ale aplicației. Ferestre 24 h / 72 h / 14 zile pe cohorta de închidere și separat pe cea de intrare; zero numai când e măsurat."""
import hashlib, json, math, os, shutil, sqlite3, statistics, sys, time, urllib.request
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import selectie_m43_net as SN
DIR = os.path.join(AICI, "inst_final"); os.makedirs(DIR, exist_ok=True); dst = os.path.join(DIR, "instantaneu.db"); ZI = 86_400_000
for x in (dst, dst + "-wal", dst + "-shm", dst + "-journal"):
    if os.path.exists(x): os.remove(x)
rap = {"generat_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
src = sqlite3.connect("file:D:/AITrading/date/memorie.db?mode=ro", uri=True, timeout=60); d = sqlite3.connect(dst)
t_in = int(time.time() * 1000); src.backup(d, pages=-1); t_out = int(time.time() * 1000); src.close(); d.execute("PRAGMA journal_mode=DELETE"); d.commit(); d.close()
h = hashlib.sha256()
with open(dst, "rb") as f:
    for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
c = sqlite3.connect("file:" + dst.replace("\\", "/") + "?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON")
rap["sursa"] = {"metoda": "backup SQLite read-only, un pas", "ora_utc_ms": [t_in, t_out], "sha256": h.hexdigest(), "quick_check": c.execute("PRAGMA quick_check").fetchone()[0]}
ACUM = t_in
eps = SN.colecteaza(c, ACUM)
def stat(sub, cheie):
    if not sub: return {"episoade": 0}
    el = [e for e in sub if e["eligibil_lectie"] and e["net"] is not None]; ex = len(sub) - len(el)
    net = [e["net"] for e in el]; pl = [x for x in net if x > 0]; mi = [x for x in net if x < 0]
    nota = sum(e["notional_C"] or 0 for e in el)
    return {"episoade": len(sub), "mature_eligibile": len(el), "excluse": ex, "pe_plus_pct": round(100 * len(pl) / len(el), 1) if el else None,
            "castig_mediu_usd": round(statistics.mean(pl), 3) if pl else None, "pierdere_medie_usd": round(statistics.mean(mi), 3) if mi else None,
            "net_usd": round(math.fsum(net), 2), "net_pb_pe_notional_initial": round(math.fsum(net) / nota * 1e4, 2) if nota else None,
            "comisioane_usd": round(math.fsum(e["comisioane"] or 0 for e in el), 2), "finantare_usd": round(math.fsum(e["finantare"] or 0 for e in el), 2),
            "risc_initial_usd": round(math.fsum(e["risc_C"] or 0 for e in el if e["risc_C"]), 2), "cu_risc_documentat": sum(1 for e in el if e["risc_C"]),
            "net_R": round(math.fsum(e["R_C"] for e in el if e["R_C"] is not None), 3)}
ferestre = {"24h": ACUM - ZI, "72h": ACUM - 3 * ZI, "14zile": ACUM - 14 * ZI}
rap["cont_principal_simulare"] = {"nota": "episoadele contului principal (bani virtuali), netul contabil M43-net",
    "cohorta_inchidere": {k: stat([e for e in eps if e["t_iesire"] >= v], k) for k, v in ferestre.items()},
    "cohorta_intrare": {k: stat([e for e in eps if e["t_intrare"] >= v], k) for k, v in ferestre.items()},
    "deschise_in_asteptare": c.execute("SELECT COUNT(*) FROM trades WHERE mode = 'simulare' AND exit_ts IS NULL").fetchone()[0]}
def scadere(de_la):
    v = [r[0] for r in c.execute("SELECT equity FROM equity WHERE mode = 'simulare' AND ts >= ? ORDER BY ts", (de_la // 1000,))]
    if len(v) < 2: return None
    m = v[0]; dd = 0.0
    for x in v: m = max(m, x); dd = max(dd, (m - x) / m if m > 0 else 0.0)
    return round(100 * dd, 2)
rap["cont_principal_simulare"]["scadere_maxima_capital_marcat_pct"] = {k: scadere(v) for k, v in ferestre.items()}
c.close()
def ruta(r):
    try:
        req = urllib.request.Request("http://127.0.0.1:8765/api/" + r, headers={"X-Panou": "monitor"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))
    except Exception as ex: return {"eroare": repr(ex)}
lab, og, fz, cm = ruta("monitor/laborator"), ruta("monitor/oglinda"), ruta("monitor/finantare"), ruta("monitor/ce_merita")
rap["laborator_virtual"] = {k: lab.get(k) for k in ("versiune", "T0_ms", "protocol_amprenta", "observatii", "ultima_observatie", "piete_cu_cotatie_utilizabila")}
rap["laborator_virtual"]["portofolii"] = {f: {p: {k: x.get(k) for k in ("decizii", "date_insuficiente", "intrari", "refuzuri_ipotetice", "deschise", "neexecutate", "inchise", "mature_eligibile",
    "net_usd", "pe_plus_pct", "net_pb", "net_R", "latenta_ms")} for p, x in (v or {}).items()} for f, v in (lab.get("portofolii") or {}).items()}
rap["laborator_virtual"]["capital_marcat"] = lab.get("capital")
rap["oglinda"] = {k: og.get(k) for k in ("versiune", "T0_ms", "intrari", "date_insuficiente")}
rap["oglinda"]["ferestre"] = og.get("ferestre")
rap["finantare"] = {k: fz.get(k) for k in ("versiune", "prima_granita", "cost", "verdict")}
rap["finantare"]["strategii"] = [{k: s.get(k) for k in ("id", "start", "zile_finale", "zile_provizorii", "capital", "total_pct", "pozitii", "lung", "scurt", "decizii_ratate")} for s in (fz.get("strategii") or [])]
rap["ce_merita"] = {"versiune": cm.get("versiune"), "concluzie": cm.get("concluzie"), "candidati": cm.get("candidati"), "erori": cm.get("erori"),
                    "randuri": [{k: x.get(k) for k in ("studiu", "id", "mature", "net_usd", "fata_de_martor_usd", "economie_neta_usd", "verdict")} for x in (cm.get("randuri") or [])]}
try: s = json.load(open("D:/AITrading/date/supraveghetor.json", encoding="utf-8")); rap["supraveghetor"] = {k: s.get(k) for k in ("cod", "versiune_buna", "versiune_noua", "proba_pana_la")}
except Exception as ex: rap["supraveghetor"] = repr(ex)
json.dump(rap, open(os.path.join(AICI, "raport_final_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
