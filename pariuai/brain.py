"""Creierul AI: experți învățați (nu reguli), combinați cu ponderi care se adaptează singure după rezultate,
diferit pentru fiecare regim de piață; validare anti-noroc; detector de „piața s-a schimbat”."""
import json
import math
import pickle
import re
import threading
import time

import numpy as np
import pandas as pd
from scipy.stats import norm

from . import cost
from .kraken_public_m31 import istoric_local
from .config import DATA_DIR
from .features import FEATURES, INTARZIERE_ETICHETA, MAESTRI

# Știrile au acoperire inegală în timp (arhiva are goluri, fluxul RSS acoperă doar ultimele zile). O trăsătură care
# spune doar „există știri” devine un ceas („suntem în ultimele zile”), iar modelul învață direcția acelor zile, nu
# știrea (v1.6: expertul știri dădea -1.00 pe toate cele 178 de piețe din cauza asta). De aceea:
#   - numărul de știri nu mai e intrare pentru niciun model;
#   - expertul „știri” învață și vorbește DOAR pe barele care chiar au o știre care încă contează;
#   - modelul complet (ml) și estimarea mărimii folosesc doar trăsăturile de preț (știrile au expertul lor).
STIRI_COLS = ["news_score", "news_expected", "news_count"]
FARA_STIRI = [c for c in FEATURES if c not in STIRI_COLS]
PRAG_SCOR_STIRE = 0.02          # ~2 zile după o știre importantă (descreștere cu constanta de 12 h)
PRAG_ASTEPTARE_STIRE = 0.0002   # reacția istorică așteptată, ca randament
MIN_STIRI_RANDURI = 2000        # sub atât, expertul știri tace (nu are din ce învăța fără să ghicească)
MIN_STIRI_ZILE = 30             # știrile trebuie să acopere cel puțin 30 de zile diferite

# Diferențele dintre piețe (protocol A5: „învață separat trendul comun și diferențele dintre monede”; B02/B04).
# Calibrarea izotonică e o funcție în trepte: pe o bară, 50–90% dintre piețe cad pe aceeași treaptă (pe 7.12, trend
# -0,1818 pe 75% din piețe, relații pe 90%), deci vocea spune același lucru despre toate piețele și pierde ordinea
# dintre ele. Pe 4 luni nevăzute (2.204 bare), ordinea BRUTĂ a fiecărui expert prezice mai bine care piață o ia
# înaintea celorlalte (IC pe bară, ml +0,084…0,096 față de +0,044…0,088 după trepte; ansamblul +0,094 → +0,117).
# Varianta „rang” a fiecărui expert de preț = nivelul comun al barei (mediana probabilității calibrate) + κ × rangul
# centrat al probabilității brute între piețele barei. κ = cu cât crește șansa de creștere față de restul pieței de la
# rangul mijlociu la cel maxim, măsurat pe date nevăzute la fiecare antrenare (implicit: același studiu).
# Deocamdată în UMBRĂ: `semnal_rang` e calculat, salvat și verificat după 6 ore ca vocea „ansamblu_rang”, dar
# deciziile, pragurile, consensul și pozițiile de studiu folosesc în continuare `semnal` (fără tăieri de frecvență).
RANG_EXPERTI = ("trend", "revenire", "relatii", "maestri", "ml")
KAPPA_IMPLICIT = {"trend": 0.107, "revenire": 0.114, "relatii": 0.115, "maestri": 0.077, "ml": 0.108}
KAPPA_MAX = 0.25
MIN_RANG = 20                   # sub atâtea piețe în aceeași decizie, rangul nu înseamnă nimic
VOCE_RANG = "ansamblu_rang"     # numele umbrei în tabelul predictions
# Ce au învățat vocile din rezultatele live (nu din istoric): rămâne și când se schimbă trăsăturile sau experții.
STARE_VOCI = ("weights_regime", "S", "calib", "_last_eval_id", "version")


def rang_centrat(x, ref) -> np.ndarray:
    """Locul fiecărei valori din x între valorile de referință ale barei, în (-0,5; 0,5); egalitățile primesc rangul
    mediu. Cu x = ref e rangul obișnuit (r - 0,5)/n - 0,5; cu x = câteva piețe (reacția rapidă la știri) le compară
    cu toate piețele barei, nu doar între ele."""
    ref = np.sort(np.asarray(ref, float))
    x = np.asarray(x, float)
    n = len(ref)
    if n == 0:
        return np.zeros(len(x))
    lo = np.searchsorted(ref, x, side="left")
    hi = np.searchsorted(ref, x, side="right")
    return (lo + hi) / 2.0 / n - 0.5


def kappa_din_oof(oos, y, ts) -> float:
    """Panta șansei de creștere (față de media barei) pe rangul centrat al predicției, din predicții pe date nevăzute."""
    d = pd.DataFrame({"p": np.asarray(oos, float), "y": np.asarray(y, float), "ts": np.asarray(ts)}).dropna()
    if len(d) < 1000:
        return float("nan")
    d = d[d.groupby("ts")["p"].transform("size") >= MIN_RANG]
    if d.empty:
        return float("nan")
    g = d.groupby("ts")
    rel = (g["p"].rank(method="average") - 0.5) / g["p"].transform("size") - 0.5
    yd = d["y"] - g["y"].transform("mean")
    den = float((rel ** 2).sum())
    return float(np.clip((rel * yd).sum() / den, 0.0, KAPPA_MAX)) if den > 0 else float("nan")


def are_stiri(df: pd.DataFrame) -> np.ndarray:
    """Barele pe care există o știre (a pieței sau macro) care încă contează."""
    return ((df["news_score"].abs() >= PRAG_SCOR_STIRE) | (df["news_expected"].abs() >= PRAG_ASTEPTARE_STIRE)).values


# Experți: fiecare e un model LightGBM antrenat pe alt tip de informație. Niciun prag pus de mână.
EXPERTI = {
    "trend": ["r6", "r12", "r24", "r72", "ema20_d", "ema50_d", "ema200_d", "range_pos20", "range_pos100", "vol_ratio",
              "rel24", "rel72", "lead_r24", "clasa_cod", "vol24"],
    "revenire": ["r1", "r3", "r6", "rsi14", "ema20_d", "vol_z", "atr_pct", "range_pos20", "vol24", "vol_ratio",
                 "hour_sin", "hour_cos", "dow", "clasa_cod", "fund", "fund_z"],
    "relatii": ["ll_1", "ll_2", "ll_3", "ll_sum", "lead_r1", "lead_r6", "lead_r24", "rel24", "r1", "r3", "vol24", "clasa_cod"],
    "stiri": ["news_score", "news_expected", "r1", "r3", "r24", "vol24", "clasa_cod", "hour_sin", "hour_cos"],
    "maestri": MAESTRI,  # Turtles, AQR/Moskowitz, Jegadeesh-Titman, Moreira-Muir, Druckenmiller (detalii: MAESTRI.md)
    "ml": FARA_STIRI,
}
VOCI = ["trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric"]
TAC_LA_ZERO = ("stiri", "kronos", "istoric")  # pentru aceste voci, 0 înseamnă „nu am nimic de spus despre piața asta”
# Voci fără vot în decizia orară (protocol C.4: „studiul zilnic de 15 ani poate informa stresul sau contextul; AUC 0,505
# nu justifică un vot orar”). Studiul pe 15 ani prezice direcția pe 5 ZILE, nu pe 6 ore; pe anii nevăzuți: AUC 0,505,
# Sharpe -0,045, „nu e noroc” 1%. Pe o bară dă aceeași valoare pe ~80% din piețe (altcoins = 0,5 × semnalul BTC), deci
# nu alege piețe; live (28 de bare, 7.12) IC -0,035 și 46,1% nimerit, opus vocilor de preț (Spearman -0,70 cu trend).
# Vocea rămâne calculată, salvată în `predictions` și verificată după 6 ore (umbră), iar stresul pieței din același
# studiu reduce în continuare riscul. Ponderea ei învățată din rezultate se păstrează; doar nu intră în medie și consens.
FARA_VOT_ORAR = ("istoric",)
# Reluarea deciziei complete (protocol, „De verificat astăzi”: „rejocarea acelorași date trunchiate la ora t trebuie să
# producă exact decizia salvată la t”). Vocile fiecărei bare se salvau deja în `predictions` (reluarea lor: 100 din 100),
# dar ponderile cu care s-a făcut media nu: ponderile se mișcă după fiecare rezultat, deci ansamblul unei bare trecute
# nu se mai putea reface exact (8.12, 35 de bare: 0 din 100 de momente identice, abatere până la 0,065). Acum ponderile
# de decizie ale fiecărei bare (cu regimul și înjumătățirea „în dificultate”) se salvează în `ponderi_decizie`.
TABEL_PONDERI = ("CREATE TABLE IF NOT EXISTS ponderi_decizie (ts INTEGER PRIMARY KEY, regim INTEGER, ponderi TEXT, "
                 "jumatate INTEGER, versiune INTEGER)")
ZILE_PONDERI = 60       # cât se păstrează (ca predicțiile)
BARE_RELUARE = 24       # câte bare salvate se reiau la verificarea orară


def _semnatura():
    return {n: list(c) for n, c in EXPERTI.items()}


# Frontiera frecvență–avantaj pe predicțiile NEVĂZUTE din antrenare (PLAN, „Prag și frecvență: curba frecvență–expectanță
# pe predicții OOF”). Frontiera live (cost.frontiera) are doar zilele de după ultima antrenare (8.12: 1,5 zile); aici
# aceeași întrebare — câte episoade pe zi și cât net ar da fiecare prag — pe luni de date, la fiecare reantrenare.
# Calibrarea e onestă: pliul j e calibrat doar pe pliurile dinaintea lui (în producție izotonica se potrivește pe toate
# pliurile, deci pe ele ar fi optimistă). Un episod = o piață pe o bară de 6 h fără suprapunere (ca ieșirea fixă după
# orizont). Net = direcția × mișcare − (2×5 pb comision + 2×3 pb alunecare + spreadul pieței) − funding pe orizont.
# Walk-forward 8.12 (8 ferestre de 14 zile, 18.08 → 8.12, aceeași regulă): sub pragul 0,35 netul e −28…−35 pb, pozitiv în
# cel mult 3 din 8 ferestre; la 0,35 + consens 2: 29 de episoade/zi, +30 pb în medie, mediana +2 pb, pozitiv în 4/8.
# O măsură, nu un filtru: nu schimbă nicio decizie, prag, tranzacție sau poziție de studiu.
PRAGURI_OOF = (0.10, 0.15, 0.20, 0.25, 0.30, 0.35)
FEREASTRA_OOF_ZILE = 14
SPREAD_IMPLICIT = 0.0005   # ca în motor, când piața nu are cotații înregistrate


