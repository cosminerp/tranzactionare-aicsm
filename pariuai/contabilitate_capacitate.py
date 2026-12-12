"""[CONT] P2b (b), pasul 2 — capacitatea fundingului: cât din fundingul înregistrat s-ar putea încasa la mărimea simulată.

Fundingul unei piețe e real în date (rularea 20: nu e o eroare de unitate), dar se încasează numai dacă poziția își găsește
contrapartida. Pe o piață cu interes deschis (OI) de 822 USD (GBP, 9.12) o poziție de 166 USD ar fi 20% din tot OI-ul:
rata s-ar mișca împotriva ei, iar intrarea și ieșirea ar mișca prețul. Modulul NU taie nicio tranzacție și nu schimbă
nicio sumă din registre: doar împarte fundingul deja înregistrat în „în capacitate” și „peste prag”.

Participarea unei poziții (fără informații din viitor: ultima fotografie `inregistrari` a pieței cu ts ≤ ora deciziei):
    p_oi  = noțional / (oi × mark)      oi = interesul deschis Kraken (contracte = unități), mark = prețul de marcaj
    p_vol = noțional / vol24            vol24 = volumul pe 24 h în USD (quoteVolume Kraken)
    „peste prag”   = p_oi > PRAG sau p_vol > PRAG (PRAG = 5%, setabil la apel)
    „necunoscută”  = fără fotografie înainte de decizie, OI sau volum ≤ 0
Conturile: „demo” (jurnal_contabil.finantare ← trades: noțional = mărime × intrare, decizia = entry_ts),
„companie-v1” (comp_registru.funding), orice politică candidată (comp_registru_candidati.funding, după model).
Pe 10.12 (copia de la 19:55 UTC): demo 60,70 USD, 0 peste 5%; companie-v1 9,81 USD, 0,84 peste 5% (31 de rânduri);
specialist-v2-h6 17,17 USD (IOTX, OI 81k USD), 0 peste 5%.
Statut: IMPLEMENTAT ÎN COD, TESTAT SINTETIC (tests/test_cont_20.py), TESTAT PE COPIA REALĂ (JURNAL_CONTABILITATE.md, r22)."""
from __future__ import annotations

import pandas as pd

PRAG = 0.05
DEMO = "demo"
MODEL_FIRMA = "companie-v1"
COLOANE = ["ts_decizie", "simbol", "notional_usd", "suma_usd", "tip", "pozitie"]
TIPURI_FUNDING = ("finantare", "funding")


def _tabel(con, nume) -> bool:
    return bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone())


def randuri(con, cont: str = DEMO, pana_la_ms: int | None = None, mod: str = "simulare") -> pd.DataFrame:
    """Rândurile de registru ale pozițiilor unui cont (toate tipurile), cu ora deciziei și noționalul poziției (USD).
    Demo: rândurile jurnal_contabil legate de o tranzacție (comisioane, P&L realizat, finanțare; acoperirea BTC nu)."""
    if cont == DEMO:
        if not (_tabel(con, "jurnal_contabil") and _tabel(con, "trades")):
            return pd.DataFrame(columns=COLOANE)
        q = ("SELECT t.entry_ts AS ts_decizie, j.simbol AS simbol, ABS(t.size * t.entry) AS notional_usd, "
             "j.suma_usd AS suma_usd, j.tip AS tip, j.trade_id AS pozitie FROM jurnal_contabil j "
             "JOIN trades t ON t.id = j.trade_id WHERE j.mod = ?")
        p = [mod]
        if pana_la_ms is not None:
            q += " AND j.ts <= ?"
            p.append(int(pana_la_ms))
    else:
        tab = "comp_registru" if cont == MODEL_FIRMA else "comp_registru_candidati"
        if not _tabel(con, tab):
            return pd.DataFrame(columns=COLOANE)
        q = (f"SELECT ts AS ts_decizie, symbol AS simbol, notional_usd, suma_usd, tip, "
             f"ts || '|' || symbol || '|' || sens AS pozitie FROM {tab} WHERE model = ?")
        p = [cont]
        if pana_la_ms is not None:
            q += " AND ts_realizare <= ?"
            p.append(int(pana_la_ms))
    return pd.read_sql(q, con, params=p)


def randuri_funding(con, cont: str = DEMO, pana_la_ms: int | None = None, mod: str = "simulare") -> pd.DataFrame:
    """Numai rândurile de funding („finantare” în demo, „funding” în registrele firmei)."""
    r = randuri(con, cont, pana_la_ms, mod)
    return r[r["tip"].isin(TIPURI_FUNDING)].reset_index(drop=True) if len(r) else r


