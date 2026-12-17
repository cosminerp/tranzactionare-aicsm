"""Academia companiei: 20 de birouri × 10 roluri de analiză = 200 de posturi, fiecare cu identitate, prognoze,
versiuni de model, scor și istoric propriu. Lucrează singură, local, în umbră (nu trimite ordine, nu atinge contul).

La fiecare bară de decizie T (din `lab_scenarii_decizie`, fixată de motor la bară):
  1. fotografia: universul, cotația și trăsăturile cunoscute la T (lumânări ÎNCHISE înainte de T, ultima rată de
     funding de dinainte de T, știri RECEPȚIONATE până la T);
  2. fiecare analist activ scrie prognozele ÎNAINTE de rezultat (`acad_prognoze`, cheia conține mediul, bara, analistul,
     versiunea modelului, instrumentul, sensul și orizontul: modele concurente coexistă, reluarea nu dublează);
  3. la maturizare (eticheta din `lab_scenarii`), scorul barei se (re)calculează din prognoze ⋈ etichete: o etichetă
     întârziată intră o singură dată; stări: pending / partial / complete / expired_missing;
  4. examenul: candidat − martor pe aceleași bare, pe zile calendaristice; regulile sunt înghețate în REGULI;
     candidatul sub martor e retras și academia pornește singură ipoteza următoare (toate încercările rămân scrise).

Fără viitor: modelul folosit la bara T e antrenat la ultima bară de reantrenare T0 <= T, numai pe rânduri cu etichetă
cunoscută la T0 (ts + h + 1 bară <= T0). Reantrenarea e deterministă (barele cu ora UTC multiplu de 6), deci repornirea
aplicației reface exact aceleași modele. Nicio autoritate asupra portofoliului: influența se câștigă separat."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import registry

H = 3_600_000
ZI = 24 * H
VERSIUNE = "academie-3"
TRASATURI_V = "tr-2"          # tr-2: spreadul de la decizie e cotația barei ANTERIOARE (cunoscută la T), nu a barei T
ETICHETE_V = "lab_scenarii-1"  # etichetele: netul pe mijloc după costuri, din motorul de scenarii (M3)
H_PRINCIPAL = 6
REANTRENARE = 6               # bare
FEREASTRA_MAX_H = 30 * 24     # antrenare pe cel mult 30 de zile
SPREAD_MAX = 0.01
MIN_RANDURI = 300             # rânduri etichetate ca să existe un model comun
MIN_BARE_ANTR = 12

# Regulile examenului, înghețate ÎNAINTEA rulării (se schimbă numai cu versiune nouă; rezultatele vechi rămân pe a lor)
REGULI = {
    "versiune": "examen-2",   # examen-2 (15.12): 4 ipoteze în paralel pe analist (era 2) și pornire fără a aștepta prima retragere
    "metrica": "valoarea rolului pe bară (mai mare = mai bine), candidat − martor pe aceleași bare complete",
    "min_bare_verdict_provizoriu": 48,
    "min_zile_promovare": 14,
    "alfa": 0.05,
    "corectie": "Bonferroni pe numărul de încercări ale analistului",
    "marja": {"selectie": 2.0, "cost": 0.5, "prob": 0.002},   # pb/idee; pb de eroare; puncte Brier
    "max_candidati_activi": 4,
    "min_bare_ipoteza_noua": 24,   # o ipoteză nouă pornește și fără nicio retragere, după 24 de bare măsurate ale primilor candidați
    "expirare_eticheta_h": 48,
}

ROLURI = {
    "R01": ("Trend și momentum", "selectie", (1, 6, 24), ["r6", "r24", "r72", "trend_t"],
            "Rang relativ din pante și volatilitate", "momentum simplu (randamentul pe 24 h)"),
    "R02": ("Revenire la medie", "selectie", (6,), ["z24", "z72", "r1", "r3"],
            "Revenirea după abaterea față de media instrumentului", "scor z fix (−z pe 24 h)"),
    "R03": ("Breakout și volatilitate", "selectie", (6,), ["brk_up", "brk_dn", "d_hi", "d_lo", "volr"],
            "Șansa ca ieșirea din intervalul de 24 h să continue după costuri", "depășirea simplă a intervalului"),
    "R04": ("Microstructură și lichiditate", "cost", (6,), ["sp_pb", "vol24_pb", "volr", "lvol"],
            "Costul dus-întors estimat (pb)", "16 pb + spreadul cotat la decizie"),
    "R05": ("Funding și bază", "cost", (6,), ["f_last_pb", "f_avg8_pb", "r24"],
            "Fundingul estimat pe orizont (pb)", "ultima rată cunoscută × orizont"),
    "R06": ("Știri și evenimente", "selectie", (6,), ["n6", "s6", "n24", "s24"],
            "Reacția după știrile recepționate până la decizie", "fără eveniment = fără poziție (cash)"),
    "R07": ("Factori și valoare relativă", "selectie", (6,), ["res6", "res24", "res72", "rk24"],
            "Randamentul rămas după scoaterea mișcării biroului", "inversarea reziduului pe 24 h"),
    "R08": ("Regim de piață", "regim", (6,), ["dvol24", "adr6", "adr24", "mvol24", "amr24"],
            "Probabilitatea de stres pe birou (mișcare mare)", "frecvența de bază din antrenare"),
    "R09": ("Specialist LONG", "prob", (6,), ["r6", "r24", "z24", "d_hi", "volr", "res24", "f_last_pb", "sp_pb"],
            "Probabilitatea de net pozitiv pe LONG", "frecvența de bază din antrenare"),
    "R10": ("Specialist SHORT", "prob", (6,), ["r6", "r24", "z24", "d_lo", "volr", "res24", "f_last_pb", "sp_pb"],
            "Probabilitatea de net pozitiv pe SHORT", "inversarea semnalului LONG (1 − p LONG)"),
}
VARIANTE = [   # ipotezele generațiilor următoare; fiecare atacă o eroare măsurată
    ("fereastra48", {"fereastra_h": 48}, "inversare de regim: învață numai din ultimele 48 h"),
    ("regim", {"regim": True}, "inversare de regim: semnalul depinde de sensul pieței pe 24 h"),
    ("tare", {"ridge": 0.5}, "încredere excesivă: regularizare de 10 ori mai puternică"),
    ("fereastra24", {"fereastra_h": 24}, "inversare rapidă: învață numai din ultimele 24 h"),
    ("slab", {"ridge": 0.005}, "semnal subestimat: regularizare de 10 ori mai slabă"),
    # examen-2: mai multe ipoteze, ca analiștii să nu rămână fără ce încerca (fiecare tot o singură schimbare față de bază)
    ("asimetrie", {"asimetrie": True}, "învață separat efectele mișcărilor pozitive și negative și ale valorilor extreme"),
    ("interactiuni", {"interactiuni": True}, "combină trăsăturile rolului în perechi, cu regularizare pentru relații neliniare"),
    ("fereastra72", {"fereastra_h": 72}, "regim de câteva zile: învață numai din ultimele 72 h"),
    ("fereastra168", {"fereastra_h": 168}, "regim săptămânal: învață numai din ultima săptămână"),
    ("foarte_tare", {"ridge": 5.0}, "zgomot mult: regularizare de 100 de ori mai puternică (semnal aproape de reper)"),
    ("foarte_slab", {"ridge": 0.0005}, "semnal puternic subestimat: regularizare de 100 de ori mai slabă"),
]
# [AI] A2: ipoteze care pornesc NUMAI dintr-o eroare măsurată a candidatului retras (descompunerea diferenței față de martor
# pe aceleași bare: mișcare / funding / cost, și pe sesiunea bursei americane la acțiuni). Nu intră în ordinea fixă a VARIANTE.
VARIANTE_A2 = [
    ("sesiune", {"sesiune": True}, "acțiunile tokenizate se mișcă altfel cu bursa americană închisă: pantele învățate separat "
                                   "după cât din orizont cade în sesiune (orarul e cunoscut la T)"),
    ("cost", {"cost": True}, "selecția plătește mai mult cost decât martorul: ordinea după semnal pe unitatea de cost cunoscut "
                             "la T (16 pb + spreadul cotat al barei anterioare); sensul și numărul ideilor rămân"),
]
A2_REGULI = {"min_bare": 24, "min_bare_afara": 12, "prag_sesiune": 0.5, "h": 6, "marja": 2.0}   # înghețate înaintea rulării (pb/bară)

SCHEMA = """
CREATE TABLE IF NOT EXISTS acad_roluri (analyst_id TEXT PRIMARY KEY, desk TEXT, rol TEXT, nume TEXT, tip TEXT, creat_la INTEGER);
CREATE TABLE IF NOT EXISTS acad_bare (ts INTEGER PRIMARY KEY, mediu TEXT, scris_la INTEGER, intarziere_ms INTEGER, n_univers INTEGER,
  n_eligibile INTEGER, n_prognoze INTEGER, n_analisti INTEGER, durata_ms INTEGER, antrenat INTEGER);
