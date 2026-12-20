"""ASTRA 02 secț. 5 f și 6 — execuția virtuală: momentul intrării, ieșirea la termenul comun al cohortei și costul.

Momentul intrării: o decizie scrisă la t (răspunsul primit și validat, sau decizia locală înghețată) se execută la PRIMA
cotație executabilă validă de la t + latență încolo, în fereastra permisă. Niciun preț de dinainte de t + latență; niciun
maxim/minim de dinainte de intrare. Cu bare de 1 minut: numai deschiderea barei care începe strict după t + latență,
marcată separat ca aproximare. Fără cotații potrivite: NECUNOSCUT (nu se inventează execuții, nu se împrumută netul M26).

Costul: cumperi la ask, vinzi la bid (spreadul e deja în preț și NU se mai adaugă o dată), plus comision și alunecare la ambele
capete, plus finanțarea cu semn. Spread absent ≠ spread zero măsurat: fără bid și ask nu există cost minim cunoscut → intrare blocată.
Diferența găsită în aplicație (20.12.2026): cost.scor_economic pune 5 pb când spreadul lipsește (2×5 + 2×3 + 5 = 21 pb), iar
PaperBroker._fill pune 0 (2×5 + 2×3 = 16 pb). La 1.000 USD și +18 pb brut: 16 pb → +0,20 USD, 21 pb → −0,30 USD.
"""
from __future__ import annotations

import bisect
import math

LATENTA_S = 1.0                 # întârzierea de execuție simulată după scrierea deciziei
FEREASTRA_INTRARE_S = 300       # după 5 minute fără cotație executabilă: NEEXECUTAT
TOLERANTA_IESIRE_S = 120        # ieșirea: prima cotație validă de la E + 3600 încolo, cel mult 2 minute
VECHIME_MAX_S = 15              # o cotație neschimbată de mai mult de atât nu mai e „executabilă” fără un rând de control
COMISION_PB = 5.0               # pe sens (broker.FEE_RATE = 0,05%)
ALUNECARE_PB = 3.0              # pe sens (broker.SLIPPAGE = 0,03%)
NOMINAL_USD = 1000.0


def _ok(x) -> bool:
    return isinstance(x, (int, float)) and math.isfinite(x) and x > 0


def valida(q) -> bool:
    """q = (t, bid, ask, ...): ambele părți prezente, pozitive, neîncrucișate."""
    return q is not None and len(q) >= 3 and _ok(q[1]) and _ok(q[2]) and q[2] >= q[1]


def prima_cotatie(cotatii, de_la: float, pana_la: float):
    """Prima cotație validă cu de_la ≤ t ≤ pana_la (lista ordonată după t). None dacă nu există."""
    for q in cotatii:
        if q[0] < de_la: continue
        if q[0] > pana_la: return None
        if valida(q): return q
    return None


def spread_pb(bid, ask):
    """Spread măsurat în pb (poate fi exact 0). None = spread ABSENT (lipsește o parte) — nu e 0."""
    if not (_ok(bid) and _ok(ask)) or ask < bid: return None
    return (ask - bid) / ((ask + bid) / 2) * 1e4


def cost_estimat_pb(spread, comision_pb: float = COMISION_PB, alunecare_pb: float = ALUNECARE_PB):
    """Costul dus-întors estimat înainte de intrare. Spread absent → None: costul minim nu se poate determina → intrare blocată."""
    if spread is None: return None
    return round(2 * comision_pb + 2 * alunecare_pb + spread, 6)


def rezultat_usd(nominal_usd: float, brut_pb: float, cost_pb: float) -> float:
    """Aritmetica simplă: 1.000 USD × (18 − 16) pb = +0,20 USD; 1.000 × (18 − 21) pb = −0,30 USD."""
    return round(nominal_usd * (brut_pb - cost_pb) / 1e4, 6)


def intrare(cotatii, t_decizie: float, sens: int, latenta_s: float = LATENTA_S, fereastra_s: float = FEREASTRA_INTRARE_S) -> dict:
    """Prețul accesibil după decizie: LONG la ask, SHORT la bid, din prima cotație validă de la t_decizie + latență."""
    de_la = t_decizie + latenta_s
    q = prima_cotatie(cotatii, de_la, de_la + fereastra_s)
    if q is None:
        return {"stare": "NECUNOSCUT", "motiv": f"nicio cotație executabilă între {de_la:.0f} și {de_la + fereastra_s:.0f}", "de_la": de_la}
    pret = q[2] if sens > 0 else q[1]
    return {"stare": "EXECUTAT", "t": q[0], "pret": pret, "bid": q[1], "ask": q[2], "spread_pb": round(spread_pb(q[1], q[2]), 4),
            "funding": q[3] if len(q) > 3 else None, "funding_cunoscut": bool(q[4]) if len(q) > 4 else False, "de_la": de_la, "aproximare": None}


def intrare_bare(bare, t_decizie: float, sens: int, latenta_s: float = LATENTA_S, fereastra_s: float = FEREASTRA_INTRARE_S) -> dict:
    """Cu bare (ts_început, o, h, l, c): numai deschiderea barei care începe STRICT după t_decizie + latență. Aproximare marcată:
    o bară nu are bid/ask, deci spreadul trebuie adus separat (altfel costul e necunoscut)."""
    de_la = t_decizie + latenta_s
    for b in bare:
        if b[0] > de_la:
            if b[0] > de_la + fereastra_s: break
            if _ok(b[1]):
                return {"stare": "EXECUTAT", "t": b[0], "pret": b[1], "bid": None, "ask": None, "spread_pb": None, "de_la": de_la,
                        "aproximare": "deschiderea barei de 1 minut de după decizie (nu o cotație)"}
    return {"stare": "NECUNOSCUT", "motiv": "nicio bară începută după decizie în fereastră", "de_la": de_la}


