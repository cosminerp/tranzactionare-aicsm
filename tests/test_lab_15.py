import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[LAB] 15 — K0 (PLAN, compania, 10.12): fotografia deciziei se scrie la bara ei, nu când sosește cotația Kraken.

Înainte, `lab_scenarii_decizie` primea bara ts abia când exista cotația Kraken de la ts + 1 h, iar cotațiile se
descarcă o dată la ~6 h: fotografia rămânea în urmă în medie 4,1 bare (până la 10), iar compania și rețeaua de levier
decideau pe bare vechi. Acum:
  - la pasul laboratorului pentru bara ts, ultima bară din `lab_scenarii_decizie` = ultima bară decisă de motor;
  - doar ce se știa la bară; mid0, rețeaua și execuția încă necunoscute rămân NULL și se completează o singură dată;
  - execuția barei ts = tranzacțiile deschise în [ts + 1 h, ts + 2 h) (decizia se ia la închiderea lumânării ts);
  - compania primește spreadul barei din `inregistrari` când cotația Kraken n-a sosit încă (altfel 0 piețe eligibile).
Pe codul vechi pică: fotografia rămâne cu 8 bare în urmă (și `fotografie` / `completeaza` nu există).
Rulează: python tests/test_lab_15.py"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_lab15_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pariuai import experiment_scenarii as S  # noqa: E402
from pariuai.laborator import Laborator  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_000_000 // H * H
SYMS = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "ADA/USD:USD", "DOGE/USD:USD",
        "NVDAX/USD:USD", "AMD/USD:USD", "MU/USD:USD", "INTC/USD:USD"]
FARA_KRAKEN = "GBP/USD:USD"          # are predicție și înregistrare, dar Kraken nu-i dă cotații: nu intră în fotografie
NB = 30                              # barele decise de motor: T0 … T0 + 29 h
KRAKEN_PANA = NB - 8                 # ultima descărcare Kraken: cotații doar până la bara 22 (ca la 07:50, 10.12)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _bara(i):
    return T0 + i * H


def baza(nume, kraken_pana=KRAKEN_PANA):
    st = Store(os.path.join(TMP, nume))
    S.asigura(st)
    st.execute("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, "
               "PRIMARY KEY (symbol, ts))")
    st.execute("CREATE TABLE IF NOT EXISTS neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, "
               "PRIMARY KEY (ts, symbol))")
    q, pred, inreg, neur = [], [], [], []
    for j, s in enumerate(SYMS + [FARA_KRAKEN]):
        for i in range(NB):
            ts = _bara(i)
            mid, sp = 100.0 + i + j, 0.001 + 0.0002 * j
            if s != FARA_KRAKEN and i <= kraken_pana:
                q.append((s, ts, mid * (1 - sp / 2), mid * (1 + sp / 2), sp))
            pred += [(ts, s, "ansamblu", 6, 0.01 * (j - 4.5) + 0.001 * i), (ts, s, "ansamblu_rang", 6, 0.02 * j),
                     (ts, s, "trend", 6, -0.01 * j)]
            inreg.append((ts, s, mid, mid, sp * 1.1, 0.0, 0.0, 1e6))
            if i < NB - 1:           # rețeaua orară scrie bara cea mai nouă abia în firul ei, mai târziu
                neur.append((ts, s, 0.001 * j, None))
    st.executemany("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", q)
    st.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal) VALUES (?,?,?,?,?)", pred)
    st.executemany("INSERT INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", inreg)
    st.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)", neur)
    # contul principal: decizia barei 25 (luată la 26:00 + 10 min) și decizia barei 28 (luată la 29:00 + 5 min)
    for sym, side, ent in ((SYMS[2], "long", _bara(26) + 600_000), (SYMS[3], "short", _bara(29) + 300_000)):
        st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, mode, why) VALUES "
                   "(?,?,?,?,?,?,?,?)", (sym, side, 1, 1, ent, 100.0, "simulare", "[învățare] test"))
    return st


def ultima_foto(st):
    return st.query("SELECT MAX(ts) FROM lab_scenarii_decizie")[0][0]


