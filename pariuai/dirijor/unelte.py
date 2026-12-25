"""Uneltele mici ale Dirijorului: fișiere scrise întreg, texte curățate, cifre pentru oameni. Numai biblioteca standard."""
from __future__ import annotations

import json
import math
import os
import re
import time
import unicodedata
from pathlib import Path

ORA, ZI = 3600, 86400


# ---------- fișiere ----------
def scrie_atomic(cale, corp, incercari=20) -> bool:
    """Fișier temporar + înlocuire; pe Windows înlocuirea poate fi refuzată o clipă, cât citește altcineva: se reia, cel mult o secundă."""
    cale = Path(cale)
    cale.parent.mkdir(parents=True, exist_ok=True)
    tmp = cale.with_name(cale.name + ".tmp")
    tmp.write_bytes(corp if isinstance(corp, bytes) else json.dumps(corp, ensure_ascii=False, allow_nan=False, indent=1).encode("utf-8"))
    for i in range(incercari):
        try:
            os.replace(tmp, cale)
            return True
        except PermissionError:
            time.sleep(.05)
    return False


def citeste_json(cale, limita=8_000_000):
    """Dicționarul din fișier, sau None: lipsă, gol, prins la mijlocul scrierii, prea mare ori altceva decât un dicționar. Niciodată o eroare."""
    for _ in range(2):
        try:
            with open(cale, "rb") as f:
                b = f.read(limita + 1)
            if len(b) > limita:
                return None
            d = json.loads(b.decode("utf-8-sig"))
            return d if isinstance(d, dict) else None
        except FileNotFoundError:
            return None
        except (OSError, ValueError, RecursionError):
            time.sleep(.03)
    return None


# ---------- texte ----------
_VIRGULA = str.maketrans("şţŞŢ", "șțȘȚ")                     # sedila de pe tastaturile vechi


OBISNUIT = re.compile("[ -~\\n\\t\u00a1-\u00ac\u00ae-\u024f\u2010-\u2027\u2030-\u205e\u20ac\u2190-\u22ff]*")      # litere, cifre și semne care trec oricum: aproape toate textele noastre, deci fără mersul semn cu semn


