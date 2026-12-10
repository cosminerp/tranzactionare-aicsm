"""M12 [AI] Rețeaua de levier (cerută de Cosmin, 10.12.2026 08:28): „neuroni care să știe ce levier să aplice;
fiecare tranzacție are datele ei; o rețea specială pentru asta”.

Pasul (a), ÎN UMBRĂ: nu schimbă nicio mărime, tranzacție sau limită.
- Nu prezice direcția, ci CÂT să se intre: un multiplicator al riscului pe tranzacție (1 = riscul normal de 1%,
  0 = „nu intra”), tăiat la [0; 3]. Levierul global al lui Cosmin (3×) rămâne plafonul, aplicat de RiskGate.
- Exemplele: scenariile virtuale ale laboratorului (M3, `lab_scenarii` + `lab_scenarii_decizie`): fiecare piață ×
  fiecare bară × LONG/SHORT, după toate costurile, pe mijlocul cotației, la 6 h. Intrările sunt numai cele cunoscute la
  bara deciziei: semnalele vocilor, ansamblul, rangul, rețeaua orară, acordul vocilor cu latura, spreadul, volatilitatea
  pe 24 h, randamentul pe 24 h al pieței și al BTC, fundingul cunoscut, ora, clasa, latura.
- Ținta: rezultatul net în unități de risc, r = net_pb / (vol24 × √6) (pierderea „normală” pe 6 h = 1 R).
- Rețeaua: același mecanism ca rețeaua care crește singură (`neuronal.Retea`): la fiecare pas reînvață, apoi încearcă
  un neuron nou față de un MARTOR antrenat la fel de mult; neuronul rămâne doar dacă creșterea pe date nevăzute e mai
  bună.
- Multiplicatorul = Kelly fracționat: m = KELLY × μ̂ / σ̂² / RISC_BAZA, tăiat la [0; 3], unde μ̂ e câștigul așteptat
  (în R), σ̂² abaterea pătratică pe antrenare, RISC_BAZA = 1% (riscul de acum la m = 1). Fără avantaj, m ≈ 0: e un
  rezultat, nu un defect.
- Criteriul (creștere pe date nevăzute): G = media log(1 + RISC_BAZA × m × r), comparată cu mărimea fixă (m = 1) și
  cu mărimea aleatoare în aceleași limite (aceleași m, amestecate între aceleași tranzacții).
- Fiecare multiplicator se scrie în `levier_umbra` la bara deciziei și se verifică după închiderea scenariului.
Fără viitor: antrenarea se oprește cu 7 bare (o etichetă + o bară) înaintea validării; prezicerile live folosesc doar
rândurile `lab_scenarii_decizie` (scrise la decizie), iar rezultatul vine abia când există `lab_scenarii` la 6 h.
"""
from __future__ import annotations

import pickle
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
ORIZONT = 6
PURJARE_BARE = ORIZONT + 1
KELLY = 0.25
RISC_BAZA = 0.01
MULT_MAX = 3.0
R_MAX = 5.0
ZILE_ISTORIC = 30
FRACTIE_VALIDARE = 0.25
MIN_ANTR, MIN_VAL = 2000, 500
CASTIG_MIN = 1e-6               # creșterea log pe tranzacție cu care trebuie să câștige neuronul nou
NEURONI_MAX = 64
PASI_NOU, PASI_PAS, PASI_NEURON = 400, 60, 120   # pași Adam (loturi de neuronal.LOT): puține exemple → mai multe epoci
SPREAD_MAX = 0.01               # doar piețele tranzacționabile (spread < 1%)
VOCI = ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric"]
INTRARI = ["s_ansamblu", "s_rang", "s_retea"] + [f"s_{v}" for v in VOCI] + \
          ["acord", "latura", "spread_pb", "vol24_pb", "s_r24", "s_btc_r24", "s_fund_pb", "ora_sin", "ora_cos",
           "actiuni", "traditional"]
