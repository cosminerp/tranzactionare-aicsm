"""[23.12] Calculul atribuirii nu mai ține lacătul bazei (blocase scrierile până la 492 s): în timpul lui, alt fir ia lacătul și scrie;
rezultatul și rândul salvat sunt identice cu drumul vechi; aceeași stare nu se recalculează; calculul nu poate scrie."""
import os, sqlite3, sys, tempfile, threading
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lab_24 as L  # noqa: E402
from pariuai import validare_atributie as A  # noqa: E402


class Store:
    def __init__(self, cale):
        self.path = cale; self._lock = threading.RLock(); self.conn = sqlite3.connect(cale, check_same_thread=False, timeout=5)


def main():
    mem = L.construieste(); cale = os.path.join(tempfile.mkdtemp(), "m.db"); d = sqlite3.connect(cale); d.execute("PRAGMA journal_mode=WAL"); mem.backup(d); d.commit(); d.close()
    A._CACHE.clear(); vechi = A.pas(mem, L.acum_final(), 200); rand_vechi = mem.execute("SELECT zi, date_sha, versiune, reguli, n_decizii, n_pozitii, zile, rezultat FROM lab_atributie").fetchall()
    A._CACHE.clear(); st = Store(cale); orig = A.calculeaza; vaz = {"n": 0}

    def spion(con, acum, sem):
        vaz["n"] += 1
        def alt():
            vaz["liber"] = st._lock.acquire(timeout=2)
            if vaz["liber"]:
                st.conn.execute("CREATE TABLE scris_in_timpul_calculului (x)"); st.conn.commit(); st._lock.release()
        t = threading.Thread(target=alt); t.start(); t.join()
        try: con.execute("CREATE TABLE interzis (x)"); vaz["scrie"] = True
        except sqlite3.Error: vaz["scrie"] = False
        return orig(con, acum, sem)
    A.calculeaza = spion
    try:
        nou = A.pas(st, L.acum_final(), 200); assert vaz == {"n": 1, "liber": True, "scrie": False}, vaz
        assert A.pas(st, L.acum_final(), 200) is nou and vaz["n"] == 1
    finally: A.calculeaza = orig
    assert nou == vechi and st.conn.execute("SELECT zi, date_sha, versiune, reguli, n_decizii, n_pozitii, zile, rezultat FROM lab_atributie").fetchall() == rand_vechi and len(rand_vechi) == 1
    gol = os.path.join(tempfile.mkdtemp(), "g.db"); assert A.pas(Store(gol), L.acum_final(), 200)["stare"] == "fara_tabele"
    print("OK   lacătul e liber în timpul calculului; rezultat și rând identice cu drumul vechi; calculul nu poate scrie; aceeași stare = fără recalcul")


if __name__ == "__main__":
    main(); print("REZULTAT: TOATE OK")
