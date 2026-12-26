"""Casierul: cât capital și cât risc primește fiecare motor al contului curajos. Numai funcții pure: fără rețea, fără fișiere, fără ceas.

Drumul banilor:
  1. părerea (`parere`, o dată pe zi). Fiecare motor vine cu o cerere: cât loc ar folosi, câștigul cinstit pe zi (din studiu, deja micșorat), abaterea și cât pierde într-o zi ca 10.10.2025.
     Despre câștig sunt patru adevăruri posibile: motorul pierde puțin, nu aduce nimic, aduce cât câștigul cinstit, aduce de două ori atât (tot ce a arătat studiul). Pornesc cu șansele 5, 25, 40 și
     30 din 100, iar fiecare zi vie le mută (Bayes). O zi cântărește (câștig cinstit / abatere)², deci fiecare motor e crezut cu viteza lui: la plasa mare 15 zile vii spun cât studiul, la direcție 12
     ani. O zi, oricât de bună, contează cel mult cât 4 abateri; zilele vechi se uită încet, fiindcă un avantaj ține cam un an. La fel se corectează abaterea și pierderea dintr-o cădere;
  2. mărimea (`imparte`, la fiecare minut): părțile care fac cea mai mare creșterea contului întreg = câștigurile, minus riscul comun de zi cu zi, minus pierderea comună dintr-o zi de prăbușire;
  3. urcușul: un motor crește cu cel mult 1/URCUS din cererea lui pe zi și scade pe loc. Unul nou pornește de jos;
  4. plafoanele treptei: `convingere.imparte` (expunere, marjă, supraviețuirea unei zile ca 10.10.2025).
Un motor care nu mai merită ajunge la zero și stă în rezervă; contul lui de umbră merge mai departe, deci zilele bune îl pot aduce înapoi.

Cifrele alese și dovada: s_casier/livrare/README.md (25.12.2026)."""
from __future__ import annotations

import math
import statistics
from datetime import date

from . import convingere

PARTE_KELLY = 0.6                                            # cât din Kelly se pune pe contul întreg, la orice treaptă: părerile despre motoare sunt nesigure
AVANTAJUL_TINE = 365.0                                       # zile: cam cât ține un avantaj până se schimbă; de aici vine cât de repede se uită zilele vechi
URCUS = 30                                                   # zile: de la zero la toată cererea, cel mai repede
NESIGURANTA = 1.0                                            # câștigul cinstit e jumătate din studiu, ± tot atât: motorul poate fi fals (0) sau întreg (2 ×)
ADEVARURI = ((-1.3, 0.05), (-1.0, 0.25), (0.0, 0.40), (1.0, 0.30))      # (de câte nesiguranțe e departe de câștigul cinstit, șansa de pornire)
ZILE_ABATERE, PRABUSIRI_STUDIU = 15.0, 2.0                   # cât cântăresc studiul despre abatere (în zile) și cel despre pierderea de prăbușire (în zile ca 10.10.2025)
TAIE, TAIE_PIERDERE = 4.0, 10.0                              # o zi obișnuită contează cel mult cât 4 abateri; la socoteala abaterii, o pierdere cel mult cât 10: motorul care sare singur în aer
                                                             # primește mult mai puțin după aceea
PRAG_CADERE, CADEREA_10_10 = 0.08, 0.41                      # zi de cădere: moneda mediană a pierdut cel puțin 8% într-o oră (de 6,2 ori pe an, din 2022); la 10.10.2025 a pierdut 41%
O_PRABUSIRE_LA = 320.0                                       # zile: atât de rar ar trebui să vină o zi ca 10.10.2025 ca să coste cât cele 29 de căderi din 4,7 ani, cu stocul umplut în medie pe 60%
UMPLERE, MARE = 0.6, 0.75                                    # într-o cădere mai mică decât trei sferturi din 10.10.2025 se așteaptă 60% din pierderea pe măsura ei: stocul nu apucă să se umple tot
LA_INCHIDERE = 0.55                                          # cât rămâne la închiderea zilei din pierderea de la clipa cea mai rea, când fișa motorului nu spune altfel
CORELATIE, LA_FEL = 0.15, 0.5                                # cât merg împreună două motoare într-o zi obișnuită: oarecare, respectiv de același fel (două plase)
PASI_MAX = 10000                                             # peste atâtea treceri împărțirea nu se mai așază: se aruncă o eroare, ca socoteala să nu țină niciodată contul în loc
REZERVA, MISCARE = 0.05, 0.02                                # sub 5% din cerere motorul e în rezervă; mutările sub 2 puncte nu se povestesc
ZILE_POVESTE = 14


