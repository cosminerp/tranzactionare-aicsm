"""Ce citește ecranul: `date/curajos/stare.json` (formatul e în contract). Timpul în secunde epoch, sumele în USD. Un lucru necunoscut e null, niciodată 0."""
from __future__ import annotations

import math
import os

from . import convingere as cv
from .casa import CAPITAL_USD as BAZA, GARANTIE_MAX, LINISTE_PCT, PAUZA_MAX_MS
from .conducere import marimea, varianta
from .ordine import JOS, SUS
from .plasa_mare import cate, mii


def rot(x, n=2):
    return None if x is None or not math.isfinite(x) else round(x, n)


def calibrarea(reg, casa) -> list:
    """„Când am zis 60%, au ieșit pe plus 58% din 214”: siguranța arătată față de ce s-a întâmplat, pe trepte de 5 puncte. Tranzacțiile cu cap și coadă și direcția
    (care se verifică singură, după 7 zile) vin din `Calibrare`; plasa mare, din pozițiile încheiate scrise în registru: un rezultat pe poziție, nu pe bucată închisă."""
    G: dict = {}
    for x in casa.calibrare.tabel():
        G[x["de_la"]] = [x["n"], x["n"] * x["zis_pct"], x["n"] * x["iesit_pct"]]
    for s, net in reg.c.execute("SELECT siguranta_pct, net FROM pozitii_inchise WHERE cont=? AND jucator='plasa' AND siguranta_pct IS NOT NULL", (casa.id,)):
        g = G.setdefault(min(int(s // 5) * 5, 95), [0, 0.0, 0.0])
        g[0] += 1
        g[1] += s
        g[2] += 100 * (net > 0)
    return [{"de_la": k, "pana_la": k + 5, "zis_pct": round(s / n, 1), "iesit_pct": round(w / n, 1), "n": n} for k, (n, s, w) in sorted(G.items()) if n]


def _cate_mari(P) -> int:
    """Câte poziții mari ține direcția; 0 = toate semnalele"""
    return getattr(P.casa.jucatori.get("directia"), "cate", 0)


def o_zi_rea(P, n: int) -> tuple:
    """(pierderea obișnuită, pierderea la ghinion) în USD într-o zi ca 10.10.2025, la treapta n: plasa cu tot plafonul umplut și, dacă joacă, direcția. Contul se împarte între ele ca în
    `Casa.imparte`, o dată cu pierderea obișnuită a direcției și o dată cu cea rea."""
    v, m = max(P.casa.cont.valoare, 0.0), P.marimi_plasa[n]
    T, o = cv.treapta_directiei(n, _cate_mari(P)) if "directia" in P.casa.jucatori else None, []
    for i, pl in enumerate((m["pierdere_zi_10_10"], m["la_minimul_zilei"])):
        C = [{"jucator": "plasa", "brut_usd": m["usd_pe_parte"], "castig_zi_usd": 0.5 * m["usd_zi_istoric"], "pierdere_soc_usd": abs(m["la_minimul_zilei"])}]
        soc = T["zi_10_10"][i] / 100 * v if T else 0.0
        if T:
            C.append({"jucator": "directia", "brut_usd": T["levier"] * v, "castig_zi_usd": 0.66 / math.sqrt(cv.AN) * cv.TREPTE[n]["oscilatie"] / 100 * v, "pierdere_soc_usd": soc})
        p = {j: x["parte"] for j, x in (P.casa.casier.partile if getattr(P.casa, "casier", None) else cv.imparte)(v, C, n).items()}
        o.append(min(p["plasa"] * abs(pl) + p.get("directia", 0.0) * soc, v))
    return tuple(o)


def aduce(pct) -> str:
    """Creșterea pe zi din studiul de mărime (are în ea și o zi ca 10.10.2025 la fiecare 250 de zile): „aduce circa 0,11% pe zi”, „pierde circa 0,05% pe zi”, „iese cam pe zero”."""
    return "iese cam pe zero" if abs(pct) < 0.01 else f"{'aduce' if pct > 0 else 'pierde'} circa {abs(pct):.2f}% pe zi".replace(".", ",")


def treptele(P) -> list:
    """Cele cinci trepte de îndrăzneală, în bani. `usd_la_60`: cât pune în joc la o tranzacție de care e 60% sigur, cu șanse egale de câștig și de pierdere (20% din cont la treapta 3).
    Se socotesc din nou numai când valoarea contului s-a schimbat cu peste 20 USD."""
    v, o, x = max(P.casa.cont.valoare, 0.0), [], P.conducerea.supra(P.conducerea.cine)
    cheie = (round(v / 20), P.casa.cont.capital, "directia" in P.casa.jucatori, _cate_mari(P), P.zi, getattr(getattr(P.casa, "casier", None), "conduce", None), varianta(x))      # părerile casierului, dacă el conduce, se schimbă o dată pe zi
    if getattr(P, "_trepte", (None,))[0] == cheie:
        return P._trepte[1]
    parte = 10000 / P.casa.cont.capital                      # studiul plasei e la 10.000 USD, iar ordinele ei nu cresc odată cu contul
    for n in range(1, 6):
        m, (a, b) = marimea(P.marimi_plasa[n], x), o_zi_rea(P, n)
        ordine = f"ordinele plasei sunt de {mii(m['usd_pe_ordin'])} USD"
        ce = {1: f"Un sfert din suma potrivită; {ordine}, ca în proba prudentă.", 2: f"Jumătate din suma potrivită; {ordine}.",
              3: f"Suma potrivită întreagă; {ordine}.",
              4: f"O dată și jumătate suma potrivită; {ordine}, ca la treapta 3: mai mari ar goli contul într-o zi foarte rea.",
              5: f"Dublul sumei potrivite: pe termen lung contul nu mai crește, oricât de bun e semnalul; {ordine}."}[n]
        ce += f" Dacă viul iese ca în simulator, plasa {aduce(parte * m['crestere_pct_zi'])}; dacă iese pe jumătate, cât s-a văzut până acum pe registrul adevărat, {aduce(parte * m['crestere_pct_zi_daca_viul_prinde_jumatate'])}."
        if "directia" in P.casa.jucatori:
            T = cv.treapta_directiei(n, _cate_mari(P))
            ce += (f" Partea de direcție{', cu puține poziții mari,' if _cate_mari(P) else ''} mișcă contul cu circa {mii(round(T['oscilatie'] / 100 * v, -1))} USD într-o zi obișnuită și, singură, are "
                   + (f"{T['jumatate']}% șanse" if T["jumatate"] else "șanse aproape zero") + " să-l înjumătățească într-un an.")
        o.append({"nivel": n, "usd_pe_ordin": m["usd_pe_ordin"], "usd_pe_parte": m["usd_pe_parte"], "levier_max": cv.PLAFON_BRUT[n], "usd_la_60": round(0.2 * cv.KELLY[n] * v, -1), "zi_rea_usd": round(-a, -1), "zi_rea_ghinion_usd": round(-b, -1),
                  "text": f"{ce} O zi ca 10 octombrie 2025 ar costa circa {mii(round(a, -1))} USD, la ghinion {mii(round(b, -1))}{', socotit fără suprascriere' if x['k'] > 1 else ''}."})
    P._trepte = (cheie, o)
    return o


def _de_la_inceput(c) -> list:
    """Drumul contului din prima zi, peste toate viețile: suma de pornire plus tot ce a câștigat sau a pierdut. O viață nouă pune bani noi, dar nu șterge ce a fost. Cel mult 400 de puncte."""
    a, b = c.execute("SELECT MIN(t), MAX(t) FROM minute WHERE cont='curajos'").fetchone()
    if a is None:
        return []
    pas = max(60, -(-(b - a) // 24000) * 60)
    pas = pas if pas <= 3600 else -(-pas // 3600) * 3600     # după 60 de zile rămân numai orele întregi
    return [[t, round(BAZA + n, 2)] for t, n in c.execute("SELECT t, valoare - intrat FROM minute WHERE cont='curajos' AND (t % ? = 0 OR t = ?) ORDER BY t", (pas, a))]


def _istorie(P):
    """Zilele încheiate, viețile și verificarea siguranței se citesc din registru numai când se schimbă."""
    cheie = (P.zi_cont, P.casa.cont.viata, P.ceas.ms() // 3600000, P.reg.istorie)      # zilele și viețile ajung în registru după câteva secunde
    if getattr(P, "_istorie", (None,))[0] != cheie:
        c = P.reg.c
        zile = [{"zi": z, "net_usd": rot(n), "net_pct": rot(p, 3), "tranzactii": k} for z, n, p, k in c.execute("SELECT zi, net, net_pct, tranzactii FROM zile WHERE cont='curajos' AND jucator='*' ORDER BY zi DESC LIMIT 60")][::-1]
        vieti = [{"nr": n, "de_la": a // 1000, "pana_la": b // 1000, "maxim": m, "final": f, "motiv": mo, "lectie": l}
                 for n, a, b, m, f, mo, l in c.execute("SELECT nr, de_la, pana_la, maxim, final, motiv, lectie FROM vieti WHERE cont='curajos' ORDER BY nr DESC LIMIT 20")]
        P._istorie = (cheie, zile, vieti, calibrarea(P.reg, P.casa), {j: n for j, n in c.execute("SELECT jucator, SUM(tranzactii) FROM zile WHERE cont='curajos' GROUP BY jucator")}, _de_la_inceput(c))
    return P._istorie[1:]


def _tranzactie(u) -> dict:
    return {"t": u["t"] // 1000, "piata": u["piata"], "sens": "LONG" if (u["sens"] > 0) == (u["ce"] == "deschide") else "SHORT", "ce": u["ce"], "pret": float(f"{u['pret']:.7g}"), "usd": rot(u["usd"]), "net": rot(u["net"]), "jucator": u["jucator"],
            "siguranta_pct": u["siguranta_pct"], "levier": u["levier"], "risc_pct": u["risc_pct"], "orizont_s": u["orizont_s"], "de_ce": u["de_ce"]}


def _umbra(u, t) -> dict:
    zile = (t - u.pornit_la) / 86400000 if u.pornit_la else 0.0
    net = u.net_acum()
    return {"id": u.nume, "nume": u.titlu, "net_usd": rot(net), "umpleri": u.nr, "usd_zi": rot(net / zile) if zile >= 1 else None, "zile": rot(zile, 1)}


def _pauza(k, t) -> dict | None:
    """După o golire: de când se așteaptă, regula și cât se mișcă piața acum."""
    if k.pauza is None:
        return None
    a, x = k.pauza["de_la"], k.miscarea_orei()
    ore = math.ceil(max(a + PAUZA_MAX_MS - t, 0) / 3600000)
    prag = f"{LINISTE_PCT:g}".replace(".", ",")
    acum = f" (acum {100 * x:.1f}%)".replace(".", ",") if x is not None else ""
    return {"de_la": a // 1000, "cel_tarziu": (a + PAUZA_MAX_MS) // 1000, "prag_pct": LINISTE_PCT, "miscare_pct": rot(100 * x) if x is not None else None,
            "text": f"Viața {k.cont.viata - 1} s-a încheiat cu {mii(k.pauza['final'])} USD. Pornesc din nou când Bitcoin se mișcă sub {prag}% pe oră{acum}; cel târziu peste {cate(ore, 'o oră', 'ore')}."}


def _starea(P, bune, t) -> tuple:
    k = P.casa
    if not P.comenzi["pornit"]:
        return "oprit", "Oprit din comenzi: nu mai deschide nimic, pozițiile se închid după regulile lor."
    if k.pauza is not None:
        return "pauza", _pauza(k, t)["text"]
    if not bune:
        motive = [p.motiv for p in P.piete.values()]
        m = max(set(motive), key=motive.count) if motive else "nicio piață"
        gata = " Kraken tace de peste un minut, deci bursa ne-a anulat singură ordinele; le punem la loc imediat ce răspunde." if P.flux.gol and P.flux.tace_de_mult(t) else ""
        return ("incalzire" if m == "încălzire" else "asteapta_date"), f"Așteaptă date: {m}.{gata}"
    n = sum(1 for x in k.cont.poz.values() if x.cant)
    o = [j.nume for i, j in k.jucatori.items() if i not in k.opriti]
    return "merge", f"Merge pe {bune} din {cate(len(P.piete), 'o piață', 'piețe')}: {cate(n, 'o poziție', 'poziții')}, {cate(len(k.bursa.stau()), 'un ordin care așteaptă', 'ordine care așteaptă')}. Joacă {', '.join(o)}; plasa mare {'nu mai deschide nimic' if P.conduce.get('nimeni') else 'e condusă de ' + P.conduce['nume']}{', pe jumătate din piețe, și de Bătrânul' if P.conduce.get('pe') == 'jumatate' else ''}."


def _brat(P, b, t) -> list:
    """Rândul unui braț de urmărit. O greșeală a lui se notează, dar nu are voie să înghețe pagina contului."""
    try:
        return [b.ecran(t)] if b is not None and (not hasattr(b, "se_vede") or b.se_vede()) else []
    except Exception as e:  # noqa: BLE001
        P.eroare(f"ecranul brațului {b.nume}", e)
        return []


def ecranul(P, t) -> dict:
    k, c, minut = P.casa, P.casa.cont, t // 60000
    zile, vieti, calibrare, tranz_vechi, toata = _istorie(P)
    e, o = c.expunere(), k.bursa.suma_ordine()
    net_tot = c.valoare - c.intrat                           # peste toate viețile
    v24, i24, n24, r24 = c.acum_24h(minut)
    net24, netazi, v0 = net_tot - (v24 - i24), net_tot - (c.zi0["valoare"] - c.zi0["intrat"]), c.zi0["valoare"]
    com = sum(x.comision for x in c.poz.values())
    fin = sum(x.finantare for x in c.poz.values())
    bune = sum(p.date_bune for p in P.piete.values())
    st, text = _starea(P, bune, t)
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
        acum = getattr(k.jucatori.get(j), "risc_acum", None)
        risc = (acum(pf, usd) if acum else None) or risc
        poz.append({"piata": pf, "sens": "LONG" if usd > 0 else "SHORT", "usd": rot(abs(usd)), "levier": i.get("levier"), "siguranta_pct": i.get("siguranta_pct"), "risc_pct": rot(risc, 3), "jucator": j,
                    "deschisa_la": int(x.t // 1000), "net": rot(x.cant * (m - x.mediu) - x.com + x.fin), "stop_pb": i.get("stop_pb"), "lichidare_pb": rot(lich, 0) if lich is not None and lich < 10000 else None,
                    "orizont_s": i.get("orizont_s"), "de_ce": i.get("de_ce") or ""})
    poz.sort(key=lambda v: -v["usd"])
    pl = k.jucatori["plasa"]
    kj, ks = pl.motor.k_parte[JOS], pl.motor.k_parte[SUS]
    ord_pf: dict = {}
    for x in k.bursa.stau():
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
        ec.setdefault("loc_usd", rot(k.loc.get(i), 0))
        juc.append({"id": i, "nume": j.nume, "text": k.opriti.get(i) or ec.get("text") or "", "pornit": i not in k.opriti and P.comenzi["pornit"], "net_total": rot(nt), "net_azi": rot(nt - n0), "tranzactii_azi": nz,
                    "tranzactii_total": (tranz_vechi.get(i) or 0) + nz, "putere": ec.get("putere"), **{q: v for q, v in ec.items() if q not in ("text", "putere")}})
    reteta, spune, paza = P.ferit("ecranul rețetei", P.conducerea.ecran, t), P.ferit("ecranul rețetei", P.conducerea.propozitii, t), P.fara_long.ecran()
    for x in juc:
        if x["id"] == "plasa":
            x["text"] = " ".join(z for z in (x["text"], spune, *(q["de_ce"] for q in paza)) if z)
    casieria = k.casier.ecran(juc) if k.casier is not None else None      # propoziția lui la fiecare jucător și martorul
    m = P.casa.jucatori["plasa"].marime
    trepte = treptele(P)
    rea = trepte[P.comenzi["indrazneala"] - 1]
    f = P.flux
    lag, lag_b = sorted(f.lag_istoric), sorted(f.lag_b_istoric)
    return {
        "versiune": 1, "scris_la": t // 1000, "simulare": True, "stare": st, "text": text, "pornit_la": (P.pornit_la or t) // 1000, "tinta_pct_zi": 0.5,
        "viata": {"nr": c.viata, "pornita_la": c.pornita_la // 1000 or (P.pornit_la or t) // 1000, "capital_start": c.capital, "pus_total": rot(c.intrat), "pauza": _pauza(k, t)},
        "cont": {"zi": P.zi_cont, "valoare": rot(c.valoare), "net_total": rot(c.valoare - c.capital), "net_total_pct": rot(100 * (c.valoare / c.capital - 1), 3), "net_toate_vietile": rot(net_tot),
                 "net_24h": rot(net24), "net_24h_pct": rot(100 * net24 / (v24 + c.intrat - i24), 3) if v24 + c.intrat - i24 > 0 else None, "net_azi": rot(netazi), "net_azi_pct": rot(100 * netazi / v0, 3) if v0 else None,
                 "tranzactii_azi": c.nr_tranz - c.zi0["tranzactii"], "tranzactii_total": c.nr_tranz, "tranzactii_24h": c.nr_tranz - n24, "rulaj_24h": rot(c.rulaj_tot - r24, 0),
                 "comisioane_total": rot(com), "finantare_total": rot(fin), "pozitii": e["pozitii"], "pozitii_usd": rot(e["brut"]), "pozitii_net_usd": rot(e["net"]),
                 "ordine_deschise": o["n"], "ordine_cumparare_usd": rot(o["cumparare_usd"], 0), "ordine_vanzare_usd": rot(o["vanzare_usd"], 0),
                 "levier": rot(e["la_bursa"] / c.valoare, 2) if c.valoare > 0 else None, "marja_pct": rot(100 * c.im_total / c.valoare, 1) if c.valoare > 0 else None, "marja_rea_pct": rot(100 * c.garantia_rea() / c.valoare, 1) if c.valoare > 0 else None, "marja_limita_pct": 100 * GARANTIE_MAX,
                 "scadere_max_pct": rot(100 * c.scadere_max), "cea_mai_proasta_ora_usd": rot(c.ora_rea), "pct_castigatoare": rot(100 * c.castigatoare / c.inchideri, 1) if c.inchideri else None},
        "conduce": P.conduce, "casier": casieria, "reteta": reteta, "fara_long": paza,
        "indrazneala": {"acum": P.comenzi["indrazneala"], "usd_pe_ordin": m["usd_pe_ordin"], "usd_pe_parte": m["usd_pe_parte"], "usd_pe_piata": m["usd_pe_piata"], "levier_max": cv.PLAFON_BRUT[P.comenzi["indrazneala"]], "zi_rea_usd": rea["zi_rea_usd"], "zi_rea_ghinion_usd": rea["zi_rea_ghinion_usd"],
                        "trepte": trepte, "text": f"Într-o zi ca 10 octombrie 2025 ar pierde circa {mii(rea['zi_rea_usd'])} USD din {mii(c.valoare)}, iar la ghinion {mii(rea['zi_rea_ghinion_usd'])}."
                                + (" Treapta 5 folosește marja generală a bursei; în Europa nu se poate așa." if P.comenzi["indrazneala"] >= 5 else "")},
        "invatare": P.inv.ecran(),
        "curba": P.curba + [[t // 1000, rot(c.valoare)]], "curba_toata": toata + [[s, rot(v - c.intrat + BAZA)] for s, v in P.curba if s > max(toata[-1][0] if toata else 0, c.pornita_la // 1000)] + [[t // 1000, rot(c.valoare - c.intrat + BAZA)]], "zile": zile + [{"zi": P.zi_cont, "net_usd": rot(netazi), "net_pct": rot(100 * netazi / v0, 3) if v0 else None, "tranzactii": c.nr_tranz - c.zi0["tranzactii"]}],
        "piete": L[:80], "ultimele": [_tranzactie(u) for u in reversed(k.ultimele)], "intregi": k.intregi.ecran(t), "pozitii": poz[:80], "jucatori": juc, "vieti": vieti,
        "umbre": [_umbra(u, t) for u in P.umbre] + ([{"id": "prudent", "nume": P.prudent.nume, "net_usd": rot(P.prudent.cont.valoare - P.prudent.cont.intrat), "umpleri": P.prudent.cont.nr, "usd_zi": None}] if P.prudent else []) + _brat(P, P.gemenii, t) + _brat(P, P.noi, t) + _brat(P, P.deblocari, t),
        "calibrare": calibrare, "putere": cv.putere_masurata([z["net_pct"] / 100 for z in zile if z["net_pct"] is not None]),
        "date": {"kraken": "legat" if f.k_sus else "deconectat", "binance": "legat" if f.b_sus else "deconectat", "piete_urmarite": len(P.piete), "oaspeti": P.lista_vie.ecran(), "piete_bune": bune, "pe_reper_binance": sum(p.cu_binance for p in P.piete.values()),
                 "intarziere_ms": round(f.lag_k), "intarziere_p95_ms": round(lag[int(.95 * len(lag))]) if lag else None, "intarziere_binance_ms": round(f.lag_b), "intarziere_binance_p95_ms": round(lag_b[int(.95 * len(lag_b))]) if lag_b else None, "binance_in_urma": P.urme,
                 "latenta_ordin_ms": P.lat.ms, "procesor_pct": rot(P.cpu_pct, 1), "resincronizari": f.n["resincronizari"], "pauze": {**P.goluri, "usd": rot(P.goluri["usd"]), "peste_un_minut": P.intreruperi["n"], "ordine_anulate": P.intreruperi["ordine"]},
                 "fara_ordine": P.lipsuri.ecran(), "bucla": dict(P.lipsuri.bucla), "disc": {**P.disc, "ms": P.reg.fir.ms if P.reg.fir else None, "max_ms": P.reg.fir.ms_max if P.reg.fir else None},
                 "tipuri_necunoscute": {a: n for a, n in f.tipuri.items() if a not in f.TIPURI_STIUTE}, "erori": list(P.erori)[-3:], "erori_total": P.n_erori,
                 "mesaje": {"limita_unitati_10s": 500, "max_asteptare_10s": k.poarta.maxim, "max_imediat_10s": k.poarta_imediat.maxim, "asteptari": k.poarta.asteptari + k.poarta_imediat.asteptari}},
        "proces": {"pid": os.getpid()}}
