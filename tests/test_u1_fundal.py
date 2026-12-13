"""Examenul U1 („Cine urmează?”) în fir propriu: bara nu așteaptă calculul lung (12.12: bucla ținută ore întregi)."""
import sys, tempfile, time, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import validare_urmeaza as vu
from pariuai.store import Store

ok = True
def verif(c, m):
    global ok
    print(("ok: " if c else "PICAT: ") + m); ok = ok and bool(c)

d = Path(tempfile.mkdtemp()) / "t.db"
st = Store(d)
for t in ("uf_prognoze", "uf_rezultate", "uf_evenimente", "uf_baze", "uf_versiuni", "uf_relatii"):
    st.conn.execute(f"CREATE TABLE IF NOT EXISTS {t} (x INTEGER, scris_la INTEGER)")
st.conn.commit()

poarta = threading.Event()
apeluri = []
def calc_lent(con, acum, creat=None):
    apeluri.append(con)
    poarta.wait(10)
    con.execute("SELECT COUNT(*) FROM candles").fetchone()   # citește pe conexiunea proprie
    return {"versiune": vu.VERSIUNE, "verdict": "test", "date_sha": "abc", "acum": acum}
vechi = vu.calculeaza
vu.calculeaza = calc_lent
vu._CACHE.clear()
try:
    t0 = time.time()
    r = vu.pas_fundal(st, 1000)
    verif(time.time() - t0 < 1.0 and r.get("stare") == "in_calcul", "întoarce imediat, calculul rulează în fundal")
    for _ in range(100):
        if apeluri:
            break
        time.sleep(0.05)
    r2 = vu.pas_fundal(st, 1001)
    verif(len(apeluri) == 1 and r2.get("stare") == "in_calcul", "un singur calcul deodată")
    st.log("scriere în timpul calculului")          # baza nu e ținută ocupată
    verif(st.query("SELECT COUNT(*) FROM log")[0][0] >= 1, "baza rămâne liberă pentru scrieri în timpul calculului")
    verif(apeluri and apeluri[0] is not st.conn, "calculul folosește o conexiune proprie, nu cea principală")
    poarta.set()
    vu._FUNDAL["fir"].join(10)
    verif(vu._FUNDAL["eroare"] is None and (vu._FUNDAL["rez"] or {}).get("verdict") == "test", "rezultatul terminat e păstrat")
    rr = st.query("SELECT rezultat FROM acad_experimente WHERE id = ?", (vu.ID,))
    verif(rr and rr[0][0] and '"test"' in rr[0][0], "rezultatul e scris în acad_experimente (sub lacăt, scurt)")
    verif(vu.pas_fundal(st, 1002).get("verdict") == "test", "bara următoare primește imediat ultimul rezultat")
    vu._FUNDAL["fir"].join(10)
    verif(len(apeluri) == 1, "fără rezultate noi: nu se recalculează (aceeași cheie)")
finally:
    vu.calculeaza = vechi
print("REZULTAT:", "TOATE OK" if ok else "EȘEC")
sys.exit(0 if ok else 1)