FISIER = "levier.pkl"
SCHEMA = """
CREATE TABLE IF NOT EXISTS levier_umbra (ts INTEGER, symbol TEXT, latura INTEGER, mult REAL, mu_r REAL, risc_pb REAL,
  executat INTEGER, realizat_pb REAL, realizat_r REAL, PRIMARY KEY (ts, symbol, latura)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS levier_istoric (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER,
  g_validare REAL, g_fix REAL, g_aleator REAL, mult_mediu REAL, intra_pct REAL, randuri INTEGER, randuri_val INTEGER,
  secunde REAL);
"""
_lacat = threading.Lock()


def _clasa(sym: str) -> str:
    try:
        from .exchange import asset_class
        return asset_class(str(sym).split("/")[0])
    except Exception:
        return "crypto"


def multiplicator(mu_r, sigma2) -> np.ndarray:
    """Kelly fracționat în unități de risc: m = KELLY × μ̂ / σ̂² / RISC_BAZA, tăiat la [0; MULT_MAX]."""
    mu = np.asarray(mu_r, float)
    s2 = max(float(sigma2), 1e-6)
    return np.clip(KELLY * mu / s2 / RISC_BAZA, 0.0, MULT_MAX)


def crestere(m, r) -> float:
    """Creșterea logaritmică medie pe tranzacție, cu RISC_BAZA × m din capital pe 1 R."""
    m, r = np.asarray(m, float), np.asarray(r, float)
    if not len(r):
        return float("nan")
    return float(np.mean(np.log1p(np.clip(RISC_BAZA * m * r, -0.99, None))))


def _date(db: Path, acum_ms: int, zile: int = ZILE_ISTORIC, decizii_pana_la: int | None = None):
    """Scenariile cu decizia lor + trăsăturile din lumânări, doar din trecut. Rezultatele (scenariile încheiate la 6 h)
    sunt doar cele cunoscute la `acum_ms`; deciziile (fără rezultat) pot merge până la `decizii_pana_la`."""
    dec_max = int(max(acum_ms, decizii_pana_la or acum_ms))
    con = sqlite3.connect(Path(db), timeout=30)
    try:
        t0 = acum_ms - zile * 86_400_000
        if not con.execute("SELECT name FROM sqlite_master WHERE name='lab_scenarii_decizie'").fetchone():
            return pd.DataFrame()
        d = pd.read_sql("SELECT * FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?", con, params=(t0, dec_max))
        if d.empty:
            return d
        s = pd.read_sql("SELECT ts, symbol, sp0, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? "
                        "AND ts + ? <= ?", con, params=(ORIZONT, t0, ORIZONT * H, acum_ms))
        c = pd.read_sql("SELECT symbol, ts, c, v FROM candles WHERE ts >= ? AND ts <= ?", con,
                        params=(t0 - 30 * H, dec_max))
        f = pd.read_sql("SELECT symbol, ts, rate FROM funding WHERE ts >= ? AND ts <= ?", con,
                        params=(t0 - 30 * H, dec_max + H))
        sp = pd.read_sql("SELECT symbol, ts, spread FROM inregistrari WHERE ts >= ? AND ts <= ?", con,
                         params=(t0 - 6 * H, dec_max + H))
    finally:
        con.close()
    d = d.merge(s, on=["ts", "symbol"], how="left")
    if c.empty:
        return pd.DataFrame()
    C = c.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last").sort_index()
    V = c.pivot_table(index="ts", columns="symbol", values="v", aggfunc="last").sort_index()
    lr = np.log(C).diff()
    vol = lr.rolling(24, min_periods=12).std()
    r24 = np.log(C).diff(24)
    usd = (V * C).rolling(24, min_periods=12).sum()
    btc = next((x for x in C.columns if str(x).startswith(("BTC/", "XBT/"))), None)

    def _ia(W, col):
        st = W.stack(future_stack=True).rename(col).reset_index()
        st.columns = ["ts", "symbol", col]
        return st
    for W, col in ((vol, "vol24"), (r24, "r24"), (usd, "usd24")):
        d = d.merge(_ia(W, col), on=["ts", "symbol"], how="left")
    d["btc_r24"] = d["ts"].map(r24[btc]) if btc is not None else 0.0
    d["_t"] = (d["ts"] + H).astype(np.int64)  # la închiderea barei deciziei
    d = d.sort_values("_t")
    if not f.empty:  # ultima rată de funding cunoscută (eticheta funding = bară + 1 h)
        f = f.rename(columns={"ts": "_t"}).astype({"_t": np.int64}).sort_values("_t")
        d = pd.merge_asof(d, f, on="_t", by="symbol", direction="backward")
    else:
        d["rate"] = 0.0
    if not sp.empty:  # spreadul cotat la închiderea barei (aceeași sursă la antrenare și live), cel mult 3 h vechi
        sp = sp.rename(columns={"ts": "_t", "spread": "sp_live"}).astype({"_t": np.int64}).sort_values("_t")
        d = pd.merge_asof(d, sp, on="_t", by="symbol", direction="backward", tolerance=3 * H)
    else:
        d["sp_live"] = np.nan
    d["sp0"] = d["sp_live"].fillna(d["sp0"])
    return d.drop(columns="_t").sort_values(["ts", "symbol"]).reset_index(drop=True)


