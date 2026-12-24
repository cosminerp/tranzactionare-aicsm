"""Executor pasiv SIMULAT pentru conturile virtuale (Kraken Futures). Modul pur: numai biblioteca standard, fără ceas, fără rețea.
NU TRIMITE NICIUN ORDIN: primește cotații și spune ce s-ar fi întâmplat cu un ordin mic (100–500 USD).

    o = ExecutorPasiv(sens=+1, pas=0.0001, marime_usd=300)                # +1 cumpără, -1 vinde; pas = pasul de preț al pieței
    r = o.cotatie(sec, bid, ask, ultim, ts_tranzactie)                    # o cotație pe secundă; prima = clipa deciziei
    r.stare -> 'in_drum' | 'asezat' | 'mutat' | 'trimis_imediat' | 'umplut' | 'trecut_pe_imediat' | 'renuntat'
    r.gata, r.pret, r.comision_pb, r.comision_usd, r.cost_pb (total față de mijlocul de la decizie), r.secunde, r.mutari

Regulile (aceleași ca în studiul din 24.12.2026, simulatorul C dă exact aceleași rezultate):
  * decizia folosește cotația din secunda t; ordinul e în registru de la t+latență; în secunda așezării nu se umple nimic;
  * stă la cel mai bun preț de pe partea lui; la fiecare `verifica_s` secunde se mută numai dacă piața a fugit (alții au preț mai bun);
  * e umplut numai dacă o tranzacție de DUPĂ așezare s-a făcut strict mai rău decât prețul nostru (a trecut prin noi) sau dacă partea
    opusă a ajuns la prețul nostru; o tranzacție exact la prețul nostru NU ajunge (poate au fost alții înainte la rând);
  * dacă la sosire prețul ar atinge partea opusă, ordinul e respins (post-only) și reașezat;
  * la limita de timp intră imediat, la partea opusă din secunda următoare, cu comisionul mare (sau renunță, dacă așa e politica);
  * cotațiile mai vechi de `vechi_s` secunde nu umplu, nu mută și nu declanșează intrarea imediată.

Din fluxul aplicației:  o.cotatie(int(acum), x["bid"], x["ask"], x["last"], x.get("ts_tranzactie"), x.get("ts_server"),
                                  x["bid_size"] * x["bid"], x["ask_size"] * x["ask"])

Costul așteptat, fără simulare:  cost_latura_pasiv(spread_pb, volatilitate, urgenta),  cost_latura_imediat(spread_pb),  alege(...)
"""
from __future__ import annotations
import math
from dataclasses import dataclass, asdict, replace

COMISION_PASIV_PB = 2.0
COMISION_IMEDIAT_PB = 5.0


@dataclass(frozen=True)
class Politica:
    limita_s: int = 900            # cât așteaptă înainte să intre imediat (0 = intră imediat din start)
    verifica_s: int = 10           # la câte secunde își verifică prețul (0 = nu îl mută niciodată)
    latenta_s: int = 1
    treapta: bool = False          # un pas în interiorul spreadului când are cel puțin 2 pași (nerecomandat, vezi README)
    renunta: bool = False          # la limită renunță în loc să intre imediat
    optimist: bool = False         # numai pentru comparație: umplut și de o tranzacție exact la prețul nostru
    vechi_s: int = 15
    alunecare_pb: float = 0.5      # la intrarea imediată, dacă nu se dă cantitatea de la primul nivel


@dataclass(frozen=True)
class Raspuns:
    stare: str
    gata: bool
    pret: float | None
    comision_pb: float
    comision_usd: float
    cost_pb: float | None          # numai la final: sens*(preț - mijloc la decizie)/mijloc + comision
    secunde: int                   # de la decizie
    mutari: int
    motiv: str = ""


def _bun(*x) -> bool:
    return all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in x)


def _pret(x: float) -> float:
    return float(f"{x:.12g}")


