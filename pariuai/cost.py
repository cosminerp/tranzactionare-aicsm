"""Scorul economic (protocol, „Scorul economic” și „Convenții de preț, funding și cost”; fișele B01, B12).

Câștigul așteptat NET al fiecărei piețe, în puncte de bază (1 pb = 0,01%), pentru LONG și pentru SHORT:
    cost_pb  = comision intrare + comision ieșire + alunecare intrare + alunecare ieșire + (spread acum + spread la ieșire) / 2
    e_long   = +mișcarea așteptată − cost + funding încasat pe LONG pe orizont
    e_short  = −mișcarea așteptată − cost + funding încasat pe SHORT pe orizont
La funding pozitiv LONG plătește, SHORT încasează (Kraken). Spreadul de la ieșire nu se cunoaște: se estimează din
mediana spreadurilor TRECUTE ale pieței (tabelul `inregistrari`); fără istoric, spreadul de acum.
Comisionul și alunecarea sunt aceleași ca în simulator (broker.py: 5 pb + 3 pb pe sens).
Doar informații cunoscute la momentul deciziei."""
import numpy as np
import pandas as pd

FEE_PB = 5.0     # comision taker pe sens (broker.FEE_RATE)
SLIP_PB = 3.0    # alunecare pe sens (broker.SLIPPAGE)
ZILE_PROFIL = 14  # câte zile de spreaduri trecute intră în estimarea spreadului de la ieșire


def spread_iesire(istoric: pd.DataFrame, pana_la: int | None = None) -> dict:
    """{simbol: spread estimat la ieșire (fracție)} = mediana spreadurilor înregistrate până la `pana_la` inclusiv.
    istoric: coloanele ts, symbol, spread (din `inregistrari`). Valorile lipsă sau negative se ignoră."""
    if istoric is None or len(istoric) == 0:
        return {}
    h = istoric
    if pana_la is not None:
        h = h[h["ts"] <= int(pana_la)]
    s = pd.to_numeric(h["spread"], errors="coerce")
    h = h.assign(spread=s)[s.notna() & (s >= 0)]
    if h.empty:
        return {}
    return h.groupby("symbol")["spread"].median().astype(float).to_dict()


def scor_economic(decided: pd.DataFrame, tickers: dict, spread_out: dict | None, horizon: int, *, salveaza_rata: bool = False,
                  ore_pe_bara: float = 1.0) -> pd.DataFrame:
    """Adaugă coloanele cost_pb, e_long_pb, e_short_pb și e_net_pb (pe direcția semnalului). Nu schimbă ordinea
    rândurilor și nu elimină nimic: e o măsură, nu un filtru."""
    d = decided.copy()
    if d.empty:
        for col in ("cost_pb", "e_long_pb", "e_short_pb", "e_net_pb"):
            d[col] = pd.Series(dtype=float)
        return d
    tickers = tickers or {}
    spread_out = spread_out or {}
    s_in = np.array([float((tickers.get(x) or {}).get("spread") or 0.0005) for x in d["symbol"]], dtype=float)
    s_out = np.array([float(spread_out.get(x, np.nan)) for x in d["symbol"]], dtype=float)
    s_out = np.where(np.isfinite(s_out), s_out, s_in)
    rate = np.array([float((tickers.get(x) or {}).get("funding") or 0.0) for x in d["symbol"]], dtype=float)
    rate = np.where(np.isfinite(rate), rate, 0.0)
    cost = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
    sem = pd.to_numeric(d["semnal"], errors="coerce").fillna(0.0).to_numpy(dtype=float)
    mis = pd.to_numeric(d["miscare_asteptata"], errors="coerce").fillna(0.0).to_numpy(dtype=float) \
        if "miscare_asteptata" in d else np.zeros(len(d))
    mu = np.sign(sem) * np.abs(mis) * 1e4          # mișcarea așteptată a mid-ului, cu semn, în pb
    ore = int(horizon) * float(ore_pe_bara)        # M17: orizontul în timp fizic (bare × durata barei), nu în bare
    fund_long = -rate * ore * 1e4                  # rata orară relativă, ținută `ore` ore
    e_long = mu - cost + fund_long
    e_short = -mu - cost - fund_long
    if salveaza_rata:
        d["funding_scor_ora"] = rate               # M17: rata din fotografia scorului, pentru recuperarea lui mu la reevaluare
        d["ore_scor"] = ore
    # [M23 P0.2] estimarea nerotunjită și descompunerea ei (mișcare / taxe+alunecare / spread / finanțare), pe sensul long;
    # pe short: mișcarea și finanțarea își schimbă semnul, costurile rămân. Coloanele rotunjite de mai jos rămân pentru afișare.
    d["m23_miscare_pb"] = mu
    d["m23_taxe_pb"] = np.full(len(d), 2 * FEE_PB + 2 * SLIP_PB, dtype=float)
    d["m23_spread_pb"] = (s_in + s_out) / 2 * 1e4
    d["m23_finantare_long_pb"] = fund_long
    d["m23_e_long"] = e_long
    d["m23_e_short"] = e_short
    d["cost_pb"] = cost.round(2)
    d["e_long_pb"] = e_long.round(2)
    d["e_short_pb"] = e_short.round(2)
    d["e_net_pb"] = np.where(sem > 0, e_long, np.where(sem < 0, e_short, np.maximum(e_long, e_short))).round(2)
    return d


