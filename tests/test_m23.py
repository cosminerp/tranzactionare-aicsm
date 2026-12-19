"""M23 — verificări izolate (SQLite temporar, fără rețea, fără chei, fără bani).

1. Tipul M15 vine din intenția legată prin trade_id (un „avantaj” nu mai apare ca „învățare” în radar).
2. E_net se salvează numeric, nerotunjit, cu descompunerea (mișcare / taxe / spread / finanțare).
3. Radarul generațiilor: universul și selecția nu depind de rezultat (schimbat, șters, nul) — amprentă identică.
4. Referința M21 rămâne urmărită, în conturi și eligibilă cu 4 și 5 modele; un concurent retras își termină pozițiile.
5. Brațul opt-in m23_stop_semnal_nou: 5 refuzuri după stop, 5 admiteri după bara nouă, alt activ admis, fără dubluri.
"""
import os
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

TMP = tempfile.mkdtemp(prefix="pariuai_m23_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import portofoliu_m15 as m  # noqa: E402
from pariuai import radar_generatii as gen  # noqa: E402
from pariuai import radar_tranzactii as rad  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.risk import RiskGate  # noqa: E402
from pariuai.store import Store  # noqa: E402

# [M37] Testele de aici verifică regulile de intrare cu avantaj; premisa lor este o direcție deja dovedită.
# (Fără dovadă pozitivă, portofoliul deschide numai exerciții echilibrate — verificat în test_portofoliu_m35.py.)
from pariuai.portofoliu_m15 import Coordonator as _Coordonator_m37  # noqa: E402
_Coordonator_m37._dovada_directie = lambda self, e, s: {"dovedit": True, "motiv": "premisa testului"}

H = 3_600_000
OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


class Motor:
    n = 0

    def __init__(self):
        Motor.n += 1
        self.db = Path(TMP) / f"m23_{Motor.n}.db"
        self.store = Store(str(self.db))
        (Path(TMP) / "simulare.json").unlink(missing_ok=True)      # fiecare motor cu brokerul lui (fișierul e comun în TMP)
        self.paper = self.broker = PaperBroker(self.store, 10000)
        self.s = dict(mod="simulare", profil_m15=True, pornit=True, stop_total_pct=10., stop_zilnic_pct=3.,
                      risc_pe_tranzactie_pct=1., levier_global=3, max_pozitii=32, orizont_bare=6, stop_mult=1.)
        self.state, self.external, self.markets, self.tickers = {}, {}, [], {}
        self.bar_ms = H
        self.say = lambda *a, **kw: None
        self.coord = m.Coordonator(self)

    def _hedge_book(self):
        return {}

    def _profil_m15(self):
        return True

    def _agent_executie(self, *a, **kw):
        pass

    def run(self, sym, en, t, why, extra=None):
        self.tickers[sym] = dict(bid=99.99, ask=100.01, mid=100., ts=time.time(), vol24=5e6, funding=0.)
        row = dict(symbol=sym, ts=t, semnal=-.1, vol24=.01, atr_pct=.01, e_long_pb=-50., e_short_pb=en)
        row.update(extra or {})
        d = pd.DataFrame([row])
        candles = pd.DataFrame(dict(symbol=sym, ts=np.arange(400) * H,
                                    c=100 * np.exp(np.cumsum(np.random.default_rng(42).normal(0, .01, 400)))))
        gate = RiskGate({**self.s, "max_pozitii": 100}, self.paper.equity({}), 10000, 10000)
        return self.coord.ruleaza(d, candles, gate, {}, why)


# ---------- 1 + 2: tipul real și E_net nerotunjit ----------
T = int(time.time() * 1000) // H * H
a = Motor()
sym = "ZETA/USD:USD"
desc = {"m23_e_long": -50.123456, "m23_e_short": 12.345678, "m23_miscare_pb": -31.0, "m23_taxe_pb": 16.0,
        "m23_spread_pb": 2.0, "m23_finantare_long_pb": -0.654322}
with patch("time.time", return_value=(T - 3 * H + 10000) / 1000):
    a.run(sym, 12.345678, T - 4 * H, "bara", desc)
pos = a.paper.positions.get(sym) or {}
r = rad.tranzactii_azi(a.store, now_ms=T, preturi={sym: 100.0})
rz = r["rezumat"]
check("radarul ia tipul din intenția M15 (trade_id): avantajul e „peste prag”, nu „învățare”",
      rz["peste_prag"] == 1 and rz["invatare"] == 0 and r["randuri"][0]["tip"] == "avantaj", str({k: rz[k] for k in ("n", "invatare", "peste_prag")}))
row = a.store.conn.execute("SELECT trade_id, tip, e_net, miscare_pb, taxe_pb, spread_pb, finantare_pb FROM m23_enet").fetchone()
check("E_net nerotunjit salvat cu descompunerea, legat de tranzacție",
      row is not None and row[0] == pos.get("trade_id") and row[1] == "avantaj" and abs(row[2] - 12.345678) < 1e-12
      and abs(row[3] - 31.0) < 1e-12 and row[4] == 16.0 and row[5] == 2.0 and abs(row[6] - 0.654322) < 1e-12, str(row))
a.store.conn.close()

# ---------- 3: selecția radarului nu depinde de rezultat ----------
t0 = 20000 * 24 * H


class S:
    def __init__(self, viitor):
        self.x = []
        for j in [-6, 0, 6]:
            for i, s_ in enumerate("ABCDE"):
                if j == -6:
                    px = 96 + i * 2
                elif j == 0:
                    px = 100
                else:
                    px = viitor.get(s_, 100 + i) if isinstance(viitor, dict) else 100 + i
                    if px == "sters":
                        continue
                self.x.append(dict(ts=t0 + j * H, symbol=s_, mark=px, spread=.0002, funding=0., vol24=1e6))

    def df(self, sql, *a_):
        if "MAX(ts)" in sql:
            return pd.DataFrame([dict(m=t0 + 6 * H)])
        if "candles" in sql:
            return pd.DataFrame(self.x).rename(columns={"mark": "c"})[["ts", "symbol", "c"]]
        return pd.DataFrame(self.x)


def selectie(viitor):
    b, _ = gen._baza(S(viitor), t0)
    sc = b[["ts", "symbol"]].assign(scor=b["impuls6"].to_numpy())
    ev = gen._evalueaza(b, sc, 1)
    return list(b.symbol), ev["sha_selectie"], ev["fara_rezultat"]


baza0 = selectie({})
variante = {"A zero (100)": {"A": 100}, "A schimbat (101)": {"A": 101}, "A șters": {"A": "sters"}, "A nul": {"A": None}}
rez = {k: selectie(v) for k, v in variante.items()}
check("universul și selecția (amprenta) identice la rezultat schimbat / zero / șters / nul",
      all(x[0] == baza0[0] and x[1] == baza0[1] for x in rez.values()), str({k: (v[0], v[1]) for k, v in rez.items()} | {"baza": baza0[:2]}))
check("rezultatul absent e numărat, nu elimină candidatul", rez["A șters"][2] >= 0 and "A" in rez["A șters"][0])

# ---------- 4: referința M21 rămâne urmărită (proba_referinta23 --strict) + concurent retras ----------
from pariuai import emitent_m21 as em, portofoliu_m21 as pm, registru_m21 as rg  # noqa: E402

with tempfile.TemporaryDirectory() as d:
    e = em.Emitent(Path(d))
    con = rg.deschide(e.db)
    try:
        TT = 21000 * 24 * rg.H
        ids, out = [], []
        for n in range(5):
            t = TT - (35 - 7 * n) * 24 * rg.H
            ids.append(rg.cohorta(con, dict(sha_model="demo" + str(n), sha_cod=em.cm.sha_cod(), sha_flux=em.sha_flux(), configuratie={},
                                            inghetat_la_ms=t), e.man))
            if n == 0:
                pm.desemneaza_referinta(Path(d), ids[0], "prima", t)
            slot = TT + n * 24 * rg.H
            e.jurnal_termen(con, slot, slot, {}, dict(emise=0), "onorat")
            jour = rg.termene(con, slot)[-1]
            ref = pm.citeste_referinta(Path(d))["cohorta"]
            out.append(ref == ids[0] and ref in e.conturi(con) and ref in jour["cohorte_eligibile"])
        check("referința rămâne în conturi și eligibilă cu 1–5 modele (proba_referinta23 --strict)", all(out), str(out))
        urm = [c["id"] for c in e._cohorte_urmarite(con)]
        check("se urmăresc referința + ultimele 3 cohorte, fără cohorte incompatibile", urm == [ids[0]] + ids[-3:], str(urm))
        retras = ids[1]
        # poziție deschisă în contul concurentului retras, scadentă în trecut; o cotație validă după scadență
        sc = TT + 10 * rg.H
        ct = pm.Cont(Path(d), retras)
        k = ct._con()
        v0 = pm.VARIANTE[0]
        k.execute("INSERT INTO tranz21 VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (v0, sc - 24 * rg.H, "PF_XBTUSD", "intrare", 0.01, 100.0, 100.0, 0.0, 0.0,
                                                                         sc - 24 * rg.H, "k", "test"))
        k.execute("INSERT INTO scad21 VALUES (?,?,?,?,?)", (v0, "PF_XBTUSD", sc - 24 * rg.H, sc, "k"))
        k.close()
        con.execute("INSERT INTO inst21 (ts, simbol, bid, ask, sursa) VALUES (?,?,?,?,?)", (sc + 5000, "PF_XBTUSD", 101.0, 101.1, "test"))
        con.commit()
        e.ceas = lambda: sc + rg.TOLERANTA_COTATIE_MS + 60_000
        liq = e.conturi_in_lichidare(con)
        rez = e.pas_conturi(con, lambda *a: [])
        k = ct._con()
        ramas = pm.Cont.pozitii(k, v0)
        k.close()
        check("concurentul retras nu mai emite, dar poziția lui deschisă se închide la scadența proprie (independent de eligibilitate)",
              retras not in urm and retras in liq and rez.get(retras, {}).get("lichidare") and not ramas, f"{list(liq)} {rez.get(retras)} {ramas}")
    finally:
        con.close()