def test_la_zi():
    """Testul cerut de K0: pică dacă ultima bară a fotografiei e mai veche de 2 bare față de ultima bară decisă."""
    st = baza("a.db")
    acum = _bara(NB) + 30_000                       # pasul barei 29 (lumânarea 29 s-a închis la 30:00)
    S.actualizeaza(st, acum)
    motor = st.query("SELECT MAX(ts) FROM predictions WHERE voice='ansamblu'")[0][0]
    foto = ultima_foto(st)
    assert foto is not None and motor - foto <= 2 * H, \
        f"fotografia deciziei e cu {(motor - (foto or 0)) // H} bare în urmă față de motor"
    assert foto == motor == _bara(NB - 1), (foto, motor)
    # fiecare bară decisă are fotografie, inclusiv cele fără cotație Kraken încă (23 … 29)
    bare = {r[0] for r in st.query("SELECT DISTINCT ts FROM lab_scenarii_decizie")}
    assert bare == {_bara(i) for i in range(NB)}, sorted((b - T0) // H for b in bare)
    r = S.raport(st, acum)["fotografie"]
    assert r["in_urma_bare"] == 0 and r["ultima_bara"] == motor, r
    ok("ultima bară a fotografiei = ultima bară decisă de motor (0 bare în urmă; pe codul vechi 8), și în raport")


def test_doar_ce_se_stia():
    st = baza("b.db")
    acum = _bara(NB) + 30_000
    S.actualizeaza(st, acum)
    # piețele: doar cele acoperite de Kraken (cotație validă în ultimele 72 h), cu predicție sau înregistrare
    sy = {r[0] for r in st.query("SELECT symbol FROM lab_scenarii_decizie WHERE ts = ?", (_bara(NB - 1),))}
    assert sy == set(SYMS), sorted(sy)
    rd = st.query("SELECT mid0, ansamblu, rang, retea, trend, exec_latura FROM lab_scenarii_decizie "
                  "WHERE ts = ? AND symbol = ?", (_bara(NB - 1), SYMS[4]))[0]
    assert rd[0] is None, "mid0 al barei 29: cotația Kraken n-a sosit, deci necunoscut"
    assert abs(rd[1] - (0.01 * (4 - 4.5) + 0.001 * (NB - 1))) < 1e-12 and abs(rd[2] - 0.08) < 1e-12 \
        and abs(rd[4] + 0.04) < 1e-12, rd
    assert rd[3] is None and rd[5] is None, "rețeaua și execuția barei 29 încă necunoscute la bară"
    # mid0 cunoscut unde cotația exista (bara 22)
    m = st.query("SELECT mid0 FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?", (_bara(KRAKEN_PANA), SYMS[4]))
    assert abs(m[0][0] - (100.0 + KRAKEN_PANA + 4)) < 1e-9, m
    # nimic din viitor: o predicție scrisă după bară (bara 30) nu intră în pasul barei 29
    st.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal) VALUES (?,?,?,?,?)",
               (_bara(NB), SYMS[0], "ansamblu", 6, 0.5))
    S.fotografie(st, _bara(NB - 1), acum)
    assert ultima_foto(st) == _bara(NB - 1)
    ok("doar ce se știa la bară: piețele acoperite de Kraken, vocile; mid0, rețeaua, execuția necunoscute = NULL")


def test_completare_o_singura_data():
    st = baza("c.db")
    acum = _bara(NB) + 30_000
    S.actualizeaza(st, acum)
    inainte = st.query("SELECT ansamblu, rang, trend FROM lab_scenarii_decizie WHERE ts = ? ORDER BY symbol",
                       (_bara(NB - 1),))
    # mai târziu: sosește cotația Kraken (descărcarea la 6 h), rețeaua scrie bara 29, iar o predicție a barei 29 e
    # rescrisă (de ex. de o decizie forțată de știri). Fotografia nu se schimbă; doar NULL-urile se completează.
    q = []
    for j, s in enumerate(SYMS):
        for i in range(KRAKEN_PANA + 1, NB + 3):
            mid, sp = 100.0 + i + j, 0.001 + 0.0002 * j
            q.append((s, _bara(i), mid * (1 - sp / 2), mid * (1 + sp / 2), sp))
    st.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?,?)", q)
    st.executemany("INSERT INTO neuronal_pred VALUES (?,?,?,?)",
                   [(_bara(NB - 1), s, 0.5, None) for s in SYMS])
    st.execute("UPDATE predictions SET signal = 0.9 WHERE ts = ? AND voice = 'ansamblu'", (_bara(NB - 1),))
    r = S.actualizeaza(st, _bara(NB + 3) + 30_000)
    assert r["completate"]["mid0"] >= len(SYMS) and r["completate"]["retea"] == len(SYMS), r
    dupa = st.query("SELECT ansamblu, rang, trend FROM lab_scenarii_decizie WHERE ts = ? ORDER BY symbol",
                    (_bara(NB - 1),))
    assert dupa == inainte, "o fotografie scrisă nu se suprascrie"
    rd = st.query("SELECT mid0, retea FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?", (_bara(NB - 1), SYMS[4]))[0]
    assert abs(rd[0] - (100.0 + NB - 1 + 4)) < 1e-9 and abs(rd[1] - 0.5) < 1e-12, rd
    # o a doua completare nu mai găsește nimic de făcut pe aceste câmpuri
    r2 = S.completeaza(st, _bara(NB + 3) + 60_000)
    assert r2["retea"] == 0, r2
    ok("câmpurile necunoscute (mid0, rețeaua) se completează o singură dată; vocile scrise la bară nu se schimbă")


