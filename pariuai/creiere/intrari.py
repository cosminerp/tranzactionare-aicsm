"""Ce văd creierele: o singură funcție de intrări, aceeași pentru istoric și pentru viu (numpy curat).

Drumul: tranzacțiile publice ale unui minut → `aduna` → 12 numere pe piață (FLUX); la ele se pun 6 numere știute la începutul minutului (STARE); `calculeaza` face din ultimele 24 de ore
intrările fiecărei piețe și părți. Pe viu se folosește `Colector`, care cheamă exact aceleași două funcții.

Fiecare piață are două rânduri, câte unul pe parte: 0 = cumpărarea noastră (o umplu vânzătorii grăbiți), 1 = vânzarea noastră (o umplu cumpărătorii grăbiți). Tot ce are sens (mișcări,
dezechilibru, finanțare) e întors după parte, deci creierul e același pentru amândouă: „n” = tranzacții care ne-ar lovi pe noi, „o” = cele de pe partea opusă, mișcare + = prețul urcă
când cumpărăm sau coboară când vindem.

Timpul: rândul i = minutul care începe la T_i. Intrările lui folosesc STAREA de la T_i și FLUXURILE minutelor dinainte (i−1, i−2…), niciodată ale minutului i. Lipsa datelor nu e eroare:
un preț necunoscut (NaN) înseamnă „nicio mișcare”, un minut fără date e un minut fără tranzacții."""
from __future__ import annotations

import datetime as _dt

import numpy as np

VERSIUNE = 1
BRATE = (1.0, 1.5, 2.0, 2.5, 3.5, 5.0)                       # lățimile încercate: distanța de preț = S/2 + k · sigma
PARTI = ("cumparare", "vanzare")
FLUX = ("ub", "us", "nb", "ns", "ab", "as", "db", "ds", "lb", "ls", "eb", "es")
# pe minut, pe felul celui grăbit (b = cumpărători, s = vânzători): u USD; n valuri; a USD tranzacționați la peste 7 pb de începutul valului; d adâncimea celui mai adânc val (pb);
# l USD din lichidări; e suma distanțelor (pb) dintre începutul fiecărui val și marcaj
STARE = ("F", "dif", "S", "sigma", "fin", "adv")
# la începutul minutului: F prețul corect (reper × diferența obișnuită); dif diferența Kraken–Binance din minutul dinainte față de cea obișnuită (pb; 0 fără Binance);
# S spreadul obișnuit (24 h, pb); sigma abaterea pe 1 minut (pb); fin finanțarea relativă pe oră; adv volumul mediu zilnic (USD, 14 zile)
CAMPURI = FLUX + STARE
NF, NS = len(FLUX), len(STARE)
MEMORIE = 1440                                               # câte minute dinainte folosesc intrările
CLASE = ("monede", "actiuni", "marfuri")
# piețele după care se socotește „ce fac toate piețele”: mereu aceleași 68 din studiu, oricâte urmărește gazda, ca numerele să însemne pe viu ce au însemnat la învățat
REPER = frozenset(f"PF_{x}USD" for x in (
    "AAVE ALGO AMD ANTX APE APT ARB ATOM AVAX BCH CRCLX CRV DASH DOT ENA ETC EWY FARTCOIN FET FIL GLDX GRASS HBAR HOODX HYPE ICP INJ JUP KAS MON MOVR MRVL MSTRX MUBARAK "
    "MU NATGAS NBIS NEAR NIGHT NVDAX OP PEPE PLTR PONS PORTAL PUMP RAY RENDER RIVER SAMSUNG SEI SNDK SOXL SOXS SPCXX SPX STRK TAO TIA TRUMP VIRTUAL WIF WLD WLFI XAG XLM "
    "XMR ZRO").split())
MONEDE_REPER = 49                                           # câte dintre ele sunt monede
INVERSE = frozenset({"PF_SOXSUSD"})                          # urcă atunci când piața ei coboară
VAL_PAUZA_MS, ADANC_PB = 10, 7.0

