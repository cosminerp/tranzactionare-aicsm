"""Simțul „Lumea”: ce se întâmplă în afara pieței proprii. Aur, petrol, indici, acțiuni, dolar; ce plătesc oamenii pe opțiuni; prima din Coreea și din America; dolari digitali noi; teama; ora și ziua.

Vorbește despre două lucruri, ținute despărțite:
  diferențele dintre piețe (partea proprie): care monedă e legată de bursă, de aur, de dolar, și ce are numai ea. Aici sute de rânduri pe zi pot fi sute de dovezi;
  piața întreagă (partea clasei): o singură părere pentru toate, deci dovada ei se numără în zile, nu în rânduri.
Dacă spune mereu aceeași parte la toate piețele, nu e o părere, e alunecarea pieței din perioada învățată (proba: `livrare/aceeasi_parte.py`, dată examenului).

O singură funcție de intrări, aceeași pentru istoric și pentru viu:
  sursele → `Stare`: un tabel cu rânduri din oră în oră, socotite înapoi de la clipa t (t, t − 1 oră, t − 2 ore…), cu ce se AFLASE până la fiecare (NaN = nu se știa sau era prea vechi);
  `calculeaza(X)`: cifrele fiecărui rând (mișcări în abateri, prime în abateri…), numai din trecut;
  `factor(…)`, `propriu(…)`: intrările celor două părți ale creierului (mișcarea clasei întregi; mișcarea proprie a pieței), plus ora și ziua lui t.
Pe viu, `intrari(c)` face tabelul în fiecare minut din oracolul din memorie (VIU.md), deci ce spune e mereu proaspăt; la învățat, tabelul se face din arhive. Ce lipsește e NaN.

Timpul: un rând = tot ce are ora aflării ≤ clipa lui. Piețele cu program (petrol, indici, acțiuni, euro) stau pe loc cât sunt închise și pe viu: din mișcările lor de weekend rețeaua nu a învățat.
Sămânța (`lume_samanta.npz`): ultimele 45 de zile de dinaintea instalării, din aceleași contracte ca pe viu; fără ea, abaterile pe 30 de zile ar lipsi o lună. Ce aflăm pe viu are întâietate."""
from __future__ import annotations

import datetime as _dt
from pathlib import Path

import numpy as np

from ..comun import CLASE

ID = "lume"
CE = "aurul, petrolul, indicii și acțiunile, opțiunile, primele din Coreea și America, dolarii digitali noi, teama, ora și ziua"
BARE = 8640                                                  # numai pentru orele întregi ale tuturor piețelor (`bare.din_clipa`): cât de legată e fiecare de lume
VERSIUNE = 1
ORA, ZI = 3600, 86400
ORE_TINUTE = 840                                             # câte rânduri are tabelul pe viu: cele 35 de zile pe care le ține oracolul în memorie; fereastra cea mai lungă de mai jos are 816
TAIE = 8.0                                                   # nicio mișcare nu trece de 8 abateri

# ---------- seriile: nume -> (seria din oracol, piața ei, programul, cât de veche poate fi, în secunde) ----------
_PRET = lambda piata, program: ("kraken_pret", piata, program, 2 * ORA)
SERII = {"aur": _PRET("PAXG", "mereu"), "petrol": _PRET("WTIOIL", "cme"), "us500": _PRET("SPYX", "cme"), "us100": _PRET("US100", "cme"), "eur": _PRET("EUR", "valute")}
ACTIUNI = ("NVDA", "TSLA", "AAPL", "GOOGL", "META", "AMZN", "COIN", "MSTR", "HOOD")
SERII.update({a.lower(): _PRET(a + "X", "actiuni") for a in ACTIUNI})
SERII.update({"x_" + a.lower(): _PRET(a + "X", "mereu") for a in ACTIUNI})      # aceleași contracte, zi și noapte: cât s-a mișcat clasa lor pe Kraken
MONEDE = ("BTC", "ETH", "SOL", "XRP", "DOGE", "ADA", "LINK", "AVAX", "LTC", "BCH", "DOT", "UNI")      # după ele se socotește cât s-au mișcat monedele: mereu aceleași, ca cifra să însemne pe viu ce a însemnat la învățat
SERII.update({"m_" + m: _PRET(m, "mereu") for m in MONEDE})
SERII.update({"dvol_btc": ("dvol", "BTC", "mereu", 3 * ORA), "dvol_eth": ("dvol", "ETH", "mereu", 3 * ORA), "incl_btc": ("inclinare_30z", "BTC", "mereu", 3 * ORA), "incl_eth": ("inclinare_30z", "ETH", "mereu", 3 * ORA),
              "dolari": ("stabile_usd", "TOATE", "zilnic", 3 * ZI), "teama": ("frica_lacomie", "TOATE", "mereu", 3 * ZI)})