# ---------- B01: ieșirea la timp nu se face la o cotație cu spread anormal ----------
# Pe cotațiile live (`inregistrari`, 6.12 19:00 → 8.12 09:00 UTC, cele 178 de piețe decise): la citirea de la ~22:00 UTC
# (eticheta 21) spreadul median e de 3,9 ori mai mare decât mediana pieței, în 2 din 2 zile (BTC și ETH neatinse).
# Brokerul plătește jumătate din spreadul de acum la fiecare ieșire. O ieșire la timp (semnalul a expirat deja) nu
# pierde nicio informație dacă așteaptă o bară. Pe aceleași date, amânarea cu cel mult 2 bare la spread ≥ 3 × mediana
# și ≥ 10 pb peste ea: 2,6% din perechile piață × bară, 74% dintre ele la eticheta 21; economie mediană 42,6 pb pe
# ieșire (medie 148,8 pb), pozitivă în 99% din cazuri, 1,07 bare de așteptare în medie. Stopurile nu se amână niciodată.
AMANARE_MULT = 3.0        # spreadul de acum ≥ 3 × mediana pieței (ultimele 14 zile de `inregistrari`) …
AMANARE_PESTE = 0.001     # … și cu cel puțin 10 pb peste ea (pe piețele lichide, 4 × 0,2 pb nu costă nimic)
AMANARE_MAX_BARE = 2      # o ieșire la timp se amână cel mult 2 bare; după aceea se închide oricum


def spread_anormal(acum, normal, mult: float = AMANARE_MULT, peste: float = AMANARE_PESTE) -> bool:
    """True când spreadul de acum (fracție) e de cel puțin `mult` ori spreadul normal al pieței ȘI cu cel puțin
    `peste` (fracție) deasupra lui. Fără spread normal cunoscut (piață nouă, după repornire): False, nu se amână nimic."""
    try:
        a, n = float(acum), float(normal)
    except (TypeError, ValueError):
        return False
    if not (np.isfinite(a) and np.isfinite(n)) or n <= 0 or a <= 0:
        return False
    return a >= float(mult) * n and a - n >= float(peste)


FRECVENTA_TINTA = 620 / 90   # episoade pe zi cerute de testul pentru bani reali (620 în 90 de zile = 6,89)
PRAGURI_FRONTIERA = (0.05, 0.10, 0.15, 0.20, 0.25, 0.35)
K_FRONTIERA = (1, 2, 3)


