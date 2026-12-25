"""Conducta de intrare a unui proces copil: cât o ține deschisă părintele, copilul lucrează; când o închide (sau moare), copilul se oprește ordonat.

NU se citește blocant. Pe Windows, cât un fir stă într-o citire pe conductă, orice altă întrebare despre intrarea standard așteaptă după el, iar o bibliotecă încărcată în clipa aceea
(numpy, LightGBM) întreabă chiar la pornire: procesul rămâne nepornit, fără nicio eroare. Așa a stat contul curajos pe 25.12.2026, de la 15:59. De aceea aici se întreabă din când în când
dacă mai e cineva la celălalt capăt; nimic nu așteaptă în sistem între două întrebări."""
from __future__ import annotations

import os
import threading

PAS_S = 0.5
INCHISA = (109, 232, 233)          # ERROR_BROKEN_PIPE, ERROR_NO_DATA, ERROR_PIPE_NOT_CONNECTED


def _windows(oprire, pas_s, fd) -> bool:
    import ctypes
    import msvcrt
    from ctypes import wintypes as W
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.PeekNamedPipe.argtypes = [W.HANDLE, W.LPVOID, W.DWORD, W.LPDWORD, W.LPDWORD, W.LPDWORD]
    k.PeekNamedPipe.restype = W.BOOL
    h, n = msvcrt.get_osfhandle(fd), W.DWORD()
    while not oprire.wait(pas_s):
        if not k.PeekNamedPipe(h, None, 0, None, ctypes.byref(n), None):
            return ctypes.get_last_error() in INCHISA        # altă greșeală: nu e o conductă; de viața părintelui are grijă veghea
        if n.value:
            os.read(fd, n.value)                             # sunt deja aici: citirea nu așteaptă
    return False


def _posix(oprire, pas_s, fd) -> bool:
    import select
    while not oprire.is_set():
        if select.select([fd], [], [], pas_s)[0] and not os.read(fd, 4096):
            return True
    return False


def asculta(oprire: threading.Event, nume: str = "conducta", pas_s: float = PAS_S, fd: int = 0) -> threading.Thread:
    """Pornește firul care pune `oprire` când conducta de intrare a fost închisă."""
    def fir():
        try:
            inchisa = (_windows if os.name == "nt" else _posix)(oprire, pas_s, fd)
        except (OSError, ValueError):
            inchisa = True
        if inchisa:
            oprire.set()
    f = threading.Thread(target=fir, daemon=True, name=nume)
    f.start()
    return f
