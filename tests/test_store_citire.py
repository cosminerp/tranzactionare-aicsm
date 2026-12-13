"""Store: citirile în afara lacătului merg pe o conexiune de citire (nu mai așteaptă scrierile lungi), firul care ține
lacătul își vede propriile scrieri neconfirmate, iar ținerile lungi ale lacătului sunt măsurate (12.12.2026)."""
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.store import Store, Lacat  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


d = tempfile.mkdtemp()
s = Store(Path(d) / "t.db")
s.execute("INSERT INTO log VALUES (1, 'info', 'a')")
ok(s.query("SELECT COUNT(*) FROM log")[0][0] == 1, "citirea vede scrierea confirmată")
ok(len(s.df("SELECT * FROM log")) == 1, "df pe conexiunea de citire")

# firul care ține lacătul și scrie fără commit își vede scrierea
with s._lock:
    s.conn.execute("INSERT INTO log VALUES (2, 'info', 'b')")
    ok(s.query("SELECT COUNT(*) FROM log")[0][0] == 2, "în tranzacția proprie: își vede scrierea neconfirmată")
    # alt fir citește fără să aștepte lacătul (vede starea confirmată)
    rez = {}

    def citeste():
        t0 = time.monotonic()
        rez["n"] = s.query("SELECT COUNT(*) FROM log")[0][0]
        rez["t"] = time.monotonic() - t0
    th = threading.Thread(target=citeste, name="AnyIO worker thread (test)")
    th.start()
    th.join(5)
    ok(not th.is_alive() and rez.get("n") == 1 and rez["t"] < 1.0, f"alt fir nu mai așteaptă lacătul: {rez}")
    # 13.12: firul buclei / firele de fundal NU folosesc conexiunea separată (așteaptă lacătul, ca înainte)
    rez2 = {}
    th2 = threading.Thread(target=lambda: rez2.update(c=s._citire(), c2=s.conexiune_citire()), name="Thread-1 (run)")
    th2.start(); th2.join(5)
    ok(rez2.get("c") is None and rez2.get("c2") is None, "firul motorului rămâne pe conexiunea principală")
    s.conn.commit()
ok(s.query("SELECT COUNT(*) FROM log")[0][0] == 2, "după commit, toți văd 2")

# scriere fără lacăt, neconfirmată: citirea merge pe conexiunea principală (vede datele ca înainte)
s.conn.execute("INSERT INTO log VALUES (3, 'info', 'c')")
ok(s.query("SELECT COUNT(*) FROM log")[0][0] == 3, "tranzacție deschisă fără lacăt: citirea rămâne pe conexiunea principală")
s.conn.commit()

# o interogare de scriere prin query() nu e trimisă pe conexiunea de citire
s.query("INSERT INTO log VALUES (4, 'info', 'd')")
s.conn.commit()
ok(s.query("SELECT COUNT(*) FROM log")[0][0] == 4, "INSERT prin query() merge pe conexiunea principală")

# măsura ținerilor lungi
L = Lacat()
L.PRAG_S = 0.05
with L:
    with L:
        time.sleep(0.08)
ok(len(L.lungi) == 1 and L.lungi[0][1] >= 0.05 and "test_store_citire" in L.lungi[0][2], f"ținerea lungă măsurată cu locul: {list(L.lungi)}")
ok(L.owner is None and not L.locked(), "lacătul eliberat complet după with imbricat")
ok(L.acquire(False) and L._is_owned(), "acquire neblocant")
L.release()
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