def frontiera(store, now_ms: int, prag: float = 0.35, consens_min: int = 2, zile: int = 7,
              bar_ms: int = 3_600_000) -> dict:
    """Frontiera frecvență–avantaj (protocol: „Frontiera frecvență–avantaj”, „Pragul 0,35”), pe predicțiile LIVE ale
    ansamblului din ultimele `zile` (sunt în afara antrenării: modelul e antrenat înainte de ele), deja verificate.
    Pentru fiecare regulă: câte episoade pe zi ar da și cât rămâne NET pe episod, în pb, la ieșirea fixă după orizont:
        brut = direcția × (prețul la orizont / prețul la decizie − 1)
        cost = 2×5 pb comision + 2×3 pb alunecare + (spreadul la intrare + spreadul la ieșire) / 2   (din `inregistrari`)
        net  = brut − cost + funding încasat (SHORT încasează la rată pozitivă)
    Un episod = o piață ținută un orizont: semnalele repetate pe aceeași piață în timpul orizontului nu se numără din nou.
    Regulile: pragurile |semnal| (fără consens), pragul de acum cu consensul de acum, top K/bară după câștigul net
    așteptat (E_net, doar informații de la decizie) și E_net > 0. O măsură, nu un filtru: nu schimbă nicio decizie.
    Fără verdict: piețele fără nicio tranzacție în orizont (mișcare exact 0), ca la învățarea vocilor.
    „cea_mai_buna” = regula cu cel mai mare net pe zi dintre cele cu ≥ 6,89 episoade/zi și net pozitiv; sub 14 zile de
    date rezultatul e doar exploratoriu (protocol: cel puțin trei ferestre de 14 zile înainte de orice concluzie)."""
    t0 = int(now_ms) - int(zile) * 86_400_000
    p = store.df("SELECT id, ts, symbol, horizon, signal, expected, realized FROM predictions WHERE voice='ansamblu' "
                 "AND evaluated=1 AND realized IS NOT NULL AND ts >= ? ORDER BY id", (t0,))
    gol = {"zile": 0.0, "bare": 0, "reguli": [], "frecventa_tinta": round(FRECVENTA_TINTA, 2), "cea_mai_buna": None,
           "exploratoriu": True}
    if p.empty:
        return gol
    p = p.drop_duplicates(["ts", "symbol"], keep="first")   # prima copie a barei (cea pe care s-a decis)
    p = p[(p["realized"] != 0) & (p["signal"] != 0)]
    if p.empty:
        return gol
    ir = store.df("SELECT ts, symbol, spread, funding FROM inregistrari WHERE ts >= ?", (t0,))
    ir = ir.drop_duplicates(["ts", "symbol"], keep="first")
    d = p.merge(ir, on=["ts", "symbol"], how="inner")
    d = d[pd.to_numeric(d["spread"], errors="coerce").notna()]
    if d.empty:
        return gol
    iesire = ir.rename(columns={"spread": "s_out"})[["ts", "symbol", "s_out"]]
    d["t_out"] = d["ts"] + d["horizon"].astype("int64") * int(bar_ms)
    d = d.merge(iesire.rename(columns={"ts": "t_out"}), on=["t_out", "symbol"], how="left")
    try:
        cons = store.df("SELECT ts, symbol, consens FROM jurnal_ai WHERE ts >= ?", (t0,)).drop_duplicates(["ts", "symbol"])
        d = d.merge(cons, on=["ts", "symbol"], how="left")
    except Exception:
        d["consens"] = np.nan
    d = d.sort_values(["ts", "symbol"], kind="stable").reset_index(drop=True)  # întâi ordinea, apoi coloanele
    s_in = pd.to_numeric(d["spread"], errors="coerce").astype(float).clip(lower=0)
    s_out = pd.to_numeric(d["s_out"], errors="coerce").astype(float)
    s_out = s_out.where(s_out.notna() & (s_out >= 0), s_in)
    rate = pd.to_numeric(d["funding"], errors="coerce").astype(float).fillna(0.0)
    sem = d["signal"].astype(float)
    side = np.sign(sem)
    h = d["horizon"].astype(float)
    d["brut_pb"] = side * (np.exp(d["realized"].astype(float)) - 1.0) * 1e4
    d["cost_pb"] = 2 * FEE_PB + 2 * SLIP_PB + (s_in + s_out) / 2 * 1e4
    d["fund_pb"] = -side * rate * h * 1e4
    d["net_pb"] = d["brut_pb"] - d["cost_pb"] + d["fund_pb"]
    # câștigul net așteptat la decizie: mișcarea așteptată − costul cu spreadul de acum (ieșirea necunoscută) + funding
    d["e_net_pb"] = pd.to_numeric(d["expected"], errors="coerce").fillna(0.0).abs() * 1e4 \
        - (2 * FEE_PB + 2 * SLIP_PB + s_in * 1e4) + d["fund_pb"]
    bare = int(d["ts"].nunique())
    ultima = int(d["ts"].max())   # ultima bară verificată: „episoade_24h” = episoadele din ultimele 24 de bare
    zile_ef = max(bare / (86_400_000 / bar_ms), 1e-9)

    def episoade(m) -> pd.DataFrame:
        x = d[m]
        if x.empty:
            return x
        keep, ultim = [], {}
        for i, r in zip(x.index, x.itertuples(index=False)):
            u = ultim.get(r.symbol)
            if u is None or r.ts >= u:
                keep.append(i)
                ultim[r.symbol] = int(r.ts) + int(r.horizon) * int(bar_ms)
        return x.loc[keep]

    def rand(nume, m) -> dict:
        x = d[m]
        e = episoade(m)
        lg, sh = e[e["signal"] > 0], e[e["signal"] < 0]
        f = lambda s: round(float(s.mean()), 1) if len(s) else None
        ic = None
        if len(e) >= 2:  # episoadele din aceeași bară nu sunt independente: eroarea standard grupată pe bare
            dev = e["net_pb"] - e["net_pb"].mean()
            ic = round(float(1.96 * np.sqrt((dev.groupby(e["ts"]).sum() ** 2).sum()) / len(e)), 1)
        return {"regula": nume, "semnale_pe_zi": round(len(x) / zile_ef, 1), "episoade": int(len(e)),
                "episoade_pe_zi": round(len(e) / zile_ef, 2),
                "episoade_24h": int((e["ts"] > ultima - 86_400_000).sum()), "brut_pb": f(e["brut_pb"]), "cost_pb": f(e["cost_pb"]),
                "net_pb": f(e["net_pb"]), "ic95_pb": ic, "nimerit": round(float((e["brut_pb"] > 0).mean()), 3) if len(e) else None,
                "long": int(len(lg)), "net_long_pb": f(lg["net_pb"]), "short": int(len(sh)), "net_short_pb": f(sh["net_pb"])}

    a = sem.abs()
    reguli = [rand(f"|semnal| ≥ {t:.2f}", a >= t) for t in PRAGURI_FRONTIERA]
    cons = pd.to_numeric(d["consens"], errors="coerce")
    reguli.append(rand(f"decizia de acum (|semnal| ≥ {float(prag):.2f}, consens ≥ {int(consens_min)})",
                       (a >= float(prag)) & (cons >= int(consens_min))))
    rang = d.groupby("ts")["e_net_pb"].rank(ascending=False, method="first")
    for k in K_FRONTIERA:
        reguli.append(rand(f"top {k}/bară după E_net", rang <= k))
    reguli.append(rand("E_net > 0", d["e_net_pb"] > 0))
    ok = [r for r in reguli if r["episoade_pe_zi"] >= FRECVENTA_TINTA and r["net_pb"] is not None and r["net_pb"] > 0]
    best = max(ok, key=lambda r: r["net_pb"] * r["episoade_pe_zi"])["regula"] if ok else None
    return {"zile": round(zile_ef, 2), "bare": bare, "reguli": reguli, "frecventa_tinta": round(FRECVENTA_TINTA, 2),
            "cea_mai_buna": best, "exploratoriu": bool(zile_ef < 14)}