# ---------- 4b: indicatorul ușor al supravegherii ----------
with tempfile.TemporaryDirectory() as d:
    e = em.Emitent(Path(d))
    con = rg.deschide(e.db)
    try:
        TT = 21000 * 24 * rg.H
        c0 = rg.cohorta(con, dict(sha_model="x", sha_cod=em.cm.sha_cod(), sha_flux=em.sha_flux(), configuratie={}, inghetat_la_ms=TT - 24 * rg.H), e.man)
        pm.desemneaza_referinta(Path(d), c0, "prima", TT - 24 * rg.H)
        e.jurnal_termen(con, TT, TT, {}, dict(emise=0), "onorat")
        con.commit()
        i1 = rg.indicator(e.db, TT + 60_000)
        con.execute("INSERT INTO inst21 (ts, simbol, bid, ask, sursa) VALUES (?,?,?,?,?)", (TT + 30_000, "PF_XBTUSD", 1.0, 1.1, "t"))
        con.commit()
        i2 = rg.indicator(e.db, TT + 60_000)
        rg._scrie(con, "INSERT INTO lipsa21 VALUES (?,?,?,?,?,?,?,?)", ("k1", c0, TT, 6, "s", "PF_XBTUSD", "{}", "x")) \
            if hasattr(rg, "_scrie") else con.execute("INSERT INTO lipsa21 VALUES (?,?,?,?,?,?,?,?)", ("k1", c0, TT, 6, "s", "PF_XBTUSD", "{}", "x"))
        con.commit()
        i3 = rg.indicator(e.db, TT + 60_000)
        sv = rg.supraveghere(e.db, TT + 60_000, pornit_la_ms=TT - rg.H)
    finally:
        con.close()