def trasaturi(d: pd.DataFrame):
    """Câte două rânduri pe scenariu (LONG +1, SHORT −1). Întoarce X, r (în R; NaN dacă nu e încheiat), ts, sym, latura,
    net_pb, risc_pb, executat."""
    if d.empty:
        z = np.zeros((0, len(INTRARI)))
        return z, np.zeros(0), np.zeros(0, np.int64), np.zeros(0, object), np.zeros(0), np.zeros(0), np.zeros(0), np.zeros(0)
    d = d[np.isfinite(d["vol24"].astype(float)) & (d["vol24"] > 0) & np.isfinite(d["sp0"].astype(float))
          & (d["sp0"] < SPREAD_MAX)].copy()
    rows = []
    for s in (1, -1):
        e = pd.DataFrame(index=d.index)
        for k in ["ansamblu", "rang", "retea"] + VOCI:
            e[f"s_{k}"] = s * d[k].astype(float).fillna(0.0)
        e["acord"] = sum((np.sign(d[v].astype(float).fillna(0.0)) == s).astype(float) for v in VOCI) / len(VOCI)
        e["latura"] = float(s)
        e["spread_pb"] = d["sp0"].astype(float) * 1e4
        e["vol24_pb"] = d["vol24"].astype(float) * 1e4
        e["s_r24"] = s * d["r24"].astype(float).fillna(0.0) * 1e4
        e["s_btc_r24"] = s * d["btc_r24"].astype(float).fillna(0.0) * 1e4
        e["s_fund_pb"] = s * d["rate"].astype(float).fillna(0.0) * 1e4
        ora = pd.to_datetime(d["ts"], unit="ms", utc=True).dt.hour
        e["ora_sin"], e["ora_cos"] = np.sin(2 * np.pi * ora / 24), np.cos(2 * np.pi * ora / 24)
        cl = d["symbol"].map(_clasa)
        e["actiuni"], e["traditional"] = (cl == "actiuni").astype(float), (cl == "traditional").astype(float)
        net = d["net_long_pb" if s == 1 else "net_short_pb"].astype(float)
        risc = d["vol24"].astype(float) * 1e4 * np.sqrt(ORIZONT)
        e["_r"] = np.clip(net / risc, -R_MAX, R_MAX)
        e["_net"], e["_risc"] = net, risc
        e["_ts"], e["_sym"] = d["ts"].astype(np.int64), d["symbol"]
        e["_exec"] = (d["exec_latura"].fillna(0).astype(int) == s).astype(int)
        rows.append(e)
    e = pd.concat(rows, ignore_index=True).sort_values(["_ts", "_sym", "latura"]).reset_index(drop=True)
    X = e[INTRARI].to_numpy(float)
    X = np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
    return (X, e["_r"].to_numpy(float), e["_ts"].to_numpy(np.int64), e["_sym"].to_numpy(object),
            e["latura"].to_numpy(float), e["_net"].to_numpy(float), e["_risc"].to_numpy(float), e["_exec"].to_numpy(int))


def _aleator(m, r, n: int = 200, seed: int = 7) -> tuple[float, float]:
    """Mărimea aleatoare în aceleași limite: aceleași multiplicatoare, amestecate între aceleași tranzacții.
    Întoarce (creșterea medie a extragerilor, percentila rețelei între extrageri)."""
    rng = np.random.default_rng(seed)
    g_net = crestere(m, r)
    g = np.array([crestere(rng.permutation(m), r) for _ in range(n)])
    return float(np.mean(g)), float((g < g_net).mean() * 100)


