"""Știri: colectare, clasificare, memoria evenimentelor (cum a reacționat prețul în trecut) și semnale numerice."""
import calendar
import hashlib
import json
import math
import re
import time

import numpy as np
import pandas as pd
import requests

from .stiri_surse import SURSE, Cititor, surse_yahoo
from . import stiri_sanatate as SAN
from .stiri_gdelt import Rotatie
from .stiri_bing import Rotatie as RotatieBing
from .stiri_burse import SURSE_BURSE, baze_anunt, NU_DIN_ANUNT

RSS_FEEDS = [(nume, url) for nume, url, _, _ in SURSE]  # lista completă (cu intervale și filtre): stiri_surse.SURSE

NUME = {  # cuvinte -> bază Kraken
    "bitcoin": "BTC", "btc": "BTC", "ether": "ETH", "ethereum": "ETH", "solana": "SOL", "xrp": "XRP",
    "ripple": "XRP", "dogecoin": "DOGE", "cardano": "ADA", "chainlink": "LINK", "avalanche": "AVAX",
    "polkadot": "DOT", "litecoin": "LTC", "tron": "TRX", "toncoin": "TON", "sui": "SUI", "pepe": "PEPE",
    "nvidia": "NVDAX", "apple": "AAPLX", "tesla": "TSLAX", "alphabet": "GOOGLX", "google": "GOOGLX",
    "s&p 500": "SPYX", "s&p": "SPYX", "nasdaq": "QQQX", "gold": "GLDX", "microstrategy": "MSTRX",
    "strategy inc": "MSTRX", "robinhood": "HOODX", "circle": "CRCLX", "microsoft": "MSFTX",
    "amazon": "AMZNX", "meta platforms": "METAX", "coinbase": "COINX", "spx6900": "SPX",
}
MACRO = ["federal reserve", "fed ", "powell", "interest rate", "rate cut", "rate hike", "inflation", "cpi",
         "payrolls", "jobs report", "unemployment", "ecb", "tariff", "tariffs", "recession", "treasury yields", "gdp"]
CATEGORII = [
    ("hack", ["hack", "exploit", "stolen", "breach", "drained", "attack"]),
    ("reglementare", ["sec ", "regulator", "regulation", "ban ", "lawsuit", "court", "mica", "esma", "cftc", "sanction", "probe"]),
    ("etf_institutional", ["etf", "inflow", "outflow", "blackrock", "fidelity", "treasury company", "institutional"]),
    ("macro", MACRO),
    ("rezultate", ["earnings", "revenue", "guidance", "quarter", "eps", "profit warning"]),
    ("listare", ["listing", "lists ", "delist", "listed"]),
    ("parteneriat", ["partnership", "partners with", "integrat", "acquire", "acquisition", "merger"]),
    ("lansare", ["upgrade", "launch", "mainnet", "fork", "unveil"]),
]
IMPORTANTA = {"hack": 0.9, "reglementare": 0.8, "etf_institutional": 0.8, "macro": 0.9, "rezultate": 0.9,
              "listare": 0.6, "parteneriat": 0.5, "lansare": 0.5, "altele": 0.3}
POZ = ["surge", "soar", "rally", "gain", "jump", "beat", "beaten", "record", "approve", "approval", "bullish", "upgrade",
       "inflow", "adopt", "rise", "risen", "rose", "higher", "strong", "stronger", "growth", "buyback", "all-time high",
       "boost", "rebound", "recover", "recovery", "outperform", "rate easing", "eases rates", "ease rates"]
NEG = ["plunge", "plummet", "tumble", "crash", "fall", "fell", "fallen", "drop", "slump", "sink", "sank", "slash",
       "hack", "hacker", "exploit", "lawsuit", "sue", "ban", "reject", "bearish", "downgrade", "outflow", "loss",
       "miss", "fraud", "probe", "investigation", "liquidate", "liquidation", "margin call", "sell-off", "selloff",
       "weak", "weaker", "weakness", "lower", "decline", "delist", "halt", "bankrupt", "bankruptcy", "default",
       "warning", "cut", "delay", "rate hike"]


def _id(title: str, ts_ms: int = 0) -> str:
    """Aceeași știre republicată de mai multe surse în aceeași zi = un singur eveniment.
    Un titlu repetat în altă zi (ex. „Bitcoin price today”) e un eveniment nou."""
    norm = re.sub(r"[^a-z0-9 ]", "", title.lower())
    norm = re.sub(r"\s+", " ", norm).strip()
    day = time.strftime("%Y-%m-%d", time.gmtime((ts_ms or 0) / 1000))
    return hashlib.sha1(f"{day}|{norm}".encode()).hexdigest()[:16]


HIST_DELAY_MS = 15 * 60_000  # știrile din arhivă sunt considerate disponibile abia la 15 min după publicare
# (8.12, rularea 06) Vocea știri: o poveste repetată de mai multe surse contribuie o singură dată pe fiecare piață
# (primul articol). Regula și cifrele: stiri_poveste.py.
DEDUP_POVESTI = True
FEREASTRA_POVESTE_MS = 24 * 3_600_000
# (8.12, rularea 07) Tonul nou al titlului (stiri_ton.ton): pe 150 de titluri etichetate orb, macro-F1 0,546 -> 0,706.
# Pe cele 3.872 de momente cu știri (58 de zile), IC-ul scorului pe 6 h a scăzut însă 0,056 -> 0,028 (interval 90% pe
# zile -0,084…+0,021, nesemnificativ). De aceea vocea știri rămâne pe tonul vechi (TON_DIN_TITLU = False), iar scorul cu
# tonul nou se calculează în umbră, în coloana `news_score_ton` (nu intră în niciun model), ca să fie comparat live
# pe aceleași momente. Cu True, tonul nou ar înlocui tonul vechi la intrare și la citire (aceeași scară peste tot).
TON_DIN_TITLU = False


def _forme(w: str) -> set:
    """Formele unui cuvânt englezesc (falls, fell, dropped, banning...), ca potrivirea să fie pe CUVINTE ÎNTREGI.
    Înainte se căuta doar începutul cuvântului: „ban” prindea „bank”, „miss” prindea „mission”, „eps” prindea „steps”."""
    w = w.strip()
    if " " in w or "-" in w:
        return {w, w + "s"}
    f = {w, w + "s", w + "es", w + "ed", w + "d", w + "ing"}
    if w.endswith("e"):
        f |= {w[:-1] + "ing", w[:-1] + "ed"}
    if w.endswith("y") and len(w) > 2 and w[-2] not in "aeiou":
        f |= {w[:-1] + "ies", w[:-1] + "ied"}
    if len(w) <= 4 and w[-1] in "bdgmnprt" and w[-2] in "aeiou" and (len(w) < 3 or w[-3] not in "aeiou"):
        f |= {w + w[-1] + "ed", w + w[-1] + "ing"}  # ban -> banned, drop -> dropping, cut -> cutting
    return f


def _cuvinte_re(words) -> re.Pattern:
    alts = sorted({f for w in words for f in _forme(w)}, key=len, reverse=True)
    return re.compile(r"(?<![a-z0-9])(" + "|".join(re.escape(a) for a in alts) + r")(?![a-z0-9])", re.I)


_CAT_RE = [(cat, _cuvinte_re(words)) for cat, words in CATEGORII]


