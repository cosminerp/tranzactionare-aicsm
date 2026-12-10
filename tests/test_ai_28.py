import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[AI] 28 — K1: specialistul generația 2 al companiei (Chief Quant), în umbră, concurând cu specialist-ridge-v1.

Verifică: (1) cu un avantaj real și cunoscut la decizie (funding foarte negativ: LONG-ul încasează), candidatul învață singur
pragul și intră doar acolo, pe plus; (2) fără avantaj, „nu intra” e răspunsul: stă în cash (0); (3) fără viitor: rezultatele și ratele de funding de după decizie nu schimbă nimic din ce s-a scris la bară;
(4) o eroare a candidatului nu oprește v1; (5) raportul compară bară cu bară cu v1, generația existentă și aleatorul."""
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai.company import orchestration as orc  # noqa: E402

try:
    from pariuai.company.desks import SpecialistV2, prag_invatat, ORIZONTURI_V2  # noqa: E402,F401
except ImportError:
    SpecialistV2 = None

H = 3_600_000
CRYPTO = ["BTC", "ETH", "SOL", "XRP", "BNB", "DOGE", "ADA", "TRX", "LTC", "BCH"]   # C01
ACT = ["NVDAX", "AMD", "MU", "INTC"]                                               # E01
COST = 16.0


def _db(T=90, avantaj=True, seed=3, altereaza_dupa=None):
    """Bare orare sintetice. Mișcarea e zgomot (vocile nu prezic nimic). Cu `avantaj`, SOL și DOGE au funding −0,30%/h:
    LONG-ul încasează ~180 pb în 6 h, cunoscut la decizie din rata de dinaintea barei. `altereaza_dupa` = T*: toate
    rezultatele încă necunoscute la T* (ts + h > T*) și ratele de la T* încolo sunt înlocuite cu altele."""
    d = Path(tempfile.mkdtemp()); db = d / "m.db"
    con = sqlite3.connect(db)
    con.executescript("""
    CREATE TABLE lab_scenarii (ts INTEGER, symbol TEXT, h INTEGER, sp0 REAL, sp1 REAL, fund_pb REAL, brut_pb REAL, net_long_pb REAL,
      net_short_pb REAL, PRIMARY KEY (ts, symbol, h));
    CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, ansamblu REAL, rang REAL, retea REAL, trend REAL, revenire REAL,
      relatii REAL, stiri REAL, maestri REAL, ml REAL, istoric REAL, exec_latura INTEGER, exec_invatare INTEGER, PRIMARY KEY (ts, symbol));
    CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
    CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT);
    """)
    rng = np.random.default_rng(seed)
    alt = np.random.default_rng(seed + 100)
    t0 = 1_790_000_000_000 // H * H
    sp = 0.0004
    for i in range(-12, T):
        ts = t0 + i * H
        for b in CRYPTO + ACT:
            sym = f"{b}/USD:USD"
            rata = -0.003 if (avantaj and b in ("SOL", "DOGE")) else float(rng.normal(0, 0.00002))
            if altereaza_dupa is not None and ts >= altereaza_dupa:
                rata = float(alt.normal(0, 0.004))
            con.execute("INSERT INTO funding VALUES (?,?,?)", (sym, ts, rata))
            if i < 0:
                continue
            v = rng.normal(0, 0.15, 10)
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ts, sym, 100.0, *map(float, v), 0, 0))
            con.execute("INSERT INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts, 100 * (1 - sp / 2), 100 * (1 + sp / 2), sp))
            for h in (1, 6, 24):
                brut = float(rng.normal(0, 40 * np.sqrt(h)))
                f = (-0.003 if (avantaj and b in ("SOL", "DOGE")) else 0.0) * h * 1e4
                if altereaza_dupa is not None and ts + h * H > altereaza_dupa:
                    brut, f = float(alt.normal(0, 500)), float(alt.normal(0, 300))
                c = COST + sp * 1e4
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)",
                            (ts, sym, h, sp, sp, f, brut, brut - c - f, -brut - c + f))
    con.commit(); con.close()
    return db, t0, T


def _cicluri(db, model):
    con = sqlite3.connect(db)
    r = con.execute("SELECT ts, prag_pb, brut_cro, net_pb, evaluat_la FROM comp_candidati_cicluri WHERE model = ? ORDER BY ts",
                    (model,)).fetchall()
    con.close()
    return r


def main():
    assert SpecialistV2 is not None, "lipsește K1: specialistul generația 2 (company/desks.SpecialistV2) nu există"

    # 1. avantaj real, cunoscut la decizie: pragul se învață singur, intrările sunt LONG pe SOL/DOGE și ies pe plus
    db, t0, T = _db(avantaj=True)
    acum = t0 + (T + 30) * H
    r = orc.ciclu(db, acum_ms=acum)
    assert "candidat_v2" in r and r["candidat_v2"].get("bare_noi", 0) == 3 * T, r
    c6 = _cicluri(db, "specialist-v2-h6")
    assert len(c6) == T
    cu_prag = [x for x in c6 if x[1] is not None]
    assert cu_prag and cu_prag[0][0] - t0 >= 12 * H, "pragul se învață doar după ce ideile proprii s-au maturizat"
    con = sqlite3.connect(db)
    poz = con.execute("SELECT symbol, sens, COUNT(*) FROM comp_candidati_portofoliu WHERE model = 'specialist-v2-h6' AND w_cro > 0 "
                      "GROUP BY symbol, sens").fetchall()
    simboluri = {(s.split("/")[0], sens) for s, sens, _ in poz}
    assert simboluri and simboluri <= {("SOL", 1), ("DOGE", 1)}, simboluri
    net = [x[3] for x in c6 if x[4] is not None and x[2] > 0]
    assert len(net) >= 20 and np.mean(net) > 0, (len(net), np.mean(net) if net else None)
    comp = con.execute("SELECT funding_pb, cost_pb FROM comp_candidati WHERE model='specialist-v2-h6' AND symbol LIKE 'SOL%' AND sens=1 "
                       "AND ts > ? LIMIT 1", (t0 + 20 * H,)).fetchone()
    assert comp[0] > 100 and 16 <= comp[1] < 25, comp
    con.close()
    rap = orc.raport_v2(db)["specialist-v2-h6"]
    assert rap["bare_cu_pozitii"] >= 20 and rap["net_pb_pe_bara"] > 0 and rap["dif_v1_t"] is not None, rap
    print(f"OK avantaj cunoscut (funding −0,30%/h): pragul învățat de la bara {(cu_prag[0][0] - t0) // H}, intrări doar LONG "
          f"{sorted(s for s, _ in simboluri)}, net {rap['net_pb_pe_bara']:+.1f} pb/bară pe {rap['bare_cu_pozitii']} bare "
          f"(v1 {rap['net_v1_pb_pe_bara']:+.1f}); fundingul așteptat {comp[0]:+.0f} pb")

    # 2. fără avantaj: „nu intra” — cash pe toate orizonturile, iar v1 plătește costul
    db0, t00, T0 = _db(avantaj=False, seed=5)
    orc.ciclu(db0, acum_ms=t00 + (T0 + 30) * H)
    rap0 = orc.raport_v2(db0)
    for h in ORIZONTURI_V2:
        cc = _cicluri(db0, f"specialist-v2-h{h}")
        assert len(cc) == T0 and all(x[2] == 0 for x in cc), f"h{h}: a intrat fără avantaj"
    r6 = rap0["specialist-v2-h6"]
    assert r6["net_pb_pe_bara"] == 0.0 and r6["bare_cu_pozitii"] == 0 and r6["idei_evaluate"] > 0, r6
    print(f"OK fără avantaj: candidatul stă în cash pe 1/6/24 h (0 pb/bară, {r6['idei_evaluate']} idei urmărite, "
          f"net {r6['net_idei_pb']:+.1f} pb); v1 pe aceleași bare {r6['net_v1_pb_pe_bara']:+.1f} pb/bară")

    # 3. fără viitor: rezultatele necunoscute la T* și fundingul de la T* încolo, schimbate -> aceleași idei la T*
    Ts = t0 + 50 * H
    dbA, _, _ = _db(avantaj=True)
    dbB, _, _ = _db(avantaj=True, altereaza_dupa=Ts)
    for x in (dbA, dbB):
        orc.ciclu(x, acum_ms=Ts)
    q = ("SELECT model, desk, symbol, sens, ROUND(mu_pb, 9), experiment FROM comp_candidati WHERE ts = ? ORDER BY model, desk, symbol, sens")
    a = sqlite3.connect(dbA).execute(q, (Ts,)).fetchall()
    b = sqlite3.connect(dbB).execute(q, (Ts,)).fetchall()
    assert len(a) > 0 and a == b, "ideile de la T* depind de informație de după T*"
    pa = sqlite3.connect(dbA).execute("SELECT model, prag_pb FROM comp_candidati_cicluri WHERE ts = ? ORDER BY model", (Ts,)).fetchall()
    pb = sqlite3.connect(dbB).execute("SELECT model, prag_pb FROM comp_candidati_cicluri WHERE ts = ? ORDER BY model", (Ts,)).fetchall()
    assert pa == pb, (pa, pb)
    print(f"OK fără viitor: {len(a)} idei și pragurile identice la T*, cu rezultatele și fundingul de după T* schimbate")

    # 4. o eroare a candidatului nu oprește v1
    dbE, t0E, TE = _db(T=30)
    vechi = orc.ciclu_v2
    try:
        def _rau(*a, **k):
            raise RuntimeError("test")
        orc.ciclu_v2 = _rau
        rE = orc.ciclu(dbE, acum_ms=t0E + (TE + 8) * H)
    finally:
        orc.ciclu_v2 = vechi
    assert rE["bare_noi"] == TE and "eroare" in rE["candidat_v2"], rE
    print("OK izolare: o eroare a candidatului se notează, v1 merge mai departe")


if __name__ == "__main__":
    main()
    print("TOATE TESTELE [AI] 28 AU TRECUT")
