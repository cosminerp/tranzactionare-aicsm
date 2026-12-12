import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[AI] U5 partea a doua (mandatul 05): familia acțiunilor tokenizate în „Cine urmează?” (`urmeaza-act-1`, tabele `ufa_*`).

1. Poarta: fără fotografia calendarului sau cu calendarul neverificat nu se emite nimic; cu calendarul verificat, da.
2. Pe adevăr cunoscut (8 tokenuri de acțiuni, goluri mari la deschidere, NVDAX +2,5% → METAX +2% în bara următoare):
   toate declanșatoarele sunt pe bare „regular”, cu orizonturile întregi în sesiune; relația NVDAX↑ → METAX sus (h = 1)
   e activă și afișată, iar Brier-ul relațiilor bate frecvențele; regulile `urmeaza-1` aplicate direct familiei pun
   „șocuri” pe bara deschiderii (golul de noapte) — familia, 0.
3. Fără viitor: aceleași evenimente și prognoze cu baza tăiată la T sau cu lumânări (extreme) după T; reluarea în
   tranșe dă același rezultat ca dintr-o dată; prognoza nu se rescrie, preînregistrarea nu se schimbă.
4. Separarea: nimic în `uf_*` (pilotul crypto și setul examenului U1 rămân neatinse); crypto și pre-IPO nu intră.
5. Intrarea reală `coordinator.pas` (fără `eroare_urmeaza_actiuni`) și ruta `/api/urmeaza/actiuni`.
Pe codul vechi modulul `pariuai.company.urmeaza_actiuni` nu există."""
import datetime as dt
import json
import os
import shutil
import sqlite3
import tempfile
import time
import types

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
ACT = ("NVDAX", "AAPLX", "TSLAX", "METAX", "SPYX", "QQQX", "AMZNX", "GOOGLX")


def _ms(y, m, d, hh=0):
    return int(dt.datetime(y, m, d, hh, tzinfo=dt.timezone.utc).timestamp() * 1000)


T_END = _ms(2026, 12, 10, 0)


def _baza(con, t_end=T_END, zile=75, seed=3, lead=True):
    """Lumânări orare sintetice: volumul urmează calendarul; prețul are factor comun pe barele regulare, goluri mari la
    deschidere, mișcări mici în afara sesiunii; într-o zi de bursă din două NVDAX +2,5% la o bară regulară, METAX +2% în
    bara regulară următoare (relația adevărată). Întoarce barele relației (ts NVDAX)."""
    from pariuai import sesiune as S
    con.execute("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts))")
    rng = np.random.default_rng(seed)
    ts = np.arange(t_end - zile * ZI, t_end, H)
    st = S.stari(ts)
    nivel = {"deschidere": 10.0, "regular": 3.0, "extins": 1.5, "inchis": 0.5}
    f = rng.normal(0, 0.003, len(ts))
    zile_et = [S.ora_et(int(x)).date() for x in ts.tolist()]
    soc_nv = set()
    zi_bursa = 0
    for i in range(1, len(ts) - 3):                       # o zi de bursă din două: a doua bară regulară a sesiunii
        if st[i] == "regular" and st[i - 1] == "deschidere" and st[i + 1] == "regular" and st[i + 2] == "regular":
            zi_bursa += 1
            if zi_bursa % 2 == 0:
                soc_nv.add(i + 1)
    rows = []
    for s in ACT:
        lp = np.log(100.0)
        beta = 1.0 + 0.2 * rng.standard_normal()
        for k, (t, x) in enumerate(zip(ts.tolist(), st)):
            if x == "regular":
                r = beta * f[k] + rng.normal(0, 0.004)
            elif x == "deschidere":
                r = rng.normal(0, 0.02)                   # golul de peste noapte
            elif x == "extins":
                r = rng.normal(0, 0.0015)
            else:
                r = rng.normal(0, 0.0007)
            if lead and s == "NVDAX" and k in soc_nv:
                r += 0.025
            if lead and s == "METAX" and (k - 1) in soc_nv:
                r += 0.02
            o = np.exp(lp)
            lp += r
            c = np.exp(lp)
            hi = max(o, c) * (1 + abs(rng.normal(0, 0.0008)))
            lo = min(o, c) * (1 - abs(rng.normal(0, 0.0008)))
            v = nivel[x] * float(np.exp(rng.normal(0, 0.2)))
            rows.append((f"{s}/USD:USD", int(t), float(o), float(hi), float(lo), float(c), v))
    for s in ("BTC", "ETH", "SPCXX"):                    # crypto și pre-IPO: nu intră în familie
        p = 100 * np.exp(np.cumsum(rng.normal(0, 0.006, len(ts))))
        rows += [(f"{s}/USD:USD", int(t), float(p[k]), float(p[k] * 1.003), float(p[k] * 0.997), float(p[k]), 5.0) for k, t in enumerate(ts.tolist())]
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    con.commit()
    return sorted(int(ts[k]) for k in soc_nv), zile_et


def _verifica_calendarul(con, acum=T_END):
    from pariuai import sesiune as S
    con.execute("CREATE TABLE IF NOT EXISTS uf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
    r = S.pas(con, acum, acum)
    assert r and r["verdict"] == "verificat", (r or {}).get("motiv")


def test_poarta_calendarului():
    from pariuai.company import urmeaza_actiuni as A
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = sqlite3.connect(os.path.join(d, "p.db"))
        _baza(con)
        r = A.pas(con, T_END, T_END, max_bare=None)
        assert r["bare"] == 0 and "calendarul" in r["motiv"], r
        assert con.execute("SELECT COUNT(*) FROM ufa_evenimente").fetchone()[0] == 0
        # o fotografie „neverificat” ține poarta închisă
        con.execute("CREATE TABLE IF NOT EXISTS uf_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
        con.execute("INSERT OR REPLACE INTO uf_puls VALUES ('sesiune_calendar', ?, ?)",
                    (json.dumps({"versiune": "ses-1", "verdict": "neverificat", "motiv": "nu trec: deschiderea"}), T_END))
        r = A.pas(con, T_END, T_END, max_bare=None)
        assert r["bare"] == 0 and "nu e verificat" in r["motiv"], r
        assert not A.poarta(con, T_END)["deschisa"]
        _verifica_calendarul(con)
        assert A.poarta(con, T_END)["deschisa"]
        r = A.pas(con, T_END, T_END, max_bare=None)
        assert r["bare"] > 0 and r["evenimente"] > 0, r
        con.close()
    print("  ok: poarta — fără calendar / neverificat: 0 evenimente; verificat: emite")


def test_adevar_cunoscut_sesiune_si_relatia():
    from pariuai import sesiune as S
    from pariuai.company import urmeaza_actiuni as A
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = sqlite3.connect(os.path.join(d, "a.db"))
        soc_nv, _ = _baza(con)
        _verifica_calendarul(con)
        r = A.pas(con, T_END, T_END, max_bare=None)
        assert r["piete"] == len(ACT) and set(r["simboluri"]) == set(ACT), r
        ev = con.execute("SELECT event_id, ts, sursa, sens, stare_bara, orizonturi, afisate, familie FROM ufa_evenimente").fetchall()
        assert len(ev) >= 8, len(ev)
        for eid, ts, src, sens, sb, oz, af, fam in ev:
            assert sb == "regular" and S.stare(ts) == "regular" and fam == "actiuni_sua", (eid, sb)
            for h in json.loads(oz):
                assert all(S.stare(ts + k * H) == "regular" for k in range(1, h + 1)), (eid, h)
        hs = {h for (h,) in con.execute("SELECT DISTINCT h FROM ufa_prognoze")}
        assert hs <= {1, 3} and 1 in hs, hs
        # relația adevărată e activă, cu direcția „sus”, pe h = 1
        rel = con.execute("SELECT directie, p_sus, b_sus, stare FROM ufa_relatii WHERE sursa = 'NVDAX/USD:USD' AND sens = 1 "
                          "AND tinta = 'METAX/USD:USD' AND h = 1 ORDER BY versiune DESC LIMIT 1").fetchone()
        assert rel and rel[3] == "activa" and rel[0] == 1 and rel[1] > rel[2] + 0.3, rel
        # evenimentele NVDAX↑ din reluare afișează METAX sus la 1 h, iar rezultatul e „sus”
        act = {v for (v,) in con.execute("SELECT versiune FROM ufa_relatii WHERE sursa = 'NVDAX/USD:USD' AND sens = 1 "
                                         "AND tinta = 'METAX/USD:USD' AND h = 1 AND stare = 'activa'")}
        nv = [e for e in ev if e[2] == "NVDAX/USD:USD" and e[3] == 1 and e[1] in soc_nv and e[0] in
              {x for (x,) in con.execute("SELECT event_id FROM ufa_evenimente WHERE versiune_relatii IN (%s)" % ",".join("?" * len(act)), tuple(act))}]
        assert len(nv) >= 4, len(nv)
        nimerite = 0
        for e in nv:
            af = {(a["tinta"], a["h"]): a for a in json.loads(e[6])}
            assert ("METAX/USD:USD", 1) in af and af[("METAX/USD:USD", 1)]["directie"] == 1, (e[0], af)
            x = con.execute("SELECT clasa FROM ufa_rezultate WHERE event_id = ? AND tinta = 'METAX/USD:USD' AND h = 1", (e[0],)).fetchone()
            nimerite += int(x is not None and x[0] == 1)
        assert nimerite >= 0.9 * len(nv), (nimerite, len(nv))
        ex = A.examen(con, False)["pe_orizont"]["1"]["pe_relatii"]
        assert ex["prognoze"] > 0 and ex["brier_relatii"] < ex["brier_frecvente"] - 0.05, ex
        # diagnosticul: regulile urmeaza-1 pe familie pun „șocuri” pe golul de la deschidere; familia nu
        dg = A._puls(con, "diagnostic")
        u1, a1 = dg["urmeaza_1_pe_familie"], dg["urmeaza_act_1"]
        assert u1["la_deschidere"] >= 20 and u1["cota_in_afara"] > 0.3, u1
        assert u1["pe_stare"]["deschidere"]["rezidual_median_pb"] > 150, u1
        assert a1["toate_pe_bare_regulare"] and a1["socuri"] > 0, a1
        n_desch = con.execute("SELECT COUNT(*) FROM ufa_evenimente WHERE stare_bara != 'regular'").fetchone()[0]
        assert n_desch == 0
        v = A.verdict(con)
        assert v["verdict"] == "insuficient", v            # totul e reluare: 0 zile prospective
        con.close()
    print(f"  ok: {len(ev)} declanșatoare, toate pe bare regulare; NVDAX↑→METAX sus activă, {nimerite}/{len(nv)} nimerite; "
          f"urmeaza-1 pe familie: {u1['la_deschidere']} „șocuri” la deschidere ({u1['cota_in_afara']:.0%} în afara sesiunii) → 0")


def test_fara_viitor_transe_si_append_only():
    from pariuai.company import urmeaza_actiuni as A
    t_mid = T_END - 5 * ZI + 17 * H
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        # (a) baza tăiată la t_mid
        a = sqlite3.connect(os.path.join(d, "a.db"))
        _baza(a)
        a.execute("DELETE FROM candles WHERE ts + ? > ?", (H, t_mid))
        a.commit()
        _verifica_calendarul(a, t_mid)
        A.pas(a, t_mid, t_mid, max_bare=None)
        # (b) baza întreagă, cu lumânări extreme după t_mid, același moment
        b = sqlite3.connect(os.path.join(d, "b.db"))
        _baza(b)
        b.execute("UPDATE candles SET c = c * 3, h = h * 3 WHERE ts > ? AND symbol = 'AAPLX/USD:USD'", (t_mid + 2 * H,))
        b.commit()
        _verifica_calendarul(b, t_mid)
        A.pas(b, t_mid, t_mid, max_bare=None)
        q = "SELECT p.event_id, p.tinta, p.h, ROUND(p.p_sus, 12), ROUND(p.p_jos, 12), ROUND(p.prag_pb, 9) FROM ufa_prognoze p ORDER BY 1, 2, 3"
        pa, pb = a.execute(q).fetchall(), b.execute(q).fetchall()
        assert pa and pa == pb, (len(pa), len(pb))
        # (c) tranșe de 48 de bare = dintr-o dată
        c = sqlite3.connect(os.path.join(d, "c.db"))
        _baza(c)
        c.execute("DELETE FROM candles WHERE ts + ? > ?", (H, t_mid))
        c.commit()
        _verifica_calendarul(c, t_mid)
        pasi = 0
        while True:
            r = A.pas(c, t_mid, t_mid, max_bare=48)
            pasi += 1
            if r is None or not r.get("restanta"):
                break
            assert pasi < 20
        assert pasi >= 3, pasi
        assert A.pas(c, t_mid, t_mid, max_bare=48) is None    # aceeași oră, fără restanță: nu se recalculează
        assert c.execute(q).fetchall() == pa
        # (d) prognoza nu se rescrie; preînregistrarea rămâne cea dintâi
        pre0 = A._puls(c, "preinregistrare")
        n0 = c.execute("SELECT COUNT(*) FROM ufa_prognoze").fetchone()[0]
        A.pas(c, t_mid + 3 * H, t_mid + 3 * H, max_bare=None)
        assert A._puls(c, "preinregistrare") == pre0 and pre0["amprenta"] == A.AMPRENTA
        assert c.execute(q).fetchall()[:len(pa)] == pa and c.execute("SELECT COUNT(*) FROM ufa_prognoze").fetchone()[0] >= n0
        # (e) separarea: nimic scris în tabelele pilotului crypto
        for x in (a, b, c):
            assert x.execute("SELECT COUNT(*) FROM sqlite_master WHERE name IN ('uf_evenimente', 'uf_prognoze', 'uf_rezultate')").fetchone()[0] == 0
            x.close()
    print(f"  ok: fără viitor ({len(pa)} prognoze identice cu baza tăiată / cu lumânări extreme după T), tranșe {pasi} = dintr-o dată, "
          "append-only, uf_* neatinse")


def test_intrarea_reala_si_ruta():
    import pandas as pd
    from pariuai.store import Store
    from pariuai.company import academy as Ac, coordinator as C, urmeaza_actiuni as A
    d = tempfile.mkdtemp()
    try:
        os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru_inexistent")
        p = os.path.join(d, "n.db")
        Store(p)
        con = sqlite3.connect(p)
        con.executescript(Ac.SCHEMA)
        _baza(con, t_end=(int(time.time() * 1000) // H) * H, zile=70)
        E = pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"])
        acum = int(time.time() * 1000)
        C.pas(con, E, acum, acum)
        err = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'eroare_urmeaza_actiuni'").fetchone()
        assert err is None, err
        puls = A._puls(con, "puls")
        assert puls is not None and puls["versiune"] == A.VERSIUNE, puls
        con.close()
        from pariuai import web
        app = web.create_app(types.SimpleNamespace(store=types.SimpleNamespace(path=p)))
        rt = [x for x in app.routes if getattr(x, "path", "") == "/api/urmeaza/actiuni"]
        assert len(rt) == 1
        resp = rt[0].endpoint(n=5)
        body = json.loads(resp.body)
        assert body.get("versiune") == A.VERSIUNE and "poarta" in body and "eroare" not in body, str(body)[:300]
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print(f"  ok: coordinator.pas fără eroare_urmeaza_actiuni (poarta: {puls.get('poarta', {}).get('deschisa')}); ruta /api/urmeaza/actiuni")


if __name__ == "__main__":
    test_poarta_calendarului()
    test_adevar_cunoscut_sesiune_si_relatia()
    test_fara_viitor_transe_si_append_only()
    test_intrarea_reala_si_ruta()
    print("test_ai_45: OK (4 verificări)")
