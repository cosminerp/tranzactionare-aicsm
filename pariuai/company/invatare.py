"""Electric Wall TAI învață și decide singur (mandatul 10; sesiunea principală, 11.12.2026). Versiunea `inv-1`.

Stratul de POLITICĂ peste prima generație (`generatia.py`, gen-1). Specialiștii emit; politica le combină:
  p_miscare = σ(a0 + a1·logit p_activitate + a2·logit R1 + a3·știre_nouă)            (R1 = uf_baze, frecvențele obișnuite)
  p_sus     = σ(b0 + b1·logit q_direcție + b2·logit flux_sus + Σ lecții)            (condiționat de mișcare)
  avantaj   = p_miscare · (2·p_sus − 1) · θ − cost   →  CIO: O SINGURĂ țintă pe oportunitate (LONG / SHORT / CASH, mărime);
  CRO: veto (cotație lipsă, mișcare deja consumată, expunere peste plafon, prea târziu pentru orizont).
Oportunitatea = (eveniment, țintă) la orizontul principal preînregistrat h = 3.

Două responsabilități, cu dovezi diferite:
  • POLITICA (datele): parametrii, calibrarea, ponderile specialiștilor și lecțiile se schimbă în limite prestabilite, fără ca
    hash-ul codului să se schimbe. Fiecare versiune (`pol_versiuni`) păstrează părintele, datele mature de antrenare (as_of,
    număr, amprentă), codul, amprenta parametrilor și motivul. Fiecare decizie (`pol_decizii`) poartă versiunea care a produs-o.
  • CODUL (mentenanța): incidentele (`pol_incidente`) rămân deschise și vizibile până la reparație; între timp sistemul
    rulează cu ultima versiune sănătoasă sau se abține pe piața afectată (CRO).

Învățarea: la termenul de reantrenare (zilnic) și cu ≥ MIN_NOI rezultate mature noi, un CANDIDAT se antrenează numai pe trecutul
disponibil la acel moment; campionul rămâne activ; amândoi scriu decizia ÎNAINTE de rezultat pe aceleași oportunități (lista
de dezacorduri). Evaluarea campionului e independentă de candidat. Promovarea (numai a politicii simulate) cere ≥ 14 zile
prospective, diferența zilnică pereche > 0 cu p (bootstrap pe zile, Holm pe candidații încercați) ≤ 0,05 și Brier nu mai
slab; la regresie se revine la campionul anterior, cu motivul. Lecțiile (`pol_lectii`) se formulează numai din valori mature.

Nicio permisiune pentru bani reali: totul e în umbră; contul real rămâne decizia distinctă a proprietarului."""
from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import generatia as G

H = G.H
ZI = G.ZI
VERSIUNE = "inv-1"
HP = 3                                               # orizontul principal preînregistrat (mandatul 09 §C)
REGULI = {"versiune": VERSIUNE, "h": HP, "capital_usd": 10_000.0, "fractie_max": 0.10, "plafon_expunere": 3.0, "min_noi": 500,
          "limite": {"a0": [-2, 2], "a1": [0, 2], "a2": [-1, 1], "a3": [-1, 1], "b0": [-2, 2], "b1": [0, 2], "b2": [-1, 1], "lectie": [-0.5, 0.5]},
          "lectie": {"min_n": 50, "min_zile": 5, "min_abatere": 0.05, "min_z": 3.0},
          "promovare": {"min_zile": 14, "alfa": 0.05}, "regresie": {"min_zile": 7, "alfa": 0.05},
          "max_oportunitati_pas": 8000, "verificare_ore": 4}
POL0 = {"a": [0.0, 1.0, 0.0, 0.0], "b": [0.0, 1.0, 0.0], "lectii": []}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pol_versiuni (pol_id TEXT PRIMARY KEY, rol TEXT, parinte TEXT, creat_la INTEGER, antrenat_pana INTEGER,
  n_date INTEGER, date_amprenta TEXT, cod TEXT, amprenta TEXT, params TEXT, motiv TEXT, promovat_la INTEGER, retras_la INTEGER, motiv_retragere TEXT);
