"""Nicio poziție de câțiva dolari (hotărârea proprietarului, 27.12.2026: „ce rost are o poziție de 2 USD?”).

Suma pusă pe fiecare parte (LONG, SHORT; la contul curajos și monede, companii) rămâne cea ieșită din calcul, dar stă în mai puține poziții, cele mai mari, fiecare de cel puțin `minim` USD.
O poziție mică deschisă înainte nu se închide de la noi: stă cum e până când semnalul ei nu o mai vrea; dacă semnalul crește destul, crește și ea.
Probat pe 13.07.2022–23.12.2026 înainte de instalare: cercetare/pozitii_mici/README.md. Funcție pură, folosită de amândouă conturile."""
MINIM = 200.0            # USD: cea mai mică poziție care se deschide
AVANS = 1.5              # o poziție ținută rămâne în listă și dacă e cu o treime sub prag: altfel s-ar închide și redeschide în fiecare zi
INTINDERE = 3.0          # suma unei părți nu se îngrămădește de mai mult de trei ori peste cât spune calculul la o piață


def concentreaza(dorit: dict, tinut: dict, minim: float = MINIM, grupa=lambda p: "", avans: float = AVANS, intindere: float = INTINDERE) -> dict:
    """{piața: USD cu semn} după regulă. `dorit` = ce spune calculul; `tinut` = ce ține contul acum (USD cu semn, la prețul de acum)."""
    parti, o = {}, {}
    for p, u in dorit.items():
        if u:
            parti.setdefault((u > 0, grupa(p)), []).append((p, abs(u)))
    for (sus, _), L in parti.items():
        semn = 1.0 if sus else -1.0
        L = sorted(((a * (avans if tinut.get(p, 0.0) * semn >= minim / 2 else 1.0), a, p) for p, a in L), key=lambda x: (-x[0], x[2]))
        total, strans, bune, n = sum(a for _, a, _ in L), 0.0, 0, 0
        for n, (k, a, _) in enumerate(L, 1):                    # cele mai mari n, cât timp și cea mai mică dintre ele trece pragul după ce primește partea celor lăsate afară
            strans += a
            if k * min(total / strans, intindere) >= minim:
                bune = n
        if bune:
            x = min(total / sum(a for _, a, _ in L[:bune]), intindere)
            o.update({p: semn * a * x for _, a, p in L[:bune]})
    for p, h in tinut.items():
        if h and abs(h) < minim and p not in o and dorit.get(p, 0.0) * h > 0:
            o[p] = h                                            # mică și încă dorită: stă cum e
    return o


def se_muta(dorit: float, tinut: float, minim: float = MINIM, banda: float = 0.25) -> bool:
    """O poziție ținută se ajustează numai cu o sumă care contează: cel puțin jumătate din prag și un sfert din poziție. Deschiderea, închiderea și întoarcerea trec mereu."""
    if not dorit or not tinut or (dorit > 0) != (tinut > 0):
        return dorit != tinut
    return abs(dorit - tinut) >= max(minim / 2, banda * abs(tinut)) - 1e-9


def tinte(dorit: dict, tinut: dict, limita: dict, minim: float = MINIM, grupa=lambda p: "") -> dict:
    """`concentreaza`, cu cât încape pe fiecare piață (`limita`, USD), înainte și după: strânsul într-o piață mică nu trece peste volumul ei."""
    taie = lambda p, u: max(-limita.get(p, abs(u)), min(limita.get(p, abs(u)), u))
    o = {}
    for p, u in concentreaza({p: taie(p, u) for p, u in dorit.items()}, tinut, minim, grupa).items():
        h = tinut.get(p, 0.0)
        if u != h:                                              # altfel e una mică, ținută cum e
            u = taie(p, u)
            if abs(u) < minim / 2:
                u = h if h * u > 0 and abs(h) < minim else 0.0
        if u:
            o[p] = u
    return o


def factori(dorit: dict, scor: dict, tarie: float = 0.5) -> dict:
    """{piața: de câte ori mai mare}, după părerea analistului (pariuai/analist). Pe fiecare parte (LONG, SHORT) banii rămân aceiași, dar merg mai mult la cele pe care le crede mai bune decât vecinele lor; cel mult dublu, cel puțin zero.
    dorit: USD cu semn; scor: {piața: (pentru LONG, pentru SHORT)}, gol cât timp analistul nu și-a trecut examenul."""
    F = {}
    for i, s in ((0, 1), (1, -1)):
        L = [(p, abs(u), float(scor[p][i])) for p, u in dorit.items() if u * s > 0 and p in scor and scor[p][i] == scor[p][i]]
        if len(L) < 3:
            continue
        m = sum(x for _, _, x in L) / len(L)
        ab = (sum((x - m) ** 2 for _, _, x in L) / len(L)) ** 0.5
        f = [min(max(1.0 + tarie * (x - m) / ab, 0.0), 2.0) if ab > 1e-12 else 1.0 for _, _, x in L]
        k = sum(a for _, a, _ in L) / max(sum(a * y for (_, a, _), y in zip(L, f)), 1e-12)
        F.update({p: y * k for (p, _, _), y in zip(L, f)})
    return F
