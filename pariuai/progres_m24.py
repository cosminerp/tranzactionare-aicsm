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
    sursa = raport_m24.get("istoric_evaluare", raport_m24.get("generatii", []))
    gen = [g for g in sursa if g.get("stare") == "evaluat"]
    fin = acum_ms // ZI * ZI
    fr = raport_m24.get("frecventa_luare")
    out = {"politica": raport_m24.get("politica"), "cohorta": raport_m24.get("politica"),
           "nota_cohorta": "o schimbare a regulii (versiunea politicii) pornește o cohortă nouă; numărătoarea nu se moștenește"}
    for fer in (7, 30, 90):
        g = [x for x in gen if fin - fer * ZI <= x["matur_la"] < fin]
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
        # Martor descriptiv. Aceleași numere de intrări LONG și SHORT pe zi,
        # ore și active uniforme, buget liber în numerar. Nu echivalează riscul.
        alea = []
        alternative = 0
        for day in sorted(zile):
            grupa = [x for x in g if datetime.fromtimestamp(x["matur_la"]/1000,timezone.utc).date().isoformat()==day]
            if len({x["t"] for x in grupa}) != 4 or len(grupa)!=4:
                continue
            if any(not x.get("medii") or len(x.get("sensuri",[]))!=x["n"] for x in grupa):
                continue
            ref=0.
            for sens in ("long","short"):
                cnt=sum(sens in x["sensuri"] for x in grupa)
                alternative+=int(0<cnt<4)
                ref+=cnt*sum(x["medii"][sens] for x in grupa)/4
            alea.append(zile[day]["net"]-ref)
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
        o.update(zile_cu_martor=len(alea),grupuri_cu_alegere=alternative,
                 delta_refuz_usd=round(sum(alea),4) if alea else None,
                 interval_refuz=_ci(alea) if len(alea)==fer else None,
                 fara_top5=round(float(net.sum()-np.sort(net)[-5:].sum()),4) if len(net)>5 else None,
                 fereastra="zile UTC încheiate, după maturizare")
        if fr is not None and len(net):
            o["nota_refuz_aleator"] = f"frecvența de luare {fr:.2f}: comparația cu refuzul aleator e în raportul M24 (refuz_aleator)"
        if fer == 90:
            ps = {"vs_uniform": _p_bootstrap(sel), "vs_numerar": _p_bootstrap(net), "vs_refuz": _p_bootstrap(alea) if len(alea)==fer else None}
            ps = {a: b for a, b in ps.items() if b is not None}
            o["p_holm"] = _holm(ps) if ps else None
        out[f"{fer}z"] = o
    t90 = out["90z"]
    lim = (t90.get("interval_95_dif_uniform") or [None])[0]
    conditii = {"90_zile": t90["zile"] >= 90, "620_pozitii": t90["pozitii_mature"] >= 620,
                "net_peste_numerar": (t90.get("capital_net_usd") or 0) > 0, "limita_inferioara_peste_zero": lim is not None and lim > 0}
    holm=t90.get("p_holm") or {}
    conditii.update(istoric_integral="istoric_evaluare" in raport_m24,
        termene_complete=t90["termene"]==360 and t90["zile_cu_martor"]==90,
        refuz_peste_aleator=t90["grupuri_cu_alegere"]>0 and (t90["interval_refuz"] or [0])[0]>0,
        limita_numerar=(t90["interval_95_net"] or [0])[0]>0,
        holm=len(holm)==3 and max(holm.values())<.05,
        fara_top5=(t90["fara_top5"] or 0)>0)
    # Datele M24 vechi nu pot dovedi aceste teste. Nicio aprobare implicită.
    probe=raport_m24.get("probe_perechi_90z") or probe_perechi_90z(raport_m24, acum_ms)
    out["probe_perechi_90z"]=probe
    for cheie in ("cost_150","risc_comparabil","registru_reconciliat"):
        conditii[cheie]=probe.get(cheie) is True
    out["lipsuri"]=[k for k,v in conditii.items() if not v]
    # [M25 §2.1] progresul cumulativ de la începutul cohortei (separat de ferestrele mobile) și termenele ratate, cu motiv
    tot=[g for g in sursa if g.get("stare")=="evaluat" and g["matur_la"]<fin]
    out["cumulativ"]=dict(de_la=min((g["t"] for g in tot),default=None),termene=len(tot),pozitii=int(sum(g.get("n") or 0 for g in tot)),
                          net_usd=round(float(sum(g["net"] for g in tot)),4) if tot else None,
                          abtineri_explicite=sum(1 for g in tot if (g.get("n") or 0)==0),
                          nota="zero economic numai pentru abținere explicită (termen evaluat fără idee peste 0); termenele ratate nu sunt zero")
    out["termene_ratate"]=raport_m24.get("termene_ratate") or []
    out["ritm"]=dict(maxim_90z=720,necesar_620_pct=round(620/720*100,1),
                     nota="620 de poziții în 90 de zile cer 86,1% din maximul de 720; nu se forțează tranzacții: o politică rară continuă "
                          "prospectiv până acumulează ambele praguri (protocol înregistrat în ipoteza_m24.json)")
    out["poarta"] = conditii
    out["verdict"] = "candidat de validare (fără promovare automată)" if all(conditii.values()) else "nedovedit"
    return out