check("indicator: fără cotație → „învechit”; termen onorat fără predicții/abțineri → „neconfirmat”; cu abținere explicită → „ok”",
      i1["stare"] == "învechit" and i2["stare"] == "neconfirmat" and i3["stare"] == "ok" and i3["referinta"] == c0 and i3["versiune_flux"],
      f"{i1['stare']} {i2['stare']} {i3['stare']}")
check("supravegherea publică indicatorul la fiecare ciclu", sv.get("indicator", {}).get("stare") == "ok", str(sv.get("indicator")))

# ---------- 5: brațul opt-in m23_stop_semnal_nou ----------
mm = Motor()
syms = ["S" + str(i) + "/USD:USD" for i in range(5)]
mm.s["m23_stop_semnal_nou"] = True
with patch("time.time", return_value=(T - 3 * H + 10000) / 1000):
    for s_ in syms:
        mm.run(s_, 12, T - 4 * H, "bara")
ok_open = all(s_ in mm.paper.positions for s_ in syms)
with patch("time.time", return_value=(T + 1000) / 1000):
    for s_ in syms:
        p = mm.paper.positions[s_]
        mm.coord.exclude_dupa_stop(s_, p)
        mm.paper.close(s_, p["stop"], "stop-loss", spread=.0002)
    mm.coord = m.Coordonator(mm)                       # coordonator reconstruit: memoria în proces nu ajută
    for s_ in syms:
        mm.run(s_, 12, T - H, "iesire")
    refuzate = all(s_ not in mm.paper.positions for s_ in syms)
    mm.run("NOU/USD:USD", 12, T - H, "iesire")
    alt = "NOU/USD:USD" in mm.paper.positions
