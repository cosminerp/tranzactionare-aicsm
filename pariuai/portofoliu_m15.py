"""Mandatul 15 §3–§4: coordonatorul unic al portofoliului simulat (minimum 10, țintă 100, plafon 100 de poziții).

Activ NUMAI în simularea locală cu brokerul fictiv (`Engine._profil_m15`); în orice alt mod nu e apelat deloc. Nu schimbă
limitele proprietarului (riscul pe tranzacție, stopul zilnic, stopul total, levierul global, capitalul): lucrează în
interiorul lor, cu un buget propriu de risc simultan (inițial 1,2% din capital, configurabil).

Ordinea, la fiecare apel (bară nouă, ieșire pe stop sau la timp, pornire / reconciliere):
 1. opririle globale și ieșirile de protecție au rulat deja (motorul le face înainte); după o oprire globală nu se completează;
 2. se numără numai pozițiile PRINCIPALE executate (acoperirile, adăugările, ordinele în așteptare și laboratorul nu ocupă locuri);
    intențiile rezervate și neconfirmate consumă capacitate și risc până la reconciliere;
 3. lista COMPLETĂ a oportunităților admisibile (cotație bilaterală proaspătă, spread < 1%, volum ≥ 250k USD, fără predicția
    oprită deja pe stop), câte o rută pe activ economic (XBT/BTC, XDG/DOGE normalizate), clasată după E_net pe latura mai bună,
    cu penalizarea riscului comun recalculată după fiecare selecție; fără trunchiere la primele cinci;
 4. sub 10: cele mai bune decizii fezabile în același ciclu — cu estimări negative, lotul minim viabil din bugetul de explorare,
    eticheta „învățare impusă”; între 10 și 100: toate locurile fezabile, avantajul net întâi, apoi explorare diversificată;
 5. se oprește la 100 sau la epuizarea resurselor / listei; deficitul, refuzurile pe regulă și următorul eveniment se scriu intern
    (7 piețe fezabile → 7/100, deficit 3); nimic nu se inventează;
 6. fiecare ordin se revalidează înainte de execuție; nicio rotație artificială (o poziție nu se închide ca să facă loc);
 7. o singură cale de scriere în broker (`PaperBroker.open`, care refuză suprascrierea) și o intenție cu cheie unică de
    idempotență (simbol : bara : latura) scrisă ÎNAINTE de execuție, confirmată după; la repornire intențiile rămase se reconciliază.

Dimensionarea (§4): risc_alocat / (distanța stopului + costul dus-întors + rezerva de salt + finanțarea adversă), fiecare cost o
singură dată; plafonată de noționalul disponibil (levierul global), plafonul pe poziție, lichiditate și minimul de 10 USD;
rotunjită în JOS la pasul cantității, apoi riscul recalculat. Riscul planificat nu garantează pierderea maximă (saltul)."""
from __future__ import annotations

import json
import math
import time

import numpy as np
import pandas as pd

