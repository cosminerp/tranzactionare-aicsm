"""Brațele mici: ce a trecut proba se face și pe viu, cu 1.000 USD virtuali de regulă, din oră în oră, cu prețurile de acum ale bursei (cumpără la „ask”, vinde la „bid”, 5 pb comision, 1 pb alunecare).
Aceeași regulă, același cod de semnale ca în simulare (`calcul.semnale`); aici se schimbă numai execuția, care e adevărată. Scrie și `semnale.json`, pentru jucătorul „oracol” din contul curajos."""
from __future__ import annotations

import json
import math
from pathlib import Path

from . import aduce, calcul, registru
from .clase import BTC, ETH, NASDAQ, activul
from .limbaj import in_cuvinte
from .panou import INCEPUT, Panou

ORA_MS = 3_600_000
TAXA = 6e-4                                                  # comision 5 pb + 1 pb alunecare, pe latură; spreadul e în preț
LIMITA_PIERDERE = -200.0                                     # USD: la o cincime din capital pierdută, în tranzacții închise și deschise la un loc, brațul închide tot și se oprește; regula merge în rezervă


def _ms(g) -> int:
    return (g + INCEPUT) * ORA_MS


def _pret(x, s):
    return x["ask"] if s > 0 else x["bid"]


def acoperire(P: Panou, r, m) -> list:
    a = r["acoperire"]
    if a == "btc" and P.S[m] != BTC:
        return [(BTC, 1.0)]
    if a == "piata":
        return [(BTC, .5), (ETH, .5)] if P.clase[m] == "monede" else [(NASDAQ, 1.0)]
    return []


def pret_iesire(P, pret, piata, s) -> float | None:
    """La cât se poate ieși acum dintr-o poziție de sens `s`; dacă piața nu are cotații, ultimul preț știut."""
    m = P.nr.get(piata)
    return _pret(pret[piata], -s) if piata in pret else float(P.c[m][-1]) if m is not None else None


def net_la(P, x, px, pret, fin) -> float:
    """Câștigul net al poziției închise la prețul `px`, ca fracție: prețul nostru, acoperirea, comisioanele de intrare și de ieșire, finanțarea plătită între timp."""
    s = x["sens"]
    net, cost = s * (px / x["pret_in"] - 1), 2 * TAXA
    for a in json.loads(x["acoperire"] or "[]"):
        net += a["cota"] * -s * ((pret_iesire(P, pret, a["piata"], -s) or a["pret_in"]) / a["pret_in"] - 1)
        cost += a["cota"] * 2 * TAXA
    return net + fin - cost


def inchide(R, P, x, px, t, motiv, pret, fin):
    net = net_la(P, x, px, pret, fin)
    R.db.execute("UPDATE brat_tranzactii SET inchisa_la=?, pret_out=?, finantare=?, net_pb=?, net_usd=?, motiv=? WHERE nr=?", (t, px, fin, round(1e4 * net, 2), round(net * x["usd"], 4), motiv, x["nr"]))


