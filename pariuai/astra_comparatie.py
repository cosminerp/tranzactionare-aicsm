"""ASTRA 02 secț. 8 — merită costul? Variantele A, A2, B, C, D și martorii, pe ACELEAȘI oportunități, cu protocolul înghețat
înainte de probă (cercetare/astra/preinregistrare_comparatie.json; aceleași reguli și aici, cu amprenta lor).

Numai date prospective din registrul real (baza sintetică se raportează separat, niciodată adunată). Fiecare variantă are
rezultatele ei, calculate cu aceeași execuție (astra_executie) din cotațiile capturate. Rezultatul tranzacțiilor e după costurile
pieței; rezultatul economic scade și costul API, o singură dată pe apel (variantele A2, B și C folosesc același apel).
Refuzurile: pierderi evitate și câștiguri ratate, separat, neadunate la profit. Verdictul rămâne «avantaj nedovedit» până
când datele trec toate pragurile preînregistrate.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
from pathlib import Path

from . import astra_baza, astra_evaluator, astra_executie as EX

PROTOCOL = {
    "id": "astra02-comparatie-1", "perioada_de_la": 1797804300,        # 21.12.2026 00:05 ora României: instalarea astra-m41-3
    "nominal_usd": 1000.0, "latenta_s": EX.LATENTA_S, "fereastra_intrare_s": EX.FEREASTRA_INTRARE_S,
    "toleranta_iesire_s": EX.TOLERANTA_IESIRE_S, "cost_adaugat_pb": 2 * EX.COMISION_PB + 2 * EX.ALUNECARE_PB,
    "variante": ("A", "A2", "B", "C", "D", "D_geaman"), "martori": ("numerar", "aleator"), "seminte": 200, "bootstrap": 2000, "saminta_bootstrap": 7,
    "stres_pb": (5.0, 10.0), "ferestre_s": {"24 h": 86400, "72 h": 3 * 86400, "14 zile": 14 * 86400},
    "verdict": {"zile_minime": 10, "p_holm": 0.05, "fara_cele_mai_bune_zile": 2, "stres_pb": 5.0},
    "C_indisponibil": "A neschimbată (eșec tehnic numărat)", "refuz_directie": "semnul q50 din dosar",
}
AMPRENTA = hashlib.sha256(json.dumps(PROTOCOL, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
DIR = {"LONG_SIM": 1, "SHORT_SIM": -1}


def _rez(cot, sens: int, t_dec: float, termen: float) -> dict:
    """Rezultatul executabil al unei direcții decise la t_dec (aceeași execuție pentru toate variantele)."""
    if not sens: return {"stare": "FARA_POZITIE", "net_usd": 0.0}
    i = EX.intrare(cot, t_dec, sens)
    if i["stare"] == "EXECUTAT" and i["t"] >= termen:
        return {"stare": "NECUNOSCUT", "motiv": "intrarea ar fi după termen"}
    o = EX.iesire(cot, termen, sens) if i["stare"] == "EXECUTAT" else {"stare": "NECUNOSCUT", "motiv": i.get("motiv")}
    r = EX.net(sens, i, o, nominal_usd=PROTOCOL["nominal_usd"])
    return r if r["stare"] == "REALIZAT" else {"stare": "NECUNOSCUT", "motiv": r.get("motiv")}


def oportunitati(data_dir, acum: float, de_la: float, cotatii_fn) -> list[dict]:
    """Toate cazurile scrise în registrul real cu E în [de_la, acum − 1 h − toleranță] (mature), cu deciziile fiecărei variante."""
    c = astra_baza.citire(data_dir)
    if c is None: return []
    out = []
    try:
        lim = acum - 3600 - EX.TOLERANTA_IESIRE_S
        ins = c.execute("SELECT id, E, dosar FROM instantaneu WHERE E >= ? AND E <= ? AND scris_la >= ? ORDER BY E",
                        (int(de_la), lim, PROTOCOL["perioada_de_la"])).fetchall()
        for ins_id, E, dosar in ins:
            dosar = json.loads(dosar); harta = {x["case_id"]: x for x in dosar["cazuri"]}; termen = E + 3600
            loc = {cid: (sim, act, t) for cid, sim, act, t in c.execute("SELECT case_id, simbol, actiune, inghetat_la FROM decizie_locala WHERE instantaneu_id=?", (ins_id,))}
            if not loc: continue
            # A deschis efectiv numai dacă decizia s-a înghețat în fereastră (altfel: fără poziție, ca în registru)
            a_deschis = c.execute("SELECT COUNT(*) FROM pozitie_virtuala WHERE cerere_id = ?", (f"{ins_id}/local",)).fetchone()[0] > 0 or \
                all(act not in DIR for _s, act, _t in loc.values())
            cer = c.execute("SELECT id, stare, cod, cost_usd, actualizat_la FROM cerere WHERE instantaneu_id=? AND furnizor != 'sintetic-1' ORDER BY creat_la LIMIT 1", (ins_id,)).fetchone()
            ast = {}
            el = c.execute("SELECT v FROM masurare WHERE k = ?", (f"elevi_decizie:{ins_id}",)).fetchone()
            el = json.loads(el[0]).get("decizii", {}) if el else {}            # înghețate la scrierea instantaneului, din punctul de control de atunci
            if cer and cer[1] == "raspuns":
                ast = {cid: (a, corp, t) for cid, a, corp, t in c.execute("SELECT case_id, actiune, corp, scris_la FROM decizie_astra WHERE cerere_id=?", (cer[0],))}
            for cid, (sim, act, t_loc) in sorted(loc.items()):
                v = {d["nume"]: d["valoare"] for d in harta.get(cid, {}).get("dovezi", [])}
                q50 = v.get("q50")
                out.append({"E": E, "ins": ins_id, "case": cid, "sim": sim, "termen": termen, "zi": time.strftime("%Y-%m-%d", time.gmtime(E)),
                            "A": (DIR.get(act, 0) if a_deschis else 0, t_loc), "refuz_dir": (1 if q50 and q50 > 0 else (-1 if q50 and q50 < 0 else 0)) if act == "REFUZA" else 0,
                            "astra": ({"stare": "neîntrebat", "cod": cer[2] if cer else None} if not ast else
                                      {"stare": "răspuns", "actiune": ast.get(cid, ("INDISPONIBIL", None, None))[0],
                                       "corp": json.loads(ast[cid][1]) if cid in ast and ast[cid][1] else None, "t": ast.get(cid, (None, None, cer[4]))[2]}),
                            "cerere_cost": (cer[3] or 0.0) if cer and cer[1] in ("raspuns", "incert", "esuat") else 0.0, "cerere_id": cer[0] if cer else None,
                            "elev": el.get(cid, {}), "q": v})
    finally:
        c.close()
    for o in out: o["_cot"] = cotatii_fn(o["sim"], o["E"], o["termen"] + EX.TOLERANTA_IESIRE_S)
    return out


def calculeaza(op: list[dict], cot_btc=None) -> list[dict]:
    """Rezultatul fiecărei variante pe fiecare oportunitate. None = variantă necalculabilă pentru acea oportunitate."""
    rnd_frecv = {}
    for o in op: rnd_frecv.setdefault(o["ins"], []).append(1 if o["A"][0] else 0)
    for o in op:
        cot, termen = o["_cot"], o["termen"]; r = {}
        sA, tA = o["A"]; r["A"] = _rez(cot, sA, tA, termen)
        a = o["astra"]
        if a["stare"] == "răspuns":
            t_r = a["t"]; act = a["actiune"]
            r["A2"] = _rez(cot, sA, t_r, termen)
            if act in DIR: r["B"] = _rez(cot, DIR[act], t_r, termen)
            elif act == "ASTEAPTA" and a.get("corp"):
                x = a["corp"]; vu = astra_evaluator._ora(x.get("valid_until_utc")) or t_r
                q0 = EX.prima_cotatie(cot, o["E"], o["E"] + 300)
                tc = EX.confirmare(x["condition_id"], cot, cot_btc(o["E"], termen) if cot_btc else [], t_r + EX.LATENTA_S, min(vu, termen),
                                   {"mid0": EX.mid(q0) if q0 else None, "q10": o["q"].get("q10"), "q90": o["q"].get("q90")})
                r["B"] = _rez(cot, DIR.get(x.get("actiune_la_confirmare"), 0), tc, termen) if tc else {"stare": "FARA_POZITIE", "net_usd": 0.0}
            else:
                r["B"] = {"stare": "FARA_POZITIE", "net_usd": 0.0}
            if act == "INDISPONIBIL": r["C"] = dict(r["A"], tehnic=True)
            elif sA and DIR.get(act) == sA: r["C"] = _rez(cot, sA, t_r, termen)
            else: r["C"] = {"stare": "FARA_POZITIE", "net_usd": 0.0, "veto": bool(sA)}
        else:
            r["A2"] = r["B"] = r["C"] = None
        for k, eid in (("D", "E02_instruit"), ("D_geaman", "E01_martor")):
            s = o["elev"].get(eid)
            r[k] = None if s is None else _rez(cot, s, tA, termen)
        r["numerar"] = {"stare": "FARA_POZITIE", "net_usd": 0.0}
        if o["refuz_dir"] and not sA:
            h = _rez(cot, o["refuz_dir"], tA, termen); r["refuz_ipotetic"] = h
        o["r"] = r
    # martorul aleator: în fiecare oră, aceeași frecvență de intrare ca A, pe cazuri și sensuri aleatoare (semințe fixe)
    pe_ora = {}
    for i, o in enumerate(op): pe_ora.setdefault(o["ins"], []).append(i)
    for o in op:
        o["aleator"] = []
        o["_ipotetic"] = {sens: _rez(o["_cot"], sens, o["A"][1], o["termen"]) for sens in (1, -1)}       # aceeași execuție, calculată o dată
    for s in range(PROTOCOL["seminte"]):
        g = random.Random(s)
        for ins, idx in sorted(pe_ora.items()):
            k = sum(1 for i in idx if op[i]["A"][0])
            alese = set(g.sample(idx, k)) if k else set()
            for i in idx:
                o = op[i]
                if i in alese:
                    rr = o["_ipotetic"][g.choice((1, -1))]
                    o["aleator"].append(rr.get("net_usd") if rr["stare"] == "REALIZAT" else None)
                else:
                    o["aleator"].append(0.0)
    return op


def _scadere_maxima(seria) -> float:
    vf, cap, dd = 0.0, 0.0, 0.0
    for x in seria:
        cap += x; vf = max(vf, cap); dd = min(dd, cap - vf)
    return round(dd, 4)


def metrici(rr: list, nominal: float) -> dict:
    """rr: rezultatele unei variante (dicturi, în ordinea timpului). Pozițiile REALIZATE intră în medii; necunoscutele separat."""
    real = [x["net_usd"] for x in rr if x and x.get("stare") == "REALIZAT"]
    nec = sum(1 for x in rr if x and x.get("stare") == "NECUNOSCUT")
    fara = sum(1 for x in rr if x and x.get("stare") == "FARA_POZITIE")
    plus = [x for x in real if x > 0]; minus = [x for x in real if x < 0]; zero = [x for x in real if x == 0]
    s = sorted(real); med = (s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2) if s else None
    return {"oportunitati": len([x for x in rr if x is not None]), "pozitii_inchise": len(real), "fara_pozitie": fara, "necunoscute": nec,
            "pe_plus_pct": round(100 * len(plus) / len(real), 1) if real else None, "zero": len(zero),
            "profit_mediu": round(sum(plus) / len(plus), 4) if plus else None, "pierdere_medie": round(sum(minus) / len(minus), 4) if minus else None,
            "mediana": round(med, 4) if med is not None else None, "net_total": round(sum(real), 4), "expunere_usd": round(len(real) * nominal, 0),
            "scadere_maxima": _scadere_maxima(real), "peste_1usd": sum(1 for x in real if x >= 1), "sub_minus_1usd": sum(1 for x in real if x <= -1),
            "pondere_peste_1usd_pct": round(100 * sum(1 for x in real if x >= 1) / len(real), 1) if real else None,
            "pondere_sub_minus_1usd_pct": round(100 * sum(1 for x in real if x <= -1) / len(real), 1) if real else None}


def _pe_zile(op, cheie, stres_pb=0.0) -> dict:
    z = {}
    for o in op:
        x = o["r"].get(cheie) if cheie != "aleator" else None
        if x and x.get("stare") == "REALIZAT":
            z[o["zi"]] = z.get(o["zi"], 0.0) + x["net_usd"] - stres_pb * PROTOCOL["nominal_usd"] / 1e4
        elif x is not None:
            z.setdefault(o["zi"], 0.0)
    return z


def _t_p(dif: list) -> tuple:
    n = len(dif)
    if n < 2: return None, None
    m = sum(dif) / n; sd = math.sqrt(sum((x - m) ** 2 for x in dif) / (n - 1))
    if sd == 0: return None, None
    t = m / (sd / math.sqrt(n))
    p = math.erfc(abs(t) / math.sqrt(2)) / 2 if t > 0 else 1 - math.erfc(abs(t) / math.sqrt(2)) / 2      # unilateral, aproximare normală
    return round(t, 3), round(p, 5)


def _bootstrap(zile: list) -> list | None:
    if len(zile) < 2: return None
    g = random.Random(PROTOCOL["saminta_bootstrap"]); n = len(zile)
    m = sorted(sum(g.choice(zile) for _ in range(n)) / n for _ in range(PROTOCOL["bootstrap"]))
    return [round(m[int(0.025 * len(m))], 4), round(m[int(0.975 * len(m)) - 1], 4)]


def raport(op: list[dict], acum: float, cost_api_total: float, esecuri_tehnice: int) -> dict:
    nominal = PROTOCOL["nominal_usd"]; out = {"protocol": PROTOCOL["id"], "amprenta_protocol": AMPRENTA, "calculat_la": acum, "sursa": "prospectiv (registrul real)",
                                              "ferestre": {}, "variante": {}, "refuzuri": {}, "verdict": {}}
    for nume, sec in PROTOCOL["ferestre_s"].items():
        oo = [o for o in op if o["E"] >= acum - sec]
        f = {"oportunitati": len(oo), "de_la": min((o["E"] for o in oo), default=None), "pana_la": max((o["termen"] for o in oo), default=None)}
        for v in PROTOCOL["variante"] + ("numerar",):
            rr = [o["r"].get(v) for o in oo]
            f[v] = metrici(rr, nominal) if any(x is not None for x in rr) else None
        al = [x for o in oo for x in o["aleator"]] if oo else []
        f["aleator"] = {"medie_pe_oportunitate": round(sum(x for x in al if x is not None) / max(1, len(oo) * PROTOCOL["seminte"]), 4) if oo else None}
        out["ferestre"][nume] = f
    zile = sorted({o["zi"] for o in op})
    baza = _pe_zile(op, "A"); numerar = {z: 0.0 for z in zile}
    pvals = {}
    for v in PROTOCOL["variante"]:
        zv = _pe_zile(op, v)
        comune = [z for z in zile if z in zv and z in baza]
        dif_A = [zv[z] - baza[z] for z in comune]; dif_0 = [zv[z] for z in comune]
        t1, p1 = _t_p(dif_A); t0, p0 = _t_p(dif_0)
        valori = sorted(zv.values(), reverse=True)
        n_op = sum(1 for o in op if o["r"].get(v) is not None)
        out["variante"][v] = {"zile": len(zv), "net_usd_pe_zi": round(sum(zv.values()) / len(zv), 4) if zv else None,
                              "net_usd_pe_oportunitate": round(sum(zv.values()) / n_op, 4) if n_op else None, "interval_95_pe_zi": _bootstrap(list(zv.values())),
                              "fata_de_A": {"t": t1, "p": p1}, "fata_de_numerar": {"t": t0, "p": p0},
                              "fara_cea_mai_buna_zi": round(sum(valori[1:]) / max(1, len(valori) - 1), 4) if len(valori) > 1 else None,
                              "fara_cele_mai_bune_2_zile": round(sum(valori[2:]) / max(1, len(valori) - 2), 4) if len(valori) > 2 else None,
                              "stres": {f"+{int(s)} pb": (round(sum(_pe_zile(op, v, s).values()) / len(zv), 4) if zv else None) for s in PROTOCOL["stres_pb"]}}
        pvals[v] = max(p for p in (p1, p0) if p is not None) if (p1 is not None and p0 is not None) else None
    # Holm pe variantele cu p
    ok = sorted((p, v) for v, p in pvals.items() if p is not None)
    m = len(ok); holm = {}
    for k, (p, v) in enumerate(ok):
        holm[v] = min(1.0, max(holm.get(ok[k - 1][1], 0) if k else 0, p * (m - k)))
    pr = PROTOCOL["verdict"]
    for v in PROTOCOL["variante"]:
        x = out["variante"][v]
        dovedit = (x["zile"] >= pr["zile_minime"] and holm.get(v) is not None and holm[v] < pr["p_holm"]
                   and (x["fara_cele_mai_bune_2_zile"] or -1) > 0 and (x["stres"].get("+5 pb") or -1) > 0)
        x["p_holm"] = round(holm[v], 5) if v in holm else None
        out["verdict"][v] = "avantaj dovedit" if dovedit else "avantaj nedovedit"
    ev = [o["r"]["refuz_ipotetic"]["net_usd"] for o in op if o["r"].get("refuz_ipotetic", {}).get("stare") == "REALIZAT"]
    out["refuzuri"] = {"refuzuri_masurate": len(ev), "pierderi_evitate_usd": round(-sum(x for x in ev if x < 0), 4),
                       "castiguri_ratate_usd": round(sum(x for x in ev if x > 0), 4), "nota": "neadunate la profit; direcția = semnul q50 din dosar"}
    rez_tranz = {v: out["variante"][v]["net_usd_pe_zi"] for v in ("A2", "B", "C")}
    nz = max(1, len(zile))
    out["cost_api"] = {"total_usd": round(cost_api_total, 6), "pe_zi_usd": round(cost_api_total / nz, 6), "comun": True,
                       "nota": "A2, B și C folosesc același apel orar: costul se scade o singură dată (rulate separat ar costa la fel fiecare)",
                       "economic_pe_zi": {v: (round(x - cost_api_total / nz, 4) if x is not None else None) for v, x in rez_tranz.items()},
                       "esecuri_tehnice": esecuri_tehnice}
    acop = sum(1 for o in op if o["astra"]["stare"] == "răspuns")
    out["acoperire_astra"] = {"oportunitati": len(op), "cu_raspuns": acop, "rata_pct": round(100 * acop / len(op), 1) if op else None}
    lat = [o["astra"]["t"] - o["A"][1] for o in op if o["astra"]["stare"] == "răspuns" and o["astra"].get("t")]
    a_vs_a2 = [(o["r"]["A2"]["net_usd"] - o["r"]["A"]["net_usd"]) for o in op if o["r"].get("A2") and o["r"]["A2"].get("stare") == "REALIZAT" and o["r"]["A"].get("stare") == "REALIZAT"]
    out["latenta"] = {"mediana_s": round(sorted(lat)[len(lat) // 2], 1) if lat else None, "diferenta_A2_minus_A_usd": round(sum(a_vs_a2), 4) if a_vs_a2 else None}
    out["zile_acoperite"] = len(zile)
    return out


def ruleaza(data_dir, acum: float, cotatii_fn, cot_btc=None) -> dict:
    op = oportunitati(data_dir, acum, acum - 14 * 86400, cotatii_fn)
    calculeaza(op, cot_btc)
    c = astra_baza.citire(data_dir); cost, esec = 0.0, 0
    if c is not None:
        try:
            cost = float(c.execute("SELECT COALESCE(SUM(CASE WHEN stare='raspuns' THEN COALESCE(cost_usd,0) WHEN stare IN ('incert','esuat') THEN rezervat_usd ELSE 0 END),0) "
                                   "FROM cerere WHERE furnizor != 'sintetic-1' AND creat_la >= ?", (acum - 14 * 86400,)).fetchone()[0])
            esec = c.execute("SELECT COUNT(*) FROM cerere WHERE furnizor != 'sintetic-1' AND stare IN ('incert','esuat') AND creat_la >= ?", (acum - 14 * 86400,)).fetchone()[0]
        finally:
            c.close()
    r = raport(op, acum, cost, esec)
    def _v(o, v):
        x = o["r"].get(v)
        return None if x is None else (round(x["net_usd"], 4) if x.get("stare") == "REALIZAT" else x["stare"])
    r["cazuri"] = [{"id": f"{o['ins']}|{o['case']}", "E": o["E"], "ora": time.strftime("%d.%m %H:%M", time.gmtime(o["E"] + 7200)), "piata": o["sim"],
                    **{v: _v(o, v) for v in PROTOCOL["variante"]},
                    "refuz": (round(o["r"]["refuz_ipotetic"]["net_usd"], 4) if o["r"].get("refuz_ipotetic", {}).get("stare") == "REALIZAT" else None),
                    "aleator_mediu": (round(sum(x for x in o["aleator"] if x is not None) / len(o["aleator"]), 4) if o["aleator"] else None)} for o in op]
    r["oportunitati_ultimele"] = [{"ora": time.strftime("%d.%m %H:%M", time.gmtime(o["E"] + 7200)), "piata": o["sim"].split("/")[0],
                                   **{v: (round(o["r"][v]["net_usd"], 3) if o["r"].get(v) and o["r"][v].get("stare") == "REALIZAT" else
                                          (None if o["r"].get(v) is None else o["r"][v]["stare"])) for v in ("A", "B", "C", "D", "D_geaman")}}
                                  for o in op[-15:]]
    return r


def salveaza(data_dir, r: dict) -> Path:
    f = Path(data_dir) / "astra" / "comparatie.json"; f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(r, ensure_ascii=False, default=float), encoding="utf-8"); tmp.replace(f)
    return f
