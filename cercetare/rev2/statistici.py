"""Statistici comune ale cercetării (audit 22.12, punctul 2). Funcții pure, fără pachete externe.
percentila_rang: locul unui rezultat într-o distribuție de martori, cu RANG MEDIU la egalități; întoarce None („neevaluabil”) când
nu există nicio intrare selectată (count = 0) sau distribuția e constantă — un 100 afișat peste 200 de martori identici nu spune nimic."""


def percentila_rang(valori, rezultat, intrari):
    v = list(valori)
    if not intrari or not v or len(set(v)) < 2: return None
    return 100.0 * (sum(x < rezultat for x in v) + 0.5 * sum(x == rezultat for x in v)) / len(v)


def motiv_neevaluabil(valori, intrari):
    if not intrari: return "nicio intrare selectată: toți martorii au 0 intrări"
    if len(set(valori)) < 2: return "distribuția martorilor e constantă"
    return None