NUME: list = []
GRUPURI: dict = {}


def _grup(g, *nume):
    GRUPURI.setdefault(g, []).extend(range(len(NUME), len(NUME) + len(nume)))
    NUME.extend(nume)


_grup("piata", "ln_S", "ln_sigma", "sigma_fata_de_S", "sigma_fata_de_ieri", "ln_volum", "activitate", "platit_n", "platit_o")
_grup("valuri", "val_n1", "val_n5", "val_n15", "val_o5", "val_o15", "adanc_n1", "adanc_n5", "adanc_n15", "adanc_n60", "adanc_o5", "adanc_o15", "cat_n5", "cat_n15", "cat_o15",
      "lichid_n15", "lichid_n60", "lichid_o15", "dez1", "dez5", "dez15", "dez60", "usd_n1", "toate_n1", "toate_n5", "toate_n15", "toate_o5", "toate_lichid_n5", "toate_lichid_n15", "piete_n5", "piete_o5")
_grup("binance", "misc1", "misc5", "misc15", "misc60", "misc1_abs", "misc5_abs", "dif_kraken")
_grup("btc_eth", "btc1", "btc5", "btc15", "btc60", "eth5", "eth15", "btc_agitat", "btc5_abs", "monede5", "monede15")
_grup("ora", "ora_sin", "ora_cos", "ora_sin2", "ora_cos2", "weekend", "sua", "sua_inceput", "luni_vineri")
_grup("finantare", "fin_primita", "fin_marime", "fin_minute")
_grup("trecut", *[f"{ce}_k{k:g}" for ce in ("scor14", "trei_zile", "ieri") for k in BRATE])
_grup("clasa", *CLASE, "invers", "are_binance")
D = len(NUME)
IX = {n: i for i, n in enumerate(NUME)}


# ---------- tranzacțiile unui minut ----------
def aduna(t_ms, parte, pret, usd, marcaj, lichidare, T0_ms: int, n: int):
    """Fluxurile unei piețe pe n minute începând de la T0_ms. Tranzacțiile vin în ordinea timpului; parte +1 = cumpărător grăbit, −1 = vânzător grăbit; `marcaj` = prețul de marcaj
    din clipa tranzacției (0 sau NaN dacă nu se știe); `lichidare` 0/1. Un val = tranzacții pe aceeași parte, cu pauze de cel mult 10 ms, în același minut. Întoarce (n, NF)."""
    o = np.zeros((n, NF))
    t = np.asarray(t_ms, np.int64)
    mi = (t - int(T0_ms)) // 60000
    k = (mi >= 0) & (mi < n)
    if not k.any():
        return o
    t, mi = t[k], mi[k]
    s, p, u = np.asarray(parte)[k].astype(np.int64), np.asarray(pret, float)[k], np.asarray(usd, float)[k]
    mk, li = np.nan_to_num(np.asarray(marcaj, float)[k]), np.asarray(lichidare)[k].astype(bool)
    nou = np.r_[True, (s[1:] != s[:-1]) | (t[1:] - t[:-1] > VAL_PAUZA_MS) | (mi[1:] != mi[:-1])]
    p0 = p[np.maximum.accumulate(np.where(nou, np.arange(len(t)), 0))]
    ad = s * (p - p0) / p0 * 1e4
    e = np.where(mk > 0, np.clip(s * (p - mk) / np.where(mk > 0, mk, 1.0) * 1e4, -100.0, 300.0), 0.0)
    for j, q in enumerate((s > 0, s < 0)):
        m, v = mi[q], u[q]
        o[:, j] = np.bincount(m, v, n)
        o[:, 2 + j] = np.bincount(mi[q & nou], minlength=n)
        o[:, 4 + j] = np.bincount(m, v * (ad[q] >= ADANC_PB), n)
        np.maximum.at(o[:, 6 + j], m, ad[q])
        o[:, 8 + j] = np.bincount(m, v * li[q], n)
        o[:, 10 + j] = np.bincount(mi[q & nou], e[q & nou], n)
    return o