class ExecutorPasiv:
    def __init__(self, sens: int, pas: float, marime_usd: float = 300.0, politica: Politica = Politica(), salt_pasi: float | None = None):
        if sens not in (1, -1) or not _bun(pas, marime_usd):
            raise ValueError("sens = +1 (cumpără) sau -1 (vinde); pas și marime_usd pozitive")
        self.sens, self.pas, self.marime, self.pol, self.salt = sens, float(pas), float(marime_usd), politica, salt_pasi
        self.t = None              # secunda deciziei
        self.mij0 = None           # mijlocul la decizie, în pași, cu semnul sensului
        self.P = None              # prețul ordinului, în pași, cu semn
        self.act = None            # secunda în care ordinul ajunge în registru
        self.a = None              # secunda așezării (None = încă pe drum)
        self.ua = None             # ultimul preț cunoscut la așezare
        self.verif = None
        self.exec_la = None        # secunda execuției imediate, dacă a fost trimisă
        self.mutari = 0
        self.st = None             # ultima cotație bună: (sec, B, A, U, ts_tr, ts_srv, usd pe partea opusă)
        self.sec = None            # ultima secundă prelucrată
        self.r = Raspuns("nou", False, None, 0.0, 0.0, None, 0, 0)

    # ---------- intrarea ----------
    def cotatie(self, sec, bid, ask, ultim=None, ts_tranzactie=None, ts_server=None, bid_usd=None, ask_usd=None) -> Raspuns:
        """O cotație pe secundă, în ordine. Cele din aceeași secundă, mai vechi sau greșite (încrucișate, lipsă) se ignoră."""
        if self.r.gata:
            return self.r
        sec = int(sec)
        if (self.sec is not None and sec <= self.sec) or not _bun(bid, ask) or bid >= ask:
            return self.r
        s, p = self.sens, self.pas
        B, A = (round(bid / p), round(ask / p)) if s > 0 else (-round(ask / p), -round(bid / p))
        U = s * round(ultim / p) if _bun(ultim) else None
        noua = (sec, B, A, U, ts_tranzactie if _bun(ts_tranzactie) else None, ts_server if _bun(ts_server) else None, ask_usd if s > 0 else bid_usd)
        if self.t is None:                                          # clipa deciziei
            self.t, self.mij0, self.sec, self.st = sec, (A + B) / 2.0, sec, noua
            if self.pol.limita_s <= 0:
                self.exec_la = sec + self.pol.latenta_s
                return self._zi("trimis_imediat", None)
            self._aseaza(sec, B, A)
            return self._zi("in_drum", self.P)
        for x in range(self.sec + 1, sec):                          # secundele fără cotație nouă: ultima stare rămâne valabilă
            self._pas(x)
            if self.r.gata:
                return self.r
            if x - self.st[0] > self.pol.vechi_s:
                break                                               # date vechi: până la cotația nouă nu se mai poate întâmpla nimic
        self.st = noua
        self._pas(sec)
        self.sec = sec
        return self.r

    def renunta_acum(self) -> Raspuns:
        """Semnalul a dispărut: ordinul se retrage (ca simulare, la ultima secundă prelucrată). Un ordin imediat deja trimis nu se mai retrage."""
        if self.r.gata or self.t is None or self.exec_la is not None:
            return self.r
        return self._final("renuntat", self.sec, None, 0.0, "retras de aplicație")

    def grabeste(self) -> Raspuns:
        """Nu mai avem timp (de exemplu un stop): ordinul imediat pleacă acum și se execută la cotația de peste `latenta_s` secunde."""
        if self.r.gata or self.t is None or self.exec_la is not None:
            return self.r
        self.exec_la = self.sec + self.pol.latenta_s
        return self._zi("trimis_imediat", None, "grăbit de aplicație")

    # ---------- o secundă ----------
    def _aseaza(self, x, B, A):
        self.P = B + (1 if self.pol.treapta and A - B >= 2 else 0)
        self.act, self.verif, self.a = x + self.pol.latenta_s, x, None

    def _pas(self, x):
        t0, B, A, U, tr, srv, usd = self.st
        pol, vechi = self.pol, x - t0 > self.pol.vechi_s
        self.sec = x
        if self.exec_la is not None:                                # ordinul imediat e pe drum
            if x >= self.exec_la and not vechi:
                self._imediat(x, B, A, usd)
            return
        if self.a is None and x >= self.act and not vechi:
            if A <= self.P:                                         # post-only respins: piața a venit peste noi între timp
                if x - self.t < pol.limita_s:
                    self._aseaza(x, B, A)
                    self._zi("mutat", self.P, "respins la sosire, reașezat")
            else:
                self.a, self.ua = x, U
                self._zi("asezat", self.P)
        elif self.a is not None and not vechi:
            trecut = False
            if U is not None and tr is not None and tr >= self.a + 1:
                # prețul ultimei tranzacții trebuie să fie chiar al celei noi: mesajul de preț e la fel de nou ca ea
                proaspat = srv >= tr if srv is not None else (U != self.ua or x - tr >= 2)
                trecut = proaspat and (U < self.P or (pol.optimist and U == self.P))
            if trecut or A <= self.P:
                return self._final("umplut", x, self.P, COMISION_PASIV_PB, "tranzacție prin prețul nostru" if trecut else "partea opusă a ajuns la noi")
            if pol.verifica_s > 0 and x - self.verif >= pol.verifica_s and x - self.t < pol.limita_s:
                self.verif = x
                if B > self.P:
                    self._aseaza(x, B, A)
                    self.mutari += 1
                    self._zi("mutat", self.P, "piața a fugit")
        if x - self.t >= pol.limita_s and not vechi:
            if pol.renunta:
                return self._final("renuntat", x, None, 0.0, "limita de timp")
            self.exec_la = x + pol.latenta_s
            self._zi("trimis_imediat", None, "limita de timp")
        elif self.r.secunde != x - self.t:
            self.r = replace(self.r, secunde=x - self.t)

    def _imediat(self, x, B, A, usd):
        pret = float(A)
        if self.salt is not None and usd is not None:               # ce nu încape la primul nivel se ia de la următorul
            pret += max(0.0, 1.0 - usd / self.marime) * self.salt
        else:
            pret += abs(pret) * self.pol.alunecare_pb / 1e4
        self._final("trecut_pe_imediat", x, pret, COMISION_IMEDIAT_PB, self.r.motiv)

    # ---------- răspunsul ----------
    def _zi(self, stare, P, motiv=""):
        self.r = Raspuns(stare, False, None if P is None else _pret(self.sens * P * self.pas), 0.0, 0.0, None, self.sec - self.t, self.mutari, motiv)
        return self.r

    def _final(self, stare, x, P, com, motiv):
        cost = None if P is None else (P - self.mij0) / abs(self.mij0) * 1e4 + com
        self.r = Raspuns(stare, True, None if P is None else _pret(self.sens * P * self.pas), com, self.marime * com / 1e4, cost, x - self.t, self.mutari, motiv)
        return self.r

    # ---------- supraviețuirea unei reporniri ----------
    def salveaza(self) -> dict:
        d = {k: v for k, v in self.__dict__.items() if k not in ("pol", "r")}
        return {**d, "pol": asdict(self.pol), "r": asdict(self.r)}

    @classmethod
    def reface(cls, d: dict) -> "ExecutorPasiv":
        o = cls(d["sens"], d["pas"], d["marime"], Politica(**d["pol"]), d["salt"])
        for k, v in d.items():
            if k not in ("pol", "r"):
                setattr(o, k, tuple(v) if k == "st" and v is not None else v)
        o.r = Raspuns(**d["r"])
        return o