def pas(db: Path, data_dir: Path, spune=None, acum_ms: int | None = None) -> dict:
    """Un pas orar în umbră: reînvață, încearcă un neuron (față de martor), scrie multiplicatorii barei noi, verifică
    multiplicatorii vechi. Nu aruncă erori în afară și nu schimbă nicio decizie."""
    from .neuronal import Retea
    if not _lacat.acquire(blocking=False):
        return {"sarit": "pasul anterior încă rulează"}
    t0 = time.time()
    try:
        acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
        verificate = verifica(db)
        bare_noi = _bare_de_scris(db, acum)
        if not bare_noi:
            return {"sarit": "nicio bară nouă de decizie (M3)", "verificate_acum": verificate, "live": raport(db)}
        # fără viitor: modelul pentru barele noi știe doar ce se știa la decizia celei mai vechi dintre ele
        acum_eff = min(acum, int(min(bare_noi)) + H)
        d = _date(db, acum_eff, decizii_pana_la=max(bare_noi))
        if d.empty:
            return {"sarit": "nu există încă scenarii (M3)"}
        X, r, ts, sym, lat, net_pb, risc_pb, ex = trasaturi(d)
        cunoscut = np.isfinite(r)
        if cunoscut.sum() < MIN_ANTR + MIN_VAL:
            return {"sarit": f"prea puține scenarii încheiate ({int(cunoscut.sum())})"}
        bare = np.unique(ts[cunoscut])
        prag = bare[int(len(bare) * (1 - FRACTIE_VALIDARE))]
        antr = cunoscut & (ts < prag - PURJARE_BARE * H)
        val = cunoscut & (ts >= prag)
        if antr.sum() < MIN_ANTR or val.sum() < MIN_VAL:
            return {"sarit": "prea puține rânduri de antrenare/validare"}
        fisier = Path(data_dir) / FISIER
        net, s2 = None, None
        if fisier.exists():
            try:
                st = pickle.loads(fisier.read_bytes())
                net, s2 = st["retea"], st["sigma2"]
                if net.W.shape[0] != X.shape[1]:
                    net = None
            except Exception:
                net = None
        nou = net is None
        if nou:
            net = Retea(X.shape[1], seed=11)
        from .neuronal import LOT
        loturi = max(1, int(np.ceil(antr.sum() / LOT)))

        def ep(pasi):
            return int(max(2, np.ceil(pasi / loturi)))
        net.mu, net.sd = X[antr].mean(axis=0), X[antr].std(axis=0) + 1e-9
        net.invata(X[antr], r[antr], ep(PASI_NOU if nou else PASI_PAS))

        def _g(n):
            s2n = float(np.mean((n.prezice(X[antr]) - r[antr]) ** 2))
            return crestere(multiplicator(n.prezice(X[val]), s2n), r[val]), s2n
        g0, s2 = _g(net)
        acceptat = 0
        incercari = net.incercari
        if net.neuroni < NEURONI_MAX:
            martor = net.copie()
            martor.invata(X[antr], r[antr], ep(PASI_NEURON))
            gm, s2m = _g(martor)
            cand = net.copie()
            cand.adauga_neuron()
            cand.invata(X[antr], r[antr], ep(PASI_NEURON))
            g1, s21 = _g(cand)
            incercari += 1
            if np.isfinite(gm) and (not np.isfinite(g0) or gm >= g0):
                net, g0, s2 = martor, gm, s2m      # antrenamentul în plus a ajutat: îl păstrăm, fără neuron
            if np.isfinite(g1) and (not np.isfinite(g0) or g1 > g0 + CASTIG_MIN):
                net, g0, s2, acceptat = cand, g1, s21, 1
        net.incercari = incercari
        net._adam = None
        tmp = fisier.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"retea": net, "sigma2": s2}))
        tmp.replace(fisier)
        m_val = multiplicator(net.prezice(X[val]), s2)
        g_fix = crestere(np.ones(int(val.sum())), r[val])
        g_al, _ = _aleator(m_val, r[val])
        # multiplicatorii barei celei mai noi (decizia scrisă de laborator), apoi verificarea celor vechi
        ultim = int(max(bare_noi))
        acumX = np.isin(ts, np.asarray(bare_noi, np.int64)) & ~cunoscut
        mu_now = net.prezice(X[acumX])
        m_now = multiplicator(mu_now, s2)
        con = sqlite3.connect(Path(db), timeout=30)
        try:
            con.executescript(SCHEMA)
            con.executemany("INSERT OR IGNORE INTO levier_umbra (ts, symbol, latura, mult, mu_r, risc_pb, executat) "
                            "VALUES (?,?,?,?,?,?,?)",
                            [(int(t), str(a), int(b), float(m), float(u), float(k), int(e)) for t, a, b, m, u, k, e in
                             zip(ts[acumX], sym[acumX], lat[acumX], m_now, mu_now, risc_pb[acumX], ex[acumX])])
            rez = {"neuroni": net.neuroni, "incercari": net.incercari, "acceptat": acceptat,
                   "g_validare": g0, "g_fix": g_fix, "g_aleator": g_al,
                   "mult_mediu": float(np.mean(m_now)) if len(m_now) else float("nan"),
                   "intra_pct": float((m_now > 0).mean() * 100) if len(m_now) else float("nan"),
                   "randuri": int(antr.sum()), "randuri_val": int(val.sum()), "secunde": round(time.time() - t0, 1),
                   "bara": ultim, "bare_scrise": len(bare_noi), "scrise": int(acumX.sum()),
                   "date_pana_la": acum_eff, "verificate_acum": verificate}
            con.execute("INSERT OR REPLACE INTO levier_istoric VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (ultim, rez["neuroni"], rez["incercari"], acceptat, _f(g0), _f(g_fix), _f(g_al),
                         _f(rez["mult_mediu"]), _f(rez["intra_pct"]), rez["randuri"], rez["randuri_val"], rez["secunde"]))
            con.commit()
        finally:
            con.close()
        rez["live"] = raport(db)
        if spune:
            lv = rez["live"]
            live_txt = (f"live {lv['verificate']} multiplicatoare verificate: net/risc rețea {lv['retea_r']:+.3f} R "
                        f"față de fix {lv['fix_r']:+.3f} R") if lv.get("verificate") else "primele verificări live după 6 h"
            spune(f"Rețeaua de levier (în umbră, M12): {net.neuroni} neuroni "
                  f"({'neuron nou păstrat' if acceptat else 'neuronul încercat n-a ajutat, aruncat'}; {net.incercari} "
                  f"încercări); pe {int(val.sum())} scenarii nevăzute creșterea/tranzacție {g0 * 1e4:+.2f} pb, fix "
                  f"{g_fix * 1e4:+.2f}, aleator {g_al * 1e4:+.2f}; acum intră {rez['intra_pct']:.0f}% din scenarii, "
                  f"multiplicator mediu {rez['mult_mediu']:.2f}; {live_txt}.")
        return rez
    except Exception as e:  # rețeaua de levier nu are voie să oprească aplicația
        if spune:
            try:
                spune(f"Rețeaua de levier: pas sărit ({type(e).__name__}: {e})", "warn")
            except Exception:
                pass
        return {"eroare": f"{type(e).__name__}: {e}"}
    finally:
        _lacat.release()


