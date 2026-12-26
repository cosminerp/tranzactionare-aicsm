"""Cât punem într-o tranzacție și cu ce levier. Numai funcții pure: fără rețea, fără fișiere, fără ceas.

Drumul unei tranzacții:
  1. câștigul așteptat net se micșorează după câtă dovadă are sursa (`dovada`) și după cum s-a adeverit până acum (`Calibrare`);
  2. partea din cont expusă = Kelly = câștig / (varianță + câștig²), înmulțită cu treapta de îndrăzneală. La șanse egale de câștig și pierdere: 55% → 10% din cont în joc, 60% → 20%,
     80% → 60%, 100% → tot. Peste 2 × Kelly nu se trece niciodată: de acolo contul scade oricât de bun e semnalul;
  3. levierul = cel mai mare la care lichidarea vine abia după stop și după o mișcare neobișnuită pe orizontul tranzacției: stop aproape și orizont scurt → levier mare, zile → levier mic;
  4. se taie la lichiditate, la marja liberă, la levierul bursei (în Europa cel mult 10×, treptele 1–4; treapta 5 folosește tabelul general) și la plafonul întregului cont
     (PLAFON_BRUT: 5 × valoarea lui la treptele 1–3), ca o prăbușire de câteva minute să nu-l golească.

Cifrele din studiu (25.12.2026, s_convingere/livrare/README.md): la direcție siguranța adevărată e 50–54% la majoritatea tranzacțiilor și cel mult 58% la cele mai puternice."""
from __future__ import annotations

import math
from dataclasses import dataclass

KELLY = {1: 0.25, 2: 0.5, 3: 1.0, 4: 1.5, 5: 2.0}            # treapta de îndrăzneală -> de câte ori Kelly
KELLY_MAX = 2.0
LEVIER_EUROPA = 10.0
PLAFON_BRUT = {1: 5.0, 2: 5.0, 3: 5.0, 4: 7.5, 5: 10.0}      # cât poate ține tot contul, de câte ori valoarea lui: peste 5, o zi ca 10.10.2025 îl poate lichida
TREAPTA_VIE = 3                                              # până la treapta asta contul trebuie să treacă viu printr-o zi ca 10.10.2025, cu toți jucătorii la un loc
STOPURI, ABATERI, REZERVA = 1.5, 3.0, 0.005                  # lichidarea: după 1,5 stopuri și după 3 abateri ale orizontului, plus 0,5% alunecare
DOVEZI_JUMATATE = 30.0                                       # la 30 de tranzacții în spate credem jumătate din ce s-a măsurat (înainte de t)
MINIM_USD = 10.0
FARA_TABEL = [(0.0, 0.5, 0.25)]                              # contract fără tabel de marjă: socotim 2×
AN = 365.0
FEL_PUTERE = {"zile": 0.5, "minute": 5.0}                    # cât de mari pot fi, de regulă, puterile pe an: strategii ținute zile, respectiv sute de tranzacții mici pe zi


@dataclass
class Oportunitate:
    """O tranzacție cu cap și coadă, propusă de un jucător. Toate mărimile „pb” sunt puncte de bază din prețul de intrare."""
    jucator: str
    piata: str
    sens: int                            # +1 LONG, −1 SHORT
    t_ms: int
    mu_pb: float                         # câștigul așteptat NET de costuri
    sd_pb: float                         # abaterea rezultatului
    orizont_s: float
    stop_pb: float
    tinta_pb: float | None = None
    valabil_ms: int = 1000               # cât e valabilă intrarea
    intrare: str = "imediat"             # sau „asteptare”
    pret_max: float | None = None        # cel mai prost preț acceptat la intrare
    usd_max: float | None = None         # cât duce lichiditatea
    n_dovezi: int = 0                    # câte tranzacții de felul acesta stau în spatele lui mu_pb
    t_sursa: float | None = None         # t statistic al sursei (după micșorarea pentru câte variante s-au încercat)
    de_ce: str = ""
    fel: str = ""                        # la Oracol: „cititor.fel”; fiecare fel își are calibrarea lui
    finantare_socotita: bool = False     # semnalul a scăzut deja finanțarea orară din câștig: are voie și pe o piață lăsată pe dinafară numai pentru finanțarea ei
    hotarat: dict | None = None          # {usd, minim, siguranta_pct}: suma a hotărât-o cine cere (Claude), nu Kelly; sub `minim` nu se mai intră. Levierul îl alege tot codul (`cu_suma`)
    adanc_pb: float | None = None        # cât de departe în registru are voie față de cel mai bun preț; lipsă = jumătate din câștigul așteptat
    id: str = ""                         # numărul hotărârii din care vine
    stop_pe: str = "mijloc"              # unde se judecă stopul: „mijloc” sau „departe” (la SHORT cumpărătorii, la LONG vânzătorii trebuie să fi trecut de el): când ofertele de o parte dispar o clipă, mijlocul sare fals

    NOI = ("hotarat", "adanc_pb", "id")  # se scriu separat în stare: o versiune mai veche a programului citește și ea tranzacțiile deschise

    @property
    def cheie(self) -> str:
        """Sub ce nume se ține calibrarea."""
        return f"{self.jucator}:{self.fel}" if self.fel else self.jucator