with patch("time.time", return_value=(T + H + 1000) / 1000):
    for s_ in syms:
        mm.run(s_, 12, T, "bara")
    admise = all(s_ in mm.paper.positions for s_ in syms)
    mm.run(syms[0], 12, T, "bara")
    n_tr = mm.store.conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0]
    teze = mm.store.conn.execute("SELECT COUNT(DISTINCT bara_ts) FROM m15_intentii WHERE simbol = ? AND stare = 'executat'", (syms[0],)).fetchone()[0]
check("braț stop: 5 refuzuri după stop, 5 admiteri pe bara nouă, alt activ admis, fără dubluri (11 tranzacții)",
      ok_open and refuzate and alt and admise and n_tr == 11, f"{ok_open} {refuzate} {alt} {admise} {n_tr}")
check("reintrarea are teză nouă (altă bară de decizie), nu doar altă etichetă", teze == 2, str(teze))
mm.store.conn.close()
m2 = Motor()
check("brațul stop e implicit oprit (setare absentă)", not m2.s.get("m23_stop_semnal_nou", False))
m2.store.conn.close()

# ---------- 6: poziția orfană (UNI #214) — compensare justificată, registru = numerar; fără preț → blocaj economic ----------
mo = Motor()
with patch("time.time", return_value=(T - 3 * H) / 1000):
    mo.run("UNI/USD:USD", 12, T - 4 * H, "bara")
tid = mo.paper.positions["UNI/USD:USD"]["trade_id"]
mo.paper.positions.pop("UNI/USD:USD")              # pierdută din broker, rândul din trades rămâne deschis
mo.paper._persist()
check("orfana e detectată (tabel deschis, absentă din broker)", [o["id"] for o in mo.paper.orfane()] == [tid])
fara = mo.paper.compenseaza_orfane(lambda sym, ts: None)
check("fără preț: rămâne nereconciliată, nimic scris", fara["nereconciliate"] == [tid] and not fara["compensate"]
      and mo.store.conn.execute("SELECT exit_ts FROM trades WHERE id = ?", (tid,)).fetchone()[0] is None)
mo._m23_orfane = fara
with patch("time.time", return_value=(T - 2 * H) / 1000):
    st = mo.run("ALT/USD:USD", 12, T - 3 * H, "bara")
check("cu poziții nereconciliate: intrarea economică (avantaj) e refuzată", "ALT/USD:USD" not in mo.paper.positions
      and st["refuzuri"].get("M23: poziții nereconciliate → fără intrări economice", 0) == 1, str(st["refuzuri"]))
cu = mo.paper.compenseaza_orfane(lambda sym, ts: 101.0)
rec = mo.paper.reconciliaza(salveaza=False)
row = mo.store.conn.execute("SELECT exit, reason FROM trades WHERE id = ?", (tid,)).fetchone()
check("compensată: închisă la prețul orar de atunci, cu registru = numerar", cu["compensate"] and cu["compensate"][0]["id"] == tid
      and row == (101.0, "orfană: compensare M23") and rec.get("ok") is not False and not mo.paper.orfane(), f"{cu} {rec} {row}")
mo.store.conn.close()

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
