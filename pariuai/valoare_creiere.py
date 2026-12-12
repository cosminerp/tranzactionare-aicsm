"""Mandatul 13 §3 + §5: valoarea fiecărui „creier” și verdictul prospectiv cu incertitudine corectă.

§3. Pe ACELEAȘI oportunități (fotografia deciziei `lab_scenarii_decizie` × eticheta netă matură `lab_scenarii` la h ore):
  - acuratețea direcției (semnul vocii = semnul mișcării brute);
  - prognoza în puncte de bază: netul mediu dacă urmezi semnul vocii (după spread, comisioane, funding);
  - CU / FĂRĂ: ansamblul cu pondere egală (media semnelor vocilor active) cu și fără vocea respectivă — câte decizii schimbă
    și ce net aduc deciziile schimbate (contribuția vocii, nu doar a ei singure);
  - corelația erorilor între voci (două voci care greșesc împreună nu sunt două voturi).
§5. Fără suprapunere de etichete: o observație pe simbol la fiecare h ore (purjare); ferestre succesive pe zile (walk-forward:
  fiecare zi e judecată numai cu ce era disponibil până atunci; vocile sunt reguli fixe, deci nu se reantrenează nimic pe viitor);
  incertitudinea prin bootstrap pe blocuri de zile (zilele sunt unitatea independentă, nu tranzacțiile).
  14 zile = pragul minim de examen; cerința proprietarului rămâne 90 de zile și 620 de tranzacții înaintea oricărei evaluări pentru
  bani reali — decizia rămâne a lui. Numai citire."""
from __future__ import annotations

import numpy as np
import pandas as pd

H = 3_600_000
VERSIUNE = "valoare-creiere-1"
VOCI = ["rang", "retea", "trend", "revenire", "relatii", "stiri", "maestri", "ml", "istoric"]
MIN_ZILE = 14


