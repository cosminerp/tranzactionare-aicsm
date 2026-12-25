"""Protocolul probei, scris înainte de pornire, cu amprentă: nicio schimbare de prag pe parcurs. Procesul nu pornește dacă fișierul nu mai corespunde amprentei."""
import hashlib
import json
from pathlib import Path


def amprenta(cale) -> str:
    """Pe conținut, nu pe sfârșiturile de rând (Windows le poate schimba la descărcare)."""
    return hashlib.sha256(Path(cale).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def incarca(dosar=None) -> dict:
    d = Path(dosar) if dosar else Path(__file__).parent
    a = amprenta(d / "protocol.json")
    scris = (d / "protocol.sha256").read_text(encoding="utf-8").split()[0]
    if a != scris:
        raise RuntimeError("protocolul probei a fost schimbat după ce a fost scris; proba nu pornește")
    p = json.loads((d / "protocol.json").read_text(encoding="utf-8"))
    p["amprenta"] = a
    return p