def categorize(text: str) -> str:
    for cat, rx in _CAT_RE:
        if rx.search(text):
            return cat
    return "altele"


_POZ_RE = _cuvinte_re(POZ)
_NEG_RE = _cuvinte_re(NEG)
_RELAXARE = [("rate cuts", "rate easing"), ("rate cut", "rate easing"), ("cuts rates", "eases rates"),
             ("cut rates", "ease rates"), ("cuts interest rates", "eases interest rates")]


def lexicon_sentiment(text: str) -> float:
    """Tonul folosit azi de vocea știri (cuvinte izolate). Tonul nou, mai corect pe titluri (stiri_ton.ton), merge în
    umbră: coloana `news_score_ton` din features() (8.12, rularea 07)."""
    t = text.lower()
    for a, b in _RELAXARE:  # o scădere de dobândă e de obicei veste bună pentru piețe
        t = t.replace(a, b)
    p = len(_POZ_RE.findall(t))
    n = len(_NEG_RE.findall(t))
    return 0.0 if p == n == 0 else (p - n) / (p + n)


STOP_TICKERS = {"ONE", "GAS", "SUN", "BAT", "FUN", "NOT", "ANY", "CAT", "DOG", "MAGIC", "GOAT", "JOE", "MEW", "ACT",
                "WIN", "HOT", "KEY", "BIG", "RED", "TOP", "NEW", "NOW", "ALL", "SAFE", "REAL", "TRUE", "LOOM", "MOVE",
                "HIGH", "LOW", "BOND", "GOLD", "PEOPLE", "SAND", "MASK", "POWER", "AI", "USD", "EUR", "CEO", "SEC", "ETF",
                "SPX"}  # „SPX” în titluri = indicele S&P 500; pe Kraken SPX e moneda SPX6900 (se găsește după nume)
_NAMES_RE = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in NUME), key=len, reverse=True)) + r")\b", re.I)
_MACRO_RE = re.compile(r"\b(" + "|".join(sorted((re.escape(m.strip()) for m in MACRO), key=len, reverse=True)) + r")\b", re.I)


def build_ticker_regex(base_to_symbol: dict):
    """Simbolurile bursiere se caută cu MAJUSCULE exacte (BTC, NVDA), ca „one” sau „gas” să nu fie confundate."""
    from .stiri_alias import e_xstock
    keys = {}
    for base in base_to_symbol:
        core = base[:-1] if e_xstock(base) else base  # AAPLX -> AAPL; AVAX/DYDX/IOTX rămân întregi (crypto)
        if len(core) >= 3 and core not in STOP_TICKERS:
            keys[core] = base
    if not keys:
        return None, {}
    rx = re.compile(r"(?<![A-Za-z0-9])\$?(" + "|".join(sorted(map(re.escape, keys), key=len, reverse=True)) + r")(?![A-Za-z0-9])")
    return rx, keys


def tag_symbols(text: str, base_to_symbol: dict, ticker_rx=None, ticker_keys=None, context: str = None) -> list:
    """Piețele despre care e știrea: alias-uri pentru fiecare piață (stiri_alias), tickere în MAJUSCULE exacte,
    „$TICKER”; omonimele („Gold Fields”, „delisting from Nasdaq”, „S&P/ASX”, „CHF 500 million”) se exclud.

    `text` = titlul: piețele (și MACRO) se iau numai de aici. `context` (titlu + rezumat), dacă e dat, servește doar
    la confirmarea contextului (crypto pentru tickerele ambigue, bitcoin pentru firma Strategy), nu adaugă piețe.
    De ce (8.12, rularea 05): pe 202 titluri cu rezumat, 50 de legături veneau numai din rezumat și doar 12 erau corecte
    (24%; prețurile BTC/ETH/XRP din recapitulări, perechea „BTC/USDT”, „răscumpărare în Bitcoin sau Monero”); în 30 de
    legături aleatoare din 24 h, 8 veneau numai din rezumat, toate greșite, iar 22/22 din titlu erau corecte. Pragul B14
    (precizie pe entitate ≥ 90%) nu se atinge nici dacă rezumatul leagă doar titlurile fără nicio piață (9/13)."""
    from .stiri_alias import TICKER_CU_CONTEXT, are_context_crypto, baze_din_text, cashtaguri, e_xstock, zone_excluse
    ctx_text = text if context is None else context
    found = set()
    zone = zone_excluse(text)
    for base in baze_din_text(text, base_to_symbol.keys(), zone, context=ctx_text):
        if base in base_to_symbol:
            found.add(base_to_symbol[base])
    if ticker_rx is None:
        ticker_rx, ticker_keys = build_ticker_regex(base_to_symbol)
    ctx = None
    if ticker_rx is not None:
        for m in ticker_rx.finditer(text):
            if _in_zone(m.span(1), zone):
                continue  # ex. „(NYSE American: TRX)” = acțiunea TRX Gold, nu moneda TRON
            k = m.group(1)
            if k in TICKER_CU_CONTEXT and text[m.start()] != "$":
                if ctx is None:
                    ctx = are_context_crypto(ctx_text)
                if not ctx:
                    continue  # CAKE, PUMP, STX, OPEN... sunt și acțiuni sau cuvinte obișnuite
            found.add(base_to_symbol[ticker_keys[k]])
    keys = {}
    for base in base_to_symbol:
        core = base[:-1] if e_xstock(base) else base
        keys.setdefault(core, base); keys.setdefault(base, base)
    for base in cashtaguri(text, keys, zone):
        found.add(base_to_symbol[base])
    if _MACRO_RE.search(text):
        found.add("MACRO")
    return sorted(found)


def _in_zone(span, zone) -> bool:
    return any(x <= span[0] and span[1] <= y for x, y in zone)


