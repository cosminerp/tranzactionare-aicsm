"""Mandatul 19 §2 — cele trei surse ale rezultatului, pe exact aceleași decizii executate (numai citire).

Pentru fiecare intrare executată a portofoliului (m15_intentii, „executat”, trade_id unic, simbol și sens potrivite, intrarea în
primele 60 s după închiderea barei) se iau rezultatele virtuale ale laboratorului la 6 h pe ambele sensuri, după cost (L, S;
lab_scenarii, h = 6). A = rezultatul în sensul ales; M = (L + S) / 2 = moneda pe aceeași piață și oră:
- A − M = contribuția alegerii sensului (înaintea diferențelor de administrare);
- max(L, S) ≤ 0 = nici sensul bun ales retrospectiv nu salva poziția ținută 6 h (selecție fără mișcare suficientă);
- A ≤ 0 și opusul > 0 = sens greșit.
Rezultatele sunt virtuale (bp pe expunere), separate de registrul contabil; nu se adună cu execuțiile. Costurile sunt deja în
L și S și nu se scad a doua oară. Excluderile se numără pe motive. Frecvența egalităților / a ambelor estimări negative vine
din `m19_decizii` (prospectiv, de la instalarea M19); pentru perioada anterioară e „necunoscută” (scorurile ambelor sensuri nu
erau păstrate la decizie)."""
from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict

H = 3_600_000


def _t(con, n) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (n,)).fetchone() is not None


def _sumar(v) -> dict:
    ales = [a for a, _, _ in v]
    moneda = [(a + b) / 2 for a, b, _ in v]
    mx = [max(a, b) for a, b, _ in v]
    avg = statistics.mean
    return {"n": len(v), "bare": len({t for _, _, t in v}), "ales_pb": round(avg(ales), 2), "moneda_pb": round(avg(moneda), 2),
            "contributie_sens_pb": round(avg(ales) - avg(moneda), 2), "maxim_retrospectiv_pb": round(avg(mx), 2),
            "niciun_sens_profitabil": sum(m <= 0 for m in mx), "numai_opusul_profitabil": sum(a <= 0 and b > 0 for a, b, _ in v),
            "profitabile_in_sensul_ales": sum(a > 0 for a in ales)}


def surse(con, de_la_ms: int = 0, max_intarziere_ms: int = 60_000) -> dict:
    if not all(_t(con, n) for n in ("m15_intentii", "trades", "lab_scenarii")):
        return {"stare": "date insuficiente: lipsesc tabelele m15_intentii / trades / lab_scenarii"}
    rows = con.execute("""WITH a AS (SELECT trade_id, MIN(bara_ts) t, MIN(simbol) sym, MIN(sens) side, MIN(tip) tip, COUNT(*) nr
        FROM m15_intentii WHERE stare = 'executat' AND trade_id IS NOT NULL GROUP BY trade_id)
        SELECT a.trade_id, a.t, a.sym, a.side, a.tip, a.nr, tr.entry_ts, tr.symbol, tr.side, s.net_long_pb, s.net_short_pb
        FROM a INNER JOIN trades tr ON tr.id = a.trade_id
        LEFT JOIN lab_scenarii s ON s.symbol = a.sym AND s.ts = a.t AND s.h = 6
        WHERE tr.mode = 'simulare' AND tr.entry_ts >= ? ORDER BY tr.entry_ts""", (int(de_la_ms),)).fetchall()
    toate_intentii = con.execute("SELECT COUNT(*) FROM m15_intentii WHERE stare = 'executat'").fetchone()[0]
    ex = Counter()
    seg: dict = defaultdict(list)
    episoade = []
    for tid, t, sym, side, tip, nr, ets, tsym, tside, l, r in rows:
        if nr != 1 or tsym != sym or side not in (-1, 1) or str(tside).lower() != ("long" if side == 1 else "short"):
            ex["identitate nepotrivită"] += 1
            continue
        if t is None or not 0 <= ets - t - H <= max_intarziere_ms:
            ex[f"intrare peste {max_intarziere_ms // 1000} s după bară sau altă bară"] += 1
            continue
        if l is None or r is None or not (math.isfinite(l) and math.isfinite(r)):
            ex["fără scenariu matur pe ambele sensuri"] += 1
            continue
        a, b = (l, r) if side == 1 else (r, l)
        x = (a, b, t)
        zi = str(__import__("datetime").datetime.utcfromtimestamp(t / 1000).date())
        for k in ("toate", "tip:" + str(tip), "zi:" + zi, "sens:" + ("LONG" if side == 1 else "SHORT"), "simbol:" + str(sym).split("/")[0]):
            seg[k].append(x)
        episoade.append({"trade_id": int(tid), "simbol": sym, "bara_ts": int(t), "sens": int(side), "tip": tip, "A_pb": round(a, 2),
                         "opus_pb": round(b, 2), "M_pb": round((a + b) / 2, 2)})
    out = {"intrari_asociate": len(rows), "intrari_executate_total": int(toate_intentii),
           "fara_asociere_sql": int(toate_intentii) - len(rows), "excluderi": dict(ex),
           "grupe": {k: _sumar(v) for k, v in seg.items() if k == "toate" or not k.startswith(("zi:", "simbol:"))},
           "pe_zile": {k[3:]: _sumar(v) for k, v in sorted(seg.items()) if k.startswith("zi:")},
           "pe_simbol": {k[7:]: _sumar(v) for k, v in sorted(seg.items(), key=lambda kv: -len(kv[1])) if k.startswith("simbol:")},
           "episoade_ultimele": episoade[-50:],
           "nota": "rezultate virtuale la 6 h (bp), costuri incluse o singură dată; nu se adună cu registrul contabil"}
    out["acoperire_pct"] = round(100 * len(episoade) / max(1, len(rows)), 1)
    out["max_intarziere_s"] = max_intarziere_ms // 1000
    d = sorted(ets - t - H for _, t, _, _, _, _, ets, _, _, _, _ in rows if t is not None and ets is not None)
    if d:
        out["intarziere_intrare_s"] = {"n": len(d), "mediana": round(d[len(d) // 2] / 1000), "p90": round(d[9 * len(d) // 10] / 1000),
                                       "sub_60s": sum(0 <= x <= 60_000 for x in d)}
    if _t(con, "m19_decizii"):
        r = con.execute("SELECT COUNT(*), SUM(eticheta = 'neutru'), SUM(e_long_pb <= 0 AND e_short_pb <= 0), SUM(ales), "
                        "SUM(ales AND eticheta = 'neutru'), MIN(ts) FROM m19_decizii").fetchone()
        out["frecventa_decizii"] = {"candidati": int(r[0] or 0), "egalitati_neutru": int(r[1] or 0), "ambele_negative": int(r[2] or 0),
                                     "alese": int(r[3] or 0), "alese_neutre": int(r[4] or 0), "de_la_ms": r[5],
                                     "inainte_de_m19": "necunoscut (scorurile ambelor sensuri nu erau păstrate la decizie)"}
    return out