def ruleaza(cotatii, sens: int, pas: float, **k) -> Raspuns:
    """Trece un șir de cotații (tupluri sau dicționare cu argumentele lui `cotatie`) printr-un executor; întoarce ultimul răspuns."""
    o = ExecutorPasiv(sens, pas, **k)
    for c in cotatii:
        r = o.cotatie(**c) if isinstance(c, dict) else o.cotatie(*c)
        if r.gata:
            break
    return o.r


# ---------- costul așteptat pe o latură (formula fixată pe 20–21.12.2026, verificată pe 22–23.12.2026) ----------
ALUNECARE_PB = 0.2                 # măsurată la 300 USD (0,1 la 100 USD; 0,3 la 500 USD)
SPREAD_DOVEDIT_PB = 18.0           # peste, avem dovezi numai când spreadul e mic față de mișcarea pieței
RAPORT_DOVEDIT = 0.2               # spread / volatilitatea pe oră


def vol_ora_din_zi(abatere_zi_pb: float) -> float:
    """Volatilitatea tipică pe oră (pb), din abaterea standard a randamentelor zilnice (pb): 0,67/radical(24), măsurat pe 28 de piețe."""
    return 0.137 * abatere_zi_pb


def cost_latura_imediat(spread_pb: float) -> float:
    return COMISION_IMEDIAT_PB + spread_pb / 2 + ALUNECARE_PB


def timp_asteptare_min(spread_pb: float, volatilitate: float) -> float:
    """Cât durează în medie, fără limită, până revine prețul la noi (minute). volatilitate = pb pe oră."""
    x = spread_pb / volatilitate
    return 0.2 + 3.5 * x + 85.0 * x * x


def cost_latura_pasiv(spread_pb: float, volatilitate: float, urgenta: float = 0.0, limita_min: float = 15.0) -> float:
    """Costul prudent pe o latură (pb, cu comision) când așteptăm la cel mai bun preț cel mult `limita_min` minute, apoi intrăm imediat.
    spread_pb = spreadul total obișnuit (mediana pe 30 min); volatilitate = pb pe oră (rădăcina din suma pătratelor randamentelor de 1 min);
    urgenta = cu câți pb pe oră se așteaptă să fugă prețul în sensul ordinului cât timp așteptăm (0 pentru semnale de ore sau zile).
    Fără dovezi (spread peste 18 pb și mare față de mișcarea pieței) sau fără volatilitate: întoarce costul imediat."""
    im = cost_latura_imediat(spread_pb)
    if not _bun(volatilitate) or not (math.isfinite(spread_pb) and spread_pb >= 0) or (spread_pb > SPREAD_DOVEDIT_PB and spread_pb / volatilitate > RAPORT_DOVEDIT):
        return im
    tau = timp_asteptare_min(spread_pb, volatilitate)
    p = 1.0 - math.exp(-limita_min / tau)                           # partea umplută pasiv
    umplut = max(2.85 + 0.40 * spread_pb + 0.0065 * volatilitate, im - (COMISION_IMEDIAT_PB - COMISION_PASIV_PB))
    return im - p * (im - umplut) + urgenta * tau * p / 60.0


def alege(spread_pb: float, volatilitate: float, urgenta: float = 0.0, limita_min: float = 15.0) -> tuple:
    """('asteapta' sau 'imediat', costul ales, costul pasiv, costul imediat), în pb pe latură."""
    c, im = cost_latura_pasiv(spread_pb, volatilitate, urgenta, limita_min), cost_latura_imediat(spread_pb)
    return ("asteapta", c, c, im) if c < im else ("imediat", im, c, im)