CREATE TABLE IF NOT EXISTS acad_prognoze (mediu TEXT, ts INTEGER, analyst_id TEXT, model TEXT, symbol TEXT, sens INTEGER, h INTEGER,
  desk TEXT, rol TEXT, tip TEXT, valoare REAL, aux REAL, ales INTEGER, scris_la INTEGER,
  PRIMARY KEY (ts, analyst_id, model, h, symbol, sens, mediu)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_scor (analyst_id TEXT, model TEXT, h INTEGER, ts INTEGER, valoare REAL, aux REAL, n_prognoze INTEGER,
  n_etichete INTEGER, stare TEXT, rev INTEGER, actualizat_la INTEGER, PRIMARY KEY (analyst_id, model, h, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_modele (analyst_id TEXT, model TEXT, h INTEGER, antrenat_ts INTEGER, n INTEGER, bare INTEGER,
  coef TEXT, scris_la INTEGER, PRIMARY KEY (analyst_id, model, h, antrenat_ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS acad_trials (trial_id TEXT PRIMARY KEY, analyst_id TEXT, desk TEXT, rol TEXT, model TEXT, parinte TEXT,
  generatie INTEGER, ipoteza TEXT, motiv TEXT, spec TEXT, versiuni TEXT, seed INTEGER, creat_ts INTEGER, creat_la INTEGER,
  stare TEXT, decizie TEXT, decizie_ts INTEGER, rezultat TEXT);
CREATE TABLE IF NOT EXISTS acad_stare (analyst_id TEXT PRIMARY KEY, stare TEXT, blocaj TEXT, reincercare INTEGER, prima_prognoza INTEGER,
  ultima_prognoza INTEGER, ultimul_antrenament INTEGER, ultimul_rezultat INTEGER, ultima_eroare TEXT, n_prognoze INTEGER,
  influenta TEXT, actualizat_la INTEGER);
CREATE TABLE IF NOT EXISTS acad_evenimente (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, scris_la INTEGER, tip TEXT,
  analyst_id TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
CREATE INDEX IF NOT EXISTS ix_acad_scor_ts ON acad_scor (ts);
CREATE INDEX IF NOT EXISTS ix_acad_trials_an ON acad_trials (analyst_id);
"""


def aid(desk: str, rol: str) -> str:
    return f"{desk}-{rol}"


def _coloana(con, tabel, col, tip):
    if col not in {r[1] for r in con.execute(f"PRAGMA table_info({tabel})")}:
        con.execute(f"ALTER TABLE {tabel} ADD COLUMN {col} {tip}")
        return True
    return False


def migreaza(con) -> None:
    con.executescript(SCHEMA)
    con.execute("CREATE TABLE IF NOT EXISTS acad_etichete (ts INTEGER, h INTEGER, n INTEGER, suma REAL, PRIMARY KEY (ts, h)) WITHOUT ROWID")
    # proveniența e a emiterii (bară × orizont): toate prognozele unei bare pe un orizont se scriu în același pas
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'acad_emiteri'").fetchone() is None:
        con.execute("CREATE TABLE acad_emiteri (ts INTEGER, h INTEGER, emis_la INTEGER, provenienta TEXT, PRIMARY KEY (ts, h)) WITHOUT ROWID")
        # rândurile dinaintea acestei versiuni: «shadow» era dat după vârsta barei, nu după momentul emiterii -> nu mai pot fi
        # certificate retrospectiv; rămân accesibile, cu eticheta lor
        con.execute("INSERT OR IGNORE INTO acad_emiteri SELECT ts, h, MIN(scris_la), CASE WHEN MAX(mediu = 'shadow') = 1 THEN 'provenienta_neconfirmata' "
                    "ELSE 'replay' END FROM acad_prognoze GROUP BY ts, h")
    # scorul cunoscut la PRIMA închidere a barei (nu se rescrie la revizii) și proveniența lui
    con.execute("CREATE TABLE IF NOT EXISTS acad_scor_0 (analyst_id TEXT, model TEXT, h INTEGER, ts INTEGER, valoare_0 REAL, prov TEXT, inchis_la INTEGER, "
                "PRIMARY KEY (analyst_id, model, h, ts)) WITHOUT ROWID")
    if con.execute("SELECT 1 FROM acad_puls WHERE cheie = 'reper_r10'").fetchone() is None:
        # reperul specialistului SHORT se schimbă (prevalența din antrenare în locul inversării LONG): comparațiile vechi nu mai
        # sunt verdictul examenului; rămân în registru (prognozele «ctl»), dar rezultatul afișat se reface pe barele noi
        con.execute("UPDATE acad_trials SET rezultat = NULL WHERE rol = 'R10' AND stare = 'in_examinare'")
        con.execute("INSERT INTO acad_evenimente (ts, scris_la, tip, analyst_id, text) VALUES (?,?,?,?,?)",
                    (int(time.time() * 1000), int(time.time() * 1000), "reper_schimbat", "*-R10",
                     "Specialist SHORT: reperul examenului devine prevalența SHORT din antrenare (ctl-prev); «25 din 25 peste martor» "
                     "era față de inversarea semnalului LONG și nu dovedea că prezice scăderi profitabile. Comparația se reface pe bare noi."))
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('reper_r10', 'ctl-prev', ?)", (int(time.time() * 1000),))
    acum = int(time.time() * 1000)
    con.executemany("INSERT OR IGNORE INTO acad_roluri VALUES (?,?,?,?,?,?)",
                    [(aid(d, r), d, r, f"{ROLURI[r][0]} · {registry.BIROURI[d]}", ROLURI[r][1], acum)
                     for d in registry.BIROURI for r in ROLURI])
    con.commit()


# ------------------------------------------------------------------------------------------------ fotografia la T
def _panou(con, t0: int, t1: int, extra: int | None = None) -> pd.DataFrame:
    """Trăsăturile tuturor instrumentelor la fiecare bară de decizie din [t0, t1]. Rândul barei T folosește numai
    lumânări închise înainte de T (lumânarea cu ts = T − 1 h se închide la T)."""
    d = pd.read_sql("SELECT ts, symbol FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?", con, params=(int(t0), int(t1)))
    if extra is not None:
        u = pd.read_sql("SELECT symbol FROM lab_scenarii_decizie WHERE ts = ?", con, params=(int(extra) - H,))
        d = pd.concat([d[d["ts"] != extra], u.assign(ts=int(extra))[["ts", "symbol"]]], ignore_index=True)
        t1 = max(int(t1), int(extra))
    if d.empty:
        return d
    c = pd.read_sql("SELECT symbol, ts, h AS hi, l AS lo, c, v FROM candles WHERE ts >= ? AND ts < ?", con,
                    params=(int(t0) - 100 * H, int(t1)))
    if c.empty:
        return pd.DataFrame()
    grid = np.arange(int(c["ts"].min()), int(t1), H)
    piv = lambda col: c.pivot(index="ts", columns="symbol", values=col).reindex(grid)
    C, HI, LO, V = piv("c"), piv("hi"), piv("lo"), piv("v")
    lc = np.log(C.where(C > 0))
    f = {}
    r1 = lc.diff(1)
    for k in (1, 3, 6, 24, 72):
        f[f"r{k}"] = (lc - lc.shift(k)) * 1e4
    vol = r1.rolling(24, min_periods=12).std() * 1e4
    f["vol24_pb"] = vol
    f["trend_t"] = f["r24"] / (vol * np.sqrt(24) + 1e-9)
    for k in (24, 72):
        m, s = C.rolling(k, min_periods=k // 2).mean(), C.rolling(k, min_periods=k // 2).std()
        f[f"z{k}"] = ((C - m) / (s + 1e-12)).clip(-5, 5)
    hi24, lo24 = HI.shift(1).rolling(24, min_periods=12).max(), LO.shift(1).rolling(24, min_periods=12).min()
    f["brk_up"], f["brk_dn"] = (C > hi24).astype(float).where(hi24.notna()), (C < lo24).astype(float).where(lo24.notna())
    f["d_hi"] = ((np.log(hi24) - lc) * 1e4 / (vol + 1e-9)).clip(-10, 10)
    f["d_lo"] = ((lc - np.log(lo24)) * 1e4 / (vol + 1e-9)).clip(-10, 10)
    usd = (V * C)
    f["volr"] = (usd / (usd.rolling(24, min_periods=12).mean() + 1e-9)).clip(0, 10)
    f["lvol"] = np.log1p(usd.rolling(24, min_periods=12).sum())
    P = pd.concat({k: v.stack(future_stack=True) for k, v in f.items()}, axis=1).reset_index()
    P = P.rename(columns={"level_0": "ts", "level_1": "symbol"}) if "ts" not in P else P
    P["ts"] = P["ts"].astype("int64") + H          # lumânarea cu ts = T − 1 h aparține deciziei de la T
    P = d.merge(P, on=["ts", "symbol"], how="left")
    P["are_pret"] = P["r1"].notna() & P["r24"].notna() & P["vol24_pb"].notna()
    # cotația de la decizie: spread_istoric la T, altfel spreadul înregistrat de motor la aceeași bară
    # (tr-2) cotația barei T se formează DUPĂ T (e chiar prețul de intrare al etichetei) -> la decizie se știe cea a barei T − 1 h
    q = pd.read_sql("SELECT symbol, ts + ? AS ts, bid, ask FROM spread_istoric WHERE ts >= ? AND ts < ?", con, params=(H, int(t0) - H, int(t1)))
    if len(q):
        q["sp0"] = np.where((q["bid"] > 0) & (q["ask"] >= q["bid"]), (q["ask"] - q["bid"]) / ((q["ask"] + q["bid"]) / 2), np.nan)
        P = P.merge(q[["symbol", "ts", "sp0"]].drop_duplicates(["symbol", "ts"]), on=["symbol", "ts"], how="left")
    else:
        P["sp0"] = np.nan
    try:
        r = pd.read_sql("SELECT symbol, ts + ? AS ts, spread AS sp_i FROM inregistrari WHERE ts >= ? AND ts < ?", con, params=(H, int(t0) - H, int(t1)))
        r = r[pd.to_numeric(r["sp_i"], errors="coerce") > 0].drop_duplicates(["symbol", "ts"])
        P = P.merge(r, on=["symbol", "ts"], how="left")
        P["sp0"] = P["sp0"].fillna(pd.to_numeric(P["sp_i"], errors="coerce"))
        P = P.drop(columns=["sp_i"])
    except Exception:                               # noqa: BLE001
        pass
    P["sp_pb"] = P["sp0"] * 1e4
    # funding: ultima rată de DINAINTEA barei (strict), cel mult 12 h vechime; media ultimelor 8 h
    P = P.sort_values("ts").reset_index(drop=True)
    P["f_last"], P["f_avg8"] = np.nan, np.nan
    try:
        fu = pd.read_sql("SELECT symbol, ts AS tf, rate FROM funding WHERE ts >= ? AND ts < ?", con, params=(int(t0) - 12 * H, int(t1)))
        fu = fu.dropna().sort_values("tf")
        if len(fu):
            fu["avg8"] = fu.groupby("symbol")["rate"].transform(lambda s: s.rolling(8, min_periods=1).mean())
            fu["tf"] = fu["tf"].astype("int64")
            P = pd.merge_asof(P.drop(columns=["f_last", "f_avg8"]), fu, left_on="ts", right_on="tf", by="symbol",
                              direction="backward", allow_exact_matches=False, tolerance=12 * H)
            P = P.rename(columns={"rate": "f_last", "avg8": "f_avg8"}).drop(columns=["tf"])
    except Exception:                               # noqa: BLE001
        pass
    P["are_funding"] = P["f_last"].notna()
    P["f_last_pb"], P["f_avg8_pb"] = P["f_last"] * 1e4, P["f_avg8"] * 1e4      # pb pe oră
    # știri: numai cele RECEPȚIONATE până la T (prima recepție efectivă), pe instrument
    for k in ("n6", "s6", "n24", "s24"):
        P[k] = 0.0
    try:
        nw = pd.read_sql("SELECT COALESCE(received_ts, avail_ts, ts) AS tr, symbols, sentiment FROM news WHERE "
                         "COALESCE(received_ts, avail_ts, ts) >= ? AND COALESCE(received_ts, avail_ts, ts) <= ?", con,
                         params=(int(t0) - 24 * H, int(t1)))
        if len(nw):
            nw["symbol"] = nw["symbols"].fillna("").str.split(",")
            nw = nw.explode("symbol")
            nw = nw[nw["symbol"].str.contains("/", na=False)]
            nw["b"] = (np.ceil(nw["tr"] / H) * H).astype("int64")     # prima bară de decizie care o poate vedea
            g = nw.groupby(["symbol", "b"]).agg(n=("tr", "size"), s=("sentiment", "sum")).reset_index()
            bare = np.sort(P["ts"].unique())
            for sym, gg in g.groupby("symbol"):
                n = pd.Series(gg["n"].to_numpy(float), index=gg["b"]).reindex(np.arange(int(t0) - 24 * H, int(t1) + H, H), fill_value=0.0)
                s = pd.Series(gg["s"].fillna(0).to_numpy(float), index=gg["b"]).reindex(n.index, fill_value=0.0)
                m = P["symbol"] == sym
                if m.any():
                    idx = P.loc[m, "ts"]
                    for k, ser, w in (("n6", n, 6), ("s6", s, 6), ("n24", n, 24), ("s24", s, 24)):
                        P.loc[m, k] = ser.rolling(w, min_periods=1).sum().reindex(idx).to_numpy()
    except Exception:                               # noqa: BLE001
        pass
    P["desk"] = P["symbol"].map(registry.birou)
    P = P[P["desk"].notna()].copy()
    P["eligibil"] = P["are_pret"] & (P["sp0"] < SPREAD_MAX)
    E = P[P["eligibil"]]
    g = E.groupby(["ts", "desk"])
    for k in (6, 24, 72):
        P[f"res{k}"] = P[f"r{k}"] - P.set_index(["ts", "desk"]).index.map(g[f"r{k}"].mean())
    P["rk24"] = E.groupby(["ts", "desk"])["r24"].rank(pct=True).reindex(P.index) - 0.5
    gm = E.groupby("ts")
    P["mvol24"] = P["ts"].map(gm["vol24_pb"].median())
    P["mr24"] = P["ts"].map(gm["r24"].median())
    P["amr24"] = P["mr24"].abs()
    ix = P.set_index(["ts", "desk"]).index
    P["dvol24"] = ix.map(g["vol24_pb"].mean())
    P["adr6"] = np.abs(ix.map(g["r6"].mean()))
    P["adr24"] = np.abs(ix.map(g["r24"].mean()))
    return P.reset_index(drop=True)


def _etichete(con, t0: int, t1: int) -> pd.DataFrame:
    e = pd.read_sql("SELECT ts, symbol, h, fund_pb, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE ts >= ? AND ts <= ? "
                    "AND net_long_pb IS NOT NULL AND net_short_pb IS NOT NULL", con, params=(int(t0), int(t1)))
    e["cost_pb"] = -(e["net_long_pb"] + e["net_short_pb"]) / 2        # costul dus-întors (brutul și fundingul se anulează)
    return e


# ------------------------------------------------------------------------------------------------ modele
def _ridge(X, y, lam):
    n, k = X.shape
    A = X.T @ X + lam * n * np.eye(k)
    A[0, 0] -= lam * n                               # interceptul nu e penalizat
    return np.linalg.solve(A + 1e-9 * np.eye(k), X.T @ y)


def _logit(X, y, lam, it=8):
    n, k = X.shape
    w = np.zeros(k)
    R = lam * n * np.eye(k); R[0, 0] = 0
    for _ in range(it):
        p = 1 / (1 + np.exp(-np.clip(X @ w, -20, 20)))
        W = np.clip(p * (1 - p), 1e-4, None)
        w = w + np.linalg.solve((X * W[:, None]).T @ X + R + 1e-9 * np.eye(k), X.T @ (y - p) - R @ w)
    return w


def _spec(model: str) -> dict:
    s = {"baza": "comun", "ridge": 0.05, "fereastra_h": None, "regim": False, "sesiune": False, "cost": False}
    p = model.split("-")
    s["baza"] = p[0]
    for nume, schimb, _ in VARIANTE + VARIANTE_A2:
        if nume in p[2:]:
            s.update(schimb)
    return s


def _us_deschis(t_ms: int) -> bool:
    """Bursa americană (NYSE/Nasdaq) deschisă la momentul t: luni–vineri, 9:30–16:00 ora New York (EST = UTC−5; EDT = UTC−4
    între a doua duminică din martie, 2:00, și prima duminică din noiembrie, 2:00). Sărbătorile nu sunt scoase. Calendar fix."""
    import datetime as _dt
    u = _dt.datetime.fromtimestamp(int(t_ms) / 1000, _dt.timezone.utc)
    mar = _dt.datetime(u.year, 3, 8, 7, tzinfo=_dt.timezone.utc)
    nov = _dt.datetime(u.year, 11, 1, 6, tzinfo=_dt.timezone.utc)
    inceput = mar + _dt.timedelta(days=(6 - mar.weekday()) % 7)        # a doua duminică din martie, 7:00 UTC
    sfarsit = nov + _dt.timedelta(days=(6 - nov.weekday()) % 7)        # prima duminică din noiembrie, 6:00 UTC
    loc = u + _dt.timedelta(hours=-4 if inceput <= u < sfarsit else -5)
    m = loc.hour * 60 + loc.minute
    return loc.weekday() < 5 and 570 <= m < 960


def frac_sesiune(ts_ms, h: int = H_PRINCIPAL) -> np.ndarray:
    """Partea din orizontul [T, T + h) în care bursa americană e deschisă (mijlocul fiecărei ore). Numai calendarul: fără viitor."""
    ts = np.asarray(ts_ms, dtype="int64")
    cache = {}
    for t in np.unique(ts):
        cache[int(t)] = float(np.mean([_us_deschis(int(t) + k * H + H // 2) for k in range(max(1, int(h)))]))
    return np.array([cache[int(t)] for t in ts], dtype=float)


def _matrice(D: pd.DataFrame, cols, regim: bool, stat=None, sesiune: bool = False, spec=None):
    X = D[cols].to_numpy(float)
    X = np.where(np.isfinite(X), X, np.nan)
    if stat is None:
        mu, sd = np.nanmean(X, axis=0), np.nanstd(X, axis=0)
        mu, sd = np.where(np.isfinite(mu), mu, 0.0), np.where(np.isfinite(sd) & (sd > 1e-9), sd, 1.0)
        stat = (mu, sd)
    Z = np.clip((np.nan_to_num(X, nan=0.0) - stat[0]) / stat[1], -5, 5)
    Z = np.where(np.isnan(X), 0.0, Z)
    if (spec or {}).get("asimetrie"):
        Z = np.hstack((Z, np.abs(Z), np.maximum(0.,np.abs(Z)-1.5)))
    if (spec or {}).get("interactiuni"):
        i, j = np.triu_indices(Z.shape[1])
        Z = np.hstack((Z, np.clip(Z[:,i]*Z[:,j], -6, 6)))
    if regim:
        Z = np.hstack([Z, Z * np.sign(D["mr24"].fillna(0).to_numpy(float))[:, None]])
    if sesiune:                                      # [AI] A2: pante separate după partea orizontului cu bursa deschisă
        f = frac_sesiune(D["ts"].to_numpy()) if len(D) else np.zeros(0)
        Z = np.hstack([Z, f[:, None], Z * f[:, None]])
    return np.hstack([np.ones((len(Z), 1)), Z]), stat


class _Model:
    """Un model antrenat la T0 pentru (rol, model, h): coeficienții comuni și, pentru `birou`, adaptarea pe birou."""

    def __init__(self, rol, model, h, TR: pd.DataFrame):
        self.rol, self.model, self.h = rol, model, h
        self.tip, self.cols = ROLURI[rol][1], ROLURI[rol][3]
        self.spec = _spec(model)
        self.ok, self.n, self.bare, self.w, self.wd, self.baza_p, self.prag = False, 0, 0, None, {}, {}, {}
        if self.spec["fereastra_h"] and len(TR):
            TR = TR[TR["ts"] > TR["ts"].max() - self.spec["fereastra_h"] * H]
        y = self._tinta(TR)
        TR = TR[np.isfinite(y)] if len(TR) else TR
        y = y[np.isfinite(y)] if len(TR) else y
        self.n, self.bare = int(len(TR)), int(TR["ts"].nunique()) if len(TR) else 0
        if self.n < (60 if self.rol == "R08" else MIN_RANDURI) or self.bare < MIN_BARE_ANTR:
            return
        X, self.stat = _matrice(TR, self.cols, self.spec["regim"], sesiune=self.spec["sesiune"], spec=self.spec)
        fit = (lambda A, b: _logit(A, b, self.spec["ridge"])) if self.tip in ("prob", "regim") else (lambda A, b: _ridge(A, b, self.spec["ridge"]))
        self.w = fit(X, y)
        dk = TR["desk"].to_numpy()
        for d in np.unique(dk):
            m = dk == d
            self.baza_p[d] = float(y[m].mean())
            if self.spec["baza"] == "birou" and m.sum() >= 60:
                try:
                    k = m.sum() / (m.sum() + 400.0)
                    self.wd[d] = k * fit(X[m], y[m]) + (1 - k) * self.w
                except Exception:                    # noqa: BLE001
                    pass
        self.baza = float(y.mean())
        self.ok = bool(np.all(np.isfinite(self.w)))

    def _tinta(self, TR):
        if not len(TR):
            return np.array([])
        if self.rol == "R04":
            return TR["cost_pb"].clip(0, 500).to_numpy(float)
        if self.rol == "R05":
            return TR["fund_pb"].clip(-200, 200).to_numpy(float)
        if self.rol == "R08":
            return TR["y_stres"].to_numpy(float)
        if self.rol == "R09":
            return (TR["net_long_pb"] > 0).astype(float).where(TR["net_long_pb"].notna()).to_numpy(float)
        if self.rol == "R10":
            return (TR["net_short_pb"] > 0).astype(float).where(TR["net_short_pb"].notna()).to_numpy(float)
        return TR["rel_pb"].clip(-500, 500).to_numpy(float)

    def prezice(self, D: pd.DataFrame, desk: str):
        X, _ = _matrice(D, self.cols, self.spec["regim"], self.stat, sesiune=self.spec["sesiune"], spec=self.spec)
        z = X @ self.wd.get(desk, self.w)
        if self.spec["cost"] and self.tip == "selectie" and len(z):
            z = _pe_cost(z, D)
        return 1 / (1 + np.exp(-np.clip(z, -20, 20))) if self.tip in ("prob", "regim") else z

    def coef(self):
        return {"comun": [round(float(x), 6) for x in self.w], "birouri_adaptate": sorted(self.wd), "trasaturi": self.cols,
                "spec": self.spec, "baza": getattr(self, "baza", None)}


def _pe_cost(z, D: pd.DataFrame):
    """[AI] A2 «cost»: abaterea semnalului de la mediana biroului, împărțită la costul dus-întors cunoscut la T (16 pb + spreadul
    barei anterioare) și adusă la costul median al biroului: același sens și aceeași mediană (deci același număr de idei),
    dar instrumentele scumpe coboară în ordine. Spread lipsă = costul median (neutru)."""
    c = 16.0 + pd.to_numeric(D["sp_pb"], errors="coerce").to_numpy(float)
    cm = float(np.nanmedian(c)) if np.isfinite(c).any() else 16.0
    c = np.where(np.isfinite(c) & (c > 0), c, cm)
    med = float(np.median(z))
    return med + (z - med) * (cm / c)


def _martor(rol, D: pd.DataFrame, h: int, baza: float, p_long=None):
    """Controlul simplu al fiecărui rol (regulă fixă, fără parametri învățați în afara frecvenței de bază)."""
    if rol == "R01": return D["r24"].fillna(0).to_numpy(float)
    if rol == "R02": return -D["z24"].fillna(0).to_numpy(float)
    if rol == "R03": return (D["brk_up"].fillna(0) - D["brk_dn"].fillna(0)).to_numpy(float)
    if rol == "R04": return 16.0 + D["sp_pb"].to_numpy(float)
    if rol == "R05": return (D["f_last"].fillna(0) * h * 1e4).to_numpy(float)
    if rol == "R06": return np.zeros(len(D))
    if rol == "R07": return -D["res24"].fillna(0).to_numpy(float)
    if rol == "R10" and p_long is not None: return 1.0 - p_long
    return np.full(len(D), baza)


# ------------------------------------------------------------------------------------------------ un pas al academiei
class Academie:
    def __init__(self, con, acum_ms: int):
        self.con, self.acum = con, int(acum_ms)
        self.modele, self.t_antr, self.cu_eticheta = {}, None, set()

    # -- încercări (trials)
    def _trial(self, desk, rol, model, parinte, gen, ipoteza, motiv, ts):
        a = aid(desk, rol)
        tid = hashlib.sha1(f"{a}|{model}".encode()).hexdigest()[:12]
        cur = self.con.execute(
            "INSERT OR IGNORE INTO acad_trials VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (tid, a, desk, rol, model, parinte, gen, ipoteza, motiv, json.dumps(_spec(model)),
             json.dumps({"cod": VERSIUNE, "trasaturi": TRASATURI_V, "etichete": ETICHETE_V, "examen": REGULI["versiune"]}),
             int(tid[:6], 16), int(ts), self.acum, "in_examinare", None, None, None))
        if cur.rowcount and gen > 1:
            self._ev(ts, "ipoteza_noua", a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: pornește {model} — {ipoteza} ({motiv})")
        return tid

    def _ev(self, ts, tip, a, text):
        self.con.execute("INSERT INTO acad_evenimente (ts, scris_la, tip, analyst_id, text) VALUES (?,?,?,?,?)",
                         (int(ts), self.acum, tip, a, text))

    def _diagnostic_a2(self, a, desk, rol, model, T, de_la=0):
        """Eroarea măsurată a candidatului retras, numai cu rezultate cunoscute la T (selecție, h 6)."""
        if ROLURI[rol][1] != "selectie":
            return None
        h = A2_REGULI["h"]
        try:
            I = pd.read_sql(
                "SELECT DISTINCT p.ts, CASE WHEN p.model = ? THEN 'cand' ELSE 'ctl' END AS model, p.symbol, p.sens, l.brut_pb, l.fund_pb, "
                "CASE WHEN p.sens > 0 THEN l.net_long_pb ELSE l.net_short_pb END AS net_pb FROM acad_prognoze p JOIN lab_scenarii l "
                "ON l.ts = p.ts AND l.symbol = p.symbol AND l.h = p.h WHERE p.analyst_id = ? AND p.model IN (?, 'ctl') AND p.h = ? "
                "AND p.tip = 'idee' AND p.ts >= ? AND p.ts + ? <= ? AND l.net_long_pb IS NOT NULL AND l.net_short_pb IS NOT NULL",
                self.con, params=(model, a, model, h, int(de_la), (h + 1) * H, int(T)))
        except Exception:                                # noqa: BLE001  (fără etichete în bază: nicio ipoteză A2)
            return None
        return _diagnostic_a2_calc(I, desk)

    def _active(self):
        act = {}
        for a, model in self.con.execute("SELECT analyst_id, model FROM acad_trials WHERE stare IN ('in_examinare', 'promovat_cercetare')").fetchall():
            act.setdefault(a, []).append(model)
        return act

    # -- antrenare la T0 (determinist)
    def _antreneaza(self, P, E, T0):
        self.modele, self.t_antr = {}, T0
        t_min = T0 - FEREASTRA_MAX_H * H
        act = self._active()
        nevoie = {}
        for a, ms in act.items():
            desk, rol = a.split("-")
            for m in ms:
                nevoie.setdefault((rol, m), set()).add(desk)
        for rol in ROLURI:                                           # generația 1 există pentru toate rolurile
            for m in ("comun-g1", "birou-g1"):
                nevoie.setdefault((rol, m), set())
        scrise = []
        for h in (1, 6, 24):
            Eh = E[(E["h"] == h) & (E["ts"] <= T0 - (h + 1) * H) & (E["ts"] >= t_min)]
            if Eh.empty:
                continue
            TR = P[P["eligibil"]].merge(Eh, on=["ts", "symbol"], how="inner")
            if TR.empty:
                continue
            TR["rel_pb"] = TR["brut_pb"] - TR.groupby("ts")["brut_pb"].transform("mean")
            # regim: eticheta de stres pe birou, cu pragul fixat din antrenare (aceeași definiție pentru toate modelele)
            TR["abs_brut"] = TR["brut_pb"].abs()
            db = TR.groupby(["ts", "desk"]).agg(m=("abs_brut", "mean")).reset_index()
            prag = db.groupby("desk")["m"].quantile(0.67).to_dict()
            self.modele[("prag", h)] = prag
            for (rol, model), _ in nevoie.items():
                if h not in ROLURI[rol][2]:
                    continue
                if rol == "R08":
                    D = TR.drop_duplicates(["ts", "desk"]).merge(db, on=["ts", "desk"])
                    D["y_stres"] = (D["m"] > D["desk"].map(prag)).astype(float)
                    D = D[D.groupby("desk")["ts"].transform("nunique") >= 1]
                    mo = _Model(rol, model, h, D) if len(D) >= 60 and D["ts"].nunique() >= MIN_BARE_ANTR else None
                    if mo is not None and not mo.ok and len(D) >= 60:
                        mo = self._mic(rol, model, h, D)
                else:
                    mo = _Model(rol, model, h, TR[TR["are_funding"]] if rol == "R05" else TR)
                if mo is not None and mo.ok:
                    self.modele[(rol, model, h)] = mo
                    scrise.append((f"*-{rol}", model, h, int(T0), mo.n, mo.bare, json.dumps(mo.coef()), self.acum))
        self.con.executemany("INSERT OR IGNORE INTO acad_modele VALUES (?,?,?,?,?,?,?,?)", scrise)
        return len(scrise)

    def _mic(self, rol, model, h, D):
        """Regimul are un rând pe (bară, birou): pragul de rânduri e mai mic."""
        return _Model(rol, model, h, D)

    # -- prognozele unei bare
    def _prov(self, T, h):
        """Proveniența unei prognoze, din momentul EMITERII (nu din vârsta barei): prospectivă numai dacă e scrisă în prima
        jumătate de oră a barei (înaintea prețului de intrare al etichetei, care e cotația barei T) și niciun rezultat al
        barei pe acel orizont nu există încă; tardivă = după intrare, dar înaintea maturității; altfel reluare."""
        if (int(T), int(h)) in self.cu_eticheta or self.acum >= T + H + h * H:
            return "replay"
        return "shadow_prospectiv" if self.acum <= T + H // 2 else "tardiv"

    def _bara(self, P, E, T, mediu):
        t0 = time.time()
        T0 = (T // (REANTRENARE * H)) * (REANTRENARE * H)
        antrenat = 0
        if self.t_antr != T0:
            antrenat = self._antreneaza(P, E, T0)
            self.con.commit()                       # [13.12] modelele scrise; prognozele de mai jos se calculează fără lacăt
        B = P[P["ts"] == T]
        act = self._active()
        rows, stari, n_an = [], {}, 0
        for desk in registry.BIROURI:
            D0 = B[B["desk"] == desk]
            De = D0[D0["eligibil"]].reset_index(drop=True)
            for rol, (nume, tip, hs, cols, _, _) in ROLURI.items():
                a = aid(desk, rol)
                if D0.empty:
                    stari[a] = ("asteapta_date", "biroul nu are niciun contract listat pe Kraken Futures (sursa lipsă: instrumente tranzacționabile)")
                    continue
                if De.empty:
                    fp = int((~D0["are_pret"]).sum())
                    stari[a] = ("asteapta_date", f"{len(D0)} instrumente, niciunul utilizabil la această bară: {fp} fără lumânări orare suficiente (candles), "
                                                 f"{len(D0) - fp} fără cotație sau cu spread ≥ 1% (spread_istoric / inregistrari)")
                    continue
                Dr = De
                if rol == "R05":
                    Dr = De[De["are_funding"]].reset_index(drop=True)
                    if Dr.empty:
                        stari[a] = ("asteapta_date", "niciun instrument al biroului nu are rată de funding în ultimele 12 h (tabelul funding)")
                        continue
                if rol == "R06" and float(Dr["n24"].sum()) == 0 and not self._are_stiri(P, desk, T):
                    stari[a] = ("asteapta_date", "nicio știre legată de instrumentele biroului în ultimele 7 zile (news.symbols); rolul reîncearcă la fiecare bară")
                    continue
                emis = False
                for h in hs:
                    modele = ["ctl"] + (["ctl-prev"] if rol == "R10" else []) + [m for m in act.get(a, []) if (rol, m, h) in self.modele]
                    baza_m = self.modele.get((rol, "comun-g1", h))
                    if baza_m is None and tip != "selectie" and tip != "cost":
                        continue                                     # fără frecvență de bază din antrenare nu există nici martor
                    p_long = None
                    if rol == "R10":
                        ml = self.modele.get(("R09", "comun-g1", h))
                        p_long = ml.prezice(Dr, desk) if ml is not None else None
                    for model in modele:
                        if model in ("ctl", "ctl-prev"):
                            baza = baza_m.baza_p.get(desk, baza_m.baza) if baza_m is not None else 0.0
                            s = _martor(rol, Dr, h, baza, p_long if model == "ctl" else None)
                        else:
                            s = self.modele[(rol, model, h)].prezice(Dr, desk)
                        s = np.where(np.isfinite(s), s, 0.0)
                        rows += self._randuri(self._prov(T, h), T, a, model, h, desk, rol, tip, Dr, s)
                        emis = True
                if emis:
                    n_an += 1
                    stari[a] = ("lucreaza", None)
                else:
                    stari[a] = ("asteapta_date", f"modelul nu are încă destule etichete maturizate (minimum {MIN_RANDURI} rânduri pe {MIN_BARE_ANTR} bare); reîncearcă la următoarea reantrenare")
        if getattr(self,"ceas_emitere",None) is not None:
            # Un calcul lent sau o așteptare la scriere poate trece de jumătatea
            # orei. Înregistrăm momentul real, fără a muta retrospectiv intrarea.
            if not self.con.in_transaction:
                self.con.execute("BEGIN IMMEDIATE")
            rows = self._marcheaza_emitere(T, rows)
        self.con.executemany("INSERT OR IGNORE INTO acad_prognoze VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        self.con.executemany("INSERT OR IGNORE INTO acad_emiteri VALUES (?,?,?,?)", [(int(T), h, self.acum, self._prov(T, h)) for h in (1, 6, 24)])
        self.con.executemany(
            "INSERT INTO acad_stare (analyst_id, stare, blocaj, reincercare, influenta, actualizat_la, n_prognoze) VALUES (?,?,?,?,?,?,0) "
            "ON CONFLICT(analyst_id) DO UPDATE SET stare = excluded.stare, blocaj = excluded.blocaj, reincercare = excluded.reincercare, "
            "actualizat_la = excluded.actualizat_la", [(a, st, bl, int(T + H) if bl else None, "niciuna", self.acum) for a, (st, bl) in stari.items()])
        self.con.executemany("UPDATE acad_stare SET prima_prognoza = COALESCE(prima_prognoza, ?), ultima_prognoza = ?, "
                             "ultimul_antrenament = ? WHERE analyst_id = ?", [(int(T), int(T), int(T0), a) for a, (st, _) in stari.items() if st == "lucreaza"])
        self.con.execute("INSERT OR IGNORE INTO acad_bare VALUES (?,?,?,?,?,?,?,?,?,?)",
                         (int(T), "replay" if self._prov(T, H_PRINCIPAL) == "replay" else "shadow", self.acum, max(0, self.acum - int(T)), int(len(B)),
                          int(B["eligibil"].sum()), len(rows), n_an, int((time.time() - t0) * 1000), antrenat))
        return len(rows)

    def _marcheaza_emitere(self, T, rows):
        self.acum = max(self.acum, int(self.ceas_emitere()))
        return [(("replay" if self._prov(T,r[6]) == "replay" else "shadow"), *r[1:-1], self.acum)
                for r in rows]

    def _are_stiri(self, P, desk, T):
        m = (P["desk"] == desk) & (P["ts"] <= T) & (P["ts"] > T - 7 * ZI)
        return bool(P.loc[m, "n24"].sum() > 0)

    def _randuri(self, mediu, T, a, model, h, desk, rol, tip, D, s):
        sym = D["symbol"].to_numpy()
        prov = mediu
        mediu = "replay" if prov == "replay" else "shadow"
        base = lambda sy, sens, t, v, aux, ales: (mediu, int(T), a, model, sy, int(sens), int(h), desk, rol, t, float(v),
                                                  None if aux is None else float(aux), int(ales), self.acum)
        if tip == "cost":
            return [base(sy, 0, "estimare", v, None, 0) for sy, v in zip(sym, s)]
        if tip == "regim":
            prag = self.modele.get(("prag", h), {}).get(desk)
            if prag is None:
                return []
            return [base("*", 0, "prob", float(s[0]), prag, 0)]
        if tip == "prob":
            sens = 1 if rol == "R09" else -1
            o = np.argsort(-s)
            alese = {int(i) for i in o[:2] if s[i] >= 0.55}
            r = [base(sy, sens, "prob", v, None, int(i in alese)) for i, (sy, v) in enumerate(zip(sym, s))]
            if not alese:
                r.append(base("-", 0, "abtinere", 0.0, None, 0))
            return r
        # selecție: cele mai bune k pe LONG și k pe SHORT din universul eligibil al biroului, înghețat la T
        n = len(sym)
        act = np.flatnonzero(s != 0) if rol == "R06" else np.arange(n)
        r = []
        if len(act):
            o = act[np.argsort(-s[act])]
            if n >= 2 and len(o) >= 2:
                k = 2 if len(o) >= 4 else 1
                r += [base(sym[i], 1, "idee", s[i], None, 1) for i in o[:k] if s[i] > np.median(s)]
                r += [base(sym[i], -1, "idee", s[i], None, 1) for i in o[-k:] if s[i] < np.median(s)]
            else:
                i = o[0]
                if s[i] != 0:
                    r.append(base(sym[i], 1 if s[i] > 0 else -1, "idee", s[i], None, 1))
        if not r:
            r.append(base("-", 0, "abtinere", 0.0, None, 0))
        return r

    # -- scorul barelor maturizate (idempotent; o etichetă întârziată intră o singură dată, cu revizie)
    def scoreaza(self, E, pana_la: int, fortat=()):
        """`fortat`: barele ale căror etichete s-au schimbat (sosite târziu sau corectate de sursă) — se rescorează chiar
        dacă scorul lor era închis (complete / expired_missing); scorul de la prima închidere rămâne în `valoare_0`."""
        exp = REGULI["expirare_eticheta_h"] * H
        r = self.con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'scor_de_la'").fetchone()
        de_la = int(r[0]) if r else 0
        fortat = sorted({int(t) for t in fortat})
        col = "ts, analyst_id, model, h, symbol, sens, rol, tip, valoare, aux, ales, desk"
        F = pd.read_sql(f"SELECT {col} FROM acad_prognoze WHERE ts >= ? AND ts + h * ? <= ?", self.con, params=(de_la, H, int(pana_la)))
        vechi = [t for t in fortat if t < de_la]
        for i in range(0, len(vechi), 400):
            bl = vechi[i:i + 400]
            F = pd.concat([F, pd.read_sql(f"SELECT {col} FROM acad_prognoze WHERE ts IN ({','.join('?' * len(bl))}) AND ts + h * ? <= ?",
                                          self.con, params=(*bl, H, int(pana_la)))], ignore_index=True)
        if F.empty:
            return 0
        V = pd.read_sql("SELECT analyst_id, model, h, ts, stare, n_etichete, rev, valoare AS val_v FROM acad_scor WHERE ts >= ?",
                        self.con, params=(min(de_la, vechi[0]) if vechi else de_la,))
        PR = pd.read_sql("SELECT ts, h, provenienta AS prov FROM acad_emiteri WHERE ts >= ?", self.con, params=(int(F["ts"].min()),))
        cheie = ["analyst_id", "model", "h", "ts"]
        F = F.merge(E[["ts", "symbol", "h", "fund_pb", "brut_pb", "net_long_pb", "net_short_pb", "cost_pb"]], on=["ts", "symbol", "h"], how="left")
        F["are"] = F["net_long_pb"].notna()
        real = F["symbol"] != "-"
        y_l, y_s = (F["net_long_pb"] > 0).astype(float), (F["net_short_pb"] > 0).astype(float)
        net_sens = np.where(F["sens"] > 0, F["net_long_pb"], F["net_short_pb"])
        F["m"] = np.select(
            [F["rol"] == "R04", F["rol"] == "R05", F["rol"] == "R09", F["rol"] == "R10"],
            [-(F["valoare"] - F["cost_pb"]).abs(), -(F["valoare"] - F["fund_pb"]).abs(), -(F["valoare"] - y_l) ** 2, -(F["valoare"] - y_s) ** 2],
            default=net_sens)
        F["x"] = np.select(
            [F["rol"] == "R04", F["rol"] == "R05", (F["rol"] == "R09") & (F["ales"] == 1), (F["rol"] == "R10") & (F["ales"] == 1)],
            [F["valoare"] - F["cost_pb"], F["valoare"] - F["fund_pb"], F["net_long_pb"], F["net_short_pb"]], default=np.nan)
        F.loc[~F["are"], ["m", "x"]] = np.nan
        G = F[real & (F["rol"] != "R08")].groupby(cheie).agg(npr=("symbol", "size"), net=("are", "sum"), val=("m", "mean"), aux=("x", "mean"))
        A = F[~real & (F["rol"] != "R08")].groupby(cheie).size().rename("abt")      # abținerea: cash, valoare 0
        G = G.join(A, how="outer")
        G[["npr", "net"]] = G[["npr", "net"]].fillna(0).astype(int)
        G.loc[G["npr"] == 0, "val"] = 0.0
        G.loc[(G["aux"].isna()) & G.index.get_level_values("analyst_id").str.contains("-R09|-R10") & (G["net"] > 0), "aux"] = 0.0
        # regimul: eticheta de stres a biroului, pe instrumentele eligibile ale barei (cele pentru care R04 a estimat costul)
        R8 = F[F["rol"] == "R08"]
        if len(R8):
            el = F[(F["rol"] == "R04") & (F["model"] == "ctl")][["ts", "desk", "symbol", "h"]]
            eb = el.merge(E[["ts", "symbol", "h", "brut_pb"]], on=["ts", "symbol", "h"], how="left")
            eb["ab"] = eb["brut_pb"].abs()
            gb = eb.groupby(["ts", "desk", "h"]).agg(n=("symbol", "size"), k=("ab", "count"), mab=("ab", "mean")).reset_index()
            R8 = R8.merge(gb, on=["ts", "desk", "h"], how="left")
            ok = (R8["k"].fillna(0) >= np.maximum(1, R8["n"].fillna(1) // 2)) & (R8["k"].fillna(0) > 0)
            y = (R8["mab"] > R8["aux"]).astype(float)
            g8 = pd.DataFrame({"npr": 1, "net": ok.astype(int).to_numpy(), "val": np.where(ok, -(R8["valoare"] - y) ** 2, np.nan),
                               "aux": np.where(ok, y, np.nan), "abt": np.nan},
                              index=pd.MultiIndex.from_frame(R8[cheie]))
            G = pd.concat([G, g8])
        G = G.reset_index()
        varsta = self.acum - (G["ts"] + G["h"] * H)
        G["stare"] = np.where((G["net"] >= G["npr"]) & G["val"].notna(), "complete",
                     np.where((varsta > exp) & (pana_la >= self.acum - H), "expired_missing",
                     np.where((G["net"] > 0) & G["val"].notna(), "partial", "pending")))
        G = G.merge(V, on=cheie, how="left", suffixes=("", "_v")).merge(PR, on=["ts", "h"], how="left")
        G.loc[G["stare"] == "pending", "val"] = np.nan
        la_fel = (G["stare_v"] == G["stare"]) & (G["n_etichete"] == G["net"]) & \
                 ((G["val_v"].isna() & G["val"].isna()) | ((G["val_v"] - G["val"]).abs() < 1e-9))
        W = G[~la_fel]                                              # o corecție fără rânduri noi schimbă valoarea -> o revizie
        rows = [(a, m, int(h), int(ts), None if v != v else float(v), None if x != x else float(x), int(npr), int(net), st,
                 0 if rv != rv else int(rv) + 1, self.acum)
                for a, m, h, ts, v, x, npr, net, st, rv in zip(W["analyst_id"], W["model"], W["h"], W["ts"], W["val"], W["aux"], W["npr"],
                                                               W["net"], W["stare"], W["rev"])]
        self.con.executemany("INSERT OR REPLACE INTO acad_scor VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        Z = W[W["stare"].isin(["complete", "expired_missing"]) & W["val"].notna()]
        self.con.executemany("INSERT OR IGNORE INTO acad_scor_0 VALUES (?,?,?,?,?,?,?)",
                             [(a, m, int(h), int(ts), float(v), pv, self.acum) for a, m, h, ts, v, pv in
                              zip(Z["analyst_id"], Z["model"], Z["h"], Z["ts"], Z["val"], Z["prov"])])
        # de unde reluăm data viitoare: prima bară care mai are ceva nefinal sau nematurizat
        nef = G[~G["stare"].isin(["complete", "expired_missing"]) & (G["ts"] >= de_la)]["ts"]
        r = self.con.execute("SELECT MIN(ts) FROM acad_prognoze WHERE ts >= ? AND ts + h * ? > ?", (de_la, H, int(pana_la))).fetchone()
        cand = [int(nef.min())] if len(nef) else []
        if r and r[0] is not None:
            cand.append(int(r[0]))
        if cand:
            self.con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('scor_de_la', ?, ?)", (str(min(cand)), self.acum))
        return len(rows)

    # -- examenul: candidat − martor, verdict, ipoteza următoare
    def examineaza(self, T):
        S = pd.read_sql("SELECT s.analyst_id, s.model, s.ts, s.valoare FROM acad_scor s WHERE s.h = ? AND s.stare = 'complete' AND s.ts <= ?",
                        self.con, params=(H_PRINCIPAL, int(T)))
        if S.empty:
            return 0
        tr = pd.read_sql("SELECT trial_id, analyst_id, desk, rol, model, generatie, stare FROM acad_trials", self.con)
        n_inc = tr.groupby("analyst_id").size().to_dict()
        schimbari = 0
        piv = {a: g.pivot(index="ts", columns="model", values="valoare") for a, g in S.groupby("analyst_id")}
        for a, ta in tr.groupby("analyst_id"):
            if self.con.in_transaction:
                self.con.commit()  # nu rezervăm scrierea în timpul analizei următorului rol
            W = piv.get(a)
            desk, rol = a.split("-")
            if W is not None and rol == "R10":                      # reperul SHORT: prevalența din antrenare, nu inversarea LONG
                W = W.drop(columns=["ctl"], errors="ignore").rename(columns={"ctl-prev": "ctl"})
            if W is None or "ctl" not in W:
                continue
            tip = ROLURI[rol][1]
            marja = REGULI["marja"]["selectie" if tip == "selectie" else "cost" if tip == "cost" else "prob"]
            rez = {}
            for _, t in ta[ta["stare"] == "in_examinare"].iterrows():
                if t["model"] not in W:
                    continue
                d = (W[t["model"]] - W["ctl"]).dropna()
                if d.empty:
                    continue
                zi = pd.Series(d.to_numpy(), index=(d.index // ZI)).groupby(level=0).mean()
                r = {"bare": int(len(d)), "zile": int(len(zi)), "candidat": float(W[t["model"]].reindex(d.index).mean()),
                     "martor": float(W["ctl"].reindex(d.index).mean()), "diferenta": float(d.mean()),
                     "de_la": int(d.index.min()), "pana_la": int(d.index.max()), "incercari": int(n_inc.get(a, 1)), "marja": marja}
                if len(d) >= 12:                                    # diagnostic: semnul diferenței în cele două jumătăți
                    k = len(d) // 2
                    r["jumatati"] = [float(d.iloc[:k].mean()), float(d.iloc[k:].mean())]
                if r["zile"] >= REGULI["min_zile_promovare"]:
                    rng = np.random.default_rng(int(t["trial_id"][:6], 16))
                    z = zi.to_numpy()
                    b = rng.choice(z, size=(4000, len(z)), replace=True).mean(axis=1)
                    al = REGULI["alfa"] / max(1, r["incercari"])
                    r["limita_jos"], r["limita_sus"] = float(np.quantile(b, al)), float(np.quantile(b, 1 - al))
                rez[t["trial_id"]] = (t, r)
            # campionul de cercetare rămâne urmărit pe date noi; la degradare (sub martor pe ≥ 48 de bare de după promovare) e retras
            for _, t in ta[ta["stare"] == "promovat_cercetare"].iterrows():
                dts = self.con.execute("SELECT decizie_ts FROM acad_trials WHERE trial_id = ?", (t["trial_id"],)).fetchone()[0] or 0
                if t["model"] in W:
                    d = (W[t["model"]] - W["ctl"]).dropna()
                    d = d[d.index > dts]
                    if len(d) >= REGULI["min_bare_verdict_provizoriu"] and d.mean() < 0:
                        self.con.execute("UPDATE acad_trials SET stare = 'regresie', decizie = ?, decizie_ts = ? WHERE trial_id = ?",
                                         (f"după promovare: {d.mean():+.2f} față de martor pe {len(d)} bare noi", int(T), t["trial_id"]))
                        self._ev(T, "regresie", a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: campionul {t['model']} a regresat pe date noi și a fost retras")
                        schimbari += 1
            if not rez:
                continue
            cel_mai_bun = max(rez.values(), key=lambda x: x[1]["diferenta"])[0]["trial_id"]
            for tid, (t, r) in rez.items():
                dec = None
                if "limita_jos" in r and r["limita_jos"] > marja:
                    dec = ("promovat_cercetare", "bate martorul peste marjă, cu limita inferioară corectată peste prag")
                elif "limita_sus" in r and r["limita_sus"] < 0:
                    dec = ("respins", "sub martor, cu limita superioară sub zero")
                elif r["bare"] >= REGULI["min_bare_verdict_provizoriu"] and r["diferenta"] < 0 and (tid != cel_mai_bun or len(rez) == 1):
                    dec = ("retras", f"sub martor după {r['bare']} bare ({r['zile']} zile): {r['diferenta']:+.2f}; dovezi insuficiente pentru un verdict statistic")
                r["verdict"] = dec[0] if dec else ("dovezi_insuficiente" if r["bare"] >= REGULI["min_bare_verdict_provizoriu"] else "in_examinare")
                self.con.execute("UPDATE acad_trials SET rezultat = ? WHERE trial_id = ?", (json.dumps(r), tid))
                if dec:
                    self.con.execute("UPDATE acad_trials SET stare = ?, decizie = ?, decizie_ts = ? WHERE trial_id = ?", (dec[0], dec[1], int(T), tid))
                    self._ev(T, dec[0], a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: {t['model']} {dec[0].replace('_', ' ')} — candidat "
                                           f"{r['candidat']:+.2f}, martor {r['martor']:+.2f}, diferență {r['diferenta']:+.2f} pe {r['bare']} bare / {r['zile']} zile")
                    schimbari += 1
            # ipoteza următoare: un loc liber și variante neîncercate; baza = cea mai bună dintre comun/birou
            ta2 = pd.read_sql("SELECT model, stare, generatie, trial_id, rezultat FROM acad_trials WHERE analyst_id = ? ORDER BY generatie,trial_id", self.con, params=(a,))
            activi = int((ta2["stare"] == "in_examinare").sum())
            esuate = ta2[ta2["stare"].isin(["retras", "respins"])]
            if esuate.empty:   # examen-2: fără nicio retragere, pornim de la candidatul cel mai slab care are deja destule bare măsurate
                masurati = [(json.loads(x), i) for i, x in zip(ta2.index, ta2["rezultat"]) if isinstance(x, str) and x]
                masurati = [(r_["diferenta"], i) for r_, i in masurati if r_.get("bare", 0) >= REGULI["min_bare_ipoteza_noua"]]
                esuate = ta2.loc[[min(masurati)[1]]] if masurati else esuate
            if activi < REGULI["max_candidati_activi"] and not esuate.empty:
                incercate = {v for m in ta2["model"] for v in m.split("-")[2:]}
                ult = esuate.iloc[-1]
                ru = json.loads(ult["rezultat"]) if ult["rezultat"] else {}
                ordine = list(VARIANTE)
                jm = ru.get("jumatati")
                if not (jm and jm[0] * jm[1] < 0):                  # fără inversare măsurată: întâi regularizarea
                    ordine = [v for v in VARIANTE if v[0] in ("tare", "slab")] + [v for v in VARIANTE if v[0] not in ("tare", "slab")]
                if len(incercate) >= 3 and ru.get("diferenta", 0) < 0:
                    # După eșecuri repetate, testăm forma răspunsului înaintea altor ferestre.
                    ordine.sort(key=lambda v: v[0] not in ("asimetrie", "interactiuni"))
                urm = next((v for v in ordine if v[0] not in incercate), None)
                # [AI] A2: întâi ipoteza care atacă eroarea MĂSURATĂ a candidatului retras (dacă există și n-a fost încercată)
                diag = None
                epuizat = self.con.execute("SELECT 1 FROM acad_evenimente WHERE tip = 'variante_epuizate' AND analyst_id = ?", (a,)).fetchone()
                if any(v[0] not in incercate for v in VARIANTE_A2) and not (urm is None and epuizat):
                    diag = self._diagnostic_a2(a, desk, rol, ult["model"], T, int(ru.get("de_la") or 0))
                    if diag and diag["ipoteza"] not in incercate:
                        urm = next(v for v in VARIANTE_A2 if v[0] == diag["ipoteza"])
                if urm:
                    g1 = {m: json.loads(x)["diferenta"] for m, x in zip(ta2["model"], ta2["rezultat"]) if x and m.endswith("-g1")}
                    baza = max(g1, key=g1.get).split("-")[0] if g1 else "comun"
                    gen = int(ta2["generatie"].max()) + 1
                    motiv = (f"eroarea măsurată la {ult['model']}: diferența față de martor {ru.get('diferenta', 0):+.2f}"
                             + (f", jumătăți {jm[0]:+.2f} / {jm[1]:+.2f}" if jm else ""))
                    if diag and urm[0] == diag["ipoteza"]:
                        motiv += "; " + diag["motiv"]
                    self._trial(desk, rol, f"{baza}-g{gen}-{urm[0]}", ult["trial_id"], gen, urm[2], motiv, T + H)
                    schimbari += 1
                elif not epuizat:
                    # [AI] A1b: toate ipotezele din VARIANTE au fost încercate și retrase → semnal pentru o ipoteză nouă (A2), o singură dată
                    self._ev(T, "variante_epuizate", a, f"{ROLURI[rol][0]} · {registry.BIROURI[desk]}: toate cele {len(VARIANTE)} variante "
                                                        f"au fost încercate ({', '.join(sorted(incercate & {v[0] for v in VARIANTE}))}); "
                                                        f"ultima: {ult['model']} — e nevoie de o ipoteză nouă dintr-o eroare măsurată")
                    schimbari += 1
        return schimbari


def _diagnostic_a2_calc(I: pd.DataFrame, desk: str) -> dict | None:
    """[AI] A2: descompunerea diferenței candidat − martor pe aceleași bare (h 6, ideile «idee», net pe mijloc după costuri):
    mișcare (sens × randament), funding (−sens × funding) și cost (restul). `I`: ts, model ('cand' / 'ctl'), sens, brut_pb,
    fund_pb, net_pb. Regula, înghețată în A2_REGULI: la acțiuni (E..), dacă diferența pe barele cu bursa mai mult închisă
    (sub prag din orizont în sesiune) e negativă și mai mică decât pe celelalte → «sesiune»; altfel, dacă costul e componenta
    cea mai negativă → «cost»; altfel nimic (rămâne ordinea fixă din VARIANTE)."""
    if I is None or I.empty:
        return None
    I = I.copy()
    I["miscare"] = I["sens"] * I["brut_pb"]
    I["funding"] = -I["sens"] * I["fund_pb"]
    I["cost"] = I["net_pb"] - I["miscare"] - I["funding"]
    pb = I.groupby(["ts", "model"])[["net_pb", "miscare", "funding", "cost"]].mean().unstack("model")
    if ("net_pb", "cand") not in pb or ("net_pb", "ctl") not in pb:
        return None
    d = pd.DataFrame({k: pb[(k, "cand")] - pb[(k, "ctl")] for k in ("net_pb", "miscare", "funding", "cost")}).dropna()
    if len(d) < A2_REGULI["min_bare"]:
        return None
    comp = {k: float(d[k].mean()) for k in ("miscare", "funding", "cost")}
    rez = {"bare": int(len(d)), "diferenta": float(d["net_pb"].mean()), **{k: round(v, 2) for k, v in comp.items()}}
    txt = (f"pe {len(d)} bare comune: mișcare {comp['miscare']:+.1f}, funding {comp['funding']:+.1f}, cost {comp['cost']:+.1f} pb/bară")
    if desk.startswith("E"):
        fs = frac_sesiune(d.index.to_numpy())
        af, de = d.loc[fs < A2_REGULI["prag_sesiune"], "net_pb"], d.loc[fs >= A2_REGULI["prag_sesiune"], "net_pb"]
        rez["afara"], rez["sesiune"] = [int(len(af)), round(float(af.mean()), 2) if len(af) else None], \
                                       [int(len(de)), round(float(de.mean()), 2) if len(de) else None]
        if len(af) >= A2_REGULI["min_bare_afara"] and af.mean() < -A2_REGULI["marja"] and (de.empty or af.mean() < de.mean()):
            return {**rez, "ipoteza": "sesiune",
                    "motiv": f"A2: {txt}; cu bursa americană mai mult închisă {af.mean():+.1f} pb/bară ({len(af)} bare), "
                             f"cu ea deschisă {de.mean() if len(de) else float('nan'):+.1f} ({len(de)} bare)"}
    if comp["cost"] < -A2_REGULI["marja"] and comp["cost"] <= min(comp.values()):
        return {**rez, "ipoteza": "cost", "motiv": f"A2: {txt}; costul e componenta cea mai negativă"}
    return None


def _semnaturi(con, E):
    """Barele ale căror etichete s-au schimbat de la ultimul pas (rânduri noi SAU valori corectate): coada de maturizare."""
    if E.empty:
        return set()
    g = E.groupby(["ts", "h"]).agg(n=("symbol", "size"), suma=("net_long_pb", "sum")).reset_index()
    vechi = {(t, h): (n, su) for t, h, n, su in con.execute("SELECT ts, h, n, suma FROM acad_etichete WHERE ts >= ?", (int(g["ts"].min()),))}
    sch = [(int(t), int(h), int(n), float(su)) for t, h, n, su in zip(g["ts"], g["h"], g["n"], g["suma"])
           if vechi.get((t, h)) is None or vechi[(t, h)][0] != n or abs(vechi[(t, h)][1] - su) > 1e-6]
    con.executemany("INSERT OR REPLACE INTO acad_etichete VALUES (?,?,?,?)", sch)
    return {x[0] for x in sch}


class _Rezervare:
    """Un singur worker pe bază: revendicare atomică (UPDATE condiționat într-o tranzacție IMMEDIATE), cu proprietar,
    generație și expirare; numai proprietarul curent reînnoiește sau eliberează."""
    EXPIRA_MS = 15 * 60_000

    def __init__(self, con):
        self.con, self.eu, self.gen = con, hashlib.sha1(f"{time.time_ns()}|{id(con)}".encode()).hexdigest()[:12], None

    def ia(self, real) -> bool:
        self.con.execute("INSERT OR IGNORE INTO acad_puls VALUES ('rezervare', 'liber', 0)")
        self.con.execute("INSERT OR IGNORE INTO acad_puls VALUES ('rezervare_gen', '0', 0)")
        self.con.commit()
        self.con.execute("BEGIN IMMEDIATE")
        cur = self.con.execute("UPDATE acad_puls SET valoare = ?, scris_la = ? WHERE cheie = 'rezervare' AND (valoare = 'liber' OR scris_la < ?)",
                               (self.eu, real, real - self.EXPIRA_MS))
        if cur.rowcount == 1:
            self.con.execute("UPDATE acad_puls SET valoare = CAST(valoare AS INTEGER) + 1, scris_la = ? WHERE cheie = 'rezervare_gen'", (real,))
            self.gen = int(self.con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'rezervare_gen'").fetchone()[0])
        self.con.commit()
        return cur.rowcount == 1

    def reinnoieste(self, real) -> bool:
        cur = self.con.execute("UPDATE acad_puls SET scris_la = ? WHERE cheie = 'rezervare' AND valoare = ?", (real, self.eu))
        return cur.rowcount == 1

    def elibereaza(self, real):
        if self.gen is not None:                    # numai dacă am deținut-o; un worker expirat nu eliberează peste succesor
            self.con.execute("UPDATE acad_puls SET valoare = 'liber', scris_la = ? WHERE cheie = 'rezervare' AND valoare = ?", (real, self.eu))
            self.con.commit()


class RezervarePierduta(RuntimeError):
    pass


def _verifica_rezervare(rz, emis_ms):
    acum = int(time.time()*1000) if emis_ms is None else int(emis_ms)
    if not rz.reinnoieste(acum):
        rz.con.rollback()
        raise RezervarePierduta("rezervarea a trecut la alt worker")
    rz.con.commit()


def _examen_istoric(ac, E, T, rz, emis_ms, rez):
    """Închide scrierea barei înaintea citirilor mari. Marcajul rămâne după o întrerupere."""
    con = ac.con
    con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('examen_in_curs',?,?)", (str(int(T)),ac.acum))
    _verifica_rezervare(rz, emis_ms)
    rez["scoruri"] += ac.scoreaza(E[E["ts"] + E["h"] * H <= T], T)
    _verifica_rezervare(rz, emis_ms)
    rez["schimbari"] += ac.examineaza(T)
    con.execute("DELETE FROM acad_puls WHERE cheie='examen_in_curs'")
    _verifica_rezervare(rz, emis_ms)


def _totaluri_analisti(con):
    # O trecere prin prognoze și una prin scoruri. Nu ținem scrierea în timpul citirilor.
    n = dict(con.execute("SELECT analyst_id, COUNT(*) FROM acad_prognoze GROUP BY analyst_id"))
    t = dict(con.execute("SELECT analyst_id, MAX(ts) FROM acad_scor WHERE stare='complete' GROUP BY analyst_id"))
    return [(t.get(a), n.get(a, 0), a) for (a,) in con.execute("SELECT analyst_id FROM acad_stare")]


def pas(db, acum_ms: int | None = None, max_bare: int = 600, emis_ms: int | None = None) -> dict:
    """Un pas al academiei: barele noi (în ordine cauzală), scorul barelor maturizate, examenul, coordonatorii de birou,
    pulsul. Idempotent. `acum_ms` = până unde se citesc datele; `emis_ms` = ceasul emiterii (implicit ceasul real; în
    teste și la reluare se injectează)."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    real = int(emis_ms if emis_ms is not None else time.time() * 1000)
    t_start = time.time()
    con = sqlite3.connect(Path(db), timeout=60)
    # [AI] rularea 31: fiecare tranzacție începe cu scrierea rezervată (BEGIN IMMEDIATE, cu așteptare). Cu BEGIN amânat, o
    # tranzacție deschisă de un executemany gol (ex. `_semnaturi` fără etichete noi) fixa instantaneul la prima citire, iar
    # prima scriere de după îl ridica la scriere: dacă motorul scrisese între timp -> „database is locked” imediat, fără
    # așteptare (SQLITE_BUSY_SNAPSHOT). Pe calculator: 0 pași compleți ai academiei între 11:05 și 12:13 UTC.
    con.isolation_level = "IMMEDIATE"
    rz = None
    try:
        migreaza(con)
        rz = _Rezervare(con)
        if not rz.ia(real):
            rz = None
            return {"sarit": "alt pas al academiei e în lucru"}
        try:
            toate = [x[0] for x in con.execute("SELECT DISTINCT ts FROM lab_scenarii_decizie WHERE ts <= ? ORDER BY ts", (acum,)).fetchall()]
        except sqlite3.OperationalError:
            toate = []
        # bara curentă: se deschide la (ultima fotografie + 1 h); universul e cel al ultimei fotografii, trăsăturile sunt
        # lumânările închise până atunci -> prognoza se scrie la începutul barei, înaintea prețului de intrare al etichetei
        extra = None
        if toate and toate[-1] + H <= acum:
            try:
                if con.execute("SELECT COUNT(*) FROM candles WHERE ts = ?", (toate[-1],)).fetchone()[0] > 0:
                    extra = toate[-1] + H
                    toate.append(extra)
            except sqlite3.OperationalError:
                pass
        facute = {x[0] for x in con.execute("SELECT ts FROM acad_bare").fetchall()}
        noi = [t for t in toate if t not in facute][:max_bare]
        rez = {"bare_noi": 0, "prognoze": 0, "scoruri": 0, "schimbari": 0, "decizii": 0}
        ac = Academie(con, real)
        def ora_curenta():
            return int(time.time()*1000) if emis_ms is None else real
        if emis_ms is None:
            ac.ceas_emitere = ora_curenta
        if toate:
            ramas = con.execute("SELECT valoare FROM acad_puls WHERE cheie='examen_in_curs'").fetchone()
            bara_restanta = int(ramas[0]) if ramas else None
            if ramas and (bara_restanta not in facute or bara_restanta > acum):
                raise ValueError("bară indisponibilă pentru reluarea examenului")
            r = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'scor_de_la'").fetchone()
            scor_de_la = int(r[0]) if r else toate[0]
            e0 = max(toate[0], min((min(noi) if noi else acum) - FEREASTRA_MAX_H * H - 2 * ZI, scor_de_la, acum - 40 * ZI))
            if ramas:
                e0 = min(e0, bara_restanta - FEREASTRA_MAX_H * H - 2 * ZI)
            E = _etichete(con, e0, acum)
            ac.cu_eticheta = set(zip(E["ts"].astype("int64"), E["h"].astype(int)))
            schimbate = _semnaturi(con, E)
            con.commit()                            # [AI] r31: scrierea etichetelor se încheie aici; panoul se citește fără blocare
            if ramas:
                _examen_istoric(ac, E, bara_restanta, rz, emis_ms, rez)
            if not noi and not schimbate and facute and not ramas:
                p0 = con.execute("SELECT valoare FROM acad_puls WHERE cheie = 'puls'").fetchone()
                # O oprire între ultima bară și publicarea bilanțului lasă o evaluare de reluat.
                if p0 and (json.loads(p0[0]).get("ultima_bara") or 0) >= toate[-1]:
                    pj = json.loads(p0[0]); pj["ultimul_pas"] = ora_curenta(); pj["durata_ms"] = int((time.time() - t_start) * 1000)
                    con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('puls', ?, ?)", (json.dumps(pj), real))
                    con.commit()
                    return {"nimic_nou": True, **rez}
            if noi:
                t0 = max(min(noi) - FEREASTRA_MAX_H * H, toate[0])
                P = _panou(con, t0, max(noi), extra if extra in noi else None)
                if len(P):
                    for desk in registry.BIROURI:                   # generația 1: modelul comun și adaptarea pe birou
                        for rol in ROLURI:
                            ac._trial(desk, rol, "comun-g1", None, 1, "modelul comun al rolului, învățat pe toate birourile", "generația 1", noi[0])
                            ac._trial(desk, rol, "birou-g1", None, 1, "modelul comun adaptat pe datele biroului", "generația 1", noi[0])
                    con.commit()                    # [13.12] lacătul de scriere nu mai rămâne ținut pe durata calculului barei
                    for T in noi:
                        rez["prognoze"] += ac._bara(P, E, T, None)
                        rez["bare_noi"] += 1
                        if ac._prov(T, H_PRINCIPAL) == "replay" and (T // H) % REANTRENARE == REANTRENARE - 1:
                            # reluare cauzală: înaintea fiecărei reantrenări, scor și examen numai cu ce era cunoscut la T
                            _examen_istoric(ac, E, T, rz, emis_ms, rez)
                            continue
                        if not rz.reinnoieste(real if emis_ms is not None else int(time.time() * 1000)):
                            con.rollback()
                            raise RezervarePierduta("rezervarea a trecut la alt worker; mă opresc fără să scriu peste el")
                        con.commit()
            rez["scoruri"] += ac.scoreaza(E, acum, fortat=schimbate)
            con.commit()                            # [13.12] scorurile scrise; examenul se calculează fără lacătul ținut
            rez["schimbari"] += ac.examineaza(acum)
            _verifica_rezervare(rz, emis_ms)
            valori = _totaluri_analisti(con)
            con.executemany("UPDATE acad_stare SET ultimul_rezultat=?, n_prognoze=? WHERE analyst_id=?", valori)
            _verifica_rezervare(rz, emis_ms)
            try:                                    # coordonatorii de birou consumă prognozele din registru; o eroare a lor nu oprește academia
                from . import coordinator
                rez["decizii"] = coordinator.pas(con, E, acum, ora_curenta(), schimbate)
            except Exception as e:                  # noqa: BLE001
                con.rollback()
                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_coordonator', ?, ?)", (repr(e)[:500], real))
            try:                                    # [AI] A1b: experimentul E1 „cost sau selecție?” pe deciziile maturizate
                from . import experiment_e1
                con.commit()
                e1 = experiment_e1.pas(con, acum)
                con.commit()
                rez["e1"] = bool(e1)
            except Exception as e:                  # noqa: BLE001
                con.rollback()
                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_e1', ?, ?)", (repr(e)[:500], real))
            try:                                    # [AI] N4: experimentul C01 (regulă / învățat / ablații pe rol / familie / duplicat)
                from . import experiment_c01
                con.commit()
                c01 = experiment_c01.pas(con, acum)
                con.commit()
                rez["c01"] = bool(c01)
            except Exception as e:                  # noqa: BLE001
                con.rollback()
                con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare_c01', ?, ?)", (repr(e)[:500], real))
        rez["durata_ms"] = int((time.time() - t_start) * 1000)
        ult = toate[-1] if toate else None
        final = ora_curenta()
        puls = {"ultimul_pas": final, "ultimul_pas_complet": final, "durata_ms": rez["durata_ms"], "ultima_bara": ult, "bare_noi": rez["bare_noi"],
                "urmatoarea_bara": (ult + H) if ult else None, "generatie_rezervare": rz.gen,
                "urmatoarea_reantrenare": ((ult // (REANTRENARE * H)) + 1) * REANTRENARE * H if ult else None, "versiune": VERSIUNE}
        con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('puls', ?, ?)", (json.dumps(puls), real))
        con.commit()
        return rez
    except RezervarePierduta:
        rz = None
        raise
    except Exception as e:                           # noqa: BLE001
        try:
            con.rollback()
            con.execute("INSERT OR REPLACE INTO acad_puls VALUES ('eroare', ?, ?)", (repr(e)[:500], real))
            con.commit()
        except Exception:                            # noqa: BLE001
            pass
        raise
    finally:
        try:
            if rz is not None:
                rz.elibereaza(real)
        finally:
            con.close()
