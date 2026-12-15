"""CFO al companiei (K2, [CONT]): contul virtual în umbră, registrul append-only, P&L pe birou și identitățile contabile.

Contul companiei e un cont VIRTUAL de cercetare (nu e capital disponibil, nu trimite ordine, nu atinge contul demo):
  - capitalul: CAPITAL (10.000 USD virtuali), fără nicio depunere sau retragere (capital extern = zero);
  - capitalul se alocă O SINGURĂ DATĂ: un ciclu (o bară) ține pozițiile ORIZONT = 6 h, deci la orice moment sunt vii 6
    cicluri. Fiecare ciclu primește o tranșă de CAPITAL / 6; ponderile aprobate de CRO (w_cro, Σ ≤ 1) se aplică tranșei.
    Fără tranșe, cele 6 cicluri suprapuse ar folosi de până la 6 ori capitalul (pe istoricul real: în medie 2,2×, max 6,0×);
  - registrul `comp_registru` (append-only, declanșatoare SQLite): la maturizarea unei poziții (rezultatul ei în
    `comp_portofoliu.realizat_pb`, scris de evaluarea companiei din `lab_scenarii`), patru rânduri pe poziție:
        brut        mișcarea mijlocului cotației în sensul laturii (pe valoarea intrării),
        comision    comisionul de intrare + cel de ieșire (5 pb pe fiecare umplere, ca motorul de scenarii),
        spread      jumătatea de spread + alunecarea la intrare și la ieșire (restul costului, inclusiv termenii încrucișați),
        funding     fundingul pe cele 6 ore (+ = încasat de latură);
    Σ celor patru = noționalul × netul realizat (identitate verificată la fiecare ciclu, abatere ≤ 0,01 USD);
  - nimic nerealizat nu se numără drept realizat: o poziție vie are doar noționalul (marcajul intermediar nu există
    în date: scenariile au doar orizonturile 1, 6, 24 h);
  - identitățile: Σ pe birouri = total; Σ pe poziție = noțional × realizat; Σ pe ciclu = tranșa × netul ciclului din
    `comp_cicluri`; capitalul alocat ≤ capitalul; zero fluxuri externe; zero poziții duble.
Statut: IMPLEMENTAT ÎN COD, TESTAT SINTETIC (tests/test_cont_12.py), TESTAT PE REPLAY REAL (JURNAL_CONTABILITATE.md).

P1 ([CONT], 10.12, mandatul 04 §3): fiecare politică candidată (specialist-v2-h1 / h6 / h24) are contul ei virtual
INDEPENDENT, cu același capital (10.000 USD) și aceleași reguli: tranșe de CAPITAL / h (un ciclu ține pozițiile h ore),
aceleași patru tipuri (brut, comision, spread, funding), registrul append-only `comp_registru_candidati` (separat de
`comp_registru`, care rămâne numai al lui v1). CRO judecă v2 din equity-ul contului ei (`risk_control.stare_cont(model=…)`),
nu cu pierderi zero."""
from __future__ import annotations

import time

import numpy as np
import pandas as pd

H = 3_600_000
CAPITAL = 10_000.0           # contul virtual al companiei (USD virtuali), egal cu capitalul demo; nu e capital disponibil
ORIZONT = 6                  # ca company.orchestration.ORIZONT: un ciclu ține pozițiile 6 h -> 6 tranșe
MODEL = "companie-v1"
TIPURI = ("brut", "comision", "spread", "funding")
TOLERANTA_USD = 0.01

SCHEMA = """
CREATE TABLE IF NOT EXISTS comp_registru (ts INTEGER, ts_realizare INTEGER, model TEXT, desk TEXT, symbol TEXT, sens INTEGER,
  tip TEXT, pb REAL, w REAL, notional_usd REAL, suma_usd REAL, scris_la INTEGER, PRIMARY KEY (ts, model, symbol, sens, tip));
CREATE INDEX IF NOT EXISTS ix_comp_registru_real ON comp_registru(ts_realizare);
CREATE TRIGGER IF NOT EXISTS comp_registru_fara_modificare BEFORE UPDATE ON comp_registru
  BEGIN SELECT RAISE(ABORT, 'comp_registru este append-only: o corectura se scrie ca rand nou'); END;
CREATE TRIGGER IF NOT EXISTS comp_registru_fara_stergere BEFORE DELETE ON comp_registru
  BEGIN SELECT RAISE(ABORT, 'comp_registru este append-only: nu se sterge nimic'); END;
"""


