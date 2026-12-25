"""Binance, pentru monedele care au contract și pe Kraken. Doi cititori:
- finanțarea, o cerere pe minut pentru toate contractele: cât se plătește la decontarea următoare (fracțiune pe decontare, nu pe oră; plus = plătește LONG). Citirea cade la secunda 50, deci ultima e
  chiar înainte de decontare. O plată mare devine eveniment când trece un prag și încă o dată în ultimul minut, cu `la_decontare` = adevărat;
- pozițiile deschise și raportul LONG/SHORT al conturilor, la 5 minute (cifrele lor ies la minutele 0, 5, 10…): două cereri pe monedă, cel mult 340 la 5 minute, în felii; limita lor pentru
  `/futures/data/…` e de 1000 la 5 minute. Raportul conturilor mari nu se citește: documentația cere cheie pentru el.
Documentația: developers.binance.com, USDⓈ-M Futures, Market Data (Mark Price, Open Interest Statistics, Long/Short Ratio)."""
from __future__ import annotations

from ..masuri import Miscari, tarie
from ..net import Eroare, FaraRaspuns
from ..unelte import ZI, cate, cifra, din_iso, moneda, nr, ora_ro, procent
from . import Asteapta, Citit, ev

BAZA = "https://fapi.binance.com"
MAXIM, RELE_LA_RAND = 170, 8
FELIE, INTRE_FELII_S = 8, 5.0                                # opt monede (16 cereri, câteva secunde), apoi un răgaz pentru ceilalți cititori: o tură de 170 ține cam 3 minute
MULTI = (83, 87, 91, 95)                                     # % din conturi pe LONG; pe altcoinuri 65–80% e obișnuit
PUTINI = (65, 70, 78, 86)                                    # % din conturi pe SHORT
PLATA = (.5, 1, 1.5, 2)                                      # % la o decontare


class Finantare(Citit):
    id, nume, fel = "binance_finantare", "Binance, finanțarea la decontare", "piață"
    ritm_s, faza, usor = 60, 50, True
    gazde = {"fapi.binance.com": .05}
    serii = {"binance_finantare": 300}

    def citeste(self, net, acum):
        K = self.comun.get("contracte")
        if not K:
            raise Asteapta(10, "aștept lista contractelor Kraken")
        S = {}                                               # moneda -> (simbolul, prețul, finanțarea, ora decontării); „1000PEPEUSDT” numai dacă nu există „PEPEUSDT”
        for x in net.json(BAZA + "/fapi/v1/premiumIndex"):
            s, p = str(x["symbol"]), nr(x.get("markPrice"))
            m = moneda(s[:-4]) if s.endswith("USDT") else None
            if m in K and p and (m not in S or s == m + "USDT"):
                S[m] = (s, p, nr(x.get("lastFundingRate")), din_iso(x.get("nextFundingTime")))
        if not S:
            raise ValueError("Binance fără contracte comune cu Kraken")
        self.comun["binance"] = {m: v[:2] for m, v in S.items()}
        E, C, mari = [], [], []
        for m, (_s, _p, r, t) in S.items():
            if r is None or not t:
                continue
            C.append(("binance_finantare", m, None, r))
            z, ramas = tarie(abs(100 * r), PLATA), t - acum
            if not z or not 0 < ramas <= 8 * 3600 + 60:
                continue
            mari.append((abs(r), m, r))
            acum_ = ramas <= 75
            E.append(ev("finanțare", f"{m}: pe Binance, la decontarea de {'peste un minut' if acum_ else 'la ' + ora_ro(t)}, cine stă {'LONG' if r > 0 else 'SHORT'} plătește {procent(abs(100 * r), 2, False)}", [m], None,
                        min(5.0, z + .5 * acum_), acum, f"{m}|{int(t)}|{'final' if acum_ else int(z)}|{r > 0}", pe_scurt=f"o plată de {procent(100 * r, 2)} la decontarea Binance", rata=r, t_decontare=t, la_decontare=acum_))
        self.text = f"cea mai mare plată la decontarea următoare: {max(mari)[1]}, {procent(100 * max(mari)[2], 2)}" if mari else f"{cate(len(S), 'contract', 'contracte')}, nicio plată de peste {cifra(PLATA[0], 1)}% la decontarea următoare"
        return E, C


