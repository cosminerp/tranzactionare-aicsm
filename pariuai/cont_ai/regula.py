"""Parametrii înghețați (protocol.json) și limitele: se aplică mereu valoarea mai strictă dintre setările aplicației și protocol."""
import json
import math
from pathlib import Path

DOSAR = Path(__file__).resolve().parent
P = json.loads((DOSAR / "protocol.json").read_text(encoding="utf-8"))["parametri"]
ZI, ORA = 86_400, 3_600


def numar(x, zecimale=1, semn=False) -> str:
    """Un număr pentru oameni: virgulă zecimală și minus adevărat"""
    return f"{x:{'+' if semn else ''}.{zecimale}f}".replace(".", ",").replace("-", "−")


def _bun(x, alt):
    """O setare lipsă sau greșită nu lărgește nimic: rămâne protocolul."""
    return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0 else alt


def limite(setari: dict | None) -> dict:
    s = setari or {}
    oprire = min(P["oprire"], _bun(s.get("stop_total_pct"), 100.0) / 100); k = oprire / P["oprire"]          # un stop total mai strict strânge și treptele frânei
    zilnic = _bun(s.get("stop_zilnic_pct"), 100.0) / 100
    return {"levier": min(P["levier"], _bun(s.get("levier_global"), P["levier"])), "risc_piata": min(P["risc_piata"], _bun(s.get("risc_pe_tranzactie_pct"), 1.0) / 100),
            "oprire": oprire, "frana": [[a * k, b] for a, b in P["frana"]], "stop_zilnic": zilnic if zilnic < 1 else None}


def frana(scadere: float, lim: dict) -> float:
    """Mărimea după scăderea față de vârf: 1, apoi treptele, apoi 0 la oprire."""
    if scadere >= lim["oprire"] - 1e-12:
        return 0.0
    m = 1.0
    for prag, x in lim["frana"]:
        if scadere >= prag - 1e-12:
            m = min(m, x)
    return m


def e_ora_de_lucru(acum: float, ordine: bool = False) -> bool:
    """Cereri multe, calcul și ordine noi numai în minutele acestea; planul P+V folosește minutele 0-15."""
    m = int(acum) % ORA // 60
    return P["minut_start"] <= m < (P["minut_ordine"] if ordine else P["minut_stop"])
