"""Uneltele mici ale colectorului: ferestrele P+V, numele monedelor, ora României, cifre și texte pentru oameni, fișiere scrise întreg. Numai biblioteca standard."""
from __future__ import annotations

import functools
import json
import math
import os
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from pathlib import Path

ORA, ZI = 3600, 86400
PV_START, PV_CICLU = 1798074000, 18000                        # decizia P+V: din 5 în 5 ore


def fereastra_pv(t: float) -> bool:
    """3 minute înainte de decizia P+V și 15 după: numai cititorii ușori, la jumătate de ritm."""
    s = (t - PV_START) % PV_CICLU
    return s < 900 or s >= PV_CICLU - 180


# ---------- nume ----------
_ALTFEL = {"XBT": "BTC", "XDG": "DOGE", "RNDR": "RENDER", "MIOTA": "IOTA"}


@functools.lru_cache(maxsize=16384)
def moneda(x: str) -> str:
    """Același nume pentru aceeași monedă, oricare ar fi bursa: „PF_XBTUSD”, „XBT”, „BTCUSDT”, „kPEPE”, „1000PEPE” → „BTC”, „PEPE”. Contractele Kraken pe acțiuni rămân „AAPLX”."""
    x = str(x)
    if x.startswith("PF_"):
        x = x[3:-3] if x.endswith("USD") else x[3:]
    elif x[:1] == "k" and x[1:].isupper():                    # Hyperliquid: kPEPE = 1000 PEPE
        x = x[1:]
    m = re.fullmatch(r"(?:1000000|1000|1M)([A-Z][A-Z0-9]*)", x)
    x = (m.group(1) if m else x).upper()
    return _ALTFEL.get(x, x)


def pereche_usdt(x: str) -> str | None:
    """„BTCUSDT” → „BTC”; altă monedă de cotare → None."""
    return moneda(x[:-4]) if x.endswith("USDT") and len(x) > 4 else None


# ---------- timp ----------
def _duminica(an, luna):
    d = datetime(an, luna + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def fus_ro(t: float) -> int:
    """Secundele de adăugat la UTC pentru ora României (regula europeană; fără baza de fusuri orare, care în Windows poate lipsi)."""
    d = datetime.fromtimestamp(t, timezone.utc)
    return 3 * ORA if _duminica(d.year, 3) <= d < _duminica(d.year, 10) else 2 * ORA


def zi_ro(t: float) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t + fus_ro(t)))


def ora_ro(t: float, acum: float | None = None) -> str:
    """„14:35”; dacă nu e azi, „24.12 14:35”."""
    g = time.gmtime(t + fus_ro(t))
    return time.strftime("%H:%M" if acum is None or zi_ro(t) == zi_ro(acum) else "%d.%m %H:%M", g)


LUNI = "ianuarie februarie martie aprilie mai iunie iulie august septembrie octombrie noiembrie decembrie".split()


def data_ro(t: float) -> str:
    """„23 decembrie”, după UTC."""
    g = time.gmtime(t)
    return f"{g.tm_mday} {LUNI[g.tm_mon - 1]}"


def din_iso(x) -> float | None:
    """Orice scriere a orei → secunde UTC: secunde sau milisecunde (număr ori text), „2026-12-24T22:42:34.075Z”. Fără fus = UTC."""
    if x in (None, ""):
        return None
    try:
        if isinstance(x, (int, float)) or re.fullmatch(r"\d+(?:\.\d+)?", str(x)):
            v = float(x)
            return v / 1000 if v > 1e11 else v
        s = re.sub(r"(\.\d{6})\d+", r"\1", str(x).strip().replace("Z", "+00:00"))
        d = datetime.fromisoformat(s)
        return (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).timestamp()
    except (ValueError, OverflowError):
        return None


