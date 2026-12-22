"""Laboratorul virtual (mandatul rev. 2 din issue #1, „Instalare și feedback real din piață”; R07/Net §2). SIMULARE.

Captură PROSPECTIVĂ în firul motorului, și cu interfața închisă: la fiecare oră închisă, regula R07_1h_observare_v1
(pariuai.scalp_reguli.r07, parametrii de referință: opt bare comprimate ≤ 1,5 ATR lângă extrema de 20, media de 20 în sensul
străpungerii, închiderea dincolo de interval; distanța originală, țintă 1:1, cel mult 30 de ore, pauză 30 de bare pe simbol)
e calculată DIRECT pe ultima bară completă (fără întârzierea de două bare din semnale() în lot), pe universul original de 40
de contracte și, SEPARAT, pe lista suplimentară. Observația — cheia (versiune, simbol, ora barei), ora citirii, ora scrierii,
dovezile, decizia sau motivul refuzului, costul anticipat, riscul — se scrie ÎNAINTE de orice rezultat și nu se mai schimbă.

Portofolii virtuale separate, același capital de referință (10.000 USD virtuali), același buget de risc pe intrare (riscul pe
tranzacție al contului principal, citit, nu schimbat) și aceleași momente eligibile; fără transfer de pierderi sau bugete,
fără umplerea locurilor libere, fără reutilizarea capitalului eliberat de alt portofoliu:
  R07            candidatul (versiunea înghețată de control);
  R07_invers     sensul opus pe aceleași ocazii;
  R07_aleator    sens ales din sămânța fixată (determinist pe cheie);
  R07_invatare   candidatul de învățare: alimentat la fiecare oră NUMAI cu rezultate mature și eligibile ale controlului, în
                 ordinea publicării; fiecare decizie păstrează versiunea modelului și nu se mai schimbă;
  R07_volum      (v2) ipoteza H-V1, pre-înregistrată: numai străpungerile cu volum relativ ≥ 1,5 × media celor 20 de bare
                 anterioare; serie separată, cu T0 propriu (prima oră observată de v2); refuzurile ipotetic;
  numerar        abținerea (0 prin construcție, raportată ca martor).
Refuzurile (pauză, refuzul candidatului, ora ratată) se evaluează IPOTETIC, la aceleași costuri, separat.

Execuția e simulată pe cotații REALE observate: prima cotație bid/ask primită DUPĂ scrierea deciziei (engine.tickers, nivelul 1,
fără adâncime), cu latența și mărimea disponibilă la nivelul 1 (peste ea = „neexecutabil la nivelul 1”, păstrat distinct);
LONG la ask, SHORT la bid; comision 5 pb pe fiecare latură; costul execuției față de mijloc raportat separat, o singură dată
(e deja în preț); finanțarea pe [intrare, ieșire) cu segmentele brokerului (ora fără rată = incomplet, fără lecție). Ieșirea:
stopul (la cotația care îl atinge — un gap dă primul preț accesibil), ținta 1:1, 30 de ore; când firul a lipsit, traseul se
reconstituie pe lumânările de 1 minut (altfel 1 oră, „aproximare”), iar ținta și stopul în aceeași bară = stop (prudent).
Diagnostic la 5, 15, 60 de minute și 6 ore. Nimic nu închide anticipat pentru un raport.

Numai citire din memorie.db; scriere numai în date/laborator_virtual.db. Fără broker, ordine, chei, rețea; nu schimbă
profilul, limitele, levierul, validările; nu se numără la poarta pentru bani reali; niciun candidat nu preia strategia principală."""
from __future__ import annotations

import hashlib
import json
import math
import random
import sqlite3
import statistics
import threading
import time
from pathlib import Path

from . import contabilitate_finantare as CF
from . import scalp_reguli as R

VERSIUNE = "laborator-virtual-4"
REGULA = "R07_1h_observare_v1"
FISIER_DB, FISIER_JSON = "laborator_virtual.db", "laborator_virtual.json"
CAPITAL = 10_000.0
FEE = 0.0005
SALT = 0.002
H, M = 3_600_000, 60_000
GRATIE_MS = 90_000                 # bara orară se citește la ≥ 90 s după închidere
RATAT_MS = 15 * M                  # peste 15 min după închidere: ora e „ratată” (numai ipotetic, nicio execuție retroactivă)
FARA_COTATIE_MS = 15 * M           # fără cotație bilaterală după scriere în 15 min: neexecutat
PROASPAT_S = 15.0
MAX_DESCHISE = 10                  # limita simultană pe portofoliu
DIAG = (("5m", 5 * M), ("15m", 15 * M), ("60m", 60 * M), ("6h", 6 * H))
SAMANTA = 20261222
PRIOR_INVATARE = 20.0              # încrederea a priori (în episoade) că netul mediu e 0
PORTOFOLII = ("R07", "R07_invers", "R07_aleator", "R07_invatare", "R07_volum")
PRAG_VR = 1.5                      # H-V1 (cercetare/rev2/ipoteze.json): prag fixat înainte de test, nu căutat
# Universul original de 40 (reprodus după studiu_reguli.incarca pe instantaneul din 21.12 19:25 UTC: top 40 după bare cu v>0 în
# 06.06–01.10.2026, fără „-2”, + BTC/ETH, ≥400 bare) și lista suplimentară (eligibilă după istoric, lichiditate, calitatea
# datelor — perpetuă, ≥28 de zile, ultimele 102 bare fără goluri, volum median ≥ 1 mil. USD/zi pe 14 zile; fără profit).
ORIGINAL = ("AAVE/USD:USD", "ADA/USD:USD", "ALGO/USD:USD", "APT/USD:USD", "ATOM/USD:USD", "AVAX/USD:USD", "BCH/USD:USD", "BTC/USD:USD",
            "CRV/USD:USD", "DOGE/USD:USD", "DOT/USD:USD", "ENA/USD:USD", "ETH/USD:USD", "FARTCOIN/USD:USD", "FIL/USD:USD", "HYPE/USD:USD",
            "INJ/USD:USD", "LINK/USD:USD", "LTC/USD:USD", "NEAR/USD:USD", "PEPE/USD:USD", "SHIB/USD:USD", "SOL/USD:USD", "SUI/USD:USD",
            "TAO/USD:USD", "TRUMP/USD:USD", "UNI/USD:USD", "WLD/USD:USD", "XLM/USD:USD", "XMR/USD:USD", "XRP/USD:USD", "ZEC/USD:USD",
            "ARB/USD:USD", "ICP/USD:USD", "ONDO/USD:USD", "OP/USD:USD", "BNB/USD:USD", "FET/USD:USD", "WIF/USD:USD", "ETC/USD:USD")
