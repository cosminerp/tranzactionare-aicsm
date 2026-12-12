import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""Radar 27 — N1 (a) și (c) din mandatul 03 §1 (rularea 30 [RADAR]).

(a) Tabelul „Tranzacțiile din 24 h” aplica limita de 200 de rânduri ÎNAINTEA filtrării pe fereastră: peste 200 de
    tranzacții în 24 h, sau o poziție veche încă deschisă / închisă azi aflată sub primele 200 de intrări, lipseau din
    tabel și din rezumat. Acum filtrarea e în SQL, fără limită, iar `control_fereastra` renumără fereastra pe alt drum.
(c) Cele patru carduri de sus (Azi, De la start, Poziții deschise, Tranzacții închise) și listele deschise de clic:
    `radar_carduri.verificare` renumără din registre (numerar din jurnal + evaluarea pozițiilor din `trades`, reperul
    din `reper_zi`, netul din registru, clasificarea în Python) și compară cu ce servește API-ul, între două amprente.
Pică pe codul vechi: (a) tabelul întoarce 200 de rânduri din 263 și pierde pozițiile vechi; (c) modulul lipsește.
Rulează: python tests/test_radar_27.py"""
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path

TMPO = tempfile.TemporaryDirectory(prefix="pariuai_radar27_", ignore_cleanup_errors=True)
TMP = TMPO.name
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
ZI = 86_400_000
NOW = 1_797_000_000_000 - (1_797_000_000_000 % H) + 20 * 60_000      # o oră fixă (UTC), 20 de minute după bară
INV = "[învățare] LONG (crește): E_net +11.0 pb | semnal AI -0.08 (pragul 0.35)"
STORES = []


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def magazin(nume):
    st = Store(os.path.join(TMP, nume))
    STORES.append(st)
    return st


def ins_trade(st, sym, side, size, ets, entry, xts=None, xpx=None, pnl=None, mod="simulare", why=INV):
    cur = st.execute("INSERT INTO trades (symbol, side, size, leverage, entry_ts, entry, stop, target, exit_ts, exit, pnl, "
                     "reason, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (sym, side, size, 2.0, ets, entry, entry * 0.95, None, xts, xpx, pnl,
                      None if xts is None else "timp expirat", mod, why))
    return cur.lastrowid


def vechiul_tabel(st, mod, now_ms, ore=24, minim=8):
    """Selecția din codul de dinainte de r30 (LIMIT 200, apoi filtrul în pandas), reprodusă ca martor."""
    import pandas as pd
    t0 = now_ms - ore * H
    df = st.df("SELECT id, entry_ts, exit_ts FROM trades WHERE mode=? AND entry_ts <= ? ORDER BY entry_ts DESC LIMIT 200",
               (mod, now_ms))
    ex = pd.to_numeric(df["exit_ts"], errors="coerce")
    azi = (df["entry_ts"] >= t0) | ex.isna() | (ex > now_ms) | (ex >= t0)
    sel = df[azi]
    if len(sel) < minim:
        sel = pd.concat([sel, df[~azi].head(minim - len(sel))])
    return [int(x) for x in sel["id"]]


# ------------------------------------------------------------------ (a) tabelul de 24 h
def test_fereastra_peste_200():
    from pariuai import radar_tranzactii as rt
    st = magazin("a.db")
    c = []
    for k in range(80):
        ts = NOW - 80 * H + k * H
        c.append(("X/USD:USD", ts, 0, 0, 0, 100.0 + 0.1 * k, 1))
        c.append(("BTC/USD:USD", ts, 0, 0, 0, 50_000.0 + 10 * k, 1))
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)", c)
    vechi_deschisa = ins_trade(st, "X/USD:USD", "long", 1.0, NOW - 72 * H, 100.0)                 # veche, încă deschisă
    vechi_azi = ins_trade(st, "X/USD:USD", "short", 1.0, NOW - 48 * H, 101.0, NOW - 2 * H, 99.0, 2.0)  # veche, închisă azi
    for k in range(5):                                                                            # vechi, închise ieri
        ins_trade(st, "X/USD:USD", "long", 1.0, NOW - 60 * H + k * H, 100.0, NOW - 30 * H, 100.5, 0.5)
    ids24 = []
    for k in range(261):                                                                          # 261 în ultimele 24 h
        e = NOW - 23 * H + k * 300_000
        x = e + 600_000 if k % 3 else None
        ids24.append(ins_trade(st, "X/USD:USD", "long" if k % 2 else "short", 1.0, e, 100.0, x,
                               None if x is None else 100.2, None if x is None else (0.2 if k % 2 else -0.2),
                               why=INV if k % 4 else "LONG (crește): trend +0.30 | 3 voci de acord"))
    ins_trade(st, "X/USD:USD", "long", 1.0, NOW - H, 100.0, mod="real")                          # alt mod: nu apare
    asteptat = set(ids24) | {vechi_deschisa, vechi_azi}
    vechi = set(vechiul_tabel(st, "simulare", NOW))
    assert len(vechi) == 200 and vechi_deschisa not in vechi and vechi_azi not in vechi, len(vechi)
    t = time.time()
    T = rt.tranzactii_azi(st, "simulare", now_ms=NOW)
    dur = time.time() - t
    noi = {r["id"] for r in T["randuri"] if not r["vechi"]}
    assert noi == asteptat, (len(noi), len(asteptat))
    assert not any(r["vechi"] for r in T["randuri"])                       # peste 8 rânduri: fără umplutură
    Z = T["rezumat"]
    assert Z["n"] == 263 and Z["deschise"] == sum(1 for k in range(261) if k % 3 == 0) + 1, Z
    C = T["control_24h"]
    assert C["ok"] and C["n_ok"] == C["n"] == 6 and C["total_mod"] == 268, C
    ids = [(r["intrare_ts"], r["id"]) for r in T["randuri"]]
    assert ids == sorted(ids, reverse=True)                                 # ordine stabilă: intrarea, apoi id-ul
    ok(f"(a) 263 de tranzacții în fereastră: vechiul tabel 200 (fără poziția veche deschisă și fără cea veche închisă azi), "
       f"acum 263/263; control DB = API 6/6 pe 268 de rânduri ale modului; {dur:.2f} s")
    # controlul prinde un rând pierdut de API și un P&L stricat
    R = [r for r in T["randuri"] if r["id"] != vechi_azi]
    C2 = rt.control_fereastra(st, "simulare", NOW, 24, R)
    assert not C2["ok"] and C2["lipsa_din_api"] == [vechi_azi], C2
    R3 = [dict(r) for r in T["randuri"]]
    R3[1]["pnl"] = (R3[1]["pnl"] or 0) + 5.0 if not R3[1]["deschisa"] else R3[1]["pnl"]
    R3[2]["pnl"] = (R3[2]["pnl"] or 0) + 5.0 if not R3[2]["deschisa"] else R3[2]["pnl"]
    C3 = rt.control_fereastra(st, "simulare", NOW, 24, R3)
    assert not C3["ok"] and [x["cifra"] for x in C3["verificari"] if not x["egal"]] == ["pnl_inchise"], C3
    ok("(a) controlul prinde rândul lipsă (#%d) și P&L-ul închis stricat (+5 USD)" % vechi_azi)


def test_fereastra_sub_200_identic():
    """Sub 200 de rânduri, selecția nouă = cea veche (aceleași id-uri, aceeași ordine, aceeași umplutură „mai veche”)."""
    from pariuai import radar_tranzactii as rt
    st = magazin("b.db")
    for k in range(12):                                                    # închise înainte de fereastră
        ins_trade(st, "X/USD:USD", "long", 1.0, NOW - 90 * H + k * H, 100.0, NOW - 40 * H + k, 100.1, 0.1)
    ins_trade(st, "X/USD:USD", "long", 1.0, NOW - 50 * H, 100.0)           # veche deschisă
    ins_trade(st, "X/USD:USD", "short", 1.0, NOW - 3 * H, 100.0, NOW - H, 99.0, 1.0)
    ins_trade(st, "X/USD:USD", "long", 1.0, NOW - 2 * H, 100.0, NOW + H, 101.0, 1.0)   # ieșire „din viitor” = deschisă
    T = rt.tranzactii_azi(st, "simulare", now_ms=NOW)
    nou = [r["id"] for r in T["randuri"]]
    assert nou == vechiul_tabel(st, "simulare", NOW), (nou, vechiul_tabel(st, "simulare", NOW))
    assert sum(r["vechi"] for r in T["randuri"]) == 5 and T["rezumat"]["n"] == 3 and T["rezumat"]["deschise"] == 2
    assert T["control_24h"]["ok"], T["control_24h"]
    gol = magazin("gol.db")
    G = rt.tranzactii_azi(gol, "simulare", now_ms=NOW)
    assert G["randuri"] == [] and G["control_24h"]["ok"] and G["control_24h"]["total_mod"] == 0
    ok("(a) sub 200 de rânduri: aceleași 8 rânduri și aceeași ordine ca înainte (3 în fereastră + 5 „mai vechi”); bază goală fără erori")


# ------------------------------------------------------------------ (c) cardurile
def _registru(st):
    from pariuai import contabilitate, contabilitate_reper
    for q in contabilitate.SCHEMA + contabilitate_reper.SCHEMA:
        st.execute(q)


def _jur(st, ts, tip, suma, tid=None, sym=None, mod="simulare"):
    st.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)",
               (ts, mod, sym, tip, suma, tid, ""))


def magazin_carduri():
    """Un cont cu adevăr știut: 10.000 inițial; 3 închise (+30, −12,5, +7 la fill; comisioane; funding), 2 deschise,
    o acoperire BTC; reperul zilei fotografiat la 00:05 UTC."""
    st = magazin(f"c{len(STORES)}.db")                 # fiecare apel, bază nouă
    _registru(st)
    zi0 = NOW - NOW % ZI
    _jur(st, NOW - 5 * ZI, "capital_initial", 10_000.0)
    a = ins_trade(st, "A/USD:USD", "long", 10.0, NOW - 3 * ZI, 100.0, NOW - 2 * ZI, 103.0, 30.0)
    b = ins_trade(st, "B/USD:USD", "short", 5.0, NOW - 2 * ZI, 50.0, zi0 + 2 * H, 52.5, -12.5)      # închisă azi
    c = ins_trade(st, "C/USD:USD", "long", 2.0, NOW - 26 * H, 20.0, zi0 + H, 23.5, 7.0)               # închisă azi
    d = ins_trade(st, "A/USD:USD", "long", 4.0, NOW - 30 * H, 101.0)                                  # deschisă de ieri
    e = ins_trade(st, "D/USD:USD", "short", 3.0, zi0 + 3 * H, 10.0)                                   # deschisă azi
    for tid, sym, ts, pnl, c_in, c_out, fin in ((a, "A/USD:USD", NOW - 2 * ZI, 30.0, -0.5, -0.52, -0.1),
                                                (b, "B/USD:USD", zi0 + 2 * H, -12.5, -0.13, -0.14, 0.04),
                                                (c, "C/USD:USD", zi0 + H, 7.0, -0.02, -0.03, None)):
        _jur(st, ts - H, "comision_intrare", c_in, tid, sym)
        _jur(st, ts, "pnl_realizat", pnl, tid, sym)
        _jur(st, ts, "comision_iesire", c_out, tid, sym)
        if fin is not None:
            _jur(st, ts - 1, "finantare", fin, tid, sym)
    _jur(st, NOW - 30 * H, "comision_intrare", -0.2, d, "A/USD:USD")
    _jur(st, zi0 + 4 * H, "finantare", -0.06, d, "A/USD:USD")                     # funding azi pe poziția de ieri
    _jur(st, zi0 + 3 * H, "comision_intrare", -0.015, e, "D/USD:USD")
    _jur(st, zi0 + 5 * H, "acoperire_pnl", 1.25, None, "BTC/USD:USD")              # fără trade_id
    numerar = math.fsum(r[0] for r in st.query("SELECT suma_usd FROM jurnal_contabil WHERE mod='simulare'"))
    preturi = {"A/USD:USD": 102.0, "D/USD:USD": 9.5, "BTC/USD:USD": 51_000.0}
    acop = {"BTC/USD:USD": {"units": -0.01, "entry": 50_000.0}}
    ev = 4.0 * (102.0 - 101.0) + (-1) * 3.0 * (9.5 - 10.0) + (-0.01) * (51_000.0 - 50_000.0)
    capital = round(numerar + ev, 2)
    # reperul zilei (fotografia motorului la 00:05): numerar de atunci + evaluarea de atunci
    reper = 10_000.0 + 30.0 - 0.5 - 0.52 - 0.1 - 0.2 + 3.0
    st.execute("INSERT INTO reper_zi (zi, ts, mod, capital, numerar, evaluare_pozitii, evaluare_acoperiri, jurnal_id_max, "
               "pozitii, motiv) VALUES (?,?,?,?,?,?,?,?,?,?)",
               (time.strftime("%Y-%m-%d", time.gmtime(NOW / 1000)), zi0 + 300_000, "simulare", reper, reper - 3.0, 3.0, 0.0,
                0, "[]", "zi_noua"))
    pozitii = {"A/USD:USD": {"side": 1, "size": 4.0, "entry": 101.0, "trade_id": d},
               "D/USD:USD": {"side": -1, "size": 3.0, "entry": 10.0, "trade_id": e}}
    snap = {"capital": capital, "inceput_zi": reper, "setari": {"capital_simulare": 10_000.0, "max_pozitii": 30, "mod": "simulare"},
            "pozitii": [{"simbol": k, "pret": preturi[k], "intrare": v["entry"]} for k, v in pozitii.items()],
            "acoperire": [{"simbol": "BTC/USD:USD", "pret": 51_000.0, "intrare": 50_000.0}],
            "statistici": {"nr": 3, "castigatoare": 2, "pnl_total": 24.5}}
    inst = {"capital": capital, "zi": time.strftime("%Y-%m-%d", time.gmtime(NOW / 1000)), "reper_zi": reper,
            "pozitii": pozitii, "acoperiri": acop, "preturi": preturi, "capital_start": 10_000.0}
    net = (30.0 - 0.5 - 0.52 - 0.1) + (-12.5 - 0.13 - 0.14 + 0.04) + (7.0 - 0.02 - 0.03)
    return st, snap, inst, {"net": net, "capital": capital, "reper": reper, "ids": (a, b, c, d, e)}


def _api(st, snap, inst, pnl=None):
    from pariuai import istoric as ist
    from pariuai.contabilitate_pnl import SituatiePnL

    def f():
        p = pnl
        if p is None:
            tr = SituatiePnL(st, "simulare").tranzactii()
            p = {"n_tranzactii": len(tr), "total_tranzactii": {"net": round(math.fsum(t["net"] for t in tr.values()), 2)}}
        liste = {k: ist.citeste(st.path, "simulare", k, 0, 1, inst, acum_ms=NOW)["total"] for k in ist.FILTRE}
        return snap, inst, p, liste
    return f


def test_carduri_adevar_stiut():
    from pariuai import radar_carduri as rk
    st, snap, inst, A = magazin_carduri()
    R = rk.verificare(st.path, "simulare", _api(st, snap, inst), acum_ms=NOW)
    V = {(x["card"], x["cifra"]): x for x in R["verificari"]}
    rau = [(k, x["api"], x["db"]) for k, x in V.items() if x["egal"] is not True]
    assert R["ok"] and R["coerent"] and R["n_ok"] == R["n"] == 13 and not rau, rau
    assert abs(V[("Capital", "capital")]["db"] - A["capital"]) <= 0.006
    assert abs(V[("Azi", "suma")]["db"] - (A["capital"] - A["reper"])) <= 0.011
    assert V[("Azi", "lista")]["db"] == 4                                  # B, C închise azi; D (funding azi) și E deschise
    assert V[("De la start", "lista")]["db"] == 5 and V[("Poziții deschise", "nr")]["db"] == 2
    assert V[("Tranzacții închise", "nr")]["db"] == 3 and V[("Tranzacții închise", "castigatoare")]["db"] == 2
    assert abs(V[("Tranzacții închise", "net")]["db"] - round(A["net"], 2)) <= 0.006, V[("Tranzacții închise", "net")]
    ok(f"(c) adevăr știut: DB = API {R['n_ok']}/{R['n']} (capital {A['capital']:.2f}, azi {A['capital'] - A['reper']:+.2f}, "
       f"net registru {A['net']:+.2f} = contabilitate_pnl), listele 4 / 5 / 2 / 3")


def test_carduri_prinde_abaterile():
    from pariuai import radar_carduri as rk
    st, snap, inst, A = magazin_carduri()
    cazuri = [
        (dict(snap, capital=snap["capital"] + 1.0), {("Capital", "capital"), ("Azi", "suma"), ("De la start", "suma")}),
        (dict(snap, inceput_zi=snap["inceput_zi"] - 0.5), {("Azi", "reper"), ("Azi", "suma")}),
        (dict(snap, statistici={"nr": 4, "castigatoare": 2, "pnl_total": 24.5}), {("Tranzacții închise", "nr")}),
        (dict(snap, statistici={"nr": 3, "castigatoare": 2, "pnl_total": 25.5}), {("Tranzacții închise", "pnl")}),
        (dict(snap, pozitii=snap["pozitii"][:1]), {("Poziții deschise", "nr"), ("Capital", "capital"), ("Azi", "suma"), ("De la start", "suma")}),
    ]
    for s2, asteptat in cazuri:
        R = rk.verificare(st.path, "simulare", _api(st, s2, inst), acum_ms=NOW)
        gasit = {(x["card"], x["cifra"]) for x in R["verificari"] if x["egal"] is False}
        assert not R["ok"] and gasit == asteptat, (gasit, asteptat)
    R = rk.verificare(st.path, "simulare", _api(st, snap, inst, {"n_tranzactii": 3, "total_tranzactii": {"net": 0.0}}), acum_ms=NOW)
    assert [(x["card"], x["cifra"]) for x in R["verificari"] if x["egal"] is False] == [("Tranzacții închise", "net")]
    R = rk.verificare(st.path, "simulare", _api(st, snap, inst, {"n_tranzactii": 2, "total_tranzactii": {"net": 0.0}}), acum_ms=NOW)
    nx = [x for x in R["verificari"] if x["cifra"] == "net"][0]
    assert R["ok"] and nx["egal"] is None and R["n"] == 12 and R["nejudecate"] == 1      # registrul în recalculare: nejudecat
    ok("(c) prinde 6 abateri (capital +1 $, reper −0,50 $, nr / P&L închis, o poziție lipsă la broker, netul din registru); "
       "netul în recalculare = nejudecat, nu fals")


def test_carduri_amprenta_si_citire():
    """Registrele se schimbă în timpul citirii API → se reia; baza rămâne neatinsă (octet cu octet); bază fără registru."""
    from pariuai import radar_carduri as rk
    st, snap, inst, A = magazin_carduri()
    n = {"k": 0}
    f0 = _api(st, snap, inst)

    def f():
        n["k"] += 1
        if n["k"] == 1:     # o înregistrare contabilă nouă între amprente (funding de 0 USD: cifrele nu se schimbă)
            _jur(st, NOW - 1000, "finantare", 0.0, A["ids"][3], "A/USD:USD")
        return f0()
    st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    R = rk.verificare(st.path, "simulare", f, acum_ms=NOW)
    assert R["incercari"] == 2 and R["coerent"] and R["ok"], (R["incercari"], R["coerent"])
    st.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    b0 = Path(st.path).read_bytes()
    rk.verificare(st.path, "simulare", _api(st, snap, inst), acum_ms=NOW)
    assert Path(st.path).read_bytes() == b0
    gol = magazin("c_gol.db")
    snap0 = {"capital": 10_000.0, "inceput_zi": 10_000.0, "setari": {"capital_simulare": 10_000.0, "max_pozitii": 30},
             "pozitii": [], "acoperire": [], "statistici": {"nr": 0, "castigatoare": 0, "pnl_total": 0}}
    R0 = rk.verificare(gol.path, "simulare", lambda: (snap0, {"zi": "2026-12-11"}, None,
                                                      {"azi": 0, "start": 0, "deschise": 0, "inchise": 0}), acum_ms=NOW)
    nej = {x["cifra"] for x in R0["verificari"] if x["egal"] is None and x["card"] != "Tranzacții închise"}
    assert R0["ok"] and {"capital", "suma", "reper"} <= nej and any("registrul contabil lipsește" in t for t in R0["note"]), R0
    Rr = rk.verificare(gol.path, "real", lambda: (_ for _ in ()).throw(AssertionError("nu se citește")))
    assert Rr["disponibil"] is False
    ok("(c) amprenta: o scriere în timpul citirii → a doua citire, coerentă; numai citire (baza identică octet cu octet); "
       "fără registru = necunoscut (nu zero); modul real = nu se aplică")


def test_ruta_si_pagina():
    web = (APP / "pariuai" / "web.py").read_text(encoding="utf-8")
    assert '@app.get("/api/radar/carduri")' in web and "rk.verificare(" in web and "engine.snapshot()" in web
    html = (APP / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
    for x in ('id="kVer"', 'id="kVerD"', 'id="trzW"', 'id="trzWD"', "function kvLoad", "function kVerT", "function trzW",
              "function trzWT", "setTimeout(kvLoad", "try{ trzW(T); }"):
        assert x in html, x
    fn = re.findall(r"^(?:async\s+)?function\s+(\w+)", html, flags=re.M)
    dubl = sorted({f for f in fn if fn.count(f) > 1})
    assert not dubl, dubl
    bloc = html[html.index("// [RADAR] N1 (c), r30"):html.index("setTimeout(kvLoad")] + \
        html[html.index("// [RADAR] N1 (a), r30"):html.index("function renderDV(D)")]
    assert not re.search(r"#[0-9a-fA-F]{3,6}\b", bloc), "culori scrise direct în blocurile noi"
    src = (APP / "pariuai" / "radar_tranzactii.py").read_text(encoding="utf-8")
    assert "LIMIT 200" not in src
    rk = (APP / "pariuai" / "radar_carduri.py").read_text(encoding="utf-8")
    assert "INSERT" not in rk and "UPDATE" not in rk and "?mode=ro" in rk
    ok("ruta /api/radar/carduri, insignele kVer / trzW, nicio funcție JS dublă, fără culori scrise direct, fără LIMIT 200, numai citire")


if __name__ == "__main__":
    try:
        for t in (test_fereastra_peste_200, test_fereastra_sub_200_identic, test_carduri_adevar_stiut,
                  test_carduri_prinde_abaterile, test_carduri_amprenta_si_citire, test_ruta_si_pagina):
            t()
    finally:
        for s in STORES:
            try:
                s.conn.close()
            except Exception:
                pass
        TMPO.cleanup()
    print(f"OK — {len(PASSED)} verificări trecute (test_radar_27)")
