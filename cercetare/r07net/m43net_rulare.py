"""Mandat R07/Net §1 — M43-net rulat pe INSTANTANEUL coerent (immutable, numai citire), în copia izolată. Fără scriere în D:\\AITrading."""
import hashlib, json, os, sqlite3, sys, time
AICI = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(AICI, "cod"))
from pariuai_r07net import selectie_m43_net as SN
meta = json.load(open(os.path.join(AICI, "instantaneu_rezultat.json"), encoding="utf-8"))
ACUM = int(meta["ora_instantaneu_utc_ms_inainte"])
db = os.path.join(AICI, "instantaneu.db").replace("\\", "/")
date = os.path.join(AICI, "date_m43net"); os.makedirs(date, exist_ok=True)
for f in os.listdir(date): os.remove(os.path.join(date, f))
c = sqlite3.connect(f"file:{db}?mode=ro&immutable=1", uri=True); c.execute("PRAGMA query_only=ON")
t0 = time.time(); r = SN.calculeaza(db, date, ACUM, conexiune=c); c.close()
r["sursa"] = {"instantaneu_sha256": meta["instantaneu_sha256"], "ora_instantaneu_utc_ms": ACUM, "cod_instalat": meta["cod_instalat"],
              "module": {f: hashlib.sha256(open(os.path.join(AICI, "cod", "pariuai_r07net", f), "rb").read().replace(b"\r\n", b"\n")).hexdigest()
                         for f in ("selectie_m43_net.py", "selectie_m43.py", "net_episod.py")}, "durata_s": round(time.time() - t0, 2)}
json.dump(r, open(os.path.join(AICI, "m43net_rezultat.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