# ---------- P0.3 (B01, B12): istoricul de spread de la Kraken și profilul oră × weekend ----------
# Kraken Futures publică, fără chei, cea mai bună cotație (bid/ask) din oră în oră pe ultimele luni:
#   GET https://futures.kraken.com/api/charts/v1/analytics/{id}/spreads?since=<s>&interval=3600
#   → {"result": {"timestamp": [s...], "data": {"bid": {"best_price": ["..."]}, "ask": {"best_price": ["..."]}},
#                 "more": bool}, "errors": []}
# Până acum profilul se putea estima doar din `inregistrari` (~2 zile; rularea 12 l-a respins pentru lipsă de date).
# Cu istoricul Kraken, fiecare celulă oră × (zi lucrătoare / weekend) are zeci de observații.
# Profilul e o MĂSURĂ în umbră: nu intră încă în decizie; se verifică pe cotațiile live (eroarea față de mediană).
ZILE_ISTORIC_SPREAD = 60   # cât istoric se cere de la Kraken la prima descărcare
ZILE_PROFIL_KRAKEN = 56    # fereastra profilului (PLAN P0.3: 56 de zile)
K_CONTRACTIE = 20          # contracția celulei spre mediana pieței: n / (n + 20)
SPREAD_MAX = 0.5           # cotațiile cu spread peste 50% sunt erori de date
SCHEMA_SPREAD = ("CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, "
                 "spread REAL, PRIMARY KEY (symbol, ts))")


