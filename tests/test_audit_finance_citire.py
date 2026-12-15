"""Audit 15.12 §3B: căile de citire ale registrului (registru, verifica, situatie) nu emit DDL/DML/commit și merg pe
conexiuni mode=ro; schema lipsă → „date indisponibile” cu motivul, fără excepție și fără crearea tabelelor."""
import os, sqlite3, sys, tempfile
from contextlib import closing
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
td = tempfile.mkdtemp()
os.environ.setdefault("PARIUAI_DATA", os.path.join(td, "date"))
from pariuai.company import finance

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

SCRIERI = ("CREATE", "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "COMMIT", "BEGIN", "REPLACE")
path = Path(td) / "reg.db"
with closing(sqlite3.connect(path)) as w:
    finance.asigura(w); w.commit()
with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as r:
    tr = []
    r.set_trace_callback(tr.append)
    for f in (finance.registru, finance.verifica):
        try:
            f(r); v(True, f"{f.__name__} pe mode=ro")
        except Exception as e:
            v(False, f"{f.__name__} pe mode=ro: {e}")
    scr = [s for s in tr if s.strip().upper().startswith(SCRIERI)]
    v(not scr, f"nicio scriere pe calea de citire ({len(scr)} găsite)")
# schemă lipsă
gol = Path(td) / "gol.db"
sqlite3.connect(gol).close()
with closing(sqlite3.connect(gol.as_uri() + "?mode=ro", uri=True)) as r:
    df = finance.registru(r)
    v(len(df) == 0 and "indisponibil" in df.attrs and "suma_usd" in df.columns, "schemă lipsă → registru gol cu motiv")
    x = finance.verifica(r)
    v(x.get("ok") is None and "indisponibil" in x, "verifica: date indisponibile, nu excepție")
with closing(sqlite3.connect(gol)) as c:
    v(not c.execute("SELECT name FROM sqlite_master").fetchall(), "baza citită a rămas neschimbată")
print("REZULTAT: TOATE OK" if ok else "REZULTAT: EȘUAT"); sys.exit(0 if ok else 1)
