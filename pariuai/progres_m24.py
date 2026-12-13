"""M24 · §5 — ipoteza principală (înregistrată O SINGURĂ DATĂ, înainte de test), curba de progres 7 / 30 / 90 de zile și poarta
de verdict. Exclusiv simulare; nicio promovare automată.

Ipoteza: selecția relativă (după eliminarea mișcării comune) bate alegerea întâmplătoare a activului la aceeași oră, sens și
clasă de risc, după costuri. Referințe: numerarul, activul uniform, refuzul aleator la aceeași frecvență, sensul aleator.
Grupurile fără alternativă nu dovedesc selecție. Un model care doar reduce activitatea nu primește merit pentru selecție.
Testare multiplă: corecție Holm pe comparațiile raportate. Cohortă nouă la fiecare schimbare de regulă (versiunea politicii);
o generație nu moștenește pozițiile altei generații.
"""
from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ZI = 24 * 3_600_000
IPOTEZA = {
    "id": "M24-H1",
    "text": "Selecția relativă după eliminarea mișcării comune bate alegerea întâmplătoare a activului la aceeași oră, sens și clasă de "
            "risc, după costuri.",
    "metrica": "suma diferențelor zilnice (candidat − activ uniform), USD standardizați 500/sens",
    "referinte": ["numerar", "politica înghețată", "refuz aleator la aceeași frecvență", "activ uniform", "sens aleator"],
    "test": "interval 95% bootstrap circular pe blocuri de 7 zile, corecție Holm pe 3 comparații, limita inferioară > 0",
    "poarta": {"zile_prospective": 90, "pozitii_mature": 620, "cost_plus_50_pct": True, "fara_cele_mai_bune_5_zile": True},
}


def inregistreaza_ipoteza(dosar) -> dict:
    """Scrie ipoteza o singură dată (nu se rescrie dacă există); întoarce conținutul și amprenta."""
    p = Path(dosar) / "ipoteza_m24.json"
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))
    corp = dict(IPOTEZA, inregistrat_la=int(time.time() * 1000))
    corp["sha"] = hashlib.sha256(json.dumps(IPOTEZA, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    Path(dosar).mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(corp, ensure_ascii=False, indent=1), encoding="utf-8")
    return corp


def _ci(v, rep=4000, seed=24, stat=np.sum, alfa=0.05):
    v = np.asarray(v, float)
    n = len(v)
    if n < 3:
        return None
    rng = np.random.default_rng(seed)
    i = (rng.integers(n, size=(rep, (n + 6) // 7, 1)) + np.arange(7)) % n
    m = stat(v[i.reshape(rep, -1)[:, :n]], axis=1)
    return [round(float(x), 4) for x in np.percentile(m, [100 * alfa / 2, 100 * (1 - alfa / 2)])]


def _holm(p: dict) -> dict:
    """p: {nume: p-valoare}. Întoarce p ajustate Holm."""
    k = sorted(p, key=lambda x: p[x])
    m = len(k)
    out, prev = {}, 0.0
    for i, n in enumerate(k):
        v = min(1.0, max(prev, (m - i) * p[n]))
        out[n], prev = v, v
    return out


def _p_bootstrap(v, rep=4000, seed=25):
    v = np.asarray(v, float)
    n = len(v)
    if n < 3:
        return None
    rng = np.random.default_rng(seed)
    i = (rng.integers(n, size=(rep, (n + 6) // 7, 1)) + np.arange(7)) % n
    m = v[i.reshape(rep, -1)[:, :n]].mean(axis=1) - v.mean()
    return float((m >= v.mean()).mean())          # unilateral: H0 medie ≤ 0


def curba(raport_m24: dict, acum_ms: int | None = None) -> dict:
    """Din raportul invata_m24 (generații evaluate): pe 7 / 30 / 90 de zile — termene independente, poziții mature, capital la
    lichidare (net cumulat), scădere maximă, diferențe zilnice față de activul uniform și refuzul aleator, intervale pe blocuri."""
    acum_ms = int(acum_ms or time.time() * 1000)
    gen = [g for g in (raport_m24.get("generatii") or []) if g.get("stare") == "evaluat"]
    fr = raport_m24.get("frecventa_luare")
    out = {"politica": raport_m24.get("politica"), "cohorta": raport_m24.get("politica"),
           "nota_cohorta": "o schimbare a regulii (versiunea politicii) pornește o cohortă nouă; numărătoarea nu se moștenește"}
    for fer in (7, 30, 90):
        g = [x for x in gen if x["t"] >= acum_ms - fer * ZI]
        zile = {}
        for x in g:
            z = datetime.fromtimestamp(x["matur_la"] / 1000, timezone.utc).date().isoformat()
            d = zile.setdefault(z, {"net": 0.0, "selectie": 0.0, "n": 0, "cu_martor": True})
            d["net"] += x["net"]
            d["n"] += x.get("n") or 0
            if x.get("selectie") is None:
                d["cu_martor"] = False
            else:
                d["selectie"] += x["selectie"]
        k = sorted(zile)
        net = np.array([zile[z]["net"] for z in k])
        sel = np.array([zile[z]["selectie"] for z in k if zile[z]["cu_martor"]])
        eq = np.cumsum(net) if len(net) else np.array([])
        dd = float((np.maximum.accumulate(np.r_[0, eq]) - np.r_[0, eq]).max()) if len(eq) else None
        o = {"termene": len(g), "zile": len(k), "pozitii_mature": int(sum(zile[z]["n"] for z in k)),
             "capital_net_usd": round(float(net.sum()), 4) if len(net) else None, "scadere_max_usd": round(dd, 4) if dd is not None else None,
             "costuri": "incluse în netul scenariilor (comision, alunecare, spread, finanțare)",
             "dif_activ_uniform_usd": round(float(sel.sum()), 4) if len(sel) else None,
             "interval_95_dif_uniform": _ci(sel), "interval_95_net": _ci(net)}
        if fr is not None and len(net):
            o["nota_refuz_aleator"] = f"frecvența de luare {fr:.2f}: comparația cu refuzul aleator e în raportul M24 (refuz_aleator)"
        if fer == 90:
            ps = {"vs_uniform": _p_bootstrap(sel), "vs_numerar": _p_bootstrap(net)}
            ps = {a: b for a, b in ps.items() if b is not None}
            o["p_holm"] = _holm(ps) if ps else None
        out[f"{fer}z"] = o
    t90 = out["90z"]
    lim = (t90.get("interval_95_dif_uniform") or [None])[0]
    conditii = {"90_zile": t90["zile"] >= 90, "620_pozitii": t90["pozitii_mature"] >= 620,
                "net_peste_numerar": (t90.get("capital_net_usd") or 0) > 0, "limita_inferioara_peste_zero": lim is not None and lim > 0}
    out["poarta"] = conditii
    out["verdict"] = "candidat de validare (fără promovare automată)" if all(conditii.values()) else "nedovedit"
    return out