SUPLIMENTAR = ("NVDAX/USD:USD", "RIVER/USD:USD", "STRK/USD:USD", "XAU/USD:USD", "MSTRX/USD:USD", "SOXL/USD:USD", "XAG/USD:USD",
               "XAUT/USD:USD", "QNT/USD:USD", "SPCXX/USD:USD", "PUMP/USD:USD")

SCHEMA = """
CREATE TABLE IF NOT EXISTS lv_meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS lv_observatii (cheie TEXT PRIMARY KEY, versiune TEXT, regula TEXT, simbol TEXT, lista TEXT, ora_barei INTEGER,
  ts_citire INTEGER, ts_scriere INTEGER, semnal INTEGER, distanta REAL, referinta REAL, decizie TEXT, motiv TEXT, dovezi TEXT,
  cost_pb_min REAL, cost_pb_max REAL, risc_usd REAL);
CREATE TRIGGER IF NOT EXISTS lv_obs_fara_modificare BEFORE UPDATE ON lv_observatii BEGIN SELECT RAISE(ABORT, 'observatia e imuabila'); END;
CREATE TRIGGER IF NOT EXISTS lv_obs_fara_stergere BEFORE DELETE ON lv_observatii BEGIN SELECT RAISE(ABORT, 'observatia e imuabila'); END;
CREATE TABLE IF NOT EXISTS lv_decizii (id INTEGER PRIMARY KEY AUTOINCREMENT, portofoliu TEXT, versiune_model TEXT, cheie TEXT, simbol TEXT,
  lista TEXT, sens INTEGER, decizie TEXT, motiv TEXT, ts_decizie INTEGER, distanta REAL, risc_usd REAL, UNIQUE (portofoliu, cheie));
CREATE TRIGGER IF NOT EXISTS lv_dec_fara_modificare BEFORE UPDATE ON lv_decizii BEGIN SELECT RAISE(ABORT, 'decizia e imuabila'); END;
CREATE TRIGGER IF NOT EXISTS lv_dec_fara_stergere BEFORE DELETE ON lv_decizii BEGIN SELECT RAISE(ABORT, 'decizia e imuabila'); END;
CREATE TABLE IF NOT EXISTS lv_pozitii (decizie_id INTEGER PRIMARY KEY, ipotetic INTEGER, stare TEXT, ts_cotatie INTEGER, latenta_ms INTEGER,
  bid REAL, ask REAL, marime_l1 REAL, adancime TEXT, pret_intrare REAL, mijloc_intrare REAL, cantitate REAL, notional REAL, stop REAL,
  tinta REAL, termen INTEGER, ultim_ts INTEGER, ts_iesire INTEGER, pret_iesire REAL, mijloc_iesire REAL, motiv_iesire TEXT, rezolutie TEXT,
  brut REAL, comisioane REAL, finantare REAL, finantare_ore_lipsa INTEGER, cost_executie REAL, net REAL);
CREATE TABLE IF NOT EXISTS lv_diagnostice (decizie_id INTEGER, orizont TEXT, ts INTEGER, bid REAL, ask REAL, miscare_pb REAL, sursa TEXT,
  PRIMARY KEY (decizie_id, orizont));
CREATE TABLE IF NOT EXISTS lv_cotatii (simbol TEXT, ts INTEGER, bid REAL, ask REAL, bid_size REAL, ask_size REAL, PRIMARY KEY (simbol, ts));
CREATE TABLE IF NOT EXISTS lv_capital (ts INTEGER, portofoliu TEXT, capital_marcat REAL, realizat REAL, nerealizat REAL, deschise INTEGER,
  PRIMARY KEY (ts, portofoliu));
CREATE TABLE IF NOT EXISTS lv_model (versiune TEXT PRIMARY KEY, ts INTEGER, exemple INTEGER, parametri TEXT);
CREATE TABLE IF NOT EXISTS lv_evenimente (ts INTEGER, tip TEXT, detalii TEXT);
"""


def _deschide(cale_db) -> sqlite3.Connection:
    c = sqlite3.connect(str(cale_db), timeout=30)
    c.execute("PRAGMA journal_mode=WAL")
    c.executescript(SCHEMA)
    return c


def _meta(c, k, implicit=None):
    r = c.execute("SELECT v FROM lv_meta WHERE k = ?", (k,)).fetchone()
    return json.loads(r[0]) if r else implicit


def _pune_meta(c, k, v):
    c.execute("INSERT OR REPLACE INTO lv_meta VALUES (?, ?)", (k, json.dumps(v, ensure_ascii=False)))


def _ev(c, acum, tip, d):
    c.execute("INSERT INTO lv_evenimente VALUES (?,?,?)", (int(acum), tip, json.dumps(d, ensure_ascii=False, default=str)))


