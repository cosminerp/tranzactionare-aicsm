"""Mandatul 11 §4B: cele trei conturi virtuale (actual / scanare extinsă / plafon 60 cu același risc agregat)."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np
import pandas as pd

from pariuai import comparatie_m11 as cm


class _S:
    def __init__(self):
        self.con = sqlite3.connect(":memory:")
        self.path = ":memory:"

    def execute(self, q, a=()):
        self.con.execute(q, a); self.con.commit()

    def query(self, q, a=()):
        return self.con.execute(q, a).fetchall()


def _date(n=80, bare=400, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    syms = [f"S{i:03d}/USD" for i in range(n)]
    for j, s in enumerate(syms):
        px = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, bare)))  # piețe independente: corelații mici
        for k in range(bare):
            rows.append((k * 3_600_000, s, px[k] * 1.002, px[k] * 0.998, px[k]))
    return syms, pd.DataFrame(rows, columns=["ts", "symbol", "h", "l", "c"])


def _cand(syms, n, ts):
    return pd.DataFrame({"symbol": syms[:n], "semnal": 0.6, "consens": 4, "atr_pct": 0.01, "vol24": 0.02,
                         "e_net_pb": np.linspace(50, 10, n), "meta": 1.0, "cost_frac": 0.002, "max_levier": 5, "ts": ts})


S = {"prag_semnal": 0.35, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 100.0, "stop_total_pct": 100.0,
     "max_pozitii": 30, "levier_global": 50, "tinere_max_bare": 24, "orizont_bare": 6, "stop_mult": 1.0}


def test_plafon_si_acelasi_risc_agregat():
    syms, candles = _date()
    st = _S()
    m = cm.ConturiM11(st)
    ts = int(candles["ts"].max())
    bar = candles[candles["ts"] == ts]
    ext = _cand(syms, 70, ts)
    old = _cand(syms, 20, ts)
    r = m.pas(ts, ext, old, ext, old, bar, candles, S, {}, 1.0)
    assert r["A_actual"]["deschise"] == 20                 # doar ce vedea regula veche
    assert r["B_scanare"]["deschise"] == 30                # scanarea extinsă, plafonul 30 se atinge
    assert "număr maxim de poziții atins" in r["B_scanare"]["refuzuri"]   # #31 refuzat cu motiv
    assert r["C_plafon60"]["deschise"] > 30                # plafonul nominal mai mare
    risc = {c: sum(x[0] for x in st.query("SELECT risc FROM m11_pozitii WHERE cont = ?", (c,))) for c in cm.CONTURI}
    assert risc["C_plafon60"] <= risc["B_scanare"] * 1.0001 + 1e-6   # același buget agregat: poziții mai mici
    # fiecare poziție în plus știe de ce ar fi blocat-o regula veche
    bl = dict(st.query("SELECT blocata_vechi, COUNT(*) FROM m11_pozitii WHERE cont = 'C_plafon60' GROUP BY blocata_vechi"))
    assert bl.get(None, 0) == 20 and sum(v for k, v in bl.items() if k) == r["C_plafon60"]["deschise"] - 20


def test_idempotent_si_raport():
    syms, candles = _date(n=40)
    st = _S()
    m = cm.ConturiM11(st)
    ts = int(candles["ts"].max())
    bar = candles[candles["ts"] == ts]
    ext = _cand(syms, 35, ts)
    m.pas(ts, ext, ext.head(10), ext, ext.head(10), bar, candles, S, {}, 1.0)
    n = st.query("SELECT COUNT(*) FROM m11_pozitii")[0][0]
    assert m.pas(ts, ext, ext, ext, ext, bar, candles, S, {}, 1.0) == {"sarit": "bara deja procesată"}
    assert st.query("SELECT COUNT(*) FROM m11_pozitii")[0][0] == n     # fără dubluri la repornire
    # bara următoare: o piață atinge stopul (minimul barei sub stop) → închisă cu motivul „stop”
    p = st.query("SELECT symbol, stop FROM m11_pozitii WHERE cont = 'B_scanare' LIMIT 1")[0]
    b2 = bar.assign(ts=ts + 3_600_000)
    b2.loc[b2["symbol"] == p[0], "l"] = p[1] * 0.99
    gol = ext.head(0)
    m.pas(ts + 3_600_000, gol, gol, ext, ext, b2, candles, S, {}, 1.0)
    assert st.query("SELECT motiv FROM m11_inchise WHERE cont = 'B_scanare' AND symbol = ?", (p[0],))[0][0] == "stop"
    rap = cm.raport(st.con)
    assert rap["pornit"] and set(rap["conturi"]) == set(cm.CONTURI)
    for c in rap["conturi"].values():
        for k in ("net_usd", "cost_usd", "rotatie_usd", "scadere_max_usd", "pozitii_simultane_max", "pozitii_simultane_mediana",
                  "concentrare_max", "ar_fi_fost_blocate_de_regula_veche"):
            assert k in c
    assert "efect_scanare_usd" in rap and "efect_plafon_usd" in rap


def test_nu_forteaza_tranzactii():
    syms, candles = _date(n=10)
    st = _S()
    m = cm.ConturiM11(st)
    ts = int(candles["ts"].max())
    gol = _cand(syms, 0, ts)
    r = m.pas(ts, gol, gol, gol, gol, candles[candles["ts"] == ts], candles, S, {}, 1.0)
    assert all(v["deschise"] == 0 for v in r.values())


def test_oglinda_invatare_24h():
    """Contul D: aceeași intrare de învățare ca motorul, ținută 24 h cu stop de 2 ori mai larg; pereche cu rezultatul real."""
    syms, candles = _date(n=5)
    st = _S()
    st.execute("CREATE TABLE trades (id INTEGER PRIMARY KEY AUTOINCREMENT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, "
               "entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT)")
    m = cm.ConturiM11(st)
    H = 3_600_000
    t0 = int(candles["ts"].max()) - 30 * H
    px = float(candles[(candles["ts"] == t0) & (candles["symbol"] == syms[0])]["c"].iloc[0])
    st.execute("INSERT INTO trades (symbol, side, size, entry_ts, entry, stop, exit_ts, exit, pnl, mode, why) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
               (syms[0], "long", 1.0, t0 + H + 60_000, px, px * 0.97, t0 + 7 * H, px * 0.99, -1.5, "simulare", "[învățare] LONG test"))
    gol = _cand(syms, 0, t0)
    for k in range(0, 27):
        T = t0 + k * H
        bar = candles[candles["ts"] == T]
        r = m.pas(T, gol, gol, gol, gol, bar, candles, S, {}, 1.0)
        if k == 0:
            assert r["D_invatare_24h"]["oglindite"] == 1, r
        if k == 1:
            assert r["D_invatare_24h"]["oglindite"] == 0, "aceeași intrare nu se oglindește de două ori"
    p_ = st.query("SELECT stop, intrare FROM m11_pozitii WHERE cont = 'D_invatare_24h'")
    inch = st.query("SELECT motiv, ts_iesire FROM (SELECT motiv, t1 AS ts_iesire FROM m11_inchise WHERE cont = 'D_invatare_24h')")
    assert not p_ and inch and inch[0][0] in ("timp expirat", "stop"), (p_, inch)
    if inch[0][0] == "timp expirat":
        assert inch[0][1] - (t0 + H + 60_000) >= 24 * H - H, "ținută 24 h"
    st.execute("CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT, suma_usd REAL, trade_id INTEGER, nota TEXT)")
    for tip, s in (("pnl_realizat", -1.0), ("comision_intrare", -0.25), ("comision_iesire", -0.25)):
        st.execute("INSERT INTO jurnal_contabil (ts, mod, tip, suma_usd, trade_id) VALUES (0, 'simulare', ?, ?, 1)", (tip, s))
    rap = cm.raport(st.con)
    assert rap["invatare_24h_pereche"]["intrari"] == 1 and rap["invatare_24h_pereche"]["real_6h_usd"] == -1.5, rap.get("invatare_24h_pereche")
    assert "D_invatare_24h" in rap["conturi"]


def test_motor():
    """Calea reală din motor: decizia barei, candidații cu filtrele producției, pasul celor trei conturi, fără eroare."""
    import os
    import tempfile
    os.environ["PARIUAI_DATA"] = tempfile.mkdtemp(prefix="pariuai_m11_")
    from pariuai import config, features
    from pariuai.engine import Engine
    from pariuai.exchange import SyntheticExchange
    from pariuai.store import Store
    config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 6, "prag_semnal": 0.15, "pornit": True,
                 "mod": "simulare"})
    ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
    ex.cursor = 1200
    eng = Engine(exchange=ex, store=Store(os.path.join(os.environ["PARIUAI_DATA"], "m11.db")), fast_test=True)
    eng.news.fetch_rss = lambda: []
    eng.load_markets(); eng.update_candles()
    eng.train("(test)")
    candles = eng.recent_candles()
    rows = features.latest_rows(eng.build_features(candles, with_target=False)).dropna(subset=["vol24"])
    newest = int(rows["ts"].max())
    top = list(rows["symbol"])
    voices = eng.brain.voices(rows, {}, {})
    decided = eng._economic(eng.brain.decide(voices, eng.s["orizont_bare"], None), newest)
    r = eng._m11_pas(decided, voices, top, candles, newest)
    assert "eroare" not in r and set(r) == set(cm.CONTURI) | set(cm.OGLINDA), r
    c = eng._m11_candidati(decided)
    assert {"meta", "cost_frac", "max_levier"} <= set(c.columns)
    assert eng._m11_pas(decided, voices, top, candles, newest) == {"sarit": "bara deja procesată"}


if __name__ == "__main__":
    for f in (test_plafon_si_acelasi_risc_agregat, test_idempotent_si_raport, test_nu_forteaza_tranzactii, test_oglinda_invatare_24h, test_motor):
        f()
        print("OK", f.__name__)
    print("TOATE CELE 5 VERIFICĂRI AU TRECUT")