# ---------------------------------------------------------------- siguranța
def dovada(n_dovezi: float, t_sursa: float | None = None) -> float:
    """Cât credem din câștigul măsurat, între 0 și 1: nimic fără tranzacții în spate sau cu t sub 1; 3/4 la t 2; aproape tot la t 5. Fără t credem cel mult jumătate."""
    if not n_dovezi or n_dovezi <= 0:
        return 0.0
    s = 0.5 if t_sursa is None else 1 - 1 / t_sursa ** 2 if t_sursa > 1 else 0.0
    return s * n_dovezi / (n_dovezi + DOVEZI_JUMATATE)


def siguranta(mu_pb: float, sd_pb: float, dovezi=1.0, stop_pb: float | None = None, tinta_pb: float | None = None) -> float:
    """Probabilitatea calculată (0–1) ca tranzacția să iasă pe plus după costuri. `dovezi`: cât credem din mu (0–1) sau perechea (câte tranzacții, t).
    Cu stop și țintă, când cele mai multe ieșiri sunt la una din ele, rezultatul are două fețe; altfel e aproape normal."""
    mu = mu_pb * (dovada(*dovezi) if isinstance(dovezi, tuple) else dovezi)
    if stop_pb and tinta_pb and stop_pb > 0 and tinta_pb > 0:
        p = min(max((mu + stop_pb) / (tinta_pb + stop_pb), 0.0), 1.0)
        if sd_pb >= 0.6 * math.sqrt(p * (1 - p)) * (tinta_pb + stop_pb):
            return p
    if sd_pb <= 0:
        return 1.0 if mu > 0 else 0.0 if mu < 0 else 0.5
    return 0.5 * (1 + math.erf(mu / sd_pb / math.sqrt(2)))


def din_siguranta(p: float, castig_pb: float, pierdere_pb: float) -> tuple:
    """(mu_pb, sd_pb) ale unui pariu cu două fețe: câștigă `castig_pb` cu probabilitatea p, altfel pierde `pierdere_pb`."""
    return p * castig_pb - (1 - p) * pierdere_pb, math.sqrt(max(p * (1 - p), 0.0)) * (castig_pb + pierdere_pb)


def kelly(mu_pb: float, sd_pb: float) -> float:
    """Partea din cont expusă la Kelly întreg (2 = de două ori valoarea contului). Fără câștig așteptat, zero."""
    m, s = mu_pb / 1e4, sd_pb / 1e4
    return m / (s * s + m * m) if m > 0 and s >= 0 else 0.0


# ---------------------------------------------------------------- levierul
def trepte_marja(fisa: dict | None, indrazneala: int = 3) -> list:
    """[(de la câți USD, marja de deschidere, marja de întreținere)] din fișa publică a contractului: tabelul european la treptele 1–4, cel general la 5."""
    x = fisa or {}
    L = x.get("marginLevels") if int(indrazneala) >= 5 else ((x.get("marginSchedules") or {}).get("europa") or {}).get("retail")
    return [(float(a["numNonContractUnits"]), float(a["initialMargin"]), float(a["maintenanceMargin"])) for a in L or ()] or FARA_TABEL


def marja(trepte: list, usd: float) -> tuple:
    """(marja de deschidere, marja de întreținere) pentru o poziție de `usd`: toată poziția stă la treapta ei."""
    o = trepte[0][1:]
    for prag, im, mm in trepte:
        if usd >= prag:
            o = (im, mm)
    return o


