"""TAI-SCALP-01 secț. 8 — decizia LONG / SHORT / așteptare, cu explicația în cifre, și mărimea în USD.

Numai cercetare și afișare: nu importă brokerul, nu trimite ordine, nu intră în decizia aplicației.
Levierul nu apare aici dinadins: la aceeași mărime a poziției el schimbă marja și riscul de lichidare, nu câți dolari aduce o mișcare.
"""
VERSIUNE = "scalp-decizie-1"
MARIMI_USD = (100, 500, 1000, 2500)
TINTE_USD = (1, 3, 5)


def miscare_necesara_pb(cost_pb: float, tinta_usd: float, marime_usd: float) -> float:
    """Câți pb trebuie să se miște prețul în favoarea noastră ca să rămână `tinta_usd` după cost."""
    if marime_usd <= 0: raise ValueError("mărimea trebuie să fie pozitivă")
    return cost_pb + 10_000.0 * tinta_usd / marime_usd


def tabel_marime(cost_pb: float = 21.0):
    return [{"marime_usd": n, "tinta_usd": t, "miscare_necesara_pb": round(miscare_necesara_pb(cost_pb, t, n), 1)} for n in MARIMI_USD for t in TINTE_USD]


def decide(p_sus: float, marime_miscare_pb: float, cost_pb: float, marime_usd: float = 1000.0, *, eroare_p: float = 0.05,
           varsta_date_s: float = 0.0, varsta_max_s: float = 120.0, acoperire: float = 1.0, pozitie: int = 0, cost_inchidere_pb: float = 0.0) -> dict:
    """p_sus = probabilitatea calculată ca prețul să urce; marime_miscare_pb = mărimea obișnuită a mișcării pe orizont (mediana).
    Câștigul așteptat LONG = (2p − 1) × mărimea − costul; SHORT = oglinda. Se cere ca și varianta prudentă (p mutat cu `eroare_p`
    împotriva noastră) să rămână pe plus. Întoarcerea unei poziții plătește întâi închiderea celei vechi.
    → {"decizie", "ev_long_pb", "ev_short_pb", "ev_prudent_pb", "usd_asteptat", "de_ce"}"""
    if not 0.0 <= p_sus <= 1.0: raise ValueError("p_sus trebuie să fie între 0 și 1")
    ev = {1: (2 * p_sus - 1) * marime_miscare_pb - cost_pb, -1: (1 - 2 * p_sus) * marime_miscare_pb - cost_pb}
    for d in (1, -1):
        if pozitie == -d: ev[d] -= cost_inchidere_pb               # întoarcere: se închide întâi poziția veche
    d = 1 if ev[1] >= ev[-1] else -1
    p_prud = p_sus - d * eroare_p
    prud = d * (2 * p_prud - 1) * marime_miscare_pb - cost_pb - (cost_inchidere_pb if pozitie == -d else 0.0)
    out = {"ev_long_pb": round(ev[1], 2), "ev_short_pb": round(ev[-1], 2), "ev_prudent_pb": round(prud, 2),
           "usd_asteptat": round(ev[d] * marime_usd / 10_000, 2), "miscare_pt_1_usd_pb": round(miscare_necesara_pb(cost_pb, 1, marime_usd), 1)}
    nume = "LONG" if d > 0 else "SHORT"
    cifre = (f"probabilitate de urcare {100 * p_sus:.1f}%, mișcare obișnuită {marime_miscare_pb:.0f} pb, cost {cost_pb:.1f} pb → "
             f"LONG {ev[1]:+.1f} pb, SHORT {ev[-1]:+.1f} pb; varianta prudentă {prud:+.1f} pb")
    if varsta_date_s > varsta_max_s:
        out.update(decizie="ASTEPTARE", de_ce=f"date vechi de {varsta_date_s:.0f} s (cel mult {varsta_max_s:.0f} s); " + cifre)
    elif acoperire < 0.5:
        out.update(decizie="ASTEPTARE", de_ce=f"acoperire slabă a datelor ({100 * acoperire:.0f}%); " + cifre)
    elif ev[d] <= 0:
        out.update(decizie="ASTEPTARE", de_ce="nicio direcție nu acoperă costul; " + cifre)
    elif prud <= 0:
        out.update(decizie="ASTEPTARE", de_ce="avantajul nu rămâne pe plus dacă probabilitatea e greșită cu " + f"{100 * eroare_p:.0f} puncte; " + cifre)
    else:
        out.update(decizie=nume, de_ce=cifre + f"; la {marime_usd:.0f} USD înseamnă {out['usd_asteptat']:+.2f} USD așteptat")
    return out