def curata(text, n, randuri=False) -> str:
    """Text fără semne de control, fără întoarceri ascunse ale direcției de scriere, fără litere pe jumătate; cel mult n semne."""
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFC", text[:n * 4 + 100].replace("\r\n", "\n").replace("\r", "\n")).translate(_VIRGULA)
    if OBISNUIT.fullmatch(t):
        t = t.replace("\t", " ") if randuri else t.replace("\n", " ").replace("\t", " ")
    else:
        t = "".join(c if c == "\n" and randuri else " " if c in "\n\t\u2028\u2029" else "" if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") else c for c in t)
    t = re.sub(r"[^\S\n]+", " ", t)
    t = re.sub(r" ?\n ?", "\n", t)
    t = re.sub(r"\n{3,}", "\n\n", t).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


_CUVINTE = {"ghici": ("calcula", "presupune"), "ghicesc": ("calculez", "presupun"), "ghicești": ("calculezi", "presupui"), "ghicește": ("calculează", "presupune"), "ghicim": ("calculăm", "presupunem"),
            "ghiciți": ("calculați", "presupuneți"), "ghicească": ("calculeze", "presupună"), "ghicit": ("calculat", "presupus"), "ghicită": ("calculată", "presupusă"), "ghicite": ("calculate", "presupuse"),
            "ghicind": ("calculând", "presupunând"), "garantat": ("sigur",) * 2, "garantată": ("sigură",) * 2, "garantate": ("sigure",) * 2, "garantați": ("siguri",) * 2, "garantez": ("promit",) * 2,
            "garantezi": ("promiți",) * 2, "garantează": ("promite",) * 2, "garantăm": ("promitem",) * 2, "garanta": ("promite",) * 2, "garanteze": ("promită",) * 2}


def cuvinte(text: str) -> str:
    """Cele două cuvinte pe care aplicația nu le spune, oricine ar scrie textul: nu ghicim, calculăm („nu ghicim” devine „nu presupunem”), și nimic nu e garantat."""
    def f(m):
        c = _CUVINTE.get(m.group(2).lower())
        if c is None:
            return m.group(0)
        c = c[1 if m.group(1) else 0]
        return (m.group(1) or "") + (c.capitalize() if m.group(2)[0].isupper() else c)
    return re.sub(r"(\bnu\s+(?:\w{1,3}\s+)?)?\b((?:ghic|garant)\w*)", f, text, flags=re.I)


def vorba(text, n, randuri=False) -> str:
    """Un text scris de Claude, de coordonator sau de Cosmin, gata de păstrat și de arătat."""
    return curata(cuvinte(text[:n * 4 + 100]) if isinstance(text, str) else "", n, randuri)


CHEIE = re.compile(r"\b(?:sk|pk|rk|ghp|gho|xox[a-z])[-_][A-Za-z0-9_-]{12,}|(?<![A-Za-z0-9+/=_-])(?=[A-Za-z0-9+/=_-]*\d)(?=[A-Za-z0-9+/=_-]*[A-Za-z])[A-Za-z0-9+/=_-]{36,}")
CALE = re.compile(r"(?:(?:\b[A-Za-z]:[\\/]|\\\\)|(?<![\w/])/(?:home|root|mnt|tmp|Users|etc|var|opt|usr)/)(?:(?!\b[A-Za-z]:[\\/])[^:\"'„”<>|\r\n])*")      # până la ghilimele, două puncte, altă cale sau capăt de rând: numele utilizatorului poate avea spații
POSTA = re.compile(r"(?<![\w.+-])[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63}){1,6}")
ADRESA = re.compile(r"\b(?:https?|ftp|file)://\S+", re.I)
_P = r"\b(?:parol[aă]|password|passwd|pwd|pass)\b"
PAROLA_SEMN = re.compile(_P + r"(?:\s+mea)?\s*[:=]\s*\S{4,}", re.I)                                              # „parola: orice”
PAROLA_E = re.compile(_P + r"(?:\s+\S+){0,5}?\s*(?:[:=]|\be\b|\beste\b)\s*[\"'„]?(\S{4,})", re.I)               # „parola de la Claude este Abc123”
PAROLA_LA = re.compile(r"\b(?:parol\w{1,4}|password|passwd|pwd|pass)\b((?:\s+\S+){1,12})", re.I)                   # „parola la claude Abc12345!”: un cuvânt cu litere și cifre, curând după „parola”


def ascunde(text, n) -> str:
    """Pentru textele modulelor și ale programelor: căile de pe calculator, adresele, poșta și orice seamănă a cheie nu pleacă mai departe. Întâi se ascund, apoi se taie la n (o cheie tăiată
    în două nu ar mai semăna a cheie). Se citește cu mult peste cât se păstrează: oricât de lungă, o cheie începută înainte de tăietură se recunoaște."""
    return curata(CALE.sub("[cale]", ADRESA.sub("[adresă]", POSTA.sub("[e-mail]", CHEIE.sub("[cheie]", text[:3 * n + 150])))), n) if isinstance(text, str) else ""


def neutru(text: str) -> str:
    """Pentru textele puse în întrebare. Programul Claude Code citește singur de pe disc orice fișier scris ca @cale în întrebare (chiar și fără unelte), deci „@” nu trece niciodată;
    fără „<” și „>”, un text lipit nu poate imita marcajele programului."""
    return text.replace("@", "＠").replace("<", "‹").replace(">", "›")


def pare_secret(text: str) -> bool:
    """O parolă sau o cheie scrisă din greșeală în discuție: nu o păstrăm și nu o trimitem nicăieri."""
    if CHEIE.search(ADRESA.sub(" ", text)) or PAROLA_SEMN.search(text):
        return True
    if any(len(c) >= 6 and re.search(r"\d", c) and re.search(r"[^\W\d_]", c) for m in PAROLA_LA.finditer(ADRESA.sub(" ", text)) for c in m.group(1).split()):
        return True
    return any(not re.fullmatch(r"[a-zăâîșț-]+[.,;:!?”\"')]*", m.group(1)) for m in PAROLA_E.finditer(text))        # „parola e greșită” nu e o parolă


# ---------- cifre ----------
def nr(x) -> float | None:
    """Un număr adevărat, sau None (text, True, NaN, infinit, un întreg uriaș)."""
    try:
        return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None
    except OverflowError:
        return None


def ro(x, zecimale=2, semn=False) -> str:
    """Cifre pentru oameni: 10.143,20; minus adevărat; „—” când nu se știe. Zecimale negative = rotunjit la zeci, sute, mii."""
    x = nr(x)
    if x is None:
        return "—"
    x = round(x, zecimale) or 0.0
    t = f"{x:{'+' if semn and x else ''},.{max(0, zecimale)}f}"
    return t.replace(",", "\0").replace(".", ",").replace("\0", ".").replace("-", "−")


def cate(n: int, unu: str, multe: str) -> str:
    """„un apel”, „5 apeluri”, „24 de apeluri”."""
    return unu if n == 1 else f"{n}{' de' if n and (n % 100 == 0 or n % 100 > 19) else ''} {multe}"


def durata(s) -> str:
    """„12 minute”, „3 ore”, „2 zile”: o singură unitate, pentru propoziții."""
    s = max(0, s or 0)
    for prag, u, unu, multe in ((90 * 60, 60, "un minut", "minute"), (48 * ORA, ORA, "o oră", "ore"), (math.inf, ZI, "o zi", "zile")):
        if s < prag:
            return cate(max(1, round(s / u)), unu, multe)
    return ""


LUNI = ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie")


def ora(t, acum=None) -> str:
    """„14:20” dacă e azi, altfel „28 decembrie, 14:20”, după ceasul calculatorului."""
    x, a = time.localtime(t), time.localtime(time.time() if acum is None else acum)
    h = time.strftime("%H:%M", x)
    return h if x[:3] == a[:3] else f"{x.tm_mday} {LUNI[x.tm_mon - 1]}, {h}"


def inceputul_zilei(t) -> float:
    x = time.localtime(t)
    return time.mktime((x.tm_year, x.tm_mon, x.tm_mday, 0, 0, 0, 0, 0, -1))


def miezul_noptii(t) -> float:
    """Începutul zilei următoare, după ceasul calculatorului (ține cont de ora de vară)."""
    x = time.localtime(t)
    return time.mktime((x.tm_year, x.tm_mon, x.tm_mday + 1, 0, 0, 0, 0, 0, -1))


def scurt(piata: str) -> str:
    """PF_XBTUSD → BTC, PF_SOXLUSD → SOXL."""
    m = re.fullmatch(r"PF_([A-Z0-9]+)USD", piata or "")
    return {"XBT": "BTC"}.get(m.group(1), m.group(1)) if m else str(piata)