# ---------------------------------------------------------------- cererea și ziua vie
def _abatere(c: dict, valoare: float, kelly: float) -> float:
    """Abaterea pe zi a cererii, în USD; lipsă = cât ar avea dacă cererea ar fi la mărimea lui Kelly."""
    x = c.get("abatere_zi_usd")
    return float(x) if x is not None else math.sqrt(max(float(c["castig_zi_usd"]), 0.0) * max(valoare, 0.0) * kelly)


def _cadere(c: dict) -> float:
    """Cât costă pe toată cererea o zi ca 10.10.2025, la închidere, în USD. Dacă fișa motorului spune cât îl costă căderile pe zi (`caderi_zi_usd`), de acolo se ia; altfel, din pierderea la minimul zilei."""
    x = c.get("caderi_zi_usd")
    return max(float(x), 0.0) * O_PRABUSIRE_LA if x is not None else LA_INCHIDERE * max(float(c.get("pierdere_soc_usd") or 0.0), 0.0)


def ziua(zi: str, net_usd: float, cerere: dict, valoare: float, parte: float = 1.0, prabusire: float = 0.0, umbra: bool = False, acoperire: float = 1.0) -> dict | None:
    """Rândul unei zile încheiate, gata de păstrat (JSON). `net_usd`: ce a ieșit la partea dată din cerere; contul de umbră are partea 1 și e de preferat, fiindcă merge și când motorul nu primește bani.
    `prabusire`: de la funcția cu același nume. `acoperire`: cât din zi a mers cu date bune (0–1); dintr-o jumătate de zi se așteaptă jumătate din câștig. Sub 5% din cerere sau sub 10% din zi: None."""
    if not parte >= REZERVA or not acoperire >= 0.1 or not math.isfinite(net_usd):
        return None
    h = min(acoperire, 1.0)
    return {"zi": zi, "net": round(net_usd, 6), "asteptat": round(h * parte * float(cerere["castig_zi_usd"]), 6), "abatere": round(math.sqrt(h) * parte * _abatere(cerere, valoare, convingere.KELLY[3]), 6),
            "soc": round(parte * _cadere(cerere) / LA_INCHIDERE, 2), "prabusire": round(prabusire, 3), "valoare": round(valoare, 2), "umbra": umbra,
            "brut": round(parte * float(cerere["brut_usd"]), 2), "nesiguranta": round(float(cerere.get("nesiguranta", NESIGURANTA)), 4)}


def caderea_orei(preturi: dict) -> float:
    """Cu cât e moneda mediană sub cel mai mare preț al ei din ultima oră (−0,08 = −8%). preturi: {piață: prețurile ultimei ore, câte unul pe minut}, numai monede. Gazda ține minimul zilei."""
    x = []
    for L in preturi.values():
        L = [v for v in L if v]
        if L:
            x.append(L[-1] / max(L) - 1)
    return statistics.median(x) if len(x) >= 12 else 0.0


def prabusire(cadere_ora: float) -> float:
    """Mărimea unei zile de cădere față de 10.10.2025 (1 = la fel de mare), din cea mai rea oră a zilei; 0 = zi obișnuită."""
    return -cadere_ora / CADEREA_10_10 if -cadere_ora >= PRAG_CADERE else 0.0


def cerere_din_tranzactii(jucator: str, usd: float, mu_pb: float, sd_pb: float, pe_zi: float, soc_pb: float, deodata: int = 1, **alte) -> dict:
    """Cererea unui motor cu tranzacții rare și mari: `pe_zi` tranzacții de câte `usd`, cu câștigul net cinstit și abaterea date în pb din poziție; `soc_pb` = cât ar pierde una deschisă într-o prăbușire."""
    return {"jucator": jucator, "brut_usd": usd * deodata, "castig_zi_usd": pe_zi * usd * mu_pb / 1e4, "abatere_zi_usd": math.sqrt(pe_zi * (sd_pb ** 2 + mu_pb ** 2)) * usd / 1e4, "pierdere_soc_usd": usd * deodata * soc_pb / 1e4, **alte}