PRIMA = ("BTC ETH SOL XRP DOGE ADA AVAX LINK LTC BCH DOT UNI AAVE SUI NEAR HBAR XLM ETC ZEC PEPE SHIB ONDO ENA WLD FIL ARB APT ALGO INJ FET").split()      # monedele la care colectorul ține primele
SERII.update({"cb_" + m: ("coinbase_prima", m, "mereu", 2 * ORA) for m in ("BTC", "ETH")})      # numai ele: din iulie 2025, la monedele rare, închiderile orare din arhiva Coinbase cuprind minute de după oră
SERII.update({"kr_" + m: ("upbit_prima", m, "mereu", 2 * ORA) for m in PRIMA})
GRABA = ("1INCH AAVE ADA AGLD AKT ALGO ALT ANIME ANKR API3 APT ARB ARKM ATH ATOM AVAX AXL AXS BAT BCH BEAM BERA BIGTIME BIO CFG CFX CHZ COMP CRO CRV DEEP DOGE DOT EGLD ENA ENS ETC ETH ETHFI FIL GLM GMT GRT HBAR ICP IMX "
         "INJ IO IOTA IOTX JTO JUP KAITO KAVA KNC LINK LPT LSK MANA MASK MEW MINA MOODENG MORPHO MOVE NEAR NEO NMR NOT ONDO OP ORCA PENDLE PENGU PEPE POL PYTH QTUM RAY RENDER RSR SAND SC SEI SHIB SOL SPK SPX STRK STX SUI "
         "SUPER SYRUP THETA TIA TRUMP TRX UNI VET VIRTUAL VVV W WAVES WCT WIF WLD WLFI XCN XLM XPL XRP XTZ YGG ZETA ZK ZRO ZRX").split()
SERII.update({"vk_" + m: ("cota_upbit", m, "ieri", 2 * ZI) for m in GRABA})      # ln(volumul Upbit / volumul Binance), pe ziua de ieri
VIZITE = ("BTC ETH SOL XRP BNB DOGE ADA TRX AVAX SHIB LINK DOT LTC BCH NEAR POL UNI ICP XLM ETC XMR ZEC DASH FIL ALGO XTZ AAVE WLD TRUMP MELANIA WLFI HYPE PUMP FARTCOIN HBAR TAO CRO ARB DYDX PENGU FET WIF TON").split()
SERII.update({"wi_" + m: ("vizite_wikipedia", m, "vizite", 3 * ZI) for m in VIZITE})
S = {n: i for i, n in enumerate(SERII)}
MONEDE_PROPRII = tuple(dict.fromkeys((*PRIMA, *GRABA, *VIZITE)))      # monedele care au și intrări numai ale lor
_LOC = {m: i for i, m in enumerate(MONEDE_PROPRII)}

# ---------- intrările ----------
_ORE = (1, 4, 24, 120)
_F = ("1h", "4h", "1z", "5z")
GLOBALE = tuple(f"{a}_{f}" for a in ("aur", "petrol", "indici", "actiuni") for f in _F) + (
    "dolar_1z", "vol_btc", "vol_btc_schimb_1z", "vol_eth", "vol_eth_schimb_1z", "inclinare_schimb_1z", "prima_coinbase", "prima_coinbase_acum", "prima_coreea", "prima_coreea_acum", "dolari_noi_7z", "teama_lacomie")