class Pozitii(Citit):
    id, nume, fel = "binance_pozitii", "Binance, poziții deschise și LONG/SHORT", "piață"
    ritm_s, faza = 300, 45
    gazde = {"fapi.binance.com": .05}
    serii = {"binance_pozitii": 300, "binance_long_short": 300}

    def __init__(self):
        super().__init__()
        self.m = Miscari("pe Binance", pozitii_min=500_000.0)
        self.tura, self.poz, self.rau, self.btc = [], {}, 0, None      # ce mai e de citit în tura asta; pozițiile citite; câte monede la rând n-au răspuns

    def _incepe(self):
        S = self.comun.get("binance")
        if not S:
            raise Asteapta(10, "aștept lista contractelor Binance")
        self.tura = [(m, *S[m]) for m in sorted(S, key=lambda m: (m not in ("BTC", "ETH"), m))[:MAXIM]]
        self.poz, self.rau = {}, 0

    def citeste(self, net, acum):
        if not self.tura:
            self._incepe()
        E, C, felie, self.tura = [], [], self.tura[:FELIE], self.tura[FELIE:]
        try:
            for m, s, pret in felie:
                try:
                    a = self._ultimul(net, "openInterestHist", s)
                    b = self._ultimul(net, "globalLongShortAccountRatio", s)
                    self.rau = 0
                except FaraRaspuns:
                    raise
                except Eroare:                               # o monedă fără răspuns nu le ține în loc pe celelalte
                    self.rau += 1
                    if self.rau >= RELE_LA_RAND:
                        raise
                    continue
                self._o_moneda(m, pret, a, b, acum, E, C)
        except Exception:
            self.tura = []                                   # tura următoare începe de la capăt
            raise
        if self.tura:
            self.continua = INTRE_FELII_S
        else:
            if not self.poz:
                raise ValueError("nicio cifră de la Binance")
            E += self.m.vezi(acum, self.poz, lambda p: False)
            self.text = cate(len(self.poz), "contract", "contracte") + (f"; la BTC, {cifra(self.btc)}% din conturi stau LONG" if self.btc else "")
        return E, C

    def _o_moneda(self, m, pret, a, b, acum, E, C):
        if a and nr(a.get("sumOpenInterestValue")) is not None:
            C.append(("binance_pozitii", m, nr(a["timestamp"]) / 1000, nr(a["sumOpenInterestValue"])))
            self.poz[m] = (pret, None, nr(a.get("sumOpenInterest")))
        lung, scurt = (nr(b.get("longAccount")), nr(b.get("shortAccount"))) if b else (None, None)
        if lung is not None and scurt:
            C.append(("binance_long_short", m, nr(b["timestamp"]) / 1000, lung / scurt))
            x = 100 * lung / (lung + scurt)
            self.btc = x if m == "BTC" else self.btc
            e = self._extrem(m, x, acum)
            E += [e] if e else []

    @staticmethod
    def _ultimul(net, ce, s):
        d = net.json(f"{BAZA}/futures/data/{ce}?symbol={s}&period=5m&limit=1")
        return d[-1] if isinstance(d, list) and d else None

    @staticmethod
    def _extrem(m, lung, t):
        """Când aproape toate conturile stau de aceeași parte: cel mult o dată pe zi pentru fiecare treaptă."""
        z, parte, x = (tarie(lung, MULTI), "LONG", lung) if lung >= 50 else (tarie(100 - lung, PUTINI), "SHORT", 100 - lung)
        if not z:
            return None
        return ev("sentiment", f"{m}: {procent(x, 0, False)} din conturile de pe Binance stau {parte}", [m], None, z, t, f"{m}|{int(t) // ZI}|{int(z)}|{parte}", pe_scurt=f"{procent(x, 0, False)} din conturi pe {parte}", lung_pct=round(lung, 1))


CITITORI = [Finantare, Pozitii]