CREATE TABLE IF NOT EXISTS pol_decizii (pol_id TEXT, cheie TEXT, symbol TEXT, h INTEGER, ts_bara INTEGER, emis_la INTEGER, provenienta TEXT,
  p_miscare REAL, p_sus REAL, prag_pb REAL, cost_pb REAL, avantaj_pb REAL, tinta TEXT, marime REAL, veto TEXT, stiut TEXT,
  ts_intrare INTEGER, estimare INTEGER, PRIMARY KEY (pol_id, cheie, symbol, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pol_rezultate (pol_id TEXT, cheie TEXT, symbol TEXT, h INTEGER, matur_la INTEGER, y_miscare INTEGER, y_sus INTEGER,
  net_pb REAL, net_usd REAL, cost_usd REAL, funding_pb REAL, estimare INTEGER, scris_la INTEGER, PRIMARY KEY (pol_id, cheie, symbol, h)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pol_lectii (lectie_id TEXT PRIMARY KEY, creat_la INTEGER, conditie TEXT, populatie INTEGER, zile INTEGER, surse_comune TEXT,
  p_medie REAL, observat REAL, brier_inainte REAL, brier_dupa REAL, ajustare REAL, exemple_contrare TEXT, text TEXT, pol_id TEXT);
CREATE TABLE IF NOT EXISTS pol_incidente (inc_id TEXT PRIMARY KEY, deschis_la INTEGER, tip TEXT, descriere TEXT, piata TEXT, numai_dezvoltare INTEGER,
  stare TEXT, inchis_la INTEGER, rezolvare TEXT, ultima_vedere INTEGER);
CREATE TABLE IF NOT EXISTS pol_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_pol_dec_ts ON pol_decizii (pol_id, ts_bara);
"""


def _cod() -> str:
    """Versiunea codului instalat (supraveghetorul), altfel amprenta acestui fișier."""
    try:
        from .. import config
        p = Path(config.DATA_DIR) / "supraveghetor.json"
        return json.loads(p.read_text(encoding="utf-8")).get("cod") or "?"
    except Exception:                                            # noqa: BLE001
        return "fisier:" + hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def _amprenta(params: dict) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()[:12]


def _puls(con, cheie, val, t):
    con.execute("INSERT OR REPLACE INTO pol_puls VALUES (?,?,?)", (cheie, json.dumps(val, default=str, ensure_ascii=False), int(t)))


def _citeste_puls(con, cheie):
    r = con.execute("SELECT valoare FROM pol_puls WHERE cheie = ?", (cheie,)).fetchone()
    return json.loads(r[0]) if r else None


# ------------------------------------------------------------------------------------------------ versiunile politicii
def asigura_campion(con, t: int) -> str:
    r = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'campion' ORDER BY promovat_la DESC LIMIT 1").fetchone()
    if r:
        return r[0]
    pid = "pol-0"
    con.execute("INSERT OR IGNORE INTO pol_versiuni VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, "campion", None, int(t), None, 0, None, _cod(), _amprenta(POL0), json.dumps(POL0), "politica inițială: specialiștii așa cum emit "
                 "(p_mișcare = activitatea, p_sus = direcția), fără calibrare învățată", int(t), None, None))
    return pid


def politici_active(con) -> list:
    return con.execute("SELECT pol_id, rol, params FROM pol_versiuni WHERE rol IN ('campion', 'candidat') ORDER BY rol").fetchall()


# ------------------------------------------------------------------------------------------------ oportunitățile (fotografia comună)
def _oportunitati(con, pol_id: str, n: int) -> pd.DataFrame:
    """Rândurile la h = 3 unde activitatea și direcția au emis, încă nedecise de politica dată; întâi cele proaspete."""
    ult = con.execute("SELECT MAX(ts_bara) FROM gen_emisii WHERE cand_id = 'G1-ACT'").fetchone()[0] or 0
    creat = con.execute("SELECT creat_la, antrenat_pana FROM pol_versiuni WHERE pol_id = ?", (pol_id,)).fetchone()
    t_min = int(creat[1]) if creat and creat[1] else 0      # candidatul decide numai după momentul antrenării lui (fără viitor)
    sel = ("SELECT a.cheie, a.symbol, a.h, a.ts_bara, a.provenienta, a.p AS p_act, a.ref_r2 AS r1, a.cunoscut AS k_act, d.p AS q_dir, d.ref_flux AS flux_sus, "
           "d.cunoscut AS k_dir FROM gen_emisii a JOIN gen_emisii d ON d.cand_id = 'G1-DIR' AND d.cheie = a.cheie AND d.symbol = a.symbol AND d.h = a.h "
           "WHERE a.cand_id = 'G1-ACT' AND a.h = ? AND a.ts_bara >= ? AND NOT EXISTS (SELECT 1 FROM pol_decizii x WHERE x.pol_id = ? AND x.cheie = a.cheie "
           "AND x.symbol = a.symbol AND x.h = a.h) ")
    noi = pd.read_sql(sel + "AND a.ts_bara >= ? ORDER BY a.ts_bara DESC LIMIT ?", con, params=(HP, t_min, pol_id, int(ult) - 2 * H, int(n)))
    rest = pd.read_sql(sel + "AND a.ts_bara < ? ORDER BY a.ts_bara LIMIT ?", con, params=(HP, t_min, pol_id, int(ult) - 2 * H, max(int(n) - len(noi), 0)))
    return pd.concat([noi, rest], ignore_index=True) if len(rest) else noi


def _stiri_tinta(con, simboluri, t0, t1) -> set:
    """Țintele cu o poveste nouă (G1-STI) recepționată în (T − 6 h, T]: știrea intră ca semnal separat, măsurat cu și fără ea."""
    if not simboluri:
        return set()
    q = ",".join("?" * len(simboluri))
    return {(s, int(tb)) for s, tb in con.execute(f"SELECT symbol, ts_bara FROM gen_emisii WHERE cand_id = 'G1-STI' AND h = ? AND symbol IN ({q}) "
                                                  f"AND ts_bara > ? AND ts_bara <= ?", [HP, *simboluri, int(t0) - 6 * H, int(t1)])}


def _celula(k_act: dict, k_dir: dict, h_ora: int) -> str:
    """Celula unei lecții: sensul șocului sursei × ce făcuse ținta în bara declanșatorului × tranșa orei (UTC)."""
    mt, prag = float(k_act.get("miscare_tinta_pb", 0) or 0), float(k_act.get("prag_pb", 1) or 1)
    tm = "urcase" if mt > 0.25 * prag else ("coborâse" if mt < -0.25 * prag else "pe loc")
    ss = "sus" if int(k_dir.get("sens_sursa", 0) or 0) > 0 else "jos"
    return f"sursa {ss} · ținta {tm} · ore {(h_ora // 8) * 8:02d}–{(h_ora // 8) * 8 + 7:02d} UTC"


def _decide(con, pol_id: str, params: dict, emis: int, lectii: dict) -> int:
    o = _oportunitati(con, pol_id, REGULI["max_oportunitati_pas"])
    if o.empty:
        return 0
    a, b = params["a"], params["b"]
    st = _stiri_tinta(con, sorted(set(o["symbol"])), int(o["ts_bara"].min()), int(o["ts_bara"].max()))
    sp = G._spread(con, sorted(set(o["symbol"])), int(emis))
    cl = G._inchideri(con, sorted(set(o["symbol"])), sorted(set(o["ts_bara"])))
    rows = []
    expunere = {}
    for x in o.itertuples(index=False):
        ka, kd = json.loads(x.k_act or "{}"), json.loads(x.k_dir or "{}")
        stire = int((x.symbol, int(x.ts_bara)) in st)
        lm = a[0] + a[1] * float(G._logit(x.p_act)) + a[2] * float(G._logit(x.r1 if x.r1 is not None else x.p_act)) + a[3] * stire
        p_m = float(1 / (1 + np.exp(-lm)))
        cel = _celula(ka, kd, int((int(x.ts_bara) // H) % 24))
        aj = float(lectii.get(cel, 0.0))
        lu = b[0] + b[1] * float(G._logit(x.q_dir)) + b[2] * float(G._logit(x.flux_sus if x.flux_sus is not None else 0.5)) + aj
        p_u = float(1 / (1 + np.exp(-lu)))
        prag = float(ka.get("prag_pb") or 0) or 50.0
        cost = G.REGULI["cost_fix_pb"] + sp.get(x.symbol, G.REGULI["spread_implicit"]) * 1e4
        brut = p_m * (2 * p_u - 1) * prag
        av = abs(brut) - cost
        T = int(x.ts_bara) + H
        prov = G._prov(int(x.ts_bara), emis)
        # reluare: ceasul simulat al barei (decizia „la T”, marcată replay, nu e dovadă); prospectiv: ceasul real al emiterii,
        # iar intrarea e la prima cotație executabilă de după emitere (decizie sosită după schimbarea prețului)
        ceas = T if prov == "replay" else int(emis)
        t_in = ((ceas + H - 1) // H) * H if ceas > T else T
        veto = None
        if (x.symbol, int(x.ts_bara)) not in cl:
            veto = "cotația lipsește la bara declanșatorului: abținere pe această piață"
        elif t_in >= T + HP * H:
            veto = "decizia a sosit după orizont: nu mai există o cotație executabilă în fereastră"
        elif abs(float(ka.get("miscare_tinta_pb", 0) or 0)) >= prag:
            veto = "mișcarea țintei era deja consumată în bara declanșatorului"
        tinta, mar = "CASH", 0.0
        if av > 0 and veto is None:
            tinta = "LONG" if brut > 0 else "SHORT"
            mar = round(REGULI["capital_usd"] * REGULI["fractie_max"] * float(np.clip(av / prag * 4, 0.25, 1.0)), 2)
            e = expunere.get(T, 0.0)
            if e + mar > REGULI["capital_usd"] * REGULI["plafon_expunere"]:
                veto, tinta, mar = "CRO: expunerea simultană ar depăși plafonul de 3 × capitalul", "CASH", 0.0
            else:
                expunere[T] = e + mar
        stiut = {"activitate": round(float(x.p_act), 4), "R1": None if x.r1 is None else round(float(x.r1), 4), "directie": round(float(x.q_dir), 4),
                 "flux_sus": None if x.flux_sus is None else round(float(x.flux_sus), 4), "stire_noua": stire,
                 "executie": "afirmația firmei: vezi G1-EXE" if con.execute("SELECT 1 FROM gen_emisii WHERE cand_id='G1-EXE' AND cheie=? AND symbol=? AND h=?",
                                                                            (x.cheie, x.symbol, HP)).fetchone() else "fără afirmație afișată",
                 "celula": cel, "ajustare_lectie": aj, "miscare_tinta_pb": ka.get("miscare_tinta_pb"), "brut_pb": round(brut, 1)}
        rows.append((pol_id, x.cheie, x.symbol, HP, int(x.ts_bara), int(emis), prov, p_m, p_u, prag, cost, av, tinta, mar, veto,
                     json.dumps(stiut, ensure_ascii=False), t_in, 0))
    con.executemany("INSERT OR IGNORE INTO pol_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


# ------------------------------------------------------------------------------------------------ maturizarea deciziilor
def _maturizeaza(con, acum: int) -> int:
    d = pd.read_sql("SELECT p.pol_id, p.cheie, p.symbol, p.h, p.ts_bara, p.tinta, p.marime, p.ts_intrare, p.estimare, r.clasa FROM pol_decizii p "
                    "JOIN uf_rezultate r ON r.event_id = p.cheie AND r.tinta = p.symbol AND r.h = p.h "
                    "WHERE NOT EXISTS (SELECT 1 FROM pol_rezultate x WHERE x.pol_id = p.pol_id AND x.cheie = p.cheie AND x.symbol = p.symbol AND x.h = p.h) "
                    "LIMIT 30000", con)
    if d.empty:
        return 0
    simb = sorted(set(d["symbol"]))
    mom = set((d["ts_bara"] + H + d["h"] * H).astype(int)) | set(d["ts_intrare"].astype(int))
    q, qt = ",".join("?" * len(simb)), ",".join("?" * len(mom))
    px = {(s, int(t)): (o, c) for s, t, o, c in con.execute(f"SELECT symbol, ts, o, c FROM candles WHERE symbol IN ({q}) AND ts + ? IN ({qt})",
                                                           [*simb, H, *[int(x) for x in mom]])}
    px_o = {(s, int(t)): o for s, t, o, c in con.execute(f"SELECT symbol, ts, o, c FROM candles WHERE symbol IN ({q}) AND ts IN ({qt})", [*simb, *[int(x) for x in mom]])}
    sp = G._spread(con, simb, int(acum))
    rows = []
    for x in d.itertuples(index=False):
        T = int(x.ts_bara) + H
        fin = T + int(x.h) * H
        y_m = None if x.clasa in (3, 9) else int(x.clasa in (1, 2))
        y_s = int(x.clasa == 1) if x.clasa in (1, 2) else None
        net = usd = cost_u = fu = None
        est = int(x.estimare)
        if x.tinta in ("LONG", "SHORT") and x.clasa != 9:
            s = 1 if x.tinta == "LONG" else -1
            p_in = px_o.get((x.symbol, int(x.ts_intrare)))
            if p_in is None:                                      # cotația de intrare lipsește: estimare din închiderea barei T
                p_in, est = (px.get((x.symbol, T)) or (None, None))[1], 1
            p_out = (px.get((x.symbol, fin)) or (None, None))[1]
            if p_in and p_out:
                cost = G.REGULI["cost_fix_pb"] + sp.get(x.symbol, G.REGULI["spread_implicit"]) * 1e4
                fu = G._funding(con, x.symbol, int(x.ts_intrare), fin) * 1e4
                net = s * (p_out / p_in - 1) * 1e4 - cost - s * fu
                usd = net * 1e-4 * float(x.marime)
                cost_u = cost * 1e-4 * float(x.marime)
        rows.append((x.pol_id, x.cheie, x.symbol, int(x.h), fin, y_m, y_s, net, usd, cost_u, fu, est, int(acum)))
    con.executemany("INSERT OR IGNORE INTO pol_rezultate VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return len(rows)


# ------------------------------------------------------------------------------------------------ învățarea (candidatul și lecțiile)
def _date_mature(con, pol_id: str, pana_la: int) -> pd.DataFrame:
    """Deciziile campionului cu rezultat matur ÎN TIMPUL PIEȚEI înainte de `pana_la` (ts + (h + 1) h ≤ pana_la)."""
    return pd.read_sql("SELECT d.cheie, d.symbol, d.ts_bara, d.provenienta, d.p_miscare, d.p_sus, d.stiut, r.y_miscare, r.y_sus, r.net_pb, r.net_usd "
                       "FROM pol_decizii d JOIN pol_rezultate r USING (pol_id, cheie, symbol, h) WHERE d.pol_id = ? AND d.ts_bara + ? <= ?",
                       con, params=(pol_id, (HP + 1) * H, int(pana_la)))


def _lectii(D: pd.DataFrame, t: int) -> list:
    """Lecții de tipul „în condițiile X am estimat prea des o creștere”: celula, populația, zilele distincte, sursele comune,
    calibrarea înainte / după (ajustarea învățată pe primele 70% din timp, verificată pe ultimele 30%), exemplele contrare."""
    R = REGULI["lectie"]
    M = D[D["y_sus"].notna()].copy()
    if M.empty:
        return []
    k = M["stiut"].map(lambda s: json.loads(s or "{}"))
    M["celula"] = k.map(lambda z: z.get("celula"))
    M["zi"] = M["ts_bara"] // ZI
    M["sursa"] = M["cheie"].str.split(":").str[1]
    out = []
    for cel, g in M.groupby("celula"):
        if not cel or len(g) < R["min_n"] or g["zi"].nunique() < R["min_zile"]:
            continue
        p, y = g["p_sus"].to_numpy(float), g["y_sus"].to_numpy(float)
        dif = float(y.mean() - p.mean())
        z = dif / max(np.sqrt(p.mean() * (1 - p.mean()) / len(g)), 1e-9)
        if abs(dif) < R["min_abatere"] or abs(z) < R["min_z"]:
            continue
        g = g.sort_values("ts_bara")
        cut = int(len(g) * 0.7)
        a, b = g.iloc[:cut], g.iloc[cut:]
        if len(b) < 10:
            continue
        aj = float(np.clip(np.mean(G._logit(a["y_sus"].clip(0.02, 0.98).mean())) - np.mean(G._logit(a["p_sus"].mean())), *REGULI["limite"]["lectie"]))
        pb = b["p_sus"].to_numpy(float)
        pd_ = 1 / (1 + np.exp(-(G._logit(pb) + aj)))
        yb = b["y_sus"].to_numpy(float)
        inainte, dupa = float(np.mean((pb - yb) ** 2)), float(np.mean((pd_ - yb) ** 2))
        if dupa >= inainte:
            continue                                            # ajustarea nu îmbunătățește în afara eșantionului: nu e lecție
        prea = "o creștere" if dif < 0 else "o scădere"
        contra = g[(g["y_sus"] == (1 if dif < 0 else 0))].sort_values("p_sus", ascending=dif > 0).head(5)
        surse = g["sursa"].value_counts()
        txt = (f"În condițiile „{cel}” am estimat prea des {prea}: probabilitatea medie de creștere a fost {p.mean():.0%}, iar datele "
               f"mature arată {y.mean():.0%} pe {len(g)} cazuri din {g['zi'].nunique()} zile distincte (z = {z:.1f}). Datele justifică o "
               f"probabilitate {'mai mică' if dif < 0 else 'mai mare'}; pe ultimele {len(b)} cazuri, ținute deoparte, Brier scade de la "
               f"{inainte:.4f} la {dupa:.4f}. Sursele cele mai frecvente: {', '.join(f'{s} ({n})' for s, n in surse.head(3).items())}.")
        out.append({"lectie_id": "L-" + hashlib.sha256(f"{cel}|{t // ZI}".encode()).hexdigest()[:10], "creat_la": int(t), "conditie": cel,
                    "populatie": int(len(g)), "zile": int(g["zi"].nunique()), "surse_comune": json.dumps(surse.head(5).to_dict(), ensure_ascii=False),
                    "p_medie": float(p.mean()), "observat": float(y.mean()), "brier_inainte": inainte, "brier_dupa": dupa, "ajustare": aj,
                    "exemple_contrare": json.dumps([{"cheie": r.cheie, "tinta": r.symbol, "p_sus": round(float(r.p_sus), 3), "a_urcat": int(r.y_sus)}
                                                    for r in contra.itertuples(index=False)], ensure_ascii=False), "text": txt})
    return out


def _antreneaza_candidat(con, campion: str, t: int) -> str | None:
    """La termenul zilnic, cu ≥ min_noi rezultate mature noi față de ultima versiune: un candidat numai din trecutul disponibil."""
    t_ant = (int(t) // ZI) * ZI
    if con.execute("SELECT 1 FROM pol_versiuni WHERE antrenat_pana = ?", (t_ant,)).fetchone():
        return None
    D = _date_mature(con, campion, t_ant)
    prec = con.execute("SELECT MAX(n_date) FROM pol_versiuni WHERE antrenat_pana IS NOT NULL").fetchone()[0] or 0
    if len(D) - prec < REGULI["min_noi"]:
        _puls(con, "amanare_reantrenare", {"la": t_ant, "motiv": f"{len(D) - prec} rezultate mature noi < {REGULI['min_noi']} cerute", "mature": len(D)}, t)
        return None
    k = D["stiut"].map(lambda s: json.loads(s or "{}"))
    L = REGULI["limite"]
    Dm = D[D["y_miscare"].notna()]
    km = k[D["y_miscare"].notna()]
    Xa = np.column_stack([G._logit(km.map(lambda z: z.get("activitate", 0.5))), G._logit(km.map(lambda z: z.get("R1") or z.get("activitate", 0.5))),
                          km.map(lambda z: z.get("stire_noua", 0)).to_numpy(float)])
    wa = G._fit(Xa, Dm["y_miscare"].to_numpy(float)) if len(Dm) >= 200 and 0 < Dm["y_miscare"].mean() < 1 else np.array(POL0["a"])
    Ds = D[D["y_sus"].notna()]
    ks = k[D["y_sus"].notna()]
    Xb = np.column_stack([G._logit(ks.map(lambda z: z.get("directie", 0.5))), G._logit(ks.map(lambda z: z.get("flux_sus") or 0.5))])
    wb = G._fit(Xb, Ds["y_sus"].to_numpy(float)) if len(Ds) >= 200 and 0 < Ds["y_sus"].mean() < 1 else np.array(POL0["b"])
    clip = lambda v, lim: float(np.clip(v, *lim))
    a = [clip(wa[0], L["a0"]), clip(wa[1], L["a1"]), clip(wa[2], L["a2"]), clip(wa[3], L["a3"])]
    b = [clip(wb[0], L["b0"]), clip(wb[1], L["b1"]), clip(wb[2], L["b2"])]
    les = _lectii(D, t)
    for x in les:
        con.execute("INSERT OR IGNORE INTO pol_lectii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (x["lectie_id"], x["creat_la"], x["conditie"], x["populatie"], x["zile"], x["surse_comune"], x["p_medie"], x["observat"],
                     x["brier_inainte"], x["brier_dupa"], x["ajustare"], x["exemple_contrare"], x["text"], None))
    params = {"a": a, "b": b, "lectii": [{"conditie": x["conditie"], "ajustare": x["ajustare"], "lectie_id": x["lectie_id"]} for x in les]}
    pid = f"pol-{t_ant // ZI}"
    amp = hashlib.sha256(f"{len(D)}|{int(D['ts_bara'].max())}|{int(D['y_miscare'].fillna(0).sum())}".encode()).hexdigest()[:12]
    con.execute("UPDATE pol_versiuni SET rol = 'retras', retras_la = ?, motiv_retragere = 'înlocuit de un candidat mai nou' WHERE rol = 'candidat'", (int(t),))
    con.execute("INSERT OR IGNORE INTO pol_versiuni VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (pid, "candidat", campion, int(t), t_ant, int(len(D)), amp, _cod(), _amprenta(params), json.dumps(params),
                 f"reantrenare zilnică pe {len(D)} decizii mature ale campionului (fără viitor); {len(les)} lecții aplicate", None, None, None))
    for x in les:
        con.execute("UPDATE pol_lectii SET pol_id = ? WHERE lectie_id = ?", (pid, x["lectie_id"]))
    return pid


# ------------------------------------------------------------------------------------------------ comparația pereche și promovarea
def comparatie(con, campion: str, candidat: str, prov: str | None = "shadow_prospectiv") -> dict:
    """Același set de oportunități, același capital și aceleași limite: net absolut și diferența pe zi, scăderea maximă,
    costurile, expunerea, calibrarea, acoperirea, dezacordurile; pierderile evitate și câștigurile ratate de abținere."""
    cond = "AND a.provenienta = ?" if prov else ""
    par = [campion, candidat] + ([prov] if prov else [])
    d = pd.read_sql("SELECT a.cheie, a.symbol, a.ts_bara, a.tinta AS t_a, b.tinta AS t_b, a.marime AS m_a, b.marime AS m_b, a.p_miscare AS pm_a, "
                    "b.p_miscare AS pm_b, a.p_sus AS pu_a, b.p_sus AS pu_b, ra.net_usd AS u_a, rb.net_usd AS u_b, ra.cost_usd AS c_a, rb.cost_usd AS c_b, "
                    "ra.y_miscare AS ym, ra.y_sus AS ys, ra.net_pb AS n_a, rb.net_pb AS n_b, ra.estimare AS e_a, rb.estimare AS e_b "
                    "FROM pol_decizii a JOIN pol_decizii b ON b.cheie = a.cheie AND b.symbol = a.symbol AND b.h = a.h "
                    "LEFT JOIN pol_rezultate ra ON ra.pol_id = a.pol_id AND ra.cheie = a.cheie AND ra.symbol = a.symbol AND ra.h = a.h "
                    "LEFT JOIN pol_rezultate rb ON rb.pol_id = b.pol_id AND rb.cheie = b.cheie AND rb.symbol = b.symbol AND rb.h = b.h "
                    f"WHERE a.pol_id = ? AND b.pol_id = ? {cond}", con, params=par)
    out = {"campion": campion, "candidat": candidat, "provenienta": prov or "toate", "oportunitati": int(len(d))}
    if d.empty:
        out["verdict"] = "fără oportunități comune încă"
        return out
    dez = d[(d["t_a"] != d["t_b"]) | ((d["t_a"] != "CASH") & (d["m_a"].round(0) != d["m_b"].round(0)))]
    out["dezacorduri"] = int(len(dez))
    out["exemple_dezacord"] = [{"cheie": r.cheie, "tinta_piata": r.symbol, "campion": f"{r.t_a} {r.m_a:.0f} USD", "candidat": f"{r.t_b} {r.m_b:.0f} USD",
                                "net_campion_usd": None if pd.isna(r.u_a) else round(float(r.u_a), 2),
                                "net_candidat_usd": None if pd.isna(r.u_b) else round(float(r.u_b), 2)} for r in dez.head(8).itertuples(index=False)]
    m = d[d["ym"].notna() | d["u_a"].notna() | d["u_b"].notna()].copy()
    m["zi"] = m["ts_bara"] // ZI
    m["u_a"], m["u_b"] = m["u_a"].fillna(0.0), m["u_b"].fillna(0.0)
    zi = m.groupby("zi")[["u_a", "u_b"]].sum()
    for k, c in (("campion", "u_a"), ("candidat", "u_b")):
        cum = zi[c].cumsum()
        out[k] = {"net_usd": round(float(zi[c].sum()), 2), "net_pe_zi_usd": round(float(zi[c].mean()), 2) if len(zi) else None,
                  "scadere_max_usd": round(float((cum - cum.cummax()).min()), 2) if len(cum) else 0.0,
                  "cost_usd": round(float(m["c_a" if c == "u_a" else "c_b"].fillna(0).sum()), 2),
                  "expunere_usd": round(float(m.loc[m["t_a" if c == "u_a" else "t_b"] != "CASH", "m_a" if c == "u_a" else "m_b"].sum()), 2),
                  "acoperire": round(float((m["t_a" if c == "u_a" else "t_b"] != "CASH").mean()), 4),
                  "estimari": int(m["e_a" if c == "u_a" else "e_b"].fillna(0).sum())}
    mv = m[m["ym"].notna()]
    if len(mv):
        out["campion"]["brier_miscare"] = round(float(np.mean((mv["pm_a"] - mv["ym"]) ** 2)), 4)
        out["candidat"]["brier_miscare"] = round(float(np.mean((mv["pm_b"] - mv["ym"]) ** 2)), 4)
    su = m[m["ys"].notna()]
    if len(su):
        out["campion"]["brier_sus"] = round(float(np.mean((su["pu_a"] - su["ys"]) ** 2)), 4)
        out["candidat"]["brier_sus"] = round(float(np.mean((su["pu_b"] - su["ys"]) ** 2)), 4)
    # abținerea candidatului acolo unde campionul a intrat: pierderi evitate / câștiguri ratate
    ab = m[(m["t_b"] == "CASH") & (m["t_a"] != "CASH")]
    out["abtineri_candidat"] = {"n": int(len(ab)), "pierderi_evitate_usd": round(float(-ab.loc[ab["u_a"] < 0, "u_a"].sum()), 2),
                                "castiguri_ratate_usd": round(float(ab.loc[ab["u_a"] > 0, "u_a"].sum()), 2)}
    dif = (zi["u_b"] - zi["u_a"]).to_numpy(float)
    out["diferenta_pe_zi"] = {"zile": int(len(dif)), "medie_usd": round(float(dif.mean()), 2) if len(dif) else None}
    if len(dif) >= 2:
        from ..validare_urmeaza import _boot_zile
        bs = _boot_zile(np.arange(len(dif)), dif, seed=20261211, reps=2000)
        out["diferenta_pe_zi"].update({"interval_95": [bs["jos"], bs["sus"]], "p": bs["p"]})
    if out["dezacorduri"] == 0:
        out["verdict"] = "zero diferențe observate: o versiune nouă de model, singură, nu dovedește o decizie mai bună"
    return out


def _promovare(con, campion: str, candidat: str, t: int) -> dict:
    """Numai politica SIMULATĂ se poate promova automat. Criteriile (aprobate în U1 / examenul existent): ≥ 14 zile prospective,
    diferența zilnică pereche > 0, p bootstrap pe zile ≤ 0,05 după Holm pe candidații încercați, Brier nu mai slab."""
    c = comparatie(con, campion, candidat)
    dpz = c.get("diferenta_pe_zi", {})
    n_inc = con.execute("SELECT COUNT(*) FROM pol_versiuni WHERE parinte = ?", (campion,)).fetchone()[0] or 1
    p = dpz.get("p")
    p_holm = min(1.0, p * n_inc) if p is not None else None
    R = REGULI["promovare"]
    v = {"comparatie": c, "p_holm": p_holm, "incercari": int(n_inc)}
    if dpz.get("zile", 0) < R["min_zile"]:
        v["verdict"] = f"în evaluare: {dpz.get('zile', 0)} zile prospective din {R['min_zile']}"
        v["urmatorul_termen"] = int(t) + (R["min_zile"] - dpz.get("zile", 0)) * ZI
        return v
    bun = (dpz.get("medie_usd") or 0) > 0 and p_holm is not None and p_holm <= R["alfa"] and \
        c["candidat"].get("brier_miscare", 1) <= c["campion"].get("brier_miscare", 1)
    if bun:
        con.execute("UPDATE pol_versiuni SET rol = 'campion_anterior', retras_la = ?, motiv_retragere = ? WHERE pol_id = ?",
                    (int(t), f"înlocuit de {candidat}", campion))
        con.execute("UPDATE pol_versiuni SET rol = 'campion', promovat_la = ? WHERE pol_id = ?", (int(t), candidat))
        v["verdict"] = f"PROMOVAT (simulare): {candidat} devine campion"
    else:
        v["verdict"] = "neconcludent: candidatul rămâne în evaluare"
        v["urmatorul_termen"] = int(t) + ZI
    return v


def _regresie(con, t: int) -> dict | None:
    """După o promovare: dacă noul campion pierde semnificativ față de campionul anterior pe zilele de după, se revine."""
    r = con.execute("SELECT pol_id, parinte, promovat_la FROM pol_versiuni WHERE rol = 'campion' AND parinte IS NOT NULL").fetchone()
    if not r:
        return None
    ant = con.execute("SELECT pol_id FROM pol_versiuni WHERE pol_id = ? AND rol = 'campion_anterior'", (r[1],)).fetchone()
    if not ant:
        return None
    c = comparatie(con, ant[0], r[0])
    d = c.get("diferenta_pe_zi", {})
    if d.get("zile", 0) >= REGULI["regresie"]["min_zile"] and (d.get("medie_usd") or 0) < 0 and d.get("p") is not None and 1 - d["p"] <= REGULI["regresie"]["alfa"]:
        con.execute("UPDATE pol_versiuni SET rol = 'retras', retras_la = ?, motiv_retragere = ? WHERE pol_id = ?",
                    (int(t), f"regresie față de {ant[0]}: {d['medie_usd']} USD/zi pe {d['zile']} zile", r[0]))
        con.execute("UPDATE pol_versiuni SET rol = 'campion', promovat_la = ? WHERE pol_id = ?", (int(t), ant[0]))
        return {"revenire": ant[0], "motiv": f"regresie: {d['medie_usd']} USD/zi pe {d['zile']} zile"}
    return None


# ------------------------------------------------------------------------------------------------ incidentele (mentenanța)
def _incident(con, cheie, tip, descriere, t, piata=None, numai_dezvoltare=0):
    r = con.execute("SELECT stare FROM pol_incidente WHERE inc_id = ?", (cheie,)).fetchone()
    if r is None or r[0] == "inchis":
        con.execute("INSERT OR REPLACE INTO pol_incidente VALUES (?,?,?,?,?,?,?,?,?,?)", (cheie, int(t), tip, descriere, piata, numai_dezvoltare, "deschis", None, None, int(t)))
    else:
        con.execute("UPDATE pol_incidente SET ultima_vedere = ?, descriere = ? WHERE inc_id = ?", (int(t), descriere, cheie))


def _inchide(con, cheie, t, rezolvare):
    con.execute("UPDATE pol_incidente SET stare = 'inchis', inchis_la = ?, rezolvare = ? WHERE inc_id = ? AND stare = 'deschis'", (int(t), rezolvare, cheie))


def _verifica_incidente(con, t: int) -> None:
    for cheie, nume in (("eroare_generatia", "prima generație"), ("eroare_urmeaza", "„Cine urmează?”"), ("eroare_registru_erori", "registrul greșelilor"),
                        ("eroare_invatare", "învățarea")):
        r = con.execute("SELECT valoare, scris_la FROM acad_puls WHERE cheie = ?", (cheie,)).fetchone() if G._tabel(con, "acad_puls") else None
        if r and int(t) - int(r[1]) < 2 * H:
            _incident(con, "cod:" + cheie, "cod", f"{nume}: {r[0][:300]}", t, numai_dezvoltare=1)
        else:
            _inchide(con, "cod:" + cheie, t, "nicio eroare în ultimele 2 ore")
    u = con.execute("SELECT MAX(ts) FROM uf_evenimente").fetchone()[0] if G._tabel(con, "uf_evenimente") else None
    c = con.execute("SELECT MAX(ts) FROM candles").fetchone()[0] if G._tabel(con, "candles") else None
    if u and c and int(c) - int(u) > 6 * H:
        _incident(con, "date:urmeaza_in_urma", "date", f"„Cine urmează?” e cu {(int(c) - int(u)) / H:.0f} h în urma lumânărilor: emiterile sunt reluare, "
                  "nu prospective, până recuperează", t)
    else:
        _inchide(con, "date:urmeaza_in_urma", t, "„Cine urmează?” a ajuns din urmă lumânările")
    if G._tabel(con, "surse_stiri"):
        for k, s, err, ur in con.execute("SELECT cheie, sursa, eroare, ultima_reusita FROM surse_stiri"):
            if ur is None or int(t) - int(ur) > 6 * H:
                _incident(con, "sursa:" + str(k), "sursa_stiri", f"{s}: nicio citire reușită de {('niciodată' if ur is None else f'{(int(t) - int(ur)) / H:.0f} h')}"
                          + (f" ({str(err)[:120]})" if err else ""), t)
            else:
                _inchide(con, "sursa:" + str(k), t, "citire reușită")
    ok, motiv = G._qwen_valid(con)
    if not ok:
        _incident(con, "model:qwen", "model", f"Qwen nevalidat: {motiv}. Specialistul de știri folosește reperul pe reguli (stiri_stare); "
                  "aportul Qwen = zero, înregistrat explicit", t, numai_dezvoltare=1)
    else:
        _inchide(con, "model:qwen", t, motiv)


# ------------------------------------------------------------------------------------------------ verificatorul (proces separat)
def _lucru() -> Path:
    return Path(os.environ.get("AITRADING_LUCRU") or Path(__file__).resolve().parents[3] / "AITrading_lucru")


def _baza_aplicatiei(con) -> bool:
    """Adevărat numai pentru baza reală a aplicației (date\\memorie.db). Testele rulează pe baze temporare: ele nu au voie să
    pună lucrări în coada reală (11.12: testele suitei au programat trei verificări reale cu ceasul lor sintetic)."""
    try:
        from .. import config
        f = Path(con.execute("PRAGMA database_list").fetchone()[2]).resolve()
        return f.name == "memorie.db" and f.parent == Path(config.DATA_DIR).resolve()
    except Exception:                                            # noqa: BLE001
        return False


def _programeaza_verificare(t: int, con=None) -> str | None:
    """La 4 ore: o lucrare pentru executant (proces separat, numai citire) care verifică autonomia din registre."""
    if con is not None and not os.environ.get("AITRADING_LUCRU") and not _baza_aplicatiei(con):
        return None
    rad = _lucru()
    script = rad / "modele" / "verificator_autonomie.py"
    if not script.exists():
        return None
    bloc = int(t) // (REGULI["verificare_ore"] * H)
    jid = f"verif_{bloc}"
    coada = rad / "lucrari" / "coada"
    if any((rad / "lucrari" / d / f"{jid}.json").exists() for d in ("coada", "in_lucru", "gata", "respinse")):
        return None
    coada.mkdir(parents=True, exist_ok=True)
    (coada / f"{jid}.json").write_text(json.dumps({"id": jid, "script": "verificator_autonomie.py", "python": "kronos", "timeout_min": 30,
                                                   "resursa": "verificare", "descriere": "verificarea autonomiei (mandatul 10 §4), proces separat"},
                                                  ensure_ascii=False), encoding="utf-8")
    return jid


# ------------------------------------------------------------------------------------------------ raportul zilnic
def _raport_zilnic(con, t: int) -> dict | None:
    zi = int(t) // ZI
    r = _citeste_puls(con, "raport_zilnic")
    if r and r.get("zi") == zi:
        return None
    t0 = (zi - 1) * ZI
    soft = []
    try:
        from .. import config
        sv = json.loads((Path(config.DATA_DIR) / "supraveghetor.json").read_text(encoding="utf-8"))
        soft = [{"ts": int(e["ts"]) * 1000, "eveniment": e["msg"][:300]} for e in sv.get("evenimente", []) if int(e["ts"]) * 1000 >= t0 - ZI]
    except Exception:                                            # noqa: BLE001
        soft = []
    pol = [dict(zip(("pol_id", "rol", "creat_la", "motiv", "promovat_la", "retras_la", "motiv_retragere"), x)) for x in con.execute(
        "SELECT pol_id, rol, creat_la, motiv, promovat_la, retras_la, motiv_retragere FROM pol_versiuni WHERE creat_la >= ? OR promovat_la >= ? OR retras_la >= ?",
        (t0, t0, t0))]
    les = [{"lectie_id": a, "text": b} for a, b in con.execute("SELECT lectie_id, text FROM pol_lectii WHERE creat_la >= ?", (t0,))]
    inc = [dict(zip(("inc_id", "tip", "descriere", "stare", "deschis_la", "numai_dezvoltare"), x)) for x in con.execute(
        "SELECT inc_id, tip, descriere, stare, deschis_la, numai_dezvoltare FROM pol_incidente WHERE stare = 'deschis' OR inchis_la >= ?", (t0,))]
    respinse = [s for s in soft if "respins" in s["eveniment"].lower()]
    rap = {"zi": zi, "scris_la": int(t), "software_mentenanta": soft, "esecuri_software": respinse, "politica_invatare": pol, "lectii": les,
           "incidente": inc, "nota": "software = ce a schimbat mentenanța (supraveghetorul); politica = ce a schimbat învățarea (date, fără cod nou)"}
    _puls(con, "raport_zilnic", rap, t)
    try:
        fdb = Path(con.execute("PRAGMA database_list").fetchone()[2])     # rapoarte/ lângă dosarul bazei (D:\AITrading\rapoarte)
        d = (fdb.parent.parent if fdb.parent.name == "date" else fdb.parent) / "rapoarte"
        d.mkdir(exist_ok=True)
        z = time.strftime("%Y-%m-%d", time.gmtime(zi * 86400))
        L = [f"# Raport zilnic Electric Wall TAI — {z} (generat automat)", "", "## Software (mentenanță)"]
        L += [f"- {time.strftime('%H:%M', time.gmtime(s['ts'] / 1000))} UTC — {s['eveniment']}" for s in soft] or ["- nicio schimbare"]
        L += ["", "## Politica firmei (învățare)"] + ([f"- {p['pol_id']} ({p['rol']}): {p['motiv'] or ''} {p['motiv_retragere'] or ''}" for p in pol] or ["- nicio schimbare"])
        L += ["", "## Lecții"] + ([f"- {x['text']}" for x in les] or ["- nicio lecție nouă (date mature insuficiente sau nicio abatere semnificativă)"])
        L += ["", "## Eșecuri și incidente"] + ([f"- [{i['stare']}] {i['tip']}: {i['descriere']}" + (" — **numai sesiunea de dezvoltare îl poate repara**" if i["numai_dezvoltare"] else "")
                                                for i in inc] + [f"- respins: {s['eveniment']}" for s in respinse] or ["- niciunul"])
        (d / f"raport_{z}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    except Exception:                                            # noqa: BLE001
        pass
    return rap


# ------------------------------------------------------------------------------------------------ pasul
def pas(con, acum: int, emis: int) -> dict:
    t0 = time.time()
    con.executescript(SCHEMA)
    camp = asigura_campion(con, emis)
    con.commit()
    if not _citeste_puls(con, "reper_observatie"):
        _puls(con, "reper_observatie", {"pornit_la": int(emis), "cod": _cod(), "politica": camp, "minim_ore": 24,
                                        "conditie_incheiere": "≥ 24 h ȘI cel puțin o reantrenare efectivă ȘI o decizie ulterioară evaluabilă"}, emis)
    n = {}
    for pid, rol, params in politici_active(con):
        P = json.loads(params)
        lec = {x["conditie"]: x["ajustare"] for x in P.get("lectii", [])}
        n[pid] = _decide(con, pid, P, emis, lec)
    con.commit()
    mat = _maturizeaza(con, acum)
    con.commit()
    # reantrenarea numai după ce campionul a prins restanța (altfel candidatul ar învăța dintr-un istoric incomplet)
    restanta_gen = con.execute("SELECT COUNT(*) FROM uf_evenimente e WHERE NOT EXISTS (SELECT 1 FROM gen_emisii g WHERE g.cand_id = 'G1-ACT' "
                               "AND g.cheie = e.event_id)").fetchone()[0] if G._tabel(con, "gen_emisii") else 1
    cand = _antreneaza_candidat(con, camp, emis) if (n.get(camp, 0) < REGULI["max_oportunitati_pas"] and restanta_gen == 0) else None
    if restanta_gen:
        _puls(con, "amanare_reantrenare", {"motiv": f"generația mai are {restanta_gen} evenimente de recuperat; candidatul se antrenează după",
                                           "la": int(emis)}, emis)
    if cand:
        con.commit()
    out = {"versiune": VERSIUNE, "ultimul_pas": int(emis), "campion": camp, "decizii_noi": n, "maturizate": mat, "candidat_nou": cand}
    cnd = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'candidat'").fetchone()
    zi = int(emis) // ZI
    ev = _citeste_puls(con, "evaluare_pereche")
    if cnd and (ev is None or ev.get("zi") != zi or ev.get("candidat") != cnd[0]):
        pv = _promovare(con, camp, cnd[0], emis)
        pv.update({"zi": zi, "candidat": cnd[0]})
        _puls(con, "evaluare_pereche", pv, emis)
        out["promovare"] = pv.get("verdict")
    rg = _regresie(con, emis)
    if rg:
        _puls(con, "ultima_revenire", rg, emis)
    _verifica_incidente(con, emis)
    out["verificare_programata"] = _programeaza_verificare(emis, con)
    _raport_zilnic(con, emis)
    out["durata_ms"] = int((time.time() - t0) * 1000)
    _puls(con, "puls", out, emis)
    con.commit()
    return out


# ------------------------------------------------------------------------------------------------ citirea pentru pagină
def _ultim(con, sql, params=()):
    r = con.execute(sql, params).fetchone()
    return r


def sumar_con(con) -> dict:
    if not G._tabel(con, "pol_versiuni"):
        return {"pornit": False}
    camp = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'campion'").fetchone()
    cand = con.execute("SELECT pol_id FROM pol_versiuni WHERE rol = 'candidat'").fetchone()
    vers = pd.read_sql("SELECT pol_id, rol, parinte, creat_la, antrenat_pana, n_date, cod, amprenta, motiv, promovat_la, retras_la, motiv_retragere "
                       "FROM pol_versiuni ORDER BY creat_la DESC LIMIT 12", con).to_dict("records")
    stire = None
    if G._tabel(con, "news"):
        r = con.execute("SELECT id, title, source, COALESCE(received_ts, avail_ts, ts) FROM news ORDER BY COALESCE(received_ts, avail_ts, ts) DESC LIMIT 1").fetchone()
        stire = dict(zip(("id", "titlu", "sursa", "receptie"), r)) if r else None
    dec = _ultim(con, "SELECT pol_id, cheie, symbol, tinta, marime, p_miscare, p_sus, avantaj_pb, veto, emis_la, provenienta FROM pol_decizii "
                      "WHERE tinta <> 'CASH' ORDER BY emis_la DESC, ts_bara DESC LIMIT 1")
    dec = dict(zip(("pol_id", "cheie", "symbol", "tinta", "marime", "p_miscare", "p_sus", "avantaj_pb", "veto", "emis_la", "provenienta"), dec)) if dec else None
    les = _ultim(con, "SELECT lectie_id, creat_la, text, populatie, zile, brier_inainte, brier_dupa, pol_id FROM pol_lectii ORDER BY creat_la DESC LIMIT 1")
    les = dict(zip(("lectie_id", "creat_la", "text", "populatie", "zile", "brier_inainte", "brier_dupa", "pol_id"), les)) if les else None
    schimb = None
    if cand and camp:
        r = con.execute("SELECT a.cheie, a.symbol, a.tinta, a.marime, b.tinta, b.marime, b.stiut, b.emis_la FROM pol_decizii a JOIN pol_decizii b ON "
                        "b.cheie = a.cheie AND b.symbol = a.symbol AND b.h = a.h WHERE a.pol_id = ? AND b.pol_id = ? AND a.tinta <> b.tinta "
                        "AND json_extract(b.stiut, '$.ajustare_lectie') <> 0 ORDER BY b.emis_la DESC LIMIT 1", (camp[0], cand[0])).fetchone()
        if r:
            schimb = {"cheie": r[0], "symbol": r[1], "campion": f"{r[2]} {r[3]:.0f} USD", "candidat": f"{r[4]} {r[5]:.0f} USD",
                      "lectie": json.loads(r[6]).get("celula"), "emis_la": r[7]}
    ev = _citeste_puls(con, "evaluare_pereche")
    inc = pd.read_sql("SELECT inc_id, deschis_la, tip, descriere, numai_dezvoltare, stare, ultima_vedere FROM pol_incidente WHERE stare = 'deschis' "
                      "ORDER BY deschis_la DESC", con).to_dict("records")
    verif = None
    try:
        p = _lucru() / "verificare" / "ultima.json"
        if p.exists():
            verif = json.loads(p.read_text(encoding="utf-8"))
    except Exception:                                            # noqa: BLE001
        verif = None
    puls = _citeste_puls(con, "puls") or {}
    ruleaza = bool(puls) and (time.time() * 1000 - int(puls.get("ultimul_pas", 0))) < 30 * 60_000
    a_invatat = con.execute("SELECT COUNT(*) FROM pol_versiuni WHERE antrenat_pana IS NOT NULL").fetchone()[0] > 0
    a_schimbat = bool(ev and (ev.get("comparatie") or {}).get("dezacorduri", 0) > 0)
    avantaj = bool(ev and str(ev.get("verdict", "")).startswith("PROMOVAT"))
    return {"pornit": True, "versiune": VERSIUNE, "campion": camp[0] if camp else None, "candidat": cand[0] if cand else None,
            "stari": {"ruleaza": ruleaza, "a_invatat": a_invatat, "a_schimbat_decizii": a_schimbat, "avantaj_confirmat": avantaj},
            "ultima_stire": stire, "ultima_decizie": dec, "ultima_lectie": les, "ultima_decizie_schimbata_de_lectie": schimb,
            "evaluare_pereche": ev, "versiuni": vers, "incidente": inc, "verificare": verif, "reper_observatie": _citeste_puls(con, "reper_observatie"),
            "amanare_reantrenare": _citeste_puls(con, "amanare_reantrenare"), "raport_zilnic": _citeste_puls(con, "raport_zilnic"), "puls": puls,
            "bani_reali": "nicio permisiune: totul în umbră"}


def sumar_db(db) -> dict:
    con = G._ro(db)
    try:
        return sumar_con(con)
    finally:
        con.close()


def inregistrari_db(db, tip: str, cheie: str = "") -> dict:
    """Înregistrările sursă pentru fiecare element din pagină (numai citire)."""
    con = G._ro(db)
    try:
        if tip == "decizie":
            d = pd.read_sql("SELECT d.*, r.net_pb, r.net_usd, r.y_miscare, r.y_sus, r.estimare AS estimare_rezultat FROM pol_decizii d LEFT JOIN pol_rezultate r "
                            "USING (pol_id, cheie, symbol, h) WHERE d.cheie = ? ORDER BY d.pol_id, d.symbol", con, params=(cheie,))
            return {"decizii": json.loads(d.to_json(orient="records", force_ascii=False)), "specialisti": G.eveniment(con, cheie)}
        if tip == "lectie":
            d = pd.read_sql("SELECT * FROM pol_lectii WHERE lectie_id = ?", con, params=(cheie,))
            return {"lectie": json.loads(d.to_json(orient="records", force_ascii=False))}
        if tip == "versiune":
            d = pd.read_sql("SELECT * FROM pol_versiuni WHERE pol_id = ?", con, params=(cheie,))
            return {"versiune": json.loads(d.to_json(orient="records", force_ascii=False))}
        if tip == "stire":
            d = pd.read_sql("SELECT * FROM news WHERE id = ?", con, params=(cheie,))
            e = pd.read_sql("SELECT cand_id, symbol, h, p, ref_r2, actiune, provenienta, emis_la, cunoscut FROM gen_emisii WHERE cheie = ?", con, params=(cheie,))
            return {"stire": json.loads(d.to_json(orient="records", force_ascii=False)), "emisii": json.loads(e.to_json(orient="records", force_ascii=False))}
        if tip == "incidente":
            d = pd.read_sql("SELECT * FROM pol_incidente ORDER BY deschis_la DESC LIMIT 100", con)
            return {"incidente": json.loads(d.to_json(orient="records", force_ascii=False))}
        return {"eroare": "tip necunoscut"}
    finally:
        con.close()
