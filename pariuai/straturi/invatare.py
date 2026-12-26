"""Cum învață un creier din straturi: numpy curat, un singur fir, sub 3 GB.

Ce învață o parte: pentru fiecare orizont, media lui y (în abateri) și logaritmul abaterii lui, cu verosimilitate Student (o lumânare uriașă trage puțin; cât de puțin, la medie, spune gena `cozi`:
banii se fac și din mișcările mari, deci un copil cu cozi = 20 le cântărește aproape cât sunt). Semnalul e foarte slab (corelații de
0,01–0,05), deci orice rețea lăsată liberă învață zgomotul. De aceea învață pe rând, de la ce se vede cel mai bine:
  1. abaterea: un bloc de neuroni numai al ei (se vede de o sută de ori mai bine decât media și altfel ar ocupa toți neuronii);
  2. partea dreaptă a mediei: câte un neuron pe orizont, cu greutățile socotite exact, nu căutate. Cât de mare poate fi semnalul, cât seamănă orizonturile între ele și pe câte intrări se adună
     se aleg pe bucăți de timp lăsate afară pe rând;
  3. perechile („numai când”): produsul a două intrări, făcut de patru neuroni. O rețea care coboară orbește nu găsește o legătură atât de slabă (la început panta ei e zero), deci se încearcă
     toate perechile deodată; câte rămân se alege tot pe bucăți lăsate afară, cu alegerea refăcută în fiecare; greutățile lor se socotesc exact;
  4. partea liberă: un bloc de neuroni din mai multe semințe, care caută pe pantă ce a mai rămas (praguri, coturi). Se oprește după ultima felie de timp; dacă acolo nu adaugă nimic, rămâne zero.
Toate se scriu ca o singură rețea deasă, cu tanh (`_lipeste`), pe care pagina o desenează și o reface.
Patru socoteli care țin zgomotul afară:
  · greutățile au o credință dinainte: ieșirea unei rețele noi e de ordinul `unitate` (0,03 abateri); datele trebuie să o contrazică, iar cât cântăresc ele se socotește în dovezi de sine
    stătătoare: țintele la 24 de ore ale rândurilor vecine sunt aproape aceleași, deci un rând e acolo a 96-a parte dintr-o dovadă (PAS_S / orizont), la 4 ore a 16-a parte;
  · piețele unei ore se mișcă împreună, iar o intrare ca „ora din zi” e aceeași la toate: o sută cincizeci de rânduri pot fi o singură dovadă. De câte ori e numărată aceeași dovadă se măsoară
    pentru fiecare intrare, din sumele pe zile întregi (`_repetate`), și cu atât e strânsă mai tare;
  · nimic nu se uită înainte: din fiecare intrare se scoate media ei din zilele dinainte, nu media întregii perioade. Altfel, pe un preț pur întâmplător, „se întoarce ce a fost” ar părea
    adevărat: media perioadei știe unde a ajuns prețul;
  · calibrarea se face numai din rânduri nevăzute (lunile judecate până atunci) și strânge media spre zero cât timp dovada e slabă, separat pentru fiecare parte.
Orizonturile nu contează la fel: banii vin din cât ținem o poziție, deci ce câștigă la 240 de minute e socotit de patru ori, la 60 de două ori (socoteala ARENEI).
Mersul înainte: `mers_inainte` judecă fiecare lună cu un model care a învățat numai din ce se terminase cu cel puțin un orizont (24 de ore) înaintea ei."""
from __future__ import annotations

import time

import numpy as np

from . import comun as C, retea as R

NU = 4.0                                                     # cozile (Student); aceeași în `examen`
ABATERE_NU = float(np.log((NU / (NU - 2)) ** 0.5))           # de la scara Student la abatere
GENE = {"straturi": [16, 8], "straturi_ls": [16, 8], "perechi": 6, "seminte": 4, "treceri": 4, "treceri_ls": 3, "randuri": 2_000_000, "lot": 8192, "pas": 3e-3, "unitate": 0.03, "unitate_ls": 0.3,
        "strange": 1.0, "pas_s": C.PAS_S, "gre_orizont": [0.5, 1.0, 2.0, 4.0, 1.0], "amintire_zile": 0, "felie": 0.12, "pasi_min": 300, "liniar": True, "fara": [], "cu": [], "cozi": NU}      # cozi: cât se iartă mișcările mari când se învață media (NU = mult, 20 = puțin, ca la bani)
RESPIRA = lambda: None                                       # chemată des cât se învață: noaptea pune aici „mai e voie de lucru?” (tace în ferestrele P+V, se oprește la cerere)
# partea dreaptă: cât de mare e semnalul, cât seamănă orizonturile vecine, cât se adună credința pe intrările care au dovedit ceva; pe câte bucăți de timp se aleg
MARIMI, ASEMANARI, ADUNARI, BUCATI = (0.004, 0.01, 0.025, 0.06), (0.0, 0.7, 0.97), (0.0, 0.9), 10
PARTI = ("drept", "perechi", "liber")                        # cele trei părți ale mediei, în ordinea în care învață; fiecare e strânsă separat
DREPT = 0.15                                                 # cât se aprinde neuronul părții drepte la o abatere: destul de puțin ca tanh să rămână drept
PAUZA_S = int(C.H_S[-1])                                     # între sfârșitul ultimei ținte învățate și primul rând judecat


# ---------- rețelele, S deodată ----------
class Bloc:
    """S rețele de aceeași formă, din puncte de pornire diferite, învățate din aceleași loturi. Toate greutățile stau într-un singur vector `p` (iar pantele în `g`): Adam și mediile sunt câte o
    singură operație. Ieșirea = prag + unitate · rețeaua; ultimul strat pornește de la zero, deci la început spune numai pragul."""

    def __init__(self, zar, S, d, ascunse, k, unitate, prag):
        self.S, self.n, self.unitate, self.prag = S, [d, *ascunse, k], np.asarray(unitate, "f4"), np.asarray(prag, "f4")
        tot = S * sum(a * b + b for a, b in zip(self.n[:-1], self.n[1:]))
        self.p, self.g = np.zeros(tot, "f4"), np.zeros(tot, "f4")
        self.W, self.b, self.gW, self.gb = ([] for _ in range(4))
        self.f = np.zeros(tot, "f4")                         # cât strânge credința fiecare greutate (câte intrări are neuronul ei); pragurile rămân libere
        i = 0
        for l, (a, b) in enumerate(zip(self.n[:-1], self.n[1:])):
            for v, w in ((self.W, self.p), (self.gW, self.g)):
                x = w[i:i + S * a * b]
                v.append(x.reshape(a, S * b) if l == 0 else x.reshape(S, a, b))      # primul strat: o singură înmulțire pentru toate semințele
            self.f[i:i + S * a * b] = a
            if l < len(self.n) - 2:
                self.W[l][...] = zar.standard_normal(self.W[l].shape, "f4") / np.sqrt(a)
            i += S * a * b
            for v, w in ((self.b, self.p), (self.gb, self.g)):
                v.append(w[i:i + S * b])
            i += S * b

    def credinta(self, gh, unic):
        """Cât strânge credința fiecare greutate, pentru o pierdere în care orizontul h are greutatea gh, dar numai `unic` din fiecare rând e dovadă nouă: ieșirea fiecărui orizont de gh/unic ori,
        straturile comune după media lor (de câte ori e numărat zgomotul, față de cât e numărat semnalul)."""
        f, S = self.f * float((gh * gh / unic).sum() / gh.sum()), self.S
        a, k = self.n[-2:]
        i, e = len(f) - S * (a * k + k), (a * gh / unic).astype("f4")
        f[i:i + S * a * k] = (np.broadcast_to(e, (S, a, k)) if len(self.n) > 2 else np.broadcast_to(np.tile(e, S), (a, S * k))).ravel()
        return f

    def inainte(self, z, tine=None):
        """z [n, d] → [n, S, k]. `tine`: lista în care rămân straturile, pentru `inapoi`."""
        S, L = self.S, len(self.W)
        h = z
        for l in range(L):
            a, b = self.n[l], self.n[l + 1]
            if tine is not None:
                tine.append(h)
            if l == 0:
                x = h @ self.W[0]
            else:
                x = np.empty((len(z), S * b), "f4")
                for s in range(S):
                    np.matmul(h[:, s * a:(s + 1) * a], self.W[l][s], out=x[:, s * b:(s + 1) * b])
            x += self.b[l]
            h = np.tanh(x, out=x) if l < L - 1 else x
        return self.prag + self.unitate * h.reshape(len(z), S, self.n[-1])

    def inapoi(self, tine, dy):
        """dy = panta pierderii după ieșire [n, S, k] → self.g (panta după toate greutățile, adunată pe rânduri)."""
        S, d = self.S, (dy * self.unitate).reshape(len(dy), -1).astype("f4", copy=False)
        for l in range(len(self.W) - 1, -1, -1):
            a, b, h = self.n[l], self.n[l + 1], tine[l]
            d.sum(0, out=self.gb[l])
            if l == 0:
                np.matmul(h.T, d, out=self.gW[0])
            else:
                x = np.empty((len(d), S * a), "f4")
                for s in range(S):
                    ds = d[:, s * b:(s + 1) * b]
                    np.matmul(h[:, s * a:(s + 1) * a].T, ds, out=self.gW[l][s])
                    np.matmul(ds, self.W[l][s].T, out=x[:, s * a:(s + 1) * a])
                x *= 1 - h * h
                d = x

    def retele(self, s) -> list:
        """Greutățile seminței s, cu unitatea și pragul puse în ultimul strat."""
        o = []
        for l, (a, b) in enumerate(zip(self.n[:-1], self.n[1:])):
            W = self.W[0][:, s * b:(s + 1) * b] if l == 0 else self.W[l][s]
            o.append([W.copy(), self.b[l][s * b:(s + 1) * b].copy()])
        o[-1] = [o[-1][0] * self.unitate, o[-1][1] * self.unitate + self.prag]
        return o