class NewsBrain:
    def __init__(self, store, settings_fn):
        self.store = store
        self.settings = settings_fn
        self.base_to_symbol = {}
        self._last_av = 0.0
        self._tick_rx, self._tick_keys = None, {}
        self._ton_cache = {}
        self.cititor = Cititor()
        self.gdelt = Rotatie()  # (rularea 15) căutarea GDELT după numele monedelor fără acoperire în fluxuri
        self.bing = RotatieBing()  # (rularea 17) aceeași căutare în Bing News (GDELT răspunde 429 din 10.12)
        # (rularea 33, mandatul 10 §2.1) sănătatea fiecărei surse (stiri_sanatate) și deduplicarea înaintea inferenței
        self.sanatate = SAN.Registru()
        self._ciclu = {}
        self._lot_vazute = (0, {})
        self.dedup = {"titluri": 0, "deja_vazute": 0, "deja_in_news": 0, "inferente": 0, "de_la": int(time.time() * 1000)}
        try:
            self._repara_ora_rss()
        except Exception:
            pass
        try:
            self._tabele_surse()
        except Exception:
            pass
        try:  # (rularea 23) citirile instanței de dinainte: prima citire după o repornire e continuare, nu arhivă
            self.cititor.inainte = self._citiri_inainte()
        except Exception:
            pass
        try:  # (rularea 25) căutările Bing/GDELT continuă după repornire cu grupurile căutate cel mai demult
            inc = self._incercari_inainte()
            self.bing.inainte = {k: v for k, v in inc.items() if k.startswith("Bing (")}
            self.gdelt.inainte = {k: v for k, v in inc.items() if k.startswith("GDELT (")}
        except Exception:
            pass
        try:
            self._repara_ora_bing()
        except Exception:
            pass
        try:  # (rularea 33) starea surselor peste reporniri: erorile consecutive și pauza continuă în Cititor
            SAN.creeaza(self.store)
            self.sanatate.incarca(self.store)
            self.sanatate.initializeaza(self.store)
            for k, v in self.sanatate.pentru_cititor().items():
                st = self.cititor.stare.setdefault(k, {"cereri": 0, "reusite": 0})
                st["erori_consecutive"] = v["erori_consecutive"]
                if v["pauza_pana"] > int(time.time() * 1000):
                    st["pauza_pana"] = v["pauza_pana"]
        except Exception:
            pass

    def _citiri_inainte(self) -> dict:
        """(rularea 23) cheie -> ultima citire reușită (ms) din `surse_stiri`, cum a lăsat-o instanța de dinainte."""
        return {str(k): int(t) for k, t in self.store.query(
            "SELECT cheie, ultima_reusita FROM surse_stiri WHERE ultima_reusita IS NOT NULL") if t}

    def _incercari_inainte(self) -> dict:
        """(rularea 25) cheie -> ultima încercare (secunde) din `surse_stiri`, cum au lăsat-o instanțele de dinainte;
        rotațiile Bing și GDELT pornesc de la grupurile căutate cel mai demult, nu de la primul grup."""
        return {str(k): int(t) / 1000.0 for k, t in self.store.query(
            "SELECT cheie, ultima_incercare FROM surse_stiri WHERE ultima_incercare IS NOT NULL") if t}

    def _vazut_inainte(self, nid: str, sursa: str) -> bool:
        """(rularea 23) Titlul a mai fost dat de aceeași sursă înainte (e în `stiri_vazute`)."""
        try:
            return bool(self.store.query("SELECT 1 FROM stiri_vazute WHERE id=? AND sursa=? LIMIT 1", (nid, sursa)))
        except Exception:
            return False

    def _repara_ora_bing(self):
        """(rularea 19) O singură dată: știrile Bing salvate înainte de 10.12 (rularea 19) au ora Pacificului citită ca
        UTC (cu 7–8 h prea devreme), iar cele din prima citire a unui grup aveau și disponibilitatea (ora + 15 min)
        înainte de publicare. Le mutăm la ora reală; disponibilitatea nu ajunge niciodată înainte de ora corectată
        + 15 min. Reacțiile lor (r168 încă necalculat) se recalculează singure din noua oră."""
        from .stiri_bing import decalaj_pacific_h
        st = self.store
        st.execute("CREATE TABLE IF NOT EXISTS migrari (nume TEXT PRIMARY KEY, ts INTEGER)")
        if st.query("SELECT 1 FROM migrari WHERE nume='bing_pacific'"):
            return
        rows = st.query("SELECT id, ts, avail_ts, received_ts, title FROM news WHERE source LIKE 'Bing %'")
        for nid, ts, av, rc, titlu in rows:
            ts_nou = min(int(ts) + decalaj_pacific_h(time.gmtime(int(ts) / 1000)) * 3_600_000, int(rc or ts))
            av_nou = av if av == rc else max(int(av), ts_nou + HIST_DELAY_MS)
            id_nou = _id(titlu or "", ts_nou)
            try:
                st.execute("UPDATE news SET id=?, ts=?, avail_ts=? WHERE id=?", (id_nou, ts_nou, av_nou, nid))
                if id_nou != nid:
                    st.execute("UPDATE OR IGNORE reactions SET news_id=? WHERE news_id=?", (id_nou, nid))
            except Exception:  # id nou deja folosit: păstrăm id-ul vechi, corectăm doar orele
                st.execute("UPDATE news SET ts=?, avail_ts=? WHERE id=?", (ts_nou, av_nou, nid))
        try:
            for vid, sursa, ts, titlu in st.query("SELECT id, sursa, ts, titlu FROM stiri_vazute WHERE sursa LIKE 'Bing %'"):
                ts_nou = min(int(ts) + decalaj_pacific_h(time.gmtime(int(ts) / 1000)) * 3_600_000,
                             int(st.query("SELECT first_seen FROM stiri_vazute WHERE id=? AND sursa=?", (vid, sursa))[0][0]))
                try:
                    st.execute("UPDATE stiri_vazute SET id=?, ts=? WHERE id=? AND sursa=?",
                               (_id(titlu or "", ts_nou), ts_nou, vid, sursa))
                except Exception:
                    st.execute("UPDATE stiri_vazute SET ts=? WHERE id=? AND sursa=?", (ts_nou, vid, sursa))
        except Exception:
            pass
        st.execute("INSERT OR REPLACE INTO migrari VALUES ('bing_pacific', ?)", (int(time.time() * 1000),))

    def _tabele_surse(self):
        """`surse_stiri`: starea fiecărei surse (ce merge pe calculatorul lui Cosmin). `stiri_vazute`: fiecare titlu
        citit din fluxuri, și cele nelegate de nicio piață, cu ora primei observări (first_seen) separată de ora
        publicării — din ele se măsoară procentul de știri legate și se pot reverifica regulile de legare."""
        self.store.execute("CREATE TABLE IF NOT EXISTS surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, "
                           "cereri INTEGER, reusite INTEGER, ultima_incercare INTEGER, ultima_reusita INTEGER, "
                           "http INTEGER, eroare TEXT, itemi INTEGER, cea_mai_noua_pub INTEGER, ms INTEGER)")
        self.store.execute("CREATE TABLE IF NOT EXISTS stiri_vazute (id TEXT, sursa TEXT, ts INTEGER, first_seen INTEGER, "
                           "titlu TEXT, simboluri TEXT, legata INTEGER, PRIMARY KEY (id, sursa))")
        # (8.12, rularea 03) rezumatul din flux: 20% din legăturile din 24 h vin numai din rezumat (Yahoo, Investing);
        # fără el nu se poate verifica dacă sunt corecte.
        cols = {r[1] for r in self.store.query("PRAGMA table_info(stiri_vazute)")}
        if "rezumat" not in cols:
            self.store.execute("ALTER TABLE stiri_vazute ADD COLUMN rezumat TEXT")

    def _repara_ora_rss(self):
        """O singură dată: știrile RSS salvate de versiunile vechi au ora mutată cu fusul orar al calculatorului
        (citită ca oră locală). Le readucem la ora reală de publicare; reacțiile lor se recalculează."""
        st = self.store
        st.execute("CREATE TABLE IF NOT EXISTS migrari (nume TEXT PRIMARY KEY, ts INTEGER)")
        if st.query("SELECT 1 FROM migrari WHERE nume='rss_utc'"):
            return
        from datetime import datetime
        surse = [s for s, _ in RSS_FEEDS]
        rows = st.query(f"SELECT id, ts, avail_ts, received_ts FROM news WHERE source IN ({','.join('?' * len(surse))})", surse)
        upd = []
        for nid, ts, av, rc in rows:
            off = int(datetime.fromtimestamp(ts / 1000).astimezone().utcoffset().total_seconds() * 1000)
            if off:
                upd.append((ts + off, av if av == rc else av + off, nid))  # citite live: ora de disponibilitate era corectă
        if upd:
            st.executemany("UPDATE news SET ts=?, avail_ts=? WHERE id=?", upd)
            st.executemany("DELETE FROM reactions WHERE news_id=?", [(u[2],) for u in upd])
        st.execute("INSERT OR REPLACE INTO migrari VALUES ('rss_utc', ?)", (int(time.time() * 1000),))

    def set_markets(self, markets: list):
        self.base_to_symbol = {m["base"].upper(): m["symbol"] for m in markets}
        # BTC poate apărea ca XBT
        if "XBT" in self.base_to_symbol and "BTC" not in self.base_to_symbol:
            self.base_to_symbol["BTC"] = self.base_to_symbol["XBT"]
        self._tick_rx, self._tick_keys = build_ticker_regex(self.base_to_symbol)

    # ---------- colectare ----------
    def fetch_rss(self) -> list:
        """Toate fluxurile (stiri_surse.SURSE + Yahoo pe simbolurile xStocks), în paralel, cu limită de timp,
        plus un grup GDELT pe rând (stiri_gdelt), niciodată două cereri GDELT deodată, și un grup Bing News pe rând
        (stiri_bing, rularea 17)."""
        surse = SURSE + surse_yahoo(self.base_to_symbol.keys())
        surse = surse + SURSE_BURSE  # (rularea 22) anunțurile oficiale ale burselor (stiri_burse, B16)
        try:
            surse = surse + self.gdelt.surse(self.base_to_symbol.keys(), ocupat=self.cititor.in_curs("GDELT"))
        except Exception:
            pass
        try:  # (rularea 17) un grup Bing News pe rând, niciodată două cereri Bing deodată
            # (rularea 21) alternativ, o căutare pe o singură monedă cu volum și fără nicio știre în 24 h
            surse = surse + self.bing.surse(self.base_to_symbol.keys(), ocupat=self.cititor.in_curs("Bing"),
                                            lipsa=self.piete_fara_stiri())
        except Exception:
            pass
        items, chei = self.cititor.citeste(surse)
        try:
            self._salveaza_stare_surse(chei)
        except Exception:
            pass
        try:  # (rularea 33) ce s-a citit în acest ciclu, pentru sănătatea surselor (după ingest)
            self._ciclu = {"chei": list(chei), "interval": self._intervale(surse)}
        except Exception:
            self._ciclu = {"chei": list(chei), "interval": {}}
        return items

    # ---------- (rularea 33) sănătatea surselor ----------
    def _perioada_rotatie(self, rot, dublu: bool = False) -> int:
        n = len(getattr(rot, "_chei", []) or [])
        return int(max(n, 1) * float(getattr(rot, "pas_s", 110.0)) * (2 if dublu else 1))

    def _intervale(self, surse) -> dict:
        out = {}
        for sursa, url, interval, _ in surse:
            k = Cititor.cheie(sursa, url)
            if sursa == "GDELT":
                out[k] = self._perioada_rotatie(self.gdelt)
            elif sursa == "Bing":  # rotația Bing alternează grupurile cu căutările pe o singură monedă
                out[k] = self._perioada_rotatie(self.bing, dublu=True)
            else:
                out[k] = int(interval or 0)
        return out

    def chei_active(self) -> set:
        """Cheile din configurația de acum: fluxurile, grupurile Yahoo, anunțurile burselor și grupurile din rotațiile
        GDELT / Bing. Căutările Bing pe o singură monedă sunt dinamice: rămân active cât timp sunt cerute (RETRASA_MS)."""
        surse = SURSE + surse_yahoo(self.base_to_symbol.keys()) + SURSE_BURSE
        act = {Cititor.cheie(s, u) for s, u, _, _ in surse}
        act |= set(getattr(self.gdelt, "_chei", []) or [])
        act |= set(getattr(self.bing, "_chei", []) or [])
        return act

    def _vazute_lot(self, items, now: int) -> dict:
        """(id, sursa) -> legata pentru titlurile din lot care sunt deja în `stiri_vazute` (citite înainte de aceeași sursă)."""
        chei = {(_id(it["title"], min(int(it["ts"]), now)), str(it.get("source", ""))[:80]) for it in items}
        ids = sorted({c[0] for c in chei})
        out = {}
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            for nid, src, leg in self.store.query(
                    f"SELECT id, sursa, legata FROM stiri_vazute WHERE id IN ({','.join('?' * len(part))})", part):
                if (nid, src) in chei:
                    out[(nid, src)] = int(leg or 0)
        return out

    def _in_news(self, ids) -> set:
        ids = sorted(set(ids))
        out = set()
        for i in range(0, len(ids), 500):
            part = ids[i:i + 500]
            out |= {r[0] for r in self.store.query(f"SELECT id FROM news WHERE id IN ({','.join('?' * len(part))})", part)}
        return out

    def sanatate_dupa_ciclu(self, items, live: bool = True, now: int = None) -> dict:
        """După ingest: starea fiecărei chei citite în acest ciclu (succes / eroare, titluri noi, cursor, latență,
        goluri), cheile active, scrierea în `surse_sanatate` și instantaneul rapoarte/stiri_surse.json."""
        now = int(now or time.time() * 1000)
        t_lot, vaz = self._lot_vazute
        chei = list(self._ciclu.get("chei") or [])
        iv = self._ciclu.get("interval") or {}
        pe_cheie = {}
        for it in items:
            pe_cheie.setdefault(it.get("cheie"), []).append(it)
        for k in chei:
            rec = dict(self.cititor.stare.get(k, {}))
            its = pe_cheie.get(k, [])
            perechi, noi = [], []
            for it in its:
                pub = min(int(it["ts"]), int(t_lot or now))
                nid = _id(it["title"], pub)
                perechi.append((nid, pub))
                if (nid, str(it.get("source", ""))[:80]) not in vaz:
                    noi.append((nid, pub))
            tip = SAN.tip_cheie(k)
            self.sanatate.dupa_citire(k, rec, perechi, noi, now, interval_s=iv.get(k, 0),
                                      live=live and not any(it.get("prima_citire") and not it.get("continuare")
                                                            for it in its),
                                      rotatie=tip in ("gdelt", "bing"))
        self.sanatate.marcheaza(self.chei_active(), now)
        self.sanatate.salveaza(self.store)
        f = self.sanatate.scrie_instantaneu(SAN.dosar_rapoarte(self.store), now,
                                            extra={"deduplicare": dict(self.dedup)})
        return {"instantaneu": str(f) if f else None, "chei": len(chei)}

    def sanatate_raport(self, now: int = None) -> dict:
        rap = self.sanatate.raport(now)
        rap["deduplicare"] = dict(self.dedup)
        return rap

    def _piete_anunt(self, syms, tickere) -> list:
        """(rularea 22) Piețele unui anunț de bursă (stiri_burse): cele din titlu (alias-uri, tickere) plus tickerele
        scrise ca la burse („Monero (XMR)”, „MOVRUSDT”, „ACE/USDT”), fără MACRO, stablecoin-uri, valute și BTC/ETH
        (oprirea depunerilor pe o rețea nu le mișcă prețul)."""
        from .stiri_alias import e_xstock
        tick = {str(t).upper() for t in (tickere or ())}
        out = set()
        for s in syms:
            b = str(s).split("/")[0].upper()
            if s == "MACRO" or b in NU_DIN_ANUNT:
                continue
            if e_xstock(b) and b not in tick:
                continue  # „MORI COIN (MORI)” nu e acțiunea Coinbase: o acțiune se leagă numai după tickerul ei (GOOGLX)
            out.add(s)
        out |= {self.base_to_symbol[b] for b in baze_anunt(tickere, self.base_to_symbol.keys())}
        return sorted(out)

    LIPSA_VOLUM_MIN = 100_000.0  # USD în 24 h (Σ v·c din lumânări), ca în măsurătoarea culoarului
    LIPSA_CACHE_S = 600.0

    def piete_fara_stiri(self, now_ms: int = None) -> list:
        """(rularea 21) Bazele piețelor cu volum ≥ LIPSA_VOLUM_MIN în ultimele 24 h și fără nicio știre disponibilă în
        24 h, după volum (descrescător). Numai citire; recalculat cel mult o dată la 10 minute. Pentru Bing: o căutare
        pe o singură monedă din această listă alternează cu grupurile obișnuite (stiri_bing.Rotatie)."""
        now_ms = int(now_ms or time.time() * 1000)
        c = getattr(self, "_lipsa_cache", None)
        if c is not None and now_ms - c[0] < self.LIPSA_CACHE_S * 1000:
            return c[1]
        t0 = now_ms - 24 * 3_600_000
        cu_stire = set()
        for (s,) in self.store.query("SELECT symbols FROM news WHERE avail_ts > ? AND avail_ts <= ?", (t0, now_ms)):
            cu_stire |= {x for x in (s or "").split(",") if x}
        vol = []
        for base, sym in list(self.base_to_symbol.items()):
            if sym in cu_stire or base == "XBT":
                continue
            r = self.store.query("SELECT SUM(v * c) FROM candles WHERE symbol=? AND ts > ? AND ts <= ?", (sym, t0, now_ms))
            v = float(r[0][0] or 0.0) if r else 0.0
            if v >= self.LIPSA_VOLUM_MIN:
                vol.append((-v, base))
        out = [b for _, b in sorted(vol)]
        self._lipsa_cache = (now_ms, out)
        return out

    def _salveaza_stare_surse(self, chei):
        rows = []
        for k in set(chei):
            st = self.cititor.stare.get(k, {})
            rows.append((k, st.get("sursa", k), st.get("url", ""), int(st.get("cereri", 0)), int(st.get("reusite", 0)),
                         st.get("ultima_incercare"), st.get("ultima_reusita"), st.get("http"), st.get("eroare", ""),
                         st.get("itemi"), st.get("cea_mai_noua_pub"), st.get("ms")))
        if rows:
            # (rularea 33) ultima reușită, cea mai nouă publicare și numărul de titluri rămân cele de dinainte cât timp
            # instanța de acum n-a reușit încă (până acum o repornire le rescria cu NULL: „nicio citire reușită de
            # niciodată” pentru Decrypt / CoinJournal după câteva minute de erori). Aceleași 12 coloane.
            try:
                self.store.executemany(
                    "INSERT INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(cheie) DO UPDATE SET "
                    "sursa=excluded.sursa, url=excluded.url, cereri=excluded.cereri, reusite=excluded.reusite, "
                    "ultima_incercare=excluded.ultima_incercare, "
                    "ultima_reusita=COALESCE(excluded.ultima_reusita, surse_stiri.ultima_reusita), "
                    "http=excluded.http, eroare=excluded.eroare, itemi=COALESCE(excluded.itemi, surse_stiri.itemi), "
                    "cea_mai_noua_pub=COALESCE(excluded.cea_mai_noua_pub, surse_stiri.cea_mai_noua_pub), ms=excluded.ms",
                    rows)
            except Exception:  # SQLite fără UPSERT (< 3.24): forma veche
                self.store.executemany("INSERT OR REPLACE INTO surse_stiri VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", rows)

    def fetch_alphavantage(self, key: str, time_from: str = None) -> list:
        params = {"function": "NEWS_SENTIMENT", "apikey": key, "limit": 1000, "sort": "LATEST"}
        if time_from:
            params["time_from"] = time_from
        try:
            js = requests.get("https://www.alphavantage.co/query", params=params, timeout=30).json()
        except Exception:
            return []
        out = []
        for a in js.get("feed", []):
            try:
                ts = int(pd.Timestamp(a["time_published"], tz="UTC").timestamp() * 1000)
            except Exception:
                continue
            out.append({"title": a.get("title", ""), "source": a.get("source", "AlphaVantage"), "url": a.get("url", ""),
                        "ts": ts, "summary": (a.get("summary") or "")[:300],
                        "sentiment": float(a.get("overall_sentiment_score") or 0) / 0.35})
        return out

    def classify_with_claude(self, items: list, key: str) -> None:
        """Claude citește titlurile și dă ton, categorie, importanță. Opțional; fără cheie se folosește lexiconul."""
        todo = [i for i in items if i.get("sentiment") is None][:40]
        if not todo or not key:
            return
        lines = "\n".join(f"{n}. {it['title']}" for n, it in enumerate(todo))
        prompt = ("Pentru fiecare titlu de știre financiară de mai jos, estimează efectul probabil asupra prețului "
                  "activelor menționate. Răspunde DOAR cu JSON: o listă de obiecte {\"n\": numărul, \"sent\": -1..1, "
                  "\"cat\": una din [hack, reglementare, etf_institutional, macro, rezultate, listare, parteneriat, lansare, altele], "
                  "\"imp\": 0..1}.\n\n" + lines)
        try:
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=60, headers={
                "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": "claude-haiku-5-5", "max_tokens": 3000,
                      "messages": [{"role": "user", "content": prompt}]})
            text = r.json()["content"][0]["text"]
            data = json.loads(text[text.find("["): text.rfind("]") + 1])
            for d in data:
                it = todo[int(d["n"])]
                it["sentiment"] = max(-1.0, min(1.0, float(d["sent"])))
                it["category"] = d.get("cat") or categorize(it["title"])
                it["importance"] = max(0.0, min(1.0, float(d.get("imp", 0.5))))
        except Exception:
            pass

    def ingest(self, items: list, live: bool = False, jurnal: bool = False) -> int:
        """jurnal=True (fluxurile RSS): fiecare titlu, legat sau nu, intră și în `stiri_vazute` cu first_seen = acum.
        (rularea 33) Deduplicarea înaintea inferenței: un titlu pe care aceeași sursă l-a mai dat și care a fost legat
        (e deja în `news`) nu mai trece prin legare, ton și clasificare; un titlu al cărui id e deja în `news` (adus de
        altă sursă sau de o citire de dinainte) nu mai primește ton și clasificare. Rezultatul scris e același
        (INSERT OR IGNORE îl ignora oricum); prima recepție rămâne cea de la prima citire."""
        s = self.settings()
        now = int(time.time() * 1000)
        vaz = {}
        if jurnal:
            try:
                vaz = self._vazute_lot(items, now)
            except Exception:
                vaz = {}
            self._lot_vazute = (now, vaz)
        try:
            in_news = self._in_news([_id(it["title"], min(int(it["ts"]), now)) for it in items])
        except Exception:
            in_news = set()
        self.dedup["titluri"] += len(items)
        if live:  # Claude citește doar fluxul în timp real (costul rămâne mic); arhiva folosește lexiconul
            # (rularea 33) numai titlurile încă necunoscute: înainte, primele 40 din lot erau aproape toate vechi
            cand = [it for it in items if _id(it["title"], min(int(it["ts"]), now)) not in in_news
                    and vaz.get((_id(it["title"], min(int(it["ts"]), now)), str(it.get("source", ""))[:80])) != 1]
            self.classify_with_claude(cand, s.get("anthropic_key", ""))
        rows, vazute = [], []
        for it in items:
            if jurnal and vaz.get((_id(it["title"], min(int(it["ts"]), now)), str(it.get("source", ""))[:80])) == 1:
                self.dedup["deja_vazute"] += 1
                continue  # (rularea 33) aceeași sursă, același titlu, deja legat și scris: nimic nou de dedus
            text = f"{it['title']} {it.get('summary', '')}"
            # piețele numai din titlu; rezumatul doar confirmă contextul (rularea 05, 8.12: legăturile numai din
            # rezumat erau corecte în 24% din cazuri)
            syms = tag_symbols(it["title"], self.base_to_symbol, self._tick_rx, self._tick_keys, context=text)
            if it.get("tickere") is not None:  # (rularea 22) anunț de bursă: și tickerele scrise ca la burse
                syms = self._piete_anunt(syms, it["tickere"])
            pub = min(int(it["ts"]), now)  # ora publicării nu poate fi în viitor (ex. mentenanță programată)
            if jurnal:
                vazute.append((_id(it["title"], pub), str(it.get("source", ""))[:80], pub, now, it["title"][:300],
                               ",".join(syms), int(bool(syms)), str(it.get("summary", "") or "")[:300]))
            if not syms:
                continue
            if _id(it["title"], pub) in in_news:
                self.dedup["deja_in_news"] += 1
                continue  # (rularea 33) INSERT OR IGNORE l-ar ignora: fără ton și clasificare
            self.dedup["inferente"] += 1
            sent = it["sentiment"] if it.get("sentiment") is not None else \
                (self.ton_titluri([None], [it["title"]])[0] if TON_DIN_TITLU else lexicon_sentiment(text))
            cat = it.get("category") or categorize(text)
            imp = it.get("importance") or IMPORTANTA.get(cat, 0.3)
            # prima citire a unei surse după pornire = arhivă (ca la pornire): o sursă care răspunde după termenul
            # primului ciclu nu mai aduce știri vechi de zile cu ora de acum (rularea 04, 8.12)
            # (rularea 23) excepția: repornirea. Dacă instanța de dinainte citea aceeași sursă (stiri_surse.CONTINUARE_MS)
            # și titlul nu e în `stiri_vazute`, a apărut în flux după ultima citire: e live (ora = acum), nu
            # „publicare + 15 min”, oră la care aplicația citise sursa și știrea nu era acolo.
            # Arhiva nu primește niciodată o oră din viitor: o știre publicată acum 2 min e disponibilă acum, nu peste
            # 13 min (ora din viitor muta pragul căii rapide și sărea știrile importante live din acel interval).
            # (rularea 24) continuarea se aplică și la citirea din pornire (engine.bootstrap -> collect(backfill=True),
            # live=False): la o repornire, ACEEA e prima citire a surselor. Steagul `continuare` îl pune numai Cititor,
            # pe fluxurile citite acum, deci arhiva AlphaVantage / GDELT / CSV rămâne neatinsă.
            if live and not it.get("prima_citire"):
                avail = max(pub, now)
            elif it.get("continuare") and not self._vazut_inainte(_id(it["title"], pub),
                                                                 str(it.get("source", ""))[:80]):
                avail = now
            else:
                avail = min(pub + HIST_DELAY_MS, now)
            rows.append((_id(it["title"], pub), pub, it["title"][:300], it["source"], it.get("url", ""),
                         ",".join(syms), float(max(-1, min(1, sent))), cat, float(imp), avail, now))
        if vazute:
            try:
                self.store.executemany("INSERT OR IGNORE INTO stiri_vazute (id, sursa, ts, first_seen, titlu, simboluri, "
                                       "legata, rezumat) VALUES (?,?,?,?,?,?,?,?)", vazute)
            except Exception:
                try:  # tabel fără coloana `rezumat` (ALTER nereușit): titlurile se păstrează oricum
                    self.store.executemany("INSERT OR IGNORE INTO stiri_vazute VALUES (?,?,?,?,?,?,?)",
                                           [v[:7] for v in vazute])
                except Exception:
                    pass
        if rows:
            before = self.store.query("SELECT COUNT(*) FROM news")[0][0]
            self.store.executemany("INSERT OR IGNORE INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
            return self.store.query("SELECT COUNT(*) FROM news")[0][0] - before
        return 0

    def collect(self, backfill: bool = False) -> int:
        s = self.settings()
        items = self.fetch_rss()
        n = self.ingest(items, live=not backfill, jurnal=True)
        try:  # (rularea 33) sănătatea surselor: numai observație, nu schimbă ce s-a scris
            self.sanatate_dupa_ciclu(items, live=not backfill)
        except Exception:
            pass
        try:  # (rularea 36, S5) ora publicării / recepției / reviziei pe articol (stiri_ore); numai observație
            from . import stiri_ore
            if getattr(self, "_ore", None) is None:
                self._ore = stiri_ore.Registru()
            self.ore = stiri_ore.pas(self.store, self._ore, items, live=not backfill)
        except Exception as e:  # noqa: BLE001
            self.ore = {"stare": "eroare", "eroare": repr(e)[:200]}
        try:  # (rularea 34) examenul MiniLM pe lotul etichetat (M2 / 07 §2.1): lucrarea pe stație + examenul; numai observație
            from . import stiri_minilm
            self.minilm = stiri_minilm.pas(self.store)
        except Exception as e:  # noqa: BLE001
            self.minilm = {"stare": "eroare", "eroare": repr(e)[:200]}
        try:  # (rularea 37, M2 = U2) povestea nouă ca declanșator al „Cine urmează?” (pilot ufs_*, numai baza reală, o dată pe bară)
            from . import stiri_urmeaza
            self.urmeaza = stiri_urmeaza.pas_din_colectare(self.store)
        except Exception as e:  # noqa: BLE001
            self.urmeaza = {"stare": "eroare", "eroare": repr(e)[:200]}
        if s.get("alphavantage_key") and (backfill or time.time() - self._last_av > 3600):  # planul gratuit: 25 cereri/zi
            self._last_av = time.time()
            tf = (pd.Timestamp.utcnow() - pd.Timedelta(days=90)).strftime("%Y%m%dT%H%M") if backfill else None
            n += self.ingest(self.fetch_alphavantage(s["alphavantage_key"], tf), live=not backfill)
        n += self.import_csv()
        return n

    # ---------- arhivă istorică ----------
    GDELT_TEME = ["bitcoin", "ethereum", "solana", "crypto regulation", "crypto ETF", "crypto hack",
                  "federal reserve", "inflation CPI", "nvidia", "apple stock", "tesla stock", "S&P 500", "gold price"]

    def backfill_gdelt(self, days: int = 90, stop_event=None) -> int:
        """Arhiva GDELT (gratuită, fără cheie): titluri din presa mondială, cu ora la care au fost văzute."""
        total = 0
        end = pd.Timestamp.utcnow().floor("h")
        for tema in self.GDELT_TEME:
            t1 = end
            while t1 > end - pd.Timedelta(days=days):
                if stop_event is not None and stop_event.is_set():
                    return total
                t0 = t1 - pd.Timedelta(days=7)
                try:
                    js = requests.get("https://api.gdeltproject.org/api/v2/doc/doc", timeout=30, params={
                        "query": f'"{tema}" sourcelang:english', "mode": "ArtList", "maxrecords": 250, "format": "json",
                        "startdatetime": t0.strftime("%Y%m%d%H%M%S"), "enddatetime": t1.strftime("%Y%m%d%H%M%S")}).json()
                    items = []
                    for a in js.get("articles", []):
                        ts = int(pd.Timestamp(a["seendate"]).timestamp() * 1000)
                        items.append({"title": a.get("title", ""), "source": a.get("domain", "GDELT"),
                                      "url": a.get("url", ""), "ts": ts, "summary": "", "sentiment": None})
                    total += self.ingest(items, live=False)
                except Exception:
                    pass
                t1 = t0
                time.sleep(6)  # GDELT cere pauză între interogări
        return total

    def import_csv(self) -> int:
        """Pune orice CSV cu știri (ex. CryptoVision) în date/import_stiri/ și e preluat automat."""
        from .config import DATA_DIR
        folder = DATA_DIR / "import_stiri"
        folder.mkdir(exist_ok=True)
        (folder / "importate").mkdir(exist_ok=True)
        total = 0
        for f in folder.glob("*.csv"):
            try:
                df = pd.read_csv(f, low_memory=False)
                cols = {c.lower(): c for c in df.columns}
                tcol = next((cols[c] for c in ("title", "headline", "titlu", "text") if c in cols), None)
                dcol = next((cols[c] for c in ("date_time", "datetime", "published", "date", "time", "timestamp") if c in cols), None)
                if not tcol or not dcol:
                    continue
                scol = cols.get("source"); ucol = cols.get("url")
                ts = pd.to_datetime(df[dcol], utc=True, errors="coerce")
                items = [{"title": str(t), "source": str(df[scol].iat[i]) if scol else f.stem,
                          "url": str(df[ucol].iat[i]) if ucol else "", "ts": int(ts.iat[i].timestamp() * 1000),
                          "summary": "", "sentiment": None}
                         for i, t in enumerate(df[tcol]) if pd.notna(ts.iat[i]) and isinstance(t, str)]
                for i in range(0, len(items), 5000):
                    total += self.ingest(items[i:i + 5000], live=False)
                f.rename(folder / "importate" / f.name)
            except Exception:
                continue
        return total

    # ---------- memoria evenimentelor ----------
    def update_reactions(self, candles: pd.DataFrame, classes: dict, leaders: dict):
        """Pentru știrile mai vechi de 1h/24h/7z calculează reacția ANORMALĂ (activ minus piața-lider)."""
        if candles.empty:
            return 0
        news = self.store.df("SELECT id, avail_ts AS ts, symbols, sentiment, category FROM news WHERE avail_ts < ?",
                             (int(time.time() * 1000) - 3600_000,))
        if news.empty:
            return 0
        done = {(r[0], r[1]) for r in self.store.query("SELECT news_id, symbol FROM reactions WHERE r168 IS NOT NULL")}
        closes = {s: g.set_index("ts")["c"] for s, g in candles.groupby("symbol")}

        def ret(sym, t0, hours):
            ser = closes.get(sym)
            if ser is None:
                return None
            i0 = ser.index.searchsorted(t0)
            i1 = ser.index.searchsorted(t0 + hours * 3600_000)
            if i0 >= len(ser) or i1 >= len(ser):
                return None
            return float(np.log(ser.iloc[i1] / ser.iloc[i0]))

        rows = []
        for _, n in news.iterrows():
            syms = [x for x in n["symbols"].split(",") if x]
            if "MACRO" in syms:  # macro: înregistrăm reacția pe piețele-lider
                syms = [x for x in syms if x != "MACRO"] + [v for v in leaders.values() if v]
            for sym in set(syms):
                if sym not in closes or (n["id"], sym) in done:
                    continue
                cls = classes.get(sym, "crypto")
                lead = leaders.get(cls)
                out = []
                for hrs in (1, 24, 168):
                    a = ret(sym, n["ts"], hrs)
                    if a is not None and lead and lead != sym:
                        b = ret(lead, n["ts"], hrs)
                        a = a - b if b is not None else a
                    out.append(a)
                if out[0] is None:
                    continue
                rows.append((n["id"], sym, n["category"], int(np.sign(n["sentiment"])), cls, *out))
        if rows:   # aceleași rânduri, în aceeași ordine; în tranzacții scurte, ca lacătul bazei să nu fie ținut pentru toate odată
            scrie = getattr(self.store, "scrie_loturi", self.store.executemany)
            scrie("INSERT OR REPLACE INTO reactions VALUES (?,?,?,?,?,?,?,?)", rows)
        return len(rows)

    def reaction_stats(self) -> pd.DataFrame:
        """Reacția medie istorică pe (categorie, semn ton, clasă), cu încredere după număr de cazuri."""
        df = self.store.df("SELECT category, sent_sign, asset_class, r24 FROM reactions WHERE r24 IS NOT NULL")
        if df.empty:
            return df
        g = df.groupby(["category", "sent_sign", "asset_class"])["r24"].agg(["mean", "count", "std"]).reset_index()
        g["shrunk"] = g["mean"] * g["count"] / (g["count"] + 20)  # puține cazuri -> aproape de 0
        return g

    # ---------- semnale numerice pentru model ----------
    def features(self, grid: pd.DataFrame, classes: dict, bar_ms: int = 3_600_000, live_now: int = None) -> pd.DataFrame:
        """grid: symbol, ts (barele). Returnează news_score / news_expected / news_count pe fiecare bară.
        Folosește DOAR știri disponibile înainte de bară (fără informații din viitor).
        Calcul vectorizat: impulsuri pe bare + descreștere exponențială (constantă 12 h), rapid și pentru 100.000 de știri.
        Un rând cu ora de deschidere T e cunoscut la închiderea barei (T + bar_ms); o știre disponibilă la A intră
        în primul rând închis după A. La decizia în timp real (live_now), ultimul rând include și știrile de până acum."""
        out = grid[["symbol", "ts"]].copy().reset_index(drop=True)
        out["news_score"] = 0.0; out["news_expected"] = 0.0; out["news_count"] = 0.0
        out["news_score_ton"] = 0.0  # umbră: scorul cu tonul nou al titlului (stiri_ton), nu intră în modele
        if grid.empty:
            return out
        tmin = int(grid["ts"].min()) - 48 * 3600_000
        tmax = live_now or (int(grid["ts"].max()) + bar_ms)
        # +24 h înainte doar ca istoric pentru povești (un articol continuă o poveste din ultimele 24 h)
        news = self.store.df("SELECT id, avail_ts AS ts, title, symbols, sentiment, category, importance FROM news "
                             "WHERE avail_ts >= ? AND avail_ts <= ? ORDER BY avail_ts, id",
                             (tmin - (FEREASTRA_POVESTE_MS if DEDUP_POVESTI else 0), tmax))
        if news.empty:
            return out
        news["ton"] = self.ton_titluri(news["id"].tolist(), news["title"].tolist())
        if TON_DIN_TITLU:
            news["sentiment"] = news["ton"]
        if DEDUP_POVESTI:
            # (8.12, rularea 06) o poveste din mai multe surse contribuie o singură dată pe piață (B14)
            from .stiri_poveste import povesti, prima_contributie
            pov = povesti(news["id"].tolist(), news["ts"].tolist(), news["title"].tolist(), news["symbols"].tolist())
            news["symbols"] = prima_contributie(pov, news["symbols"].tolist())
            news = news[(news["ts"] >= tmin) & (news["symbols"] != "")]
            if news.empty:
                return out
        import bisect
        from scipy.signal import lfilter
        react = self.store.df("SELECT r.category, r.sent_sign, r.asset_class, r.r24, n.avail_ts AS nts, n.id, n.title "
                              "FROM reactions r JOIN news n ON n.id = r.news_id WHERE r.r24 IS NOT NULL")
        if TON_DIN_TITLU and not react.empty:  # același semn al tonului ca știrea de acum (aceeași regulă)
            react["sent_sign"] = np.sign(self.ton_titluri(react["id"].tolist(), react["title"].tolist())).astype(int)
        hist = {}
        for key, g in react.groupby(["category", "sent_sign", "asset_class"]):
            ready = (g["nts"].values + 24 * 3600_000).astype(np.int64)  # reacția pe 24 h e cunoscută abia după 24 h
            order = np.argsort(ready)
            hist[(key[0], int(key[1]), key[2])] = (ready[order], np.cumsum(g["r24"].values[order]))

        def expected_at(cat, sign, cls, t):
            h = hist.get((cat, sign, cls))
            if h is None:
                return 0.0
            k = bisect.bisect_right(h[0], t)
            return 0.0 if k == 0 else float(h[1][k - 1] / k) * k / (k + 20)

        # bare comune (pentru știrile macro) și bare per simbol
        all_ts = np.sort(out["ts"].unique())
        eff_all = all_ts + bar_ms
        if live_now:
            eff_all[-1] = max(eff_all[-1], live_now)
        groups = {sym: idx.values for sym, idx in out.groupby("symbol").groups.items()}
        ts_of = {sym: out.loc[ix, "ts"].values for sym, ix in groups.items()}
        eff_of = {}
        for sym, tt in ts_of.items():
            e = tt + bar_ms
            if live_now:
                e[-1] = max(e[-1], live_now)
            eff_of[sym] = e
        imp_s = {sym: np.zeros(len(ix)) for sym, ix in groups.items()}
        imp_e = {sym: np.zeros(len(ix)) for sym, ix in groups.items()}
        imp_c = {sym: np.zeros(len(ix)) for sym, ix in groups.items()}
        imp_t = {sym: np.zeros(len(ix)) for sym, ix in groups.items()}
        mac_s = np.zeros(len(all_ts)); mac_c = np.zeros(len(all_ts)); mac_t = np.zeros(len(all_ts))
        mac_e = {c: np.zeros(len(all_ts)) for c in ("crypto", "actiuni", "traditional")}
        for t, syms, sent, cat, imp, tn in news[["ts", "symbols", "sentiment", "category", "importance",
                                                 "ton"]].itertuples(index=False):
            sign = int(np.sign(sent))
            for sym in syms.split(","):
                if sym == "MACRO":
                    i = np.searchsorted(eff_all, t, side="left")  # primul rând închis după ce știrea era disponibilă
                    if i < len(all_ts):
                        mac_s[i] += sent * imp; mac_c[i] += 1; mac_t[i] += tn * imp
                        for c in mac_e:
                            mac_e[c][i] += expected_at(cat, sign, c, int(all_ts[i]))
                elif sym in groups:
                    tt = ts_of[sym]
                    i = np.searchsorted(eff_of[sym], t, side="left")
                    if i < len(tt):
                        imp_s[sym][i] += sent * imp; imp_c[sym][i] += 1; imp_t[sym][i] += tn * imp
                        imp_e[sym][i] += expected_at(cat, sign, classes.get(sym, "crypto"), int(tt[i]))
        a = math.exp(-1.0 / 12.0)  # bare de 1 oră, descreștere cu constanta de 12 ore

        def decay(x):
            return lfilter([1.0], [1.0, -a], x)

        def last24(x):
            c = np.cumsum(x)
            return c - np.concatenate([np.zeros(min(24, len(c))), c[:-24]]) if len(c) > 24 else c

        mac_map_s = dict(zip(all_ts, decay(mac_s) * 0.3))
        mac_map_t = dict(zip(all_ts, decay(mac_t) * 0.3))
        mac_map_c = dict(zip(all_ts, last24(mac_c) * 0.3))
        mac_map_e = {c: dict(zip(all_ts, decay(v) * 0.3)) for c, v in mac_e.items()}
        score = np.zeros(len(out)); exp_ = np.zeros(len(out)); cnt = np.zeros(len(out)); sc_t = np.zeros(len(out))
        for sym, ix in groups.items():
            tt = ts_of[sym]
            cls = classes.get(sym, "crypto")
            score[ix] = decay(imp_s[sym]) + np.array([mac_map_s.get(x, 0.0) for x in tt])
            exp_[ix] = decay(imp_e[sym]) + np.array([mac_map_e.get(cls, mac_map_e["crypto"]).get(x, 0.0) for x in tt])
            cnt[ix] = last24(imp_c[sym]) + np.array([mac_map_c.get(x, 0.0) for x in tt])
            sc_t[ix] = decay(imp_t[sym]) + np.array([mac_map_t.get(x, 0.0) for x in tt])
        out["news_score"] = score; out["news_expected"] = exp_; out["news_count"] = cnt
        out["news_score_ton"] = sc_t
        return out

    def ton_titluri(self, ids, titluri) -> list:
        """Tonul fiecărui titlu (stiri_ton.ton), ținut minte după id (titlul unei știri nu se schimbă)."""
        from .stiri_ton import ton
        c = self._ton_cache
        if len(c) > 200_000:
            c.clear()
        out = []
        for i, t in zip(ids, titluri):
            v = c.get(i) if i is not None else None
            if v is None:
                v = float(ton(t or ""))
                if i is not None:
                    c[i] = v
            out.append(v)
        return out

    def recent(self, limit=25) -> list:
        df = self.store.df("SELECT ts, title, source, url, symbols, sentiment, category, importance FROM news "
                           "ORDER BY ts DESC LIMIT ?", (limit,))
        stats = self.reaction_stats()
        res = []
        for _, n in df.iterrows():
            exp = None
            if not stats.empty:
                m = stats[(stats["category"] == n["category"]) & (stats["sent_sign"] == int(np.sign(n["sentiment"])))]
                if not m.empty:
                    exp = float((m["shrunk"] * m["count"]).sum() / max(m["count"].sum(), 1))
            res.append({"ts": int(n["ts"]), "titlu": n["title"], "sursa": n["source"], "url": n["url"],
                        "simboluri": n["symbols"], "ton": round(float(n["sentiment"]), 2),
                        "ton_titlu": round(float(self.ton_titluri([None], [n["title"]])[0]), 2), "categorie": n["category"],
                        "impact_istoric_24h_pct": None if exp is None else round(exp * 100, 2)})
        return res