# ---------------------------------------------------------------- 1. părerea
def parere(zile: list, nesiguranta: float | None = None) -> dict:
    """Ce credem despre un motor după zilele lui vii (rânduri de la `ziua`, în ordine). Fără zile: 1 peste tot, adică exact studiul. `nesiguranta`: a câștigului cinstit; lipsă = cea scrisă în ultima zi.
    castig: de câte ori câștigul cinstit aduce · abatere, prabusire: de câte ori cele din cerere · fals: șansa să nu aducă nimic · zile: câte zile vii · viu: cât din ce știm vine din ele (0–1)."""
    nesiguranta = nesiguranta if nesiguranta is not None else zile[-1].get("nesiguranta", NESIGURANTA) if zile else NESIGURANTA
    Y, W = [1 + nesiguranta * y for y, _w in ADEVARURI], [w for _y, w in ADEVARURI]
    b, q, stiut, n, s, kn, ks, ieri = 1.0, W, 0.0, ZILE_ABATERE, ZILE_ABATERE, PRABUSIRI_STUDIU, PRABUSIRI_STUDIU, None
    for r in zile:
        azi = date.fromisoformat(r["zi"]).toordinal()
        f = (1 - 1 / AVANTAJUL_TINE) ** (1 if ieri is None else max(azi - ieri, 1))
        ieri = azi
        b, stiut, q = 1 + f * (b - 1), f * stiut, [f * x + (1 - f) * w for x, w in zip(q, W)]      # adevărul se poate schimba: întâi se uită puțin
        n, s = f * (n - ZILE_ABATERE) + ZILE_ABATERE, f * (s - ZILE_ABATERE) + ZILE_ABATERE
        if r["prabusire"] > 0:                               # nu spune nimic despre câștigul zilelor obișnuite, numai despre pierderea dintr-o cădere; una mică spune puțin despre una mare
            a, g = LA_INCHIDERE * r["soc"] * r["prabusire"] * (1.0 if r["prabusire"] >= MARE else UMPLERE), r["prabusire"] ** 2
            if a > 0:
                kn, ks = kn + g, ks + g * min(max(-r["net"] / a, 0.0), 3.0)
            continue
        if r["abatere"] <= 0:
            continue
        d, x, k = r["asteptat"] / r["abatere"], r["net"] / r["abatere"], math.sqrt(s / n)      # ziua se măsoară cu abaterea știută până ieri
        n, s, d, x = n + 1, s + min(max(x - b * d, -TAIE_PIERDERE), TAIE) ** 2, d / k, x / k
        if d > 0:
            x = b * d + min(max(x - b * d, -TAIE), TAIE)
            L = [-0.5 * (x - y * d) ** 2 for y in Y]         # cât de bine se potrivește ziua cu fiecare adevăr
            q = [p * math.exp(v - max(L)) for p, v in zip(q, L)]
            q = [p / sum(q) for p in q]
            b, stiut = sum(p * y for p, y in zip(q, Y)), stiut + (nesiguranta * d) ** 2
    return {"castig": b, "abatere": math.sqrt(s / n), "prabusire": ks / kn, "fals": sum(p for p, y in zip(q, Y) if y < 0.05), "zile": len(zile), "viu": stiut / (1 + stiut)}


def zile_cat_studiul(cerere: dict, valoare: float = 10000.0) -> float:
    """Câte zile vii spun despre motor cât a spus studiul: (abaterea / (câștigul cinstit × nesiguranța))²."""
    c = float(cerere["castig_zi_usd"]) * float(cerere.get("nesiguranta", NESIGURANTA))
    return (_abatere(cerere, valoare, 1.0) / c) ** 2 if c > 0 else math.inf


# ---------------------------------------------------------------- 2. mărimea
def _la_pretul(A, B, C, ro, sus, f, y, m, pasi) -> float:
    """Părțile cele mai bune (în m, pe loc) dacă o zi de prăbușire costă y pe unitatea de pierdere: fiecare motor crește până când ultimul dolar aduce cât costă. Întoarce pierderea comună din prăbușire."""
    L = range(len(A))
    for _ in range(400):
        pasi[0] += 1
        if pasi[0] > PASI_MAX:
            raise ArithmeticError("împărțirea nu s-a așezat")
        dm = 0.0
        for i in L:
            x = 0.0
            if sus[i] > 0:
                g, r = A[i] - y * C[i], sum(ro[i][j] * B[j] * m[j] for j in L if j != i)
                x = min(max((f * g / B[i] - r) / B[i], 0.0), sus[i]) if B[i] > 0 else sus[i] if g > 0 else 0.0
            dm = max(dm, abs(x - m[i]))
            m[i] = x
        if dm < 1e-9:
            break
    return sum(c * x for c, x in zip(C, m))


