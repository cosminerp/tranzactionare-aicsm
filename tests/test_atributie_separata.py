"""P4 în proces separat: rezultat identic bit cu bit cu drumul vechi, același rând salvat, firul care planifică nu așteaptă, copilul nu scrie,
aceeași stare nu se recalculează, o eroare păstrează raportul anterior."""
import os, pickle, sqlite3, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lab_24 as L  # noqa: E402
from pariuai import atributie_separata as S, laborator, validare_atributie as A  # noqa: E402
SQL = "SELECT * FROM lab_atributie"


class Store:
    def __init__(self, cale):
        self.path = cale; self._lock = threading.RLock(); self.conn = sqlite3.connect(cale, check_same_thread=False, timeout=5); self.jurnal = []

    def log(self, m, n="info"): self.jurnal.append(m)


def baza(mem):
    cale = os.path.join(tempfile.mkdtemp(), "m.db"); d = sqlite3.connect(cale); d.execute("PRAGMA journal_mode=WAL"); mem.backup(d); d.commit(); d.close(); return Store(cale)


def main():
    mem = L.construieste(); acum = L.acum_final(); v, n = baza(mem), baza(mem)
    A._CACHE.clear(); vechi = A.pas(v, acum); A._CACHE.clear(); nou = A.pas_separat(n, acum)
    assert pickle.dumps(nou) == pickle.dumps(pickle.loads(pickle.dumps(vechi))) and repr(nou) == repr(vechi) and nou.get("n_pozitii", 0) > 0
    assert n.conn.execute(SQL).fetchall() == v.conn.execute(SQL).fetchall() and len(v.conn.execute(SQL).fetchall()) == 1
    t = time.time(); assert A.pas_separat(n, acum) is nou                    # aceeași stare: fără recalcul
    lab = laborator.Laborator.__new__(laborator.Laborator); lab.store, lab._erori, lab._p4 = n, set(), {}
    lab._paza_validari = threading.Lock(); lab._p4_cerut, lab._p4_activ = None, False; A._CACHE.clear()
    poarta = threading.Event(); lab._atributia = lambda: (poarta.wait(60), laborator.Laborator._atributia(lab))      # [27.12.2026] calculul pornește numai după ce au venit amândouă barele. Pe un calculator încărcat, firul o lua uneori pe prima singură, iar proba respingea o actualizare bună
    t = time.time(); lab._planifica_atributia(acum - 2 * laborator.H); lab._planifica_atributia(acum - laborator.H); durata = time.time() - t; poarta.set()
    assert durata < .2, durata
    for _ in range(1200):
        if not lab._p4_activ: break
        time.sleep(.05)
    assert not lab._p4_activ and not lab._erori and repr(lab._p4) == repr(vechi), (lab._erori, n.jurnal)
    orig = S.calculeaza; S.calculeaza = lambda *a: (_ for _ in ()).throw(RuntimeError("proba"))
    try:
        lab._planifica_atributia(acum)
        for _ in range(100):
            if not lab._p4_activ: break
            time.sleep(.02)
    finally: S.calculeaza = orig
    assert repr(lab._p4) == repr(vechi) and lab._erori == {"_p4"} and not lab._p4_activ
    gol = Store(os.path.join(tempfile.mkdtemp(), "g.db")); A._CACHE.clear(); assert A.pas_separat(gol, acum)["stare"] == "fara_tabele"
    print("OK   rezultat și rând identice; planificarea nu așteaptă; aceeași stare fără recalcul; eroarea păstrează raportul")


if __name__ == "__main__":
    main(); print("REZULTAT: TOATE OK")