def parse_spreads(js) -> tuple[list, bool]:
    """Răspunsul Kraken analytics/spreads → ([(ts_ms, bid, ask, spread)], more). Cotațiile lipsă (null), cu bid ≥ ask
    sau cu spread absurd se sar. Spreadul e relativ la mijlocul cotației (fracție), ca în `inregistrari`."""
    r = (js or {}).get("result") or {}
    ts = r.get("timestamp") or []
    data = r.get("data") or {}
    bids = ((data.get("bid") or {}).get("best_price")) or []
    asks = ((data.get("ask") or {}).get("best_price")) or []
    out = []
    for t, b, a in zip(ts, bids, asks):
        try:
            t, b, a = int(t), float(b), float(a)
        except (TypeError, ValueError):
            continue
        if not (b > 0 and a > 0 and a >= b) or not np.isfinite(b) or not np.isfinite(a):
            continue
        s = (a - b) / ((a + b) / 2)
        if s > SPREAD_MAX:
            continue
        out.append((t * 1000 if t < 10**11 else t, b, a, s))
    return out, bool(r.get("more"))


def salveaza_spread_istoric(store, symbol: str, rows: list) -> int:
    """Scrie cotațiile în `spread_istoric` (INSERT OR IGNORE: prima scriere rămâne; nimic nu se șterge)."""
    store.execute(SCHEMA_SPREAD)
    if rows:
        store.executemany("INSERT OR IGNORE INTO spread_istoric VALUES (?,?,?,?,?)",
                          [(symbol, int(t), float(b), float(a), float(s)) for t, b, a, s in rows])
    return len(rows)


