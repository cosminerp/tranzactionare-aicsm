"""Regulile CRO din 13.12 (auditul zilei): avantaj ≥ 2× cost, AI-ul nu merge contra impulsului 6 h până nu dovedește că îl
bate, exercițiile peste minim numai pe piețe ieftine, expunerea netă nu crește contra regimului pieței (BTC 72 h).
Minimul de 10 exerciții impuse rămâne neatins; limitele proprietarului nu se schimbă."""
import os
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_cro_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import portofoliu_m15 as pm  # noqa: E402

# [M37] Testele de aici verifică regulile de intrare cu avantaj; premisa lor este o direcție deja dovedită.
# (Fără dovadă pozitivă, portofoliul deschide numai exerciții echilibrate — verificat în test_portofoliu_m35.py.)
from pariuai.portofoliu_m15 import Coordonator as _Coordonator_m37  # noqa: E402
_Coordonator_m37._dovada_directie = lambda self, e, s: {"dovedit": True, "motiv": "premisa testului"}

# clasa Motor (brokerul fictiv izolat) din suita M15, fără a rula suita
_src = (Path(__file__).resolve().parent / "test_m15_portofoliu.py").read_text(encoding="utf-8").split("\ntry:\n")[0]
_ns = {"__file__": str(Path(__file__).resolve().parent / "test_m15_portofoliu.py")}
exec(compile(_src.replace('TMP = tempfile.mkdtemp(prefix="pariuai_m15p_")', f'TMP = {TMP!r}'), "test_m15_portofoliu", "exec"), _ns)
Motor = _ns["Motor"]


def MotorCRO(*a, **k):
    """[M23] regulile CRO sunt un braț opt-in (m23_cro), implicit oprit."""
    m = _ns["Motor"](*a, **k)
    m.s["m23_cro"] = True
    return m

OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


def lumanari(syms, panta, btc=None, panta_btc=0.0):
    ts = np.arange(400) * 3_600_000
    fr = [pd.DataFrame({"symbol": s, "ts": ts, "c": 100 * np.exp(panta * np.arange(400))}) for s in syms]
    if btc:
        fr.append(pd.DataFrame({"symbol": btc, "ts": ts, "c": 100 * np.exp(panta_btc * np.arange(400))}))
    return pd.concat(fr)


# impulsul și regimul
c = lumanari(["A", "B"], 0.002, "BTC", -0.001)
imp, reg = pm.impuls_si_regim(c, "BTC")
check("impulsul pe 6 h și regimul în scădere (BTC −1%+ pe 72 h, negativ pe 24 h)", imp["A"] > 0 and reg == -1, f"{imp.get('A'):.4f} {reg}")
check("regim neutru sub prag", pm.impuls_si_regim(lumanari(["A"], 0.0, "BTC", -0.0001), "BTC")[1] == 0)

# 1) avantaj sub 2× cost → exercițiu (bugetul de explorare limitează)
m = MotorCRO("cost", 60, e_net=10.0)                    # 10 pb net < 18 pb cost dus-întors
m.candles = lumanari(list(m.tickers), 0.002)
st = m.ruleaza()
check("avantajul sub 2× cost devine exercițiu (nu poziție cu avantaj)", st["refuzuri"].get("CRO: avantaj sub 2× cost → exercițiu", 0) == 60
      and not any("[avantaj]" in p["why"] for p in m.paper.positions.values()), str(st["refuzuri"]))
check("minimul de 10 exerciții impuse rămâne", len(m.paper.positions) >= 10)

# 2) AI contra impulsului 6 h → exercițiu
m = MotorCRO("imp", 30, e_net=40.0)
m.candles = lumanari(list(m.tickers), -0.002)          # piața scade: impulsul e SHORT, estimarea AI e LONG
st = m.ruleaza()
check("AI contra impulsului (nedovedit) → nu e tratat ca avantaj", st["refuzuri"].get("CRO: AI contra impulsului 6 h (nedovedit) → exercițiu", 0) == 30, str(st["refuzuri"]))

# 3) exerciții peste minim numai pe piețe cu spread ≤ 0,15%
m = MotorCRO("spread", 40, e_net=-20.0)
acum = time.time()
for s in m.tickers:
    m.tickers[s] = {"bid": 99.6, "ask": 100.4, "mid": 100.0, "ts": acum, "funding": 0.0, "vol24": 5e6}   # spread 0,8%
st = m.ruleaza()
check("exercițiile peste minim pe piețe scumpe sunt refuzate; minimul 10 rămâne", len(m.paper.positions) == 10
      and st["refuzuri"].get("CRO: exercițiu pe piață scumpă (spread > 0,15%)", 0) > 0, f"{len(m.paper.positions)} {st['refuzuri']}")

# 4) regimul: piață în scădere → nu crește expunerea netă LONG peste zero
m = MotorCRO("regim", 40, e_net=40.0)
m.candles = lumanari(list(m.tickers), 0.002, "BTCX/USD:USD", -0.002)
m._btc = lambda: "BTCX/USD:USD"
st = m.ruleaza()
net = sum(np.sign(p["side"]) * p["risk_usd"] for p in m.paper.positions.values() if "învățare impusă" not in p["why"])
check("în scădere: niciun LONG peste expunerea netă zero (în afara minimului impus)", st["refuzuri"].get("CRO: contra regimului pieței (BTC 72 h)", 0) > 0
      and net <= 1e-9, f"net {net:.2f} {st['refuzuri']}")

# [M23] implicit (fără m23_cro): nicio regulă CRO nu se aplică, motorul se comportă ca înainte
m = Motor("implicit", 30, e_net=40.0)
m.candles = lumanari(list(m.tickers), -0.002)
st = m.ruleaza()
check("M23: fără opțiunea m23_cro nu apare niciun refuz CRO", not any(k.startswith("CRO") for k in st["refuzuri"]), str(st["refuzuri"]))

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
