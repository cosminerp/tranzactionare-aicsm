"""Stratul 2: pe cine să credem acum. Două creiere, `legatura_scurta` (5, 15, 60 de minute) și `legatura_lunga` (240, 1440), fiecare cu rețeaua lui.

Ce intră: ce spun cele șase simțuri (media, abaterea, dacă au date proaspete) și situația clipei: cât se mișcă piața, spreadul, ora, clasa, vârsta datelor, cât a avut dreptate fiecare simț în
ultimele 7 și 30 de zile. Ce iese, pentru fiecare simț și orizont, e un logaritm l:
    c = e^l pentru simțurile care au ce spune, 0 pentru cele care tac (mască, nu un zero mincinos)
    media = a · Σ c·m;     greutățile de pe ecran g = c / Σ c (softmax);     abaterea ls = c₀ + d · ieșirea ei
Suma lui c nu e ținută la 1: dacă două simțuri știu lucruri diferite, părerile lor se adună, nu se mediază. Un simț nu e crezut niciodată pe dos (c ≥ 0).
Din fiecare părere se scoate întâi media ei din ultimele 30 de zile, pe clasa pieței (`centreaza`): un simț care zice de luni de zile SHORT la toate monedele a ținut minte o alunecare, nu știe ceva.
Apoi fiecare părere se desface în două (`desface_parerile`): cu cât e mai tare la piața aceasta decât la celelalte din clasa ei și ce spune despre clasa întreagă. Fiecare jumătate își câștigă singură
încrederea: că alege bine între monede se poate dovedi cu sute de rânduri pe zi, iar despre toată piața există o singură dovadă pe clipă. Puse la un loc, zgomotul celei de-a doua o îneca pe prima.

Cum învață, pe rând, ca la simțuri: abaterea; cât cântărește fiecare simț în general (socotit exact); când merită ascultat mai mult sau mai puțin (partea dreaptă a lui l, socotită exact din produsele
părere × situație); ce a rămas, un bloc liber. Învață numai din 1.07–14.10.2026, pe felii de timp: fiecare zi e judecată de un model care nu a văzut-o (nici pe vecinele ei, cât
orizontul cel mai lung și încă o zi, de amândouă părțile). Ultimul model, învățat din toate feliile, vorbește de la 15.10 încolo și pe viu."""
from __future__ import annotations

import numpy as np

from . import comun as C, examen as E, invatare as L, retea as R

NS = len(C.SIMTURI)
GENE = {**L.GENE, "straturi": [16, 6], "straturi_ls": [12, 6], "unitate": 0.3, "perechi": 0, "treceri": 3, "treceri_ls": 3, "felii": 7, "rar": 2, "desfacut": True}
C_MIN = 1e-3                                                 # sub atât, un simț nu mai e ascultat (dar nici întors pe dos)
L_LIM = (-8.0, 3.0)                                          # ln c: între „aproape deloc” și de douăzeci de ori
UNITATE_M = 0.02                                             # o părere obișnuită, în abateri
ZILE_DREPTATE = (7, 30)
ZILE_MEDIE = 10                                              # sub atâtea zile cu păreri, media lor nu se crede încă
MINIM_CLASA = 5                                              # sub atâtea piețe care vorbesc, nu există „clasa întreagă”


# ---------- cât a avut dreptate fiecare ----------
def tabel_dreptate(T, S) -> dict:
    """Pe zile UTC, pentru fiecare creier din S ([p, n, 5]), orizont și clasă, sumele din care se socotesc media părerilor și cât a avut dreptate:
    {"zile" [z], "sume" [z, p, 5, 4, 6]} cu Σ m·y, Σ m², Σ y², Σ m, Σ y, numărul (y = r0/s, oprit la ±12). T: t, r0, s și, dacă se știe, clasa [n] (altfel toate piețele la un loc).
    Aceeași funcție la istoric și pe viu; zilele se pot aduna una câte una (`lipeste_tabele`). O părere al cărei orizont nu s-a încheiat încă intră numai la media părerilor."""
    i, z = E._zi(T["t"])
    y = T["r0"] / np.where(T["s"] > 0, T["s"], np.nan)
    nc = len(C.CLASE)
    k = i * nc + (np.asarray(T["clasa"], int) if T.get("clasa") is not None else 0)
    o = np.zeros((len(z), len(S["m"]), C.H, nc, 6))
    for j in range(C.H):
        yy = np.clip(y[:, j], -12, 12).astype(float)
        e = np.isfinite(yy)
        for s in range(len(S["m"])):
            ok = S["ok"][s, :, j] != 0
            q = ok & e
            m, m2 = S["m"][s, q, j].astype(float), S["m"][s, ok, j].astype(float)
            for a, (r, x) in enumerate(((q, m * yy[q]), (q, m * m), (q, yy[q] ** 2), (ok, m2), (q, yy[q]), (ok, np.ones(len(m2))))):
                o[:, s, j, :, a] = np.bincount(k[r], x, len(z) * nc).reshape(len(z), nc)
    return {"zile": z, "sume": o}


def lipeste_tabele(A, B) -> dict:
    """Tabelul A cu zilele lui B puse peste (o zi din amândouă: rămâne a lui B)."""
    q = ~np.isin(A["zile"], B["zile"])
    z, s = np.concatenate([A["zile"][q], B["zile"]]), np.concatenate([A["sume"][q], B["sume"]])
    o = np.argsort(z)
    return {"zile": z[o], "sume": s[o]}


def _pe_zile(tabel):
    """(prima zi, sumele pe fiecare zi la rând, fără goluri [z, p, 5, 4, 6], media părerilor din ultimele 30 de zile dinaintea fiecăreia [z + 1, p, 5, 4]; NaN sub `ZILE_MEDIE` zile cu păreri)."""
    z = tabel["zile"]
    z0, n = int(z[0]), int(z[-1]) - int(z[0]) + 1
    S = np.zeros((n, *tabel["sume"].shape[1:]))
    S[z - z0] = tabel["sume"]
    cu = np.cumsum(np.concatenate([np.zeros((1, *S.shape[1:])), S]), 0)
    zi = np.cumsum(np.concatenate([np.zeros((1, *S.shape[1:4])), S[..., 5] > 0]), 0)
    a, b = np.arange(n + 1), np.maximum(np.arange(n + 1) - 30, 0)
    w, are = cu[a] - cu[b], zi[a] - zi[b]
    with np.errstate(divide="ignore", invalid="ignore"):
        return z0, S, np.where(are >= ZILE_MEDIE, w[..., 3] / w[..., 5], np.nan)


