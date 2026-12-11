import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] U5 (mandatul 05): calendarul de sesiune al acțiunilor tokenizate și încadrarea tokenurilor pre-IPO.

1. Calendarul pe date cunoscute: ora de vară a SUA (a doua duminică din martie / prima din noiembrie), bara deschiderii
   (13:00 UTC vara, 14:00 UTC iarna), sesiunea extinsă 4:00–20:00 ET, Ziua Recunoștinței (închis), ziua de după
   (închidere la 13:00 ET), weekendul.
2. SPCXX / OPENAIX (tokenuri pre-IPO) nu mai sunt în birourile crypto C01–C04, deci nici în universul-pilot al
   „Cine urmează?” (`urmeaza.Piata` pe o bază sintetică). Pe codul vechi: SPCXX → C04.
3. Verificarea pe date sintetice cu adevăr cunoscut: volumul care urmează calendarul → „verificat”; volum uniform → nu
   trece criteriul 1; un calendar fără ora de vară → nu trece criteriul deschiderii; lumânările din viitor nu contează.
4. Fotografia `sesiune_calendar`: o singură cheie în `uf_puls`, recalculată cel mult o dată la 6 ore, citită de
   `urmeaza.sumar`; intrarea reală `coordinator.pas` o scrie fără `eroare_sesiune`.