def inchiriaza(c, proprietar: str, acum_ms: int, durata_ms: int = 10 * M) -> bool:
    """Un singur scriitor: închirierea în lv_meta, sub BEGIN IMMEDIATE."""
    c.execute("BEGIN IMMEDIATE")
    try:
        r = _meta(c, "chirias")
        if r and r["cine"] != proprietar and r["pana"] > acum_ms:
            c.execute("ROLLBACK"); return False
        _pune_meta(c, "chirias", {"cine": proprietar, "pana": int(acum_ms) + durata_ms}); c.execute("COMMIT"); return True
    except Exception:
        c.execute("ROLLBACK"); raise


def amprenta_cod() -> dict:
    f = lambda p: hashlib.sha256(Path(p).read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    return {"scalp_reguli.py": f(R.__file__), "laborator_virtual.py": f(__file__), "scalp_reguli.VERSIUNE": R.VERSIUNE}


def protocol(c, acum_ms, risc_pct) -> dict:
    """Scris o singură dată, înaintea primei observații: versiunea, T0, universul, costurile, criteriile, amprenta."""
    p = _meta(c, "protocol")
    if p: return p
    T0 = (int(acum_ms) // H + 1) * H
    p = {"versiune": VERSIUNE, "regula": REGULA, "T0_ms": T0, "univers_original": list(ORIGINAL), "lista_suplimentara": list(SUPLIMENTAR),
         "parametri": {"raport_tinta": R.REGULI["R07"][1], "max_bare": R.MAX_BARE, "pauza_bare": R.PAUZA, "comprimare_atr": 1.5, "apropiere_atr": 0.25},
         "capital_referinta_usd": CAPITAL, "risc_pe_intrare_pct": risc_pct, "limita_simultana": MAX_DESCHISE,
         "costuri": {"comision_pb_pe_latura": FEE * 1e4, "spread": "bid/ask observat", "impact": "necunoscut (nivelul 1 fără adâncime)",
                     "finantare": "segmentele [intrare, ieșire) cu rata etichetei; lipsa = incomplet"},
         "criterii": "≥100 episoade mature pe ≥30 zile active; evaluare unică la termenul fixat; limite inferioare simultane 95% (blocuri de zile, "
                     "Holm) ale netului după stres (+5 pb; execuție ×1,5) și ale diferențelor față de martori > 0; fără concluzii pe eșantioane mici",
         "martori": ["numerar", "R07_invers", "R07_aleator (sămânța %d)" % SAMANTA, "politica veche înghețată (contul principal, raportată separat)"],
         "diagnostic": [k for k, _ in DIAG], "samanta": SAMANTA, "amprente": amprenta_cod(), "scris_la": int(acum_ms)}
    p["amprenta"] = hashlib.sha256(json.dumps(p, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    _pune_meta(c, "protocol", p)
    return p


def protocol_v2(c, acum_ms) -> dict:
    """Seria R07_volum (H-V1) pornește cu v2: protocolul ei separat, cu T0 propriu; protocolul v1 rămâne neschimbat."""
    p = _meta(c, "protocol_R07_volum")
    if p: return p
    p = {"versiune": VERSIUNE, "portofoliu": "R07_volum", "ipoteza": "H-V1 (cercetare/rev2/ipoteze.json)", "prag_vr": PRAG_VR,
         "T0_ms": (int(acum_ms) // H + 1) * H, "dezvoltare": "06.06–01.10.2026: +104,6 pb cu volum vs fără (t 2,21), rezidual după BTC +83,9 pb (t 2,05); "
         "după corecția Holm pentru două ipoteze nu e semnificativă → numai confirmare prospectivă", "scris_la": int(acum_ms)}
    _pune_meta(c, "protocol_R07_volum", p)
    return p


# ------------------------------------------------------------------------------------------------ observația orară
def bare_pana_la(mem, simbol, bara_ms, n=102):
    """Ultimele n bare orare cu începutul ≤ bara_ms, din memorie (numai citire). → (Bare, motiv) ; motiv = None dacă sunt complete."""
    rr = mem.execute("SELECT ts, o, h, l, c, v FROM candles WHERE symbol = ? AND ts <= ? ORDER BY ts DESC LIMIT ?", (simbol, int(bara_ms), n)).fetchall()[::-1]
    if len(rr) < n: return None, "istoric sub 102 bare"
    if rr[-1][0] != int(bara_ms): return None, "bara orară lipsă"
    if any(b[0] - a[0] != H for a, b in zip(rr, rr[1:])): return None, "goluri în ultimele 102 bare"
    for ts, o, h, l, cl, v in rr:
        if not all(x is not None and math.isfinite(x) for x in (o, h, l, cl)) or not (0 < l <= min(o, cl) <= max(o, cl) <= h) or (v is not None and v < 0):
            return None, "bară nevalidă"
    # volumul lipsă rămâne NaN (nu 0): R07 nu folosește volumul, dar VR-ul H-V1 cere toate cele 21 de volume observate (TAI-10H H05)
    return R.Bare([r[0] // 1000 for r in rr], [float(r[1]) for r in rr], [float(r[2]) for r in rr], [float(r[3]) for r in rr],
                  [float(r[4]) for r in rr], [float(r[5]) if r[5] is not None else math.nan for r in rr], 3600), None


def volum_relativ(v, i):
    """VR = volumul barei i / media celor 20 dinainte. Validare unică (TAI-10H H05): toate cele 21 de volume trebuie observate
    (None / NaN → date insuficiente; zero observat e valid). → (vr sau None, motiv sau None)."""
    if i < 20: return None, "date insuficiente: sub 21 de bare"
    w = v[i - 20:i + 1]
    if any(x is None or not math.isfinite(x) for x in w): return None, "date insuficiente: volum lipsă în cele 21 de bare"
    vm = math.fsum(w[:-1]) / 20
    if vm <= 0: return None, "date insuficiente: media volumului este zero"
    return w[-1] / vm, None


def semnal_flux(b: "R.Bare"):
    """r07 direct pe ultima bară completă. → (sens, distanța, dovezi)."""
    I = R.Ind(b); i = b.n - 1
    s, d = R.r07(i, b, I)
    vi = b.v[i] if math.isfinite(b.v[i]) else None
    dov = {"bara": [b.ts[i], b.o[i], b.h[i], b.l[i], b.c[i], vi], "atr": I.atr[i - 1], "max8": I.max8[i - 1], "min8": I.min8[i - 1],
           "max20": I.max20[i - 1], "min20": I.min20[i - 1], "ma20": I.ma20[i - 1], "ma20_8": I.ma20[i - 8], "c_ant": b.c[i - 1]}
    dov["vr"], dov["vr_motiv"] = volum_relativ(b.v, i)                   # volumul relativ (H-V1), cunoscut la închiderea barei
    dov["amprenta"] = hashlib.sha256(json.dumps(dov, sort_keys=True).encode()).hexdigest()[:12]
    return int(s or 0), (float(d) if d else None), dov


def sens_aleator(cheie: str) -> int:
    return 1 if int(hashlib.sha256(f"{SAMANTA}:{cheie}".encode()).hexdigest(), 16) % 2 else -1


def _pauza(c, simbol, bara_ms) -> bool:
    r = c.execute("SELECT MAX(ora_barei) FROM lv_observatii WHERE simbol = ? AND regula = ? AND semnal != 0 AND decizie IN ('intrare', 'ratata')",
                  (simbol, REGULA)).fetchone()[0]                       # ca în lot: orice semnal care ar fi fost intrare pornește pauza
    return r is not None and (int(bara_ms) - int(r)) < R.PAUZA * H


def model_invatare(c, acum_ms) -> dict:
    """Candidatul de învățare: netul mediu (pb) al controlului R07 pe sens, numai episoade mature și eligibile, închise până acum,
    în ordinea închiderii; micșorat spre 0 cu PRIOR_INVATARE episoade. Acceptă un sens numai dacă estimarea e > 0."""
    rr = c.execute("SELECT d.sens, p.net, p.notional, p.ts_iesire FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07' "
                   "AND p.stare = 'inchisa' AND p.ts_iesire <= ? AND p.finantare_ore_lipsa = 0 AND p.net IS NOT NULL AND p.notional > 0 ORDER BY p.ts_iesire",
                   (int(acum_ms),)).fetchall()
    par = {}
    for s in (1, -1):
        v = [n / q * 1e4 for sens, n, q, _ in rr if sens == s]
        par[str(s)] = {"n": len(v), "estimare_pb": (sum(v) / (len(v) + PRIOR_INVATARE)) if v else 0.0}
    ver = f"inv-{len(rr)}-" + hashlib.sha256(json.dumps(par, sort_keys=True).encode()).hexdigest()[:8]
    c.execute("INSERT OR IGNORE INTO lv_model VALUES (?,?,?,?)", (ver, int(acum_ms), len(rr), json.dumps(par)))
    return {"versiune": ver, "par": par}


def observa(c, mem, bara_ms, acum_ms, risc_usd, tickers, ceas=None) -> int:
    """Observația orei care începe la bara_ms, pentru tot universul. Scrisă înaintea oricărui rezultat. → numărul de semnale."""
    ceas = ceas or (lambda: max(int(acum_ms), int(time.time() * 1000)))      # ora reală a scrierii (niciodată înaintea pasului)
    ratata = int(acum_ms) - (int(bara_ms) + H) > RATAT_MS
    model = model_invatare(c, acum_ms)
    n = 0
    for lista, simboluri in (("original", ORIGINAL), ("suplimentar", SUPLIMENTAR)):
        for sym in simboluri:
            cheie = f"{REGULA}|{sym}|{int(bara_ms)}"
            if c.execute("SELECT 1 FROM lv_observatii WHERE cheie = ?", (cheie,)).fetchone(): continue        # restart / duplicat
            ts_citire = ceas()
            b, motiv = bare_pana_la(mem, sym, bara_ms)
            s, d, dov = (0, None, {}) if b is None else semnal_flux(b)
            q = (tickers or {}).get(sym) or {}
            sp = (q["ask"] - q["bid"]) / q["mid"] if q.get("cotatie_bilaterala") and q.get("bid") and q.get("ask") and q.get("mid") else None
            cmin = 2 * FEE * 1e4 + (sp * 1e4 if sp is not None else 0.0); cmax = cmin * 1.5 + 5.0
            if b is None: dec, mot = "date incomplete", motiv
            elif not s: dec, mot = "abtinere", None
            elif ratata: dec, mot = "ratata", "oră citită la peste 15 min după închidere: numai ipotetic"
            elif _pauza(c, sym, bara_ms): dec, mot = "pauza", "pauza de 30 de bare pe simbol"
            else: dec, mot = "intrare", None
            c.execute("INSERT INTO lv_observatii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (cheie, VERSIUNE, REGULA, sym, lista, int(bara_ms), ts_citire, ceas(), s, d, b.c[-1] if b else None, dec, mot,
                       json.dumps(dov), round(cmin, 2), round(cmax, 2), risc_usd if s else None))
            if not s: continue
            n += 1
            ts_dec = ceas()
            t0v = (_meta(c, "protocol_R07_volum") or {}).get("T0_ms")
            for port in PORTOFOLII:
                if port == "R07_volum" and (t0v is None or int(bara_ms) + H < int(t0v)): continue      # seria nouă începe la T0-ul ei
                sens = {"R07": s, "R07_invers": -s, "R07_aleator": sens_aleator(cheie)}.get(port, s)
                vm, dp, mp = "control", dec, mot
                if port == "R07_invatare":
                    vm = model["versiune"]
                    if dec == "intrare" and not model["par"][str(s)]["estimare_pb"] > 0:
                        dp, mp = "refuz", f"estimarea învățată {model['par'][str(s)]['estimare_pb']:+.2f} pb ≤ 0 (n={model['par'][str(s)]['n']})"
                if port == "R07_volum":
                    vm = "H-V1 VR≥%.1f" % PRAG_VR
                    if dov.get("vr") is None and dov.get("vr_motiv"):
                        dp, mp = "date insuficiente", dov["vr_motiv"]                # nici intrare, nici în grupele de volum (refuzuri ipotetice)
                    elif dec == "intrare" and not (dov.get("vr") is not None and dov["vr"] >= PRAG_VR):
                        dp, mp = "refuz", "volum relativ %s < %.1f" % ("necunoscut" if dov.get("vr") is None else f"{dov['vr']:.2f}", PRAG_VR)
                if dp == "intrare" and _deschise(c, port) >= MAX_DESCHISE:
                    dp, mp = "refuz", "limita simultană a portofoliului"
                cur = c.execute("INSERT OR IGNORE INTO lv_decizii (portofoliu, versiune_model, cheie, simbol, lista, sens, decizie, motiv, ts_decizie, distanta, "
                                "risc_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?)", (port, vm, cheie, sym, lista, sens, dp, mp, ts_dec, d, risc_usd))
                if cur.rowcount and dp != "date insuficiente":
                    c.execute("INSERT INTO lv_pozitii (decizie_id, ipotetic, stare, termen, ultim_ts) VALUES (?,?,?,?,?)",
                              (cur.lastrowid, 0 if dp == "intrare" else 1, "asteapta_cotatie", ts_dec + R.MAX_BARE * H, ts_dec))
    c.commit()
    return n


def _deschise(c, port) -> int:
    return c.execute("SELECT COUNT(*) FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = ? AND p.ipotetic = 0 "
                     "AND p.stare IN ('asteapta_cotatie', 'deschisa')", (port,)).fetchone()[0]


# ------------------------------------------------------------------------------------------------ execuția simulată
def _cotatie(t: dict, dupa_ms: int, acum_ms: int):
    """Cotația bilaterală de intrare — o singură regulă temporală (TAI-10H H04): pentru decizia scrisă la T, recepția trebuie să fie
    T < ts_primit ≤ min(acum, T + 15 min), deci niciodată înainte de scriere, după expirare sau în viitor față de ora evaluării;
    în plus proaspătă (cel mult PROASPAT_S înainte de acum). → dict sau None."""
    if not t or not t.get("cotatie_bilaterala"): return None
    bid, ask, tp = t.get("bid"), t.get("ask"), t.get("ts_primit") or t.get("ts")
    if not (bid and ask and tp) or not (0 < bid <= ask): return None
    tp_ms = tp * 1000
    if not (dupa_ms < tp_ms <= min(acum_ms, dupa_ms + FARA_COTATIE_MS)) or acum_ms / 1000 - tp > PROASPAT_S: return None
    return {"bid": float(bid), "ask": float(ask), "mid": (float(bid) + float(ask)) / 2, "ts": int(tp * 1000),
            "bid_size": _f(t.get("bid_size")), "ask_size": _f(t.get("ask_size"))}


def _f(x):
    try:
        v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def executa(c, tickers, acum_ms):
    for did, sym, sens, dist, risc, ts_dec in c.execute(
            "SELECT d.id, d.simbol, d.sens, d.distanta, d.risc_usd, d.ts_decizie FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id "
            "WHERE p.stare = 'asteapta_cotatie'").fetchall():
        q = _cotatie((tickers or {}).get(sym), ts_dec, acum_ms)
        if q is None:
            if acum_ms - ts_dec > FARA_COTATIE_MS:
                c.execute("UPDATE lv_pozitii SET stare = 'neexecutata', motiv_iesire = 'fără cotație bilaterală în 15 min după scriere' WHERE decizie_id = ?", (did,))
            continue
        px = q["ask"] if sens > 0 else q["bid"]
        if not dist or dist <= 0:
            c.execute("UPDATE lv_pozitii SET stare = 'neexecutata', motiv_iesire = 'distanță nevalidă' WHERE decizie_id = ?", (did,)); continue
        sd = dist / px; cost_rt = 2 * FEE + (q["ask"] - q["bid"]) / q["mid"]
        notional = risc / (sd + cost_rt + SALT); qty = notional / px
        l1 = q["ask_size"] if sens > 0 else q["bid_size"]
        adanc = "necunoscută" if l1 is None else ("acoperit la nivelul 1" if qty <= l1 else "peste nivelul 1 (neexecutabil la nivelul 1)")
        c.execute("UPDATE lv_pozitii SET stare = 'deschisa', ts_cotatie = ?, latenta_ms = ?, bid = ?, ask = ?, marime_l1 = ?, adancime = ?, pret_intrare = ?, "
                  "mijloc_intrare = ?, cantitate = ?, notional = ?, stop = ?, tinta = ?, termen = ?, ultim_ts = ? WHERE decizie_id = ?",
                  (q["ts"], q["ts"] - ts_dec, q["bid"], q["ask"], l1, adanc, px, q["mid"], qty, qty * px, px - sens * dist,
                   px + sens * R.REGULI["R07"][1] * dist, q["ts"] + R.MAX_BARE * H, q["ts"], did))
        c.execute("INSERT OR IGNORE INTO lv_cotatii VALUES (?,?,?,?,?,?)", (sym, q["ts"], q["bid"], q["ask"], q["bid_size"], q["ask_size"]))


def _inchide(c, mem, did, sym, sens, p, ts, px, mijloc, motiv, rezolutie, acum_ms):
    t_in, qty, pin = p["ts_cotatie"], p["cantitate"], p["pret_intrare"]
    brut = sens * qty * (px - pin)
    com = -(qty * pin + qty * px) * FEE
    fin, lipsa = 0.0, 0
    segm = CF.segmente(int(t_in), int(ts)) if ts > t_in else []
    if segm and ":" in sym:
        rates = dict(mem.execute("SELECT ts, rate FROM funding WHERE symbol = ? AND ts BETWEEN ? AND ? AND ts <= ?",
                                 (sym, segm[0][0], segm[-1][0], int(acum_ms))).fetchall())
        for L, fr in segm:
            r = rates.get(L)
            if r is None: lipsa += 1
            else: fin += -sens * qty * pin * float(r) * fr
    ce = (abs(pin - p["mijloc_intrare"]) * qty if p.get("mijloc_intrare") else 0.0) + (abs(px - mijloc) * qty if mijloc else 0.0)
    c.execute("UPDATE lv_pozitii SET stare = 'inchisa', ts_iesire = ?, pret_iesire = ?, mijloc_iesire = ?, motiv_iesire = ?, rezolutie = ?, brut = ?, "
              "comisioane = ?, finantare = ?, finantare_ore_lipsa = ?, cost_executie = ?, net = ? WHERE decizie_id = ?",
              (int(ts), px, mijloc, motiv, rezolutie, brut, com, fin, lipsa, ce, brut + com + fin, did))


def _reconstituie(c, mem, did, sym, sens, p, pana_la, acum_ms) -> bool:
    """Traseul dintre ultima urmărire și acum, pe 1 minut (altfel 1 oră, „aproximare”). Ținta și stopul în aceeași bară = stop."""
    de_la = int(p["ultim_ts"]); fin = min(int(pana_la), int(p["termen"]))
    for tabel, pas, rez in (("candles_1m", M, "1 minut"), ("candles", H, "1 oră (aproximare)")):
        rr = mem.execute(f"SELECT ts, o, h, l, c FROM {tabel} WHERE symbol = ? AND ts >= ? AND ts + ? <= ? ORDER BY ts",
                         (sym, (de_la // pas + 1) * pas, pas, fin)).fetchall()
        if rr or tabel == "candles":
            break
    for ts, o, h, l, cl in rr:
        st, ti = p["stop"], p["tinta"]
        if (sens > 0 and o <= st) or (sens < 0 and o >= st):
            _inchide(c, mem, did, sym, sens, p, ts, o, None, "stop (gap la deschidere)", rez, acum_ms); return True
        atins_st = (l <= st) if sens > 0 else (h >= st)
        atins_ti = (h >= ti) if sens > 0 else (l <= ti)
        if atins_st:
            _inchide(c, mem, did, sym, sens, p, ts + pas, st, None, "stop" + (" (ținta în aceeași bară: prudent)" if atins_ti else ""), rez, acum_ms); return True
        if atins_ti:
            _inchide(c, mem, did, sym, sens, p, ts + pas, ti, None, "țintă", rez, acum_ms); return True
        c.execute("UPDATE lv_pozitii SET ultim_ts = ? WHERE decizie_id = ?", (ts + pas, did)); p["ultim_ts"] = ts + pas
    pas_ = M if rez == "1 minut" else H
    if rr and int(pana_la) >= int(p["termen"]) and rr[-1][0] + pas_ >= int(p["termen"]) - pas_:
        _inchide(c, mem, did, sym, sens, p, int(p["termen"]), rr[-1][4], None, "30 de ore", rez, acum_ms); return True
    return False


def urmareste(c, mem, tickers, acum_ms):
    acum_s = acum_ms / 1000
    col = ("decizie_id", "ts_cotatie", "cantitate", "pret_intrare", "mijloc_intrare", "stop", "tinta", "termen", "ultim_ts")
    for row in c.execute(f"SELECT d.simbol, d.sens, {', '.join('p.' + k for k in col)} FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id "
                         "WHERE p.stare = 'deschisa'").fetchall():
        sym, sens = row[0], row[1]; p = dict(zip(col, row[2:])); did = p["decizie_id"]
        t = (tickers or {}).get(sym) or {}
        q = None
        if t.get("cotatie_bilaterala") and t.get("bid") and t.get("ask") and p["ultim_ts"] < (t.get("ts_primit") or 0) * 1000 <= acum_ms and acum_s - (t.get("ts_primit") or 0) <= PROASPAT_S:
            q = {"bid": float(t["bid"]), "ask": float(t["ask"]), "ts": int(t["ts_primit"] * 1000)}
        if q is None or q["ts"] - p["ultim_ts"] > 2 * M:          # a lipsit urmărirea: întâi traseul pe lumânări
            if _reconstituie(c, mem, did, sym, sens, p, acum_ms if q is None else q["ts"], acum_ms): continue
        if q is None:
            continue
        iesire = q["bid"] if sens > 0 else q["ask"]; mij = (q["bid"] + q["ask"]) / 2
        for nume, dt in DIAG:
            if q["ts"] >= p["ts_cotatie"] + dt:
                c.execute("INSERT OR IGNORE INTO lv_diagnostice VALUES (?,?,?,?,?,?,?)",
                          (did, nume, q["ts"], q["bid"], q["ask"], sens * (iesire - p["pret_intrare"]) / p["pret_intrare"] * 1e4, "cotație"))
        if (sens > 0 and iesire <= p["stop"]) or (sens < 0 and iesire >= p["stop"]):
            _inchide(c, mem, did, sym, sens, p, q["ts"], iesire, mij, "stop", "cotație", acum_ms)
        elif (sens > 0 and q["bid"] >= p["tinta"]) or (sens < 0 and q["ask"] <= p["tinta"]):
            _inchide(c, mem, did, sym, sens, p, q["ts"], p["tinta"], mij, "țintă", "cotație", acum_ms)
        elif q["ts"] >= p["termen"]:
            _inchide(c, mem, did, sym, sens, p, q["ts"], iesire, mij, "30 de ore", "cotație", acum_ms)
        else:
            c.execute("UPDATE lv_pozitii SET ultim_ts = ? WHERE decizie_id = ?", (q["ts"], did))
            u = c.execute("SELECT MAX(ts) FROM lv_cotatii WHERE simbol = ?", (sym,)).fetchone()[0]
            if u is None or q["ts"] - u >= 15_000:
                c.execute("INSERT OR IGNORE INTO lv_cotatii VALUES (?,?,?,?,?,?)", (sym, q["ts"], q["bid"], q["ask"], _f(t.get("bid_size")), _f(t.get("ask_size"))))


def marcheaza_capital(c, tickers, acum_ms):
    ora = int(acum_ms) // H * H
    if c.execute("SELECT 1 FROM lv_capital WHERE ts = ? LIMIT 1", (ora,)).fetchone(): return
    for port in PORTOFOLII:
        real = c.execute("SELECT COALESCE(SUM(p.net), 0) FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = ? AND p.ipotetic = 0 "
                         "AND p.stare = 'inchisa'", (port,)).fetchone()[0]
        nereal, n = 0.0, 0
        for sym, sens, q, pin in c.execute("SELECT d.simbol, d.sens, p.cantitate, p.pret_intrare FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id "
                                           "WHERE d.portofoliu = ? AND p.ipotetic = 0 AND p.stare = 'deschisa'", (port,)).fetchall():
            t = (tickers or {}).get(sym) or {}; n += 1
            px = (t.get("bid") if sens > 0 else t.get("ask")) or t.get("last")
            if px: nereal += sens * q * (float(px) - pin) - q * pin * FEE
        c.execute("INSERT OR IGNORE INTO lv_capital VALUES (?,?,?,?,?,?)", (ora, port, CAPITAL + real + nereal, real, nereal, n))


# ------------------------------------------------------------------------------------------------ pasul
def pas(cale_memorie, cale_db, acum_ms, tickers, proprietar="motor", risc_pct=1.0, ceas=None) -> dict:
    c = _deschide(cale_db)
    mem = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        if not inchiriaza(c, proprietar, acum_ms):
            return {"stare": "alt scriitor activ"}
        risc_usd = CAPITAL * float(risc_pct) / 100.0
        pr = protocol(c, acum_ms, float(risc_pct)); pv = protocol_v2(c, acum_ms)
        ult = _meta(c, "ultima_bara")
        bara = int(acum_ms) // H * H - H                               # ultima bară completă
        semnale = 0
        if bara + H >= pr["T0_ms"] and int(acum_ms) >= bara + H + GRATIE_MS:
            urm = bara if ult is None else int(ult) + H
            for b in range(max(urm, pr["T0_ms"] - H), bara + H, H):    # orele lipsă se observă în ordine (marcate „ratată”)
                semnale += observa(c, mem, b, acum_ms, risc_usd, tickers, ceas)
                _pune_meta(c, "ultima_bara", b); c.commit()
                _ev(c, acum_ms, "observatie", {"bara": b, "semnale": semnale})
        executa(c, tickers, acum_ms)
        urmareste(c, mem, tickers, acum_ms)
        marcheaza_capital(c, tickers, acum_ms)
        c.commit()
        return {"stare": "ok", "semnale": semnale, "T0_ms": pr["T0_ms"]}
    finally:
        mem.close(); c.close()


# ------------------------------------------------------------------------------------------------ raportul
def _cuantile(v, qs=(0.5, 0.95, 0.99)):
    if not v: return {f"p{int(q * 100)}": None for q in qs}
    s = sorted(v)
    return {f"p{int(q * 100)}": s[min(len(s) - 1, int(math.ceil(q * len(s))) - 1)] for q in qs}


def rezumat(cale_db, acum_ms=None) -> dict:
    """Numai citire (mode=ro). Pe portofoliu și fereastră: decizii, intrări, refuzuri, deschise, închise, net, costuri, risc, latență."""
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    f = Path(cale_db)
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "neînceput"}
    c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        pr = _meta(c, "protocol") or {}
        out = {"versiune": VERSIUNE, "regula": REGULA, "calculat_la": acum, "T0_ms": pr.get("T0_ms"), "protocol_amprenta": pr.get("amprenta"),
               "observatii": dict(c.execute("SELECT decizie, COUNT(*) FROM lv_observatii GROUP BY decizie").fetchall()),
               "ultima_observatie": c.execute("SELECT MAX(ora_barei), MAX(ts_scriere) FROM lv_observatii").fetchone(),
               "piete_cu_cotatie_utilizabila": c.execute("SELECT COUNT(DISTINCT simbol) FROM lv_cotatii WHERE ts > ?", (acum - 6 * H,)).fetchone()[0],
               "portofolii": {}, "ultimele_decizii": [], "nota": "Datele de piață sunt observate; execuțiile și rezultatele financiare sunt simulate. "
               "Ipoteticele (refuzuri, ore ratate) sunt separate. Numerarul = 0 prin construcție."}
        for nume, de_la in (("de la T0", 0), ("24 h", acum - 24 * H), ("72 h", acum - 72 * H)):
            fer = {}
            for port in PORTOFOLII:
                rr = c.execute("SELECT d.decizie, p.ipotetic, p.stare, p.net, p.notional, d.risc_usd, p.comisioane, p.finantare, p.cost_executie, p.latenta_ms, "
                               "p.finantare_ore_lipsa, p.adancime FROM lv_decizii d JOIN lv_pozitii p ON p.decizie_id = d.id WHERE d.portofoliu = ? AND d.ts_decizie >= ?",
                               (port, de_la)).fetchall()
                real = [r for r in rr if not r[1]]; ip = [r for r in rr if r[1]]
                inch = [r for r in real if r[2] == "inchisa"]; mat = [r for r in inch if r[10] == 0]
                net = [r[3] for r in mat]
                fer[port] = {"decizii": len(rr), "date_insuficiente": c.execute("SELECT COUNT(*) FROM lv_decizii WHERE portofoliu = ? AND decizie = 'date insuficiente' "
                                                                                 "AND ts_decizie >= ?", (port, de_la)).fetchone()[0], "intrari": len(real), "refuzuri_ipotetice": len(ip), "deschise": sum(r[2] == "deschisa" for r in real),
                             "neexecutate": sum(r[2] == "neexecutata" for r in rr), "inchise": len(inch), "mature_eligibile": len(mat),
                             "excluse_finantare_incompleta": len(inch) - len(mat),
                             "peste_nivelul_1": sum(1 for r in real if r[11] and r[11].startswith("peste")),
                             "net_usd": round(math.fsum(net), 4) if net else (0.0 if inch == [] and real == [] else None),
                             "pe_plus_pct": round(100 * sum(x > 0 for x in net) / len(net), 1) if net else None,
                             "castig_mediu": round(statistics.mean([x for x in net if x > 0]), 4) if any(x > 0 for x in net) else None,
                             "pierdere_medie": round(statistics.mean([x for x in net if x < 0]), 4) if any(x < 0 for x in net) else None,
                             "net_pb": round(math.fsum(r[3] for r in mat) / math.fsum(r[4] for r in mat) * 1e4, 2) if mat else None,
                             "net_R": round(math.fsum(r[3] for r in mat) / math.fsum(r[5] for r in mat), 3) if mat else None,
                             "comisioane": round(math.fsum(r[6] or 0 for r in inch), 4), "finantare": round(math.fsum(r[7] or 0 for r in inch), 4),
                             "cost_executie_in_pret": round(math.fsum(r[8] or 0 for r in inch), 4),
                             "ipotetic_net_usd": round(math.fsum(r[3] for r in ip if r[2] == "inchisa" and r[10] == 0), 4),
                             "latenta_ms": _cuantile([r[9] for r in real if r[9] is not None])}
            out["portofolii"][nume] = fer
        cap = {}
        for port in PORTOFOLII:
            v = [x for (x,) in c.execute("SELECT capital_marcat FROM lv_capital WHERE portofoliu = ? ORDER BY ts", (port,))]
            varf, dd = CAPITAL, 0.0
            for x in v: varf = max(varf, x); dd = min(dd, (x - varf) / varf)
            cap[port] = {"capital_marcat": round(v[-1], 2) if v else CAPITAL, "scadere_maxima_pct": round(100 * dd, 3), "puncte": len(v)}
        out["capital"] = cap
        out["ultimele_decizii"] = [dict(zip(("portofoliu", "simbol", "sens", "decizie", "motiv", "ts", "stare", "net", "motiv_iesire"), r)) for r in c.execute(
            "SELECT d.portofoliu, d.simbol, d.sens, d.decizie, d.motiv, d.ts_decizie, p.stare, p.net, p.motiv_iesire FROM lv_decizii d JOIN lv_pozitii p "
            "ON p.decizie_id = d.id ORDER BY d.id DESC LIMIT 24")]
        out["model_invatare"] = c.execute("SELECT versiune, ts, exemple, parametri FROM lv_model ORDER BY ts DESC LIMIT 1").fetchone()
        return out
    finally:
        c.close()


def raspuns(data_dir) -> dict:
    """Pentru pagină: ultimul rezumat scris de fir (fără calcul, fără scriere)."""
    f = Path(data_dir) / FISIER_JSON
    if not f.exists(): return {"versiune": VERSIUNE, "stare": "în așteptare: firul motorului scrie primul rezumat"}
    try: return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as ex: return {"versiune": VERSIUNE, "eroare": type(ex).__name__}


def ruleaza(engine, data_dir, perioada_s: float = 20.0, oprire: threading.Event | None = None):
    """Pornit o singură dată de motor (steagul LABORATOR_VIRTUAL). Un pas la 20 s; rezumatul la 5 min; erorile se notează local."""
    db = Path(data_dir) / FISIER_DB; vazute = {}; ultim_rez = 0.0
    try: risc_pct = float((getattr(engine, "s", None) or {}).get("risc_pe_tranzactie_pct", 1.0))
    except Exception: risc_pct = 1.0  # noqa: BLE001
    while not (oprire and oprire.is_set()):
        try:
            pas(engine.store.path, db, int(time.time() * 1000), dict(getattr(engine, "tickers", {}) or {}), "motor", risc_pct)
            if time.time() - ultim_rez >= 300:
                r = rezumat(db); f = Path(data_dir) / FISIER_JSON; tmp = f.with_suffix(".tmp")
                tmp.write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8"); tmp.replace(f); ultim_rez = time.time()
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"laborator_virtual: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
