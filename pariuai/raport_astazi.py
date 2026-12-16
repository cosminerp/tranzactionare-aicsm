"""Mandatul 13 §1 (sesiunea principală, 12.12.2026): „Astăzi” — de unde vine fiecare dolar.

Ferestre: ziua calendaristică Europe/Bucharest (de la 00:00 locală), ultimele 24 h, ultimele 7 zile, de la instalarea
buildului curent. Pentru fiecare: orele de capăt, ultima cotație folosită, capitalul inițial și final, fluxurile externe.

Diferența de capital din DOUĂ surse independente:
  A. instantaneele de capital ale motorului (`equity`, la minut, cu prețurile live ale motorului);
  B. registrul append-only (`jurnal_contabil`: numerarul) + variația evaluării pozițiilor deschise la capete
     (pozițiile reconstituite din `executii`, acoperirea din `acoperire`, marcate la prețul de marcare `inregistrari.mark`,
     altfel închiderea lumânării orare — sursa și vechimea prețului se publică).
Descompunerea lui B: realizat, comisioane intrare / ieșire, finanțare, acoperire (realizat, comision, finanțare), variația
pozițiilor deschise la început, a celor deschise în fereastră, ajustări. Spreadul și alunecarea (din `executii.cost_usd`)
sunt deja în prețurile de execuție: informativ, nu se scad a doua oară. Diferența A − B se publică la cent, cu motivul
(momentele instantaneelor ≠ capetele exacte, prețuri live ≠ marcaj). Lipsa unei mărci ⇒ acoperire și sumă provizorie.

Pe conturi: motorul (ordine normale), exercițiile de învățare, acoperirea, firma virtuală (pm_*), comparațiile în umbră (m11_*).
Comparatorul monedei: aceleași intrări, aceeași durată, aceleași costuri, direcție aleatoare, 1.000 de semințe reproductibile;
plus martorul selecției (piață aleatoare din setul eligibil al aceleiași ore). Numai citire."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "astazi-1"
FEE = 0.0005
TZ = ZoneInfo("Europe/Bucharest")
SEMINTE = 1000
SPECIALE = ("IOTX/USD:USD", "NATGAS/USD:USD", "ZIG/USD:USD")


def _t(con, n):
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def ferestre(acum: int, instalat_ms: int | None) -> dict:
    loc = datetime.fromtimestamp(acum / 1000, TZ)
    zi0 = int(loc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
    f = {"zi_calendaristica": (zi0, acum), "ultimele_24h": (acum - ZI, acum), "ultimele_7_zile": (acum - 7 * ZI, acum)}
    if instalat_ms:
        f["de_la_instalarea_buildului"] = (int(instalat_ms), acum)
    return f


# ---------------------------------------------------------------- prețuri
class Preturi:
    def __init__(self, con, simboluri, jos, sus):
        s = list(simboluri)
        self.m, self.c = {}, {}
        if not s:
            return
        q = ",".join("?" * len(s))
        if _t(con, "inregistrari"):
            M = pd.read_sql(f"SELECT symbol, ts, mark FROM inregistrari WHERE symbol IN ({q}) AND ts BETWEEN ? AND ? AND mark IS NOT NULL",
                            con, params=s + [jos - 6 * H, sus])
            self.m = {k: g.sort_values("ts") for k, g in M.groupby("symbol")}
        C = pd.read_sql(f"SELECT symbol, ts, c FROM candles WHERE symbol IN ({q}) AND ts BETWEEN ? AND ?", con, params=s + [jos - 6 * H, sus])
        self.c = {k: g.sort_values("ts") for k, g in C.groupby("symbol")}

    def la(self, sym, t):
        """(preț, sursa, vechime_min) la momentul t: marcajul ≤ t (cel mult 3 h), altfel închiderea ultimei lumânări închise."""
        g = self.m.get(sym)
        if g is not None:
            g2 = g[g["ts"] <= t]
            if len(g2) and t - int(g2["ts"].iloc[-1]) <= 3 * H:
                return float(g2["mark"].iloc[-1]), "marcaj", round((t - int(g2["ts"].iloc[-1])) / 60000, 1)
        g = self.c.get(sym)
        if g is not None:
            g2 = g[g["ts"] + H <= t]
            if len(g2):
                return float(g2["c"].iloc[-1]), "lumânare (închidere)", round((t - int(g2["ts"].iloc[-1]) - H) / 60000, 1)
        return None, "lipsă", None


# ---------------------------------------------------------------- pozițiile la un moment
def pozitii_la(con, t: int, mod="simulare") -> list:
    """Pozițiile motorului deschise la t: din `executii` (intrare / adăugare / ieșire); trades fără execuții: din `trades`."""
    E = pd.read_sql("SELECT ts, simbol, trade_id, faza, sens, cantitate, pret_executie FROM executii WHERE mod = ? AND trade_id IS NOT NULL "
                    "AND ts <= ? AND faza IN ('intrare', 'adaugare', 'reducere', 'iesire')", con, params=(mod, t)) if _t(con, "executii") else pd.DataFrame()
    out = {}
    for r in E.sort_values("ts").itertuples():
        p = out.setdefault(int(r.trade_id), {"symbol": r.simbol, "sens": int(r.sens), "unitati": 0.0, "cost": 0.0, "inchis": False})
        if r.faza in ("intrare", "adaugare"):
            p["unitati"] += float(r.cantitate)
            p["cost"] += float(r.cantitate) * float(r.pret_executie)
        elif r.faza == "reducere" and p["unitati"] > 0:          # [M16] reducere parțială: baza de cost medie rămâne
            f = max(0.0, 1 - float(r.cantitate) / p["unitati"])
            p["unitati"] *= f
            p["cost"] *= f
        else:
            p["inchis"] = True
    T = pd.read_sql("SELECT id, symbol, side, size, entry, entry_ts, exit_ts FROM trades WHERE mode = ? AND entry_ts <= ? AND "
                    "(exit_ts IS NULL OR exit_ts > ?)", con, params=(mod, t, t))
    res = []
    for r in T.itertuples():
        p = out.get(int(r.id))
        if p is None:                       # intrare dinaintea tabelului de execuții
            res.append({"trade_id": int(r.id), "symbol": r.symbol, "sens": 1 if str(r.side).startswith("l") else -1,
                        "unitati": float(r.size), "intrare": float(r.entry), "sursa": "trades"})
        elif not p["inchis"] and p["unitati"] > 0:
            res.append({"trade_id": int(r.id), "symbol": p["symbol"], "sens": p["sens"], "unitati": p["unitati"],
                        "intrare": p["cost"] / p["unitati"], "sursa": "executii"})
    return res


def acoperire_la(con, t: int, mod="simulare") -> list:
    if not _t(con, "acoperire"):
        return []
    A = pd.read_sql("SELECT ts, symbol, delta, price FROM acoperire WHERE mode = ? AND ts <= ? ORDER BY ts", con, params=(mod, t))
    out = []
    for s, g in A.groupby("symbol"):
        u, a = 0.0, 0.0
        for d, px in zip(g["delta"], g["price"]):
            d, px = float(d), float(px)
            if u == 0 or np.sign(u) == np.sign(d):
                a = (a * abs(u) + px * abs(d)) / (abs(u) + abs(d))
                u += d
            else:
                nu = u + d
                if np.sign(nu) != np.sign(u) and nu != 0:
                    a = px
                u = nu
            if abs(u) < 1e-12:
                u, a = 0.0, 0.0
        if u:
            out.append({"symbol": s, "unitati": u, "intrare": a})
    return out


def evaluare(con, t, P: Preturi, mod="simulare") -> dict:
    poz, ac = pozitii_la(con, t, mod), acoperire_la(con, t, mod)
    tot, lipsa, det = 0.0, [], []
    for p in poz:
        px, src, age = P.la(p["symbol"], t)
        if px is None:
            lipsa.append(p["symbol"])
            continue
        v = p["sens"] * p["unitati"] * (px - p["intrare"])
        tot += v
        det.append({**p, "pret": px, "sursa_pret": src, "vechime_min": age, "evaluare_usd": v, "multiplicator": 1})
    for h in ac:
        px, src, age = P.la(h["symbol"], t)
        if px is None:
            lipsa.append(h["symbol"] + " (acoperire)")
            continue
        v = h["unitati"] * (px - h["intrare"])
        tot += v
        det.append({"tip": "acoperire", **h, "pret": px, "sursa_pret": src, "vechime_min": age, "evaluare_usd": v, "multiplicator": 1})
    return {"total": tot, "pozitii": det, "fara_pret": lipsa}


# ---------------------------------------------------------------- reconcilierea unei ferestre
def _numerar(con, t, mod="simulare"):
    r = con.execute("SELECT COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE mod = ? AND ts <= ?", (mod, int(t))).fetchone()
    return float(r[0])


def _equity(con, t, mod="simulare"):
    """Instantaneul de capital ≤ t (tabelul `equity` are ts în SECUNDE)."""
    r = con.execute("SELECT ts, equity FROM equity WHERE mode = ? AND ts <= ? ORDER BY ts DESC LIMIT 1", (mod, int(t // 1000))).fetchone()
    return (int(r[0]) * 1000, float(r[1])) if r else (None, None)


def reconciliere(con, jos: int, sus: int, mod="simulare") -> dict:
    J = pd.read_sql("SELECT ts, simbol, tip, suma_usd, trade_id FROM jurnal_contabil WHERE mod = ? AND ts > ? AND ts <= ?", con, params=(mod, jos, sus))
    simb = set(J["simbol"].dropna())
    simb |= {p["symbol"] for p in pozitii_la(con, jos, mod) + pozitii_la(con, sus, mod)}
    simb |= {h["symbol"] for h in acoperire_la(con, jos, mod) + acoperire_la(con, sus, mod)}
    P = Preturi(con, simb, jos, sus)
    e0, e1 = evaluare(con, jos, P, mod), evaluare(con, sus, P, mod)
    c0, c1 = _numerar(con, jos, mod), _numerar(con, sus, mod)
    pe_tip = J.groupby("tip")["suma_usd"].sum().round(6).to_dict()
    externe = {k: v for k, v in pe_tip.items() if k in ("capital_initial", "resetare")}
    ajust = {k: v for k, v in pe_tip.items() if k == "diferenta_neexplicata"}
    B0, B1 = c0 + e0["total"], c1 + e1["total"]
    ta, A0 = _equity(con, jos, mod)
    tb, A1 = _equity(con, sus, mod)
    dA = None if A0 is None or A1 is None else A1 - A0
    dB = (B1 - B0) - sum(externe.values())
    # contribuția pe simbol: registrul + variația evaluării (pozițiile deschise la început și cele noi)
    contrib = J[~J["tip"].isin(["capital_initial", "resetare"])].groupby("simbol")["suma_usd"].sum().to_dict()
    ev0 = {}
    for p in e0["pozitii"]:
        ev0[p["symbol"]] = ev0.get(p["symbol"], 0.0) + p["evaluare_usd"]
    ev1 = {}
    for p in e1["pozitii"]:
        ev1[p["symbol"]] = ev1.get(p["symbol"], 0.0) + p["evaluare_usd"]
    for s in set(ev0) | set(ev1):
        contrib[s] = contrib.get(s, 0.0) + ev1.get(s, 0.0) - ev0.get(s, 0.0)
    contrib = {k: round(v, 2) for k, v in sorted(contrib.items(), key=lambda kv: kv[1]) if k}
    cost_exec = 0.0
    if _t(con, "executii"):
        cost_exec = float(con.execute("SELECT COALESCE(SUM(cost_usd), 0) FROM executii WHERE mod = ? AND ts > ? AND ts <= ?", (mod, jos, sus)).fetchone()[0])
    # multiplicatorul: comisionul de intrare / (preț de execuție × cantitate) = rata ⇒ contract liniar, multiplicator 1
    mult = []
    if _t(con, "executii"):
        X = pd.read_sql("SELECT e.trade_id, e.cantitate * e.pret_executie AS notional, (SELECT -SUM(suma_usd) FROM jurnal_contabil j WHERE j.mod = e.mod "
                        "AND j.trade_id = e.trade_id AND j.tip = 'comision_intrare') AS com FROM executii e WHERE e.mod = ? AND e.faza = 'intrare' "
                        "AND e.ts > ? AND e.ts <= ?", con, params=(mod, jos, sus))
        X = X[X["com"].notna() & (X["notional"] > 0)]
        if len(X):
            rate = X["com"] / X["notional"] / FEE
            mult = {"intrari_verificate": int(len(X)), "multiplicator_implicit_min": round(float(rate.min()), 4),
                    "multiplicator_implicit_max": round(float(rate.max()), 4),
                    "nota": "comision / (preț × cantitate × 0,05%) = 1 ⇒ contract liniar în USD, multiplicator 1 (adăugările pot da > 1)"}
    descompunere = {
        "pnl_realizat": pe_tip.get("pnl_realizat", 0.0), "comision_intrare": pe_tip.get("comision_intrare", 0.0),
        "comision_iesire": pe_tip.get("comision_iesire", 0.0), "finantare": pe_tip.get("finantare", 0.0),
        "acoperire_pnl": pe_tip.get("acoperire_pnl", 0.0), "acoperire_comision": pe_tip.get("acoperire_comision", 0.0),
        "acoperire_finantare": pe_tip.get("acoperire_finantare", 0.0), "ajustari": sum(ajust.values()),
        "variatia_pozitiilor_deschise": round(e1["total"] - e0["total"], 6)}
    suma = sum(descompunere.values())
    return {
        "de_la": jos, "pana_la": sus, "capete_locale": [datetime.fromtimestamp(x / 1000, TZ).strftime("%d.%m %H:%M:%S") for x in (jos, sus)],
        "capital": {"B_registru_plus_evaluare": {"initial": round(B0, 2), "final": round(B1, 2), "diferenta": round(dB, 2)},
                    "A_instantanee_motor": {"initial": None if A0 is None else round(A0, 2), "final": None if A1 is None else round(A1, 2),
                                            "diferenta": None if dA is None else round(dA, 2), "momente": [ta, tb]},
                    "abatere_A_minus_B_usd": None if dA is None else round(dA - dB, 2),
                    "motivul_abaterii": ("instantaneele motorului sunt la minut, cu prețurile live; B e la capetele exacte, cu marcajul / "
                                         "închiderea orară; diferența de preț pe pozițiile deschise explică abaterea"),
                    "fluxuri_externe": externe},
        "descompunere_B": {k: round(v, 2) for k, v in descompunere.items()},
        "control_descompunere": {"suma_componentelor": round(suma, 2), "diferenta_B": round(dB, 2), "rest_usd": round(suma - dB, 2),
                                 "rotunjire": "componentele sunt sume exacte din registru (6 zecimale), rotunjite la cent numai la afișare"},
        "spread_alunecare_informativ_usd": round(cost_exec, 2),
        "evaluare_initiala": {"total": round(e0["total"], 2), "fara_pret": e0["fara_pret"], "pozitii": e0["pozitii"]},
        "evaluare_finala": {"total": round(e1["total"], 2), "fara_pret": e1["fara_pret"], "pozitii": e1["pozitii"]},
        "provizoriu": bool(e0["fara_pret"] or e1["fara_pret"]),
        "contributii_pe_simbol": contrib,
        "speciale": {s: contrib.get(s, 0.0) for s in SPECIALE},
        "multiplicator": mult,
    }


# ---------------------------------------------------------------- statistici pe conturi
def _stat(net: pd.Series, notional: pd.Series | None = None, risc: pd.Series | None = None, capital: float = 10_000.0) -> dict:
    net = net.astype(float)
    if net.empty:
        return {"inchise": 0}
    c, p = net[net > 0], net[net <= 0]
    eq = net.cumsum()
    dd = float((eq - eq.cummax()).min())
    top5 = net.nsmallest(5)
    d = {"inchise": int(len(net)), "castig_mediu": round(float(c.mean()), 2) if len(c) else None,
         "pierdere_medie": round(float(p.mean()), 2) if len(p) else None, "castigatoare_pct": round(float((net > 0).mean() * 100), 1),
         "suma_castiguri": round(float(c.sum()), 2), "suma_pierderi": round(float(p.sum()), 2),
         "profit_factor": round(float(c.sum() / -p.sum()), 3) if len(p) and p.sum() < 0 else None,
         "net_mediu_usd": round(float(net.mean()), 2), "net_total_usd": round(float(net.sum()), 2),
         "scadere_maxima_usd": round(dd, 2), "cele_mai_mari_5_pierderi_usd": round(float(top5[top5 < 0].sum()), 2),
         "cele_mai_mari_5_pierderi_din_total_pierderi_pct": round(float(top5[top5 < 0].sum() / p.sum() * 100), 1) if len(p) and p.sum() < 0 else None}
    if notional is not None:
        d["net_mediu_pb"] = round(float((net / notional.replace(0, np.nan) * 1e4).mean()), 1)
    if risc is not None:
        d["risc_initial_mediu_usd"] = round(float(risc.mean()), 2)
        d["risc_initial_mediu_pct_capital"] = round(float(risc.mean() / capital * 100), 3)
    return d


def conturi(con, jos: int, sus: int, mod="simulare") -> dict:
    from . import net_complet
    T = pd.read_sql("SELECT id, symbol, side, size, entry, stop, entry_ts, exit_ts, why, reason FROM trades WHERE mode = ? AND exit_ts > ? AND exit_ts <= ? "
                    "ORDER BY exit_ts", con, params=(mod, jos, sus))
    out = {}
    if len(T):
        N = net_complet.per_tranzactie(con, list(T["id"]), mod)
        T = T.merge(N[["trade_id", "net_complet", "brut", "comision_intrare", "comision_iesire", "finantare"]], left_on="id", right_on="trade_id", how="left")
        T["notional"] = T["entry"] * T["size"]
        T["risc"] = (T["entry"] - T["stop"]).abs() * T["size"]
        T["tip"] = np.where(T["why"].fillna("").str.contains("învățare"), "exercitii_invatare", "ordine_normale")
        for k, g in T.groupby("tip"):
            out[k] = _stat(g["net_complet"].fillna(0.0), g["notional"], g["risc"]) | {"definitie": "net complet din registru"}
    deschise = pd.read_sql("SELECT COUNT(*) AS n, COALESCE(SUM(entry * size), 0) AS brut FROM trades WHERE mode = ? AND exit_ts IS NULL", con, params=(mod,))
    out["deschise_acum"] = {"n": int(deschise["n"].iloc[0]), "expunere_bruta_usd": round(float(deschise["brut"].iloc[0]), 2)}
    if _t(con, "jurnal_contabil"):
        r = con.execute("SELECT COUNT(*), COALESCE(SUM(suma_usd), 0) FROM jurnal_contabil WHERE mod = ? AND tip LIKE 'acoperire%' AND ts > ? AND ts <= ?",
                        (mod, jos, sus)).fetchone()
        out["acoperire"] = {"miscari_registru": r[0], "net_usd": round(float(r[1]), 2)}
    if _t(con, "pm_marcaje"):
        fv = {}
        for (c,) in con.execute("SELECT DISTINCT cont FROM pm_marcaje").fetchall():
            a = con.execute("SELECT capital FROM pm_marcaje WHERE cont = ? AND ts <= ? ORDER BY ts DESC LIMIT 1", (c, jos)).fetchone()
            b = con.execute("SELECT capital, ts FROM pm_marcaje WHERE cont = ? AND ts <= ? ORDER BY ts DESC LIMIT 1", (c, sus)).fetchone()
            if b:
                fv[c] = {"capital_initial": None if a is None else round(float(a[0]), 2), "capital_final": round(float(b[0]), 2),
                         "variatie_usd": None if a is None else round(float(b[0]) - float(a[0]), 2)}
        out["firma_virtuala_pm"] = fv
    if _t(con, "m11_inchise"):
        M = pd.read_sql("SELECT cont, pnl_usd, notional FROM m11_inchise WHERE t1 > ? AND t1 <= ?", con, params=(jos, sus))
        out["umbra_m11"] = {k: _stat(g["pnl_usd"], g["notional"]) for k, g in M.groupby("cont")}
    return out


# ---------------------------------------------------------------- moneda: aceleași intrări, direcție aleatoare
TOLERANTA_RECONSTRUCTIE_USD = 0.02      # abaterea admisă între registrul tranzacției și reconstrucția din execuții (rotunjiri)


def _executii(con, ids, mod="simulare") -> pd.DataFrame:
    if not ids or not _t(con, "executii"):
        return pd.DataFrame()
    q = ",".join("?" * len(ids))
    return pd.read_sql(f"SELECT trade_id, faza, sens, cantitate, mijloc, pret_executie, spread FROM executii WHERE mod = ? AND trade_id IN ({q}) "
                       "AND faza IN ('intrare', 'adaugare', 'reducere', 'iesire')", con, params=[mod] + list(ids))


def _mid_cost(r) -> tuple[float, float]:
    """Mijlocul cotației și costul pe o latură (½ spread + alunecare) ale UNEI execuții; fără mijloc: din prețul executat."""
    c = float(r["spread"] or 0) / 2 + 0.0003
    m = r["mijloc"]
    if m == m and m:
        return float(m), c
    return float(r["pret_executie"]) / (1 + float(r["sens"]) * c), c


def reconstructie(con, ids, mod="simulare", fee=FEE) -> dict:
    """[M17 §2C] Fiecare execuție reconstruită individual (intrare / adăugare / reducere / ieșire), pentru ambele sensuri, din
    mijlocul și costul EI — nu media prețurilor înmulțită cu media costurilor. Întoarce {trade_id: (net_long, net_short, notional)}
    și excluderile cu motiv (fără execuții, cantități neechilibrate)."""
    E = _executii(con, [int(i) for i in ids], mod)
    out, excl = {}, {}
    for tid in ids:
        g = E[E["trade_id"] == int(tid)] if not E.empty else E
        if g is None or g.empty:
            excl[int(tid)] = "fără execuții înregistrate"
            continue
        des = g[g["faza"].isin(["intrare", "adaugare"])]
        inc = g[g["faza"].isin(["reducere", "iesire"])]
        if des.empty or (g["faza"] == "iesire").sum() == 0:
            excl[int(tid)] = "execuții incomplete (lipsește intrarea sau ieșirea)"
            continue
        if not np.isclose(des["cantitate"].astype(float).sum(), inc["cantitate"].astype(float).sum(), rtol=1e-9, atol=1e-12):
            excl[int(tid)] = "cantitatea deschisă ≠ cantitatea închisă"
            continue
        vals = {}
        for s in (1, -1):
            tot = 0.0
            for _, r in des.iterrows():
                m, c = _mid_cost(r)
                px, q = m * (1 + s * c), float(r["cantitate"])
                tot += -s * q * px - q * px * fee
            for _, r in inc.iterrows():
                m, c = _mid_cost(r)
                px, q = m * (1 - s * c), float(r["cantitate"])
                tot += s * q * px - q * px * fee
            vals[s] = tot
        notional = float(sum(_mid_cost(r)[0] * float(r["cantitate"]) for _, r in des.iterrows()))
        out[int(tid)] = (vals[1], vals[-1], notional)
    return {"valori": out, "excluse": excl}


def preturi_executabile(con, ids, mod="simulare") -> pd.DataFrame:
    """Compatibilitate (rapoarte vechi): unitățile și mijloacele ponderate; NUMAI tranzacțiile echilibrate. Comparația cu moneda
    folosește `reconstructie` (execuție cu execuție)."""
    rows = []
    E = _executii(con, [int(i) for i in ids], mod) if ids else pd.DataFrame()
    if E.empty:
        return pd.DataFrame(rows)
    for tid, g in E.groupby("trade_id"):
        ii, oo = g[g["faza"].isin(["intrare", "adaugare"])], g[g["faza"].isin(["reducere", "iesire"])]
        if ii.empty or g[g["faza"] == "iesire"].empty:
            continue
        mi = [_mid_cost(r) for _, r in ii.iterrows()]
        qn = ii["cantitate"].astype(float).to_numpy()
        mo = [_mid_cost(r) for _, r in oo.iterrows()]
        qo = oo["cantitate"].astype(float).to_numpy()
        if not np.isclose(qn.sum(), qo.sum(), rtol=1e-9, atol=1e-12):
            continue
        rows.append({"trade_id": int(tid), "unitati": float(qn.sum()),
                     "mid_in": float(sum(m * x for (m, _), x in zip(mi, qn)) / qn.sum()),
                     "mid_out": float(sum(m * x for (m, _), x in zip(mo, qo)) / qo.sum()),
                     "c_in": float(sum(c * x for (_, c), x in zip(mi, qn)) / qn.sum()),
                     "c_out": float(sum(c * x for (_, c), x in zip(mo, qo)) / qo.sum())})
    return pd.DataFrame(rows)


def net_sens(s, q, mid_in, mid_out, c_in, c_out, fee=FEE, fin_long=0.0):
    """Netul unui sens s (+1 / −1) reconstruit din prețuri executabile: intrare la ask (s>0) / bid (s<0), ieșire invers, comisioane
    pe noționalul executat, finanțarea în semnul sensului. La bid 99, ask 101 neschimbate și comisioane 0,10: −2,10 în ambele sensuri."""
    pi = mid_in * (1 + s * c_in)
    po = mid_out * (1 - s * c_out)
    return s * q * (po - pi) - q * pi * fee - q * po * fee + s * fin_long


def moneda(con, jos: int, sus: int, mod="simulare", seminte: int = SEMINTE) -> dict:
    """Pe tranzacțiile închise din fereastră: sistemul vs numerar (abținerea, 0) vs „mereu long” vs direcția aleatoare.
    [M17 §2C] Ambele părți pe EXACT aceleași ID-uri: tranzacțiile fără execuții complete sau a căror reconstrucție nu se potrivește
    cu registrul ies din comparația pereche (rămân în contabilitate, cu numărul și motivul publicate); o abatere neexplicată
    blochează verdictul. Fiecare execuție e reconstruită individual, în ambele sensuri, din bid / ask."""
    from . import net_complet
    T = pd.read_sql("SELECT id, side, exit_ts FROM trades WHERE mode = ? AND exit_ts > ? AND exit_ts <= ?", con, params=(mod, jos, sus))
    if T.empty:
        return {"tranzactii": 0, "disponibil": False}
    N = net_complet.per_tranzactie(con, list(T["id"]), mod).merge(T, left_on="trade_id", right_on="id")
    N["sens"] = np.where(N["side"].str.startswith("l"), 1, -1)
    sistem_total = float(N["net_complet"].sum())
    R = reconstructie(con, [int(i) for i in N["trade_id"]], mod)
    motive: dict = {}
    for m in R["excluse"].values():
        motive[m] = motive.get(m, 0) + 1
    rows = []
    neexplicat = 0
    for r in N.itertuples(index=False):
        v = R["valori"].get(int(r.trade_id))
        if v is None:
            continue
        fin = float(r.finantare)                                  # finanțarea din registru, în semnul sensului ținut
        own = (v[0] if r.sens > 0 else v[1]) + fin
        if abs(own - float(r.net_complet)) > TOLERANTA_RECONSTRUCTIE_USD + 1e-4 * v[2]:
            motive["reconstrucția nu se potrivește cu registrul"] = motive.get("reconstrucția nu se potrivește cu registrul", 0) + 1
            neexplicat += 1
            continue
        rows.append({"trade_id": int(r.trade_id), "sens": int(r.sens), "net": float(r.net_complet), "exit_ts": int(r.exit_ts),
                     "v_long": v[0] + fin * r.sens, "v_short": v[1] - fin * r.sens, "propriu": own})
    baza = {"tranzactii_registru": int(len(N)), "sistem_total_registru_usd": round(sistem_total, 2),
            "excluse_din_comparatie": int(len(N) - len(rows)), "motive_excludere": motive}
    if not rows:
        return {**baza, "tranzactii": 0, "disponibil": False, "excluse_fara_executii": baza["excluse_din_comparatie"],
                "sistem_usd": None, "nota": "nicio tranzacție nu poate fi reconstruită din execuții: comparația cu moneda e indisponibilă"}
    P = pd.DataFrame(rows)
    sistem = float(P["net"].sum())
    v_long, v_short = P["v_long"].to_numpy(float), P["v_short"].to_numpy(float)
    lung = float(v_long.sum())
    rng = np.random.default_rng(20261212)
    alege = rng.random(size=(seminte, len(P))) < 0.5
    dist = np.where(alege, v_long, v_short).sum(axis=1)
    sist_reconstruit = float(P["propriu"].sum())
    pct = float((dist < sistem).mean() * 100 + (dist == sistem).mean() * 50)
    zile = pd.Series(P["net"].to_numpy(float), index=pd.to_datetime(P["exit_ts"], unit="ms").dt.tz_localize("UTC").dt.tz_convert(TZ).dt.date).groupby(level=0).sum()
    vechi = None
    if _t(con, "m11_inchise"):
        r = con.execute("SELECT COUNT(*), COALESCE(SUM(pnl_usd), 0) FROM m11_inchise WHERE cont = 'V_politica_veche' AND t1 > ? AND t1 <= ?", (jos, sus)).fetchone()
        vechi = {"inchise": r[0], "net_usd": round(float(r[1]), 2)} if r and r[0] else None
    return {**baza, "disponibil": True, "verdict_blocat": neexplicat > 0,
            "tranzactii": int(len(P)), "excluse_fara_executii": baza["excluse_din_comparatie"],
            "sistem_usd": round(sistem, 2), "sistem_reconstruit_usd": round(sist_reconstruit, 2),
            "abtinere_usd": 0.0, "numerar_usd": 0.0, "mereu_long_usd": round(lung, 2), "politica_veche": vechi,
            "aleator": {"seminte": seminte, "samanta": 20261212, "medie_usd": round(float(dist.mean()), 2),
                        "p5": round(float(np.percentile(dist, 5)), 2), "p50": round(float(np.percentile(dist, 50)), 2),
                        "p95": round(float(np.percentile(dist, 95)), 2), "percentila_sistemului": round(pct, 1)},
            "fata_de_moneda_usd": round(sistem - float(dist.mean()), 2),
            "pe_zile_sistem_usd": {str(k): round(float(v), 2) for k, v in zile.items()},
            "nota": ("aceleași tranzacții (ID-uri) pe ambele părți; fiecare execuție reconstruită individual din bid / ask, în ambele "
                     "sensuri; finanțarea în semnul sensului; tranzacțiile nereconciliate rămân în contabilitate, dar nu în comparație")}


def _bara_decizie(con, ids) -> dict:
    """[M17 §2C] Fotografia originală a deciziei: bara intenției (portofoliu) sau a deciziei de execuție legate de tranzacție."""
    out = {}
    if not ids:
        return out
    q = ",".join("?" * len(ids))
    if _t(con, "m15_intentii"):
        for tid, bt in con.execute(f"SELECT trade_id, bara_ts FROM m15_intentii WHERE trade_id IN ({q})", list(ids)).fetchall():
            if bt is not None:
                out[int(tid)] = int(bt)
    return out


def selectie(con, jos: int, sus: int, mod="simulare", seminte: int = SEMINTE, h: int = 6) -> dict:
    """Martorul selecției: pentru fiecare intrare, o piață aleatoare din setul ADMISIBIL al aceleiași fotografii de decizie
    (aceeași bară, aceeași direcție, același noțional), rezultat din eticheta netă la h ore. [M17] Setul = piețele din
    `lab_scenarii_decizie` la bara deciziei (identificatorul fotografiei originale); fără fotografie: tranzacția e numărată separat."""
    if not (_t(con, "lab_scenarii") and _t(con, "lab_scenarii_decizie")):
        return {"disponibil": False}
    T = pd.read_sql("SELECT id, symbol, side, entry, size, entry_ts FROM trades WHERE mode = ? AND exit_ts > ? AND exit_ts <= ?", con, params=(mod, jos, sus))
    if T.empty:
        return {"tranzactii": 0}
    foto = _bara_decizie(con, [int(i) for i in T["id"]])
    rng = np.random.default_rng(1212)
    ales, alt = [], []
    fara_foto = fara_eticheta = 0
    for r in T.itertuples():
        bt = foto.get(int(r.id))
        if bt is None:
            fara_foto += 1
            continue
        adm = {s for (s,) in con.execute("SELECT symbol FROM lab_scenarii_decizie WHERE ts = ?", (bt,)).fetchall()}
        col = "net_long_pb" if str(r.side).startswith("l") else "net_short_pb"
        S = pd.read_sql(f"SELECT symbol, {col} AS v FROM lab_scenarii WHERE h = ? AND ts = ? AND {col} IS NOT NULL", con, params=(h, bt))
        S = S[S["symbol"].isin(adm)] if adm else S.iloc[0:0]
        x = S[S["symbol"] == r.symbol]
        if x.empty or len(S) < 2:
            fara_eticheta += 1
            continue
        ales.append(float(x["v"].iloc[0]))
        alt.append(S["v"].to_numpy(float))
    if not ales:
        return {"tranzactii": 0, "fara_fotografie": fara_foto, "fara_eticheta_matura": fara_eticheta,
                "nota": "nicio intrare cu fotografie de decizie și etichetă matură"}
    dist = np.array([np.mean([rng.choice(a) for a in alt]) for _ in range(seminte)])
    m = float(np.mean(ales))
    return {"intrari_cu_eticheta": len(ales), "fara_fotografie": fara_foto, "fara_eticheta_matura": fara_eticheta, "orizont_h": h,
            "piata_aleasa_pb": round(m, 1), "piata_aleatoare_medie_pb": round(float(dist.mean()), 1),
            "percentila_selectiei": round(float((dist < m).mean() * 100), 1), "seminte": seminte,
            "nota": "aceeași fotografie de decizie (bara) și aceeași direcție, alt instrument admisibil atunci; arată dacă ALEGEREA pieței adaugă ceva"}


def plafoane(con, jos: int, sus: int, levier_global: float | None, mod="simulare") -> dict:
    """§4: plafonul expunerii brute verificat la FIECARE creștere sau redeschidere. Motorul: după fiecare intrare / adăugare,
    noționalul de intrare al pozițiilor deschise / capitalul de la acel moment ≤ levier_global. Firma virtuală (pm_*): brutul
    marcat / capitalul ≤ 100% (plafonul CRO, cu toleranța de 25% pentru poziții doar împinse de preț)."""
    out = {}
    if _t(con, "executii"):
        E = pd.read_sql("SELECT ts, trade_id, faza, cantitate, pret_executie FROM executii WHERE mod = ? AND ts <= ? AND faza IN "
                        "('intrare', 'adaugare', 'iesire') ORDER BY ts", con, params=(mod, sus))
        desc, verif, maxim, peste = {}, 0, 0.0, []
        for r in E.itertuples():
            tid = int(r.trade_id) if r.trade_id == r.trade_id else None
            if r.faza == "iesire":
                desc.pop(tid, None)
                continue
            desc[tid] = desc.get(tid, 0.0) + float(r.cantitate) * float(r.pret_executie)
            if r.ts <= jos:
                continue
            _, eq = _equity(con, int(r.ts), mod)
            if not eq:
                continue
            mult = sum(desc.values()) / eq
            verif += 1
            maxim = max(maxim, mult)
            if levier_global and mult > float(levier_global) + 1e-9:
                peste.append({"ts": int(r.ts), "trade_id": tid, "multiplu": round(mult, 3)})
        out["motor"] = {"cresteri_verificate": verif, "multiplu_maxim_al_capitalului": round(maxim, 3), "plafon_levier_global": levier_global,
                        "depasiri": peste[:20], "respectat": not peste}
    if _t(con, "pm_marcaje"):
        M = pd.read_sql("SELECT cont, ts, capital, brut FROM pm_marcaje WHERE ts > ? AND ts <= ? AND capital > 0", con, params=(jos, sus))
        out["firma_virtuala"] = {c: {"marcaje": int(len(g)), "brut_maxim_pct_capital": round(float((g["brut"].abs() / g["capital"]).max() * 100), 1),
                                     "peste_125pct": int(((g["brut"].abs() / g["capital"]) > 1.25 + 1e-9).sum())} for c, g in M.groupby("cont")}
    return out


def zile_independente(con, mod="simulare") -> dict:
    T = pd.read_sql("SELECT exit_ts FROM trades WHERE mode = ? AND exit_ts IS NOT NULL", con, params=(mod,))
    if T.empty:
        return {"zile_cu_inchideri": 0}
    from . import net_complet
    N = net_complet.per_tranzactie(con, None, mod)
    X = pd.read_sql("SELECT id, exit_ts FROM trades WHERE mode = ? AND exit_ts IS NOT NULL", con, params=(mod,)).merge(N, left_on="id", right_on="trade_id")
    zi = pd.to_datetime(X["exit_ts"], unit="ms").dt.tz_localize("UTC").dt.tz_convert(TZ).dt.date
    s = X.groupby(zi)["net_complet"].sum()
    prim = pd.read_sql("SELECT MIN(entry_ts) AS a FROM trades WHERE mode = ?", con, params=(mod,))["a"].iloc[0]
    cal = (int(time.time() * 1000) - int(prim)) / ZI if prim else 0
    ac = float(s.autocorr(1)) if len(s) >= 4 else None
    return {"zile_cu_inchideri": int(len(s)), "zile_calendaristice_observate": round(cal, 1),
            "autocorelatie_zilnica_lag1": None if ac is None or not np.isfinite(ac) else round(ac, 2),
            "zile_efective_estimate": (round(len(s) * (1 - ac) / (1 + ac), 1) if ac is not None and np.isfinite(ac) and 0 < ac < 0.99 else len(s)),
            "nota": ("zile efective ≈ n·(1 − ρ)/(1 + ρ) când autocorelația netului zilnic ρ > 0 (altfel n: o autocorelație negativă "
                     "pe atât de puține zile nu se folosește ca să umfle eșantionul); cerința proprietarului rămâne 90 de zile și 620 de tranzacții")}


def calculeaza(con, acum: int | None = None, instalat_ms: int | None = None, mod="simulare", levier_global: float | None = None) -> dict:
    acum = int(acum if acum is not None else time.time() * 1000)
    F = ferestre(acum, instalat_ms)
    out = {"versiune": VERSIUNE, "as_of": acum, "fus_orar": "Europe/Bucharest", "ferestre": {}}
    ult = con.execute("SELECT MAX(ts) FROM inregistrari").fetchone()[0] if _t(con, "inregistrari") else None
    out["ultima_cotatie"] = ult
    for k, (a, b) in F.items():
        out["ferestre"][k] = {"reconciliere": reconciliere(con, a, b, mod), "conturi": conturi(con, a, b, mod), "moneda": moneda(con, a, b, mod)}
    out["ferestre"]["ultimele_7_zile"]["selectie"] = selectie(con, *F["ultimele_7_zile"], mod)
    out["ferestre"]["ultimele_7_zile"]["plafoane"] = plafoane(con, *F["ultimele_7_zile"], levier_global, mod)
    out["lot_istoric"] = {"conturi": conturi(con, 0, acum, mod), "moneda": moneda(con, 0, acum, mod)}
    out["zile"] = zile_independente(con, mod)
    out["concluzie"] = concluzie(con, out)
    return out


def concluzie(con, R: dict) -> str:
    f = R["ferestre"]["ultimele_24h"]
    rc = f["reconciliere"]
    d = rc["capital"]["B_registru_plus_evaluare"]["diferenta"]
    top = sorted(rc["contributii_pe_simbol"].items(), key=lambda kv: -abs(kv[1]))[:3]
    m = f["moneda"]
    verdict = "nematur (sub 14 zile prospective; criteriul care îl poate schimba: limita inferioară a intervalului pe zile peste 0, după costuri)"
    try:
        r = con.execute("SELECT valoare FROM pol_puls WHERE cheie = 'evaluare_pereche'").fetchone()
        if r and r[0]:
            j = json.loads(r[0])
            verdict = f"{j.get('verdict')}; următoarea evaluare automată: {datetime.fromtimestamp(int(j.get('urmatorul_termen', 0)) / 1000, TZ).strftime('%d.%m %H:%M') if j.get('urmatorul_termen') else 'zilnic'}"
    except Exception:                                  # noqa: BLE001
        pass
    z = R["zile"]
    mon = (f"{m['fata_de_moneda_usd']:+.2f} USD (percentila {m['aleator']['percentila_sistemului']} din {m['aleator']['seminte']} de semințe)"
           if m.get("tranzactii") else "nimic de comparat (nicio închidere)")
    return (f"În ultimele 24 h capitalul a variat cu {d:+.2f} USD. Primele trei contribuții au fost "
            + ", ".join(f"{s.split('/')[0]} {v:+.2f} USD" for s, v in top) + f". Față de moneda cu același risc am obținut {mon}. "
            f"Datele acoperă {z.get('zile_cu_inchideri', 0)} zile independente de tranzacționare (din {z.get('zile_calendaristice_observate')} "
            f"calendaristice observate; autocorelația zilnică {z.get('autocorelatie_zilnica_lag1')}) și verdictul prospectiv este {verdict}.")


def context() -> dict:
    """Momentul instalării buildului curent (din jurnalul supraveghetorului) și levier_global (singurul câmp citit din
    setari.json; nimic din seif, nicio cheie)."""
    from .config import DATA_DIR
    out = {"instalat_ms": None, "levier_global": None}
    try:
        s = json.loads((DATA_DIR / "supraveghetor.json").read_text(encoding="utf-8"))
        out["instalat_ms"] = max((int(e["ts"] * 1000) for e in s.get("evenimente", []) if "instalat" in e.get("msg", "")), default=None)
    except Exception:                                   # noqa: BLE001
        pass
    try:
        from .config import SETTINGS_FILE
        out["levier_global"] = json.loads(SETTINGS_FILE.read_text(encoding="utf-8")).get("levier_global")
    except Exception:                                   # noqa: BLE001
        pass
    return out


def ultimul(con) -> dict:
    if not _t(con, "rap_astazi"):
        return {"stare": "încă nu există un raport arhivat (primul se scrie la următorul pas periodic)"}
    r = con.execute("SELECT ts, versiune, json FROM rap_astazi ORDER BY ts DESC LIMIT 1").fetchone()
    d = json.loads(r[2])
    d["arhiva"] = {"ora": r[0], "versiune": r[1], "rapoarte": con.execute("SELECT COUNT(*) FROM rap_astazi").fetchone()[0]}
    return d


SCHEMA = "CREATE TABLE IF NOT EXISTS rap_astazi (ts INTEGER, versiune TEXT, json TEXT, PRIMARY KEY (ts, versiune)) WITHOUT ROWID"


def pas(con, acum: int | None = None, instalat_ms: int | None = None, levier_global: float | None = None) -> dict:
    """Arhiva orară a raportului, pe versiuni (din pasul periodic al aplicației). Reluarea după repornire: cheia (oră, versiune)
    e punctul de control — ora deja scrisă se sare, ora lipsă se scrie la primul pas."""
    acum = int(acum if acum is not None else time.time() * 1000)
    if instalat_ms is None and levier_global is None:
        c = context()
        instalat_ms, levier_global = c["instalat_ms"], c["levier_global"]
    if not _t(con, "jurnal_contabil"):
        return {"sarit": "fără registru"}
    con.execute(SCHEMA)
    ora = acum // H * H
    if con.execute("SELECT 1 FROM rap_astazi WHERE ts = ? AND versiune = ?", (ora, VERSIUNE)).fetchone():
        return {"sarit": "raportul orei există"}
    r = calculeaza(con, acum, instalat_ms, levier_global=levier_global)
    from . import valoare_creiere
    r["creiere"] = {str(h): valoare_creiere.calculeaza(con, h) for h in (6, 24)}
    con.execute("INSERT OR IGNORE INTO rap_astazi VALUES (?,?,?)", (ora, VERSIUNE, json.dumps(r, ensure_ascii=False, default=str)))
    con.commit()
    return {"ora": ora, "concluzie": r["concluzie"]}