# ---------- trecutul brațelor ----------
def trecut(net, umpleri):
    """net, umpleri: [piețe, brațe, 14] câștigul pe zile UTC încheiate (USD la 100 USD pe ordin) și numărul umplerilor, de la cea mai veche la ieri; NaN = zi fără date. → [piețe, 18]."""
    x, u = np.asarray(net, float), np.asarray(umpleri, float)
    ok = np.isfinite(x)
    n = ok.sum(-1)
    z = np.where(ok, x, 0.0)
    s = z.sum(-1)
    m = s / np.maximum(n, 1)
    sd = np.sqrt((np.where(ok, z - m[..., None], 0.0) ** 2).sum(-1) / np.maximum(n, 1)) * np.sqrt(np.maximum(n, 1))
    sc = np.where((n >= 7) & (np.where(ok, u, 0.0).sum(-1) >= 20), s / (sd + 0.5), 0.0)      # scorul din R5; sub 7 zile sau sub 20 de umpleri: nimic de spus
    a, b = z[..., -3:].mean(-1), z[..., -1]
    return np.concatenate([np.tanh(sc / 3), a / (np.abs(a) + 0.5), b / (np.abs(b) + 1.0)], -1)


# ---------- ora ----------
def bursa_sua(t_s: int):
    """(deschisă acum, minute de la deschidere) pentru bursa din New York: 9:30–16:00 ora locului, luni–vineri; ora de vară din a doua duminică din martie până în prima din noiembrie."""
    d = _dt.datetime.fromtimestamp(int(t_s), _dt.timezone.utc)
    mar, noi = _dt.date(d.year, 3, 8), _dt.date(d.year, 11, 1)
    mar += _dt.timedelta((6 - mar.weekday()) % 7)
    noi += _dt.timedelta((6 - noi.weekday()) % 7)
    vara = mar <= d.date() < noi
    m = d.hour * 60 + d.minute - (810 if vara else 870)
    return (d.weekday() < 5 and 0 <= m < 390), m


# ---------- intrările ----------
def _suma(C, i, w):
    """Suma minutelor [i−w, i) din sumele cumulate C (C[j] = suma primelor j minute)."""
    return C[i] - C[np.maximum(i - w, 0)]


def _miscare(L, i, h, sig):
    """Mișcarea pe h minute până la T_i, în abateri (sigma pe minut · √h), cel mult ±6; 0 dacă lipsește un preț."""
    j = i - h
    r = np.where((j >= 0)[:, None], L[i] - L[np.maximum(j, 0)], np.nan) / (sig * h ** 0.5)
    return np.clip(np.nan_to_num(r), -6.0, 6.0)