# ---------- cifre ----------
def nr(x) -> float | None:
    """Număr finit sau None; primește și texte („148601000.00”)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def cifra(x: float, z: int = 0) -> str:
    """1234.5 → „1.234,5”; −4 → „−4”"""
    return f"{x:,.{z}f}".replace(",", " ").replace(".", ",").replace(" ", ".").replace("-", "−")


def procent(x: float, z: int = 1, semn: bool = True) -> str:
    return (("+" if x > 0 else "−" if x < 0 else "") if semn else "") + cifra(abs(x), z) + "%"


def bani(x: float) -> str:
    """„1,2 miliarde USD”, „340 de milioane USD”, „85.000 USD”"""
    a = abs(x)
    s = "−" if x < 0 else ""
    if a >= 1e9:
        return f"{s}{cifra(a / 1e9, 1)} miliarde USD"
    if a >= 1e6:
        m = a / 1e6
        return f"{s}{cifra(m, 1 if m < 20 else 0)} {'de ' if m >= 20 else ''}milioane USD"
    return f"{s}{cifra(round(a, -3) if a >= 10000 else a)} USD"


def inclinare(x: float) -> str:
    """Înclinarea opțiunilor în cuvinte: „apărarea la scădere costă cu 4,0 puncte mai mult”"""
    if abs(x) < .05:
        return "apărarea la scădere și pariul pe creștere costă la fel"
    return f"{'apărarea la scădere' if x < 0 else 'pariul pe creștere'} costă cu {cifra(abs(x), 1)} puncte mai mult"


def pret(x: float) -> str:
    """Prețul cu 4 cifre care contează: „48.992”, „0,8123”, „0,00000552”"""
    if x <= 0:
        return "0"
    if x >= 1000:
        return cifra(x)
    t = cifra(x, min(max(0, 3 - math.floor(math.log10(x))), 12))
    return t.rstrip("0").rstrip(",") if "," in t else t


_CUVINTE = {1: ("un", "o"), 2: ("două", "două"), 3: ("trei", "trei"), 4: ("patru", "patru"), 5: ("cinci", "cinci"), 6: ("șase", "șase"), 7: ("șapte", "șapte"), 8: ("opt", "opt"), 9: ("nouă", "nouă"), 10: ("zece", "zece")}


def cate(n: int, unul: str, multe: str, feminin: bool = False) -> str:
    """„un volum”, „două anunțuri”, „12 anunțuri”, „23 de anunțuri”"""
    c = _CUVINTE.get(n, (str(n),) * 2)[1 if feminin else 0]
    return f"{c} {unul}" if n == 1 else f"{c} {'de ' if n >= 20 and (n % 100 == 0 or n % 100 >= 20) else ''}{multe}"


def de_ori(x: float) -> str:
    return f"de {cifra(x, 1 if x < 3 and round(x, 1) % 1 else 0)} ori"


# ---------- texte ----------
def curata(text, n: int = 200) -> str:
    """Un rând fără semne de control și fără litere ascunse; cel mult n semne."""
    t = unicodedata.normalize("NFC", str(text or "")[:n * 4 + 100])
    t = "".join(" " if c.isspace() else "" if unicodedata.category(c) in ("Cc", "Cf", "Cs", "Co", "Cn") else c for c in t)
    t = re.sub(r" +", " ", t).strip()
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"


# ---------- fișiere ----------
def scrie_atomic(cale, corp, incercari: int = 20) -> bool:
    """Fișier temporar + înlocuire; pe Windows înlocuirea poate fi refuzată o clipă, cât citește altcineva: se reia, cel mult o secundă."""
    cale = Path(cale)
    tmp = cale.with_name(cale.name + ".tmp")
    tmp.write_bytes(corp if isinstance(corp, bytes) else json.dumps(corp, ensure_ascii=False, allow_nan=False).encode("utf-8"))
    for _ in range(incercari):
        try:
            os.replace(tmp, cale)
            return True
        except PermissionError:
            time.sleep(.05)
    return False
