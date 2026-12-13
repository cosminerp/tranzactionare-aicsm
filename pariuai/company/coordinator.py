"""Coordonatorul de birou: din prognozele celor zece analiști ai biroului (numai cele scrise în registru la bara aceea)
face decizia LONG / SHORT / CASH a biroului, o trece prin CRO și o măsoară la maturizare — în UMBRĂ, pe capital virtual
propriu fiecărui birou și model. Nu trimite ordine, nu atinge contul și nu dă nimănui autoritate în portofoliul companiei.

Două versiuni concurente pe fiecare birou (orizont 6 h):
  coord-ctl-1  controlul simplu, cu reguli înghețate: voturile rolurilor de selecție (R01, R02, R03, R06, R07) aleg
               candidatul; specialistul de sens (R09 pe LONG, R10 pe SHORT) trebuie să dea ≥ 50% șansă de net pozitiv;
               regimul de stres (R08 ≥ 60%) înjumătățește mărimea; altfel CASH (expunere zero, cu motivul scris).
  coord-g1     candidatul învățat: netul așteptat pe fiecare sens, calibrat pe prognozele trecute ale biroului (generate
               în afara antrenării) față de rezultatul lor net; intră numai dacă netul așteptat e pozitiv.
Pentru control se rulează pe același snapshot și echipa FĂRĂ fiecare rol (plus un control cu rol duplicat): contribuția
decizională imediată a rolului = rezultatul echipei complete − rezultatul echipei fără el, pe aceleași bare.

Ținta învățată e deja NETĂ (costul și fundingul sunt în etichetă): costul nu se mai scade a doua oară (`net_asteptat`)."""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

from . import registry
from .academy import H, ROLURI
from .contracts import PortfolioIntent
from .risk_control import LIMITE, evalueaza

HC = 6
VERSIUNE = "coordonator-1"
SELECTIE = ("R01", "R02", "R03", "R06", "R07")
CTL, G1 = "coord-ctl-1", "coord-g1"
REGULI_CTL = {"voturi_min": 2, "p_min": 0.50, "p_stres": 0.60, "pondere": 0.10, "versiune": "coord-ctl-1"}
MIN_RANDURI_G1, REANTR = 300, 6

SCHEMA = """
CREATE TABLE IF NOT EXISTS acad_decizii (ts INTEGER, desk TEXT, model TEXT, h INTEGER, decizie TEXT, pozitii TEXT, motive TEXT, surse TEXT,
  refuzat TEXT, cro TEXT, cro_motive TEXT, comparatie TEXT, emis_la INTEGER, provenienta TEXT, snapshot_id TEXT, net_pb REAL, net_pb_0 REAL,
  contrafactual_pb REAL, n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER, PRIMARY KEY (ts, desk, model, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_decizii_fara (ts INTEGER, desk TEXT, model TEXT, rol TEXT, schimbat INTEGER, decizie TEXT, pozitii TEXT,
  net_pb REAL, PRIMARY KEY (ts, desk, model, rol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_coord_x (ts INTEGER, desk TEXT, symbol TEXT, voturi REAL, pl REAL, ps REAL, cost REAL, fund REAL, pstres REAL,
  PRIMARY KEY (ts, desk, symbol)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_experimente (id TEXT PRIMARY KEY, ipoteza TEXT, factor TEXT, comparatie TEXT, criteriu_abandon TEXT,
  creat_la INTEGER, stare TEXT, rezultat TEXT);
"""
EXPERIMENTE = [
    ("E1-cost-sau-selectie", "Semnalele de selecție aleg instrumente mai bune decât un instrument aleator comparabil, dincolo de cost și funding",
     "selecția (voturile), cu costul și fundingul ținute fixe", "cost/funding singure · modelul complet · instrument aleator din același birou · cash",
     "abandon dacă după 30 de zile avantajul marginal al selecției are intervalul 95% pe blocuri de zile sub 0"),
    ("E2-cand-merita-intrarea", "Netul așteptat calibrat (coord-g1) separă intrările care acoperă costul de cele care nu",
     "pragul de intrare învățat (net așteptat > 0), față de regula fixă", "cash · coord-ctl-1 (regula simplă) · specialistul v1/v2 · același buget",
     "abandon dacă după 30 de zile coord-g1 e sub cash ȘI sub coord-ctl-1 pe aceleași zile; zero intrări = verdict de abținere"),
    ("E3-ce-analist-ajuta", "Scoaterea unui rol din echipă schimbă decizia biroului și rezultatul net",
     "un singur rol scos pe rând (ponderile nu se reantrenează: contribuție decizională imediată)", "echipa completă · echipa fără fiecare rol · control cu rol duplicat",
     "un rol cu contribuție ≤ 0 după 30 de zile rămâne în cercetare cu influență zero"),
]