class Adam:
    """Adam cu media greutăților pe drum. Credința dinainte intră în pantă (nu ca scădere separată), deci punctul de echilibru e cel al pierderii, nu al pasului."""

    def __init__(self, bloc, credinta, pas, pasi, fereastra):
        self.B, self.c, self.pas, self.pasi, self.n = bloc, np.asarray(credinta, "f4"), pas, pasi, 0
        self.m, self.v, self.medie, self.u = (np.zeros_like(bloc.p) for _ in range(4))
        self.fer, self.greu = max(fereastra, 1.0), 0.0

    def pas_nou(self):
        B, self.n = self.B, self.n + 1
        r = self.pas * min(1.0, 10.0 * self.n / self.pasi) * 0.5 * (1 + np.cos(np.pi * self.n / self.pasi))
        g = np.multiply(self.c, B.p, out=self.u)
        g += B.g
        self.m += 0.1 * (g - self.m)
        g *= g
        self.v += 0.001 * (g - self.v)
        np.sqrt(self.v / (1 - 0.999 ** self.n), out=g)
        g += 1e-12
        np.divide(self.m, g, out=g)
        B.p -= (r / (1 - 0.9 ** self.n)) * g
        k = 1 / min(self.fer, self.n)
        self.medie += k * (B.p - self.medie)


# ---------- intrările și țintele ----------
def norme(X, scara=None, randuri=None, zar=None, cate=200_000):
    """Media și abaterea fiecărei intrări, din rândurile de învățat, fără cele mai mari 0,5% de fiecare parte; o intrare rară (0 aproape mereu) păstrează abaterea ei adevărată.
    O intrare care nu s-a mișcat deloc cât s-a învățat primește o abatere uriașă: rămâne z = 0 și pe viu, oricât s-ar schimba atunci (rețeaua nu a aflat ce înseamnă)."""
    r = np.arange(len(X)) if randuri is None else np.asarray(randuri)
    if len(r) > cate:
        r = np.sort((zar or np.random.default_rng(0)).choice(r, cate, replace=False))
    x = _brute(X, r, scara).astype("f8")
    x[~np.isfinite(x)] = np.nan
    gol = np.isnan(x).all(0)
    x[:, gol] = 0.0
    lo, hi = np.nanquantile(x, (0.005, 0.995), axis=0)
    y = np.clip(x, lo, hi)
    med, ab = np.nanmean(y, 0), np.nanstd(y, 0)
    rar = ab <= 1e-9 * (1 + np.abs(med))
    med, ab = np.where(rar, np.nanmean(x, 0), med), np.where(rar, np.nanstd(x, 0), ab)
    return med.astype("f4"), np.where(ab > 1e-6 * (1 + np.abs(med)), ab, 1e30).astype("f4")


def _brute(X, r, scara):
    x = X[r] if isinstance(r, slice) else X.take(r, 0)
    if x.dtype.kind == "i":
        g = x == -32768
        x = x.astype("f4") * np.asarray(1.0 if scara is None else scara, "f4")
        x[g] = np.nan
        return x
    return x.astype("f4") if scara is None else x.astype("f4") * np.asarray(scara, "f4")


class Intrari:
    """Rândurile gata normalizate, pe bucăți: din X (float32 sau int16 cu scară, −32768 = lipsă), fără să țină încă o copie în memorie."""

    def __init__(self, X, scara, med, ab, ix=None, taie=R.TAIE):
        self.X, self.ix = X, None if ix is None else np.asarray(ix)
        sc = np.ones(X.shape[1], "f4") if scara is None else np.broadcast_to(np.asarray(scara, "f4"), (X.shape[1],))
        sc = sc if self.ix is None else sc[self.ix]
        self.a, self.b, self.taie, self.intreg = (sc / ab).astype("f4"), (-med / ab).astype("f4"), taie, X.dtype.kind == "i"

    def __call__(self, r):
        x = self.X[r] if isinstance(r, slice) else self.X.take(r, 0)
        x = x if self.ix is None else x[:, self.ix]
        z = x.astype("f4")
        z *= self.a
        z += self.b
        np.clip(z, -self.taie, self.taie, out=z)
        if self.intreg:
            z[x == -32768] = 0.0
        else:
            np.nan_to_num(z, copy=False, nan=0.0)
        return z


# ---------- pierderea ----------
def pierdere(m, l, y, nu=NU, kv=1.0):
    """−ln verosimilitatea, pe rând și orizont, cu l = ln(scara Student); fără constanta comună. nu, kv: `_Date`."""
    return l + (nu + 1) / 2 * np.log1p(((y - m) * np.exp(-l)) ** 2 * (kv / nu))


def scara_student(y, w=None, pasi=30):
    """ln(scara) care explică cel mai bine y [n, k] cu media zero, pe coloane."""
    y2 = np.where(np.isfinite(y), y, 0.0).astype("f8") ** 2
    w = np.isfinite(y).astype("f8") if w is None else np.where(np.isfinite(y), w, 0.0)
    s = np.maximum(w.sum(0), 1e-12)
    v = np.maximum((w * np.minimum(y2, 25)).sum(0) / s, 1e-12) / 2
    for _ in range(pasi):
        v = np.maximum((w * (NU + 1) * y2 / (NU + y2 / v)).sum(0) / s, 1e-12)
    return 0.5 * np.log(v)