def _marimi(A, B, C, ro, sus, f) -> tuple:
    """max Σ A·m − m'(B·ro·B)m / 2f + prăbușirea din când în când, cu 0 ≤ m ≤ sus; toate ca fracții din cont. Prețul prăbușirii crește cu pierderea comună: cu cât sunt mai multe motoare expuse la ea, cu
    atât o iau toate mai scump. (părțile, prețul)"""
    m, p, pasi = [0.0] * len(A), 1 / O_PRABUSIRE_LA, [0]

    def rest(y):                                             # cât e prețul y peste cel cerut de pierderea pe care o lasă el: crește cu y și trece o singură dată prin zero
        return y - p * (1 - min(_la_pretul(A, B, C, ro, sus, f, y, m, pasi), 0.98)) ** (-1 / f)

    jos, r_jos = p, rest(p)
    sus_y = y = p - r_jos
    r_sus = rest(sus_y)
    for k in range(200):
        if sus_y - jos <= 1e-12 * sus_y:
            break
        y = (jos * r_sus - sus_y * r_jos) / (r_sus - r_jos) if k % 4 else (jos + sus_y) / 2      # secanta, cu câte o înjumătățire ca să nu se blocheze
        r = rest(y)
        if abs(r) <= 1e-11:
            break
        jos, r_jos, sus_y, r_sus = (y, r, sus_y, r_sus) if r < 0 else (jos, r_jos, y, r)
    return m, y