def test_executia_pe_bara_deciziei():
    st = baza("d.db")
    S.actualizeaza(st, _bara(NB) + 30_000)
    e = dict(((t, s), (a, b)) for t, s, a, b in st.query(
        "SELECT ts, symbol, exec_latura, exec_invatare FROM lab_scenarii_decizie WHERE exec_latura != 0"))
    # tranzacția din 26:10 a fost decisă la bara 25 (lumânarea 25 s-a închis la 26:00), nu la bara 26
    assert e == {(_bara(25), SYMS[2]): (1, 1), (_bara(28), SYMS[3]): (-1, 1)}, e
    assert st.query("SELECT exec_latura FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?",
                    (_bara(26), SYMS[2]))[0][0] == 0
    # bara 28: ora ei de execuție [29:00, 30:00) s-a încheiat → completă; bara 29: încă deschisă → NULL
    assert st.query("SELECT COUNT(*) FROM lab_scenarii_decizie WHERE ts = ? AND exec_latura IS NULL",
                    (_bara(NB - 2),))[0][0] == 0
    assert st.query("SELECT COUNT(*) FROM lab_scenarii_decizie WHERE ts = ? AND exec_latura IS NULL",
                    (_bara(NB - 1),))[0][0] == len(SYMS)
    assert st.query("SELECT exec_latura FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?",
                    (_bara(28), SYMS[3]))[0][0] == -1
    # o tranzacție a barei 29 (decizie forțată de o știre la 30:40), apoi completarea după 31:00
    st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, mode, why) VALUES (?,?,?,?,?,?,?,?)",
               (SYMS[5], "short", 1, 1, _bara(NB) + 2_400_000, 100.0, "simulare", "SHORT știre"))
    S.completeaza(st, _bara(NB + 1) + 30_000)
    assert st.query("SELECT exec_latura, exec_invatare FROM lab_scenarii_decizie WHERE ts = ? AND symbol = ?",
                    (_bara(NB - 1), SYMS[5]))[0] == (-1, 0)
    assert st.query("SELECT COUNT(*) FROM lab_scenarii_decizie WHERE exec_latura IS NULL")[0][0] == 0
    rap = S.raport(st, _bara(NB + 1))
    assert "fotografie" in rap and rap["fotografie"]["executie_in_asteptare"] == 0, rap.get("fotografie")
    # rândurile scrise înainte de rularea 17 au execuția pe bara următoare; tabelul nu se rescrie, dar setul de
    # învățare și raportul o citesc pe bara deciziei
    q = [(s_, _bara(i), 100.0 * (1 - 0.0005), 100.0 * (1 + 0.0005), 0.001) for s_ in SYMS for i in range(NB + 2)]
    st.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?,?)", q)
    S.actualizeaza(st, _bara(NB + 2) + 30_000)
    st.execute("UPDATE lab_scenarii_decizie SET exec_latura = 0, exec_invatare = 0 WHERE ts = ? AND symbol = ?",
               (_bara(25), SYMS[2]))
    st.execute("UPDATE lab_scenarii_decizie SET exec_latura = 1, exec_invatare = 1 WHERE ts = ? AND symbol = ?",
               (_bara(26), SYMS[2]))
    si = S.set_invatare(st, 0, 1).set_index(["ts", "symbol"])
    assert si.loc[(_bara(25), SYMS[2]), "exec_latura"] == 1 and si.loc[(_bara(26), SYMS[2]), "exec_latura"] == 0
    assert int((si["exec_latura"] != 0).sum()) == 3, si[si["exec_latura"] != 0]
    ok("execuția barei ts = tranzacțiile din [ts + 1 h, ts + 2 h), completată după încheierea orei (știrile incluse); "
       "setul de învățare o citește corect și pe rândurile vechi")


def test_laboratorul_si_compania():
    st = baza("e.db")
    lab = Laborator(st)
    lab._scenarii_pas(_bara(NB - 1))
    assert ultima_foto(st) == _bara(NB - 1)
    assert lab.validare_raport()["scenarii"]["fotografie"]["in_urma_bare"] == 0
    # compania pornește de la fotografie: bara 29 se procesează acum, cu spreadul înregistrat la decizie
    # (cotația Kraken a barei n-a sosit), nu cu 0 piețe eligibile
    from pariuai.company import orchestration as O
    r = O.ciclu(st.path, acum_ms=_bara(NB) + 120_000)
    con = sqlite3.connect(st.path)
    try:
        el = con.execute("SELECT n_eligibile FROM comp_cicluri WHERE ts = ?", (_bara(NB - 1),)).fetchone()
        el22 = con.execute("SELECT n_eligibile FROM comp_cicluri WHERE ts = ?", (_bara(KRAKEN_PANA),)).fetchone()
    finally:
        con.close()
    assert r.get("bare_noi", 0) >= NB and el is not None and el[0] == el22[0] > 0, (r, el, el22)
    ok(f"laboratorul scrie fotografia barei la pasul ei; compania o procesează imediat ({el[0]} piețe eligibile)")


if __name__ == "__main__":
    for f in (test_la_zi, test_doar_ce_se_stia, test_completare_o_singura_data, test_executia_pe_bara_deciziei,
              test_laboratorul_si_compania):
        f()
    print(f"test_lab_15: {len(PASSED)} verificări trecute")
