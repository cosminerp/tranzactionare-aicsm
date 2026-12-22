"""Audit 22.12, punctul 1: reevaluare COMUNĂ a brațelor (agentul de execuție „imediat”, PaperBroker, Astra) — aceleași presupuneri,
aceleași cantități, comision pe noționalul fiecărei execuții, aceeași finanțare. Rezultatul NATIV al fiecărui model rămâne alături
(nu se rescrie nimic retroactiv); netul comparabil e cel care poate fi folosit ca aceeași etichetă. Funcții pure, fără module TAI.

Convenții: sens = +1 LONG / −1 SHORT; intrarea LONG se face la ask, ieșirea la bid (SHORT invers); `alunecare` = fracție din mijloc,
adăugată în defavoarea noastră la fiecare capăt; `comision` = fracție din noționalul fiecărei execuții; finanțarea e semnată (USD).
Costul cu semn la intrare = sens × cantitate × (preț efectiv − mijloc la decizie); la ieșire sensul se inversează. Un preț mai bun
decât referința dă o economie (cost negativ). Spreadul nu se adună a doua oară: e deja în prețul efectiv."""
import math

REGIM_CONSERVATOR = {"comision": 0.0005, "alunecare": 0.0003}       # regimul curent al simulării (PaperBroker)
REGIM_FARA_ALUNECARE = {"comision": 0.0005, "alunecare": 0.0}       # presupunerea agentului de execuție


def comparabil(sens, cantitate, bid_in, ask_in, bid_out, ask_out, comision, alunecare, finantare_usd=0.0, mijloc_decizie=None,
               cantitate_executata=None):
    """Netul comparabil al unei intrări + ieșiri, cu descompunerea explicită. `cantitate_executata` < `cantitate` = umplere parțială
    (restul e cantitate ratată: rezultat 0, raportată separat)."""
    q = float(cantitate if cantitate_executata is None else cantitate_executata)
    m_in, m_out = (bid_in + ask_in) / 2, (bid_out + ask_out) / 2
    m_dec = m_in if mijloc_decizie is None else float(mijloc_decizie)
    p_in = (ask_in if sens > 0 else bid_in) + sens * alunecare * m_in
    p_out = (bid_out if sens > 0 else ask_out) - sens * alunecare * m_out
    miscare_pana_la_executie = sens * q * (m_in - m_dec)
    miscare_la_mijloc = sens * q * (m_out - m_in)
    spread = -q * ((ask_in - bid_in) / 2 + (ask_out - bid_out) / 2)
    alun = -q * alunecare * (m_in + m_out)
    com = -q * comision * (p_in + p_out)
    net = sens * q * (p_out - p_in) + com + finantare_usd
    cost_intrare = sens * q * (p_in - m_dec); cost_iesire = -sens * q * (p_out - m_out)
    return {"net_usd": net, "pret_intrare": p_in, "pret_iesire": p_out, "cantitate_executata": q, "cantitate_ratata": float(cantitate) - q,
            "descompunere": {"miscare_la_mijloc": miscare_la_mijloc, "spread": spread, "alunecare": alun, "comisioane": com, "finantare": finantare_usd},
            "miscare_pana_la_executie": miscare_pana_la_executie, "cost_cu_semn_intrare": cost_intrare, "cost_cu_semn_iesire": cost_iesire,
            "identitate": abs(miscare_la_mijloc + spread + alun + com + finantare_usd - net) < 1e-9}


# ---- rezultatele NATIVE, recalculate independent din formulele inspectate la 7e1891d (numai pentru a le pune alături)
def nativ_agent(sens, q, bid_in, ask_in, bid_out, ask_out, comision=0.0005):
    a = ask_in if sens > 0 else bid_in; b = bid_out if sens > 0 else ask_out
    return sens * q * (b - a) - q * comision * (a + b)


def nativ_broker(sens, q, bid_in, ask_in, bid_out, ask_out, comision=0.0005, alunecare=0.0003):
    m0, m1 = (bid_in + ask_in) / 2, (bid_out + ask_out) / 2
    pin = m0 * (1 + sens * ((ask_in - bid_in) / m0 / 2 + alunecare)); pout = m1 * (1 - sens * ((ask_out - bid_out) / m1 / 2 + alunecare))
    return q * (sens * (pout - pin) - comision * (pin + pout))


def nativ_astra(sens, q, bid_in, ask_in, bid_out, ask_out, cost_pb=16.0, nominal=1000.0):
    a = ask_in if sens > 0 else bid_in; b = bid_out if sens > 0 else ask_out
    return nominal * (sens * (b / a - 1) - cost_pb / 1e4)


def trei_brate(sens, q, bid_in, ask_in, bid_out, ask_out, regim=REGIM_CONSERVATOR, finantare_usd=0.0):
    """Nativ lângă comparabil pentru cele trei brațe; diferența fiecăruia față de comparabil, explicată."""
    c = comparabil(sens, q, bid_in, ask_in, bid_out, ask_out, regim["comision"], regim["alunecare"], finantare_usd)
    m_in, m_out = (bid_in + ask_in) / 2, (bid_out + ask_out) / 2
    nat = {"agent_imediat": nativ_agent(sens, q, bid_in, ask_in, bid_out, ask_out), "paper_broker": nativ_broker(sens, q, bid_in, ask_in, bid_out, ask_out),
           "astra": nativ_astra(sens, q, bid_in, ask_in, bid_out, ask_out, nominal=q * (ask_in if sens > 0 else bid_in))}
    expl = {"agent_imediat": "fără alunecare: +%.6f USD față de regim" % (q * regim["alunecare"] * (m_in + m_out) * (1 + regim["comision"] * 0) ),
            "paper_broker": "același regim (bid/ask + alunecare + comision pe fiecare execuție)",
            "astra": "cost fix de 16 pb pe nominalul inițial în loc de comision și alunecare pe fiecare execuție"}
    return {"comparabil": c, "nativ": nat, "diferenta_nativ_minus_comparabil": {k: v - c["net_usd"] for k, v in nat.items()}, "explicatie": expl}
