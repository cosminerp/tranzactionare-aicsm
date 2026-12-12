"""[M15 §5.1] Eticheta de profit vine din netul COMPLET al registrului. Cazul din audit: LONG 10 unități, referință 100,
spread 0,02%, stop și referință de ieșire 100,15, fără finanțare: brut +0,699400, comision de intrare −0,500200, de ieșire
−0,500550, close întoarce +0,20, netul complet −0,301350 → „Stop atins”, eticheta „pierdere”, exact o investigație."""
import os
import shutil
import sys
import tempfile
from decimal import Decimal
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m15e_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_ai_17 import _engine  # noqa: E402
from pariuai.net_complet import net_tranzactie  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


try:
    eng, ex = _engine()
    eng.s = dict(eng.s, profil_m15=True)
    b = eng.broker
    for s in list(b.positions):
        b.close(s, b.positions[s]["entry"], "pregătire")
    sym = "TST/USD:USD"
    eng._mid_cotatie = lambda *a, **k: None   # execuția pornește de la referință (fără mijloc de cotație)
    b._mijloc = lambda *a, **k: None
    assert b.open(sym, 1, 10, 100.0, 100.15, 1, "test", 1.0, spread=0.0002)
    p = b.positions[sym]
    ok(abs(p["entry"] - 100.04) < 1e-9, f"intrarea executată 100,04 (ask + alunecare): {p['entry']}")
    ok(not b.open(sym, 1, 99, 100.0, 90.0, 1, "a doua", 1.0), "o a doua deschidere pe același simbol nu suprascrie poziția")
    ok(b.positions[sym]["size"] == 10, "poziția existentă a rămas neschimbată")
    est = b.estimeaza_net_inchidere(sym, 100.15, 0.0002)
    ok(abs(est - (-0.30135)) < 1e-6, f"netul estimat înainte de închidere: {est:.6f}")
    mesaje = []
    eng.say = lambda m, *a, **k: mesaje.append(m)
    eng._spread = lambda s: 0.0002
    net = eng._stop_atins(sym, p, 100.15)
    tid = eng.store.query("SELECT MAX(id) FROM trades")[0][0]
    pnl_tabel, motiv = eng.store.query("SELECT pnl, reason FROM trades WHERE id = ?", (tid,))[0]
    ok(abs(pnl_tabel - 0.20) < 0.005, f"close întoarce +0,20 (brut − comisionul de ieșire): {pnl_tabel}")
    with eng.store._lock:
        nt = net_tranzactie(eng.store.conn, tid)
    ok(nt["net"] == Decimal("0.699400") + Decimal("-0.500200") + Decimal("-0.500550") or abs(float(nt["net"]) + 0.30135) < 1e-6,
       f"netul complet din registru −0,301350: {nt['net']}")
    ok(nt["stare"] == "complet" and nt["eticheta"] == "pierdere", "eticheta pentru antrenare: pierdere")
    ok(motiv == "stop-loss" and not any("Profit securizat" in m for m in mesaje) and any("Stop atins" in m and "-0.30" in m for m in mesaje),
       f"mesajul și motivul nu mai spun „profit”: {motiv} / {mesaje[-1]}")
    from pariuai.company import reanaliza
    with eng.store._lock:
        r1 = reanaliza.pas(eng.store.conn)
        r2 = reanaliza.pas(eng.store.conn)
        c = eng.store.conn.execute("SELECT clasa, stare_contabila FROM rean_cazuri WHERE trade_id = ? AND activ = 1", (tid,)).fetchall()
    ok(len(c) == 1 and c[0][0] == "pierdere", f"exact o investigație de pierdere pentru această tranzacție: {c}")
    ok(r2["noi"] == 0, "a doua trecere nu dublează cazul")
    # rând lipsă -> în reconciliere, fără etichetă pentru antrenare
    with eng.store._lock:
        nt2 = net_tranzactie(eng.store.conn, 999999)
    ok(nt2["stare"] == "in_reconciliere" and nt2["eticheta"] is None, "fără rândurile obligatorii: în reconciliere")
    # [§5.2.6] lecția validată schimbă efectiv decizia motorului; [§5.3] stopul „zero pierdere” e pragul de echilibru NET
    with eng.store._lock:
        reanaliza.migreaza(eng.store.conn)
        eng.store.conn.execute("INSERT OR REPLACE INTO rean_parametri VALUES (?,?,?,?)",
                               ("protectie_castig", '{"activare_R": 0.5, "retragere": 0.4}', "protectie_castig:p05_40", 0))
        eng.store.conn.commit()
    eng._rean_param_t = 0
    s2 = "TS2/USD:USD"
    assert b.open(s2, 1, 10, 100.0, 98.0, 1, "test protecție", 20.0, spread=0.0002)
    for px in (101.0, 102.5, 103.0):
        eng._trail(s2, b.positions[s2], px)
    ok(s2 in b.positions and b.positions[s2]["stop"] > b.positions[s2]["entry"] * 1.0013,
       f"după 1R, stopul urcă peste pragul de echilibru net, nu la intrare: stop {b.positions[s2]['stop']:.4f}, intrare {b.positions[s2]['entry']:.4f}")
    eng._trail(s2, b.positions[s2], 101.3)
    tid2 = eng.store.query("SELECT MAX(id) FROM trades")[0][0]
    ok(s2 not in b.positions and "protecția câștigului" in eng.store.query("SELECT reason FROM trades WHERE id = ?", (tid2,))[0][0],
       "retragerea de 40% din netul maxim închide poziția (lecția aplicată)")
    with eng.store._lock:
        lf = eng.store.conn.execute("SELECT remediu_id, schimbare FROM rean_lectii_folosite WHERE trade_id = ?", (tid2,)).fetchall()
    ok(len(lf) == 1 and lf[0][0] == "protectie_castig:p05_40", f"decizia schimbată e înregistrată pentru măsurare: {lf}")
    eng.s = dict(eng.s, mod="real")
    ok(not eng._profil_m15(), "în modul real profilul nou e oprit complet")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
