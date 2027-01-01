"""Motorul: ține prețurile la zi, decide la fiecare bară, gestionează pozițiile, învață din rezultate."""
import json
import math
import sqlite3
import threading
import time
import traceback
from contextlib import nullcontext
from functools import wraps
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config, cost, features, validare_cotatii
from .brain import Brain, VOCI
from .broker import LiveBroker, PaperBroker
from .istoric15 import LongMemory
from .meta import MetaModel
from .regime import RegimeModel
from .kronos_voice import KronosVoice
from .laborator import Laborator
from .universe import StudyUniverse
from .news import NewsBrain
from .risk import COST_MAX, RiskGate, correlations, corelatii_pentru_dimensionare, market_leverage
from .store import Store

TF_MS = {"15m": 900_000, "30m": 1_800_000, "1h": 3_600_000, "4h": 14_400_000}
HISTORY_BARS = 4400      # istoric descărcat la prima pornire (≈ 6 luni pe 1h)
FEATURE_BARS = 800       # bare recente la decizie (harta relațiilor are nevoie de 30 de zile)

# [AI] U1 (P-URGENT, Cosmin 8.12): tranzacții zilnice în contul principal, DOAR în simulare. Când nimic nu trece pragul,
# intră cea mai bună candidată după E_net (pb, măsurat de la mijlocul cotației: comision + alunecare + jumătate de spread
# la intrare și la ieșire + funding), pe piețe lichide, alternând LONG și SHORT. Marcate „[învățare]” în `why`.
# Pe 6.12 19:00 → 8.12 12:00 (42 de bare): 0 intrări din 7.12 08:00; regula, reluată pe aceleași bare: 8 intrări/zi,
# jumătate LONG, jumătate SHORT. Limitele lui Cosmin rămân neschimbate (RiskGate.size: stop zilnic, levier, grupuri).
ETICHETA_INVATARE = "[învățare]"
INVATARE_TINTA_ZI = 24          # intrări pe 24 h: una pe bară (Cosmin, 8.12 seara: capital demo, să învețe mai repede; înainte 8)
INVATARE_PAS_ORE = 1            # cel mult una pe oră (înainte: una la 3 ore)
INVATARE_RISC = 0.25            # din riscul pe tranzacție (1% → 0,25%); într-o zi proastă oprește stopul zilnic de 3% al lui Cosmin
INVATARE_SPREAD_MAX = 0.01      # spread < 1%
INVATARE_VOLUM_MIN = 250_000.0  # volum 24 h (USD, Kraken quoteVolume): ~84 din ~225 de piețe pe bară, pe 6–8.12


class CotatiiInsuficiente(LookupError):
    """Control încercat fără acoperire recentă pentru toate pozițiile."""


def _serial_portofoliu(fn):
    """Numai secțiunile care folosesc sau modifică împreună numerarul și pozițiile."""
    @wraps(fn)
    def apel(self, *args, **kwargs):
        with getattr(self, "_portofoliu_lock", None) or nullcontext():
            return fn(self, *args, **kwargs)
    return apel


