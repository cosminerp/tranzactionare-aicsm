"""Decontarea finanțării Binance. Când, la o decontare, cei care sunt SHORT pe Binance plătesc mult, cine ține LONG încasează și vinde; în primul minut de după, prețul cade cam cu cât s-a plătit, ca o
acțiune după dividend. Contractul Kraken cade și el, dar pe Kraken plata aceea nu există. De aceea: SHORT pe Kraken ÎNAINTE de decontare.

Cum: ordinul de vânzare așteaptă la cel mai bun preț, din minut în minut, în ultimele minute dinaintea decontării; ce nu s-a umplut cu zece secunde înainte se retrage (chiar la decontare formatorii de piață își
scot ofertele pentru un minut-două, deci după ea nu mai ai cui vinde). Răscumpărarea așteaptă și ea, mai jos cu α × rata + spreadul; ce rămâne la capăt se închide imediat.

Regula întreagă stă în `decontare.json`, scris din studiu (s_oracol_momente, protocol_decontare_4.json) și neatins după aceea. Joacă numai proba: după `cel_mult` tranzacții umplute tace și așteaptă
hotărârea (în contul mare rămâne doar dacă TESTUL și proba la un loc au cel puțin +30 pb net, cu t de cel puțin 2). Cât are „joaca”: false sau proba e gata, strânge rata estimată, la minut, și scrie ce ar
fi făcut.

Rețeaua o citește un fir separat: `premiumIndex` de la Binance (public, fără chei), o dată pe minut, iar în ultimele minute dinaintea unei decontări mari din 10 în 10 și din 5 în 5 secunde. Cu zece minute
înainte rata se știe cu o eroare de 4–6 pb; după decontare Binance arată deja intervalul următor, de aceea se păstrează ultima citire de dinainte."""
from __future__ import annotations

import json
import threading
import time
from collections import deque
from pathlib import Path

from ...plasa import fluxuri as fx
from . import Cititor as Baza

REGULA = Path(__file__).with_name("decontare.json")
COMISION_PB = 4.0                                            # dus-întors, ordine care așteaptă
SPREAD_MAX_PB = 100.0
CITIRE_VECHE_MS = 60_000                                     # o rată mai veche de atât nu mai e de crezut
RAGAZ_MS = 3000                                              # cât are ordinul retras să fie confirmat înainte de cel următor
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
        self.estimata = True                                 # Binance arată rata decontării care vine (se verifică la fiecare citire)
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
        v = [s for s, x in r.items() if s in self.rate and self.rate[s][2] == x[2] and abs(x[1]) >= 0.0005]      # cele mici stau pe loc la rata de bază, oricum
        if len(v) >= 10 and acum - self.ultima >= 30_000:    # două citiri în același interval: o rată estimată se mișcă la multe monede, una deja decontată la niciuna
            self.estimata = sum(self.rate[s][1] != r[s][1] for s in v) >= 0.2 * len(v)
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
        return 5.0 if d <= 60 else 10.0 if d <= 420 else 60.0 if self.citiri else 20.0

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