SCHEMA_CANDIDATI = """
CREATE TABLE IF NOT EXISTS comp_registru_candidati (ts INTEGER, ts_realizare INTEGER, model TEXT, h INTEGER, desk TEXT,
  symbol TEXT, sens INTEGER, tip TEXT, pb REAL, w REAL, notional_usd REAL, suma_usd REAL, scris_la INTEGER,
  PRIMARY KEY (ts, model, symbol, sens, tip));
CREATE INDEX IF NOT EXISTS ix_comp_registru_cand ON comp_registru_candidati(model, ts_realizare);
CREATE TRIGGER IF NOT EXISTS comp_registru_cand_fara_modificare BEFORE UPDATE ON comp_registru_candidati
  BEGIN SELECT RAISE(ABORT, 'comp_registru_candidati este append-only: o corectura se scrie ca rand nou'); END;
CREATE TRIGGER IF NOT EXISTS comp_registru_cand_fara_stergere BEFORE DELETE ON comp_registru_candidati
  BEGIN SELECT RAISE(ABORT, 'comp_registru_candidati este append-only: nu se sterge nimic'); END;
"""


def asigura(con) -> None:
    """Migrarea schemei: DOAR pe căile de scriere (inregistreaza*). Căile de citire nu emit DDL (audit 15.12: CREATE TRIGGER
    IF NOT EXISTS pe o conexiune mode=ro a eșuat cu SQLite 3.55)."""
    con.executescript(SCHEMA)
    con.executescript(SCHEMA_CANDIDATI)


_COLOANE: dict = {}


def _gol(tabel: str, motiv: str) -> pd.DataFrame:
    """Registru gol cu coloanele schemei, fără nicio scriere în baza citită (schema e construită într-o bază în memorie)."""
    if tabel not in _COLOANE:
        import sqlite3
        m = sqlite3.connect(":memory:")
        try:
            m.executescript(SCHEMA)
            m.executescript(SCHEMA_CANDIDATI)
            _COLOANE[tabel] = [r[1] for r in m.execute(f"PRAGMA table_info({tabel})")]
        finally:
            m.close()
    df = pd.DataFrame(columns=_COLOANE[tabel])
    df.attrs["indisponibil"] = motiv
    return df


def transa() -> float:
    """Capitalul unui ciclu: CAPITAL / ORIZONT (fără capitalizare: baza e fixă, deterministă la reluare)."""
    return CAPITAL / ORIZONT


def _tabel(con, nume) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone())


def componente(sens: int, realizat_pb: float, brut_pb, fund_pb, sp0, sp1) -> dict:
    """Netul realizat al unei poziții, desfăcut pe tipuri (pb pe valoarea intrării). Aceleași formule ca
    experiment_scenarii.net_pb: intrarea/ieșirea la mijloc × (1 ± (alunecare + spread/2)), comision pe fiecare umplere.
    `spread` = restul (net − brut − comision − funding), deci Σ tipuri = realizat exact."""
    from ..experiment_scenarii import FEE, SLIP
    s = 1 if int(sens) > 0 else -1
    if brut_pb is None or not np.isfinite(brut_pb):
        return {"brut": float(realizat_pb), "comision": 0.0, "spread": 0.0, "funding": 0.0}
    r = 1.0 + float(brut_pb) / 1e4
    a0 = SLIP + float(sp0 if sp0 is not None and np.isfinite(sp0) else 0.0) / 2
    a1 = SLIP + float(sp1 if sp1 is not None and np.isfinite(sp1) else 0.0) / 2
    e, f = (1 + a0, r * (1 - a1)) if s > 0 else (1 - a0, r * (1 + a1))
    comision = -(FEE + FEE * f / e) * 1e4
    funding = -s * float(fund_pb if fund_pb is not None and np.isfinite(fund_pb) else 0.0)
    brut = s * float(brut_pb)
    return {"brut": brut, "comision": comision, "spread": float(realizat_pb) - brut - comision - funding, "funding": funding}


