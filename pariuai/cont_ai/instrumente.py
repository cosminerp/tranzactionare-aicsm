"""Fișa instrumentelor: ce fel e, la ce bursă stă, ce comision are, dacă plătește finanțare. Felul și bursa se citesc din nume, ca registrul vechi să rămână neschimbat:
PF_ = perpetuu Kraken; XS_ = acțiune tokenizată (xStock) pe spot Kraken, plătită integral, numai LONG, fără finanțare; OX_ = perpetuu OKX Europe (X-Perp). Funcții pure."""
from ..model_zilnic.univers import EXCLUSE, moneda

BURSE = {"kraken": "Kraken", "okx": "OKX"}
FISE = {"PF_": {"fel": "perpetuu", "bursa": "kraken", "imediat_pb": 5.0, "alunecare_pb": 1.0}, "XS_": {"fel": "spot", "bursa": "kraken", "imediat_pb": 10.0, "alunecare_pb": 0.0},
        "OX_": {"fel": "perpetuu", "bursa": "okx", "imediat_pb": 5.0, "alunecare_pb": 1.0}}      # comisioanele publice la ordin imediat, treapta de bază, 25.12.2026
ACTIUNI = EXCLUSE["acțiuni și fonduri tokenizate"] | {"GLD", "SLV"}      # tot ce e titlu la bursă, deci poate avea împărțiri și dividende


def fisa(sim) -> dict: return FISE[sim[:3]]


def bursa(sim) -> str: return fisa(sim)["bursa"]


def e_spot(sim) -> bool: return fisa(sim)["fel"] == "spot"


def baza(sim) -> str:
    """Moneda sau acțiunea din spatele instrumentului: PF_XBTUSD → BTC, PF_AAPLXUSD → AAPL, XS_AAPLxUSD → AAPL, OX_BTC → BTC"""
    if sim[:3] == "OX_":
        return sim[3:]
    if sim[:3] == "XS_":
        return sim[3:-3].removesuffix("x")
    b = moneda(sim); return b[:-1] if b.endswith("X") and b not in ACTIUNI and b[:-1] in ACTIUNI else b


def e_actiune(sim) -> bool: return sim[:3] == "XS_" or baza(sim) in ACTIUNI


def eticheta(sim) -> str:
    """Numele scurt din pagină; la perpetuele Kraken pe monede rămâne cel dintotdeauna"""
    return f"{baza(sim)} spot" if e_spot(sim) else f"{baza(sim)} OKX" if bursa(sim) == "okx" else baza(sim)


def cost_imediat_pb(sim, spread_pb) -> float:
    """Costul unei laturi la ordin imediat, în puncte de bază: comision, jumătate din spread, alunecare"""
    f = fisa(sim); return f["imediat_pb"] + spread_pb / 2 + f["alunecare_pb"]