CEAS = ("ora_sin", "ora_cos", "asia", "europa", "america", "weekend", "vineri", "pana_la_decontare", "expirare_optiuni")
PE_CLASA = ("ramas_1h", "ramas_4h", "ramas_1z", "clasa_actiune", "clasa_marfa", "clasa_indice")
LEG = ("actiuni", "bursa", "aur", "petrol", "dolar", "optiuni")      # de ce din lume poate fi legată o piață
PROPRII = ("beta", "prima_coreea_moneda", "graba_coreeana", "atentie", *("legat_" + k for k in LEG))
ORE_LEG, GREU_LEG = 672, 120.0                               # legăturile: din ultimele 28 de zile de ore; strânse spre zero cu cinci zile de presupunere
DIN_GLOBALE = ("aur_1z", "indici_1h", "indici_4h", "indici_1z", "actiuni_1z", "vol_btc", "vol_btc_schimb_1z", "prima_coreea", "dolari_noi_7z", "teama_lacomie")      # și pentru mișcarea proprie: când se despart piețele
INTRARI = {"factor": list(GLOBALE + CEAS + PE_CLASA), "propriu": list(PROPRII + PE_CLASA[3:] + CEAS + DIN_GLOBALE)}
BETA_H = 3                                                   # beta dată ca intrare: cea pe 240 de minute
_DG = [GLOBALE.index(n) for n in DIN_GLOBALE]
_GRUP = (("aur_", "aur"), ("petrol_", "petrol"), ("indici_", "indici"), ("actiuni_", "acțiuni"), ("dolar_1z", "dolar"), ("vol_", "opțiuni"), ("inclinare", "opțiuni"), ("prima_", "prime"), ("graba", "prime"), ("dolari_noi", "bani noi"),
         ("teama", "oameni"), ("atentie", "oameni"), ("ramas_", "rămas în urmă"), ("clasa_", "clasa"), ("beta", "clasa"), ("legat_", "legături"))
_PE = {"1h": "într-o oră", "4h": "în 4 ore", "1z": "într-o zi", "5z": "în 5 zile"}
_CE = {"aur": "aurul: cât s-a mișcat", "petrol": "petrolul: cât s-a mișcat", "indici": "S&P 500 și Nasdaq: cât s-au mișcat", "actiuni": "acțiunile americane mari: cât s-au mișcat", "ramas": "cu cât a rămas clasa pieței în urma indicilor"}
_OM = {"dolar_1z": "dolarul față de euro, într-o zi", "vol_btc": "cât de scumpe sunt opțiunile pe BTC față de cât se mișcă", "vol_btc_schimb_1z": "cât s-au scumpit opțiunile pe BTC într-o zi", "vol_eth": "cât de scumpe sunt opțiunile pe ETH față de cât se mișcă",
       "vol_eth_schimb_1z": "cât s-au scumpit opțiunile pe ETH într-o zi", "inclinare_schimb_1z": "opțiunile s-au mutat spre creștere (+) sau spre apărare (−)", "prima_coinbase": "cu cât plătesc americanii mai mult ca de obicei",
       "prima_coinbase_acum": "prima americană în ultimele 4 ore față de ultima săptămână", "prima_coreea": "cu cât plătesc coreenii mai mult ca de obicei", "prima_coreea_acum": "prima coreeană în ultimele 4 ore față de ultima zi", "dolari_noi_7z": "dolari digitali noi într-o săptămână, în procente", "teama_lacomie": "teamă (−) sau lăcomie (+)",
       "ora_sin": "ora din zi (răsărit–apus)", "ora_cos": "ora din zi (noapte–amiază)", "asia": "sesiunea din Asia", "europa": "sesiunea din Europa", "america": "bursa din New York e deschisă", "weekend": "sâmbătă sau duminică", "vineri": "vineri",
       "pana_la_decontare": "cât a trecut din cele 8 ore până la plata finanțării", "expirare_optiuni": "cât de aproape e expirarea opțiunilor de vineri", "clasa_actiune": "piața e o acțiune", "clasa_marfa": "piața e un metal sau energie",
       "clasa_indice": "piața e un indice", "beta": "cât de tare se mișcă piața odată cu clasa ei", "prima_coreea_moneda": "cu cât e mai scumpă moneda în Coreea decât restul de acolo",
       "legat_actiuni": "cât se mișcă, față de clasa ei, odată cu acțiunile americane mari", "legat_bursa": "cât se mișcă, față de clasa ei, odată cu S&P 500 și Nasdaq", "legat_aur": "cât se mișcă, față de clasa ei, odată cu aurul", "legat_petrol": "cât se mișcă, față de clasa ei, odată cu petrolul",
       "legat_dolar": "cât se mișcă, față de clasa ei, odată cu dolarul", "legat_optiuni": "cât se mișcă, față de clasa ei, odată cu prețul opțiunilor",
       "graba_coreeana": "cât de grăbiți au fost coreenii pe moneda asta în ultimele 3 zile", "atentie": "câți i-au citit pagina de Wikipedia, față de obicei"}