def _celule(ts_ms) -> tuple[np.ndarray, np.ndarray]:
    """(ora UTC, weekend 0/1) pentru marcaje în ms. 1.01.1970 a fost joi (luni = 0 → joi = 3)."""
    t = np.asarray(ts_ms, dtype="int64")
    ora = (t // 3_600_000) % 24
    zi = (t // 86_400_000 + 3) % 7
    return ora.astype(int), (zi >= 5).astype(int)


def profil_spread(ist: pd.DataFrame, pana_la: int | None = None, zile: int = ZILE_PROFIL_KRAKEN,
                  k: float = K_CONTRACTIE) -> dict:
    """Profilul spreadului pe piață × oră (UTC) × weekend, doar din cotațiile cu ts ≤ `pana_la`, pe ultimele `zile`.
    Celula = mediana pieței + n/(n+k) × (mediana celulei − mediana pieței).
    → {"mediana": {simbol: m}, "celule": {(simbol, ora, weekend): estimare}, "n": {...}, "zile": z}"""
    gol = {"mediana": {}, "celule": {}, "n": {}, "zile": 0.0}
    if ist is None or len(ist) == 0:
        return gol
    h = ist[["symbol", "ts", "spread"]]
    if pana_la is not None:
        h = h[(h["ts"] <= int(pana_la)) & (h["ts"] > int(pana_la) - int(zile) * 86_400_000)]
    s = pd.to_numeric(h["spread"], errors="coerce")
    h = h.assign(spread=s)[s.notna() & (s >= 0)]
    if h.empty:
        return gol
    ora, wk = _celule(h["ts"].to_numpy())
    h = h.assign(ora=ora, wk=wk)
    med = h.groupby("symbol")["spread"].median()
    g = h.groupby(["symbol", "ora", "wk"])["spread"].agg(["median", "size"]).reset_index()
    m = g["symbol"].map(med).to_numpy(dtype=float)
    n = g["size"].to_numpy(dtype=float)
    est = m + n / (n + float(k)) * (g["median"].to_numpy(dtype=float) - m)
    chei = list(zip(g["symbol"], g["ora"].astype(int), g["wk"].astype(int)))
    return {"mediana": med.astype(float).to_dict(), "celule": dict(zip(chei, est.astype(float))),
            "n": dict(zip(chei, n.astype(int))), "zile": round(float((h["ts"].max() - h["ts"].min()) / 86_400_000), 2)}


def spread_la(profil: dict, symbol: str, t_ms: int) -> float | None:
    """Spreadul estimat al pieței la momentul `t_ms` (celula oră × weekend; fără celulă, mediana pieței)."""
    if not profil or symbol not in (profil.get("mediana") or {}):
        return None
    ora, wk = _celule([int(t_ms)])
    v = (profil.get("celule") or {}).get((symbol, int(ora[0]), int(wk[0])))
    return float(v) if v is not None else float(profil["mediana"][symbol])


def evalueaza_profil(kr: pd.DataFrame, inreg: pd.DataFrame, orizont_ms: int, bare: int = 48,
                     decalaje_ore=(0, 1), bloc_ms: int = 6 * 3_600_000) -> dict:
    """Verificarea profilului pe cotațiile LIVE (`inregistrari`): pentru fiecare cotație de la eticheta t, estimarea
    făcută la t − orizont (doar informații de până atunci) din:
      - mediana pieței pe ultimele 14 zile de `inregistrari` (cum estimează decizia acum, `spread_iesire`);
      - profilul Kraken oră × weekend (cotațiile Kraken cu ts ≤ t − orizont, recalculat pe blocuri de 6 h: mai vechi,
        deci tot fără informații din viitor), citit la ora t + decalaj (eticheta din `inregistrari` = ora cotației − 1 h).
    Eroarea absolută medie, în pb, pe aceleași perechi. Plus potrivirea directă: |spread live − spread Kraken| la aceeași
    oră, pentru decalajele −1, 0, +1 h (arată cum se aliniază orele celor două surse)."""
    out = {"perechi": 0, "bare": 0, "mae_mediana_pb": None, "mae_profil_pb": {}, "abatere_mediana_pb": None,
           "abatere_profil_pb": {}, "potrivire_pb": {}, "piete_kraken": 0, "zile_kraken": 0.0}
    if kr is None or kr.empty:
        return out
    kr = kr[["symbol", "ts", "spread"]].copy()
    kr["spread"] = pd.to_numeric(kr["spread"], errors="coerce")
    kr = kr[kr["spread"].notna()]
    out["piete_kraken"] = int(kr["symbol"].nunique())
    out["zile_kraken"] = round(float((kr["ts"].max() - kr["ts"].min()) / 86_400_000), 2) if len(kr) else 0.0
    if inreg is None or inreg.empty:
        return out
    iv = inreg[["ts", "symbol", "spread"]].copy()
    iv["spread"] = pd.to_numeric(iv["spread"], errors="coerce")
    iv = iv[iv["spread"].notna() & (iv["spread"] >= 0)].drop_duplicates(["ts", "symbol"])
    if iv.empty:
        return out
    for dec in (-1, 0, 1):
        x = iv.assign(tk=iv["ts"] + dec * 3_600_000).merge(
            kr.rename(columns={"ts": "tk", "spread": "s_kr"}), on=["symbol", "tk"], how="inner")
        if len(x):
            out["potrivire_pb"][str(dec)] = round(float((x["spread"] - x["s_kr"]).abs().median() * 1e4), 2)
    etichete = sorted(iv["ts"].unique())
    tinta = [t for t in etichete if t - orizont_ms >= etichete[0]][-int(bare):]
    if not tinta:
        return out
    cache, rez = {}, []
    for t in tinta:
        cut = int(t) - int(orizont_ms)
        ist = iv[(iv["ts"] <= cut) & (iv["ts"] > cut - ZILE_PROFIL * 86_400_000)]
        med = ist.groupby("symbol")["spread"].median()
        bloc = cut // bloc_ms * bloc_ms
        if bloc not in cache:
            cache[bloc] = profil_spread(kr, bloc)
        prof = cache[bloc]
        real = iv[iv["ts"] == t]
        for sym, s in zip(real["symbol"], real["spread"]):
            if sym not in med.index or sym not in prof["mediana"]:
                continue
            r = {"t": int(t), "real": float(s), "med": float(med[sym])}
            for d in decalaje_ore:
                r[f"p{d}"] = spread_la(prof, sym, int(t) + int(d) * 3_600_000)
            rez.append(r)
    if not rez:
        return out
    z = pd.DataFrame(rez)
    out["perechi"] = int(len(z))
    out["bare"] = int(z["t"].nunique())
    out["mae_mediana_pb"] = round(float((z["med"] - z["real"]).abs().mean() * 1e4), 2)
    out["abatere_mediana_pb"] = round(float((z["med"] - z["real"]).mean() * 1e4), 2)
    for d in decalaje_ore:
        out["mae_profil_pb"][str(d)] = round(float((z[f"p{d}"] - z["real"]).abs().mean() * 1e4), 2)
        out["abatere_profil_pb"][str(d)] = round(float((z[f"p{d}"] - z["real"]).mean() * 1e4), 2)
    return out