def iesire(cotatii, termen: float, sens: int, toleranta_s: float = TOLERANTA_IESIRE_S) -> dict:
    """La termenul comun al cohortei (E + 3600): LONG se închide la bid, SHORT la ask; prima cotație validă de la termen încolo."""
    q = prima_cotatie(cotatii, termen, termen + toleranta_s)
    if q is None:
        return {"stare": "NECUNOSCUT", "motiv": f"nicio cotație validă în {int(toleranta_s)} s după termen"}
    return {"stare": "EXECUTAT", "t": q[0], "pret": q[1] if sens > 0 else q[2], "bid": q[1], "ask": q[2], "spread_pb": round(spread_pb(q[1], q[2]), 4)}


def net(sens: int, intr: dict, ies: dict, nominal_usd: float = NOMINAL_USD, comision_pb: float = COMISION_PB, alunecare_pb: float = ALUNECARE_PB) -> dict:
    """Rezultatul realizat în simulare. Brutul se socotește între prețurile executabile (spreadul e deja inclus); costul adăugat e
    numai comisionul și alunecarea la ambele capete; finanțarea are semn (LONG plătește când rata e pozitivă)."""
    if intr.get("stare") != "EXECUTAT" or ies.get("stare") != "EXECUTAT":
        return {"stare": "NECUNOSCUT", "motiv": intr.get("motiv") if intr.get("stare") != "EXECUTAT" else ies.get("motiv")}
    if ies["t"] <= intr["t"]:
        return {"stare": "NECUNOSCUT", "motiv": "ieșirea ar fi înaintea intrării (decizie după termen)"}
    if intr.get("spread_pb") is None and intr.get("aproximare"):
        return {"stare": "BLOCAT", "motiv": "spread absent la intrare: costul minim nu se poate determina"}
    brut = sens * (ies["pret"] / intr["pret"] - 1) * 1e4
    ore = max(0.0, (ies["t"] - intr["t"]) / 3600.0)
    rata = intr.get("funding") if intr.get("funding_cunoscut") else None
    fin_pb = (-sens * rata * ore * 1e4) if rata is not None else 0.0
    adaugat = 2 * comision_pb + 2 * alunecare_pb
    net_pb = brut - adaugat + fin_pb
    return {"stare": "REALIZAT", "brut_pb": round(brut, 4), "cost_adaugat_pb": adaugat, "spread_intrare_pb": intr.get("spread_pb"),
            "spread_iesire_pb": ies.get("spread_pb"), "finantare_pb": round(fin_pb, 4), "finantare_cunoscuta": rata is not None,
            "net_pb": round(net_pb, 4), "net_usd": round(nominal_usd * net_pb / 1e4, 6), "nominal_usd": nominal_usd,
            "durata_s": round(ies["t"] - intr["t"], 1)}


def mid(q):
    return (q[1] + q[2]) / 2 if valida(q) else None


def conditie_indeplinita(cond: str, cot_sim, cot_btc, t: float, nivele: dict | None = None):
    """Condiție observabilă pentru ASTEAPTA, verificată numai cu cotații de până la t (inclusiv). True/False/None (nu se poate spune)."""
    def ultima(cot, pana):
        i = bisect.bisect_right(cot, pana, key=lambda q: q[0]) - 1          # cotațiile sunt ordonate după t
        while i >= 0 and not valida(cot[i]): i -= 1
        return cot[i] if i >= 0 else None
    acum = ultima(cot_sim, t)
    if acum is None or t - acum[0] > VECHIME_MAX_S: return None
    if cond in ("r5_devine_pozitiv", "r5_devine_negativ", "btc_r15_pozitiv", "btc_r15_negativ"):
        btc = cond.startswith("btc"); cot = cot_btc if btc else cot_sim; dt = 900 if btc else 300
        a, b = ultima(cot, t - dt), ultima(cot, t)
        if a is None or b is None or t - dt - a[0] > VECHIME_MAX_S: return None
        r = mid(b) / mid(a) - 1
        return r > 0 if cond.endswith("pozitiv") else r < 0
    sp = spread_pb(acum[1], acum[2])
    if cond == "spread_sub_5pb": return sp is not None and sp < 5
    if cond == "spread_peste_20pb": return sp is not None and sp > 20
    if cond in ("pret_sub_q10", "pret_peste_q90"):
        if not nivele or nivele.get("mid0") is None: return None
        q = nivele.get("q10" if cond == "pret_sub_q10" else "q90")
        if q is None: return None
        prag = nivele["mid0"] * (1 + q / 1e4)
        return mid(acum) < prag if cond == "pret_sub_q10" else mid(acum) > prag
    return None


def confirmare(cond: str, cot_sim, cot_btc, de_la: float, pana_la: float, nivele=None):
    """Primul moment din [de_la, pana_la] la care condiția e îndeplinită (verificată la fiecare cotație nouă). None = neconfirmată."""
    for q in cot_sim:
        if q[0] < de_la: continue
        if q[0] > pana_la: break
        if conditie_indeplinita(cond, cot_sim, cot_btc, q[0], nivele): return q[0]
    return None