def centreaza(S, t, clasa, tabel, implicit=None) -> dict:
    """Părerile simțurilor fără media lor din ultimele 30 de zile întregi, pe clasa pieței. Cât timp nu sunt destule zile: `implicit` [p, 5, 4] (mediile ținute minte de model) sau nimic."""
    t, p = np.broadcast_to(np.asarray(t, np.int64), (S["m"].shape[1],)), len(S["m"])
    c = np.asarray(clasa, int)
    baza = np.zeros((p, C.H, len(C.CLASE))) if implicit is None else np.asarray(implicit, float)
    if tabel is None or not len(tabel["zile"]):
        med = np.moveaxis(baza[:, :, c], 2, 1)
    else:
        z0, _, M = _pe_zile(tabel)
        d = np.clip(t // C.ZI - z0, 0, len(M) - 1)
        x = np.moveaxis(M[d, :, :, c], 0, 1)                 # [p, n, 5]
        med = np.where(np.isfinite(x), x, np.moveaxis(baza[:, :, c], 2, 1))
    return {**S, "m": np.where(S["ok"] != 0, S["m"] - med, 0).astype("f4")}


def desface_parerile(S, t, clasa) -> dict:
    """{"m", "ok"} [2p, n, 5]: primele p = cu cât e părerea simțului mai tare la piața aceasta decât, în medie, la clasa ei în aceeași clipă; următoarele p = media aceea, adică ce spune el despre toată
    clasa. Unde vorbesc sub `MINIM_CLASA` piețe ale clasei, totul rămâne în prima jumătate. t [n] sau o singură clipă (pe viu: toate piețele). Suma jumătăților e chiar părerea."""
    p, n = S["m"].shape[:2]
    _, i = np.unique(np.broadcast_to(np.asarray(t, np.int64), (n,)) * 8 + np.asarray(clasa, np.int64), return_inverse=True)
    g = int(i.max()) + 1 if n else 0
    m, ok = np.zeros((2 * p, n, C.H), "f4"), np.zeros((2 * p, n, C.H), bool)
    for s in range(p):
        for j in range(C.H):
            q = S["ok"][s, :, j] != 0
            if q.any():
                k, x = np.bincount(i[q], minlength=g), S["m"][s, :, j]
                med = np.where(k >= MINIM_CLASA, np.bincount(i[q], x[q], g) / np.maximum(k, 1), 0).astype("f4")[i]
                m[s, :, j], ok[s, :, j] = np.where(q, x - med, 0), q
                ok[p + s, :, j] = q & (k >= MINIM_CLASA)[i]
                m[p + s, :, j] = np.where(ok[p + s, :, j], med, 0)
    return {"m": m, "ok": ok}


def dreptate_la(t, tabel) -> np.ndarray:
    """[n, p, 5, 2]: corelația fiecărui creier (fără media lui de până atunci) pe ultimele 7 și 30 de zile întregi ale căror urmări erau știute la t (ziua D se știe la sfârșitul ei + orizontul),
    în unități de 0,05, între ±3. Zilele lipsă trag spre 0."""
    t = np.asarray(t, np.int64)
    um, inv = np.unique(t, return_inverse=True)
    p = tabel["sume"].shape[1]
    o = np.zeros((len(um), p, C.H, 2), "f4")
    if not len(tabel["zile"]):
        return o[inv]
    z0, S, M = _pe_zile(tabel)
    n, mu = len(S), np.nan_to_num(M[:-1])
    a = np.stack([S[..., 0] - mu * S[..., 4], S[..., 1] - 2 * mu * S[..., 3] + mu * mu * S[..., 5], S[..., 2]], -1).sum(3)      # [zile, p, 5, 3], peste clase
    cu = np.cumsum(np.concatenate([np.zeros((1, p, C.H, 4)), np.concatenate([a, a[..., 1:2] > 0], -1)]), 0)
    for j in range(C.H):
        d = np.clip((um - C.H_S[j]) // C.ZI - z0, 0, n)      # câte zile din tabel sunt știute
        for k, w in enumerate(ZILE_DREPTATE):
            x = cu[d, :, j] - cu[np.maximum(d - w, 0), :, j]
            with np.errstate(divide="ignore", invalid="ignore"):
                r = np.where((x[..., 1] > 0) & (x[..., 2] > 0), x[..., 0] / np.sqrt(np.maximum(x[..., 1], 0) * x[..., 2]), 0.0)
            o[:, :, j, k] = np.clip(np.nan_to_num(r) / 0.05, -3, 3) * np.minimum(x[..., 3] / w, 1)
    return o[inv]


# ---------- situația clipei ----------
def _sua(t):
    """1 cât e deschisă bursa din New York (9:30–16:00, luni–vineri, cu ora de vară)."""
    from ..creiere.intrari import bursa_sua
    um, i = np.unique(np.asarray(t, np.int64), return_inverse=True)
    return np.array([float(bursa_sua(int(x))[0]) for x in um], "f4")[i]


def intrari(leg: str, t, clasa, s, beta, sf, S, drept=None, spread=None, varsta=None):
    """Situația clipei pentru rândurile date: (X [n, d] float32, NaN = nu se știe; nume; grup; nume pe românește). Aceeași funcție la istoric și pe viu.
      t [n] secunde; clasa [n] indici în comun.CLASE; s, beta, sf [n, 5]; S = {"m", "ls", "ok"} [6, n, 5]; drept [n, 6, 5, 2] din `dreptate_la`; spread [n] în pb; varsta [6, n] secunde."""
    h, n = list(C.LEGATURI[leg]), len(s)
    mij, t = h[len(h) // 2] if len(h) > 2 else h[0], np.broadcast_to(np.asarray(t, np.int64), (n,))
    ok = (S["ok"][:, :, h] != 0)
    m = np.where(ok, S["m"][:, :, h], 0.0)
    gol, col = np.full(n, np.nan, "f4"), []
    ln = lambda x: np.log(np.where(x > 0, x, np.nan))

    def pune(nume, grup, om, x):
        col.append((nume, grup, om, np.asarray(x, "f4")))
    cat = lambda j: {5: "5 minute", 15: "15 minute", 60: "o oră", 240: "4 ore", 1440: "o zi"}[C.ORIZONTURI[j]]
    ore = cat(mij)
    pune("ln_s", "clipa", f"cât se mișcă piața, de obicei, în {ore}", ln(s[:, mij]) + 5)
    pune("panta_s", "clipa", "cât se mișcă la 4 ore, față de 5 minute", ln(s[:, 3] / s[:, 0]) - 0.5 * np.log(48))
    pune("ln_sf", "clipa", f"cât se mișcă toată clasa în {ore}", ln(sf[:, mij]) + 5)
    pune("cu_clasa", "clipa", "cât din mișcare vine de la toată clasa", np.clip(beta[:, mij] * sf[:, mij] / s[:, mij], -3, 3))
    pune("ln_spread", "clipa", "cât e spreadul", gol if spread is None else ln(np.asarray(spread, float)))
    pune("spread_s", "clipa", f"spreadul, față de cât se mișcă piața în {ore}", gol if spread is None else ln(np.asarray(spread, float)) - ln(s[:, mij] * 1e4))
    zi = t % C.ZI / C.ZI * 2 * np.pi
    for nume, om, x in (("ora_sin", "prima sau a doua jumătate a zilei", np.sin(zi)), ("ora_cos", "mai aproape de miezul nopții sau de prânz", np.cos(zi)), ("ora_sin2", "în care sfert al zilei suntem", np.sin(2 * zi)),
                        ("ora_cos2", "la marginea sau la mijlocul sfertului", np.cos(2 * zi)), ("weekend", "e sâmbătă sau duminică", (t // C.ZI + 3) % 7 >= 5), ("sua", "bursa din New York e deschisă", _sua(t))):
        pune(nume, "ora", om, x)
    for c, om in enumerate(("piața e o monedă", "piața e o acțiune", "piața e o marfă", "piața e un indice")):
        pune(C.CLASE[c], "clasa", om, np.asarray(clasa) == c)
    for j, x in enumerate(h):
        suma, tot = np.abs(m[:, :, j].sum(0)), np.abs(m[:, :, j]).sum(0)
        pune(f"acord{C.ORIZONTURI[x]}", "simturi", f"cât se înțeleg simțurile între ele, pentru {cat(x)}", np.where(tot > 0, suma / np.maximum(tot, 1e-9), 0))
        pune(f"suma{C.ORIZONTURI[x]}", "simturi", f"cât de tare trag toate la un loc, pentru {cat(x)}", np.minimum(suma / UNITATE_M, 5))
    for i, nume in enumerate(C.SIMTURI):
        om = C.SIMTURI_OM[nume]
        a = ok[i].any(1)
        with np.errstate(divide="ignore", invalid="ignore"):
            abat = np.where(a, np.where(ok[i], S["ls"][i][:, h], 0).sum(1) / np.maximum(ok[i].sum(1), 1), np.nan)
        pune(f"are_{nume}", nume, f"{om}: are date proaspete", a)
        pune(f"tare_{nume}", nume, f"{om}: cât de tare e părerea", np.where(a, np.minimum(np.sqrt((m[i] ** 2).mean(1)) / UNITATE_M, 5), np.nan))
        pune(f"abat_{nume}", nume, f"{om}: cât de agitată crede că va fi piața", abat)
        pune(f"varsta_{nume}", nume, f"{om}: cât de vechi sunt datele", gol if varsta is None else np.log1p(np.maximum(np.asarray(varsta, float)[i], 0) / 60))
        for k, w in enumerate(ZILE_DREPTATE):
            pune(f"drept{w}_{nume}", nume, f"{om}: cât a avut dreptate în ultimele {w} de zile".replace("7 de", "7"), gol if drept is None else np.asarray(drept)[:, i, h, k].mean(1))
    return np.stack([c[3] for c in col], 1), [c[0] for c in col], [c[1] for c in col], [c[2] for c in col]


def _ale_cui(nume, grup, doua=False) -> list:
    """Pentru fiecare simț, coloanele care au voie să-i schimbe greutatea: situația comună și ale lui. Părerile despre clasa întreagă (`doua`) au numai greutatea generală: când să fie crezute nu se
    poate afla din vreo sută de zile cu câte o singură părere pe clipă."""
    return [[j for j, g in enumerate(grup) if g == s or g not in C.SIMTURI] for s in C.SIMTURI] + [[]] * (NS if doua else 0)


# ---------- porțile: cât trece din fiecare părere ----------
def _exp(l):
    c = np.exp(np.clip(l, *L_LIM))
    return c, c


def _prag(l):
    """Pentru îndoială: între 0 și 1."""
    c = 1 / (1 + np.exp(-np.clip(l, -8, 8)))
    return c, c * (1 - c)


class _Pareri(L._Date):
    """Rândurile unei învățături, plus părerile dintre care se alege: e [n, p, k] mediile, cu 0 unde lipsesc."""

    def __init__(self, I, Y, t, r, h, G, e):
        super().__init__(I, Y, t, r, h, G, None)
        self.e = e


def _invata_porti(A, V, G, samanta, cui, poarta, l0, drum=None) -> dict:
    """Abaterea; greutatea generală a fiecărei păreri; când se schimbă ea (partea dreaptă a lui l); blocul liber. A, V: `_Pareri`; cui: coloanele fiecărei păreri; poarta(l) → (c, panta lui);
    l0 = None: greutățile generale se socotesc; altfel pornesc de acolo."""
    k, p, d, zar = len(A.h), A.e.shape[1], len(A.I.a), np.random.default_rng(samanta)
    S, pe = int(G["seminte"]), min(len(A), int(G["randuri"])) // L._lot(A, G)
    pasi = [max(int(pe * G[c]), int(G["pasi_min"])) for c in ("treceri", "treceri_ls")]
    D = {"din": pasi} if drum is None else dict(drum)
    parte = [None, None] if drum is None else [a / b for a, b in zip(drum["oprit"], drum["din"])]
    BL = L.Bloc(zar, S, d, G["straturi_ls"], k, G["unitate_ls"], A.p0)
    A.repetat = L._repetate_ls(A)
    pl, x, ol = L._coboara(BL, A, V, G, pasi[1], zar, *L._abaterea(), parte[1])
    D["abaterea"] = D.get("abaterea") if x is None else x
    A.l = L._pe_toate(BL, pl, A)
    if V is not None:
        V.l = L._pe_toate(BL, pl, V)
    ad = len(G["straturi"])
    # greutatea generală a fiecărei păreri: încrederea se câștigă. Credința pornește de la zero, deci un simț fără dovezi nu e ascultat; unul calibrat, cu dovezi, ajunge pe la 1
    if l0 is None and poarta is _prag:
        x, D["ales0"], _ = L._exact(A, lambda z, q: [A.e[q, :, j] for j in range(k)], lambda z, q: 0.7 * A.e[q].sum(1), D.get("ales0"), (0.1, 0.3, 1.0))
        w = np.clip(0.7 + x, 0.05, 0.8)                      # nu mai sus: la 0,95 l abia mai mișcă încrederea și nu s-ar mai învăța când să scadă
        l0 = np.log(w / (1 - w)).astype("f4")
    elif l0 is None:
        x, D["ales0"], D["greutati_afara"] = L._exact(A, lambda z, q: [A.e[q, :, j] for j in range(k)], None, D.get("ales0"), (0.3, 1.0, 3.0), nota=True, prudent=False)
        l0 = np.log(np.clip(x, C_MIN, 3.0)).astype("f4")
    # când: l = l0 + z·D, din produsele părere × situație. Al doilea pas, cu panta de la primul, numai dacă primul a adus ceva limpede
    M, vii = np.zeros((d, p * k), "f4"), [s for s in range(p) if (A.e[:, s] != 0).any()]
    lg = lambda z: l0 + L._drept(z, M, ad).reshape(len(z), p, k)
    for pas in range(2):
        if pas and D["cand_afara0"][1] < 3:
            break
        def produse(z, q):
            u = A.e[q] * poarta(lg(z))[1]
            return [np.concatenate([u[:, s, j:j + 1] * z[:, cui[s]] for s in vii], 1) for j in range(k)]
        # se alege o dată; la încredere (între 0 și 1) l trebuie să se miște cu câteva unități ca să treacă de la „cred” la „nu cred”
        x, D["ales_cand"], f = L._exact(A, produse, lambda z, q: (A.e[q] * poarta(lg(z))[0]).sum(1), D.get("ales_cand"), (0.1, 0.3, 1.0) if poarta is _exp else (0.5, 1.5, 5.0), (0.7, 0.97), 6, True, False)
        D[f"cand_afara{pas}"] = f
        if f[0] <= 0:                                        # pe bucățile lăsate afară nu mai aduce nimic: nu se face pasul
            break
        D["pasi_cand"] = pas + 1
        N, i = M.reshape(d, p, k).copy(), 0
        for s in vii:
            N[cui[s], s] += x[i:i + len(cui[s])]
            i += len(cui[s])
        M = N.reshape(d, p * k)
    A.repetat = np.full(d, max(float(np.median(A.rep)), 1.0))      # la produsele părere × situație, în medie pe toate
    # ce a rămas
    BM = L.Bloc(zar, S, d, G["straturi"], p * k, G["unitate"], 0.0)
    if drum is not None and drum["oprit"][0] == 0:
        pm, om = BM.p * 0, 0
    else:
        def panta(A, q, z, y, w, x):
            v, e = np.exp(-2 * A.l[q])[:, None] * A.kv, A.e[q][:, None]                # [n, 1, p, k]
            c, dc = poarta(lg(z)[:, None] + x.reshape(len(z), S, p, k))
            r = y[:, None] - (c * e).sum(2)
            return ((-(A.nu + 1) * w[:, None] * v * r / (A.nu + r * r * v))[:, :, None] * e * dc).reshape(len(z), S, p * k)

        def nota(V, z, y, bun, x):
            m1, m0 = ((V.e * poarta(l)[0]).sum(1) for l in (lg(z) + x.reshape(len(z), p, k), lg(z)))
            return float((np.where(bun, L.pierdere(m0, V.l, y, V.nu, V.kv) - L.pierdere(m1, V.l, y, V.nu, V.kv), 0).mean(0) * V.gh).sum()) * 1e6
        cred = BM.credinta
        BM.credinta = lambda gh, u: cred(np.tile(gh, p), np.tile(u, p))      # fiecare ieșire ține de orizontul ei
        pm, x, om = L._coboara(BM, A, V, G, pasi[0], zar, panta, nota, parte[0])
        D["liberul"] = D.get("liberul") if x is None else x
    BM.p[:], BL.p[:] = pm, pl
    if drum is None:
        D["oprit"] = [om, ol]
    return {"liniar": M, "l0": l0, "perechi": [], "produse": np.zeros((0, p * k), "f4"), "retele": [(BM.retele(s), BL.retele(s)) for s in range(S)], "drum": D}


def _retele(M) -> list:
    """Semințele, lipite în rețele întregi: ieșirile sunt l pe [părere, orizont], apoi ln(scara)."""
    p1, o = M["l0"].size, []
    for s in range(len(M["retele"])):
        N = L._lipeste(M, s, {"drept": np.ones(p1), "perechi": np.ones(p1), "liber": np.ones(p1)})
        N[-1] = (N[-1][0], np.concatenate([N[-1][1][:p1] + M["l0"].reshape(-1), N[-1][1][p1:]]).astype("f4"))
        o.append(N)
    return o


# ---------- mersul înainte ----------
def aplica(P, X, S, poarta=_exp):
    """Partea `P` a unei legături pe rândurile X, cu ce au spus simțurile S = {"m", "ok"} [p, n, 5] → (m, ls, ok [n, k], greutățile [p, n, k])."""
    h, p, n = P["h"], len(S["m"]), len(X)
    k = len(h)
    y = R.brut(P, X)
    c = np.where(S["ok"][:, :, h] != 0, poarta(y[:, :p * k].reshape(n, p, k).transpose(1, 0, 2))[0], 0.0)
    m = P["a"] * (c * S["m"][:, :, h]).sum(0) + P["b"]
    tot = c.sum(0)
    return m, np.clip(P["c"] + P["d"] * y[:, p * k:], *R.LS_LIM), tot > 0, c / np.maximum(tot, 1e-9)


def _pe_simturi(g):
    """Greutățile celor două jumătăți ale fiecărui simț, la un loc: cât e ascultat simțul."""
    return g[:NS] + g[NS:] if len(g) == 2 * NS else g


def _intra(S, t, clasa, desfacut) -> tuple:
    """(părerile, ok) în forma în care le cântărește legătura: desfăcute sau întregi."""
    S = desface_parerile(S, t, clasa) if desfacut else S
    return S["m"], S["ok"]


def calculeaza(Cr, X, S, t, clasa) -> dict:
    """O legătură întreagă: {"m", "ls", "ok" [n, 5], "greutati" [6, n, 5]}, cu ok = 0 la orizonturile care nu sunt ale ei. S: părerile simțurilor, fără media lor (`centreaza`)."""
    P, n = Cr["parti"]["greutati"], len(X)
    o = {"m": np.zeros((n, C.H), "f4"), "ls": np.zeros((n, C.H), "f4"), "ok": np.zeros((n, C.H), bool), "greutati": np.zeros((NS, n, C.H), "f4")}
    h = P["h"]
    m, ok = _intra(S, t, clasa, len(P["iesiri"]) == (2 * NS + 1) * len(h))
    m, ls, ok, g = aplica(P, X, {"m": m, "ok": ok})
    g = _pe_simturi(g)
    o["m"][:, h], o["ls"][:, h], o["ok"][:, h], o["greutati"][:, :, h] = np.where(ok, m, 0), np.where(ok, ls, 0), ok, g
    return o


# ---------- datele ----------
def aduna_simturile(T, dosar_iesiri, de_la, pana_la, nume=C.SIMTURI, **kw) -> dict:
    """Ce a spus fiecare simț pe rândurile lui T: {"m", "ls" float32, "ok" bool} [6, n, 5]. Un simț fără fișiere tace peste tot."""
    n = len(T["t"])
    S = {"m": np.zeros((len(nume), n, C.H), "f4"), "ls": np.zeros((len(nume), n, C.H), "f4"), "ok": np.zeros((len(nume), n, C.H), bool)}
    for i, x in enumerate(nume):
        O = C.citeste_iesiri(dosar_iesiri, x, de_la, pana_la, **kw)
        if len(O["t"]):
            j = C.aliniaza(T["t"], T["piata"], O["t"], O["piata"])
            q = j >= 0
            for c in S:
                S[c][i, q] = O[c][j[q]]
    return S


def pregateste(leg: str, dosar_tinte, dosar_iesiri, clasa, de_la=C.T_ALEGERE, pana_la=C.T_PROBA, spread=None, scoase=(), **kw) -> dict:
    """Tot ce trebuie unei legături, pe [de_la, pana_la): țintele, ce au spus simțurile și situația clipei. spread: pb, câte unul pe piață. scoase: simțuri lăsate afară (tac peste tot).
    Citește și 45 de zile dinainte, numai pentru „cât a avut dreptate fiecare”."""
    T = C.citeste_tinte(dosar_tinte, de_la - 45 * C.ZI, pana_la, ("r0", "r1", "s", "beta", "sf"), **kw)
    S = aduna_simturile(T, dosar_iesiri, de_la - 45 * C.ZI, pana_la, **kw)
    for x in scoase:
        S["ok"][C.SIMTURI.index(x)] = False
    tabel = tabel_dreptate({**T, "clasa": np.asarray(clasa)[T["piata"]]}, S)
    a = int(np.searchsorted(T["t"], de_la))
    T = {k: v[a:] if k != "orizonturi" else v for k, v in T.items()}
    cl = np.asarray(clasa)[T["piata"]]
    S = centreaza({k: v[:, a:] for k, v in S.items()}, T["t"], cl, tabel)
    X, nume, grup, om = intrari(leg, T["t"], cl, T["s"], T["beta"], T["sf"], S, dreptate_la(T["t"], tabel), None if spread is None else np.asarray(spread, float)[T["piata"]])
    return {"leg": leg, "T": T, "S": S, "X": X, "nume": nume, "grup": grup, "om": om, "tabel": tabel, "clasa": np.asarray(clasa)}


# ---------- învățatul, pe felii de timp ----------
def felii(t, cate) -> list:
    """[(de la, până la)]: `cate` felii de zile întregi, la rând."""
    z = np.unique(np.asarray(t) // C.ZI)
    return [(int(x[0]) * C.ZI, int(x[-1] + 1) * C.ZI) for x in np.array_split(z, cate)]


def _departe(t, a, b, h):
    """Rândurile ale căror ținte nu ating [a, b) și nici nu sunt atinse de el, cu o pauză de o zi."""
    g = int(C.H_S[h[-1]]) + L.PAUZA_S
    return (t < a - g) | (t >= b + g)


def invata_pe_felii(X, Y, t, piata, pareri, ok, h, cui, G, poarta=_exp, l0=None, zar=0, spune=None, pana_la=C.T_HOTARARE) -> dict:
    """Învață din rândurile dinainte de `pana_la`. Fiecare felie de timp e judecată de un model care nu a văzut-o; opririle se aleg pe felia următoare, calibrarea din celelalte felii.
    pareri, ok [p, n, 5]. → {"m", "ls", "greutati" [p, n, k]} (numai pe rândurile învățate, fiecare din modelul care nu l-a văzut), "parte": modelul întreg, calibrat, "pasi"}."""
    r = np.flatnonzero(t < pana_la)
    Y, k, p, rar = Y[:len(r)], len(h), len(pareri), int(G.get("rar", 1))
    # la învățat ajunge un rând din `rar` (alte sferturi de oră la fiecare piață): țintele vecinilor sunt aproape aceleași; de judecat se judecă toate
    ia = np.isfinite(Y[:, h]).any(1) & ((t[r] // C.PAS_S + np.asarray(piata)[:len(r)]) % rar == 0)
    G = {**G, "pas_s": C.PAS_S * rar}
    e = np.where(ok[:, :len(r)][:, :, h] != 0, pareri[:, :len(r)][:, :, h], 0).transpose(1, 0, 2).astype("f4")
    F = felii(t[r], int(G["felii"]))
    m, l, g = np.full((len(r), k), np.nan, "f4"), np.full((len(r), k), np.nan, "f4"), np.zeros((p, len(r), k), "f4")
    pasi, drum = [], []

    def un_model(ra, rv, zz, drum=None):
        med, ab = L.norme(X, None, ra)
        I = L.Intrari(X, None, med, ab)
        A = _Pareri(I, Y, t, ra, h, G, e[ra])
        V = None if rv is None else _Pareri(I, Y, t, rv, h, G, e[rv])
        M = _invata_porti(A, V, G, zz, cui, poarta, l0, drum)
        return M, R.parte([str(j) for j in range(X.shape[1])], [""] * X.shape[1], med, ab, _retele(M), h, iesiri=[str(j) for j in range(p * k + k)])
    for i, (a, b) in enumerate(F):
        c, d = F[(i + 1) % len(F)]
        ra = np.flatnonzero(_departe(t[r], a, b, h) & _departe(t[r], c, d, h) & ia)
        rv = np.flatnonzero((t[r] >= c) & (t[r] < d) & _departe(t[r], a, b, h) & ia)
        rv = rv if len(rv) <= 300_000 else np.sort(np.random.default_rng(i).choice(rv, 300_000, replace=False))
        j = np.flatnonzero((t[r] >= a) & (t[r] < b))
        M, P = un_model(ra, rv, [zar, i])
        u, v, _, w = aplica(P, X[j], {"m": pareri[:, j], "ok": ok[:, j]}, poarta)
        m[j], l[j], g[:, j] = u, v, w
        drum.append(M["drum"])
        pasi.append({"de_la": a, "pana_la": b, "randuri": len(ra), "drum": M["drum"], "greutati": np.round(np.exp(M["l0"]) if poarta is _exp else M["l0"], 3).tolist()})
        if spune:
            x = M["drum"]
            spune(f"  felia {i + 1}/{len(F)}: {len(ra)} rânduri; în general {x.get('greutati_afara')}, „când” {[x.get(f'cand_afara{u}') for u in range(2)]}, liber {x.get('liberul')}, oprit {x['oprit']} din {x['din']}")
    # calibrarea fiecărei felii, din celelalte
    y, zi = Y[:, h], np.unique(t[r] // C.ZI, return_inverse=True)[1]
    ls = np.empty_like(l)

    def calibrare(q):
        o = {"a": np.ones(k), "b": np.zeros(k), "c": np.zeros(k), "d": np.ones(k), "t": np.zeros(k)}
        for j in range(k):
            x = q[np.isfinite(y[q, j]) & np.isfinite(m[q, j])]
            o["c"][j], o["d"][j] = L._indreptare(l[x, j], y[x, j])
            v = np.exp(-2 * np.clip(o["c"][j] + o["d"][j] * l[x, j].astype(float), *R.LS_LIM))
            u = m[x, j].astype(float)
            med = u.mean() if poarta is _exp else 0.0
            a, o["t"][j] = L._strange(L._fara_trecut(u[:, None], t[r][x])[:, 0] if poarta is _exp else u, np.clip(y[x, j], -12, 12).astype(float), v, np.unique(zi[x], return_inverse=True)[1])
            o["a"][j] = max(a if poarta is _exp else min(a, 1.0), L.A_MIN)
            o["b"][j] = -o["a"][j] * med
        return o
    m0 = m.copy()
    for i, (a, b) in enumerate(F):
        q = (t[r] >= a) & (t[r] < b)
        o = calibrare(np.flatnonzero(_departe(t[r], a, b, h)))
        m0[q], ls[q] = o["a"] * m[q] + o["b"], np.clip(o["c"] + o["d"] * l[q], *R.LS_LIM)
        pasi[i]["a"], pasi[i]["t"] = np.round(o["a"], 2).tolist(), np.round(o["t"], 1).tolist()
    # modelul întreg: din toate rândurile; blocurile învățate pe pantă fac atâția pași cât au făcut, în mijloc, feliile (ce se socotește exact se alege din nou, singur)
    dr = {"din": drum[0]["din"], "oprit": [int(np.median([x["oprit"][u] / x["din"][u] for x in drum]) * drum[0]["din"][u]) for u in (0, 1)]}
    M, P = un_model(np.flatnonzero(ia), None, [zar, 99], dr)
    o = calibrare(np.arange(len(r)))
    P.update({u: np.asarray(o[u], "f4") for u in ("a", "b", "c", "d")})
    return {"m": m0, "ls": ls, "greutati": g, "parte": P, "pasi": pasi, "calibrare": {u: np.round(v, 3).tolist() for u, v in o.items()}}


def simplele(S) -> dict:
    """Cu cine se compară o legătură: media simplă a simțurilor care au ce spune."""
    ok = S["ok"] != 0
    n = np.maximum(ok.sum(0), 1)
    return {"m": np.where(ok, S["m"], 0).sum(0) / n, "ls": np.where(ok, S["ls"], 0).sum(0) / n, "ok": ok.any(0)}


def legatura(leg: str, dosar_tinte, dosar_iesiri, clasa, gene=None, spread=None, model=None, scrie=True, zar=0, cost_pb=E.COST_PB, incercari=1, pe_rand=False, spune=print, perioade=("alegere",), date=None, dosar_scris=None, **meta) -> dict:
    """O legătură întreagă: învață pe felii din 1.07–14.10, dă examenul (față de cel mai bun simț singur și de media simplă), scrie ieșirile și creierul.
    Scrie în `<dosar_iesiri>/<leg>` ce spune modelul întreg de la 15.10 încolo, iar în `<leg>_x` ce au spus modelele feliilor pe 1.07–14.10: nu au văzut rândul, dar au văzut zile de după el
    (bun pentru învățat mai departe, nu pentru o socoteală cinstită a câștigului); dosar_scris: în alt loc decât `dosar_iesiri`. pe_rand=True: și cât slăbește fără fiecare simț (de șase ori mai lung)."""
    G, h = {**GENE, **(gene or {})}, list(C.LEGATURI[leg])
    D = date or pregateste(leg, dosar_tinte, dosar_iesiri, clasa, spread=spread)
    T, S, t = D["T"], D["S"], D["T"]["t"]
    y = (T["r0"] / np.where(T["s"] > 0, T["s"], np.nan)).astype("f4")
    cl, doua = D["clasa"][T["piata"]], bool(G["desfacut"])
    A = invata_pe_felii(D["X"], y, t, T["piata"], *_intra(S, t, cl, doua), h, _ale_cui(D["nume"], D["grup"], doua), G, zar=zar, spune=spune)
    P = A["parte"]
    P.update({"intrari": D["nume"], "grup": D["grup"], "om": D["om"], "iesiri": [f"{x}{y}@{C.ORIZONTURI[j]}" for y in ("", "/clasa")[:1 + doua] for x in C.SIMTURI for j in h] + [f"ls{C.ORIZONTURI[j]}" for j in h]})
    medii = np.nan_to_num(_pe_zile(D["tabel"])[2][-1])       # părerea obișnuită a fiecărui simț în ultimele 30 de zile: de aici pornește viul
    Cr = R.creier(leg, "legatura", {"greutati": P}, medii=np.round(medii, 6).tolist(), gene=G, de_la=int(t[0]), zile=len(np.unique(t[:len(A["m"])] // C.ZI)), pasi=A["pasi"], calibrare=A["calibrare"], incercari=int(incercari), zar=int(zar), **meta)
    n1, n = len(A["m"]), len(t)
    O = {"t": t, "piata": T["piata"], "m": np.zeros((n, C.H), "f4"), "ls": np.zeros((n, C.H), "f4"), "ok": np.zeros((n, C.H), bool)}
    O["m"][:n1, h], O["ls"][:n1, h] = A["m"], A["ls"]
    O["ok"][:n1, h] = np.isfinite(A["m"]) & np.isfinite(A["ls"]) & (S["ok"][:, :n1][:, :, h] != 0).any(0)
    gr = np.zeros((NS, n, C.H), "f4")
    gr[:, :n1, h] = _pe_simturi(A["greutati"])
    if n > n1:
        x = calculeaza(Cr, D["X"][n1:], {k: v[:, n1:] for k, v in S.items()}, t[n1:], cl[n1:])
        for c in ("m", "ls", "ok"):
            O[c][n1:] = x[c]
        gr[:, n1:] = x["greutati"]
    O["m"], O["ls"] = np.where(O["ok"], O["m"], 0), np.where(O["ok"], O["ls"], 0)
    ex = examen(D, O, h, cost_pb, perioade, zar)
    if spune:
        for p, x in ex.items():
            spune(E.raport(x["ea"], f"{leg}, {p}"))
            for c, v in x["fata_de"].items():
                spune(f"  față de {c}: " + "; ".join(f"{o} min: scor {a['scor'][0]:+.1f} (t {a['scor'][1]:.1f}), sus−jos {a['brut'][0]:+.1f} pb (t {a['brut'][1]:.1f})" for o, a in v.items()))
    if pe_rand:
        q = slice(0, n1)
        Tq = {k: v[q] if k != "orizonturi" else v for k, v in T.items()}
        baza = {k: v[q] for k, v in O.items() if k in ("t", "piata")}
        G2 = {**G, "felii": min(int(G["felii"]), 4), "seminte": 2, "treceri": 1, "treceri_ls": 1}      # aceleași gene scurtate pentru toate, și pentru „cu toate”: comparația rămâne dreaptă

        def fara(x):
            S2, tab = {**S, "ok": S["ok"].copy()}, D["tabel"]
            if x is not None:
                S2["ok"][C.SIMTURI.index(x)] = False
                tab = {**tab, "sume": tab["sume"] * (np.arange(NS) != C.SIMTURI.index(x))[None, :, None, None, None]}
            X2, nume, grup, _ = intrari(leg, t, cl, T["s"], T["beta"], T["sf"], S2, dreptate_la(t, tab), None if spread is None else np.asarray(spread, float)[T["piata"]])
            B = invata_pe_felii(X2, y, t, T["piata"], *_intra(S2, t, cl, doua), h, _ale_cui(nume, grup, doua), G2, zar=zar)
            o = {**baza, "m": np.zeros((n1, C.H), "f4"), "ls": np.zeros((n1, C.H), "f4"), "ok": np.zeros((n1, C.H), bool)}
            o["m"][:, h], o["ls"][:, h], o["ok"][:, h] = np.nan_to_num(B["m"]), np.nan_to_num(B["ls"]), np.isfinite(B["m"]) & (S2["ok"][:, :n1][:, :, h] != 0).any(0)
            return o
        au = [x for i, x in enumerate(C.SIMTURI) if S["ok"][i, :n1][:, h].any()]
        ex["pe_rand"] = E.scoate_pe_rand(Tq, fara, au, cost_pb if np.ndim(cost_pb) == 0 else np.asarray(cost_pb)[Tq["piata"]], h)
        if spune:
            for x, v in ex["pe_rand"].items():
                spune(f"  fără {C.SIMTURI_OM[x]}: " + "; ".join(f"{o} min: pierde {a['scor'][0]:+.2f} la scor (t {a['scor'][1]:.1f})" for o, a in v.items()))
    Cr["meta"]["examen"] = {p: x for p, x in ex.items()}
    if scrie:
        for nume, q, vazut in ((leg + "_x", slice(0, n1), None), (leg, slice(n1, n), C.T_HOTARARE)):
            if n > n1 or nume.endswith("_x"):
                C.scrie_iesiri(dosar_scris or dosar_iesiri, nume, **{k: v[q] for k, v in O.items()}, invatat_pana=O["t"][q] if vazut is None else vazut, incrucisat=vazut is None, incercari=int(incercari))
        if model is not None:
            R.salveaza(model, Cr)
    return {"creier": Cr, "iesiri": O, "greutati": gr, "examen": ex, "pasi": A["pasi"], "date": D}


def examen(D, O, h, cost_pb, perioade, zar) -> dict:
    """Pentru fiecare perioadă: examenul ei și comparația, în pereche pe zile, cu media simplă și cu cel mai bun simț singur (ales pe chiar perioada aceea: avantajul e al lui)."""
    T, S, ex = D["T"], D["S"], {}
    for p in perioade:
        a, b = np.searchsorted(T["t"], C.PERIOADE[p])
        if b - a < 1000:
            continue
        Tq = {k: v[a:b] if k != "orizonturi" else v for k, v in T.items()}
        Oq, Sq = {k: v[a:b] for k, v in O.items()}, {k: v[:, a:b] for k, v in S.items()}
        cost = cost_pb if np.ndim(cost_pb) == 0 else np.asarray(cost_pb)[Tq["piata"]]
        baza = {"t": Tq["t"], "piata": Tq["piata"]}
        ex[p] = {"ea": E.examineaza(Tq, Oq, D["clasa"], cost, h, zar=zar), "fata_de": {"media simplă": E.compara(Tq, Oq, {**baza, **simplele(Sq)}, cost, h)}}
        singure = {}
        for i, x in enumerate(C.SIMTURI):
            if Sq["ok"][i][:, h].any():
                singure[x] = E.compara(Tq, Oq, {**baza, **{k: v[i] for k, v in Sq.items()}}, cost, h)
        if singure:
            bun = min(singure, key=lambda x: np.mean([v["scor"][0] for v in singure[x].values()]))
            ex[p]["fata_de"][f"cel mai bun simț singur ({C.SIMTURI_OM[bun]})"] = singure[bun]
            ex[p]["singure"] = singure
    return ex


# ---------- pe viu ----------
def pas(modele: dict, S: dict, c) -> dict:
    """Stratul 2 întreg, un minut, pe toate piețele: S = ce au spus simțurile acum {"m", "ls", "ok"} [6, M, 5]; c = clipa (`c.t, c.clasa, c.s, c.beta, c.sf`, și, dacă sunt, `c.spread` [M],
    `c.varsta` [6, M], `c.dreptate` = tabelul din `tabel_dreptate`, strâns din ieșirile vii, cu `clasa` la fiecare rând). Numai pentru creierele care au model:
      legătura   {"m", "ls", "ok" [M, 5], "greutati" [6, M, 5], "X" [M, d], "incredere" [M, 5]}: m e ce spune ea, înainte de îndoială; încrederea, separat (None fără îndoială)
      indoiala   {"m", "ls", "ok", "incredere" [M, 5], "X" [M, d]}: capătul stratului 2; aici m e deja înmulțit cu încrederea, iar abaterea e socotită din nou"""
    from . import indoiala as I
    o, tab = {}, getattr(c, "dreptate", None)
    for leg in C.LEGATURI:
        if leg in modele:
            dr = None if tab is None else np.repeat(dreptate_la([c.t], tab), len(c.s), 0)
            Sc = centreaza(S, c.t, c.clasa, tab, modele[leg]["meta"].get("medii"))
            X, nume, _, _ = intrari(leg, c.t, c.clasa, c.s, c.beta, c.sf, Sc, dr, getattr(c, "spread", None), getattr(c, "varsta", None))
            if nume != modele[leg]["parti"]["greutati"]["intrari"]:
                raise ValueError(f"{leg}: creierul a fost făcut pentru alte intrări")
            o[leg] = {**calculeaza(modele[leg], X, Sc, c.t, c.clasa), "X": X, "incredere": None}
    if o and I.ID in modele:
        d = I.pas(modele, Sc, o, c)
        for leg in o:
            o[leg]["incredere"] = d["incredere"]
        o[I.ID] = d
    return o


def _valori() -> dict:
    """Cum se scrie pe ecran numărul fiecărei intrări, la legături („greutati”) și la îndoială („incredere”); formele, în VIU.md."""
    fix = {"ln_s": ["exp", 0.6738, "%"], "panta_s": ["exp", 1, "ori"], "ln_sf": ["exp", 0.6738, "%"], "cu_clasa": ["lin", 100, "%"], "ln_spread": ["exp", 0.01, "%"], "spread_s": ["exp", 100, "%"],
           **{f"ora_{x}": ["ora"] for x in ("sin", "cos", "sin2", "cos2")}, **{x: ["da_nu"] for x in ("weekend", "sua", *C.CLASE)}}
    fel = {"acord": ["lin", 100, "%"], "suma": ["lin", 100 * UNITATE_M, "%"], "tare": ["lin", 100 * UNITATE_M, "%"], "are": ["da_nu"], "abat": ["exp", 1, "ori"], "varsta": ["ln1p", 1, "minute"],
           "drept7": ["lin", 5, "%"], "drept30": ["lin", 5, "%"], "cate": ["lin", 1, "simțuri"]}
    L1 = {**fix, **{f"{a}{h}": fel[a] for a in ("acord", "suma") for h in C.ORIZONTURI}, **{f"{a}_{x}": fel[a] for a in ("are", "tare", "abat", "varsta", "drept7", "drept30") for x in C.SIMTURI}}
    return {"greutati": L1, "incredere": {**fix, **{f"{a}{h}": fel[a] for a in ("tare", "abat", "acord", "cate") for h in C.ORIZONTURI}, **{f"{a}_{h}": fel[a] for a in ("drept7", "drept30") for h in C.ORIZONTURI}}}


VALORI = _valori()