def _valori() -> dict:
    """Cum se scrie pe ecran fiecare intrare (formele, în VIU.md)."""
    ori, da = ["lin", 1, "× cât de obicei"], ["da_nu"]
    V = {n: ori for n in (*GLOBALE, *PE_CLASA[:3], "prima_coreea_moneda", "graba_coreeana")}
    V.update({n: ["exp", 1, "× cât se mișcă de obicei"] for n in ("vol_btc", "vol_eth")}, **{n: ["ln1p", 100, "%"] for n in ("vol_btc_schimb_1z", "vol_eth_schimb_1z")}, inclinare_schimb_1z=["lin", 1, "puncte pe an"], dolari_noi_7z=["lin", 1, "%"],
             teama_lacomie=["lin", 25, "peste 50 din 100"], beta=["lin", 1, "× clasa"], atentie=["ln1p", 100, "% față de obicei"], **{"legat_" + k: ["lin", 100, "% legătură"] for k in LEG}, pana_la_decontare=["lin", 8, "ore din 8"], expirare_optiuni=["lin", 100, "% din ultima zi"],
             ora_sin=["ora"], ora_cos=["ora"], **{n: da for n in (*CEAS[2:7], *PE_CLASA[3:])})
    return {p: {n: V[n] for n in N} for p, N in INTRARI.items()}


VALORI = _valori()


def om(nume: str) -> str:
    """Numele unei intrări, pentru ecran."""
    a, _, f = nume.rpartition("_")
    return _OM.get(nume) or f"{_CE[a]} {_PE[f]}, în abateri"


def grup(nume: str) -> str:
    return next((g for p, g in _GRUP if nume.startswith(p)), "ora și ziua")


# ---------- programul piețelor ----------
def _vara_sua(an: int) -> tuple:
    """Ora de vară în America: a doua duminică din martie, 07:00 UTC – prima duminică din noiembrie, 06:00 UTC."""
    d = lambda luna, a_cata: _dt.date(an, luna, 1) + _dt.timedelta(days=(6 - _dt.date(an, luna, 1).weekday()) % 7 + 7 * (a_cata - 1))
    s = lambda z, h: (z - _dt.date(1970, 1, 1)).days * ZI + h * ORA
    return s(d(3, 2), 7), s(d(11, 1), 6)


_VARA = np.array([_vara_sua(a) for a in range(2019, 2046)], np.int64)


