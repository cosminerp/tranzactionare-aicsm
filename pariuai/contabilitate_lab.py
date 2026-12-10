"""[CONT] M10 (validare) — Laboratorul pe aceeași bază ca producția: netul corect și selecția fără factorul BTC.

Două vulnerabilități de validare găsite în cod (9.12, mandatul „generația următoare”, punctul 10):
1. Comisionul de intrare lipsește din rezultatul pe tranzacție al laboratorului. `laborator._close` scrie în
   `lab_tranzactii` pnl = latură × unități × (ieșire − intrare) − comisionul de IEȘIRE − funding; comisionul de intrare
   (5 pb din noțional) se scade din numerar la deschidere, dar nu mai apare în tranzacție. Numerarul brațelor e corect;
   rezultatele pe tranzacție (pb, câștigătoare, percentila față de aleator) sunt toate cu exact 5 pb mai bune.
2. Comparația cu controlul aleator se face pe netul în care intră direcția pieței. Un braț numai SHORT (U3 Top 2:
   36 din 36) pierde într-o piață care urcă din factor, nu din alegere, iar aleatorul are laturile amestecate. Protocolul
   („Cum verifici dacă există alfa”): brut = factor (β × BTC) + selecție; selecția arată alegerea pieței.

Ce face: reface fiecare tranzacție a laboratorului din formulele lui (umplere = închiderea barei ± (alunecare + spread/2),
comision 5 pb la intrare și la ieșire, funding pe barele ținute, cu rata și închiderea barei, ca `_step_account`) și o
descompune cu `contabilitate_pnl.descompune_tranzactie`, aceeași funcție ca la producție:
  net corect = brut la referință (factor + selecție) − execuție (spread/2 + alunecare) − comisioane + funding
             = pnl din `lab_tranzactii` − comisionul de intrare (exact).
Referința laboratorului e închiderea barei (umbra lui la mijloc e separată, `lab_mijloc`). La ieșirile pe închidere
(timp, inversare, rebalansare, D5, stop zilnic) prețul de ieșire e închiderea barei, cunoscută exact; la ieșirile pe stop
se reface din pnl cu spreadul orar Kraken (`spread_istoric`) și e marcat „estimat”. β: 336 h încheiate înainte de intrare
(fără viitor), ca la producție; randamentul BTC pe durata poziției e atribuire după fapt.
Fiecare braț se compară pe selecție cu controlul lui aleator (coșurile relative cu „D2 control aleator”, restul cu
„U3 control aleator”): diferența în pb, t Welch și percentila mediei brațului față de mediile aleatorului la același
număr de tranzacții (bootstrap, sămânță fixă). Producția (învățare / peste prag, din registrul contabil) intră în
același tabel, pe noționalul de intrare.
Doar citire: nu schimbă laboratorul, promovarea, deciziile, tranzacțiile sau limitele.
"""
import json
import math
import time

import numpy as np

from .contabilitate_pnl import (FEREASTRA_BETA, H_MS, MIN_OBS_BETA, SPREAD_IMPLICIT, SituatiePnL,
                                descompune_tranzactie)

FEE, SLIP = 0.0005, 0.0003        # ca în laborator.py (FEE, SLIP)
ZILE_IMPLICIT = 30
CONTROL_RELATIV = "exp_d2_aleator"
CONTROL_INTRARE = "exp_u3_aleator2"
CONTROALE = (CONTROL_RELATIV, CONTROL_INTRARE)
MIN_CONTROL, MIN_BRAT = 5, 3
REPLICI = 2000
SAMANTA = 20261209
IESIRI_LA_STOP = ("stop",)        # motivul exact; „stop zilnic” / „stop total” ies la închiderea barei
LINII_PB = ("net", "brut_mijloc", "factor", "selectie", "spread_alunecare", "comisioane", "finantare")
_CACHE = {}


def _r(x, n=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if math.isfinite(x) else None


def _scurt(nume: str) -> str:
    s = (nume or "").split(" (")[0].strip()
    return s if len(s) <= 34 else s[:33].rstrip() + "…"


def _t(x) -> float:
    x = np.asarray(x, dtype=float)
    if len(x) < 2:
        return float("nan")
    sd = float(x.std(ddof=1))
    return float(x.mean() / sd * math.sqrt(len(x))) if sd > 0 else float("nan")


def _welch(a, b) -> float:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if len(a) < 2 or len(b) < 2:
        return float("nan")
    v = a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)
    return float((a.mean() - b.mean()) / math.sqrt(v)) if v > 0 else float("nan")