def _bare_de_scris(db: Path, acum: int) -> list:
    """Barele de decizie ale laboratorului (M3) încă fără multiplicator: după ultima scrisă, cel mult ultimele 12."""
    con = sqlite3.connect(Path(db), timeout=30)
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE name='lab_scenarii_decizie'").fetchone():
            return []
        con.executescript(SCHEMA)
        ultima = con.execute("SELECT MAX(ts) FROM levier_umbra").fetchone()[0]
        noua = con.execute("SELECT MAX(ts) FROM lab_scenarii_decizie WHERE ts <= ?", (acum,)).fetchone()[0]
        if noua is None:
            return []
        de_la = max(int(ultima) if ultima is not None else -1, int(noua) - 12 * H)
        return [int(r[0]) for r in con.execute("SELECT DISTINCT ts FROM lab_scenarii_decizie WHERE ts > ? AND ts <= ? "
                                               "ORDER BY ts", (de_la, acum)).fetchall()]
    finally:
        con.close()


def verifica(db: Path) -> int:
    """Multiplicatoarele încă neverificate primesc rezultatul scenariului lor, când acesta există (după 6 h)."""
    con = sqlite3.connect(Path(db), timeout=30)
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE name='levier_umbra'").fetchone():
            return 0
        rows = con.execute(
            "SELECT u.ts, u.symbol, u.latura, CASE WHEN u.latura = 1 THEN s.net_long_pb ELSE s.net_short_pb END, u.risc_pb "
            "FROM levier_umbra u JOIN lab_scenarii s ON s.ts = u.ts AND s.symbol = u.symbol AND s.h = ? "
            "WHERE u.realizat_pb IS NULL", (ORIZONT,)).fetchall()
        upd = [(float(n), float(np.clip(n / k, -R_MAX, R_MAX)) if k and k > 0 else None, t, sy, la)
               for t, sy, la, n, k in rows if n is not None]
        con.executemany("UPDATE levier_umbra SET realizat_pb = ?, realizat_r = ? WHERE ts = ? AND symbol = ? AND latura = ?", upd)
        con.commit()
        return len(upd)
    finally:
        con.close()


