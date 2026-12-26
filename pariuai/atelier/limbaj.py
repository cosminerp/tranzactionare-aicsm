"""Limbajul Atelierului: o regulă de tranzacționare în JSON, din liste închise, verificată câmp cu câmp. Nimic din ce scrie cineva aici nu se execută: sunt numai nume din listă și numere.

    {"nume": "Finanțare negativă și poziții care cresc", "univers": {"clasa": "mici", "volum_min_usd": 500000, "cel_mult_piete": 60},
     "cand": [{"serie": "finantare_24h", "fata_de": "valoare", "op": "<", "prag": -0.0005}], "sens": "LONG", "tine_ore": 8, "stop_pct": 5, "tinta_pct": null, "acoperire": "nimic", "cel_mult_deodata": 10}

`verifica(d)` întoarce regula curată sau aruncă `Refuz` cu motivul, pe românește. `amprenta(r)` e aceeași pentru aceeași regulă, oricum ar fi numită și în orice ordine ar fi scrise condițiile."""
from __future__ import annotations

import hashlib
import json

from .clase import CLASE

FRACTIE = "fracție: 0,05 = 5%"


def _ore(h):
    return "ultima oră" if h == 1 else f"ultimele {h} ore" if h < 20 else f"ultimele {h} de ore"


# nume: (unitatea, ce înseamnă). Toate sunt valorile știute la închiderea orei; cele zilnice, abia de la 02:00 UTC după ziua lor.
SERII = {
    **{f"pret_schimbare_{h}h": (FRACTIE, f"mișcarea prețului în {_ore(h)}") for h in (1, 4, 12, 24, 72, 168)},
    **{f"pret_schimbare_{z}z": (FRACTIE, f"mișcarea prețului în ultimele {z} de zile") for z in (28, 90)},
    **{f"pret_abateri_{h}h": ("abateri obișnuite, în orice sens", f"mărimea mișcării din {_ore(h)} față de cât se mișcă de obicei") for h in (1, 4, 24, 72)},
    "volum_1h_raport": ("ori", "volumul ultimei ore față de o oră obișnuită (30 de zile)"),
    "volum_24h_raport": ("ori", "volumul ultimelor 24 de ore față de o zi obișnuită (30 de zile)"),
    "volatilitate_24h": (FRACTIE, "agitația prețului din ultimele 24 de ore, adusă la o zi"),
    "volatilitate_raport": ("ori", "agitația ultimelor 24 de ore față de cea obișnuită (30 de zile)"),
    **{f"distanta_max_{z}z": (FRACTIE + "; mereu cel mult 0", f"distanța prețului de la maximul ultimelor {z}{' de' if z > 19 else ''} zile") for z in (7, 30, 90)},
    **{f"distanta_min_{z}z": (FRACTIE + "; mereu cel puțin 0", f"distanța prețului de la minimul ultimelor {z}{' de' if z > 19 else ''} zile") for z in (7, 30, 90)},
    "finantare_acum": ("fracție pe oră; plus = plătește LONG", "finanțarea ultimei ore"),
    "finantare_24h": ("fracție pe 24 de ore; plus = plătește LONG", "finanțarea pe ultimele 24 de ore"),
    "finantare_7z": ("fracție pe 7 zile; plus = plătește LONG", "finanțarea pe ultimele 7 zile"),
    "prima": (FRACTIE, "prima contractului peste prețul spot (zilnic)"),
    "pozitii_deschise_schimbare_24h": (FRACTIE, "creșterea pozițiilor deschise într-o zi (zilnic)"),
    "pozitii_deschise_schimbare_7z": (FRACTIE, "creșterea pozițiilor deschise în 7 zile (zilnic)"),
    "raport_long": ("0–1", "partea conturilor care stau LONG (zilnic)"),
    "lichidari_raport": ("ori", "volumul lichidărilor din ultima zi față de o zi obișnuită (zilnic)"),
    "agresori_net": ("−1…1", "cumpărat minus vândut în grabă, din volumul ultimei zile (zilnic)"),
    **{f"btc_schimbare_{h}h": (FRACTIE, f"mișcarea lui Bitcoin în {_ore(h)}") for h in (1, 4, 24)},
    "piete_care_urca_24h": ("0–1", "partea monedelor care au urcat în ultimele 24 de ore"),
    "varsta_zile": ("zile", "vârsta pieței pe Kraken, în zile"),
    "ora": ("0–23, UTC", "ora la care se dă semnalul, 0 = miezul nopții"),
    "ziua": ("0–6", "ziua săptămânii, 0 = luni"),
}
ZILNICE = ("prima", "pozitii_deschise_schimbare_24h", "pozitii_deschise_schimbare_7z", "raport_long", "lichidari_raport", "agresori_net")
NUMAI_CONTRACT = ("volum_", "finantare_", "varsta_", *ZILNICE)      # începuturile seriilor care există numai pe contractul Kraken, nu și pe activul lui de bază
NUMAI_VII = ZILNICE                                         # au istoric numai pentru contractele care există azi: rezultatul arată mai bine decât ar fi fost
FATA_DE = {"valoare": "valoarea seriei", "z30": "abateri față de media ultimelor 30 de zile", "procent90": "locul între valorile ultimelor 90 de zile, 0–1", "loc": "locul între piețele din univers la ora aceea, 0 = cea mai mică, 1 = cea mai mare"}
SENS = {"LONG": "cumpără", "SHORT": "vinde", "contra": "împotriva ultimei mișcări", "cu": "în sensul ultimei mișcări"}
ACOPERIRE = {"nimic": "fără acoperire", "btc": "acoperit cu Bitcoin, la fel de mare, în sens opus", "piata": "acoperit jumătate cu Bitcoin, jumătate cu Ethereum, în sens opus (acțiunile, indicii, metalele și energia: cu Nasdaq)"}
CALENDAR = ("ora", "ziua")
CONDITII_MAX, VOLUM_MIN = 4, 50_000