def percentila(medie: float, control, n: int, replici: int = REPLICI, samanta: int = SAMANTA):
    """Percentila mediei unui braț (n tranzacții) între mediile a `replici` eșantioane de n din control (cu revenire)."""
    c = np.asarray(control, dtype=float)
    c = c[np.isfinite(c)]
    if len(c) < MIN_CONTROL or n < 1 or not math.isfinite(medie):
        return None
    rng = np.random.default_rng(samanta)
    m = c[rng.integers(0, len(c), size=(int(replici), int(n)))].mean(axis=1)
    return float(100.0 * ((m < medie).mean() + 0.5 * (m == medie).mean()))


class _Serii:
    """Închiderile orare, spreadurile orare și ratele de funding, încărcate o dată pentru tot setul."""

    def __init__(self, store, simboluri, t0, t1):
        self.store = store
        self.c, self.sp, self.f = {}, {}, {}
        sy = sorted(set(simboluri))
        for i in range(0, len(sy), 200):
            part = sy[i:i + 200]
            q = ",".join("?" * len(part))
            for s, ts, c in store.query(f"SELECT symbol, ts, c FROM candles WHERE symbol IN ({q}) AND ts BETWEEN ? AND ?",
                                        (*part, int(t0), int(t1))):
                if c is not None and float(c) > 0:
                    self.c.setdefault(s, {})[int(ts)] = float(c)
            if self._tabel("spread_istoric"):
                for s, ts, v in store.query(f"SELECT symbol, ts, spread FROM spread_istoric WHERE symbol IN ({q}) AND "
                                            "ts BETWEEN ? AND ?", (*part, int(t0), int(t1) + 2 * H_MS)):
                    if v is not None and 0 <= float(v) < 0.2:
                        self.sp.setdefault(s, {})[int(ts)] = float(v)
            for s, ts, v in store.query(f"SELECT symbol, ts, rate FROM funding WHERE symbol IN ({q}) AND ts BETWEEN ? AND ?",
                                        (*part, int(t0), int(t1) + 2 * H_MS)):
                if v is not None:
                    self.f.setdefault(s, {})[int(ts)] = float(v)
        self._sp_ord = {s: sorted(d) for s, d in self.sp.items()}
        self._beta = {}

    def _tabel(self, nume) -> bool:
        return bool(self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))

    def inchidere(self, s, ts):
        return self.c.get(s, {}).get(int(ts))

    def spread(self, s, t):
        """Ultimul spread orar Kraken cunoscut la t (cel mult 3 h în urmă); altfel spreadul implicit al motorului."""
        ks = self._sp_ord.get(s)
        if ks:
            i = int(np.searchsorted(ks, int(t), side="right")) - 1
            if i >= 0 and int(t) - ks[i] <= 3 * H_MS:
                return self.sp[s][ks[i]], True
        return SPREAD_IMPLICIT, False

    def rata(self, s, ts):
        return self.f.get(s, {}).get(int(ts), 0.0)

    def beta(self, s, t, btc):
        """Ca `SituatiePnL.beta`: randamentele logaritmice ale celor 336 de ore încheiate înainte de t (fără viitor)."""
        if not btc or s == btc:
            return 1.0 if s == btc else 0.0
        t1 = (int(t) // H_MS) * H_MS - H_MS
        k = (s, t1)
        if k in self._beta:
            return self._beta[k]
        a, b = self.c.get(s, {}), self.c.get(btc, {})
        ra, rb = [], []
        for ts in range(t1 - FEREASTRA_BETA * H_MS + H_MS, t1 + H_MS, H_MS):
            x0, x1, y0, y1 = a.get(ts - H_MS), a.get(ts), b.get(ts - H_MS), b.get(ts)
            if x0 and x1 and y0 and y1:
                ra.append(math.log(x1 / x0)); rb.append(math.log(y1 / y0))
        v = 0.0
        if len(ra) >= MIN_OBS_BETA:
            ra, rb = np.asarray(ra), np.asarray(rb)
            var = float(((rb - rb.mean()) ** 2).sum())
            v = float(((ra - ra.mean()) * (rb - rb.mean())).sum() / var) if var > 0 else 0.0
        self._beta[k] = v
        return v


def descompune_lab(side, ret, pnl, motiv, c0, c1, sp0, sp1, fund_platit, beta, r_btc) -> dict:
    """Funcția pură: o tranzacție a laboratorului, refăcută din formulele lui și descompusă ca la producție (USD).
    c0 / c1 = închiderile barelor de intrare / ieșire (c1 None la stop); sp0 / sp1 = spreadurile; fund_platit > 0 =
    funding plătit. Întoarce și noționalul, unitățile, prețurile de umplere și dacă ieșirea e estimată."""
    d = 1 if side > 0 else -1
    notional = float(pnl) / float(ret)
    e = float(c0) * (1 + d * (SLIP + float(sp0) / 2))
    q = notional / e
    # pnl = d·q·(fo − e) − FEE·q·fo − funding plătit  →  prețul de umplere la ieșire
    fo = ((float(pnl) + float(fund_platit)) / q + d * e) / (d - FEE)
    estimat = motiv in IESIRI_LA_STOP or not c1
    X = fo / (1 - d * (SLIP + float(sp1) / 2)) if estimat else float(c1)
    c_in, c_out = d * q * (e - float(c0)), -d * q * (fo - X)
    dec = descompune_tranzactie(d, q, e, fo, c_in, c_out, -FEE * q * (e + fo), -float(fund_platit), beta, r_btc,
                                mijloc_intrare=float(c0))
    dec.update({"notional": notional, "unitati": q, "umplere_intrare": e, "umplere_iesire": fo, "referinta_iesire": X,
                "estimat": bool(estimat), "net_raportat": float(pnl), "comision_intrare": -FEE * notional})
    return dec


class LaboratorPeAceeasiBaza:
    def __init__(self, store, mod="simulare", zile=ZILE_IMPLICIT):
        self.store, self.mod, self.zile = store, mod, int(zile)

    def _tabel(self, nume) -> bool:
        return bool(self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))

    def _btc(self):
        r = self.store.query("SELECT symbol FROM candles WHERE symbol LIKE 'BTC/%' OR symbol LIKE 'XBT/%' LIMIT 1")
        return r[0][0] if r else None

    def _strategii(self) -> dict:
        if not self._tabel("lab_strategii"):
            return {}
        out = {}
        for sid, nume, params in self.store.query("SELECT id, nume, params FROM lab_strategii"):
            try:
                p = json.loads(params or "{}")
            except Exception:
                p = {}
            out[sid] = {"nume": nume or sid, "relativ": p.get("tip") == "relativ"}
        return out

    def tranzactii(self, acum_ms=None) -> tuple:
        """Lista tranzacțiilor laboratorului descompuse + calitatea refacerii."""
        if not self._tabel("lab_tranzactii"):
            return [], {"fara_date": 0}
        acum = int(acum_ms or time.time() * 1000)
        rows = self.store.query("SELECT strategie, symbol, side, t0, t1, ret, pnl, motiv FROM lab_tranzactii "
                                "WHERE t1 >= ? ORDER BY t1", (acum - self.zile * 86_400_000,))
        if not rows:
            return [], {"fara_date": 0}
        btc = self._btc()
        sy = {r[1] for r in rows} | ({btc} if btc else set())
        S = _Serii(self.store, sy, min(int(r[3]) for r in rows) - (FEREASTRA_BETA + 2) * H_MS, max(int(r[4]) for r in rows))
        out, lipsa, dev, sp_est = [], 0, [], 0
        for sid, sym, side, t0, t1, ret, pnl, motiv in rows:
            t0, t1 = int(t0), int(t1)
            c0, c1 = S.inchidere(sym, t0), S.inchidere(sym, t1)
            b0, b1 = (S.inchidere(btc, t0), S.inchidere(btc, t1)) if btc else (None, None)
            if not ret or pnl is None or not c0 or not (ret == ret) or not (pnl == pnl):
                lipsa += 1
                continue
            d = 1 if side > 0 else -1
            sp0, k0 = S.spread(sym, t0 + H_MS)
            sp1, k1 = S.spread(sym, t1 + H_MS)
            sp_est += (not k0) + (not k1)
            notional = float(pnl) / float(ret)
            q = notional / (float(c0) * (1 + d * (SLIP + sp0 / 2)))
            fund = 0.0
            for b in range(t0 + H_MS, t1 + H_MS, H_MS):  # funding pe barele ținute, ca în laborator._step_account
                r = S.rata(sym, b + H_MS)
                if r:
                    fund += d * r * q * (S.inchidere(sym, b) or c0)
            r_btc = (b1 / b0 - 1) if (b0 and b1) else 0.0
            dec = descompune_lab(d, ret, pnl, motiv, c0, c1, sp0, sp1, fund,
                                 S.beta(sym, t0 + H_MS, btc), r_btc)
            if not dec["estimat"] and c1:  # calitatea refacerii: umplerea dedusă din pnl față de formula laboratorului
                dev.append(abs(dec["umplere_iesire"] / (float(c1) * (1 - d * (SLIP + sp1 / 2))) - 1) * 1e4)
            dec.update({"strategie": sid, "simbol": sym, "sens": d, "t0": t0, "t1": t1, "motiv": motiv,
                        "r_btc": r_btc})
            out.append(dec)
        ident = max((abs(x["brut_mijloc"] + x["spread_alunecare"] + x["comisioane"] + x["finantare"] - x["net"])
                     for x in out), default=0.0)
        exact = max((abs(x["net"] - (x["net_raportat"] + x["comision_intrare"])) for x in out), default=0.0)
        cal = {"fara_date": lipsa, "identitate_max_usd": ident, "net_fata_de_pnl_max_usd": exact,
               "iesiri_la_inchidere": len(dev), "iesiri_estimate": sum(1 for x in out if x["estimat"]),
               "abatere_umplere_iesire_pb_mediana": float(np.median(dev)) if dev else None,
               "abatere_umplere_iesire_pb_p90": float(np.percentile(dev, 90)) if dev else None,
               "spread_implicit": sp_est}
        return out, cal

    def _productie(self) -> list:
        """Tranzacțiile producției, din registrul contabil (aceeași descompunere), pe noționalul de intrare."""
        try:
            trd = SituatiePnL(self.store, self.mod).tranzactii()
        except Exception:
            return []
        if not trd:
            return []
        q = ",".join("?" * len(trd))
        nt = {int(i): abs(float(s or 0)) * float(e or 0) for i, s, e in
              self.store.query(f"SELECT id, size, entry FROM trades WHERE id IN ({q})", tuple(trd))}
        out = []
        for tid, x in trd.items():
            n = nt.get(int(tid))
            if not n:
                continue
            out.append({**{k: x[k] for k in LINII_PB}, "notional": n, "net_raportat": x["net"], "comision_intrare": 0.0,
                        "estimat": bool(x.get("estimat")), "sens": 1 if x["sens"] == "LONG" else -1,
                        "strategie": "productie_" + x["tip"]})
        return out

    @staticmethod
    def _agregat(L: list) -> dict:
        pb = {k: np.array([x[k] / x["notional"] * 1e4 for x in L], dtype=float) for k in LINII_PB}
        rap = np.array([x["net_raportat"] / x["notional"] * 1e4 for x in L], dtype=float)
        return {"n": len(L), "long": sum(1 for x in L if x["sens"] > 0), "short": sum(1 for x in L if x["sens"] < 0),
                "estimate": sum(1 for x in L if x["estimat"]),
                "net_raportat_pb": _r(rap.mean()), "net_pb": _r(pb["net"].mean()), "brut_pb": _r(pb["brut_mijloc"].mean()),
                "factor_pb": _r(pb["factor"].mean()), "selectie_pb": _r(pb["selectie"].mean()),
                "t_selectie": _r(_t(pb["selectie"]), 2), "t_net": _r(_t(pb["net"]), 2),
                "executie_pb": _r(pb["spread_alunecare"].mean()), "comisioane_pb": _r(pb["comisioane"].mean()),
                "finantare_pb": _r(pb["finantare"].mean()),
                "net_usd": _r(sum(x["net"] for x in L), 2), "factor_usd": _r(sum(x["factor"] for x in L), 2),
                "selectie_usd": _r(sum(x["selectie"] for x in L), 2),
                "castigatoare_raportat": int((rap > 0).sum()), "castigatoare": int((pb["net"] > 0).sum()),
                "_sel": pb["selectie"], "_net": pb["net"]}

    def situatie(self, acum_ms=None) -> dict:
        t_start = time.time()
        L, cal = self.tranzactii(acum_ms)
        P = self._productie()
        st = self._strategii()
        grup = {}
        for x in L + P:
            grup.setdefault(x["strategie"], []).append(x)
        ag = {sid: self._agregat(v) for sid, v in grup.items()}
        out = []
        for sid, a in ag.items():
            if sid.startswith("productie_"):
                nume = "Producția: " + ("învățare" if sid.endswith("invatare") else "peste prag")
                ctl = CONTROL_INTRARE
            else:
                info = st.get(sid, {"nume": sid, "relativ": False})
                nume = info["nume"]
                ctl = None if sid in CONTROALE else (CONTROL_RELATIV if info["relativ"] else CONTROL_INTRARE)
            fc = None
            c = ag.get(ctl) if ctl else None
            if c is not None and c["n"] >= MIN_CONTROL and a["n"] >= MIN_BRAT:
                fc = {"control": ctl, "control_n": c["n"],
                      "dif_selectie_pb": _r(float(a["_sel"].mean() - c["_sel"].mean())),
                      "t_selectie": _r(_welch(a["_sel"], c["_sel"]), 2),
                      "percentila_selectie": _r(percentila(float(a["_sel"].mean()), c["_sel"], a["n"])),
                      "dif_net_pb": _r(float(a["_net"].mean() - c["_net"].mean())),
                      "percentila_net": _r(percentila(float(a["_net"].mean()), c["_net"], a["n"]))}
            out.append({"id": sid, "nume": nume, "scurt": _scurt(nume), "productie": sid.startswith("productie_"),
                        "control_aleator": sid in CONTROALE, "fata_de_aleator": fc,
                        **{k: v for k, v in a.items() if not k.startswith("_")}})
        out.sort(key=lambda r: (not r["productie"], -r["n"], r["id"]))
        cor = [(x["net_raportat"] - x["net"]) / x["notional"] * 1e4 for x in L]
        cal["corectie_comision_intrare_pb"] = _r(float(np.mean(cor)), 2) if cor else None
        rez = {"mod": self.mod, "zile": self.zile, "n_lab": len(L), "n_productie": len(P), "brate": out,
               "calitate": {k: (_r(v, 4) if isinstance(v, float) else v) for k, v in cal.items()},
               "concluzie": self.concluzie(out), "durata_s": round(time.time() - t_start, 3)}
        return rez

    @staticmethod
    def concluzie(out: list) -> str:
        """Un rând: brațul cu cele mai multe tranzacții (în afara controalelor) față de controlul lui, pe net și selecție."""
        cand = [r for r in out if not r["productie"] and not r["control_aleator"] and r.get("fata_de_aleator")]
        if not cand:
            return "Încă prea puține tranzacții în laborator pentru comparația pe selecție."
        r = max(cand, key=lambda x: x["n"])
        f = r["fata_de_aleator"]
        c = next((x for x in out if x["id"] == f["control"]), {})

        def n(v, z=0):
            return "—" if v is None else f"{v:+.{z}f}".replace(".", ",")

        def p(v):
            return "—" if v is None else f"{v:.0f}"
        return (f"{r['scurt']} ({r['n']} tr., {r['long']} LONG / {r['short']} SHORT): net {n(r['net_pb'])} pb "
                f"(raportat {n(r['net_raportat_pb'])}), din care factor {n(r['factor_pb'])} și selecție "
                f"{n(r['selectie_pb'])} pb (t {n(r['t_selectie'], 1)}); aleatorul: net {n(c.get('net_pb'))}, selecție "
                f"{n(c.get('selectie_pb'))} pb. Față de aleator: percentila {p(f['percentila_net'])} pe net, "
                f"{p(f['percentila_selectie'])} pe selecție.")


def situatie_lab(store, mod="simulare", zile=ZILE_IMPLICIT, cache_s=300) -> dict:
    """Pentru panou (`/api/pnl_lab`): cache 5 minute; tranzacțiile laboratorului se închid o dată pe oră."""
    k = (mod, int(zile))
    t, v = _CACHE.get(k, (0.0, None))
    if v is not None and time.time() - t < cache_s:
        return v
    v = LaboratorPeAceeasiBaza(store, mod, zile).situatie()
    _CACHE[k] = (time.time(), v)
    return v