def probe_perechi_90z(raport_m24: dict, acum_ms: int | None = None) -> dict:
    """[M25 §2.2] Dovezile cerute de poartă, calculate (nu constante) pe aceleași termene, amprente și ID-uri din fereastra de 90 de
    zile UTC încheiate:
    - cost_150: netul fiecărui termen recalculat cu bid/ask, taxe și alunecare ×1,5 (finanțarea neschimbată); limita inferioară > 0;
    - risc_comparabil: același univers eligibil la decizie (prin construcție) și risc ex ante echivalent — volatilitatea orară pe 24 h
      a activului ales față de mediana universului în [0,67; 1,5] la ≥ 90% din termene;
    - registru_reconciliat: continuitate (360 de termene, niciunul ratat), amprente prezente la fiecare termen, sumele zilnice egale cu
      totalul, surse complete (martorul fără lipsuri)."""
    acum_ms = int(acum_ms or time.time() * 1000)
    fin = acum_ms // ZI * ZI
    g = [x for x in (raport_m24.get("istoric_evaluare") or []) if x.get("stare") == "evaluat" and fin - 90 * ZI <= x["matur_la"] < fin]
    o = {"termene": len(g), "ids": [x["t"] for x in g][:5] + (["…"] if len(g) > 5 else [])}
    v150 = [x.get("net150") for x in g]
    zile150 = {}
    for x in g:
        if x.get("net150") is not None:
            z = x["matur_la"] // ZI
            zile150[z] = zile150.get(z, 0.0) + x["net150"]
    ci150 = _ci(list(zile150.values())) if len(zile150) >= 3 else None
    o["cost_150"] = bool(g) and all(v is not None for v in v150) and ci150 is not None and ci150[0] > 0 and len(zile150) == 90
    o["cost_150_detalii"] = dict(net_usd=round(sum(v for v in v150 if v is not None), 4) if g else None, interval=ci150,
                                 lipsa=sum(v is None for v in v150))
    rr = [x.get("risc_raport") for x in g if x.get("n")]
    ok_r = [r for r in rr if r is not None and 0.67 <= r <= 1.5]
    o["risc_comparabil"] = bool(rr) and len(ok_r) >= 0.9 * len(rr) and all(r is not None for r in rr)
    o["risc_detalii"] = dict(termene_cu_pozitii=len(rr), comparabile=len(ok_r), necunoscute=sum(r is None for r in rr))
    ratate = [r for r in (raport_m24.get("termene_ratate") or []) if fin - 90 * ZI <= r["t"] < fin]
    suma_zile = sum(sum(x["net"] for x in g if x["matur_la"] // ZI == z) for z in {x["matur_la"] // ZI for x in g})
    o["registru_reconciliat"] = (len(g) == 360 and not ratate and all(x.get("sha_slot") and x.get("sha_scor") for x in g)
                                 and abs(suma_zile - sum(x["net"] for x in g)) < 1e-6 and all(not x.get("lipsa_martor") for x in g))
    o["registru_detalii"] = dict(termene=len(g), ratate=len(ratate), fara_amprenta=sum(not (x.get("sha_slot") and x.get("sha_scor")) for x in g),
                                 cu_lipsa_martor=sum(bool(x.get("lipsa_martor")) for x in g))
    return o