def _rn(x, n: int):
    """Rotunjire pentru raport: None în loc de NaN/inf (panoul și jurnalul primesc JSON curat)."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, n) if math.isfinite(x) else None


def _pas_comun(ts, v) -> float:
    """Media pe bare a proporției de piețe care au exact aceeași valoare (treapta calibrării): 1 = vocea spune același
    lucru despre toate piețele, ~0 = păstrează ordinea dintre ele."""
    d = pd.DataFrame({"ts": ts, "v": np.round(np.asarray(v, float), 9)})
    g = d.groupby("ts")["v"]
    return float((g.agg(lambda s: s.value_counts().iloc[0]) / g.size()).mean()) if len(d) else float("nan")


def _ic_bara(ts, x, fwd) -> float:
    """IC Spearman între piețe, pe fiecare bară, apoi media (barele cu o singură valoare sau < MIN_RANG piețe: sărite)."""
    d = pd.DataFrame({"ts": ts, "x": np.asarray(x, float), "y": np.asarray(fwd, float)})
    d = d[d["y"] != 0]
    d = d[d.groupby("ts")["x"].transform("size") >= MIN_RANG]
    if d.empty:
        return float("nan")
    g = d.groupby("ts")
    rx, ry = g["x"].rank().to_numpy(float), g["y"].rank().to_numpy(float)
    a = pd.DataFrame({"ts": d["ts"].to_numpy(), "x": rx, "y": ry, "xy": rx * ry, "x2": rx * rx, "y2": ry * ry}) \
        .groupby("ts").mean()
    vx, vy = a["x2"] - a["x"] ** 2, a["y2"] - a["y"] ** 2   # corelația Pearson a rangurilor = Spearman, pe fiecare bară
    ok = (vx > 1e-12) & (vy > 1e-12)
    if not ok.any():
        return float("nan")
    ic = (a["xy"] - a["x"] * a["y"])[ok] / np.sqrt(vx[ok] * vy[ok])
    return float(ic.mean())


# [AI] rularea 15 — prețul ultimei tranzacții sare între bid și ask (pe o piață cu spread de 30 pb, ±15 pb la fiecare
# tranzacție). Eticheta și verificarea folosesc închiderea barei = ultima tranzacție, deci un expert care ghicește pe ce
# latură a fost ultima tranzacție pare că prezice prețul, deși nu se poate câștiga nimic din asta după spread.
# Pe 59,5 zile nevăzute (9.10 → 8.12), aceleași semnale, aceleași rânduri: IC pe bară al ansamblului 0,098 pe închidere,
# 0,020 pe mijlocul cotației Kraken (bid+ask)/2; la piețele cu spread 20–50 pb 0,122 → 0,012. Top 3 + ultimele 3 pe bară:
# brut +31,9 pb pe închidere, -1,2 pb pe mijloc. De aceea, la fiecare reantrenare, studiul se face și pe mijloc.
TOP_K_MIJLOC = 3


def _fwd_mijloc(ts, sym, mids: pd.DataFrame, horizon: int, bar: int) -> np.ndarray:
    """Randamentul log al mijlocului cotației pe `horizon` bare: ln(mijloc[ts + h·bar] / mijloc[ts]), cu mijlocul de la
    închiderea barei ts (convenția Kraken analytics: cotația cu marcajul ts ≈ închiderea lumânării cu marcajul ts,
    verificat: corelație 0,85 a randamentelor orare, față de 0,02–0,06 la ±1 h). Lipsă → NaN."""
    if mids is None or len(mids) == 0:
        return np.full(len(ts), np.nan)
    m = mids.stack(future_stack=True) if hasattr(mids, "stack") else mids
    m = m[np.isfinite(m) & (m > 0)]
    ts = np.asarray(ts, dtype="int64")
    a = m.reindex(pd.MultiIndex.from_arrays([ts, np.asarray(sym)])).to_numpy(float)
    b = m.reindex(pd.MultiIndex.from_arrays([ts + int(horizon) * int(bar), np.asarray(sym)])).to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.log(b / a)


# [AI] rularea 16 — verificarea LIVE pe mijlocul cotației. Studiul orar și ponderile vocilor se judecă pe închidere
# (ultima tranzacție), care conține saltul bid/ask. Pe ultimele 30 de zile (8.11 → 8.12, 719 bare, 123.058 de rânduri),
# experții reantrenați pe copie: ml IC 0,085 pe închidere, 0,000 pe mijloc; nici antrenați pe eticheta din mijloc nu
# trec de zgomot (0,004–0,007, abatere 0,006). Live, cele trei voci „bune” din studiul orar (ml, relații, trend) sunt
# zero pe mijloc. De aceea, o dată pe bară, IC-ul live se calculează și pe mijloc, pentru fiecare voce, plus un candidat:
# latura ultimei tranzacții în spread (la ask = cumpărători), singura mărime cu IC pe mijloc stabil în ambele jumătăți
# (0,017–0,029, 4–6 abateri), dar sub cost singură (top 3 + ultimele 3: brut -12…+9 pb, net -11…-35 pb).
CANDIDAT_FLUX = "latura_tranzactiei"


def ic_live_pe_mijloc(store, now_ms: int, zile: int = 7, bar: int = 3_600_000) -> dict:
    """IC pe bară al fiecărei voci, live (predicții verificate din ultimele `zile`), pe închidere și pe mijlocul cotației
    Kraken (`spread_istoric`), pe aceleași rânduri. Doar trecutul: mijlocul de la ts și de la ts + orizont, ambele ≤ now.
    Nu decide nimic. Fără cotații: {}."""
    p = istoric_local(store, "voci_pret", (int(now_ms) - int(zile) * 86_400_000,))
    if p is None or p.empty:
        return {}
    p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
    h = int(pd.to_numeric(p["horizon"], errors="coerce").median())
    try:
        mq = istoric_local(store, "bid_ask", (int(p["ts"].min()), int(now_ms)))
    except Exception:  # fără tabelul de cotații (prima pornire, test): nimic de verificat
        return {}
    if mq is None or mq.empty:
        return {}
    mq = mq.assign(mid=(mq["bid"].astype(float) + mq["ask"].astype(float)) / 2,
                   sp=(mq["ask"].astype(float) - mq["bid"].astype(float)))
    mids = mq.pivot_table(index="ts", columns="symbol", values="mid", aggfunc="last")
    p = p[p["horizon"] == h]
    fm = _fwd_mijloc(p["ts"].to_numpy(), p["symbol"].to_numpy(), mids, h, bar)
    ok = np.isfinite(fm)
    if not ok.any():
        return {}
    p = p.assign(fm=fm)[ok]
    voci = {}
    for v, g in p.groupby("voice"):
        ic_c = _ic_bara(g["ts"].to_numpy(), g["signal"].to_numpy(float), g["realized"].to_numpy(float))
        ic_m = _ic_bara(g["ts"].to_numpy(), g["signal"].to_numpy(float), g["fm"].to_numpy(float))
        voci[v] = {"ic_inchidere": _rn(ic_c, 4), "ic_mijloc": _rn(ic_m, 4), "bare": int(g["ts"].nunique())}
    # candidatul: poziția ultimei tranzacții în spread la închiderea barei (+0,5 = la ask), din prețul salvat cu predicția
    u = p.drop_duplicates(["ts", "symbol"])
    q = mq.set_index(["ts", "symbol"])
    idx = pd.MultiIndex.from_arrays([u["ts"].to_numpy(dtype="int64"), u["symbol"].to_numpy()])
    mid0, sp0 = q["mid"].reindex(idx).to_numpy(float), q["sp"].reindex(idx).to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = (pd.to_numeric(u["price"], errors="coerce").to_numpy(float) - mid0) / sp0
    k = np.isfinite(x) & (np.abs(x) <= 3)
    if k.sum():
        uu = u[k]
        voci[CANDIDAT_FLUX] = {"ic_inchidere": _rn(_ic_bara(uu["ts"].to_numpy(), x[k], uu["realized"].to_numpy(float)), 4),
                               "ic_mijloc": _rn(_ic_bara(uu["ts"].to_numpy(), x[k], uu["fm"].to_numpy(float)), 4),
                               "bare": int(uu["ts"].nunique()), "candidat": True}
    return {"zile": int(zile), "orizont": h, "bare": int(p["ts"].nunique()), "perechi": int(len(p)),
            "ultima_bara": int(p["ts"].max()), "voci": voci}


# [AI] rularea 18 — U2 (P-URGENT, Cosmin 8.12): „să găsim ce a dus la creșteri și la scăderi […] iar dacă ne-am înșelat,
# să ne îmbunătățim”. Două lucruri, o dată pe bară, fără să schimbe vreo decizie:
#  1. `directie_voci`: pe ultimele 24 h și 72 h, pentru fiecare voce, cât de des a avut direcția corectă, deriva (cât de
#     des spune „sus” față de cât de des a urcat piața) și netul în pb al tranzacției virtuale (latura = semnul vocii,
#     6 h, după comision, alunecare și spread), din predicții, din pozițiile de studiu și din tranzacțiile contului.
#     Prețul: mijlocul Kraken (`spread_istoric`) unde există, altfel prețul mark înregistrat la fiecare bară
#     (`inregistrari`; randamentele pe 6 h mark–mijloc au corelația 0,991 pe 5.874 de perechi, 6–8.12, față de 0,946 la
#     închidere, care conține saltul bid/ask). Închiderea doar dacă nu există nici una, nici alta (marcată).
#  2. `explica_tranzactii`: pentru fiecare tranzacție închisă, un rând în `jurnal_ai_tranzactii`: cât s-a mișcat piața,
#     cât din asta e BTC (β pe 336 h dinaintea intrării × mișcarea BTC), cât e propriu pieței, ce știri au fost în jur și
#     care voci au nimerit sau au greșit direcția. (Nu în `jurnal_ai`: acela e setul de învățare al celui de-al doilea
#     creier, citit cu SELECT *, iar o coloană de text ar intra în trăsături.)
# Ponderile vocilor după direcția din ultimele 48–72 h au fost încercate pe 31 de bare live (walk-forward, fără viitor):
# 20 de variante, niciuna nu crește direcția corectă fără să taie pozițiile de studiu (CERCETARE.md, rularea 18). Pe
# 6 luni (iun.–dec., 4.263 de bare), direcția pieței din ultimele 24–72 h nu prezice următoarele 6 h (nimerit 48–50%).
FERESTRE_DIRECTIE = (24, 72)       # ore
PRAG_DIRECTIE = 0.05               # ca pozițiile de studiu: sub atât, vocea nu spune nicio direcție
COST_VIRTUAL_PB = 16.0             # 2 × (comision 5 + alunecare 3) pb, plus spreadul pieței la intrare
SPREAD_VIRTUAL = 0.0005            # ca în motor, când piața nu are cotații înregistrate
FEREASTRA_BETA_ORE = 336           # ca în contabilitate (D1)
MIN_OBS_BETA_U2 = 48
TABEL_EXPLICATII = ("CREATE TABLE IF NOT EXISTS jurnal_ai_tranzactii (trade_id INTEGER PRIMARY KEY, ts INTEGER, "
                    "symbol TEXT, side TEXT, invatare INTEGER, ore REAL, miscare_pb REAL, sursa TEXT, btc_pb REAL, "
                    "beta REAL, factor_pb REAL, propriu_pb REAL, stiri_piata INTEGER, stiri_macro INTEGER, stire TEXT, "
                    "voci_corecte TEXT, voci_gresite TEXT, latura_corecta INTEGER, pnl REAL, text TEXT)")


def _tabel_exista(store, nume: str) -> bool:
    try:
        return bool(store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (nume,)))
    except Exception:
        return False


def _preturi_fara_salt(store, t0: int, t1: int):
    """(mijloc, mark, spread) ca tabele late ts × piață, pentru ts în [t0, t1]. Lipsă → DataFrame gol."""
    gol = pd.DataFrame()
    mid = gol
    if _tabel_exista(store, "spread_istoric"):
        mq = istoric_local(store, "pret_interval", (int(t0), int(t1)))
        if mq is not None and len(mq):
            mq = mq.assign(mid=(mq["bid"].astype(float) + mq["ask"].astype(float)) / 2)
            mid = mq.pivot_table(index="ts", columns="symbol", values="mid", aggfunc="last")
    ir = istoric_local(store, "mark_interval", (int(t0), int(t1)))
    if ir is None or not len(ir):
        return mid, gol, gol
    mark = ir.pivot_table(index="ts", columns="symbol", values="mark", aggfunc="last")
    sp = ir.pivot_table(index="ts", columns="symbol", values="spread", aggfunc="last")
    return mid, mark, sp


def _fwd_fara_salt(ts, sym, realized, mid, mark, horizon: int, bar: int):
    """Randamentul pe orizont: pe mijloc dacă există la ambele capete, altfel pe mark, altfel închiderea (realized)."""
    fm = _fwd_mijloc(ts, sym, mid, horizon, bar) if len(mid) else np.full(len(ts), np.nan)
    fk = _fwd_mijloc(ts, sym, mark, horizon, bar) if len(mark) else np.full(len(ts), np.nan)
    y = np.where(np.isfinite(fm), fm, np.where(np.isfinite(fk), fk, np.asarray(realized, float)))
    sursa = np.where(np.isfinite(fm), "mijloc", np.where(np.isfinite(fk), "mark", "inchidere"))
    return y, sursa


def _rezumat_voce(g: pd.DataFrame) -> dict:
    s, y = g["signal"].to_numpy(float), g["y"].to_numpy(float)
    corect = np.sign(s) == np.sign(y)
    net = np.sign(s) * np.expm1(y) * 1e4 - COST_VIRTUAL_PB - g["sp"].to_numpy(float) * 1e4
    pe_bara = pd.Series(corect.astype(float)).groupby(g["ts"].to_numpy()).mean()
    spune_sus, piata_sus = 100.0 * float((s > 0).mean()), 100.0 * float((y > 0).mean())
    return {"n": int(len(g)), "bare": int(g["ts"].nunique()), "corect_pct": _rn(100.0 * corect.mean(), 1),
            "corect_pe_bare_pct": _rn(100.0 * pe_bara.mean(), 1),
            "spune_sus_pct": _rn(spune_sus, 1), "piata_sus_pct": _rn(piata_sus, 1), "deriva_pp": _rn(spune_sus - piata_sus, 1),
            "net_pb": _rn(float(np.mean(net)), 1), "brut_pb": _rn(float(np.mean(np.sign(s) * np.expm1(y) * 1e4)), 1)}


def directie_voci(store, now_ms: int, bar: int = 3_600_000, ferestre=FERESTRE_DIRECTIE) -> dict:
    """Direcția corectă, deriva și netul virtual pe fiecare voce, pe predicțiile al căror rezultat s-a aflat în ultimele
    `ferestre` ore (ts + orizont ≤ acum), plus pozițiile de studiu și tranzacțiile închise în aceleași ferestre.
    Doar trecutul. Nu decide nimic."""
    now_ms = int(now_ms)
    W = int(max(ferestre))
    p = istoric_local(store, "voci_semnal", (now_ms - (W + 24) * int(bar), now_ms))
    out = {"ferestre_ore": [int(f) for f in ferestre], "prag": PRAG_DIRECTIE, "cost_pb": COST_VIRTUAL_PB, "voci": {},
           "piata": {}, "studiu": {}, "tranzactii": {}}
    if p is not None and len(p):
        p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
        h = int(pd.to_numeric(p["horizon"], errors="coerce").median())
        p = p[(p["horizon"] == h) & (p["ts"] + h * int(bar) <= now_ms) & (p["ts"] + h * int(bar) > now_ms - W * int(bar))]
    if p is not None and len(p):
        mid, mark, sp = _preturi_fara_salt(store, int(p["ts"].min()), now_ms)
        u = p[["ts", "symbol", "realized"]].drop_duplicates(["ts", "symbol"])
        ts_u, sym_u = u["ts"].to_numpy(dtype="int64"), u["symbol"].to_numpy()
        y, sursa = _fwd_fara_salt(ts_u, sym_u, u["realized"].to_numpy(float), mid, mark, h, bar)
        spv = np.full(len(u), np.nan)
        if len(sp):
            spv = sp.stack(future_stack=True).reindex(pd.MultiIndex.from_arrays([ts_u, sym_u])).to_numpy(float)
        spv = np.where(np.isfinite(spv) & (spv >= 0) & (spv < 0.2), spv, SPREAD_VIRTUAL)
        u = u.assign(y=y, sursa=sursa, sp=spv)
        p = p.drop(columns=["realized"]).merge(u[["ts", "symbol", "y", "sursa", "sp"]], on=["ts", "symbol"], how="left")
        p = p[np.isfinite(p["y"]) & (p["y"] != 0)]
        out["orizont"] = h
        out["surse"] = {k: int(v) for k, v in u["sursa"].value_counts().items()}
        for f in ferestre:
            x = p[p["ts"] + h * int(bar) > now_ms - int(f) * int(bar)]
            piata = x.drop_duplicates(["ts", "symbol"])
            out["piata"][f"{int(f)}h"] = {"perechi": int(len(piata)), "bare": int(piata["ts"].nunique()),
                                          "sus_pct": _rn(100.0 * float((piata["y"] > 0).mean()), 1) if len(piata) else None}
            x = x[x["signal"].abs() > PRAG_DIRECTIE]
            for v, g in x.groupby("voice"):
                out["voci"].setdefault(v, {})[f"{int(f)}h"] = _rezumat_voce(g)
        out["ultima_bara"] = int(p["ts"].max()) if len(p) else None
    out["studiu"] = _directie_studiu(store, now_ms, ferestre, bar)
    out["tranzactii"] = _directie_tranzactii(store, now_ms, ferestre, bar)
    return out


def _pret_la(tab: pd.DataFrame, ts, sym) -> np.ndarray:
    """Valoarea tabelului lat ts × piață la perechile (ts, piață) cerute; lipsă → NaN."""
    if tab is None or not len(tab) or not len(ts):
        return np.full(len(ts), np.nan)
    v = tab.stack(future_stack=True).reindex(pd.MultiIndex.from_arrays([np.asarray(ts, dtype="int64"), np.asarray(sym)]))
    return pd.to_numeric(pd.Series(v.to_numpy()), errors="coerce").to_numpy(float)


def _directie_studiu(store, now_ms: int, ferestre, bar: int) -> dict:
    """Pozițiile de studiu închise: latura corectă (piața s-a mișcat în direcția poziției, înainte de costuri) și cât de
    des a nimerit fiecare voce direcția pieței în acele poziții.
    [AI] rularea 41 (U2 „pe mijloc”): mișcarea pieței se ia din mijlocul cotației (`spread_istoric`) la t0 și t1, apoi
    din mark (`inregistrari`), și abia la urmă din `ret` + costuri. `ret` iese la stop, pe extrema barei, cu spreadul
    întreg scăzut, deci pe 10.12 spunea „shortul corect” în 38,6% din poziții, iar mijlocul în 48,1%.
    Vechea măsură rămâne în `latura_corecta_ret_pct`, pentru comparație. Doar raport: nu decide nimic."""
    if not _tabel_exista(store, "studiu_pozitii"):
        return {}
    W = int(max(ferestre))
    d = store.df("SELECT * FROM studiu_pozitii WHERE t1 > ? AND t1 <= ?", (int(now_ms) - W * int(bar), int(now_ms)))
    if d is None or d.empty:
        return {}
    fee, slip = 0.0005, 0.0003   # ca în laborator: ret = latura × mișcare − 2 × (comision + alunecare + ½ spread)
    side = pd.to_numeric(d["side"], errors="coerce").fillna(0).to_numpy(float)
    brut = pd.to_numeric(d["ret"], errors="coerce").fillna(0).to_numpy(float) + 2 * (fee + slip) + \
        pd.to_numeric(d["spread"], errors="coerce").fillna(SPREAD_VIRTUAL).to_numpy(float)
    piata_ret = side * brut                  # mișcarea pieței reconstruită din ret (aproximativ; la stop, extrema barei)
    t0 = pd.to_numeric(d["t0"], errors="coerce").fillna(0).astype("int64").to_numpy()
    t1 = pd.to_numeric(d["t1"], errors="coerce").fillna(0).astype("int64").to_numpy()
    sym = d["symbol"].astype(str).to_numpy()
    piata, sursa = piata_ret.copy(), np.full(len(d), "ret", dtype=object)
    try:
        mid, mark, _sp = _preturi_fara_salt(store, int(t0.min()), int(t1.max()))
        for tab, nume in ((mark, "mark"), (mid, "mijloc")):   # mijlocul are prioritate: se aplică ultimul
            a, b = _pret_la(tab, t0, sym), _pret_la(tab, t1, sym)
            m = np.isfinite(a) & np.isfinite(b) & (a > 0) & (b > 0)
            if m.any():
                piata[m] = b[m] / a[m] - 1.0
                sursa[m] = nume
    except Exception:
        pass
    d = d.assign(piata=piata, sursa=sursa, corect=(np.sign(side) == np.sign(piata)) & (piata != 0),
                 corect_ret=(np.sign(side) == np.sign(piata_ret)) & (piata_ret != 0))
    out = {}
    for f in ferestre:
        toate = d[d["t1"] > int(now_ms) - int(f) * int(bar)]
        x = toate[toate["piata"] != 0]   # direcția are sens doar unde piața s-a mișcat; netul se ia pe toate pozițiile
        if toate.empty:
            continue
        r = {"pozitii": int(len(toate)), "fara_miscare": int(len(toate) - len(x)),
             "latura_corecta_pct": _rn(100.0 * x["corect"].mean(), 1) if len(x) else None,
             "latura_corecta_ret_pct": _rn(100.0 * toate["corect_ret"].mean(), 1),
             "piata_sus_pct": _rn(100.0 * float((x["piata"] > 0).mean()), 1) if len(x) else None,
             "net_mediu_pb": _rn(1e4 * pd.to_numeric(toate["ret"], errors="coerce").mean(), 1),
             "surse": {str(k): int(v) for k, v in toate["sursa"].value_counts().items()}}
        for lat, nume in ((1, "long"), (-1, "short")):
            z, za = x[x["side"] == lat], toate[toate["side"] == lat]
            r[nume] = {"pozitii": int(len(za)), "corect_pct": _rn(100.0 * z["corect"].mean(), 1) if len(z) else None,
                       "net_mediu_pb": _rn(1e4 * pd.to_numeric(za["ret"], errors="coerce").mean(), 1) if len(za) else None}
        voci = {}
        for v in VOCI:
            if v not in x.columns:
                continue
            s = pd.to_numeric(x[v], errors="coerce").fillna(0.0)
            m = s.abs() > PRAG_DIRECTIE
            if m.sum():
                voci[v] = {"n": int(m.sum()), "corect_pct": _rn(100.0 * float((np.sign(s[m]) == np.sign(x["piata"][m])).mean()), 1)}
        r["voci"] = voci
        out[f"{int(f)}h"] = r
    return out


def _directie_tranzactii(store, now_ms: int, ferestre, bar: int) -> dict:
    """Tranzacțiile închise ale contului (din explicațiile salvate): latura corectă și voce cu voce."""
    if not _tabel_exista(store, "jurnal_ai_tranzactii"):
        return {}
    W = int(max(ferestre))
    d = store.df("SELECT * FROM jurnal_ai_tranzactii WHERE ts > ? AND ts <= ?", (int(now_ms) - W * int(bar), int(now_ms)))
    out = {}
    for f in ferestre:
        x = d[d["ts"] > int(now_ms) - int(f) * int(bar)] if d is not None and len(d) else pd.DataFrame()
        if x.empty:
            out[f"{int(f)}h"] = {"tranzactii": 0}
            continue
        voci = {}
        for col, ok in (("voci_corecte", True), ("voci_gresite", False)):
            for s in x[col].fillna(""):
                for v in [t for t in str(s).split(",") if t]:
                    voci.setdefault(v, {"corect": 0, "gresit": 0})["corect" if ok else "gresit"] += 1
        out[f"{int(f)}h"] = {"tranzactii": int(len(x)), "invatare": int(x["invatare"].fillna(0).sum()),
                             "latura_corecta_pct": _rn(100.0 * x["latura_corecta"].fillna(0).mean(), 1),
                             "pnl_usd": _rn(float(pd.to_numeric(x["pnl"], errors="coerce").fillna(0).sum()), 2),
                             "voci": voci}
    return out


def _pret_inainte(store, sym: str, t_ms: int, bar: int):
    """Prețul fără salt al ultimei bare închise înainte de t (ts ≤ t − bară): mijloc, apoi mark, apoi închidere."""
    lim = (int(t_ms) // int(bar)) * int(bar) - int(bar)
    if _tabel_exista(store, "spread_istoric"):
        r = store.query("SELECT ts, bid, ask FROM spread_istoric WHERE symbol=? AND ts <= ? AND ts > ? ORDER BY ts DESC "
                        "LIMIT 1", (sym, lim, lim - 3 * int(bar)))
        if r and r[0][1] and r[0][2] and float(r[0][1]) > 0:
            return (float(r[0][1]) + float(r[0][2])) / 2, "mijloc", int(r[0][0])
    r = store.query("SELECT ts, mark FROM inregistrari WHERE symbol=? AND ts <= ? AND ts > ? AND mark > 0 ORDER BY ts DESC "
                    "LIMIT 1", (sym, lim, lim - 3 * int(bar)))
    if r and r[0][1]:
        return float(r[0][1]), "mark", int(r[0][0])
    r = store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts <= ? AND ts > ? ORDER BY ts DESC LIMIT 1",
                    (sym, lim, lim - 3 * int(bar)))
    if r and r[0][1]:
        return float(r[0][1]), "inchidere", int(r[0][0])
    return None, None, None


def _beta_btc(store, sym: str, btc: str, t_ms: int, bar: int) -> float:
    """β față de BTC din randamentele orare ale celor 336 de ore încheiate înainte de t (fără viitor)."""
    if not btc or sym == btc:
        return 1.0 if sym == btc else float("nan")
    t1 = (int(t_ms) // int(bar)) * int(bar) - int(bar)
    t0 = t1 - FEREASTRA_BETA_ORE * int(bar)
    c = store.df("SELECT symbol, ts, c FROM candles WHERE symbol IN (?, ?) AND ts BETWEEN ? AND ?", (sym, btc, t0, t1))
    if c is None or c.empty:
        return float("nan")
    w = c.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last").sort_index()
    if sym not in w or btc not in w:
        return float("nan")
    w = w.reindex(range(int(w.index.min()), int(w.index.max()) + 1, int(bar)))
    r = np.log(w.where(w > 0)).diff().dropna()
    if len(r) < MIN_OBS_BETA_U2:
        return float("nan")
    v = float(r[btc].var())
    return float(r[sym].cov(r[btc]) / v) if v > 0 else float("nan")


def explica_tranzactii(store, now_ms: int = None, bar: int = 3_600_000, limita: int = 50) -> int:
    """Pentru fiecare tranzacție închisă fără explicație: de ce a urcat sau a scăzut piața (BTC × β, propriu, știri) și
    care voci au nimerit direcția. Un rând pe tranzacție, scris o singură dată. Întoarce câte rânduri noi."""
    store.execute(TABEL_EXPLICATII)
    rows = store.query("SELECT t.id, t.symbol, t.side, t.entry_ts, t.exit_ts, t.pnl, t.why FROM trades t "
                       "LEFT JOIN jurnal_ai_tranzactii j ON j.trade_id = t.id WHERE t.exit_ts IS NOT NULL "
                       "AND j.trade_id IS NULL ORDER BY t.id LIMIT ?", (int(limita),))
    if not rows:
        return 0
    btc = store.query("SELECT symbol FROM candles WHERE symbol LIKE 'BTC/%' OR symbol LIKE 'XBT/%' LIMIT 1")
    btc = btc[0][0] if btc else None
    noi = []
    for tid, sym, side, t0, t1, pnl, why in rows:
        t0, t1 = int(t0), int(t1)
        if now_ms is not None and t1 > int(now_ms):
            continue
        s_side = 1 if str(side).lower() in ("long", "buy", "1") else -1
        p0, sursa0, b0 = _pret_inainte(store, sym, t0, bar)
        p1, sursa1, b1 = _pret_inainte(store, sym, t1, bar)
        if not p0 or not p1 or b1 is None or b0 is None or b1 <= b0:
            # poziție mai scurtă de o bară (sau fără prețuri): se explică după prețul de execuție
            pr = store.query("SELECT entry, exit FROM trades WHERE id=?", (int(tid),))[0]
            p0, p1, sursa0 = float(pr[0]), float(pr[1]), "executie"
        m = math.log(p1 / p0) if p0 and p1 and p0 > 0 and p1 > 0 else 0.0
        btc_pb, beta = float("nan"), float("nan")
        if btc:
            q0, _, _ = _pret_inainte(store, btc, t0, bar)
            q1, _, _ = _pret_inainte(store, btc, t1, bar)
            if q0 and q1 and sursa0 != "executie":
                btc_pb = 1e4 * math.log(q1 / q0)
            beta = _beta_btc(store, sym, btc, t0, bar)
        factor = beta * btc_pb if np.isfinite(beta) and np.isfinite(btc_pb) else float("nan")
        propriu = 1e4 * m - factor if np.isfinite(factor) else float("nan")
        # știrile din jurul poziției: cu 6 h înainte de intrare până la ieșire
        st_p, st_m, titlu = 0, 0, ""
        try:
            nw = store.query("SELECT symbols, importance, title FROM news WHERE avail_ts BETWEEN ? AND ?",
                             (t0 - 6 * int(bar), t1))
            sym_ids = {sym, sym.split("/")[0]}
            best = (-1.0, "")
            for syms, imp, title in nw:
                lista = {x.strip() for x in str(syms or "").split(",")}
                if lista & sym_ids:
                    st_p += 1
                    best = max(best, (float(imp or 0) + 1.0, str(title or "")))
                elif "MACRO" in lista:
                    st_m += 1
                    best = max(best, (float(imp or 0), str(title or "")))
            titlu = best[1][:90]
        except Exception:
            pass
        # vocile barei pe care s-a decis (ultima bară închisă înainte de intrare)
        dec = store.query("SELECT MAX(ts) FROM predictions WHERE symbol=? AND ts <= ?", (sym, t0 - int(bar)))
        corecte, gresite = [], []
        if dec and dec[0][0] is not None:
            pv = store.df("SELECT voice, signal FROM predictions WHERE symbol=? AND ts=? ORDER BY id", (sym, int(dec[0][0])))
            pv = pv.drop_duplicates("voice", keep="first")
            for v, s in zip(pv["voice"], pd.to_numeric(pv["signal"], errors="coerce")):
                if v not in VOCI or not np.isfinite(s) or abs(s) <= PRAG_DIRECTIE or m == 0:
                    continue
                (corecte if np.sign(s) == np.sign(m) else gresite).append(v)
        latura_ok = int(m != 0 and np.sign(m) == s_side)
        invatare = int(str(why or "").startswith("[învățare]"))
        ore = (t1 - t0) / 3_600_000
        txt = (f"{sym.split('/')[0]} {'LONG' if s_side > 0 else 'SHORT'}{' (învățare)' if invatare else ''}: piața "
               f"{'a urcat' if m > 0 else ('a scăzut' if m < 0 else 'a stat')} {1e4 * m:+.0f} pb în {ore:.1f} h ({sursa0})")
        if np.isfinite(factor):
            txt += f"; BTC {btc_pb:+.0f} pb × β {beta:.2f} = {factor:+.0f} pb, propriu {propriu:+.0f} pb"
        txt += f"; știri: {st_p} pe piață, {st_m} macro" + (f" („{titlu}”)" if titlu else "")
        txt += f"; au nimerit: {', '.join(corecte) or '—'}; au greșit: {', '.join(gresite) or '—'}"
        txt += f"; latura {'corectă' if latura_ok else 'greșită'}, P&L {float(pnl or 0):+.2f} USD"
        noi.append((int(tid), t1, sym, "long" if s_side > 0 else "short", invatare, round(ore, 2), _rn(1e4 * m, 1),
                    sursa0, _rn(btc_pb, 1), _rn(beta, 3), _rn(factor, 1), _rn(propriu, 1), st_p, st_m, titlu,
                    ",".join(corecte), ",".join(gresite), latura_ok, float(pnl or 0.0), txt))
    if noi:
        store.executemany("INSERT OR IGNORE INTO jurnal_ai_tranzactii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", noi)
    return len(noi)


def ultimele_explicatii(store, n: int = 5) -> list:
    if not _tabel_exista(store, "jurnal_ai_tranzactii"):
        return []
    return [t for (t,) in store.query("SELECT text FROM jurnal_ai_tranzactii ORDER BY ts DESC LIMIT ?", (int(n),))]


def _pe_mijloc(d: pd.DataFrame, e: pd.DataFrame, voci: list, S: np.ndarray, fwd_mid: np.ndarray, bar: int) -> dict:
    """Aceleași semnale, aceleași rânduri: IC și câștig brut pe închidere față de mijlocul cotației; net = brut pe
    mijloc − cost (comisioanele, alunecarea și spreadul plătit sunt deja în cost: pe mijloc nu se scade nimic de două ori)."""
    ok = np.isfinite(fwd_mid) & (d["fwd"].to_numpy(float) != 0)
    if ok.sum() < 100:
        return {}
    ts, fwd = d["ts"].to_numpy()[ok], d["fwd"].to_numpy(float)[ok]
    fm = fwd_mid[ok]
    s = d["s"].to_numpy(float)[ok]
    ic_c, ic_m = _ic_bara(ts, s, fwd), _ic_bara(ts, s, fm)
    voci_rap = {v: {"ic_bara_inchidere": _rn(_ic_bara(ts, S[i][ok], fwd), 4),
                    "ic_bara_mijloc": _rn(_ic_bara(ts, S[i][ok], fm), 4)} for i, v in enumerate(voci)}
    em = e[np.isfinite(e["fwd_mid"].to_numpy(float))].copy()
    reguli = []
    if len(em):
        side = np.sign(em["s"].to_numpy(float))
        em["brut_mid"] = side * (np.exp(em["fwd_mid"].to_numpy(float)) - 1.0) * 1e4
        em["net_mid"] = em["net"] - em["brut"] + em["brut_mid"]
        a = em["s"].abs()
        for t in PRAGURI_OOF:
            x = em[(a >= t) & (em["k"] >= 2)]
            reguli.append({"regula": f"|semnal| ≥ {t:.2f}, consens ≥ 2", "episoade": int(len(x)),
                           "brut_inchidere_pb": _rn(x["brut"].mean(), 1) if len(x) else None,
                           "brut_mijloc_pb": _rn(x["brut_mid"].mean(), 1) if len(x) else None,
                           "net_mijloc_pb": _rn(x["net_mid"].mean(), 1) if len(x) else None})
        # selecția relativă: primele K și ultimele K piețe ale barei după semnal (LONG / SHORT), ce rămâne din ordine
        r_sus = em.groupby("ts")["s"].rank(method="first", ascending=False)
        r_jos = em.groupby("ts")["s"].rank(method="first", ascending=True)
        sel = (r_sus <= TOP_K_MIJLOC) | (r_jos <= TOP_K_MIJLOC)
        x = em[sel]
        sd = np.where(r_sus[sel] <= TOP_K_MIJLOC, 1.0, -1.0)
        bc = sd * (np.exp(x["fwd"].to_numpy(float)) - 1.0) * 1e4
        bm = sd * (np.exp(x["fwd_mid"].to_numpy(float)) - 1.0) * 1e4
        reguli.append({"regula": f"top {TOP_K_MIJLOC} + ultimele {TOP_K_MIJLOC} pe bară", "episoade": int(len(x)),
                       "brut_inchidere_pb": _rn(bc.mean(), 1) if len(x) else None,
                       "brut_mijloc_pb": _rn(bm.mean(), 1) if len(x) else None,
                       "net_mijloc_pb": _rn((bm - x["cost"].to_numpy(float)).mean(), 1) if len(x) else None})
    zile = (float(ts.max()) - float(ts.min())) / 86_400_000 + int(bar) / 86_400_000
    return {"randuri": int(ok.sum()), "zile": round(zile, 1),
            "ic_bara_ansamblu_inchidere": _rn(ic_c, 4), "ic_bara_ansamblu_mijloc": _rn(ic_m, 4),
            "partea_din_salt_pct": _rn(100.0 * (1.0 - ic_m / ic_c), 0) if ic_c and ic_c > 0 and math.isfinite(ic_m) else None,
            "voci": voci_rap, "reguli": reguli,
            "nota": "aceleași semnale și rânduri; mijlocul cotației Kraken (bid+ask)/2 în loc de ultima tranzacție"}


def studiu_oof(data: pd.DataFrame, y, w, oos_all: dict, test_folds: list, horizon: int, bar: int,
               spreads: dict | None = None, mids: pd.DataFrame | None = None, intarziere: int = 0) -> dict:
    """Frontiera frecvență–avantaj și calitatea calibrării pe predicțiile nevăzute ale experților de preț.
    data: rândurile antrenării (ts, symbol, fwd; opțional fund); oos_all: expert -> predicții brute nevăzute (NaN în rest);
    test_folds: măștile pliurilor de test, în ordine cronologică. Nimic din pliul j nu intră în calibrarea pliului j."""
    from sklearn.isotonic import IsotonicRegression
    voci = [n for n in RANG_EXPERTI if n in oos_all]
    if len(test_folds) < 2 or not voci:
        return {}
    y = np.asarray(y, float)
    w = np.asarray(w, float)
    n = len(data)
    sig = {v: np.full(n, np.nan) for v in voci}
    for j in range(1, len(test_folds)):
        prev = np.zeros(n, bool)
        for i in range(j):
            prev |= np.asarray(test_folds[i], bool)
        cur = np.asarray(test_folds[j], bool)
        for v in voci:
            o = np.asarray(oos_all[v], float)
            a, b = prev & ~np.isnan(o), cur & ~np.isnan(o)
            if a.sum() < 1000 or b.sum() < 100:
                continue
            iso = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(o[a], y[a], sample_weight=w[a])
            sig[v][b] = to_signal(iso.predict(o[b]))
    S = np.vstack([sig[v] for v in voci])
    ok = ~np.isnan(S).any(axis=0)
    if ok.sum() < 100:
        return {}
    S = S[:, ok]
    comb = S.mean(axis=0)  # ponderi egale între vocile de preț (ponderile live sunt ~egale: 0,142–0,144 pe 8.12)
    cons = ((np.sign(S) == np.sign(comb)) & (np.abs(S) > 0.1)).sum(axis=0)
    d = data.loc[ok, ["ts", "symbol", "fwd"]].copy()
    d["s"], d["k"] = comb, cons
    ts = d["ts"].to_numpy()
    fwd = d["fwd"].to_numpy(float)
    voci_rap = {}
    for i, v in enumerate(voci):
        voci_rap[v] = {"ic_bara": _rn(_ic_bara(ts, S[i], fwd), 4),
                       "ic_bara_brut": _rn(_ic_bara(ts, np.asarray(oos_all[v], float)[ok], fwd), 4),
                       "pas_comun": _rn(_pas_comun(ts, S[i]), 3)}
    # episoade: o piață pe o bară de `horizon` ore fără suprapunere; fără verdict când prețul nu s-a mișcat deloc
    e = d[((d["ts"] // int(bar)) % int(horizon) == 0) & (d["fwd"] != 0)].copy()
    if e.empty:
        return {}
    sp = pd.Series(spreads or {}, dtype=float)
    s_pb = e["symbol"].map(sp).fillna(SPREAD_IMPLICIT).clip(lower=0).to_numpy(float) * 1e4
    rate = pd.to_numeric(data.loc[e.index, "fund"], errors="coerce").fillna(0.0).to_numpy(float) \
        if "fund" in data else np.zeros(len(e))
    side = np.sign(e["s"].to_numpy(float))
    e["brut"] = side * (np.exp(e["fwd"].to_numpy(float)) - 1.0) * 1e4
    e["cost"] = 2 * cost.FEE_PB + 2 * cost.SLIP_PB + s_pb
    e["net"] = e["brut"] - e["cost"] - side * rate * int(horizon) * 1e4
    zile = max((float(d["ts"].max()) - float(d["ts"].min())) / 86_400_000 + int(bar) / 86_400_000, 1e-9)
    e["fer"] = ((e["ts"] - float(d["ts"].min())) // (FEREASTRA_OOF_ZILE * 86_400_000)).astype(int)
    n_fer = int(e["fer"].max()) + 1
    reguli = []
    a = e["s"].abs()
    for t in PRAGURI_OOF:
        for kmin in (0, 2):
            m = (a >= t) & (e["k"] >= kmin)
            x = e[m]
            pf = x.groupby("fer")["net"].mean()
            reguli.append({"regula": f"|semnal| ≥ {t:.2f}" + (f", consens ≥ {kmin}" if kmin else ""),
                           "episoade_pe_zi": round(len(x) / zile, 2),
                           "net_pb": _rn(x["net"].mean(), 1) if len(x) else None,
                           "brut_pb": _rn(x["brut"].mean(), 1) if len(x) else None,
                           "cost_pb": _rn(x["cost"].mean(), 1) if len(x) else None,
                           "nimerit": _rn((x["brut"] > 0).mean(), 3) if len(x) else None,
                           "long_pct": _rn((x["s"] > 0).mean(), 3) if len(x) else None,
                           "ferestre_pozitive": int((pf > 0).sum()), "ferestre": int(len(pf))})
    tinta = cost.FRECVENTA_TINTA
    bune = [r for r in reguli if r["episoade_pe_zi"] >= tinta and (r["net_pb"] or -1) > 0
            and r["ferestre_pozitive"] * 3 >= 2 * max(r["ferestre"], 1)]
    out = {"zile": round(zile, 1), "ferestre": n_fer, "episoade_verificate": int(len(e)),
           "ic_bara_ansamblu": _rn(_ic_bara(ts, comb, fwd), 4), "voci": voci_rap, "reguli": reguli,
           "frecventa_tinta": round(tinta, 2),
           "cea_mai_buna": max(bune, key=lambda r: r["net_pb"] * r["episoade_pe_zi"])["regula"] if bune else None,
           "nota": "calibrare onestă (pliul j calibrat pe pliurile anterioare), 5 voci de preț cu ponderi egale; măsură, nu filtru"}
    if mids is not None and len(mids):
        try:
            # aceeași fereastră ca eticheta (`fwd` pornește de la bara ts + `intarziere`; M1: antrenarea dă 1), ca să
            # difere doar sursa prețului
            d0 = int(intarziere) * int(bar)
            fm = _fwd_mijloc(d["ts"].to_numpy() + d0, d["symbol"].to_numpy(), mids, horizon, bar)
            e["fwd_mid"] = pd.Series(fm, index=d.index).reindex(e.index).to_numpy(float)
            pm = _pe_mijloc(d, e, voci, S, fm, bar)
            if pm:
                # și de la mijlocul barei deciziei (execuția simulării pornește de la mijlocul de atunci)
                f0 = _fwd_mijloc(d["ts"].to_numpy(), d["symbol"].to_numpy(), mids, horizon, bar)
                k0 = np.isfinite(f0)
                pm["ic_bara_ansamblu_mijloc_de_la_t"] = _rn(_ic_bara(d["ts"].to_numpy()[k0], d["s"].to_numpy(float)[k0],
                                                                     f0[k0]), 4) if k0.sum() >= 100 else None
                pm["fereastra"] = f"t+{int(intarziere)} → t+{int(intarziere) + int(horizon)} (ca eticheta)"
                out["pe_mijloc"] = pm
        except Exception as ex:  # o măsură: nu oprește antrenarea
            out["pe_mijloc"] = {"eroare": str(ex)}
    return out


FEE = 0.0010          # comision dus-întors + alunecare estimată
HALF_LIFE_BARS = 720  # memoria ponderilor: jumătate din importanță după ~30 de zile
ETA = 60.0            # cât de repede trec ponderile spre vocile cu predicții mai bune (scor Brier)
PH_DELTA, PH_LAMBDA = 0.005, 2.5  # detectorul Page-Hinkley pentru „piața s-a schimbat”


# ---------------- statistici de validare ----------------
def purjare_ms(horizon: int, bar: int = 3_600_000) -> int:
    """Cât se scoate din antrenare înaintea fiecărei perioade de test: eticheta unui rând de la ts se termină la
    ts + (orizont + întârzierea etichetei) bare (M1, rularea 25), deci nimic din test nu ajunge în antrenare."""
    return (int(horizon) + int(INTARZIERE_ETICHETA)) * int(bar)


def sharpe(x: np.ndarray) -> float:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 10 or x.std() == 0:
        return 0.0
    return float(x.mean() / x.std())


def deflated_sharpe(sr: float, returns: np.ndarray, n_trials: int, sr_var: float) -> float:
    """Probabilitatea ca Sharpe-ul observat să fie real și nu noroc, ținând cont câte variante am încercat
    (Bailey & López de Prado, 2014)."""
    r = np.asarray(returns, float)
    r = r[~np.isnan(r)]
    T = len(r)
    if T < 30:
        return 0.0
    n = max(int(n_trials), 2)
    g = 0.5772156649
    sr_var = max(sr_var, 1.0 / T)
    sr0 = math.sqrt(sr_var) * ((1 - g) * norm.ppf(1 - 1.0 / n) + g * norm.ppf(1 - 1.0 / (n * math.e)))
    skew = float(pd.Series(r).skew()); kurt = float(pd.Series(r).kurt()) + 3
    den = 1 - skew * sr + (kurt - 1) / 4 * sr ** 2
    if den <= 0:
        return 0.0
    return float(norm.cdf((sr - sr0) * math.sqrt(T - 1) / math.sqrt(den)))


def portfolio_returns(df: pd.DataFrame, signal: pd.Series, horizon: int, thr: float = 0.2, fee: float = FEE) -> np.ndarray:
    """Randamentul unui portofoliu care urmează semnalul, eșantionat la fiecare `horizon` bare (fără suprapuneri)."""
    d = df[["ts", "fwd"]].copy()
    d["pos"] = np.where(np.abs(signal.values) > thr, np.sign(signal.values), 0.0)
    d = d.dropna(subset=["fwd"])
    d["pnl"] = d["pos"] * d["fwd"] - d["pos"].abs() * fee
    times = np.sort(d["ts"].unique())[::horizon]
    d = d[d["ts"].isin(times)]
    active = d[d["pos"] != 0]
    if active.empty:
        return np.array([])
    return active.groupby("ts")["pnl"].mean().values


def to_signal(p: np.ndarray) -> np.ndarray:
    return np.clip((2 * np.asarray(p) - 1) * 2.5, -1, 1)


def signal_to_prob(s) -> np.ndarray:
    """Inversul lui to_signal: semnalul -1 înseamnă probabilitate 30% de creștere, nu certitudine.
    (Scorul Brier trebuie calculat pe probabilitatea reală pe care a dat-o vocea.)"""
    return 0.5 + np.clip(np.asarray(s, float), -1, 1) / 5.0


def _combina(voices: pd.DataFrame, w: dict):
    """Media ponderată a vocilor și consensul, exact ca în decizie. Folosită și la reluarea unei bare trecute, ca
    reluarea să facă aceleași operații în aceeași ordine (rezultat identic, nu doar apropiat)."""
    # o voce care tace pe o piață (știri fără știre, Kronos/15 ani fără semnal) nu intră în medie: altfel
    # „nu știu” ar fi numărat ca vot neutru și ar dilua celelalte voci doar pe unele piețe
    wv = {}
    for v in VOCI:
        col = pd.Series(float(w.get(v, 0.0)), index=voices.index)
        if v in TAC_LA_ZERO:
            col = col.where(voices[v] != 0, 0.0)
        wv[v] = col
    tot = sum(wv.values()).replace(0.0, 1.0)
    comb = sum(voices[v] * wv[v] for v in VOCI) / tot
    agree = sum((np.sign(voices[v]) == np.sign(comb)) & (voices[v].abs() > 0.1) & (wv[v] > 0) for v in VOCI)
    return wv, tot, comb, agree


# [AI] R8 (Cosmin, 9.12 10:35): „Greșești o zi, două, trei, dar poate strategia nu s-a putut aplica în zilele acelea.”
# Precizia fiecărei voci se ține pe CONTEXT (regimul, BTC pe 24 h urcă/scade/lateral, volatilitatea pieței în bară, cu/fără
# știre, clasa, ora), cu contracție spre media vocii (n / (n + 30)), și se reverifică la fiecare bară. Ce se măsoară e
# precizia RELATIVĂ: abaterea vocii de la media ei pe bară față de abaterea pieței de la mediana barei, pe mijloc/mark.
# Direcția comună (toate vocile de preț spun „scade”) nu se poate corecta prin ponderi (rularea 18; 9.12: ansamblul spune
# „sus” în 0% din cazuri cu orice ponderi) — de aceea nivelul ansamblului rămâne exact cel de acum, iar contextul mută doar
# partea care ALEGE piețele (cine urcă mai mult / scade mai mult decât restul): valorile semnalului de acum (nivel, tărie,
# câte piețe trec orice prag — deci și pozițiile de studiu) rămân aceleași, doar se dau piețelor în ordinea din context.
# Walk-forward pe 44 de bare live (6–9.12, fiecare bară cu precizia doar din rezultatele cunoscute atunci): IC -0,042 →
# -0,033, direcția 51,4% = 51,4%, net virtual -64,0 → -63,5 pb; DAR cea mai bună piață lichidă pe fiecare latură (ce aleg
# tranzacțiile de învățare) iese mai slab: LONG -13 → -35 pb, SHORT -2 → -39 pb. Nedovedit → „combinația se alege pe date
# nevăzute” (R8): ordinea din context se salvează ca umbră („ansamblu_context”), se verifică după 6 h ca orice predicție,
# iar poarta o trece în decizie numai când bate decizia de acum pe ultimele 7 zile verificate (IC, t ajustat pentru
# suprapunerea de 6 h ≥ 2, cel puțin 48 de bare, net virtual cel puțin egal). Poarta se reverifică la fiecare bară.
CTX_DIMS = ("regim", "btc", "vol", "stiri", "clasa", "ora")
CTX_K = 30.0          # contracție: cu puține exemple, contextul spune ce spune vocea în general
CTX_ETA = 20.0        # cât mută precizia relativă ponderea abaterii: 0,45 → ×0,37; 0,55 → ×2,7
CTX_ZILE = 14         # fereastra de precizie
CTX_MIN_BARE = 12     # sub atâtea bare verificate, contextul nu schimbă nimic
CTX_BTC = "BTC/USD:USD"
CTX_BAR = 3_600_000
VOCE_CONTEXT = "ansamblu_context"   # umbra R8 în `predictions`
VOCE_SIMPLU = "ansamblu_simplu"     # decizia fără context, salvată doar cât timp poarta e deschisă (comparația continuă)
POARTA_BARE = 48
POARTA_T = 2.0
POARTA_ZILE = 7


def _ctx_btc(r24) -> str:
    try:
        r = float(r24)
    except Exception:
        return "lateral"
    if not np.isfinite(r):
        return "lateral"
    return "urca" if r > 0.01 else ("scade" if r < -0.01 else "lateral")


def _ctx_ora(ts_ms) -> str:
    h = (int(ts_ms) // 3_600_000) % 24
    return "asia" if h < 8 else ("europa" if h < 16 else "america")


def _ctx_vol(vol: pd.Series) -> pd.Series:
    """Terțila volatilității pe 24 h în bară (rang între piețele aceleiași bare)."""
    v = pd.to_numeric(vol, errors="coerce").fillna(0.0)
    if len(v) == 0:
        return pd.Series(dtype=object)
    q = (v.rank(method="first") - 0.5) / len(v)
    return pd.Series(np.where(q < 1 / 3, "mica", np.where(q < 2 / 3, "medie", "mare")), index=v.index)


def _ctx_df(ts_ms, regim, btc_r24, vol: pd.Series, stiri: pd.Series, clasa: pd.Series) -> pd.DataFrame:
    idx = vol.index
    rg = str(int(regim)) if regim is not None and regim == regim else "-1"
    return pd.DataFrame({"regim": rg, "btc": _ctx_btc(btc_r24), "vol": _ctx_vol(vol).values,
                         "stiri": np.where(pd.to_numeric(stiri, errors="coerce").fillna(0.0).values != 0, "cu", "fara"),
                         "clasa": pd.Series(clasa, index=idx).fillna("crypto").astype(str).values,
                         "ora": _ctx_ora(ts_ms)}, index=idx)


def precizie_context(store, t_ms: int, clase: dict = None, horizon: int = 6, bar: int = CTX_BAR,
                     zile: int = CTX_ZILE) -> dict:
    """Precizia relativă a fiecărei voci cu vot, pe context, din predicțiile al căror rezultat se știa la `t_ms`
    (ts + orizont ≤ t). Doar trecutul. Întoarce {"bare", "voci": {voce: {"g", "n", "dims": {dim: {categorie: p}}}}}."""
    t_ms, bar = int(t_ms), int(bar)
    voci_vot = [v for v in VOCI if v not in FARA_VOT_ORAR]
    p = istoric_local(store, "context", (int(horizon), t_ms - int(zile) * 86_400_000, bar, t_ms))
    if p is None or not len(p):
        return {"bare": 0, "voci": {}}
    p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
    p = p[p["voice"].isin(voci_vot)]
    if not len(p):
        return {"bare": 0, "voci": {}}
    P = p.pivot_table(index=["ts", "symbol"], columns="voice", values="signal", aggfunc="first").reset_index()
    u = p.drop_duplicates(["ts", "symbol"])[["ts", "symbol", "realized", "regime"]]
    mid, mark, _ = _preturi_fara_salt(store, int(u["ts"].min()), t_ms)
    y, _ = _fwd_fara_salt(u["ts"].to_numpy(dtype="int64"), u["symbol"].to_numpy(), u["realized"].to_numpy(float),
                          mid, mark, int(horizon), bar)
    u = u.assign(y=y)
    P = P.merge(u[["ts", "symbol", "y", "regime"]], on=["ts", "symbol"], how="left")
    for v in voci_vot:
        P[v] = pd.to_numeric(P[v], errors="coerce").fillna(0.0) if v in P else 0.0
    P = P[np.isfinite(P["y"]) & (P["y"] != 0)]
    if not len(P):
        return {"bare": 0, "voci": {}}
    # contextul fiecărei (bare, piețe), calculat ca la decizie: BTC pe 24 h și volatilitatea pe 24 h din lumânări
    c = istoric_local(store, "pret_context", (int(P["ts"].min()) - 30 * bar, int(P["ts"].max())))
    W = c.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last") if c is not None and len(c) else pd.DataFrame()
    if len(W):
        W = W.reindex(np.arange(int(W.index.min()), int(W.index.max()) + 1, bar))
        lc = np.log(W.astype(float))
        vol24 = lc.diff().rolling(24, min_periods=12).std()
        btc = lc[CTX_BTC].diff(24) if CTX_BTC in lc else pd.Series(np.nan, index=lc.index)
        vv = vol24.stack(future_stack=True)
        P["vol24"] = vv.reindex(pd.MultiIndex.from_arrays([P["ts"].to_numpy(dtype="int64"), P["symbol"].to_numpy()])).to_numpy()
        P["btc_r24"] = P["ts"].map(btc)
    else:
        P["vol24"], P["btc_r24"] = np.nan, np.nan
    clase = clase or {}
    parti = []
    for t, g in P.groupby("ts"):
        cx = _ctx_df(t, g["regime"].iloc[0], g["btc_r24"].iloc[0], g["vol24"], g["stiri"],
                     g["symbol"].map(clase))
        parti.append(cx)
    P = P.join(pd.concat(parti).add_prefix("cx_"))
    out = {"bare": int(P["ts"].nunique()), "voci": {}}
    for v in voci_vot:
        x = P if v not in TAC_LA_ZERO else P[P[v] != 0]
        if not len(x):
            continue
        dv = x[v] - x.groupby("ts")[v].transform("mean")
        dy = x["y"] - x.groupby("ts")["y"].transform("median")
        m = (dv.abs() > 1e-9) & (dy != 0)
        if not m.any():
            continue
        h = (np.sign(dv[m]) == np.sign(dy[m])).astype(float)
        n = int(m.sum())
        g0 = float((h.sum() + CTX_K * 0.5) / (n + CTX_K))
        sub = x[m].assign(h=h)
        dims = {}
        for d in CTX_DIMS:
            a = sub.groupby("cx_" + d)["h"].agg(["sum", "count"])
            dims[d] = {str(k): float((r["sum"] + CTX_K * g0) / (r["count"] + CTX_K)) for k, r in a.iterrows()}
        out["voci"][v] = {"g": g0, "n": n, "dims": dims}
    return out


def _combina_context(voices: pd.DataFrame, w: dict, tab: dict, ctx: pd.DataFrame, eta: float = CTX_ETA, syms=None):
    """Ca `_combina`, dar partea care alege piețele (abaterea fiecărei voci de la media ei pe bară) e ponderată și cu
    precizia relativă a vocii în contextul fiecărei piețe; rezultatul dă doar ORDINEA piețelor, valorile sunt cele din
    `_combina`. Folosită la decizie și la reluarea barei (aceleași operații)."""
    wv, tot, comb, agree = _combina(voices, w)
    if not tab or ctx is None or not len(voices):
        return wv, tot, comb, agree
    nivel = pd.Series(0.0, index=voices.index)
    num = pd.Series(0.0, index=voices.index)
    den = pd.Series(0.0, index=voices.index)
    for v in VOCI:
        s = pd.to_numeric(voices[v], errors="coerce").fillna(0.0)
        act = wv[v] > 0
        mv = float(s[act].mean()) if act.any() else 0.0
        nivel = nivel + wv[v] * mv
        t = tab.get(v)
        if t:
            g0 = float(t["g"])
            dev = pd.Series(0.0, index=voices.index)
            for d in CTX_DIMS:
                dev = dev + (ctx[d].map(t["dims"].get(d, {})).astype(float).fillna(g0) - g0)
            a = g0 + dev / len(CTX_DIMS)
        else:
            a = pd.Series(0.5, index=voices.index)
        w2 = wv[v] * np.exp(float(eta) * (a - 0.5))
        num = num + w2 * (s - mv)
        den = den + w2
    comb2 = nivel / tot + num / den.replace(0.0, 1.0)
    # ordinea din context, valorile de acum: aceleași valori ale semnalului, date piețelor în ordinea din context
    # (egalitățile se rup după simbol, ca reluarea să iasă identic indiferent de ordinea rândurilor)
    chei = np.asarray(syms if syms is not None else voices.index).astype(str)
    o = np.lexsort((chei, comb2.to_numpy(float)))
    val = np.empty(len(o))
    val[o] = np.sort(comb.to_numpy(float))
    comb3 = pd.Series(val, index=voices.index)
    agree3 = sum((np.sign(voices[v]) == np.sign(comb3)) & (voices[v].abs() > 0.1) & (wv[v] > 0) for v in VOCI)
    return wv, tot, comb3, agree3


def poarta_context(store, now_ms: int, bar: int = CTX_BAR, horizon: int = 6, zile: int = POARTA_ZILE) -> dict:
    """R8: ordinea din context (umbra) față de decizia fără context, pe aceleași bare verificate (ts + orizont ≤ acum),
    pe mijloc/mark. Deschisă = cel puțin 48 de bare, IC mai mare cu t ajustat ≥ 2 și net virtual cel puțin egal."""
    now_ms, bar = int(now_ms), int(bar)
    out = {"deschisa": False, "bare": 0, "regula": f"≥ {POARTA_BARE} bare verificate în {zile} zile, IC context > IC "
           f"decizie cu t ajustat (suprapunere {horizon} h) ≥ {POARTA_T:g}, net virtual context ≥ decizie"}
    p = store.df("SELECT ts, symbol, voice, signal, realized FROM predictions WHERE evaluated=1 AND realized IS NOT NULL "
                 "AND voice IN ('ansamblu', ?, ?) AND horizon=? AND ts >= ? AND ts + horizon * ? <= ? ORDER BY id",
                 (VOCE_CONTEXT, VOCE_SIMPLU, int(horizon), now_ms - int(zile) * 86_400_000, bar, now_ms))
    if p is None or not len(p) or VOCE_CONTEXT not in set(p["voice"]):
        return out
    p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
    P = p.pivot_table(index=["ts", "symbol"], columns="voice", values="signal", aggfunc="first")
    simplu = P[VOCE_SIMPLU] if VOCE_SIMPLU in P else pd.Series(np.nan, index=P.index)
    P = P.assign(simplu=simplu.fillna(P["ansamblu"]) if "ansamblu" in P else simplu, ctx=P[VOCE_CONTEXT])
    P = P.dropna(subset=["simplu", "ctx"]).reset_index()
    if not len(P):
        return out
    u = p.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])["realized"]
    P["realized"] = u.reindex(pd.MultiIndex.from_frame(P[["ts", "symbol"]])).to_numpy(float)
    mid, mark, sp = _preturi_fara_salt(store, int(P["ts"].min()), now_ms)
    y, _ = _fwd_fara_salt(P["ts"].to_numpy(dtype="int64"), P["symbol"].to_numpy(), P["realized"].to_numpy(float),
                          mid, mark, int(horizon), bar)
    spv = np.full(len(P), np.nan)
    if len(sp):
        spv = sp.stack(future_stack=True).reindex(pd.MultiIndex.from_frame(P[["ts", "symbol"]])).to_numpy(float)
    P = P.assign(y=y, sp=np.where(np.isfinite(spv) & (spv >= 0) & (spv < 0.2), spv, SPREAD_VIRTUAL))
    P = P[np.isfinite(P["y"]) & (P["y"] != 0)]
    ic_s, ic_c = [], []
    for _, g in P.groupby("ts"):
        if len(g) < MIN_RANG or g["y"].nunique() < 2:
            continue
        a, b = g["simplu"].rank().corr(g["y"].rank()), g["ctx"].rank().corr(g["y"].rank())
        if a == a and b == b:
            ic_s.append(a)
            ic_c.append(b)

    def _net(col):
        x = P[P[col].abs() > PRAG_DIRECTIE]
        if not len(x):
            return None
        return float(np.mean(np.sign(x[col]) * np.expm1(x["y"]) * 1e4 - COST_VIRTUAL_PB - x["sp"] * 1e4))
    n = len(ic_s)
    out["bare"] = n
    if n == 0:
        return out
    d = np.asarray(ic_c) - np.asarray(ic_s)
    sd = float(np.std(d, ddof=1)) if n > 1 else float("nan")
    t_adj = float(np.mean(d) / (sd / math.sqrt(max(n / float(horizon), 1.0)))) if sd and sd == sd and sd > 0 else 0.0
    ns, nc = _net("simplu"), _net("ctx")
    out.update({"ic_decizie": _rn(float(np.mean(ic_s)), 4), "ic_context": _rn(float(np.mean(ic_c)), 4),
                "t_ajustat": _rn(t_adj, 2), "net_decizie_pb": _rn(ns, 1), "net_context_pb": _rn(nc, 1)})
    out["deschisa"] = bool(n >= POARTA_BARE and t_adj >= POARTA_T and ns is not None and nc is not None and nc >= ns)
    return out


# ---------- [AI] R2: rețeaua concurează cu E_net la alegerea intrărilor de învățare ----------
# Rețeaua care crește singură (`neuronal.py`) prezice randamentul pe 6 h față de restul pieței. Pe cele 14 zile nevăzute
# la antrenare (25.11 → 9.12), IC-ul ei pe toate piețele e +0,106 pe închidere și +0,012 pe mijloc (89% salt bid/ask);
# pe piețele tranzacționabile, +0,024 pe mijloc (t 0,78), iar cincimea cea mai LONG rămâne cu 14,8 pb sub cea mai SHORT.
# Pe cele 61 de bare live (6.12 19:00 → 9.12 07:00), aceleași piețe eligibile ca la învățare, pe mijloc, după cost:
# alegerea E_net LONG +16,8 / SHORT +81,1 pb; alegerea rețelei LONG −39,2 / SHORT −212,9 pb (alege monedele cele mai
# volatile: RIVER, MUBARAK). Cifrele NU o arată încă, deci rețeaua nu alege. Ca să poată intra când o arată: la fiecare
# bară, pe aceleași piețe eligibile, se salvează alegerea E_net și alegerea rețelei pe fiecare latură (`retea_invatare`),
# se verifică după 6 h pe mijloc, iar poarta lasă rețeaua să aleagă piața intrărilor de învățare numai cu ≥ 48 de bare
# verificate în 7 zile și diferența (rețea − E_net) cu t ajustat pentru suprapunerea de 6 h ≥ 2. Latura rămâne cea din U1.
RETEA_TABEL = "retea_invatare"
RETEA_SCHEMA = ("CREATE TABLE IF NOT EXISTS retea_invatare (ts INTEGER, latura INTEGER, sursa TEXT, symbol TEXT, "
                "scor REAL, spread REAL, eligibile INTEGER, PRIMARY KEY (ts, latura, sursa))")
RETEA_VARSTA_BARE = 2      # prezicerea rețelei e folosită cel mult 2 bare după ce a fost făcută
RETEA_MIN_PIETE = 10       # sub atâtea piețe eligibile cu prezicere, rețeaua nu alege și nu se compară
RETEA_POARTA_BARE = 48
RETEA_POARTA_T = 2.0
RETEA_POARTA_ZILE = 7


def retea_predictii(store, newest_ts: int, bar: int = 3_600_000) -> tuple[dict, int | None]:
    """Ultima prezicere a rețelei făcută pentru bara `newest_ts` sau cel mult RETEA_VARSTA_BARE bare înainte (fără
    viitor: ts ≤ bara de acum). Întoarce ({piață: prezicere}, ts) sau ({}, None)."""
    if newest_ts is None or not _tabel_exista(store, "neuronal_pred"):
        return {}, None
    newest_ts, bar = int(newest_ts), int(bar)
    r = store.query("SELECT MAX(ts) FROM neuronal_pred WHERE ts <= ? AND ts >= ?",
                    (newest_ts, newest_ts - RETEA_VARSTA_BARE * bar))
    t = r[0][0] if r and r[0] else None
    if t is None:
        return {}, None
    out = {}
    for sym, p in store.query("SELECT symbol, pred FROM neuronal_pred WHERE ts = ?", (int(t),)):
        try:
            p = float(p)
        except (TypeError, ValueError):
            continue
        if math.isfinite(p):
            out[str(sym)] = p
    return out, int(t)


def ordine_retea(d: pd.DataFrame, preds: dict, side: int) -> pd.DataFrame:
    """Piețele eligibile care au prezicere, în ordinea rețelei pe latura `side` (LONG: prezicerea cea mai mare întâi)."""
    if d is None or not len(d) or not preds:
        return d.iloc[0:0] if d is not None else pd.DataFrame()
    x = d.assign(_retea=d["symbol"].map(preds).astype(float))
    x = x[np.isfinite(x["_retea"].to_numpy(dtype=float))]
    return x.sort_values("_retea", ascending=(int(side) < 0), kind="stable")


def inregistreaza_umbra_retea(store, ts: int, d: pd.DataFrame, preds: dict) -> int:
    """O dată pe bară (INSERT OR IGNORE): pe fiecare latură, piața aleasă de E_net și cea aleasă de rețea, din ACELEAȘI
    piețe eligibile pentru învățare (coloanele symbol, e_long_pb, e_short_pb, _sp). Întoarce câte rânduri a scris."""
    if d is None or not len(d) or "e_long_pb" not in d or "e_short_pb" not in d:
        return 0
    cu = ordine_retea(d, preds, 1)
    if len(cu) < RETEA_MIN_PIETE:
        return 0
    store.execute(RETEA_SCHEMA)
    rows = []
    for side, col in ((1, "e_long_pb"), (-1, "e_short_pb")):
        e = d.sort_values(col, ascending=False, kind="stable").iloc[0]
        r = ordine_retea(d, preds, side).iloc[0]
        for sursa, x, scor in (("e_net", e, float(e[col])), ("retea", r, float(r["_retea"]))):
            sp = float(x["_sp"]) if "_sp" in x and x["_sp"] == x["_sp"] else None
            rows.append((int(ts), int(side), sursa, str(x["symbol"]), scor, sp, int(len(d))))
    store.executemany("INSERT OR IGNORE INTO retea_invatare (ts, latura, sursa, symbol, scor, spread, eligibile) "
                      "VALUES (?,?,?,?,?,?,?)", rows)
    return len(rows)


def poarta_retea(store, now_ms: int, bar: int = 3_600_000, horizon: int = 6, zile: int = RETEA_POARTA_ZILE) -> dict:
    """R2: alegerea rețelei față de alegerea E_net, pe aceleași bare și laturi verificate (ts + orizont ≤ acum), pe
    mijloc (altfel mark), după cost (16 pb + spreadul de la intrare). Deschisă = ≥ 48 de bare și diferența medie pe bară
    (rețea − E_net) cu t ajustat pentru suprapunerea de `horizon` ore ≥ 2."""
    now_ms, bar = int(now_ms), int(bar)
    out = {"deschisa": False, "bare": 0,
           "regula": f"≥ {RETEA_POARTA_BARE} bare verificate în {zile} zile, alegerea rețelei − alegerea E_net (pe mijloc, "
                     f"după cost) cu t ajustat (suprapunere {horizon} h) ≥ {RETEA_POARTA_T:g}"}
    if not _tabel_exista(store, RETEA_TABEL):
        return out
    q = store.df("SELECT ts, latura, sursa, symbol, scor, spread FROM retea_invatare WHERE ts >= ? AND ts + ? <= ?",
                 (now_ms - int(zile) * 86_400_000, int(horizon) * bar, now_ms))
    if q is None or not len(q):
        return out
    mid, mark, _ = _preturi_fara_salt(store, int(q["ts"].min()), now_ms)
    y, _ = _fwd_fara_salt(q["ts"].to_numpy(dtype="int64"), q["symbol"].to_numpy(), np.full(len(q), np.nan),
                          mid, mark, int(horizon), bar)
    sp = pd.to_numeric(q["spread"], errors="coerce").to_numpy(dtype=float)
    sp = np.where(np.isfinite(sp) & (sp >= 0) & (sp < 0.2), sp, SPREAD_VIRTUAL)
    q = q.assign(net=q["latura"].to_numpy(dtype=float) * np.expm1(y) * 1e4 - COST_VIRTUAL_PB - sp * 1e4)
    q = q[np.isfinite(q["net"])]
    w = q.pivot_table(index=["ts", "latura"], columns="sursa", values="net", aggfunc="first")
    if "e_net" not in w or "retea" not in w:
        return out
    w = w.dropna(subset=["e_net", "retea"])
    if not len(w):
        return out
    pe_bara = (w["retea"] - w["e_net"]).groupby(level="ts").mean()
    n = int(len(pe_bara))
    sd = float(pe_bara.std(ddof=1)) if n > 1 else float("nan")
    t_adj = float(pe_bara.mean() / (sd / math.sqrt(max(n / float(horizon), 1.0)))) if sd == sd and sd > 0 else 0.0
    lat = {}
    for side, nume in ((1, "long"), (-1, "short")):
        x = w.xs(side, level="latura") if side in set(w.index.get_level_values("latura")) else None
        if x is not None and len(x):
            lat[nume] = {"n": int(len(x)), "e_net_pb": _rn(float(x["e_net"].mean()), 1),
                         "retea_pb": _rn(float(x["retea"].mean()), 1),
                         "retea_mai_buna_pct": _rn(100.0 * float((x["retea"] > x["e_net"]).mean()), 1)}
    out.update({"bare": n, "net_e_net_pb": _rn(float(w["e_net"].mean()), 1), "net_retea_pb": _rn(float(w["retea"].mean()), 1),
                "dif_pb": _rn(float(pe_bara.mean()), 1), "t_ajustat": _rn(t_adj, 2), "pe_latura": lat})
    out["deschisa"] = bool(n >= RETEA_POARTA_BARE and t_adj >= RETEA_POARTA_T)
    return out


PRAG_NE_NOROC = 0.95          # încrederea că nu e noroc cerută unui expert (aceeași ca în `Brain.train`)


def eticheta_model(status: str, dsr=None, note: str = None, validat: bool = None) -> str:
    """Numele cinstit al unei versiuni. În tabelul `models`, „campion” spune numai că versiunea votează (opțiunea lui Cosmin: o
    versiune nouă intră în folosință și când niciuna nu e validată). Dacă a trecut testul „nu e noroc” se spune separat: cel puțin
    un expert cu încredere ≥ 95% și câștig pozitiv pe date nevăzute, și la cost dublu. Fără dovadă = nevalidat. Nu schimbă votul."""
    if validat is None:
        try:
            validat = float(dsr) >= PRAG_NE_NOROC
        except (TypeError, ValueError):
            validat = False
        experti = re.findall(r"SR=(-?[\d.]+) SR\(cost x2\)=(-?[\d.]+) DSR=([\d.]+)", note or "")
        if validat and experti:                    # în notă cifrele sunt rotunjite; pragul exact e cel din coloana `dsr`
            validat = any(float(a) > 0 and float(b) > 0 and float(d) >= PRAG_NE_NOROC - 0.005 for a, b, d in experti)
    return ("campion" if status == "campion" else "candidat") + (" validat" if validat else " nevalidat")


class Brain:
    _save_lock = threading.Lock()

    def __init__(self, store, settings_fn):
        self.store = store
        self.settings = settings_fn
        self.models = {}       # expert -> clasificator
        self.calibrators = {}  # expert -> calibrare pe date nevăzute (un expert supra-încrezător e adus la realitate)
        self.centru = {}       # expert -> rata de bază a barelor pe care a învățat (expertul știri vede doar perioade cu știri)
        self.reg = None        # mărimea mișcării așteptate
        self.kappa = {}        # expert -> cât contează rangul între piețe (măsurat pe date nevăzute)
        self._ref = {}         # expert -> (predicțiile brute ale tuturor piețelor din ultima decizie completă, nivel comun, ts)
        self.umbra = {}        # decizia de acum vs umbra „rang”, pe ultimele 7 zile verificate (cât de bine ordonează piețele)
        self.mijloc_live = {}  # [AI] rularea 16: IC live pe închidere și pe mijlocul cotației, pe voci (o dată pe bară)
        self.directie = {}     # [AI] rularea 18 (U2): direcția corectă, deriva și netul virtual pe voci, 24 h și 72 h
        self._u2_bara = None
        self.fara_verdict = {}  # predicții pe piețe fără nicio tranzacție în 6 ore (preț identic): nu se notează
        self.frontiera = {}     # frecvență–avantaj pe predicțiile live verificate: episoade/zi și net pb pe fiecare regulă
        self.studiu_oof = {}    # aceeași frontieră pe lunile de predicții nevăzute din ultima antrenare (+ IC și treptele vocilor)
        self.version = 0
        self.validated = False
        self.weights = {v: 1.0 / len(VOCI) for v in VOCI}
        self.weights_regime = {}   # regim -> {voce: pondere}
        self.S = {}                # scorul Brier netezit: (voce, regim) -> valoare
        self.calib = 1.0
        self.hit_rate = None
        self.directie_calc = {}
        self.struggling = False
        self.ph = {"m": 0.0, "M": 0.0, "n": 0, "mean": 0.5}
        self.ood_q = None
        self.ood_now = 0.0
        self.last_train = 0
        self.backtest = {}
        self.report = {}
        self._last_eval_id = 0
        self.stare_pastrata = False  # True: trăsăturile s-au schimbat, modelele se reantrenează, învățarea vocilor a rămas
        self._ponderi_bara = None   # ponderile ultimei decizii complete (se salvează odată cu predicțiile barei)
        self.reluare = {}           # reluarea deciziei pe ultimele bare salvate: câte piețe ies identic
        self.context_voci = {}      # [AI] R8: precizia relativă a vocilor pe context (o dată pe bară, la decizie)
        self._ctx_ts = None
        self._ctx_tab = None
        self._clase = {}
        self.context_poarta = {}    # R8: ordinea din context intră în decizie doar cu poarta deschisă (date nevăzute)
        self._poarta_bara = None
        self.retea_poarta = {}      # [AI] R2: rețeaua alege piața intrărilor de învățare doar cu poarta deschisă
        self._retea_bara = None
        self.u8 = {}                # [AI] U8: tranzacțiile „în minte” pe voci, ponderile U8 și poarta lor (o dată pe bară)
        self._u8_bara = None
        self._reluare_bara = None
        try:
            self.store.execute(TABEL_PONDERI)
        except Exception:
            pass
        self._load()

    # ---------- persistență ----------
    def _load(self):
        p = DATA_DIR / "creier.pkl"
        if p.exists():
            try:
                st = pickle.loads(p.read_bytes())
                if "models" not in st:
                    return  # format vechi: se reantrenează de la zero
                if st.get("semnatura") != _semnatura():
                    # alte trăsături/experți: modelele vechi nu se folosesc greșit (se reantrenează la pornire), dar ce au
                    # învățat VOCILE din rezultatele lor rămâne: ponderile, scorurile Brier, calibrarea mărimii și ultima
                    # predicție deja învățată (altfel aceleași rezultate s-ar învăța a doua oară, iar ponderile ar porni
                    # de la egal). Înainte, o trăsătură nouă ștergea tot ce învățase creierul din tranzacțiile live.
                    self._load_stare_voci(st)
                    return
                for k in ("models", "calibrators", "centru", "reg", "version", "validated", "weights_regime", "S", "calib", "ph",
                          "ood_q", "last_train", "backtest", "report", "_last_eval_id", "kappa", "studiu_oof"):
                    if k in st:
                        setattr(self, k, st[k])
                self.weights = {**self.weights, **st.get("weights", {})}
            except Exception:
                pass

    def _load_stare_voci(self, st: dict):
        """Doar starea învățată din rezultate (STARE_VOCI), fără modele, calibrări de model, κ sau limitele trăsăturilor."""
        for k in STARE_VOCI:
            if k in st:
                setattr(self, k, st[k])
        w = {v: float(st.get("weights", {}).get(v, self.weights.get(v, 1.0 / len(VOCI)))) for v in VOCI}
        tot = sum(w.values())
        if tot > 0:
            self.weights = {v: x / tot for v, x in w.items()}
        self.stare_pastrata = True

    def _save(self):
        with self._save_lock:
            p = DATA_DIR / "creier.pkl"
            tmp = p.with_suffix(".tmp")
            tmp.write_bytes(pickle.dumps({"semnatura": _semnatura(), **{k: getattr(self, k) for k in (
                "models", "calibrators", "centru", "reg", "version", "validated", "weights", "weights_regime", "S", "calib", "ph",
                "ood_q", "last_train", "backtest", "report", "_last_eval_id", "kappa", "studiu_oof")}}))
            tmp.replace(p)

    def _mijloace(self, de_la: int):
        """Mijlocul cotației Kraken din oră în oră (`spread_istoric`, rularea 13), tabel lat ts × piață, pentru
        verificarea fără saltul bid/ask. Fără tabel sau fără cotații: None (antrenarea merge ca înainte)."""
        try:
            mq = istoric_local(self.store, "bid_ask_recent", (int(de_la),))
            if mq is None or not len(mq):
                return None
            mq = mq.assign(mid=(mq["bid"].astype(float) + mq["ask"].astype(float)) / 2)
            return mq.pivot_table(index="ts", columns="symbol", values="mid", aggfunc="last")
        except Exception:
            return None

    # ---------- antrenare: fiecare expert, validare purjată pe date nevăzute ----------
    def train(self, df: pd.DataFrame, horizon: int) -> dict:
        import lightgbm as lgb
        from sklearn.metrics import roc_auc_score
        data = df.dropna(subset=["fwd", "fwd_norm", "vol24"])
        times_all = np.sort(data["ts"].unique())
        bar = int(np.median(np.diff(times_all))) if len(times_all) > 1 else 3600_000
        if len(data) > 1_500_000:  # etichetele pe 6 bare se suprapun: o bară din două aduce aproape aceeași informație
            data = data[(data["ts"] // bar) % 2 == 0]
        data = data.copy()
        if len(data) < 2000:
            return {"ok": False, "motiv": f"prea puține date ({len(data)} rânduri)"}
        y = (data["fwd"] > 0).astype(int)
        w = data["fwd_norm"].abs().clip(0, 3) + 0.1
        times = np.sort(data["ts"].unique())
        k = 4
        edges = np.linspace(0, len(times), k + 1).astype(int)
        embargo = purjare_ms(horizon, bar)   # M1: eticheta ține până la ts + (orizont + 1) bare
        folds = []
        for f in range(1, k):
            t_start, t_end = times[edges[f]], times[min(edges[f + 1], len(times)) - 1]
            tr = (data["ts"] < (t_start - embargo)).values  # purjare: nimic care se suprapune cu perioada de test
            te = ((data["ts"] >= t_start) & (data["ts"] <= t_end)).values
            if tr.sum() >= 1000 and te.sum() >= 100:
                folds.append((tr, te))
        if not folds:
            return {"ok": False, "motiv": "validarea nu a avut destule date"}
        res, oos_all, sarite = {}, {}, {}
        news_rows = are_stiri(data)
        for name, cols in EXPERTI.items():
            sel = news_rows if name == "stiri" else np.ones(len(data), bool)
            if name == "stiri":
                zile = int(pd.Series(data["ts"].values[sel] // 86_400_000).nunique())
                if sel.sum() < MIN_STIRI_RANDURI or zile < MIN_STIRI_ZILE:
                    sarite[name] = f"prea puține știri în istoric ({int(sel.sum())} bare cu știri, {zile} zile)"
                    continue
            X = data[cols].astype(np.float32)
            params = dict(n_estimators=350 if name == "ml" else 220, learning_rate=0.03,
                          num_leaves=31 if name == "ml" else 15, min_child_samples=200, subsample=0.7, subsample_freq=1,
                          colsample_bytree=0.7, reg_lambda=5.0, verbose=-1)
            oos = np.full(len(data), np.nan)
            for tr, te in folds:
                tr, te = tr & sel, te & sel
                if tr.sum() < 1000 or te.sum() < 100:
                    continue
                m = lgb.LGBMClassifier(**params).fit(X[tr], y[tr], sample_weight=w[tr])
                oos[te] = m.predict_proba(X[te])[:, 1]
            mask = ~np.isnan(oos)
            if mask.sum() < 100 or y[mask].nunique() < 2:
                sarite[name] = "validarea pe date nevăzute nu a avut destule bare"
                continue
            sig = pd.Series(to_signal(np.nan_to_num(oos, nan=0.5)), index=data.index)
            sub = data[mask]
            ser = portfolio_returns(sub, sig[mask], horizon)
            ser2 = portfolio_returns(sub, sig[mask], horizon, fee=2 * FEE)  # test de stres: costuri duble
            auc = float(roc_auc_score(y[mask], oos[mask])) if y[mask].nunique() > 1 else 0.5
            # calibrare: ce probabilitate reală corespunde fiecărui scor al expertului, măsurat pe date nevăzute
            from sklearn.isotonic import IsotonicRegression
            iso = IsotonicRegression(y_min=0.02, y_max=0.98, out_of_bounds="clip").fit(
                oos[mask], y.values[mask], sample_weight=w.values[mask])
            res[name] = {"auc": auc, "sr": sharpe(ser), "sr_cost2": sharpe(ser2), "ser": ser,
                         "params": params, "cols": cols, "iso": iso, "sel": sel}
            if name in RANG_EXPERTI:
                res[name]["kappa"] = kappa_din_oof(oos[mask], y.values[mask], data["ts"].values[mask])
            if name == "stiri":
                # expertul știri învață doar pe perioadele cu știri; dacă piața a scăzut în acele perioade, ar învăța
                # „scade” ca medie, nu ce spune știrea. Vocea lui arată doar abaterea față de această medie.
                res[name]["centru"] = float(np.average(y.values[mask], weights=w.values[mask]))
            oos_all[name] = oos
        try:  # frontiera frecvență–avantaj pe predicțiile nevăzute (o măsură; nu schimbă nimic din antrenare sau decizie)
            sp = istoric_local(self.store, "spread_medie")
            sp = sp.groupby("symbol")["spread"].median().astype(float).to_dict() if len(sp) else {}
            self.studiu_oof = studiu_oof(data, y.values, w.values, oos_all, [te for _, te in folds], horizon, bar, sp,
                                         self._mijloace(int(data["ts"].min())), INTARZIERE_ETICHETA)
        except Exception as e:
            self.studiu_oof = {"eroare": str(e)}
        prev = self.store.query("SELECT COUNT(*) FROM models")[0][0]
        trials = prev * len(EXPERTI) + len(EXPERTI)  # fiecare expert, la fiecare reantrenare, e o încercare
        sr_var = float(np.var([r["sr"] for r in res.values()]))
        for r in res.values():
            r["dsr"] = deflated_sharpe(r["sr"], r["ser"], trials, sr_var)
            r["trece"] = r["dsr"] >= 0.95 and r["sr"] > 0 and r["sr_cost2"] > 0
        best = max(res, key=lambda n: res[n]["sr"])
        passed = any(r["trece"] for r in res.values())
        champ = self.store.query("SELECT sharpe FROM models WHERE status='campion' ORDER BY version DESC LIMIT 1")
        champ_sr = champ[0][0] if champ else -1e9
        promote = not self.models or not self.validated or (passed and res[best]["sr"] >= champ_sr)
        new_version = (self.store.query("SELECT MAX(version) FROM models")[0][0] or 0) + 1
        status = "campion" if promote else "challenger"
        note = "; ".join([f"{n}: AUC={r['auc']:.3f} SR={r['sr']:.3f} SR(cost x2)={r['sr_cost2']:.3f} DSR={r['dsr']:.2f}"
                          for n, r in res.items()] + [f"{n}: tace ({m})" for n, m in sarite.items()])
        self.store.execute("INSERT INTO models VALUES (?,?,?,?,?,?,?,?,?)",
                           (new_version, int(time.time()), status, res["ml"]["auc"], res[best]["sr"],
                            max(r["dsr"] for r in res.values()), trials, len(data), note))
        if promote:
            models = {}
            for name, r in res.items():
                sel = r["sel"]
                X = data.loc[sel, r["cols"]].astype(np.float32)
                models[name] = lgb.LGBMClassifier(**r["params"]).fit(X, y[sel], sample_weight=w[sel])
            Xall = data[FARA_STIRI].astype(np.float32)
            self.reg = lgb.LGBMRegressor(**{**res["ml"]["params"], "n_estimators": 250}).fit(
                Xall, data["fwd_norm"].abs().clip(0, 5))
            self.models = models
            self.calibrators = {n: r["iso"] for n, r in res.items()}
            self.centru = {n: r["centru"] for n, r in res.items() if "centru" in r}
            self.kappa = {n: float(r["kappa"]) for n, r in res.items() if np.isfinite(r.get("kappa", np.nan))}
            self._ref = {}
            self.validated = passed
            self.version = new_version
            # limitele „normale” ale fiecărei trăsături, ca AI-ul să recunoască o situație nemaivăzută
            self.ood_q = {c: (float(np.nanquantile(Xall[c], 0.005)), float(np.nanquantile(Xall[c], 0.995)))
                          for c in FARA_STIRI if Xall[c].notna().sum() > 100}
            # ponderi de pornire pentru experții noi, din rezultatele pe date nevăzute; un expert care tace are pondere 0.
            # Kronos și studiul pe 15 ani pornesc de la aceeași pondere minimă ca experții fără rezultate (înainte,
            # studiul pe 15 ani primea mai mult decât orice expert, deși nu avea nicio putere de predicție dovedită)
            # avansul fiecărui expert e proporțional cu dovada că nu e noroc (un Sharpe mic cu 7% încredere e zgomot)
            base = {n: (max(res[n]["sr"], 0.0) * res[n]["dsr"] + 0.02) if n in res else 0.0 for n in EXPERTI}
            base.update({"kronos": 0.02, "istoric": 0.02})
            tot = sum(base.values())
            for v in VOCI:
                self.weights[v] = 0.5 * self.weights.get(v, 1 / len(VOCI)) + 0.5 * base[v] / tot
            tot = sum(self.weights.values())
            self.weights = {v: x / tot for v, x in self.weights.items()}
            self.struggling = False
            self.ph = {"m": 0.0, "M": 0.0, "n": 0, "mean": 0.5}  # model nou: detectorul pornește de la zero
        self.backtest = {"versiune": new_version, "puncte": {}}
        for n, r in res.items():
            cum = np.cumsum(r["ser"]) if len(r["ser"]) else np.array([0.0])
            idx = np.linspace(0, len(cum) - 1, min(len(cum), 120)).astype(int)
            self.backtest["puncte"][n] = [round(float(x) * 100, 3) for x in cum[idx]]
        self.report = {n: {"auc": round(r["auc"], 3), "sr": round(r["sr"], 3), "sr_cost2": round(r["sr_cost2"], 3),
                           "ne_noroc_pct": round(100 * r["dsr"]), "trece": bool(r["trece"])} for n, r in res.items()}
        for n, m in sarite.items():
            self.report[n] = {"auc": None, "sr": None, "sr_cost2": None, "ne_noroc_pct": 0, "trece": False, "motiv": m}
        self.last_train = time.time()
        self._save()
        return {"ok": True, "versiune": new_version, "status": status, "auc": res["ml"]["auc"],
                "sharpe": {n: r["sr"] for n, r in res.items()}, "dsr": {n: r["dsr"] for n, r in res.items()},
                "validat": self.validated, "randuri": len(data), "cel_mai_bun": best, "tac": sarite,
                "eticheta": f"ln(c[t+{INTARZIERE_ETICHETA + horizon}] / c[t+{INTARZIERE_ETICHETA}])"}

    # ---------- predicțiile experților pe barele de acum ----------
    def voices(self, rows: pd.DataFrame, kronos_signals: dict = None, long_signals: dict = None) -> pd.DataFrame:
        out = rows[["symbol", "ts", "c", "vol24", "atr_pct", "clasa"]].copy()
        for name, cols in EXPERTI.items():
            m = self.models.get(name)
            if m is None:
                out[name] = 0.0
                if name in RANG_EXPERTI:
                    out[name + "_rang"] = 0.0
                continue
            try:
                p = m.predict_proba(rows[cols].astype(np.float32))[:, 1]
            except Exception:
                out[name] = 0.0  # un expert stricat tace; nu oprește decizia celorlalți
                if name in RANG_EXPERTI:
                    out[name + "_rang"] = 0.0
                continue
            cal = self.calibrators.get(name)
            pc = cal.predict(p) if cal is not None else p
            if name in self.centru:
                pc = pc - self.centru[name] + 0.5
            if name in RANG_EXPERTI:  # umbra: aceeași voce, cu ordinea dintre piețe păstrată
                out[name + "_rang"] = to_signal(self._comun_plus_rang(name, p, pc, rows))
            sig = to_signal(pc)
            if name == "stiri":  # fără o știre care încă contează, expertul știri tace (a învățat doar pe bare cu știri)
                sig = np.where(are_stiri(rows), sig, 0.0)
            out[name] = sig
        if self.reg is not None:
            out["mag"] = np.clip(self.reg.predict(rows[FARA_STIRI].astype(np.float32)), 0.1, 5)
        else:
            out["mag"] = 1.0
        out["kronos"] = out["symbol"].map(kronos_signals or {}).fillna(0.0)
        out["istoric"] = out["symbol"].map(long_signals or {}).fillna(0.0)
        # situație nemaivăzută: câte trăsături sunt în afara a ce a văzut la antrenare
        if self.ood_q:
            outside = np.zeros(len(rows)); n = 0
            for c, (lo, hi) in self.ood_q.items():
                v = rows[c].values
                ok = ~np.isnan(v)
                outside += ok & ((v < lo) | (v > hi)); n += 1
            frac = outside / max(n, 1)
            self.ood_now = float(np.median(frac))
        return out

    def _comun_plus_rang(self, name: str, p, pc, rows: pd.DataFrame) -> np.ndarray:
        """Nivelul comun al barei + κ × rangul brut între piețe. O decizie completă (≥ MIN_RANG piețe) devine referința
        barei; o recalculare pe câteva piețe (știre) se compară cu referința aceleiași bare. Fără referință: ca vocea."""
        p = np.asarray(p, float)
        pc = np.asarray(pc, float)
        ts = int(pd.to_numeric(rows["ts"], errors="coerce").max()) if len(rows) else None
        if len(p) >= MIN_RANG:
            self._ref[name] = (np.sort(p), float(np.median(pc)), ts)
        ref = self._ref.get(name)
        if ref is None or ref[2] != ts:
            return pc
        k = self.kappa.get(name)
        if k is None or not np.isfinite(k):
            k = KAPPA_IMPLICIT.get(name, 0.0)
        return np.clip(ref[1] + float(k) * rang_centrat(p, ref[0]), 0.0, 1.0)

    def current_weights(self, regime=None) -> dict:
        """Ponderile folosite în decizie: cele învățate (global + regim), cu vocile fără vot orar la 0, renormalizate."""
        w = dict(self.weights)
        if regime is not None and regime in self.weights_regime:
            wr = self.weights_regime[regime]
            w = {v: 0.5 * w.get(v, 0) + 0.5 * wr.get(v, w.get(v, 0)) for v in VOCI}
        u8 = getattr(self, "u8", None) or {}
        if (u8.get("poarta") or {}).get("deschisa") and u8.get("ponderi"):  # [AI] U8: doar dovedit pe date nevăzute
            w = {v: float(u8["ponderi"].get(v, 0.0)) for v in VOCI}
        w = {v: (0.0 if v in FARA_VOT_ORAR else float(w.get(v, 0.0))) for v in VOCI}
        tot = sum(w.values())
        return {v: x / tot for v, x in w.items()} if tot > 0 else w

    def decide(self, voices: pd.DataFrame, horizon: int, regime=None) -> pd.DataFrame:
        w = self.current_weights(regime)
        cx = None
        if len(voices) >= MIN_RANG:  # R8: contextul se aplică doar pe decizia completă a barei (media pe bară are sens)
            try:
                cx = self._context_decizie(voices, regime, horizon)
            except Exception as e:
                self.context_voci = {**(self.context_voci or {}), "eroare": str(e)}
                cx = None
        wv, tot, comb, agree = _combina(voices, w)
        comb_simplu, comb_ctx = comb, None
        aplicat = False
        if cx is not None:
            _, _, comb_ctx, agree_ctx = _combina_context(voices, w, cx[0], cx[1], CTX_ETA, voices["symbol"].to_numpy())
            if (self.context_poarta or {}).get("deschisa"):  # dovedit pe date nevăzute: ordinea din context decide
                comb, agree, aplicat = comb_ctx, agree_ctx, True
        if len(voices) >= MIN_RANG:  # decizia completă a barei: ponderile ei se salvează cu predicțiile (reluare exactă)
            try:
                ts_bara = int(pd.to_numeric(voices["ts"], errors="coerce").max())
            except Exception:
                ts_bara = None
            self._ponderi_bara = {"ts": ts_bara, "regim": regime, "ponderi": {v: float(w.get(v, 0.0)) for v in VOCI},
                                  "jumatate": bool(self.struggling), "versiune": int(self.version)}
            if aplicat:  # tot ce trebuie ca reluarea să refacă exact aceeași medie
                self._ponderi_bara["context"] = {
                    "eta": CTX_ETA, "tab": cx[0],
                    "piete": {str(sym): [str(cx[1].at[i, d]) for d in CTX_DIMS if d != "stiri"]
                              for i, sym in zip(voices.index, voices["symbol"])}}
        # umbra „rang”: aceleași ponderi, vocile de preț cu ordinea dintre piețe păstrată (nu decide nimic încă)
        comb_r = sum(voices[v + "_rang"] * wv[v] if (v + "_rang") in voices else voices[v] * wv[v] for v in VOCI) / tot
        d = voices.copy()
        d["semnal"] = comb.clip(-1, 1)
        d["semnal_rang"] = comb_r.clip(-1, 1)
        d["consens"] = agree
        # R8: umbra (ordinea din context) și, cu poarta deschisă, decizia fără context — ambele verificate după 6 h
        d["semnal_context"] = comb_ctx.clip(-1, 1) if comb_ctx is not None else np.nan
        d["semnal_simplu"] = comb_simplu.clip(-1, 1) if aplicat else np.nan
        vol_h = d["vol24"].fillna(0.01) * math.sqrt(horizon)
        d["miscare_asteptata"] = d["semnal"].abs() * d["mag"] * vol_h * 0.5 * self.calib
        d["miscare_rang"] = d["semnal_rang"].abs() * d["mag"] * vol_h * 0.5 * self.calib
        for col in ("semnal_context", "semnal_simplu"):
            d["miscare_" + col[7:]] = d[col].abs() * d["mag"] * vol_h * 0.5 * self.calib
        if self.struggling:
            d["semnal"] *= 0.5
            d["semnal_rang"] *= 0.5
            d["semnal_context"] *= 0.5
            d["semnal_simplu"] *= 0.5
        return d.sort_values("semnal", key=lambda s: -s.abs()).reset_index(drop=True)

    def _precizie_context(self, ts_bara: int, horizon: int) -> dict:
        """[24.12] În aplicație, în proces separat (`context_separat`); altfel, sau dacă acela nu merge, pe loc, ca înainte."""
        if getattr(self.store, "izolare_istoric", False) is True:
            try:
                from .context_separat import calculeaza
                return calculeaza(self.store.path, ts_bara, self._clase, horizon)
            except Exception as e:  # noqa: BLE001
                self.store.log(f"Precizia pe context, calculată în motor ({type(e).__name__}: {str(e)[:120]})", "warn")
        return precizie_context(self.store, ts_bara, self._clase, horizon)

    def _context_decizie(self, voices: pd.DataFrame, regime, horizon: int):
        """(tabelul de precizie pe context, contextul fiecărei piețe acum) sau None când nu sunt destule bare verificate.
        Tabelul se reface o dată pe bară, doar din rezultatele cunoscute la închiderea barei."""
        ts_bara = int(pd.to_numeric(voices["ts"], errors="coerce").max())
        if "clasa" in voices:
            self._clase.update({str(a): str(b) for a, b in zip(voices["symbol"], voices["clasa"]) if b == b})
        if self._ctx_ts != ts_bara:
            self._ctx_tab = self._precizie_context(ts_bara, int(horizon))
            self._ctx_ts = ts_bara
            self.context_voci = {"bara": ts_bara, "bare_verificate": int(self._ctx_tab.get("bare", 0)),
                                 "calculat": int(self._ctx_tab.get("bare", 0)) >= CTX_MIN_BARE, "eta": CTX_ETA,
                                 "k": CTX_K, "zile": CTX_ZILE,
                                 "voci": {v: {"precizie_relativa_pct": round(100 * t["g"], 1), "n": t["n"],
                                              "context": {d: {k: round(100 * x, 1) for k, x in dd.items()}
                                                          for d, dd in t["dims"].items()}}
                                          for v, t in self._ctx_tab.get("voci", {}).items()}}
        tab = self._ctx_tab or {}
        if int(tab.get("bare", 0)) < CTX_MIN_BARE or not tab.get("voci"):
            return None
        r = self.store.query("SELECT ts, c FROM candles WHERE symbol=? AND ts IN (?, ?)",
                             (CTX_BTC, ts_bara, ts_bara - 24 * CTX_BAR))
        px = {int(a): float(b) for a, b in r} if r else {}
        btc = math.log(px[ts_bara] / px[ts_bara - 24 * CTX_BAR]) if len(px) == 2 and all(px.values()) else float("nan")
        cl = voices["clasa"] if "clasa" in voices else voices["symbol"].map(self._clase)
        ctx = _ctx_df(ts_bara, regime, btc, voices["vol24"] if "vol24" in voices else pd.Series(0.0, index=voices.index),
                      voices["stiri"] if "stiri" in voices else pd.Series(0.0, index=voices.index), cl)
        self.context_voci["acum"] = {"regim": str(ctx["regim"].iloc[0]), "btc": str(ctx["btc"].iloc[0]),
                                     "ora": str(ctx["ora"].iloc[0])}
        return tab["voci"], ctx

    def risk_scale(self) -> float:
        s = 1.0
        if self.struggling or not self.validated:
            s *= 0.5
        if self.ood_now > 0.3:  # piața arată cum n-a mai văzut: risc la jumătate
            s *= 0.5
        return s

    # ---------- învățarea din rezultate (după ChatGPT + Holly: scor Brier, memorie de 30 de zile) ----------
    def log_predictions(self, voices: pd.DataFrame, decided: pd.DataFrame, horizon: int, regime=None):
        rg = int(regime) if regime is not None else -1
        rows = []
        for r in voices.itertuples(index=False):
            for v in VOCI:
                val = getattr(r, v)
                if val != 0:
                    rows.append((int(r.ts), r.symbol, v, horizon, float(val), None, float(r.c), rg))
        for r in decided.itertuples(index=False):
            rows.append((int(r.ts), r.symbol, "ansamblu", horizon, float(r.semnal),
                         float(np.sign(r.semnal) * r.miscare_asteptata), float(r.c), rg))
            sr = getattr(r, "semnal_rang", None)
            if sr is not None and sr == sr and sr != 0:  # umbra, evaluată la fel după 6 ore (nu intră în ponderi)
                rows.append((int(r.ts), r.symbol, VOCE_RANG, horizon, float(sr),
                             float(np.sign(sr) * getattr(r, "miscare_rang", 0.0)), float(r.c), rg))
            for col, voce in (("semnal_context", VOCE_CONTEXT), ("semnal_simplu", VOCE_SIMPLU)):  # R8
                sx = getattr(r, col, None)
                if sx is not None and sx == sx:
                    rows.append((int(r.ts), r.symbol, voce, horizon, float(sx),
                                 float(np.sign(sx) * getattr(r, "miscare_" + col[7:], 0.0)), float(r.c), rg))
        if rows:
            # o bară deja salvată nu se scrie a doua oară (repornirea aplicației la aceeași bară o dubla: 7.12, 8.722 de
            # rânduri în plus, bara de 20:00 de 5 ori); prima copie e cea pe care s-a decis la închiderea barei
            deja = set()
            for t in {r[0] for r in rows}:
                deja.update((t, s, v) for s, v in self.store.query(
                    "SELECT symbol, voice FROM predictions WHERE ts=?", (int(t),)))
            rows = [r for r in rows if (r[0], r[1], r[2]) not in deja]
        if rows:
            self.store.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, regime) "
                                   "VALUES (?,?,?,?,?,?,?,?)", rows)
            try:  # ponderile cu care s-a făcut media, doar pentru bara al cărei ansamblu tocmai s-a salvat (prima copie)
                self._salveaza_ponderi({r[0] for r in rows if r[2] == "ansamblu"})
            except Exception:
                pass

    def _salveaza_ponderi(self, bare: set):
        pb = self._ponderi_bara
        if not pb or pb.get("ts") is None or int(pb["ts"]) not in {int(t) for t in bare}:
            return
        rg = pb.get("regim")
        rg = int(rg) if rg is not None and rg == rg else -1
        ponderi = dict(pb["ponderi"])
        if pb.get("context"):  # R8: tabelul de context și contextul fiecărei piețe (reluarea refăcută exact)
            ponderi["_context"] = pb["context"]
        self.store.execute("INSERT OR IGNORE INTO ponderi_decizie VALUES (?,?,?,?,?)",
                           (int(pb["ts"]), rg, json.dumps(ponderi), int(pb["jumatate"]), int(pb["versiune"])))
        self.store.execute("DELETE FROM ponderi_decizie WHERE ts < ?", (int(pb["ts"]) - ZILE_PONDERI * 86_400_000,))

    def reia_ansamblu(self, ts: int) -> dict:
        """Reluarea deciziei complete a barei `ts`: vocile salvate atunci + ponderile salvate atunci → ansamblul, comparat
        cu ansamblul salvat. O voce cu valoarea 0 nu se salvează (tace), deci la reluare intră tot ca 0."""
        r = self.store.query("SELECT ponderi, jumatate FROM ponderi_decizie WHERE ts=?", (int(ts),))
        if not r:
            return {"ts": int(ts), "ponderi_salvate": False}
        w = json.loads(r[0][0])
        cx = w.pop("_context", None) if isinstance(w, dict) else None
        jumatate = bool(r[0][1])
        p = self.store.df("SELECT symbol, voice, signal FROM predictions WHERE ts=? ORDER BY id", (int(ts),))
        p = p.drop_duplicates(["symbol", "voice"], keep="first")  # prima copie = cea pe care s-a decis
        if p.empty or "ansamblu" not in set(p["voice"]):
            return {"ts": int(ts), "ponderi_salvate": True, "piete": 0, "identice": 0, "abatere_max": None}
        V = p.pivot(index="symbol", columns="voice", values="signal")
        salvat = pd.to_numeric(V["ansamblu"], errors="coerce").dropna()
        voci = V.reindex(index=salvat.index, columns=VOCI).apply(pd.to_numeric, errors="coerce").fillna(0.0)
        if cx:
            dims = [d for d in CTX_DIMS if d != "stiri"]
            ctx = pd.DataFrame([cx["piete"].get(str(sym), ["-1", "lateral", "medie", "crypto", "asia"])
                                for sym in voci.index], index=voci.index, columns=dims)
            ctx["stiri"] = np.where(voci["stiri"] != 0, "cu", "fara")
            _, _, comb, _ = _combina_context(voci, w, cx["tab"], ctx, float(cx.get("eta", CTX_ETA)),
                                             voci.index.to_numpy())
        else:
            _, _, comb, _ = _combina(voci, w)
        refacut = comb.clip(-1, 1)
        if jumatate:
            refacut = refacut * 0.5
        dif = (refacut - salvat).abs()
        return {"ts": int(ts), "ponderi_salvate": True, "piete": int(len(salvat)),
                "identice": int((dif <= 1e-12).sum()), "abatere_max": float(dif.max()) if len(dif) else None}

    def verifica_reluarea(self, bare: int = BARE_RELUARE) -> dict:
        """Reluarea pe ultimele `bare` bare cu ponderi salvate: câte piețe ies identic (ținta: toate)."""
        ts_list = [int(t) for (t,) in self.store.query("SELECT ts FROM ponderi_decizie ORDER BY ts DESC LIMIT ?",
                                                       (int(bare),))]
        res = [self.reia_ansamblu(t) for t in ts_list]
        res = [x for x in res if x.get("piete")]
        ab = [x["abatere_max"] for x in res if x.get("abatere_max") is not None]
        return {"bare": len(res), "piete": int(sum(x["piete"] for x in res)),
                "identice": int(sum(x["identice"] for x in res)),
                "abatere_max": float(max(ab)) if ab else None,
                "ultima_bara": max((x["ts"] for x in res), default=None)}

    def ultima_bara_salvata(self):
        """Ultima bară pentru care decizia a fost deja înregistrată (supraviețuiește repornirii aplicației)."""
        r = self.store.query("SELECT MAX(ts) FROM predictions WHERE voice='ansamblu'")
        return int(r[0][0]) if r and r[0][0] is not None else None

    def learn_from_outcomes(self, candles_last: dict, bar_ms: int, amana: bool = False):
        """`amana=True` (motorul, la bară): măsurătorile care nu intră în decizia barei (reluarea, explicațiile, vocile pe 24 / 72 h, U8,
        poarta contextului, IC-ul pe mijloc, frontiera) se păstrează pentru `masoara_amanate`, imediat după tranzacționare. Pe 712.000
        de predicții ele țineau aproape jumătate din drumul de la închiderea barei la decizie. Aceleași calcule, pe aceeași bază."""
        now = max((ts for ts, _ in candles_last.values()), default=0)
        self._amanate = []
        pend = self.store.df("SELECT id, ts, symbol, horizon, price FROM predictions "
                             "WHERE evaluated=0 AND ts + horizon * ? <= ?", (bar_ms, now))
        upd = []
        for p in pend.itertuples(index=False):
            ser = candles_last.get(p.symbol)
            if ser is None:
                continue
            price_now = ser[1].get(int(p.ts + p.horizon * bar_ms))
            if price_now is not None and p.price:
                upd.append((float(np.log(price_now / p.price)), int(p.id)))
        if upd:
            self.store.executemany("UPDATE predictions SET realized=?, evaluated=1 WHERE id=?", upd)

        def pe_bara():
            if self._reluare_bara != now:  # o dată pe bară: deciziile salvate se refac exact din voci + ponderi?
                try:
                    self.reluare = self.verifica_reluarea()
                    self._reluare_bara = now
                except Exception:
                    pass
            if self._u2_bara != now:  # U2, o dată pe bară: de ce s-a mișcat piața la fiecare tranzacție închisă și cine a nimerit
                self._u2_bara = now
                try:
                    explica_tranzactii(self.store, int(now) + int(bar_ms), int(bar_ms))
                except Exception as e:
                    self.directie = {"eroare_explicatii": str(e)}
                try:
                    self.directie = {**directie_voci(self.store, int(now), int(bar_ms)),
                                     "ultimele_explicatii": ultimele_explicatii(self.store, 5)}
                except Exception as e:
                    self.directie = {"eroare": str(e)}
            if getattr(self, "_u8_bara", None) != now:  # U8, o dată pe bară: fiecare predicție ca tranzacție virtuală pe mijloc, după costuri
                self._u8_bara = now
                try:
                    from . import tranzactii_minte
                    self.u8 = tranzactii_minte.raport(self.store, int(now) + int(bar_ms), int(bar_ms))
                except Exception as e:
                    self.u8 = {"eroare": str(e), "poarta": {"deschisa": False, "motiv": "eroare"}}
            if self._poarta_bara != now:  # R8, o dată pe bară: ordinea din context bate decizia pe date nevăzute?
                self._poarta_bara = now
                try:
                    self.context_poarta = poarta_context(self.store, int(now), int(bar_ms))
                except Exception as e:
                    self.context_poarta = {"deschisa": False, "eroare": str(e)}
        self._amanate.append(pe_bara) if amana else pe_bara()
        if self._retea_bara != now:  # R2, o dată pe bară: alegerea rețelei bate alegerea E_net pe mijloc, după cost?
            self._retea_bara = now
            try:
                self.retea_poarta = poarta_retea(self.store, int(now), int(bar_ms))
            except Exception as e:
                self.retea_poarta = {"deschisa": False, "eroare": str(e)}
        # [M25 §2.4] coadă persistentă: o predicție veche evaluată DUPĂ una mai nouă (ID-uri evaluate în ordine inversă) nu mai
        # e sărită de pragul _last_eval_id; fiecare predicție originală se învață o singură dată, și după repornire.
        new = coada_invatare(self.store, int(now), int(self._last_eval_id))
        if new.empty:
            return
        self._last_eval_id = max(int(self._last_eval_id), int(new["id"].max()))
        # copiile vechi ale aceleiași bare (salvate la repornire, uneori de alt model: 7.12 09:00, știri cu semn opus pe
        # toate piețele) nu mai intră în învățare: o predicție = o bară × o piață × o voce × un orizont, prima salvată
        new = new.sort_values(["ts", "id"]).drop_duplicates(["ts", "symbol", "voice", "horizon"], keep="first")
        # piață fără nicio tranzacție în cele 6 ore (preț identic la final: GBP, CHF, USDT, EUR, USDC...) = fără verdict.
        # Înainte, „neschimbat” era numărat „a scăzut”: vocile SHORT primeau scor Brier bun gratis (0,210 vs 0,272 la
        # LONG), toate vocile păreau cu ~1,6 puncte mai slabe, iar detectorul „piața s-a schimbat” vedea greșeli în plus.
        new = new[new["realized"] != 0]

        def cu_rezultate_noi():
            try:
                self.umbra = self.compara_umbra(now)
            except Exception:
                pass
            try:  # verificarea pe mijlocul cotației (fără saltul bid/ask); o măsură, nu schimbă nimic
                self.mijloc_live = ic_live_pe_mijloc(self.store, int(now), 7, int(bar_ms))
            except Exception as e:
                self.mijloc_live = {"eroare": str(e)}
            try:  # frontiera frecvență–avantaj (protocol): câte episoade/zi și cât net ar da fiecare prag; nu decide nimic
                st = self.settings() if callable(self.settings) else {}
                self.frontiera = cost.frontiera(self.store, int(now), float(st.get("prag_semnal", 0.35)),
                                                int(st.get("consens_min", 2)))
            except Exception:
                pass
            try:
                n, k = self.store.query("SELECT COUNT(*), SUM(CASE WHEN realized = 0 THEN 1 ELSE 0 END) FROM predictions "
                                        "WHERE evaluated=1 AND ts >= ?", (int(now) - 7 * 86_400_000,))[0]
                self.fara_verdict = {"predictii_7_zile": int(n or 0), "fara_verdict": int(k or 0),
                                     "pct": round(100.0 * (k or 0) / n, 2) if n else 0.0}
            except Exception:
                pass
        self._amanate.append(cu_rezultate_noi) if amana else cu_rezultate_noi()
        lam = 0.5 ** (1.0 / HALF_LIFE_BARS)
        new = new.assign(p=signal_to_prob(new["signal"]), y=(new["realized"] > 0).astype(float))
        new["brier"] = (new["p"] - new["y"]) ** 2
        # o bară = un vot: o știre Fed care mișcă 200 de piețe nu contează de 200 de ori
        per_bar = new[new["voice"].isin(VOCI)].groupby(["ts", "voice", "regime"])["brier"].mean().reset_index()
        for r in per_bar.itertuples(index=False):
            for key in ((r.voice, "toate"), (r.voice, int(r.regime))):
                s0 = self.S.get(key, 0.25)
                self.S[key] = lam * s0 + (1 - lam) * float(r.brier)
        self.weights = self._weights_from_scores("toate", self.weights)
        for rg in {int(x) for x in per_bar["regime"].unique() if x >= 0}:
            if sum(1 for k in self.S if k[1] == rg) >= 2:
                self.weights_regime[rg] = self._weights_from_scores(rg, self.weights_regime.get(rg, dict(self.weights)))
        # „am prezis 5, a venit 4”: corectăm mărimea așteptată
        # Ultimele id-uri, în ordine inversă. Indexul (evaluated,ts) ar sorta întreg istoricul.
        ens = self.store.df("SELECT ts, symbol, expected, realized FROM predictions NOT INDEXED WHERE evaluated=1 AND voice='ansamblu' "
                            "AND expected IS NOT NULL AND expected != 0 AND realized != 0 ORDER BY id DESC LIMIT 20000")
        ens = ens.drop_duplicates(["ts", "symbol"], keep="last")  # ordinea e descrescătoare: „last” = prima salvată
        if len(ens) >= 50:
            ratio = float((ens["expected"] * ens["realized"]).sum() / ((ens["expected"] ** 2).sum() + 1e-12))
            self.calib = float(np.clip(0.8 * self.calib + 0.2 * ratio, 0.25, 1.5))
            # [14.12] direcția calculată corect pe 7 zile, cu fiecare MOMENT (bară) cântărit egal: ~200 de piețe evaluate la aceeași oră
            # se mișcă împreună, deci ultimele 300 de predicții erau de fapt 1–2 decizii (cifra sărea 26% → 84% într-o zi)
            try:
                # M25. Eșantionul de calibrare rămâne separat. Panoul folosește
                # toate predicțiile pe 6h pentru o fereastră de 168 de ore.
                self.directie_calc = directie_6h(self.store, int(now), int(bar_ms))
            except Exception as ex:  # noqa: BLE001
                self.directie_calc = {"stare": f"eroare: {str(ex)[:80]}"}
            last = ens.head(300)
            # rata brută (pentru compatibilitate internă); panoul afișează numai `directie` (pe momente, 7 zile)
            self.hit_rate = self.directie_calc.get("directie_pct") if self.directie_calc.get("stare") == "ok" else \
                float((np.sign(last["expected"]) == np.sign(last["realized"])).mean())
        # detectorul Page-Hinkley: crește constant rata de greșeli a ansamblului? -> piața s-a schimbat
        en = new[(new["voice"] == "ansamblu") & (new["signal"].abs() > 0.1)]
        if not en.empty:
            err = en.assign(e=(np.sign(en["signal"]) != np.sign(en["realized"])).astype(float)).groupby("ts")["e"].mean()
            for e in err.values:
                ph = self.ph
                ph["n"] += 1
                ph["mean"] += (e - ph["mean"]) / ph["n"]
                ph["m"] += e - ph["mean"] - PH_DELTA
                ph["M"] = min(ph["M"], ph["m"])
                if ph["n"] > 48 and ph["m"] - ph["M"] > PH_LAMBDA:
                    self.struggling = True
        self._save()

    def masoara_amanate(self):
        """Măsurătorile păstrate de `learn_from_outcomes(amana=True)`, în ordinea lor. Fiecare bloc își tratează singur erorile."""
        de_facut, self._amanate = getattr(self, "_amanate", []), []
        for f in de_facut:
            f()

    def compara_umbra(self, now_ms: int, zile: int = 7) -> dict:
        """Ansamblul de acum vs umbra „rang”, pe aceleași bare verificate: IC = corelația de rang dintre semnal și
        mișcarea reală pe 6 ore între piețele aceleiași bare (cât de bine alege piețele), media pe bare; plus cât de
        des a nimerit direcția (|semnal| > 0,1)."""
        p = self.store.df("SELECT ts, symbol, voice, signal, realized FROM predictions WHERE evaluated=1 "
                          "AND realized IS NOT NULL AND voice IN ('ansamblu', ?) AND ts >= ? ORDER BY id",
                          (VOCE_RANG, int(now_ms) - zile * 86_400_000))
        p = p.drop_duplicates(["ts", "symbol", "voice"], keep="first")
        out = {}
        for v, g in p.groupby("voice"):
            ics = [x["signal"].rank().corr(x["realized"].rank()) for _, x in g.groupby("ts")
                   if len(x) >= MIN_RANG and x["signal"].nunique() > 1 and x["realized"].nunique() > 1]
            ics = [x for x in ics if x == x]
            h = g[(g["signal"].abs() > 0.1) & (g["realized"] != 0)]  # piață fără tranzacții: fără verdict
            out["acum" if v == "ansamblu" else "rang"] = {
                "bare": len(ics), "ic": round(float(np.mean(ics)), 4) if ics else None,
                "nimerit_pct": round(100 * float((np.sign(h["signal"]) == np.sign(h["realized"])).mean()), 1) if len(h) else None}
        return out

    def _weights_from_scores(self, regime, current: dict) -> dict:
        raw = {v: math.exp(-ETA * (self.S.get((v, regime), 0.25) - 0.25)) for v in VOCI}
        tot = sum(raw.values())
        target = {v: 0.9 * raw[v] / tot + 0.1 / len(VOCI) for v in VOCI}  # 10% ponderi egale: nimeni nu dispare
        w = {v: current.get(v, 1 / len(VOCI)) + float(np.clip(target[v] - current.get(v, 1 / len(VOCI)), -0.05, 0.05))
             for v in VOCI}  # cel mult 5 puncte procentuale pe actualizare
        tot = sum(w.values())
        return {v: x / tot for v, x in w.items()}

    def status(self, regime=None) -> dict:
        m = self.store.df("SELECT version, ts, status, auc, sharpe, dsr, trials, n_rows, note FROM models "
                          "ORDER BY version DESC LIMIT 5")
        m["eticheta"] = [eticheta_model(r.status, r.dsr, r.note, bool(self.validated) if r.version == self.version else None)
                         for r in m.itertuples(index=False)]
        return {"versiune": self.version, "validat": self.validated,
                "eticheta": eticheta_model("campion", validat=bool(self.validated)),
                "ponderi": {k: round(v, 3) for k, v in self.current_weights(regime).items()},
                "calibrare_marime": round(self.calib, 3), "rata_reusita": self.hit_rate, "directie_calculata": getattr(self, "directie_calc", {}), "in_dificultate": self.struggling,
                "situatie_noua_pct": round(self.ood_now * 100), "experti": self.report,
                "umbra_rang": {"kappa": {n: round(float(self.kappa.get(n, KAPPA_IMPLICIT[n])), 3) for n in RANG_EXPERTI},
                               "comparatie_7_zile": self.umbra},
                "fara_verdict": self.fara_verdict, "frontiera": self.frontiera, "frontiera_oof": self.studiu_oof,
                "reluare_decizie": self.reluare,
                "pe_mijloc_live": self.mijloc_live,
                "directie_voci": self.directie,
                "context_voci": {**(self.context_voci or {}), "poarta": self.context_poarta},
                "retea_invatare": self.retea_poarta,
                "tranzactii_minte": getattr(self, "u8", {}),
                "fara_vot_orar": {v: {"pondere_invatata": round(float(self.weights.get(v, 0.0)), 3),
                                      "motiv": "orizont 5 zile, AUC 0,505 pe ani nevăzuți; rămâne în umbră și pentru stres"}
                                  for v in FARA_VOT_ORAR},
                "ultima_antrenare": int(self.last_train), "modele": m.to_dict("records"), "test_istoric": self.backtest}



def directie_6h(store, now, bar_ms):
    H=3_600_000
    if bar_ms!=H:
        return {"stare":"necesită bare orare"}
    end=now-6*H
    q=store.df("""SELECT id,ts,symbol,expected,realized FROM predictions
        WHERE evaluated=1 AND voice='ansamblu' AND horizon=6 AND ts>? AND ts<=?
        ORDER BY id""",(end-168*H,end))
    q=q.drop_duplicates(["ts","symbol"],keep="first").dropna(subset=["expected","realized"])
    active=q[q.expected!=0]
    out=directie_calculata(active[active.realized!=0])
    out.update(orizont_ore=6,ore_posibile=168,neschimbate=int((active.realized==0).sum()),
               fara_semnal=int((q.expected==0).sum()),pana_la_bara=end)
    return out


def directie_calculata(ens, zile: int = 7) -> dict:
    """Direcția calculată corect de ansamblu pe ultimele `zile`: media pe momente (fiecare bară cântărește la fel), direcția pieței
    (mediana prezisă vs mediana realizată) și alegerea relativă (activul față de mediana momentului), cu numărul de momente
    observate și intervalul 95% pe zile (bootstrap). Sub 24 de momente: insuficient, fără procent."""
    import numpy as _np
    H = 3_600_000
    d = ens.dropna(subset=["expected", "realized"])
    if d.empty:
        return {"stare": "fără date"}
    d = d[d["ts"] > int(d["ts"].max()) - zile * 24 * H]
    d = d.assign(ok=(_np.sign(d["expected"]) == _np.sign(d["realized"])).astype(float))
    pb = d.groupby("ts").agg(acc=("ok", "mean"), e_med=("expected", "median"), r_med=("realized", "median"))
    o = {"zile": round((int(pb.index.max()) - int(pb.index.min())) / (24 * H) + 1 / 24, 1) if len(pb) else 0,
         "momente": int(len(pb)), "predictii": int(len(d))}
    if len(pb) < 24:
        o["stare"] = "insuficient (sub 24 de momente)"
        return o
    x = d.join(pb[["e_med", "r_med"]], on="ts")
    x = x[(x["expected"] != x["e_med"]) & (x["realized"] != x["r_med"])]
    o["directie_pct"] = round(float(pb["acc"].mean()), 4)
    o["piata_pct"] = round(float((_np.sign(pb["e_med"]) == _np.sign(pb["r_med"])).mean()), 4)
    potrivire = _np.sign(x["expected"] - x["e_med"]) == _np.sign(x["realized"] - x["r_med"])
    o["alegere_pct"] = round(float(potrivire.groupby(x["ts"]).mean().mean()),4) if len(x) else None
    z = pb["acc"].groupby(pb.index // (24 * H)).mean().to_numpy()
    if len(z) >= 3:
        rng = _np.random.default_rng(14)
        m = z[rng.integers(len(z), size=(2000, len(z)))].mean(axis=1)
        o["interval_95"] = [round(float(v), 4) for v in _np.percentile(m, [2.5, 97.5])]
    o["stare"] = "ok"
    return o



FEREASTRA_COADA_MS = 14 * 86_400_000
ASTEPTARE_BARA_MS = 12 * 3_600_000


def coada_invatare(store, now: int, last_eval_id: int = 0):
    """Predicțiile evaluate încă neînvățate (orice ordine a evaluării), în ordine cronologică, marcate imediat ca învățate.
    Prima rulare: ID-urile ≤ last_eval_id din fereastră sunt considerate deja învățate (fără reînvățare dublă)."""
    nou = not store.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name='brain_invatate'")
    store.execute("CREATE TABLE IF NOT EXISTS brain_invatate (id INTEGER PRIMARY KEY, ts_invatat INTEGER)")
    lim = int(now) - FEREASTRA_COADA_MS
    if nou and last_eval_id:
        store.execute("INSERT OR IGNORE INTO brain_invatate SELECT id, ? FROM predictions WHERE evaluated=1 AND id <= ? AND ts >= ?",
                      (int(now), int(last_eval_id), lim))
    df = store.df("SELECT p.id, p.ts, p.symbol, p.voice, p.horizon, p.signal, p.expected, p.realized, p.regime FROM predictions p "
                  "WHERE p.evaluated=1 AND p.ts >= ? AND NOT EXISTS (SELECT 1 FROM brain_invatate b WHERE b.id = p.id) "
                  # bara se învață întreagă (o actualizare per bară, ca în reluarea cronologică); după 12 h nu se mai așteaptă
                  "AND (p.ts < ? OR NOT EXISTS (SELECT 1 FROM predictions q WHERE q.ts = p.ts AND q.evaluated = 0)) ORDER BY p.ts, p.id",
                  (lim, int(now) - ASTEPTARE_BARA_MS))
    if not df.empty:
        store.executemany("INSERT OR IGNORE INTO brain_invatate VALUES (?, ?)", [(int(i), int(now)) for i in df["id"]])
    store.execute("DELETE FROM brain_invatate WHERE id IN (SELECT id FROM brain_invatate WHERE ts_invatat < ? LIMIT 50000)",
                  (int(now) - 2 * FEREASTRA_COADA_MS,))
    return df