def net_asteptat(tinta: str, miscare_pb: float, cost_pb: float, funding_pb: float, sens: int) -> float:
    """Netul așteptat pe un sens. Țintă `bruta`: mișcarea pe sens − costul execuției − fundingul plătit (LONG îl plătește
    când e pozitiv, SHORT îl primește). Țintă `neta`: costul și fundingul sunt deja în ea — NU se mai scad o dată."""
    if tinta == "neta":
        return float(miscare_pb)
    if tinta == "bruta":
        return float(miscare_pb) - float(cost_pb) - sens * float(funding_pb)
    raise ValueError("tinta trebuie să fie «bruta» sau «neta»")


def _gen(model: str) -> int:
    m = re.search(r"-g(\d+)", model)
    return int(m.group(1)) if m else 0


def _principal(modele) -> str | None:
    """Versiunea fiecărui rol folosită de coordonator: cea mai veche versiune învățată care încă emite (n-a fost retrasă);
    fără niciuna, martorul rolului. Regulă cauzală: depinde numai de ce s-a emis la bara aceea."""
    inv = sorted([m for m in modele if not m.startswith("ctl")], key=lambda m: (_gen(m), not m.startswith("comun"), m))
    if inv:
        return inv[0]
    return "ctl-prev" if "ctl-prev" in modele else ("ctl" if "ctl" in modele else None)


def _intrari(F: pd.DataFrame, desk: str) -> dict:
    """Ce a primit coordonatorul de la fiecare rol al biroului la această bară (și ce lipsește)."""
    D = F[F["desk"] == desk]
    surse, voturi, pl, ps, cost, fund, pst, lipsa = {}, {}, {}, {}, {}, {}, None, []
    for rol in ROLURI:
        R = D[D["rol"] == rol]
        m = _principal(set(R["model"])) if len(R) else None
        if m is None:
            lipsa.append(rol)
            continue
        surse[rol] = m
        R = R[R["model"] == m]
        if rol in SELECTIE:
            for sy, se in zip(R["symbol"], R["sens"]):
                if sy != "-":
                    voturi.setdefault(rol, {})[sy] = int(se)
            voturi.setdefault(rol, {})
        elif rol == "R04":
            cost = dict(zip(R["symbol"], R["valoare"]))
        elif rol == "R05":
            fund = dict(zip(R["symbol"], R["valoare"]))
        elif rol == "R08":
            pst = float(R["valoare"].iloc[0])
        elif rol == "R09":
            pl = {sy: v for sy, v in zip(R["symbol"], R["valoare"]) if sy != "-"}
        elif rol == "R10":
            ps = {sy: v for sy, v in zip(R["symbol"], R["valoare"]) if sy != "-"}
    Rc = D[(D["rol"] == "R04") & (D["model"] == "ctl")]
    sp = {sy: max(0.0, (v - 16.0) / 1e4) for sy, v in zip(Rc["symbol"], Rc["valoare"])}     # spreadul cotat cunoscut la decizie
    return {"surse": surse, "voturi": voturi, "pl": pl, "ps": ps, "cost": cost, "fund": fund, "pstres": pst, "lipsa": lipsa, "spread": sp,
            "simboluri": sorted(set(cost) | set(pl) | set(ps) | {s for v in voturi.values() for s in v})}