def imparte(valoare: float, cereri: list, indrazneala: int = 3, pareri: dict | None = None, ieri: dict | None = None, plafoane: int | None = None) -> dict:
    """Împarte contul între motoare. Se cheamă în locul lui `convingere.imparte`, cu aceleași cereri: {"jucator", "brut_usd", "castig_zi_usd", "marja_usd", "pierdere_soc_usd"}, plus, dacă se știu, "abatere_zi_usd",
    "nesiguranta", "caderi_zi_usd" (cât îl costă căderile, în medie pe zi) și "fel" (motoarele de același fel merg împreună).
    `indrazneala`: treapta la care pune casierul; `plafoane`: treapta contului, după care se țin limitele lui (lipsă = aceeași).
    `pareri`: {jucator: parere(zile)}; lipsă = numai studiul. `ieri`: ce a întors funcția la sfârșitul zilei trecute (sau {jucator: parte}); None = fără urcuș (prima pornire, viață nouă).
    Întoarce {jucator: {"parte" (0–1 din cerere), "brut_usd", "marja_usd", "castig_pe_loc", "capital_usd" (ce trebuie să aibă în spate ca să treacă printr-o zi ca 10.10.2025), "risc_zi_usd", "pierdere_soc_usd",
    "castig_zi_usd" (așteptat acum), "castig", "abatere", "prabusire" (de câte ori cele din cerere, după zilele vii), "stare": "joaca" | "urca" (merită mai mult, dar crește treptat) | "rezerva" | "nou", "taiat": True dacă plafoanele i-au luat din
    parte}}."""
    v, ind = max(float(valoare), 0.0), min(max(int(indrazneala), 1), 5)
    lim = min(max(int(plafoane or ind), 1), 5)
    if v <= 0 or not cereri:
        return {j: {**x, "capital_usd": 0.0, "risc_zi_usd": 0.0, "pierdere_soc_usd": 0.0, "castig_zi_usd": 0.0, "castig": 1.0, "abatere": 1.0, "prabusire": 1.0, "stare": "rezerva", "taiat": False} for j, x in convingere.imparte(v, cereri, lim).items()}
    f, P = convingere.KELLY[ind] * PARTE_KELLY, [(pareri or {}).get(c["jucator"]) or parere([]) for c in cereri]
    trecut = {j: (x["parte"] if isinstance(x, dict) else float(x)) for j, x in (ieri or {}).items()}
    A = [p["castig"] * float(c["castig_zi_usd"]) / v for c, p in zip(cereri, P)]
    B = [p["abatere"] * _abatere(c, v, convingere.KELLY[ind]) / v for c, p in zip(cereri, P)]
    F = [max(float(c.get("pierdere_soc_usd") or 0.0), 0.0) for c in cereri]
    S = [p["prabusire"] * _cadere(c) / v for c, p in zip(cereri, P)]      # cât costă căderile; dedesubt, cât trebuie să poată duce contul: motorul care a pierdut puțin în cele mici se socotește tot după fișă
    T = [max(p["prabusire"], 1.0) * x for p, x in zip(P, F)]
    fel = [c.get("fel") or c["jucator"] for c in cereri]
    ro = [[1.0 if i == j else LA_FEL if fel[i] == fel[j] else CORELATIE for j in range(len(fel))] for i in range(len(fel))]
    sus = [0.0 if float(c["brut_usd"]) <= 0 else 1.0 if ieri is None else min(1.0, trecut.get(c["jucator"], 0.0) + 1 / URCUS) for c in cereri]
    m, y = _marimi(A, B, S, ro, sus, f)
    C = []                                                   # ce ar lua fiecare, cu câștigul rămas după prima de prăbușire: plafoanele taie întâi pe cine aduce mai puțin pe locul ocupat
    for c, x, a, s, t in zip(cereri, m, A, S, T):
        g = x * (a - y * s) * v
        C.append({"jucator": c["jucator"], "brut_usd": x * float(c["brut_usd"]), "castig_zi_usd": max(g, 1e-12) if x > 0 else 0.0, "marja_usd": x * float(c["marja_usd"]) if c.get("marja_usd") is not None else None, "intretinere_soc_usd": x * float(c.get("intretinere_soc_usd") or 0.0), "pierdere_soc_usd": x * t})
    o = {}
    for (j, r), c, p, x, a, b, t, u in zip(convingere.imparte(v, C, lim).items(), cereri, P, m, A, B, T, sus):
        parte = x * r["parte"]
        soc = parte * t
        o[j] = {**r, "parte": parte, "capital_usd": min(max(r["marja_usd"], soc + max(parte * float(c.get("intretinere_soc_usd") or 0.0), 0.5 / convingere.LEVIER_EUROPA * r["brut_usd"])), v), "risc_zi_usd": parte * b * v, "pierdere_soc_usd": soc, "castig_zi_usd": parte * a * v,
                "castig": p["castig"], "abatere": p["abatere"], "prabusire": p["prabusire"], "stare": "nou" if not p["zile"] and ieri is not None and j not in trecut and x > 0 else "urca" if 0 < u < 1 and x > u - 1e-6 else "rezerva" if parte < REZERVA else "joaca", "taiat": r["parte"] < 0.98 and x > 0}
    return o


# ---------------------------------------------------------------- 3. pe înțelesul omului
def _nr(x: float, z: int = 0) -> str:
    return f"{x:,.{z}f}".replace(",", "~").replace(".", ",").replace("~", ".").replace("-", "−")


def _pct(x: float) -> str:
    """0,0042 -> „+0,42%”."""
    x = round(100 * x, 2) or 0.0
    return ("+" if x > 0 else "") + _nr(x, 2 if abs(x) < 1 else 1) + "%"


def _zile(n: int) -> str:
    return "o zi" if n == 1 else f"{n} de zile" if n % 100 >= 20 or n and n % 100 == 0 else f"{n} zile"


def _fapte(zile: list) -> str:
    """„+0,38% pe zi în ultimele 9 zile, față de +0,16% cât era de așteptat”: procente din cont, la mărimea la care s-a măsurat; zilele de cădere se spun separat."""
    z = [r for r in zile[-ZILE_POVESTE:] if r["valoare"] > 0]
    if not z:
        return ""
    k = [r for r in z if not r["prabusire"]]
    o = ""
    if k:
        a, b = (sum(r[q] / r["valoare"] for r in k) / len(k) for q in ("net", "asteptat"))
        o = f"{_pct(a)} {'în ultima zi' if len(k) == 1 else 'pe zi în ultimele ' + _zile(len(k))}{' în contul umbră' if all(r['umbra'] for r in k) else ''}, față de {_pct(b)} cât era de așteptat"
    p = [r for r in z if r["prabusire"]]
    return o + ("; " if o and p else "") + (f"în cădere {_pct(sum(r['net'] / r['valoare'] for r in p))}" if p else "")


