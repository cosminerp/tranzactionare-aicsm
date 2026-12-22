"""Audit 22.12, punctul 3: martorul care alege ALEATOR tot atâtea intrări R07 câte acceptă H-V1, păstrând direcția fiecărei intrări,
ziua, riscul și grupele de lichiditate și volatilitate fixate în protocol (R07_aleator schimbă direcția, deci nu măsoară selecția).
1.000 de semințe predeterminate, fără înlocuire în fiecare grupă. Funcții pure; simulările NU sunt observații de piață în plus."""
import collections, random, statistics

SEMINTE = [2026_12_22_000 + i for i in range(1000)]
PRAG_SPREAD_PB = (5.0, 15.0)            # lichiditate: spreadul la decizie ≤ 5 / 5–15 / > 15 pb (fixat înainte de date)
PRAG_DISTANTA_PCT = (0.6, 1.2)          # volatilitate: distanța stopului / preț ≤ 0,6% / 0,6–1,2% / > 1,2% (fixat înainte de date)


def grupa(e):
    """e: dict cu zi (UTC), sens, spread_pb, distanta_pct. Valoare lipsă → grupa „necunoscut” (nu se ghicește)."""
    def tr(x, pr): return "necunoscut" if x is None else (0 if x <= pr[0] else 1 if x <= pr[1] else 2)
    return (e["zi"], e["sens"], tr(e.get("spread_pb"), PRAG_SPREAD_PB), tr(e.get("distanta_pct"), PRAG_DISTANTA_PCT))


def martor(oportunitati, acceptate_id, valoare=lambda e: e["R"], seminte=SEMINTE):
    """oportunitati: toate intrările R07 mature (dict cu id, zi, sens, spread_pb, distanta_pct, R); acceptate_id: cele alese de H-V1.
    → distribuția sumei pe selecții aleatoare potrivite + câte grupe au alegere reală (mai mulți candidați decât locuri) și câte sunt forțate."""
    gr = collections.defaultdict(list)
    for e in oportunitati: gr[grupa(e)].append(e)
    nec = collections.Counter(grupa(e) for e in oportunitati if e["id"] in acceptate_id)
    reale = sum(1 for g, n in nec.items() if len(gr[g]) > n); fortate = len(nec) - reale
    sume = []
    for s in seminte:
        rnd = random.Random(s); sume.append(sum(valoare(e) for g, n in sorted(nec.items(), key=str) for e in rnd.sample(gr[g], n)))
    ales = sum(valoare(e) for e in oportunitati if e["id"] in acceptate_id)
    sume.sort(); n = len(sume)
    return {"acceptate": sum(nec.values()), "grupe": len(nec), "grupe_cu_alegere_reala": reale, "grupe_fortate": fortate, "suma_HV1": ales,
            "martor_mediana": statistics.median(sume) if sume else None, "martor_p2_5": sume[int(0.025 * n)] if n else None, "martor_p97_5": sume[int(0.975 * n) - 1] if n else None,
            "sume": sume, "evaluabil": reale > 0 and len(set(sume)) > 1}
