"""Decontarea finanțării Binance: când, la o decontare, cei care sunt SHORT pe Binance plătesc mult, cine ține LONG încasează și vinde imediat după; prețul cade ca o acțiune după dividend. Contractul
Kraken cade și el, dar pe Kraken decontarea aceea nu se plătește. Semnalul: SHORT pe Kraken la decontare, ținut câteva minute.

Regula întreagă (secunda intrării, cât ține, pragurile, cât a adus în trecut) stă în `decontare.json`, scris din studiu (`s_oracol_momente`, protocol_decontare.json) și neatins după aceea. Cât are
„joaca”: false, cititorul numai strânge rata estimată, la minut, și scrie ce ar fi făcut.

Rețeaua o citește un fir separat: `premiumIndex` de la Binance (public, fără chei), o dată pe minut, iar în ultimele două minute dinaintea unei decontări mari din 5 în 5 secunde. Rata se știe deci
înainte de decontare; după ea, Binance arată deja intervalul următor, de aceea se păstrează ultima citire de dinainte."""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path

from ...plasa import fluxuri as fx
from . import Cititor as Baza

REGULA = Path(__file__).with_name("decontare.json")
COMISION_PB, ALUNECARE_PB = 10.0, 2.0                        # dus-întors, ordine imediate
SPREAD_MAX_PB = 100.0
CITIRE_VECHE_MS = 90_000                                     # o rată citită cu mai mult de atât înaintea decontării nu mai e de crezut
TARZIU_MS = 2500                                             # dacă secunda intrării a trecut de atât, nu se mai intră
ZILE_PASTRATE = 45


def perechea(pf: str, simboluri) -> str | None:
    """Contractul Binance al aceleiași monede: PF_PEPEUSD → 1000PEPEUSDT."""
    m = pf[3:-3]
    m = {"XBT": "BTC", "XDG": "DOGE"}.get(m, m)
    return next((c for c in (p + m + "USDT" for p in ("", "1000", "10000", "1000000", "1M")) if c in simboluri), None)


