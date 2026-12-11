"""Mandatul 11 §4B (sesiunea principală, 11.12.2026): trei conturi virtuale pe datele stației, la ACELAȘI capital (10.000
USD), aceleași prețuri (închiderea barei), aceleași costuri și aceleași filtre ca producția (prag, consens, cost × 2,
ordinea după E_net). Separă efectul scanării de efectul plafonului:

  A „actual”    semnalul fără vocea Kronos în afara primelor 30 de piețe după lichiditate (cum era înainte de serviciul
                de pe placă), plafon de 30 de poziții. Controlul corelației e cel reparat (§3) în toate trei conturile:
                reparația e o regulă de siguranță, nu face parte din comparație;
  B „scanare”   semnalul complet (Kronos pe toate piețele eligibile), corelații pentru toți candidații, plafon 30;
  C „plafon”    ca B, dar plafon nominal de 60 de poziții, cu ACELAȘI buget de risc agregat (30 × riscul pe tranzacție):
                mai multe poziții înseamnă poziții mai mici, nu risc mai mare.

  D „învățare 24 h” (11.12, analiza pierderilor) — OGLINDA intrărilor de învățare ale motorului: aceleași piețe, aceeași
                latură, aceeași mărime și același preț de intrare, dar ținute 24 h (nu 6 h), cu stopul de 2 ori mai larg și fără
                ieșire la schimbarea semnalului. Comparația e pereche, intrare cu intrare, cu rezultatul real (`trades`).
                Contrafactualul pe 46 de intrări (6 zile) dădea +43 pb / intrare ținut 24 h față de −59 pb real: ipoteză, nu dovadă.

Fiecare poziție deschisă în B sau C reține dacă regula veche (A) ar fi blocat-o și din ce motiv (poate fi alt filtru decât
plafonul). Nu se forțează tranzacții ca să se umple locuri. Ieșiri: stopul (pe maximul/minimul barei), inversarea
semnalului sau ținerea maximă din setări. Fundingul nu e încă reconciliat aici: e IZOLAT (nu intră în net) și marcat.
Totul e simulare; limitele pentru bani reali rămân ale proprietarului. Intrările de învățare nu intră (alt flux)."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

from .risk import RiskGate, correlations, corelatii_pentru_dimensionare, stop_distance

FEE, SLIP = 0.0005, 0.0003
CAPITAL = 10_000.0
OGLINDA = {"D_invatare_24h": {"tinere": 24, "stop_x": 2.0}}
CONTURI = {"A_actual": {"semnal": "vechi", "corelatie": "toti", "plafon": 30},
           "B_scanare": {"semnal": "extins", "corelatie": "toti", "plafon": 30},
           "C_plafon60": {"semnal": "extins", "corelatie": "toti", "plafon": 60}}
SCHEMA = """
CREATE TABLE IF NOT EXISTS m11_pozitii (cont TEXT, symbol TEXT, side INTEGER, intrare REAL, unitati REAL, stop REAL, t0 INTEGER, risc REAL,
  notional REAL, blocata_vechi TEXT, PRIMARY KEY (cont, symbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m11_inchise (cont TEXT, symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER, intrare REAL, iesire REAL, notional REAL,
  pnl_usd REAL, cost_usd REAL, motiv TEXT, blocata_vechi TEXT, PRIMARY KEY (cont, symbol, t0)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m11_bare (cont TEXT, ts INTEGER, numerar REAL, capital REAL, pozitii INTEGER, candidati INTEGER, deschise INTEGER,
  refuzuri TEXT, PRIMARY KEY (cont, ts)) WITHOUT ROWID;
"""


def semnal_fara_kronos_extins(decided: pd.DataFrame, voices: pd.DataFrame, w: dict, top30: set, calib: float, horizon: int) -> pd.DataFrame:
    """Semnalul pe care l-ar fi dat motorul dacă vocea Kronos ar fi existat numai pe primele 30 de piețe (regula veche).
    Delta din media ponderată (`brain._combina`, aceeași funcție ca decizia) se aplică semnalului decis, deci ordinea
    din context, când e aplicată, rămâne."""
    from .brain import _combina
    v = voices.set_index("symbol").reindex(decided["symbol"]).reset_index()
    vo = v.copy()
    vo.loc[~vo["symbol"].isin(top30), "kronos"] = 0.0
    _, _, c_full, _ = _combina(v.fillna(0.0), w)
    _, _, c_old, agree_old = _combina(vo.fillna(0.0), w)
    d = decided.copy().reset_index(drop=True)
    delta = (c_old - c_full).to_numpy()
    d["semnal"] = (pd.to_numeric(d["semnal"], errors="coerce").to_numpy() + delta).clip(-1, 1)
    d["consens"] = agree_old.to_numpy()
    if "mag" in d and "vol24" in d:
        d["miscare_asteptata"] = d["semnal"].abs() * d["mag"] * d["vol24"].fillna(0.01) * np.sqrt(horizon) * 0.5 * calib
    return d


class ConturiM11:
    def __init__(self, store):
        self.store = store
        for q in [x for x in SCHEMA.split(";") if x.strip()]:
            store.execute(q)

    def _poz(self, cont):
        return {r[0]: {"side": r[1], "intrare": r[2], "unitati": r[3], "stop": r[4], "t0": r[5], "risc": r[6], "notional": r[7], "vechi": r[8]}
                for r in self.store.query("SELECT symbol, side, intrare, unitati, stop, t0, risc, notional, blocata_vechi FROM m11_pozitii WHERE cont = ?", (cont,))}

    def _numerar(self, cont):
        r = self.store.query("SELECT numerar FROM m11_bare WHERE cont = ? ORDER BY ts DESC LIMIT 1", (cont,))
        return float(r[0][0]) if r else CAPITAL

    def pas(self, ts: int, cand_ext: pd.DataFrame, cand_old: pd.DataFrame, dec_ext: pd.DataFrame, dec_old: pd.DataFrame,
            bar: pd.DataFrame, candles: pd.DataFrame, s: dict, spreads: dict, scale: float) -> dict:
        """Un pas pe bara închisă `ts` (idempotent: o bară deja procesată nu se reface). `cand_*` sunt candidații după
        ACELEAȘI filtre ca producția (prag, consens, cost × 2, meta-model > 0), în ordinea E_net, cu coloanele `meta` și
        `cost_frac`; `dec_*` sunt deciziile complete (pentru ieșirea la schimbarea direcției)."""
        if self.store.query("SELECT 1 FROM m11_bare WHERE ts = ? LIMIT 1", (int(ts),)):
            return {"sarit": "bara deja procesată"}
        hi = dict(zip(bar["symbol"], bar["h"]))
        lo = dict(zip(bar["symbol"], bar["l"]))
        cl = dict(zip(bar["symbol"], bar["c"]))
        thr = float(s["prag_semnal"])
        tinere = int(s.get("tinere_max_bare", 24))
        r_trade = float(s["risc_pe_tranzactie_pct"]) / 100.0 * float(scale)
        out = {}
        cand = {"vechi": cand_old, "extins": cand_ext}
        vechi_set = set(cand_old["symbol"])
        for cont, cfg in CONTURI.items():
            poz = self._poz(cont)
            numerar = self._numerar(cont)
            dsig = dec_ext if cfg["semnal"] == "extins" else dec_old
            sig = dict(zip(dsig["symbol"], pd.to_numeric(dsig["semnal"], errors="coerce").fillna(0.0)))
            # ieșiri: stop pe maximul / minimul barei, inversare, ținere maximă
            for sym, p in list(poz.items()):
                px = cl.get(sym)
                if px is None:
                    continue
                motiv, iesire = None, px
                if (p["side"] > 0 and lo.get(sym, px) <= p["stop"]) or (p["side"] < 0 and hi.get(sym, px) >= p["stop"]):
                    motiv, iesire = "stop", p["stop"]
                elif float(sig.get(sym, 0.0)) * p["side"] < -thr * 0.6:
                    motiv = "schimbare direcție"
                elif (int(ts) - int(p["t0"])) / 3_600_000 >= tinere:
                    motiv = "timp expirat"
                if motiv:
                    ex = iesire * (1 - p["side"] * (SLIP + spreads.get(sym, 0.0005) / 2))
                    pnl = p["side"] * (ex - p["intrare"]) * p["unitati"] - p["notional"] * FEE
                    cost = p["notional"] * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
                    numerar += pnl
                    self.store.execute("INSERT OR REPLACE INTO m11_inchise VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                       (cont, sym, p["side"], p["t0"], int(ts), p["intrare"], ex, p["notional"], pnl, cost, motiv, p["vechi"]))
                    self.store.execute("DELETE FROM m11_pozitii WHERE cont = ? AND symbol = ?", (cont, sym))
                    del poz[sym]
            capital = numerar + sum(p["side"] * (cl.get(sym, p["intrare"]) - p["intrare"]) * p["unitati"] for sym, p in poz.items())
            setari = {**s, "max_pozitii": cfg["plafon"]}       # riscul pe tranzacție al proprietarului, × aceeași scară ca producția
            gate = RiskGate(setari, capital, capital, max(capital, CAPITAL))
            c = cand[cfg["semnal"]]
            c = c[~c["symbol"].isin(list(poz))]
            book = {k: {"side": p["side"], "risk_usd": p["risc"], "notional": p["notional"]} for k, p in poz.items()}
            corr = (correlations(candles, list(c["symbol"].head(60)) + list(book)) if cfg["corelatie"] == "primii60"
                    else corelatii_pentru_dimensionare(candles, list(c["symbol"]), book))
            agregat = 30 * r_trade * capital                    # același buget de risc agregat pentru toate conturile
            plan = min(len(c) + len(poz), cfg["plafon"])
            r_poz = min(r_trade, agregat / max(plan, 1) / capital) if cfg["plafon"] > 30 else r_trade
            deschise, refuz = 0, {}
            for r in c.itertuples(index=False):
                sym = r.symbol
                side = int(np.sign(r.semnal))
                px = cl.get(sym)
                if not px or side == 0:
                    continue
                if len(book) >= cfg["plafon"]:
                    refuz["număr maxim de poziții atins"] = refuz.get("număr maxim de poziții atins", 0) + 1
                    continue
                if sum(b["risk_usd"] for b in book.values()) >= agregat - 1e-9:
                    refuz["buget de risc agregat"] = refuz.get("buget de risc agregat", 0) + 1
                    continue
                cf = float(getattr(r, "cost_frac", 0.0) or 0.0)
                mult = (r_poz / r_trade if r_trade else 1.0) * float(scale) * float(getattr(r, "meta", 1.0) or 1.0)
                res = gate.size(sym, px, float(getattr(r, "atr_pct", 0.01) or 0.01), int(getattr(r, "max_levier", 50) or 50), book, corr,
                                side, mult, float(getattr(r, "vol24", 0) or 0), int(s.get("orizont_bare", 6)), cost_frac=cf)
                if res[0] == 0:
                    refuz[res[1]] = refuz.get(res[1], 0) + 1
                    continue
                units, lev, sd = res
                intr = px * (1 + side * (SLIP + spreads.get(sym, 0.0005) / 2))
                notional = units * px
                risc = notional * (sd + cf)
                vechi = None
                if cont != "A_actual":
                    if sym not in vechi_set:
                        vechi = "regula veche: semnalul fără Kronos pe toate piețele nu trecea filtrele"
                    elif len(book) >= 30:
                        vechi = "regula veche: plafonul de 30 de poziții"
                numerar -= notional * FEE
                self.store.execute("INSERT OR REPLACE INTO m11_pozitii VALUES (?,?,?,?,?,?,?,?,?,?)",
                                   (cont, sym, side, intr, units, intr * (1 - side * sd), int(ts), risc, notional, vechi))
                book[sym] = {"side": side, "risk_usd": risc, "notional": notional}
                deschise += 1
            self.store.execute("INSERT OR REPLACE INTO m11_bare VALUES (?,?,?,?,?,?,?,?)",
                               (cont, int(ts), numerar, capital, len(book), int(len(c)), deschise, json.dumps(refuz, ensure_ascii=False)))
            out[cont] = {"candidati": int(len(c)), "deschise": deschise, "pozitii": len(book), "refuzuri": refuz}
        out.update(self._oglinda(int(ts), hi, lo, cl, spreads))
        return out

    def _oglinda(self, ts: int, hi: dict, lo: dict, cl: dict, spreads: dict) -> dict:
        """Contul D: intrările de învățare ale motorului din ultima oră, ținute 24 h cu stop de 2 ori mai larg."""
        out = {}
        if not self.store.query("SELECT 1 FROM sqlite_master WHERE name = 'trades'"):
            return out
        for cont, cfg in OGLINDA.items():
            poz = self._poz(cont)
            numerar = self._numerar(cont)
            for sym, p in list(poz.items()):
                px = cl.get(sym)
                if px is None:
                    continue
                motiv, iesire = None, px
                if (p["side"] > 0 and lo.get(sym, px) <= p["stop"]) or (p["side"] < 0 and hi.get(sym, px) >= p["stop"]):
                    motiv, iesire = "stop", p["stop"]
                elif (ts - int(p["t0"])) / 3_600_000 >= cfg["tinere"]:
                    motiv = "timp expirat"
                if motiv:
                    ex = iesire * (1 - p["side"] * (SLIP + spreads.get(sym, 0.0005) / 2))
                    pnl = p["side"] * (ex - p["intrare"]) * p["unitati"] - p["notional"] * FEE
                    cost = p["notional"] * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
                    numerar += pnl
                    self.store.execute("INSERT OR REPLACE INTO m11_inchise VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                       (cont, sym, p["side"], p["t0"], ts, p["intrare"], ex, p["notional"], pnl, cost, motiv, p["vechi"]))
                    self.store.execute("DELETE FROM m11_pozitii WHERE cont = ? AND symbol = ?", (cont, sym))
                    del poz[sym]
            noi = self.store.query("SELECT id, symbol, side, size, entry, stop, entry_ts FROM trades WHERE why LIKE '[învățare]%' AND "
                                   "entry_ts > ? AND entry_ts <= ? ORDER BY entry_ts", (ts - 3_600_000, ts + 2 * 3_600_000))
            deschise = 0
            for tid, sym, side, size, entry, stop, ets in noi:
                sd = 1 if str(side).lower().startswith("l") else -1
                if sym in poz or not entry or not size:
                    continue
                if self.store.query("SELECT 1 FROM m11_inchise WHERE cont = ? AND blocata_vechi = ?", (cont, f"trade:{tid}")):
                    continue                                     # intrarea a fost deja oglindită și închisă (repornire)
                dist = abs(float(entry) - float(stop or entry * (1 - sd * 0.03)))
                st = float(entry) - sd * cfg["stop_x"] * dist
                notional = float(entry) * float(size)
                numerar -= notional * FEE
                self.store.execute("INSERT OR IGNORE INTO m11_pozitii VALUES (?,?,?,?,?,?,?,?,?,?)",
                                   (cont, sym, sd, float(entry), float(size), st, int(ets), notional * cfg["stop_x"] * dist / float(entry), notional,
                                    f"trade:{tid}"))
                poz[sym] = 1
                deschise += 1
            capital = numerar + sum(p["side"] * (cl.get(s, p["intrare"]) - p["intrare"]) * p["unitati"] for s, p in self._poz(cont).items())
            self.store.execute("INSERT OR REPLACE INTO m11_bare VALUES (?,?,?,?,?,?,?,?)",
                               (cont, ts, numerar, capital, len(self._poz(cont)), len(noi), deschise, "{}"))
            out[cont] = {"oglindite": deschise, "pozitii": len(self._poz(cont))}
        return out


def raport(con) -> dict:
    """Net absolut, cost, rotație, scăderea maximă, concentrarea, maximul și mediana pozițiilor simultane, oportunitățile
    suplimentare executabile și câte ar fi fost blocate de regula veche — pe fiecare cont, la același capital."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'm11_bare'").fetchone() is None:
        return {"pornit": False}
    out = {"pornit": True, "conturi": {}, "nota": ("simulare pe datele stației, aceleași prețuri și costuri; fundingul nu e încă "
                                                     "reconciliat aici și e izolat (nu intră în net); intrările de învățare nu intră")}
    for cont in list(CONTURI) + list(OGLINDA):
        b = pd.read_sql("SELECT ts, capital, pozitii, candidati, deschise FROM m11_bare WHERE cont = ? ORDER BY ts", con, params=(cont,))
        i = pd.read_sql("SELECT symbol, pnl_usd, cost_usd, notional, blocata_vechi, t1 FROM m11_inchise WHERE cont = ?", con, params=(cont,))
        if b.empty:
            continue
        cap = b["capital"]
        dd = float((cap - cap.cummax()).min())
        zi = i.assign(zi=i["t1"] // 86_400_000).groupby("zi")["pnl_usd"].sum() if len(i) else pd.Series(dtype=float)
        conc = (i.groupby("symbol")["notional"].sum() / i["notional"].sum()).max() if len(i) and i["notional"].sum() > 0 else None
        out["conturi"][cont] = {
            "bare": int(len(b)), "capital": round(float(cap.iloc[-1]), 2), "net_usd": round(float(cap.iloc[-1] - 10_000.0), 2),
            "net_realizat_usd": round(float(i["pnl_usd"].sum()), 2) if len(i) else 0.0, "cost_usd": round(float(i["cost_usd"].sum()), 2) if len(i) else 0.0,
            "inchise": int(len(i)), "rotatie_usd": round(float(i["notional"].sum()), 2) if len(i) else 0.0, "scadere_max_usd": round(dd, 2),
            "pozitii_simultane_max": int(b["pozitii"].max()), "pozitii_simultane_mediana": float(b["pozitii"].median()),
            "concentrare_max": None if conc is None else round(float(conc), 3), "net_pe_zi_usd": round(float(zi.mean()), 2) if len(zi) else None,
            "deschise_total": int(b["deschise"].sum()),
            "ar_fi_fost_blocate_de_regula_veche": int(i["blocata_vechi"].notna().sum()) + int(con.execute(
                "SELECT COUNT(*) FROM m11_pozitii WHERE cont = ? AND blocata_vechi IS NOT NULL", (cont,)).fetchone()[0])}
    # D: pereche cu rezultatul real al acelorași intrări (6 h, stopul normal)
    try:
        p = pd.read_sql("SELECT i.blocata_vechi AS t, i.pnl_usd AS d24, tr.pnl AS real FROM m11_inchise i JOIN trades tr ON "
                        "'trade:' || tr.id = i.blocata_vechi WHERE i.cont = 'D_invatare_24h' AND tr.exit_ts IS NOT NULL", con)
        if len(p):
            out["invatare_24h_pereche"] = {"intrari": int(len(p)), "real_6h_usd": round(float(p["real"].sum()), 2),
                                           "tinut_24h_usd": round(float(p["d24"].sum()), 2),
                                           "diferenta_usd": round(float((p["d24"] - p["real"]).sum()), 2),
                                           "mai_bun_24h_pct": round(float((p["d24"] > p["real"]).mean() * 100), 1)}
    except Exception:                                    # noqa: BLE001
        pass
    a, bsc, c = (out["conturi"].get(k, {}) for k in ("A_actual", "B_scanare", "C_plafon60"))
    if a and bsc:
        out["efect_scanare_usd"] = round(bsc.get("net_usd", 0) - a.get("net_usd", 0), 2)
    if bsc and c:
        out["efect_plafon_usd"] = round(c.get("net_usd", 0) - bsc.get("net_usd", 0), 2)
    return out