# ---------- o învățătură ----------
def invata(X, Y, t, gene=None, scara=None, w=None, randuri=None, zar=0, spune=None, h=None, reface=False):
    """O parte, din rândurile date (indici în X; implicit toate). X [n, d]; Y [n, 5] țintele în abateri, NaN = nu se știe; t [n] secunde, crescător; w [n] greutăți de rând.
    Ultima `felie` din zile nu se învață: pe ea se hotărăște când se oprește fiecare bloc (între ele, o pauză cât orizontul cel mai lung). reface = după aceea învață încă o dată, din toate
    rândurile, exact atâția pași (pentru modelul care rămâne înghețat luni întregi).
    → {"liniar" [d, k], "perechi" [(i, j)], "produse" [P, k], "retele" (semințe: blocul liber al mediei, blocul abaterii), "med", "ab", "ix", "h", "felie": rândurile feliei, "drum": ce s-a văzut pe felie}."""
    G = {**GENE, **(gene or {})}
    zar, t0 = np.random.default_rng(zar), time.time()
    h = list(range(C.H)) if h is None else list(h)
    k, r = len(h), np.arange(len(X)) if randuri is None else np.asarray(randuri)
    r = r[np.isfinite(Y[r][:, h]).any(1)]
    zile = np.unique(t[r] // C.ZI)
    if len(zile) < 10:
        raise ValueError(f"numai {len(zile)} zile de învățat")
    prag = zile[-max(int(round(G["felie"] * len(zile))), min(14, len(zile) // 4), 1)] * C.ZI      # cel puțin două săptămâni, dacă sunt destule zile
    ra, rv = r[t[r] + C.H_S[h[-1]] <= prag], r[t[r] >= prag]
    if len(ra) < 1000 or len(rv) < 100:
        raise ValueError(f"prea puține rânduri: {len(ra)} de învățat, {len(rv)} în felie")
    ix = G.get("ix")
    med, ab = norme(X, scara, ra, zar)
    if ix is not None:
        med, ab = med[ix], ab[ix]
    I = Intrari(X, scara, med, ab, ix)
    M = {"med": med, "ab": ab, "ix": None if ix is None else np.asarray(ix), "h": h, "felie": rv, "gene": G, "randuri": len(ra)}
    A = _Date(I, Y, t, ra, h, G, w)
    # felia: cel mult 300.000 de rânduri, aceleași la fiecare oprire
    V = _Date(I, Y, t, rv if len(rv) <= 300_000 else np.sort(zar.choice(rv, 300_000, replace=False)), h, G, None)
    samanta = int(zar.integers(2 ** 31))
    M.update(_pasii(A, V, G, samanta, None))
    M["drum"]["secunde"] = round(time.time() - t0, 1)
    if spune:
        d = M["drum"]
        spune(f"  dreapta {d['ales']}, afară {d['drept_afara']:+.1f} (t {d['drept_t']:.1f}); perechi {len(d['perechi'])}, afară {d['perechi_afara']:+.1f} (t {d['perechi_t']:.1f}); liberă, pe felie {d['liberul']:+.1f}, "
              f"oprită la {d['oprit'][0]}/{d['din'][0]}; abaterea oprită la {d['oprit'][1]}/{d['din'][1]}")
    if reface:
        A = _Date(I, Y, t, r, h, G, w)
        M.update({**_pasii(A, None, G, samanta, M["drum"]), "randuri": len(r)})
        ra = r
    z = t[ra] // C.ZI
    M["de_la"], M["zile"] = int(z.min()) * C.ZI, int((np.bincount(z - z.min()) > 0).sum())      # din ce zile a învățat
    u = t[ra[-min(len(ra), 200_000):]]
    M["invatat_pana"], M["secunde"] = int(u.max() + C.H_S[h[-1]]), round(time.time() - t0, 1)
    return M


class _Date:
    """Rândurile unei învățături: intrările normalizate la cerere, țintele și greutățile lor."""

    def __init__(self, I, Y, t, r, h, G, w):
        self.I, self.Y, self.r, self.h, self.t = I, Y, r, h, t
        self.unic = np.minimum(1.0, G["pas_s"] / C.H_S[h]).astype("f4")      # cât dintr-un rând e dovadă nouă, fiindcă țintele vecinilor se suprapun
        self.gh = np.asarray(G["gre_orizont"], "f4")[h] * self.unic
        self.nu = float(G.get("cozi", NU))                   # pentru medie; abaterea se învață mereu cu NU
        self.kv = (NU - 2) / NU * self.nu / (self.nu - 2)    # aceeași abatere, cu altă scară
        v = np.ones(len(r), "f4") if w is None else np.asarray(w, "f4")[r]
        if G["amintire_zile"]:
            v = v * (0.5 ** ((t[r[-1]] - t[r]) / C.ZI / G["amintire_zile"])).astype("f4")
        self.v = v / v.mean()
        self.dovezi = float(self.v.sum() ** 2 / (self.v ** 2).sum())
        self.p0 = scara_student(Y[r[:: max(len(r) // 400_000, 1)]][:, h])
        self.l = None                                        # ln(scara) spusă de blocul abaterii, pe rândurile acestea
        self.repetat = np.ones(len(I.a))                     # de câte ori e numărată aceeași dovadă, pe intrări (se află pe parcurs)

    def __len__(self):
        return len(self.r)

    def lot(self, q):
        """q: poziții în r, crescătoare → (z, y fără goluri, e bun)."""
        y = self.Y.take(self.r[q], 0)[:, self.h].astype("f4")
        b = np.isfinite(y)
        return self.I(self.r[q]), np.where(b, y, 0), b


def _bucati(n, cat=65536):
    return [slice(a, min(a + cat, n)) for a in range(0, n, cat)]


def _pe_toate(B, medie, D):
    """Media semințelor blocului B, cu greutățile date, pe toate rândurile lui D."""
    p, o = B.p.copy(), np.empty((len(D), B.n[-1]), "f4")
    B.p[:] = medie
    for q in _bucati(len(D)):
        o[q] = B.inainte(D.I(D.r[q])).mean(1)
    B.p[:] = p
    return o


def _pasii(A, V, G, samanta, drum):
    """Abaterea, partea dreaptă, perechile, partea liberă. Cu V (felia) caută unde se oprește fiecare; fără ea, repetă pașii din `drum`, potriviți la numărul de rânduri."""
    k, d, zar = len(A.h), len(A.I.a), np.random.default_rng(samanta)
    S, lot = int(G["seminte"]), _lot(A, G)
    pe_trecere = min(len(A), int(G["randuri"])) // lot
    pasi = [max(int(pe_trecere * G[c]), int(G["pasi_min"])) for c in ("treceri", "treceri_ls")]
    D = {"din": pasi} if drum is None else dict(drum)
    # 1. abaterea
    BL = Bloc(zar, S, d, G["straturi_ls"], k, G["unitate_ls"], A.p0)
    A.repetat = _repetate_ls(A)
    D["repetat_ls"] = [round(float(x), 1) for x in (A.repetat.mean(), A.repetat.max())]
    pl, x, ol = _coboara(BL, A, V, G, pasi[1], zar, *_abaterea(), None if drum is None else drum["oprit"][1] / drum["din"][1])
    D["abaterea"] = D.get("abaterea") if x is None else x
    A.l = _pe_toate(BL, pl, A)
    if V is not None:
        V.l = _pe_toate(BL, pl, V)
    # 2. partea dreaptă
    ad, F = len(G["straturi"]), {"liniar": np.zeros((d, k), "f4"), "perechi": [], "produse": np.zeros((0, k), "f4")}
    gol = {"ales": None, "drept_afara": 0.0, "drept_t": 0.0, "perechi": [], "ales_perechi": None, "perechi_afara": 0.0, "perechi_t": 0.0, "liberul": 0.0}
    D = {**gol, **D}
    if G["liniar"]:
        F["liniar"], D["ales"], x = _exact(A, lambda z, q: z, None, D["ales"])
        A.repetat = np.average(A.rep, axis=0, weights=A.gh)
        D["repetat"] = [round(float(x), 1) for x in (A.repetat.mean(), A.repetat.max())]
        if x:
            D["drept_afara"], D["drept_t"] = x
    # 3. perechile
    if G["perechi"]:
        if drum is None:
            D["perechi"], x = _perechi(A, F["liniar"], ad, int(G["perechi"]))
            D["perechi_afara"], D["perechi_t"] = x
        if D["perechi"]:
            F["perechi"] = D["perechi"]
            F["produse"], D["ales_perechi"], _ = _exact(A, lambda z, q: _fi(z, F["perechi"], ad), lambda z, q: _drept(z, F["liniar"], ad), D["ales_perechi"])
    # 4. partea liberă
    BM = Bloc(zar, S, d, G["straturi"], k, G["unitate"], 0.0)
    if drum is not None and drum["oprit"][0] == 0:
        pm, om = BM.p * 0, 0
    else:
        pm, x, om = _coboara(BM, A, V, G, pasi[0], zar, *_media(lambda z: _stiut(z, F, ad)), None if drum is None else drum["oprit"][0] / drum["din"][0])
        D["liberul"] = D["liberul"] if x is None else x
    BM.p[:], BL.p[:] = pm, pl
    if drum is None:
        D["oprit"] = [om, ol]
    return {**F, "retele": [(BM.retele(s), BL.retele(s)) for s in range(S)], "drum": D}


def _abaterea():
    """Ce învață blocul abaterii: (panta, nota), pentru `_coboara`. Ieșirea x = ln(scara Student)."""
    def panta(A, q, z, y, w, x):
        q2 = (y * y)[:, None] * np.exp(-2 * x)
        return w[:, None] * (1 - (NU + 1) * q2 / (NU + q2))

    def nota(V, z, y, bun, x):
        return float((np.where(bun, pierdere(0.0, V.p0, y) - pierdere(0.0, x, y), 0).mean(0) * V.gh).sum()) * 1e6
    return panta, nota


def _media(stiut):
    """Ce învață blocul liber al mediei: ce a rămas după `stiut(z)`, cu abaterea știută a fiecărui rând."""
    def panta(A, q, z, y, w, x):
        v = np.exp(-2 * A.l[q]) * A.kv
        e = (y - stiut(z))[:, None] - x
        return -((A.nu + 1) * w * v)[:, None] * e / (A.nu + e * e * v[:, None])

    def nota(V, z, y, bun, x):
        return _cat_aduce(_fara_trecut(x, V.t[V.r]), y - stiut(z), bun, V.l, V.gh, V.nu, V.kv)
    return panta, nota


def _coboara(B, A, V, G, pasi, zar, panta, nota, parte):
    """Coborâre pe pantă, cu loturi. Pe felie se judecă de 24 de ori greutățile mediate pe drum; se întoarce la locul cel mai bun (netezit pe trei opriri, ca să nu alegem un vârf de noroc).
    panta(A, q, z, y, greutăți, ieșirea [lot, S, k]) → panta pierderii după ieșire; nota(V, z, y, bun, ieșirea medie) → cât aduce pe felie, 0 = nimic.
    parte = se merge exact atât din drum, fără felie. → (greutățile alese, nota, pasul)."""
    lot, gh = _lot(A, G), A.gh
    c = G["strange"] / A.dovezi * B.credinta(gh, A.unic)
    n1 = B.S * B.n[0] * B.n[1]                               # primul strat: fiecare intrare, după cât de repetată e dovada ei; restul, după medie
    c[:n1] *= np.repeat(A.repetat.astype("f4"), B.S * B.n[1])
    c[n1:] *= float(A.repetat.mean())
    AD = Adam(B, c, G["pas"], pasi, pasi / 12)
    opriri = set(np.unique(np.linspace(pasi / 24, pasi, 24).astype(int)).tolist())
    cat = pasi if parte is None else max(int(round(parte * pasi)), 1)
    tinute, note, ordine, o = [(0, B.p.copy())], [0.0], zar.permutation(len(A)), 0
    if V is not None:
        zv, yv, bv = V.lot(np.arange(len(V)))
    for n in range(1, cat + 1):
        RESPIRA()
        if o + lot > len(ordine):
            ordine, o = zar.permutation(len(A)), 0
        q = np.sort(ordine[o:o + lot])
        o += lot
        z, y, bun = A.lot(q)
        tine: list = []
        x = B.inainte(z, tine)
        B.inapoi(tine, panta(A, q, z, y, np.where(bun, gh, 0).astype("f4") * (A.v[q] / lot)[:, None], x))
        AD.pas_nou()
        if V is not None and n in opriri:
            note.append(nota(V, zv, yv, bv, _cu(B, AD.medie, zv)))
            tinute.append((n, AD.medie.copy()))
    if V is None:
        return AD.medie, None, cat
    x = np.convolve(np.pad(note, 1, mode="edge"), np.ones(3) / 3, "valid")
    x[0] = 0.0
    i = int(x.argmax())
    return tinute[i][1], round(float(x[i]), 2), tinute[i][0]


def _lot(A, G):
    """La puține rânduri, loturi mai mici: aceiași pași, mai puțină muncă."""
    return min(int(G["lot"]), max(1024, len(A) // 50), len(A))


def _cu(B, medie, z):
    p = B.p.copy()
    B.p[:] = medie
    y = np.concatenate([B.inainte(z[q]).mean(1) for q in _bucati(len(z))])
    B.p[:] = p
    return y


def _fara_trecut(x, t):
    """Fiecare coloană fără media ei din zilele dinainte; în prima zi, zero (nu e nimic dinainte). Rândurile, în ordinea timpului."""
    from .examen import fara_trecut
    i = np.unique(t // C.ZI, return_inverse=True)[1]
    return np.stack([np.where(i > 0, fara_trecut(v.astype("f8"), i, i[-1] + 1), 0.0) for v in x.T], 1)


def _cat_aduce(m, e, bun, l, gh, nu=NU, kv=1.0):
    """Cât aduce media m peste ce se știa (e = ce a rămas), în milionimi de verosimilitate pe rând, la cea mai bună strângere a ei, cu semn: o părere bună, dar prea sigură pe ea, nu e aruncată."""
    v = np.exp(-2 * l) * kv
    a = np.where(bun, (nu + 1) * v * e * m / (nu + e * e * v), 0).mean(0)
    b = np.where(bun, (nu + 1) / (nu + 3) * v * m * m, 0).mean(0)
    return float((np.sign(a) * a * a / (2 * np.maximum(b, 1e-30)) * gh).sum()) * 1e6


# ---------- părțile socotite exact ----------
def _tarie(lin):
    n = np.sqrt((lin ** 2).sum(0))
    return np.where(n > 0, DREPT / np.maximum(n, 1e-12), 1.0).astype("f4")


def _drept(z, lin, adanc):
    """Partea dreaptă, trecută prin neuronii ei (tanh aproape drept, câte unul în fiecare din cele `adanc` straturi ascunse): exact ce va calcula rețeaua lipită."""
    s = _tarie(lin)
    x = z @ (lin * s)
    for _ in range(adanc):
        x = np.tanh(x)
    return x / s


COT, PERECHE, PATRAT, LEAGA, FI = 0.66, 0.5, 0.7, 0.6, 3.0     # unde e tanh cel mai strâmb; greutățile neuronilor așezați pe perechi


def _fi(z, perechi, adanc):
    """Produsul fiecărei perechi, așa cum îl fac neuronii ei: o cocoașă pe zi + zj minus una pe zi − zj, adunate de un neuron din al doilea strat. La i = j, o singură cocoașă."""
    i, j = np.array(perechi).T
    egal = i == j
    a, b = z[:, i], z[:, j]
    u = np.where(egal, PATRAT * a, PERECHE * (a + b))
    x = np.tanh(COT + u) + np.tanh(COT - u)
    w = PERECHE * (a - b)
    x -= np.where(egal, 2 * np.tanh(COT), np.tanh(COT + w) + np.tanh(COT - w))
    x *= LEAGA
    for _ in range(adanc - 1):
        x = np.tanh(x)
    return (FI * x).astype("f4")


def _stiut(z, F, adanc):
    """Ce spun părțile socotite exact: cea dreaptă și perechile."""
    x = _drept(z, F["liniar"], adanc)
    return x + _fi(z, F["perechi"], adanc) @ F["produse"] if F["perechi"] else x


def _exact(A, ce, stiut, ales=None, marimi=MARIMI, asemanari=ASEMANARI, bucati=BUCATI, nota=False, prudent=True, randuri=4_000_000):
    """Câte o regresie pe orizont, peste ce se știe deja, socotită exact dintr-o singură trecere: pentru fiecare bucată de timp, panta și curbura verosimilității Student, cu abaterea știută a
    fiecărui rând. ce(z, q) → [n, d'] după ce se învață, sau o listă de k astfel de tabele, dacă la fiecare orizont sunt altele; stiut(z, q) → [n, k] sau None; q = rândurile, în A.
    Credința dinainte: greutățile sunt mici (un semnal de atâtea abateri, împărțit între intrări), seamănă de la un orizont la vecinul lui și se pot aduna pe puține intrări; ea crește de câte ori e
    repetată dovada fiecărei intrări. Cât din fiecare se alege după cât aduc pe bucățile lăsate afară pe rând. → (greutățile [d', k], ce s-a ales, (cât aduc afară, t)). Cu `ales` dat nu mai caută; nota=True: spune totuși cât aduce."""
    f0 = ce(A.lot(np.arange(1))[0], np.arange(1))
    k, d = len(A.h), (f0[0] if isinstance(f0, list) else f0).shape[1] + 1      # ultima coloană: o constantă, din care se fac mediile zilelor dinainte
    lim, taie = _zilele(A, bucati)
    nz, J, u, w0 = len(lim) - 1, np.zeros((bucati, k, d, d)), A.unic, _incalzire(len(lim) - 1)
    Gz, Hz = np.zeros((nz, k, d)), np.zeros((nz, k, d))      # pe zile: panta și curbura fiecărei coloane
    sar = max(int(np.ceil(len(A) / randuri)), 1)             # peste patru milioane de rânduri, din `sar` în `sar`
    for zi in range(nz):
        b = int(np.searchsorted(taie, zi, "right")) - 1
        rz = np.arange(lim[zi] + zi % sar, lim[zi + 1], sar)
        for q in _bucati(len(rz)):
            RESPIRA()
            q = rz[q]
            z, y, bun = A.lot(q)
            y = y if stiut is None else y - stiut(z, q)
            x, unu = ce(z, q), np.ones((len(z), 1), "f4")
            x = [np.concatenate([v, unu], 1) for v in (x if isinstance(x, list) else [x])]
            v = np.exp(-2 * A.l[q]) * A.kv
            c = np.where(bun, u, 0) * A.v[q][:, None] * v * (A.nu + 1)
            p = c * y / (A.nu + y * y * v)
            c /= A.nu + 3
            for j in range(k):
                z = x[j % len(x)]
                w = z * c[:, j:j + 1]
                if zi >= w0:
                    J[b, j] += w.T @ z
                Gz[zi, j] += p[:, j] @ z
                Hz[zi, j] += w.sum(0)
    # din fiecare intrare se scoate media ei din zilele dinainte; primele zile numai fac media
    H1 = np.cumsum(Hz, 0)[w0 - 1:-1]
    med = np.zeros((nz, k, d - 1))
    med[w0:] = H1[..., :-1] / np.maximum(H1[..., -1:], 1e-30)
    Gc = np.where((np.arange(nz) >= w0)[:, None, None], Gz[..., :-1] - med * Gz[..., -1:], 0.0)
    g, d = np.zeros((bucati, k, d - 1)), d - 1
    J = J[:, :, :-1, :-1]
    for b in range(bucati):
        q = np.arange(max(taie[b], w0), taie[b + 1])
        g[b] = Gc[q].sum(0)
        for j in range(k):
            a = med[q, j].T @ Hz[q, j, :-1]
            J[b, j] += (med[q, j] * Hz[q, j, -1:]).T @ med[q, j] - a - a.T
    tilt = A.gh / u
    dep = np.abs(np.subtract.outer(np.arange(k), np.arange(k)))
    Ts = J.sum(0), g.sum(0)
    iu, ie = np.arange(k), np.arange(d)
    rep = _repetate(Gc, Ts[0][:, ie, ie])                    # [k, d]: de câte ori e numărată aceeași dovadă
    A.rep = rep
    rr = np.sqrt(rep.T[:, :, None] * rep.T[:, None, :])      # [d, k, k]

    def rezolva(J, g, marime, seamana, aduna):
        """(J + credința)⁻¹ g. Întâi cu aceeași credință pentru toate intrările; apoi, dacă `aduna`, cu ea mutată spre intrările care au arătat ceva (suma rămâne aceeași), de două ori."""
        K, f = np.linalg.inv(seamana ** dep) if k > 1 else np.ones((1, 1)), np.ones(d)
        for pas in range(3 if aduna else 1):
            S = np.zeros((k, d, k, d))
            S[:, ie, :, ie] = (d / marime ** 2 / f)[:, None, None] * rr * K
            S[iu, :, iu, :] += J
            x = np.linalg.solve(S.reshape(k * d, k * d), g.reshape(-1)).reshape(k, d)
            e = (x ** 2).mean(0)
            f = 1 - aduna + aduna * e / max(e.mean(), 1e-30)
        return x

    def afara(*p):
        """Pe fiecare bucată lăsată afară: (panta, curbura) câștigului, dacă s-ar merge în direcția învățată din celelalte."""
        o = []
        for b in range(bucati):
            x = rezolva(Ts[0] - J[b], Ts[1] - g[b], *p)
            o.append([sum(tilt[j] * (x[j] @ g[b, j]) for j in range(k)), sum(tilt[j] * (x[j] @ J[b, j] @ x[j]) for j in range(k))])
        return np.array(o)
    fisa = None
    if ales is None or nota:
        if ales is None:
            N = {(m, a, q): afara(m, a, q) for m in marimi for a in (asemanari if k > 1 else (0.0,)) for q in ADUNARI}
            ales = {x: v[:, 0] - 0.5 * v[:, 1] for x, v in N.items()}
            ales = _prudent(ales) if prudent else max(ales, key=lambda x: ales[x].sum())
            N = N[ales]
        else:
            N = afara(*ales[:3])
        # cât de departe în direcția aceea: panta de pe bucățile lăsate afară, strânsă (alegerea prudentă ia mărimi mai mici decât semnalul)
        r = N[:, 0].sum() / max(N[:, 1].sum(), 1e-30)
        t = r * N[:, 1].sum() / max(float(np.sqrt(((N[:, 0] - r * N[:, 1]) ** 2).sum())), 1e-30)
        ales = (*ales[:3], float(np.clip(r * (1 - 1 / t ** 2), 0.5, 8.0)) if t > 1.5 else 1.0)
        fisa = _afara(ales[3] * N[:, 0] - 0.5 * ales[3] ** 2 * N[:, 1], len(A))
    return ales[3] * rezolva(*Ts, *ales[:3]).T.astype("f4"), list(ales), fisa


def _incalzire(zile) -> int:
    """Câte zile de la început numai fac media dinainte, fără să fie dovezi."""
    return min(max(3, zile // 30), max(zile - 1, 1))


def _prudent(N: dict):
    """Dintre încercări ({(mărimea, …): câștigul pe bucăți}), cea mai mică mărime care nu e, dovedit, mai slabă decât cea mai bună: din zece bucăți, cea mai bună iese des și din noroc."""
    bun = max(N, key=lambda x: N[x].sum())
    for m in sorted({x[0] for x in N}):
        x = max((q for q in N if q[0] == m), key=lambda q: N[q].sum())
        e = N[bun] - N[x]
        if x == bun or e.mean() <= e.std(ddof=1) / len(e) ** 0.5:
            return x
    return bun


def _zilele(A, bucati) -> tuple:
    """(unde începe fiecare zi în rândurile lui A, unde începe fiecare bucată în zile)."""
    z = A.t[A.r] // C.ZI
    lim = np.r_[0, np.flatnonzero(np.diff(z)) + 1, len(z)]
    return lim, np.linspace(0, len(lim) - 1, bucati + 1).astype(int)


def _repetate(Gc, J) -> np.ndarray:
    """De câte ori e numărată aceeași dovadă: cât se împrăștie sumele pe zile întregi ale pantei, în jurul mediei lor (media e semnal, nu zgomot; zilele vecine pot fi legate), față de cât s-ar
    împrăștia dacă rândurile ar fi de sine stătătoare."""
    Gc = Gc - Gc.mean(0)
    S = (Gc ** 2).sum(0)
    S = np.maximum(S + (Gc[1:] * Gc[:-1]).sum(0), S)
    return np.clip(S / np.maximum(J, 1e-30) * (J > 1e-12), 1.0, 1e4)


def _repetate_ls(A) -> np.ndarray:
    """Aceeași socoteală pentru blocul abaterii, pe intrări [d]: volatilitatea vine și pleacă deodată pe toate piețele."""
    lim, taie = _zilele(A, BUCATI)
    k, d = len(A.h), len(A.I.a)
    G1, H1, V = np.zeros((len(lim) - 1, k, d + 1)), np.zeros((len(lim) - 1, d + 1)), np.zeros((k, d + 1))
    for zi in range(len(lim) - 1):
        RESPIRA()
        q = np.arange(lim[zi], lim[zi + 1], max((lim[zi + 1] - lim[zi]) // 4000, 1))      # patru mii de rânduri pe zi ajung
        z, y, bun = A.lot(q)
        z = np.concatenate([z, np.ones((len(z), 1), "f4")], 1)
        x = y * y * np.exp(-2 * A.p0.astype("f4"))
        p = np.where(bun, A.unic, 0) * (1 - (NU + 1) * x / (NU + x))
        G1[zi], H1[zi] = p.T @ z, z.sum(0)
        V += (p * p).T @ (z * z) / np.maximum(A.unic, 1e-9)[:, None]
    for b in range(BUCATI):                                  # fără media bucății
        q = slice(taie[b], taie[b + 1])
        G1[q] -= H1[q][:, None] * (G1[q][:, :, -1].sum(0) / max(H1[q][:, -1].sum(), 1.0))[None, :, None]
    return np.average(_repetate(G1, V)[:, :-1], axis=0, weights=A.gh)


def _afara(n, randuri) -> tuple:
    """Câștigul de pe bucățile lăsate afară: (milionimi de verosimilitate pe rând, t pe bucăți)."""
    return round(float(n.sum() / randuri * 1e6), 2), round(float(n.mean() / max(n.std(ddof=1) / len(n) ** 0.5, 1e-30)), 1)


def _perechi(A, lin, adanc, cate, randuri=1_500_000) -> tuple:
    """Perechile de intrări (și pătratele) al căror produs aduce ceva peste partea dreaptă. Toate deodată: panta și curbura fiecărui produs sunt două înmulțiri de matrice.
    Câte rămân (0 … `cate`) se hotărăște pe bucăți de timp lăsate afară pe rând, cu alegerea făcută din nou în fiecare: altfel cel mai norocos produs din o mie ar părea bun.
    → ([(i, j)], (cât aduc afară, t))."""
    d, k, u, tilt = len(A.I.a), len(A.h), A.unic, A.gh / A.unic
    lim, taie = _zilele(A, BUCATI)
    nz, sar = len(lim) - 1, max(int(np.ceil(len(A) / randuri)), 1)      # la multe rânduri, din `sar` în `sar`
    Gz, J, g, w0 = np.zeros((nz, k, d, d), "f4"), np.zeros((BUCATI, k, d, d)), np.zeros((BUCATI, k, d, d)), _incalzire(nz)
    H1, c1 = np.zeros((k, d, d)), np.zeros(k)                # din zilele dinainte: media fiecărui produs (altfel un pătrat ar fi și o constantă)
    for zi in range(nz):
        RESPIRA()
        q = np.arange(lim[zi] + (zi % sar), lim[zi + 1], sar)
        if not len(q):
            continue
        z, y, bun = A.lot(q)
        e, v = y - _drept(z, lin, adanc), np.exp(-2 * A.l[q]) * A.kv
        c = np.where(bun, u, 0) * A.v[q][:, None] * v * (A.nu + 1) * sar
        p, z2 = c * e / (A.nu + e * e * v), z * z
        c /= A.nu + 3
        p0, c0, b = p.sum(0), c.sum(0), int(np.searchsorted(taie, zi, "right")) - 1
        for j in range(k):
            h = ((z * c[:, j:j + 1]).T @ z).astype("f8")
            if zi >= w0:
                m = H1[j] / max(c1[j], 1e-30)
                Gz[zi, j] = (z * p[:, j:j + 1]).T @ z - m * p0[j]
                g[b, j] += Gz[zi, j]
                J[b, j] += (z2 * c[:, j:j + 1]).T @ z2 - 2 * m * h + c0[j] * m * m
            H1[j] += h
            c1[j] += c0[j]
    J = np.maximum(J, 1e-30)
    rep = np.stack([_repetate(Gz[:, j].astype("f8"), J[:, j].sum(0)) for j in range(k)])
    del Gz
    cr = rep / 0.02 ** 2                                     # credința: un semnal de două sutimi de abatere, numărată de câte ori e repetată dovada

    def alege(Sg, SJ):
        x = Sg / (SJ + cr)
        c = np.triu(np.einsum("jkl,j->kl", 0.5 * x * Sg / rep, tilt))
        return x, np.unravel_index(np.argsort(-c, axis=None)[:cate], c.shape)
    n = np.zeros((BUCATI, cate + 1))
    for b in range(BUCATI):
        x, (i, j) = alege(g.sum(0) - g[b], J.sum(0) - J[b])
        n[b, 1:] = np.cumsum(tilt @ (x[:, i, j] * g[b][:, i, j] - 0.5 * x[:, i, j] ** 2 * J[b][:, i, j]))
    c = _prudent({(m,): n[:, m] for m in range(cate + 1)})[0]
    _, (i, j) = alege(g.sum(0), J.sum(0))
    return [(int(a), int(b)) for a, b in zip(i[:c], j[:c])], _afara(n[:, c], len(A)) if c else (0.0, 0.0)


def _lipeste(M, s, a) -> list:
    """Toate părțile seminței s, scrise ca o singură rețea: în fiecare strat, unul lângă altul, neuronii părții drepte, cei ai perechilor, cei liberi, cei ai abaterii, cu zero între ele.
    Ieșirile: mediile, apoi abaterile. a = {partea: [k]}: cât rămâne din fiecare parte a mediei, după calibrare."""
    (A, B), lin, per, k = M["retele"][s], M["liniar"], M["perechi"], M["liniar"].shape[1]
    if len(A) != len(B):
        raise ValueError("blocul mediei și cel al abaterii trebuie să aibă la fel de multe straturi")
    t, P, L, d, o = _tarie(lin), len(per), len(A), lin.shape[0], []
    W1, b1, W2, b2 = np.zeros((d, 4 * P), "f4"), np.full(4 * P, COT, "f4"), np.zeros((4 * P, P), "f4"), np.zeros(P, "f4")
    for p, (i, j) in enumerate(per):
        for q, (si, sj) in enumerate(((1, 1), (-1, -1), (1, -1), (-1, 1))):
            if i != j:
                W1[i, 4 * p + q], W1[j, 4 * p + q], W2[4 * p + q, p] = PERECHE * si, PERECHE * sj, LEAGA * (1 if q < 2 else -1)
            elif q < 2:
                W1[i, 4 * p + q], W2[4 * p + q, p] = PATRAT * si, LEAGA
        b2[p] = -2 * LEAGA * np.tanh(COT) if i == j else 0.0
    iesire = [np.diag(np.asarray(a["drept"], "f4") / t), FI * M["produse"] * np.asarray(a["perechi"], "f4")]      # neuronii exacți → medii
    zero, kb = np.zeros(k, "f4"), B[-1][0].shape[1]
    for l in range(L):
        bl = [[lin * t, zero], [W1, b1]] if l == 0 else [[np.eye(k, dtype="f4"), zero], [W2, b2] if l == 1 else [np.eye(P, dtype="f4"), np.zeros(P, "f4")]]
        liber, abat = (A[l][0] * np.asarray(a["liber"], "f4"), A[l][1] * np.asarray(a["liber"], "f4")) if l == L - 1 else A[l], B[l]
        if l == L - 1:                                       # ultimul strat: toate cele trei părți se adună în aceleași medii
            ex = iesire if L > 2 else [iesire[0], W2 @ iesire[1]]
            W = np.concatenate([ex[0], ex[1], liber[0]])
            W = np.concatenate([np.concatenate([W, np.zeros((len(W), kb), "f4")], 1), np.concatenate([np.zeros((len(abat[0]), k), "f4"), abat[0]], 1)])
            o.append((W.astype("f4"), np.concatenate([liber[1] + (0 if L > 2 else b2 @ iesire[1]), abat[1]]).astype("f4")))
        elif l == 0:
            o.append((np.concatenate([x[0] for x in (*bl, liber, abat)], 1).astype("f4"), np.concatenate([x[1] for x in (*bl, liber, abat)]).astype("f4")))
        else:
            tot = [*bl, liber, abat]
            W, i, j = np.zeros((sum(x[0].shape[0] for x in tot), sum(x[0].shape[1] for x in tot)), "f4"), 0, 0
            for x, _ in tot:
                W[i:i + x.shape[0], j:j + x.shape[1]] = x
                i, j = i + x.shape[0], j + x.shape[1]
            o.append((W, np.concatenate([x[1] for x in tot]).astype("f4")))
    return o


def brut(M, X, scara=None, randuri=None) -> dict:
    """Ce spune modelul înainte de calibrare, pe rândurile cerute: {"drept", "perechi", "liber", "l" (ln scară)}, fiecare [n, k]."""
    I = Intrari(X, scara, M["med"], M["ab"], M["ix"])
    r, k = np.arange(len(X)) if randuri is None else np.asarray(randuri), len(M["h"])
    o, S, ad = {x: np.zeros((len(r), k), "f4") for x in (*PARTI, "l")}, len(M["retele"]), len(M["gene"]["straturi"])
    for q in _bucati(len(r)):
        z = I(r[q])
        o["drept"][q] = _drept(z, M["liniar"], ad)
        if M["perechi"]:
            o["perechi"][q] = _fi(z, M["perechi"], ad) @ M["produse"]
        o["liber"][q] = sum(R.treci(A, z) for A, _ in M["retele"]) / S
        o["l"][q] = sum(R.treci(B, z) for _, B in M["retele"]) / S
    return o


# ---------- calibrarea ----------
A_MIN, A_MAX = 0.02, 1.5                                     # fără dovadă rămâne numai direcția, de cincizeci de ori mai încet
ZILE_CAL = 9                                                 # sub atâtea zile nu se crede nimic


def _strange(x, e, v, zi):
    """Cât din părerea x merită păstrat: panta a a lui e după x, cu eroarea ei socotită din zile întregi (cele vecine pot fi legate), strânsă de două ori: 1 / (1 + eroare²), fiindcă dinainte credem
    că a e de ordinul lui 1, nu 3; și 1 − 1/t², deci la t = 1 sau mai puțin nu rămâne nimic. → (a, t)."""
    jos = float((v * x * x).sum())
    if jos <= 1e-12 or zi[-1] + 1 < ZILE_CAL:
        return 0.0, 0.0
    a = float((v * x * e).sum()) / jos
    u = np.bincount(zi, v * x * (e - a * x))
    t = a * jos / max(float(u @ u + u[1:] @ u[:-1]), float(u @ u), 1e-30) ** 0.5
    return (min(a / (1 + (a / t) ** 2) * (1 - 1 / t ** 2), A_MAX) if t > 1 else 0.0), t


def _indreptare(l, y, cate=400_000, zar=0) -> tuple:
    """(c, d) cu care abaterea c + d·l explică cel mai bine y; c trece și de la scara Student la abatere."""
    r = slice(None) if len(y) <= cate else np.sort(np.random.default_rng(zar).choice(len(y), cate, replace=False))
    y, l, bun = y[r].astype(float), l[r].astype(float), (-np.inf, 0.0, 0.0)
    for d in np.linspace(0, 1.25, 11) if l.std() > 1e-4 else (0.0,):
        c = float(scara_student((y * np.exp(-d * l))[:, None])[0])
        bun = max(bun, (-float(pierdere(0.0, c + d * l, y).mean()), c, d))
    return bun[1] + ABATERE_NU, bun[2]


def calibreaza(x, y, t, cate=400_000, zar=0) -> dict:
    """Din rânduri pe care modelul nu le-a văzut: cât rămâne din fiecare parte a mediei și cum se îndreaptă abaterea. x: ce dă `brut`; y țintele [n, k].
      a      {partea: [k]}: cât înseamnă, de fapt, „1” spus de fiecare; pe rând, fiecare plătită numai pentru ce adaugă peste cele dinainte
      b      scoate părerea constantă: o rețea care spune mereu „urcă puțin” a ținut minte perioada, nu știe ceva
      c, d   ls = c + d·l, cele mai bune în verosimilitate; c trece și de la scara Student la abatere"""
    k = y.shape[1]
    o = {"a": {p: np.zeros(k) for p in PARTI}, "t": {p: np.zeros(k) for p in PARTI}, "b": np.zeros(k), "c": np.full(k, ABATERE_NU), "d": np.ones(k), "zile": np.zeros(k, int)}
    o["a"]["drept"][:] = A_MIN
    for j in range(k):
        q = np.flatnonzero(np.isfinite(y[:, j]) & np.isfinite(x["l"][:, j]))
        if len(q) < 1000:
            continue
        o["c"][j], o["d"][j] = _indreptare(x["l"][q, j], y[q, j], cate, zar)
        v = np.exp(-2 * np.clip(o["c"][j] + o["d"][j] * x["l"][q, j].astype(float), *R.LS_LIM))
        e, zi = np.clip(y[q, j], -12, 12).astype(float), np.unique(t[q] // C.ZI, return_inverse=True)[1]
        o["zile"][j] = zi[-1] + 1
        for p in PARTI:
            u = x[p][q, j].astype(float)
            med = float(u.mean())
            u = _fara_trecut(u[:, None], t[q])[:, 0]         # panta se socotește fără media zilelor dinainte; b scoate media întreagă, care la rândurile judecate de acum e deja trecut
            a, o["t"][p][j] = _strange(u, e, v, zi)
            e = e - a * u
            o["a"][p][j] = max(a, A_MIN) if p == "drept" else a
            o["b"][j] -= o["a"][p][j] * med
    return o


# ---------- mersul înainte ----------
def ferestre(prima, refa=3, invata_pana=C.T_ALEGERE, pana_la=C.T_PROBA) -> list:
    """[(de la, până la)]: ce judecă fiecare model. Se învață din nou la fiecare `refa` luni, până la `invata_pana`; de acolo încolo (alegerea, stratul 2, examenul) vorbește ultimul model, înghețat."""
    o, t = [], int(prima)
    while t < invata_pana:
        u = t
        for _ in range(refa):
            u = C.margini_luna(C.luna(u))[1]
        o.append((t, min(u, invata_pana)))
        t = o[-1][1]
    return o + ([(max(t, invata_pana), pana_la)] if pana_la > max(t, invata_pana) else [])


def coloanele(nume, grup, gene=None) -> list:
    """Coloanele pe care le vede creierul: fără grupurile lăsate afară (`fara`) și fără rezervă, în afară de intrările primite (`cu`: numele lor)."""
    fara, cu = set((gene or {}).get("fara") or ()), set((gene or {}).get("cu") or ())
    return [j for j, (n, g) in enumerate(zip(nume, grup)) if g not in fara and (g != C.PRIMITE or n in cu)]


def mers_inainte(X, Y, t, nume, grup, gene=None, scara=None, w=None, om=None, prima=C.t_utc("2025-01-01"), refa=3, h=None, zar=0, spune=None, invata_pana=C.T_ALEGERE, pana_la=C.T_PROBA, si_din=None) -> dict:
    """O parte, judecată numai pe rânduri nevăzute. Rândurile în ordinea timpului. Fiecare fereastră e judecată de un model care a învățat din ținte terminate cu cel puțin 24 de ore înaintea ei
    și e calibrată din ferestrele dinainte (prima, din felia ei de timp).
    si_din = (de la, până la): modelul care rămâne (ultima fereastră) învață și din rândurile acestea, de după ce judecă (zilele vii), cu țintele încheiate până la capătul lor.
    → {"rand0": primul rând judecat (cele de mai jos încep de la el), "m", "ls" [n − rand0, 5]: NaN unde nu s-a judecat; "invatat_pana"; "parte": modelul ultimei ferestre, calibrat; "pasi"}."""
    h = list(range(C.H)) if h is None else list(h)
    if (np.diff(t) < 0).any():
        raise ValueError("rândurile trebuie să fie în ordinea timpului")
    F, r0 = ferestre(prima, refa, invata_pana, pana_la), int(np.searchsorted(t, prima))
    n, t1 = len(X) - r0, t[r0:]
    br = {x: np.full((n, len(h)), np.nan, "f2") for x in (*PARTI, "l")}
    m, ls, vazut, pasi, P = np.full((n, C.H), np.nan, "f4"), np.full((n, C.H), np.nan, "f4"), np.zeros(n, np.int64), [], None
    hmax = int(C.H_S[h[-1]])
    if len(ix := coloanele(nume, grup, gene)) < len(nume):
        gene = {**(gene or {}), "ix": ix}
    for i, (a, b) in enumerate(F):
        r = np.arange(np.searchsorted(t, a - PAUZA_S - hmax, "right"))
        j = np.arange(np.searchsorted(t1, a), np.searchsorted(t1, b))
        if not len(j):
            continue
        c = np.flatnonzero(np.isfinite(br["l"][:max(len(r) - r0, 0), 0]))      # rândurile judecate până acum, cu țintele încheiate
        if si_din is not None and i == len(F) - 1:
            u, v = max(int(si_din[0]), b + PAUZA_S + hmax), int(si_din[1]) - hmax
            r = np.concatenate([r, np.arange(np.searchsorted(t, u), max(np.searchsorted(t, v, "right"), np.searchsorted(t, u)))])
        vechi = len(np.unique(t1[c] // C.ZI)) >= 60
        try:
            M = invata(X, Y, t, gene, scara, w, r, [zar, i], spune, h, reface=vechi and i == len(F) - 1)      # modelul care rămâne înghețat învață și din ultima felie
        except ValueError as e:
            if spune:
                spune(f"{C.luna(a)}: {e}")
            continue
        x = brut(M, X, scara, j + r0)
        for u, v in x.items():
            br[u][j] = v
        f = c + r0 if vechi else M["felie"]
        cal = calibreaza({u: v[c] for u, v in br.items()} if vechi else brut(M, X, scara, f), Y[f][:, h], t[f])
        ix = range(len(nume)) if M["ix"] is None else M["ix"]
        P = R.parte([nume[u] for u in ix], [grup[u] for u in ix], M["med"], M["ab"], [_lipeste(M, s, cal["a"]) for s in range(len(M["retele"]))], h, None if om is None else [om[u] for u in ix],
                    cal={u: cal[u] for u in ("b", "c", "d")})
        m[np.ix_(j, h)], ls[np.ix_(j, h)] = R.calibreaza(P, np.concatenate([sum(x[u] * cal["a"][u].astype("f4") for u in PARTI), x["l"]], 1))
        vazut[j] = max(M["invatat_pana"], int(t[r[-1]]) + hmax)
        pasi.append({"de_la": int(a), "pana_la": int(b), "invatat_de_la": M["de_la"], "zile": M["zile"], "randuri": M["randuri"], "secunde": M["secunde"], "drum": M["drum"], "calibrat_din": "lunile judecate până atunci" if vechi else "felia de timp a modelului",
                     "a": {u: np.round(v, 3).tolist() for u, v in cal["a"].items()}, "t": {u: np.round(v, 1).tolist() for u, v in cal["t"].items()}, "intrari_tari": _tari(M["liniar"], P["intrari"], h),
                     "perechi": [f"{P['intrari'][u]} × {P['intrari'][v]}" for u, v in M["perechi"]]})
        if spune:
            f = lambda u: "[" + " ".join(f"{v:.2f}" for v in u) + "]"
            spune(f"{C.luna(a)}–{C.luna(b - 1)}: {M['randuri']} rânduri, {M['secunde']} s; rămâne " + ", ".join(f"{u} {f(cal['a'][u])} (t {f(cal['t'][u])})" for u in PARTI)
                  + f", din {pasi[-1]['calibrat_din']}; tari: {', '.join(pasi[-1]['intrari_tari'])}; perechi: {', '.join(pasi[-1]['perechi']) or 'niciuna'}")
    if P is None:
        raise ValueError("nicio fereastră cu destule date")
    return {"rand0": r0, "m": m, "ls": ls, "invatat_pana": vazut, "parte": P, "pasi": pasi}


def _tari(lin, nume, h, cate=5) -> list:
    """Intrările pe care se sprijină cel mai mult partea dreaptă, cu semnul lor la orizontul unde trag cel mai tare."""
    x = np.abs(lin).max(1)
    o = np.argsort(-x)[:cate]
    return [f"{nume[i]} {'+' if lin[i, np.abs(lin[i]).argmax()] > 0 else '−'}{x[i] * 1000:.1f}‰ la {C.ORIZONTURI[h[int(np.abs(lin[i]).argmax())]]}" for i in o if x[i] > 0]


# ---------- scurgerile din viitor ----------
def cauta_scurgeri(X, Y, t, piata, nume, scara=None, cate=400_000, zar=0) -> list:
    """Intrările care știu prea multe. Y [n, 5] = r0/s sau mișcarea proprie. O intrare e trecută pe listă dacă
      · legătura ei cu ce urmează e de cel puțin 0,10 la vreun orizont, zi după zi (t peste 6): nimic cinstit nu e atât de bun, sau
      · are legătură clară (0,03; t peste 8), dar aceeași intrare, mai veche cu 15 minute, nu mai știe nici un sfert: ori un semnal foarte scurt, ori ora aflării e greșită. Se verifică la sursă.
    Cele care se schimbă în mai puțin de 20 de zile (constante, evenimente rare) nu se judecă: o potrivire din câteva zile nu dovedește nimic."""
    from .examen import corelatii, fara_trecut, t_zile
    r = np.arange(len(X)) if len(X) <= cate else np.sort(np.random.default_rng(zar).choice(len(X), cate, replace=False))
    v = C.aliniaza(t[r] - C.PAS_S, piata[r], t, piata)
    zi, nz = np.unique(t[r] // C.ZI, return_inverse=True)[1], len(np.unique(t[r] // C.ZI))
    x, xv = _brute(X, r, scara), _brute(X, np.maximum(v, 0), scara)
    xv[v < 0] = np.nan
    med, ab = norme(X, scara)
    x, xv = (np.clip((q - med) / ab, -5, 5) for q in (x, xv))
    o = []
    for i, n in enumerate(nume):
        for j in range(C.H):
            y = np.clip(Y[r, j], -12, 12).astype(float)
            q = np.isfinite(y) & np.isfinite(x[:, i]) & np.isfinite(xv[:, i])
            if q.sum() < 1000:
                continue
            a = fara_trecut(x[q, i].astype(float), zi[q], nz)
            if (np.bincount(zi[q], np.abs(a), nz) > 1e-3 * np.bincount(zi[q], minlength=nz)).sum() < 20:
                break
            (c, tc), (cv, _) = (t_zile(corelatii(zi[q], nz, z, y[q])) for z in (a, fara_trecut(xv[q, i].astype(float), zi[q], nz)))
            if (abs(c) >= 0.10 and abs(tc) >= 6) or (abs(c) >= 0.03 and abs(tc) >= 8 and abs(cv) < 0.25 * abs(c)):
                o.append({"intrare": n, "orizont": C.ORIZONTURI[j], "cor": round(c, 4), "t": round(tc, 1), "cu_15_minute_mai_veche": round(cv, 4),
                          "de_ce": "prea bună ca să fie adevărată" if abs(c) >= 0.10 else "știe numai clipa aceea: verificați ora aflării"})
                break
    return o


# ---------- un simț, de la intrări la examen ----------
def _tinte_pe_randuri(dosar, t, p, clasa, r0, cu_factor, **kw):
    """Lună cu lună, ca să nu stea toate țintele în memorie: Y [n, 5] mișcarea proprie, în abateri; de la rândul r0 și k = beta·sf/s, y0 = r0/s; și mișcarea claselor, câte un rând pe (t, clasă)."""
    if C.citeste_tinte.__module__ != C.__name__:
        raise RuntimeError("comun.citeste_tinte a fost înlocuit: primul minut de după t se scade deja acolo, a doua oară ar strica țintele")
    Y, k, y0 = np.full((len(t), C.H), np.nan, "f4"), np.full((len(t) - r0, C.H), np.nan, "f4"), np.full((len(t) - r0, C.H), np.nan, "f4")
    F: dict = {"t": [], "clasa": [], "Y": []}
    for a, b in C.bucati_timp(int(t[0]), int(t[-1]) + 1):
        j = np.arange(*np.searchsorted(t, (a, b)))
        if not len(j):
            continue
        T = C.citeste_tinte(dosar, a, b, ("r0", "s", "beta", "f", "sf"), **kw)
        if not len(T["t"]):
            continue
        i = C.aliniaza(t[j], p[j], T["t"], T["piata"])
        j, i = j[i >= 0], i[i >= 0]
        Y[j] = C.y_propriu(T)[i]
        q = j >= r0
        k[j[q] - r0], y0[j[q] - r0] = (T["beta"] * T["sf"] / T["s"])[i[q]], (T["r0"] / T["s"])[i[q]]
        if cu_factor:
            c = np.asarray(clasa)[T["piata"]]
            _, u = np.unique(T["t"] // 60 * 8 + c, return_index=True)
            for x, v in (("t", T["t"][u]), ("clasa", c[u]), ("Y", C.y_factor(T)[u])):
                F[x].append(v)
    for x in (Y, k, y0):
        x[~np.isfinite(x)] = np.nan
    return Y, k, y0, {x: np.concatenate(v) for x, v in F.items()} if cu_factor else None


def simt(id_, propriu, dosar_tinte, clasa, factor=None, dosar_iesiri=None, model=None, gene=None, gene_factor=None, prima=C.t_utc("2025-01-01"), refa=3, h=None, zar=0, cost_pb=25.0, incercari=1,
         amestec=False, spune=print, perioade=("invatat", "alegere"), invata_pana=C.T_ALEGERE, pana_la=C.T_PROBA, deschide=None, viu=False, protocol=None, si_din=None, **meta) -> dict:
    """Un simț întreg: învață mers înainte, calibrează, scrie ieșirile și creierul, dă examenul.
      propriu   {"t" [n], "piata" [n], "X" [n, d], "nume" [d], "grup" [d], și, dacă sunt: "scara" [d], "om" [d], "ok" [n]}: rândurile grilei, în ordinea (t, piață).
                X mare: int16 cu scară (−32768 = lipsă). Peste vreo zece milioane de rânduri, înainte de 1.07.2026 se poate păstra numai un rând pe oră și piață, pe sferturi de oră diferite de la o
                piață la alta (gene={"pas_s": 3600}): la 60 și 240 de minute nu se pierde aproape nimic
      factor    la fel, câte un rând pe (t, clasă): {"t", "clasa", "X", "nume", "grup", …}; None = simțul nu spune nimic despre clasa întreagă
      clasa     [piețe], din comun.clase(piete)
      prima     prima lună judecată (înainte de ea numai se învață);  refa = la câte luni se învață din nou
      cost_pb   dus-întors: un număr sau câte unul pe piață
      amestec   True = aceeași rutină, cu zilele țintelor amestecate: trebuie să iasă zero (nu scrie nimic pe disc)
      incercari câte variante ale simțului s-au încercat până acum (se scrie în fișă)
      perioade  ce se arată la examen: nume din comun.PERIOADE sau (nume, de la, până la)
      invata_pana, pana_la, deschide, viu: numai pentru noapte și pentru deschiderea lunii de probă
      si_din    (de la, până la): modelul care rămâne învață și din rândurile acestea (zilele vii), iar ce a spus el pe zilele de alegere e atunci „încrucișat”: nu a văzut rândul, dar a văzut zile de după el
    După 30.06.2026 nu se mai învață: 1.07–22.11 e judecat de un singur model, înghețat. Examenul arată numai perioadele cerute: 15.10–22.11 rămâne pentru stratul 3."""
    from . import examen as E
    v = R.valori_de_acum(id_)                                # unitățile intrărilor, din codul simțului: creierul le ține minte, iar la încărcare se compară cu codul de atunci
    fara = [x for n, D in (("propriu", propriu), ("factor", factor or {"nume": []})) for x in D["nume"] if v is not None and x not in v.get(n, {})]
    if fara and spune:
        spune(f"{id_}: {len(fara)} intrări nu au unitatea scrisă în VALORI; dacă li se schimbă, nu se va vedea: {', '.join(fara[:8])}")
    if lipsa := set((gene or {}).get("cu") or ()) - {n for n, g in zip(propriu["nume"], propriu["grup"]) if g == C.PRIMITE}:
        raise ValueError(f"{id_}: gena „cu” cere intrări care nu sunt în rezervă: {', '.join(sorted(lipsa))}")
    t, p, h = np.asarray(propriu["t"], np.int64), np.asarray(propriu["piata"]), list(C.ORIZONTURI_SIMT.get(id_, range(C.H)) if h is None else h)
    paza = {"deschide": deschide, "viu": viu, "protocol": protocol}
    C.pazeste(t, **paza)
    if (np.diff(C.cheie(t, p)) <= 0).any():
        raise ValueError("rândurile trebuie să fie în ordinea (t, piață), fiecare o singură dată")
    r0 = int(np.searchsorted(t, prima))
    Y, k, y0, F = _tinte_pe_randuri(dosar_tinte, t, p, clasa, r0, factor is not None, **paza)
    if propriu.get("ok") is not None:
        Y[np.asarray(propriu["ok"]) == 0] = np.nan
    harta = E.harta_zilelor(t, np.random.default_rng([zar, 77]), [prima, *(C.PERIOADE[x][0] for x in C.PERIOADE)]) if amestec else None
    if amestec:
        a = E.zile_amestecate(t, p, harta=harta)
        Y = np.where(a[:, None] >= 0, Y[np.maximum(a, 0)], np.nan)
        a = E.zile_amestecate(t[r0:], p[r0:], harta=harta)
        k, y0 = (np.where(a[:, None] >= 0, x[np.maximum(a, 0)], np.nan) for x in (k, y0))
        if spune:
            spune("ținte din alte zile: tot ce urmează trebuie să fie zero")
    kw = {"prima": prima, "refa": refa, "h": h, "zar": zar, "spune": spune, "invata_pana": invata_pana, "pana_la": pana_la, "si_din": si_din}
    A = mers_inainte(propriu["X"], Y, t, propriu["nume"], propriu["grup"], gene, propriu.get("scara"), om=propriu.get("om"), **kw)
    del Y
    parti, pasi, mf, lf = {"propriu": A["parte"]}, {"propriu": A["pasi"]}, None, None
    ok = A["invatat_pana"] > 0
    if propriu.get("ok") is not None:
        ok &= np.asarray(propriu["ok"])[r0:] != 0
    t, p, vazut = t[r0:], p[r0:], A["invatat_pana"]
    if factor is not None:
        tf, cf = np.asarray(factor["t"], np.int64), np.asarray(factor["clasa"])
        j = C.aliniaza(tf, cf, F["t"], F["clasa"])
        Yf = np.where(j[:, None] >= 0, F["Y"][np.maximum(j, 0)], np.nan).astype("f4")
        Yf[~np.isfinite(Yf)] = np.nan
        if amestec:
            a = E.zile_amestecate(tf, cf, harta=E.harta_zilelor(tf, np.random.default_rng([zar, 77]), [prima, *(C.PERIOADE[x][0] for x in C.PERIOADE)]))
            Yf = np.where(a[:, None] >= 0, Yf[np.maximum(a, 0)], np.nan)
        B = mers_inainte(factor["X"], Yf, tf, factor["nume"], factor["grup"], gene_factor or gene, factor.get("scara"), om=factor.get("om"), **kw)
        parti["factor"], pasi["factor"] = B["parte"], B["pasi"]
        j = C.aliniaza(t, np.asarray(clasa)[p], tf[B["rand0"]:], cf[B["rand0"]:])
        mf, lf = (np.where(j[:, None] >= 0, B[x][np.maximum(j, 0)], np.nan) for x in ("m", "ls"))
        vazut = np.maximum(vazut, np.where(j >= 0, B["invatat_pana"][np.maximum(j, 0)], 0))
    m, ls0 = R.aduna(A["m"], A["ls"], mf, lf, k, 1.0, 1.0)
    del A, mf, lf, k
    # îndreptarea abaterii întregi, tot din lunile dinainte (prima fereastră rămâne cum e)
    suma, ls = {"c": np.zeros(C.H), "d": np.ones(C.H)}, ls0.copy()
    for a, b in [(x["de_la"], x["pana_la"]) for x in pasi["propriu"]]:
        q, q2 = np.arange(np.searchsorted(t, a - C.H_S[-1] - PAUZA_S, "right")), slice(*np.searchsorted(t, (a, b)))
        for u in h:
            f = q[np.isfinite(ls0[q, u]) & np.isfinite(y0[q, u])]
            if len(f) >= 1000 and len(np.unique(t[f] // C.ZI)) >= 20:
                suma["c"][u], suma["d"][u] = _indreptare(ls0[f, u], y0[f, u])
        ls[q2] = R.indreapta({"suma": suma}, ls[q2])
    del ls0, y0
    bun = np.isfinite(m) & np.isfinite(ls) & ok[:, None]
    j = bun.any(1)
    O, vazut = {"t": t[j], "piata": p[j], "m": np.where(bun, m, 0)[j].astype("f4"), "ls": np.where(bun, ls, 0)[j].astype("f4"), "ok": bun[j]}, vazut[j]
    del m, ls, bun
    # de_la, zile: prima zi din care a învățat modelul care rămâne și din câte zile (cele care au rânduri)
    fisa, ex = {"incercari": int(incercari), "zar": int(zar), "gene": {**GENE, **(gene or {})}, "de_la": pasi["propriu"][-1]["invatat_de_la"], "zile": pasi["propriu"][-1]["zile"], "pasi": pasi, **meta}, {}
    for x in perioade:
        x, *ab = (x, *C.PERIOADE[x]) if isinstance(x, str) else x
        a, b = np.searchsorted(O["t"], ab)
        if len(np.unique(O["t"][a:b] // C.ZI)) >= 5:
            T = C.citeste_tinte(dosar_tinte, int(O["t"][a]), int(O["t"][b - 1]) + 1, ("r0", "r1", "s"), **paza)
            if amestec:                                      # judecata, pe aceleași ținte străine din care a învățat
                z = E.zile_amestecate(T["t"], T["piata"], harta=harta)
                T = {"t": T["t"], "piata": T["piata"], **{y: np.where(z[:, None] >= 0, T[y][np.maximum(z, 0)], np.nan) for y in ("r0", "r1", "s")}}
            ex[x] = E.examineaza(T, {y: v[a:b] for y, v in O.items()}, clasa, cost_pb if np.ndim(cost_pb) == 0 else np.asarray(cost_pb)[T["piata"]], h, zar=zar, amestecuri=0 if amestec else 10)
            if spune:
                spune(E.raport(ex[x], f"{id_}, {x}"))
    fisa["examen"] = ex
    creier = R.creier(id_, "simt", parti, suma, **fisa)
    if not amestec:
        if dosar_iesiri is not None:
            C.scrie_iesiri(dosar_iesiri, id_, **O, invatat_pana=vazut if si_din is None else np.minimum(vazut, O["t"]), incercari=int(incercari), **({} if si_din is None else {"incrucisat": True, "si_din": [int(x) for x in si_din]}))
        if model is not None:
            R.salveaza(model, creier)
    return {"creier": creier, "iesiri": O, "examen": ex, "pasi": pasi}