class Refuz(ValueError):
    """Regula nu e în limbaj; textul e motivul arătat celui care a cerut-o."""


def _numar(x, lo, hi, ce) -> float:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:             # nici NaN, nici infinit nu trec de aici
        raise Refuz(f"{ce} trebuie să fie un număr între {nr(lo)} și {nr(hi)}.")
    return float(f"{x:.6g}")


def _intreg(x, lo, hi, ce) -> int:
    v = _numar(x, lo, hi, ce)
    if v != int(v):
        raise Refuz(f"{ce} trebuie să fie un număr întreg.")
    return int(v)


def _alege(x, lista, ce) -> str:
    if not isinstance(x, str) or x not in lista:
        raise Refuz(f"{ce} trebuie să fie unul din: {', '.join(lista)}.")
    return x


def _obiect(x, voie, ce) -> dict:
    if not isinstance(x, dict):
        raise Refuz(f"{ce} trebuie să fie un obiect JSON.")
    strain = [str(k)[:30] for k in x if k not in voie]
    if strain:
        raise Refuz(f"{ce} are câmpuri necunoscute: {', '.join(strain[:4])}. Se pot folosi numai: {', '.join(voie)}.")
    return x


def verifica(d, serii_cu_istoric=None) -> dict:
    """Regula curată, cu toate câmpurile, gata de calculat. `serii_cu_istoric`: seriile pe care le are panoul de acum (None = toate cele din listă)."""
    d = _obiect(d, ("nume", "univers", "cand", "sens", "tine_ore", "stop_pct", "tinta_pct", "acoperire", "cel_mult_deodata", "directie"), "Regula")
    nume = d.get("nume")
    if not isinstance(nume, str) or not 3 <= len(nume.strip()) <= 90:
        raise Refuz("Numele trebuie să aibă între 3 și 90 de semne.")
    u = _obiect(d.get("univers") or {}, ("clasa", "volum_min_usd", "cel_mult_piete"), "Universul")
    o = {"nume": " ".join("".join(c if c.isprintable() and c not in "<>" else " " for c in nume).split()),
         "univers": {"clasa": _alege(u.get("clasa", "toate"), CLASE, "Clasa"), "volum_min_usd": _numar(u.get("volum_min_usd", 500_000), VOLUM_MIN, 1e10, "Volumul minim pe zi, în USD,"),
                     "cel_mult_piete": _intreg(u.get("cel_mult_piete", 60), 1, 100, "Numărul de piețe")},
         "sens": _alege(d.get("sens"), SENS, "Sensul")}
    L = d.get("cand")
    if not isinstance(L, list) or not 1 <= len(L) <= CONDITII_MAX:
        raise Refuz(f"„cand” trebuie să aibă între 1 și {CONDITII_MAX} condiții.")
    C, directie = [], d.get("directie") if o["sens"] in ("contra", "cu") else None          # regula curată se poate verifica din nou și rămâne aceeași
    if directie is not None and (not isinstance(directie, str) or directie not in SERII or not directie.startswith("pret_schimbare_")):
        raise Refuz("„directie” trebuie să fie o mișcare de preț, de exemplu pret_schimbare_4h.")
    for i, c in enumerate(L, 1):
        c = _obiect(c, ("serie", "fata_de", "op", "prag"), f"Condiția {i}")
        s = c.get("serie")
        if not isinstance(s, str) or s not in SERII:
            raise Refuz(f"Condiția {i}: seria „{str(s)[:40]}” nu există. Vezi lista seriilor.")
        if serii_cu_istoric is not None and s not in serii_cu_istoric:
            raise Refuz(f"Condiția {i}: seria „{s}” nu are încă istoric pe calculatorul acesta.")
        if s.startswith("pret_schimbare_") and directie is None and o["sens"] in ("contra", "cu"):
            directie = s                                     # prima mișcare de preț din listă dă sensul
        if set(c) == {"serie"}:
            if directie != s:
                raise Refuz(f"Condiția {i}: lipsesc „op” și „prag”. Numai o mișcare de preț poate sta singură, ca să dea sensul la „contra” sau „cu”.")
            continue
        f = _alege(c.get("fata_de", "valoare"), FATA_DE, f"Condiția {i}: „fata_de”")
        op = _alege(c.get("op"), ("<", ">", "=") if s in CALENDAR else ("<", ">"), f"Condiția {i}: „op”")
        if s in CALENDAR and f != "valoare":
            raise Refuz(f"Condiția {i}: {s} se compară numai cu valoarea ei.")
        if f == "loc" and s.startswith(("btc_", "piete_")):
            raise Refuz(f"Condiția {i}: „{s}” e aceeași pentru toate piețele, deci nu are loc între ele.")
        lo, hi = (0, 1) if f in ("procent90", "loc") else (-50, 50) if f == "z30" else (0, 23) if s == "ora" else (0, 6) if s == "ziua" else (-1e6, 1e6)
        C.append({"serie": s, "fata_de": f, "op": op, "prag": _numar(c.get("prag"), lo, hi, f"Condiția {i}: pragul")})
    if o["sens"] in ("contra", "cu") and directie is None:
        raise Refuz("La „contra” și „cu” trebuie o mișcare de preț în „cand” (de exemplu pret_schimbare_4h): ea dă sensul.")
    if not C:
        raise Refuz("Trebuie cel puțin o condiție cu prag.")
    if len({json.dumps(c, sort_keys=True) for c in C}) < len(C):
        raise Refuz("Aceeași condiție apare de două ori.")
    o["cand"], o["directie"] = sorted(C, key=lambda c: json.dumps(c, sort_keys=True)), directie
    o["tine_ore"] = _intreg(d.get("tine_ore"), 1, 720, "Cât se ține poziția, în ore,")
    for k, hi in (("stop_pct", 50), ("tinta_pct", 100)):
        o[k] = None if d.get(k) is None else _numar(d[k], 0.3, hi, "Stopul, în %," if k == "stop_pct" else "Ținta, în %,")
    o["acoperire"] = _alege(d.get("acoperire", "nimic"), ACOPERIRE, "Acoperirea")
    o["cel_mult_deodata"] = _intreg(d.get("cel_mult_deodata", 10), 1, 30, "Câte poziții deodată")
    return o


