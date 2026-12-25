"""Împărțirile și dividendele acțiunilor din spatele instrumentelor: o poziție nu câștigă și nu pierde dintr-o împărțire, iar dividendul se scrie pe amândouă laturile.
Cine hotărăște: lista publică a evenimentelor (Yahoo, prin yfinance), citită zilnic de procesul alăturat; ce lipsește din ea se scrie de mână în date/cont_ai/evenimente_de_mana.json:
{"SNDK": {"impartiri": [["2026-11-20", 8]], "dividende": [["2026-12-01", 0.25]], "mari": [["2027-12-14", 0.025]]}} (mari = partea din preț, pentru dividendele mari anunțate). Prețul singur nu hotărăște nimic: la Kraken SNDK a stat 16 ore și a repornit de 8,7 ori mai jos, la o împărțire de 8.
Până se știe, piața stă la ultimul preț sigur. Numai acțiunile: la monede un salt e mișcare adevărată și nu se ascunde niciodată."""
import datetime as dt
import json
import math
import time
from pathlib import Path

SALT, LOC, ASTEAPTA_S, IMPOZIT = 1.5, .35, 86_400, .30      # de la ce salt se îngheață; cât s-a putut mișca prețul în timpul opririi; după cât timp lista fără împărțire înseamnă mișcare adevărată; impozitul reținut pe dividende
PUBLICA, DE_MANA = "evenimente.json", "evenimente_de_mana.json"


def ziua(text) -> int: return (dt.date.fromisoformat(str(text)[:10]) - dt.date(1970, 1, 1)).days


def salt(vechi, nou) -> bool: return vechi > 0 and nou > 0 and max(vechi / nou, nou / vechi) >= SALT


def se_potriveste(vechi, nou, factor) -> bool:
    """Prețul nou e cel vechi împărțit la factor, cu loc pentru mișcarea dintre ele"""
    r = vechi / factor / nou; return 1 / (1 + LOC) <= r <= 1 + LOC


def _perechi(L) -> list:
    """[[zi ISO, număr pozitiv]]; ce nu se poate citi se lasă afară"""
    o = []
    for x in L if isinstance(L, list) else ():
        try:
            z, v = str(x[0])[:10], float(x[1]); ziua(z)
        except (TypeError, ValueError, IndexError, KeyError):
            continue
        if math.isfinite(v) and v > 0:
            o.append([z, v])
    return sorted(o)


def _citeste(f) -> dict:
    try:
        x = json.loads(Path(f).read_text(encoding="utf-8-sig")) if Path(f).exists() else {}
    except (OSError, ValueError):
        return {}
    return x if isinstance(x, dict) else {}


def lista(dosar) -> dict:
    """{acțiunea: {"la": secunda citirii, "inchidere": ultima închidere publică, "impartiri": […], "dividende": […], "mari": [[ziua, partea din preț]]}}; rândurile scrise de mână se adaugă, iar un rând scris de mână e de ajuns ca acțiunea să fie socotită cunoscută"""
    o = {k: {"la": float(x.get("la") or 0), "inchidere": x.get("inchidere"), "impartiri": _perechi(x.get("impartiri")), "dividende": _perechi(x.get("dividende")), "mari": _perechi(x.get("mari"))} for k, x in _citeste(Path(dosar) / PUBLICA).items() if isinstance(x, dict)}
    for k, x in _citeste(Path(dosar) / DE_MANA).items():
        if isinstance(x, dict):
            q = o.setdefault(str(k).upper(), {"la": 0.0, "inchidere": None, "impartiri": [], "dividende": [], "mari": []}); q["de_mana"] = True
            for n in ("impartiri", "dividende", "mari"):
                q[n] = sorted([y for y in q[n] if y[0] not in {z for z, _ in _perechi(x.get(n))}] + _perechi(x.get(n)))
    return o


def hotaraste(vechi, nou, de_la, x, aplicate) -> tuple:
    """Pentru o acțiune ținută al cărei preț a sărit: ("impartire", [ziua, factorul]), ("adevarat", None) sau ("inghetat", None). de_la = secunda primului salt văzut; x = rândul ei din listă; aplicate = zilele împărțirilor deja scrise"""
    for z, f in x.get("impartiri", []) if x else ():
        if z not in aplicate and ziua(z) >= de_la // 86_400 - 5 and se_potriveste(vechi, nou, f):
            return "impartire", [z, f]
    return ("adevarat" if x and x.get("la", 0) >= de_la + ASTEAPTA_S else "inghetat"), None