def _total_voturi(I, fara=None, dublu=None) -> dict:
    t = {}
    for rol, v in I["voturi"].items():
        if rol == fara:
            continue
        for sy, se in v.items():
            t[sy] = t.get(sy, 0) + se * (2 if rol == dublu else 1)
    return t


def decide_ctl(I: dict, fara: str | None = None, dublu: str | None = None):
    """Controlul cu reguli înghețate. Întoarce (poziții, motive, cei mai buni candidați refuzați)."""
    R = REGULI_CTL
    tv = _total_voturi(I, fara, dublu)
    poz, motive, refuzat = [], [], []
    w = R["pondere"]
    if fara != "R08" and I["pstres"] is not None and I["pstres"] >= R["p_stres"]:
        w /= 2
        motive.append(f"regim: p(stres) {I['pstres']:.0%} ≥ {R['p_stres']:.0%} → mărimea înjumătățită")
    for sens, nume, p_dict, rol_p in ((1, "LONG", I["pl"], "R09"), (-1, "SHORT", I["ps"], "R10")):
        cand = [(sy, v * sens) for sy, v in tv.items() if v * sens >= R["voturi_min"]]
        if not cand:
            motive.append(f"{nume}: niciun instrument cu cel puțin {R['voturi_min']} voturi ale analiștilor de selecție")
            continue
        sy, v = max(cand, key=lambda c: (c[1], p_dict.get(c[0], 0.0), c[0]))
        p = None if fara == rol_p else p_dict.get(sy)
        c = {"symbol": sy, "sens": sens, "voturi": int(v), "p": p, "cost": I["cost"].get(sy), "fund": I["fund"].get(sy), "w_cio": w}
        if p is not None and p < R["p_min"]:
            motive.append(f"{nume} {sy.split('/')[0]}: {int(v)} voturi, dar specialistul de sens dă {p:.0%} șansă de net pozitiv (< {R['p_min']:.0%}) → CASH")
            refuzat.append(c)
            continue
        if p is None and fara != rol_p:
            motive.append(f"{nume} {sy.split('/')[0]}: fără estimarea specialistului de sens ({rol_p} lipsă) → intră numai pe voturi")
        poz.append(c)
    return poz, motive, refuzat


def schimbare(poz: list, pv: list) -> int:
    """[M24 B] 1 dacă brațul fără rol diferă de complet ca simbol, sens SAU mărime (w_cio). Înainte se comparau numai simbolul și
    sensul: R08 reducea 10% → 5% fără ca schimbarea să fie numărată."""
    f = lambda L: sorted((x["symbol"], int(x["sens"]), round(float(x.get("w_cio") or 0.0), 6)) for x in L)
    return int(f(poz) != f(pv))


class _G1:
    """Calibrarea netului așteptat pe sens, din istoricul biroului scris la decizie (`acad_coord_x`) ⋈ etichete."""

    def __init__(self, X: pd.DataFrame):
        self.ok, self.n = False, len(X)
        if len(X) < MIN_RANDURI_G1 or X["ts"].nunique() < 12:
            return
        A = self._x(X)
        self.w = {}
        for sens, col in ((1, "net_long_pb"), (-1, "net_short_pb")):
            y = X[col].clip(-500, 500).to_numpy(float)
            k = A.shape[1]
            R = 0.1 * len(A) * np.eye(k); R[0, 0] = 0
            self.w[sens] = np.linalg.solve(A.T @ A + R + 1e-9 * np.eye(k), A.T @ y)
        self.ok = True

    @staticmethod
    def _x(X):
        f = lambda c, d: pd.to_numeric(X[c], errors="coerce").fillna(d).to_numpy(float)
        return np.column_stack([np.ones(len(X)), f("voturi", 0), f("pl", 0.3) - 0.3, f("ps", 0.3) - 0.3, (f("cost", 30) - 30) / 30,
                                f("fund", 0) / 10, f("pstres", 0.33) - 0.33])

    def asteapta(self, X):
        A = self._x(X)
        # ținta e NETĂ: costul și fundingul sunt deja în ea (R04 / R05 intră doar ca trăsături)
        return {s: np.array([net_asteptat("neta", v, 0, 0, s) for v in A @ w]) for s, w in self.w.items()}