def inregistreaza(con, acum_ms: int | None = None) -> dict:
    """Scrie în registru pozițiile maturizate (realizat_pb cunoscut, w_cro > 0) care nu sunt încă înregistrate.
    Idempotent (INSERT OR IGNORE pe cheia poziție + tip). Întoarce câte poziții noi și identitățile pe ciclurile atinse."""
    asigura(con)
    if not _tabel(con, "comp_portofoliu"):
        return {"pozitii_noi": 0}
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    noi = pd.read_sql(
        "SELECT p.ts, p.symbol, p.sens, p.desk, p.w_cro, p.realizat_pb, s.brut_pb, s.fund_pb, s.sp0, s.sp1 "
        "FROM comp_portofoliu p LEFT JOIN lab_scenarii s ON s.ts = p.ts AND s.symbol = p.symbol AND s.h = ? "
        "WHERE p.realizat_pb IS NOT NULL AND p.w_cro > 0 AND NOT EXISTS (SELECT 1 FROM comp_registru r "
        "WHERE r.ts = p.ts AND r.model = ? AND r.symbol = p.symbol AND r.sens = p.sens) ORDER BY p.ts",
        con, params=(ORIZONT, MODEL))
    if noi.empty:
        return {"pozitii_noi": 0}
    rows = []
    for r in noi.itertuples(index=False):
        notional = transa() * float(r.w_cro)
        c = componente(r.sens, r.realizat_pb, r.brut_pb, r.fund_pb, r.sp0, r.sp1)
        for tip in TIPURI:
            rows.append((int(r.ts), int(r.ts) + ORIZONT * H, MODEL, r.desk, r.symbol, int(r.sens), tip, float(c[tip]),
                         float(r.w_cro), notional, notional * float(c[tip]) / 1e4, acum))
    con.executemany("INSERT OR IGNORE INTO comp_registru VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.commit()
    return {"pozitii_noi": int(len(noi)), "randuri": len(rows), "usd": round(float(sum(x[10] for x in rows)), 4)}


def registru(con, pana_la_ms: int | None = None, model: str = MODEL) -> pd.DataFrame:
    """Registrul unui cont: `companie-v1` din comp_registru, o politică candidată din comp_registru_candidati.
    Numai citire: tabel lipsă → registru gol cu `attrs["indisponibil"]` (motivul), fără DDL."""
    tabel = "comp_registru" if model == MODEL else "comp_registru_candidati"
    if not _tabel(con, tabel):
        return _gol(tabel, f"date indisponibile: tabelul {tabel} nu există încă")
    q = "SELECT * FROM %s WHERE model = ?" % tabel
    p = [model]
    if pana_la_ms is not None:
        q += " AND ts_realizare <= ?"
        p.append(int(pana_la_ms))
    return pd.read_sql(q, con, params=p)


def equity(con, pana_la_ms: int | None = None, model: str = MODEL) -> pd.DataFrame:
    """Equity pe ora realizării (doar realizat): ts_realizare, net_usd, equity, varf, dd_pct."""
    r = registru(con, pana_la_ms, model)
    if r.empty:
        return pd.DataFrame(columns=["ts_realizare", "net_usd", "equity", "varf", "dd_pct"])
    e = r.groupby("ts_realizare", as_index=False)["suma_usd"].sum().rename(columns={"suma_usd": "net_usd"}).sort_values("ts_realizare")
    e["equity"] = CAPITAL + e["net_usd"].cumsum()
    e["varf"] = np.maximum(e["equity"].cummax(), CAPITAL)
    e["dd_pct"] = (e["equity"] / e["varf"] - 1.0) * 100
    return e.reset_index(drop=True)


def expunere_deschisa(con, T: int, model: str = MODEL, h: int = ORIZONT) -> float:
    """Fracția din capital ocupată la T de ciclurile încă vii (decizie în (T − h, T)), cu tranșe: Σ brut_cro / h."""
    if model != MODEL:
        if not _tabel(con, "comp_candidati_cicluri"):
            return 0.0
        v = con.execute("SELECT COALESCE(SUM(brut_cro), 0) FROM comp_candidati_cicluri WHERE model = ? AND ts > ? AND ts < ?",
                        (model, int(T) - int(h) * H, int(T))).fetchone()[0]
        return float(v or 0.0) / max(1, int(h))
    if not _tabel(con, "comp_cicluri"):
        return 0.0
    v = con.execute("SELECT COALESCE(SUM(brut_cro), 0) FROM comp_cicluri WHERE ts > ? AND ts < ?",
                    (int(T) - ORIZONT * H, int(T))).fetchone()[0]
    return float(v or 0.0) / ORIZONT


def transa_model(h: int) -> float:
    """Tranșa unui ciclu al politicii cu orizontul h: CAPITAL / h (h cicluri vii odată, capitalul alocat o singură dată)."""
    return CAPITAL / max(1, int(h))


def inregistreaza_candidat(con, model: str, h: int, pana_la_ms: int, acum_ms: int | None = None) -> dict:
    """Contul virtual independent al unei politici candidate (P1, mandatul 04 §3). Scrie pozițiile modelului cu w_cro > 0,
    maturizate la `pana_la_ms` (ts + h ≤ pana_la_ms) și cu rezultatul în lab_scenarii (același h), care nu sunt încă
    în registru: patru rânduri pe poziție (brut, comision, spread, funding), Σ = tranșa × w × netul realizat (cel scris
    de evaluarea candidatului în comp_candidati_portofoliu.realizat_pb). Idempotent; nimic de după `pana_la_ms`."""
    asigura(con)
    if not (_tabel(con, "comp_candidati_portofoliu") and _tabel(con, "lab_scenarii")):
        return {"pozitii_noi": 0}
    h = int(h)
    noi = pd.read_sql(
        "SELECT p.ts, p.symbol, p.sens, p.desk, p.w_cro, s.net_long_pb, s.net_short_pb, s.brut_pb, s.fund_pb, s.sp0, s.sp1 "
        "FROM comp_candidati_portofoliu p JOIN lab_scenarii s ON s.ts = p.ts AND s.symbol = p.symbol AND s.h = ? "
        "WHERE p.model = ? AND p.w_cro > 0 AND p.ts + ? <= ? AND s.net_long_pb IS NOT NULL AND s.net_short_pb IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM comp_registru_candidati r WHERE r.ts = p.ts AND r.model = p.model "
        "AND r.symbol = p.symbol AND r.sens = p.sens) ORDER BY p.ts",
        con, params=(h, model, h * H, int(pana_la_ms)))
    if noi.empty:
        return {"pozitii_noi": 0}
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    rows = []
    for r in noi.itertuples(index=False):
        realizat = float(r.net_long_pb if int(r.sens) > 0 else r.net_short_pb)
        notional = transa_model(h) * float(r.w_cro)
        c = componente(r.sens, realizat, r.brut_pb, r.fund_pb, r.sp0, r.sp1)
        for tip in TIPURI:
            rows.append((int(r.ts), int(r.ts) + h * H, model, h, r.desk, r.symbol, int(r.sens), tip, float(c[tip]),
                         float(r.w_cro), notional, notional * float(c[tip]) / 1e4, acum))
    con.executemany("INSERT OR IGNORE INTO comp_registru_candidati VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    return {"pozitii_noi": int(len(noi)), "randuri": len(rows), "usd": round(float(sum(x[11] for x in rows)), 4)}


def verifica_candidat(con, model: str) -> dict:
    """Identitățile contului candidat: Σ tipuri pe poziție = noțional × realizat (sursa: comp_candidati_portofoliu),
    patru tipuri pe poziție, zero fluxuri externe; equity = CAPITAL + Σ."""
    r = registru(con, None, model)
    out = {"model": model, "pozitii": 0, "abatere_max_usd": 0.0, "tipuri_lipsa": 0, "fara_sursa": 0,
           "equity": round(CAPITAL + (float(r["suma_usd"].sum()) if len(r) else 0.0), 4)}
    if len(r):
        poz = r.groupby(["ts", "symbol", "sens"], as_index=False).agg(suma=("suma_usd", "sum"), n=("tip", "count"),
                                                                       notional=("notional_usd", "first"))
        p = pd.read_sql("SELECT ts, symbol, sens, realizat_pb FROM comp_candidati_portofoliu WHERE model = ?", con, params=(model,))
        m = poz.merge(p, on=["ts", "symbol", "sens"], how="left")
        cu = m[m["realizat_pb"].notna()]
        ab = (cu["suma"] - cu["notional"] * cu["realizat_pb"] / 1e4).abs()
        out.update({"pozitii": int(len(m)), "abatere_max_usd": float(ab.max()) if len(ab) else 0.0,
                    "tipuri_lipsa": int((m["n"] != len(TIPURI)).sum()), "fara_sursa": int(m["realizat_pb"].isna().sum()),
                    "fluxuri_externe": int((~r["tip"].isin(TIPURI)).sum())})
    out["ok"] = out["abatere_max_usd"] <= TOLERANTA_USD and out["tipuri_lipsa"] == 0 and not out.get("fluxuri_externe")
    return out


def verifica(con) -> dict:
    """Identitățile CFO. Fiecare: valoarea, toleranța, ok. Numai citire (fără DDL); schema lipsă → „date indisponibile”."""
    r = registru(con)
    if r.attrs.get("indisponibil"):
        return {"indisponibil": r.attrs["indisponibil"], "ok": None}
    out = {}
    tot = float(r["suma_usd"].sum()) if len(r) else 0.0
    pe_birou = r.groupby("desk")["suma_usd"].sum() if len(r) else pd.Series(dtype=float)
    out["birouri_egal_total"] = {"abatere_usd": abs(float(pe_birou.sum()) - tot), "fara_birou": int(r["desk"].isna().sum()) if len(r) else 0}
    out["birouri_egal_total"]["ok"] = out["birouri_egal_total"]["abatere_usd"] <= TOLERANTA_USD and out["birouri_egal_total"]["fara_birou"] == 0
    # pe poziție: Σ tipuri = noțional × realizat (sursa: comp_portofoliu)
    if len(r):
        poz = r.groupby(["ts", "symbol", "sens"], as_index=False).agg(suma=("suma_usd", "sum"), n=("tip", "count"),
                                                                       notional=("notional_usd", "first"))
        p = pd.read_sql("SELECT ts, symbol, sens, realizat_pb FROM comp_portofoliu", con)
        m = poz.merge(p, on=["ts", "symbol", "sens"], how="left")
        ab = (m["suma"] - m["notional"] * m["realizat_pb"] / 1e4).abs()
        out["pozitie_egal_sursa"] = {"pozitii": int(len(m)), "abatere_max_usd": float(ab.max()) if len(ab) else 0.0,
                                     "fara_sursa": int(m["realizat_pb"].isna().sum()),
                                     "tipuri_lipsa": int((m["n"] != len(TIPURI)).sum())}
        o = out["pozitie_egal_sursa"]
        o["ok"] = o["abatere_max_usd"] <= TOLERANTA_USD and o["fara_sursa"] == 0 and o["tipuri_lipsa"] == 0
        # pe ciclu: Σ = tranșa × netul ciclului (comp_cicluri.net_companie_pb), pe ciclurile evaluate și înregistrate complet
        c = pd.read_sql("SELECT ts, net_companie_pb FROM comp_cicluri WHERE evaluat_la IS NOT NULL", con)
        pc = r.groupby("ts", as_index=False)["suma_usd"].sum().merge(c, on="ts", how="inner")
        ab = (pc["suma_usd"] - transa() * pc["net_companie_pb"] / 1e4).abs()
        out["ciclu_egal_evaluare"] = {"cicluri": int(len(pc)), "abatere_max_usd": float(ab.max()) if len(ab) else 0.0}
        out["ciclu_egal_evaluare"]["ok"] = out["ciclu_egal_evaluare"]["abatere_max_usd"] <= TOLERANTA_USD
    else:
        out["pozitie_egal_sursa"] = {"pozitii": 0, "ok": True}
        out["ciclu_egal_evaluare"] = {"cicluri": 0, "ok": True}
    # capitalul alocat o singură dată: la orice bară, Σ ciclurilor vii (cu tranșe) ≤ 1
    if _tabel(con, "comp_cicluri"):
        c = pd.read_sql("SELECT ts, brut_cro FROM comp_cicluri ORDER BY ts", con)
        ts = c["ts"].to_numpy("int64")
        w = c["brut_cro"].fillna(0.0).to_numpy(float)
        viu = [float(w[(ts > t - ORIZONT * H) & (ts <= t)].sum()) for t in ts]
        out["capital_alocat"] = {"max_fractie": max(viu) / ORIZONT if viu else 0.0,
                                 "max_fara_transe": max(viu) if viu else 0.0,
                                 "medie_fara_transe": float(np.mean(viu)) if viu else 0.0}
        out["capital_alocat"]["ok"] = out["capital_alocat"]["max_fractie"] <= 1.0 + 1e-9
    out["fluxuri_externe"] = {"randuri": int((~r["tip"].isin(TIPURI)).sum()) if len(r) else 0}
    out["fluxuri_externe"]["ok"] = out["fluxuri_externe"]["randuri"] == 0
    # pozițiile maturizate fără preț de ieșire (ciclul evaluat, poziția fără rezultat): o excepție, nu o identitate
    if _tabel(con, "comp_cicluri"):
        n = con.execute("SELECT COUNT(*) FROM comp_portofoliu p JOIN comp_cicluri c ON c.ts = p.ts "
                        "WHERE c.evaluat_la IS NOT NULL AND p.w_cro > 0 AND p.realizat_pb IS NULL").fetchone()[0]
        out["fara_pret_iesire"] = {"pozitii": int(n), "ok": True}
    out["ok"] = all(v.get("ok", True) for v in out.values() if isinstance(v, dict))
    return out


def situatie(con, acum_ms: int | None = None) -> dict:
    """Contul companiei din registru: equity, drawdown, net pe tip, pe birou (Σ = total), pe latură, pe zi."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    r = registru(con, acum)
    e = equity(con, acum)
    eq = float(e["equity"].iloc[-1]) if len(e) else CAPITAL
    out = {"capital": CAPITAL, "transa_usd": transa(), "equity": round(eq, 2),
           "net_usd": round(eq - CAPITAL, 2), "net_pct": round((eq / CAPITAL - 1) * 100, 3),
           "dd_max_pct": round(float(e["dd_pct"].min()), 3) if len(e) else 0.0,
           "pozitii_inregistrate": int(r.groupby(["ts", "symbol", "sens"]).ngroups) if len(r) else 0,
           "pe_tip": {t: round(float(r.loc[r["tip"] == t, "suma_usd"].sum()), 2) for t in TIPURI},
           "expunere_deschisa": round(expunere_deschisa(con, acum), 4)}
    if len(r):
        net_poz = r.groupby(["ts", "desk", "symbol", "sens"], as_index=False)["suma_usd"].sum()
        out["pe_birou"] = {d: {"net_usd": round(float(g["suma_usd"].sum()), 2), "pozitii": int(len(g)),
                               "castigatoare": int((g["suma_usd"] > 0).sum())} for d, g in net_poz.groupby("desk")}
        out["pe_latura"] = {("LONG" if s > 0 else "SHORT"): {"net_usd": round(float(g["suma_usd"].sum()), 2), "pozitii": int(len(g))}
                            for s, g in net_poz.groupby("sens")}
        zi = pd.to_datetime(e["ts_realizare"], unit="ms", utc=True).dt.strftime("%Y-%m-%d")
        zile = []
        inceput = CAPITAL
        for z, g in e.groupby(zi, sort=True):
            net = float(g["net_usd"].sum())
            zile.append({"zi": z, "net_usd": round(net, 2), "net_pct": round(net / inceput * 100, 3), "ore": int(len(g))})
            inceput += net
        out["pe_zi"] = zile
    try:  # [CONT] P2b (b) pasul 2: cât din funding și din net vine de pe piețe unde mărimea n-ar fi încăput (doar raport)
        from ..contabilitate_capacitate import raport as _capacitate
        out["capacitate"] = _capacitate(con, MODEL, pana_la_ms=acum)
    except Exception as e:
        out["capacitate"] = {"eroare": str(e)}
    return out