def levier_sigur(stop_pb: float | None, sd_pb: float, intretinere: float, plafon: float) -> float:
    """Cel mai mare levier la care lichidarea vine abia după 1,5 stopuri și după 3 abateri ale rezultatului pe orizont, plus alunecarea; niciodată peste `plafon`, niciodată sub 1."""
    d = max(STOPURI * (stop_pb or 0.0), ABATERI * max(sd_pb, 0.0)) / 1e4 + REZERVA
    return max(1.0, min(plafon, 1 / (intretinere + d)))


def _marja_cont(cont, piata, usd, indrazneala) -> tuple:
    p = (getattr(cont, "piete", None) or {}).get(piata)
    if hasattr(p, "marja"):
        im, mm = p.marja(usd, bool(getattr(cont, "general", False)) and indrazneala >= 5)
    else:
        im = 1 / max(cont.levier_max(piata), 1.0)
        mm = im / 2
    return (max(im, 1 / LEVIER_EUROPA), max(mm, 0.5 / LEVIER_EUROPA)) if indrazneala < 5 else (im, mm)


# ---------------------------------------------------------------- hotărârea
def incape(op, cont, ind: int, dorit: float, loc_usd: float | None = None) -> tuple:
    """(câți USD din `dorit` încap, cine a tăiat, levierul)."""
    v = float(cont.valoare)

    def limita(x):
        """(cât încape, cine taie, levierul) dacă poziția ar fi de `x` USD: marja cerută de bursă crește cu mărimea, deci limita scade."""
        im, mm = _marja_cont(cont, op.piata, x, ind)
        lev = levier_sigur(op.stop_pb, op.sd_pb, mm, 1 / im)
        L = [(dorit, None), (v * min(lev, PLAFON_BRUT[ind]), "levier"), (max(cont.marja_libera, 0.0) * lev, "marja")]
        L += [(max(q, 0.0), nume) for q, nume in ((op.usd_max, "lichiditate"), (loc_usd, "levier")) if q is not None]
        return (*min(L, key=lambda q: q[0]), lev)

    cat, taiat, lev = limita(dorit)
    usd = min(cat, dorit)
    if usd < dorit:                                          # cea mai mare mărime care încape la treapta ei de marjă
        jos, sus = 0.0, dorit
        for _ in range(60):
            mij = (jos + sus) / 2
            jos, sus = (mij, sus) if mij <= limita(mij)[0] else (jos, mij)
        usd, taiat, lev = jos, limita(sus)[1] or "levier", limita(jos)[2]
    return usd, taiat, lev


def cu_suma(op: Oportunitate, cont, loc_usd: float | None = None) -> dict:
    """Suma a hotărât-o cine cere (`op.hotarat`). Codul alege levierul, după cât de aproape e stopul, cel mult 10× și cât dă bursa în Europa, oricare ar fi treapta de îndrăzneală, și taie suma la cât duce
    piața, la marja liberă și la locul din cont. Sub `minim` nu se mai intră. Aceeași formă ca la `hotaraste`."""
    q, v = op.hotarat, float(cont.valoare)
    p = float(q["siguranta_pct"])
    o = {"usd": 0.0, "levier": 0.0, "marja_usd": 0.0, "risc_pct": 0.0, "siguranta_pct": round(p, 1), "taiat_de": None, "siguranta_bruta_pct": p, "mu_pb": op.mu_pb, "sd_pb": op.sd_pb, "kelly_pct": 0.0, "motiv": None}
    if v <= 0:
        return {**o, "motiv": "contul e gol"}
    usd, taiat, lev = incape(op, cont, TREAPTA_VIE, q["usd"], loc_usd)
    if usd < q.get("minim", MINIM_USD) * (1 - 1e-9):
        cat = f"{usd:,.0f}".replace(",", ".")
        return {**o, "taiat_de": taiat, "motiv": {"lichiditate": f"registrul pieței e subțire acum: duce numai {cat} USD", "marja": f"nu mai e marjă liberă în cont: mai încap {cat} USD"}.get(taiat, f"contul întreg e aproape plin: mai încap {cat} USD")}
    return {**o, "usd": usd, "levier": round(lev, 1), "marja_usd": usd / lev, "risc_pct": round(100 * usd * op.stop_pb / 1e4 / v, 2), "taiat_de": taiat if usd < q["usd"] * (1 - 1e-9) else None}


