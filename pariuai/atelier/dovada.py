"""Dovada: istoricul se taie în „văzut” (tot până acum 90 de zile) și „ascuns” (ultimele 90 de zile, numai contracte Kraken). Pe văzut se dau toate cifrele; din ascuns iese numai un cuvânt."""
from __future__ import annotations

import math

import numpy as np

from .acoperire import MIN_ASCUNS, MIN_VAZUT, MIN_ZILE
from .calcul import DESCHISA, STOP, TINTA, Executie
from .limbaj import amprenta
from .panou import INCEPUT, Panou

ASCUNS_ZILE, STRES = 90, 1.5


def prag(n: int) -> float:
    """Pragul lui t după n simulări diferite cerute vreodată: crește, fiindcă din multe încercări una iese frumoasă și la întâmplare."""
    return max(2.0, math.sqrt(2 * math.log(max(n, 1))))


def t_pe_zile(x, zi, ore_tinute) -> float:
    """t al mediei pe tranzacție, cu zilele (nu tranzacțiile) ca dovezi separate, corectat pentru pozițiile care se suprapun peste mai multe zile (Newey–West)."""
    n = len(x)
    if n < 2:
        return 0.0
    u = np.bincount(zi - zi.min(), x - x.mean())
    active = len(np.unique(zi))
    if active < 2:
        return 0.0
    L = min(int(math.ceil(ore_tinute / 24)), len(u) - 1)
    v = float(u @ u)
    for k in range(1, L + 1):
        v += 2 * (1 - k / (L + 1)) * float(u[k:] @ u[:-k])
    v = max(v, 0.25 * float(u @ u)) * active / (active - 1)
    return float(x.sum() / math.sqrt(v)) if v > 1e-18 else 0.0


def _an(g):
    return 1970 + (np.asarray(g, "i8") + INCEPUT).astype("datetime64[h]").astype("datetime64[Y]").astype(int)


def _luna(g):
    return (np.asarray(g, "i8") + INCEPUT).astype("datetime64[h]").astype("datetime64[M]")


def cifre(T: dict, r: dict, ok: np.ndarray, g0: int, g1: int) -> dict:
    """Cifrele tranzacțiilor alese, în puncte de bază pe tranzacție și în procente din capital (capitalul împărțit în `cel_mult_deodata` locuri egale)."""
    x = T["net"][ok]
    n = len(x)
    if not n:
        return {"n": 0}
    zi, g = T["intrare"][ok] // 24, T["iesire"][ok]
    pb = lambda y: round(1e4 * float(np.mean(y)), 1)  # noqa: E731
    cota = 100 / r["cel_mult_deodata"]
    luni, il = np.unique(_luna(g), return_inverse=True)
    pe_luna = np.bincount(il, x) * cota
    ani, ia = np.unique(_an(g), return_inverse=True)
    o = np.argsort(g, kind="stable")
    curba = np.cumsum(x[o]) * cota
    m = T["m"][ok]
    um, im = np.unique(m, return_inverse=True)
    pe_piata = np.bincount(im, x)
    k = int(np.argmin(pe_luna))
    return {"n": n, "zile": int(len(np.unique(zi))), "piete": int(len(um)), "net_pb": pb(x), "t": round(t_pe_zile(x, zi, r["tine_ore"]), 2), "castigatoare_pct": round(100 * float((x > 0).mean()), 1),
            "brut_pb": pb(T["brut"][ok]), "cost_pb": pb(T["cost"][ok]), "finantare_pb": pb(T["fin"][ok]), "acoperire_pb": pb(T["acop"][ok]), "net_cost_15_pb": pb(x - (STRES - 1) * T["cost"][ok]),
            "abatere_pb": round(1e4 * float(np.std(x)), 1), "tinute_ore": round(float(np.mean(g - T["intrare"][ok])), 1), "la_stop_pct": round(100 * float((T["motiv"][ok] == STOP).mean()), 1),
            "la_tinta_pct": round(100 * float((T["motiv"][ok] == TINTA).mean()), 1), "long_pct": round(100 * float((T["sens"][ok] > 0).mean()), 1),
            "pe_ani": {str(int(a)): {"n": int((ia == i).sum()), "net_pb": pb(x[ia == i]), "pct": round(float(x[ia == i].sum()) * cota, 1)} for i, a in enumerate(ani)},
            "luna_rea": {"luna": str(luni[k]), "pct": round(float(pe_luna[k]), 1)}, "luni_plus_pct": round(100 * float((pe_luna > 0).mean()), 1),
            "an_pct": round(float(x.sum()) * cota * 8766 / max(g1 - g0, 1), 1), "scadere_max_pct": round(float((np.maximum(np.maximum.accumulate(curba), 0) - curba).max()), 1),
            "cea_mai_buna_piata_pct": round(100 * float(pe_piata.max() / x.sum()), 1) if x.sum() > 0 else None}


