"""[M15 §3] Prin fluxul normal al motorului (Engine.on_bar → trade): cu profilul nou, coordonatorul completează portofoliul
în același ciclu (nu o intrare pe oră); o ieșire pe stop în tick declanșează înlocuitorul; profilul oprit = comportamentul vechi."""
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ai_17 import TMP, _engine  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# [M17] sesiunea bursei: testul verifică mecanica completării, nu calendarul — sesiunea e fixată deschisă (determinist)
from pariuai.company import academy as _acad  # noqa: E402
_acad._us_deschis = lambda *_a, **_k: True

try:
    eng, ex = _engine()
    eng.s = dict(eng.s, profil_m15=True, exercitii_cu_estimare_negativa=True)   # pâlnia veche a exercițiilor, explicit
    from pariuai import config
    config.save({"profil_m15": True, "exercitii_cu_estimare_negativa": True})
    eng.tick()
    for _ in range(2):
        ex.advance(1); eng.tick(); eng.on_bar()
    k = len(eng.broker.positions)
    ok(k >= 10, f"un singur ciclu: {k} poziții (minimul de 10 atins pe {len(eng.markets)} piețe), pâlnia: {eng.funnel.get("portofoliu")} {eng.funnel.get("portofoliu_refuzuri")} {eng.funnel.get("blocat")}")
    port = [p for p in eng.broker.positions.values() if "[portofoliu]" in p["why"]]
    ok(len(port) >= 1 and all(p.get("bara_ts") for p in port), "pozițiile portofoliului poartă bara predicției (pentru excluderea după stop)")
    # un stop atins în tick -> înlocuitorul în același tick
    sym, p = next((s, p) for s, p in eng.broker.positions.items() if "[portofoliu]" in p["why"])
    inainte = len(eng.broker.positions)
    eng.prices[sym] = p["stop"] * (0.99 if p["side"] > 0 else 1.01)
    eng._stop_atins(sym, p, eng.prices[sym])
    eng._coordonator_dupa_iesire()
    dupa = len(eng.broker.positions)
    ok(sym not in eng.broker.positions and dupa >= min(inainte, len(eng.markets) - 1),
       f"după stop: {inainte} → {dupa} (completat, fără reintrarea aceleiași predicții pe {sym.split('/')[0]})")
    # profilul oprit: calea veche (o intrare de învățare pe oră)
    eng2, ex2 = _engine()
    config.save({"profil_m15": False})
    eng2.s = dict(eng2.s, profil_m15=False)
    eng2.tick()
    for _ in range(2):
        ex2.advance(1); eng2.tick(); eng2.on_bar()
    ok(len(eng2.broker.positions) <= 2, f"profilul oprit: comportamentul vechi ({len(eng2.broker.positions)} poziții)")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