def amprenta(r: dict) -> str:
    """Aceeași regulă = aceeași amprentă; numele nu contează."""
    return hashlib.sha256(json.dumps({k: v for k, v in r.items() if k != "nume"}, sort_keys=True, ensure_ascii=True).encode()).hexdigest()[:16]


def nr(x, z=None) -> str:
    """Un număr pentru oameni"""
    t = f"{x:.{z}f}" if z is not None else f"{x:,.6g}" if abs(x) < 1000 else f"{x:,.0f}".replace(",", " ")
    return t.replace(" ", ".") if " " in t else t.replace(".", ",").replace("-", "−")


def in_cuvinte(r: dict) -> str:
    """Regula, într-o frază."""
    def c(x):
        s, f, p = SERII[x["serie"]][1], x["fata_de"], x["prag"]
        if x["serie"] in CALENDAR:
            zile = ("luni", "marți", "miercuri", "joi", "vineri", "sâmbătă", "duminică")
            v = zile[int(p)] if x["serie"] == "ziua" and p == int(p) else nr(p)
            return f"{x['serie']} {'e' if x['op'] == '=' else 'e după' if x['op'] == '>' else 'e înainte de'} {v}"
        cum = "peste" if x["op"] == ">" else "sub"
        if f == "valoare":
            u = SERII[x["serie"]][0]
            return f"{s} e {cum} {nr(100 * p) + '%' if u.startswith('fracție') else nr(p)}"
        return f"{s} e {cum} {nr(p)} abateri față de media pe 30 de zile" if f == "z30" else f"{s} e {'printre cele mai mari' if x['op'] == '>' else 'printre cele mai mici'} ({cum} locul {nr(100 * p)}%) {'din ultimele 90 de zile' if f == 'procent90' else 'dintre piețele de acum'}"
    t = f"Când {' și '.join(c(x) for x in r['cand'])}: "
    t += SENS[r["sens"]] if not r.get("directie") else ("în sens opus față de " if r["sens"] == "contra" else "în sensul dat de ") + SERII[r["directie"]][1]
    t += ", ține o oră" if r["tine_ore"] == 1 else f", ține {r['tine_ore']}{' de' if r['tine_ore'] % 100 > 19 or r['tine_ore'] % 100 == 0 else ''} ore"
    t += f", stop {nr(r['stop_pct'])}%" if r["stop_pct"] else ""
    t += f", țintă {nr(r['tinta_pct'])}%" if r["tinta_pct"] else ""
    return t + (f", {ACOPERIRE[r['acoperire']]}" if r["acoperire"] != "nimic" else "") + f". Pe {CLASE[r['univers']['clasa']]}, " + ("o singură poziție deodată." if r["cel_mult_deodata"] == 1 else f"cel mult {r['cel_mult_deodata']} deodată.")


def descriere(serii_cu_istoric=None) -> str:
    """Limbajul pe scurt, pentru rolul lui Claude: ce câmpuri are o regulă și ce serii există acum."""
    L = [f"- {s}: {t} ({u})" for s, (u, t) in SERII.items() if serii_cu_istoric is None or s in serii_cu_istoric]
    return "\n".join(["O regulă are câmpurile: nume; univers {clasa: " + "|".join(CLASE) + ", volum_min_usd, cel_mult_piete}; cand: 1–4 condiții legate cu „și”, fiecare {serie, fata_de, op, prag}; sens: LONG|SHORT|contra|cu; tine_ore 1–720; stop_pct, tinta_pct (sau null); acoperire: nimic|btc|piata; cel_mult_deodata 1–30.",
                      "fata_de: " + "; ".join(f"{k} = {v}" for k, v in FATA_DE.items()) + ".", "op: < sau >; la ora și ziua și =. La „contra” și „cu”, o condiție numai cu {serie: pret_schimbare_…} dă sensul.", "Seriile, știute la închiderea orei:", *L])
