"""Rețelele creierelor, în numpy curat: calcul (același la antrenare și pe viu), antrenare (Adam), păstrare în .npz.

Un creier răspunde, pentru fiecare piață și parte, la trei întrebări despre fiecare braț k:
  rata     câți USD s-ar umple pe minut dintr-un ordin de `q_usd` (învățată ca numărătoare: valurile sunt rare, dar se văd bine);
  câștigul cât aduce un USD umplut, după comision și ieșire, în pb (învățat numai din umpleri; e mult zgomot, deci rețeaua lui e ținută din scurt);
  suma     câți USD are o umplere, când vine (de obicei mult sub `q_usd`: un ordin mai mare decât valurile pieței ocupă plafonul degeaba).
Valoarea brațului = rata × câștigul, în USD pe minut. Se stă cu brațul cel mai valoros dacă valoarea lui e pe plus.
Fiecare răspuns e media mai multor semințe (rețele pornite din puncte diferite). Un „sfat” e un creier făcut din alte creiere (câmpul `membri`): răspunsul lui e media lor."""
from __future__ import annotations

import json

import numpy as np

from . import intrari as I

VERSIUNE = 1
K = len(I.BRATE)
TAIE = 5.0                                                   # intrările normalizate se opresc la ±5 abateri
RETELE = ("rata", "castig", "suma")
TRECERI_COPIL = 0.5                                          # un copil pornește de la ce știe părintele: îi ajung jumătate din treceri
LOT = {"rata": 2048, "castig": 1024, "suma": 1024}          # rânduri pe pas; la rată, loturile mari lăsau rețeaua pe jumătate învățată
ZILE_PIATA = 7                                               # creierul stă numai pe piețe cu cel puțin atâtea zile în ce a învățat
CASTIG_PB = 100.0                                            # unitatea ieșirii „câștig”


# ---------- calculul ----------
def _treci(W, x):
    """W = [(matrice, prag), ...]; straturile ascunse cu tanh, ultimul liniar."""
    for w, b in W[:-1]:
        x = np.tanh(x @ w + b)
    w, b = W[-1]
    return x @ w + b


def normalizeaza(model, X):
    x = np.asarray(X)[..., model["ix"]].astype("f4")
    return np.clip((x - model["med"]) / model["ab"], -TAIE, TAIE)


def valori(model, X):
    """X [..., D] → (valoarea USD/minut, rata USD/minut, câștigul pb, suma USD a unei umpleri), fiecare [..., K]."""
    forma, X = np.shape(X)[:-1], np.reshape(X, (-1, np.shape(X)[-1]))
    membri = model.get("membri") or [model]
    s = [0.0, 0.0, 0.0]
    for m in membri:
        x = normalizeaza(m, X)
        for i, ce in enumerate(RETELE):
            s[i] = s[i] + sum(_treci(W, x) for W in m[ce]) / (len(m[ce]) * len(membri))
    g, e, u = s
    r, e, u = model["q_usd"] * np.exp(np.clip(g, -20.0, 1.5)), e * CASTIG_PB, model["q_usd"] * np.exp(np.clip(u, -6.0, 1.0))
    return tuple(a.reshape(*forma, K) for a in (r * e * 1e-4, r, e, u))


def calculeaza(model, X, piete=None):
    """Hotărârea, pentru X [..., D] (de obicei [piețe, 2, D]). piete: numele piețelor, câte unul pentru fiecare rând al primei dimensiuni; pe o piață din care creierul nu a învățat nu se stă.
    Întoarce trei matrice de forma X fără ultima dimensiune:
      k     indicele brațului ales în intrari.BRATE, −1 = nu stăm;
      pret  cât valorează, pe minut, primul USD pus la brațul acela (USD pe USD; 0 unde nu stăm);
      suma  suma obișnuită a unei umpleri, USD: un ordin de q USD valorează pret · suma · (1 − e^(−q/suma)).
    Din ele `imparte` face mărimea ordinelor sub plafonul pe parte."""
    v, _r, _e, u = valori(model, X)
    k = v.argmax(-1)
    ia = lambda a: np.take_along_axis(a, k[..., None], -1)[..., 0]
    v, u = ia(v), ia(u)
    sta = v > 0
    if piete is not None and model.get("piete") is not None:
        sta &= np.isin(np.asarray(piete, str), model["piete"]).reshape(-1, *[1] * (k.ndim - 1))
    return np.where(sta, k, -1), np.where(sta, v / u, 0.0), u