def _scadere_max(x_ord: np.ndarray) -> float:
    if not len(x_ord):
        return 0.0
    cum = np.cumsum(x_ord)
    return float(np.max(np.maximum.accumulate(np.concatenate([[0.0], cum]))[1:] - cum))


def raport(db: Path, zile: int = 7) -> dict:
    """Multiplicatoarele verificate (live): rețeaua față de mărimea fixă și aleatoare, pe aceleași tranzacții virtuale;
    separat LONG/SHORT și pe tranzacțiile executate de contul principal (aceleași intrări, doar mărimea diferă)."""
    try:
        con = sqlite3.connect(Path(db), timeout=30)
        try:
            if not con.execute("SELECT name FROM sqlite_master WHERE name='levier_umbra'").fetchone():
                return {"verificate": 0}
            t = pd.read_sql("SELECT * FROM levier_umbra WHERE realizat_r IS NOT NULL AND ts >= "
                            "(SELECT MAX(ts) FROM levier_umbra) - ?", con, params=(zile * 86_400_000,))
        finally:
            con.close()
    except Exception:
        return {"verificate": 0}
    if t.empty:
        return {"verificate": 0}

    def _rez(g):
        m, r = g["mult"].to_numpy(float), g["realizat_r"].to_numpy(float)
        o = np.argsort(g["ts"].to_numpy())
        al, pct = _aleator(m, r, 100)
        return {"n": int(len(g)), "intra_pct": round(float((m > 0).mean() * 100), 1),
                "fix_r": round(float(np.mean(r)), 4),
                "retea_r": round(float(np.sum(m * r) / max(np.sum(m), 1e-9)), 4) if np.sum(m) > 0 else 0.0,
                "g_fix_pb": round(crestere(np.ones(len(r)), r) * 1e4, 3), "g_retea_pb": round(crestere(m, r) * 1e4, 3),
                "g_aleator_pb": round(al * 1e4, 3), "percentila_aleator": round(pct, 1),
                "scadere_max_fix_pct": round(_scadere_max(RISC_BAZA * r[o]) * 100, 2),
                "scadere_max_retea_pct": round(_scadere_max(RISC_BAZA * m[o] * r[o]) * 100, 2)}
    tot = _rez(t)
    out = {"verificate": tot["n"], "fix_r": tot["fix_r"], "retea_r": tot["retea_r"], "toate": tot,
           "long": _rez(t[t["latura"] == 1]) if (t["latura"] == 1).any() else None,
           "short": _rez(t[t["latura"] == -1]) if (t["latura"] == -1).any() else None}
    ex = t[t["executat"] == 1]
    out["executate"] = _rez(ex) if len(ex) else None
    return out


def _f(x):
    try:
        x = float(x)
        return x if np.isfinite(x) else None
    except Exception:
        return None