def ora_ny(t):
    """(secunda din zi, ziua săptămânii cu luni = 0), după ceasul din New York."""
    t = np.asarray(t, np.int64)
    i = np.clip(np.searchsorted(_VARA[:, 0], t, "right") - 1, 0, len(_VARA) - 1)
    l = t - np.where((t >= _VARA[i, 0]) & (t < _VARA[i, 1]), 4, 5) * ORA
    return l % ZI, (l // ZI + 3) % 7


def deschis(program: str, t):
    """Chiar înainte de t se tranzacționa? (cme: contractele futures americane; valute: euro/dolar; actiuni: bursa din New York, cu programul prelungit)"""
    t = np.asarray(t, np.int64)
    if program not in ("cme", "valute", "actiuni"):
        return np.ones(t.shape, bool)
    s, z = ora_ny(t - 1)
    h = s // ORA
    if program == "actiuni":
        return (z < 5) & (h >= 4) & (h < 20)
    pauza = h == 17 if program == "cme" else np.zeros(t.shape, bool)
    return ~pauza & np.where(z == 6, h >= (18 if program == "cme" else 17), np.where(z == 4, h < 17, z < 5))


def clipa(program: str, t):
    """Clipa a cărei valoare intră în rândul de la t."""
    t = np.asarray(t, np.int64)
    if program == "actiuni":                                 # în programul de bursă: cu jumătate de oră înainte (acolo se încheie lumânările din care s-a învățat)
        s, _ = ora_ny(t)
        return np.where((s > 34200) & (s < 57600), t - 1800, t)
    if program == "zilnic":                                  # totalul de la miezul nopții, folosit după 26 de ore
        return (t - 26 * ORA) // ZI * ZI + ORA
    if program == "ieri":                                    # cifra zilei de ieri: ultima citire dinaintea miezului nopții (UTC)
        return t // ZI * ZI
    if program == "vizite":                                  # ce se aflase la ultimul prânz (12:00 UTC)
        return (t - 12 * ORA) // ZI * ZI + 12 * ORA
    return t


# ---------- tabelul ----------
class Stare:
    """X[k, serie] = ce se știa la clipa t[k]; rândurile sunt din oră în oră, ultimul la `pana_la`."""
    def __init__(self, pana_la: int, ore: int):
        self.t = int(pana_la) - ORA * np.arange(int(ore) - 1, -1, -1, dtype=np.int64)
        self.X = np.full((int(ore), len(S)), np.nan)
        self._p = {}

    def _program(self, program):
        if program not in self._p:
            self._p[program] = clipa(program, self.t), deschis(program, self.t)
        return self._p[program]

    def coloana(self, nume: str, t_aflat, valoare):
        """Dintr-o serie (ora aflării, crescătoare; valoarea): ultima valoare aflată până la clipa fiecărui rând, dacă nu e prea veche și dacă piața era deschisă."""
        _, _, program, vechi = SERII[nume]
        (c, d), t, v = self._program(program), np.asarray(t_aflat), np.asarray(valoare, float)
        if not len(t):
            return np.full(len(c), np.nan)
        i = np.searchsorted(t, c, "right") - 1
        j = np.maximum(i, 0)
        return np.where((i >= 0) & d & (c - t[j] <= vechi), v[j], np.nan)

    def pune(self, nume: str, t_aflat, valoare):
        self.X[:, S[nume]] = self.coloana(nume, t_aflat, valoare)

    def rand(self, t):
        """Rândul ultimei clipe din tabel până la t."""
        return (np.asarray(t, np.int64) - self.t[0]) // ORA


# ---------- socoteli pe coloane, numai cu trecutul ----------
def _umple(x, cel_mult):
    """Ultima valoare știută, cel mult `cel_mult` ore în urmă."""
    n = np.arange(len(x)).reshape(-1, *[1] * (x.ndim - 1))
    i = np.maximum.accumulate(np.where(np.isfinite(x), n, -1), axis=0)
    return np.where((i >= 0) & (n - i <= cel_mult), np.take_along_axis(x, np.maximum(i, 0), 0), np.nan)


def _inapoi(x, n):
    o = np.full_like(x, np.nan)
    o[n:] = x[:-n]
    return o


def _suma(x, n):
    o = np.cumsum(x, axis=0)
    o[n:] = o[n:] - o[:-n].copy()
    return o


def _medie(x, n, minim):
    """Media pe ultimele n ore, din câte se știu; NaN dacă sunt mai puține de `minim`."""
    ok = np.isfinite(x)
    k = _suma(ok.astype(float), n)
    return np.where(k >= minim, _suma(np.where(ok, x, 0.0), n) / np.maximum(k, 1), np.nan)


def _abatere(x, n, minim):
    """(media, abaterea) pe ultimele n ore."""
    m0 = np.nan_to_num(_medie_rand(np.moveaxis(x, 0, -1)))   # scăzută întâi, ca pătratele să nu piardă zecimale
    m = _medie(x - m0, n, minim)
    return m + m0, np.sqrt(np.maximum(_medie((x - m0) ** 2, n, minim) - m * m, 0.0))


def _medie_rand(x):
    """Media pe ultima dimensiune, din câte se știu."""
    ok = np.isfinite(x)
    k = ok.sum(-1)
    return np.where(k > 0, np.where(ok, x, 0.0).sum(-1) / np.maximum(k, 1), np.nan)


def _z(x, m, s, podea):
    return np.where(s > podea, (x - m) / np.maximum(s, podea), np.nan)


def calculeaza(X) -> dict:
    """Din tabelul pe ore: {"G" [ore, globale], "R" [ore, 4 clase, 3], "P" [ore, monede proprii, 3], "ok" [ore]}. NaN = nu se știe."""
    ia = lambda n: X[:, [S[x] for x in n]]
    L = _umple(np.log(ia(("aur", "petrol", "us500", "us100", "eur", *(a.lower() for a in ACTIUNI), *("m_" + m for m in MONEDE), *("x_" + a.lower() for a in ACTIUNI)))), 120)      # 120 de ore trec peste orice weekend lung
    r1 = L - _inapoi(L, 1)
    sig = np.sqrt(_medie(r1 * r1, 720, 200))                 # abaterea pe o oră, din ultimele 30 de zile
    Z = np.stack([np.clip((L - _inapoi(L, h)) / np.maximum(sig * h ** .5, 1e-5), -TAIE, TAIE) for h in _ORE], 2)      # [ore, prețuri, 4]
    a0, m0, n0 = 5, 5 + len(ACTIUNI), 5 + len(ACTIUNI) + len(MONEDE)
    media = lambda a, b: _medie_rand(np.moveaxis(Z[:, a:b], 1, 2))
    aur, petrol, indici, actiuni, monede, contracte = Z[:, 0], Z[:, 1], media(2, 4), media(a0, m0), media(m0, n0), media(n0, Z.shape[1])
    G = [*aur.T, *petrol.T, *indici.T, *actiuni.T, -Z[:, 4, 2]]
    for m, i in (("btc", m0), ("eth", m0 + 1)):
        v = _umple(np.log(X[:, S["dvol_" + m]]), 6)
        G += [v - np.log(np.maximum(100 * sig[:, i] * 8760 ** .5, 1e-3)), v - _inapoi(v, 24)]
    k = _medie_rand(_medie(ia(("incl_btc", "incl_eth")), 24, 6))
    G.append(k - _inapoi(k, 24))
    for p in ("cb_", "kr_"):
        x = _medie_rand(ia((p + "BTC", p + "ETH")))
        zi = _medie(x, 24, 12)
        G.append(_z(zi, *_abatere(zi, 720, 200), 1e-6))
        G.append(_z(_medie(x, 4, 2), _medie(x, 168, 84) if p == "cb_" else zi, _abatere(x, 720, 200)[1], 1e-6))      # ultimele 4 ore: în America față de ultima săptămână, în Coreea față de ultima zi
    d = _umple(np.log(X[:, S["dolari"]]), 48)
    G += [100 * (d - _inapoi(d, 168)), (_umple(X[:, S["teama"]], 48) - 50) / 25]
    G = np.clip(np.stack(G, 1), -TAIE, TAIE)
    marfa = _medie_rand(np.stack([aur, petrol], 2))
    R = np.stack([indici - monede, indici - contracte, indici - marfa, indici - contracte], 1)[:, :, :3]      # acțiunile și indicii de pe Kraken merg zi și noapte: se văd și noaptea, și în weekend
    # intrările proprii ale monedelor
    P = np.full((len(X), len(MONEDE_PROPRII), 3), np.nan)
    loc = lambda L_: [_LOC[m] for m in L_]
    x = ia(["kr_" + m for m in PRIMA[1:]]) - X[:, [S["kr_BTC"]]]
    P[:, loc(PRIMA[1:]), 0] = _z(x, *_abatere(x, 168, 100), 1e-6)
    x = _umple(ia(["vk_" + m for m in GRABA]), 24)           # o cifră pe zi, care stă 24 de ore: 30 de zile = 30 de valori
    z = _z(x, *_abatere(_inapoi(x, 24), 720, 480), 1e-3)
    P[:, loc(GRABA), 1] = np.maximum(np.fmax(np.fmax(z, _inapoi(z, 24)), _inapoi(z, 48)), 0)
    x = _umple(np.log(np.maximum(ia(["wi_" + m for m in VIZITE]), 1)), 24)
    P[:, loc(VIZITE), 2] = x - _medie(_inapoi(x, 24), 672, 300)
    are = [np.isfinite(v) for v in (aur[:, 2], indici[:, 2], actiuni[:, 2], G[:, GLOBALE.index("vol_btc")], G[:, GLOBALE.index("teama_lacomie")])]
    return {"G": G, "R": R, "P": np.clip(P, -TAIE, TAIE), "ok": np.isfinite(X[:, S["m_BTC"]]) & np.isfinite(monede[:, 0]) & (sum(a.astype(int) for a in are) >= 4)}


def lumea_pe_ore(X) -> np.ndarray:
    """Cât s-au mișcat în fiecare oră cele șase lucruri din `LEG`: [ore, 6]. O piață închisă stă pe loc; saltul de după pauză cade în ora redeschiderii."""
    L = _umple(np.log(X[:, [S[n] for n in ("us500", "us100", "aur", "petrol", "eur", "dvol_btc", "dvol_eth", *(a.lower() for a in ACTIUNI))]]), 120)
    g = L - _inapoi(L, 1)
    return np.stack([_medie_rand(g[:, 7:]), _medie_rand(g[:, :2]), g[:, 2], g[:, 3], -g[:, 4], _medie_rand(g[:, 5:7])], 1)


def legaturi(c, grup, g) -> np.ndarray:
    """Cât de legată e mișcarea proprie a fiecărei piețe (fără a clasei ei) de fiecare lucru din lume: [piețe, 6], între −1 și 1, strâns spre zero; NaN sub o săptămână de ore știute.
    c [ore + 1, piețe] = ln prețul la ore întregi, grup [piețe] = clasa care se scoate, g [ore, 6] = `lumea_pe_ore`, pe aceleași ore."""
    r = np.clip(np.diff(c, axis=0), -.25, .25)
    ok = np.isfinite(r)
    r, n = np.where(ok, r, 0.0), ok.sum(0)
    s = np.sqrt((r * r).sum(0) / np.maximum(n, 1))
    bun = (n >= 168) & (s > 1e-6)
    w, e = np.where(ok & bun, 1 / np.where(bun, s, 1.0), 0.0), np.zeros_like(r)
    for k in np.unique(grup):
        m = np.asarray(grup) == k
        f = (r[:, m] * w[:, m]).sum(1) / np.maximum(w[:, m].sum(1), 1e-9) * ((bun & m).sum() >= 3)      # sub trei piețe nu există o clasă de scos
        e[:, m] = r[:, m] - (r[:, m] * f[:, None]).sum(0) / np.maximum((ok[:, m] * f[:, None] ** 2).sum(0), 1e-12) * f[:, None]
    e = np.where(ok, e, 0.0)
    z = np.clip(e / np.maximum(np.sqrt((e * e).sum(0) / np.maximum(n, 1)), 1e-9), -6, 6)
    stiu, g = (np.isfinite(g) & (g != 0)).sum(0) >= 100, np.nan_to_num(g)
    g = np.clip(g / np.maximum(np.sqrt((g * g).mean(0)), 1e-9), -6, 6)
    return np.where(bun[:, None] & stiu, (z.T @ g) / (ok.T.astype(float) @ (g * g) + GREU_LEG), np.nan)


def ceas(t) -> np.ndarray:
    """Ora și ziua, din clipa însăși: [len(t), len(CEAS)]."""
    t = np.asarray(t, np.int64)
    s, z = t % ZI, (t // ZI + 3) % 7                         # luni = 0
    a, (sn, zn) = 2 * np.pi * s / ZI, ora_ny(t)
    pana = (4 * ZI + 8 * ORA - (z * ZI + s)) % (7 * ZI)      # până vineri la 08:00 UTC, când expiră opțiunile
    return np.stack([np.sin(a), np.cos(a), s < 8 * ORA, (s >= 7 * ORA) & (s < 16 * ORA) & (z < 5), (zn < 5) & (sn >= 34200) & (sn < 57600), z >= 5, z == 4, s % (8 * ORA) / (8 * ORA), np.maximum(0, 1 - pana / ZI)], 1).astype(float)


_CLASA_1 = np.eye(4)[:, 1:]


def factor(C: dict, st: Stare, t) -> np.ndarray:
    """Intrările pentru mișcarea claselor: [len(t), 4 clase, d] float32."""
    k, n = st.rand(t), len(np.atleast_1d(t))
    o = np.empty((n, 4, len(INTRARI["factor"])), "f4")
    a, b = len(GLOBALE), len(GLOBALE) + len(CEAS)
    o[:, :, :a], o[:, :, a:b], o[:, :, b:b + 3], o[:, :, b + 3:] = C["G"][k][:, None], ceas(t)[:, None], C["R"][k], _CLASA_1
    return o


def locuri(monede) -> np.ndarray:
    """Locul fiecărei monede („BTC”, „NVDAX”…) printre cele cu intrări proprii; −1 = nu are."""
    return np.array([_LOC.get(m, -1) for m in monede], int)


def propriu(C: dict, st: Stare, t, clasa, beta, loc, leg) -> np.ndarray:
    """Intrările pentru mișcarea proprie, pe rânduri (t[i], piața i): clasa = indicele în CLASE, beta = beta ei pe 240 de minute, loc = `locuri(...)`, leg [n, 6] = `legaturi` ale zilei. [n, d] float32."""
    k, loc = st.rand(t), np.asarray(loc)
    P = np.where((loc >= 0)[:, None], C["P"][k, np.maximum(loc, 0)], np.nan)
    return np.concatenate([np.asarray(beta, float)[:, None], P, np.asarray(leg, float), _CLASA_1[np.asarray(clasa, int)], ceas(t), C["G"][k][:, _DG]], 1).astype("f4")


# ---------- pe viu ----------
class Tabel:
    """Tabelul clipei, refăcut în fiecare minut din oracolul din memorie. Între minute nu ține decât sămânța."""
    def __init__(self, samanta=None):
        self.t, self.st, self.C, self.x0 = None, None, None, None
        self.samanta = Path(samanta) if samanta else Path(__file__).with_name("lume_samanta.npz")

    def _samanta(self, st):
        if self.x0 is None:
            self.x0 = (0, np.zeros((0, 0)), [])
            if self.samanta.is_file():
                with np.load(self.samanta, allow_pickle=False) as z:
                    q = [(j, S[str(n)]) for j, n in enumerate(z["nume"]) if str(n) in S]
                    self.x0 = (int(z["t0"]), z["X"][:, [j for j, _ in q]].astype(float), [i for _, i in q])
        t0, x, col = self.x0
        k = (st.t - t0) // ORA
        a = (k >= 0) & (k < len(x))
        if a.any():
            st.X[np.ix_(a, col)] = x[k[a]]

    def la(self, oracol, t: int):
        """→ (cifrele din `calculeaza`, tabelul), cu ultimul rând chiar la t."""
        if t != self.t:
            st = Stare(t, ORE_TINUTE)
            self._samanta(st)
            for n, (serie, piata, _p, _v) in SERII.items():
                ta, v = oracol.serie(serie, piata, ore=ORE_TINUTE + 72)
                if len(ta):
                    v = np.asarray(v, float)
                    bun = np.isfinite(v)
                    y = st.coloana(n, ta, v) if bun.all() else st.coloana(n, np.asarray(ta)[bun], v[bun])
                    i = S[n]
                    st.X[:, i] = np.where(np.isfinite(y), y, st.X[:, i])
            self.t, self.st, self.C = t, st, calculeaza(st.X)
        return self.C, self.st


_tabel, _la_zi = Tabel(), Tabel()                            # tabelul minutului; cel de la miezul nopții, din care se fac legăturile zilei
_piete = (None, None)                                        # (lista piețelor, locurile lor)
_leg = (None, None, None)                                    # (ziua, lista piețelor, legăturile)


def _legaturile_zilei(c) -> np.ndarray:
    """`legaturi` la ultimul miez de noapte (UTC) dinaintea lui c.t, pentru toate piețele: se socotesc o dată pe zi, din orele întregi ale barelor Binance."""
    global _leg
    d0 = (int(c.t) - 1) // ZI * ZI
    if _leg[0] != d0 or _leg[1] is not c.piete:
        from . import bare as B
        o = np.full((c.M, len(LEG)), np.nan)
        try:
            q, sel = B.din_clipa(c)
        except Exception:  # noqa: BLE001 — fără bare (la pornire): legăturile lipsesc acum și se cer din nou în minutul următor
            return o
        i = np.searchsorted(q.ot, d0)
        if i >= ORE_LEG and i < len(q.ot) and q.ot[i] == d0:
            g = lumea_pe_ore(_la_zi.la(c.oracol, d0)[1].X)[-ORE_LEG:]
            o[sel] = legaturi(q.O["c"][i - ORE_LEG:i + 1], np.array([0, 1, 2, 1])[np.asarray(c.clasa)[sel]], g)
        _leg = (d0, c.piete, o)
    return _leg[2]


def intrari(c) -> dict:
    """c = Clipa (VIU.md). Rezultatul depinde numai de ce era aflat la c.t."""
    global _piete
    if _piete[0] is not c.piete:
        _piete = (c.piete, locuri([p["baza"] for p in c.piete]))
    t = int(c.t)
    leg = _legaturile_zilei(c)
    C, st = _tabel.la(c.oracol, t)
    return {"X": propriu(C, st, np.full(c.M, t, np.int64), c.clasa, np.asarray(c.beta)[:, BETA_H], _piete[1], leg), "ok": np.full(c.M, bool(C["ok"][-1])), "Xf": factor(C, st, np.array([t]))[0]}


assert len(CLASE) == 4 and CLASE[0] == "moneda"