Pe codul vechi modulul `pariuai.sesiune` nu există."""
import datetime as dt
import json
import os
import shutil
import sqlite3
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000


def _ms(y, m, d, hh, mm=0):
    return int(dt.datetime(y, m, d, hh, mm, tzinfo=dt.timezone.utc).timestamp() * 1000)


def test_calendarul_pe_date_cunoscute():
    from pariuai import sesiune as S
    # ora de vară 2026: 8 martie 07:00 UTC → 1 noiembrie 06:00 UTC
    assert not S.ora_de_vara(_ms(2026, 3, 8, 6, 59)) and S.ora_de_vara(_ms(2026, 3, 8, 7))
    assert S.ora_de_vara(_ms(2026, 11, 1, 5, 59)) and not S.ora_de_vara(_ms(2026, 11, 1, 6))
    # iarna (joi 10.12.2026): deschiderea la 14:30 UTC → bara 14:00 conține 30 de minute regulare și 30 extinse
    z = (2026, 12, 10)
    assert S.stare(_ms(*z, 14)) == "deschidere" and S.minute_bara(_ms(*z, 14)) == (30, 30)
    assert S.stare(_ms(*z, 15)) == "regular" and S.stare(_ms(*z, 20)) == "regular"
    assert S.stare(_ms(*z, 21)) == "extins" and S.stare(_ms(*z, 9)) == "extins" and S.stare(_ms(*z, 8)) == "inchis"
    assert S.stare(_ms(2026, 12, 11, 0)) == "extins" and S.stare(_ms(2026, 12, 11, 1)) == "inchis"
    # vara (joi 15.10.2026): deschiderea la 13:30 UTC, închiderea la 20:00 UTC
    assert S.stare(_ms(2026, 10, 15, 13)) == "deschidere" and S.stare(_ms(2026, 10, 15, 19)) == "regular"
    assert S.stare(_ms(2026, 10, 15, 20)) == "extins" and S.stare(_ms(2026, 10, 15, 8)) == "extins"
    # Ziua Recunoștinței (26.11.2026): închis toată ziua; 27.11: regulat până la 13:00 ET (18:00 UTC), extins până la 17:00 ET
    assert all(S.stare(_ms(2026, 11, 26, h)) == "inchis" for h in range(5, 24))   # 26.11 00:00–24:00 ET
    assert all(S.stare(_ms(2026, 11, 27, h)) == "inchis" for h in range(0, 5))
    assert S.stare(_ms(2026, 11, 26, 0)) == "extins"                              # 25.11 19:00 ET: sesiunea extinsă a zilei de miercuri
    assert S.stare(_ms(2026, 11, 27, 17)) == "regular" and S.stare(_ms(2026, 11, 27, 18)) == "extins"
    assert S.stare(_ms(2026, 11, 27, 21)) == "extins" and S.stare(_ms(2026, 11, 27, 22)) == "inchis"
    # weekendul și sărbătorile anului următor (Vinerea Mare 26.03.2027)
    assert S.stare(_ms(2026, 12, 12, 15)) == "inchis" and S.stare(_ms(2027, 3, 26, 15)) == "inchis"
    assert S.acoperit(_ms(2026, 12, 10, 12)) and not S.acoperit(_ms(2030, 1, 10, 12))
    st = S.stari(np.array([_ms(*z, 14), _ms(*z, 15), _ms(*z, 3)]))
    assert list(st) == ["deschidere", "regular", "inchis"]


def test_tokenurile_pre_ipo_nu_sunt_in_pilotul_crypto():
    from pariuai import sesiune as S
    from pariuai.company import registry, urmeaza
    for s in ("SPCXX/USD:USD", "OPENAIX/USD:USD"):
        assert registry.birou(s) is not None and registry.birou(s)[:1] == "E", (s, registry.birou(s))
        assert registry.birou(s) not in urmeaza.REGULI["birouri_pilot"]
        assert S.aplicabil(s) == "fara_bursa"
    for s in ("NVDAX/USD:USD", "AAPLX/USD:USD", "SPYX/USD:USD", "QQQX/USD:USD", "TSLAX/USD:USD", "MSTRX/USD:USD", "GLDX/USD:USD"):
        assert S.aplicabil(s) == "bursa_sua" and registry.birou(s)[:1] != "C", s
    for s in ("BTC/USD:USD", "PEPE/USD:USD", "SPX/USD:USD", "XAU/USD:USD", "US100/USD:USD"):
        assert S.aplicabil(s) is None, s
    inc = {x["simbol"]: x for x in S.incadrare(["SPCXX/USD:USD", "NVDAX/USD:USD", "BTC/USD:USD"])}
    assert set(inc) == {"SPCXX", "NVDAX"} and not inc["SPCXX"]["in_pilot_crypto"] and inc["SPCXX"]["tip"] == "fara_bursa"
    # universul-pilot real (urmeaza.Piata) pe o bază sintetică: SPCXX nu intră, crypto da
    d = tempfile.mkdtemp()
    try:
        con = sqlite3.connect(os.path.join(d, "u.db"))
        con.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
        rng = np.random.default_rng(5)
        t1 = _ms(2026, 12, 10, 0)
        n = 1100
        for s in ("BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "PEPE/USD:USD", "SPCXX/USD:USD"):
            p = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, n)))
            con.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                            [(s, t1 - (n - i) * H, float(p[i]), float(p[i] * 1.01), float(p[i] * 0.99), float(p[i]), 10.0) for i in range(n)])
        con.commit()
        P = urmeaza.Piata(con, t1)
        assert "SPCXX/USD:USD" not in P.sim and "BTC/USD:USD" in P.sim and len(P.sim) == 4, P.sim
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _sintetic(con, t_end, zile, vara_corecta=True, uniform=False, viitor=False):
    """Lumânări orare pentru 6 tokenuri de acțiuni; volumul urmează starea din calendar (sau unul fără ora de vară)."""
    from pariuai import sesiune as S
    con.execute("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    rng = np.random.default_rng(11)
    nivel = {"deschidere": 10.0, "regular": 3.0, "extins": 1.5, "inchis": 0.5}
    ts = np.arange(t_end - zile * 24 * H, t_end, H)
    if vara_corecta:
        st = S.stari(ts)
    else:                                    # calendar greșit: mereu ora de iarnă (UTC−5)
        orig = S.ora_de_vara
        S.ora_de_vara = lambda _t: False
        try:
            st = S.stari(ts)
        finally:
            S.ora_de_vara = orig
    rows = []
    for s in ("NVDAX", "AAPLX", "TSLAX", "METAX", "SPYX", "QQQX"):
        for t, x in zip(ts.tolist(), st):
            v = 2.0 if uniform else nivel[x]
            v *= float(np.exp(rng.normal(0, 0.2)))
            rows.append((f"{s}/USD:USD", int(t), 100.0, 101.0, 99.0, 100.0, v))
        if viitor:                            # o lumânare uriașă DUPĂ momentul verificării
            rows.append((f"{s}/USD:USD", int(t_end + 5 * H), 100.0, 101.0, 99.0, 100.0, 1e9))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    con.commit()


def test_verificarea_pe_adevar_cunoscut():
    from pariuai import sesiune as S
    t_end = _ms(2026, 12, 10, 0)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = sqlite3.connect(os.path.join(d, "a.db"))
        _sintetic(con, t_end, 60, viitor=True)
        r = S.verifica(con, t_end)
        assert r["verdict"] == "verificat", (r["motiv"], r.get("criterii_rezultat"))
        c = r["criterii_rezultat"]
        assert c["regular_vs_inchis"]["raport"] > 4 and c["regular_vs_inchis"]["trece"]
        reg = {x["regim"]: x for x in c["deschiderea"]["regimuri"]}
        assert reg["vara (EDT)"]["ora_deschiderii_utc"] == 13 and reg["iarna (EST)"]["ora_deschiderii_utc"] == 14, reg
        assert [x["zi"] for x in c["sarbatori"]["zile"]] == ["2026-11-26"] and c["sarbatori"]["trece"]
        assert r["profil"]["deschidere"]["volum_median"] < 100        # lumânarea din viitor (1e9) nu a intrat
        con.close()
        con = sqlite3.connect(os.path.join(d, "b.db"))
        _sintetic(con, t_end, 60, uniform=True)
        r = S.verifica(con, t_end)
        assert r["verdict"] == "neverificat" and not r["criterii_rezultat"]["regular_vs_inchis"]["trece"], r["motiv"]
        con.close()
        con = sqlite3.connect(os.path.join(d, "c.db"))
        _sintetic(con, t_end, 60, vara_corecta=False)
        r = S.verifica(con, t_end)
        assert r["verdict"] == "neverificat" and "deschiderea" in r["motiv"], r["motiv"]
        con.close()
        assert S.verifica(sqlite3.connect(":memory:"), t_end)["motiv"] == "fără tabela candles"
        gol = sqlite3.connect(":memory:")
        gol.execute("CREATE TABLE candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL)")
        assert S.verifica(gol, t_end)["verdict"] == "neverificat"
        gol.close()


def test_fotografia_sumarul_si_intrarea_reala():
    import time
    import pandas as pd
    from pariuai import sesiune as S
    from pariuai.company import urmeaza
    t_end = _ms(2026, 12, 10, 0)
    d = tempfile.mkdtemp()
    try:
        p = os.path.join(d, "m.db")
        con = sqlite3.connect(p)
        con.executescript(urmeaza.SCHEMA)
        _sintetic(con, t_end, 30)
        assert S.pas(con, t_end, t_end)["verdict"] in ("verificat", "neverificat")
        assert S.pas(con, t_end + H, t_end + H) is None            # sub 6 ore: nu se recalculează
        assert S.pas(con, t_end + 7 * H, t_end + 7 * H) is not None
        assert con.execute("SELECT COUNT(*) FROM uf_puls WHERE cheie = 'sesiune_calendar'").fetchone()[0] == 1
        assert S.citeste(con)["versiune"] == S.VERSIUNE
        con.close()
        s = urmeaza.sumar(p, acum_ms=t_end + 8 * H)
        assert s["sesiune"]["versiune"] == S.VERSIUNE and "verdict" in s["sesiune"], s.get("sesiune")
        # intrarea reală a coordonatorului
        from pariuai.store import Store
        from pariuai.company import academy as A, coordinator as C
        p2 = os.path.join(d, "n.db")
        Store(p2)
        con = sqlite3.connect(p2)
        con.executescript(A.SCHEMA)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        acum = int(time.time() * 1000)
        C.pas(con, E, acum, acum)
        C.pas(con, E, acum + 1000, acum + 1000)
        f = con.execute("SELECT valoare FROM uf_puls WHERE cheie = 'sesiune_calendar'").fetchall()
        assert len(f) == 1 and json.loads(f[0][0])["versiune"] == S.VERSIUNE, f
        assert con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_sesiune'").fetchone()[0] == 0
        con.close()
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    test_calendarul_pe_date_cunoscute()
    test_tokenurile_pre_ipo_nu_sunt_in_pilotul_crypto()
    test_verificarea_pe_adevar_cunoscut()
    test_fotografia_sumarul_si_intrarea_reala()
    print("test_ai_38: OK (4 verificări)")