def finantare(P: Panou, s, piata, t0_ms, t1_ms) -> float:
    """Fracția primită (+) sau plătită (−) între două momente, din finanțarea pe ore."""
    m = P.nr.get(piata)
    if m is None:
        return 0.0
    a, b = (int(t // ORA_MS) - INCEPUT - int(P.t0[m]) for t in (t0_ms, t1_ms))
    f = P.finantare_cost(m)[max(a, 0):max(b, 0)]
    f = f[f == f]
    return -s * float(f.sum())


def fin_toata(P, x, t_ms) -> float:
    """Finanțarea poziției împreună cu a acoperirii ei."""
    return finantare(P, x["sens"], x["piata"], x["deschisa_la"], t_ms) + sum(a["cota"] * finantare(P, -x["sens"], a["piata"], x["deschisa_la"], t_ms) for a in json.loads(x["acoperire"] or "[]"))


def lichideaza(R, P, x, pret, t_ms):
    """Închide acum poziția unui braț oprit."""
    inchide(R, P, x, pret_iesire(P, pret, x["piata"], x["sens"]) or x["pret_in"], t_ms, "braț oprit", pret, fin_toata(P, x, t_ms))


def castig(R, P, b, pret, t_ms) -> float:
    """USD de la pornirea de acum a brațului: ce s-a închis, plus ce ar ieși dacă pozițiile deschise s-ar închide în clipa asta, după costuri."""
    o = R.una("SELECT COALESCE(SUM(net_usd),0) x FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NOT NULL AND deschisa_la>=?", b["id"], b["pornit_la"])["x"]
    for x in R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL AND deschisa_la>=?", b["id"], b["pornit_la"]):
        o += x["usd"] * net_la(P, x, pret_iesire(P, pret, x["piata"], x["sens"]) or x["pret_in"], pret, fin_toata(P, x, t_ms))
    return o


def ora(R: registru.Registru, P: Panou, net: aduce.Retea, dosar, t_ms: int) -> dict:
    """O trecere: bara tocmai încheiată, ieșirile, intrările, `semnale.json`."""
    g = t_ms // ORA_MS - INCEPUT - 1
    B = R.brate()
    piete = {P.nr[s] for s in (BTC, ETH, NASDAQ) if s in P.nr}
    for b in B:
        U = P.in_univers(b["regula"]["univers"])
        piete |= {m for m in range(len(P.S)) if P.vii[m] and U[min((g + 1) // 24, len(U) - 1), m]}
        piete |= {P.nr[x["piata"]] for x in b["deschise"] if x["piata"] in P.nr}
    pret, imp = aduce.adu_ora(P, net, g, sorted(piete), t_ms % ORA_MS > 180_000)
    if not pret:
        raise ConnectionError("nu au venit prețurile")
    noi = []
    for x in R.toate("SELECT t.* FROM brat_tranzactii t JOIN brate b ON b.id=t.brat WHERE t.inchisa_la IS NULL AND b.oprit_la IS NOT NULL"):
        lichideaza(R, P, x, pret, t_ms)                      # brațe oprite între timp (refacerea lunară, locul cedat): pozițiile lor se închid la prețul de acum
    for b in B:
        r = b["regula"]
        for x in R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", b["id"]):
            q, s = pret.get(x["piata"]), x["sens"]
            if x["piata"] in imp:                            # acțiune împărțită: intrarea, stopul și ținta trec în unitățile noi
                k = imp[x["piata"]]
                for c in ("pret_in", "stop", "tinta"):
                    x[c] = x[c] / k if x[c] else x[c]
                R.db.execute("UPDATE brat_tranzactii SET pret_in=?, stop=?, tinta=? WHERE nr=?", (x["pret_in"], x["stop"], x["tinta"], x["nr"]))
            m = P.nr.get(x["piata"])
            fin = fin_toata(P, x, t_ms)
            if q is None:                                    # piața nu mai există: ultimul preț știut
                if m is None or not P.vii[m] or t_ms > x["pana_la"] + 24 * ORA_MS:
                    inchide(R, P, x, float(P.c[m][-1]) if m is not None else x["pret_in"], t_ms, "scoasă de pe bursă", pret, fin)
                continue
            if (x["stop"] or x["tinta"]) and x["piata"] not in imp:                      # în ora împărțirii barele sunt în două unități
                L = net.lumanari(x["piata"], max(x["verificat_la"] // ORA_MS - INCEPUT, 0), g + 1)
                rau = [q["bid"] if s > 0 else q["ask"]]
                bine = list(rau)
                if L:
                    rau += [float(y) for y in (L[3] if s > 0 else L[2]) if y == y]
                    bine += [float(y) for y in (L[2] if s > 0 else L[3]) if y == y]
                rau, bine = (min(rau), max(bine)) if s > 0 else (max(rau), min(bine))
                if x["stop"] and s * (rau - x["stop"]) <= 0:
                    inchide(R, P, x, x["stop"] + .1 * (rau - x["stop"]), t_ms, "stop", pret, fin)
                    continue
                if x["tinta"] and s * (bine - x["tinta"]) > 0:
                    inchide(R, P, x, x["tinta"], t_ms, "țintă", pret, fin)
                    continue
            R.db.execute("UPDATE brat_tranzactii SET verificat_la=? WHERE nr=?", ((t_ms // ORA_MS) * ORA_MS, x["nr"]))
            if t_ms >= x["pana_la"] - 20 * 60_000:           # aceeași oră fixă cu intrarea, chiar dacă trecerea de acum a venit cu câteva minute mai devreme
                inchide(R, P, x, _pret(q, -s), t_ms, "timp", pret, fin)
        if castig(R, P, b, pret, t_ms) <= LIMITA_PIERDERE:
            for x in R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", b["id"]):
                lichideaza(R, P, x, pret, t_ms)
            R.opreste_brat(b["id"], "a pierdut o cincime din banii lui", t_ms)
            R.db.execute("UPDATE simulari SET rezerva=1, urmatoarea=? WHERE id=?", (t_ms + 30 * 24 * ORA_MS, b["id"]))
            continue
        deschise = {activul(x["piata"]) for x in R.toate("SELECT piata FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", b["id"])}
        G, M, S = calcul.semnale(P, r, de_la=g)
        usd = registru.CAPITAL_BRAT / r["cel_mult_deodata"]
        for gg, m, s in zip(G.tolist(), M.tolist(), S.tolist()):
            pf = P.S[m]
            q = pret.get(pf)
            if gg != g or len(deschise) >= r["cel_mult_deodata"] or activul(pf) in deschise or q is None or q["oprit"]:
                continue
            A = acoperire(P, r, m)
            if any(a not in pret for a, _ in A):
                continue
            p = _pret(q, s)
            A = [{"piata": a, "cota": w, "pret_in": _pret(pret[a], -s)} for a, w in A]
            x = {"brat": b["id"], "piata": pf, "sens": s, "usd": usd, "deschisa_la": t_ms, "pret_in": p, "pana_la": (t_ms // ORA_MS + r["tine_ore"]) * ORA_MS + t_ms % ORA_MS, "stop": p * (1 - s * r["stop_pct"] / 100) if r["stop_pct"] else None,
                 "tinta": p * (1 + s * r["tinta_pct"] / 100) if r["tinta_pct"] else None, "acoperire": json.dumps(A), "verificat_la": (t_ms // ORA_MS) * ORA_MS}
            R.db.execute(f"INSERT INTO brat_tranzactii({','.join(x)}) VALUES ({','.join('?' * len(x))})", tuple(x.values()))
            deschise.add(activul(pf))
            noi.append((b, x))
    scrie_semnale(R, dosar, g, noi, t_ms)
    return {"brate": len(B), "intrari": len(noi)}


def t_corectat(t, nr) -> float:
    """t-ul regulii după ce scădem cât ar fi ieșit la cea mai norocoasă din `nr` încercări fără niciun mecanism."""
    return round(math.sqrt(max((t or 0) * abs(t or 0) - 2 * math.log(max(nr, 1)), 0.0)), 2)


def scrie_semnale(R, dosar, g, noi, t_ms):
    """Pentru contul curajos (`pariuai/curajos/cititori/atelier.py`): ce a hotărât fiecare braț la ora asta și ce ține deschis."""
    cerute = R.cate()

    def fel(b, x):
        r = b["regula"]
        z = R.una("SELECT rezultat FROM simulari WHERE id=?", b["id"])
        z = json.loads(z["rezultat"]) if z and z["rezultat"] else {}
        return {"id": f"{b['id']}:{x['piata']}:{g}", "regula": b["id"], "nume": b["nume"], "piata": x["piata"], "sens": x["sens"], "la": t_ms, "valabil_pana": t_ms + 600_000,
                "tine_pana": x["pana_la"], "stop_pct": r["stop_pct"], "tinta_pct": r["tinta_pct"], "pret": x["pret_in"], "mu_pb": z.get("net_pb"), "sd_pb": (z.get("vazut") or {}).get("abatere_pb"), "n": z.get("n"), "t": z.get("t"), "t_corectat": t_corectat(z.get("t"), cerute),
                "acoperire": r["acoperire"], "de_ce": in_cuvinte(r)}
    registru.scrie_json(Path(dosar) / "semnale.json", {"versiune": 1, "scris_la": t_ms, "ora": _ms(g + 1), "semnale": [fel(b, x) for b, x in noi],
                                                      "deschise": [{"regula": b["id"], "nume": b["nume"], **x} for b in R.brate() for x in b["deschise"]]})