VERSIUNE = "m22-portofoliu-cro-1"
EPS_SENS_PB = 0.5        # M19: |E_long − E_short| sub 0,5 pb (după rotunjirea la 0,1 pb) = NEUTRU, nu LONG implicit
PLAFON_PONDERE = 2.0           # M17: o poziție cu avantaj primește cel mult de 2 ori riscul de bază (fără concentrare pe o prognoză)
MINIM, TINTA, PLAFON = 10, 100, 100
LEVIER_BAZA_MAX = 3            # peste acest levier se urcă numai cu avantaj validat (treptele din levier_m32), nu din setare
BUGET_PCT = 1.2                # % din capital: riscul simultan al acestui portofoliu (ipoteză inițială configurabilă)
EXPLORARE_FRACTIE = 0.40       # din bugetul portofoliului, pentru loturile de explorare
GRUP_FRACTIE = 0.25            # un grup corelat (> 0,7, aceeași latură): cel mult 25% din bugetul portofoliului
NOTIONAL_MIN = 10.0
SPREAD_MAX, VOL_MIN = 0.01, 250_000.0
COT_MAX_S = 180                # cotația mai veche decât atât: piața nu e executabilă acum
FEE, SLIP = 0.0005, 0.0003
REZERVA_SALT = 0.002           # 0,2% din noțional: rezerva pentru execuția stopului după un salt
LICHIDITATE_FRACTIE = 0.001    # noționalul ≤ 0,1% din volumul pe 24 h
ETICHETA = "[învățare] [portofoliu]"
# [M22+ 13.12] regulile CRO-ului companiei, din auditul zilei (costul mediu 29–37 pb/tranzacție, ansamblul sub aleator la 6 h,
# „Impuls 6 h” singurul peste aleator, 290 LONG −295 USD într-o piață în scădere). Nu schimbă limitele proprietarului.
SPREAD_EXERCITIU = 0.0015      # exercițiile de învățare (peste minimul de 10) numai pe piețe cu spread ≤ 0,15%
REGIM_PRAG = 0.01              # BTC ±1% pe 72 h (și același semn pe 24 h) = regim de piață; altfel neutru
NORMALIZARE = {"XBT": "BTC", "XDG": "DOGE"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS m15_intentii (cheie TEXT PRIMARY KEY, ts INTEGER, simbol TEXT, bara_ts INTEGER, sens INTEGER, cantitate REAL,
  risc_usd REAL, notional REAL, tip TEXT, stare TEXT, trade_id INTEGER, motiv TEXT, versiune TEXT);
CREATE TABLE IF NOT EXISTS m15_stare (ts INTEGER PRIMARY KEY, motiv TEXT, deschise INTEGER, tinta INTEGER, deficit INTEGER, fezabile INTEGER,
  deschise_acum INTEGER, refuzuri TEXT, buget TEXT, urmatorul_eveniment TEXT);
CREATE TABLE IF NOT EXISTS m19_decizii (bara_ts INTEGER, simbol TEXT, ts INTEGER, e_long_pb REAL, e_short_pb REAL, e_long_rot REAL,
  e_short_rot REAL, eticheta TEXT, sens INTEGER, grup TEXT, ales INTEGER, motiv TEXT, versiune TEXT, PRIMARY KEY (bara_ts, simbol, ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m23_enet (cheie TEXT PRIMARY KEY, trade_id INTEGER, simbol TEXT, sens INTEGER, tip TEXT, e_net REAL,
  miscare_pb REAL, taxe_pb REAL, spread_pb REAL, finantare_pb REAL, spread_intrare REAL, ts INTEGER);
CREATE TABLE IF NOT EXISTS m15_excluse (simbol TEXT, bara_ts INTEGER, motiv TEXT, ts INTEGER, PRIMARY KEY (simbol, bara_ts)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS m43_legatura (cheie TEXT PRIMARY KEY, trade_id INTEGER, simbol TEXT, bara_ts INTEGER, ts_decizie INTEGER,
  sens_propus INTEGER, sens_folosit INTEGER, e_long_pb REAL, e_short_pb REAL, m23_e_long REAL, m23_e_short REAL, e_net_inainte_plafon REAL,
  e_net_dupa_reguli REAL, tip TEXT, exercitiu_m35 INTEGER, ts INTEGER);
"""


def migreaza(con):
    con.executescript(SCHEMA)


def activ_economic(symbol: str) -> str:
    b = str(symbol).split("/")[0].upper()
    for p in ("PF_", "PI_", "FI_"):
        b = b.replace(p, "")
    return NORMALIZARE.get(b, b)


def dimensioneaza(risc: float, pret: float, stop_frac: float, cost_rt: float, salt: float = 0.0, fin_adversa: float = 0.0,
                  pas: float = 0.0001, cant_min: float = 0.0, notional_max: float = math.inf, contract: float = 1.0) -> dict | None:
    """N_risc = risc / (stop + cost dus-întors + salt + finanțare adversă), toate fracții din noțional, fiecare o singură dată.
    Plafonat la `notional_max`, rotunjit în jos la `pas`, riscul recalculat. None dacă sub minimul produsului sau sub 10 USD."""
    if not (risc > 0 and pret > 0 and stop_frac > 0):
        return None
    f = stop_frac + max(cost_rt, 0) + max(salt, 0) + max(fin_adversa, 0)
    notional = min(risc / f, notional_max)
    q = notional / (pret * contract)
    if pas and pas > 0:
        q = math.floor(q / pas + 1e-9) * pas
        q = round(q, max(0, -int(math.floor(math.log10(pas)))) + 2)
    notional = q * pret * contract
    if q <= 0 or q < cant_min or notional < NOTIONAL_MIN - 1e-9:
        return None
    return {"cantitate": q, "notional": notional, "risc": notional * f, "fractie": f}


def risc_minim_viabil(pret, stop_frac, cost_rt, salt, fin, pas, cant_min, contract=1.0) -> float:
    q = max(cant_min, math.ceil((NOTIONAL_MIN / (pret * contract)) / pas - 1e-9) * pas if pas else NOTIONAL_MIN / (pret * contract))
    return q * pret * contract * (stop_frac + cost_rt + salt + fin)


def e_bursa(sym: str) -> bool:
    """Acțiune / indice tokenizat (cotația urmărește activul de bază numai în sesiunea bursei). Instrumentele fără birou
    (monede stabile) nu sunt de bursă (13.12: `clasa(None)` arunca TypeError și oprea coordonatorul în afara sesiunii)."""
    from .company import registry
    b = registry.birou(sym)
    return b is not None and registry.clasa(b) in ("actiuni", "indici")


def alege_sens(el: float, es: float) -> tuple[int, float, str]:
    """M19: sensul estimat; egalitatea după rotunjire (|E_long − E_short| < EPS_SENS_PB) → „neutru” (sens 0, de stabilit prin
    echilibrare, NU LONG implicit). Ambele negative rămân o predicție de sens (contul economic se abține oricum)."""
    if abs(round(el, 1) - round(es, 1)) < EPS_SENS_PB:
        return 0, max(el, es), "neutru"
    return (1, el, "estimat") if el > es else (-1, es, "estimat")


def grup_risc(sym: str) -> str:
    try:
        from .company import registry
        return str(registry.clasa(registry.birou(sym) or "Z"))
    except Exception:  # noqa: BLE001
        return "necunoscut"


def expunere_pe_grup(pozitii: dict) -> dict:
    out: dict = {}
    for k, p in (pozitii or {}).items():
        g = grup_risc(k)
        out[g] = out.get(g, 0.0) + int(np.sign(p.get("side", 0) or 0)) * float(p.get("risk_usd") or 0.0)
    return out


def sens_echilibrat(dezechilibru: float, sym: str, bara_ts: int) -> int:
    """Sensul care reduce expunerea direcțională a grupului; la echilibru, paritatea unui hash (bara, simbol) — reproductibil
    și independent de ordinea alfabetică și de orice predicție."""
    import zlib
    if dezechilibru > 1e-9:
        return -1
    if dezechilibru < -1e-9:
        return 1
    return 1 if zlib.crc32(f"{int(bara_ts)}:{sym}".encode()) % 2 == 0 else -1


def risc_tinta(tip: str, e_net_pb: float, medie_scor: float, baza: float, baza_pozitiva: float, rmin: float) -> float:
    """[M17 §2B] Decizia unică a riscului țintă, folosită la intrări, completare și suplimentări: învățarea impusă = lotul minim
    viabil; explorarea = riscul de bază; avantajul = ponderare moderată după scor (0,5 + 0,5 · scor / media scorurilor alese),
    plafonată la PLAFON_PONDERE × baza, niciodată sub lotul minim. Limitele (grup, ordin, buget, lichiditate) se aplică după."""
    if tip == "învățare impusă":
        return rmin
    if tip == "avantaj" and medie_scor > 0:
        pond = min(PLAFON_PONDERE, 0.5 + 0.5 * float(e_net_pb) / medie_scor)
        return max(rmin, baza_pozitiva * pond)
    return baza


def impuls_si_regim(candles: pd.DataFrame, btc: str | None, h: int = 6) -> tuple:
    """Impulsul pe h bare al fiecărei piețe (numai prețuri până la decizie) și regimul pieței din BTC: −1 în scădere (72 h și 24 h
    sub −1% / negativ), +1 în creștere, 0 altfel."""
    if candles is None or candles.empty:
        return {}, 0
    piv = candles.pivot_table(index="ts", columns="symbol", values="c").sort_index()
    imp = {}
    if len(piv) > h:
        x = piv.iloc[-1] / piv.iloc[-1 - h] - 1.0
        imp = {k: float(v) for k, v in x.items() if np.isfinite(v)}
    regim = 0
    if btc and btc in piv and len(piv) > 72:
        b = piv[btc].dropna()
        if len(b) > 72:
            r72, r24 = float(b.iloc[-1] / b.iloc[-73] - 1), float(b.iloc[-1] / b.iloc[-25] - 1)
            if r72 <= -REGIM_PRAG and r24 < 0:
                regim = -1
            elif r72 >= REGIM_PRAG and r24 > 0:
                regim = 1
    return imp, regim


class Coordonator:
    def __init__(self, engine):
        self.e = engine
        with engine.store._lock:
            migreaza(engine.store.conn)
            engine.store.conn.commit()
        self._ultim = 0.0

    # ---------------------------------------------------------------- bugete


    @staticmethod
    def _control_viu(e) -> tuple[bool, float]:
        """Firul de control al pozițiilor e pornit, fără eroare și fără acoperire amânată; plus vârsta ultimei verificări (s)."""
        varsta = time.monotonic() - getattr(e, "_ultim_control", -1e9)
        fir = getattr(e, "_fir_control", None)
        viu = bool(fir is not None and fir.is_alive() and not (getattr(e, "control", None) or {}).get("eroare")
                   and not getattr(e, "_hedge_amanat", False))
        return viu, varsta

    def _dovada_directie(self, e, s) -> dict:
        """[M35] O măsurătoare pe oră, numai citire. Numai dovada pozitivă permite eticheta de avantaj."""
        try:
            acum = int(time.time() * 1000)
            ora = acum // 3_600_000
            if getattr(self, "_dov_ora", None) != ora:
                from . import dovada_directie
                orizont = int(s.get("orizont_bare", 6)) * int(getattr(e, "bar_ms", 3_600_000))
                # [24.12] numai citirea atinge baza (pe conexiunea de citire a firului); calculul pe ~30.000 de rânduri rula
                # cu lacătul bazei ținut, cât așteptau toate celelalte fire
                rows = dovada_directie.citeste(e.store.query, acum, orizont)
                self._dov = dovada_directie.masoara(rows, orizont)
                self._dov_ora = ora
        except Exception:  # noqa: BLE001
            # dovada nu a putut fi citită: fără o măsurătoare anterioară, direcția NU se consideră dovedită (închis la eroare)
            if not getattr(self, "_dov", None):
                return {"dovedit": False, "fara_date": False, "eroare": True, "motiv": "dovada direcției nu a putut fi citită"}
        return getattr(self, "_dov", None) or {}

    def _carte(self):
        b = self.e.broker
        return {**self.e.external, **self.e._hedge_book(), **b.positions}

    def buget(self, gate) -> dict:
        s = self.e.s
        b = self.e.broker
        eq = float(gate.equity)
        carte = self._carte()
        risc_tot = float(sum(float(p.get("risk_usd") or 0) for p in carte.values()))
        # [M17] bugetul portofoliului cuprinde TOATE pozițiile contului (și cele deschise pe vechea cale a ordinelor normale)
        risc_port = float(sum(float(p.get("risk_usd") or 0) for p in b.positions.values()))
        rezervat = self._rezervat()
        loc_zi = eq - gate.day_start * (1 - float(s["stop_zilnic_pct"]) / 100.0) - risc_tot - rezervat
        loc_total = eq - gate.peak * (1 - float(s["stop_total_pct"]) / 100.0) - risc_tot - rezervat
        pct = float(s.get("m15_buget_pct", BUGET_PCT)) * self._k_ai()   # [AI] mărimea decisă de AI (marime_ai.py)
        if getattr(b, "selectiv", False):
            # La scădere consumăm gradual mai puțin, fără să eliminăm stopurile ferme.
            dd = max(0.0, gate.drawdown_pct()) / max(.01, float(s["stop_total_pct"]))
            pct = min(pct, float(s["stop_zilnic_pct"])) * max(.25, 1 - dd ** 2)
        port = eq * pct / 100.0 - risc_port - rezervat
        ramas = max(0.0, min(port, loc_zi, loc_total))
        if gate.preventive_scale() < 1:
            ramas *= gate.preventive_scale()
        notional_folosit = float(sum(float(p.get("notional") or 0) for p in carte.values()))
        return {"capital": eq, "buget_portofoliu": eq * pct / 100.0, "ramas": ramas, "risc_portofoliu": risc_port, "rezervat": rezervat,
                "loc_zi": loc_zi, "loc_total": loc_total,
                # [19.12] treptele de levier peste 3× sunt numai pentru intrările cu avantaj validat; restul portofoliului
                # (exerciții, explorare) rămâne în plafonul vechi de 3× capitalul, chiar dacă setarea e mai sus
                "notional_disponibil": max(0.0, eq * min(int(s["levier_global"]), LEVIER_BAZA_MAX) - notional_folosit),
                "notional_disponibil_validat": max(0.0, eq * int(s["levier_global"]) - notional_folosit),
                "scara_preventiva": gate.preventive_scale()}

    def _k_ai(self) -> float:
        """[AI] Factorul mărimii decis de AI (1 … 8): crește doar după câștig dovedit pe tranzacțiile închise; plafoanele lui
        Cosmin (risc pe tranzacție, levier, stopuri) rămân aplicate mai jos. Orice eroare → 1 (mărimea de bază)."""
        try:
            from . import config, marime_ai
            return marime_ai.factor(self.e, config.DATA_DIR)
        except Exception:  # noqa: BLE001
            return 1.0

    def max_adaugare_risc(self, p: dict, px: float, sp: float) -> float:
        """[M17 §2B] Cantitatea maximă a unei suplimentări din bugetul GLOBAL al portofoliului (inclusiv intențiile rezervate) și
        din plafonul pe poziție (PLAFON_PONDERE × riscul de bază), la riscul pe unitate = distanța până la stop + costul dus-întors."""
        s = self.e.s
        eq = float(self.e.broker.equity(self.e.prices))
        pct = float(s.get("m15_buget_pct", BUGET_PCT)) * self._k_ai()   # [AI] mărimea decisă de AI (marime_ai.py)
        b = self.e.broker
        risc_port = float(sum(float(x.get("risk_usd") or 0) for x in b.positions.values()))
        ramas = eq * pct / 100.0 - risc_port - self._rezervat()
        cap_poz = PLAFON_PONDERE * eq * pct / 100.0 / TINTA - float(p.get("risk_usd") or 0)
        unit = abs(float(px) - float(p["stop"])) + float(px) * (2 * (FEE + SLIP) + float(sp or 0))
        if unit <= 0:
            return 0.0
        return max(0.0, min(ramas, cap_poz)) / unit

    def _rezervat(self) -> float:
        with self.e.store._lock:
            r = self.e.store.conn.execute("SELECT COALESCE(SUM(risc_usd), 0) FROM m15_intentii WHERE stare = 'rezervat'").fetchone()
        return float(r[0] or 0)

    # ---------------------------------------------------------------- reconcilierea intențiilor
    def reconciliaza(self) -> int:
        b = self.e.broker
        n = 0
        with self.e.store._lock:
            con = self.e.store.conn
            for cheie, sym in con.execute("SELECT cheie, simbol FROM m15_intentii WHERE stare = 'rezervat'").fetchall():
                p = b.positions.get(sym)
                if p is not None and str(p.get("why") or "").startswith(ETICHETA):
                    con.execute("UPDATE m15_intentii SET stare = 'executat', trade_id = ? WHERE cheie = ?", (p.get("trade_id"), cheie))
                else:
                    con.execute("UPDATE m15_intentii SET stare = 'esuat', motiv = 'reconciliere la repornire: nicio poziție' WHERE cheie = ?", (cheie,))
                n += 1
            con.commit()
        return n

    def exclude_dupa_stop(self, sym: str, p: dict):
        bt = p.get("bara_ts")
        if bt is None:
            return
        with self.e.store._lock:
            self.e.store.conn.execute("INSERT OR IGNORE INTO m15_excluse VALUES (?,?,?,?)", (sym, int(bt), "stop atins: aceeași predicție nu reintră",
                                                                                          int(time.time() * 1000)))
            if not getattr(self.e.store,"_in_stop_simulat",False):
                self.e.store.conn.commit()

    # ---------------------------------------------------------------- lista admisibilă
    def candidati(self, decided: pd.DataFrame, refuz: dict) -> pd.DataFrame:
        e = self.e
        b = e.broker
        if decided is None or decided.empty:
            return pd.DataFrame()
        d = decided.copy()
        acum = time.time()
        with e.store._lock:
            exc = {(s, int(t)) for s, t in e.store.conn.execute("SELECT simbol, bara_ts FROM m15_excluse").fetchall()}
            # [§2] catalogul public: o suspendare declarată sau o delistare confirmată scoate piața din intrări imediat
            susp = set()
            if e.store.conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'kr_instrumente'").fetchone():
                susp = {c for (c,) in e.store.conn.execute("SELECT cod FROM kr_instrumente WHERE loc = 'derivatives' AND (statut = 'suspendat' OR delistat = 1)")}
        ids = {m.get("symbol"): m.get("id") for m in (e.markets or [])}
        # [M17 §3] produsul și sesiunea: o acțiune / un indice tokenizat intră numai dacă tot orizontul cade în sesiunea bursei
        # (aceeași regulă ca intrările de învățare; în afara ei cotația nu urmărește activul de bază)
        in_sesiune = None
        try:
            from .company import registry
            from .company.academy import _us_deschis
            acum_ms = int(acum * 1000)
            h_ms = int(e.s.get("orizont_bare", 6)) * int(e.bar_ms)
            deschis = _us_deschis(acum_ms) and _us_deschis(acum_ms + h_ms - 60_000)
            in_sesiune = (lambda x: deschis or not e_bursa(x))
        except Exception:  # noqa: BLE001 — fără calendar: regula nu blochează
            in_sesiune = None
        rows = []
        tinute = {activ_economic(s) for s in b.positions}
        for r in d.itertuples(index=False):
            sym = r.symbol
            t = e.tickers.get(sym) or {}

            def nu(motiv):
                refuz[motiv] = refuz.get(motiv, 0) + 1
            if sym in b.positions:
                nu("poziție existentă"); continue
            if ids.get(sym) in susp:
                nu("suspendată sau delistată în catalogul Kraken"); continue
            if in_sesiune is not None and not in_sesiune(sym):
                nu("acțiune / indice tokenizat în afara sesiunii bursei pe orizont"); continue
            if activ_economic(sym) in tinute:
                nu("același activ economic e deja ținut (o singură rută)"); continue
            bid, ask = t.get("bid"), t.get("ask")
            if not (bid and ask and float(ask) >= float(bid) > 0):
                nu("fără cotație bilaterală (spreadul implicit nu e acceptat)"); continue
            ts_q = t.get("ts")
            if ts_q and acum - float(ts_q) > COT_MAX_S:
                nu("cotație veche"); continue
            mid = (float(bid) + float(ask)) / 2
            sp = (float(ask) - float(bid)) / mid
            if sp >= SPREAD_MAX:
                nu("spread ≥ 1%"); continue
            vol = float(t.get("vol24") or 0)               # volumul pe 24 h în USD vine din cotație (în decizii, vol24 e volatilitatea)
            if vol < VOL_MIN:
                nu("volum sub 250k USD"); continue
            bara = int(getattr(r, "ts", 0) or 0)
            if (sym, bara) in exc:
                nu("predicția a atins deja stopul"); continue
            el, es = getattr(r, "e_long_pb", None), getattr(r, "e_short_pb", None)
            # M19: o estimare absentă nu e zero (înainte: semnal 0 → LONG); egalitatea după rotunjire e NEUTRU (înainte: LONG)
            if el is None or es is None or not (np.isfinite(float(el)) and np.isfinite(float(es))):
                nu("estimări lipsă pe un sens (nu se confundă cu zero)"); continue
            side, enet, et = alege_sens(float(el), float(es))
            raw = {k: getattr(r, k, None) for k in ("m23_e_long", "m23_e_short", "m23_miscare_pb", "m23_taxe_pb", "m23_spread_pb", "m23_finantare_long_pb")}
            raw = {k: (float(v) if v is not None and np.isfinite(float(v)) else None) for k, v in raw.items()}
            rows.append({"symbol": sym, "side": side, "e_net_pb": enet, "e_long_pb": float(el), "e_short_pb": float(es), "eticheta": et, **raw,
                         "spread": sp, "mid": mid, "vol24": vol, "bara_ts": bara,
                         "atr_pct": float(getattr(r, "atr_pct", 0.01) or 0.01), "activ": activ_economic(sym),
                         "volatilitate": float(getattr(r, "vol24", 0) or 0) or None,
                         "incertitudine": 1.0 - min(1.0, abs(float(getattr(r, "semnal", 0) or 0))),
                         "funding": float(t.get("funding") or 0.0)})
        if not rows:
            return pd.DataFrame()
        c = pd.DataFrame(rows)
        # o singură rută pe activ economic: cea cu E_net mai bun
        c = c.sort_values(["e_net_pb", "symbol"], ascending=[False, True]).drop_duplicates("activ", keep="first")
        return c.reset_index(drop=True)

    # ---------------------------------------------------------------- pasul
    def ruleaza(self, decided: pd.DataFrame, candles: pd.DataFrame, gate, maxlev: dict, motiv: str = "bara") -> dict:
        from .risk import corelatii_pentru_dimensionare, simbol_carte, stop_distance
        e, s, b = self.e, self.e.s, self.e.broker
        if not e._profil_m15():
            return {"oprit": "profilul nou rulează numai în simulare locală"}
        if e.state.get("oprit_total") or e.state.get("pauza_pana_la") or not s.get("pornit"):
            return {"oprit": "oprire globală / pauză / robot oprit: completarea e blocată"}
        self.reconciliaza()
        refuz: dict = {}
        principale = len(b.positions)
        bug = self.buget(gate)
        locuri = max(0, PLAFON - principale)
        self._t0_wall, self._t0_mono = int(time.time() * 1000), time.monotonic()   # M20: începutul calculului
        c = self.candidati(decided, refuz)
        expert = getattr(e, "studiu", None)
        from . import alocare_m32 as al, levier_m32 as lm
        adaptiv = (getattr(b, "selectiv", False) and getattr(e, "_fir_control", None) is not None
                   and b is getattr(e, "paper", None) and s.get("mod") == "simulare")
        probe = {}
        if adaptiv:
            probe = al.ultimele_probe(e)
            e.alocare_m32 = dict(ts=time.time(), baza=bug["buget_portofoliu"]/TINTA,
                                  buget=bug["buget_portofoliu"], ramas=bug["ramas"],
                                  long=probe.get(1), short=probe.get(-1), virtuale=0, eligibile=0, marite=0, reduse=0, decizii=[])
        if expert and not c.empty:
            # Fără majorarea E_net sau a riscului. Penalizarea se învață din prognoze deja verificate.
            c = c.copy()
            c["prioritate_m31"] = [expert.prioritate(r.symbol, r.side, r.e_net_pb) for r in c.itertuples()]
            c = c.sort_values("prioritate_m31", ascending=False, kind="stable")
        if adaptiv and not c.empty:
            c = c.copy()
            def robust(r):
                credit = getattr(r, "m23_finantare_long_pb", None)
                if credit is None or not np.isfinite(credit):
                    credit = -r.funding * int(s.get("orizont_bare",6)) * 10000
                # Dacă spreadul observat a crescut, costul prognozat este insuficient.
                estimat = getattr(r,"m23_spread_pb",None)
                extra = max(0.,r.spread*10000-estimat) if estimat is not None and np.isfinite(estimat) else 0.
                return al.marja(min(r.e_net_pb, getattr(r,"prioritate_m31",r.e_net_pb))-extra,
                                r.spread, r.side * credit)
            c["robust_pb"] = [robust(r) for r in c.itertuples()]
            c = c.sort_values("robust_pb", ascending=False, kind="stable")
        fezabile = len(c)
        self._ts_dec = int(time.time() * 1000)
        if fezabile:                                       # M19: ambele estimări, la decizie, pentru TOȚI candidații (și refuzații)
            try:
                with e.store._lock:
                    e.store.conn.executemany("INSERT OR IGNORE INTO m19_decizii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [
                        (int(x.bara_ts), x.symbol, self._ts_dec, float(x.e_long_pb), float(x.e_short_pb), round(float(x.e_long_pb), 1),
                         round(float(x.e_short_pb), 1), x.eticheta, int(x.side), grup_risc(x.symbol), 0, motiv, VERSIUNE)
                        for x in c.itertuples(index=False)])
                    e.store.conn.commit()
            except Exception:  # noqa: BLE001
                pass
        try:   # [Tipare §3] sensul propus de alegerea brută, pentru legătura m19 → intenție → trade_id (numai notare)
            self._propus = {(x.symbol, int(x.bara_ts)): int(x.side) for x in c.itertuples(index=False)} if fezabile else {}
        except Exception:  # noqa: BLE001
            self._propus = {}
        deschise_acum, deschise_det = 0, []
        if locuri > 0 and fezabile:
            carte = self._carte()
            corr = corelatii_pentru_dimensionare(candles, list(c["symbol"]), carte)
            ramas = bug["ramas"]
            notional_disp = bug["notional_disponibil"]
            notional_disp_validat = bug.get("notional_disponibil_validat", notional_disp)
            de_umplut = min(locuri, fezabile)
            baza = bug["buget_portofoliu"] / TINTA                      # costul minim de risc al unui loc
            explorare = bug["buget_portofoliu"] * EXPLORARE_FRACTIE - sum(
                float(p.get("risk_usd") or 0) for p in b.positions.values() if "[explorare]" in str(p.get("why") or "") or
                "învățare impusă" in str(p.get("why") or ""))
            grupuri: dict = {}
            for sym2, p2 in carte.items():
                grupuri.setdefault((simbol_carte(sym2), int(np.sign(p2.get("side", 0)))), float(p2.get("risk_usd") or 0))
            avantaj = c[c["e_net_pb"] > 0]
            # Ipoteză de test. Redistribuie și atunci când sunt 100 de candidați.
            # Nu consuma soldul nefolosit pe o singură prognoză pozitivă.
            if adaptiv:
                avantaj = avantaj[avantaj["robust_pb"] > 0]
                e.alocare_m32["eligibile"] = len(avantaj)
                e.alocare_m32["virtuale"] = int((c["e_net_pb"] > 0).sum()) - len(avantaj)
            top = avantaj.head(de_umplut)
            medie_scor = float(top["e_net_pb"].mean()) if len(top) else 0.0
            baza_pozitiva = min(baza, ramas / max(1, len(top)))
            alese = []
            dir_grup = expunere_pe_grup(b.positions)
            # [M23] regulile CRO din 13.12 devin braț paralel opt-in (implicit oprit): pragurile au fost alese pe captura zilei,
            # iar intervalul de încredere al impulsului include zero. Activarea se decide numai prin comparația A/B/C.
            cro = bool(s.get("m23_cro", False))
            try:
                imp, regim = impuls_si_regim(candles, e._btc() if hasattr(e, "_btc") else None, int(s.get("orizont_bare", 6)))
            except Exception:  # noqa: BLE001 — fără date: regulile nu blochează
                imp, regim = {}, 0
            self.regim = regim
            # [M35] „Avantaj” numai cu direcția dovedită pe rezultate cunoscute. Altfel: exercițiu, cu sensul ales prin echilibrare.
            dov = self._dovada_directie(e, s)
            # [M37] Închis economic: lipsa tabelului, zero rezultate, un răspuns gol sau o eroare nu pot deveni „avantaj”.
            # Numai dovada pozitivă explicită îl permite; altfel, în simulare, rămân exercițiile echilibrate.
            nedovedit = not bool(dov.get("dovedit"))
            self.dovada = dov
            net_dir = sum(int(np.sign(p.get("side", 0) or 0)) * float(p.get("risk_usd") or 0.0) for p in b.positions.values())
            # M23 — opt-in, numai pe copia de simulare. O decizie veche poate fi diferită
            # de predicția de intrare și totuși anterioară stopului care a invalidat poziția.
            stopuri = {}
            filtru = s.get("m23_stop_semnal_nou", False) and s.get("mod") == "simulare"
            if filtru:
                h_ms = int(e.bar_ms)
                if h_ms <= 0:
                    raise ValueError("durata barei trebuie să fie pozitivă")
                minim_ts = int(c["bara_ts"].min()) + h_ms
                with e.store._lock:
                    for symbol, side, tx in e.store.conn.execute(
                            "SELECT symbol, side, MAX(exit_ts) FROM trades WHERE mode='simulare' "
                            "AND exit_ts>=? AND reason LIKE 'stop%' GROUP BY symbol, side", (minim_ts,)):
                        if side in ("long", "short"):
                            key = (activ_economic(symbol), 1 if side == "long" else -1)
                            stopuri[key] = max(stopuri.get(key, 0), int(tx))
            for r in c.itertuples(index=False):
                if len(alese) >= de_umplut:
                    break
                if r.eticheta == "neutru":
                    # M19: exercițiu fără preferință de sens: sensul care echilibrează grupul (reproductibil, fără ordine alfabetică)
                    sd_n = sens_echilibrat(dir_grup.get(grup_risc(r.symbol), 0.0), r.symbol, int(r.bara_ts))
                    r = r._replace(side=sd_n, e_net_pb=float(r.e_long_pb if sd_n > 0 else r.e_short_pb))
                elif nedovedit:
                    sd_n = sens_echilibrat(dir_grup.get(grup_risc(r.symbol), 0.0), r.symbol, int(r.bara_ts))
                    if float(r.e_net_pb) > 0:
                        refuz["M35: direcție nedovedită → exercițiu echilibrat"] = refuz.get("M35: direcție nedovedită → exercițiu echilibrat", 0) + 1
                    # estimarea se sprijinea pe o direcție nedovedită: nu mai poate face dintr-o intrare un „avantaj”
                    r = r._replace(side=sd_n, e_net_pb=min(0.0, float(r.e_long_pb if sd_n > 0 else r.e_short_pb)))
                if filtru:
                    ts_bar = int(r.bara_ts)
                    inchidere_ms = ts_bar + h_ms
                    if ts_bar <= 0 or inchidere_ms > int(time.time() * 1000):
                        motiv_refuz = "M23: bară absentă sau neînchisă"
                    elif stopuri.get((activ_economic(r.symbol), int(r.side)), 0) >= inchidere_ms:
                        motiv_refuz = "M23: stop ulterior sau simultan ultimei bare închise"
                    else:
                        motiv_refuz = None
                    if motiv_refuz:
                        refuz[motiv_refuz] = refuz.get(motiv_refuz, 0) + 1
                        continue
                tip = "avantaj" if r.e_net_pb > 0 else ("învățare impusă" if principale + len(alese) < MINIM else "explorare")
                # [M23 P0.6] sursa sau pozițiile nereconciliate: nicio intrare economică nouă (ieșirile nu trec pe aici, nu se amână)
                if tip == "avantaj" and (getattr(e, "_m23_orfane", None) or {}).get("nereconciliate"):
                    refuz["M23: poziții nereconciliate → fără intrări economice"] = refuz.get("M23: poziții nereconciliate → fără intrări economice", 0) + 1
                    continue
                sd = stop_distance(r.atr_pct, r.volatilitate, int(s.get("orizont_bare", 6)), s.get("stop_mult", 1.0))
                cost_rt = 2 * (FEE + SLIP) + r.spread
                # CRO 1 — costul: un „avantaj” trebuie să acopere încă o dată costul dus-întors (brut ≥ 2 × cost); altfel e exercițiu
                if cro and tip == "avantaj" and float(r.e_net_pb) < cost_rt * 1e4:
                    refuz["CRO: avantaj sub 2× cost → exercițiu"] = refuz.get("CRO: avantaj sub 2× cost → exercițiu", 0) + 1
                    tip = "învățare impusă" if principale + len(alese) < MINIM else "explorare"
                # CRO 2 — regula simplă câștigătoare: AI-ul poate merge contra impulsului 6 h numai după ce dovedește că îl bate
                if cro and tip == "avantaj" and imp.get(r.symbol) is not None and np.sign(imp[r.symbol]) != r.side and imp[r.symbol] != 0:
                    refuz["CRO: AI contra impulsului 6 h (nedovedit) → exercițiu"] = refuz.get("CRO: AI contra impulsului 6 h (nedovedit) → exercițiu", 0) + 1
                    tip = "învățare impusă" if principale + len(alese) < MINIM else "explorare"
                # [M35] Cu direcția nedovedită nu există „avantaj”, deci modul selectiv n-ar mai deschide nimic. În simulare ținem
                # exerciții de învățare: lot minim, sens echilibrat, cât încape în plafonul de poziții și în bugete
                # (18.12, decizia lui Cosmin: până la 100, faza de test).
                exercitiu_m35 = (nedovedit and tip != "avantaj" and s.get("mod") == "simulare"
                                 and getattr(b, "mode", "simulare") == "simulare" and np.isfinite(r.e_net_pb))
                # [22.12, decizia lui Cosmin] „Nu mai intri când estimarea proprie după costuri e negativă”: exercițiul cu estimarea netă
                # a sensului folosit (înainte de plafon) sub zero nu se mai deschide; rămâne numai în studiu (oglinda îl decontează ipotetic).
                # Revenire fără cod: setarea exercitii_cu_estimare_negativa = true.
                if exercitiu_m35 and not s.get("exercitii_cu_estimare_negativa", False):
                    est_m = getattr(r, "e_long_pb", None) if r.side > 0 else getattr(r, "e_short_pb", None)
                    if est_m is None or not np.isfinite(float(est_m)): est_m = r.e_net_pb
                    if float(est_m) < 0:
                        refuz["estimare proprie negativă după costuri → fără intrare"] = refuz.get("estimare proprie negativă după costuri → fără intrare", 0) + 1
                        continue
                if getattr(b, "selectiv", False) and not exercitiu_m35 and (
                        tip != "avantaj" or not np.isfinite(r.e_net_pb) or getattr(r, "prioritate_m31", r.e_net_pb) <= 0):
                    refuz["studiu în umbră"] = refuz.get("studiu în umbră", 0) + 1
                    continue
                # CRO 3 — exercițiile peste minim numai pe piețe ieftine (spread ≤ 0,15%): învățarea nu mai plătește spreaduri de 1%
                if cro and tip == "explorare" and r.spread > SPREAD_EXERCITIU:
                    refuz["CRO: exercițiu pe piață scumpă (spread > 0,15%)"] = refuz.get("CRO: exercițiu pe piață scumpă (spread > 0,15%)", 0) + 1
                    continue
                # CRO 4 — regimul pieței: în scădere (BTC 72 h și 24 h) nu crește expunerea netă LONG peste zero; simetric în creștere
                if cro and regim and r.side != regim and (net_dir * regim) <= 0 and tip != "învățare impusă":
                    refuz["CRO: contra regimului pieței (BTC 72 h)"] = refuz.get("CRO: contra regimului pieței (BTC 72 h)", 0) + 1
                    continue
                fin = max(0.0, r.side * r.funding) * int(s.get("orizont_bare", 6))   # finanțarea plătită pe orizont, dacă e adversă
                m = next((x for x in (e.markets or []) if x.get("symbol") == r.symbol), {})
                pas = float(m.get("pas_cantitate") or 0.0001)
                cmin = float(m.get("min_cantitate") or 0.0)
                contract = float(m.get("contract") or 1.0)
                lev_setat = int(min(int(s.get("levier_global", 1)), int(m.get("max_levier") or 1) if m.get("levier_cunoscut") else 1))
                lev = min(lev_setat, LEVIER_BAZA_MAX)          # peste 3× se urcă numai prin planul M32, cu avantaj validat
                rmin = risc_minim_viabil(r.mid, sd, cost_rt, REZERVA_SALT, fin, pas, cmin, contract)
                if tip == "explorare" and s.get("m17_doar_minim_fara_avantaj", False):
                    refuz["M17: exclusiv studiu peste minim"] = refuz.get("M17: exclusiv studiu peste minim", 0) + 1
                    continue
                risc = risc_tinta(tip, float(r.e_net_pb), medie_scor, baza, baza_pozitiva, rmin)
                initial = risc
                validat = False
                multiplu = 1.
                if adaptiv and tip == "avantaj":
                    if not (r.robust_pb is not None and math.isfinite(r.robust_pb) and r.robust_pb > 0):
                        motiv_marja = "M32: marjă insuficientă la costuri majorate, doar studiu"
                        refuz[motiv_marja] = refuz.get(motiv_marja, 0) + 1
                        continue
                    validat = (probe.get(int(r.side), {}).get("validat") and gate.preventive_scale() >= 1
                               and bug["scara_preventiva"] >= 1 and e._control_actual())
                    # Doar o rezervă de risc. Decizia finală poate doar micșora acest plafon.
                    if validat:
                        risc = max(initial,min(3*baza,1.5*initial))
                if tip != "avantaj" and not exercitiu_m35:
                    if explorare < rmin and principale + len(alese) >= MINIM:
                        refuz["bugetul de explorare e consumat"] = refuz.get("bugetul de explorare e consumat", 0) + 1
                        continue
                    risc = max(rmin, min(risc, explorare))
                if exercitiu_m35:
                    # 19.12, decizia lui Cosmin: exercițiile lucrează cu riscul de bază al unui loc (bugetul portofoliului / 100),
                    # nu cu lotul minim. Cât timp direcția e nedovedită tot portofoliul e exercițiu, deci nu se aplică partea de 40%
                    # rezervată explorării; rămân bugetul total, grupul corelat, riscul pe tranzacție și stopurile.
                    risc = max(rmin, baza)
                risc = min(risc, ramas)
                if risc < rmin:
                    refuz["bugetul de risc al portofoliului nu acoperă lotul minim"] = refuz.get("bugetul de risc al portofoliului nu acoperă lotul minim", 0) + 1
                    continue
                # grupul corelat (pe toată selecția): corelație > 0,7 pe aceeași latură; istoric insuficient = același grup (conservator)
                g_risc = 0.0
                for (k2, sd2), rr in grupuri.items():
                    cc = None
                    if not corr.empty and r.symbol in corr.columns and k2 in corr.columns:
                        cc = corr.loc[r.symbol, k2]
                    if cc is None or not np.isfinite(cc):
                        if sd2 == r.side:
                            g_risc += rr * 0.5            # necunoscut: pe jumătate în grup (conservator, fără a bloca tot universul)
                    elif (cc > 0.7 and sd2 == r.side) or (cc < -0.7 and sd2 != r.side):
                        g_risc += rr
                loc_grup = max(0.0, bug["buget_portofoliu"] * GRUP_FRACTIE - g_risc)
                limita_ordin = gate.equity * float(s["risc_pe_tranzactie_pct"]) / 100 * gate.preventive_scale()
                risc = min(risc, loc_grup, limita_ordin)
                if expert and tip == "avantaj":
                    risc *= min(1., max(0., expert.factor_risc(r.side)))
                if risc < rmin:
                    motiv_risc = "grup corelat plin" if loc_grup < rmin else "risc per ordin sub lotul minim"
                    refuz[motiv_risc] = refuz.get(motiv_risc, 0) + 1
                    continue
                cap = min(notional_disp, gate.equity * lev * 0.35, max(NOTIONAL_MIN, r.vol24 * LICHIDITATE_FRACTIE))
                dz = dimensioneaza(risc, r.mid, sd, cost_rt, REZERVA_SALT, fin, pas, cmin, cap, contract)
                if dz is None:
                    refuz["sub lotul minim / 10 USD după plafoane"] = refuz.get("sub lotul minim / 10 USD după plafoane", 0) + 1
                    continue
                if adaptiv:
                    if not e._control_actual():
                        # [M35] Pe stație decizia însăși ține controlul în loc peste 12 s (maxim măsurat 18–28 s), deci regula
                        # oprea orice intrare. Pentru exercițiile fără levier, la lot minim, ajunge un control viu și fără eroare,
                        # verificat în ultimul minut. Intrările cu avantaj și levier păstrează regula de 12 s neschimbată.
                        viu, varsta = self._control_viu(e)
                        if not (exercitiu_m35 and viu and 0 <= varsta < 60):
                            refuz[f"M32: control întârziat ({'viu' if viu else 'oprit sau cu eroare'}, ultima verificare acum {min(varsta, 9999):.0f} s)"] = 1
                            break
                    # Revalidăm spreadul și mișcarea de preț. Un preț mai mare nu poate crește riscul.
                    t = e.tickers.get(r.symbol) or {}
                    bid, ask = float(t.get("bid") or 0), float(t.get("ask") or 0)
                    ts = t.get("ts_primit") or t.get("ts")
                    if not (0 < bid <= ask and math.isfinite(ask) and ts
                            and -5 <= time.time()-float(ts) <= 30):
                        refuz["M32: cotație neconfirmată"] = refuz.get("M32: cotație neconfirmată",0)+1
                        continue
                    mid = (bid+ask)/2
                    sp = (ask-bid)/mid
                    if exercitiu_m35:
                        # [M35] Exercițiu de învățare: nu are (și nu pretinde) avantaj, deci nu trece prin planul de levier M32.
                        # Păstrează verificările de cotație și spread; fără levier, lot minim recalculat la prețul de acum.
                        if sp >= SPREAD_MAX or not (lm.fin(fin) and lm.fin(contract) and lm.fin(sd)) or abs(contract-1.) > 1e-10:
                            refuz["M35: exercițiu respins (spread, date sau contract)"] = refuz.get("M35: exercițiu respins (spread, date sau contract)", 0) + 1
                            continue
                        lev = 1
                        cost = 2*(FEE+SLIP)+sp
                        rmin_nou = risc_minim_viabil(mid, sd, cost, REZERVA_SALT, fin, pas, cmin, contract)
                        cap = min(cap, gate.equity*.35)/(1.+sp/2+SLIP+sp*SLIP)
                        r = r._replace(mid=mid, spread=sp)
                        dz = dimensioneaza(min(max(risc, rmin_nou), ramas), mid, sd, cost, REZERVA_SALT, fin, pas, cmin, cap, contract) \
                            if rmin_nou <= ramas else None
                        if dz is None:
                            refuz["M35: exercițiu sub lotul minim"] = refuz.get("M35: exercițiu sub lotul minim", 0) + 1
                            continue
                        multiplu = 1.
                        dz["plan"] = dict(levier=1, scara=1., raport=0., motiv="exercițiu de învățare, direcție nedovedită", avantaj_pb=0.,
                                          exercitiu_m35=True,
                                          cost_pb=round((cost+fin)*10000, 3), plafon_usd=round(cap, 2), limita_carte_usd=None,
                                          confirmat=False, validat=False, initial=initial, referinta=[bid, ask])
                    elif sp >= SPREAD_MAX or r.robust_pb <= max(0., sp-r.spread)*12500:
                        refuz["M32: spread modificat"] = refuz.get("M32: spread modificat",0)+1
                        continue
                    if not exercitiu_m35:
                        if r.eticheta=="neutru":
                            refuz["M32: sens nediferențiat"]=refuz.get("M32: sens nediferențiat",0)+1
                            continue
                        avantaj = r.robust_pb - max(0.,sp-r.spread)*12500
                        # O creștere a finanțării de plătit nu e un avantaj.
                        orizont = int(s.get("orizont_bare",6))
                        cunoscut = t.get("funding_cunoscut",False) and lm.fin(t.get("funding"))
                        if cunoscut:
                            fin=max(fin, max(0.,r.side*t["funding"])*orizont)
                        prog = getattr(r,'m23_finantare_long_pb',None)
                        fin_est = max(0.,-r.side*prog) if lm.fin(prog) else max(0.,r.side*r.funding)*orizont*10000
                        avantaj -= max(0.,fin*10000-fin_est)
                        carte_usd=lm.capacitate(t,mid,contract,time.time())
                        proba=probe.get(int(r.side),{})
                        frana=bool(proba.get("recent",{}).get("frana"))
                        confirmat=bool(cunoscut and carte_usd is not None and proba.get("reconciliat")
                                        and not getattr(b,"esec_salvare",False) and not getattr(e,"control",{}).get("lipsa") and abs(contract-1.)<1e-10)
                        if not lm.fin(fin) or not lm.fin(contract) or not lm.fin(sd):
                            refuz["M32: date invalide"]=refuz.get("M32: date invalide",0)+1
                            continue
                        limita=min(lev_setat,int(s.get('levier_piete',{}).get(r.symbol,lev_setat)),int(maxlev.get(r.symbol,lev_setat) or 1))
                        cost=2*(FEE+SLIP)+sp
                        from . import config as _cfg
                        plafon_lev=_cfg.LEVIER_MAX_SIMULARE if (_cfg.DOAR_SIMULARE and s.get("mod") == "simulare" and getattr(b, "mode", "simulare") == "simulare") else _cfg.LEVIER_MAX_REAL
                        plan=lm.decizie(avantaj,(cost+fin)*10000,sd+cost+fin+REZERVA_SALT,
                                        limita,validat,frana,confirmat,plafon_lev)
                        if plan is None or abs(contract-1.)>1e-10:
                            refuz["M32: cost, marjă sau contract nevalidat"]=refuz.get("M32: cost, marjă sau contract nevalidat",0)+1
                            continue
                        lev=plan["levier"]
                        liber=lm.marja_libera(b,gate.equity,e.prices)
                        rmin_nou=risc_minim_viabil(mid,sd,cost,REZERVA_SALT,fin,pas,cmin,contract)
                        risc,limitat=lm.buget(plan,risc,initial,rmin_nou,liber,carte_usd)
                        # Includem și abaterea prețului efectiv la intrare în plafon.
                        if lev > LEVIER_BAZA_MAX:      # treaptă înaltă, validată: plafonul total al setării, nu cel de bază
                            cap = min(notional_disp_validat - (bug["notional_disponibil"] - notional_disp),
                                      max(NOTIONAL_MIN, r.vol24 * LICHIDITATE_FRACTIE))
                        cap=min(cap,gate.equity*lev*.35,limitat)/(1.+sp/2+SLIP+sp*SLIP)
                        r = r._replace(mid=mid,spread=sp)
                        dz = dimensioneaza(risc, mid, sd, cost, REZERVA_SALT, fin, pas, cmin, cap, contract)
                        if dz is not None:
                            multiplu=dz["risc"]/initial if initial>0 else 0.
                            dz["plan"]=dict(plan,avantaj_pb=round(avantaj,3),cost_pb=round((cost+fin)*10000,3),
                                            plafon_usd=round(cap,2),limita_carte_usd=carte_usd,confirmat=confirmat,
                                            validat=bool(validat),initial=initial,referinta=[bid,ask])
                        if dz is None or dz["risc"] > risc+1e-8 or dz["notional"] > cap+1e-8:
                            refuz["M32: lot invalidat"] = refuz.get("M32: lot invalidat",0)+1
                            continue
                ok = self._executa(r, dz, sd, lev, tip, motiv)
                if not ok:
                    refuz["ordin căzut la revalidare"] = refuz.get("ordin căzut la revalidare", 0) + 1
                    continue
                alese.append(r.symbol)
                if adaptiv:
                    e.alocare_m32["marite"] += int(multiplu>1+1e-8)
                    e.alocare_m32["reduse"] += int(dz["plan"]["scara"]<1 and multiplu<1)
                    e.alocare_m32["decizii"].append(dict(levier=lev,motiv=dz["plan"]["motiv"],
                        risc=round(dz["risc"],4),notional=round(dz["notional"],2)))
                dir_grup[grup_risc(r.symbol)] = dir_grup.get(grup_risc(r.symbol), 0.0) + r.side * float(dz["risc"])
                net_dir += r.side * float(dz["risc"])
                try:
                    with e.store._lock:
                        e.store.conn.execute("UPDATE m19_decizii SET ales = 1, sens = ?, motiv = ? WHERE bara_ts = ? AND simbol = ? AND ts = ?",
                                             (int(r.side), tip, int(r.bara_ts), r.symbol, self._ts_dec))
                        e.store.conn.commit()
                except Exception:  # noqa: BLE001
                    pass
                deschise_det.append({"simbol": r.symbol, "sens": r.side, "tip": tip, "risc": round(dz["risc"], 4), "notional": round(dz["notional"], 2)})
                ramas -= dz["risc"]
                notional_disp -= dz["notional"]
                if tip != "avantaj":
                    explorare -= dz["risc"]
                grupuri[(r.symbol, r.side)] = dz["risc"]
            deschise_acum = len(alese)
        principale = len(b.positions)
        deficit = max(0, TINTA - principale)
        urm = "la următoarea bară sau la următoarea ieșire" if deficit else "—"
        stare = {"versiune": VERSIUNE, "deschise": principale, "tinta": TINTA, "minim": MINIM, "deficit": deficit, "fezabile": fezabile,
                 "deschise_acum": deschise_acum, "refuzuri": refuz, "buget": {k: round(v, 2) if isinstance(v, float) else v for k, v in bug.items()},
                 "urmatorul_eveniment": urm, "afisaj": f"{principale}/{TINTA}", "noi": deschise_det}
        with e.store._lock:
            e.store.conn.execute("INSERT OR REPLACE INTO m15_stare VALUES (?,?,?,?,?,?,?,?,?,?)",
                                 (int(time.time() * 1000), motiv, principale, TINTA, deficit, fezabile, deschise_acum,
                                  json.dumps(refuz, ensure_ascii=False), json.dumps(stare["buget"]), urm))
            e.store.conn.commit()
        return stare

    def _executa(self, r, dz, sd, lev, tip, motiv) -> bool:
        """Revalidare + intenție idempotentă + o singură cale de scriere în broker."""
        e, b = self.e, self.e.broker
        sym, side = r.symbol, int(r.side)
        t = e.tickers.get(sym) or {}
        if sym in b.positions or not (t.get("bid") and t.get("ask")):
            return False
        if t.get("ts") and time.time() - float(t["ts"]) > COT_MAX_S:
            return False
        plan=dz.get("plan")
        if plan:
            if [t.get("bid"),t.get("ask")]!=plan["referinta"]:return False
            if lev>1 and not (plan["confirmat"] and (lev<=2 or plan["validat"])):return False
        cheie = f"{sym}:{int(r.bara_ts)}:{side}"
        with e.store._lock:
            cur = e.store.conn.execute("INSERT OR IGNORE INTO m15_intentii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                       (cheie, int(time.time() * 1000), sym, int(r.bara_ts), side, dz["cantitate"], dz["risc"], dz["notional"],
                                        tip, "rezervat", None, motiv, VERSIUNE))
            e.store.conn.commit()
        if cur.rowcount == 0:
            return False                                   # aceeași intenție a fost deja trimisă (eveniment dublu / repornire)
        px = float(t.get("mid") or (float(t["bid"]) + float(t["ask"])) / 2)
        stop = px * (1 - side * sd)
        why = (f"{ETICHETA} [{tip}] {'LONG (crește)' if side > 0 else 'SHORT (scade)'}: E_net {r.e_net_pb:+.1f} pb, spread "
               f"{r.spread * 1e4:.1f} pb, risc {dz['risc']:.2f} USD ({dz['fractie'] * 100:.2f}% din noțional până la stop, cu costuri), "
               f"loc din {TINTA} | ieșire la stop sau după {int(e.s.get('orizont_bare', 6))} h")
        okk = False
        extra={"bara_ts":int(r.bara_ts)}
        if plan:
            extra["levier_m32"]=plan
            why+=f" · {lev}×, {plan['motiv']}, avantaj după stres {plan['avantaj_pb']:.2f} pb"
        try:
            # Rezervarea poate dura. La cotație veche, renunțăm înainte de debitare.
            control_ok = bool(plan) and e._control_actual()
            if plan and not control_ok and plan.get("exercitiu_m35") and lev == 1:
                viu, varsta = self._control_viu(e)      # [M35] exercițiu fără levier: control viu, verificat în ultimul minut
                control_ok = viu and 0 <= varsta < 60
            proaspat=not plan or (-1<=time.time()-float(t.get("ts_primit") or t.get("ts") or 0)<=(5 if lev>1 else 30)
                                  and control_ok and e.tickers.get(sym)==t)
            if proaspat:
                okk = b.open(sym, side, dz["cantitate"], px, stop, lev, why, dz["risc"], extra=extra,
                             spread=r.spread)
        except Exception as ex:  # noqa: BLE001
            why = f"eroare: {ex}"
        with e.store._lock:
            tid = b.positions.get(sym, {}).get("trade_id") if okk else None
            e.store.conn.execute("UPDATE m15_intentii SET stare = ?, trade_id = ? WHERE cheie = ?",
                                 ("executat" if okk else "esuat", tid, cheie))
            try:   # [M23 P0.2] E_net numeric nerotunjit și descompunerea lui, legate de intenție și de tranzacție
                g = lambda k: getattr(r, k, None)
                el_raw, es_raw = g("m23_e_long"), g("m23_e_short")
                e_raw = (el_raw if side > 0 else es_raw)
                if e_raw is None or not np.isfinite(float(e_raw)):
                    e_raw = float(r.e_net_pb)
                mis, fl = g("m23_miscare_pb"), g("m23_finantare_long_pb")
                e.store.conn.execute("INSERT OR REPLACE INTO m23_enet VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                                     (cheie, tid, sym, side, tip, float(e_raw), None if mis is None else side * float(mis), g("m23_taxe_pb"),
                                      g("m23_spread_pb"), None if fl is None else side * float(fl), float(r.spread), int(time.time() * 1000)))
            except Exception:  # noqa: BLE001 — înregistrarea nu blochează execuția
                pass
            try:   # [Tipare §3] valorile separate ale deciziei: brut pe fiecare sens, net înainte de plafonul M35, după reguli, sens propus / folosit
                g = lambda k: getattr(r, k, None)
                fl = lambda v: None if v is None or not np.isfinite(float(v)) else float(v)
                e.store.conn.execute("INSERT OR IGNORE INTO m43_legatura VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                     (cheie, tid, sym, int(r.bara_ts), getattr(self, "_ts_dec", None), (getattr(self, "_propus", {}) or {}).get((sym, int(r.bara_ts))),
                                      int(side), fl(g("e_long_pb")), fl(g("e_short_pb")), fl(g("m23_e_long")), fl(g("m23_e_short")),
                                      fl(g("e_long_pb") if side > 0 else g("e_short_pb")), fl(r.e_net_pb), tip,
                                      int(bool((dz.get("plan") or {}).get("exercitiu_m35"))), int(time.time() * 1000)))
            except Exception:  # noqa: BLE001 — notarea nu blochează execuția
                pass
            try:   # M20 §3: cronologia deciziei (ora de referință, închiderea, calculul, cotația folosită, execuția)
                from . import cronologie_m20 as cr
                acum = int(time.time() * 1000)
                pz = b.positions.get(sym, {}) if okk else {}
                cr.inregistreaza(e.store.conn, decizie_id=cheie, simbol=sym, sens=side, bara_ts=int(r.bara_ts), inchidere_ts=int(r.bara_ts) + 3_600_000,
                                 ultim_input_ts=int(r.bara_ts) + 3_600_000, stire_ts=None, calcul_start_ts=getattr(self, "_t0_wall", None),
                                 calcul_ms=(time.monotonic() - self._t0_mono) * 1000 if getattr(self, "_t0_mono", None) else None,
                                 decizie_ts=acum, origine=cr.origine(motiv, int(r.bara_ts), acum),
                                 cotatie_ts=int(float(t["ts"]) * 1000) if t.get("ts") else None, bid=float(t["bid"]), ask=float(t["ask"]),
                                 px_executie=float(pz.get("entry")) if pz.get("entry") else None, trade_id=pz.get("trade_id"),
                                 stare="executat" if okk else "esuat", motiv=None if okk else why[:200], orizont_h=int(e.s.get("orizont_bare", 6)))
            except Exception:  # noqa: BLE001 — măsura nu are voie să oprească execuția
                pass
            e.store.conn.commit()
        if okk:
            e._agent_executie(sym, side, dz["cantitate"], {"vol24": r.vol24, "atr_pct": r.atr_pct}, r.e_net_pb, "portofoliu", "executat",
                              why, trade_id=b.positions.get(sym, {}).get("trade_id"))
        return okk


def raport(con) -> dict:
    migreaza(con)
    r = con.execute("SELECT ts, motiv, deschise, tinta, deficit, fezabile, deschise_acum, refuzuri, buget, urmatorul_eveniment FROM m15_stare "
                    "ORDER BY ts DESC LIMIT 1").fetchone()
    if not r:
        return {"versiune": VERSIUNE, "stare": "încă nicio rulare"}
    return {"versiune": VERSIUNE, "ts": r[0], "motiv": r[1], "deschise": r[2], "tinta": r[3], "deficit": r[4], "fezabile": r[5],
            "deschise_acum": r[6], "refuzuri": json.loads(r[7] or "{}"), "buget": json.loads(r[8] or "{}"), "urmatorul_eveniment": r[9],
            "afisaj": f"{r[2]}/{r[3]}",
            "intentii": dict(con.execute("SELECT stare, COUNT(*) FROM m15_intentii GROUP BY stare").fetchall())}