class Engine:
    def __init__(self, exchange=None, store: Store = None, fast_test: bool = False):
        self.store = store or Store()
        self.s = config.load()
        self.fast_test = fast_test
        if config.DOAR_SIMULARE and isinstance(self.store, Store):
            self.store.izolare_istoric = not fast_test and str(self.store.path) != ":memory:"
        self.ex = exchange or self._make_exchange()
        self.news = NewsBrain(self.store, config.load)
        self.brain = Brain(self.store, config.load)
        self.kronos = KronosVoice(self.store)
        self.longmem = LongMemory(self.store)
        self.meta = MetaModel(self.store)
        self.regime_model = RegimeModel()
        self.regime_model.load(config.DATA_DIR / "regim.pkl")
        self.regime_now = None
        self.harta = []
        self.catalog = {}
        self.stress = {}
        self.feed = None               # flux WebSocket de prețuri (REST rămâne rezervă)
        self._rest_tickers, self._rest_at = {}, 0.0
        self.price_source = "REST"
        self._cache = None             # ultima analiză completă, pentru reacția rapidă la știri
        self._news_seen = int(time.time() * 1000)
        self.fast_ms = None
        if hasattr(self.ex, "store"):
            self.ex.store = self.store  # jurnalul ordinelor (scris înainte de trimitere)
        sigur_m32=config.DOAR_SIMULARE and not fast_test and self.s.get("mod")=="simulare"
        if sigur_m32:
            from .decontare_m32 import recupereaza
            from .stop_m24 import migreaza
            recupereaza(self.store,config.DATA_DIR/"simulare.json")
            migreaza(self.store.conn)
            self.store._stop_ev_ok=True
        self.paper = PaperBroker(self.store, self.s["capital_simulare"])
        if sigur_m32:
            self.paper.atomic_m32=True
            # Un control nou păstrează abaterile istorice fără să le rescrie.
            self.paper.reconciliaza_registrul()
        from .paznic_m31 import Plafon
        self.paper.plafon = Plafon(config.DATA_DIR)
        # Reproducerile istorice pot reconstitui vechea politică de explorare.
        self.paper.selectiv = not fast_test
        if not fast_test:
            self.paper.plafon.preia_ziua(self.store)
        self.paper.mijloc_fn = lambda s: (self.tickers.get(s) or {}).get("mid")  # [CONT] P0.2: mijlocul la execuție
        self.paper.cotatie_fn = lambda s: self.tickers.get(s)  # [M25 §2.6] cotația folosită la execuție (ora, bid, ask)
        try:  # [CONT] r21: fundingul pe perioada lui, continuu (contabilitate_finantare.py)
            from .contabilitate_finantare import RateFinantare
            self.paper.finantare = RateFinantare(self.store)
        except Exception:  # noqa: BLE001
            self.paper.finantare = None
        self.live = None
        self.markets = []
        self.prices = {}
        self.tickers = {}
        self.decisions = pd.DataFrame()
        self.last_bar_ts = None
        self.progress = {"etapa": "pornire", "pct": 0}
        self.messages = []
        self.state_file = config.DATA_DIR / "stare.json"
        self._state_lock = threading.RLock()
        self._portofoliu_lock = threading.RLock()
        self._fir_control = None
        self._control_gata = threading.Event()
        self._inlocuire = threading.Event()
        self.control = {}
        self.state = self._load_state()
        self._bar_attempt = 0.0
        self._funded_bar = None
        self._kronos_cache = {}
        self._kronos_busy = False
        self._live_ok = False          # în modul real: intrări blocate până la verificarea pozițiilor de pe Kraken
        self.external = {}             # poziții de pe Kraken deschise în afara aplicației (contează la risc)
        self.funnel = {}               # de ce s-a tranzacționat sau nu la ultima decizie
        self._gate_cache = (0.0, None)
        self._stop = threading.Event()
        self._train_lock = threading.Lock()
        self._force_decide = threading.Event()
        self.betas = {}                # legătura fiecărei monede cu BTC (pentru acoperire)
        self.lab = Laborator(self.store)          # poziții de studiu + strategii studiate permanent
        self.universe = StudyUniverse(self.store)  # piețele de studiu (una nouă pe zi)
        self._daily_busy = False
        self._spread_out, self._spread_out_bar = {}, None  # spreadul estimat la ieșire (mediana trecută a pieței)
        # [AI] B01: ieșirile la timp amânate pentru că spreadul de acum era anormal (vezi `_amana_iesirea`)
        self.amanari_iesire = {"amanate": 0, "economie_estimata_pb": 0.0, "regula": "spread ≥ 3 × mediana pe 14 zile "
                               "și ≥ 10 pb peste ea; cel mult 2 bare; stopurile nu se amână", "ultimele": []}
        self._amanat_bar = {}
        self.profil_spread = None      # [AI] P0.3: profilul Kraken oră × weekend, verificat pe cotațiile live
        self._spread_ist_busy = False
        self._spread_ist_incercare = 0.0

    # ---------- utilitare ----------
    def _make_exchange(self):
        from .exchange import KrakenExchange
        if config.DOAR_SIMULARE:
            ex = KrakenExchange("", "", False)
            import sys
            if sys.platform == "win32":
                # CCXT dezactivează trust_env. Folosim explicit rădăcinile verificate de Windows.
                import ssl
                import os
                ca = config.DATA_DIR / "ca_public_m31.pem"
                certificate = ssl.create_default_context().get_ca_certs(binary_form=True)
                if certificate:
                    tmp = ca.with_suffix(".tmp")
                    tmp.write_text("".join(ssl.DER_cert_to_PEM_cert(c) for c in certificate), encoding="ascii")
                    os.replace(tmp, ca)
                    ex.ccxt.validateServerSsl = str(ca)
                    os.environ["REQUESTS_CA_BUNDLE"] = str(ca)
                    os.environ["WEBSOCKET_CLIENT_CA_BUNDLE"] = str(ca)
            return ex
        return KrakenExchange(self.s.get("kraken_api_key", ""), self.s.get("kraken_api_secret", ""),
                              self.s.get("kraken_demo", False))

    def _load_state(self):
        if self.state_file.exists():
            try:
                return json.loads(self.state_file.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"zi": None, "capital_inceput_zi": None, "pauza_pana_la": None, "oprit_total": False}

    def _save_state(self):
        """Scriere atomică: la o pană de curent nu se pierde maximul contului (de el depinde stopul total)."""
        with self._state_lock:
            tmp = self.state_file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state_file)

    def say(self, msg, level="info", phone=False):
        self.messages = ([{"ts": int(time.time()), "msg": msg, "nivel": level}] + self.messages)[:80]
        self.store.log(msg, level)
        if (phone or level in ("warn", "error")) and not self.fast_test:
            self.notify(msg, level)

    def notify(self, msg, level="info"):
        """Notificare pe telefon prin ntfy (aplicație gratuită): te abonezi o dată la subiectul din Setări."""
        s = self.s
        if not s.get("notificari") or not s.get("ntfy_subiect"):
            return
        def send():
            try:
                import requests
                requests.post(f"https://ntfy.sh/{s['ntfy_subiect']}", data=msg.encode("utf-8"), timeout=10,
                              headers={"Title": "Pariu AI", "Priority": "high" if level == "error" else "default",
                                       "Tags": "warning" if level != "info" else "chart_with_upwards_trend"})
            except Exception:
                pass
        threading.Thread(target=send, daemon=True).start()

    @property
    def broker(self):
        if config.DOAR_SIMULARE:
            return self.paper
        if self.s["mod"] == "real":
            if self.live is None:
                self.live = LiveBroker(self.store, self.ex)
            return self.live
        return self.paper

    @property
    def bar_ms(self):
        return TF_MS.get(self.s["interval"], 3_600_000)

    def classes(self):
        return {m["symbol"]: m["clasa"] for m in self.markets}

    def leaders(self):
        syms = [m["symbol"] for m in self.markets]
        btc = next((s for s in syms if s.startswith(("BTC/", "XBT/"))), syms[0] if syms else None)
        spy = next((s for s in syms if s.startswith(("SPYX/", "SPY/"))), btc)
        return {"crypto": btc, "actiuni": spy, "traditional": spy}

    # ---------- date ----------
    def load_markets(self):
        allm = self.ex.markets()
        f = self.s.get("piete", "toate")
        self.markets = [m for m in allm if f == "toate" or m["clasa"] == f or (f == "actiuni" and m["clasa"] == "traditional")]
        self.news.set_markets(self.markets)
        from .exchange import KrakenExchange
        if isinstance(self.ex, KrakenExchange) and not self.fast_test:
            from .wsfeed import TickerFeed, WS_URL_DEMO, flux_kraken
            if self.feed is None:
                # [25.12] fluxul unificat, cu cel vechi ca rezervă până la 1 martie 2027; fișierul FLUX_KRAKEN cu „vechi” = numai cel vechi
                self.feed = TickerFeed(WS_URL_DEMO) if self.s.get("kraken_demo") else flux_kraken(
                    lambda: (self._rest_tickers, self._rest_at), self.store.log, config.ROOT / "FLUX_KRAKEN")
            self.feed.set_markets(self.markets)
            self.feed.start()
        self.say(f"{len(self.markets)} piețe urmărite ({sum(m['clasa']=='crypto' for m in self.markets)} crypto, "
                 f"{sum(m['clasa']!='crypto' for m in self.markets)} acțiuni/tradiționale)")

    def _update_one(self, m):
        sym = m["symbol"]
        last = self.store.last_candle_ts(sym)
        since = (last - self.bar_ms) if last else int(time.time() * 1000) - HISTORY_BARS * self.bar_ms
        rows, guard = [], 0
        while guard < 8:
            guard += 1
            chunk = self.ex.ohlcv(sym, self.s["interval"], since, 2000)
            if not chunk:
                break
            rows += chunk
            if len(chunk) < 1900:
                break
            since = chunk[-1][0] + self.bar_ms
        # păstrăm doar barele ÎNCHISE
        now_ms = int(time.time() * 1000) if not self.fast_test else 10 ** 15
        rows = [r for r in rows if r[0] + self.bar_ms <= now_ms]
        self.store.save_candles(sym, rows)
        return len(rows)

    def update_candles(self):
        n = len(self.markets)
        done = 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            for _ in pool.map(lambda m: self._safe(self._update_one, m), self.markets):
                done += 1
                if self.progress["etapa"] == "descarc istoric":
                    self.progress["pct"] = int(100 * done / max(n, 1))

    def _safe(self, fn, *a):
        try:
            return fn(*a)
        except Exception as e:
            return str(e)

    def _istoric_preturi(self, since=None):
        """Separă lecturile mari de scrierile motorului, inclusiv la antrenarea pe tot istoricul."""
        if config.DOAR_SIMULARE and not self.fast_test and str(self.store.path) != ":memory:":
            from .kraken_public_m31 import cadru_local
            return cadru_local(self.store.path, "lumanari", since or 0)
        return self.store.candles(since_ts=since)

    def recent_candles(self, bars=FEATURE_BARS) -> pd.DataFrame:
        since = None
        r = self.store.query("SELECT MAX(ts) FROM candles")
        if r and r[0][0]:
            since = r[0][0] - bars * self.bar_ms
        df = self._istoric_preturi(since)
        syms = {m["symbol"] for m in self.markets}
        return df[df["symbol"].isin(syms)]

    def build_features(self, candles: pd.DataFrame, with_target: bool):
        grid = candles[["symbol", "ts"]]
        live_now = None if with_target else int(time.time() * 1000)  # la decizia de acum: și știrile de după închiderea barei
        nf = self.news.features(grid, self.classes(), self.bar_ms, live_now)
        de_la = int(candles["ts"].min()) - 8 * 86400_000
        if config.DOAR_SIMULARE and not self.fast_test and str(self.store.path) != ":memory:":
            from .kraken_public_m31 import cadru_local
            fund = cadru_local(self.store.path, "finantare", de_la)
        else:
            fund = self.store.df("SELECT symbol, ts, rate FROM funding WHERE ts >= ?", (de_la,))
        harta = []
        macro = None
        if self.store.query("SELECT name FROM sqlite_master WHERE name='macro'"):
            d0 = pd.Timestamp(int(candles["ts"].min()), unit="ms") - pd.Timedelta(days=60)
            macro = self.store.df("SELECT serie, d, val FROM macro WHERE serie IN ('VIXCLS','BAMLH0A0HYM2','DTWEXBGS','DGS10') "
                                  "AND d >= ?", (d0.strftime("%Y-%m-%d"),))
        extra = None
        try:
            extra = self.universe.returns(pd.Index(np.sort(candles["ts"].unique())))
        except Exception:
            extra = None
        df = features.build(candles, self.classes(), self.s["orizont_bare"], nf, with_target, fund, harta, macro, extra)
        if not with_target:
            self.harta = harta
        return df

    # ---------- antrenare ----------
    def train(self, reason=""):
        if not self._train_lock.acquire(blocking=False):
            return
        try:
            self.say(f"Antrenez creierul pe tot istoricul {reason}".strip())
            candles = self._istoric_preturi()
            candles = candles[candles["symbol"].isin({m["symbol"] for m in self.markets})]
            df = self.build_features(candles, True)
            was_valid = self.brain.validated
            res = self.brain.train(df, self.s["orizont_bare"])
            try:
                self.regime_model.fit(df)
                self.regime_model.save(config.DATA_DIR / "regim.pkl")
            except Exception as e:
                self.say(f"Regimurile pieței nu au putut fi învățate: {e}", "warn")
            try:
                self.meta.train(self.s["orizont_bare"])
            except Exception as e:
                self.say(f"Al doilea creier (meta) amânat: {e}", "warn")
            if res.get("ok"):
                best = res["cel_mai_bun"]
                from .brain import eticheta_model
                nume = eticheta_model(res["status"], validat=any(x.get("trece") for x in self.brain.report.values()))
                self.say(f"Creier v{res['versiune']} ({nume}): cel mai bun expert „{best}”, "
                         f"Sharpe {res['sharpe'][best]:.3f}, încredere că nu e noroc {res['dsr'][best]*100:.0f}%")
                if res["validat"] and not was_valid:
                    self.say("AI-ul a trecut testul „nu e noroc” pe date nevăzute.", phone=True)
            else:
                self.say(f"Antrenare amânată: {res.get('motiv')}", "warn")
        except Exception as e:
            self.say(f"Eroare la antrenare: {e}", "error")
            traceback.print_exc()
        finally:
            self._train_lock.release()

    # ---------- memoria lungă: 15 ani ----------
    def study_15y(self, force_train: bool = False):
        lm = self.longmem
        try:
            tickers = lm.tickers_for(self.markets)
            first = not self.store.query("SELECT COUNT(*) FROM daily")[0][0]
            if first:
                self.say(f"Încep studiul pe 15 ani: {len(tickers)} piețe zilnic din 2011 + 8 serii macro (Fed, VIX, dolar, credit)")
            self.longmem_progress = "descarc"
            lm.download_yahoo(tickers, progress=lambda d, n: setattr(self, "longmem_progress", f"descarc {d}/{n}"))
            failed = lm.download_fred()
            if failed:
                have = {r[0] for r in self.store.query("SELECT DISTINCT serie FROM macro")}
                self.say(f"Seriile macro de la Fed nu au putut fi descărcate ({len(failed)}/8, ex. {next(iter(failed.values()))}). "
                         f"Folosesc VIX, dobânda la 10 ani și dolarul din Yahoo; disponibile acum: {', '.join(sorted(have)) or 'niciuna'}.")
            last_tr = self.state.get("istoric15_antrenat", 0)
            if force_train or lm.model is None or time.time() - last_tr > 7 * 86400 or first:
                self.longmem_progress = "învăț"
                rep = lm.train()
                if rep.get("ok"):
                    self.state["istoric15_antrenat"] = time.time(); self._save_state()
                    self.say(f"Studiul pe 15 ani ({rep['ani']}, {rep['piete']} piețe): direcție corectă pe date nevăzute "
                             f"AUC {rep['auc']}, încredere că nu e noroc {rep['ne_noroc_pct']:.0f}%")
                else:
                    self.say(f"Studiul pe 15 ani amânat: {rep.get('motiv')}", "warn")
            lm.refresh_signals(self.markets)
            self.longmem_progress = "gata"
        except Exception as e:
            self.longmem_progress = f"eroare: {e}"
            self.say(f"Studiul pe 15 ani: {e}", "warn")

    # ---------- risc pe zi ----------
    @_serial_portofoliu
    def _risk_gate(self):
        eq = self.broker.equity(self.prices)
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if self.state.get("zi") != today:
            self.state.update({"zi": today, "capital_inceput_zi": eq})
            try:  # [CONT] N2: ora, numerarul și evaluarea pozițiilor + acoperirii în clipa reperului (puntea „Azi” la cent)
                from .contabilitate_reper import fotografiaza
                foto = fotografiaza(self.store, self.broker, self.prices, getattr(self.broker, "mode", self.s["mod"]), today, eq)
                self.state["reper_zi_ts"] = foto["ts"] if foto else int(time.time() * 1000)
                if foto:
                    self.state["reper_zi_detaliu"] = foto
                else:
                    self.state.pop("reper_zi_detaliu", None)
            except Exception:  # noqa: BLE001
                pass
            if self.state.get("pauza_pana_la") and self.state["pauza_pana_la"] <= today:
                self.state["pauza_pana_la"] = None
                self.say("Zi nouă: pauza după stopul zilnic s-a încheiat.")
            self._save_state()
        key = f"maxim_{self.s['mod']}"
        start = self.s["capital_simulare"] if self.s["mod"] == "simulare" else eq
        peak = max(self.state.get(key) or start, eq)
        if peak != self.state.get(key):
            self.state[key] = peak; self._save_state()
        setari = self.s
        if Engine._profil_m15(self):   # [M15 §3] plafonul de poziții al profilului nou: 100 (în memorie; setările proprietarului rămân)
            setari = {**self.s, "max_pozitii": 100}
        return RiskGate(setari, eq, self.state["capital_inceput_zi"] or eq, peak)

    def _spread(self, sym) -> float:
        return float(self.tickers.get(sym, {}).get("spread", 0.0005) or 0.0005)

    def _cost_executie(self, r, sym) -> float:
        """[AI] 8.12 (controlul C3): costul execuției dus-întors, ca fracție din noțional, pentru mărimea pozițiilor noi:
        comision și alunecare pe ambele sensuri + jumătate de spread la intrare și jumătate la ieșire (`cost_pb` din scorul
        economic, același model ca brokerul). Fără scor: 16 pb + spreadul de acum. Mărimea se face pe stop + acest cost,
        ca pierderea reală la stop să fie riscul declarat (înainte: 1,44 × la NATGAS). Numărul intrărilor nu se schimbă."""
        try:
            c = float(r.get("cost_pb")) / 1e4 if r is not None and r.get("cost_pb") is not None else float("nan")
        except (TypeError, ValueError):
            c = float("nan")
        if not (c == c and c > 0):
            c = 2 * (cost.FEE_PB + cost.SLIP_PB) / 1e4 + self._spread(sym)
        return float(min(c, COST_MAX))  # același plafon ca în RiskGate.size, ca `risk_usd` să fie exact pierderea la stop

    @_serial_portofoliu
    def close_all(self, reason):
        for sym in list(self.broker.positions.keys()):
            px = self.prices.get(sym, self.broker.positions[sym]["entry"])
            pnl = self.broker.close(sym, px, reason, spread=self._spread(sym))
            self.say(f"Închis {sym.split('/')[0]} ({reason}): {pnl:+.2f} USD")
        self._close_hedges()

    # ---------- acoperirea cu BTC ----------
    # Testul pe 4,5 luni de date nevăzute: câștigul AI-ului vine din alegerea monedelor față de BTC (alfa),
    # nu din direcția pieței (în medie zero sau negativă). Acoperirea scoate direcția pieței și păstrează alfa:
    # iul–sep -8,6% -> -9,0% (la fel), sep–dec +12% -> +30%, scăderea maximă 9,4% -> 3,4%, cu mai multe tranzacții.
    HEDGE_BAND = 0.25   # reechilibrare doar când acoperirea s-a abătut cu peste 25% (mai puține comisioane)

    def _btc(self):
        return self.leaders().get("crypto")

    def _compute_betas(self, candles):
        btc = self._btc()
        if not btc or candles.empty:
            return
        piv = np.log(candles.pivot_table(index="ts", columns="symbol", values="c").tail(600)).diff()
        if btc not in piv:
            return
        b = piv[btc]
        out = {}
        for sym in piv.columns:
            a = piv[sym]; ok = a.notna() & b.notna()
            var = float(b[ok].var()) if ok.sum() > 100 else 0.0
            out[sym] = float(np.clip(a[ok].cov(b[ok]) / var, 0.3, 2.0)) if var > 0 else 1.0
        self.betas = out

    def hedge_target(self) -> float:
        """Câte unități BTC (+ long / - short) anulează expunerea pozițiilor crypto la mișcarea pieței."""
        btc = self._btc()
        cls = self.classes()
        n = 0.0
        for sym, p in self.broker.positions.items():
            if sym == btc or cls.get(sym, "crypto") != "crypto":
                continue  # BTC însuși nu se acoperă; acțiunile tokenizate nu au un lider lichid pe Kraken
            n -= p["side"] * p["size"] * self.prices.get(sym, p["entry"]) * self.betas.get(sym, 1.0)
        px = self.prices.get(btc)
        return n / px if px else 0.0

    @_serial_portofoliu
    def _hedge(self):
        b = self.broker
        btc = self._btc()
        if not btc or not hasattr(b, "hedges"):
            return
        if b.mode != "simulare" or not self.s.get("acoperire_btc", True):
            self._close_hedges()
            return
        px = self.prices.get(btc)
        if not px:
            return
        tgt = self.hedge_target()
        cur = float(b.hedges.get(btc, {}).get("units", 0.0))
        if abs(tgt) * px < 10:
            tgt = 0.0
        if (tgt == 0.0 and cur != 0.0) or abs(tgt - cur) > self.HEDGE_BAND * max(abs(tgt), abs(cur), 1e-12):
            b.set_hedge(btc, tgt, px, self._spread(btc))

    def _close_hedges(self):
        b = self.broker
        for sym in list(getattr(b, "hedges", {}) or {}):
            b.set_hedge(sym, 0.0, self.prices.get(sym, b.hedges[sym]["entry"]), self._spread(sym))

    def _hedge_book(self) -> dict:
        """Acoperirea ocupă marjă (contează la levierul total), dar nu e o poziție a AI-ului și nu are risc propriu."""
        return {f"acoperire:{s}": {"side": 1 if h["units"] > 0 else -1, "notional": abs(h["units"]) * self.prices.get(s, h["entry"]),
                                   "risk_usd": 0.0} for s, h in (getattr(self.broker, "hedges", {}) or {}).items()}

    # ---------- la fiecare secundă ----------
    def _get_tickers(self) -> dict:
        """Prețuri din fluxul WebSocket când e sănătos (actualizare continuă); altfel REST la fiecare ciclu.
        REST se citește oricum o dată pe minut, ca rezervă și pentru piețele fără mesaje recente.
        [M26 §1] Pe FIECARE pereche câștigă cea mai nouă cotație coerentă (cotatii_m26.alege), nu fluxul peste REST orbește;
        REST se reîmprospătează mai des (15 s) cât timp există perechi cu cotația aleasă mai veche de 30 s."""
        from .cotatii_m26 import alege
        now = time.time()
        if self.feed is not None and self.feed.healthy():
            ws = self.feed.snapshot("motor")
            vechi = sum(1 for x in ws.values() if now - (x.get("ts") or 0) > 30)
            if now - self._rest_at > 60 or (vechi and now - self._rest_at > 15):
                try:
                    self._rest_tickers, self._rest_at = self.ex.tickers(), now
                except Exception:
                    pass
            self.price_source = "WebSocket (flux continuu)"
            out, self.cotatii_contor = alege(self._rest_tickers, ws, now, round(now - self.feed.last_msg, 2))
            return out
        self.price_source = "REST (rezervă)" if self.feed is not None else "REST"
        self._rest_tickers, self._rest_at = self.ex.tickers(), now
        out, self.cotatii_contor = alege(self._rest_tickers, {}, now, None)
        return out

    def _raport_lacat(self):
        """Ținerile lungi ale lacătului bazei de date (≥ 2 s), cel mult o linie pe minut în jurnal: unde și cât."""
        lk = getattr(self.store, "_lock", None)
        if not hasattr(lk, "lungi") or time.time() - getattr(self, "_lacat_la", 0.0) < 60:
            return
        self._lacat_la = time.time()
        ult = getattr(self, "_lacat_ult", 0.0)
        noi = [x for x in list(lk.lungi) if x[0] > ult]
        if not noi:
            return
        self._lacat_ult = max(x[0] for x in noi)
        pe_loc = {}
        for _, d, loc in noi:
            n, s, m = pe_loc.get(loc, (0, 0.0, 0.0))
            pe_loc[loc] = (n + 1, s + d, max(m, d))
        top = sorted(pe_loc.items(), key=lambda kv: -kv[1][1])[:3]
        self.store.log("Baza de date ținută ocupată: " + "; ".join(f"{loc} ×{n}, max {m:.1f} s" for loc, (n, s, m) in top), "warn")

    def _porneste_control(self):
        """Un singur controlor al simulării. Analiza și descărcările au alte fire."""
        if self.fast_test or not config.DOAR_SIMULARE or self.s.get("mod") != "simulare":
            return
        from .contabilitate_fir import FirSecundar
        from .contabilitate_performanta import instaleaza
        with self._portofoliu_lock:
            if self._fir_control is not None and self._fir_control.is_alive():
                return
            instaleaza(self)
            if not hasattr(self, "_masurari") and hasattr(self.store,"path") and str(self.store.path) != ":memory:":
                from queue import Queue
                self._masurari = Queue(maxsize=2880)
                from collections import deque
                self._mutari_stop = deque()
                from .alocare_m32 import actualizeaza
                self._raport_m32 = None
                threading.Thread(target=actualizeaza, args=(self,), daemon=True, name="portofoliu-m32").start()
                if hasattr(self.store, "goleste_jurnal_simulare"):
                    from collections import deque
                    self.store._jurnal_simulare = deque(maxlen=4096)
                threading.Thread(target=self._arhiveaza_masurari, daemon=True, name="arhivare-control").start()
            self._rezerva = FirSecundar("rezerva-control", lambda: self.ex.tickers(), 12.)
            self._fir_control = threading.Thread(target=self._control_continuu, daemon=True, name="control-pozitii")
            self._fir_control.start()

    def _control_continuu(self, interval=2.):
        from collections import deque
        intervale = deque(maxlen=150)
        precedent = None
        erori = 0
        while not self._stop.is_set():
            start = time.monotonic()
            try:
                self.tick()
                final = time.monotonic()
                if precedent is not None:
                    intervale.append(final - precedent)
                precedent = final
                self._ultim_control = final
                self._control_gata.set()
                self.control = dict(self.control, ts=time.time(), eroare=None, cauza=None, erori=erori,
                                    cicluri=self.control.get("cicluri", 0) + 1,
                                    mutari_in_asteptare=len(getattr(self,"_mutari_stop",())),
                                    record_s=round(max(self.control.get("record_s", 0.), intervale[-1] if intervale else 0.),3),
                                    masurari_in_asteptare=(self._masurari.qsize() + int(getattr(self,"_punct_in_lucru",None) is not None)
                                                          if hasattr(self,"_masurari") else 0),
                                    reincercari_masurare=getattr(self,"_reincercari_masurare",0),
                                    eroare_masurare=getattr(self,"_eroare_masurare",None),
                                    maxim_s=round(max(intervale), 3) if intervale else None,
                                    p95_s=round(sorted(intervale)[math.ceil(.95 * len(intervale))-1], 3) if intervale else None)
            except Exception as exc:
                erori += 1
                self.control = dict(self.control, incercare=time.time(), eroare=type(exc).__name__, erori=erori,
                                    rezerva_terminata=getattr(self, "_rezerva_terminata", None),
                                    cauza=getattr(exc, "sqlite_errorname", None))
            # Nicio rafală de recuperare după o întârziere.
            self._stop.wait(max(.05, interval - (time.monotonic() - start)))

    def _cotatii_control(self):
        """Fără rețea sincronă. Folosim și perechile WS valide în timpul unei reconectări parțiale."""
        from .cotatii_m26 import alege
        now = time.time()
        ws = self.feed.snapshot("motor") if self.feed is not None else {}
        for ok, raspuns, durata, la in self._rezerva.pas():
            # Și un refuz de la furnizor arată că cererea s-a întors. Nu-i validăm prețul.
            self._rezerva_terminata = la
            if ok and raspuns:
                self._rest_tickers, self._rest_at = raspuns, la - durata
        def recente(sursa, rezerva=0.):
            return {k:v for k, v in sursa.items()
                    if -5 <= now - (v.get("ts_primit") or v.get("ts") or rezerva) <= 30}
        out, self.cotatii_contor = alege(recente(self._rest_tickers, self._rest_at), recente(ws), now,
                                          round(now - self.feed.last_msg, 2) if self.feed is not None else None)
        self.price_source = "WebSocket + REST" if self.cotatii_contor["ws"] else "REST (rezervă)"
        return out

    def _control_actual(self):
        return (not getattr(self, "_fir_control", None) or
                (self._fir_control.is_alive() and not self.control.get("eroare") and not getattr(self,"_hedge_amanat",False) and
                 time.monotonic() - getattr(self, "_ultim_control", -1e9) < 12))

    def _auxiliare_tick(self):
        try:
            self._raport_lacat()
        except Exception:
            pass
        if self._profil_m15() and time.time() - getattr(self, "_m17_tick_la", 0.0) >= 60:
            self._m17_tick_la = time.time()
            try:   # [M17] stopurile de siguranță ale portofoliilor paralele, între bare
                from . import politici_m17 as pm17
                pm17.pas_tick(self._m17_con(), self.tickers, int(time.time() * 1000))
            except Exception as ex:  # noqa: BLE001
                if not getattr(self, "_m17_tick_err", False):
                    self._m17_tick_err = True
                    self.store.log(f"Portofoliile M17 (stopuri): {ex}", "warn")
        try:  # agentul de execuție: cotațiile ulterioare deciziilor, ordinele pasive, maturizarea (numai măsură, nu ordine)
            if self.s.get("mod") == "simulare":
                from . import agent_executie
                # [24.12] la fiecare trecere a buclei: cât scrie altcineva în bază, așteaptă fără să țină lacătul stopurilor
                cotatii = self.tickers
                pas_agent = self.store.scrie(lambda c: agent_executie.pas(c, cotatii))
                # Istoricul se citește înaintea selecției, în afara ambelor încuietori.
                # După o eroare păstrăm ultima sinteză completă și reluăm citirea.
                if config.DOAR_SIMULARE and getattr(self, "_fir_control", None):
                    if pas_agent["maturizate"] or pas_agent["expirate"]:
                        self._refa_sinteza = True
                    if (getattr(self, "_refa_sinteza", True) or
                            self._sinteza_agent[0] > time.time()*1000):
                        self._sinteza_agent = agent_executie.citeste_sinteza(self.store.path)
                        self._refa_sinteza = False
                        la, grupe = self._sinteza_agent
                        self.stare_sinteza = dict(ts=la/1000, cazuri=grupe.get("toate", [0])[0], stare="actuală")
        except Exception as e:  # măsura nu are voie să oprească bucla
            self._refa_sinteza = True
            self.stare_sinteza = dict(getattr(self, "stare_sinteza", {}), stare="reîncercare")
            if not getattr(self, "_agent_err", None):
                self._agent_err = True
                self.store.log(f"Agentul de execuție: {e}", "warn")
        self._catalog_kraken()

    def tick(self):
        separat = getattr(self, "_fir_control", None) is not None
        cotatii = self._cotatii_control() if separat else self._get_tickers()
        if not separat:
            self.tickers = cotatii
            self.prices = {s: t["last"] for s, t in cotatii.items()}
            self._auxiliare_tick()
        self._controleaza(cotatii, separat)

    @_serial_portofoliu
    def _controleaza(self, cotatii, separat):
        if separat:
            if self.s.get("mod") != "simulare" or self.broker is not self.paper:
                raise RuntimeError("control rezervat simulării")
            acum = time.time()
            cotatii = {k:v for k,v in cotatii.items()
                        if -5 <= acum - (v.get("ts_primit") or v.get("ts") or self._rest_at) <= 30}
            lipsa = (set(self.paper.positions) | set(self.paper.hedges)) - cotatii.keys()
            self.control = dict(self.control, pozitii=len(self.paper.positions), lipsa=len(lipsa), cotatii=len(cotatii))
            if not cotatii:
                raise CotatiiInsuficiente("fără cotații recente")
            self.tickers = cotatii
            self.prices = {s: t["last"] for s, t in cotatii.items()}
            self._control_gata.set()
        b = self.broker
        closed_any = False
        if b.mode == "simulare":
            asteapta = 0
            for sym, p in list(b.positions.items()):
                px = self.prices.get(sym)
                if px is None:
                    continue
                side = p["side"]
                if (side > 0 and px <= p["stop"]) or (side < 0 and px >= p["stop"]) or (separat and p.get("stop_de_executat")):
                    if separat and hasattr(getattr(self,"store",None),"incearca_stop_simulat"):
                        if asteapta or not self.store.incearca_stop_simulat(lambda: self._stop_atins(sym, p, px)):
                            # Reîncercăm și dacă prețul a revenit. Folosim numai o cotație proaspătă.
                            if not p.get("stop_de_executat"):
                                p["stop_de_executat"] = int(time.time()*1000)
                                self.paper._persist()
                            asteapta += 1
                            continue
                    else:
                        self._stop_atins(sym, p, px)
                    closed_any = True
                    continue
                self._trail(sym, p, px)
            if separat:
                self.control = dict(self.control,stopuri_in_asteptare=sum(bool(p.get("stop_de_executat")) for p in b.positions.values()))
                if asteapta:
                    if closed_any:
                        self._inlocuire.set()
                        self._hedge_amanat = True
                    exc = sqlite3.OperationalError("stop simulat în așteptarea scrierii")
                    exc.sqlite_errorname = "SQLITE_BUSY"
                    raise exc
        else:
            self._reconcile_live()
            for sym, p in list(b.positions.items()):
                px = self.prices.get(sym)
                if px is not None:
                    self._trail(sym, p, px)
        if separat and lipsa:
            # Au fost controlate doar piețele cu preț actual. Nu marcăm un control integral.
            if closed_any:
                self._inlocuire.set()
                self._hedge_amanat = True
            raise CotatiiInsuficiente("acoperire incompletă")
        if closed_any or getattr(self, "_hedge_amanat", False):
            if separat and hasattr(getattr(self,"store",None),"incearca_stop_simulat"):
                self._hedge_amanat = not self.store.incearca_stop_simulat(self._hedge)
                self.control = dict(self.control, acoperire_in_asteptare=self._hedge_amanat)
            else:
                self._hedge()
                self._hedge_amanat = False
        gate = self._risk_gate()
        if gate.total_breached() and not self.state.get("oprit_total"):
            self.close_all("pierdere totală maximă atinsă")
            self.state["oprit_total"] = True; self._save_state()
            config.save({"pornit": False}); self.s = config.load()
            self.say(f"STOP TOTAL: contul a scăzut cu {self.s['stop_total_pct']}% față de maximul atins. "
                     "Robotul s-a oprit și așteaptă rearmarea ta.", "error", phone=True)
        elif gate.daily_breached() and not self.state.get("pauza_pana_la"):
            self.close_all("stop zilnic")
            self.state["pauza_pana_la"] = (datetime.now(timezone.utc) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            self._save_state()
            self.say(f"Stop zilnic de {self.s['stop_zilnic_pct']}% atins: pauză până mâine.", "warn")
        if closed_any and separat:
            self._inlocuire.set()
        if closed_any and not separat and not getattr(self, "_protectie_intermediara", False) and self._profil_m15() and self.s.get("pornit") and not self.state.get("oprit_total") \
                and not self.state.get("pauza_pana_la"):
            self._coordonator_dupa_iesire()   # [M15 §3] o închidere declanșează imediat căutarea înlocuitorului
        now = int(time.time())
        if now // 60 != getattr(self, "_equity_minut", None):  # [CONT] A8: un rând în fiecare minut (înainte: doar dacă
            self._equity_minut = now // 60                       # bucla nimerea primele 3 s; 59 din 1.180 de minute lipseau)
            punct = (now // 60 * 60, self.s["mod"], gate.equity)
            if separat and hasattr(self, "_masurari"):
                from queue import Full
                try:
                    self._masurari.put_nowait(punct)
                except Full:
                    self._eroare_masurare = "Coada de măsurări este plină"
                    self._equity_minut = None
            else:
                self.store.execute("INSERT OR REPLACE INTO equity VALUES (?,?,?)", punct)

    def _stop_atins(self, sym, p, px):
        """[M15 §5.1] Închiderea pe stop cu eticheta din NETUL COMPLET (registrul), nu din semnul stop − intrare: un stop peste
        intrare poate lăsa o pierdere după spread, alunecare și comisioanele ambelor laturi. „Profit securizat” numai când
        netul complet e pozitiv; orice net ≤ 0 intră în reanaliza automată (company/reanaliza.py, din pasul periodic)."""
        b = self.broker
        side = p["side"]
        fill = min(px, p["stop"]) if side > 0 else max(px, p["stop"])  # la un salt de preț, stopul se execută mai prost
        sp = self._spread(sym)
        est = b.estimeaza_net_inchidere(sym, fill, sp)
        tid = p.get("trade_id")
        if p.get("bara_ts") is not None and getattr(self, "_coord", None) is not None:
            self._coord.exclude_dupa_stop(sym, p)   # [M15 §3.6] după stop, aceeași predicție nu mai reintră
        stop_v = float(p["stop"])
        pnl = b.close(sym, fill, "stop de protecție a profitului" if (est or 0) > 0 else "stop-loss", spread=sp)
        try:   # [M24 A] declanșarea: prețul observat, ora lui, stopul, prețul de referință al execuției, cotația, întârzierea
            from .stop_m24 import inregistreaza
            t = self.tickers.get(sym) or {}
            tq = int(float(t["ts"]) * 1000) if t.get("ts") else None
            ex = self.store.query("SELECT pret_executie FROM executii WHERE trade_id = ? AND faza = 'iesire' ORDER BY ts DESC LIMIT 1", (tid,))
            acum = int(time.time() * 1000)
            inregistreaza(self.store, b.mode, tid, sym, "declansare", stop_inainte=stop_v, stop_dupa=stop_v,
                          motiv="salt peste stop" if fill != stop_v else "atins", pret_observat=float(px), ts_pret=tq,
                          pret_referinta=float(fill), bid=t.get("bid"), ask=t.get("ask"),
                          pret_executie=float(ex[0][0]) if ex else None, intarziere_ms=(acum - tq) if tq else None)
        except Exception:  # noqa: BLE001
            pass
        net = None
        try:
            from .net_complet import net_tranzactie
            with self.store._lock:
                n = net_tranzactie(self.store.conn, tid, b.mode)
            net = float(n["net"]) if n["stare"] == "complet" else None
        except Exception:  # noqa: BLE001
            pass
        if net is None:
            self.say(f"Stop atins la {sym.split('/')[0]}: {pnl:+.2f} USD la ieșire (netul complet: în reconciliere)")
        elif net > 0:
            self.say(f"Profit securizat la {sym.split('/')[0]}: net complet {net:+.2f} USD")
        else:
            self.say(f"Stop atins la {sym.split('/')[0]}: net complet {net:+.2f} USD (ieșirea întoarce {pnl:+.2f}; "
                     "comisionul de intrare și finanțarea incluse) — trimis la reanaliză")
        return net

    def _trail(self, sym, p, px):
        side = p["side"]
        sd = abs(p["entry"] - p.get("stop0", p["stop"])) / p["entry"] if p.get("stop0") else None
        if sd is None:
            p["stop0"] = p["stop"]
            sd = abs(p["entry"] - p["stop"]) / p["entry"]
        best = max(p["best"], px) if side > 0 else min(p["best"], px)
        p["best"] = best
        gain = side * (best - p["entry"]) / p["entry"]
        new_stop = p["stop"]
        p.setdefault("risc0", float(p.get("risk_usd") or 0))
        if self._profil_m15() and self._protectie_castig(sym, p, px):
            return
        if gain >= sd:  # după un câștig egal cu riscul: stopul trece pe zero pierdere, apoi urmărește prețul
            trail = best * (1 - side * float(self.s.get("urmarire_k", 1.5)) * sd)
            be = p["entry"]
            if self._profil_m15():
                # [M15 §5.3] „zero pierdere” înseamnă NET: prețul de intrare lasă o pierdere după comisioanele ambelor laturi,
                # jumătate de spread și alunecare. Pragul de echilibru net se folosește numai dacă prețul curent e peste el cu
                # o rezervă de latență (0,1%); altfel stopul rămâne unde era (nu se mută pe un preț care ar pierde la execuție).
                hs = self._spread(sym) / 2
                be_net = p["entry"] * (1 + side * (2 * 0.0005 + hs + 0.0003))
                be = be_net if side * (px - be_net) > px * 0.001 else p["stop"]
            new_stop = max(p["stop"], be, trail) if side > 0 else min(p["stop"], be, trail)
        if new_stop != p["stop"]:
            vechi = p["stop"]
            self.broker.update_stop(sym, new_stop)
            try:   # [M24 A] mutarea stopului, după aplicare (protecția nu așteaptă jurnalul)
                from .stop_m24 import inregistreaza
                t = self.tickers.get(sym) or {}
                args = (self.broker.mode, p.get("trade_id"), sym, "mutare")
                kw = dict(stop_inainte=float(vechi), stop_dupa=float(new_stop), ts=int(time.time()*1000),
                          motiv="urmărire" if gain >= sd else "zero pierdere", pret_observat=float(px),
                          ts_pret=int(float(t["ts"]) * 1000) if t.get("ts") else None, bid=t.get("bid"), ask=t.get("ask"))
                if getattr(self,"_fir_control",None) and self.broker is self.paper and hasattr(self,"_mutari_stop"):
                    self._mutari_stop.append((args,kw))
                else:
                    inregistreaza(self.store,*args,**kw)
            except Exception:  # noqa: BLE001
                pass

    def _catalog_kraken(self, motiv="interval"):
        """[M15 §2] Un singur colector al catalogului public Kraken (Spot + Derivatives): la pornire, la reconectare și apoi la
        15 minute, într-un fir separat, cu conexiunea lui la bază. Nu rulează în teste (fără rețea) și nu atinge contul."""
        if self.fast_test or getattr(self, "_catalog_ruleaza", False):
            return
        if motiv == "interval" and time.time() - getattr(self, "_catalog_t", 0) < 15 * 60:
            return
        self._catalog_t = time.time()
        self._catalog_ruleaza = True

        def lucreaza():
            import sqlite3
            try:
                from . import catalog_kraken
                con = sqlite3.connect(self.store.path, timeout=60)
                try:
                    ids = {m.get("id") for m in (self.markets or []) if m.get("id")}
                    r = catalog_kraken.actualizeaza(con, catalog_kraken.kp.descopera(country="RO"), analizate=ids)
                    self.store.log(f"Catalogul Kraken: versiunea {r['versiune']} ({'completă' if r['complet'] else 'parțială'}), "
                                   f"{r['acoperire']['total']} chei, {r['noi']} noi, {r['delistate_confirmate']} delistări confirmate")
                finally:
                    con.close()
            except Exception as e:  # noqa: BLE001
                self.store.log(f"Catalogul Kraken: {e}", "warn")
            finally:
                self._catalog_ruleaza = False
        threading.Thread(target=lucreaza, daemon=True, name="catalog_kraken").start()

    # ---------------------------------------------------------------- mandatul 16
    def _expunere_bruta(self) -> float:
        """Expunerea brută la prețurile CURENTE: toate pozițiile + acoperirile (nu noționalul de la intrare)."""
        b = self.broker
        g = sum(abs(float(p["size"])) * float(self.prices.get(s, p["entry"])) for s, p in b.positions.items())
        g += sum(abs(float(h["units"])) * float(self.prices.get(s, h["entry"])) for s, h in (getattr(b, "hedges", {}) or {}).items())
        return g + sum(float(x.get("notional") or 0) for x in (self.external or {}).values())

    def _max_adaugare(self, sym, px) -> float:
        """[M16 §1B] Cantitatea maximă care mai încape la `sym`: plafonul brut DUPĂ execuție, pe capitalul proiectat după
        comisionul și costul ordinului (levier_global × capital), la prețurile de acum."""
        from .broker import FEE_RATE, SLIPPAGE
        eq = float(self.broker.equity(self.prices))
        lev = float(self.s.get("levier_global", 1))
        c = float(FEE_RATE) + float(SLIPPAGE) + self._spread(sym) / 2
        # (expunere + q·px) ≤ lev · (eq − q·px·c)  →  q ≤ (lev·eq − expunere) / (px · (1 + lev·c))
        q = (lev * eq - self._expunere_bruta()) / (float(px) * (1 + lev * c))
        return max(0.0, q)

    def planifica_pozitie(self, sym, target_qty, snapshot_id, reason_id) -> dict:
        """[M16 §7] Comanda internă unică: ținta e cantitatea ABSOLUTĂ pe sensul curent; ordinul = diferența față de cantitatea
        efectivă. Fotografia (versiunea poziției) depășită = respinsă; trecerea prin zero e imposibilă; o intenție cu aceeași cheie
        nu se execută de două ori. Numai simulare (adaptorul de simulare are reducerea parțială)."""
        b = self.broker
        if not self._profil_m15():
            return {"refuz": "mecanismul rulează numai în simulare (profilul M15)"}
        p = b.positions.get(sym)
        if p is None:
            return {"refuz": "poziția nu mai există"}
        if int(p.get("ver", 0)) != int(snapshot_id):
            return {"refuz": f"fotografie depășită (v{snapshot_id} ≠ v{p.get('ver', 0)})"}
        q0 = float(p["size"])
        tinta = max(0.0, float(target_qty))
        from . import reevaluare_m16 as rm
        cheie = f"{p.get('trade_id')}:{snapshot_id}:{reason_id}"
        with self.store._lock:
            rm.migreaza(self.store.conn)
            cur = self.store.conn.execute("INSERT OR IGNORE INTO m16_intentii VALUES (?,?,?,?,?,?,?)",
                                          (cheie, int(time.time() * 1000), p.get("trade_id"), q0, tinta, "rezervat", reason_id))
            self.store.conn.commit()
        if cur.rowcount == 0:
            return {"refuz": "intenție deja procesată (duplicat)"}
        px = self.prices.get(sym, p["entry"])
        sp = self._spread(sym)
        rez = {"cantitate_inainte": q0, "tinta": tinta}
        if tinta <= 1e-12:
            b.close(sym, px, f"închisă de reevaluare ({reason_id})", spread=sp)
            rez["executat"] = "inchis"
        elif tinta < q0:
            x = b.reduce(sym, q0 - tinta, px, reason_id, spread=sp)
            rez["executat"] = "redus" if x else "refuzat"
        elif tinta > q0:
            d = min(tinta - q0, self._max_adaugare(sym, px))
            if getattr(self, "_coord", None) is not None:      # [M17 §2B] bugetul global al portofoliului și plafonul pe poziție
                d = min(d, self._coord.max_adaugare_risc(p, px, sp))
            # protecția trebuie să rămână validă și pe prețul mediu NOU (cu costurile tuturor loturilor): altfel pasul se micșorează
            k = 2 * 0.0005 + sp / 2 + 0.0003
            sens, e0, st = int(p["side"]), float(p["entry"]), float(p["stop"])
            A = st / (1 + sens * k)                         # prețul mediu maxim (long) / minim (short) care păstrează protecția netă
            if sens * (A - e0) < 0:
                d = 0.0
            elif sens * (px - A) > 0:
                d = min(d, q0 * sens * (A - e0) / (sens * (px - A)))
            if d <= 0:
                rez["executat"] = "refuzat: plafonul brut după execuție"
            else:
                dist = abs(px - p["stop"])
                okk = b.add(sym, d, px, d * dist, spread=sp)
                if okk:
                    p["ver"] = int(p.get("ver", 0)) + 1
                rez["executat"] = "marit" if okk else "refuzat"
                rez["adaugat"] = d if okk else 0.0
        else:
            rez["executat"] = "nimic"
        with self.store._lock:
            self.store.conn.execute("UPDATE m16_intentii SET stare = ? WHERE cheie = ?", (rez["executat"], cheie))
            self.store.conn.commit()
        return rez

    def _reevalueaza(self, decided, candles, sursa: str) -> dict:
        """[M16 §2–5] Fiecare poziție deschisă (inclusiv învățarea): ΔU pentru mărește / redu / închide față de păstrare, pe
        scenariile pieței pe orizont; o singură acțiune confirmată pe poziție și pe ciclu; episodul se scrie și la PĂSTREAZĂ.
        Întâi: dacă piața însăși a împins expunerea brută peste plafon, majorările se blochează și se reduce riscul."""
        from . import reevaluare_m16 as rm
        b = self.broker
        s = self.s
        H = int(s.get("orizont_bare", 6))
        dmap = decided.set_index("symbol") if decided is not None and len(decided) else None
        eq = float(b.equity(self.prices))
        cap = float(s.get("levier_global", 1)) * eq
        brut = self._expunere_bruta()
        out = {"pozitii": len(b.positions), "actiuni": {}, "peste_plafon": brut > cap}
        if brut > cap and b.positions:
            sym = max(b.positions, key=lambda k: abs(b.positions[k]["size"]) * self.prices.get(k, b.positions[k]["entry"]))
            p = b.positions[sym]
            px = self.prices.get(sym, p["entry"])
            exces_q = min(float(p["size"]) * 0.999, (brut - cap) / px * 1.01)
            r = self.planifica_pozitie(sym, float(p["size"]) - exces_q, int(p.get("ver", 0)), f"plafon-brut:{int(time.time() // 60)}")
            with self.store._lock:
                rm.inregistreaza(self.store.conn, p.get("trade_id"), sym, p.get("ver"), "plafon", "reduce", float(p["size"]) + exces_q,
                                 float(p["size"]), px, {"brut": brut, "plafon": cap}, f"piața a împins expunerea peste plafon: {r}")
            out["actiuni"]["reduce_plafon"] = 1
        if dmap is None:
            return out
        for sym, p in list(b.positions.items()):
            if sym not in dmap.index:
                continue
            r = dmap.loc[sym]
            sens = int(p["side"])
            px = float(self.prices.get(sym, p["entry"]))
            # M17. Un scor de poziție SHORT pozitiv presupune o derivă negativă a pieței.
            e_net = r.get("e_long_pb" if sens > 0 else "e_short_pb")
            sp = self._spread(sym)
            cost_lat = 0.0005 + 0.0003 + sp / 2
            c = candles[candles["symbol"] == sym]["c"].to_numpy(float) if candles is not None and len(candles) else np.array([])
            rets = np.log(c[H::H] / c[:-H:H][: len(c[H::H])]) if c.size > 4 * H else np.array([])
            vol = float(r.get("vol24") or 0) * math.sqrt(H) or None
            funding = float((self.tickers.get(sym) or {}).get("funding") or 0.0)
            ore = H * self.bar_ms / 3_600_000           # M17: finanțarea e pe oră; orizontul în bare → timp fizic
            rata_scor = r.get("funding_scor_ora", funding)
            ore_scor = r.get("ore_scor", ore)
            try:
                ore_scor = float(ore_scor) if np.isfinite(float(ore_scor)) else ore
            except (TypeError, ValueError):
                ore_scor = ore
            # mu se recuperează cu rata și orizontul din fotografia scorului; finanțarea prospectivă (rata de acum) o aplică
            # evalueaza o singură dată
            sc = rm.scenarii_din_scor(rets, vol, sens, e_net, r.get("cost_pb"), rata_scor, ore_scor)
            ev = rm.evalueaza(sens, float(p["size"]), px, sc, cost_lat, funding, ore)
            be_net = p["entry"] * (1 + sens * (2 * 0.0005 + sp / 2 + 0.0003))
            protejata = sens * (p["stop"] - be_net) >= 0
            dovada = f"{sursa}:{int(r.get('ts') or 0)}"
            noua = dovada != p.get("dovada_marire")
            t = self.tickers.get(sym) or {}
            valide = bool(t.get("bid") and t.get("ask")) or bool(t.get("cotatie_bilaterala"))
            plafon_ok = self._max_adaugare(sym, px) >= ev.get("pasi", {}).get("mareste", 0) if ev.get("valid") else False
            act, motiv = rm.decide(ev, protejata_net=protejata, pe_pierdere=sens * (px - p["entry"]) < 0, dovada_noua=noua,
                                   date_valide=valide, plafon_ok=plafon_ok and not out["peste_plafon"],
                                   ultima_reducere_pb=p.get("reducere_pb"))
            q0 = float(p["size"])
            tinta = {"pastreaza": q0, "mareste": q0 + ev.get("pasi", {}).get("mareste", 0.0), "reduce": q0 - ev.get("pasi", {}).get("reduce", 0.0),
                     "inchide": 0.0}[act]
            rez = None
            if act != "pastreaza":
                rez = self.planifica_pozitie(sym, tinta, int(p.get("ver", 0)), f"{act}:{dovada}")
                if act == "mareste" and rez.get("executat") == "marit" and sym in b.positions:
                    b.positions[sym]["dovada_marire"] = dovada
                if act == "reduce" and rez.get("executat") == "redus" and sym in b.positions:
                    b.positions[sym]["reducere_pb"] = ev["continuare_vs_lichidare"]["medie_pb"]
            with self.store._lock:
                rm.inregistreaza(self.store.conn, p.get("trade_id"), sym, p.get("ver"), dovada, act, q0, tinta, px,
                                 {k: ev.get(k) for k in ("valid", "U", "mareste", "reduce", "inchide")}, motiv + (f" | {rez}" if rez else ""))
            out["actiuni"][act] = out["actiuni"].get(act, 0) + 1
        return out

    def _profil_m15(self) -> bool:
        """Profilul nou (mandatul 15) rulează NUMAI în simulare locală, cu brokerul fictiv; în orice alt mod: oprit complet."""
        return (self.s.get("mod") == "simulare" and getattr(self, "broker", None) is getattr(self, "paper", object())
                and bool(self.s.get("profil_m15", False)))

    def _protectie_castig(self, sym, p, px) -> bool:
        """[M15 §5.2.6] Remediul validat de reanaliză (company/reanaliza.py), aplicat automat numai când e ACTIV: după ce netul
        realizabil a atins k·R, o retragere de x% din maximul net VĂZUT PÂNĂ ACUM închide poziția (fără privire în viitor).
        Fiecare declanșare se înregistrează ca lecție folosită, cu decizia schimbată, pentru măsurarea efectului."""
        now = time.time()
        if now - getattr(self, "_rean_param_t", 0) > 300:
            self._rean_param_t = now
            try:
                from .company import reanaliza
                citire = self.store.conexiune_citire() if hasattr(self.store, "conexiune_citire") else None
                if citire is not None:
                    self._rean_param = reanaliza.parametri_activi(citire)
                else:
                    with self.store._lock:
                        self._rean_param = reanaliza.parametri_activi(self.store.conn)
            except Exception:  # noqa: BLE001
                self._rean_param = {}
        prm = (getattr(self, "_rean_param", None) or {}).get("protectie_castig")
        R = float(p.get("risc0") or 0)
        if not prm or R <= 0 or p["side"] * (px - p["entry"]) <= 0:
            return False
        cfg, rid = prm
        net = self.broker.estimeaza_net_inchidere(sym, px, self._spread(sym))
        if net is None:
            return False
        p["net_max"] = max(float(p.get("net_max", net)), net)
        if p["net_max"] >= float(cfg["activare_R"]) * R and 0 < net <= (1 - float(cfg["retragere"])) * p["net_max"]:
            tid = p.get("trade_id")
            self.broker.close(sym, px, f"protecția câștigului (lecția {rid})", spread=self._spread(sym))
            try:
                from .company import reanaliza
                with self.store._lock:
                    reanaliza.lectie_folosita(self.store.conn, tid, rid,
                                              f"ieșire la net {net:+.2f} USD după maximul {p['net_max']:+.2f} (≥ {cfg['activare_R']}R)", net)
            except Exception:  # noqa: BLE001
                pass
            self.say(f"Câștig protejat la {sym.split('/')[0]}: net {net:+.2f} USD (maximul fusese {p['net_max']:+.2f})")
            return True
        return False

    def _reconcile_live(self, force=False):
        """Compară pozițiile de pe Kraken cu cele din aplicație. Până la prima reușită, intrările sunt blocate."""
        if not force and self._live_ok and int(time.time()) % 30 >= 3:
            return
        try:
            on_ex = {p["symbol"]: p for p in self.ex.positions() if float(p.get("contracts") or 0) != 0}
        except Exception as e:
            if not self._live_ok:
                self.funnel = {"blocat": f"aștept verificarea pozițiilor de pe Kraken ({e})"}
            return
        for sym in list(self.live.positions.keys()) if self.live else []:
            if sym not in on_ex:
                pnl = PaperBroker.close(self.live, sym, self.prices.get(sym, self.live.positions[sym]["stop"]), "stop pe bursă")
                self.say(f"Poziția {sym.split('/')[0]} închisă de stopul de pe bursă ({pnl:+.2f} USD)")
        ext = {}
        for sym, p in on_ex.items():
            if not self.live or sym not in self.live.positions:
                px = float(p.get("markPrice") or self.prices.get(sym) or 0)
                ext[sym] = {"side": 1 if p.get("side") == "long" else -1, "notional": abs(float(p.get("contracts") or 0)) * px,
                            "risk_usd": abs(float(p.get("contracts") or 0)) * px * 0.03}
        if set(ext) != set(self.external):
            if ext:
                self.say(f"Pe Kraken există {len(ext)} poziții deschise în afara aplicației: le număr la risc, nu le modific.", "warn")
        self.external = ext
        if not self._live_ok:
            self._live_ok = True
            self.say("Poziții verificate cu Kraken: intrările sunt deblocate.")

    # ---------- la fiecare bară nouă ----------
    def _verifica_intre_etape(self):
        """Reverifică prețurile și stopurile pe același fir, fără reintrare în timpul deciziei."""
        if (getattr(self, "_fir_control", None) is not None or not config.DOAR_SIMULARE
                or self.fast_test or self.s.get("mod") != "simulare"
                or not hasattr(self, "_ultim_control") or time.monotonic()-self._ultim_control < 12):
            return
        self._protectie_intermediara = True
        try:
            self.s = config.load()
            self.tick()
            self._ultim_control = time.monotonic()
        finally:
            self._protectie_intermediara = False

    def on_bar(self):
        self.s = config.load()
        if getattr(self, "_lumanari_descarcate", False):  # [CONT] A8 pasul 3: descărcate deja în firul lor, iar bucla
            self._lumanari_descarcate = False             # a verificat stopurile între timp
        else:
            self.update_candles()
        candles = self.recent_candles()
        if candles.empty:
            return
        # rata de funding cunoscută la închiderea barei se scrie ÎNAINTE de decizie, cu aceeași etichetă (bară + 1 h) pe
        # care o vede antrenarea. Înainte se scria după decizie: decizia vedea rata de acum o oră, antrenarea pe cea
        # nouă (testul de reluare, 8.12: 79 din 100 de momente identice; revenire/maeștri/ml diferă până la 0,24)
        try:
            self._record_funding(int(candles["ts"].max()))
        except Exception as e:
            self.store.log(f"Rata de funding a barei nu a putut fi înregistrată: {e}", "warn")
        self._verifica_intre_etape()
        df = self.build_features(candles, with_target=False)
        self._verifica_intre_etape()
        rows = features.latest_rows(df).dropna(subset=["vol24"])
        newest = rows["ts"].max()
        rows = rows[rows["ts"] >= newest - self.bar_ms]  # doar piețe cu date la zi
        # mandatul 11 §2: lista completă (ordonată după lichiditate); serviciul de pe placă le prezice pe toate, iar calea veche,
        # în proces (fără placă), rămâne plafonată la 30 cu amânarea vizibilă în ciclul de decizie
        top = rows.assign(liq=rows["symbol"].map(lambda s: self.tickers.get(s, {}).get("vol24", 0))) \
                  .sort_values("liq", ascending=False)["symbol"].tolist()
        ks = self._kronos_async(candles, top)
        # după o repornire, semnalele studiului pe 15 ani (umbra „15 ani” și stresul pieței) veneau abia la sfârșitul
        # descărcării Yahoo/Fed (~6 min); o bară închisă între timp se decidea fără ele (8.12 06:00 UTC, repornire la
        # 06:57: 0 din 178 de predicții „istoric”, stresul necontat în mărimea pozițiilor). Modelul e deja încărcat din
        # memorie_lunga.pkl, iar zilele sunt în `daily`: semnalele se refac din baza de date înainte de decizie (~1 s).
        if not self.longmem.signals and self.longmem.model is not None:
            self._safe(self.longmem.refresh_signals, self.markets)
        if self.longmem.signals and time.time() - self.longmem.last_update > 6 * 3600:
            threading.Thread(target=self._safe, args=(self.longmem.refresh_signals, self.markets), daemon=True, name="istoric15-semnale").start()
        try:
            rg = self.regime_model.predict(df[df["ts"] >= newest - 3 * self.bar_ms])
            self.regime_now = int(rg.iloc[-1]) if len(rg) else None
        except Exception:
            self.regime_now = None
        voices = self.brain.voices(rows, ks, self.longmem.signals)
        reluat = self._funded_bar is None
        if reluat:  # după o repornire: bara deja procesată de procesul anterior nu mai e „nouă” (fără funding plătit a doua
            try:     # oară și fără predicții dublate); laboratorul are propria evidență a barelor, deci tot se apelează
                self._funded_bar = self.brain.ultima_bara_salvata()
            except Exception:
                self._funded_bar = None
        new_bar = self._funded_bar != int(newest)
        self._compute_betas(candles)
        self._verifica_intre_etape()
        audit_pozitii = None
        if self.s["mod"] == "simulare" and new_bar:
            if not self._finanteaza_fara_blocaj(int(newest)):
                return
        with getattr(self, "_portofoliu_lock", None) or nullcontext():
            if self.s["mod"] == "simulare" and new_bar:  # [M23] întâi pozițiile orfane (compensare justificată), apoi reconcilierea
                try:
                    def _pret_la(sym, ts_ms, _c=candles):
                        x = _c[(_c["symbol"] == sym) & (_c["ts"] <= int(ts_ms) - 3_600_000)] if _c is not None and len(_c) else None
                        if x is None or x.empty:
                            r = self.store.query("SELECT c FROM candles WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT 1",
                                                 (sym, int(ts_ms) - 3_600_000))
                            return float(r[0][0]) if r and r[0][0] else None
                        return float(x.sort_values("ts")["c"].iloc[-1])
                    self._m23_orfane = self.paper.compenseaza_orfane(_pret_la)
                except Exception as ex:  # noqa: BLE001
                    self._m23_orfane = {"eroare": str(ex)[:200], "nereconciliate": ["eroare"]}
            if self.s["mod"] == "simulare" and new_bar:  # [CONT] registrul contabil = numerarul simulării (≤ 0,01 USD)
                if config.DOAR_SIMULARE and getattr(self,"_fir_control",None) and self.broker is self.paper:
                    from copy import deepcopy
                    self.paper.reconciliaza_registrul(int(newest))
                    audit_pozitii = deepcopy((self.paper.positions, self.paper.hedges))
                else:
                    self.paper.reconciliaza(int(newest))
                try:   # [M24 C] închiderea orară a contului (numerar, capital la lichidare, valoarea deschisă) pentru raportul zilnic
                    from . import conturi_m24
                    conturi_m24.fotografie(self.paper, dict(getattr(self, "prices", {}) or {}),
                                           config.DATA_DIR / "m24")
                except Exception:  # noqa: BLE001
                    pass
        # Același audit obligatoriu înainte de orice decizie. Stopurile continuă între timp.
        if audit_pozitii is not None:
            self.paper.testeaza_controale(audit_pozitii)
        self._funded_bar = int(newest)
        self._verifica_intre_etape()
        decided = self._economic(self.brain.decide(voices, self.s["orizont_bare"], self.regime_now), int(newest))
        spreads = {k: v.get("spread", 0.0005) for k, v in self.tickers.items()}
        if new_bar:  # o decizie forțată de o știre nu se mai înregistrează a doua oară pentru aceeași bară
            self._umbra_retea(decided, candles, int(newest))  # [AI] R2: rețeaua față de E_net, pe aceleași piețe
            self.brain.log_predictions(voices, decided, self.s["orizont_bare"], self.regime_now)
            self.meta.log(decided, self.regime_now, spreads, self.s["orizont_bare"])
            self._record(int(newest))
        closes = {s: (int(g["ts"].max()), dict(zip(g["ts"].astype(int), g["c"]))) for s, g in candles.groupby("symbol")}
        self._verifica_intre_etape()
        self._faza_motor = "Calibrare"
        self.brain.learn_from_outcomes(closes, self.bar_ms, amana=True)
        self.meta.evaluate(closes, self.bar_ms)
        self._catalog(rows, newest)
        if self.brain.struggling and not self.state.get("anuntat_dificultate"):
            self.state["anuntat_dificultate"] = True; self._save_state()
            self.say("Detectorul a observat că predicțiile au început să greșească mai des: risc redus, reînvăț.", "warn")
        elif not self.brain.struggling and self.state.get("anuntat_dificultate"):
            self.state["anuntat_dificultate"] = False; self._save_state()
        self.decisions = decided
        self.last_bar_ts = int(newest)
        self._cache = {"rows": rows, "candles": candles, "ks": ks}
        if new_bar:  # beculețele panoului: salvate pe fiecare bară, verificate după 6 ore (cât de des au nimerit)
            try:
                from .panou import record_lights
                record_lights(self, int(newest))
            except Exception as e:
                self.store.log(f"Beculețele nu au putut fi calculate: {e}", "warn")
        if int(newest // self.bar_ms) % 24 == 0:  # o dată pe zi: curățăm predicțiile vechi
            self.store.execute("DELETE FROM predictions WHERE ts < ?", (int(newest) - 60 * 86400_000,))
            # predicțiile care nu mai pot fi evaluate (aplicația a fost oprită prea mult) expiră
            self.store.execute("UPDATE predictions SET evaluated=2 WHERE evaluated=0 AND ts < ?",
                               (int(newest) - (FEATURE_BARS - 10) * self.bar_ms,))
        self._verifica_intre_etape()
        self._faza_motor = "Decizie"
        try:
            self.trade(decided, candles)
        finally:                                        # [24.12] măsurătorile barei, după decizie (înainte o întârziau)
            self._faza_motor = "Măsurători"
            self._safe(self.brain.masoara_amanate)
        if new_bar and not self.fast_test:              # mandatul 11 §4B: trei conturi virtuale (scanare / plafon), aceleași prețuri
            self._faza_motor = "Comparație M11"
            self._m11_pas(decided, voices, top, candles, int(newest))
        if new_bar and self._profil_m15():              # mandatul 17 §3: portofoliile paralele de politică (registre separate)
            self._faza_motor = "Portofolii M17"
            self._m17_pas(decided, candles, int(newest))
        self._stress(candles)
        if new_bar or reluat:  # lab.step sare singur peste o bară deja procesată (ultima_bara în laborator.json)
            try:
                bar = candles[candles["ts"] == newest][["symbol", "ts", "o", "h", "l", "c"]]
                # pozițiile de studiu și laboratorul nu mai deschid pe piețe fără volum / cu cotație veche (GBP, CHF,
                # USDT): acolo spreadul e 8–10% și s-ar pierde numai din cost; producția nu le putea oricum tranzacționa
                inactive = features.piete_inactive(candles, self.tickers, int(newest), bar_ms=self.bar_ms)
                self.catalog["inactive_excluse_studiu"] = len(inactive)
                dec_lab = decided[~decided["symbol"].isin(inactive)] if inactive else decided
                self._faza_motor = "Laborator"
                self.lab.step(bar, dec_lab, self.s, {k: v.get("spread", 0.0005) for k, v in self.tickers.items()},
                              self.betas, self._btc(), {k: v.get("funding") or 0.0 for k, v in self.tickers.items()},
                              self.regime_now, tickers=self._rest_tickers or self.tickers)  # [LAB] D4: baza perp–index (REST)
            except Exception as e:
                self.say(f"Laboratorul a sărit bara: {e}", "warn")

    def fast_news(self, symbols: list):
        """Știre importantă: recalculează DOAR piețele afectate, fără să descarce iar lumânările.
        Durează sub o secundă; decizia folosește știrea imediat, nu la închiderea barei."""
        if self._cache is None:
            self._force_decide.set()
            return
        t0 = time.time()
        rows_all, candles, ks = self._cache["rows"], self._cache["candles"], self._cache["ks"]
        rows = rows_all[rows_all["symbol"].isin(symbols)].copy() if symbols != "toate" else rows_all.copy()
        if rows.empty:
            return
        syms = rows["symbol"].unique()
        grid = candles[candles["symbol"].isin(syms)].groupby("symbol").tail(60)[["symbol", "ts"]]
        nf = self.news.features(grid, self.classes(), self.bar_ms, int(time.time() * 1000))
        last = nf.sort_values("ts").groupby("symbol").tail(1).set_index("symbol")
        for col in ("news_score", "news_expected", "news_count"):
            rows[col] = rows["symbol"].map(last[col]).astype(np.float32).values
        voices = self.brain.voices(rows, ks, self.longmem.signals)
        decided = self._economic(self.brain.decide(voices, self.s["orizont_bare"], self.regime_now))
        if not self.decisions.empty:
            keep = self.decisions[~self.decisions["symbol"].isin(syms)]
            self.decisions = pd.concat([decided, keep]).sort_values("semnal", key=lambda x: -x.abs()).reset_index(drop=True)
        # [AI] U1: intrarea de învățare alege din TOATE piețele decise (cele recalculate acum + restul de la ultima bară),
        # nu doar din piețele cu știre: 5 din 33 de intrări (8–10.12) au fost alese aici „din 1–2 piețe lichide”, toate
        # acțiuni xStocks cu știri, E_net median −20,7 pb față de −14,2 pb la cele alese din ~65 de piețe.
        self.trade(decided, candles, toate=self.decisions)
        self.fast_ms = int((time.time() - t0) * 1000)
        self.say(f"Reacție rapidă la știri: {len(syms)} piețe recalculate în {self.fast_ms} ms")

    def check_important_news(self):
        """Știrile importante apărute de la ultima verificare -> calea rapidă pe piețele afectate."""
        rows = self.store.query("SELECT symbols, avail_ts FROM news WHERE avail_ts > ? AND importance >= 0.8",
                                (self._news_seen,))
        if not rows:
            return
        self._news_seen = max(r[1] for r in rows)
        syms = set()
        for r in rows:
            syms.update(x for x in r[0].split(",") if x)
        self.fast_news("toate" if "MACRO" in syms else sorted(syms))

    def _amana_iesirea(self, sym: str, held_bare: float, tinere_max: int) -> bool:
        """[AI] B01 (execuție și cost condiționat de lichiditate): o ieșire LA TIMP nu se face la o cotație cu spread
        anormal (≥ 3 × mediana pieței pe 14 zile și ≥ 10 pb peste ea, ca la citirea de la ~22:00 UTC); așteaptă cel mult
        `cost.AMANARE_MAX_BARE` bare. Stopurile și schimbarea de direcție nu trec pe aici. Nu taie nicio tranzacție."""
        try:
            if held_bare >= int(tinere_max) + cost.AMANARE_MAX_BARE:
                return False
            acum = (self.tickers.get(sym) or {}).get("spread")
            normal = (self._spread_out or {}).get(sym)
            if not cost.spread_anormal(acum, normal):
                return False
            bara = int(time.time() * 1000) // self.bar_ms
            if self._amanat_bar.get(sym) != bara:  # o singură numărare pe piață și bară (și calea rapidă cheamă trade)
                self._amanat_bar[sym] = bara
                a = self.amanari_iesire
                econ = (float(acum) - float(normal)) / 2 * 1e4
                a["amanate"] += 1
                a["economie_estimata_pb"] = round(a["economie_estimata_pb"] + econ, 1)
                a["ultimele"] = ([{"ts": int(time.time()), "simbol": sym, "spread_acum_pb": round(float(acum) * 1e4, 1),
                                   "spread_normal_pb": round(float(normal) * 1e4, 1), "economie_pb": round(econ, 1)}]
                                 + a["ultimele"])[:20]
                self.say(f"{sym.split('/')[0]}: timpul a expirat, dar spreadul de acum e {float(acum) * 1e4:.0f} pb "
                         f"(normal {float(normal) * 1e4:.0f} pb). Ies la bara următoare (cel mult "
                         f"{cost.AMANARE_MAX_BARE} bare); economie estimată {econ:.0f} pb.")
            return True
        except Exception:  # amânarea nu are voie să blocheze o ieșire
            return False

    def _economic(self, decided: pd.DataFrame, newest: int | None = None) -> pd.DataFrame:
        """Scorul economic (protocol): câștigul net așteptat în pb pentru LONG și SHORT, după comision, alunecare,
        spread la intrare + spread estimat la ieșire și funding pe orizont. O măsură, nu un filtru: nu elimină nimic."""
        try:
            if newest is not None and self._spread_out_bar != newest:
                from .kraken_public_m31 import istoric_local
                ist = istoric_local(self.store, "profil_iesire",
                                    (int(newest) - cost.ZILE_PROFIL * 86_400_000, int(newest)))
                self._spread_out = cost.spread_iesire(ist, int(newest))
                self._spread_out_bar = newest
            return cost.scor_economic(decided, self.tickers, self._spread_out, int(self.s.get("orizont_bare", 6)),
                                       salveaza_rata=self._profil_m15(), ore_pe_bara=self.bar_ms / 3_600_000)
        except Exception as e:  # scorul economic nu are voie să oprească decizia
            self.store.log(f"Scorul economic nu a putut fi calculat: {e}", "warn")
            return decided

    def _spread_istoric(self, descarca: bool = True):
        """[AI] P0.3 (B01, B12): cotațiile bid/ask din oră în oră de la Kraken (analytics „spreads”, public), pentru
        profilul spreadului pe oră × weekend. Incremental, de la ultima oră salvată a fiecărei piețe; prima dată 60 de
        zile. Apoi profilul se verifică pe cotațiile live (`self.profil_spread`). Nu schimbă nicio decizie."""
        if self._spread_ist_busy:
            return
        self._spread_ist_busy = True
        try:
            if descarca and hasattr(self.ex, "spread_history"):
                self.store.execute(cost.SCHEMA_SPREAD)
                ultim = dict(self.store.query("SELECT symbol, MAX(ts) FROM spread_istoric GROUP BY symbol"))
                now_s = int(time.time())
                n = ok = err = 0
                for m in list(self.markets):
                    if self._stop.is_set():
                        break
                    sym, mid = m.get("symbol"), m.get("id")
                    if not sym or not mid:
                        continue
                    last = ultim.get(sym)
                    since = int(last // 1000) + 3600 if last else now_s - cost.ZILE_ISTORIC_SPREAD * 86400
                    if since > now_s - 3600:
                        ok += 1
                        continue
                    try:
                        # [LAB] rularea 21: numai orele încheiate (ora în curs ar rămâne cu cotația din minutul cererii)
                        n += cost.salveaza_spread_istoric(self.store, sym, validare_cotatii.doar_complete(
                            self.ex.spread_history(mid, since), time.time()))
                        ok += 1
                    except Exception:
                        err += 1
                    if not self.fast_test:
                        time.sleep(0.25)
                self.state["spread_istoric_ts"] = now_s
                self._save_state()
                self.say(f"Istoricul de spread Kraken (P0.3, numai ore încheiate): {n} cotații noi, {ok} piețe la zi, "
                         f"{err} fără istoric.")
            self._evalueaza_profil_spread()
        except Exception as e:  # istoricul de spread nu are voie să oprească aplicația
            self.store.log(f"Istoricul de spread nu a putut fi actualizat: {e}", "warn")
        finally:
            self._spread_ist_busy = False

    def _evalueaza_profil_spread(self):
        """Profilul Kraken față de mediana de acum, pe cotațiile live din `inregistrari` (eroarea în pb)."""
        acum = int(time.time() * 1000)
        # Analiza statistică nu se pune la coadă pe conexiunea motorului. Conversia în DataFrame
        # ținea lacătul partajat până la 158 de secunde, inclusiv în timpul verificării stopurilor.
        import sqlite3
        from contextlib import closing
        from pathlib import Path
        cale = getattr(self.store, "path", None)
        def citeste(sql, param):
            if self.fast_test or not cale or str(cale) == ":memory:":
                return self.store.df(sql, param)
            if config.DOAR_SIMULARE:
                from .kraken_public_m31 import cadru_local
                return cadru_local(cale, "spread" if "spread_istoric" in sql else "cotatii", param[0])
            with closing(sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=3)) as con:
                return pd.read_sql_query(sql, con, params=param)
        try:
            kr = citeste("SELECT symbol, ts, spread FROM spread_istoric WHERE ts >= ?",
                         (acum - (cost.ZILE_PROFIL_KRAKEN + 7) * 86_400_000,))
        except (sqlite3.Error, pd.errors.DatabaseError):
            kr = pd.DataFrame(columns=["symbol", "ts", "spread"])
        iv = citeste("SELECT ts, symbol, spread FROM inregistrari WHERE ts >= ?", (acum - 30 * 86_400_000,))
        rez = cost.evalueaza_profil(kr, iv, int(self.s.get("orizont_bare", 6)) * self.bar_ms)
        rez["actualizat"] = int(time.time())
        self.profil_spread = rez
        return rez

    def _finanteaza_fara_blocaj(self, newest):
        """Așteptarea unei scrieri libere nu trebuie să împiedice verificarea stopurilor."""
        separat = (config.DOAR_SIMULARE and getattr(self,"_fir_control",None) and self.broker is self.paper
                   and self.s.get("mod") == "simulare" and hasattr(self.store,"incearca_stop_simulat"))
        if not separat:
            with getattr(self,"_portofoliu_lock",None) or nullcontext():
                self._finantare_bara(newest)
            return True
        while not self._stop.is_set():
            with self._portofoliu_lock:
                # O singură rezervare și confirmare pentru toate pozițiile. La refuz operația
                # nici nu începe. În pauză, un stop își poate deconta singur ultima fracțiune.
                if self.store.incearca_stop_simulat(lambda: self._finantare_bara(newest)):
                    return True
            self._stop.wait(.25)
        return False

    def _finantare_bara(self, newest):
        """Fundingul la bara nouă. [CONT] r21 (contabilitate_finantare.py): pozițiile și acoperirile plătesc până acum
        (închiderea barei `newest` + câteva secunde) rata PERIOADEI în care au fost ținute, proporțional cu timpul ținut
        (`funding` are eticheta perioadei; tickerul de acum e rata perioadei care începe). Fără `paper.finantare`: plata
        veche, o dată pe oră, cu rata tickerului de acum pe poziția întreagă."""
        fin = getattr(self.paper, "finantare", None)
        if fin is not None:
            fin.actualizeaza(self.tickers)
            self.paper.acumuleaza_finantare(int(time.time() * 1000), {
                s: (self.tickers.get(s) or {}).get("last") for s in set(self.paper.positions) | set(self.paper.hedges)})
            return
        for sym in list(self.paper.hedges):
            if sym not in self.paper.positions:
                t = self.tickers.get(sym, {})
                self.paper.apply_funding(sym, t.get("funding", 0.0), t.get("last", self.paper.hedges[sym]["entry"]))
        for sym in list(self.paper.positions):
            t = self.tickers.get(sym, {})
            self.paper.apply_funding(sym, t.get("funding", 0.0), t.get("last", self.paper.positions[sym]["entry"]))

    def _record_funding(self, ts):
        """Rata de funding de acum, cu eticheta `ts + 1 bară` (rata cunoscută la închiderea barei `ts`), exact ca în
        istoricul pe care învață modelul. INSERT OR IGNORE: prima scriere a barei rămâne (repornire, decizie repetată)."""
        frows = [(sym, ts + self.bar_ms, float(t["funding"])) for sym, t in self.tickers.items()
                 if t.get("funding") is not None]
        if frows:
            self.store.executemany("INSERT OR IGNORE INTO funding VALUES (?,?,?)", frows)
            try:   # [rev. 2, TAI-10H H01] ora RECEPȚIEI ratei, separat: dovada că rata era disponibilă la o oră dată (numai notare)
                acum = int(time.time() * 1000)
                self.store.execute("CREATE TABLE IF NOT EXISTS funding_receptie (symbol TEXT, ts INTEGER, primit_la INTEGER, PRIMARY KEY (symbol, ts))")
                self.store.executemany("INSERT OR IGNORE INTO funding_receptie VALUES (?,?,?)", [(s_, L, acum) for s_, L, _ in frows])
            except Exception:  # noqa: BLE001 — notarea nu blochează înregistrarea ratei
                pass

    def _record(self, ts):
        """Înregistrează piața în fiecare oră (spread, funding, interes deschis), ca AI-ul să învețe și din ele."""
        rows = []
        for sym, t in self.tickers.items():
            rows.append((ts, sym, t.get("last"), t.get("mark"), t.get("spread"), t.get("funding"), t.get("oi"), t.get("vol24")))
        self.store.executemany("INSERT OR IGNORE INTO inregistrari VALUES (?,?,?,?,?,?,?,?)", rows)
        self._record_funding(ts)  # de obicei deja scrisă înainte de decizie (on_bar); aici nu mai schimbă nimic
        self.store.execute("DELETE FROM inregistrari WHERE ts < ?", (ts - 120 * 86400_000,))

    def _catalog(self, rows, newest):
        listed = len(self.markets)
        fresh = rows[rows["ts"] >= newest - self.bar_ms]
        sp = {k: v.get("spread", 1) for k, v in self.tickers.items()}
        elig = [s for s in fresh["symbol"] if sp.get(s, 1) < 0.01]
        self.catalog = {"urmarite": listed, "date_proaspete": int(len(fresh)), "eligibile": len(elig),
                        "blocate_spread_mare": int(len(fresh) - len(elig)), "fara_date_recente": int(listed - len(fresh))}

    def _stress(self, candles):
        """Ce s-ar pierde acum dacă BTC scade brusc cu 15% și Nasdaq cu 7% (prin legătura istorică cu fiecare poziție)."""
        b = self.broker
        if not b.positions and not getattr(b, "hedges", None):
            self.stress = {}
            return
        L = self.leaders()
        piv = np.log(candles.pivot_table(index="ts", columns="symbol", values="c").tail(300)).diff()
        out = {}
        for name, lead, shock in (("BTC -15%", L.get("crypto"), -0.15), ("Nasdaq/S&P -7%", L.get("actiuni"), -0.07)):
            if lead not in piv:
                continue
            loss = 0.0
            for sym, p in b.positions.items():
                if sym not in piv:
                    continue
                if sym == lead:
                    beta = 1.0
                else:
                    a, bb = piv[sym], piv[lead]
                    ok = a.notna() & bb.notna()
                    var = float(bb[ok].var()) if ok.sum() > 50 else 0.0
                    beta = float(a[ok].cov(bb[ok]) / var) if var > 0 else 1.0
                notional = p["size"] * self.prices.get(sym, p["entry"])
                loss += p["side"] * notional * beta * shock
            for sym, h in (getattr(b, "hedges", {}) or {}).items():  # acoperirea pe BTC (beta 1 față de BTC)
                if sym in piv:
                    beta_h = 1.0 if sym == lead else float(piv[sym].cov(piv[lead]) / piv[lead].var()) if piv[lead].var() > 0 else 1.0
                    loss += h["units"] * self.prices.get(sym, h["entry"]) * beta_h * shock
            out[name] = round(loss, 2)
        self.stress = out

    def _kronos_serviciu(self, newest: int) -> dict | None:
        """Mandatul 11 §2: semnalele Kronos produse de serviciul separat de pe placa video (env_kronos, lucrarea
        `kronos_serviciu.py`), pentru TOATE piețele eligibile, nu primele 30 după lichiditate. Se folosesc numai
        predicțiile făcute pe bara curentă (aceleași lumânări închise ca decizia); cele mai vechi sunt marcate expirate
        și nu intră în decizie. Fără bază a serviciului → None (calea veche, în proces)."""
        from .company import lucrari
        p = lucrari.radacina() / "servicii" / "kronos.db"
        if not p.exists():
            return None
        try:
            con = sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=5)
            try:
                rows = con.execute("SELECT symbol, ts_sursa, semnal, versiune, disponibil_la FROM predictii p WHERE ts_sursa = "
                                   "(SELECT MAX(ts_sursa) FROM predictii q WHERE q.symbol = p.symbol)").fetchall()
                pl = con.execute("SELECT * FROM puls WHERE ts_sursa = ?", (int(newest),)).fetchone()
                cols = [d[0] for d in con.execute("SELECT * FROM puls LIMIT 0").description]
            finally:
                con.close()
        except Exception as e:
            self._kronos_meta = {"eroare": str(e)[:200]}
            return {}
        fresh = {s: float(v) for s, t, v, ver, disp in rows if int(t) == int(newest)}
        exp = {s: int(t) for s, t, v, ver, disp in rows if int(t) != int(newest)}
        self._kronos_meta = {"sursa": "serviciul de pe placa video", "bara": int(newest), "proaspete": len(fresh), "expirate": len(exp),
                             "versiune": next((ver for s, t, v, ver, disp in rows if int(t) == int(newest)), None),
                             "puls": dict(zip(cols, pl)) if pl else None,
                             "nota": "expirate = ultima predicție e de pe o bară anterioară; nu intră în decizie"}
        return fresh

    def _kronos_async(self, candles, top) -> dict:
        """Kronos rulează în fundal (poate dura minute pe procesor); decizia folosește ultimul rezultat gata.
        Mandatul 11 §2: dacă serviciul de pe placa video există, semnalele vin de acolo, pentru toate piețele eligibile."""
        if self.fast_test:
            return {}
        try:
            newest = int(candles["ts"].max())
            k = self._kronos_serviciu(newest)
            if k is not None:
                return k
        except Exception as e:
            self.store.log(f"Serviciul Kronos nu a putut fi citit: {e}", "warn")
        from .kronos_voice import KRONOS_DIR
        if not self._kronos_busy and (KRONOS_DIR / "model").exists():
            self._kronos_busy = True

            self._kronos_meta = {"sursa": "în proces (fără placă)", "selectate": min(len(top), 30), "amanate": max(len(top) - 30, 0)}

            def job(c=candles.copy(), t=list(top)[:30]):
                try:
                    if self.kronos.available():  # prima dată încarcă modelul (durează), tot în fundal
                        self._kronos_cache = self.kronos.signals(c, t, self.s["orizont_bare"], self.bar_ms)
                finally:
                    self._kronos_busy = False
            threading.Thread(target=job, daemon=True).start()
        return dict(self._kronos_cache)

    def trade(self, decided: pd.DataFrame, candles: pd.DataFrame, toate: pd.DataFrame | None = None):
        """Mandatul 11 §1: fiecare ciclu de decizie se înregistrează cu prima cauză terminală a fiecărui simbol
        (`pariuai/ciclu.py`): de ce s-a deschis sau nu fiecare piață, inclusiv ieșirile anticipate ale întregului ciclu."""
        from .ciclu import Ciclu, cauza_refuz
        cy = Ciclu(decided, "stire" if toate is not None else "bara", listate=len(self.markets or []),
                   eligibile=len(toate) if toate is not None else len(decided))
        self._ciclu = cy
        self.funnel = {}                                 # niciun motiv din ciclul anterior nu trece drept curent
        try:
            return self._trade_impl(decided, candles, toate, cy)
        finally:
            try:
                f = self.funnel or {}
                if f.get("blocat"):
                    cy.iesire_anticipata(f["blocat"])
                if f.get("invatare_simbol"):
                    cy.deschis_invatare(f["invatare_simbol"])
                for sym, mot in (f.get("invatare_refuzuri") or {}).items():
                    cy.marcheaza([sym], cauza_refuz(mot), {"motiv_invatare": mot})
                b = self.broker
                book = {**self.external, **self._hedge_book(), **b.positions}
                inv = sum(1 for p in b.positions.values() if str(p.get("why") or "").startswith(ETICHETA_INVATARE))
                try:
                    gate = self._risk_gate()
                    buget = gate.equity * float(self.s["stop_zilnic_pct"]) / 100.0
                    risc = float(sum(float(p.get("risk_usd") or 0) for p in book.values()))
                except Exception:
                    buget, risc = None, None
                ks = (self._cache or {}).get("ks") if isinstance(getattr(self, "_cache", None), dict) else None
                km = getattr(self, "_kronos_meta", None) or {}
                cy.salveaza(self.store, {
                    "pozitii": {"aplicatie": len(b.positions), "din_care_invatare": inv, "normale": len(b.positions) - inv,
                                "externe": len(self.external), "acoperiri": len(getattr(b, "hedges", {}) or {}),
                                "populatie_risk_size": sum(1 for k in book if not str(k).startswith("acoperire:")),
                                "plafon": 100 if self._profil_m15() else int(self.s.get("max_pozitii", 0)),  # M15: plafonul coordonatorului
                                "nota": "risk.size numără pozițiile aplicației ȘI pe cele externe (fără acoperiri); cardul vechi numără numai aplicația"},
                    "risc": {"folosit_usd": None if risc is None else round(risc, 2), "buget_zi_usd": None if buget is None else round(buget, 2)},
                    "kronos": {"semnale": None if ks is None else len(ks), "proaspete": km.get("proaspete"), "expirate": km.get("expirate"),
                               "sursa": km.get("sursa"), "versiune": km.get("versiune"), "puls": km.get("puls"),
                               "nota": "proaspete = predicții pe bara curentă; None = serviciul încă nu a raportat (necunoscut, nu zero)"},
                    "palnie": {k: v for k, v in f.items() if isinstance(v, (int, float, str)) or k == "refuzate_de_risc"}})
            except Exception as ex:                      # contorul nu are voie să oprească tranzacționarea
                self.store.log(f"Ciclul de decizie nu a putut fi înregistrat: {ex}", "warn")

    @_serial_portofoliu
    def _trade_impl(self, decided: pd.DataFrame, candles: pd.DataFrame, toate: pd.DataFrame | None, cy):
        """`toate`: toate piețele decise, când `decided` e doar o parte (calea rapidă la știri). Ieșirile și intrările
        peste prag folosesc `decided`, ca până acum; intrarea de învățare (U1) alege din `toate`."""
        from .ciclu import cauza_refuz
        if not self._control_actual():
            self.funnel = {"blocat": "controlul prețurilor este incomplet sau întârziat"}
            return
        s = self.s
        b = self.broker
        thr = float(s["prag_semnal"])
        dec_invatare = toate if toate is not None and len(toate) else decided  # [AI] U1: toată lista, nu piețele cu știre
        sig = dict(zip(decided["symbol"], decided["semnal"]))
        # ieșiri: AI-ul a schimbat direcția sau a trecut timpul
        for sym, p in list(b.positions.items()):
            held = (int(time.time() * 1000) - p["entry_ts"]) / self.bar_ms
            cur = sig.get(sym, 0.0)
            px = self.prices.get(sym, p["entry"])
            # [AI] U1: o intrare de învățare verifică predicția pe orizontul ei (6 bare): iese la stop sau la 6 h, nu la
            # „schimbare direcție” (a intrat tocmai fiindcă semnalul era sub prag, deci ieșirea ar măsura zgomotul)
            invatare = str(p.get("why") or "").startswith(ETICHETA_INVATARE)
            tinere = int(s.get("tinere_max_bare", 24))
            if invatare:
                tinere = min(tinere, int(s.get("orizont_bare", 6)))
            # [M16 §1A] în profilul nou, eticheta nu scoate poziția din reevaluare: învățare sau nu, la același semnal opus
            # aceeași decizie (scenariul inițial de 6 h al învățării continuă în paralel, în oglinzile D_6h ale comparației)
            reevaluata = (not invatare) or self._profil_m15()
            if reevaluata and cur * p["side"] < -thr * 0.6:
                self.say(f"Închis {sym.split('/')[0]}: AI-ul a schimbat direcția "
                         f"({b.close(sym, px, 'schimbare direcție', spread=self._spread(sym)):+.2f} USD)")
            elif held >= tinere and not self.fast_test:
                if self._amana_iesirea(sym, held, tinere):
                    continue  # [AI] B01: spreadul de acum e anormal; ieșirea la timp așteaptă cel mult 2 bare
                self.say(f"Închis {sym.split('/')[0]}: timpul maxim a expirat "
                         f"({b.close(sym, px, 'timp expirat', spread=self._spread(sym)):+.2f} USD)")
        f = {"analizate": len(decided)}
        self.funnel = f
        if self._profil_m15() and s.get("pornit") and not self.state.get("oprit_total") and not self.state.get("pauza_pana_la"):
            try:   # [M16] reevaluarea continuă a TUTUROR pozițiilor deschise (păstrează / mărește / redu / închide), înainte de intrări noi
                f["reevaluare"] = self._reevalueaza(decided, candles, "stire" if toate is not None else "bara")
            except Exception as e:  # noqa: BLE001
                self.store.log(f"Reevaluarea pozițiilor (M16): {e}", "warn")
        try:
            self._hedge()  # după ieșiri: acoperirea urmează cartea de poziții
        except Exception as e:
            self.say(f"Acoperirea cu BTC nu a putut fi ajustată: {e}", "warn")
        if b.mode == "simulare" and s.get("acoperire_btc", True):
            f["acoperire"] = True
        if self.state.get("oprit_total"):
            f["blocat"] = "stop total atins: aștept rearmarea ta"; return
        if self.state.get("pauza_pana_la"):
            f["blocat"] = "pauză după stopul zilnic"; return
        if not s.get("pornit"):
            f["blocat"] = "robot oprit de tine (doar analizează)"; return
        if s["mod"] == "real" and not self.ex.has_keys:
            f["blocat"] = "mod real fără chei API Kraken"; return
        if s["mod"] == "real" and not self.brain.validated:
            # promisiunea din CITESTE-MA: un model intră în funcțiune pe bani reali doar dacă a trecut testul „nu e noroc”
            f["blocat"] = ("bani reali: AI-ul nu a trecut încă testul „nu e noroc” pe date nevăzute — nu deschide poziții "
                           "noi (în simulare continuă să învețe și să tranzacționeze)"); return
        if s["mod"] == "real" and not self._live_ok:
            self._reconcile_live(force=True)
            if not self._live_ok:
                f["blocat"] = "aștept verificarea pozițiilor de pe Kraken"; return
        gate = self._risk_gate()
        if gate.drawdown_pct() >= 0.9 * s["stop_total_pct"]:
            f["blocat"] = f"aproape de stopul total ({gate.drawdown_pct():.1f}% sub maxim): doar ieșiri, fără poziții noi"
            if not self.state.get("anuntat_inghet"):  # altfel robotul stă blocat în tăcere până îl rearmezi
                self.state["anuntat_inghet"] = True; self._save_state()
                self.say(f"Contul e la {gate.drawdown_pct():.1f}% sub maxim (pierderea acceptată: {s['stop_total_pct']}%). "
                         "Nu mai deschid poziții noi până nu rearmezi robotul din panou.", "warn", phone=True)
            return
        if self.state.get("anuntat_inghet"):
            self.state["anuntat_inghet"] = False; self._save_state()
        if self._profil_m15():
            # [M17 §2B] o singură decizie de alocare: în profilul de simulare, și semnalele peste prag trec prin coordonator (același
            # buget global de risc, aceeași ponderare plafonată, același lot fezabil) — nu mai există o cale paralelă cu 1% risc pe
            # ordin în afara bugetului portofoliului (5 ordine „normale” au pierdut 105,72 USD din 274,61 net închis până la 12.12)
            maxlev = {m["symbol"]: m["max_levier"] for m in self.markets}
            f["cale"] = "coordonatorul unic (intrări normale, completare și suplimentări)"
            invatare = self._coordonator_pas(dec_invatare, candles, gate, maxlev, f, "bara")
            if invatare:
                try:
                    self._hedge()
                except Exception as e:
                    self.say(f"Acoperirea cu BTC nu a putut fi ajustată: {e}", "warn")
            return
        cands = decided[decided["semnal"].abs() >= thr]
        cy.eliminate(decided["symbol"], cands["symbol"], "sub prag", {"prag": thr})
        f["peste_prag"] = len(cands)
        c0 = cands
        cands = cands[cands["consens"] >= int(s.get("consens_min", 2))]
        cy.eliminate(c0["symbol"], cands["symbol"], "fără consens")
        f["cu_consens"] = len(cands)
        c0 = cands
        cands = cands[~cands["symbol"].isin(b.positions.keys())]
        cy.eliminate(c0["symbol"], cands["symbol"], "poziție existentă")
        # câștigul așteptat trebuie să acopere de 2 ori costurile reale: comision dus-întors + spread
        # (numeric explicit: cu pandas 3 + pyarrow, o listă goală de simboluri ar rămâne de tip text și comparația ar cădea)
        cost = np.array([0.0010 + self.tickers.get(x, {}).get("spread", 0.0005) for x in cands["symbol"]], dtype=float)
        c0 = cands
        cands = cands[cands["miscare_asteptata"].values >= float(s.get("cost_x", 2.0)) * cost]
        cy.eliminate(c0["symbol"], cands["symbol"], "cost")
        f["acopera_costurile"] = len(cands)
        maxlev = {m["symbol"]: m["max_levier"] for m in self.markets}
        if cands.empty and not (s.get("piramidare", True) and b.positions):
            if self._profil_m15():   # [M15 §3] coordonatorul unic al portofoliului înlocuiește intrarea de învățare (una pe oră)
                self._coordonator_pas(dec_invatare, candles, gate, maxlev, f, "bara")
            else:
                self._intrare_invatare(dec_invatare, candles, gate, maxlev, f)  # [AI] U1: nimic peste prag
            return

        scale = self.brain.risk_scale() * gate.preventive_scale() * self.longmem.risk_scale()
        if s["mod"] == "real":  # pilot: primele 30 de zile pe bani reali, risc de cel mult 0,25% pe tranzacție
            start = self.state.setdefault("real_start", time.time())
            if time.time() - start < 30 * 86400:
                scale *= min(1.0, 0.25 / s["risc_pe_tranzactie_pct"])
                f["pilot"] = True
        # al doilea creier: pe ce semnale să intre și cât de mare
        cands = cands.assign(spread=cands["symbol"].map(lambda x: self.tickers.get(x, {}).get("spread", 0.0005)),
                             clasa_cod=cands["clasa"].map({"crypto": 0, "actiuni": 1}).fillna(2),
                             regim=self.regime_now if self.regime_now is not None else -1,
                             ora=pd.to_datetime(cands["ts"], unit="ms").dt.hour)
        cands = cands.assign(meta=self.meta.size_multiplier(cands) if len(cands) else [])
        f["respinse_de_meta"] = int((cands["meta"] == 0).sum())
        c0 = cands
        cands = cands[cands["meta"] > 0]
        cy.eliminate(c0["symbol"], cands["symbol"], "meta-model")
        # ordinea intrărilor = câștigul net așteptat (E_net, pb), nu tăria brută: când bugetul de risc nu ajunge pentru
        # toate, primele finanțate sunt cele care rămân cu cel mai mult după costuri (pe 7.12: top 10/bară după E_net
        # +21 pb net/poziție față de -46 pb după tărie, același număr de poziții). Nu elimină niciun candidat.
        if "e_net_pb" in cands and len(cands):
            cands = cands.sort_values("e_net_pb", ascending=False, kind="stable")
            f["ordine"] = "câștig net așteptat (E_net)"
            f["e_net_mediu_pb"] = round(float(cands["e_net_pb"].mean()), 1)
        opened = 0
        refused = {}
        book = {**self.external, **self._hedge_book(), **b.positions}  # și pozițiile din afara aplicației contează la risc
        # mandatul 11 §3: corelațiile DUPĂ filtrare și sortare, pentru toți candidații care pot ajunge la dimensionare și
        # toată cartea (aplicație, externe, acoperiri); pozițiile deschise în aceeași bară sunt candidați, deci sunt în matrice
        corr = corelatii_pentru_dimensionare(candles, list(cands["symbol"]), book)
        # piramidare (Turtles, Livermore): adaugă O DATĂ la o poziție câștigătoare deja protejată pe zero pierdere,
        # dacă AI-ul o susține în continuare. Niciodată la o poziție pe pierdere (Paul Tudor Jones: „nu medii pierderile”).
        f["adaugari"] = 0
        if s.get("piramidare", True) and not self._profil_m15():   # [M16] în profilul nou: pași de mărire din reevaluare
            dmap = decided.set_index("symbol")
            for sym, p in list(b.positions.items()):
                if p.get("adaugari", 0) >= 1 or sym not in dmap.index:
                    continue
                r = dmap.loc[sym]
                px = self.prices.get(sym, p["entry"])
                protected = p["side"] * (p["stop"] - p["entry"]) >= 0
                if not protected or p["side"] * r["semnal"] < thr or r["consens"] < int(s.get("consens_min", 2)):
                    continue
                row = r.to_frame().T.reset_index().rename(columns={"index": "symbol"}).infer_objects()
                row = row.assign(spread=self.tickers.get(sym, {}).get("spread", 0.0005),
                                 clasa_cod={"crypto": 0, "actiuni": 1}.get(r["clasa"], 2),
                                 regim=self.regime_now if self.regime_now is not None else -1,
                                 ora=pd.Timestamp(int(r["ts"]), unit="ms").hour)
                mult = float(self.meta.size_multiplier(row)[0])
                dist = abs(px - p["stop"])
                if mult <= 0 or dist <= 0:
                    continue
                res = gate.size(sym, px, r["atr_pct"], maxlev.get(sym, 50), {k: v for k, v in book.items() if k != sym},
                                corr, p["side"], scale * mult, r["vol24"], s["orizont_bare"])
                if res[0] == 0:
                    continue
                risk_target = gate.equity * s["risc_pe_tranzactie_pct"] / 100 * scale * mult
                units = min(res[0], p["size"], risk_target / dist, self._max_adaugare(sym, px))   # [M16 §1B] plafonul DUPĂ execuție
                if units <= 0:
                    continue
                if b.add(sym, units, px, units * dist, spread=self._spread(sym)):
                    f["adaugari"] += 1
                    book = {**self.external, **self._hedge_book(), **b.positions}
                    self.say(f"Adăugat la {sym.split('/')[0]} (câștigătoare, protejată; AI-ul o susține în continuare)")
        # multe oportunități bune: împărțim bugetul de risc al zilei între ele, în loc să refuzăm după primele 3
        budget = gate.room_left(book)
        full = gate.equity * s["risc_pe_tranzactie_pct"] / 100 * scale
        if full > 0 and len(cands) * full > budget > 0:
            scale *= max(budget / (len(cands) * full), 0.1 / s["risc_pe_tranzactie_pct"])
        f["risc_pe_pozitie_pct"] = round(s["risc_pe_tranzactie_pct"] * scale, 3)
        for _, r in cands.iterrows():
            sym, side = r["symbol"], int(np.sign(r["semnal"]))
            px = self.prices.get(sym) or r["c"]
            cf = self._cost_executie(r, sym)
            res = gate.size(sym, px, r["atr_pct"], maxlev.get(sym, 50), book, corr, side, scale * float(r["meta"]),
                            r["vol24"], s["orizont_bare"], cost_frac=cf)
            if res[0] == 0:
                refused[res[1]] = refused.get(res[1], 0) + 1
                cy.marcheaza([sym], cauza_refuz(res[1]), {"motiv": res[1]})
                continue
            units, lev, sd = res
            stop = px * (1 - side * sd)
            parts = [f"{v} {r[v]:+.2f}" for v in VOCI if abs(r[v]) > 0.1]
            why = (f"{'LONG (crește)' if side > 0 else 'SHORT (scade)'}: " + ", ".join(parts) +
                   f" | {int(r['consens'])} voci de acord | mișcare așteptată {r['miscare_asteptata']*100:.2f}%")
            try:
                risk_usd = units * px * (sd + cf)  # pierderea reală la stop (cu costul execuției), după plafoane
                if b.open(sym, side, units, px, stop, lev, why, risk_usd, spread=self._spread(sym)):
                    opened += 1
                    self._agent_executie(sym, side, units, r, r.get("e_net_pb"), "normal", "executat", why,
                                         trade_id=b.positions.get(sym, {}).get("trade_id"), decided=decided)
                    cy.marcheaza([sym], "deschis", {"risc_usd": round(float(risk_usd), 2), "levier": lev})
                    book = {**self.external, **self._hedge_book(), **b.positions}
                    self.say(f"Deschis {sym.split('/')[0]} {why} | levier {lev}x | risc {risk_usd:.2f} USD")
                else:
                    refused["sub cantitatea minimă Kraken"] = refused.get("sub cantitatea minimă Kraken", 0) + 1
                    cy.marcheaza([sym], "lot minim")
            except Exception as e:
                cy.marcheaza([sym], "eroare de execuție", {"eroare": str(e)[:200]})
                self.say(f"Ordin respins la {sym}: {e}", "error")
        f["deschise"] = opened
        f["refuzate_de_risc"] = refused
        invatare = 0
        if self._profil_m15():
            # [M15 §3] și când candidații normali au fost refuzați, coordonatorul completează portofoliul (nu doar la listă goală)
            invatare = self._coordonator_pas(dec_invatare, candles, gate, maxlev, f, "bara")
        elif cands.empty:  # [AI] U1: nicio candidată peste prag (după consens, cost și al doilea creier) -> învățare
            invatare = self._intrare_invatare(dec_invatare, candles, gate, maxlev, f, hedge=False)
        if opened or f.get("adaugari") or invatare:
            try:
                self._hedge()  # pozițiile noi se acoperă în aceeași bară
            except Exception as e:
                self.say(f"Acoperirea cu BTC nu a putut fi ajustată: {e}", "warn")
        if opened:
            self.say(f"{opened} poziții noi deschise în această bară.", phone=True)

    def _coordonator_pas(self, decided, candles, gate, maxlev, f, motiv) -> int:
        """[M15 §3–4] Un singur coordonator al portofoliului simulat (10 / 100 / 100). Evenimentele simultane se combină: cel
        mult o rulare pe secundă; folosește ultimul clasament complet valid. Întoarce câte poziții a deschis."""
        try:
            if not self._profil_m15():
                return 0
            from .portofoliu_m15 import Coordonator
            if getattr(self, "_coord", None) is None:
                self._coord = Coordonator(self)
            if time.time() - getattr(self._coord, "_ultim", 0) < 1.0 and motiv != "bara":
                return 0
            self._coord._ultim = time.time()
            st = self._coord.ruleaza(decided, candles, gate, maxlev, motiv)
            f["portofoliu"] = st.get("afisaj") or st.get("oprit")
            f["portofoliu_deficit"] = st.get("deficit")
            f["portofoliu_refuzuri"] = st.get("refuzuri")
            return int(st.get("deschise_acum") or 0)
        except Exception as e:  # noqa: BLE001 — coordonatorul nu are voie să oprească bucla; eroarea e vizibilă intern
            self.store.log(f"Coordonatorul portofoliului: {e}", "warn")
            return 0

    def _coordonator_dupa_iesire(self):
        """O ieșire (stop, timp, protecție) declanșează imediat căutarea înlocuitorului, cu ultimul clasament complet valid."""
        dec = getattr(self, "decisions", None)
        cache = getattr(self, "_cache", None) or {}
        if dec is None or getattr(dec, "empty", True) or not isinstance(cache, dict) or cache.get("candles") is None:
            return 0
        gate = self._risk_gate()
        if gate.total_breached() or gate.daily_breached() or gate.drawdown_pct() >= 0.9 * self.s["stop_total_pct"]:
            return 0
        maxlev = {m["symbol"]: m["max_levier"] for m in (self.markets or [])}
        n = self._coordonator_pas(dec, cache["candles"], gate, maxlev, self.funnel if isinstance(self.funnel, dict) else {}, "iesire")
        if n:
            try:
                self._hedge()
            except Exception as e:  # noqa: BLE001
                self.say(f"Acoperirea cu BTC nu a putut fi ajustată: {e}", "warn")
        return n

    def _m11_pas(self, decided, voices, top, candles, newest: int):
        """Mandatul 11 §4B: pasul celor trei conturi virtuale pe bara închisă (nu atinge producția; o eroare se scrie în jurnal)."""
        try:
            from .comparatie_m11 import ConturiM11, semnal_fara_kronos_extins
            if getattr(self, "_m11", None) is None:
                self._m11 = ConturiM11(self.store)
            w = self.brain.current_weights(self.regime_now)
            dec_old = self._economic(semnal_fara_kronos_extins(decided, voices, w, set(list(top)[:30]),
                                                               float(getattr(self.brain, "calib", 1.0)), int(self.s["orizont_bare"])), int(newest))
            bar = candles[candles["ts"] == newest][["symbol", "h", "l", "c"]]
            gate = self._risk_gate()
            scale = self.brain.risk_scale() * gate.preventive_scale() * self.longmem.risk_scale()
            out = self._m11.pas(int(newest), self._m11_candidati(decided), self._m11_candidati(dec_old), decided, dec_old, bar,
                                candles, self.s, {k: v.get("spread", 0.0005) for k, v in self.tickers.items()}, scale)
            if self._profil_m15():   # [M15 §1] politica veche în paralel, registru separat, aceleași date și același capital
                hi = dict(zip(bar["symbol"], bar["h"])); lo = dict(zip(bar["symbol"], bar["l"])); cl = dict(zip(bar["symbol"], bar["c"]))
                out["V_politica_veche"] = self._m11.politica_veche(int(newest), decided, hi, lo, cl,
                                                                   {k: v.get("spread", 0.0005) for k, v in self.tickers.items()},
                                                                   {k: v.get("vol24", 0.0) for k, v in self.tickers.items()}, self.s)
            return out
        except Exception as ex:
            self.store.log(f"Conturile de comparație (mandatul 11): {ex}", "warn")
            return {"eroare": str(ex)}

    def _m17_con(self):
        """Conexiunea proprie a portofoliilor M17 (scrieri scurte, fără lacătul contului principal)."""
        import sqlite3
        if self.fast_test:              # testele: nicio conexiune în plus pe bazele temporare (Windows nu le poate șterge altfel)
            return self.store.conn
        c = getattr(self, "_m17_conn", None)
        if c is None:
            c = sqlite3.connect(self.store.path, check_same_thread=False, timeout=30)
            self._m17_conn = c
        return c

    def _m17_sesiune(self):
        try:
            from .company import registry
            from .company.academy import _us_deschis
            acum_ms = int(time.time() * 1000)
            h_ms = int(self.s.get("orizont_bare", 6)) * int(self.bar_ms)
            deschis = _us_deschis(acum_ms) and _us_deschis(acum_ms + h_ms - 60_000)
            from .portofoliu_m15 import e_bursa
            return lambda x: deschis or not e_bursa(x)
        except Exception:  # noqa: BLE001
            return None

    def _m17_antrenare(self, newest: int):
        """Modelul economic se reantrenează o dată pe zi, într-un fir separat, pe conexiunea lui (nu oprește motorul)."""
        import threading
        if self.fast_test or getattr(self, "_m17_fir", None) is not None and self._m17_fir.is_alive():
            return
        if time.time() - getattr(self, "_m17_antrenat_la", 0.0) < 23 * 3600:
            return
        self._m17_antrenat_la = time.time()

        def lucru():
            import sqlite3
            try:
                from . import model_economic as me
                c = sqlite3.connect(self.store.path, timeout=60)
                try:
                    r = me.antreneaza(c, int(self.s.get("orizont_bare", 6)), int(time.time() * 1000))
                finally:
                    c.close()
                self.store.log(f"Modelul economic (M17): {r.get('stare')} — {str(r.get('motiv') or r.get('modele'))[:300]}", "info")
            except Exception as ex:  # noqa: BLE001
                self.store.log(f"Modelul economic (M17) nu s-a putut antrena: {ex}", "warn")
        self._m17_fir = threading.Thread(target=lucru, name="m17-model", daemon=True)
        self._m17_fir.start()

    def _m17_pas(self, decided, candles, newest: int):
        """[M17 §3–4] Pasul portofoliilor paralele pe bara închisă; prognoza modelului economic numai dacă modelul e valid."""
        try:
            from . import politici_m17 as pm17, model_economic as me
            con = self._m17_con()
            self._m17_antrenare(newest)
            pred = None
            try:
                if decided is not None and len(decided) and int(self.bar_ms) == 3_600_000:   # M20: blocat pe alte intervale
                    pred = me.prezice(con, int(newest), list(decided["symbol"]), self.tickers)
            except Exception as ex:  # noqa: BLE001
                self.store.log(f"Modelul economic (M17): prognoza a eșuat: {ex}", "warn")
            out = pm17.pas(con, acum_ms=int(time.time() * 1000), bara_ts=int(newest), decided=decided, candles=candles, tickers=self.tickers,
                           markets=self.markets, s=self.s, bar_ms=int(self.bar_ms), model_pred=pred, in_sesiune=self._m17_sesiune())
            try:   # [M18 §4] modelul de amplitudine, numai jurnal (influență zero)
                from . import amplitudine_m18 as am
                out["amplitudine"] = am.pas(con, candles, int(newest), int(self.bar_ms))
            except Exception as ex:  # noqa: BLE001
                self.store.log(f"Modelul de amplitudine (M18): {ex}", "warn")
            if int(newest // self.bar_ms) % 6 == 0:
                mids = {k: float(v.get("mid") or v.get("last") or 0) for k, v in self.tickers.items() if v}
                pm17.salveaza_verdict(con, int(time.time() * 1000), mids)
            return out
        except Exception as ex:  # noqa: BLE001 — portofoliile paralele nu au voie să oprească motorul
            self.store.log(f"Portofoliile M17: {ex}", "warn")
            return {"eroare": str(ex)}

    def _m11_candidati(self, D: pd.DataFrame) -> pd.DataFrame:
        """Mandatul 11 §4B: aceleași filtre ca `_trade_impl` (prag, consens, cost × cost_x, meta-model > 0), ordinea E_net,
        plus multiplicatorul meta, costul execuției și levierul maxim al pieței. Fără pozițiile producției (conturile
        virtuale își au propriile poziții)."""
        s = self.s
        c = D[pd.to_numeric(D["semnal"], errors="coerce").abs() >= float(s["prag_semnal"])]
        c = c[pd.to_numeric(c["consens"], errors="coerce") >= int(s.get("consens_min", 2))]
        cost = np.array([0.0010 + self.tickers.get(x, {}).get("spread", 0.0005) for x in c["symbol"]], dtype=float)
        c = c[pd.to_numeric(c["miscare_asteptata"], errors="coerce").to_numpy(dtype=float) >= float(s.get("cost_x", 2.0)) * cost]
        if c.empty:
            return c.assign(meta=[], cost_frac=[], max_levier=[])
        c = c.assign(spread=c["symbol"].map(lambda x: self.tickers.get(x, {}).get("spread", 0.0005)),
                     clasa_cod=c["clasa"].map({"crypto": 0, "actiuni": 1}).fillna(2),
                     regim=self.regime_now if self.regime_now is not None else -1,
                     ora=pd.to_datetime(c["ts"], unit="ms").dt.hour)
        c = c.assign(meta=self.meta.size_multiplier(c))
        c = c[c["meta"] > 0]
        maxlev = {m["symbol"]: m["max_levier"] for m in self.markets}
        c = c.assign(cost_frac=[self._cost_executie(r, r["symbol"]) for _, r in c.iterrows()],
                     max_levier=c["symbol"].map(lambda x: maxlev.get(x, 50)))
        if "e_net_pb" in c and len(c):
            c = c.sort_values("e_net_pb", ascending=False, kind="stable")
        return c

    def _eligibile_invatare(self, decided: pd.DataFrame, candles: pd.DataFrame) -> pd.DataFrame:
        """Piețele pe care poate intra o tranzacție de învățare (U1): fără poziție sau acoperire deschisă, active, spread
        < 1%, volum ≥ 250k USD, cu E_net pe ambele laturi. Coloana `_sp` = spreadul de acum (fracție)."""
        b = self.broker
        newest = int(pd.to_numeric(decided["ts"], errors="coerce").max()) if "ts" in decided else None
        inactive = features.piete_inactive(candles, self.tickers, newest, bar_ms=self.bar_ms)
        ocupate = set(b.positions) | set(getattr(b, "hedges", {}) or {}) | set(inactive)
        d = decided[~decided["symbol"].isin(ocupate)].copy()
        tk = {x: (self.tickers.get(x) or {}) for x in d["symbol"]}
        sp = np.array([float(tk[x].get("spread") if tk[x].get("spread") is not None else np.nan) for x in d["symbol"]],
                      dtype=float)
        vol = np.array([float(tk[x].get("vol24") or 0.0) for x in d["symbol"]], dtype=float)
        el = pd.to_numeric(d["e_long_pb"], errors="coerce").to_numpy(dtype=float)
        es = pd.to_numeric(d["e_short_pb"], errors="coerce").to_numpy(dtype=float)
        ok = np.isfinite(sp) & (sp < INVATARE_SPREAD_MAX) & (vol >= INVATARE_VOLUM_MIN) & np.isfinite(el) & np.isfinite(es)
        # 11.12 (sesiunea principală, analiza pierderilor pe 65 de tranzacții închise): 12 intrări pe acțiuni tokenizate
        # deschise cu bursa americană închisă (noaptea, weekend) au făcut −91 USD (−7,6 USD / intrare, de două ori mai rău
        # decât crypto: 40 de intrări, −147 USD, −3,7 USD / intrare). O intrare de învățare pe acțiuni / indici verifică
        # predicția pe orizontul ei numai dacă tot orizontul cade în sesiunea bursei; altfel locul îl ia altă piață
        # (numărul intrărilor de învățare nu scade).
        try:
            from .company import registry
            from .company.academy import _us_deschis
            acum = int(time.time() * 1000)
            h_ms = int(self.s.get("orizont_bare", 6)) * self.bar_ms
            sesiune = _us_deschis(acum) and _us_deschis(acum + h_ms - 60_000)
            if not sesiune:
                from .portofoliu_m15 import e_bursa   # 13.12: o monedă stabilă (fără birou) nu mai anulează regula
                ok &= np.array([not e_bursa(x) for x in d["symbol"]], dtype=bool)
        except Exception:  # regula nu are voie să oprească intrarea de învățare
            pass
        d = d.assign(_sp=sp)
        return d[ok]

    def _umbra_retea(self, decided: pd.DataFrame, candles: pd.DataFrame, newest: int) -> int:
        """[AI] R2, o dată pe bară: pe aceleași piețe eligibile ca intrarea de învățare, ce ar alege E_net și ce ar alege
        rețeaua, pe fiecare latură (`retea_invatare`), ca poarta să le compare după 6 h pe mijloc. Nu decide nimic."""
        try:
            if decided is None or decided.empty or "e_long_pb" not in decided or "e_short_pb" not in decided:
                return 0
            from .brain import inregistreaza_umbra_retea, retea_predictii
            preds, _ = retea_predictii(self.store, int(newest), self.bar_ms)
            if not preds:
                return 0
            return inregistreaza_umbra_retea(self.store, int(newest), self._eligibile_invatare(decided, candles), preds)
        except Exception as e:  # măsura nu are voie să oprească decizia
            self.store.log(f"Umbra rețelei (R2) nu a putut fi salvată: {e}", "warn")
            return 0

    def _agent_executie(self, sym, side, units, r, e_net_pb, sursa, motor, de_ce, trade_id=None, marja_pb=None,
                        decided=None) -> None:
        """Predă decizia agentului de execuție: imediat / limită / numerar pe aceeași cantitate autorizată de risc."""
        try:
            if self.s.get("mod") != "simulare":
                return
            from . import agent_executie
            st = None
            if decided is not None and "ts" in decided:
                st = int(pd.to_numeric(decided["ts"], errors="coerce").max()) + int(self.bar_ms)
            rezumat = None
            if config.DOAR_SIMULARE and getattr(self, "_fir_control", None):
                # La o citire eșuată fără istoric valid, marcăm estimarea de pornire.
                # Nu reluăm parcurgerea istoricului sub încuietorile portofoliului.
                rezumat = getattr(self, "_sinteza_agent", (0, {}))
                if rezumat[0] > time.time()*1000:
                    rezumat = (0, {})
            with self.store._lock:
                agent_executie.inregistreaza(
                    self.store.conn, symbol=sym, sens=int(side), cantitate=float(units), ticker=self.tickers.get(sym) or {},
                    e_net_pb=e_net_pb, spread_pb=self._spread(sym) * 1e4, marja_pb=marja_pb, motor=motor, sursa=sursa,
                    trade_id=trade_id, de_ce_acum=de_ce, vol24=r.get("vol24"), atr_pct=r.get("atr_pct"), semnal_ts=st,
                    orizont_ms=int(self.s.get("orizont_bare", 6)) * int(self.bar_ms),
                    rezumat=rezumat)
        except Exception as e:  # măsura nu are voie să oprească decizia
            self.store.log(f"Agentul de execuție nu a putut înregistra decizia: {e}", "warn")

    def _cash_contrafactual(self, r, side, col, gate, maxlev, candles, f, decided) -> None:
        """CASH din marjă: cea mai bună candidată, dimensionată cu aceleași limite (nimic nu se deschide), merge la agentul
        de execuție ca oportunitate neluată — rezultatul ei se măsoară pe aceeași cantitate, ca să se vadă ce s-a ratat."""
        try:
            sym = r["symbol"]
            px = self.prices.get(sym) or r["c"]
            book = {**self.external, **self._hedge_book(), **self.broker.positions}
            corr = corelatii_pentru_dimensionare(candles, [sym], book)
            res = gate.size(sym, px, r["atr_pct"], maxlev.get(sym, 50), book, corr, side, INVATARE_RISC * gate.preventive_scale(),
                            r["vol24"], self.s["orizont_bare"], cost_frac=self._cost_executie(r, sym))
            if res[0] == 0:
                return
            m = float(r[col]) - float(r["_sp"]) * 1e4
            self._agent_executie(sym, side, res[0], r, float(r[col]), "invatare", "cash",
                                 f"motorul a păstrat numerarul: E_net {float(r[col]):+.1f} pb minus încă un spread "
                                 f"{float(r['_sp']) * 1e4:.1f} pb = marjă {m:+.1f} pb", marja_pb=m, decided=decided)
        except Exception as e:  # noqa: BLE001
            self.store.log(f"Contrafactualul CASH nu a putut fi înregistrat: {e}", "warn")

    def _intrare_invatare(self, decided: pd.DataFrame, candles: pd.DataFrame, gate, maxlev: dict, f: dict,
                          hedge: bool = True, acum_ms: int | None = None) -> int:
        """[AI] U1: cel mult o intrare de învățare pe bară, doar în simulare, când nicio candidată nu trece pragul.
        Ritmul: sub INVATARE_TINTA_ZI intrări în ultimele 24 h (toate, inclusiv cele peste prag) și cel puțin
        INVATARE_PAS_ORE de la ultima intrare. Latura: cea cu mai puține intrări de învățare în ultimele 24 h (la egalitate,
        cea cu E_net maxim), ca să se învețe pe LONG și pe SHORT, nu doar pe direcția în care e înclinat modelul (pe 7–8.12
        ansamblul a spus SHORT pe 96% din piețe). Piața: E_net maxim pe latura aleasă, spread < 1%, volum ≥ 250k USD,
        piață activă, fără poziție deschisă. Mărimea: RiskGate.size cu 25% din riscul normal (limitele neschimbate).
        Întoarce 1 dacă a deschis, altfel 0; motivul apare în `funnel["invatare"]`."""
        s, b = self.s, self.broker
        if getattr(b, "selectiv", False):
            f["invatare"] = "studiu în umbră, fără intrare sub prag"
            return 0
        try:
            if s.get("mod") != "simulare" or getattr(b, "mode", None) != "simulare":
                return 0  # în mod real nu se schimbă nimic
            if decided is None or decided.empty or "e_long_pb" not in decided or "e_short_pb" not in decided:
                f["invatare"] = "fără scorul economic (E_net)"
                return 0
            acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
            ora = 3_600_000
            rows = self.store.query("SELECT entry_ts, side, why FROM trades WHERE mode = ? AND entry_ts >= ?",
                                    ("simulare", acum - 24 * ora))
            inv = [r for r in rows if str(r[2] or "").startswith(ETICHETA_INVATARE)]
            f["intrari_24h"], f["invatare_24h"] = len(rows), len(inv)
            if len(rows) >= INVATARE_TINTA_ZI:
                f["invatare"] = f"ținta zilei atinsă ({len(rows)} intrări în 24 h)"
                return 0
            ultima = max((int(r[0]) for r in rows), default=None)
            if ultima is not None and acum - ultima < INVATARE_PAS_ORE * ora - 10 * 60_000:
                f["invatare"] = f"următoarea la {INVATARE_PAS_ORE} h după ultima intrare"
                return 0
            d = self._eligibile_invatare(decided, candles)
            f["invatare_eligibile"] = int(len(d))
            if d.empty:
                f["invatare"] = "nicio piață lichidă liberă (spread < 1%, volum ≥ 250k USD)"
                return 0
            if s.get("invatare_marja_spread"):
                # Scenariu de execuție adversă: spread dublu la ambele execuții.
                # E_net include deja costul de bază; aici scădem doar diferența.
                spread_pb = d["_sp"] * 10_000
                long = d["e_long_pb"] - spread_pb
                short = d["e_short_pb"] - spread_pb
                valid = np.isfinite(spread_pb) & (spread_pb >= 0)
                long = long.where(valid & np.isfinite(long))
                short = short.where(valid & np.isfinite(short))
                best_long = long.dropna().max() if long.notna().any() else -np.inf
                best_short = short.dropna().max() if short.notna().any() else -np.inf
                if max(best_long, best_short) <= 0:
                    side_c = 1 if best_long >= best_short else -1
                    m_c = long if side_c > 0 else short
                    rc = d.loc[m_c.idxmax()] if m_c.notna().any() else d.iloc[0]
                    col_c = "e_long_pb" if side_c > 0 else "e_short_pb"
                    f["invatare_decizie"] = {
                        "decizie": "CASH", "piata": rc["symbol"], "directie": "LONG" if side_c > 0 else "SHORT",
                        "e_net_pb": round(float(rc[col_c]), 1), "spread_pb": round(float(rc["_sp"]) * 1e4, 1),
                        "marja_pb": round(float(m_c.max()), 1) if m_c.notna().any() else None}
                    f["invatare"] = (f"CASH: marjă netă insuficientă la spread dublu (cea mai bună: {rc['symbol'].split('/')[0]} "
                                     f"{f['invatare_decizie']['directie']}, E_net {f['invatare_decizie']['e_net_pb']:+.1f} pb, spread "
                                     f"{f['invatare_decizie']['spread_pb']:.1f} pb, marjă {f['invatare_decizie']['marja_pb']} pb)")
                    self._cash_contrafactual(rc, side_c, col_c, gate, maxlev, candles, f, decided)
                    return 0
                side = 1 if best_long >= best_short else -1
                col = "e_long_pb" if side > 0 else "e_short_pb"
                margin = long if side > 0 else short
                d = d.assign(_marja=margin).loc[margin > 0].sort_values(
                    ["_marja", "symbol"], ascending=[False, True])
            else:
                n_long = sum(1 for r in inv if str(r[1]) == "long")
                n_short = len(inv) - n_long
                if n_long != n_short:
                    side = 1 if n_long < n_short else -1
                else:
                    side = 1 if float(d["e_long_pb"].max()) >= float(d["e_short_pb"].max()) else -1
                col = "e_long_pb" if side > 0 else "e_short_pb"
                d = d.sort_values(col, ascending=False, kind="stable")
            # [AI] R2: rețeaua alege piața (pe latura din U1) numai cu poarta deschisă: alegerea ei a bătut alegerea E_net pe
            # mijloc, după cost, pe ≥ 48 de bare verificate (t ajustat ≥ 2). Altfel, ca până acum: E_net maxim.
            pr = (getattr(getattr(self, "brain", None), "retea_poarta", None) or {})
            alege_retea = ""
            if pr.get("deschisa"):
                from .brain import RETEA_MIN_PIETE, ordine_retea, retea_predictii
                newest_r = int(pd.to_numeric(decided["ts"], errors="coerce").max()) if "ts" in decided else None
                preds, _ = retea_predictii(self.store, newest_r, self.bar_ms)
                dr = ordine_retea(d, preds, side)
                if len(dr) >= RETEA_MIN_PIETE:
                    d = dr
                    alege_retea = (f"aleasă de rețea (poarta R2: {float(pr.get('dif_pb') or 0):+.1f} pb față de E_net pe "
                                   f"{int(pr.get('bare') or 0)} bare, t {float(pr.get('t_ajustat') or 0):.1f}), ")
            # 25% din riscul normal, fix: înmulțit și cu prudența AI-ului (0,5 cât nu e validat, 0,5 la piață nevăzută, 0,6 la
            # stres) ar coborî sub pragul RiskGate de 0,1% și nicio intrare n-ar mai trece. Prudența la -7% rămâne.
            scale = INVATARE_RISC * gate.preventive_scale()
            book = {**self.external, **self._hedge_book(), **b.positions}
            thr = float(s["prag_semnal"])
            refuzate = {}
            for _, r in d.head(5).iterrows():  # dacă riscul o refuză (grup corelat), următoarea pe aceeași latură
                sym = r["symbol"]
                px = self.prices.get(sym) or r["c"]
                corr = corelatii_pentru_dimensionare(candles, [sym], book)
                cf = self._cost_executie(r, sym)
                res = gate.size(sym, px, r["atr_pct"], maxlev.get(sym, 50), book, corr, side, scale, r["vol24"],
                                s["orizont_bare"], cost_frac=cf)
                if res[0] == 0:
                    refuzate[res[1]] = refuzate.get(res[1], 0) + 1
                    f.setdefault("invatare_refuzuri", {})[sym] = res[1]
                    continue
                units, lev, sd = res
                stop = px * (1 - side * sd)
                cons = r.get("consens", 0)
                cons = int(cons) if cons == cons and cons is not None else 0
                parts = [f"{v} {r[v]:+.2f}" for v in VOCI if v in r and r[v] == r[v] and abs(r[v]) > 0.1]
                if alege_retea:
                    alege = alege_retea + f"prezicerea rețelei {float(r['_retea']):+.2f}, E_net {float(r[col]):+.1f} pb, "
                else:
                    alege = f"E_net {float(r[col]):+.1f} pb, "
                marja = float(r["_marja"]) if "_marja" in r and r["_marja"] == r["_marja"] else None
                if marja is not None:
                    alege += f"spread {float(r['_sp']) * 1e4:.1f} pb, marjă rămasă la spread dublu {marja:+.1f} pb, "
                why = (f"{ETICHETA_INVATARE} {'LONG (crește)' if side > 0 else 'SHORT (scade)'}: {alege}"
                       f"cel mai bun {'LONG' if side > 0 else 'SHORT'} din {len(d)} piețe lichide | semnal AI "
                       f"{float(r['semnal']):+.2f} (pragul {thr:.2f}), {cons} voci de acord"
                       + (f" ({', '.join(parts)})" if parts else "") +
                       f" | ieșire la stop sau după {int(s.get('orizont_bare', 6))} h | risc {INVATARE_RISC * 100:.0f}% din normal")
                risk_usd = units * px * (sd + cf)  # pierderea reală la stop: 25% din risc, cu costul execuției
                if b.open(sym, side, units, px, stop, lev, why, risk_usd, spread=self._spread(sym)):
                    f["invatare"] = f"deschisă: {sym.split('/')[0]} {'LONG' if side > 0 else 'SHORT'}"
                    f["invatare_decizie"] = {"decizie": "DESCHIDE", "piata": sym, "directie": "LONG" if side > 0 else "SHORT",
                                             "e_net_pb": round(float(r[col]), 1), "spread_pb": round(float(r["_sp"]) * 1e4, 1),
                                             "marja_pb": None if marja is None else round(marja, 1)}
                    self._agent_executie(sym, side, units, r, float(r[col]), "invatare", "executat", why,
                                         trade_id=b.positions.get(sym, {}).get("trade_id"), marja_pb=marja, decided=decided)
                    f["invatare_simbol"] = sym
                    self.say(f"Deschis {sym.split('/')[0]} {why} | levier {lev}x | risc {risk_usd:.2f} USD")
                    if hedge:
                        try:
                            self._hedge()
                        except Exception as e:
                            self.say(f"Acoperirea cu BTC nu a putut fi ajustată: {e}", "warn")
                    return 1
                refuzate["sub cantitatea minimă Kraken"] = refuzate.get("sub cantitatea minimă Kraken", 0) + 1
            f["invatare"] = "refuzată de risc: " + ", ".join(f"{k} ({v})" for k, v in refuzate.items())
            return 0
        except Exception as e:  # învățarea nu are voie să oprească tranzacționarea normală
            self.store.log(f"Intrarea de învățare nu a putut fi evaluată: {e}", "warn")
            return 0

    # ---------- bucla principală ----------
    def bootstrap(self):
        self.progress = {"etapa": "încarc piețele", "pct": 0}
        self.load_markets()
        if config.DOAR_SIMULARE and not self.fast_test and self.feed is not None:
            self._porneste_control()
            self._porneste_observator()
        self.progress = {"etapa": "descarc istoric", "pct": 0}
        self.update_candles()
        self._stiri_initiale = bool(config.DOAR_SIMULARE and not self.fast_test and self.feed is not None)
        if not self._stiri_initiale:
            self.progress = {"etapa": "citesc știrile", "pct": 100}
            try:
                n = self.news.collect(backfill=True)
                self.say(f"{n} știri noi în memorie")
                self.news.update_reactions(self._istoric_preturi(), self.classes(), self.leaders())
            except Exception as e:
                self.say(f"Știri indisponibile momentan: {e}", "warn")
        if not self.state.get("arhiva_gdelt") and not self.fast_test:
            def _arhiva():
                n = self.news.backfill_gdelt(days=90, stop_event=self._stop)
                self.state["arhiva_gdelt"] = True; self._save_state()
                self.news.update_reactions(self._istoric_preturi(), self.classes(), self.leaders())
                self.say(f"Arhiva de știri GDELT (90 de zile): {n} știri adăugate în memoria evenimentelor")
            threading.Thread(target=_arhiva, daemon=True).start()
        if not self.fast_test:
            threading.Thread(target=self.study_15y, daemon=True, name="istoric15-zilnic").start()
        if not self.state.get("funding_istoric") and hasattr(self.ex, "funding_history") and not self.fast_test:
            def _funding():
                since = int(time.time() * 1000) - 200 * 86400_000
                n = 0
                for m in self.markets:
                    try:
                        rows = self.ex.funding_history(m["symbol"], since)
                        self.store.executemany("INSERT OR REPLACE INTO funding VALUES (?,?,?)",
                                               [(m["symbol"], t, r) for t, r in rows])
                        n += len(rows)
                    except Exception:
                        pass
                    time.sleep(0.2)
                self.state["funding_istoric"] = True; self._save_state()
                self.say(f"Istoricul ratelor de finanțare descărcat ({n} valori): intră în învățare la următoarea antrenare.")
            threading.Thread(target=_funding, daemon=True).start()
        if not self.brain.models or time.time() - self.brain.last_train > self.s["reantrenare_ore"] * 3600:
            self.progress = {"etapa": "antrenez creierul", "pct": 100}
            self.train("(prima pornire)" if not self.brain.models else "")
        self.progress = {"etapa": "activ", "pct": 100}

    def run(self):
        """[13.12, M18] Firul buclei nu mai are voie să moară: 13.12 11:58 o eroare „database is locked”, urmată de o a doua
        excepție în tratarea ei (scrierea pe stderr), a oprit definitiv firul — fără bare, fără decizii, cu pagina în viață.
        Orice excepție scăpată din buclă se înregistrează (cu stiva) și bucla repornește după 5 s, fără un nou bootstrap."""
        while not self._stop.is_set():
            try:
                self._run_impl()
                return
            except BaseException as e:  # noqa: BLE001
                try:
                    self.store.log(f"Bucla motorului a căzut și repornește: {e!r} — {traceback.format_exc()[-1500:]}", "error")
                except Exception:  # noqa: BLE001
                    pass
                if self._stop.wait(5):
                    return

    def _colectare_stiri(self):
        if not getattr(self, "_stiri_initiale", False):
            n = self.news.collect()
            self._citire_stiri = dict(ts=time.time(), noi=int(n or 0), arhiva=False)
            return n
        # Același fir serial pentru prima citire și cele periodice. Istoricul importat
        # nu este o știre în timp real și nu declanșează o decizie suplimentară.
        self._stiri_initiale = False
        n = self.news.collect(backfill=True)
        self._citire_stiri = dict(ts=time.time(), noi=int(n or 0), arhiva=True)
        self.say(f"{n} știri noi în memorie")
        return 0

    def _run_impl(self):
        while not self._stop.is_set() and not getattr(self, "_bootstrap_ok", False):
            try:
                self.bootstrap()
                self._bootstrap_ok = True
                break
            except Exception as e:
                self.progress = {"etapa": "aștept conexiunea la Kraken", "pct": 0}
                self.say(f"Nu mă pot conecta la Kraken: {e}. Reîncerc în 30 s.", "error")
                self._stop.wait(30)
        if getattr(self, "_bucla_pregatita", False):
            self._bucla()
            return
        self._bucla_pregatita = True
        try:  # [CONT] A8: cronometrul buclei (stopuri neverificate, p50/p95 pe pași, CPU/RAM); doar măsoară
            from .contabilitate_performanta import instaleaza
            instaleaza(self)
        except Exception as e:
            self.store.log(f"Cronometrul buclei nu a pornit: {e}", "warn")
        try:  # [CONT] A8 pasul 2: știrile (12 s / citire) în firul lor; stopurile nu mai așteaptă după ele
            from .contabilitate_fir import FirSecundar
            self._fir_stiri = FirSecundar("stiri", self._colectare_stiri, 120.0)
        except Exception as e:
            self._fir_stiri = None
            self.store.log(f"Firul știrilor nu a pornit (citesc în buclă, ca înainte): {e}", "warn")
        try:  # [CONT] A8 pasul 3: lumânările barei noi și reacțiile la știri în firele lor (pornite de buclă, nu de ceas)
            from .contabilitate_fir import FirSecundar
            self._fir_lumanari = FirSecundar("lumanari", lambda: self.update_candles(), float("inf"))
            self._fir_reactii = FirSecundar("reactii", lambda: self.news.update_reactions(
                self._istoric_preturi(int(time.time() * 1000) - 400 * 86400_000), self.classes(), self.leaders()),
                float("inf"))
        except Exception as e:
            self._fir_lumanari = self._fir_reactii = None
            self.store.log(f"Firele barei nu au pornit (descarc în buclă, ca înainte): {e}", "warn")
        try:  # [13.12] paznicul buclei: stivele firelor pe disc dacă bucla stă > 3 min (numai măsură)
            from .paznic_bucla import Paznic
            self._paznic = Paznic(config.DATA_DIR / "fire_blocate.txt",
                                  jurnal=lambda m: self.store.log(m, "warn")).porneste()
        except Exception as e:
            self._paznic = None
            self.store.log(f"Paznicul buclei nu a pornit: {e}", "warn")
        self._bucla()

    def _bucla(self):
        last_news = 0; last_react = 0; last_long = time.time()
        self._pornit_la = time.monotonic()
        while not self._stop.is_set():
            if getattr(self, "_paznic", None) is not None:
                self._paznic.bate()
            try:
                self.s = config.load()
                if self._fir_control is None:
                    self.tick()
                    self._ultim_control = time.monotonic()
                else:
                    if not self._fir_control.is_alive():
                        self._porneste_control()
                    if not self._control_gata.wait(2):
                        continue
                    self._auxiliare_tick()
                    if (self._inlocuire.is_set() and self._control_actual() and not getattr(self,"_hedge_amanat",False)
                            and (not hasattr(self.store,"incearca_stop_simulat")
                                 or self.store.incearca_stop_simulat(lambda: None))):
                        self._inlocuire.clear()
                        with self._portofoliu_lock:
                            if self._profil_m15() and self.s.get("pornit") and not self.state.get("oprit_total") and not self.state.get("pauza_pana_la"):
                                self._coordonator_dupa_iesire()
                cur_bar = int(time.time() * 1000) // self.bar_ms * self.bar_ms - self.bar_ms
                behind = self.last_bar_ts is None or cur_bar > self.last_bar_ts
                # [CONT] A8 pasul 3: lumânările barei se descarcă în firul lor; bucla verifică stopurile între timp, iar
                # bara (decizia, tranzacționarea) pornește în firul buclei când sunt gata, fără a doua descărcare
                fl = getattr(self, "_fir_lumanari", None)
                ocupat = fl is not None and fl.in_curs()
                for reusit, r, _d, _la in (fl.pas() if fl is not None else ()):
                    ocupat = True
                    self._force_decide.clear()          # o decizie cerută între timp de o știre se face acum
                    if not reusit:
                        self.say(f"Eroare temporară (lumânări): {r}", "warn")
                        continue
                    self._lumanari_descarcate = True    # `on_bar` nu le mai descarcă a doua oară
                    self.on_bar()
                if not ocupat and (self._force_decide.is_set() or (behind and time.time() - self._bar_attempt > 30)):
                    self._bar_attempt = time.time()  # dacă Kraken n-a publicat încă bara, reîncerc peste 30 s, nu la 2 s
                    if fl is not None:
                        fl.porneste()
                    else:
                        self._force_decide.clear()
                        self.on_bar()
                if self._fir_stiri is not None:  # [CONT] A8: rezultatul citirii, efectele rămân în firul buclei
                    for reusit, n, _durata, _la in self._fir_stiri.pas(0. if config.DOAR_SIMULARE and self._fir_control else None):
                        if not reusit:
                            self.say(f"Eroare temporară (știri): {n}", "warn")
                        elif n:
                            self.say(f"{n} știri noi")
                            self.check_important_news()  # știre importantă: decizie imediată pe piețele afectate
                elif time.time() - last_news > 120:
                    last_news = time.time()
                    n = self._colectare_stiri()
                    if n:
                        self.say(f"{n} știri noi")
                        self.check_important_news()  # știre importantă: decizie imediată pe piețele afectate
                # M26 și M31 continuă imediat. Rapoartele grele așteaptă prima decizie (max. 120 s).
                pregatit = self._gata_pentru_rapoarte()
                if (not config.DOAR_SIMULARE or self._fir_control is None) and pregatit and time.time() - getattr(self, "_last_1m", 0) > 300 and not self.fast_test:  # prețurile la minut
                    self._last_1m = time.time()
                    threading.Thread(target=self._neuronal_minut, daemon=True).start()
                if (not config.DOAR_SIMULARE or self._fir_control is None) and pregatit and time.time() - getattr(self, "_last_acad", 0) > 300 and not self.fast_test:  # academia companiei (umbră)
                    self._last_acad = time.time()
                    threading.Thread(target=self._academie, daemon=True).start()
                if pregatit and time.time() - last_react > 3600:
                    last_react = time.time()
                    threading.Thread(target=self._safe, args=(self.universe.update_all,), daemon=True, name="piete-studiu").start()
                    threading.Thread(target=self._neuronal, daemon=True).start()  # rețeaua care crește singură (umbră)
                    threading.Thread(target=self._companie, daemon=True).start()  # compania, în umbră (MANDAT_COMPANIE)
                    if getattr(self, "_fir_reactii", None) is not None:  # [CONT] A8 pasul 3: în firul lor (1,6–6,5 s)
                        self._fir_reactii.porneste()
                    else:
                        self.news.update_reactions(self._istoric_preturi(int(time.time() * 1000) - 400 * 86400_000),
                                                   self.classes(), self.leaders())
                for reusit, r, _d, _la in (self._fir_reactii.pas() if getattr(self, "_fir_reactii", None) else ()):
                    if not reusit:
                        self.say(f"Eroare temporară (reacții la știri): {r}", "warn")
                if time.time() - last_long > 24 * 3600:  # o dată pe zi: zilele noi din cei 15 ani + semnalele de azi
                    last_long = time.time()
                    threading.Thread(target=self.study_15y, daemon=True, name="istoric15-zilnic").start()
                self._faza_motor = "Cercetare"
                self._cercetare_m19()   # [M18/M19] colectorul Kraken, studiul știrilor: fire proprii, fără bază ținută
                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                if self.state.get("rutina_zi") != today and not self._daily_busy:
                    self._daily_busy = True
                    threading.Thread(target=self.daily, args=(today,), daemon=True, name="rutina-zilnica").start()
                # [AI] P0.3 + [LAB] rularea 21: o încercare în fiecare oră, la ≥ 2 min după oră (înainte: la 6 ore)
                incearca, descarca = validare_cotatii.planifica(time.time(), self._spread_ist_incercare,
                                                                self.state.get("spread_istoric_ts"))
                if not self.fast_test and not self._spread_ist_busy and incearca:
                    self._spread_ist_incercare = time.time()
                    threading.Thread(target=self._safe, args=(self._spread_istoric, descarca), daemon=True, name="spread-orar").start()
                retrain = time.time() - self.brain.last_train > self.s["reantrenare_ore"] * 3600
                if not self._train_lock.locked() and (retrain or (self.brain.struggling and time.time() - self.brain.last_train > 6 * 3600)):
                    threading.Thread(target=self.train, args=("(programat)" if retrain else "(AI-ul greșește, reînvăț)",),
                                     daemon=True, name="antrenare-creier").start()
            except Exception as e:
                if "database is locked" in str(e):
                    try:   # [13.12] cine ține baza: stivele TUTUROR firelor în clipa erorii (cel mult o dată la 10 min)
                        self._dump_blocaj()
                    except Exception:  # noqa: BLE001
                        pass
                try:   # [13.12] tratarea erorii nu are voie să arunce (stderr lipsă sub pythonw, baza ocupată la scriere)
                    self.say(f"Eroare temporară: {e}", "warn")
                    self.store.log("Stiva erorii temporare: " + traceback.format_exc()[-1500:], "warn")
                except Exception:  # noqa: BLE001
                    pass
                try:
                    traceback.print_exc()
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(5)
            fl = getattr(self, "_fir_lumanari", None)
            if fl is not None and fl.in_curs():
                fl.asteapta(2)  # [CONT] A8 pasul 3: tot 2 s între verificări, dar bara pornește imediat ce lumânările sunt gata
            else:
                self._stop.wait(2)

    def _porneste_studii_separate(self):
        """Registrele de studiu separate (simulare, fără ordine). Fiecare pornește numai cu fișierul lui din rădăcină; dacă un modul
        lipsește sau e defect, se notează în jurnal și pornirea motorului continuă neschimbată."""
        for nume, steag, fir in (("scalp_colector", "SCALP_COLECTOR", "scalp-colector"), ("scalp_registru", "SCALP_REGISTRU", "scalp-registru"),
                                 ("astra_m41", "ASTRA_LUCRU", "astra-birou"), ("finantare_v2", "FINANTARE_V2", "finantare-v2"),
                                 ("selectie_m43", "SELECTIE_M43", "selectie-m43"), ("selectie_m43_net", "SELECTIE_M43_NET", "selectie-m43-net"),
                                 ("laborator_virtual", "LABORATOR_VIRTUAL", "laborator-virtual"), ("laborator_oglinda", "LABORATOR_OGLINDA", "laborator-oglinda"),
                                 ("registru_oportunitati", "REGISTRU_OPORTUNITATI", "registru-oportunitati"),
                                 ("plan_pv", "PLAN_PV", "plan-pv"), ("directia_lenta", "DIRECTIA_LENTA", "directia-lenta"),
                                 ("model_zilnic", "MODEL_ZILNIC", "model-zilnic"), ("cont_ai", "CONT_AI", "cont-ai"),
                                 ("plasa", "PLASA_LIVE", "plasa-adanca"), ("curajos", "CONT_CURAJOS", "cont-curajos"),
                                 ("creiere", "CREIERE", "fabrica-creiere"), ("dirijor", "DIRIJOR", "dirijor"),
                                 ("oracol", "ORACOL", "colector-oracol"), ("atelier", "ATELIER", "atelier"),
                                 ("straturi", "STRATURI", "straturi"), ("geometrie", "GEOMETRIE", "geometrie"),
                                 ("bursa", "BURSA", "cont-bursa")):
            if not (config.ROOT / steag).exists():
                continue
            try:
                if (config.ROOT / steag).read_text(encoding="utf-8-sig", errors="replace").split()[:1] == ["0"]:
                    continue                 # studiu oprit fără ștergere: steagul începe cu 0, iar registrul lui rămâne pe disc
            except OSError:
                pass
            if steag == "MODEL_ZILNIC" and (config.ROOT / steag).read_text(encoding="utf-8-sig").strip() != "1":
                continue
            try:
                import importlib
                m = importlib.import_module(f".{nume}", __package__)
                threading.Thread(target=m.ruleaza, args=(self, config.DATA_DIR), daemon=True, name=fir).start()
            except Exception as ex:  # noqa: BLE001
                try:
                    self.store.log(f"{nume} nu a pornit: {type(ex).__name__}: {str(ex)[:160]}", "warn")   # numai jurnalul local, fără notificări
                except Exception:  # noqa: BLE001
                    pass

    def _tine_registrele(self, perioada_s: float = 300.0):
        """[25.12] Registrele M38 (trend) și M39 (VWAP) se aduceau la zi numai când cineva deschidea pagina „Ansamblu”. Acum le cheamă și
        motorul, la 5 minute, ca pagina. `raspuns` pornește el un singur fir de calcul, cu limita lui de timp (10, respectiv 2 minute), și
        citește baza numai în citire: aici nu se ia lacătul motorului și nu se atinge niciun ordin."""
        import importlib
        spus = {}
        while not self._stop.wait(perioada_s):
            if not self._gata_pentru_rapoarte():
                continue
            for nume in ("trend_m38", "vwap_m39"):
                try:
                    er = importlib.import_module(f".{nume}", __package__).raspuns(self.store.path, config.DATA_DIR).get("eroare")
                except Exception as ex:  # noqa: BLE001 — un registru defect nu îl oprește pe celălalt
                    er = f"{type(ex).__name__}: {str(ex)[:160]}"
                if er and er != spus.get(nume):
                    try:
                        self.store.log(f"{nume}: registrul nu a fost adus la zi: {er}", "warn")
                    except Exception:  # noqa: BLE001
                        pass
                spus[nume] = er

    def start(self):
        if not self.fast_test:
            from .harta_fire import comutare_rapida
            comutare_rapida()                          # [24.12] un fir primește GIL-ul în ~1 ms, nu în 5–15 ms
        self._fir_analiza = threading.Thread(target=self.run, daemon=True, name="analiza-piete")
        self._fir_analiza.start()
        if not self.fast_test and self.s.get("mod") == "simulare":
            from .company import statie
            from .studiu_m31 import Studiu
            statie.porneste_placa(self._stop)
            if config.DOAR_SIMULARE:
                from .companie_m26 import compara_stiri
                from .company import cercetare_m33
                from .ritm_e2 import ruleaza as studiaza_cotatii
                threading.Thread(target=studiaza_cotatii, args=(self,config.DATA_DIR), daemon=True,
                                 name="cercetare-cotatii-e2").start()
                threading.Thread(target=self._servicii_studiu, daemon=True, name="planificator-studiu").start()
                self._porneste_studii_separate()   # [ASTRA 02 §10] scalp + Astra: un modul defect nu are voie să oprească pornirea restului
                threading.Thread(target=self._tine_registrele, daemon=True, name="registre-trend-vwap").start()
                threading.Thread(target=self._veghe_control, daemon=True, name="masurare-control").start()
                threading.Thread(target=cercetare_m33.urmareste, args=(self,config.DATA_DIR), daemon=True,
                                 name="cercetare-birouri").start()
                threading.Thread(target=compara_stiri, args=(self, config.DATA_DIR), daemon=True,
                                 name="qwen-evaluare").start()
            self.studiu = Studiu(self, config.DATA_DIR)
            self.studiu.start()

    def _gata_pentru_rapoarte(self):
        return (not config.DOAR_SIMULARE or self.fast_test or self.last_bar_ts is not None
                or time.monotonic()-getattr(self, "_pornit_la", -1e9) >= 120)

    def _porneste_observator(self):
        # [M26] ciclul permanent 60 → 60: firul observatorului la secundă și lucrătorul lui (numai simulare, fără ordine)
        if self.s.get("mod") == "simulare" and self.s.get("cercetare_m26", True):
            try:
                if getattr(self, "_m26", None) is None:
                    from .companie_m26 import CompanieM26
                    self._m26 = CompanieM26(self)
                self._m26.porneste()
                if config.DOAR_SIMULARE and getattr(self._m26, "obs", None) is not None and not hasattr(self._m26.obs, "rapid"):
                    from .tranzactionabil_m31 import UrmatorulPas
                    self._m26.obs.rapid = UrmatorulPas(config.DATA_DIR / "urmatorul_pas_m31.json")
            except Exception as ex:  # noqa: BLE001
                if str(ex) != getattr(self, "_m26_err", None):
                    self._m26_err = str(ex)
                    self.store.log(f"M26 nu a pornit: {ex}", "warn")

    def _cercetare_m19(self):
        """Colectorul Kraken Futures la 6 h și studiul știri → piețe legate o dată pe zi, fiecare în firul lui (o singură
        instanță), numai în afara testelor. Eșecurile se scriu în jurnal; nimic de aici nu atinge ordinele."""
        if self.fast_test:
            return
        acum = time.time()
        self._porneste_observator()
        # M24 • candidat de cercetare la ore UTC fixe, un singur fir, bază auxiliară.
        if (self.s.get("mod") == "simulare" and self.s.get("cercetare_m24", True)
                and int(self.bar_ms) == 3_600_000 and self.s.get("orizont_bare", 6) == 6
                and acum - getattr(self, "_puls24", 0) >= 300):
            fir24 = getattr(self, "_fir24", None)
            if fir24 is None or not fir24.is_alive():
                self._puls24 = acum
                def m24():
                    t0 = time.time()
                    d24 = config.DATA_DIR / "m24"
                    rez24 = {}
                    try:
                        from . import invata_m24, control_m24
                        rez24 = invata_m24.ciclu(self.store.path, d24)
                        if rez24.get("stare") not in ("astept_ora", "astept_fotografie"):
                            if control_m24.actualizeaza(self.store.path, d24):
                                # o dată pe termen: rapoartele mai costisitoare (conturi zilnice, componente, reintrări)
                                from . import conturi_m24, agenti_m24
                                conturi_m24.scrie(self.store.path, d24)
                                agenti_m24.scrie(self.store.path, d24, invata_m24.raport(d24))
                    except Exception as exc:
                        self.store.log(f"M24, cercetare amânată: {exc}", "warn")
                    # [M24] restul pașilor rulează independent: o eroare într-unul nu oprește ceilalți
                    stare = {"ciclu": rez24}
                    try:   # [M25 §2.6] specificația contractelor (pasul și minimul cantității) pentru loturile compensării
                        spec = {m["symbol"]: {k: m.get(k) for k in ("pas_cantitate", "min_cantitate", "contract")} for m in (self.markets or [])}
                        if spec:
                            (d24 / "specificatii.json").write_text(json.dumps(spec), encoding="utf-8")
                    except Exception:  # noqa: BLE001
                        pass
                    try:   # [M25 §3] politica de continuare după 6 h, paralelă, pe intrările înghețate ale registrului M21
                        from . import continuare_m25, emitent_m21
                        d25 = config.DATA_DIR / "m25"
                        from . import stiri_m26
                        d26 = config.DATA_DIR / "m26"
                        c25 = continuare_m25.ciclu(config.DATA_DIR / "m21" / "registru.db", d25,
                                                   emitent_m21.finantare_din(config.DATA_DIR / "m21" / "kraken"),
                                                   stiri=lambda sym, a, b: stiri_m26.numara(d26, sym, a, b))   # [M26 §1] instantaneul știrilor
                        stare["continuare"] = {k: v for k, v in c25.items() if k != "raport"}
                        d25.mkdir(parents=True, exist_ok=True)
                        tmp = d25 / "stare_m25.json.tmp"
                        tmp.write_text(json.dumps({"calculat_la": int(time.time() * 1000), "continuare": c25.get("raport") or c25},
                                                  ensure_ascii=False, default=str), encoding="utf-8")
                        tmp.replace(d25 / "stare_m25.json")
                    except Exception as exc:  # noqa: BLE001
                        stare["continuare"] = {"eroare": str(exc)[:200]}
                    for nume, fn in (("compensare", lambda: __import__("pariuai.compensare_m24", fromlist=["x"]).actualizeaza(self.store.path, d24)),
                                     ("ipoteza", lambda: __import__("pariuai.progres_m24", fromlist=["x"]).inregistreaza_ipoteza(d24))):
                        try:
                            stare[nume] = fn()
                        except Exception as exc:  # noqa: BLE001
                            stare[nume] = {"eroare": str(exc)[:200]}
                    try:
                        from . import invata_m24, agenti_m24, progres_m24, sanatate_m24
                        rap = invata_m24.raport(d24)
                        try:   # registrul agenților se recalculează o dată pe termen (mai sus); aici doar se citește
                            ag = json.loads((d24 / "agenti.json").read_text(encoding="utf-8"))
                        except Exception:  # noqa: BLE001
                            ag = agenti_m24.scrie(self.store.path, d24, rap)
                        stare["progres"] = progres_m24.curba(rap)
                        stare["verificare"] = sanatate_m24.verifica(d24)
                        stare["sanatate"] = sanatate_m24.sanatate(self, d24, round(time.time() - t0, 2))
                        try:
                            ver = json.loads((config.DATA_DIR / "supraveghetor.json").read_text(encoding="utf-8")).get("versiune_buna")
                        except Exception:  # noqa: BLE001
                            ver = None
                        stare["afisaj"] = sanatate_m24.stare_afisata(d24, rap, ag, ver)
                        if stare["verificare"].get("cod") != getattr(self, "_cod_verif24", None):
                            self._cod_verif24 = stare["verificare"].get("cod")
                            self.store.log(f"M24 verificare: {stare['verificare'].get('stare')} — {stare['verificare'].get('urmatoarea_actiune')}")
                    except Exception as exc:  # noqa: BLE001
                        stare["eroare"] = str(exc)[:200]
                    try:
                        tmp = d24 / "stare_m24.json.tmp"
                        tmp.write_text(json.dumps(stare, ensure_ascii=False, default=str), encoding="utf-8")
                        tmp.replace(d24 / "stare_m24.json")
                    except Exception:  # noqa: BLE001
                        pass
                self._fir24 = threading.Thread(target=m24, name="m24-6h", daemon=True)
                self._fir24.start()
        f = getattr(self, "_fir_colector", None)
        if (f is None or not f.is_alive()) and acum - getattr(self, "_colector_la", 0.0) > 6 * 3600:
            self._colector_la = acum

            def col():
                try:
                    from . import colector_kraken
                    r = colector_kraken.ruleaza(config.DATA_DIR / "kraken")
                    ok = sum(1 for v in r.values() for x in v.values() if "eroare" not in x)
                    self.store.log(f"Colectorul Kraken (M18): {ok} serii la zi din {sum(len(v) for v in r.values())}", "info")
                except Exception as ex:  # noqa: BLE001
                    self.store.log(f"Colectorul Kraken (M18): {ex}", "warn")
            self._fir_colector = threading.Thread(target=col, name="colector-kraken", daemon=True)
            self._fir_colector.start()
        g = getattr(self, "_fir_studiu_stiri", None)
        if (g is None or not g.is_alive()) and acum - getattr(self, "_studiu_stiri_la", 0.0) > 24 * 3600:
            self._studiu_stiri_la = acum

            def st():
                try:
                    from . import studiu_stiri_m19
                    r = studiu_stiri_m19.ruleaza(self.store.path, config.DATA_DIR / "studiu_stiri_m19.json")
                    self.store.log(f"Studiul știri → piețe legate (M19): {r.get('stare')}", "info")
                except Exception as ex:  # noqa: BLE001
                    self.store.log(f"Studiul știri → piețe legate (M19): {ex}", "warn")
            self._fir_studiu_stiri = threading.Thread(target=st, name="studiu-stiri-m19", daemon=True)
            self._fir_studiu_stiri.start()
        # [M21] emitentul prospectiv: un fir permanent, cu ceasul serverului Kraken; predicții înaintea rezultatului, cont virtual M21
        em21 = getattr(self, "_fir_emitent_m21", None)
        if (em21 is None or not em21.is_alive()) and acum - getattr(self, "_emitent_m21_la", 0.0) > 600:
            self._emitent_m21_la = acum
            try:
                from . import emitent_m21
                self.emitent_m21 = emitent_m21.Emitent(config.DATA_DIR / "m21", log=lambda m, n="info": self.store.log(m, n))
                self._fir_emitent_m21 = threading.Thread(target=self.emitent_m21.ruleaza, args=(True,), name="emitent-m21", daemon=True)
                self._fir_emitent_m21.start()
            except Exception as ex:  # noqa: BLE001
                self.store.log(f"Emitentul M21 nu a pornit: {ex}", "warn")
        # [M22 §1.3] supraveghetorul independent al programului M21 (alt fir decât emitentul): alertă la termen lipsă
        if acum - getattr(self, "_superv_m21_la", 0.0) > 60:
            self._superv_m21_la = acum
            try:
                from . import registru_m21
                sv = registru_m21.supraveghere(config.DATA_DIR / "m21" / "registru.db", int(acum * 1000),
                                               pornit_la_ms=int(getattr(self, "_emitent_m21_la", acum) * 1000))
                import json as _js
                (config.DATA_DIR / "m21").mkdir(parents=True, exist_ok=True)
                (config.DATA_DIR / "m21" / "supraveghere_m21.json").write_text(_js.dumps(sv, ensure_ascii=False), encoding="utf-8")
                for a in sv.get("alerte", []):
                    if a not in getattr(self, "_alerte_m21", set()):
                        self.store.log(f"Supraveghere M21: {a}", "warn")
                self._alerte_m21 = set(sv.get("alerte", []))
            except Exception:  # noqa: BLE001
                pass
        # [M20] cercetarea zilnică: piață / reziduu / combinat la 6 h și 24 h, martori, surse și voci, model înghețat, selecție
        k = getattr(self, "_fir_cercetare_m20", None)
        if (self._gata_pentru_rapoarte() and (k is None or not k.is_alive()) and acum - getattr(self, "_cercetare_m20_la", 0.0) > 24 * 3600
                and (config.DATA_DIR / "kraken" / "PF_XBTUSD_mark_1h.csv").exists()):
            self._cercetare_m20_la = acum

            def cm():
                try:
                    from . import cercetare_m20
                    r = cercetare_m20.ruleaza(config.DATA_DIR / "kraken", config.DATA_DIR / "m20", self.store.path)
                    el = sum(1 for v in (r.get("stari") or {}).values() if str((v or {}).get("stare", "")).startswith("eliminat"))
                    self.store.log(f"Cercetarea M20: {len(r.get('stari') or {})} configurații, {el} eliminate, "
                                   f"model înghețat {(r.get('model_inghetat') or {}).get('sha_model', '—')} ({r.get('durata_s')} s)", "info")
                except Exception as ex:  # noqa: BLE001
                    self.store.log(f"Cercetarea M20: {ex}", "warn")
            self._fir_cercetare_m20 = threading.Thread(target=cm, name="cercetare-m20", daemon=True)
            self._fir_cercetare_m20.start()

    def _dump_blocaj(self):
        """La „database is locked”: firul care ține tranzacția de scriere deschisă e prins în mijlocul lucrului (fișier, nu bază)."""
        if time.time() - getattr(self, "_blocaj_dump_la", 0.0) < 600:
            return
        self._blocaj_dump_la = time.time()
        from .paznic_bucla import stive
        with open(config.DATA_DIR / "blocaje_baza.txt", "a", encoding="utf-8") as f:
            f.write(f"===== {time.strftime('%Y-%m-%d %H:%M:%S')} database is locked =====\n" + stive() + "\n")

    # ---------- creșterea zilnică ----------
    def _neuronal(self):
        """Un pas pe oră al rețelei care crește singură (pariuai/neuronal.py). În umbră: nu schimbă nicio decizie."""
        try:
            from . import neuronal
            neuronal.pas(self.store.path, config.DATA_DIR, self.say)
        except Exception as e:
            self.store.log(f"Rețeaua care crește singură: {e}", "warn")
        # [AI] M12 (Cosmin, 10.12 08:28), pasul (a): rețeaua de levier, în umbră. Pe scenariile virtuale ale laboratorului
        # (M3) învață CÂT să se intre (multiplicatorul riscului, 0–3); îl scrie în `levier_umbra` și îl verifică după 6 h.
        # Nu schimbă nicio mărime sau tranzacție; intră în decizii doar după brațul [LAB] (b) și cifrele lui.
        try:
            from . import levier
            levier.pas(self.store.path, config.DATA_DIR, self.say)
        except Exception as e:
            self.store.log(f"Rețeaua de levier: {e}", "warn")

    def _companie(self):
        """Un ciclu orar al companiei (pariuai/company, mandatul din 10.12), în UMBRĂ: birouri -> CIO -> CRO -> evidență,
        evaluare după maturizare. Nu trimite ordine și nu schimbă nicio decizie a contului principal."""
        try:
            from .company import orchestration
            orchestration.ciclu(self.store.path)
        except Exception as e:
            self.store.log(f"Compania (umbră): {e}", "warn")

    def _academie(self):
        """Academia companiei (pariuai/company/academy, mandatul din 10.12): cei 200 de analiști scriu prognozele barei noi
        înainte de rezultat, se scorează barele maturizate, se examinează candidații. În UMBRĂ: nu trimite ordine și nu
        schimbă nicio decizie a contului. La 5 minute; când nu e nimic nou, pasul durează câteva milisecunde."""
        try:
            from .company import academy, baseline
            try:                                    # o singură dată: copia verificată a bazei și manifestul stării inițiale
                m = baseline.asigura(self.store.path, config.DATA_DIR)
                if m:
                    self.say(f"Compania: starea inițială salvată ({m['copie_bytes'] / 1e6:.0f} MB, restaurare verificată: "
                             f"{'da' if m['restaurare_verificata'] else 'NU'}).")
            except Exception as e:
                self.store.log(f"Starea inițială a companiei: {e}", "warn")
            try:                                    # măsurarea stației (mandatul 06): un fir separat, pornit o singură dată; numai citire
                from .company import statie
                statie.porneste(self.store.path)
            except Exception as e:
                self.store.log(f"Măsurarea stației: {e}", "warn")
            try:                                    # executantul de lucrări (11.12): instalări / probe de modele fără nimeni la calculator
                from .company import lucrari
                lucrari.porneste()
                # mandatul 11 §2: serviciul Kronos pe placa video (proces separat, ~23 h, repus când se încheie)
                if (lucrari.radacina() / "modele" / "env_kronos").exists():
                    self._kronos_svc = lucrari.asigura_serviciu("kronos_svc", "kronos_serviciu.py", "kronos", "gpu_kronos", 24 * 60)
            except Exception as e:
                self.store.log(f"Executantul de lucrări: {e}", "warn")
            from . import calcul_simulare
            inceput = time.time()
            self.stare_academie = dict(ts=inceput, stare="Evaluare în curs")
            r = (calcul_simulare.ruleaza(self, "academie") if calcul_simulare.disponibil(self)
                 else academy.pas(self.store.path))
            self.stare_academie = dict(ts=time.time(), secunde=round(time.time()-inceput,2),
                stare="Rezervare ocupată" if r.get("sarit") else "Așteaptă date noi" if r.get("nimic_nou") else "Evaluare încheiată",
                bare=r.get("bare_noi",0), prognoze=r.get("prognoze",0), scoruri=r.get("scoruri",0))
            if r.get("sarit") and calcul_simulare.disponibil(self):
                # Nu dublăm studiile unui alt deținător și nu întârziem următoarea cerere de rezervare.
                return
            try:                                    # mandatul 10: generația și învățarea au pasul lor la ~5 minute (nu doar la bare noi)
                from .company import generatia
                g = generatia.pas_periodic(self.store.path)
                for k in ("generatia", "invatare", "recensamant", "influenta", "organizare"):
                    if isinstance(g.get(k), dict) and g[k].get("eroare"):
                        self.store.log(f"Compania ({k}): {g[k]['eroare']}", "warn")
            except Exception as e:
                self.store.log(f"Generația / învățarea: {e}", "warn")
            if r.get("bare_noi", 0) > 1 or r.get("schimbari"):
                self.say(f"Academia: {r.get('bare_noi', 0)} bare noi, {r.get('prognoze', 0)} prognoze, "
                         f"{r.get('schimbari', 0)} schimbări la examen ({r.get('durata_ms', 0) / 1000:.1f} s).")
        except Exception as e:
            self.stare_academie = dict(ts=time.time(), stare="Reîncercare", eroare=type(e).__name__)
            self.store.log(f"Academia (umbră): {e}", "warn")

    def _arhiveaza_masurari(self):
        """Un punct în lucru rămâne vizibil până la salvare. Nicio așteptare în control."""
        from queue import Empty
        from contextlib import closing
        while not self._stop.is_set():
            if getattr(self.store, "_jurnal_simulare", None):
                try:
                    self.store.goleste_jurnal_simulare()
                except sqlite3.Error:
                    pass  # se reia tot lotul, arhivarea capitalului are prioritate
            try:
                mutari = getattr(self, "_mutari_stop", None)
                if mutari:
                    from .stop_m24 import inregistreaza
                    for _ in range(min(len(mutari), 16)):
                        args, kw = mutari[0]
                        confirmare = []
                        try:
                            self.store.incearca_stop_simulat(lambda: confirmare.append(inregistreaza(self.store,*args,**kw)))
                        except sqlite3.Error:
                            break
                        if not confirmare or not confirmare[0]:
                            break
                        mutari.popleft()
                punct = self._masurari.get(timeout=1)
            except Empty:
                continue
            self._punct_in_lucru = punct[0]
            salvat = False
            while not self._stop.is_set():
                try:
                    if not salvat:
                        with closing(sqlite3.connect(self.store.path, timeout=1)) as db, db:
                            db.execute("INSERT OR REPLACE INTO equity VALUES (?,?,?)", punct)
                        salvat = True
                    # Dacă scrierea cronometrului eșuează, nu repetăm tranzacția confirmată.
                    self._cronometru.scrie()
                    self._eroare_masurare = None
                    self._punct_in_lucru = None
                    self._masurari.task_done()
                    break
                except Exception as exc:
                    etapa = "cronometru" if salvat else "equity"
                    cod = getattr(exc, "sqlite_errorname", None) or type(exc).__name__
                    self._eroare_masurare = etapa + " / " + cod
                    self._reincercari_masurare = getattr(self, "_reincercari_masurare", 0) + 1
                    self._stop.wait(.5 if cod in ("SQLITE_BUSY", "SQLITE_LOCKED") else 2.)

    def _servicii_studiu(self):
        """Un singur planificator. Niciun studiu nu așteaptă închiderea analizei principale."""
        from .contabilitate_fir import FirSecundar
        servicii = [FirSecundar("antrenare-minut", self._neuronal_minut, 300.),
                    FirSecundar("academie-periodica", self._academie, 300.)]
        while not self._stop.is_set():
            if self._control_gata.wait(1):
                stiri = getattr(self, "_fir_stiri", None)
                if stiri and not stiri.in_curs() and time.time()-stiri.ultima_pornire>stiri.interval_s:
                    stiri.porneste()
                for serviciu in servicii:
                    for ok, _, _, _ in serviciu.pas():
                        if not ok:
                            self.store.log(f"Pas nereușit în {serviciu.nume}. Reîncerc la termen.", "warn")
                self._stop.wait(1)

    def _veghe_control(self):
        """Localizează așteptările fără să citească variabile, argumente sau conținut financiar."""
        import sys
        while not self._stop.wait(1):
            fir = self._fir_control
            if not fir or not fir.ident or not getattr(self,"_ultim_control",None):
                continue
            durata = time.monotonic() - self._ultim_control
            if durata < 5:
                continue
            def locuri(frame):
                nume = []
                while frame and len(nume) < 8:
                    if "pariuai" in frame.f_code.co_filename:
                        nume.append(frame.f_code.co_name)
                    frame = frame.f_back
                return nume
            stive = sys._current_frames()
            self.diagnostic_control = dict(ts=time.time(), durata=round(durata,1),
                control=locuri(stive.get(fir.ident)), analiza=locuri(stive.get(self._fir_analiza.ident)),
                baza=locuri(stive.get(getattr(self.store._lock,"owner",None))))
            del stive

    def _neuronal_minut(self):
        """O singură rulare pe fereastră nouă, inclusiv imediat după repornire."""
        from . import neuronal
        inceput = time.time()
        self.minut33 = dict(stare="Colectare", ts=inceput)
        try:
            r = neuronal.colecteaza_1m(self.ex, self.store.path, dict(self.tickers))
            self.minut33 = dict(stare="Verificare", ts=inceput, **r)
            ultime = max((x[0] for x in self.store.query(
                "SELECT MAX(ts) FROM candles_1m GROUP BY symbol")), default=None)
            anterior = None
            if self.store.query("SELECT 1 FROM sqlite_master WHERE name='neuronal_istoric_1m'"):
                anterior = self.store.query("SELECT MAX(ts) FROM neuronal_istoric_1m")[0][0]
            grup = neuronal.MINUT["grup_ms"]
            complet = ((ultime+60_000)//grup-1)*grup if ultime else None
            if not complet or time.time()*1000-complet > 15*60_000:
                self.minut33.update(stare="Lipsesc prețuri recente", ultima=anterior)
                return
            if anterior and complet <= anterior:
                self.minut33.update(stare="Așteaptă o bară nouă", ultima=anterior)
                return
            self.minut33.update(stare="Antrenare", ultima=anterior)
            from . import calcul_simulare
            rez = (calcul_simulare.ruleaza(self, "minut") if calcul_simulare.disponibil(self)
                   else neuronal.pas(self.store.path, config.DATA_DIR, cfg=neuronal.MINUT))
            ultim = self.store.query("SELECT MAX(ts) FROM neuronal_istoric_1m")[0][0] if not (
                rez.get("eroare") or rez.get("sarit")) else anterior
            stare = ("Eroare de antrenare" if rez.get("eroare") else rez.get("sarit") or
                     ("Predicții salvate" if ultim and ultim != anterior else "Așteaptă date complete"))
            self.minut33 = dict(stare=stare, ts=time.time(), ultima=ultim, neuroni=rez.get("neuroni"),
                                exemple=rez.get("randuri"), secunde=rez.get("secunde"), **r)
            if rez.get("eroare"):
                self.store.log("Rețeaua la minut · "+str(rez["eroare"]).split(":")[0][:60], "warn")
        except Exception as exc:
            self.minut33 = dict(stare="Reîncercare · "+type(exc).__name__, ts=time.time())
            self.store.log("Rețeaua la minut · "+type(exc).__name__, "warn")

    def daily(self, today: str):
        """O dată pe zi (UTC): +1 loc de poziție, o piață nouă de studiu, o strategie nouă în laborator,
        promovarea unei strategii care bate clar producția, piețele noi listate pe Kraken."""
        try:
            s = config.load()
            done = []
            if s.get("pozitie_in_plus_zilnic", True):
                n = min(int(s["max_pozitii"]) + 1, int(s.get("plafon_pozitii", 200)))
                if s.get("mod") == "simulare" and s.get("profil_m15", False):
                    n = min(n, 100)                       # [M15 §3] plafonul rămâne 100 în orice condiții
                if n != int(s["max_pozitii"]):
                    config.save({"max_pozitii": n}); done.append(f"poziții maxime {n}")
            if s.get("piata_noua_zilnic", True):
                try:
                    name = self.universe.add_next({m["base"].upper() for m in self.markets})
                    if name:
                        done.append(f"piață nouă de studiu: {name}")
                except Exception as e:
                    self.say(f"Piața nouă de studiu nu a putut fi adăugată azi: {e}", "warn")
            if s.get("strategie_noua_zilnic", True):
                done.append(f"strategie nouă în laborator: {self.lab.add_daily_strategy(s)}")
            if s.get("promovare_automata", True):
                cand = self.lab.promotion_candidate()
                if cand:
                    changes = self.lab.promote(cand, s)
                    config.save(changes)
                    self.say(f"Laboratorul a promovat strategia „{cand['nume']}”: a bătut producția {cand['zile']} zile "
                             f"(t = {cand['t']}, {cand['fata_de_productie_pct']:+.2f}% în plus). Setări noi: {changes}", phone=True)
            from .exchange import KrakenExchange
            if isinstance(self.ex, KrakenExchange):
                before = {m["symbol"] for m in self.markets}
                self.ex._markets = None
                self.load_markets()
                new = [m["symbol"].split("/")[0] for m in self.markets if m["symbol"] not in before]
                if new:
                    done.append(f"piețe noi pe Kraken: {', '.join(new)}")
            self.s = config.load()
            self.state["rutina_zi"] = today; self._save_state()
            self.say("Creșterea de azi: " + "; ".join(done) if done else "Creșterea de azi: nimic nou.")
        except Exception as e:
            self.say(f"Creșterea zilnică a eșuat: {e}", "warn")
        finally:
            self._daily_busy = False

    # ---------- poarta pentru bani reali ----------
    def gate_real(self) -> dict:
        t, v = self._gate_cache
        if v is not None and time.time() - t < 60:
            return v
        v = self._gate_real()
        self._gate_cache = (time.time(), v)
        return v

    def _gate_real(self) -> dict:
        """Dovezile cerute înainte de primul euro real. Calculate pe rezultatele simulării.
        [LAB] U7: condițiile statistice (30 de zile, LCB 95% pe blocuri de 5 zile, aceeași limită valabilă la verificarea
        zilnică, DSR cu toate încercările din registru, o creștere și o scădere a pieței trecute cu profit) vin din
        `validare_poarta`; cerințele protocolului (90 de zile, 620 de tranzacții, MDD < 7%) rămân. Pe bani reali trebuie
        să fie active limitele de pierdere ale lui Cosmin (stop zilnic ≤ 3%, stop total ≤ 10%); pe demo le poate scoate,
        poarta doar arată că atunci rămâne închisă. Numai citire: nu schimbă nicio setare."""
        from . import validare_poarta, contabilitate_poarta
        coh = contabilitate_poarta.cohorta(self.store, "simulare")  # [CONT] A5: doar tranzacțiile primare
        eqd = self.store.df("SELECT ts, equity FROM equity WHERE mode='simulare' ORDER BY ts")
        zile = 0 if eqd.empty else int((eqd["ts"].iloc[-1] - eqd["ts"].iloc[0]) / 86400)
        peak = eqd["equity"].cummax() if not eqd.empty else pd.Series([1.0])
        dd = float(((peak - eqd["equity"]) / peak).max() * 100) if not eqd.empty else 0.0
        try:
            st = validare_poarta.din_store(self.store, "simulare", float(self.s.get("capital_simulare", 10000.0)))
        except Exception as e:  # poarta rămâne închisă dacă statistica nu se poate calcula
            st = {"trecut": False, "conditii": [{"cerinta": "Poarta statistică (U7)", "valoare": f"eroare: {str(e)[:80]}",
                                                 "ok": False}], "cat_mai_lipseste": "statistica nu s-a putut calcula"}
        try:
            sz, stt = float(self.s.get("stop_zilnic_pct", 3.0)), float(self.s.get("stop_total_pct", 10.0))
        except (TypeError, ValueError):
            sz, stt = float("inf"), float("inf")
        lim_ok = sz <= 3.0 and stt <= 10.0
        # Filtru conservator. Sursa equity este comună întregii simulări.
        # Orice exercițiu cunoscut (inclusiv deschis) împiedică atribuirea ei
        # strategiei primare. Nu scădem P&L la închidere din capitalul marcat.
        ex_inchise = coh["invatare"]
        ex_deschise = coh["invatare_deschise"]
        separat = ex_inchise == 0 and ex_deschise == 0
        atribuire = {
            "cod": "SURSA_EQUITY",
            "cerinta": "Istoricul de capital folosit la validare fără exerciții identificate",
            "valoare": ("Fără exerciții identificate în trades" if separat else
                        f"Capital comun cu {ex_inchise} exerciții închise și {ex_deschise} deschise. "
                        "Lipsește seria distinctă a strategiei primare."),
            "ok": separat,
        }
        checks = [
            {"cerinta": "Minimum 90 de zile de simulare (protocol)", "valoare": f"{zile} zile", "ok": zile >= 90},
            contabilitate_poarta.rand_poarta(coh),
            atribuire,
        ] + [{"cerinta": c["cerinta"], "valoare": c["valoare"], "ok": bool(c["ok"])} for c in st["conditii"]] + [
            {"cerinta": "Scăderea maximă sub 7%", "valoare": f"{dd:.1f}%", "ok": dd < 7 and zile > 0},
            {"cerinta": "Limitele de pierdere active (stop zilnic ≤ 3%, stop total ≤ 10%)",
             "valoare": f"{sz:g}% / {stt:g}%" + ("" if lim_ok else "; scoase pe demo, se repun înainte de bani reali"),
             "ok": lim_ok},
        ]
        return {"trecut": all(c["ok"] for c in checks), "verificari": checks, "cohorta": coh,
                "cat_mai_lipseste": st.get("cat_mai_lipseste") if separat else atribuire["valoare"],
                "statistica": {k: v for k, v in st.items() if k != "conditii"}}

    @_serial_portofoliu
    def rearm(self):
        eq = self.broker.equity(self.prices)
        self.state.update({"oprit_total": False, "pauza_pana_la": None, f"maxim_{self.s['mod']}": eq})
        self._save_state()
        config.save({"pornit": True}); self.s = config.load()
        self.say(f"Robot rearmat de tine. Noul maxim de referință: {eq:,.2f} USD.")

    # ---------- pentru interfață ----------
    def snapshot(self) -> dict:
        b = self.broker
        eq = b.equity(self.prices) if self.prices else None
        pos = []
        for sym, p in b.positions.items():
            px = self.prices.get(sym, p["entry"])
            pnl = p["side"] * p["size"] * (px - p["entry"])
            pos.append({"simbol": sym, "nume": sym.split("/")[0], "directie": "LONG" if p["side"] > 0 else "SHORT",
                        "intrare": p["entry"], "pret": px, "stop": p["stop"], "levier": p["leverage"],
                        "pnl": round(pnl, 2), "pnl_pct": round(100 * p["side"] * (px / p["entry"] - 1), 2),
                        "motiv": p["why"]})
        opp = []
        if not self.decisions.empty:
            for _, r in self.decisions.head(30).iterrows():  # numai afișajul; lista completă, paginată: /api/ciclu/lista
                opp.append({"simbol": r["symbol"], "nume": r["symbol"].split("/")[0], "clasa": r["clasa"],
                            "semnal": round(float(r["semnal"]), 3), "consens": int(r["consens"]),
                            "miscare_pct": round(float(r["miscare_asteptata"]) * 100 * np.sign(r["semnal"]), 2),
                            "e_net_pb": round(float(r["e_net_pb"]), 1) if "e_net_pb" in r and r["e_net_pb"] == r["e_net_pb"] else None,
                            "cost_pb": round(float(r["cost_pb"]), 1) if "cost_pb" in r and r["cost_pb"] == r["cost_pb"] else None,
                            "semnal_rang": round(float(r["semnal_rang"]), 3) if "semnal_rang" in r and r["semnal_rang"] == r["semnal_rang"] else None,
                            "voci": {v: round(float(r[v]), 2) for v in VOCI},
                            "levier": market_leverage(self.s, r["symbol"],
                                                      next((m["max_levier"] for m in self.markets if m["symbol"] == r["symbol"]), 50))})
        trades = self.store.df("SELECT symbol, side, entry, exit, pnl, reason, leverage, exit_ts FROM trades "
                               "WHERE exit_ts IS NOT NULL AND mode=? ORDER BY exit_ts DESC LIMIT 30", (b.mode,))
        stats = self.store.query("SELECT COUNT(*), SUM(pnl>0), SUM(pnl) FROM trades WHERE exit_ts IS NOT NULL AND mode=?", (b.mode,))[0]
        curve = self.store.df("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts DESC LIMIT 1500", (b.mode,)).iloc[::-1]
        cap = self.state.get(f"maxim_{self.s['mod']}") or self.s["capital_simulare"]
        notional = sum(abs(p["size"] * self.prices.get(sym, p["entry"])) for sym, p in b.positions.items())
        hedges = []
        for sym, h in (getattr(b, "hedges", {}) or {}).items():
            px_h = self.prices.get(sym, h["entry"])
            notional += abs(h["units"]) * px_h
            hedges.append({"simbol": sym, "nume": sym.split("/")[0], "directie": "LONG" if h["units"] > 0 else "SHORT",
                           "intrare": h["entry"], "pret": px_h, "notional": round(abs(h["units"]) * px_h, 2),
                           "pnl": round(h["units"] * (px_h - h["entry"]), 2)})
        acop_pnl = self.store.query("SELECT SUM(pnl) - SUM(fee) FROM acoperire WHERE mode=?", (b.mode,)) \
            if self.store.query("SELECT name FROM sqlite_master WHERE name='acoperire'") else [[0]]
        return {
            "setari": config.public_view(self.s), "progres": self.progress, "capital": eq, "maxim": cap,
            "levier_efectiv": round(notional / eq, 2) if eq else 0.0,
            "prag_stop_total": round(cap * (1 - self.s["stop_total_pct"] / 100), 2),
            "prag_stop_zi": round((self.state.get("capital_inceput_zi") or cap) * (1 - self.s["stop_zilnic_pct"] / 100), 2),
            "inceput_zi": self.state.get("capital_inceput_zi"), "pauza": self.state.get("pauza_pana_la"),
            "oprit_total": self.state.get("oprit_total"), "pozitii": pos, "oportunitati": opp, "oportunitati_total": int(len(self.decisions)) if self.decisions is not None else None,
            "acoperire": hedges, "acoperire_realizat": round(acop_pnl[0][0] or 0.0, 2),
            "tranzactii": trades.to_dict("records"),
            "statistici": {"nr": stats[0] or 0, "castigatoare": stats[1] or 0, "pnl_total": round(stats[2] or 0, 2)},
            "curba": curve.to_dict("records"), "stiri": self.news.recent(20), "creier": self.brain.status(self.regime_now),
            "kronos": "activ" if self.kronos.predictor else (self.kronos.error or "neinstalat"),
            "istoric15": {**self.longmem.status(), "progres": getattr(self, "longmem_progress", "în așteptare")},
            "mesaje": self.messages[:40], "piete": len(self.markets), "ultima_bara": self.last_bar_ts,
            "palnie": self.funnel, "externe": len(self.external),
            "regim": self.regime_model.name(self.regime_now) if self.regime_now is not None else "se învață",
            "harta": [{**h, "urmator": h["urmator"].split("/")[0], "lider": h["lider"].split("/")[0]} for h in self.harta[:15]],
            "meta": self.meta.report, "catalog": self.catalog, "stres": self.stress,
            "ntfy": self.s.get("ntfy_subiect"),
            "sursa_preturi": self.price_source, "flux": self.feed.status() if self.feed else None,
            "reactie_stiri_ms": self.fast_ms,
            "laborator": self._lab_view(), "piete_studiu": self.universe.listing()[:60],
            "contabilitate": self.paper.situatie_contabila(),
            "profil_spread": self.profil_spread,
            "amanari_iesire": self.amanari_iesire,
        }

    def _lab_view(self) -> dict:
        t, v = getattr(self, "_lab_cache", (0.0, None))
        if v is not None and time.time() - t < 60:
            return v
        try:
            v = {"validare": self.lab.validare_raport(), "strategii": self.lab.ranking(self.s)[:40],
                 "studiu": self.lab.study_report(7)}
        except Exception as e:
            v = {"eroare": str(e)[:200]}
        self._lab_cache = (time.time(), v)
        return v
