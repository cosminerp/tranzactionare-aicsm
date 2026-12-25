"""Autopsia unei vieți: când contul se golește, e lichidat sau se cere altă viață, spune din ce s-a pierdut.

`fotografia`, înainte să se închidă tot: ce ținea, de la ce preț și ce făcea piața în ultima oră. `pierderea`, după închidere: pierderea vieții despărțită în preț, comisioane și finanțare, pe
jucători și pe piețe. `lectia`: cauza, cine și pe ce piață a pierdut, cât din pierdere și ce s-ar fi întâmplat cu sume pe jumătate."""
from __future__ import annotations

from .cont import GOLIT_USD
from .plasa_mare import cate, mii

MISCARE = 0.05                                               # o piață „a căzut” dacă e cu 5% sub maximul ultimei ore („a urcat”: cu 5% peste minimul ei)
GENERALA = 1 / 3                                             # mișcare mare a pieței: o treime din piețe au făcut la fel
NUME = {"XBT": "Bitcoin", "ETH": "Ethereum"}


def _ora(p):
    """(cât e sub maximul ultimei ore, cât e peste minimul ei), ca fracții; None fără prețuri."""
    L = [x for x in p.ora_pret if x]
    acum = p.reper() or p.marcaj or (L[-1] if L else None)
    return (min(acum / max(L) - 1, 0.0), max(acum / min(L) - 1, 0.0)) if L and acum else None


def _piata(pf) -> str:
    return NUME.get(pf[3:-3], pf[3:-3])


def _pct(x) -> str:
    return f"{abs(100 * x):.{0 if abs(x) >= 0.0995 else 1}f}%".replace(".", ",")


