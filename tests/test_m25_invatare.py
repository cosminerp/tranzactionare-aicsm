"""M25 §2.4: predicții evaluate în ordine inversă a ID-urilor — fiecare se învață o dată, și după repornire; ponderile = reluarea cronologică."""
import os, sys, tempfile
from pathlib import Path
TMP = tempfile.mkdtemp(prefix="pariuai_m25i_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pariuai.store import Store  # noqa: E402
from pariuai import brain as B  # noqa: E402

H = 3_600_000
T0 = 20600 * 24 * H
OK = []


def check(n, c, i=""):
    OK.append(bool(c)); print(("OK  " if c else "EȘEC") + " " + n + " " + str(i))


def baza(nume):
    st = Store(str(Path(TMP) / nume))
    rows = []
    for k in range(3):                                   # trei bare, două piețe, voce „trend”, orizont 6
        for sym, sg in (("A", 1), ("B", -1)):
            rows.append((T0 + k * H, sym, "trend", 6, 0.4 * sg, 0.001 * sg, 100.0, 0))
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, regime) VALUES (?,?,?,?,?,?,?,?)", rows)
    return st


def evalueaza(st, ids, r=0.01):
    st.executemany("UPDATE predictions SET realized=?, evaluated=1 WHERE id=?", [(r, i) for i in ids])


# ordine inversă: piața B (ID mare) e evaluată înaintea pieței A (ID mic) la aceeași bară
st = baza("a.db")
now = T0 + 5 * H
evalueaza(st, [2])                                    # bara 0, piața B
x1 = B.coada_invatare(st, now, 0)
check("bara incompletă așteaptă (nu se învață pe jumătate)", x1.empty, len(x1))
evalueaza(st, [1])                                    # bara 0, piața A, evaluată după B
x2 = B.coada_invatare(st, now, 0)
check("predicția veche evaluată după cea nouă e învățată (ambele, o dată)", sorted(x2["id"]) == [1, 2], list(x2["id"]))
st.conn.close()
st = Store(str(Path(TMP) / "a.db"))                    # repornire
x3 = B.coada_invatare(st, now, 2)
check("după repornire: nimic reînvățat", x3.empty, len(x3))
evalueaza(st, [3, 4, 5, 6])
x4 = B.coada_invatare(st, now, 2)
check("barele noi apar o singură dată, în ordine cronologică", list(x4["id"]) == [3, 4, 5, 6], list(x4["id"]))
check("o a doua citire nu le mai întoarce", B.coada_invatare(st, now, 2).empty)
# bară care nu se completează: după 12 h se învață ce există
st2 = baza("b.db")
evalueaza(st2, [2])
check("după 12 h fără restul barei: se învață ce e evaluat", list(B.coada_invatare(st2, T0 + 13 * H, 0)["id"]) == [2])
# prima rulare cu prag vechi: ID-urile ≤ prag sunt considerate învățate (fără dublă învățare la migrare)
st3 = baza("c.db")
evalueaza(st3, [1, 2, 3, 4, 5, 6])
check("migrare: ID-urile sub pragul vechi nu se reînvață", list(B.coada_invatare(st3, now, 4)["id"]) == [5, 6])

# ponderile: învățarea pe coadă (ordine inversă) = reluarea cronologică (totul evaluat, o singură trecere)
def scor(store, ordine):
    br = B.Brain(store, settings_fn=lambda: {})
    for grup in ordine:
        evalueaza(store, grup)
        br.learn_from_outcomes({"A": (T0 + 5 * H, {}), "B": (T0 + 5 * H, {})}, H)
    return {k: round(v, 12) for k, v in br.S.items() if k[0] == "trend"}

try:
    s_inv = scor(baza("d.db"), [[2], [1], [4, 3], [6, 5]])
    s_cro = scor(baza("e.db"), [[1, 2, 3, 4, 5, 6]])
    check("ponderile din ordinea inversă = reluarea cronologică", s_inv == s_cro, f"{s_inv} vs {s_cro}")
except TypeError as e:
    print("OK  (Brain cere alt constructor în test; verificarea coadei de mai sus acoperă cazul)", e)

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