def decide_g1(I, Xb: pd.DataFrame, g1: _G1 | None):
    if g1 is None or not g1.ok or Xb.empty:
        return [], ["candidatul învățat nu are încă destule decizii maturizate ale birourilor (minimum "
                    f"{MIN_RANDURI_G1} rânduri pe 12 bare) → CASH"], []
    e = g1.asteapta(Xb)
    poz, motive, refuzat = [], [], []
    for sens, nume in ((1, "LONG"), (-1, "SHORT")):
        i = int(np.argmax(e[sens]))
        r = Xb.iloc[i]
        c = {"symbol": r["symbol"], "sens": sens, "voturi": int(r["voturi"]), "p": None if r["pl" if sens > 0 else "ps"] != r["pl" if sens > 0 else "ps"] else float(r["pl" if sens > 0 else "ps"]),
             "cost": None if r["cost"] != r["cost"] else float(r["cost"]), "fund": None if r["fund"] != r["fund"] else float(r["fund"]),
             "asteptat": float(e[sens][i]), "w_cio": REGULI_CTL["pondere"]}
        if e[sens][i] > 0:
            poz.append(c)
        else:
            motive.append(f"{nume}: cel mai bun net așteptat e {e[sens][i]:+.0f} pb ({r['symbol'].split('/')[0]}) ≤ 0 → CASH")
            refuzat.append(c)
    return poz, motive, refuzat


def _eticheta(poz) -> str:
    s = sorted({("LONG" if p["sens"] > 0 else "SHORT") for p in poz})
    return "+".join(s) if s else "CASH"


def _rezultat(poz, e6: dict, cheie="w_cro"):
    """Σ pondere × netul realizat pe sens, în pb din capitalul biroului. Întoarce (net, câte etichete există)."""
    net, n = 0.0, 0
    for p in poz:
        r = e6.get(p["symbol"])
        if r is None:
            continue
        net += p.get(cheie, p.get("w_cio", 0.0)) * (r[0] if p["sens"] > 0 else r[1])
        n += 1
    return net, n


