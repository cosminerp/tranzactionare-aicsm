"""[M34 §02] O singură definiție a netului pe episod (poziție închisă complet), din registrul contabil.

net = pnl_realizat + comision_intrare + comision_iesire + finantare — fluxurile SEMNATE din `jurnal_contabil`, pe mod și
trade_id, cunoscute până la `acum_ms` (un raport istoric nu vede fluxuri postate ulterior). `trades.pnl` NU este netul:
conține numai rezultatul închiderii minus comisionul de ieșire, fără comisionul de intrare și fără finanțare.
Spreadul și alunecarea sunt deja în prețul de execuție și nu se scad a doua oară.

Un episod primește net numai dacă jurnalul lui e complet și corelat: are comision de intrare, are cel puțin o închidere,
fiecare închidere își are comisionul de ieșire, simbolul din jurnal e al tranzacției și toate sumele sunt numere finite.
Altfel `net` este None și `motiv` spune ce lipsește: un episod cu date lipsă nu primește credit nicăieri.

Folosit de monitor (statistici_monitor.rezultat_zile) și de mărirea M15 (marime_ai.exemple). Numai citire.
"""
from __future__ import annotations

import math

TIPURI = ("pnl_realizat", "finantare", "comision_intrare", "comision_iesire")
_SQL = """SELECT t.id, t.exit_ts, t.side, SUM(j.suma_usd),
       COUNT(CASE WHEN j.tip='comision_intrare' THEN 1 END),
       COUNT(CASE WHEN j.tip='pnl_realizat' THEN 1 END),
       COUNT(CASE WHEN j.tip='comision_iesire' THEN 1 END),
       COUNT(j.trade_id), COUNT(j.suma_usd),
       COUNT(CASE WHEN j.simbol IS NOT t.symbol OR typeof(j.suma_usd) NOT IN ('real','integer') THEN 1 END),
       SUM(CASE WHEN j.tip='pnl_realizat' THEN j.suma_usd END),
       SUM(CASE WHEN j.tip IN ('comision_intrare','comision_iesire') THEN j.suma_usd END),
       SUM(CASE WHEN j.tip='finantare' THEN j.suma_usd END)
    FROM trades t LEFT JOIN jurnal_contabil j
      ON j.trade_id=t.id AND j.mod=t.mode AND j.ts<=?
      AND j.tip IN ('pnl_realizat','finantare','comision_intrare','comision_iesire')
    WHERE t.mode=? AND t.exit_ts IS NOT NULL AND t.exit_ts BETWEEN ? AND ? GROUP BY t.id ORDER BY t.exit_ts, t.id"""


def episoade(executa, mod: str, de_la_ms: int, pana_la_ms: int, acum_ms: int | None = None) -> list[dict]:
    """Episoadele închise în [de_la_ms, pana_la_ms], cu netul din registru. `executa(sql, parametri)` întoarce rândurile
    (de ex. `con.execute` sau `store.query`). Fiecare element: id, exit_ts, side, net (None dacă jurnalul e incomplet),
    complet, motiv, brut, comisioane, finantare, inchideri (numărul de închideri: > 1 înseamnă închideri parțiale)."""
    acum_ms = int(pana_la_ms if acum_ms is None else acum_ms)
    out = []
    for tid, ex, side, net, intr, inch, com, total, valide, gresite, brut, comis, fin in executa(
            _SQL, (acum_ms, mod, int(de_la_ms), int(pana_la_ms))):
        motiv = None
        if not total:
            motiv = "fără nicio înregistrare în jurnal"
        elif not intr:
            motiv = "lipsește comisionul de intrare"
        elif not inch:
            motiv = "lipsește rezultatul închiderii"
        elif inch != com:
            motiv = "închideri fără comision de ieșire (sau invers)"
        elif total != valide or gresite:
            motiv = "sume lipsă sau simbol necorelat"
        elif net is None or not math.isfinite(net):
            motiv = "sumă nevalidă"
        out.append(dict(id=int(tid), exit_ts=int(ex), side=side, net=None if motiv else round(float(net), 10),
                        complet=motiv is None, motiv=motiv, brut=brut, comisioane=comis, finantare=fin or 0.0,
                        inchideri=int(inch or 0)))
    return out