def hotaraste(op: Oportunitate, cont, indrazneala: int = 3, calibrare=None, impreuna: int = 0, corelatie: float = 0.3, loc_usd: float | None = None) -> dict:
    """Suma, marja și levierul unei tranzacții. `cont` are `valoare`, `marja_libera`, `levier_max(piata)`; dacă are și `piete[piata].marja(usd, general)`, se folosesc treptele bursei.
    `impreuna` = câte tranzacții de același fel, în același sens, sunt deja deschise: ele câștigă și pierd împreună, deci fiecare ia mai puțin.
    `loc_usd` = câți USD de expunere mai are voie jucătorul (partea lui din `imparte`, minus ce ține deja); None = numai limitele tranzacției.
    usd = 0 când nu merită (`motiv` spune de ce). Răspunsul întreg se dă înapoi la `Calibrare.noteaza`, după închidere."""
    ind = min(max(int(indrazneala), 1), 5)
    d = dovada(op.n_dovezi, op.t_sursa)
    mu = op.mu_pb * d
    brut = siguranta(mu, op.sd_pb, 1.0, op.stop_pb, op.tinta_pb)
    aratat = calibrare.siguranta(op.cheie, brut) if calibrare is not None else brut
    k = calibrare.corectie(op.cheie) if calibrare is not None else 1.0
    o = {"usd": 0.0, "levier": 0.0, "marja_usd": 0.0, "risc_pct": 0.0, "siguranta_pct": round(100 * aratat, 1), "taiat_de": None,
         "siguranta_bruta_pct": round(100 * brut, 2), "mu_pb": mu, "sd_pb": op.sd_pb, "kelly_pct": 0.0, "motiv": None}
    v = float(cont.valoare)
    if op.mu_pb <= 0 or op.sd_pb <= 0:
        return {**o, "motiv": "nu aduce nimic după costuri"}
    if mu <= 0:
        return {**o, "motiv": "sursa nu are încă dovezi"}
    if v <= 0:
        return {**o, "motiv": "contul e gol"}
    f = kelly(mu, op.sd_pb) * min(KELLY[ind] * k, KELLY_MAX) / (1 + max(impreuna, 0) * corelatie)
    dorit = f * v
    if dorit < MINIM_USD:
        return {**o, "kelly_pct": round(100 * f, 1), "motiv": "câștigul așteptat e prea mic față de risc"}

    usd, taiat, lev = incape(op, cont, ind, dorit, loc_usd)
    if usd < MINIM_USD:
        return {**o, "taiat_de": taiat, "kelly_pct": round(100 * f, 1), "motiv": {"lichiditate": "piața e prea subțire", "marja": "nu mai e marjă liberă"}.get(taiat, "prea puțin")}
    pierdere = op.stop_pb if op.stop_pb and op.stop_pb > 0 else 2 * op.sd_pb
    return {**o, "usd": usd, "levier": round(lev, 1), "marja_usd": usd / lev, "risc_pct": round(100 * usd * pierdere / 1e4 / v, 2), "taiat_de": taiat if usd < dorit * (1 - 1e-9) else None, "kelly_pct": round(100 * f, 1)}


def de_proba(op: Oportunitate, usd: float) -> dict:
    """Pentru un fel de semnal încă neverificat: sumă mică și fixă. Siguranța scrisă e cea spusă de sursă, ca să se poată compara cu ce iese. Aceeași formă ca la `hotaraste`."""
    p, usd = 100 * siguranta(op.mu_pb, op.sd_pb, 1.0, op.stop_pb, op.tinta_pb), usd if op.usd_max is None else min(usd, op.usd_max)
    return {"usd": usd, "levier": 1.0, "marja_usd": usd, "risc_pct": 0.0, "siguranta_pct": round(p, 1), "taiat_de": None, "siguranta_bruta_pct": round(p, 2), "mu_pb": op.mu_pb, "sd_pb": op.sd_pb, "kelly_pct": 0.0, "motiv": "piața e prea subțire" if usd < MINIM_USD else None}


# ---------------------------------------------------------------- portofoliile (plasa mare, direcția)
def putere_an(medie_zi: float, abatere_zi: float, n_zile: float, asteptata: float = 0.0, nesiguranta: float = 0.5) -> float:
    """Puterea cinstită pe an (câștig / oscilație): ce s-a măsurat, amestecat cu ce știam dinainte (`asteptata` ± `nesiguranta`), fiecare după câtă dovadă poartă.
    Măsurătoarea pe n ani are eroarea 1/√ani, deci zilele puține mișcă puțin. Fără nimic știut: 0 ± 0,5 la strategii ținute zile, 0 ± 5 la sute de tranzacții mici pe zi (FEL_PUTERE)."""
    if abatere_zi <= 0 or n_zile <= 0:
        return asteptata
    ani, w0 = n_zile / AN, 1 / nesiguranta ** 2
    return (w0 * asteptata + ani * medie_zi / abatere_zi * math.sqrt(AN)) / (w0 + ani)