def participare(con, df: pd.DataFrame) -> pd.DataFrame:
    """Adaugă oi_usd, vol24, p_oi, p_vol, peste (bool la PRAG implicit) și necunoscuta: ultima fotografie ≤ decizie."""
    df = df.copy()
    for c in ("oi_usd", "vol24", "p_oi", "p_vol"):
        df[c] = float("nan")
    if df.empty or not _tabel(con, "inregistrari"):
        df["necunoscuta"] = True
        return df
    simboluri = sorted(set(df["simbol"].astype(str)))
    semne = ",".join("?" * len(simboluri))
    f = pd.read_sql(f"SELECT ts, symbol, mark, last, oi, vol24 FROM inregistrari WHERE symbol IN ({semne})",
                    con, params=simboluri)
    if f.empty:
        df["necunoscuta"] = True
        return df
    px = pd.to_numeric(f["mark"], errors="coerce")
    px = px.where(px > 0, pd.to_numeric(f["last"], errors="coerce"))
    f = pd.DataFrame({"ts_f": pd.to_numeric(f["ts"], errors="coerce").astype("int64"), "simbol": f["symbol"].astype(str),
                      "oi_usd_f": pd.to_numeric(f["oi"], errors="coerce") * px,
                      "vol24_f": pd.to_numeric(f["vol24"], errors="coerce")}).sort_values("ts_f")
    d = df.reset_index().rename(columns={"index": "_i"})
    d["ts_decizie"] = pd.to_numeric(d["ts_decizie"], errors="coerce").fillna(-1).astype("int64")
    d["simbol"] = d["simbol"].astype(str)
    m = pd.merge_asof(d.sort_values("ts_decizie"), f, left_on="ts_decizie", right_on="ts_f", by="simbol",
                      direction="backward").set_index("_i").sort_index()
    out = df.copy()
    out["oi_usd"] = m["oi_usd_f"].to_numpy(float)
    out["vol24"] = m["vol24_f"].to_numpy(float)
    n = pd.to_numeric(out["notional_usd"], errors="coerce").abs()
    out["necunoscuta"] = ~((out["oi_usd"] > 0) & (out["vol24"] > 0))
    out["p_oi"] = (n / out["oi_usd"]).where(~out["necunoscuta"])
    out["p_vol"] = (n / out["vol24"]).where(~out["necunoscuta"])
    return out


def raport(con, cont: str = DEMO, prag: float = PRAG, pana_la_ms: int | None = None, mod: str = "simulare") -> dict:
    """Fundingul contului împărțit după capacitate: Σ (în capacitate + peste prag + necunoscută) = fundingul total.
    În plus, netul pozițiilor peste prag (toate tipurile: brut / P&L, comisioane, spread, funding): cât din rezultatul
    contului vine de pe piețe unde mărimea simulată n-ar fi încăput."""
    m = participare(con, randuri(con, cont, pana_la_ms, mod))
    out = {"cont": cont, "prag": float(prag), "randuri": 0, "funding_usd": 0.0, "in_capacitate_usd": 0.0,
           "peste_prag_usd": 0.0, "peste_prag_randuri": 0, "necunoscuta_usd": 0.0, "necunoscuta_randuri": 0,
           "pondere_peste_prag": 0.0, "piete_peste_prag": [], "pozitii": 0, "pozitii_peste_prag": 0,
           "net_usd": 0.0, "net_peste_prag_usd": 0.0, "net_peste_prag_pe_tip": {}}
    if m.empty:
        return out
    s_all = pd.to_numeric(m["suma_usd"], errors="coerce").fillna(0.0)
    nec_all = m["necunoscuta"].astype(bool)
    peste_all = (~nec_all) & ((m["p_oi"] > prag) | (m["p_vol"] > prag))
    out.update({"pozitii": int(m["pozitie"].nunique()), "pozitii_peste_prag": int(m.loc[peste_all, "pozitie"].nunique()),
                "net_usd": round(float(s_all.sum()), 4), "net_peste_prag_usd": round(float(s_all[peste_all].sum()), 4),
                "net_peste_prag_pe_tip": {str(k): round(float(v), 4) for k, v in
                                          s_all[peste_all].groupby(m.loc[peste_all, "tip"]).sum().items()}})
    fund = m["tip"].isin(TIPURI_FUNDING)
    s, nec, peste, mf = s_all[fund], nec_all[fund], peste_all[fund], m[fund]
    out["randuri"] = int(fund.sum())
    if not len(mf):
        return out
    tot = float(s.sum())
    out.update({"funding_usd": round(tot, 4), "peste_prag_usd": round(float(s[peste].sum()), 4),
                "peste_prag_randuri": int(peste.sum()), "necunoscuta_usd": round(float(s[nec].sum()), 4),
                "necunoscuta_randuri": int(nec.sum()),
                "in_capacitate_usd": round(float(s[~peste & ~nec].sum()), 4)})
    baza = float(s.abs().sum())
    out["pondere_peste_prag"] = round(float(s[peste].abs().sum()) / baza, 4) if baza > 0 else 0.0
    if peste.any():
        g = mf[peste].assign(s=s[peste]).groupby("simbol").agg(usd=("s", "sum"), randuri=("s", "size"),
                                                                p_oi_max=("p_oi", "max"), p_vol_max=("p_vol", "max"),
                                                                oi_usd=("oi_usd", "median"), vol24=("vol24", "median"))
        g = g.reindex(g["usd"].abs().sort_values(ascending=False).index).head(5)
        out["piete_peste_prag"] = [{"simbol": k, "usd": round(float(r.usd), 4), "randuri": int(r.randuri),
                                    "p_oi_max": round(float(r.p_oi_max), 4), "p_vol_max": round(float(r.p_vol_max), 4),
                                    "oi_usd": round(float(r.oi_usd), 0), "vol24": round(float(r.vol24), 0)}
                                   for k, r in g.iterrows()]
    return out


def raport_store(store, cont: str = DEMO, prag: float = PRAG, mod: str = "simulare") -> dict:
    """Același raport pe `Store`-ul aplicației, citit sub blocajul lui (ca `Store.df`)."""
    lacat = getattr(store, "_lock", None)
    if lacat is None:
        return raport(store.conn, cont, prag, None, mod)
    citire = store.conexiune_citire() if hasattr(store, "conexiune_citire") else None
    if citire is not None:              # raportul doar citește: pe conexiunea de citire, fără să țină baza ocupată
        return raport(citire, cont, prag, None, mod)
    with lacat:
        return raport(store.conn, cont, prag, None, mod)
