"""ASTRA 02 secț. 4 — cheia OpenAI, păstrată criptat pe stație (Windows DPAPI, per utilizator).

  * cheia o introduce proprietarul, o singură dată, în câmpul mascat de pe pagina „Astra”;
  * pe disc ajunge numai forma criptată (date/astra/cheie.dpapi), pe care o poate desface doar același utilizator Windows;
  * nu se scrie în setări, în jurnale, în .env, în mediul global și nu se întoarce NICIODATĂ prin API — nici parțial;
  * `citeste()` e folosită numai de adaptorul Astra, în clipa apelului; restul aplicației află doar dacă există.
"""
import ctypes
import os
import sys
from pathlib import Path

VERSIUNE = "astra-cheie-1"
_ENTROPIE = b"ElectricWallTAI/astra/v1"


class CheieIndisponibila(RuntimeError):
    pass


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", ctypes.c_ulong), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(b: bytes):
    buf = ctypes.create_string_buffer(b, len(b))
    return _Blob(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf


def _dpapi(date: bytes, cripteaza: bool) -> bytes:
    if sys.platform != "win32":
        raise CheieIndisponibila("criptarea DPAPI există numai pe Windows")
    intrare, _tin = _blob(date); entropie, _tin2 = _blob(_ENTROPIE); iesire = _Blob()
    f = ctypes.windll.crypt32.CryptProtectData if cripteaza else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(intrare), None, ctypes.byref(entropie), None, None, 0x1, ctypes.byref(iesire)):   # 0x1 = fără fereastră
        raise CheieIndisponibila("DPAPI a refuzat operația (alt utilizator Windows decât cel care a pus cheia?)")
    try:
        return ctypes.string_at(iesire.pbData, iesire.cbData)
    finally:
        ctypes.windll.kernel32.LocalFree(iesire.pbData)


# pentru teste pe alt sistem se pot înlocui aceste două funcții; în aplicație rămân DPAPI
protejeaza = lambda b: _dpapi(b, True)      # noqa: E731
desface = lambda b: _dpapi(b, False)        # noqa: E731


def _fisier(data_dir) -> Path:
    return Path(data_dir) / "astra" / "cheie.dpapi"


def valida(cheie: str) -> str | None:
    """None dacă arată a cheie OpenAI; altfel motivul, fără să repete nimic din ea."""
    if not isinstance(cheie, str): return "lipsește"
    c = cheie.strip()
    if not c.startswith("sk-"): return "o cheie OpenAI începe cu „sk-”"
    if not 20 <= len(c) <= 400: return "lungime neobișnuită"
    if any(ch.isspace() or ord(ch) < 33 or ord(ch) > 126 for ch in c): return "conține spații sau caractere nepermise"
    return None


def salveaza(data_dir, cheie: str) -> None:
    motiv = valida(cheie)
    if motiv: raise ValueError(motiv)
    criptat = protejeaza(cheie.strip().encode("ascii"))
    f = _fisier(data_dir); f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp"); tmp.write_bytes(criptat); os.replace(tmp, f)


def exista(data_dir) -> bool:
    f = _fisier(data_dir)
    return f.is_file() and f.stat().st_size > 0


def verifica(data_dir) -> str:
    """„lipsă” / „ok” / „indisponibilă: …” — spune dacă procesul de acum o poate desface, fără să o întoarcă."""
    if not exista(data_dir): return "lipsă"
    try:
        return "ok" if valida(desface(_fisier(data_dir).read_bytes()).decode("ascii", "replace")) is None else "indisponibilă: conținut neașteptat"
    except Exception as e:  # noqa: BLE001
        return "indisponibilă: " + str(e)[:120]


def citeste(data_dir) -> str:
    """NUMAI pentru adaptorul Astra, în clipa apelului. Nu se jurnalizează și nu se păstrează."""
    if not exista(data_dir): raise CheieIndisponibila("nu a fost introdusă nicio cheie")
    return desface(_fisier(data_dir).read_bytes()).decode("ascii")


def sterge(data_dir) -> bool:
    f = _fisier(data_dir)
    if f.is_file():
        f.unlink(); return True
    return False
