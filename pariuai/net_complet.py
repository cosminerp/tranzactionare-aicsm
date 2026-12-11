"""Definiția unică a netului complet pe tranzacție (mandatul 13 §2, sesiunea principală, 12.12.2026).

`trades.pnl` (broker.close) = brut − comisionul de IEȘIRE; comisionul de intrare a ieșit din numerar la deschidere, iar
finanțarea curge separat. Netul complet al unei tranzacții = suma registrului append-only pe trade_id:

    pnl_realizat (brut) + comision_intrare + comision_iesire + finantare      (+ = încasat)

Spreadul și alunecarea sunt deja în prețul de execuție (tabelul `executii`, `cost_usd`): se atribuie INFORMATIV, fără să fie
scăzute a doua oară. Aceeași formulă se aplică și oglinzii D (`comparatie_m11`), cu finanțarea estimată din ratele publice."""
from __future__ import annotations

import pandas as pd

TIPURI_TRANZACTIE = ("pnl_realizat", "comision_intrare", "comision_iesire", "finantare")


def per_tranzactie(con, ids=None, mod: str = "simulare") -> pd.DataFrame:
    """trade_id, brut, comision_intrare, comision_iesire, finantare, net_complet, pnl_tabel, cost_executie_informativ."""
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'jurnal_contabil'").fetchone() is None:
        return pd.DataFrame(columns=["trade_id", "net_complet", "finantare"])
    filt, par = "", [mod]
    if ids is not None:
        ids = [int(i) for i in ids]
        if not ids:
            return pd.DataFrame(columns=["trade_id", "net_complet", "finantare"])
        filt = f" AND trade_id IN ({','.join('?' * len(ids))})"
        par += ids
    J = pd.read_sql(f"SELECT trade_id, tip, SUM(suma_usd) AS s FROM jurnal_contabil WHERE mod = ? AND trade_id IS NOT NULL{filt} "
                    f"AND tip IN ({','.join('?' * len(TIPURI_TRANZACTIE))}) GROUP BY trade_id, tip", con, params=par + list(TIPURI_TRANZACTIE))
    P = J.pivot_table(index="trade_id", columns="tip", values="s", aggfunc="sum").reindex(columns=list(TIPURI_TRANZACTIE)).fillna(0.0)
    P = P.rename(columns={"pnl_realizat": "brut"}).reset_index()
    P["net_complet"] = P[["brut", "comision_intrare", "comision_iesire", "finantare"]].sum(axis=1).round(6)
    T = pd.read_sql("SELECT id AS trade_id, pnl AS pnl_tabel FROM trades WHERE mode = ?", con, params=(mod,))
    P = P.merge(T, on="trade_id", how="left")
    if con.execute("SELECT 1 FROM sqlite_master WHERE name = 'executii'").fetchone() is not None:
        E = pd.read_sql("SELECT trade_id, SUM(cost_usd) AS cost_executie_informativ FROM executii WHERE mod = ? AND trade_id IS NOT NULL "
                        "GROUP BY trade_id", con, params=(mod,))
        P = P.merge(E, on="trade_id", how="left")
    return P


def net_oglinda(sens: int, unitati: float, intrare: float, iesire: float, taxa: float, finantare_usd: float) -> dict:
    """Aceeași definiție pentru o poziție virtuală: brut − taxa de intrare (pe noționalul de intrare) − taxa de ieșire (pe
    noționalul de IEȘIRE) + finanțarea pe durata ținerii (+ = încasat)."""
    brut = sens * (iesire - intrare) * unitati
    ci, ce = -abs(intrare * unitati) * taxa, -abs(iesire * unitati) * taxa
    return {"brut": brut, "comision_intrare": ci, "comision_iesire": ce, "finantare": finantare_usd,
            "net_complet": brut + ci + ce + finantare_usd}
