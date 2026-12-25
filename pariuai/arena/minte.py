"""Creierul din Arenă. Două părți:
  * simțurile (înghețate după învățare): două rețele mici din fabrică, „unde și când vin valurile” (rata) și „cât de mari sunt” (suma); ele se învață bine din numărătoare;
  * judecata: cât valorează un USD umplut la fiecare din cele șase lățimi, după ce vede creierul și după starea contului lui. Pe ea o crește Arena, după cum crește contul.
Pornește de la regula Bătrânului: câștigul unei lățimi = scorul ei pe ultimele 14 zile. Parametrii sunt zero la naștere, deci un creier nou-născut face exact atât; tot ce învață e o abatere de acolo."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ..creiere import hrana as H, intrari as I, retea as R
from . import motor as Mo

BR = np.array(I.BRATE)
KAP = ((BR - 2) / 1.5).astype("f8")                          # „cât de adânc”, centrat: −0,67 la lățimea 1, +2 la lățimea 5
U = 0.1                                                      # o unitate de judecată = 10 pb pe USD umplut
IX14, IX3, IX1 = [np.array([I.IX[f"{c}_k{k:g}"] for k in BR]) for c in ("scor14", "trei_zile", "ieri")]
FETE = ("ln_S", "ln_sigma", "sigma_fata_de_S", "ln_volum", "activitate", "platit_n", "platit_o", "actiuni", "are_binance", "fin_primita",
        "val_n5", "adanc_n5", "adanc_n60", "cat_n15", "lichid_n15", "dez5", "dez60", "toate_n5", "toate_lichid_n15", "misc1", "misc5", "misc60", "btc5", "btc_agitat", "monede5", "dif_kraken", "weekend", "sua")
GLOBALE = ("c14k", "cpool", "c3", "c3k", "c1", "a0", "a1", "a2", "lsr", "lsu", "du")
CONT = ("pe_piata", "stoc_partea_mea", "stoc_cealalta", "castig_azi", "net", "intrat_5min", "intrat_ora", "scadere")      # ce știe despre contul lui, în ordinea din motor.c


class Forma:
    """Ce vede judecata și numele parametrilor ei. Parametrii (toți 0 la naștere):
      c14k, cpool   scorul pe 14 zile: altfel la lățimile mari; media tuturor lățimilor;   c3, c3k, c1   ultimele trei zile, ieri;   a0, a1, a2   un nivel fix, drept și curbat după lățime
      lsr, lsu, du  cât de tare se iau în seamă rata și suma (ln), și deplasarea sumei;    b_x, g_x      cât mută trăsătura x câștigul, la toate lățimile / mai mult la cele adânci
      cb_i, cg_i    la fel, pentru starea contului;                                        p_i, p_0      cât se strânge plafonul după starea contului (numai dacă `strange`)"""

    def __init__(self, fete=FETE, cont=False, strange=False):
        self.fete, self.cont, self.strange = tuple(fete), bool(cont), bool(strange)
        self.ixf = np.array([I.IX[n] for n in self.fete], int)
        self.ix = np.r_[IX14, IX3, IX1, self.ixf].astype("i4")
        self.nume = list(GLOBALE) + [f"b_{n}" for n in self.fete] + [f"g_{n}" for n in self.fete] + ([f"cb_{n}" for n in CONT] + [f"cg_{n}" for n in CONT] if cont else []) + ([f"p_{n}" for n in CONT[1:]] + ["p_0"] if strange else [])
        self.n = len(self.nume)

    def fisa(self) -> dict:
        return {"fete": list(self.fete), "cont": self.cont, "strange": self.strange}

    def greutati(self, t, med, ab):
        """(W [intrări + 8, 24], b [24], sr, su, Ap): judecata ca strat liniar peste intrările normalizate cu med, ab."""
        t = np.asarray(t, float)
        p, nf = dict(zip(GLOBALE, t)), len(self.fete)
        W, B = np.zeros((len(self.ix) + Mo.DA, 24)), np.zeros(24)

        def tanh_in(ix0, poz, M):                            # intrările „trecut” sunt între −1 și 1; M[j, k]: cât pune lățimea j în câștigul lățimii k
            W[poz:poz + 6, 8:14] += U * M * ab[ix0][:, None]
            B[8:14] += U * (M * med[ix0][:, None]).sum(0)
        tanh_in(IX14, 0, np.diag(1 + p["c14k"] * KAP) + p["cpool"] / 6)
        tanh_in(IX3, 6, np.diag(p["c3"] + p["c3k"] * KAP))
        tanh_in(IX1, 12, np.diag(np.full(6, p["c1"])))
        B[8:14] += U * (p["a0"] + p["a1"] * KAP + p["a2"] * KAP ** 2)
        B[16:22] = p["du"]
        i = len(GLOBALE)
        b, g = t[i:i + nf], t[i + nf:i + 2 * nf]
        i += 2 * nf
        W[18:18 + nf, 8:14] = U * (b[:, None] + g[:, None] * KAP)
        if self.cont:
            q = t[i:i + 2 * Mo.DA]
            W[18 + nf:, 8:14] = U * (q[:Mo.DA, None] + q[Mo.DA:, None] * KAP)
            i += 2 * Mo.DA
        Ap = np.r_[0.0, t[i:i + Mo.DA]] if self.strange else None
        return W, B, float(np.exp(p["lsr"])), float(np.exp(p["lsu"])), Ap

    def creier(self, t, med, ab, baza, q_usd=1000.0) -> Mo.Creier:
        W, B, sr, su, Ap = self.greutati(t, med, ab)
        return Mo.Creier(W, B, np.zeros((0, 24), "f4"), self.ix, Ap=Ap, baza=baza, q_usd=q_usd, sr=sr, su=su)


# ---------- simțurile ----------
GENE = {"grupuri": [g for g in I.GRUPURI if g != "piata"], "straturi": [24], "rata": 5e-3, "treceri": 10, "dec_rata": .3, "seminte": 3}


def invata_simturi(T, gene=GENE, samanta=0, q_usd=1000.0, norma=None, pauza=lambda: None) -> dict:
    """Rețelele „rata” și „suma”, învățate ca în fabrică (`retea.antreneaza`, fără a treia, care aici nu se folosește). T: rândurile din `pregatire.randuri` (X, usd, gre, minut, piata);
    norma = (media, abaterea) tuturor intrărilor, aceeași cu a lumii: atunci creierul din Arenă și cel trecut în fabrică văd exact aceleași numere."""
    ix = np.array(sorted({i for g in ["piata", *gene["grupuri"]] for i in I.GRUPURI[g]}))
    X, w, usd = np.asarray(T["X"][:, ix], "f4"), np.asarray(T["gre"], "f4"), np.asarray(T["usd"], "f4")
    norma = (np.zeros(I.D, "f4"), np.ones(I.D, "f4")) if norma is None else tuple(np.asarray(v, "f4") for v in norma)
    med, ab = norma[0][ix], norma[1][ix]
    x, y, plin = np.clip((X - med) / ab, -R.TAIE, R.TAIE), usd / q_usd, usd.max(1) > 0
    del X
    prag_r = np.log(np.maximum((y * w[:, None]).sum(0), 1e-3) / w.sum())
    are = (y[plin] > 0).astype("f4")
    prag_s = np.log(np.maximum(y[plin].sum(0), 1e-6) / np.maximum(are.sum(0), 1.0))
    masa_r, masa_s = float((w[:, None] * y).sum(1).mean()), float(y[plin].sum(1).mean())
    M = {"versiune": R.VERSIUNE, "intrari": I.VERSIUNE, "gene": dict(gene), "q_usd": float(q_usd), "ix": ix, "med": med, "ab": ab, "norma": norma, "piete": R.piete_stiute(T), "rata": [], "suma": []}
    g = np.random.default_rng(samanta)
    for _ in range(int(gene["seminte"])):
        for ce, prag, xx, yy, ww, f in (("rata", prag_r, x, y, w, lambda z, b, c: (np.exp(np.clip(z, -20, 3)) - b) * c[:, None] / (masa_r * len(z))),
                                        ("suma", prag_s, x[plin], y[plin], are, lambda z, b, c: c * (np.exp(np.clip(z, -20, 3)) - b) / (masa_s * len(z)))):
            pauza()
            W = R.retea_noua(g, len(ix), gene["straturi"], R.K, prag)
            M[ce].append(R._invata(W, xx, yy, ww, f, g, int(gene["treceri"]), float(gene["rata"]), float(gene["dec_rata"]), R.LOT[ce]))
    return M


def verifica_norma(L, m):
    """Intrările lumii sunt deja normalizate: creierul trebuie să fi învățat cu aceeași normalizare."""
    if not (np.allclose(L.fisa["med"], m["norma"][0], atol=1e-5) and np.allclose(L.fisa["ab"], m["norma"][1], rtol=1e-5)):
        raise ValueError("lumea și creierul au normalizări diferite")


def simte(L: Mo.Lume, simturi: dict, zile=None, bucata=200_000) -> np.ndarray:
    """Ieșirile rețelelor „rata” și „suma” pe rândurile lumii: [NR, 2, 16] float32 (0–5 ln rata, 8–13 ln suma). Se socotesc o singură dată; judecata se schimbă de mii de ori pe noapte."""
    m = simturi
    verifica_norma(L, m)
    o = np.zeros((L.NR, 2, 16), "f4")
    F = [(0, L.NR)] if zile is None else [(r.start, r.stop) for r in (L.randuri(a, b) for a, b in zile)]
    for lo, hi in F:
        for a in range(lo, hi, bucata):
            b = min(a + bucata, hi)
            x = np.asarray(L.X[a:b]).reshape(-1, L.D)[:, m["ix"]].astype("f4") * np.float32(Mo.SCARA_X)
            for poz, ce in ((0, "rata"), (8, "suma")):
                o[a:b, :, poz:poz + 6] = (sum(R._treci(W, x) for W in m[ce]) / len(m[ce])).reshape(-1, 2, 6)
    return o


# ---------- spre fabrică: același creier, în forma pe care o citește `creiere/retea.py` ----------
EPS = 0.01                                                   # un strat liniar scris ca tanh(εx)/ε: abatere sub 0,2% la marginea intrărilor
ZERO = 1e-6                                                  # 0,0001 pb: unde scorul Bătrânului e chiar 0 (nicio umplere în 14 zile) nu se pune nimic; fără prag, acolo ar hotărî rotunjirea, altfel în cont decât pe ecran


def spre_fabrica(forma: Forma, t, simturi: dict, piete=None) -> dict:
    """Modelul pentru `creiere/retea.py` (aceleași hotărâri). Starea contului nu încape în forma fabricii: un creier care o folosește nu se poate trece."""
    if forma.cont or forma.strange:
        raise ValueError("fabrica nu știe încă starea contului")
    m = simturi
    ix = np.array(sorted(set(m["ix"].tolist()) | set(forma.ix.tolist())))
    poz = {v: i for i, v in enumerate(ix)}
    med, ab = (np.asarray(v, "f8") for v in m["norma"])
    W, B, sr, su, _ = forma.greutati(t, med, ab)
    n = max(len(m["rata"][0]), 2)

    def larg(net, sc, plus):
        """Rețeaua din fabrică, pe lista de intrări mai lungă, cu ultimul strat înmulțit cu sc și deplasat."""
        o = [[w.copy(), b.copy()] for w, b in net]
        w0 = np.zeros((len(ix), o[0][0].shape[1]), "f4")
        for i, v in enumerate(m["ix"]):
            w0[poz[v]] = o[0][0][i]
        o[0][0] = w0
        o[-1][0], o[-1][1] = (o[-1][0] * sc).astype("f4"), (o[-1][1] * sc + plus).astype("f4")
        return o
    w1 = np.zeros((len(ix), 6))
    for i, v in enumerate(forma.ix):
        w1[poz[v]] += W[i, 8:14]
    jud = [[(w1 * EPS).astype("f4"), np.zeros(6, "f4")]] + [[np.eye(6, dtype="f4") * np.float32(1.0), np.zeros(6, "f4")] for _ in range(n - 2)] + [[(np.eye(6) / EPS).astype("f4"), (B[8:14] - ZERO).astype("f4")]]
    S = len(m["rata"])
    return {"versiune": R.VERSIUNE, "intrari": I.VERSIUNE, "gene": {**m["gene"], "arena": 1}, "q_usd": m["q_usd"], "ix": ix, "med": med[ix].astype("f4"), "ab": ab[ix].astype("f4"), "piete": m.get("piete") if piete is None else np.asarray(piete, str),
            "rata": [larg(w, sr, 0.0) for w in m["rata"]], "suma": [larg(w, su, B[16]) for w in m["suma"]], "castig": [[[w.copy(), b.copy()] for w, b in jud] for _ in range(S)]}


# ---------- creierul înghețat, ca fișier al Arenei (greutăți, fără pickle) ----------
def scrie_creier(cale, forma: Forma, t, simturi: dict, **fisa):
    import json
    d = {"fisa": np.array(json.dumps({**fisa, "forma": forma.fisa(), "gene": simturi["gene"], "q_usd": simturi["q_usd"]}, ensure_ascii=False)), "t": np.asarray(t, "f8"), "nume": np.array(I.NUME), "intrari": I.VERSIUNE,
         "ix": simturi["ix"], "med": simturi["norma"][0], "ab": simturi["norma"][1], "piete": np.asarray(simturi["piete"], str), "S": np.array([len(simturi["rata"]), len(simturi["rata"][0])])}
    for ce in ("rata", "suma"):
        for s, W in enumerate(simturi[ce]):
            for l, (w, b) in enumerate(W):
                d[f"{ce}_{s}_{l}_w"], d[f"{ce}_{s}_{l}_b"] = w, b
    tmp = Path(cale).with_name(Path(cale).name + ".tmp")
    with open(tmp, "wb") as f:
        np.savez_compressed(f, **d)
    H.inlocuieste(tmp, cale)


def citeste_creier(cale):
    """(forma, t, simțurile, fișa). Refuză un creier făcut pentru alte intrări."""
    import json
    with np.load(cale, allow_pickle=False) as z:
        if int(z["intrari"]) != I.VERSIUNE or list(z["nume"]) != I.NUME:
            raise ValueError("creier făcut pentru altă versiune a intrărilor")
        f = json.loads(str(z["fisa"]))
        S, L = (int(x) for x in z["S"])
        m = {"versiune": R.VERSIUNE, "intrari": I.VERSIUNE, "gene": f["gene"], "q_usd": f["q_usd"], "ix": z["ix"], "med": z["med"][z["ix"]], "ab": z["ab"][z["ix"]], "norma": (z["med"], z["ab"]), "piete": z["piete"]}
        for ce in ("rata", "suma"):
            m[ce] = [[[z[f"{ce}_{s}_{l}_w"], z[f"{ce}_{s}_{l}_b"]] for l in range(L)] for s in range(S)]
        return Forma(tuple(f["forma"]["fete"]), f["forma"]["cont"], f["forma"]["strange"]), z["t"], m, f