def putere_portofoliu(medie_zi: float, abatere_zi: float, n_zile: float, asteptata: float = 0.0, nesiguranta: float = 0.5, n_minim: int = 5) -> float:
    """Multiplicatorul Kelly întreg al unui portofoliu cu media și abaterea zilnică date (fracții din cont, la mărimea 1). Se înmulțește cu KELLY[îndrăzneala]. Zero dacă puterea cinstită nu e pe plus."""
    if abatere_zi <= 0 or (n_zile < n_minim and not asteptata):
        return 0.0
    return max(putere_an(medie_zi, abatere_zi, n_zile, asteptata, nesiguranta), 0.0) / math.sqrt(AN) / abatere_zi


def oscilatie_zi(putere: float, indrazneala: int) -> float:
    """Oscilația pe zi a contului (fracție) când un portofoliu cu puterea aceasta e ținut la treapta dată."""
    return max(putere, 0.0) / math.sqrt(AN) * KELLY[min(max(int(indrazneala), 1), 5)]


def crestere_zi_pct(putere: float, parte_kelly: float) -> float:
    """Creșterea de la mijloc, % pe zi, la partea din Kelly dată, dacă puterea e adevărată: S²(f − f²/2) pe an. Maximul e la Kelly întreg; la 2 × Kelly e zero."""
    return 100 * (math.exp(putere ** 2 * (parte_kelly - parte_kelly ** 2 / 2) / AN) - 1)


# Ce înseamnă fiecare treaptă pentru direcție, din 20.000 de ani simulați cu codul acesta (puterea 0,66 ± 0,28, costuri și levier incluse; s_convingere/livrare/README.md). Totul în % din cont.
# oscilatie: pe zi · mijloc: după un an, la mijloc · jumatate, golit: șansa ca într-un an contul să treacă pe sub jumătate, respectiv pe sub 1.000 USD din 10.000 ·
# zi_10_10: ce ar lua o zi ca 10.10.2025 din pozițiile unei zile obișnuite, respectiv din cele mai nepotrivite 5% · lichidat: în câte din 100 de zile un astfel de șoc ar fi lichidat contul
TREPTE = {
    1: {"nume": "un sfert din Kelly", "oscilatie": 0.9, "levier": 1.2, "mijloc": 11, "jumatate": 0, "golit": 0.0, "zi_10_10": (4.5, 9), "lichidat": 0},
    2: {"nume": "jumătate din Kelly", "oscilatie": 1.8, "levier": 2.3, "mijloc": 20, "jumatate": 1, "golit": 0.0, "zi_10_10": (9, 19), "lichidat": 0},
    3: {"nume": "Kelly întreg", "oscilatie": 3.1, "levier": 3.6, "mijloc": 28, "jumatate": 14, "golit": 0.0, "zi_10_10": (14, 30), "lichidat": 0},
    4: {"nume": "o dată și jumătate Kelly", "oscilatie": 4.6, "levier": 5.2, "mijloc": 26, "jumatate": 33, "golit": 0.4, "zi_10_10": (20, 45), "lichidat": 12},
    5: {"nume": "de două ori Kelly", "oscilatie": 6.0, "levier": 6.6, "mijloc": 14, "jumatate": 49, "golit": 3.7, "zi_10_10": (26, 59), "lichidat": 34},
}

# Aceleași cifre când direcția ține numai 10 poziții mari (`directie.CATE`), din cercetare/orchestrator/directia_mare/rezultat.json: aceeași expunere, dar contul se mișcă de 2,5 ori mai tare.
# La treptele 4 și 5 cresc numai până la 5.000 USD pe poziție. Pentru alt număr de poziții se arată tot acestea.
MARI = {
    1: {"oscilatie": 2.0, "jumatate": 2, "zi_10_10": (6, 20)},
    2: {"oscilatie": 4.0, "jumatate": 30, "zi_10_10": (13, 39)},
    3: {"oscilatie": 7.9, "jumatate": 74, "zi_10_10": (25, 78)},
    4: {"oscilatie": 11.1, "jumatate": 88, "zi_10_10": (35, 100)},
    5: {"oscilatie": 11.1, "jumatate": 88, "zi_10_10": (35, 100)},
}


