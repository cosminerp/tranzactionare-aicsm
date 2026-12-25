"""Examenul din contract, același pentru simțuri, legături și îndoială: legătura dintre ce a spus creierul și ce a urmat, pe zile pe care nu le-a văzut.

Rândurile: T = țintele (`comun.citeste_tinte`: t, piata, r0, r1, s…; r0 e deja fără primul minut de după t), O = ieșirile pe aceleași rânduri ({"m", "ls", "ok"} [n, 5]; `potriveste` le aduce la rândurile țintelor).
Socotelile se fac pe zile (UTC), fiindcă rândurile unei zile seamănă între ele; t = media zilelor / eroarea ei, cu zilele vecine legate (Newey–West, un pas), niciodată mai mare decât t simplu.
    corelația     Σ m·y a fiecărei zile, împărțită la mărimea lui m și a lui y din toată perioada: media zilelor e corelația întregii perioade. y = r/s; din m se scoate media zilelor dinainte
                  (o părere constantă nu e informație)
    scorul        ln verosimilitatea Student pe rând, față de „nu știu nimic” (media 0, cea mai bună abatere constantă a perioadei: avantajul e al lui „nu știu”), în zecimi de miime
    decilele      rândurile cu mișcarea așteptată (m·s) în zecimea de sus, minus cele din zecimea de jos, în pb, cu pragurile din cele zece zile dinainte; net = după costul dus-întors al fiecărei jumătăți
    etalonul      „spune 5 pb” față de cât a fost, pe zece trepte ale mișcării așteptate; panta = cât înseamnă, de fapt, „1” spus de el (1 = cinstit, sub 1 = se laudă), cu eroarea ei
    aceeași parte pe clase: la câte piețe din o sută spune, în aceeași clipă, partea celor mai multe, și în câte zile e aceeași parte. SHORT la toate, în toate zilele, e alunecarea pieței ținută
                  minte, nu o părere (proba LUMII)
    despărțirea   legătura, pe două întrebări: care piață față de suratele ei din clasă (în aceeași clipă) și încotro merge clasa întreagă (o singură dovadă pe clipă)
    controlul     aceleași ieșiri, cu zilele țintelor amestecate: trebuie să dea zero
De ce nimic nu se împarte la mărimea zilei și niciun prag nu vine din ziua însăși: pe un preț pur întâmplător, cine zice mereu „se întoarce ce a fost” pare să aibă dreptate în fiecare zi în parte
(mișcările care urmează intră și în mărimea zilei, și în media ei), cu o corelație de 0,05 și t de 4 la 240 de minute, iar amestecul zilelor nu îl prinde. Aici fiecare rând intră numai cu ce se știa
la ora lui, deci pe un preț întâmplător totul iese zero, și la o piață, și la clasa întreagă."""
from __future__ import annotations

import numpy as np

from . import comun as C

NU = 4.0
K_NU = float((NU / (NU - 2)) ** 0.5)
TAIE_Y = 12.0                                                # o mișcare de peste 12 abateri intră în corelație ca 12
COST_PB = 25.0                                               # dus-întors, dacă nu se dă costul fiecărei piețe
PRAG_T = 3.0
MEREU_PCT = 90.0                                             # de la cât încolo „mereu aceeași parte”, la piețe și la zile, nu mai e o părere
TINTA_COR = {5: 0.076, 15: 0.039, 60: 0.035, 240: 0.024}     # corelația pe zile nevăzute de la care creierul ar aduce 0,5% pe zi (măsurată de ARENA); banii vin din cât ținem: 240, apoi 60, apoi 15