def imparte(pret, suma, loc, plafon, minim=10.0):
    """Mărimea ordinelor de intrare pe o singură parte, USD. pret, suma: din `calculeaza` (pe piețe); loc [piețe]: cel mult cât încape pe fiecare (0 unde nu avem voie);
    plafon: cât mai încape pe partea aceasta în total (plafonul minus stocul ținut). Ultimul USD valorează la fel peste tot; sub `minim` nu se pune ordin."""
    a, u, q0 = np.asarray(pret, float), np.asarray(suma, float), np.asarray(loc, float)
    da = (a > 0) & (q0 >= minim)
    q = np.where(da, q0, 0.0)
    if not da.any() or plafon < minim:
        return np.zeros_like(q)
    if q.sum() > plafon:
        la = np.log(np.where(da, a, 1.0))
        jos, sus = la[da].max() - 60, la[da].max()
        for _ in range(40):
            mu = 0.5 * (jos + sus)
            if np.clip(u * (la - mu), 0, q)[da].sum() > plafon:
                jos = mu
            else:
                sus = mu
        q = np.where(da, np.clip(u * (la - sus), 0, q), 0.0)
    return np.where(q >= minim, q, 0.0)


# ---------- nașterea ----------
def retea_noua(g, intrari, straturi, iesiri, prag):
    """Greutăți mici la întâmplare; ultimul strat pornește de la zero, deci creierul nou-născut spune întâi numai media (`prag`)."""
    d, W = [intrari, *straturi, iesiri], []
    for a, b in zip(d[:-1], d[1:]):
        W.append([(g.standard_normal((a, b)) / np.sqrt(a)).astype("f4"), np.zeros(b, "f4")])
    W[-1][0] *= 0.0
    W[-1][1] = np.asarray(prag, "f4").copy()
    return W


def mosteneste(W_nou, W_parinte, ix_nou, ix_parinte):
    """Copiază din părinte tot ce se potrivește: intrările comune (după număr), neuronii comuni, straturile comune."""
    if len(W_nou) != len(W_parinte):
        return W_nou
    poz = {v: i for i, v in enumerate(ix_parinte)}
    for n, ((w, b), (wp, bp)) in enumerate(zip(W_nou, W_parinte)):
        c = min(w.shape[1], wp.shape[1])
        if n == 0:
            w[:, :c] *= 0.3                                  # intrările noi intră încet
            for i, v in enumerate(ix_nou):
                if v in poz:
                    w[i, :c] = wp[poz[v], :c]
        else:
            a = min(w.shape[0], wp.shape[0])
            w[:a, :c] = wp[:a, :c]
        b[:c] = bp[:c]
    return W_nou


