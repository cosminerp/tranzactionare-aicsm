"""De la răspunsul surselor la ordine: cărțile-umbră noi, scara fiecărei surse, ținta netă pe piață, regulile de intrare, compensarea. Funcții pure."""
import math

from . import executie
from .cont import ALATURATE
from .regula import P, ZI, frana
from ..minim import factori, se_muta, tinte


def e_scoasa(sim, contract, zi) -> bool:
    """Piață anunțată pentru scoatere: lista din protocol, orice dată de sfârșit din fișa contractului sau contract oprit."""
    d = P["scoatere"].get(sim); c = contract or {}
    if d and _zi(d) - zi <= P["scoatere_zile"]:
        return True
    u = c.get("lastTradingTime") or c.get("delistingDate") or c.get("expiryDate")
    return bool(c.get("isExpired")) or c.get("tradeable") is False or (bool(u) and _zi(str(u)[:10]) - zi <= P["scoatere_zile"])


def _zi(text) -> int:
    import datetime as dt
    return (dt.date.fromisoformat(text) - dt.date(1970, 1, 1)).days


def spread_pb(q) -> float: return (q["ask"] - q["bid"]) / ((q["ask"] + q["bid"]) / 2) * 1e4


def mijloc(q) -> float: return (q["ask"] + q["bid"]) / 2


def cost_exercitiu(vechi, nou, cot, vol) -> dict:
    """{piață: USD}: costul estimat al mutării unei cărți-umbră, cu formula ordinului care așteaptă, la spreadul de acum."""
    c = {}
    for sim in set(vechi) | set(nou):
        du = abs(nou.get(sim, 0.0) - vechi.get(sim, 0.0)); q = cot.get(sim)
        if du and q:
            c[sim] = du * mijloc(q) * executie.cost_latura_pasiv(spread_pb(q), executie.vol_ora_din_zi(vol.get(sim, .05) * 1e4)) / 1e4
    return c


def motiv_ordin(cont, nume, s, d, H, t) -> str:
    """De ce se face tranzacția, în cuvinte: motivul sursei cu mișcarea cea mai mare; la închidere, de ce nu o mai ține."""
    k = max(d, key=lambda k: abs(d[k])); m = cont.motive.get(k, {}).get(s); n = nume.get(k, k)
    if cont.surse[k]["stare"] != "in_cont":
        return f"{n} nu mai e în cont; partea ei se închide."
    if t == 0 or t * H < 0 or abs(t) < abs(H):
        if s in cont.umbra[k]["u"] and t * H > 0:
            return f"{n}: se micșorează după risc. {m or ''}".strip()
        return f"{n} nu o mai ține. {m or ''}".strip()
    return f"{n}: {m}" if m else f"{n}: mărimea se ajustează la risc."


def umbra_noua(b, r, cot, zi, vii=None) -> dict:
    """Unitățile noi ale unei cărți-umbră. Răspunsul sursei: `tinta` (toată cartea la ponderile date), `transa` (o felie nouă, ținută `tine` zile), `pastreaza` sau `eroare`.
    O piață fără cotație acum își păstrează unitățile, cât timp Kraken mai are contractul (`vii`); una scoasă se închide la ultimul preț știut. Ponderea întoarsă exact cum a fost primită (`pastrate`) înseamnă aceleași unități."""
    vechi = {s: u for s, u in b["u"].items() if s in cot or vii is None or s in vii}; fel = (r or {}).get("fel", "eroare"); transe = [[t[0], {s: u for s, u in t[1].items() if s in cot or vii is None or s in vii}, t[2]] for t in b["transe"] if t[0] + t[2] > zi]; lipsa = b["lipsa"] + 1 if fel == "eroare" else 0
    if fel == "tinta":
        w, tin = r["ponderi"], r.get("pastrate") or {}; nou = {s: u for s, u in vechi.items() if s not in cot}
        for s, x in w.items():
            if s in cot and x:
                nou[s] = vechi[s] if s in vechi and s in tin and abs(tin[s] - x) < 1e-9 else x * P["baza"] / mijloc(cot[s])
        return {"u": nou, "transe": [], "lipsa": 0}
    if fel == "transa":
        transe = transe + [[zi, {s: x * P["baza"] / mijloc(cot[s]) for s, x in r["ponderi"].items() if s in cot and x}, int(r["tine"])]]
    if b["transe"] or transe:
        nou = {}
        for _, t, _ in transe:
            for s, u in t.items():
                nou[s] = nou.get(s, 0.0) + u
        return {"u": {s: u for s, u in nou.items() if abs(u) > 1e-15}, "transe": transe, "lipsa": lipsa}
    return {"u": {} if lipsa > 3 else dict(vechi), "transe": [], "lipsa": lipsa}      # trei zile la rând fără date: sursa iese


def scara(cont, m, lim, valoare, joi) -> tuple:
    """(cât din unitățile cărții-umbră intră în cont, pentru fiecare sursă; capitalul de referință). Capitalul de referință se mută joia, ca să nu se tranzacționeze zilnic pentru câțiva dolari.
    `reducere` = cât din mărimea socotită ia sursa în cont; restul riscului nu se dă altcuiva, contul stă mai puțin investit. `marire` = de câte ori e tot contul față de versiunea 2 (hotărârea proprietarului, 27.12.2026)."""
    ref = valoare if joi or cont.ultima is None else cont.cap_ref; f = 0.0 if cont.oprit else frana(cont.scadere(valoare), lim)
    return {k: m.get(k, 0.0) * x["reducere"] * P["marire"] * f * ref / P["baza"] if x["stare"] == "in_cont" else 0.0 for k, x in cont.surse.items() if k not in ALATURATE}, ref