def fotografia(casa, t, motiv) -> dict:
    c, P = casa.cont, casa.piete
    e, ore = c.expunere(), {pf: o for pf, p in P.items() if (o := _ora(p))}
    poz = sorted(([j, pf, round(x.cant * (P[pf].marcaj or x.mediu), 2), round(c.net((j, pf)), 2), x.mediu] for (j, pf), x in c.poz.items() if x.cant), key=lambda v: v[3])
    btc = ore.get("PF_XBTUSD")
    return {"motiv": motiv, "ore": round((t - c.pornita_la) / 3600000, 1), "valoare_inainte": round(c.valoare, 2), "maxim": round(c.maxim, 2), "levier": round(e["la_bursa"] / c.valoare, 1) if c.valoare > 0 else None,
            "tinut_usd": round(e["brut"], 2), "tinut_net_usd": round(e["net"], 2), "intretinere": round(c.intretinere(), 2), "pozitii": poz[:15],
            "ultima_ora": {"net": round(c.net_ora(t // 60000, c.pornita_la), 2), "piete": len(ore), "cazute": sum(o[0] <= -MISCARE for o in ore.values()), "urcate": sum(o[1] >= MISCARE for o in ore.values()), "btc": [round(v, 4) for v in btc] if btc else None},
            "pierdut_long": round(sum(-min(v[3], 0.0) for v in poz if v[2] > 0), 2), "pierdut_short": round(sum(-min(v[3], 0.0) for v in poz if v[2] < 0), 2), "tranzactii": c.tranzactii, "inchideri": c.inchideri, "pe_minus": c.inchideri - c.castigatoare}


def pierderea(casa, a):
    """Completează autopsia după ce s-a închis tot, la prețurile de ieșire adevărate (`cont.pret_inchidere`)."""
    c, r = casa.cont, lambda x: round(x, 2)
    com, fin, total = sum(x.comision for x in c.poz.values()), -sum(x.finantare for x in c.poz.values()), c.capital - c.valoare
    J, Q = {}, {}
    for (j, pf) in c.poz:
        n = c.net((j, pf))
        J[j], Q[pf] = J.get(j, 0.0) + n, Q.get(pf, 0.0) + n
    a["final"], a["pierdere"] = r(c.valoare), {"total": r(total), "pret": r(total - com - fin), "comisioane": r(com), "finantare": r(fin)}
    a["pe_jucatori"] = {j: r(n) for j, n in sorted(J.items(), key=lambda v: v[1])}
    a["piete_rele"] = [[pf, r(n)] for pf, n in sorted(Q.items(), key=lambda v: v[1])[:5] if n < 0]
    a["locuri_rele"] = [[j, pf, r(c.net((j, pf))), r(c.poz[(j, pf)].comision), r(-c.poz[(j, pf)].finantare)] for j, pf in sorted(c.poz, key=c.net)[:5]]
    v = max(c.poz, key=lambda k: -c.poz[k].finantare, default=None)
    a["finantarea_cea_mai_mare"] = [*v, r(-c.poz[v].finantare)] if v else None
    a["iesiri"] = {pf: c.pret_inchidere[pf] for _j, pf, *_ in a["pozitii"] if c.pret_inchidere.get(pf)}
    # aceleași tranzacții cu sume de două ori mai mici: jumătate din pierdere (socoteală simplă, fără efectul asupra umplerilor)
    a["la_jumatate_de_marime"] = r(c.capital + (c.valoare - c.capital) / 2)
    a["la_jumatate_traia"] = a["la_jumatate_de_marime"] >= GOLIT_USD and c.capital + (a["valoare_inainte"] - c.capital) / 2 > a["intretinere"] / 2


def cauza(a) -> str:
    """„finantare”, „comisioane”, „cadere”, „urcare”, „o_piata” sau „adunate”: ce explică cea mai mare parte din pierdere."""
    p, o = a["pierdere"], a["ultima_ora"]
    if max(p["finantare"], p["comisioane"]) >= 0.5 * p["total"]:
        return "finantare" if p["finantare"] >= p["comisioane"] else "comisioane"
    if o["piete"] and -o["net"] >= 0.3 * p["total"]:         # o bună parte din pierdere e din ultima oră
        ce, k = ("cadere", "cazute") if a["pierdut_long"] >= a["pierdut_short"] else ("urcare", "urcate")
        if o[k] >= GENERALA * o["piete"]:
            return ce
    return "o_piata" if a["piete_rele"] and -a["piete_rele"][0][1] >= 0.5 * p["total"] else "adunate"


def _cine(a, nume, piata=None) -> str:
    """„Cel mai mult a pierdut Direcția: 6.420 USD (71% din pierdere), din care 2.310 USD pe SOL, unde ținea LONG, iar prețul a scăzut cu 24% de la intrare.”"""
    total = a["pierdere"]["total"]
    j, n = next(iter(a["pe_jucatori"].items()))
    if n >= 0:
        return ""
    o = f"Cel mai mult a pierdut {nume.get(j, j)}: {mii(n)} USD ({min(-n / total, 1):.0%} din pierdere)"
    q = next((x for x in a["locuri_rele"] if x[0] == j and x[2] < 0), None)
    if q:
        poz = next((x for x in a["pozitii"] if x[:2] == q[:2]), None)
        o += f", din care {mii(q[2])} USD pe {_piata(q[1])}"
        iesit = a["iesiri"].get(q[1])
        if poz and poz[4] and iesit:
            m = iesit / poz[4] - 1
            o += f", unde ținea {'LONG' if poz[2] > 0 else 'SHORT'}, iar prețul a {'urcat' if m > 0 else 'scăzut'} cu {_pct(m)} de la intrare"
    return o + "."


def lectia(a, motiv, nume) -> str:
    """Câteva propoziții pentru ecran. `nume`: {id jucător: numele lui}."""
    o, p = [], a.get("pierdere")
    total = p["total"] if p else 0.0
    if motiv == "cerut":
        o.append(f"Contul nu a murit: altă viață a fost cerută la {mii(a.get('final') or 0.0)} USD.")
    elif motiv == "lichidat" and p:
        o.append(f"Lichidat: ținea {mii(a['tinut_usd'])} USD, iar cei {mii(max(a['valoare_inainte'], 0.0))} USD rămași nu mai acopereau marja de întreținere ({mii(a['intretinere'])} USD).")
    if p and total >= (500 if motiv == "cerut" else 1):
        ce, u = cauza(a), a["ultima_ora"]
        parte = lambda x: f"{min(x / total, 1):.0%} din pierdere"
        if ce == "finantare":
            j, pf, f = a["finantarea_cea_mai_mare"]
            o.append(f"Finanțarea a luat cel mai mult: {mii(p['finantare'])} USD ({parte(p['finantare'])}), din care {mii(f)} USD la {nume.get(j, j)}, pe {_piata(pf)}.")
        elif ce == "comisioane":
            o.append(f"Comisioanele au luat cel mai mult: {mii(p['comisioane'])} USD ({parte(p['comisioane'])}), în {cate(a['tranzactii'], 'o tranzacție', 'tranzacții')}.")
        elif ce in ("cadere", "urcare"):
            b, k = u["btc"], ce == "cadere"
            o.append(f"{'Cădere' if k else 'Urcare'} mare a pieței: în ultima oră {u['cazute' if k else 'urcate']} din {cate(u['piete'], 'o piață', 'piețe')} au {'scăzut' if k else 'urcat'} cu peste 5%"
                     + (f", Bitcoin cu {_pct(b[0 if k else 1])}" if b else "") + f", iar contul ținea {'LONG' if a['tinut_net_usd'] > 0 else 'SHORT'} {mii(a['tinut_net_usd'])} USD cu totul.")
        elif ce == "o_piata":
            pf, n = a["piete_rele"][0]
            o.append(f"O singură piață a făcut pagubă mare: {_piata(pf)}, {mii(n)} USD ({parte(-n)}).")
        else:
            zile = a["ore"] / 24
            o.append(f"Fără o mișcare mare a pieței în ultima oră: pierderile s-au adunat în {cate(round(zile), 'o zi', 'zile') if zile >= 2 else cate(max(round(a['ore']), 1), 'o oră', 'ore')}"
                     + (f", iar {a['pe_minus']} din {cate(a['inchideri'], 'o poziție', 'poziții')} închise au ieșit pe minus" if a["inchideri"] else "") + ".")
        o.append(_cine(a, nume))
    if motiv == "cerut":
        if total >= 500:
            o.append(f"Cu sume pe jumătate pierderea era de circa {mii(total / 2)} USD.")
    elif a.get("la_jumatate_traia", a["la_jumatate_de_marime"] >= GOLIT_USD):
        o.append(f"Cu sume pe jumătate ar fi rămas cu {mii(a['la_jumatate_de_marime'])} USD și mergea mai departe.")
    else:
        h = a["la_jumatate_de_marime"]
        o.append(f"Nici cu sume pe jumătate nu scăpa: ar fi rămas cu {'−' if h < 0 else ''}{mii(h)} USD.")
    return " ".join(x for x in o if x)