def pas(con, E: pd.DataFrame, acum: int, emis: int, fortat=()) -> int:
    con.executescript(SCHEMA)
    con.executemany("INSERT OR IGNORE INTO acad_experimente VALUES (?,?,?,?,?,?,?,NULL)", [(*x, emis, "in_desfasurare") for x in EXPERIMENTE])
    E6 = E[E["h"] == HC]
    lab = {t: {sy: (a, b) for sy, a, b in zip(g["symbol"], g["net_long_pb"], g["net_short_pb"])} for t, g in E6.groupby("ts")}
    bare = [r[0] for r in con.execute("SELECT ts FROM acad_bare WHERE ts NOT IN (SELECT DISTINCT ts FROM acad_decizii) ORDER BY ts").fetchall()]
    n_dec, g1, t_g1 = 0, None, None
    for T in bare:
        F = pd.read_sql("SELECT analyst_id, model, desk, rol, symbol, sens, tip, valoare, ales, scris_la FROM acad_prognoze "
                        "WHERE ts = ? AND h = ?", con, params=(int(T), HC))
        pe = con.execute("SELECT provenienta FROM acad_emiteri WHERE ts = ? AND h = ?", (int(T), HC)).fetchone()
        if F.empty:
            con.execute("INSERT OR IGNORE INTO acad_decizii (ts, desk, model, h, decizie, stare, rev, emis_la, provenienta) VALUES (?,?,?,?,?,?,0,?,?)",
                        (int(T), "-", "-", HC, "FARA_PROGNOZE", "complete", emis, "replay"))
            continue
        # proveniența deciziei = cea mai slabă proveniență a intrărilor ei, apoi momentul propriei emiteri
        prov_in = pe[0] if pe else "provenienta_neconfirmata"
        are_et = T in lab
        if are_et or emis >= T + H + HC * H or prov_in in ("replay", "provenienta_neconfirmata"):
            prov = "replay"
        elif prov_in == "shadow_prospectiv" and emis <= T + H // 2:
            prov = "shadow_prospectiv"
        else:
            prov = prov_in if prov_in != "shadow_prospectiv" else "tardiv"
        ceas = int(T) if prov == "replay" else int(emis)          # replay: ceasul simulat al barei; altfel ceasul real al emiterii
        T0 = (T // (REANTR * H)) * REANTR * H
        if t_g1 != T0:
            X = pd.read_sql("SELECT x.*, e.net_long_pb, e.net_short_pb FROM acad_coord_x x JOIN lab_scenarii e ON e.ts = x.ts AND e.symbol = x.symbol "
                            "AND e.h = ? WHERE x.ts <= ? AND e.net_long_pb IS NOT NULL", con, params=(HC, int(T0) - (HC + 1) * H))
            g1, t_g1 = _G1(X), T0
        try:
            v1 = pd.read_sql("SELECT desk, symbol, sens, w_cro FROM comp_portofoliu WHERE ts = ?", con, params=(int(T),))
        except Exception:                            # noqa: BLE001
            v1 = pd.DataFrame(columns=["desk", "symbol", "sens", "w_cro"])
        try:
            v2 = pd.read_sql("SELECT desk, symbol, sens, w_cro FROM comp_candidati_portofoliu WHERE ts = ? AND model LIKE '%h6'", con, params=(int(T),))
        except Exception:                            # noqa: BLE001
            v2 = pd.DataFrame(columns=["desk", "symbol", "sens", "w_cro"])
        for desk in registry.BIROURI:
            if not (F["desk"] == desk).any():
                continue
            I = _intrari(F, desk)
            tv = _total_voturi(I)
            xr = [(int(T), desk, sy, float(tv.get(sy, 0)), I["pl"].get(sy), I["ps"].get(sy), I["cost"].get(sy), I["fund"].get(sy), I["pstres"])
                  for sy in I["simboluri"]]
            con.executemany("INSERT OR IGNORE INTO acad_coord_x VALUES (?,?,?,?,?,?,?,?,?)", xr)
            Xb = pd.DataFrame(xr, columns=["ts", "desk", "symbol", "voturi", "pl", "ps", "cost", "fund", "pstres"])
            fmt = lambda d: [f"{'LONG' if s > 0 else 'SHORT'} {sy.split('/')[0]}" for sy, s in zip(d["symbol"], d["sens"])]
            comp = {"v1": fmt(v1[(v1["desk"] == desk) & (v1["w_cro"] > 0)]) or ["CASH"], "v2": fmt(v2[(v2["desk"] == desk) & (v2["w_cro"] > 0)]) or ["CASH"]}
            for model, (poz, motive, refuzat) in ((CTL, decide_ctl(I)), (G1, decide_g1(I, Xb, g1))):
                # CRO: ceasul modului și pierderile efective ale registrului virtual al acestui birou și model
                zi0 = (ceas // (24 * H)) * 24 * H
                pz = con.execute("SELECT COALESCE(SUM(CASE WHEN ts >= ? THEN net_pb END), 0), COALESCE(SUM(net_pb), 0), COUNT(*) FROM acad_decizii "
                                 "WHERE desk = ? AND model = ? AND stare = 'complete' AND ts + ? <= ?", (zi0, desk, model, (HC + 1) * H, ceas)).fetchone()
                intent = PortfolioIntent(int(T), {(p["symbol"], p["sens"]): p["w_cio"] for p in poz}, {(p["symbol"], p["sens"]): desk for p in poz},
                                         {(p["symbol"], p["sens"]): p.get("asteptat", 0.0) for p in poz})
                vd = evalueaza(intent, I["spread"], acum_ms=ceas, pierdere_zi_pct=pz[0] / 100.0, pierdere_totala_pct=pz[1] / 100.0)
                for p in poz:
                    p["w_cro"] = float(vd.approved.get((p["symbol"], p["sens"]), 0.0))
                aprobate = [p for p in poz if p["w_cro"] > 0]
                dec = _eticheta(aprobate)
                if poz and not aprobate:
                    motive = motive + ["CRO a blocat toate pozițiile → CASH"]
                con.execute(
                    "INSERT OR IGNORE INTO acad_decizii (ts, desk, model, h, decizie, pozitii, motive, surse, refuzat, cro, cro_motive, comparatie, emis_la, "
                    "provenienta, snapshot_id, stare, rev, actualizat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0,?)",
                    (int(T), desk, model, HC, dec, json.dumps(poz, ensure_ascii=False), json.dumps(motive, ensure_ascii=False),
                     json.dumps({"folosite": I["surse"], "lipsa": I["lipsa"], "voturi": I["voturi"], "pstres": I["pstres"]}, ensure_ascii=False),
                     json.dumps(refuzat, ensure_ascii=False), vd.status, json.dumps(vd.reasons, ensure_ascii=False), json.dumps(comp, ensure_ascii=False),
                     int(emis), prov, f"{int(T)}:{desk}", "pending", int(emis)))
                n_dec += 1
                if model == CTL:                    # echipa fără fiecare rol, plus controlul cu rol duplicat (nu trebuie să «ajute»)
                    var = [(rol, decide_ctl(I, fara=rol)[0]) for rol in ROLURI] + [("dublu-R01", decide_ctl(I, dublu="R01")[0])]
                    rows_f = []
                    for rol, pv in var:
                        # [M24 B] post-CRO pe brațul fără rol: același control și aceleași limite, cu pierderile PROPRII ale brațului
                        pzf = con.execute("SELECT COALESCE(SUM(CASE WHEN ts >= ? THEN net_pb END), 0), COALESCE(SUM(net_pb), 0) FROM acad_decizii_fara "
                                          "WHERE desk = ? AND model = ? AND rol = ? AND ts + ? <= ?", (zi0, desk, model, rol, (HC + 1) * H, ceas)).fetchone()
                        try:
                            vf = evalueaza(PortfolioIntent(int(T), {(x["symbol"], x["sens"]): x["w_cio"] for x in pv},
                                                           {(x["symbol"], x["sens"]): desk for x in pv}, {(x["symbol"], x["sens"]): 0.0 for x in pv}),
                                           I["spread"], acum_ms=ceas, pierdere_zi_pct=pzf[0] / 100.0, pierdere_totala_pct=pzf[1] / 100.0)
                            for x in pv:
                                x["w_cro"] = float(vf.approved.get((x["symbol"], x["sens"]), 0.0))
                        except Exception:  # noqa: BLE001 — brațul incomplet are rezultat necunoscut (fără w_cro)
                            pass
                        rows_f.append((int(T), desk, model, rol, schimbare(poz, pv), _eticheta(pv), json.dumps(pv, ensure_ascii=False)))
                    con.executemany("INSERT OR IGNORE INTO acad_decizii_fara VALUES (?,?,?,?,?,?,?,NULL)", rows_f)
        con.commit()
    # maturizarea: deciziile nefinale și cele cu etichete schimbate (întârziate sau corectate) — o revizie pe schimbare
    fortat = sorted({int(t) for t in fortat})
    q = "SELECT ts, desk, model, pozitii, refuzat, net_pb, net_pb_0, n_etichete, stare, rev FROM acad_decizii WHERE desk != '-' AND ts + ? <= ? AND (stare != 'complete'"
    par = [HC * H, int(acum)]
    if fortat:
        q += f" OR ts IN ({','.join('?' * len(fortat[-2000:]))})"
        par += fortat[-2000:]
    for ts, desk, model, pj, rj, net_v, net0, ne_v, st_v, rev in con.execute(q + ")", par).fetchall():
        e6 = lab.get(ts, {})
        poz, ref = json.loads(pj or "[]"), json.loads(rj or "[]")
        net, n = _rezultat(poz, e6)
        cf, ncf = _rezultat(ref, e6, cheie="w_cio")
        complet = n >= len(poz) and (ncf >= len(ref))
        st = "complete" if complet and (poz or ref or e6) else ("partial" if n or ncf else "pending")
        if not poz and not ref:
            st = "complete" if e6 else "pending"
        if st == "pending" or (st == st_v and ne_v == n and net_v is not None and abs(net_v - net) < 1e-9):
            continue
        con.execute("UPDATE acad_decizii SET net_pb = ?, net_pb_0 = COALESCE(net_pb_0, ?), contrafactual_pb = ?, n_etichete = ?, stare = ?, rev = ?, "
                    "actualizat_la = ? WHERE ts = ? AND desk = ? AND model = ? AND h = ?",
                    (net, net if st == "complete" else None, cf if ref else None, n, st, (rev or 0) + 1, int(emis), ts, desk, model, HC))
        if model == CTL:
            for rol, pvj in con.execute("SELECT rol, pozitii FROM acad_decizii_fara WHERE ts = ? AND desk = ? AND model = ?", (ts, desk, model)).fetchall():
                con.execute("UPDATE acad_decizii_fara SET net_pb = ? WHERE ts = ? AND desk = ? AND model = ? AND rol = ?",
                            (_rezultat(json.loads(pvj or "[]"), e6, cheie="w_cio")[0], ts, desk, model, rol))
    con.commit()
    try:                                            # contul virtual al firmei (mandatul 04 §3): o eroare aici nu oprește coordonatorii
        from . import positions
        positions.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_pozitii', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # „Cine urmează?” (mandatul 05): în umbră, în tranșe scurte; o eroare aici nu oprește nimic
        from . import urmeaza
        urmeaza.pas(con, acum, emis, max_bare=48)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_urmeaza', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] M4 (mandatul 08 §1): registrul greșelilor mature; numai citire + o fotografie în uf_puls
        from . import registru_erori
        registru_erori.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_registru_erori', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] U5 (mandatul 05): calendarul de sesiune al acțiunilor tokenizate, verificat pe date (o dată la 6 h)
        from .. import sesiune
        sesiune.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_sesiune', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] U5 partea 2: familia acțiunilor tokenizate (urmeaza-act-1, tabele ufa_*), numai cu calendarul verificat
        from . import urmeaza_actiuni
        urmeaza_actiuni.pas(con, acum, emis, max_bare=400)   # 13 piețe: reluarea de 14 zile încape într-un pas (coordonatorul rulează o dată pe bară)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_urmeaza_actiuni', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] vocile redundante grupate (protocol C.4; M13 §3): numai citire + un rând la 6 h; influență pe ordine zero
        from .. import voci_grupare
        voci_grupare.pas(con, int(emis))
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_voci_grupare', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] M4 (lista veche): direcția pieței separat de selecție — numai citire + un rând la 6 h; influență pe ordine zero
        from .. import factor_comun
        factor_comun.pas(con, int(emis))
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_factor_comun', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # mandatul 09 §B: prima generație de specialiști (umbră; aceleași fotografii și aceeași coadă)
        from . import generatia
        generatia.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_generatia', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [AI] M4 (mandatul 08 §2): ciclul de viață al candidaților generației (numai citire pe gen_*; o dată pe oră)
        from . import organizatie
        organizatie.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_organizatie', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # mandatul 10: politica (campion / candidat), CIO / CRO, lecțiile, incidentele, raportul zilnic
        from . import invatare
        invatare.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_invatare', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [CONT] conturile pereche ale politicilor (10 §3, 08 §4, 05 §3): o dată pe oră, numai citire + un rând
        from .. import contabilitate_pereche
        contabilitate_pereche.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_conturi_pereche', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    try:                                            # [CONT] 10 §4: repornirea din checkpoint pe registrele pm_* (control + probă pe o copie), la ≤ 6 h
        from .. import contabilitate_repornire
        contabilitate_repornire.pas(con, acum, emis)
    except Exception as e:                          # noqa: BLE001
        con.rollback()
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_repornire', ?, ?)", (repr(e)[:500], int(emis)))
        con.commit()
    return n_dec
