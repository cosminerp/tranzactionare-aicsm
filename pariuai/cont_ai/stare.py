"""date/cont_ai/stare.json pentru pagina „Contul AI”: exact câmpurile din contract_cont_ai.md (plus câteva în plus, scrise în README). Ce nu se știe e null, niciodată 0 fals."""
import json
import time
from pathlib import Path

from . import siguranta
from .fise import FISE
from .plan import mijloc
from .regula import ORA, P, ZI, e_ora_de_lucru, frana, numar
from .burse import marje, plasa
from .cont import ALATURATE
from .instrumente import BURSE, baza, bursa, eticheta, fisa

NUME = {"BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "XRP": "XRP", "DOGE": "Dogecoin", "ADA": "Cardano", "LINK": "Chainlink", "AVAX": "Avalanche", "LTC": "Litecoin", "BCH": "Bitcoin Cash", "DOT": "Polkadot", "TRX": "TRON", "SUI": "Sui", "XMR": "Monero", "HBAR": "Hedera", "UNI": "Uniswap", "AAVE": "Aave", "NEAR": "NEAR", "PEPE": "Pepe", "SHIB": "Shiba Inu", "BNB": "BNB", "XLM": "Stellar", "ZEC": "Zcash", "HYPE": "Hyperliquid", "TAO": "Bittensor", "ATOM": "Cosmos", "FIL": "Filecoin", "ETC": "Ethereum Classic", "ALGO": "Algorand", "ICP": "Internet Computer"}


def _r(x, n=2): return None if x is None else round(float(x), n)


def _curba(c, acum):
    """cel mult câteva sute de puncte: toate din ultimele 7 zile, apoi câte unul pe zi"""
    o, zi = [], None
    for p in c.curba:
        if p[0] >= (acum - 7 * ZI) * 1000 or p[0] // 1000 // ZI != zi:
            o.append(p); zi = p[0] // 1000 // ZI
    return o


def _sens(c, s, t) -> int:
    """Sensul arătat al unei piețe: al poziției din cont, dacă există; altfel încotro trag sursele din cont, iar fără ele exercițiile"""
    z = c.poz.get(s); return 1 if (z["u"] if z else t[0] or t[1]) > 0 else -1


def _motiv_piata(trag, sens):
    """Motivul sursei din cont care trage cel mai mult în sensul arătat; un exercițiu vorbește numai despre o piață pe care nu o ține nicio sursă din cont. trag = [(în cont, în total, motiv)]"""
    cont = [x for x in trag if x[0]]; L = [(p * sens, m) for p, _, m in cont if p * sens > 0] if cont else [(q * sens, m) for _, q, m in trag if q * sens > 0]
    return max(L, key=lambda x: x[0])[1] if L else None


def _regim(r, ms) -> dict:
    """Starea pieței; fără o dată de început posibilă, null, niciodată una inventată"""
    r = r or {}; d = r.get("de_la"); return {"acum": r.get("acum"), "de_la": d if isinstance(d, (int, float)) and 1.4e12 < d <= ms else None}


def _motiv(c, F, s, u) -> str:
    """Motivele surselor din cont care trag în sensul poziției, în ordinea părții lor"""
    L = sorted(((abs(a.get(s, 0.0)), k) for k, a in c.aloc.items() if a.get(s, 0.0) * u > 0), reverse=True); t = [f"{F[k]['nume']}: {c.motive.get(k, {}).get(s) or 'în ținta ei de azi.'}" for _, k in L if k in F]
    return " ".join(t) or "Se închide."


FAPTE = {("deschide", 1): "Deschide LONG", ("deschide", -1): "Deschide SHORT", ("mărește", 1): "Mărește LONG", ("mărește", -1): "Mărește SHORT", ("micșorează", 1): "Micșorează LONG", ("micșorează", -1): "Micșorează SHORT", ("închide", 1): "Închide LONG", ("închide", -1): "Închide SHORT", ("întoarce", 1): "Trece pe LONG", ("întoarce", -1): "Trece pe SHORT"}
IMPLICIT = {"deschide": "Intră în ținta sursei.", "mărește": "Se adaugă o parte nouă.", "micșorează": "Mărimea se ajustează.", "închide": "Sursa nu o mai ține.", "întoarce": "Semnalul s-a întors."}


def _jurnal(c, F, n=120) -> list:
    """Ultimele 120 de tranzacții ale contului și ultimele 120 ale exercițiilor, cele mai noi întâi, fiecare cu motivul ei în cuvinte"""
    R = [r for r in c.jurnal if r["sursa"] is None][-n:] + [r for r in c.jurnal if r["sursa"] is not None][-n:]
    return [{"la": r["la"], "unde": "cont" if r["sursa"] is None else "exercitiu", "sursa": r["sursa"], "sursa_nume": F[r["sursa"]]["nume"] if r["sursa"] in F else None, "piata": eticheta(r["sim"]), "nume": NUME.get(eticheta(r["sim"]), eticheta(r["sim"])), "ce": FAPTE[r["fel"], r["sens"]], "sens": "LONG" if r["sens"] > 0 else "SHORT",
             "valoare_usd": _r(r["valoare"]), "pret": r["pret"], "cost_usd": _r(r["cost"], 3), "castig_usd": _r(r["castig"]), "motiv": f"Mărimea scade după risc. {r['motiv']}" if r["motiv"] and r["sursa"] and r["fel"] == "micșorează" else r["motiv"] or IMPLICIT[r["fel"]]} for r in sorted(R, key=lambda r: (-r["la"], r["sursa"] is not None))]


def _exercitiu(c, k, pr, ms) -> dict:
    """Cartea-umbră a unei surse, ca să se vadă lucrând: curba ei, ce ține acum și ce a închis"""
    b = c.umbra.get(k)
    if not b or not b["zile"]:
        return {"curba": [], "pozitii": [], "inchise": [], "miscari": 0}
    v = lambda s, z: z["castig"] + z["fin"] - z["com"] + z["u"] * (pr.get(s, c.pret.get(s, z["mediu"])) - z["mediu"]); C, zi = [], None
    for p in b["curba"]:
        if p[0] >= ms - 7 * ZI * 1000 or p[0] // 1000 // ZI != zi:
            C.append([p[0], round(P["baza"] + p[1], 2)]); zi = p[0] // 1000 // ZI
    return {"curba": C + [[ms, round(P["baza"] + c.valoare_umbra(k, pr), 2)]], "miscari": b["miscari"], "cost_usd": _r(b["cost"]), "finantare_usd": _r(b["fin"]), "dividende_usd": _r(b["div"]), **_perechi(c, k, b, pr),
            "pozitii": [{"piata": eticheta(s), "simbol": s, "bursa": BURSE[bursa(s)], "fel": fisa(s)["fel"], "sens": "LONG" if z["u"] > 0 else "SHORT", "valoare_usd": _r(abs(z["u"]) * pr.get(s, c.pret.get(s, z["mediu"]))), "castig_usd": _r(v(s, z)), "de_la": z["de_la"], "motiv": c.motive.get(k, {}).get(s)} for s, z in sorted(b["poz"].items(), key=lambda q: -abs(q[1]["u"] * q[1]["mediu"]))[:60]],
            "inchise": [{"piata": eticheta(x["sim"]), "sens": "LONG" if x["sens"] > 0 else "SHORT", "castig_usd": _r(x["castig"]), "deschis": x["de_la"], "inchis": x["la"], "motiv": x["motiv"] or IMPLICIT["închide"]} for x in reversed(b["inchise"][-30:])]}


def _perechi(c, k, b, pr) -> dict:
    """La un exercițiu cu perechi: fiecare pereche cu amândouă laturile, câți bani folosește și cât a câștigat pe an pe banii folosiți (după patru săptămâni)"""
    if k not in ALATURATE:
        return {}
    v = lambda s: b["poz"][s]["castig"] + b["poz"][s]["fin"] - b["poz"][s]["com"] + b["poz"][s]["u"] * (pr.get(s, c.pret.get(s, b["poz"][s]["mediu"])) - b["poz"][s]["mediu"]); L, zile = [], len(b["zile"]); neutru = k == "pereche_neutra"; marja = P["pereche_neutra"]["marja"] if neutru else -.2      # la două burse banii folosiți sunt marja de 40% a fiecărei laturi
    for p, (x, y) in sorted(b["perechi"].items()):
        if x in b["poz"] and y in b["poz"]:
            i = b["memorie"].get("info", {}).get(p, {}); L.append({"piata": eticheta(y) if neutru else baza(x), "sens": "LONG acțiunea, SHORT perpetuul" if neutru else "LONG Kraken, SHORT OKX" if b["poz"][x]["u"] > 0 else "SHORT Kraken, LONG OKX", "diferenta_an_pct": _r(100 * abs(i["diferenta_14z_an"]), 1) if i.get("diferenta_14z_an") is not None else None, "valoare_usd": _r(abs(b["poz"][x]["u"]) * pr.get(x, c.pret.get(x, b["poz"][x]["mediu"]))), "castig_usd": _r(v(x) + v(y)), "finantare_usd": _r(b["poz"][x]["fin"] + b["poz"][y]["fin"]), "de_la": b["poz"][x]["de_la"],
                                                                   "finantare_an_pct": _r(100 * i["fin_30z_an"], 1) if i.get("fin_30z_an") is not None else None, "finantare_14z_an_pct": _r(100 * i["fin_14z_an"], 1) if i.get("fin_14z_an") is not None else None, "motiv": c.motive.get(k, {}).get(x)})
    folosit = [e / 2 * (1 + marja) for _, e in b["exp"]]; m = sum(folosit) / len(folosit) if folosit else 0.0
    return {"perechi": L, "capital_folosit_pct": _r(100 * sum(q["valoare_usd"] for q in L) * (1 + marja) / P["baza"], 1), "net_an_capital_pct": _r(100 * (b["zile"][-1][1] - b["zile"][0][1]) / P["baza"] / m * 365 / (b["zile"][-1][0] - b["zile"][0][0]), 1) if zile >= 28 and m > .01 else None, "oprit": bool(b["memorie"].get("oprit")), "iesit": b["memorie"].get("iesit"),
            "burse": [] if neutru else [{"id": q, "nume": BURSE[q], "bani_usd": _r(m), "deschis_usd": _r(d), "marja_pct": _r(100 * x, 1) if x is not None else None} for q, (m, d, x) in marje(c.pe_burse(k, pr)).items()]}


def _plasa(c, dosar, la) -> dict:
    """Exercițiul „Plasa adâncă”, așa cum îl scrie procesul ei; curba e câte o valoare pe zi, notată de cont"""
    x = plasa(Path(dosar).parent, la)
    if x is None:
        return {}
    return {**x, "castig_usd": x["net_total"], "exercitiu": {"curba": [[t, round(x["capital"] + v, 2)] for t, v in c.extern.get("formator", [])] + [[int(x["scris_la"] * 1000), round(x["capital"] + x["net_total"], 2)]], "pozitii": [], "inchise": [], "miscari": 0, "azi_usd": _r(x["net_azi"]), "vechi": x["vechi"]}}


def _burse(c, pr) -> list:
    """Banii contului pe burse, cu marja fiecăreia: cât are acolo față de cât ține deschis"""
    return [{"id": k, "nume": BURSE[k], "bani_usd": _r(v), "deschis_usd": _r(d), "marja_pct": _r(100 * v / d, 1) if d else None} for k, (_, d, v) in c.pe_burse(None, pr).items()]


def _inghetate(dosar) -> list:
    """Acțiunile al căror preț a sărit și încă nu se știe de ce"""
    from . import FISIER_INGHETATE
    try:
        I = json.loads((Path(dosar) / FISIER_INGHETATE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"piata": eticheta(s), "simbol": s, "de_la": int(x["de_la"] * 1000), "pret_sigur": x["pret"], "motiv": "Prețul a sărit brusc, cum se întâmplă la o împărțire de acțiuni. Stă la ultimul preț sigur până confirmă lista publică."} for s, x in sorted(I.items())]


def _extern(dosar, k) -> dict:
    """Motorul separat al unei surse (formatorul de piață) își scrie singur starea aici."""
    f = Path(dosar) / f"extern_{k}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    except (OSError, ValueError):
        return {}


LUNI = ("ianuarie", "februarie", "martie", "aprilie", "mai", "iunie", "iulie", "august", "septembrie", "octombrie", "noiembrie", "decembrie")
def _luna(x): return f"{LUNI[int(x[5:7]) - 1]} {x[:4]}"


def _invatare(dosar, la) -> dict:
    """Ce știe modelul 2 acum și ce a învățat în fiecare lună, din jurnalul lui"""
    f = Path(dosar) / "model2" / "jurnal.json"
    try:
        J = json.loads(f.read_text(encoding="utf-8")) if f.exists() else []
    except (OSError, ValueError):
        J = []

    def text(x):
        if "eroare" in x:
            return f"Antrenarea pentru {_luna(x['luna'])} nu a reușit ({x['eroare'][:120]}). Se reia noaptea următoare; lucrează modelul de dinainte."
        if not x["bun"]:
            return f"Modelul pentru {_luna(x['luna'])} nu a trecut verificarea: ordonează piețele altfel decât cel de dinainte (corelație {numar(x['corelatie'], 2)}). Lucrează cel vechi."
        return f"Antrenat pentru {_luna(x['luna'])} pe {x['zile']} de zile și {x['piete']} de piețe; corelație {numar(x['corelatie'], 2)} cu modelul de dinainte."
    bune = [x for x in J if x.get("bun")]; an, luna = divmod(int(time.strftime("%Y", time.gmtime(la))) * 12 + int(time.strftime("%m", time.gmtime(la))), 12); acum = bune[-1]["luna"] if bune else LIVRAT
    return {"ultima": bune[-1]["la"] if bune else None, "mesaj": f"Modelul 2 lucrează cu ce a învățat până la începutul lunii {_luna(acum)}{'' if bune else ' (din studiu)'}. Se antrenează din nou în prima noapte din {LUNI[luna]} {an}.", "campion": f"model2 {acum}", "candidat": None,
            "jurnal": [{"la": x["la"], "text": text(x)} for x in reversed(J[-20:])]}


def construieste(c, cot, F, lim, la, executori, calculeaza, eroare, dosar) -> dict:
    ms, zi = int(la * 1000), int(la // ZI); pr = {s: mijloc(cot[s]) for s in c.piete_tinute() | {"PF_XBTUSD"} if s in cot}; v = c.valoare(pr); poz = {s: z["u"] * pr.get(s, c.pret.get(s)) for s, z in c.poz.items()}; brut, net = sum(map(abs, poz.values())), sum(poz.values())
    azi0 = [x[1] for x in c.curba if x[0] < zi * ZI * 1000]; azi0 = azi0[-1] if azi0 else c.capital; scad = max(c.scadere_max, c.scadere(v)); f = frana(c.scadere(v), lim)
    st = "oprit" if c.oprit else "pauza" if c.pauza == zi else "incalzire" if c.ultima is None else "ruleaza"
    mesaj = f"Oprit: {c.oprit['motiv']}. Repornește numai Cosmin." if c.oprit else "Pauză până mâine: s-a atins stopul zilnic." if st == "pauza" else "Strânge date; prima alegere vine la următorul calcul." if st == "incalzire" else f"Rulează cu bani virtuali, la {round(100 * f)}% din mărime după scădere." if f < 1 else "Rulează cu bani virtuali."
    if st == "ruleaza" and c.ultima and c.ultima % (ZI * 1000) > 2 * ORA * 1000:
        mesaj += " " + _decizia(c)["text"]
    if eroare and st in ("ruleaza", "incalzire"):
        mesaj += " Ultimul calcul nu a reușit; se reia singur."
    risc = {k: (c.m.get(k, 0.0) * x["reducere"] if x["stare"] == "in_cont" else 0.0) * _sd([r for _, r in c.randamente(k)][-60:] or [0.0], F.get(k, {}).get("vol_zi")) for k, x in c.surse.items()}; tr = sum(risc.values()) or None; surse = []
    for k, x in F.items():
        b = c.umbra.get(k); ext = _extern(dosar, k) if not b or not b["zile"] else {}; ex = [r for r in c.randamente(k)] if b else []; dv = dict(x["dovada"]); ani = dv.pop("ani", None); B0 = x.get("baza") or {"sharpe": dv.get("sharpe"), "ani": ani}; V = siguranta.verdicte(c.start or ms, ms, ex, B0["sharpe"], B0["ani"]); gata = [q for q in V if q["rezultat"]]
        dv["siguranta_pct"] = siguranta.probabilitate(B0["sharpe"], B0["ani"], [r for _, r in ex]); in_cont = x["stare"] == "in_cont"
        if k == "formator":                                    # „Plasa adâncă”: numai citită din fișierul procesului ei
            ext = _plasa(c, dosar, la)
        surse.append({"id": k, "nume": x["nume"], "ce_face": x["ce_face"], "castiga_cand": x["castiga_cand"], "stare": x["stare"], "pondere_pct": _r(100 * risc.get(k, 0.0) / tr, 1) if in_cont and tr else _r(ext.get("pondere_pct"), 1) if ext else 0.0,
                      "castig_usd": _r(c.castig_sursa(k, pr)) if in_cont and c.ultima else _r(c.valoare_umbra(k, pr)) if b and b["zile"] else _r(ext.get("castig_usd")), "exercitiu_usd": _r(c.valoare_umbra(k, pr)) if b and b["zile"] else _r(ext.get("castig_usd")), "zile_exercitiu": len(ex), "exercitiu": _exercitiu(c, k, pr, ms), "dovada": dv, "reguli": x.get("reguli") or None,
                      "verdict_la": next((q["data"] for q in V if not q["rezultat"]), None), "verdict": f"Scoasă din cont: {x['scoasa']}." if x.get("scoasa") else gata[-1]["rezultat"]["propunere"] if gata else None})
        if k == "formator" and ext:
            surse[-1].update(zile_exercitiu=int(ext["zile"] or 0), exercitiu=ext["exercitiu"], verdict_la=time.strftime("%Y-%m-%d", time.gmtime(ext["verdict_la"])) if ext["verdict_la"] else None, verdict=ext["verdict"], pondere_pct=0.0, mesaj=ext["text"])
        if x.get("alaturi"):                                   # verdictul lui are ziua lui, socotită de la prima mutare a exercițiului
            z0 = b["zile"][0][0] + 7 * P[k]["sapt_verdict"] if b and b["zile"] else None; surse[-1].update(verdict_la=time.strftime("%Y-%m-%d", time.gmtime(z0 * ZI)) if z0 else None, verdict=f"A ieșit singură: {b['memorie']['iesit']}." if b and b["memorie"].get("iesit") else "așteaptă judecătorul" if z0 and zi >= z0 else None, alaturi=True)
    P_ = [{"piata": eticheta(s), "nume": NUME.get(eticheta(s), eticheta(s)), "simbol": s, "bursa": BURSE[bursa(s)], "fel": fisa(s)["fel"], "sens": "LONG" if z["u"] > 0 else "SHORT", "valoare_usd": _r(abs(poz[s])), "pondere_pct": _r(100 * abs(poz[s]) / v, 1), "pret_intrare": z["mediu"], "pret": pr.get(s, c.pret.get(s)),
           "castig_usd": _r(z["castig"] + z["fin"] - z["com"] + z["u"] * (pr.get(s, c.pret.get(s)) - z["mediu"])), "castig_pct": _r(100 * (z["castig"] + z["fin"] - z["com"] + z["u"] * (pr.get(s, c.pret.get(s)) - z["mediu"])) / (abs(z["u"]) * z["mediu"])), "de_la": z["de_la"],
           "surse": _parti(c, s), "motiv": _motiv(c, F, s, z["u"])} for s, z in sorted(c.poz.items(), key=lambda q: -abs(poz[q[0]]))]
    T = {}
    for k, b in c.umbra.items():
        if F.get(k, {}).get("alaturi"):                        # exercițiile alăturate au lista lor, nu intră între piețele contului
            continue
        a = c.scala.get(k, 0.0); e = a or (c.m.get(k) or .1) * v / P["baza"]
        for s, u in b["u"].items():
            t = T.setdefault(s, [0.0, 0.0, []]); x = u * pr.get(s, c.pret.get(s, 0.0)); t[0] += a * x; t[1] += e * x; t[2].append((a * x, e * x, c.motive.get(k, {}).get(s)))
    mx = max((abs(t[0] or t[1]) for t in T.values()), default=0) or 1.0
    piete = [{"piata": eticheta(s), "nume": NUME.get(eticheta(s), eticheta(s)), "clasa": "monede", "sens": "LONG" if _sens(c, s, t) > 0 else "SHORT", "putere": _r(abs(t[0] or t[1]) / mx), "pret": pr.get(s, c.pret.get(s)), "zi_pct": _r((cot.get(s) or {}).get("zi_pct")), "in_cont": s in c.poz, "motiv": c.refuzuri.get(s) and f"Nu intră acum: {c.refuzuri[s]}." or _motiv_piata(t[2], _sens(c, s, t))}
             for s, t in sorted(T.items(), key=lambda q: (-abs(q[1][0]), -abs(q[1][1]))) if t[0] or t[1]]
    e = c.exec; n = e["tranzactii"]; vb = e["valoare"]; urm = zi * ZI + P["pornire_min"] * 60 + (ZI if zi in c.zile or la % ZI >= P["pornire_min"] * 60 + P["fereastra_s"] else 0); btc0 = next((p[2] for p in c.curba if p[2]), None); K = _curba(c, la)
    if c.ultima is None and la % ZI >= P["pornire_min"] * 60:      # prima alegere nu așteaptă noaptea
        urm = int(la) if e_ora_de_lucru(la, True) else int(la // ORA + (la % ORA >= P["minut_start"] * 60)) * ORA + P["minut_start"] * 60; urm = max(urm, urm // ZI * ZI + P["pornire_min"] * 60)
    zc = c.randamente(None)
    return {"la": ms, "stare": st, "mesaj": mesaj, "versiune": "c2",
            "cont": {"start_usd": c.capital, "start_la": c.start, "valoare_usd": _r(v), "azi_usd": _r(v - azi0), "azi_pct": _r(100 * (v / azi0 - 1)), "total_usd": _r(v - c.capital), "total_pct": _r(100 * (v / c.capital - 1)), "scadere_max_pct": _r(100 * scad), "scadere_acum_pct": _r(100 * c.scadere(v)),
                     "expunere_bruta_pct": _r(100 * brut / v, 1), "expunere_neta_pct": _r(100 * net / v, 1), "levier": _r(brut / v), "risc_tinta_pct": _r(100 * P["tinta_vol"], 1), "risc_tinta_acum_pct": _risc_acum(c, v), "risc_marime_intreaga_pct": _risc_intreg(F), "risc_text": _risc_text(_risc_acum(c, v), _risc_intreg(F)), "marime_dupa_frana_pct": _r(100 * f, 0), "siguranta_pct": siguranta.probabilitate(P_DOVADA["sharpe"], P_DOVADA["ani"], [r for _, r in zc]), "asteptat_an_pct": P_DOVADA["asteptari"]["an_pct"], "regula_oprire": siguranta.regula_cont(lim)},
            "curba": [[p[0], p[1]] for p in K] + [[ms, _r(v)]], "btc": [[p[0], _r(c.capital * p[2] / btc0)] for p in K if p[2]] + ([[ms, _r(c.capital * pr["PF_XBTUSD"] / btc0)]] if btc0 and "PF_XBTUSD" in pr else []), "pozitii": P_,
            "ordine": [{"piata": eticheta(o["sim"]), "sens": "LONG" if o["du"] > 0 else "SHORT", "valoare_usd": _r(abs(o["du"]) * o["mij"]), "fel": o["fel"], "pret": executori[i].r.pret if i in executori else None, "de_la": o["la"]} for i, o in sorted(c.ordine.items())],
            "inchise": [{"piata": eticheta(x["sim"]), "sens": "LONG" if x["sens"] > 0 else "SHORT", "castig_usd": _r(x["castig"]), "cost_usd": _r(x["cost"]), "finantare_usd": _r(x["fin"]), "deschis": x["de_la"], "inchis": x["la"], "motiv": x.get("motiv") or "Sursele nu o mai țin."} for x in reversed(c.inchise[-60:])], "jurnal": _jurnal(c, F), "surse": surse, "piete": piete, "regim": _regim(c.regim, ms),
            "executie": {"tranzactii": n, "asteptare_pct": _r(100 * e["asteptate"] / n, 1) if n else None, "cost_mediu_pb": _r(1e4 * e["cost"] / vb) if vb else None, "comisioane_usd": _r(e["comisioane"]), "spread_usd": _r(e["cost"] - e["comisioane"]), "finantare_usd": _r(e["finantare"]), "economisit_usd": _r(e["economisit"]), "ore_finantare_lipsa": _r(c.ore_lipsa, 1), "asteptare": _asteptare(c)},
            "decizia": _decizia(c), "urmatoarea": {"la": urm * 1000, "ce": "Calculează acum toate piețele." if calculeaza else "Recalculează toate piețele și mută doar ce merită."}, "invatare": _invatare(dosar, la),
            "judecator": _judecator(c, ms, zc), "burse": _burse(c, pr), "inghetate": _inghetate(dosar), "note": [{"la": x["la"], "text": x["text"]} for x in c.note if x["cheie"] != "pornire_la_jumatate" or not any(y["cheie"] == "regula_3" for y in c.note)]}


LIVRAT = json.loads((Path(__file__).with_name("surse") / "model2_parametri.json").read_text(encoding="utf-8"))["luna"][:7]
def _decizia(c) -> dict:
    """Ultima alegere: cu date până când și la cât timp după închiderea zilei"""
    if c.ultima is None:
        return {"zi_date": None, "date_pana_la": None, "la": None, "intarziere_ore": None, "text": None}
    z = c.ultima // 1000 // ZI; ore = c.ultima / 3.6e6 - z * 24; d = time.strftime("%d.%m.%Y", time.gmtime((z - 1) * ZI))
    return {"zi_date": time.strftime("%Y-%m-%d", time.gmtime((z - 1) * ZI)), "date_pana_la": z * ZI * 1000, "la": c.ultima, "intarziere_ore": _r(ore), "text": f"Ultima alegere folosește datele până la sfârșitul zilei de {d} (miezul nopții UTC) și a venit la {f'{ore * 60:.0f} de minute' if ore < 1.5 else f'{numar(ore)} ore'} după ea."}


_ISTORIC, _RISC = {}, {}


def _abatere(y) -> float:
    n = len(y); m = sum(y) / n if n else 0.0; return (sum((q - m) ** 2 for q in y) / (n - 1)) ** .5 if n > 1 else 0.0


def _risc_acum(c, v) -> float | None:
    """Riscul adevărat al mărimilor de acum, pe an: cât s-ar mișca într-un an ce ține contul azi (multiplicator × reducere × frână), măsurat ca în ponderi.py: ultimele 60 de zile ale surselor, dar cel puțin 0,7 din tot trecutul lor. None înainte de prima alegere."""
    S = {k: x for k, x in c.scala.items() if x}
    if c.ultima is None or v <= 0:
        return None
    if not _ISTORIC:
        _ISTORIC.update(json.loads(Path(__file__).with_name("istoric_surse.json").read_text(encoding="utf-8")))
    ex = {k: c.randamente(k) for k in S}; cheie = (tuple(sorted(S.items())), tuple(len(x) for x in ex.values()))
    if _RISC.get("cheie") != cheie:                            # se socotește din nou numai când se schimbă mărimile sau mai trece o zi
        zile = {}
        for k, x in S.items():
            h = _ISTORIC.get(k) or {"de_la": 0, "net": []}
            for z, r in [*enumerate(h["net"], h["de_la"]), *ex[k]]:
                zile.setdefault(z, []).append(x * r)
        s = [sum(q) for _, q in sorted(zile.items()) if len(q) == len(S)]; _RISC.update(cheie=cheie, zi=max(_abatere(s[-P["vol_zile"]:]), P["podea"] * _abatere(s)))
    return _r(100 * _RISC["zi"] * 365 ** .5 * P["baza"] / v, 1)


def _risc_text(a, i) -> str | None:
    if a is None:
        return None
    return f"Mărimile de acum înseamnă un risc de circa {numar(a)}% pe an." + (f" La mărime întreagă ar fi circa {numar(i, 0)}%; mărimea se schimbă în pași, numai joia." if a < .8 * i else "")


def _risc_intreg(F) -> float:
    """Cât risc ar căuta contul la mărime întreagă, cu sursele de acum: o familie poartă cel mult 60% din țintă, iar familiile se socotesc independente între ele. Cu o familie 9% pe an, cu două 12,7%, cu trei 15%."""
    G = {}
    for x in F.values():
        if x["stare"] == "in_cont":
            G.setdefault(x["familie"], []).append(x["parte"] * x["reducere"])
    return _r(100 * P["marire"] * P["tinta_vol"] * min(1.0, sum((P["cap_familie"] * sum(v) / len(v)) ** 2 for v in G.values()) ** .5), 1)


P_DOVADA = FISE["cont"]
NV = {4: "Prima verificare, la 4 săptămâni", 13: "A doua verificare, la 13 săptămâni", 26: "Verificarea de la 26 de săptămâni", 52: "Verdictul de la 52 de săptămâni"}


def _judecator(c, ms, zc) -> list:
    """Datele fixate la pornire: șansa ca un cont ca al nostru să fie atunci pe minus, pragul de oprire și, după ce a trecut data, ce a fost"""
    o, prag = [], {s: x for s, x in P["oprire_cont"]}
    for q in siguranta.verdicte(c.start or ms, ms, zc, P_DOVADA["sharpe"], P_DOVADA["ani"]):
        s, r = q["saptamani"], q["rezultat"]; a, w = P_DOVADA["asteptari"]["sapt"][str(s)], c.verificari.get(s); L = []
        if w:
            L.append(f"{numar(w['total_pct'], semn=True)}% de la pornire" + ("" if w["trece"] else f", sub {f'pragul de {numar(100 * prag[s], 0)}%' if prag[s] else 'zero'}: contul s-a oprit"))
        if r and (w is None or w["trece"]):
            L.append(f"Siguranță {r['siguranta_pct']:.0f}%: {r['propunere']}")
        o.append({"data": q["data"], "ce": NV[s], "saptamani": s, "sansa_minus_pct": a["minus_pct"], "interval_pct": [a["de_la_pct"], a["pana_la_pct"]], "prag_pct": _r(100 * prag[s], 1) if s in prag else None,
                  "total_pct": w["total_pct"] if w else None, "trece": w["trece"] if w else None, "rezultat": ". ".join(L) + "." if L else None})
    return o


def _asteptare(c) -> dict:
    """Merită să aștepte ordinele? Se judecă o singură dată, la 4 săptămâni; propunerea nu schimbă singură nimic."""
    s = P["verdicte_sapt"][0]; w = c.verificari.get(s); zi = time.strftime("%d.%m.%Y", time.gmtime(((c.start or 0) // 1000 // ZI + 7 * s) * ZI)) if c.start else None; e = w["economisit_usd"] if w else None; t = w.get("economisit_t") if w else None
    if w is None:
        text = f"Pe {zi} se vede dacă așteptarea ordinelor aduce sau pierde bani." if zi else None
    elif not w["tranzactii"]:
        text = f"În primele {s} săptămâni nu a fost nicio tranzacție, deci nu e nimic de judecat."
    else:
        text = f"În primele {s} săptămâni așteptarea ordinelor a {'pierdut' if e < 0 else 'adus'} {numar(abs(e), 2)} USD" + (". Propunere: ordinele să intre imediat." if e < 0 else ", deci ordinele așteaptă în continuare.") + (" Diferența e mică și poate fi întâmplare." if t is not None and abs(t) < 1 else "")
    return {"verificare_la": time.strftime("%Y-%m-%d", time.gmtime((c.start // 1000 // ZI + 7 * s) * ZI)) if c.start else None, "economisit_usd": _r(e), "propunere": None if not w or not w["tranzactii"] else "imediat" if e < 0 else "asteapta", "text": text}


def _sd(x, alt):
    """abaterea zilnică a exercițiului, când are destule zile; altfel cea din istoric"""
    n = len(x); m = sum(x) / n
    return (sum((v - m) ** 2 for v in x) / (n - 1)) ** .5 if n >= 30 else (alt or 0.0)


def _parti(c, s):
    a = {k: abs(x[s]) for k, x in c.aloc.items() if x.get(s)}; t = sum(a.values()) or 1.0
    return [[k, round(x / t, 2)] for k, x in sorted(a.items(), key=lambda q: -q[1])]