def _voci(con) -> list:
    """Vocile din fotografie; Kronos intră de când e înregistrat (mandatul 15, tabelul alăturat), cu lipsa marcată, nu neutră."""
    return VOCI + (["kronos"] if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'lab_scenarii_kronos'").fetchone() else [])


def _date(con, h: int, jos: int | None = None) -> pd.DataFrame:
    kr = "kronos" in _voci(con)
    q = ("SELECT d.ts, d.symbol, " + ", ".join(f"d.{v}" for v in VOCI + ["ansamblu"]) + (", k.kronos" if kr else "") +
         ", s.brut_pb, s.net_long_pb, s.net_short_pb FROM lab_scenarii_decizie d JOIN lab_scenarii s ON s.ts = d.ts AND s.symbol = d.symbol "
         "AND s.h = ? " + ("LEFT JOIN lab_scenarii_kronos k ON k.ts = d.ts AND k.symbol = d.symbol " if kr else "") +
         "WHERE s.net_long_pb IS NOT NULL" + (" AND d.ts >= ?" if jos else ""))
    return pd.read_sql(q, con, params=(h, jos) if jos else (h,))


def purjeaza(M: pd.DataFrame, h: int) -> pd.DataFrame:
    """[M15 §7] Pe fiecare simbol se păstrează o observație numai dacă începe DUPĂ sfârșitul ferestrei celei păstrate anterior
    (intervalul efectiv [ts, ts + h)). Înainte se tăia după ts // h: 05:00 și 06:00 cu orizont 6 h cădeau în ferestre diferite,
    deși se suprapun cinci ore."""
    if M.empty:
        return M
    M = M.sort_values(["symbol", "ts"])
    keep = []
    for _, g in M.groupby("symbol", sort=False):
        last = None
        for i, ts in zip(g.index, g["ts"].to_numpy()):
            if last is None or ts >= last + h * H:
                keep.append(i)
                last = ts
    return M.loc[keep].copy()


def _net_urmand(M: pd.DataFrame, semn: pd.Series) -> pd.Series:
    return pd.Series(np.where(semn > 0, M["net_long_pb"], np.where(semn < 0, M["net_short_pb"], np.nan)), index=M.index)


def bootstrap_zile(valori: pd.Series, zi: pd.Series, n: int = 2000, seed: int = 13) -> dict:
    s = pd.DataFrame({"v": valori, "z": zi}).dropna().groupby("z")["v"].mean()
    if len(s) < 2:
        return {"zile": int(len(s)), "medie_pb": None if s.empty else round(float(s.mean()), 1), "ic95": None}
    rng = np.random.default_rng(seed)
    b = rng.choice(s.to_numpy(), size=(n, len(s)), replace=True).mean(axis=1)
    return {"zile": int(len(s)), "medie_pb": round(float(s.mean()), 1), "ic95": [round(float(np.percentile(b, 2.5)), 1), round(float(np.percentile(b, 97.5)), 1)]}


def calculeaza(con, h: int = 24, jos: int | None = None) -> dict:
    tab = {n for (n,) in con.execute("SELECT name FROM sqlite_master").fetchall()}
    if not {"lab_scenarii", "lab_scenarii_decizie"} <= tab:
        return {"versiune": VERSIUNE, "disponibil": False}
    M0 = _date(con, h, jos)
    M = purjeaza(M0, h)
    out = {"versiune": VERSIUNE, "h": h, "observatii_brute": int(len(M0)), "observatii_fara_suprapunere": int(len(M)),
           "zile": int(pd.to_datetime(M["ts"], unit="ms").dt.date.nunique()) if len(M) else 0, "voci": {}}
    if M.empty:
        return out
    zi = pd.to_datetime(M["ts"], unit="ms").dt.date
    V = [v for v in _voci(con) if v in M.columns]
    S = pd.DataFrame({v: np.sign(M[v].fillna(0.0)) for v in V}, index=M.index)
    activ = S.ne(0)
    ans = S.sum(axis=1)
    net_ans = _net_urmand(M, ans)
    corect = pd.DataFrame({v: (S[v] * np.sign(M["brut_pb"]) > 0).where(activ[v]) for v in V})
    for v in V:
        a = activ[v]
        fara = ans - S[v]
        schimba = a & (np.sign(fara) != np.sign(ans))
        n_v = _net_urmand(M, S[v])
        cu, fa = net_ans[schimba], _net_urmand(M, fara)[schimba]
        out["voci"][v] = {
            "observatii_active": int(a.sum()),
            "directie_corecta_pct": None if not a.any() else round(float(corect[v].mean() * 100), 1),
            "net_mediu_urmand_vocea_pb": None if not a.any() else round(float(n_v[a].mean()), 1),
            "decizii_schimbate_de_voce": int(schimba.sum()),
            "contributie_cu_minus_fara_pb": None if not schimba.any() else round(float(cu.fillna(0).sum() - fa.fillna(0).sum()) / max(1, len(M)), 2),
            "pe_deciziile_schimbate_cu_pb": None if not schimba.any() else round(float(cu.mean()), 1),
            "pe_deciziile_schimbate_fara_pb": None if not schimba.any() else round(float(fa.mean()), 1),
            "walk_forward_zile": bootstrap_zile(n_v.where(a), zi),
            "zile_cu_emisii": int(zi[a].nunique()),
        }
    out["ansamblu_egal"] = {"walk_forward_zile": bootstrap_zile(net_ans, zi), "nota": "media semnelor vocilor active, pondere egală"}
    err = (~corect.astype("boolean")).astype("float")
    cor = err.corr(min_periods=50).round(2)
    perechi = []
    for i, a in enumerate(V):
        for b in V[i + 1:]:
            x = cor.loc[a, b]
            if x == x:
                perechi.append((a, b, float(x)))
    out["corelatia_erorilor_top"] = [{"voci": f"{a}–{b}", "corelatie": x} for a, b, x in sorted(perechi, key=lambda t: -t[2])[:8]]
    out["kronos"] = ("inclus în comparație (fotografia deciziei îl înregistrează din mandatul 15; barele anterioare îl au „lipsă”)"
                     if "kronos" in V else "încă neînregistrat în fotografia deciziei pe această bază")
    bun = [v for v, d in out["voci"].items() if (d["walk_forward_zile"].get("ic95") or [-1])[0] > 0]
    out["verdict"] = (f"nematur: {out['zile']} zile din minimum {MIN_ZILE}" if out["zile"] < MIN_ZILE else
                      ("trec (limita de jos a IC95 pe zile > 0 după costuri): " + ", ".join(bun)) if bun else
                      "nicio voce nu are limita de jos a IC95 pe zile peste 0 după costuri")
    out["criteriul_care_schimba_verdictul"] = (f"cel puțin {MIN_ZILE} zile fără suprapunere și limita de jos a intervalului de încredere 95% "
                                               "(bootstrap pe zile) peste 0 pb după costuri; pentru bani reali: 90 de zile și 620 de tranzacții, "
                                               "apoi decizia explicită a proprietarului")
    return out