def treapta_directiei(n: int, cate: int = 0) -> dict:
    """Ce înseamnă treapta n pentru direcție, cu toate semnalele (cate = 0) sau cu puține poziții mari"""
    return {**TREPTE[n], **(MARI[n] if cate else {})}



def text_treapta(indrazneala: int, valoare: float, alte_pierderi_usd: float = 0.0) -> str:
    """Treapta, în bani și cinstit. `alte_pierderi_usd` = cât ar pierde ceilalți jucători (plasa mare) într-o zi ca 10.10.2025; se adună la pierderea direcției."""
    i = min(max(int(indrazneala), 1), 5)
    t = TREPTE[i]

    def usd(x):
        x = round(x / 50) * 50 if x >= 1000 else round(x / 10) * 10
        return f"{x:,.0f}".replace(",", ".")

    a, b = (valoare * q / 100 + max(alte_pierderi_usd, 0.0) for q in t["zi_10_10"])
    nr = lambda x: f"{x:g}".replace(".", ",")
    o = f"Treapta {i}, {t['nume']}: într-o zi obișnuită contul se mișcă cu circa {usd(valoare * t['oscilatie'] / 100)} USD în sus sau în jos. "
    o += "Șansa să piardă jumătate într-un an e aproape zero. " if t["jumatate"] < 1 else f"Șansa să piardă jumătate într-un an: {nr(t['jumatate'])}%. "
    o += f"O zi ca 10.10.2025 ar lua circa {usd(a)} USD, iar la ghinion {usd(min(b, valoare))}"
    o += f"; cu pozițiile din {t['lichidat']} din 100 de zile, contul ar fi fost lichidat." if t["lichidat"] else "."
    return o + f" Dacă avantajul din studiu e adevărat, după un an contul e, la mijloc, cu circa {t['mijloc']}% mai mare."


def putere_masurata(randamente_zi: list, minim: int = 20) -> dict:
    """Pentru ecran: puterea pe an a contului viu, din randamentele zilnice (fracții). Sub 20 de zile nu spune nimic, fiindcă ar fi numai zgomot."""
    x = [r for r in randamente_zi if r is not None and math.isfinite(r)]
    n, o = len(x), {"masurata": None, "nesiguranta": None, "zile": len(x), "necesara_05": 1.9, "necesara_1": 2.7}
    m = sum(x) / n if n else 0.0
    sd = math.sqrt(sum((r - m) ** 2 for r in x) / (n - 1)) if n > 1 else 0.0
    if n < minim or sd <= 0:
        return {**o, "text": f"Puterea se poate măsura după {minim} de zile; până acum sunt {n}."}
    s, e = m / sd * math.sqrt(AN), math.sqrt(AN / n)
    nr = lambda q: f"{q:.1f}".replace(".", ",").replace("-", "−")
    return {**o, "masurata": round(s, 2), "nesiguranta": round(e, 2), "text": f"Puterea măsurată e {nr(s)} pe an, după {n} zile; adevărul poate fi oriunde între {nr(s - e)} și {nr(s + e)}. Pentru 0,5% pe zi trebuie cel puțin 1,9."}