def intarziate(pret, de_la_ms, x, aplicate, azi) -> list:
    """Împărțirile de după deschiderea poziției nescrise încă, deși prețul e deja în unitățile noi (factor mic, fără salt mare, sau listă venită târziu). Prețul se compară cu închiderea publică, care e mereu în unitățile noi."""
    c = x.get("inchidere") if x else None
    return [[z, f] for z, f in (x or {}).get("impartiri", []) if z not in aplicate and de_la_ms < ziua(z) * 86_400_000 and ziua(z) <= azi and c and se_potriveste(c, pret, 1.0) and not abs(math.log(pret / c)) > abs(math.log(pret / c / f))]


def dividende(de_la_ms, x, aplicate, azi) -> list:
    """Dividendele cu ziua ex-dividend după deschiderea poziției și până ieri, nescrise încă"""
    return [[z, d] for z, d in (x or {}).get("dividende", []) if z not in aplicate and de_la_ms < ziua(z) * 86_400_000 and ziua(z) < azi]


def dividend_mare(x, zi, q) -> str | None:
    """De ce nu se ține și nu se deschide o pereche în ziua `zi`: un dividend de peste 1% din preț e anunțat, sau a căzut în zilele acestea anul trecut, sau nu există nicio listă din care să se știe. q = parametrii din protocol."""
    if not x or not (x.get("la") or x.get("de_mana")):
        return "acțiunea nu are o listă publică de dividende și împărțiri"
    c = x.get("inchidere"); mari = {z: v for z, v in x.get("mari", [])}; mari.update({z: d / c for z, d in x.get("dividende", []) if c and z not in mari and ziua(z) >= zi - 1})
    for z, v in sorted(mari.items()):
        e, t = ziua(z), f"{100 * v:.1f}".replace(".", ",")
        if v > q["dividend_max"] and e - q["zile_inainte"] <= zi <= e + q["zile_dupa"]:
            return f"dividend de {t}% din preț pe {z[8:10]}.{z[5:7]}.{z[:4]}"
        if v > q["dividend_max"] and abs(zi - e - 365) <= q["loc_aniversare"]:
            return f"anul trecut a plătit în zilele acestea un dividend de {t}% din preț"
    return None


def _yahoo(simbol):
    """[(ziua, închiderea, dividendul, factorul împărțirii)] pe ultimii doi ani; închiderile sunt deja în unitățile de azi"""
    import yfinance as yf
    h = yf.Ticker(simbol).history(period="2y", interval="1d", auto_adjust=False, actions=True)
    return [(i.strftime("%Y-%m-%d"), float(r["Close"]), float(r.get("Dividends", 0) or 0), float(r.get("Stock Splits", 0) or 0)) for i, r in h.iterrows()]


def aduce(dosar, simboluri, citeste=_yahoo, dormi=time.sleep, ceas=time.time, pana_la=float("inf")) -> dict:
    """Reface lista publică pentru acțiunile date; întoarce {acțiunea: motivul} pentru cele fără răspuns. O citire goală nu șterge nimic și nu înseamnă „nicio împărțire”."""
    f = Path(dosar) / PUBLICA; o, lipsa = _citeste(f), {}
    for s in sorted(set(simboluri)):
        if ceas() >= pana_la:
            lipsa[s] = "s-a terminat timpul"; continue
        try:
            L = [x for x in citeste(s) if math.isfinite(x[1]) and x[1] > 0]
        except Exception as ex:  # noqa: BLE001 — o acțiune fără răspuns rămâne la ultima listă știută
            lipsa[s] = f"{type(ex).__name__}: {ex}"[:120]; dormi(1.0); continue
        if L:
            o[s] = {"la": ceas(), "inchidere": L[-1][1], "ziua": L[-1][0], "impartiri": [[z, k] for z, _, _, k in L if k > 0 and k != 1], "dividende": [[z, d] for z, _, d, _ in L if d > 0], "mari": [[b[0], round(b[2] / a[1], 5)] for a, b in zip(L, L[1:]) if b[2] > .01 * a[1]]}
        else:
            lipsa[s] = "nu e în lista publică"
        dormi(1.0)
    tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(o, ensure_ascii=False, allow_nan=False), encoding="utf-8"); tmp.replace(f)
    return lipsa