# ---------- antrenarea ----------
def piete_stiute(T, zile=ZILE_PIATA) -> np.ndarray:
    """Piețele care apar în tabel în cel puțin `zile` zile diferite: numai despre ele are ce spune creierul."""
    pf, j = np.unique(np.asarray(T["piata"], str), return_inverse=True)
    c = np.unique(np.stack([j, np.asarray(T["minut"]) // 86400], 1), axis=0)[:, 0]
    return pf[np.bincount(c, minlength=len(pf)) >= zile]


def _adam(W, grad, st, rata, n, dec):
    for l, ((w, b), (gw, gb)) in enumerate(zip(W, grad)):
        for p, g, s, d in ((w, gw, st[l][0], dec), (b, gb, st[l][1], 0.0)):
            s[0] += 0.1 * (g - s[0])
            s[1] += 0.001 * (g * g - s[1])
            p -= rata * (s[0] / (1 - 0.9 ** n)) / (np.sqrt(s[1] / (1 - 0.999 ** n)) + 1e-8) + rata * d * p


def _invata(W, x, tinta, gre, pierdere, g, treceri, rata, dec, lot, renunta=0.0):
    """Coborâre pe gradient cu loturi. `pierdere(ieșire, țintă, greutate) -> gradientul după ieșire` (deja împărțit la masa lotului)."""
    st = [[[np.zeros_like(w), np.zeros_like(w)], [np.zeros_like(b), np.zeros_like(b)]] for w, b in W]
    n, N = 0, len(x)
    pasi = max(int(np.ceil(N / lot)) * treceri, 1)
    for _ in range(treceri):
        o = g.permutation(N)
        for a in range(0, N, lot):
            q = o[a:a + lot]
            n += 1
            h = [x[q]]
            if renunta:
                h[0] = h[0] * (g.random(h[0].shape, "f4") >= renunta) / (1 - renunta)
            for w, b in W[:-1]:
                h.append(np.tanh(h[-1] @ w + b))
            y = h[-1] @ W[-1][0] + W[-1][1]
            d = pierdere(y, tinta[q], gre[q]).astype("f4")
            grad = [None] * len(W)
            for l in range(len(W) - 1, -1, -1):
                grad[l] = (h[l].T @ d, d.sum(0))
                if l:
                    d = (d @ W[l][0].T) * (1 - h[l] ** 2)
            pas = rata * min(1.0, 20.0 * n / pasi) * 0.5 * (1 + np.cos(np.pi * n / pasi))        # pornire lină, apoi coborâre până la zero
            _adam(W, grad, st, pas, n, dec)
    return W


def antreneaza(T, gene, samanta=0, parinte=None, q_usd=1000.0):
    """T = tabel de rânduri (X, usd, rez, rez30, gre, minut, piata), ca în `hrana.randuri`. gene:
      grupuri    ce grupuri de intrări vede (pe lângă „piata”, mereu)      straturi  neuronii ascunși, de exemplu [24] sau [24, 12]
      rata       pasul de învățare                                         treceri   de câte ori trece prin date
      dec_rata, dec_castig  scăderea greutăților celor două rețele         taie_pb   câștigurile de peste atâția pb pe USD se opresc aici
      amestec    0 = câștigul cu ieșirea adevărată, 1 = marcat la 30 de minute (adus la aceeași medie), 0,5 = jumătate
      renunta    partea din intrări ascunsă la întâmplare la fiecare pas    seminte   câte rețele se mediază"""
    ix = sorted({i for gr in ["piata", *gene["grupuri"]] for i in I.GRUPURI[gr]})
    X = np.asarray(T["X"][:, ix], "f4")
    w = np.asarray(T["gre"], "f4")
    usd, plin = np.asarray(T["usd"], "f4"), T["usd"].max(1) > 0
    med = np.average(X, 0, w)
    ab = np.sqrt(np.average((X - med) ** 2, 0, w))
    ab = np.where(ab > 1e-3, ab, 1.0).astype("f4")
    x = np.clip((X - med.astype("f4")) / ab, -TAIE, TAIE)
    y = usd / q_usd
    p_rata = np.log(np.maximum((y * w[:, None]).sum(0), 1e-3) / w.sum())
    # câștigul pe USD, în unități de 100 pb, tăiat; greutatea = suma umplută
    u = np.minimum(y[plin], 1.0)
    um = np.maximum(usd[plin], 1.0)
    r0, r30 = T["rez"][plin] / um * 1e4, T["rez30"][plin] / um * 1e4
    m0 = (u * r0).sum(0) / np.maximum(u.sum(0), 1e-9)
    m30 = (u * r30).sum(0) / np.maximum(u.sum(0), 1e-9)
    a = float(gene.get("amestec", 0.0))
    r = ((1 - a) * r0 + a * (r30 - m30 + m0))
    c = float(gene["taie_pb"])
    t = (np.clip(r, -c, c) / CASTIG_PB).astype("f4")
    mu = (u * t).sum(0) / np.maximum(u.sum(0), 1e-9)
    s2 = float((u * (t - mu) ** 2).sum() / u.sum())
    masa_r, masa_c = float((w[:, None] * y).sum(1).mean()), float(u.sum(1).mean()) if len(u) else 1.0
    are = (y[plin] > 0).astype("f4")                         # suma unei umpleri: numai la brațele care s-au umplut
    p_suma = np.log(np.maximum(y[plin].sum(0), 1e-6) / np.maximum(are.sum(0), 1.0))
    masa_s = float(y[plin].sum(1).mean()) if len(u) else 1.0

    def pierdere_rata(z, yy, ww):                            # Poisson: exp(z) − y·z
        return (np.exp(np.clip(z, -20, 3)) - yy) * ww[:, None] / (masa_r * len(z))

    def pierdere_castig(z, yy, ww):
        return ww * (z - yy) / (s2 * masa_c * len(z))

    def pierdere_suma(z, yy, ww):
        return ww * (np.exp(np.clip(z, -20, 3)) - yy) / (masa_s * len(z))
    ge = np.random.default_rng(samanta)
    M = {"versiune": VERSIUNE, "intrari": I.VERSIUNE, "gene": gene, "q_usd": float(q_usd), "ix": np.array(ix), "med": med.astype("f4"), "ab": ab, "piete": piete_stiute(T) if "piata" in T else None, "rata": [], "castig": [], "suma": []}
    pix = list(parinte["ix"]) if parinte is not None else None
    for s in range(int(gene.get("seminte", 1))):
        for ce, iesire, xx, tt, ww, pf, dec in (("rata", p_rata, x, y, w, pierdere_rata, gene["dec_rata"]), ("castig", mu, x[plin], t, u, pierdere_castig, gene["dec_castig"]),
                                                ("suma", p_suma, x[plin], y[plin], are, pierdere_suma, gene["dec_rata"])):
            W, n = retea_noua(ge, len(ix), gene["straturi"], K, iesire), int(gene["treceri"])
            if parinte is not None and not (ce == "castig" and parinte["gene"].get("arena")):      # la cele din Arenă câștigul e scorul Bătrânului, scris cu greutăți foarte mici și foarte mari: copilul îl învață de la zero
                W = mosteneste(W, parinte[ce][s % len(parinte[ce])], ix, pix)
                n = int(np.ceil(n * TRECERI_COPIL))
            _invata(W, xx, tt, ww, pf, ge, n, float(gene["rata"]), float(dec), LOT[ce], float(gene.get("renunta", 0.0)))
            M[ce].append(W)
    return M


def sfat(membri: list) -> dict:
    """Un creier din mai multe: răspunde cu media lor. Membrii pot avea grupuri și straturi diferite."""
    m = [x for y in membri for x in (y.get("membri") or [y])]
    return {"versiune": VERSIUNE, "intrari": I.VERSIUNE, "gene": {"sfat": len(m)}, "q_usd": m[0]["q_usd"], "membri": m,
            "piete": None if any(x.get("piete") is None for x in m) else np.array(sorted(set.intersection(*[set(map(str, x["piete"])) for x in m])), str)}


def parametri(model) -> int:
    if model.get("membri"):
        return sum(parametri(m) for m in model["membri"])
    return int(sum(w.size + b.size for ce in RETELE for W in model[ce] for w, b in W))


# ---------- păstrarea ----------
def _pune(d, p, m):
    d.update({p + "ix": m["ix"], p + "med": m["med"], p + "ab": m["ab"], p + "gene": np.array(json.dumps(m["gene"], ensure_ascii=False)), p + "forma": np.array([len(m["rata"]), len(m["rata"][0])])})
    for ce in RETELE:
        for s, W in enumerate(m[ce]):
            for l, (w, b) in enumerate(W):
                d[f"{p}{ce}_{s}_{l}_w"], d[f"{p}{ce}_{s}_{l}_b"] = w, b


def _ia(z, p, q_usd):
    S, L = (int(x) for x in z[p + "forma"])
    m = {"versiune": VERSIUNE, "intrari": I.VERSIUNE, "gene": json.loads(str(z[p + "gene"])), "q_usd": q_usd, "ix": z[p + "ix"], "med": z[p + "med"], "ab": z[p + "ab"]}
    for ce in RETELE:
        m[ce] = [[[z[f"{p}{ce}_{s}_{l}_w"], z[f"{p}{ce}_{s}_{l}_b"]] for l in range(L)] for s in range(S)]
    return m


def salveaza(cale, model, **meta):
    membri = model.get("membri") or [model]
    d = {"versiune": VERSIUNE, "intrari": I.VERSIUNE, "nume": np.array(I.NUME), "brate": np.array(I.BRATE), "q_usd": float(model["q_usd"]), "membri": len(membri), "sfat": int(bool(model.get("membri"))),
         "meta": np.array(json.dumps(meta, ensure_ascii=False))}
    if model.get("piete") is not None:
        d["piete"] = np.asarray(model["piete"], str)
    for i, m in enumerate(membri):
        _pune(d, f"m{i}_", m)
    with open(cale, "wb") as f:
        np.savez_compressed(f, **d)


def incarca(cale) -> dict:
    """Fără pickle. Refuză un model făcut pentru alte intrări sau alte brațe."""
    with np.load(cale, allow_pickle=False) as z:
        if int(z["versiune"]) != VERSIUNE or int(z["intrari"]) != I.VERSIUNE or list(z["nume"]) != I.NUME or list(z["brate"]) != list(I.BRATE):
            raise ValueError("model făcut pentru altă versiune a intrărilor")
        q = float(z["q_usd"])
        m = [_ia(z, f"m{i}_", q) for i in range(int(z["membri"]))]
        M = sfat(m) if int(z["sfat"]) else m[0]
        M["piete"] = z["piete"] if "piete" in z.files else None
        M["meta"] = json.loads(str(z["meta"]))
        return M
