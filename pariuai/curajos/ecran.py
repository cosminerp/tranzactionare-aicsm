"""Ce citește ecranul: `date/curajos/stare.json` (formatul e în contract). Timpul în secunde epoch, sumele în USD. Un lucru necunoscut e null, niciodată 0."""
from __future__ import annotations

import math
import os

from .ordine import JOS, SUS
from .plasa_mare import mii

KELLY = {1: 0.25, 2: 0.5, 3: 1.0, 4: 1.5, 5: 2.0}            # partea din suma potrivită (Kelly), pe trepte
LEVIER_CONT = {1: 5.0, 2: 5.0, 3: 5.0, 4: 7.5, 5: 10.0}      # cel mult atât pe contul întreg
PUTERE_05, PUTERE_1 = (round(math.sqrt(2 * 365 * math.log(1 + x)), 1) for x in (0.005, 0.01))      # la sume Kelly, creșterea pe an e puterea la pătrat / 2
ZILE_PUTERE = 20


def rot(x, n=2):
    return None if x is None or not math.isfinite(x) else round(x, n)


def calibrarea(reg, cont="curajos") -> list:
    """„Când am zis 60%, au ieșit pe plus 58% din 214”: siguranța afișată la fiecare tranzacție față de ce s-a întâmplat, pe trepte de 5 puncte."""
    L = reg.c.execute("SELECT siguranta_pct, net_usd FROM oportunitati WHERE cont=? AND siguranta_pct IS NOT NULL", (cont,)).fetchall()
    cu_op = [r[0] for r in reg.c.execute("SELECT DISTINCT jucator FROM oportunitati WHERE cont=?", (cont,))]
    L += [r[:2] for r in reg.c.execute("SELECT siguranta_pct, net, jucator FROM tranzactii WHERE cont=? AND ce='închide' AND siguranta_pct IS NOT NULL AND net IS NOT NULL", (cont,)) if r[2] not in cu_op]
    G: dict = {}
    for s, net in L:
        g = G.setdefault(min(int(s // 5) * 5, 95), [0, 0.0, 0])
        g[0] += 1
        g[1] += s
        g[2] += net > 0
    return [{"de_la": k, "pana_la": k + 5, "zis_pct": round(s / n, 1), "iesit_pct": round(100 * w / n, 1), "n": n} for k, (n, s, w) in sorted(G.items())]


def puterea(zile) -> dict:
    """Sharpe pe an din zilele vii ale contului."""
    v = [z["net_pct"] for z in zile if z["net_pct"] is not None]
    o = {"masurata": None, "necesara_05": PUTERE_05, "necesara_1": PUTERE_1, "text": f"Puterea se poate măsura după {ZILE_PUTERE} de zile încheiate; până acum sunt {len(v)}."}
    if len(v) >= ZILE_PUTERE:
        m = sum(v) / len(v)
        sd = math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1))
        o["masurata"] = rot(m / sd * math.sqrt(365), 2) if sd else None
        o["text"] = f"Măsurată pe {len(v)} zile; pentru 0,5% pe zi ar trebui {PUTERE_05}, pentru 1% ar trebui {PUTERE_1}."
    return o


def treptele(P) -> list:
    """Cele cinci trepte de îndrăzneală, în bani. `usd_la_60`: cât pune în joc la o tranzacție de care e 60% sigur, cu șanse egale de câștig și de pierdere (20% din cont la treapta 3)."""
    v, o = max(P.casa.cont.valoare, 0.0), []
    for n in range(1, 6):
        m = P.marimi_plasa[n]
        zi = f"o zi ca 10 octombrie 2025 ar costa plasa mare circa {mii(m['pierdere_zi_10_10'])} USD"
        text = {1: f"Ordine de {mii(m['usd_pe_ordin'])} USD, ca în proba prudentă; {zi}.",
                2: f"Ordine de {mii(m['usd_pe_ordin'])} USD, jumătate din suma potrivită; {zi}.",
                3: f"Ordine de {mii(m['usd_pe_ordin'])} USD, suma la care contul creștea cel mai repede în simulator; {zi}, iar la minimul zilei {mii(m['la_minimul_zilei'])}.",
                4: f"Plasa rămâne ca la treapta 3, fiindcă mai mare ar goli contul într-o zi ca 10 octombrie 2025 (așa, ar costa {mii(m['pierdere_zi_10_10'])} USD); ceilalți jucători pun de o dată și jumătate suma potrivită, deci și pierd cu jumătate mai mult.",
                5: f"Ceilalți jucători pun dublul sumei potrivite: pe termen lung contul nu mai crește, oricât de bun e semnalul, iar o serie rea îl golește; {zi}, peste pierderile lor."}[n]
        o.append({"nivel": n, "usd_pe_ordin": m["usd_pe_ordin"], "usd_pe_parte": m["usd_pe_parte"], "levier_max": LEVIER_CONT[n], "usd_la_60": round(0.2 * KELLY[n] * v, -1), "text": text})
    return o


def _istorie(P):
    """Zilele încheiate, viețile și verificarea siguranței se citesc din registru numai când se schimbă."""
    cheie = (P.zi, P.casa.cont.viata, P.ceas.ms() // 3600000)
    if getattr(P, "_istorie", (None,))[0] != cheie:
        c = P.reg.c
        zile = [{"zi": z, "net_usd": rot(n), "net_pct": rot(p, 3), "tranzactii": k} for z, n, p, k in c.execute("SELECT zi, net, net_pct, tranzactii FROM zile WHERE cont='curajos' AND jucator='*' ORDER BY zi DESC LIMIT 60")][::-1]
        vieti = [{"nr": n, "de_la": a // 1000, "pana_la": b // 1000, "maxim": m, "final": f, "motiv": mo, "lectie": l}
                 for n, a, b, m, f, mo, l in c.execute("SELECT nr, de_la, pana_la, maxim, final, motiv, lectie FROM vieti WHERE cont='curajos' ORDER BY nr DESC LIMIT 20")]
        P._istorie = (cheie, zile, vieti, calibrarea(P.reg), {j: n for j, n in c.execute("SELECT jucator, SUM(tranzactii) FROM zile WHERE cont='curajos' GROUP BY jucator")})
    return P._istorie[1:]


def _tranzactie(u) -> dict:
    return {"t": u["t"] // 1000, "piata": u["piata"], "sens": "LONG" if (u["sens"] > 0) == (u["ce"] == "deschide") else "SHORT", "ce": u["ce"], "pret": float(f"{u['pret']:.7g}"), "usd": rot(u["usd"]), "net": rot(u["net"]), "jucator": u["jucator"],
            "siguranta_pct": u["siguranta_pct"], "levier": u["levier"], "risc_pct": u["risc_pct"], "orizont_s": u["orizont_s"], "de_ce": u["de_ce"]}


def _umbra(u, t) -> dict:
    zile = (t - u.pornit_la) / 86400000 if u.pornit_la else 0.0
    net = u.net_acum()
    return {"id": u.nume, "nume": u.titlu, "net_usd": rot(net), "umpleri": u.nr, "usd_zi": rot(net / zile) if zile >= 1 else None, "zile": rot(zile, 1)}


def _starea(P, bune) -> tuple:
    k = P.casa
    if not P.comenzi["pornit"]:
        return "oprit", "Oprit din comenzi: nu mai deschide nimic, pozițiile se închid după regulile lor."
    if not bune:
        motive = [p.motiv for p in P.piete.values()]
        m = max(set(motive), key=motive.count) if motive else "nicio piață"
        return ("incalzire" if m == "încălzire" else "asteapta_date"), f"Așteaptă date: {m}."
    n = sum(1 for x in k.cont.poz.values() if x.cant)
    o = [j.nume for i, j in k.jucatori.items() if i not in k.opriti]
    return "merge", f"Merge pe {bune} din {len(P.piete)} piețe: {n} {'poziție' if n == 1 else 'poziții'}, {len(k.bursa.viu)} ordine care așteaptă. Joacă {', '.join(o)}; plasa mare e condusă de {P.conduce['nume']}."


def ecranul(P, t) -> dict:
    k, c, minut = P.casa, P.casa.cont, t // 60000
    zile, vieti, calibrare, tranz_vechi = _istorie(P)
    e, o = c.expunere(), k.bursa.suma_ordine()
    net_tot = c.valoare - c.intrat                           # peste toate viețile
    v24, i24, n24, r24 = c.acum_24h(minut)
    net24, netazi, v0 = net_tot - (v24 - i24), net_tot - (c.zi0["valoare"] - c.zi0["intrat"]), c.zi0["valoare"]
    com = sum(x.comision for x in c.poz.values())
    fin = sum(x.finantare for x in c.poz.values())
    bune = sum(p.date_bune for p in P.piete.values())
    st, text = _starea(P, bune)
    intretinere = c.intretinere()
    poz, piete = [], {}
    for (j, pf), x in c.poz.items():
        z = piete.setdefault(pf, {"net": 0.0, "tranzactii": 0, "pozitie_usd": 0.0})
        z["net"] += c.net((j, pf))
        z["tranzactii"] += x.inchise
        if not x.cant:
            continue
        m, i = P.piete[pf].marcaj or x.mediu, x.info or {}
        usd = x.cant * m
        z["pozitie_usd"] += usd
        brut_net = abs(c.net_cant.get(pf, 0.0)) * m
        lich = 1e4 * (c.valoare - intretinere) / brut_net if brut_net else None
        risc = 100 * abs(usd) * i["risc_pb"] / 1e4 / c.valoare if i.get("risc_pb") and c.valoare > 0 else i.get("risc_pct")
        poz.append({"piata": pf, "sens": "LONG" if usd > 0 else "SHORT", "usd": rot(abs(usd)), "levier": i.get("levier"), "siguranta_pct": i.get("siguranta_pct"), "risc_pct": rot(risc, 3), "jucator": j,
                    "deschisa_la": int(x.t // 1000), "net": rot(x.cant * (m - x.mediu) - x.com + x.fin), "stop_pb": i.get("stop_pb"), "lichidare_pb": rot(lich, 0) if lich is not None and lich < 10000 else None,
                    "orizont_s": i.get("orizont_s"), "de_ce": i.get("de_ce") or ""})
    poz.sort(key=lambda v: -v["usd"])
    pl = k.jucatori["plasa"]
    kj, ks = pl.motor.k_parte[JOS], pl.motor.k_parte[SUS]
    ord_pf: dict = {}
    for x in k.bursa.viu.values():
        if not x.inchide:
            ord_pf[x.pf] = ord_pf.get(x.pf, 0.0) + x.rest * (P.piete[x.pf].marcaj or 0.0)
    for pf in [pf for pf in P.piete if kj.get(pf) is not None or ks.get(pf) is not None]:
        piete.setdefault(pf, {"net": 0.0, "tranzactii": 0, "pozitie_usd": 0.0})
    L = [{"piata": pf, "net": rot(z["net"]), "tranzactii": z["tranzactii"], "k_cumparare": kj.get(pf), "k_vanzare": ks.get(pf), "usd": rot(ord_pf.get(pf, 0.0), 0), "pozitie_usd": rot(z["pozitie_usd"], 0)} for pf, z in piete.items()]
    L.sort(key=lambda v: (-abs(v["net"]), -abs(v["pozitie_usd"]), v["piata"]))
    juc = []
    for i, j in k.jucatori.items():
        n0, nz = c.pe_zi.get(i) or (0.0, 0)
        nt, ec = c.net_total(i), k.pazeste(j, j.ecran) or {}
        juc.append({"id": i, "nume": j.nume, "text": k.opriti.get(i) or ec.get("text") or "", "pornit": i not in k.opriti and P.comenzi["pornit"], "net_total": rot(nt), "net_azi": rot(nt - n0), "tranzactii_azi": nz,
                    "tranzactii_total": (tranz_vechi.get(i) or 0) + nz, "putere": ec.get("putere"), **{q: v for q, v in ec.items() if q not in ("text", "putere")}})
    m = P.marimi_plasa[P.comenzi["indrazneala"]]
    pierdere = m["pierdere_zi_10_10"]
    f = P.flux
    lag = sorted(f.lag_istoric)
    return {
        "versiune": 1, "scris_la": t // 1000, "simulare": True, "stare": st, "text": text, "pornit_la": (P.pornit_la or t) // 1000, "tinta_pct_zi": 0.5,
        "viata": {"nr": c.viata, "pornita_la": c.pornita_la // 1000 or (P.pornit_la or t) // 1000, "capital_start": c.capital},
        "cont": {"valoare": rot(c.valoare), "net_total": rot(c.valoare - c.capital), "net_total_pct": rot(100 * (c.valoare / c.capital - 1), 3), "net_toate_vietile": rot(net_tot),
                 "net_24h": rot(net24), "net_24h_pct": rot(100 * net24 / v24, 3) if v24 else None, "net_azi": rot(netazi), "net_azi_pct": rot(100 * netazi / v0, 3) if v0 else None,
                 "tranzactii_azi": c.nr_tranz - c.zi0["tranzactii"], "tranzactii_total": c.nr_tranz, "tranzactii_24h": c.nr_tranz - n24, "rulaj_24h": rot(c.rulaj_tot - r24, 0),
                 "comisioane_total": rot(com), "finantare_total": rot(fin), "pozitii": e["pozitii"], "pozitii_usd": rot(e["brut"]), "pozitii_net_usd": rot(e["net"]),
                 "ordine_deschise": o["n"], "ordine_cumparare_usd": rot(o["cumparare_usd"], 0), "ordine_vanzare_usd": rot(o["vanzare_usd"], 0),
                 "levier": rot(e["la_bursa"] / c.valoare, 2) if c.valoare > 0 else None, "marja_pct": rot(100 * c.im_total / c.valoare, 1) if c.valoare > 0 else None,
                 "scadere_max_pct": rot(100 * c.scadere_max), "cea_mai_proasta_ora_usd": rot(c.ora_rea), "pct_castigatoare": rot(100 * c.castigatoare / c.inchideri, 1) if c.inchideri else None},
        "conduce": P.conduce,
        "indrazneala": {"acum": P.comenzi["indrazneala"], "usd_pe_ordin": m["usd_pe_ordin"], "usd_pe_parte": m["usd_pe_parte"], "usd_pe_piata": m["usd_pe_piata"], "pierdere_zi_10_10_usd": pierdere,
                        "levier_max": LEVIER_CONT[P.comenzi["indrazneala"]], "trepte": treptele(P),
                        "text": f"Într-o zi ca 10 octombrie 2025 plasa mare ar pierde circa {mii(pierdere)} USD din 10.000, iar la minimul zilei {mii(m['la_minimul_zilei'])}."
                                + (" Treapta 5 folosește marja generală a bursei; în Europa nu se poate așa." if P.comenzi["indrazneala"] >= 5 else "")},
        "invatare": P.inv.ecran(),
        "curba": P.curba + [[t // 1000, rot(c.valoare)]], "zile": zile + [{"zi": P.zi, "net_usd": rot(netazi), "net_pct": rot(100 * netazi / v0, 3) if v0 else None, "tranzactii": c.nr_tranz - c.zi0["tranzactii"]}],
        "piete": L[:80], "ultimele": [_tranzactie(u) for u in reversed(k.ultimele)], "pozitii": poz[:80], "jucatori": juc, "vieti": vieti,
        "umbre": [_umbra(u, t) for u in P.umbre] + ([{"id": "prudent", "nume": P.prudent.nume, "net_usd": rot(P.prudent.cont.valoare - P.prudent.cont.intrat), "umpleri": P.prudent.cont.nr, "usd_zi": None}] if P.prudent else []),
        "calibrare": calibrare, "putere": puterea(zile),
        "date": {"kraken": "legat" if f.k_sus else "deconectat", "binance": "legat" if f.b_sus else "deconectat", "piete_urmarite": len(P.piete), "piete_bune": bune, "pe_reper_binance": sum(p.cu_binance for p in P.piete.values()),
                 "intarziere_ms": round(f.lag_k), "intarziere_p95_ms": round(lag[int(.95 * len(lag))]) if lag else None, "latenta_ordin_ms": P.lat.ms, "procesor_pct": rot(P.cpu_pct, 1), "resincronizari": f.n["resincronizari"],
                 "tipuri_necunoscute": {a: n for a, n in f.tipuri.items() if a not in f.TIPURI_STIUTE}, "erori": list(P.erori)[-3:], "erori_total": P.n_erori,
                 "mesaje": {"limita_unitati_10s": 500, "max_asteptare_10s": k.poarta.maxim, "max_imediat_10s": k.poarta_imediat.maxim, "asteptari": k.poarta.asteptari + k.poarta_imediat.asteptari}},
        "proces": {"pid": os.getpid()}}
