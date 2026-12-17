import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Mandatul 11 §3 (sesiunea principală): controlul corelației înainte de a mări portofoliul.

Regresia „locului 61”: la reperul 027c659 matricea primea primii 60 de candidați (în ordinea de dinaintea filtrării și a
sortării după E_net) plus pozițiile brokerului, iar `RiskGate.size` verifica grupul numai pentru simbolurile din matrice.
Un candidat de pe locul 61, corelat cu o poziție vie, urca în clasamentul net și trecea, deși depășea bugetul grupului.
Aici: detectat indiferent de ordinea candidaților; corelația lipsă (istoric insuficient) → regula conservatoare explicită;
un candidat necorelat trece; expunerile externe și cele deschise în aceeași bară intră în control."""
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)
from pariuai.risk import RiskGate, correlations, corelatii_pentru_dimensionare  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n += 1
    print("ok:", m)


H = 3_600_000
rng = np.random.default_rng(61)
ts = np.arange(0, 300 * H, H)
rows = []
baza = rng.normal(0, 0.01, len(ts))
sim = [f"C{i:02d}/USD:USD" for i in range(70)]
for i, s in enumerate(sim):
    r = 0.97 * baza + 0.03 * rng.normal(0, 0.01, len(ts)) if s in ("C60/USD:USD", "C61/USD:USD") else rng.normal(0, 0.01, len(ts))
    for t, c in zip(ts, 100 * np.exp(np.cumsum(r))):
        rows.append((s, int(t), float(c)))
for t, c in zip(ts, 100 * np.exp(np.cumsum(baza))):
    rows.append(("VIU/USD:USD", int(t), float(c)))
for t, c in zip(ts[-20:], np.linspace(1, 2, 20)):              # istoric insuficient (20 de bare)
    rows.append(("NOU/USD:USD", int(t), float(c)))
candles = pd.DataFrame(rows, columns=["symbol", "ts", "c"])

setari = {"max_pozitii": 30, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0, "stop_zilnic_pct": 3.0,
          "stop_total_pct": 10.0, "levier_piete": {}, "stop_mult": 1.0}
gate = RiskGate(setari, 10_000.0, 10_000.0, 10_000.0)
carte = {"VIU/USD:USD": {"side": 1, "risk_usd": 100.0, "notional": 3000.0}}
# reperul vechi: candidatul C60 era pe locul 61 → în afara matricei → controlul grupului nu se făcea
vechi = correlations(candles, sim[:60] + list(carte))
ok("C60/USD:USD" not in vechi.columns, "reproducere: matricea veche (primii 60 + poziții) nu conține locul 61 → vechiul control al grupului "
   "(numai pentru simbolurile din matrice) nu se făcea")
res_vechi = gate.size("C60/USD:USD", 100.0, 0.01, 50, carte, vechi, 1, 1.0)
ok(res_vechi[0] == 0, f"chiar cu matricea veche, controlul nou nu mai lasă candidatul să treacă ({res_vechi[1]})")

for ordine in ("după lichiditate", "după E_net (61 urcă pe 1)", "aleator"):
    cand = list(sim)
    if ordine.startswith("după E_net"):
        cand = ["C60/USD:USD"] + [x for x in sim if x != "C60/USD:USD"]
    elif ordine == "aleator":
        cand = list(rng.permutation(sim))
    corr = corelatii_pentru_dimensionare(candles, cand, carte)
    res = gate.size("C60/USD:USD", 100.0, 0.01, 50, carte, corr, 1, 1.0)
    ok(res[0] == 0 and "corelate" in res[1], f"locul 61 corelat cu poziția vie e refuzat pentru grup, ordinea „{ordine}” ({res[1]})")

corr = corelatii_pentru_dimensionare(candles, sim, carte)
ok(abs(corr.loc["C60/USD:USD", "VIU/USD:USD"]) > 0.9 and corr.shape[0] == 71, "matricea acoperă toți cei 70 de candidați plus cartea")
ok(gate.size("C05/USD:USD", 100.0, 0.01, 50, carte, corr, 1, 1.0)[0] > 0, "un candidat necorelat trece")
ok(gate.size("C60/USD:USD", 100.0, 0.01, 50, carte, corr, -1, 1.0)[0] > 0, "pe latura opusă (acoperă poziția vie), corelatul nu e același pariu")

corr2 = corelatii_pentru_dimensionare(candles, ["NOU/USD:USD"], carte)
res = gate.size("NOU/USD:USD", 1.5, 0.01, 50, carte, corr2, 1, 1.0)
ok(res[0] == 0 and "necunoscută" in res[1], f"corelație lipsă / istoric insuficient: regula conservatoare, consemnată ({res[1]})")

# expunere externă (deschisă în afara aplicației) și o poziție deschisă în aceeași bară: amândouă contează
corr3 = corelatii_pentru_dimensionare(candles, ["C60/USD:USD", "C61/USD:USD"], {"VIU/USD:USD": 1})
ext = {"VIU/USD:USD": {"side": 1, "risk_usd": 60.0, "notional": 1000.0}}
ok(gate.size("C60/USD:USD", 100.0, 0.01, 50, ext, corr3, 1, 1.0)[0] == 0, "o poziție externă corelată intră în bugetul grupului")
mic = {"VIU/USD:USD": {"side": 1, "risk_usd": 40.0, "notional": 1000.0}}
ok(gate.size("C60/USD:USD", 100.0, 0.01, 50, mic, corr3, 1, 1.0)[0] > 0, "cu grupul încă sub plafon, primul corelat trece")
dupa = {**mic, "C60/USD:USD": {"side": 1, "risk_usd": 100.0, "notional": 3000.0}}      # deschis chiar în această bară
ok(gate.size("C61/USD:USD", 100.0, 0.01, 50, dupa, corr3, 1, 1.0)[0] == 0, "al doilea corelat din aceeași bară e refuzat: poziția abia deschisă contează")
src = open(os.path.join(ROOT, "pariuai", "engine.py"), encoding="utf-8").read()
ok(".head(60)" not in src and src.count("corelatii_pentru_dimensionare(") >= 2, "motorul nu mai taie matricea la 60 și folosește aceeași funcție pentru intrări și învățare")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