def la_intamplare(P: Panou, T: dict, r: dict, ok: np.ndarray, taie: int, cate: int = 2000) -> float | None:
    """Netul (pb) al acelorași piețe, în același sens și cu aceeași ieșire, dar pornite la ore luate la întâmplare din istoricul văzut: atât aduce mersul pieței, fără semnal."""
    k = np.flatnonzero(ok)
    if len(k) < MIN_VAZUT:
        return None
    g = np.random.default_rng(int(amprenta(r), 16) % 2 ** 32)
    U, E, ore, x = P.in_univers(r["univers"]), Executie(P, r), {}, []
    for i in k[g.integers(0, len(k), cate)].tolist():
        m = int(T["m"][i])
        if m not in ore:
            o = P.ore(m)
            ore[m] = o[U[(o + 1) // 24, m] & (o < taie - r["tine_ore"] - 48)]
        if len(ore[m]):
            y = E.tranzactie(m, int(ore[m][g.integers(0, len(ore[m]))]), int(T["sens"][i]))
            if y is not None and y[10] != DESCHISA:
                x.append(y[9])
    return round(1e4 * float(np.mean(x)), 1) if len(x) >= cate // 4 else None


def _parte(T, r, ok) -> dict:
    """Cifrele scurte ale unei părți din istoricul văzut."""
    x, zi = T["net"][ok], T["intrare"][ok] // 24
    return {"n": len(x)} if not len(x) else {"n": len(x), "zile": int(len(np.unique(zi))), "net_pb": round(1e4 * float(x.mean()), 1), "t": round(t_pe_zile(x, zi, r["tine_ore"]), 2), "de_la": zi_text(int(zi.min()) * 24)}


def judeca(P: Panou, T: dict, r: dict, nr: int) -> tuple[dict, dict]:
    """(ce se arată, ce rămâne ascuns). `nr` = câte simulări diferite s-au cerut vreodată, cu aceasta."""
    taie = P.ora_max - 24 * ASCUNS_ZILE
    inchise = T["motiv"] != DESCHISA
    pe_activ = P.activ[T["m"]]
    vaz, asc = inchise & (T["iesire"] < taie), inchise & (T["g"] >= taie) & ~pe_activ                        # partea ascunsă judecă numai contractul Kraken, orice ar fi înaintea lui
    inceput = int(T["g"].min()) if len(T["g"]) else 0
    v = cifre(T, r, vaz, inceput, taie)
    a = cifre(T, r, asc, taie, P.ora_max)
    if v["n"]:
        v["piete"] = len({P.active[m] for m in np.unique(T["m"][vaz])})                 # aurul are trei contracte și un activ de bază: o piață
    p = prag(nr)
    if a["n"] < MIN_ASCUNS:
        ascuns = "prea puține"
    else:
        ascuns = "trece" if float(T["net"][asc].mean()) > 0 else "nu trece"
    nu = []
    if v["n"] < MIN_VAZUT or v["zile"] < MIN_ZILE:
        nu.append(f"prea puține tranzacții pe istoricul văzut ({v['n']}; trebuie cel puțin {MIN_VAZUT}, în cel puțin {MIN_ZILE} de zile diferite): clasa are destul istoric, dar condițiile se potrivesc prea rar împreună")
    else:
        x, zi = T["net"][vaz], T["intrare"][vaz]
        jum = np.argsort(zi, kind="stable")
        jum = [x[jum[:len(x) // 2]], x[jum[len(x) // 2:]]]
        v["jumatati_pb"] = [round(1e4 * float(q.mean()), 1) for q in jum]
        v["la_intamplare_pb"] = la_intamplare(P, T, r, vaz, taie)
        if not v["t"] > p:
            nu.append(f"t este {_v(v['t'])}, iar pragul după {nr} {'simulare' if nr == 1 else 'simulări'} este {_v(round(p, 2))}")
        if (vaz & pe_activ).any() and v["la_intamplare_pb"] is not None and not v["net_pb"] > v["la_intamplare_pb"]:
            nu.append("nu aduce mai mult decât aceleași piețe la ore luate la întâmplare")          # cerut numai aici: Kraken a listat aurul, argintul și indicii după ani în care au urcat, iar LONG pe ele ar părea o idee
        if not v["net_cost_15_pb"] > 0:
            nu.append("la un cost cu jumătate mai mare nu mai rămâne câștig")
        if not min(q.mean() for q in jum) > 0:
            nu.append("numai una din cele două jumătăți ale istoricului iese pe plus" if max(q.mean() for q in jum) > 0 else "niciuna din jumătățile istoricului nu iese pe plus")
    if ascuns != "trece":
        nu.append("pe ultimele 90 de zile, ascunse, " + ("sunt prea puține tranzacții" if ascuns == "prea puține" else "nu iese pe plus"))
    rez = {"trece": not nu, "ascuns": ascuns, "t": v.get("t", 0.0) or 0.0, "prag_t": round(p, 2), "nr": nr, "n": v["n"], "net_pb": v.get("net_pb"), "de_ce_nu": nu, "vazut": v, "vazut_pana": zi_text(taie), "date_pana": zi_text(P.ora_max)}
    if (vaz & pe_activ).any():
        rez["pe_activ"] = {**_parte(T, r, vaz & pe_activ), "ce": sorted({P.S[P.inloc[m]] for m in np.unique(T["m"][vaz & pe_activ]).tolist()})}
        rez["pe_contract"] = _parte(T, r, vaz & ~pe_activ)
    return rez, {"ascuns": a}


def _v(x):
    return f"{x:g}".replace(".", ",").replace("-", "−")


def zi_text(g) -> str:
    return str((np.int64(g) + INCEPUT).astype("datetime64[h]").astype("datetime64[D]"))