# ---------------------------------------------------------------- cum împart jucătorii banii
def imparte(valoare: float, cereri: list, indrazneala: int = 3, rezerva: float = 0.10, golit: float | None = None) -> dict:
    """Împarte contul între jucători. `cereri`, câte una de jucător, la mărimea lui Kelly: {"jucator", "brut_usd" (expunerea), "castig_zi_usd" (câștigul așteptat pe zi), "marja_usd" (lipsă: 10% din expunere),
    "pierdere_soc_usd" (cât ar pierde la clipa cea mai rea a unei zile ca 10.10.2025; lipsă: 0), "intretinere_soc_usd" (marja de întreținere a pozițiilor lui la prețurile de atunci, după tabelul
    contului; lipsă sau mai mică: 5% din expunere)}.
    Locul e întreit: expunerea stă sub PLAFON_BRUT × valoare; marja sub 90% din valoare; iar la treptele 1–3 contul trebuie să supraviețuiască unei zile ca 10.10.2025: ce rămâne după pierderile tuturor
    acoperă marja de întreținere, iar cu `golit` (suma sub care viața contului se încheie, în USD) rămâne și peste ea. Cât timp încap toți, fiecare ia tot ce a cerut. Când un loc nu ajunge, primește un preț λ, iar partea fiecăruia = 1 − λ × cât ocupă / cât câștigă:
    cine aduce mai mult pe locul pe care îl ocupă e tăiat cel mai puțin și ultimul. Un jucător nou cu câștig mare pe loc îi strânge singur pe ceilalți. (Când fiecare cere la Kelly, aceasta e
    împărțirea cu creșterea cea mai mare.) Întoarce {jucator: {"parte": 0–1, "brut_usd", "marja_usd", "castig_pe_loc"}}. Fără câștig așteptat, partea e 0."""
    v, ind = max(valoare, 0.0), min(max(int(indrazneala), 1), 5)
    viu = max(1 - golit / v, 0.05) if golit and v > 0 else math.inf      # partea din valoare care se poate pierde fără ca viața să se încheie
    C = []                                                   # (jucător, expunere, marjă, câștig pe zi, cât ocupă din fiecare loc)
    for c in cereri:
        b, g = max(float(c["brut_usd"]), 0.0), float(c["castig_zi_usd"])
        m = max(float(c["marja_usd"]), 0.0) if c.get("marja_usd") is not None else b / LEVIER_EUROPA
        loc = [b / PLAFON_BRUT[ind], m / (1 - rezerva)]
        if ind <= TREAPTA_VIE:
            soc = max(float(c.get("pierdere_soc_usd") or 0.0), 0.0)
            loc.append(max(soc + max(float(c.get("intretinere_soc_usd") or 0.0), 0.5 / LEVIER_EUROPA * b), (soc + 1e-3 * b) / viu))
        C.append((c["jucator"], b, m, g, [x / v if v > 0 else 0.0 for x in loc]))

    def parte(b, g, loc, lam):
        return 0.0 if g <= 0 or v <= 0 else 1.0 if b <= 0 else max(0.0, 1 - sum(l * x for l, x in zip(lam, loc)) / g)

    def plin(i, lam):
        return sum(parte(b, g, loc, lam) * loc[i] for _j, b, _m, g, loc in C)

    lam = [0.0] * (3 if ind <= TREAPTA_VIE else 2)
    for _ in range(60):                                      # pe rând, fiecare loc își găsește prețul λ la care se umple exact; se reia până nu se mai schimbă nimic
        vechi = list(lam)
        for i in range(len(lam)):
            lam[i] = 0.0
            if plin(i, lam) > 1:
                jos, sus = 0.0, max(g / loc[i] for _j, b, _m, g, loc in C if g > 0 and loc[i] > 0)
                for _ in range(60):
                    lam[i] = (jos + sus) / 2
                    jos, sus = (lam[i], sus) if plin(i, lam) > 1 else (jos, lam[i])
                lam[i] = sus
        if max(abs(x - y) for x, y in zip(lam, vechi)) <= 1e-9 * max(max(lam), 1e-9):
            break
    P = {j: parte(b, g, loc, lam) for j, b, m, g, loc in C}
    prea = max([1.0] + [plin(i, lam) for i in range(len(lam))])      # rotunjirile nu au voie să treacă peste loc
    return {j: {"parte": P[j] / prea, "brut_usd": P[j] / prea * b, "marja_usd": P[j] / prea * m, "castig_pe_loc": g / (max(loc) * v) if b > 0 and v > 0 else None} for j, b, m, g, loc in C}