class Rate(threading.Thread):
    """Firul care citește ratele. `rate`: {simbol: (ora citirii, rata, ora decontării următoare)}; `inainte`: {(simbol, ora decontării): (ora ultimei citiri dinainte, rata)}, numai cele mari."""

    def __init__(self, dosar, prag: float, get=None):
        super().__init__(name="decontare-rate", daemon=True)
        self.dosar, self.prag, self.get = Path(dosar), prag, get or fx.citeste
        self.rate, self.inainte = {}, {}
        self.citiri = self.erori = 0
        self.ultima, self.ult_eroare, self._minut, self._oprire = 0, None, None, threading.Event()

    def citeste(self):
        L = self.get(fx.BINANCE_REST + "premiumIndex")
        r, g = {}, dict(self.inainte)
        for x in L:
            try:
                T, t, f = int(x["nextFundingTime"]), int(x["time"]), float(x["lastFundingRate"])
            except (KeyError, TypeError, ValueError):
                continue
            if T <= 0 or not abs(f) < 0.2:                   # fals și la NaN
                continue
            r[x["symbol"]] = (t, f, T)
            if t < T and f <= -self.prag:
                g[(x["symbol"], T)] = (t, f)
            elif t < T:
                g.pop((x["symbol"], T), None)                # a fost mare, dar până la decontare s-a potolit
        if not r:
            raise ValueError("răspuns gol")
        acum = max(t for t, _, _ in r.values())
        self.inainte = {k: v for k, v in g.items() if k[1] > acum - 600_000}
        self.rate, self.ultima = r, acum
        self.citiri += 1
        self._serie(acum)

    def _serie(self, t):
        """Un rând pe minut cu ratele de cel puțin 0,1%: din ele se verifică mai târziu cu cât timp înainte se știa rata."""
        if t // 60000 == self._minut:
            return
        self._minut = t // 60000
        d = {s: [round(f, 6), T // 1000] for s, (_, f, T) in self.rate.items() if abs(f) >= 0.001}
        f = self.dosar / f"finantare_estimata_{time.strftime('%Y-%m-%d', time.gmtime(t // 1000))}.jsonl"
        nou = not f.exists()
        with open(f, "a", encoding="utf-8") as h:
            h.write(json.dumps({"t": t // 1000, "r": d}, separators=(",", ":")) + "\n")
        if nou:
            for v in sorted(self.dosar.glob("finantare_estimata_*.jsonl"))[:-ZILE_PASTRATE]:
                v.unlink(missing_ok=True)

    def pauza(self) -> float:
        """Câte secunde până la citirea următoare."""
        t = time.time() * 1000
        d = min((T - t for (_, T), _v in self.inainte.items() if T > t), default=1e12) / 1000
        return 5.0 if d <= 60 else 10.0 if d <= 150 else 60.0 if self.citiri else 20.0

    def run(self):
        while not self._oprire.is_set():
            try:
                self.citeste()
                p = self.pauza()
            except Exception as e:  # noqa: BLE001 — o citire ratată nu oprește firul
                self.erori += 1
                self.ult_eroare = f"{type(e).__name__}: {e}"[:160]
                p = 15.0
            self._oprire.wait(p)

    def opreste(self):
        self._oprire.set()


def incape(p, abatere_pb: float) -> float:
    """Câți USD se pot vinde acum fără a coborî cu mai mult de `abatere_pb` sub cel mai bun preț și cumpăra înapoi fără a urca mai mult de atât: partea mai mică."""
    if not p.bid or not p.ask:
        return 0.0
    v = sum(P * q for P, q in p.niveluri(-1, 80) if P >= p.bid * (1 - abatere_pb * 1e-4))
    c = sum(P * q for P, q in p.niveluri(1, 80) if P <= p.ask * (1 + abatere_pb * 1e-4))
    return min(v, c)


class Cititor(Baza):
    id, nume = "decontare", "Decontarea finanțării"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.regula = config.get("decontare") or json.loads(REGULA.read_text(encoding="utf-8"))
        self.fir, self._get = None, config.get("get")
        self._pf, self._t_harta = {}, 0                      # simbolul Binance -> contractul Kraken, din toate cele de la bursă, refăcut cel mult o dată pe minut
        self.facute: deque = deque(maxlen=400)
        self.jurnal: deque = deque(maxlen=60)                # ce s-a hotărât la fiecare decontare mare și de ce
        self.rez: deque = deque(maxlen=400)

    def _porneste(self):
        self.fir = Rate(self.dosar, self.regula["prag_rata"], self._get)
        self.fir.start()

    def opreste(self):
        if self.fir is not None:
            self.fir.opreste()

    def _cere_pietele(self, t):
        """Monedele cu rată mare pe care contul nu le urmărește încă: gazda le adaugă pe viu până trece decontarea. Volumul din listă e vechi de până la o oră; la hotărâre se judecă iar, cu cel de atunci."""
        mari = {sim: T for sim, T in list(self.fir.inainte) if T > t}
        if any(sim not in self._pf for sim in mari) and t - self._t_harta >= 60_000:
            simboluri = set(self.fir.rate)
            self._pf, self._t_harta = {b: q for q in self.la_bursa if (b := perechea(q, simboluri))}, t
        for sim, T in mari.items():
            pf = self._pf.get(sim)
            if pf and pf not in self.piete and self.la_bursa[pf]["volum_usd"] >= self.regula["volum_min_usd"] / 2:
                self.vreau(pf, t, T + int((self.regula["iesire_min"] + 5) * 60_000))

    # ---------- la fiecare secundă ----------
    def la_secunda(self, t):
        if self.fir is None:
            self._porneste()
        self.citite, self.ultima_la = self.fir.citiri, self.fir.ultima // 1000
        self._cere_pietele(t)
        R, o = self.regula, []
        for (sim, T), (tc, rata) in list(self.fir.inainte.items()):
            dt = t - T - 1000 * R["intrare_s"]
            if dt < 0 or (sim, T) in self.facute:
                continue
            self.facute.append((sim, T))
            pf = next((q for q in self.piete if perechea(q, (sim,))), None)
            if pf is None:
                continue
            op, de_ce = (None, f"prea târziu cu {dt / 1000:.0f} s") if dt > TARZIU_MS else self._judeca(pf, sim, T, rata, tc, t)
            self.jurnal.append({"t": t // 1000, "piata": pf, "rata_pct": round(100 * rata, 3), "intra": op is not None and bool(R["joaca"]), "de_ce": de_ce, **({"usd_max": round(op.usd_max), "mu_pb": round(op.mu_pb, 1)} if op else {})})
            if op is not None and R["joaca"]:
                o.append(op)
        return o

    # ---------- hotărârea ----------
    def _judeca(self, pf, sim, T, rata, tc, t) -> tuple:
        """(semnalul sau None, explicația). Totul din ce se știe acum: rata de dinainte, registrul, finanțarea Kraken."""
        R, p = self.regula, self.piete[pf]
        nu = lambda x: (None, x)  # noqa: E731
        if min(T, t) - tc > CITIRE_VECHE_MS:
            return nu(f"rata citită cu {(min(T, t) - tc) / 1000:.0f} s înainte, prea veche")
        if not p.date_bune or not p.mijloc:
            return nu("fără registru bun")
        s = p.spread_pb
        if s > SPREAD_MAX_PB:
            return nu(f"spread {s:.0f} pb")
        if (p.vol24 or p.adv) < R["volum_min_usd"]:
            return nu("volum prea mic")
        ore = (R["iesire_min"] * 60 - R["intrare_s"]) / 3600
        fin = max(-1e4 * p.finantare_ora, 0.0) * ore         # Kraken cere și el SHORT-ului finanțare, pe timpul ținerii
        cost = COMISION_PB + ALUNECARE_PB + s + fin
        brut = R["cadere_pe_rata"] * 1e4 * -rata
        if brut < R["raport_cost"] * cost:
            return nu(f"căderea așteptată {brut:.0f} pb nu acoperă de {R['raport_cost']:g} ori costul de {cost:.0f} pb".replace(".", ","))
        net = brut - cost
        loc = min(max(R["parte_din_castig"] * net, 3.0), 20.0)      # cât din câștig lăsăm registrului: de aici iese suma
        usd = min(R["parte_registru"] * incape(p, loc), R["parte_volum"] * (p.vol24 or p.adv), R["usd_plafon"])
        if usd < 100:
            return nu(f"registru prea subțire ({usd:.0f} USD)")
        tr = next(x for x in reversed(R["trepte"]) if brut >= x["de_la_raport"] * cost)
        m = pf[3:-3]
        de_ce = (f"{m}: la decontarea de la {time.strftime('%H:%M', time.gmtime(T // 1000))} UTC, cine e SHORT pe Binance plătește {-100 * rata:.2f}%; imediat după, prețul cade de obicei cu vreo "
                 f"{brut:.0f} pb în {R['iesire_min']:g} minute, iar pe Kraken decontarea aceea nu se plătește").replace(".", ",")
        # costurile fixe sunt deja în ce a ieșit în studiu; aici se scade ce e mai scump decât atunci sau se adaugă ce e mai ieftin
        d = net - tr["net_asteptat_pb"]
        op = self.semnal("short", pf, -1, t, tr["siguranta_pct"], tr["castig_pb"], tr["pierdere_pb"], R["iesire_min"] * 60 - (t - T) / 1000, de_ce, stop_pb=R["stop_pb"], tinta_pb=None, valabil_ms=3000,
                         pret_max=p.bid * (1 - loc * 1e-4), usd_max=usd, n_dovezi=R["n_dovezi"], t_sursa=R["t_sursa"], finantare_socotita=True)
        op.mu_pb += min(d, 0.0)                              # niciodată mai optimist decât studiul
        return (op, f"SHORT, {brut:.0f} pb așteptați, cost {cost:.0f}, încap {usd:.0f} USD") if op.mu_pb > 0 else nu(f"după costuri rămân {op.mu_pb:.0f} pb")

    # ---------- urmărirea ----------
    def rezultat(self, op, rez):
        self.rez.append({"t": op.t_ms // 1000, "piata": op.piata, "net_pb": round(rez["net_pb"], 1), "usd": round(rez["usd"]), "motiv": rez["motiv"], "alunecare_pb": round(rez.get("alunecare_pb") or 0.0, 1)})

    def stare(self):
        return {"facute": [list(x) for x in self.facute][-100:], "jurnal": list(self.jurnal), "rez": list(self.rez), "erori": self.fir.erori if self.fir else 0, "ultima_eroare": self.fir.ult_eroare if self.fir else None}

    def reia(self, d):
        self.facute.extend(tuple(x) for x in d.get("facute") or ())
        self.jurnal.extend(d.get("jurnal") or ())
        self.rez.extend(d.get("rez") or ())