def _rotunjeste(x, pas): return math.copysign(math.floor(abs(x) / pas + 1e-9) * pas, x) if x else 0.0


def ordine(cont, cot, contracte, lim, zi, inchide_tot=False, nume=None, scor=None) -> tuple:
    """(ordine, încrucișări, motive de neintrare). Din poziția de acum către ținta netă a surselor; la oprire sau pauză totul merge la zero, imediat."""
    E = max(cont.valoare({s: mijloc(q) for s, q in cot.items() if s in cont.poz}), 0.0); T, brut, k_sim, refuz, inauntru, minim = {}, {}, {}, {}, {}, P["pozitie_min_usd"]
    for k, a in cont.scala.items():
        for s, u in cont.umbra[k]["u"].items():
            brut.setdefault(s, {})[k] = 0.0 if inchide_tot else a * u
    sim = set(brut) | set(cont.poz) | {s for a in cont.aloc.values() for s in a}
    for s in sorted(sim):
        q = cot.get(s)
        if q is None:
            refuz[s] = "fără cotație"; continue
        t = sum(brut.get(s, {}).values()); T[s] = t; p = mijloc(q); x = cont.piete.get(s, {}); lim_poz = min(E * lim["risc_piata"] / (2 * max(x.get("vol") or .05, .005)), P["parte_volum"] * (x.get("volum") or 0.0) if minim else math.inf) / p
        if abs(t) > lim_poz:
            T[s] = math.copysign(lim_poz, t)
        H = cont.poz.get(s, {}).get("u", 0.0); motiv = None
        if e_scoasa(s, contracte.get(s), zi):
            motiv, T[s] = "piață anunțată pentru scoatere", 0.0
        elif q.get("oprita"):
            motiv = "piață suspendată"
        elif spread_pb(q) > P["spread_max_pb"]:
            motiv = "spread prea mare"
        elif (x.get("volum") or 0.0) < P["volum_min_usd"]:
            motiv = "volum prea mic"
        elif s not in contracte:
            motiv = "contract necunoscut"
        if motiv:                                              # numai micșorare: nici intrare, nici adăugare, nici întoarcere
            T[s] = 0.0 if T[s] * H <= 0 else math.copysign(min(abs(T[s]), abs(H)), H)
            if t and abs(T[s]) < abs(t):
                refuz[s] = motiv
        else:
            inauntru[s] = lim_poz * p
    if minim and not inchide_tot:                              # nicio poziție de câțiva dolari: suma fiecărei părți stă în mai puține poziții, de cel puțin `minim` USD; cele mici de dinainte se închid când nu le mai vrea sursa lor
        pr = {s: mijloc(cot[s]) for s in inauntru}; D = {s: T[s] * p for s, p in pr.items()}; F = factori(D, scor) if scor else {}      # părerea analistului, numai după ce și-a trecut examenul
        W = tinte({s: u * F.get(s, 1.0) for s, u in D.items()}, {s: cont.poz[s]["u"] * p for s, p in pr.items() if s in cont.poz}, inauntru, minim)
        for s, p in pr.items():
            if T[s] and s not in W and s not in cont.poz:
                refuz[s] = f"partea ei ar fi sub {minim:.0f} USD"
            T[s] = W.get(s, 0.0) / p
    g = sum(abs(t) * mijloc(cot[s]) for s, t in T.items())
    if g > lim["levier"] * E > 0:
        T = {s: t * lim["levier"] * E / g for s, t in T.items()}
    O, X, nr = [], [], cont.urm_ordin
    for s, t in T.items():
        q = cot[s]; p = mijloc(q); H = cont.poz.get(s, {}).get("u", 0.0); c = contracte.get(s) or {}; pas = 10.0 ** -int(c.get("contractValueTradePrecision", 4)); b = brut.get(s, {}); tb = sum(b.values()); f = t / tb if abs(tb) > 1e-15 else (1.0 if not t else 0.0)
        if q.get("oprita") and H:
            refuz.setdefault(s, "piață suspendată"); continue
        du = -H if t == 0 else _rotunjeste(t - H, pas); d = {k: b.get(k, 0.0) * f - a.get(s, 0.0) for k, a in cont.aloc.items()}; d = {k: x for k, x in d.items() if abs(x) > 1e-15}
        if abs(du) * p < P["ordin_min_usd"] and not (t == 0 and H) or minim and t * H > 0 and not se_muta(t * p, H * p, minim):
            du = 0.0
        if not d or (du == 0 and sum(abs(x) for x in d.values()) * p / 2 < P["ordin_min_usd"]):
            continue
        k = max(d, key=lambda k: abs(d[k])); d[k] += du - sum(d.values()); d = {k: x for k, x in d.items() if x}      # rotunjirea la pasul contractului o poartă sursa cu mișcarea cea mai mare
        if du == 0:
            X.append({"sim": s, "pret": p, "imp": d}); continue
        sp, vo = spread_pb(q), executie.vol_ora_din_zi((cont.piete.get(s, {}).get("vol") or .05) * 1e4); fel, *_, im = executie.alege(sp, vo)
        O.append({"id": nr, "sim": s, "du": du, "imp": d, "mij": p, "bid": q["bid"], "ask": q["ask"], "tick": float(c.get("tickSize") or p * 1e-5), "fel": "imediat" if inchide_tot else fel, "imediat_pb": round(im, 4), "motiv": "Contul se oprește: se închide tot." if inchide_tot else f"Se închide: {refuz[s]}." if t == 0 and refuz.get(s) else motiv_ordin(cont, nume or {}, s, d, H, t)}); nr += 1
    return O, X, refuz