# ---------- zilele ----------
def t_zile(x, pas=1) -> tuple:
    """(media, t) a unei serii zilnice; zilele vecine pot fi legate (țintele la 24 de ore trec în ziua următoare)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 3:
        return (float(x.mean()) if n else 0.0), 0.0
    e = x - x.mean()
    v0 = float(e @ e) / n
    v = v0 + 2 * sum((1 - l / (pas + 1)) * float(e[l:] @ e[:-l]) / n for l in range(1, min(pas, n - 2) + 1))
    v = max(v, v0) * n / (n - 1)
    return float(x.mean()), float(x.mean() / np.sqrt(v / n)) if v > 1e-30 else 0.0


def _zi(t):
    """(indicele zilei fiecărui rând, zilele)."""
    z, i = np.unique(np.asarray(t) // C.ZI, return_inverse=True)
    return i, z


def fara_trecut(m, i, nz, w=None):
    """m fără media lui din zilele dinainte (cântărită cu w). Media întregii perioade s-ar uita înainte: ar ști cât a urcat m după ce s-a mișcat prețul. În prima zi nu se scoate nimic."""
    w = np.ones(len(m)) if w is None else w
    a, k = np.cumsum(np.bincount(i, m * w, nz)), np.cumsum(np.bincount(i, w, nz))
    med = np.r_[0.0, a[:-1] / np.maximum(k[:-1], 1e-30)]
    return m - med[i]


def corelatii(i, nz, m, y, grup=None, ng=1):
    """Seria zilnică a corelației, [nz] (sau [ng, nz], pe grupuri): Σ m·y a zilei × zilele perioadei / √(Σ m² · Σ y²) pe toată perioada. Media ei e corelația întregii perioade; NaN în zilele fără rânduri."""
    k = i if grup is None else grup * nz + i
    a, n = (np.bincount(k, x, ng * nz).reshape(ng, nz) for x in (m * y, np.ones(len(m))))
    b, c = (np.bincount(k // nz, x * x, ng) for x in (m, y))
    with np.errstate(divide="ignore", invalid="ignore"):
        o = np.where((n > 0) & (b * c > 0)[:, None], a * (n > 0).sum(1, keepdims=True) / np.sqrt(b * c)[:, None], np.nan)
    return o[0] if grup is None else o


def potriveste(T, O) -> dict:
    """Ieșirile pe rândurile țintelor; unde creierul nu a spus nimic, ok = 0."""
    if len(O["t"]) == len(T["t"]) and (O["t"] == T["t"]).all() and (O["piata"] == T["piata"]).all():
        return O
    i = C.aliniaza(T["t"], T["piata"], O["t"], O["piata"])
    j, a = np.maximum(i, 0), i >= 0
    g = lambda x: np.where(a[:, None], x[j], 0) if len(x) else np.zeros((len(i), x.shape[1]), x.dtype)
    return {"t": T["t"], "piata": T["piata"], "m": g(O["m"]), "ls": g(O["ls"]), "ok": g(O["ok"])}


# ---------- scorul ----------
def ln_student(y, m, ls):
    """ln densitatea lui y (în abateri), pentru media m și abaterea e^ls."""
    z = (y - m) * np.exp(-ls) * K_NU
    return -ls - (NU + 1) / 2 * np.log1p(z * z / NU)


def ls_constant(y):
    """Cea mai bună abatere constantă, pentru „nu știu nimic”."""
    from .invatare import ABATERE_NU, scara_student
    return float(scara_student(y[:, None])[0]) + ABATERE_NU


# ---------- decilele ----------
def _decile(i, nz, a, inapoi=10):
    """+1 la rândurile peste pragul zecimii de sus, −1 la cele sub pragul zecimii de jos; pragurile, din cel mult zece zile dinainte. În prima zi, niciunul."""
    u = np.unique(np.quantile(a, np.linspace(0, 1, 1001)))   # trepte fine numai ca să se numere repede; pragurile zilei vin din zilele dinainte
    b, nb = np.searchsorted(u, a, "left"), len(u) + 1
    H = np.cumsum(np.concatenate([np.zeros((1, nb)), np.bincount(i * nb + b, minlength=nz * nb).reshape(nz, nb)]), 0)
    W = H[:-1] - H[np.maximum(np.arange(nz) - inapoi, 0)]
    tot = W.sum(1, keepdims=True)
    F = np.cumsum(W, 1) / np.maximum(tot, 1)                 # ce parte din zilele dinainte e pe treapta aceasta sau sub ea
    jos, sus = F <= 0.1, np.concatenate([np.zeros((nz, 1)), F[:, :-1]], 1) >= 0.9
    are = tot[:, 0] > 0
    return np.where(are[i], sus[i, b].astype("i1") - jos[i, b].astype("i1"), 0)


def _parti(i, nz, x, z, zile):
    """Seria zilnică a lui (media lui x în zecimea de sus − media în cea de jos): suma fiecărei zile, împărțită la câte rânduri vin, în medie, într-o zi din perioadă (nu din ziua aceea)."""
    o = np.zeros(nz)
    for semn in (1, -1):
        q = z == semn
        o += semn * np.bincount(i[q], x[q], nz) / max(q.sum() / max(zile.sum(), 1), 1e-9)
    return np.where(zile, o, np.nan)


def _medii(i, nz, x, q):
    s, k = np.bincount(i[q], x[q], nz), np.bincount(i[q], minlength=nz)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(k > 0, s / k, np.nan)


def _grupe(t, c):
    """Clipa și clasa fiecărui rând, ca un singur număr: (numărul fiecărui rând, câte sunt, clipa și clasa fiecăruia)."""
    k, i = np.unique(np.asarray(t, np.int64) * 8 + np.asarray(c, np.int64), return_inverse=True)
    return i, len(k), k // 8, (k % 8).astype(int)


def aceeasi_parte(T, O, clasa, h=None, minim=5) -> dict:
    """Spune creierul același lucru la toate piețele, și în toate zilele? Se uită numai la ce a spus, nu la ce a urmat (proba LUMII). {„60”: {„moneda”: {...}}}, din clipele cu cel puțin `minim`
    piețe ale clasei:
      piete_pct   câte din ele sunt de partea celor mai multe (50 = jumătate–jumătate, 100 = toate la fel), în medie pe zile
      zile_pct    în câte zile partea celor mai multe e aceeași ca în cele mai multe zile (100 = mereu aceeași), și care e ea: `parte` = 1 LONG, −1 SHORT
      comun_pct   cât din împrăștierea a ce spune e la fel la toate piețele clipei: pe partea aceea are o singură părere pe clipă, oricâte rânduri ar fi
      constanta   True când și piețele, și zilele trec de `MEREU_PCT`"""
    cl, o = np.asarray(clasa)[T["piata"]], {}
    for j in range(C.H) if h is None else h:
        m = O["m"][:, j].astype(float)
        q = np.flatnonzero((O["ok"][:, j] != 0) & np.isfinite(m) & (m != 0))
        if len(q) < 100:
            continue
        i, n, t, c = _grupe(T["t"][q], cl[q])
        k = np.bincount(i, minlength=n)
        sus, med, d = np.bincount(i, m[q] > 0, n) / k, np.bincount(i, m[q], n) / k, {}
        for a in np.unique(c):
            g = (c == a) & (k >= minim)
            if g.sum() < 20:
                continue
            zi = np.unique(t[g] // C.ZI, return_inverse=True)[1]
            nz, r = zi.max() + 1, g[i]
            parte = np.bincount(zi, med[g], nz) > 0
            x, tot = m[q][r], m[q][r].mean()
            f = {"piete_pct": float(100 * (np.bincount(zi, np.maximum(sus[g], 1 - sus[g]), nz) / np.bincount(zi, minlength=nz)).mean()), "zile_pct": float(100 * max(parte.mean(), 1 - parte.mean())),
                 "parte": 1 if parte.mean() >= 0.5 else -1, "comun_pct": float(100 * ((med[i[r]] - tot) ** 2).sum() / max(((x - tot) ** 2).sum(), 1e-30)), "zile": int(nz)}
            f["constanta"] = bool(f["piete_pct"] >= MEREU_PCT and f["zile_pct"] >= MEREU_PCT and nz >= 5)
            d[C.CLASE[a]] = f
        if d:
            o[str(C.ORIZONTURI[j])] = d
    return o


def desparte(T, O, clasa, h=None, minim=5) -> dict:
    """{„60”: ({"cor", "t"} între piețele aceleiași clase, în aceeași clipă; {"cor", "t"} pentru clasa întreagă)}: de unde vine legătura."""
    cl, o = np.asarray(clasa)[T["piata"]], {}
    for j in range(C.H) if h is None else h:
        q = np.flatnonzero((O["ok"][:, j] != 0) & np.isfinite(O["m"][:, j]) & np.isfinite(T["r0"][:, j]) & (T["s"][:, j] > 0))
        if len(q) < 1000:
            continue
        m, y = O["m"][q, j].astype(float), np.clip(T["r0"][q, j] / T["s"][q, j], -TAIE_Y, TAIE_Y).astype(float)
        i, n, t, _ = _grupe(T["t"][q], cl[q])
        k = np.bincount(i, minlength=n)
        mm, ym = np.bincount(i, m, n) / k, np.bincount(i, y, n) / k
        r, g = k[i] >= minim, k >= minim
        if not r.any():
            continue
        zr, zg = (np.unique(x // C.ZI, return_inverse=True)[1] for x in (T["t"][q][r], t[g]))
        nz = zg.max() + 1
        a, b = t_zile(corelatii(zr, nz, (m - mm[i])[r], (y - ym[i])[r])), t_zile(corelatii(zg, nz, fara_trecut(mm[g], zg, nz), ym[g]))
        o[str(C.ORIZONTURI[j])] = {"cor": a[0], "t": a[1]}, {"cor": b[0], "t": b[1]}
    return o


def _treceri(i, nz, spune, a_fost, trepte=10) -> list:
    """Etalonul: pe trepte egale ale mișcării așteptate, cât a spus și cât a fost (pb), cu eroarea socotită pe zile."""
    lim = np.unique(np.quantile(spune, np.linspace(0, 1, trepte + 1)[1:-1]))
    b, o = np.searchsorted(lim, spune, "right"), []
    for k in range(len(lim) + 1):
        q = b == k
        if q.any():
            z = _medii(i, nz, a_fost, q)
            z = z[np.isfinite(z)]
            o.append({"spune": float(spune[q].mean()), "a_fost": float(a_fost[q].mean()), "eroare": float(z.std(ddof=1) / np.sqrt(len(z))) if len(z) > 1 else 0.0, "randuri": int(q.sum())})
    return o


# ---------- examenul ----------
def serii(T, O, cost_pb=COST_PB, h=None) -> dict:
    """Seriile zilnice ale unui creier, pe orizonturi: din ele se fac t-urile și comparațiile în pereche. {h: {"cor", "scor", "scor_medie", "brut", "net", "brut1"} [zile]}, plus „zile”."""
    O = potriveste(T, O)
    iz, zile = _zi(T["t"])
    nz, S = len(zile), {"zile": zile}
    cost = np.broadcast_to(np.asarray(cost_pb, float), (len(iz),))
    for j in range(C.H) if h is None else h:
        q = np.flatnonzero((O["ok"][:, j] != 0) & np.isfinite(T["r0"][:, j]) & (T["s"][:, j] > 0))
        if len(q) < 100:
            continue
        i, s = iz[q], T["s"][q, j].astype(float)
        m, ls, r = O["m"][q, j].astype(float), O["ls"][q, j].astype(float), T["r0"][q, j].astype(float)
        y, mc = r / s, fara_trecut(m, i, nz)
        d = {"randuri": len(q), "cor": corelatii(i, nz, mc, np.clip(y, -TAIE_Y, TAIE_Y))}
        yc, mm = np.clip(y, -TAIE_Y, TAIE_Y), float(mc @ mc)
        if mm > 0:
            a = float(mc @ yc) / mm
            u = np.bincount(i, mc * (yc - a * mc), nz)
            d["panta"] = a, max(float(u @ u + u[1:] @ u[:-1]), float(u @ u)) ** 0.5 / mm
        n = np.maximum(np.bincount(i, minlength=nz), 1)
        a, b = ln_student(y, m, ls), ln_student(y, 0.0, ls)
        gol = np.bincount(i, minlength=nz) == 0
        d["scor"] = np.where(gol, np.nan, np.bincount(i, a - ln_student(y, 0.0, ls_constant(y)), nz) / n) * 1e4
        d["scor_medie"] = np.where(gol, np.nan, np.bincount(i, a - b, nz) / n) * 1e4
        astept = m * s * 1e4
        z = _decile(i, nz, astept) if astept.std() > 0 else np.zeros(len(q), "i1")
        pb, are = r * 1e4, ~gol & (np.arange(nz) > i[0])     # prima zi nu are praguri
        d["brut"] = _parti(i, nz, pb, z, are)
        d["net"] = d["brut"] - _parti(i, nz, cost[q] * z, z, are)      # costul se plătește pe amândouă părțile
        if "r1" in T:
            r1 = T["r1"][q, j].astype(float)
            f = np.isfinite(r1)
            d["brut1"] = _parti(i[f], nz, r1[f] * 1e4, z[f], are)
            d["cor1"] = corelatii(i[f], nz, mc[f], np.clip(r1[f] / s[f], -TAIE_Y, TAIE_Y))
        d["etalon"] = _treceri(i, nz, astept, pb) if astept.std() > 0 else []
        S[j] = d
    return S


def examineaza(T, O, clasa=None, cost_pb=COST_PB, h=None, amestecuri=10, zar=0) -> dict:
    """Examenul întreg. T, O: rândurile unei perioade; clasa [piețe] = indicele clasei (comun.clase); cost_pb: un număr sau unul pe rând (dus-întors).
    → {"orizonturi": {„5”: {...}}, "trece": bool, "control": ..., "suspect": [...]}. „Trece” = corelația peste 0 cu t ≥ 3 la cel puțin un orizont (regula din contract pentru simțuri)."""
    O = potriveste(T, O)
    S = serii(T, O, cost_pb, h)
    iz, zile = _zi(T["t"])
    nz = len(zile)
    R = {"zile": nz, "de_la": int(T["t"].min()) if nz else None, "pana_la": int(T["t"].max()) if nz else None, "orizonturi": {}, "suspect": []}
    for j, d in S.items():
        if j == "zile":
            continue
        q = np.flatnonzero((O["ok"][:, j] != 0) & np.isfinite(T["r0"][:, j]) & (T["s"][:, j] > 0))
        i = iz[q]
        x = {"randuri": d["randuri"], "zile": int(np.isfinite(d["cor"]).sum()), "etalon": d["etalon"]}
        for c in ("cor", "cor1", "scor", "scor_medie", "brut", "brut1", "net"):
            if c in d:
                x[c], x["t_" + c] = t_zile(d[c])
        x["panta"], x["panta_eroare"] = d.get("panta", (0.0, 0.0))
        if C.ORIZONTURI[j] in TINTA_COR:
            x["din_tinta"] = x["cor"] / TINTA_COR[C.ORIZONTURI[j]]
        m = fara_trecut(O["m"][q, j].astype(float), i, nz)
        y = np.clip(T["r0"][q, j] / T["s"][q, j], -TAIE_Y, TAIE_Y).astype(float)
        ore = T["t"][q] % C.ZI // 3600
        grupe = {"ora": (ore // 4, [f"{a:02d}–{a + 4:02d}" for a in range(0, 24, 4)]), "luna": (np.unique([C.luna(z * C.ZI) for z in zile], return_inverse=True)[1][i], sorted({C.luna(z * C.ZI) for z in zile}))}
        if clasa is not None:
            grupe["clasa"] = (np.asarray(clasa)[T["piata"][q]], list(C.CLASE))
        for g, (k, nume) in grupe.items():
            c = corelatii(i, nz, m, y, k, len(nume))
            x["pe_" + g] = {n: dict(zip(("cor", "t"), t_zile(v))) for n, v in zip(nume, c) if np.isfinite(v).sum() >= 3}
        x["luni_plus"] = [sum(v["cor"] > 0 for v in x["pe_luna"].values()), len(x["pe_luna"])]
        R["orizonturi"][str(C.ORIZONTURI[j])] = x
        if x["t_cor"] >= PRAG_T and C.ORIZONTURI[j] >= 60 and x.get("cor1", x["cor"]) < 0.5 * x["cor"]:
            R["suspect"].append(f"{C.ORIZONTURI[j]} min: peste jumătate din legătură dispare dacă se intră cu 5 minute mai târziu")
        if x["cor"] > 0.15:
            R["suspect"].append(f"{C.ORIZONTURI[j]} min: corelație de {x['cor']:.2f}, prea mare ca să fie adevărată")
    if clasa is not None:
        parti, rupt = aceeasi_parte(T, O, clasa, h), desparte(T, O, clasa, h)
        for k, x in R["orizonturi"].items():
            x["spune"], (x["intre_piete"], x["clasa_intreaga"]) = parti.get(k, {}), rupt.get(k, (None, None))
        R["suspect"] += [f"{k} min, {c}: spune {'LONG' if v['parte'] > 0 else 'SHORT'} la {v['piete_pct']:.0f}% din piețe, în {v['zile_pct']:.0f}% din zile: alunecarea pieței, nu o părere"
                         for k, d in parti.items() for c, v in d.items() if v["constanta"]]
    R["trece"] = any(x["cor"] > 0 and x["t_cor"] >= PRAG_T for x in R["orizonturi"].values())
    if amestecuri:
        R["control"] = control(T, O, amestecuri, zar, h)
        for k, v in R["control"].items():
            R["orizonturi"][k]["control"] = v
    return R


# ---------- amestecul de control ----------
def harta_zilelor(t, zar, taieturi=()) -> tuple:
    """(zilele, ziua străină pusă în locul fiecăreia). Zilele se amestecă numai în interiorul perioadelor dintre `taieturi` (secunde); niciuna nu rămâne pe locul ei și nici lângă el: țintele la
    24 de ore trec în ziua următoare."""
    zile = np.unique(np.asarray(t, np.int64) // C.ZI)
    alta = zile.copy()
    for g in np.split(np.arange(len(zile)), np.searchsorted(zile * C.ZI, sorted(taieturi))):
        n = len(g)
        if n < 4:
            alta[g] = -1
            continue
        p = zar.permutation(n)
        for _ in range(100):
            rau = np.flatnonzero(np.abs(p - np.arange(n)) <= 1)
            if not len(rau):
                break
            for a in rau:
                b = zar.integers(n)
                p[a], p[b] = p[b], p[a]
        alta[g] = zile[g[p]]
    return zile, alta


def zile_amestecate(t, piata, zar=None, harta=None) -> np.ndarray:
    """Pentru fiecare rând, un rând al aceleiași piețe, la aceeași oră, din altă zi (toate rândurile unei zile merg în aceeași zi străină); −1 dacă nu există."""
    t = np.asarray(t, np.int64)
    zile, alta = harta_zilelor(t, zar) if harta is None else harta
    return C.aliniaza(alta[np.searchsorted(zile, t // C.ZI)] * C.ZI + t % C.ZI, piata, t, piata)


def control(T, O, de_cate_ori=10, zar=0, h=None) -> dict:
    """Aceleași ieșiri, față de ținte din alte zile: corelația trebuie să fie zero, iar t să stea între −2 și 2. → {„5”: {"cor": media, "t_mare": cel mai mare |t|, "locul": a câta parte din
    amestecuri dă cel puțin cât adevărul}}."""
    O, zar = potriveste(T, O), np.random.default_rng(zar)
    iz, zile = _zi(T["t"])
    hs = [j for j in (range(C.H) if h is None else h)]
    y = {j: np.where((T["s"][:, j] > 0) & np.isfinite(T["r0"][:, j]), np.clip(T["r0"][:, j] / T["s"][:, j], -TAIE_Y, TAIE_Y), np.nan) for j in hs}
    r = {j: [] for j in hs}
    for k in range(de_cate_ori + 1):
        a = np.arange(len(iz)) if k == 0 else zile_amestecate(T["t"], T["piata"], zar)
        for j in hs:
            yy = np.where(a >= 0, y[j][np.maximum(a, 0)], np.nan)
            q = np.flatnonzero((O["ok"][:, j] != 0) & np.isfinite(yy))
            if len(q) >= 100:
                m = fara_trecut(O["m"][q, j].astype(float), iz[q], len(zile))
                r[j].append(t_zile(corelatii(iz[q], len(zile), m, yy[q])))
    o = {}
    for j, v in r.items():
        if len(v) > 1:
            c = np.array(v)
            o[str(C.ORIZONTURI[j])] = {"cor": float(c[1:, 0].mean()), "t_mare": float(np.abs(c[1:, 1]).max()), "locul": float((c[1:, 0] >= c[0, 0]).mean()), "de_cate_ori": len(c) - 1}
    return o


# ---------- unul față de altul ----------
def compara(T, A, B, cost_pb=COST_PB, h=None) -> dict:
    """A față de B, pe aceleași zile, în pereche: {„5”: {"cor": (cu cât e mai bun A, t), "scor": …, "medie": …, "brut": …, "net": …}}. Se judecă numai rândurile unde amândoi au ceva de spus.
    medie = scorul mediei lui A față de media lui B, amândouă cu abaterea lui B: numai direcția, fără cine prinde mai bine volatilitatea."""
    A, B = potriveste(T, A), potriveste(T, B)
    ok = (A["ok"] != 0) & (B["ok"] != 0)
    a, b = (serii(T, {**x, "ok": ok}, cost_pb, h) for x in (A, B))
    c = serii(T, {**A, "ls": B["ls"], "ok": ok}, cost_pb, h)
    return {str(C.ORIZONTURI[j]): {**{k: t_zile(a[j][k] - b[j][k]) for k in ("cor", "scor", "brut", "net")}, "medie": t_zile(c[j]["scor"] - b[j]["scor"])} for j in a if j != "zile" and j in b}


def scoate_pe_rand(T, calcul, cine, cost_pb=COST_PB, h=None) -> dict:
    """Cât slăbește stratul 2 fără fiecare simț. calcul(fara) → ieșirile stratului 2 învățat fără simțul `fara` (None = cu toate). → {simțul: compara(cu toate, fără el)}: plus = simțul ajută."""
    tot = calcul(None)
    return {x: compara(T, tot, calcul(x), cost_pb, h) for x in cine}


# ---------- pentru oameni ----------
def raport(R, nume="") -> str:
    """Un rând pe orizont, pentru jurnal."""
    f = lambda x, z=1: f"{x:+.{z}f}".replace(".", ",").replace("-", "−")
    o = [f"{nume}: {R['zile']} de zile, {'trece' if R['trece'] else 'nu trece'}" + (f"; de verificat: {'; '.join(R['suspect'])}" if R["suspect"] else "")]
    for k, x in R["orizonturi"].items():
        parte = f", {100 * x['din_tinta']:.0f}% din țintă".replace("-", "−") if "din_tinta" in x else ""
        o.append(f"  {k:>4} min: corelația {f(x['cor'], 4)} (t {f(x['t_cor'])}{parte}), scor {f(x['scor'])} (t {f(x['t_scor'])}), din medie {f(x['scor_medie'], 2)} (t {f(x['t_scor_medie'])}); "
                 f"„1” spus e {f(x['panta'], 2)} ± {x['panta_eroare']:.2f}; sus−jos {f(x['brut'])} pb (t {f(x['t_brut'])}), net {f(x['net'])}; luni pe plus {x['luni_plus'][0]}/{x['luni_plus'][1]}"
                 + (f"; între piețe {f(x['intre_piete']['cor'], 4)} (t {f(x['intre_piete']['t'])}), clasa întreagă {f(x['clasa_intreaga']['cor'], 3)} (t {f(x['clasa_intreaga']['t'])})" if x.get("intre_piete") else "")
                 + (f"; amestecat {f(x['control']['cor'], 4)}, |t| cel mult {x['control']['t_mare']:.1f}" if "control" in x else ""))
    return "\n".join(o)