class Cititor(Baza):
    id, nume = "decontare", "Decontarea finanțării"

    def __init__(self, piete, dosar, config):
        super().__init__(piete, dosar, config)
        self.regula = config.get("decontare") or json.loads(REGULA.read_text(encoding="utf-8"))
        self.fir, self._get = None, config.get("get")
        self._pf, self._t_harta = {}, 0                      # simbolul Binance -> contractul Kraken, din toate cele de la bursă, refăcut cel mult o dată pe minut
        self.decont: dict = {}                               # (simbol, ora decontării) -> {pf, stare: „asteapta” | „intrat” | „gata”, urm: când se pune ordinul următor, viu: e unul pus, n: câte s-au pus}
        self.jurnal: deque = deque(maxlen=60)                # ce s-a hotărât la fiecare decontare mare și de ce
        self.rez: deque = deque(maxlen=400)
        self.jucate = 0                                      # câte tranzacții s-au umplut și s-au încheiat

    def _joaca(self) -> bool:
        """Mai e loc în probă? Ce e pe drum ocupă loc, ca să nu treacă niciodată de `cel_mult`."""
        return bool(self.regula["joaca"]) and self.jucate + sum(d["viu"] for d in self.decont.values()) < self.regula["cel_mult"]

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
        for k, (tc, rata) in list(self.fir.inainte.items()):
            sim, T = k
            if t < T - 1000 * R["asteapta_s"]:
                continue
            d = self.decont.get(k)
            if d is None:
                pf = next((q for q in self.piete if perechea(q, (sim,))), None)
                if pf is None or t >= T:
                    continue
                d = self.decont[k] = {"pf": pf, "stare": "asteapta", "urm": t, "viu": False, "n": 0}
            if d["stare"] != "asteapta":
                continue
            if t >= T - 1000 * R["retrage_s"] + RAGAZ_MS:
                if d["viu"]:
                    d["stare"] = "intrat"                    # nimeni n-a spus „neumplut”: s-a umplut
                else:
                    d["stare"] = "gata"
                    if d["n"]:
                        self._scrie(t, d["pf"], rata, False, "nimeni n-a cumpărat la prețul nostru")
                continue
            if t < d["urm"]:
                continue
            if d["viu"]:
                d["stare"] = "intrat"
                continue
            d["urm"] = t + 1000 * R["reface_s"]
            valabil = min(1000 * R["reface_s"] - RAGAZ_MS, T - 1000 * R["retrage_s"] - t)
            if valabil < 5000:
                continue
            op, de_ce = self._judeca(d["pf"], T, rata, tc, t, valabil)
            joaca = op is not None and self._joaca()
            if op is not None and R["joaca"] and not joaca:
                de_ce = f"proba e plină ({min(self.jucate, R['cel_mult'])} din {R['cel_mult']}), se așteaptă hotărârea; ar fi fost {de_ce}"
            if op is None or not d["n"]:
                self._scrie(t, d["pf"], rata, joaca, de_ce, op)
            if op is not None:
                d["n"] += 1
                if joaca:
                    d["viu"] = True
                    o.append(op)
        for k in [k for k in self.decont if t - k[1] > 86400_000]:
            del self.decont[k]
        return o

    def _scrie(self, t, pf, rata, intra, de_ce, op=None):
        v = {"t": t // 1000, "piata": pf, "rata_pct": round(100 * rata, 3), "intra": intra, "de_ce": de_ce, **({"usd_max": round(op.usd_max), "mu_pb": round(op.mu_pb, 1)} if op else {})}
        if not (self.jurnal and self.jurnal[-1]["piata"] == pf and self.jurnal[-1]["de_ce"] == de_ce and t // 1000 - self.jurnal[-1]["t"] < 600):
            self.jurnal.append(v)

    # ---------- hotărârea ----------
    def _judeca(self, pf, T, rata, tc, t, valabil) -> tuple:
        """(semnalul sau None, explicația). Totul din ce se știe acum: rata estimată, registrul, finanțarea Kraken."""
        R, p = self.regula, self.piete[pf]
        nu = lambda x: (None, x)  # noqa: E731
        if not self.fir.estimata:
            return nu("Binance nu arată rata estimată, ci pe cea veche")
        if t - tc > CITIRE_VECHE_MS:
            return nu(f"rata citită acum {(t - tc) / 1000:.0f} s, prea veche")
        if not p.date_bune or not p.mijloc:
            return nu("fără registru bun")
        s, vol = p.spread_pb, p.vol24 or p.adv
        if s > SPREAD_MAX_PB:
            return nu(f"spread {s:.0f} pb")
        if vol < R["volum_min_usd"]:
            return nu("volum prea mic")
        tinta = R["alfa"] * 1e4 * -rata + s
        fin = max(-1e4 * p.finantare_ora, 0.0) * R["tinut_min"] / 60       # Kraken cere și el SHORT-ului finanțare, cât îl ținem
        castig = tinta - COMISION_PB - fin
        m, ora = pf[3:-3], time.strftime("%H:%M", time.gmtime(T // 1000))
        de_ce = (f"{m}: la {ora} UTC cei care sunt SHORT pe Binance plătesc {-100 * rata:.2f}%, iar imediat după prețul cade cam cu atât; pe Kraken plata aceea nu există, deci vindem înainte și "
                 f"răscumpărăm după, cu {tinta:.0f} pb mai jos").replace(".", ",")
        op = self.semnal("inainte", pf, -1, t, R["siguranta_pct"], castig, R["pierdere_ori_tinta"] * tinta + fin, R["iesire_min"] * 60 + (T - t) / 1000, de_ce, intrare="asteptare", valabil_ms=int(valabil), tinta_pb=tinta,
                         stop_pb=R["stop_pb"], stop_pe="departe", usd_max=min(R["parte_volum"] * vol, R["usd_plafon"]), n_dovezi=R["n_dovezi"], t_sursa=R["t_sursa"], finantare_socotita=True)
        return (op, f"SHORT în așteptare, ținta {tinta:.0f} pb") if op.mu_pb > 0 else nu(f"după costuri rămân {op.mu_pb:.0f} pb")

    # ---------- urmărirea ----------
    def rezultat(self, op, rez):
        d = next((d for d in self.decont.values() if d["pf"] == op.piata and d["viu"]), None)
        if d is not None:
            d["viu"] = False
            if rez["motiv"] != "neumplut":
                d["stare"] = "gata"
        if rez["motiv"] in ("neumplut", "viata") or not rez["usd"]:
            return
        self.jucate += 1
        self.rez.append({"t": op.t_ms // 1000, "piata": op.piata, "net_pb": round(rez["net_pb"], 1), "usd": round(rez["usd"]), "motiv": rez["motiv"], "alunecare_pb": round(rez.get("alunecare_pb") or 0.0, 1)})

    def stare(self):
        return {"jucate": self.jucate, "decont": [[*k, d["pf"]] for k, d in self.decont.items() if d["stare"] != "asteapta" or d["viu"]][-100:], "jurnal": list(self.jurnal), "rez": list(self.rez), "erori": self.fir.erori if self.fir else 0, "ultima_eroare": self.fir.ult_eroare if self.fir else None}

    def reia(self, d):
        self.decont.update({(s, T): {"pf": pf, "stare": "intrat", "urm": 0, "viu": False, "n": 1} for s, T, pf in d.get("decont") or ()})
        self.jucate = int(d.get("jucate") or 0)
        self.jurnal.extend(d.get("jurnal") or ())
        self.rez.extend(d.get("rez") or ())