def _de_ce(acum: dict, ieri, sus: bool) -> str:
    """Ce l-a mutat mai mult de ieri: câștigul (atunci faptele spun singure tot), oscilația, pierderea din căderi sau locul din cont. Mărimea urmează câștigul, iar oscilația o împarte la pătrat."""
    if not isinstance(ieri, dict):
        return ""
    d = lambda q: acum[q] - ieri.get(q, acum[q])
    L = [(d("castig"), ""), (-2 * d("abatere"), ", fiindcă se mișcă mai " + ("liniștit" if sus else "tare") + " decât știam"), (-d("prabusire"), ", fiindcă în cădere a pierdut mai " + ("puțin" if sus else "mult") + " decât era de așteptat")]
    m, text = max((x if sus else -x, t) for x, t in L)
    return text if m > 0.01 else ", fiindcă s-a eliberat loc" if sus else ", ca să încapă toți în cont"


def propozitie(nume: str, acum: dict, ieri: dict | float | None, zile: list, parerea: dict | None = None, cerere: dict | None = None) -> str:
    """O propoziție pentru om despre un motor: ce s-a schimbat de ieri și de ce. `acum`, `ieri`: ce a întors `imparte` pentru el (ieri None = n-a fost)."""
    x, a = acum["parte"], ieri["parte"] if isinstance(ieri, dict) else ieri
    fapte, cat = _fapte(zile), f"{_nr(100 * x)}% din ce cere"
    urmare = f": {fapte}." if fapte else "."
    if acum["stare"] == "nou" or a is None and not zile:
        return f"{nume}: motor nou, pornește cu {cat} și crește cu cel mult {_nr(100 / URCUS)} puncte pe zi, cât îl susțin zilele vii."
    if acum["stare"] == "urca" and not acum["taiat"]:
        return f"{nume} urcă treptat, cu cel mult {_nr(100 / URCUS)} puncte pe zi (acum {cat}){urmare}"
    if x < REZERVA:
        intrat = a is not None and a >= REZERVA
        return f"{nume} {'a trecut' if intrat else 'stă'} în rezervă{urmare}" + (" Contul umbră merge mai departe, ca să se poată întoarce." if intrat else "")
    if a is not None and a < REZERVA:
        return f"{nume} s-a întors din rezervă, cu {cat}{urmare}"
    if a is not None and abs(x - a) >= MISCARE:
        return f"{nume} a primit mai {'mult' if x > a else 'puțin'} ({cat}, ieri {_nr(100 * a)}%){', ca să încapă toți în cont' if x < a and acum['taiat'] else _de_ce(acum, ieri, x > a)}{urmare}"
    o = f"{nume} rămâne la fel, {cat}{urmare}"
    if parerea and cerere and parerea["zile"] and parerea["viu"] < 0.25:
        k = zile_cat_studiul(cerere)
        o += f" Zilele vii spun încă puțin: studiul cântărește cât {_zile(round(k)) if k < 700 else _nr(k / 365) + ' ani'}."
    return o


def rezumat(impartirea: dict, valoare: float) -> str:
    """Contul întreg, într-o frază: cât lucrează, cât se poate mișca azi, cât ar lua o zi ca 10.10.2025."""
    L = [x for x in impartirea.values() if x["parte"] >= REZERVA]
    if not L or valoare <= 0:
        return "Niciun motor nu merită bani acum: contul așteaptă."
    lucreaza = min(sum(x["capital_usd"] for x in L), valoare)
    risc = math.sqrt(sum(x["risc_zi_usd"] ** 2 for x in L))
    return (f"Lucrează {_nr(lucreaza)} USD din {_nr(valoare)}, la {'un motor' if len(L) == 1 else str(len(L)) + ' motoare'}; restul stă deoparte. Într-o zi obișnuită contul se mișcă cu circa {_nr(risc)} USD, "
            f"iar o zi ca 10.10.2025 ar lua până la {_nr(min(sum(x['pierdere_soc_usd'] for x in L), valoare))} USD la clipa cea mai rea.")