def calculeaza(Z, BE, T0_s: int, piete: dict, tr, de_la: int | None = None):
    """Intrările rândurilor [de_la, N): (N − de_la, piețe, 2, D), float32.

    Z   [N, piețe, NF + NS] în ordinea din CAMPURI; fluxurile rândurilor cerute pot lipsi (nu se citesc cele ale ultimului rând);
    BE  [N, 2] prețul BTC și ETH la începutul fiecărui minut (NaN dacă nu se știe);
    T0_s  secunda epoch a primului rând (multiplu de 60);
    piete {"clasa": [indici în CLASE], "invers": [0/1], "binance": [0/1], "reper": [0/1]} în ordinea coloanelor (din `fisa_piete`);
    tr  [piețe, 18] din `trecut`, pentru ziua rândurilor cerute (toate în aceeași zi UTC).
    Pentru aceleași intrări ca pe viu, înaintea primului rând cerut trebuie să fie 1440 de minute (câte există)."""
    Z = np.asarray(Z, float)
    N, M, _ = Z.shape
    a = N - 1 if de_la is None else int(de_la)
    i = np.arange(a, N)
    lo = max(a - MEMORIE, 0)
    Z, i, BE = Z[lo:], i - lo, np.asarray(BE, float)[lo:]
    fl = np.nan_to_num(Z[:, :, :NF])
    C = np.concatenate([np.zeros((1, M, NF)), np.cumsum(fl, 0)])
    w = lambda c, h: _suma(C[:, :, FLUX.index(c)], i, h)
    F, dif, S, sg, fin, adv = (Z[i][:, :, NF + j] for j in range(NS))
    S = np.where(S > 0, S, 10.0)
    sg = np.where(sg > 0, sg, 10.0)
    X = np.zeros((len(i), M, 2, D), "f4")

    def pune(nume, v0, v1=None):
        X[:, :, 0, IX[nume]] = v0
        X[:, :, 1, IX[nume]] = v0 if v1 is None else v1

    def parti(nume, cs, cb):
        """n = fluxul care lovește partea noastră (vânzători pentru cumpărare, cumpărători pentru vânzare)."""
        pune(nume, cs, cb)
    ln = np.log1p
    # piața însăși
    pune("ln_S", np.log(np.clip(S, 0.1, 1e3) / 10))
    pune("ln_sigma", np.log(np.clip(sg, 0.1, 1e3) / 10))
    pune("sigma_fata_de_S", np.log(np.clip(2 * sg / S, 0.02, 50.0)))
    ls = np.log(np.where(Z[:, :, NF + 3] > 0, Z[:, :, NF + 3], np.nan))
    ok = np.isfinite(ls)
    Cs = np.concatenate([np.zeros((1, M)), np.cumsum(np.where(ok, ls, 0.0), 0)])
    Cn = np.concatenate([np.zeros((1, M)), np.cumsum(ok, 0)])
    med = _suma(Cs, i, MEMORIE) / np.maximum(_suma(Cn, i, MEMORIE), 1)
    pune("sigma_fata_de_ieri", np.where(_suma(Cn, i, MEMORIE) >= 30, np.clip(np.log(sg) - med, -3.0, 3.0), 0.0))
    pune("ln_volum", np.log(np.clip(np.nan_to_num(adv), 1e3, 1e10) / 1e6))
    n24 = np.minimum(i, MEMORIE)[:, None]
    u15, u24 = w("ub", 15) + w("us", 15), w("ub", MEMORIE) + w("us", MEMORIE)
    pune("activitate", np.log((u15 / 15 + 10) / (u24 / np.maximum(n24, 1) + 10)))
    h2 = np.maximum(S / 2, 2.5)
    pl = [np.where(w(n, 60) > 0, np.clip((w(e, 60) / np.maximum(w(n, 60), 1) - S / 2) / h2, -3.0, 3.0), 0.0) for n, e in (("ns", "es"), ("nb", "eb"))]
    parti("platit_n", pl[0], pl[1])
    parti("platit_o", pl[1], pl[0])
    # valurile: pe piața aceasta
    for h in (1, 5, 15):
        parti(f"val_n{h}", ln(w("ns", h)), ln(w("nb", h)))
    for h in (5, 15):
        parti(f"val_o{h}", ln(w("nb", h)), ln(w("ns", h)))
    for h in (1, 5, 15, 60):
        parti(f"adanc_n{h}", ln(w("as", h) / 100), ln(w("ab", h) / 100))
    for h in (5, 15):
        parti(f"adanc_o{h}", ln(w("ab", h) / 100), ln(w("as", h) / 100))
    V = np.lib.stride_tricks.sliding_window_view(np.concatenate([np.zeros((15, M, 2)), fl[:, :, 6:8]]), 15, axis=0)      # V[j] = minutele [j−15, j)
    q = V[i]                                                # (n, M, 2 = b / s, 15)
    c5, c15 = np.clip(q[..., -5:].max(-1) / sg[..., None], 0, 10), np.clip(q.max(-1) / sg[..., None], 0, 10)
    parti("cat_n5", c5[..., 1], c5[..., 0])
    parti("cat_n15", c15[..., 1], c15[..., 0])
    parti("cat_o15", c15[..., 0], c15[..., 1])
    for h in (15, 60):
        parti(f"lichid_n{h}", ln(w("ls", h) / 100), ln(w("lb", h) / 100))
    parti("lichid_o15", ln(w("lb", 15) / 100), ln(w("ls", 15) / 100))
    for h in (1, 5, 15, 60):
        x = (w("us", h) - w("ub", h)) / (w("us", h) + w("ub", h) + 50)
        parti(f"dez{h}", x, -x)
    parti("usd_n1", ln(w("us", 1) / 100), ln(w("ub", 1) / 100))
    # valurile: pe toate piețele, adică pe cele de reper
    rp = np.flatnonzero(np.asarray(piete.get("reper", np.zeros(M))) > 0)
    fix = len(rp) > 0                                        # fără repere (piețe de probă): toate, aduse la scara a 68
    rp = rp if fix else np.arange(M)
    sc = 1.0 if fix else len(REPER) / M
    T = lambda c, h: np.repeat(ln(w(c, h)[:, rp].sum(1, keepdims=True) * sc / 1000), M, 1)
    for h in (1, 5, 15):
        parti(f"toate_n{h}", T("as", h), T("ab", h))
    parti("toate_o5", T("ab", 5), T("as", 5))
    for h in (5, 15):
        parti(f"toate_lichid_n{h}", T("ls", h), T("lb", h))
    f5 = [np.repeat((w(c, 5)[:, rp] > 0).sum(1, keepdims=True) / (len(REPER) if fix else M), M, 1) for c in ("as", "ab")]
    parti("piete_n5", f5[0], f5[1])
    parti("piete_o5", f5[1], f5[0])
    # reperul: Binance (sau marcajul Kraken la piețele fără pereche)
    L = 1e4 * np.log(np.where(Z[:, :, NF] > 0, Z[:, :, NF], np.nan))
    R = {h: _miscare(L, i, h, sg) for h in (1, 5, 15, 60)}
    for h, r in R.items():
        parti(f"misc{h}", r, -r)
    pune("misc1_abs", np.abs(R[1]))
    pune("misc5_abs", np.abs(R[5]))
    x = np.clip(np.nan_to_num(dif) / h2, -3.0, 3.0)
    parti("dif_kraken", x, -x)
    # BTC, ETH și mișcarea medie a monedelor
    B = 1e4 * np.log(np.where(BE > 0, BE, np.nan))
    r1 = np.nan_to_num(np.diff(B, axis=0, prepend=B[:1])) ** 2      # pătratul mișcării minutului care se termină la T_j
    Cb = np.concatenate([np.zeros((1, 2)), np.cumsum(r1, 0)])
    j = i + 1
    v60 = (Cb[j] - Cb[np.maximum(j - 60, 0)]) / np.minimum(j, 60)[:, None]
    v24 = (Cb[j] - Cb[np.maximum(j - MEMORIE, 0)]) / np.minimum(j, MEMORIE)[:, None]
    sb = np.sqrt(np.maximum(v60, 0.25))
    for c, hs in ((0, (1, 5, 15, 60)), (1, (5, 15))):
        for h in hs:
            r = _miscare(B[:, c:c + 1], i, h, sb[:, c:c + 1])
            parti(("btc" if c == 0 else "eth") + str(h), r, -r)
            if c == 0 and h == 5:
                pune("btc5_abs", np.abs(r))
    pune("btc_agitat", np.clip(0.5 * np.log(np.maximum(v60[:, :1], 0.01) / np.maximum(v24[:, :1], 0.01)), -3.0, 3.0))
    cl = np.asarray(piete["clasa"])
    mon = rp[cl[rp] == 0]
    for h in (5, 15):
        r = R[h][:, mon].sum(1, keepdims=True) / max(MONEDE_REPER if fix else len(mon), 1)
        parti(f"monede{h}", r, -r)
    # ora
    t = int(T0_s) + 60 * (i + lo)
    zi = t % 86400 / 86400 * 2 * np.pi
    zs = (t // 86400 + 3) % 7                                # 0 = luni
    us = [bursa_sua(x) for x in t]
    for nume, v in (("ora_sin", np.sin(zi)), ("ora_cos", np.cos(zi)), ("ora_sin2", np.sin(2 * zi)), ("ora_cos2", np.cos(2 * zi)), ("weekend", zs >= 5), ("sua", [x[0] for x in us]),
                    ("sua_inceput", [x[0] and x[1] < 30 for x in us]), ("luni_vineri", (zs == 0).astype(float) - (zs == 4))):
        pune(nume, np.asarray(v, float)[:, None])
    # finanțarea: + = încasăm dacă deschidem pe partea aceasta
    fp = 1e4 * np.nan_to_num(fin)                            # pb pe oră
    x = np.sign(fp) * ln(np.abs(fp))
    parti("fin_primita", -x, x)
    pune("fin_marime", ln(np.abs(fp)))
    pune("fin_minute", (1 - (t % 3600) / 3600)[:, None])
    # trecutul brațelor și clasa
    X[:, :, :, GRUPURI["trecut"][0]:GRUPURI["trecut"][-1] + 1] = np.asarray(tr, float)[None, :, None, :]
    for c in range(len(CLASE)):
        pune(CLASE[c], (cl == c).astype(float)[None])
    pune("invers", np.asarray(piete["invers"], float)[None])
    pune("are_binance", np.asarray(piete["binance"], float)[None])
    return X


def fisa_piete(simboluri, clase: dict, cu_binance) -> dict:
    """Partea statică: clase = {simbol: "monede" | "actiuni" | "marfuri" | altele}; altele (valute, indici) se socotesc la „actiuni”."""
    c = [CLASE.index(clase.get(s, "monede")) if clase.get(s, "monede") in CLASE else 1 for s in simboluri]
    b = set(cu_binance)
    return {"simboluri": list(simboluri), "clasa": np.array(c), "invers": np.array([s in INVERSE for s in simboluri], int), "binance": np.array([s in b for s in simboluri], int),
            "reper": np.array([s in REPER for s in simboluri], int) * (sum(s in REPER for s in simboluri) >= 20)}


class Colector:
    """Pe viu: strânge tranzacțiile minutului și, la începutul celui următor, dă intrările lui. Gazda cheamă `tranzactie` la fiecare tranzacție publică (fără blocuri), apoi, o dată la
    fiecare început de minut, `minut(t_s, stari, btc, eth)` și primește X (piețe, 2, D) pentru minutul care începe.

    stari: {simbol: (F, dif, S, sigma, fin, adv)}; o piață fără date bune lipsește din dicționar (rândul ei rămâne NaN și nu se cotează)."""

    def __init__(self, fisa: dict, tr=None):
        self.fisa, self.pf = fisa, {s: j for j, s in enumerate(fisa["simboluri"])}
        self.M = len(self.pf)
        self.tr = np.zeros((self.M, 3 * len(BRATE))) if tr is None else np.asarray(tr, float)
        self.q = [[] for _ in range(self.M)]
        self.Z = np.full((0, self.M, NF + NS), np.nan)
        self.BE = np.full((0, 2), np.nan)
        self.T0 = None                                       # secunda primului rând
        self.X = None

    def pune_trecut(self, tr):
        """O dată pe zi, la 00:00 UTC, înainte de primul `minut` al zilei: rezultatul lui `trecut(net, umpleri)`."""
        self.tr = np.asarray(tr, float)

    def tranzactie(self, simbol, t_ms, parte, pret, usd, marcaj=0.0, lichidare=False):
        j = self.pf.get(simbol)
        if j is not None:
            self.q[j].append((t_ms, parte, pret, usd, marcaj or 0.0, bool(lichidare)))

    def _inchide(self, T_s):
        """Fluxurile minutelor de la ultimul rând până la T_s intră în tabel."""
        r = len(self.Z) - 1
        n = int((T_s - (self.T0 + 60 * r)) // 60)            # câte minute s-au încheiat (de obicei 1; mai multe dacă gazda a stat)
        r0 = max(r - 1, 0)                                   # tranzacțiile sosite după începutul minutului trecut intră la minutul lor
        if n > 1:
            self.Z = np.concatenate([self.Z, np.full((n - 1, self.M, NF + NS), np.nan)])
            self.BE = np.concatenate([self.BE, np.full((n - 1, 2), np.nan)])
            self.Z[r + 1:, :, :NF] = 0.0
        for j, q in enumerate(self.q):
            if q:
                q.sort(key=lambda x: x[0])
                a = list(zip(*[x for x in q if x[0] < T_s * 1000]))
                self.q[j] = [x for x in q if x[0] >= T_s * 1000]      # au venit deja tranzacții din minutul nou
                if a:
                    self.Z[r0:r + n, j, :NF] += aduna(*a, (self.T0 + 60 * r0) * 1000, r + n - r0)

    def minut(self, t_s: int, stari: dict, btc=None, eth=None):
        T = int(t_s) // 60 * 60
        if self.T0 is None or T > self.T0 + 60 * (len(self.Z) - 1) + 86400:
            self.Z, self.BE, self.T0 = np.full((0, self.M, NF + NS), np.nan), np.full((0, 2), np.nan), T
            self.q = [[x for x in q if x[0] >= T * 1000] for q in self.q]
        elif T <= self.T0 + 60 * (len(self.Z) - 1):
            return self.X                                    # minutul a fost deja socotit
        else:
            self._inchide(T)
        rand = np.full((1, self.M, NF + NS), np.nan)
        rand[0, :, :NF] = 0.0
        for s, v in stari.items():
            j = self.pf.get(s)
            if j is not None:
                rand[0, j, NF:] = [np.nan if x is None else x for x in v]
        self.Z = np.concatenate([self.Z, rand])
        self.BE = np.concatenate([self.BE, [[btc or np.nan, eth or np.nan]]])
        if len(self.Z) > MEMORIE + 1:
            k = len(self.Z) - (MEMORIE + 1)
            self.Z, self.BE, self.T0 = self.Z[k:], self.BE[k:], self.T0 + 60 * k
        self.X = calculeaza(self.Z, self.BE, self.T0, self.fisa, self.tr)[0]
        return self.X

    @property
    def minute(self) -> int:
        """Câte minute de istorie are; sub 60 intrările de o oră sunt încă sărace."""
        return max(len(self.Z) - 1, 0)

    # ---------- repornirea ----------
    def stare(self) -> dict:
        """Pentru np.savez: ultimele 24 h."""
        return {"versiune": VERSIUNE, "T0": self.T0 or 0, "Z": self.Z.astype("f8"), "BE": self.BE, "simboluri": np.array(self.fisa["simboluri"])}

    def reia(self, d) -> bool:
        """Continuă dintr-o stare salvată cu aceleași piețe; altfel pornește de la zero."""
        if int(d["versiune"]) != VERSIUNE or list(d["simboluri"]) != list(self.fisa["simboluri"]) or not int(d["T0"]):
            return False
        self.Z, self.BE, self.T0 = np.array(d["Z"], float), np.array(d["BE"], float), int(d["T0"])
        return True