# ---------------------------------------------------------------- calibrarea: ce am zis și ce a ieșit
class Calibrare:
    """Ține minte, pe fiecare jucător, siguranța spusă și ce a ieșit, și corectează încet. Pornește neutru: până vin rezultate, nu schimbă nimic.

    Două corecții:
      * `corectie(jucator)`: cât din câștigul așteptat se adeverește, între 0,1 și 1,25 (o zecime rămâne mereu, altfel n-ar mai veni rezultate din care să afle că s-a schimbat ceva). E o medie între 1 (părerea de plecare, ± 0,5) și raportul câștig ieșit / câștig zis, fiecare cu greutatea dovezii
        lui: o tranzacție cântărește (câștig zis / abatere)², deci o sursă cu semnale slabe are nevoie de multe rezultate ca să miște ceva. Schimbă mărimile;
      * `siguranta(jucator, p)`: probabilitatea arătată, trasă spre cât a ieșit cu adevărat pe treapta ei. Schimbă numai ce se afișează."""
    TREAPTA = 5
    N_TREAPTA, N_JUCATOR, P0 = 40.0, 100.0, 4.0              # greutatea părerii de plecare: 40 de rezultate pe treaptă, 100 pe jucător; 4 = 1/0,5²
    UITARE = 0.9995                                          # rezultatele vechi se șterg încet: jumătate după circa 1.400 de tranzacții

    def __init__(self):
        self.j: dict = {}

    def _al(self, jucator) -> dict:
        return self.j.setdefault(jucator, {"n": 0, "a": 0.0, "b": 0.0, "brut": {}, "aratat": {}, "tot": [0.0, 0.0, 0.0]})

    @classmethod
    def _treapta(cls, p: float) -> str:
        return str(int(min(max(100 * p, 0.0), 99.999) // cls.TREAPTA * cls.TREAPTA))

    def noteaza(self, jucator: str, hotarare: dict, net_pb: float, greutate: float = 1.0):
        """`hotarare` = răspunsul lui `hotaraste` de la deschidere; `net_pb` = rezultatul net, în pb din poziție. `greutate` sub 1 pentru rezultate care vin mai multe deodată din aceeași mișcare."""
        mu, sd = float(hotarare["mu_pb"]), float(hotarare["sd_pb"])
        if sd <= 0 or not math.isfinite(net_pb) or greutate <= 0:
            return
        x, r = self._al(jucator), min(max(net_pb, -6 * sd), 6 * sd)
        u = self.UITARE ** greutate
        x["n"] += 1
        x["a"] = x["a"] * u + greutate * mu * r / sd ** 2
        x["b"] = x["b"] * u + greutate * mu * mu / sd ** 2
        iesit = 1.0 if net_pb > 0 else 0.0
        brut, aratat = float(hotarare.get("siguranta_bruta_pct", hotarare["siguranta_pct"])) / 100, float(hotarare["siguranta_pct"]) / 100
        for nume, p in (("brut", brut), ("aratat", aratat)):
            z = x[nume].setdefault(self._treapta(p), [0.0, 0.0, 0.0, 0])
            for i, y in enumerate((1.0, p, iesit)):
                z[i] = z[i] * u + greutate * y
            z[3] += greutate                                 # câte rezultate de sine stătătoare: direcția notează aceeași poziție în fiecare zi, cu greutate mică
        for i, y in enumerate((1.0, brut, iesit)):
            x["tot"][i] = x["tot"][i] * u + greutate * y

    def corectie(self, jucator: str) -> float:
        x = self.j.get(jucator)
        return 1.0 if x is None else min(max((self.P0 + x["a"]) / (self.P0 + x["b"]), 0.1), 1.25)

    def siguranta(self, jucator: str, p: float) -> float:
        x = self.j.get(jucator)
        if x is None:
            return p
        t, z = x["tot"], x["brut"].get(self._treapta(p)) or (0.0, 0.0, 0.0, 0)
        d_tot = (t[2] - t[1]) / (t[0] + self.N_JUCATOR)
        w = z[0] / (z[0] + self.N_TREAPTA)
        d = w * (z[2] - z[1]) / z[0] + (1 - w) * d_tot if z[0] > 0 else d_tot
        return min(max(p + d, 0.01), 0.99)

    def tabel(self, jucator: str | None = None) -> list:
        """Pentru ecran: „când am zis 57%, au ieșit 55% din 214”. Siguranța arătată atunci, nu cea corectată după."""
        s: dict = {}
        for k, x in self.j.items():
            if jucator in (None, k):
                for tr, z in x["aratat"].items():
                    q = s.setdefault(int(tr), [0.0, 0.0, 0.0, 0])
                    for i in range(4):
                        q[i] += z[i]
        return [{"de_la": t, "pana_la": t + self.TREAPTA, "zis_pct": round(100 * z[1] / z[0], 1), "iesit_pct": round(100 * z[2] / z[0], 1), "n": max(round(z[3]), 1)} for t, z in sorted(s.items()) if z[0] > 0]

    def stare(self) -> dict:
        return {"versiune": 1, "jucatori": self.j}

    def reia(self, d: dict | None):
        if isinstance(d, dict) and d.get("versiune") == 1 and isinstance(d.get("jucatori"), dict):
            self.j = d["jucatori"]
