"""Laboratorul: învățare continuă pe date care vin în timp real (deci nevăzute la antrenare).

1. Poziții de studiu: pe fiecare piață unde AI-ul are o părere, deschide o poziție virtuală (fără bani, fără limită de
   risc) și o urmărește cu regulile reale de ieșire. Sute pe zi: AI-ul vede ce s-ar fi întâmplat cu fiecare semnal.
2. Strategii: fiecare strategie e un cont virtual separat cu altă variantă a regulilor (prag, ținere, stop, acoperire...).
   „Producție” urmează exact setările aplicației. În fiecare zi intră o strategie nouă și rămâne în studiu permanent.
3. Promovare: la 30 de zile doar triere (100 de tranzacții, t ≥ 2,5 față de producție, fără scădere mai mare). O
   strategie triată devine noile setări ale aplicației numai dacă trece și validarea statistică (`validare.py`): Holm sau
   SPA Hansen pe toată familia (bootstrap staționar, blocuri de 5 zile), limita inferioară 95% a câștigului zilnic net
   peste zero și DSR ≥ 0,95 cu toate încercările din registru. Pragurile de risc ale tale (risc/tranzacție, stopuri) nu
   se schimbă niciodată din laborator.
4. Experimentele din protocol (D1, D2, D3, D4, D5, D10...): „tipuri de strategie”, fiecare cu cont virtual propriu de 10.000 USD, același
   flux și același model de execuție, pornite toate odată, cu un control înghețat și un control aleator. Nu se promovează
   automat: verdictul lor trece prin validarea statistică (Holm/SPA, DSR cu toate încercările).
Totul se calculează pe bara care tocmai s-a închis (maxim/minim/închidere), cu costuri reale: comision, alunecare, spread,
finanțare."""
import json
import math
import random
import sqlite3
import threading
from contextlib import closing
import time
import uuid

import numpy as np
import pandas as pd

from . import experiment_invatare
from . import experiment_levier
from . import experiment_scenarii
from . import validare
from . import validare_oportunitati
from . import validare_examen
from . import validare_cotatii
from . import validare_companie
from . import validare_registru
from . import validare_atributie
from . import validare_n3
from . import validare_n3c
from . import validare_urmeaza
from .config import DATA_DIR
from .risk import stop_distance

FEE, SLIP = 0.0005, 0.0003
# [LAB] Umbra „execuție la mijloc” (protocol: umplere la mijlocul cotației ± jumătate de spread; propunerea [AI] 14:12):
# fiecare tranzacție a unui braț e recalculată, pereche, cu intrarea și ieșirea la mijlocul (bid+ask)/2 de la bară în
# loc de ultima tranzacție. Banii brațului nu se schimbă. Un mijloc la peste 5% de închidere = cotație greșită, lipsă.
MIJ_MAX = 0.05
H = 3_600_000
START_EQ = 10000.0
MAX_STRATEGII = 60

# parametrii pe care laboratorul îi poate varia (și promova) — corespund setărilor aplicației
PARAM_SETARI = {"prag": "prag_semnal", "consens": "consens_min", "cost_x": "cost_x", "tinere": "tinere_max_bare",
                "stop_mult": "stop_mult", "urmarire_k": "urmarire_k", "acoperire": "acoperire_btc"}
LIMITE = {"prag": (0.15, 0.6), "consens": (1, 6), "cost_x": (1.0, 4.0), "tinere": (6, 72), "stop_mult": (0.6, 2.5),
          "urmarire_k": (0.75, 3.0)}

# ---------- experimentele din protocol (D „Protocol comun”): tipuri de strategie, nu doar variante de parametri ----------
# „inghetat”: parametrii de strategie ai producției se copiază o singură dată, la înregistrare (control înghețat).
# „iesire_fixa”: stop inițial + ieșire la `tinere` bare, fără urmărire și fără ieșire la inversare (D1).
# „tip: relativ” (D2): la 00/06/12/18 UTC, primele 40 de altcoins după mediana volumului USD pe 14 zile (minim 14 zile de
# istoric), 2 LONG + 2 SHORT din ranguri distincte, greutate invers volatilității, brut țintit 1× (scalat în jos de riscul
# pe tranzacție și de bugetul zilei), acoperire BTC (beta țintă 0) ca restul laboratorului; la rebalansare se execută doar
# schimbarea țintei (un simbol rămas în țintă nu se închide și redeschide).
SEED_ALEATOR = 20261207
ORE_REBALANSARE = (0, 6, 12, 18)
ALT_EXCLUSE = {"BTC", "XBT", "USDT", "USDC", "DAI", "USDE", "PYUSD", "FDUSD", "TUSD", "PAXG", "XAUT", "XCU",
               "BRENTOIL", "WTIOIL", "OPENAIX", "SPCXX"}
EXPERIMENTE = [
    ("exp_d1_control", "D1 control înghețat: acoperire da, ieșire actuală", {"inghetat": True}),
    ("exp_d1_n_act", "D1: fără acoperire, ieșire actuală", {"inghetat": True, "acoperire": False}),
    ("exp_d1_h_24", "D1: acoperire da, ieșire fixă 24 h", {"inghetat": True, "iesire_fixa": True, "tinere": 24}),
    ("exp_d1_n_24", "D1: fără acoperire, ieșire fixă 24 h",
     {"inghetat": True, "acoperire": False, "iesire_fixa": True, "tinere": 24}),
    ("exp_d2_b04_rez", "D2 comparator B04 rezidual (24 h, skip 1, beta 336 h)", {"tip": "relativ", "rang": "b04_rez"}),
    ("exp_d2_b04_brut", "D2: B04 brut (24 h, skip 1)", {"tip": "relativ", "rang": "b04_brut"}),
    ("exp_d2_rang_ai", "D2: rangul AI (semnal_rang)", {"tip": "relativ", "rang": "rang_ai"}),
    ("exp_d2_b05", "D2: reversia șocului rezidual 3 h (B05)", {"tip": "relativ", "rang": "b05"}),
    ("exp_d2_aleator", "D2 control aleator (seed 20261207)", {"tip": "relativ", "rang": "aleator"}),
    # D4 (B06): același coș 2+2 ca D2, rangul B04 rezidual scalat în [-1, 1] plus un supliment de ±1 (protocol, D4).
    # Comparatorul „aceeași bază de preț fără supliment” este brațul exp_d2_b04_rez (aceleași ore, univers, execuție).
    ("exp_d4_fund", "D4 ablație: B04 rezidual + funding singur (z_f > 1,5 → SHORT, < -1,5 → LONG)",
     {"tip": "relativ", "rang": "d4_fund"}),
    ("exp_d4_fund_baza", "D4: B04 rezidual + funding și bază (z_f > 1,5, z_b > 1, Δb 3 h < 0; simetric LONG)",
     {"tip": "relativ", "rang": "d4_fund_baza"}),
    # D5 (B07): același coș ca D2 B04 rezidual; la ORICE oră, un SHORT după salt eșuat înlocuiește shortul cel mai slab
    # din coș (cel mai puțin negativ în clasament), cu același risc, ținut 6 h sau până la stop; maximum un eveniment pe
    # simbol în 24 h. Comparatorul pereche: shortul înlocuit, pe aceeași fereastră; pentru tot brațul: exp_d2_b04_rez.
    ("exp_d5_b07", "D5: B04 rezidual + SHORT după salt eșuat (B07: salt 3 h > 2σ√3, z volum > 2, ΔOI 3 h > 0, "
                   "închidere sub minimul barei saltului; 6 h)", {"tip": "relativ", "rang": "b04_rez", "d5": "b07"}),
    ("exp_d5_salt", "D5 ablație: același salt fără confirmare (SHORT la închiderea saltului; 6 h)",
     {"tip": "relativ", "rang": "b04_rez", "d5": "salt"}),
    # D10 (B19): aceleași semnale și stopuri (coșul D2 B04 rezidual, stopul comun); diferă doar mărimea.
    # „stop”: N = ρ·E / (distanța stopului + costul ieșirii + gap), ρ = riscul pe tranzacție al laboratorului (0,5%).
    # „stop_vol”: aceeași mărime, apoi scalată cu min(1; 0,5% / σ_p zilnic), σ_p din covarianța EWMA a randamentelor
    # orare (timp de înjumătățire 72 h, ×24), cu acoperirea BTC inclusă. Ambele: brut ≤ 2× (cu acoperirea) și risc pe
    # grup corelat 0,5% (complete linkage, ρ ≥ 0,70 pe 336 h, același sens). Comparatorul: brațul pereche.
    ("exp_d10_stop", "D10 control: coșul B04 rezidual, mărime după stop (plafon 0,5%, cu cost și gap), brut ≤ 2×, "
                     "risc pe grup corelat 0,5%", {"tip": "relativ", "rang": "b04_rez", "marime": "stop"}),
    ("exp_d10_vol", "D10: aceeași mărime după stop, apoi scalată la volatilitatea portofoliului 0,5%/zi "
                    "(EWMA 72 h)", {"tip": "relativ", "rang": "b04_rez", "marime": "stop_vol"}),
    # D3 (B03): același coș ca D2 B04 rezidual; acoperirea BTC țintește beta +0,15 în bull, −0,15 în bear și 0 în
    # mixt/stres (regimul B03 pe fereastra dată), în loc de beta 0. Controlul beta zero: exp_d2_b04_rez. Fereastra
    # principală e 72 h; 48 h și 120 h sunt sensibilitatea cerută de B03 („compară ferestre 48, 72, 120 h”).
    ("exp_d3_72", "D3: coșul B04 rezidual + beta țintă +0,15 bull / −0,15 bear / 0 mixt și stres (B03, 72 h)",
     {"tip": "relativ", "rang": "b04_rez", "d3": 72}),
    ("exp_d3_48", "D3 sensibilitate: același overlay de regim, fereastra 48 h", {"tip": "relativ", "rang": "b04_rez", "d3": 48}),
    ("exp_d3_120", "D3 sensibilitate: același overlay de regim, fereastra 120 h",
     {"tip": "relativ", "rang": "b04_rez", "d3": 120}),
    # U3 (P-URGENT, Cosmin 8.12): variante live ale regulii de INTRARE, pe fluxul producției (D1: parametrii de azi
    # înghețați, acoperire BTC, același model de execuție, umbra la mijloc). Controlul: exp_u3_aleator2, aceeași
    # frecvență (2/bară), aceleași piețe lichide, latura la întâmplare. Comparația se face în pb pe tranzacție (independent
    # de mărime), pe închidere și pe mijlocul cotației, la număr comparabil de tranzacții (raportul „u3” din clasament).
    ("exp_u3_activ5", "U3: Activitate minimă 5/zi (regula producției; când nimic nu trece, cea mai bună E_net, "
                      "LONG/SHORT alternat, pas 4 h, ieșire la stop sau 6 h)",
     {"inghetat": True, "intrare": "activ", "activ_tinta": 5, "activ_pas": 4, "activ_risc": 1.0}),
    ("exp_u3_u1", "U3: ca producția de acum (U1 „învățare”: 8/zi, pas 3 h, 25% din risc, ieșire la stop sau 6 h)",
     {"inghetat": True, "intrare": "activ", "activ_tinta": 8, "activ_pas": 3, "activ_risc": 0.25}),
    ("exp_u3_prag018", "U3: Prag 0,18 + ordine E_net (consens și costuri ca producția)",
     {"inghetat": True, "prag": 0.18, "ordine": "e_net"}),
    ("exp_u3_top2", "U3: Top 2/bară după E_net (spread < 1%, volum ≥ 250k USD, fără prag), ieșire la stop sau 6 h",
     {"inghetat": True, "intrare": "top", "top_k": 2, "top_risc": 0.25, "tinere": 6, "iesire_fixa": True}),
    ("exp_u3_aleator2", "U3 control aleator: 2/bară din aceleași piețe lichide, latura la întâmplare, ieșire la stop sau 6 h",
     {"inghetat": True, "intrare": "aleator", "top_k": 2, "top_risc": 0.25, "tinere": 6, "iesire_fixa": True}),
    # M8 (mandatul „Generația următoare”, 9.12): conturi virtuale conduse de rețelele neuronale, pe același flux și
    # același model de execuție ca D2 (coș 2 LONG + 2 SHORT din universul de 40 de altcoins, greutate invers
    # volatilității, acoperire BTC, umbra la mijloc). Rețeaua orară prezice 6 h față de piață: rebalansare la
    # 00/06/12/18 UTC, deci controlul aleator și comparatorul simplu sunt brațele D2 existente (aceleași ore, univers,
    # execuție). Rețeaua la minut prezice 60 de minute: rebalansare în fiecare oră, pe piețele ei (universul D2 ∩ cele
    # ~60 de piețe ale rețelei la minut), cu control aleator și comparator B04 rezidual pe ACELEAȘI piețe și ore.
    # Prezicerea: cea mai nouă, încheiată înainte de decizie (rețeaua orară: bara ts sau cele 2 dinainte; la minut:
    # bara de 5 minute încheiată cel târziu la închiderea barei, din ultimele 30 de minute). Fără prezicere pentru coș:
    # rebalansarea se sare (pozițiile rămân; plasa de 12 h le închide), nu se alege la întâmplare.
    ("exp_m8_retea_ora", "M8: rețeaua orară (prezice 6 h față de piață), 2 LONG + 2 SHORT la 00/06/12/18 UTC; "
                         "control: D2 aleator, comparator: D2 B04 rezidual", {"tip": "relativ", "rang": "retea_ora"}),
    ("exp_m8_retea_minut", "M8: rețeaua la minut (prezice 60 min), 2 LONG + 2 SHORT, rebalansare în fiecare oră, pe "
                           "piețele rețelei", {"tip": "relativ", "rang": "retea_minut", "ore": "toate", "univ": "1m"}),
    ("exp_m8_aleator_1h", "M8 control aleator: aceleași piețe și ore ca rețeaua la minut, 2 + 2 la întâmplare",
     {"tip": "relativ", "rang": "aleator_1m", "ore": "toate", "univ": "1m"}),
    ("exp_m8_b04_1h", "M8 comparator simplu: B04 rezidual (24 h, skip 1) pe aceleași piețe și ore ca rețeaua la minut",
     {"tip": "relativ", "rang": "b04_rez", "ore": "toate", "univ": "1m"}),
    # M12 (b) [LAB] (Cosmin 10.12 08:28; propunerea [AI] 10.12 09:30): rețeaua de levier cu cont propriu. Brațele
    # „oglindă” copiază intrările și ieșirile brațului „productie” (aceeași piață, bară, latură, preț, stop, motiv de
    # ieșire); diferă doar mărimea: × m al rețelei de levier (modelul salvat, doar date de dinainte de bară), × 1, × m
    # tras din multiplicatoarele aceleiași bare. Vezi `experiment_levier.py`.
    ("exp_m12_levier", "M12: rețeaua de levier — intrările producției, mărimea × m (Kelly 0,25, 0–3; m = 0 → sărită)",
     {"tip": "oglinda", "sursa": "productie", "marime": "levier"}),
    ("exp_m12_fix", "M12 control: aceleași intrări ca producția, mărimea × 1",
     {"tip": "oglinda", "sursa": "productie", "marime": "fix"}),
    ("exp_m12_aleator", "M12 control aleator: aceleași intrări, m tras din multiplicatoarele aceleiași bare",
     {"tip": "oglinda", "sursa": "productie", "marime": "aleator"}),
    # [LAB] rularea 24 (propunerea [AI] 10.12 16:57, CERCETARE.md rularea 33): intrarea de învățare U1, două brațe și un
    # control pornite odată, cu aceiași parametri înghețați și aceeași regulă U1; diferă un singur lucru (vezi
    # `experiment_invatare.py`). A: latura flexibilă când primul loc E_net pe latura cerută e ocupat. B: prelungirea
    # intrării de învățare cât piața e în top-5 E_net pe latura ei.
    ("exp_u3_inv_ctl", "U3 învățare, control: U1 ca producția (24/zi, pas 1 h, 25% din risc, ieșire la stop sau 6 h), "
                       "pornit odată cu A și B", {"inghetat": True, "inv_regula": "control"}),
    ("exp_u3_inv_flex", "U3 învățare A: latura flexibilă (primul loc E_net pe latura cerută ocupat, primul loc pe "
                        "cealaltă liber → cealaltă latură; echilibru LONG/SHORT ±2 în 24 h)",
     {"inghetat": True, "inv_regula": "flex"}),
    ("exp_u3_inv_prel", "U3 învățare B: prelungire — la 6 h intrarea rămâne încă 6 h dacă piața e în top-5 E_net pe "
                        "latura ei (cel mult ținerea maximă)", {"inghetat": True, "inv_regula": "prel"}),
]
GRUP_EXPERIMENT = {"d1": "D1", "d2": "D2", "d3": "D3", "d4": "D4", "d5": "D5", "d10": "D10", "u3": "U3", "m8": "M8",
                   "m12": "M12"}
# M8: ferestrele prezicerilor (fără viitor) și perechile de comparație ale raportului (brațul → control, comparator)
M8_FER_ORA = 2 * H                 # rețeaua orară: cea mai nouă prezicere cu ts' în [ts − 2 h, ts]
M8_FER_MIN, M8_BARA_MIN = 30 * 60_000, 300_000   # la minut: bara de 5 min încheiată ≤ ts + 1 h, din ultimele 30 min
M8_PERECHI = {"exp_m8_retea_ora": ("exp_d2_aleator", "exp_d2_b04_rez"),
              "exp_m8_retea_minut": ("exp_m8_aleator_1h", "exp_m8_b04_1h"),
              "exp_m8_b04_1h": ("exp_m8_aleator_1h", None)}
# U3: piețele lichide pentru intrările fără prag (ca `engine._intrare_invatare`): spread < 1%, volum 24 h ≥ 250k USD
# (din cotațiile Kraken), piață activă (cele inactive sunt scoase înainte de laborator), E_net cunoscut, nu BTC.
U3_SPREAD_MAX, U3_VOLUM_MIN, U3_TINERE = 0.01, 250_000.0, 6
# [LAB] rularea 15: intrările de învățare ale producției (U1, `engine._intrare_invatare`) și în brațele de pe fluxul
# producției. Producția deschide o intrare de învățare când nicio candidată nu trece pragul (după consens și costuri):
# cel mult 24 în 24 h (toate intrările), cel mult una pe oră, pe latura cu mai puține intrări de învățare în 24 h, piața
# lichidă cu E_net maxim pe acea latură, 25% din risc, ieșire la stop sau după 6 h. Brațul „producție”, variantele de
# parametri și celulele D1 așteptau doar intrările peste prag, care n-au mai venit din 7.12: 10 din 32 de brațe aveau
# 0 tranzacții. Acum fac ce ar face producția cu setările lor; celulele D1 cu „ieșire fixă 24 h” țin intrarea 24 h,
# deci D1 (acoperire × ieșire) se măsoară pe aceleași intrări U1. Brațele U3 cu regula lor proprie („intrare”) și
# brațele relative (D2–D5, D10, M8) nu se schimbă. Constantele = cele din engine.py (verificat în test_lab_13).
U1_TINTA_ZI, U1_PAS_ORE, U1_RISC = 24, 1, 0.25


def _cu_u1(P: dict) -> bool:
    """Brațele pe fluxul producției: nici relative, nici cu o regulă de intrare proprie (U3), fără „u1: False”."""
    return P.get("tip") not in ("relativ", "oglinda") and not P.get("intrare") and P.get("u1", True) is not False
CONTROL_U3 = "exp_u3_aleator2"
# D3 (B03): T_B = r_BTC(F) / (σ_B·√F), σ_B orar pe 168 h; lărgimea = proporția din universul de 40 de altcoins cu prețul
# peste EMA(F). Bull: T_B > 1 și lărgime > 0,60; bear: T_B < −1 și lărgime < 0,40; altfel mixt. Stres: volatilitatea BTC
# pe 24 h (sau spreadul median al universului, când există 30 de zile de cotații) peste percentila 90 din cele 60 de zile
# anterioare. Intrare/ieșire după două bare consecutive; stresul se activează imediat. Beta țintă ±0,15 / 0.
D3_BETA, D3_SIG, D3_P_W, D3_P_MIN, D3_FERESTRE = 0.15, 168, 1440, 720, (48, 72, 120)
REGIMURI = {1: "bull", -1: "bear", 0: "mixt", 2: "stres"}
# D10 (B19 și „Portofoliu, hedge și limite de cont”): parametrii înghețați din protocol
D10_VOL_TINTA, D10_HL, D10_GAP, D10_BRUT, D10_RISC_GRUP, D10_RHO = 0.005, 72, 0.001, 2.0, 0.005, 0.70
# B06: z robust pe 168 h (mediana și MAD din trecut, fereastra se termină la t-1), minimum 120 de valori; MAD 0 = lipsă
Z_FUND, Z_BAZA, MIN_Z = 1.5, 1.0, 120
# B07 (D5): pragurile înghețate din protocol; OI din `inregistrari` (instantaneul de la închiderea fiecărei bare).
# Fără OI pentru simbol, condiția nu e îndeplinită (D5_CERE_OI); spreadul de acum sub percentila 75 proprie (168 h).
D5_SALT, D5_ZVOL, D5_TINERE, D5_CERE_OI = 2.0, 2.0, 6, True
CONTROL_ALEATOR = "exp_d2_aleator"


def _alt(sym: str) -> bool:
    return str(sym).split("/")[0].upper() not in ALT_EXCLUSE


def _m8_r(x, nd=1):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, nd) if math.isfinite(x) else None


def m8_stat(g: pd.DataFrame) -> dict:
    """M8: tranzacțiile închise ale unui braț (coloanele side, pb) → număr, pb mediu, LONG și SHORT separat, % pe plus."""
    pb = pd.to_numeric(g["pb"], errors="coerce") if len(g) else pd.Series(dtype=float)
    ok = pb.notna()
    pb, sd = pb[ok], g["side"][ok] if len(g) else pd.Series(dtype=float)
    lo, sh = pb[sd > 0], pb[sd < 0]
    return {"n": int(len(pb)), "pb": _m8_r(pb.mean()) if len(pb) else None,
            "plus_pct": _m8_r(100.0 * float((pb > 0).mean())) if len(pb) else None,
            "long_n": int(len(lo)), "long_pb": _m8_r(lo.mean()) if len(lo) else None,
            "short_n": int(len(sh)), "short_pb": _m8_r(sh.mean()) if len(sh) else None}


def m8_fata(a, c, seed: int = SEED_ALEATOR):
    """M8: brațul față de control, în pb pe tranzacție: diferența mediilor, t Welch (tranzacțiile aceluiași coș nu sunt
    independente: t e orientativ) și percentila mediei brațului între mediile controlului la ACELAȘI număr de tranzacții
    (bootstrap din tranzacțiile controlului, sămânță fixă). Prea puține tranzacții (brațul < 2, controlul < 10): None."""
    a = np.asarray(a, dtype=float); a = a[np.isfinite(a)]
    c = np.asarray(c, dtype=float); c = c[np.isfinite(c)]
    if len(a) < 2 or len(c) < 10:
        return None
    dif = float(a.mean() - c.mean())
    se = math.sqrt(float(a.var(ddof=1)) / len(a) + float(c.var(ddof=1)) / len(c))
    reps = int(max(200, min(2000, 2_000_000 // len(a))))
    sim = np.random.default_rng(seed).choice(c, size=(reps, len(a)), replace=True).mean(axis=1)
    return {"dif_pb": _m8_r(dif), "t": _m8_r(dif / se, 2) if se > 0 else None,
            "percentila": _m8_r(100.0 * float((sim < a.mean()).mean()))}


def _z_robust(now: pd.Series, hist: pd.DataFrame, min_obs: int = MIN_Z) -> pd.Series:
    """z_W(x) = (x - mediana trecută) / (1,4826·MAD trecut + 1e-8), limitat la [-5, 5] (protocol, „Notație”).
    `hist` se termină la t-1. Sub `min_obs` valori sau fără variație (MAD 0): lipsă, deci fără supliment."""
    med = hist.median()
    mad = (hist - med).abs().median()
    z = (now - med) / (1.4826 * mad + 1e-8)
    z = z.where((hist.notna().sum() >= min_obs) & (mad > 0))
    return z.clip(-5, 5)


def _scor(rang: pd.Series, sym: str) -> float:
    """Scorul simbolului în clasamentul brațului; necunoscut = +inf (shortul fără rang e primul înlocuit în D5)."""
    v = rang.get(sym) if len(rang) else None
    return float(v) if v is not None and v == v else float("inf")


def _cov_ewma(lr: pd.DataFrame, hl: float = D10_HL) -> pd.DataFrame:
    """Covarianța EWMA a randamentelor orare (medie zero), ponderi 0,5^(vârstă/hl) normalizate pe fereastra dată.
    Ultimul rând e cel mai recent; o valoare lipsă contează ca randament zero."""
    x = lr.fillna(0.0).to_numpy(float)
    n = len(x)
    if n == 0:
        return pd.DataFrame(index=lr.columns, columns=lr.columns, dtype=float)
    w = 0.5 ** (np.arange(n)[::-1] / float(hl))
    w = w / w.sum()
    return pd.DataFrame((x * w[:, None]).T @ x, index=lr.columns, columns=lr.columns)


def _grupuri(lr: pd.DataFrame, rho: float = D10_RHO) -> pd.Series:
    """Grupurile corelate (protocol: corelații orare pe 336 h, complete linkage la ρ ≥ 0,70): în același grup orice
    pereche are ρ ≥ 0,70. Un simbol fără destule date e un grup singur."""
    cols = list(lr.columns)
    if len(cols) < 2:
        return pd.Series(range(len(cols)), index=cols, dtype=int)
    c = lr.corr(min_periods=100).reindex(index=cols, columns=cols)
    d = np.array((1.0 - c.fillna(0.0).clip(-1, 1)).to_numpy(float), dtype=float)  # copie scriibilă (pandas 3)
    np.fill_diagonal(d, 0.0)
    d = (d + d.T) / 2
    from scipy.cluster.hierarchy import fcluster, linkage
    from scipy.spatial.distance import squareform
    lab = fcluster(linkage(squareform(d, checks=False), method="complete"), t=1.0 - rho, criterion="distance")
    return pd.Series(lab.astype(int), index=cols)


def regim_b03(btc: pd.Series, alt: pd.DataFrame, fer: int = 72, spread_med: pd.Series = None) -> pd.DataFrame:
    """Regimul B03 pe fiecare bară a grilei (ultimul rând = bara t), numai din trecut. `btc`, `alt`: închideri orare pe
    aceeași grilă continuă; `spread_med` (opțional): spreadul median al universului la închiderea fiecărei bare.
    Coloane: tb, largime, v24, p90, stres, brut (1/-1/0), confirmat (după două bare la fel), regim (2 = stres)."""
    lb = np.log(btc).diff()
    sig = lb.rolling(D3_SIG, min_periods=int(D3_SIG * 0.7)).std()
    tb = np.log(btc / btc.shift(fer)) / (sig * math.sqrt(fer))
    ema = alt.ewm(span=fer, adjust=False, min_periods=fer).mean()
    valid = alt.notna() & ema.notna()
    br = ((alt > ema) & valid).sum(axis=1) / valid.sum(axis=1).replace(0, np.nan)
    v24 = lb.rolling(24, min_periods=20).std()
    p90 = v24.shift(1).rolling(D3_P_W, min_periods=D3_P_MIN).quantile(0.9)  # percentila doar din trecut (până la t-1)
    stres = (v24 > p90).fillna(False)
    if spread_med is not None and spread_med.notna().sum() >= D3_P_MIN:
        sp90 = spread_med.shift(1).rolling(D3_P_W, min_periods=D3_P_MIN).quantile(0.9)
        stres = stres | (spread_med > sp90).fillna(False)
    brut = pd.Series(np.where((tb > 1) & (br > 0.60), 1, np.where((tb < -1) & (br < 0.40), -1, 0)), index=btc.index)
    brut = brut.where(tb.notna() & br.notna(), 0).astype(int)
    conf, cur, prev = [], 0, None
    for r in brut.to_numpy():
        if prev is not None and r == prev:  # intră/iese numai după două bare consecutive cu același regim brut
            cur = int(r)
        conf.append(cur)
        prev = r
    conf = pd.Series(conf, index=btc.index, dtype=int)
    return pd.DataFrame({"tb": tb, "largime": br, "v24": v24, "p90": p90, "stres": stres.astype(bool), "brut": brut,
                         "confirmat": conf, "regim": conf.where(~stres.astype(bool), 2)})


def _scalat(x: pd.Series) -> pd.Series:
    """Rangul scalat în [-1, 1] (rang mediu la egalitate), ca suplimentul D4 de ±1 să aibă aceeași unitate."""
    r = x.rank(method="average")
    n = int(x.notna().sum())
    return 2 * (r - 1) / max(n - 1, 1) - 1


# ideile care intră câte una pe zi (după ce se termină, laboratorul generează singur variante ale celor mai bune)

def _new_id(prefix: str) -> str:
    """Id unic chiar dacă ceasul are rezoluție grosieră (pe Windows time_ns() poate repeta aceeași valoare)."""
    return f"{prefix}{time.time_ns()}{uuid.uuid4().hex[:8]}"

IDEI = [
    ("Prag 0,30", {"prag": 0.30}),
    ("Ținere 36 h", {"tinere": 36}),
    ("Fără acoperire BTC", {"acoperire": False}),
    ("Stop mai larg (x1,5)", {"stop_mult": 1.5}),
    ("Prag 0,25", {"prag": 0.25}),
    ("Urmărire strânsă (1,0)", {"urmarire_k": 1.0}),
    ("Ținere 12 h", {"tinere": 12}),
    ("Consens ≥ 4 voci", {"consens": 4}),
    ("Urmărire largă (2,5)", {"urmarire_k": 2.5}),
    ("Prag 0,40", {"prag": 0.40}),
    ("Costuri acoperite de 3x", {"cost_x": 3.0}),
    ("Ținere 48 h", {"tinere": 48}),
    ("Stop mai strâns (x0,75)", {"stop_mult": 0.75}),
    ("Turtles: ținere 72 h, urmărire 2,0", {"tinere": 72, "urmarire_k": 2.0}),
    ("Prag 0,30 + ținere 36 h", {"prag": 0.30, "tinere": 36}),
    ("Livermore: stop x1,5, urmărire 2,5", {"stop_mult": 1.5, "urmarire_k": 2.5}),
    ("Costuri 1,5x + prag 0,30", {"cost_x": 1.5, "prag": 0.30}),
    ("Consens ≥ 3 + prag 0,30", {"consens": 3, "prag": 0.30}),
    ("Ținere 24 h fără acoperire, stop x1,5", {"acoperire": False, "stop_mult": 1.5}),
    ("Prag 0,20 + consens ≥ 4", {"prag": 0.20, "consens": 4}),
]




def params_from_settings(s: dict) -> dict:
    return {"prag": float(s.get("prag_semnal", 0.35)), "consens": int(s.get("consens_min", 2)),
            "cost_x": float(s.get("cost_x", 2.0)), "tinere": int(s.get("tinere_max_bare", 24)),
            "stop_mult": float(s.get("stop_mult", 1.0)), "urmarire_k": float(s.get("urmarire_k", 1.5)),
            "acoperire": bool(s.get("acoperire_btc", True)), "max_poz": int(s.get("max_pozitii", 25)),
            "risc": float(s.get("risc_pe_tranzactie_pct", 1.0)) / 100.0 * 0.5,  # ca aplicația cât AI-ul nu e validat
            "levier": int(s.get("levier_global", 2)), "stop_zi": float(s.get("stop_zilnic_pct", 3.0)) / 100.0,
            "stop_total": float(s.get("stop_total_pct", 10.0)) / 100.0}


class Laborator:
    def __init__(self, store):
        self.store = store
        self._paza_validari = threading.Lock()
        self._validare_ceruta = None
        self._validare_activa = False
        self._p4_cerut, self._p4_activ = None, False
        self.file = DATA_DIR / "laborator.json"
        store.execute("""CREATE TABLE IF NOT EXISTS lab_strategii (id TEXT PRIMARY KEY, nume TEXT, params TEXT,
                         adaugat INTEGER, activ INTEGER DEFAULT 1, sursa TEXT)""")
        store.execute("""CREATE TABLE IF NOT EXISTS lab_tranzactii (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER,
                         t1 INTEGER, ret REAL, pnl REAL, motiv TEXT)""")
        store.execute("CREATE INDEX IF NOT EXISTS ix_lab_tr ON lab_tranzactii(strategie, t1)")
        store.execute("CREATE TABLE IF NOT EXISTS lab_capital (strategie TEXT, zi TEXT, equity REAL, PRIMARY KEY (strategie, zi))")
        store.execute("""CREATE TABLE IF NOT EXISTS studiu_pozitii (symbol TEXT, side INTEGER, t0 INTEGER, t1 INTEGER,
                         ret REAL, motiv TEXT, semnal REAL, consens REAL, vol24 REAL, atr_pct REAL, spread REAL, clasa TEXT,
                         regim REAL, ora REAL, miscare REAL, trend REAL, revenire REAL, relatii REAL, stiri REAL,
                         maestri REAL, ml REAL, kronos REAL, istoric REAL)""")
        store.execute("CREATE INDEX IF NOT EXISTS ix_studiu_t1 ON studiu_pozitii(t1)")
        # D4 (B06): baza perp–index la închiderea fiecărei bare (prețul perp la mijlocul cotației și indexul spot Kraken)
        store.execute("""CREATE TABLE IF NOT EXISTS lab_baza (ts INTEGER, symbol TEXT, perp REAL, idx REAL,
                         PRIMARY KEY (ts, symbol))""")
        # Umbra la mijloc: aceeași tranzacție, P&L cu umplerea la mijlocul cotației (doar raport, nu decide nimic)
        store.execute("""CREATE TABLE IF NOT EXISTS lab_mijloc (strategie TEXT, symbol TEXT, side INTEGER, t0 INTEGER,
                         t1 INTEGER, notional REAL, pnl REAL, pnl_mijloc REAL, motiv TEXT)""")
        self.state = {}
        self.last_bar = None
        self._exp_ok = False
        self._rank_cache = None
        self._erori = set()
        self._bar = None
        self._mids = {}  # mijlocul cotației (bid+ask)/2 la bara procesată, pe piață (umbra la mijloc)
        self._tick = {}  # U3: cotațiile barei (spread, volum 24 h) pentru filtrul de lichiditate al intrărilor fără prag
        self._cov = None  # D10: (ts, covarianța EWMA orară a universului + BTC)
        self._regim = None  # D3: (ts, {fereastră: {"regim", "tb", "largime", "stres"}})
        self._valid = (None, None)  # validarea: (bara, raport) — se recalculează o dată pe bară
        self._triere = []  # ultima triere de promovare: strategiile triate și verdictul validării
        self._scen = {}  # M3: ultimul pas al motorului de scenarii virtuale și raportul lui
        self._m8 = {}  # M8: raportul brațelor conduse de rețele (recalculat o dată pe bară)
        self._opp = {}  # prima măsurătoare a protocolului: oportunitățile pereche (recalculată o dată pe bară)
        self._inchise = {}  # M12 (b): ieșirile fiecărui braț la bara curentă {braț: {piață: (t0, preț, motiv)}}
        self._m12_bara = (None, {})  # M12 (b): (bara, {(piață, latură): m}) — multiplicatorii rețelei de levier
        self._m12 = {}  # M12 (b): raportul brațelor oglindă (recalculat o dată pe bară)
        self._cot = {}  # rularea 21: cotațiile Kraken orare (prospețime, ore salvate incomplet, scenarii atinse)
        self._ex2 = {}  # A3: examenul 2 al academiei (martori separați, sigiliu, costuri adverse), o dată pe bară
        self._k3 = {}   # K3: registrul încercărilor companiei, campion / candidat pe birou cu martori, raport semnat
        self._inv = {}  # rularea 24: brațele intrării de învățare (A latura flexibilă, B prelungirea) față de control
        self._m9 = {}   # rularea 25: registrul comun al tuturor încercărilor (N-ul din DSR), sincronizat la fiecare bară
        self._p4 = {}   # rularea 26: P4 (mandatul 04 §5) atribuția g1 / martor / cost-funding / cash / aleator la capital identic
        self._n3 = {}   # rularea 28: N3 (mandatul 03 §2.1 / 04 §1) E07/E01/E03: sesiunea și costul execuției, ctl-1 față de ctl-2
        self._n3c = {}  # rularea 30: N3c preînregistrat: ctl-3 (intrare numai în sesiune) și ctl-4 (intrare amânată la sesiune)
        self._u1 = {}  # rularea 31: U1, examenul complet al „Cine urmează?” (repere, placebo, zile întregi, Holm pe versiune)
        try:
            validare.asigura_registru(store)
        except Exception as e:
            store.log(f"Laboratorul nu a putut crea registrul încercărilor: {e}", "warn")
        try:
            validare_oportunitati.asigura(store)
        except Exception as e:
            store.log(f"Laboratorul nu a putut crea tabelul universurilor (lab_univers): {e}", "warn")
        try:
            experiment_levier.asigura(store)
        except Exception as e:
            store.log(f"Laboratorul nu a putut crea tabelul brațelor de levier (lab_levier): {e}", "warn")
        try:
            validare_examen.asigura(store)
        except Exception as e:
            store.log(f"Laboratorul nu a putut crea tabelele examenului 2 (lab_examen2): {e}", "warn")
        try:
            validare_companie.asigura(store)
        except Exception as e:
            store.log(f"Laboratorul nu a putut crea registrul încercărilor companiei (comp_trials): {e}", "warn")
        self._load()
        if not self.store.query("SELECT 1 FROM lab_strategii WHERE id='productie'"):
            self._insert("productie", "Producție (setările de acum)", {}, "productie")

    # ---------- persistență ----------
    def _load(self):
        if self.file.exists():
            try:
                st = json.loads(self.file.read_text(encoding="utf-8"))
                self.state, self.last_bar = st.get("conturi", {}), st.get("ultima_bara")
            except Exception:
                self.state = {}

    def _save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"conturi": self.state, "ultima_bara": self.last_bar}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.file)

    def _insert(self, sid, nume, params, sursa):
        self.store.execute("INSERT OR REPLACE INTO lab_strategii VALUES (?,?,?,?,1,?)",
                           (sid, nume, json.dumps(params, ensure_ascii=False), int(time.time()), sursa))

    def strategies(self, settings: dict) -> list:
        """Lista strategiilor active cu parametrii completi (producția + abaterile fiecărei strategii)."""
        base = params_from_settings(settings)
        out = []
        for sid, nume, p, ad, sursa in self.store.query(
                "SELECT id, nume, params, adaugat, sursa FROM lab_strategii WHERE activ=1 ORDER BY adaugat"):
            out.append({"id": sid, "nume": nume, "adaugat": ad, "sursa": sursa, "p": {**base, **json.loads(p)}})
        return out

    # ---------- experimentele din protocol ----------
    def ensure_experiments(self, settings: dict) -> list:
        """Înregistrează o singură dată toate brațele experimentelor (start simultan). Idempotent: id-uri fixe."""
        have = {r[0] for r in self.store.query("SELECT id FROM lab_strategii")}
        base = params_from_settings(settings)
        added = []
        for sid, nume, p in EXPERIMENTE:
            if sid in have:
                continue
            q = dict(p)
            if q.pop("inghetat", False):  # controlul înghețat: parametrii de strategie de azi, copiați o dată
                q = {**{k: base[k] for k in PARAM_SETARI}, **q}
            grup = GRUP_EXPERIMENT.get(sid.split("_")[1], "D2" if q.get("tip") == "relativ" else "D1")
            self._insert(sid, nume, q, f"experiment {grup}")
            added.append(nume)
        self._exp_ok = True
        return added

    # ---------- o strategie nouă pe zi ----------
    def add_daily_strategy(self, settings: dict) -> str:
        have = {r[0] for r in self.store.query("SELECT nume FROM lab_strategii")}
        for nume, p in IDEI:
            if nume not in have:
                self._insert(_new_id("s"), nume, p, "idee")
                self._limit()
                return nume
        # ideile s-au terminat: o variantă a celei mai bune strategii de până acum (căutare în jurul ei)
        best = self.ranking(settings, min_days=7)
        base = json.loads(best[0]["params"]) if best else {}
        rng = random.Random(int(time.time()))
        p = dict(base)
        for k in rng.sample(list(LIMITE), 2):
            lo, hi = LIMITE[k]
            cur = p.get(k, params_from_settings(settings)[k])
            val = cur * rng.uniform(0.75, 1.3) if k != "consens" else cur + rng.choice([-1, 1])
            val = min(max(val, lo), hi)
            p[k] = int(round(val)) if k in ("consens", "tinere") else round(val, 2)
        nume = "Variantă: " + ", ".join(f"{k} {v}" for k, v in sorted(p.items()))
        if nume in have:
            nume += f" ({time.strftime('%d.%m')})"
        self._insert(_new_id("s"), nume[:120], p, "variantă")
        self._limit()
        return nume

    def _limit(self):
        """Peste 60 de strategii active, se retrage cea mai slabă care are deja minim 60 de zile de studiu."""
        act = self.store.query("SELECT id, adaugat FROM lab_strategii WHERE activ=1 AND sursa NOT IN ('productie','fosta') "
                               "AND sursa NOT LIKE 'experiment%'")
        if len(act) <= MAX_STRATEGII:
            return
        rank = {r["id"]: r["rezultat_pct"] for r in self.ranking({}, min_days=0)}
        old = [a for a in act if time.time() - a[1] > 60 * 86400]
        if old:
            worst = min(old, key=lambda a: rank.get(a[0], 0.0))
            self.store.execute("UPDATE lab_strategii SET activ=0 WHERE id=?", (worst[0],))

    # ---------- pasul pe fiecare bară nouă ----------
    def step(self, bar: pd.DataFrame, decided: pd.DataFrame, settings: dict, spreads: dict, betas: dict,
             btc: str, funding: dict, regime=None, tickers: dict = None):
        """bar: symbol, ts, o, h, l, c ale barei care tocmai s-a închis. decided: decizia AI-ului pe aceeași bară.
        tickers (opțional): cotațiile de acum; laboratorul păstrează din ele baza perp–index (D4)."""
        if bar.empty:
            return
        ts = int(bar["ts"].max())
        if self.last_bar is not None and ts <= self.last_bar:
            return  # aceeași bară nu se procesează de două ori
        B = bar[bar["ts"] == ts].set_index("symbol")
        if tickers:
            try:
                self._record_baza(ts, B, tickers)
            except Exception as e:
                if "_baza" not in self._erori:
                    self._erori.add("_baza")
                    self.store.log(f"Laboratorul nu a putut salva baza perp–index: {e}", "warn")
        D = decided.set_index("symbol") if not decided.empty else pd.DataFrame()
        self._bar = B  # D5: prețul shortului înlocuit la ieșirea evenimentului (comparatorul pereche)
        self._mids = self._mijloace(B, tickers)
        self._tick = tickers or {}
        btc_px = float(B.loc[btc, "c"]) if btc in B.index else None
        if not self._exp_ok:
            try:
                self.ensure_experiments(settings)
            except Exception as e:
                self.store.log(f"Laboratorul nu a putut înregistra experimentele: {e}", "warn")
        strats = self.strategies(settings)
        self._inchise = {}
        # M12 (b): brațele oglindă după toate celelalte (copiază intrările și ieșirile sursei de la aceeași bară)
        for strat in sorted(strats, key=lambda x: x["p"].get("tip") == "oglinda"):
            acc = self.state.setdefault(strat["id"], {"cash": START_EQ, "pos": {}, "h_units": 0.0, "h_entry": 0.0,
                                                     "peak": START_EQ, "zi": None, "zi_start": START_EQ, "pauza": None,
                                                     "stop_total": 0})
            try:
                if strat["p"].get("tip") == "oglinda":
                    self._step_oglinda(strat, acc, B, ts, spreads, betas, btc, btc_px, funding)
                else:
                    self._step_account(strat, acc, B, D, ts, spreads, betas, btc, btc_px, funding)
            except Exception as e:
                if strat["id"] not in self._erori:  # o dată pe strategie: altfel eroarea ar fi ascunsă pentru totdeauna
                    self._erori.add(strat["id"])
                    self.store.log(f"Laboratorul: strategia „{strat['nume']}” a sărit bara: {e}", "warn")
                continue
        self._step_study(B, D, ts, settings, spreads, regime)
        self._scenarii_pas(ts)
        self._oportunitati_pas(ts, D, spreads, btc, strats)
        separat = getattr(self.store, "izolare_istoric", False) is True
        if separat:
            self._planifica_validari(ts)
        else:
            self._examen_pas(ts)
        self._k3_pas(ts)
        self._m9_pas(ts)
        if separat:                       # P4 reface tot istoricul: în proces separat, bucla motorului nu mai așteaptă după el
            self._planifica_atributia(ts)
        else:
            self._p4_pas(ts)
        if not separat:
            self._n3_pas(ts)
            self._n3c_pas(ts)
        self._u1_pas(ts)
        try:
            self._cot = validare_cotatii.raport(self.store)
        except Exception as e:
            if "_cot" not in self._erori:
                self._erori.add("_cot")
                self.store.log(f"Laboratorul: raportul cotațiilor Kraken orare lipsește la bara aceasta: {e}", "warn")
        try:
            self._m8 = self.m8_raport()
        except Exception as e:
            if "_m8r" not in self._erori:
                self._erori.add("_m8r")
                self.store.log(f"Laboratorul: raportul M8 lipsește la bara aceasta: {e}", "warn")
        try:
            self._m12 = experiment_levier.raport(self.store, self.state)
        except Exception as e:
            if "_m12r" not in self._erori:
                self._erori.add("_m12r")
                self.store.log(f"Laboratorul: raportul M12 (rețeaua de levier) lipsește la bara aceasta: {e}", "warn")
        try:
            self._inv = experiment_invatare.raport(self.store, self.state)
        except Exception as e:
            if "_invr" not in self._erori:
                self._erori.add("_invr")
                self.store.log(f"Laboratorul: raportul intrării de învățare (A/B) lipsește la bara aceasta: {e}", "warn")
        self.last_bar = ts
        self._save()

    def _oportunitati_pas(self, ts, D, spreads, btc, strats):
        """[LAB] rularea 16: prima măsurătoare a protocolului (D, „Citirea rezultatului”), o dată pe bară. Scrie
        universurile din care brațele puteau alege la bara aceasta (`lab_univers`), apoi compară fiecare intrare cu
        aleatorul de pe aceeași bară, pe scenariile M3 (`validare_oportunitati`). Nu decide nimic."""
        try:
            u = {"lichid": [s for s in self._u3_lichide({"pos": {}}, D, spreads, btc).index if s != btc]}
            R = self._rank_cache[1] if (self._rank_cache is not None and self._rank_cache[0] == ts) else None
            if R is None and not D.empty and btc:
                R = self.clasament(ts, D, btc)
            if R is not None and not R.empty:
                u["d2"] = list(R.index)
                if "in_1m" in R.columns:
                    u["1m"] = list(R.index[pd.to_numeric(R["in_1m"], errors="coerce").fillna(0.0).to_numpy(float) > 0])
            validare_oportunitati.salveaza_univers(self.store, int(ts), u)
        except Exception as e:
            if "_univ" not in self._erori:
                self._erori.add("_univ")
                self.store.log(f"Laboratorul: universurile barei (lab_univers) lipsesc: {e}", "warn")
        try:
            self._opp = validare_oportunitati.raport(self.store, self.state, {s["id"]: s["p"] for s in strats},
                                                     int(ts) + H)
        except Exception as e:
            if "_opp" not in self._erori:
                self._erori.add("_opp")
                self.store.log(f"Laboratorul: raportul oportunităților pereche lipsește la bara aceasta: {e}", "warn")

    def _planifica_validari(self, ts):
        """Un singur lucrător pentru rapoarte cumulative. Nu ține lacătul portofoliului."""
        with self._paza_validari:
            self._validare_ceruta = max(ts, self._validare_ceruta or ts)
            if self._validare_activa:
                return
            self._validare_activa = True
            try:
                threading.Thread(target=self._validari, name="validari-istorice", daemon=True).start()
            except Exception:
                self._validare_activa = False
                raise

    def _validari(self):
        while True:
            with self._paza_validari:
                ts, self._validare_ceruta = self._validare_ceruta, None
                if ts is None:
                    self._validare_activa = False
                    return
            for nume, modul in (("_ex2", validare_examen), ("_n3", validare_n3), ("_n3c", validare_n3c)):
                try:
                    # Fără tranzacție implicită păstrată peste calcule de câteva minute.
                    with closing(sqlite3.connect(self.store.path, timeout=5, isolation_level=None)) as con:
                        rezultat = modul.pas(con, int(ts) + H)
                    setattr(self, nume, rezultat)
                except Exception as exc:
                    setattr(self, nume, {"eroare": type(exc).__name__})
                    try:
                        self.store.log(f"Validare {nume} amânată ({type(exc).__name__})", "warn")
                    except Exception:
                        pass

    def _planifica_atributia(self, ts):
        """P4 în afara buclei motorului: un singur calcul odată, în proces separat; barele sosite între timp se comasează în ultima."""
        with self._paza_validari:
            self._p4_cerut = max(ts, self._p4_cerut or ts)
            if self._p4_activ:
                return
            self._p4_activ = True
            try:
                threading.Thread(target=self._atributia, name="atributie-separata", daemon=True).start()
            except Exception:
                self._p4_activ = False
                raise

    def _atributia(self):
        while True:
            with self._paza_validari:
                ts, self._p4_cerut = self._p4_cerut, None
                if ts is None:
                    self._p4_activ = False
                    return
            try:
                self._p4 = validare_atributie.pas_separat(self.store, int(ts) + H)
            except Exception as e:  # rămâne raportul anterior; se reia la bara următoare
                if "_p4" not in self._erori:
                    self._erori.add("_p4")
                    try:
                        self.store.log(f"Laboratorul: atribuția P4 a sărit bara: {type(e).__name__}: {e}", "warn")
                    except Exception:
                        pass

    def _examen_pas(self, ts: int):
        """[LAB] A3 (rularea 20): examenul 2 al academiei, o dată pe bară și numai când scorurile ei s-au schimbat.
        Citește registrul academiei, scrie doar `lab_examen2` și, o singură dată pe încercare, `lab_examen2_sigiliu`.
        Nu schimbă nicio încercare, nicio influență și nicio decizie."""
        try:
            self._ex2 = validare_examen.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_ex2" not in self._erori:
                self._erori.add("_ex2")
                self.store.log(f"Laboratorul: examenul 2 al academiei a sărit bara: {e}", "warn")

    def _k3_pas(self, ts: int):
        """[LAB] K3 (rularea 22): registrul încercărilor companiei și campion / candidat pe fiecare birou, cu martor
        aleator, martor simplu și cash; o dată pe bară (numai când s-au schimbat ideile sau etichetele). Scrie doar
        `comp_trials`, `comp_trial_evaluari` și `comp_audit` (append-only). Nu schimbă nicio decizie a companiei."""
        try:
            self._k3 = validare_companie.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_k3" not in self._erori:
                self._erori.add("_k3")
                self.store.log(f"Laboratorul: registrul încercărilor companiei (K3) a sărit bara: {e}", "warn")

    def _m9_pas(self, ts: int):
        """[LAB] M9 (rularea 25): registrul comun și permanent al tuturor încercărilor aplicației (laborator, academie,
        companie, rețele, creier), o dată pe bară. Scrie doar `reg_incercari` și `reg_audit` (append-only). N-ul lui
        intră în DSR-ul verdictului și al porții U7. Nu schimbă nicio decizie."""
        try:
            self._m9 = validare_registru.sincron(self.store, int(ts) + H)
        except Exception as e:
            if "_m9" not in self._erori:
                self._erori.add("_m9")
                self.store.log(f"Laboratorul: registrul comun al încercărilor (M9) a sărit bara: {e}", "warn")

    def _p4_pas(self, ts: int):
        """[LAB] P4 (rularea 26, mandatul 04 §5): atribuția „cine adaugă efectiv valoare” pe aceleași oportunități ale
        companiei, la capital inițial identic: g1, martorul instalat, regula cost/funding, cash, 1.000 de traiectorii
        aleatoare (activ și direcție); selecția separat de execuție. Scrie doar `lab_atributie` (append-only), numai când
        s-au maturizat decizii sau etichete noi. Nu schimbă nicio decizie."""
        try:
            self._p4 = validare_atributie.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_p4" not in self._erori:
                self._erori.add("_p4")
                self.store.log(f"Laboratorul: atribuția P4 a sărit bara: {e}", "warn")

    def _n3_pas(self, ts: int):
        """[LAB] N3 (rularea 28, mandatul 03 §2.1, extins de mandatul 04 §1): experimentul preînregistrat E07/E01/E03.
        Netul martorului `coord-ctl-1` descompus exact în mișcare, intrare, ieșire, comision și funding, pe clasa de
        sesiune a intrării și a ieșirii; varianta `coord-ctl-2` (refuză când costul estimat cu ieșirea din cotațiile
        anterioare depășește bugetul R04) față de 1.000 de refuzuri aleatoare. Scrie doar rândul N3 din
        `acad_experimente` (preînregistrarea o dată, rezultatul când se schimbă datele). Nu schimbă nicio decizie."""
        try:
            self._n3 = validare_n3.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_n3" not in self._erori:
                self._erori.add("_n3")
                self.store.log(f"Laboratorul: experimentul N3 (sesiune / cost E07-E01-E03) a sărit bara: {e}", "warn")

    def _n3c_pas(self, ts: int):
        """[LAB] N3c (rularea 30): continuarea preînregistrată a N3 pe aceleași decizii `coord-ctl-1` (E07/E01/E03):
        ctl-3 intră numai cu intrarea în sesiunea americană (măsurătoare: taie tranzacții, comparată cu tăierea aleatoare
        la același număr) și ctl-4 amână intrarea din afara sesiunii la prima bară din sesiune (nu taie tranzacții,
        comparată cu aceleași amânări puse la întâmplare); Holm pe {ctl-2, ctl-3, ctl-4}. Scrie doar rândurile N3c din
        `acad_experimente` (preînregistrarea o dată, rezultatul când se schimbă datele). Nu schimbă nicio decizie."""
        try:
            self._n3c = validare_n3c.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_n3c" not in self._erori:
                self._erori.add("_n3c")
                self.store.log(f"Laboratorul: experimentul N3c (ctl-3 / ctl-4, sesiunea E07-E01-E03) a sărit bara: {e}", "warn")

    def _u1_pas(self, ts: int):
        """[LAB] U1 (rularea 31): examenul complet al „Cine urmează?” (mandatul 05 §3), pe aceleași momente și ținte ca
        prognozele scrise: repere (frecvențe, dinamica proprie × factorul comun, lead-lag, numai știri), placebo (momente
        mutate, ținte permutate în familie), zile întregi la reeșantionare, Holm pe examen și pe fiecare versiune de relații.
        Numai citire din `uf_*`, `candles`, `news`; scrie doar rândul U1 din `acad_experimente`. Nu schimbă nicio decizie."""
        try:
            # 13.12: în fir propriu când baza e pe disc (calculul lung nu mai ține bara); altfel ca înainte
            if hasattr(self.store, "conexiune_citire") and hasattr(self.store, "_lock") and str(getattr(self.store, "path", ":memory:")) != ":memory:":
                self._u1 = validare_urmeaza.pas_fundal(self.store, int(ts) + H)
            else:
                self._u1 = validare_urmeaza.pas(self.store, int(ts) + H)
        except Exception as e:
            if "_u1" not in self._erori:
                self._erori.add("_u1")
                self.store.log(f"Laboratorul: examenul U1 („Cine urmează?”) a sărit bara: {e}", "warn")

    def _scenarii_pas(self, ts: int = None):
        """[LAB] M3: motorul de scenarii virtuale (`experiment_scenarii`), o dată pe bară: LONG și SHORT pe fiecare piață
        și bară, 1/6/24 h, după costuri pe mijloc, executate sau nu; apoi raportul. Nu decide nimic.
        K0 (rularea 17): întâi fotografia deciziei barei `ts`, chiar acum (compania și rețeaua de levier pornesc de la ea)."""
        try:
            pas = experiment_scenarii.actualizeaza(self.store, ts_bara=ts)
            self._scen = {"pas": pas, "raport": experiment_scenarii.raport(self.store)}
        except Exception as e:
            if "_scenarii" not in self._erori:
                self._erori.add("_scenarii")
                self.store.log(f"Laboratorul: scenariile virtuale (M3) au sărit bara: {e}", "warn")

    def _record_baza(self, ts, B, tickers):
        """Baza perp–index a barei `ts`, cunoscută la închidere (fără informații din viitor); păstrată 30 de zile."""
        rows = []
        for sym in B.index:
            t = tickers.get(sym) or {}
            perp, idx = float(t.get("mid") or t.get("last") or 0.0), float(t.get("index") or 0.0)
            if perp > 0 and idx > 0:
                rows.append((int(ts), sym, perp, idx))
        if rows:
            self.store.executemany("INSERT OR IGNORE INTO lab_baza VALUES (?,?,?,?)", rows)
        if (int(ts) // H) % 24 == 0:
            self.store.execute("DELETE FROM lab_baza WHERE ts < ?", (int(ts) - 30 * 86400_000,))

    def _d4_suplimente(self, ts: int, univ: list) -> tuple:
        """Suplimentele D4 (B06) pe universul barei: funding singur și funding + bază. Numai din trecut:
        rata de funding cunoscută la închiderea barei (eticheta ts + 1 bară, ca în tabelul `funding`) față de cele
        168 de ore anterioare; baza b = 10.000·ln(perp/index) a barei față de cele 168 de bare anterioare și Δb pe 3 h."""
        lab = int(ts) + H
        grid = np.arange(lab - 171 * H, lab + H, H, dtype=np.int64)
        f = self.store.df("SELECT symbol, ts, rate FROM funding WHERE ts > ? AND ts <= ?", (lab - 172 * H, lab))
        F = f[f["symbol"].isin(univ)].pivot_table(index="ts", columns="symbol", values="rate").reindex(
            index=grid, columns=univ)
        f_now = F.iloc[-1].fillna(F.iloc[-2])  # rata barei lipsă (scriere întârziată): ultima cunoscută
        zf = _z_robust(f_now, F.iloc[-169:-1])
        g2 = grid - H
        b = self.store.df("SELECT symbol, ts, perp, idx FROM lab_baza WHERE ts > ? AND ts <= ?", (int(ts) - 172 * H, int(ts)))
        b = b[b["symbol"].isin(univ) & (b["perp"] > 0) & (b["idx"] > 0)]
        Bz = (b.assign(b=1e4 * np.log(b["perp"] / b["idx"])).pivot_table(index="ts", columns="symbol", values="b")
              .reindex(index=g2, columns=univ))
        zb = _z_robust(Bz.iloc[-1], Bz.iloc[-169:-1])
        db3 = Bz.iloc[-1] - Bz.iloc[-4]
        sup_f = pd.Series(np.where(zf > Z_FUND, -1.0, np.where(zf < -Z_FUND, 1.0, 0.0)), index=univ)
        sh = (zf > Z_FUND) & (zb > Z_BAZA) & (db3 < 0)
        lo = (zf < -Z_FUND) & (zb < -Z_BAZA) & (db3 > 0)
        sup_fb = pd.Series(np.where(sh, -1.0, np.where(lo, 1.0, 0.0)), index=univ)
        return sup_f, sup_fb, zf, zb

    def _mijloace(self, B, tickers) -> dict:
        """Umbra la mijloc: mijlocul cotației de acum (bid+ask)/2 pe fiecare piață a barei. Fără cotații (teste, prima
        pornire) sau cu un mijloc la peste MIJ_MAX de închidere: piața lipsește, iar tranzacția nu intră în umbră."""
        out = {}
        for sym in (B.index if tickers else []):
            t = tickers.get(sym) or {}
            try:
                m, c = float(t.get("mid") or 0.0), float(B.loc[sym, "c"])
            except (TypeError, ValueError):
                continue
            if m > 0 and c > 0 and abs(m / c - 1.0) <= MIJ_MAX:
                out[sym] = m
        return out

    def _la_inchidere(self, sym, px) -> bool:
        B = self._bar
        return B is not None and sym in B.index and abs(float(px) - float(B.loc[sym, "c"])) <= 1e-12 * abs(float(px))

    def _umbra_intrare(self, p: dict, sym: str, px: float, spreads: dict):
        """Intrarea pereche la mijloc: aceeași parte, aceleași unități, umplerea la mijloc ± (alunecare + jumătate de
        spread) în loc de închidere ± același cost. Fără mijloc la închiderea barei: None (tranzacția nu intră în umbră)."""
        if sym in self._mids and self._la_inchidere(sym, px):
            p["mij0"] = self._mids[sym] * (1 + p["side"] * (SLIP + spreads.get(sym, 0.0005) / 2))
        else:
            p["mij0"] = None

    def _umbra_iesire(self, sid, acc, sym, p, px, ts, why, spreads, pnl):
        """Ieșirea pereche la mijloc. La stop umplerea e nivelul stopului (sau deschiderea, la salt), deci e aceeași;
        la închiderea barei, mijlocul cotației. Pozițiile deschise înainte de umbră (fără „mij0”) nu se numără."""
        if "mij0" not in p:
            return
        pm = None
        if p["mij0"]:
            if why == "stop":
                pm = float(px)
            elif sym in self._mids and self._la_inchidere(sym, px):
                pm = self._mids[sym]
        if not pm:
            acc["mij_lipsa"] = int(acc.get("mij_lipsa", 0) or 0) + 1
            return
        fm = pm * (1 - p["side"] * (SLIP + spreads.get(sym, 0.0005) / 2))
        pnl_m = p["side"] * p["units"] * (fm - p["mij0"]) - fm * p["units"] * FEE - p.get("fund", 0.0)
        self.store.execute("INSERT INTO lab_mijloc VALUES (?,?,?,?,?,?,?,?,?)",
                           (sid, sym, int(p["side"]), int(p["t0"]), int(ts), float(p["units"] * p["entry"]),
                            float(pnl), float(pnl_m), why))

    def _umbra_mijloc(self) -> dict:
        """Raportul umbrei la mijloc pe braț: același set de tranzacții, P&L la ultima tranzacție (cum umple simulatorul)
        și la mijlocul cotației. Saltul = diferența: partea din „avantaj” care vine din bid/ask, nu din preț."""
        try:
            m = self.store.df("SELECT strategie, side, notional, pnl, pnl_mijloc FROM lab_mijloc")
        except Exception:
            return {}
        out = {}
        for sid, g in m.groupby("strategie"):
            nt = g["notional"].astype(float).clip(lower=1e-9)
            pb_c, pb_m = g["pnl"].astype(float) / nt * 1e4, g["pnl_mijloc"].astype(float) / nt * 1e4
            d = pb_c - pb_m
            n, sd = len(g), float(d.std()) if len(g) > 1 else 0.0
            lo, sh = g["side"] > 0, g["side"] < 0
            out[sid] = {"tranzactii": int(n), "pnl_usd": round(float(g["pnl"].sum()), 2),
                        "pnl_mijloc_usd": round(float(g["pnl_mijloc"].sum()), 2),
                        "salt_usd": round(float(g["pnl"].sum() - g["pnl_mijloc"].sum()), 2),
                        "pb_tranzactie": round(float(pb_c.mean()), 1), "pb_tranzactie_mijloc": round(float(pb_m.mean()), 1),
                        "salt_pb": round(float(d.mean()), 1),
                        "salt_t": round(float(d.mean()) / sd * math.sqrt(n), 2) if n >= 2 and sd > 0 else None,
                        "salt_long_pb": round(float(d[lo].mean()), 1) if lo.any() else None,
                        "salt_short_pb": round(float(d[sh].mean()), 1) if sh.any() else None,
                        "fara_mijloc": int((self.state.get(sid) or {}).get("mij_lipsa", 0) or 0)}
        return out

    def _close(self, sid, acc, sym, px, ts, why, spreads):
        p = acc["pos"].pop(sym)
        if not isinstance(getattr(self, "_inchise", None), dict):
            self._inchise = {}
        self._inchise.setdefault(sid, {})[sym] = (int(p["t0"]), float(px), why)  # M12 (b): brațele oglindă ies la fel
        acc["fund_usd"] = acc.get("fund_usd", 0.0) - p.get("fund", 0.0)  # funding primit (+) sau plătit (-)
        fill = px * (1 - p["side"] * (SLIP + spreads.get(sym, 0.0005) / 2))
        pnl = p["side"] * p["units"] * (fill - p["entry"]) - fill * p["units"] * FEE - p.get("fund", 0.0)
        acc["cash"] += pnl
        acc["cost"] = acc.get("cost", 0.0) + p["units"] * px * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
        self.store.execute("INSERT INTO lab_tranzactii VALUES (?,?,?,?,?,?,?,?)",
                           (sid, sym, p["side"], p["t0"], ts, pnl / max(p["units"] * p["entry"], 1e-9), pnl, why))
        try:
            self._umbra_iesire(sid, acc, sym, p, px, ts, why, spreads, pnl)
        except Exception as e:  # umbra e doar raport: nu oprește niciodată ieșirea
            if "_mij" not in self._erori:
                self._erori.add("_mij")
                self.store.log(f"Laboratorul: umbra la mijloc lipsește: {e}", "warn")
        if p.get("ev"):
            self._d5_pereche(acc, sym, p, px, ts, pnl)

    def _d5_pereche(self, acc, sym, p, px, ts, pnl):
        """D5: rezultatul evenimentului față de shortul pe care l-a înlocuit, pe aceeași fereastră (protocol: „comparator
        short de bază la aceeași oră și același risc”; câștigul incremental și cea mai mare pierdere la squeeze)."""
        vs, px0 = p.get("ev_vs"), p.get("ev_vs_px")
        B = self._bar
        r_vs = None
        if vs and px0 and B is not None and vs in B.index and float(B.loc[vs, "c"]) > 0:
            r_vs = -(float(B.loc[vs, "c"]) / float(px0) - 1.0)
        rau = p.get("ev_rau", 0.0)
        if B is not None and sym in B.index:
            rau = max(rau, (float(B.loc[sym, "h"]) - p["entry"]) / p["entry"])
        ev = acc.setdefault("d5_ev", [])
        ev.append([int(p["t0"]), int(ts), sym, vs, round(-(px / p["entry"] - 1.0), 6),
                   None if r_vs is None else round(r_vs, 6), round(float(rau), 6), round(float(pnl), 4)])
        del ev[:-1000]

    def _equity(self, acc, B, btc, btc_px):
        eq = acc["cash"]
        for s, p in acc["pos"].items():
            px = float(B.loc[s, "c"]) if s in B.index else p["last"]
            p["last"] = px
            eq += p["side"] * p["units"] * (px - p["entry"])
        if acc["h_units"] and btc_px:
            eq += acc["h_units"] * (btc_px - acc["h_entry"])
        return eq

    def _set_hedge(self, acc, target, btc_px, spread):
        cur = acc["h_units"]
        d = target - cur
        if abs(d) * btc_px < 1:
            return
        side = 1 if d > 0 else -1
        px = btc_px * (1 + side * (SLIP + spread / 2))
        acc["cash"] -= abs(d) * px * FEE
        acc["cost"] = acc.get("cost", 0.0) + abs(d) * btc_px * (FEE + SLIP + spread / 2)
        if cur != 0 and (d > 0) != (cur > 0):
            closed = min(abs(d), abs(cur)) * (1 if cur > 0 else -1)
            acc["cash"] += closed * (px - acc["h_entry"])
            if abs(d) > abs(cur):
                acc["h_entry"] = px
        else:
            acc["h_entry"] = (cur * acc["h_entry"] + d * px) / (cur + d) if cur + d else px
        acc["h_units"] = target if abs(target) * btc_px >= 1 else 0.0

    def _step_account(self, strat, acc, B, D, ts, spreads, betas, btc, btc_px, funding):
        sid, P = strat["id"], strat["p"]
        relativ = P.get("tip") == "relativ"
        fixa = relativ or bool(P.get("iesire_fixa"))  # stop inițial, fără urmărire și fără ieșire la inversare
        # 1) pozițiile deschise, pe bara închisă: stop (cu salt de preț), urmărire, timp
        for sym in list(acc["pos"]):
            if sym not in B.index:
                continue
            p, b = acc["pos"][sym], B.loc[sym]
            side, e = p["side"], p["entry"]
            if funding.get(sym):
                p["fund"] = p.get("fund", 0.0) + side * funding[sym] * p["units"] * float(b["c"])
            adverse = float(b["l"]) if side > 0 else float(b["h"])
            if (side > 0 and adverse <= p["stop"]) or (side < 0 and adverse >= p["stop"]):
                fill = min(p["stop"], float(b["o"])) if side > 0 else max(p["stop"], float(b["o"]))
                self._close(sid, acc, sym, fill, ts, "stop", spreads)
                continue
            fav = float(b["h"]) if side > 0 else float(b["l"])
            p["best"] = max(p["best"], fav) if side > 0 else min(p["best"], fav)
            if not fixa and side * (p["best"] - e) / e >= p["sd"]:
                trail = p["best"] * (1 - side * P["urmarire_k"] * p["sd"])
                p["stop"] = max(p["stop"], e, trail) if side > 0 else min(p["stop"], e, trail)
            p["held"] += 1
            if relativ and p.get("ev"):  # D5: evenimentul se ține 6 h (sau până la stop), indiferent de rebalansări
                p["ev_rau"] = max(p.get("ev_rau", 0.0), (float(b["h"]) - e) / e)
                if p["held"] >= int(P.get("d5_tinere", D5_TINERE)):
                    self._close(sid, acc, sym, float(b["c"]), ts, "D5 6 h", spreads)
                continue
            if relativ:  # ține până la rebalansarea care îl scoate din țintă; plasă: 2 rebalansări ratate
                if ts - int(p.get("rb", p["t0"])) >= 12 * H:
                    self._close(sid, acc, sym, float(b["c"]), ts, "timp", spreads)
                continue
            cur = float(D.loc[sym, "semnal"]) if (not D.empty and sym in D.index) else 0.0
            tin = int(P["tinere"])
            if p.get("inv") and not P.get("iesire_fixa"):  # U3/U1: intrarea fără prag, 6 h (ca producția)
                # D1 „ieșire fixă 24 h”: și intrarea de învățare se ține `tinere` ore. Brațul B (rularea 24): încă 6 h la
                # fiecare prelungire.
                tin = min(tin, U3_TINERE + experiment_invatare.PREL_ORE * int(p.get("prel", 0) or 0))
                if (p["held"] >= tin and P.get("inv_regula") == "prel" and p["held"] < int(P["tinere"])
                        and experiment_invatare.in_top(self._u3_lichide(acc, D, spreads, btc, ocupate=True), sym, side)):
                    p["prel"] = int(p.get("prel", 0) or 0) + 1
                    acc["inv_prel_n"] = int(acc.get("inv_prel_n", 0) or 0) + 1
                    experiment_invatare.noteaza(acc, "inv_prel", [int(p["t0"]), sym, int(p["prel"])])
                    tin = min(int(P["tinere"]), U3_TINERE + experiment_invatare.PREL_ORE * int(p["prel"]))
            if p["held"] >= tin:
                self._close(sid, acc, sym, float(b["c"]), ts, "timp", spreads)
            elif not fixa and not p.get("inv") and cur * side < -P["prag"] * 0.6:
                self._close(sid, acc, sym, float(b["c"]), ts, "inversare", spreads)
        if acc["h_units"] and btc_px and funding.get(btc):
            acc["cash"] -= acc["h_units"] * btc_px * funding[btc]
        eq = self._equity(acc, B, btc, btc_px)
        if relativ:
            try:
                self._d3_contabil(acc, P, ts, D, btc, btc_px, eq)
            except Exception as e:
                if "_d3c" not in self._erori:
                    self._erori.add("_d3c")
                    self.store.log(f"Laboratorul: raportul pe regim D3 lipsește la bara aceasta: {e}", "warn")
        # D10 / protocol „limite de cont”: scăderea maximă pe equity orar (nu doar la închiderea zilei) și expunerea
        # brută medie (poziții + acoperire) ținută în bara care tocmai s-a închis
        acc["eq_max"] = max(float(acc.get("eq_max", START_EQ)), eq)
        acc["mdd_orar"] = max(float(acc.get("mdd_orar", 0.0)), 1.0 - eq / acc["eq_max"])
        brut = sum(p["units"] * p["last"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0.0)
        acc["expo_s"] = float(acc.get("expo_s", 0.0)) + brut / max(eq, 1e-9)
        acc["expo_n"] = int(acc.get("expo_n", 0)) + 1
        day = pd.Timestamp(ts + H, unit="ms").strftime("%Y-%m-%d")
        if day != acc["zi"]:
            acc["zi"], acc["zi_start"] = day, eq
            if acc["pauza"] and acc["pauza"] <= day:
                acc["pauza"] = None
        acc["peak"] = max(acc["peak"], eq)
        self.store.execute("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", (sid, day, eq))
        total_hit = eq <= acc["peak"] * (1 - P["stop_total"])
        if (eq <= acc["zi_start"] * (1 - P["stop_zi"]) or total_hit) and not acc["pauza"]:
            for sym in list(acc["pos"]):
                px = float(B.loc[sym, "c"]) if sym in B.index else acc["pos"][sym]["last"]
                self._close(sid, acc, sym, px, ts, "stop total" if total_hit else "stop zilnic", spreads)
            if btc_px:
                self._set_hedge(acc, 0.0, btc_px, spreads.get(btc, 0.0005))
            acc["pauza"] = (pd.Timestamp(ts + H, unit="ms") + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            if total_hit:  # în laborator nu se oprește definitiv: notează și o ia de la capăt a doua zi
                acc["stop_total"] += 1; acc["peak"] = eq
            return
        if acc["pauza"]:
            return
        # 2) intrări noi după regulile strategiei
        dd = 1 - eq / acc["peak"]
        if dd >= 0.9 * P["stop_total"] and not acc["pos"]:
            # [LAB] blocaj: de la 90% din stopul total nu mai intră nimic, iar fără poziții capitalul nu mai poate nici
            # crește, nici atinge stopul total; contul rămânea mut pentru totdeauna (brațele D2, reluate pe 90 de zile:
            # mute după 13–29 de zile). În laborator e tot un stop total: se notează și se reia a doua zi (ca la -10%).
            if btc_px and acc["h_units"]:
                self._set_hedge(acc, 0.0, btc_px, spreads.get(btc, 0.0005))
            acc["pauza"] = (pd.Timestamp(ts + H, unit="ms") + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            acc["stop_total"] += 1
            acc["peak"] = self._equity(acc, B, btc, btc_px)
            return
        if dd >= 0.9 * P["stop_total"] or D.empty:
            self._hedge_account(acc, P, B, betas, btc, btc_px, spreads)
            return
        if relativ:
            ore = range(24) if P.get("ore") == "toate" else ORE_REBALANSARE  # M8 la minut: în fiecare oră
            if pd.Timestamp(ts + H, unit="ms").hour in ore:
                self._rebalance_relativ(sid, acc, P, B, D, ts, spreads, btc, eq, dd)
            if P.get("d5"):
                self._d5_evenimente(sid, acc, P, B, D, ts, spreads, btc, dd)
            extra = 0.0
            if P.get("d3") and acc["pos"] and btc_px:  # D3: beta țintă a coșului după regim (doar cu coș deschis)
                extra = self._d3_beta(ts, int(P["d3"])) * self._equity(acc, B, btc, btc_px)
                acc["d3_cost"] = float(acc.get("d3_cost", 0.0)) + abs(extra - float(acc.get("d3_tinta", 0.0))) * \
                    (FEE + SLIP + spreads.get(btc, 0.0005) / 2)
            if P.get("d3"):
                acc["d3_tinta"] = extra
            n0 = self._hedge_account(acc, P, B, betas, btc, btc_px, spreads, extra_usd=extra)
            if P.get("d3") and btc_px:
                acc["d3_ov"] = acc["h_units"] * btc_px - n0  # overlay-ul ținut efectiv (acoperire − acoperirea beta 0)
            return
        if P.get("intrare") in ("top", "aleator"):  # U3: K intrări pe bară, fără prag (după E_net sau la întâmplare)
            self._u3_top(sid, acc, P, D, ts, spreads, btc, btc_px, eq, dd)
            self._hedge_account(acc, P, B, betas, btc, btc_px, spreads)
            return
        c = D[(D["semnal"].abs() >= P["prag"]) & (D["consens"] >= P["consens"]) & ~D.index.isin(list(acc["pos"]))]
        if not c.empty:
            cost = np.array([0.0010 + spreads.get(s, 0.0005) for s in c.index], dtype=float)
            c = c[c["miscare_asteptata"].values >= P["cost_x"] * cost]
            if P.get("ordine") == "e_net" and "e_net_pb" in c.columns:  # U3: ordinea după câștigul net așteptat
                c = c.reindex(pd.to_numeric(c["e_net_pb"], errors="coerce").fillna(-1e9)
                              .sort_values(ascending=False, kind="stable").index)
            else:
                c = c.reindex(c["semnal"].abs().sort_values(ascending=False).index)
        free = P["max_poz"] - len(acc["pos"])
        rk = P["risc"] * (0.5 if dd >= 0.7 * P["stop_total"] else 1.0)
        open_risk = sum(p["risk"] for p in acc["pos"].values())
        room = min(eq - acc["zi_start"] * (1 - P["stop_zi"]), eq - acc["peak"] * (1 - P["stop_total"])) - open_risk
        used = sum(p["units"] * p["entry"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0)
        picks = list(c.head(max(free, 0)).iterrows()) if not c.empty else []
        scale = max(room / (len(picks) * eq * rk), 0.1) if picks and len(picks) * eq * rk > room > 0 else 1.0
        for sym, r in picks:
            side = int(np.sign(r["semnal"]))
            px = float(r["c"])
            sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
            risk = min(eq * rk * scale, room)
            if risk < eq * 0.001 or side == 0 or not px == px:
                break
            notional = min(risk / sd, eq * P["levier"] - used, eq * P["levier"] * 0.35)
            if notional < 10:
                break
            entry = px * (1 + side * (SLIP + spreads.get(sym, 0.0005) / 2))
            acc["cash"] -= notional * FEE
            acc["cost"] = acc.get("cost", 0.0) + notional * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
            acc["pos"][sym] = {"side": side, "entry": entry, "units": notional / entry, "stop": entry * (1 - side * sd),
                               "sd": sd, "best": entry, "t0": ts, "held": 0, "risk": risk, "last": px,
                               "clasa": str(r.get("clasa", "crypto"))}
            self._umbra_intrare(acc["pos"][sym], sym, px, spreads)
            self._u3_nota(acc, ts, side, False)
            used += notional; room -= risk
        if P.get("intrare") == "activ" and not picks:  # U3: nimic peste prag → intrarea de activitate (cel mult una)
            self._u3_activ(sid, acc, P, D, ts, spreads, btc, btc_px, eq, dd)
        elif c.empty and _cu_u1(P):  # U1, ca producția: nicio candidată după prag, consens și costuri → învățare
            n0 = len(acc["pos"])
            self._u3_activ(sid, acc, {**P, "activ_tinta": U1_TINTA_ZI, "activ_pas": U1_PAS_ORE, "activ_risc": U1_RISC},
                           D, ts, spreads, btc, btc_px, eq, dd)
            if len(acc["pos"]) > n0:
                acc["u1_n"] = int(acc.get("u1_n", 0) or 0) + 1
        self._hedge_account(acc, P, B, betas, btc, btc_px, spreads)

    # ---------- M12 (b): rețeaua de levier, brațele oglindă ----------
    def _m12_m(self, P: dict, ts: int, sym: str, side: int) -> tuple:
        """Multiplicatorul mărimii pentru o intrare a sursei: (m, sursa). „fix” → 1; „levier” → m-ul rețelei la
        (piață, bară, latură); „aleator” → un m din multiplicatoarele aceleiași bare. Fără m pentru intrare: (1, „fără m”)
        în toate trei, ca perechea să rămână pe aceleași intrări."""
        if P.get("marime") == "fix":
            return 1.0, "fix"
        if self._m12_bara[0] != int(ts):
            mb = {}
            try:
                experiment_scenarii.fotografie(self.store, ts_bara=int(ts))  # K0: fotografia barei (idempotentă)
                mb = experiment_levier.multiplicatori(self.store.path, self.file.parent, int(ts))
            except Exception as e:
                if "_m12m" not in self._erori:
                    self._erori.add("_m12m")
                    self.store.log(f"Laboratorul: multiplicatorii rețelei de levier lipsesc (M12): {e}", "warn")
            self._m12_bara = (int(ts), mb)
        mb = self._m12_bara[1]
        m = mb.get((str(sym), int(side)))
        if m is None or not np.isfinite(m):
            return 1.0, "fără m"
        if P.get("marime") == "aleator":
            return experiment_levier.trage_aleator(mb.values(), ts, sym, side), "aleator"
        return float(m), "model"

    def _step_oglinda(self, strat, acc, B, ts, spreads, betas, btc, btc_px, funding):
        """M12 (b): un braț care copiază intrările și ieșirile brațului sursă („productie”) de la aceeași bară: aceeași
        piață, latură, preț de intrare, stop și ieșire (același preț și motiv). Mărimea = fracțiunea din capital a
        sursei × m (`_m12_m`), plafonată la riscul pe tranzacție al setărilor, la bugetul zilei și al stopului total și
        la levier. Contul are propriile stopuri (zilnic, total), funding, acoperire BTC și umbră la mijloc."""
        sid, P = strat["id"], strat["p"]
        src_id = P.get("sursa", "productie")
        src = self.state.get(src_id) or {}
        spos = src.get("pos") or {}
        inch = (getattr(self, "_inchise", None) or {}).get(src_id, {})
        # 1) ieșirile: exact când iese sursa, la același preț și cu același motiv
        for sym in list(acc["pos"]):
            p = acc["pos"][sym]
            if sym in B.index and funding.get(sym):
                p["fund"] = p.get("fund", 0.0) + p["side"] * funding[sym] * p["units"] * float(B.loc[sym, "c"])
            x, sp = inch.get(sym), spos.get(sym)
            if x and int(x[0]) == int(p["t0"]):
                self._close(sid, acc, sym, x[1], ts, x[2], spreads)
            elif sp is None or int(sp.get("t0", -1)) != int(p["t0"]):  # sursa n-o mai are, fără ieșire la bară
                self._close(sid, acc, sym, float(B.loc[sym, "c"]) if sym in B.index else p["last"], ts, "sursa", spreads)
            else:
                p["held"], p["stop"], p["best"] = sp.get("held", p["held"]), sp.get("stop", p["stop"]), sp.get("best", p["best"])
        if acc["h_units"] and btc_px and funding.get(btc):
            acc["cash"] -= acc["h_units"] * btc_px * funding[btc]
        eq = self._equity(acc, B, btc, btc_px)
        acc["eq_max"] = max(float(acc.get("eq_max", START_EQ)), eq)
        acc["mdd_orar"] = max(float(acc.get("mdd_orar", 0.0)), 1.0 - eq / acc["eq_max"])
        brut = sum(p["units"] * p["last"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0.0)
        acc["expo_s"] = float(acc.get("expo_s", 0.0)) + brut / max(eq, 1e-9)
        acc["expo_n"] = int(acc.get("expo_n", 0)) + 1
        day = pd.Timestamp(ts + H, unit="ms").strftime("%Y-%m-%d")
        if day != acc["zi"]:
            acc["zi"], acc["zi_start"] = day, eq
            if acc["pauza"] and acc["pauza"] <= day:
                acc["pauza"] = None
        acc["peak"] = max(acc["peak"], eq)
        self.store.execute("INSERT OR REPLACE INTO lab_capital VALUES (?,?,?)", (sid, day, eq))
        noi = sorted((s, p) for s, p in spos.items() if int(p.get("t0", -1)) == int(ts) and s not in acc["pos"])
        total_hit = eq <= acc["peak"] * (1 - P["stop_total"])
        if (eq <= acc["zi_start"] * (1 - P["stop_zi"]) or total_hit) and not acc["pauza"]:
            for sym in list(acc["pos"]):
                px = float(B.loc[sym, "c"]) if sym in B.index else acc["pos"][sym]["last"]
                self._close(sid, acc, sym, px, ts, "stop total" if total_hit else "stop zilnic", spreads)
            if btc_px:
                self._set_hedge(acc, 0.0, btc_px, spreads.get(btc, 0.0005))
            acc["pauza"] = (pd.Timestamp(ts + H, unit="ms") + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            if total_hit:
                acc["stop_total"] += 1; acc["peak"] = eq
        if acc["pauza"]:
            for sym, p in noi:
                experiment_levier.inregistreaza(self.store, sid, ts, sym, p["side"], 0.0, "pauza", 0.0, 0.0, "pauza")
            return
        # 2) intrările: cele deschise de sursă la bara aceasta, cu mărimea × m
        if noi:
            eq_src = max(self._equity(src, B, btc, btc_px), 1e-9)
            open_risk = sum(p["risk"] for p in acc["pos"].values())
            room = min(eq - acc["zi_start"] * (1 - P["stop_zi"]), eq - acc["peak"] * (1 - P["stop_total"])) - open_risk
            used = sum(p["units"] * p["entry"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0)
            risc_max = 2.0 * float(P["risc"])  # risc_pe_tranzactie_pct al setărilor (P["risc"] e jumătatea lui)
            for sym, p in noi:
                m, sursa = self._m12_m(P, ts, sym, p["side"])
                sd = float(p["sd"])
                if m <= 0:
                    experiment_levier.inregistreaza(self.store, sid, ts, sym, p["side"], m, sursa, 0.0, 0.0, "m0")
                    continue
                frac = p["units"] * p["entry"] / eq_src
                notional = min(frac * m * eq, risc_max * eq / sd, max(room, 0.0) / sd, eq * P["levier"] - used,
                               eq * P["levier"] * 0.35)
                if notional < 10 or not np.isfinite(notional):
                    experiment_levier.inregistreaza(self.store, sid, ts, sym, p["side"], m, sursa, 0.0, 0.0, "risc")
                    continue
                q = {k: v for k, v in p.items() if k != "fund"}
                q.update({"units": notional / p["entry"], "risk": notional * sd, "m12": round(float(m), 4)})
                acc["cash"] -= notional * FEE
                acc["cost"] = acc.get("cost", 0.0) + notional * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
                acc["pos"][sym] = q
                experiment_levier.inregistreaza(self.store, sid, ts, sym, p["side"], m, sursa, notional, notional * sd,
                                                "deschisa")
                used += notional; room -= notional * sd
        self._hedge_account(acc, P, B, betas, btc, btc_px, spreads)

    # ---------- U3: variantele live ale regulii de intrare ----------
    def _u3_nota(self, acc, ts, side, inv):
        """Evidența intrărilor pe 24 h (toate, ca `engine._intrare_invatare`): [ts, latura, 1 = fără prag]."""
        ii = [x for x in (acc.get("u3_intrari") or []) if int(x[0]) > int(ts) - 24 * H]
        ii.append([int(ts), int(side), 1 if inv else 0])
        acc["u3_intrari"] = ii

    def _u3_lichide(self, acc, D, spreads, btc, ocupate: bool = False) -> pd.DataFrame:
        """Piețele pe care o intrare fără prag are voie să intre: spread < 1%, volum 24 h ≥ 250k USD (din cotații; fără
        cotații, doar spreadul), E_net cunoscut pe ambele laturi, fără poziție deschisă, nu BTC (instrumentul acoperirii).
        `ocupate=True` (rularea 24, brațele A și B): și piețele cu poziție deschisă, pentru clasamentul E_net."""
        if D.empty or "e_long_pb" not in D.columns or "e_short_pb" not in D.columns:
            return pd.DataFrame()
        d = D[~D.index.isin(([] if ocupate else list(acc["pos"])) + [btc])]
        el = pd.to_numeric(d["e_long_pb"], errors="coerce")
        es = pd.to_numeric(d["e_short_pb"], errors="coerce")
        sp = pd.Series([float((self._tick.get(x) or {}).get("spread") if (self._tick.get(x) or {}).get("spread")
                              is not None else spreads.get(x, np.nan)) for x in d.index], index=d.index, dtype=float)
        ok = np.isfinite(el) & np.isfinite(es) & np.isfinite(sp) & (sp < U3_SPREAD_MAX)
        if self._tick:
            vol = pd.Series([float((self._tick.get(x) or {}).get("vol24") or 0.0) for x in d.index], index=d.index)
            ok &= vol >= U3_VOLUM_MIN
        px = pd.to_numeric(d["c"], errors="coerce")
        ok &= np.isfinite(px) & (px > 0)
        return d[ok]

    def _u3_deschide(self, sid, acc, P, r, sym, side, ts, spreads, btc_px, eq, dd, frac, inv) -> bool:
        """O intrare U3 cu aceleași reguli de mărime ca producția din laborator (stop după ATR, riscul pe tranzacție ×
        `frac`, bugetul zilei și al stopului total, levierul), apoi umbra la mijloc."""
        rk = P["risc"] * float(frac) * (0.5 if dd >= 0.7 * P["stop_total"] else 1.0)
        open_risk = sum(p["risk"] for p in acc["pos"].values())
        room = min(eq - acc["zi_start"] * (1 - P["stop_zi"]), eq - acc["peak"] * (1 - P["stop_total"])) - open_risk
        used = sum(p["units"] * p["entry"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0)
        px = float(r["c"])
        sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
        risk = min(eq * rk, room)
        if side == 0 or not px == px or px <= 0 or risk < eq * 0.001 or not sd == sd or sd <= 0:
            acc["u3_refuzate"] = int(acc.get("u3_refuzate", 0) or 0) + 1
            return False
        notional = min(risk / sd, eq * P["levier"] - used, eq * P["levier"] * 0.35)
        if notional < 10:
            acc["u3_refuzate"] = int(acc.get("u3_refuzate", 0) or 0) + 1
            return False
        entry = px * (1 + side * (SLIP + spreads.get(sym, 0.0005) / 2))
        acc["cash"] -= notional * FEE
        acc["cost"] = acc.get("cost", 0.0) + notional * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
        acc["pos"][sym] = {"side": int(side), "entry": entry, "units": notional / entry, "stop": entry * (1 - side * sd),
                           "sd": sd, "best": entry, "t0": ts, "held": 0, "risk": risk, "last": px,
                           "clasa": str(r.get("clasa", "crypto")), "inv": bool(inv)}
        self._umbra_intrare(acc["pos"][sym], sym, px, spreads)
        self._u3_nota(acc, ts, side, inv)
        return True

    def _u3_top(self, sid, acc, P, D, ts, spreads, btc, btc_px, eq, dd):
        """U3 „Top K/bară”: primele K piețe lichide noi după E_net (latura = direcția semnalului; la semnal 0, latura
        cu E_net mai mare). Controlul „aleator”: K piețe din același set, latura la întâmplare (seed fix + bara)."""
        d = self._u3_lichide(acc, D, spreads, btc)
        k = min(int(P.get("top_k", 2)), int(P["max_poz"]) - len(acc["pos"]))
        if d.empty or k <= 0:
            return
        if P.get("intrare") == "aleator":
            rng = np.random.default_rng(SEED_ALEATOR + int(ts) // H)
            idx = rng.choice(len(d), size=min(k, len(d)), replace=False)
            alese = [(d.index[i], int(rng.choice([-1, 1]))) for i in sorted(idx)]
        else:
            en = pd.to_numeric(d["e_net_pb"], errors="coerce") if "e_net_pb" in d.columns else \
                np.maximum(pd.to_numeric(d["e_long_pb"]), pd.to_numeric(d["e_short_pb"]))
            d = d.assign(_en=en.fillna(-1e9)).sort_values("_en", ascending=False, kind="stable")
            alese = []
            for sym, r in d.head(k).iterrows():
                sem = float(r.get("semnal", 0.0) or 0.0)
                side = 1 if sem > 0 else -1 if sem < 0 else (1 if float(r["e_long_pb"]) >= float(r["e_short_pb"]) else -1)
                alese.append((sym, side))
        for sym, side in alese:
            self._u3_deschide(sid, acc, P, D.loc[sym], sym, side, ts, spreads, btc_px, eq, dd,
                              float(P.get("top_risc", 1.0)), True)

    def _u3_activ(self, sid, acc, P, D, ts, spreads, btc, btc_px, eq, dd):
        """U3 „Activitate minimă”: ca `engine._intrare_invatare` (U1), în contul brațului. Sub `activ_tinta` intrări în
        24 h (toate) și la cel puțin `activ_pas` ore de ultima, o intrare pe latura cu mai puține intrări fără prag (la
        egalitate, cea cu E_net mai mare), pe piața lichidă cu E_net maxim pe acea latură; ieșire la stop sau după 6 h."""
        ii = [x for x in (acc.get("u3_intrari") or []) if int(x[0]) > int(ts) - 24 * H]
        if len(ii) >= int(P.get("activ_tinta", 5)):
            return
        if ii and int(ts) - max(int(x[0]) for x in ii) < int(P.get("activ_pas", 4)) * H:
            return
        d = self._u3_lichide(acc, D, spreads, btc)
        if d.empty:
            return
        inv = [x for x in ii if int(x[2])]
        nl = sum(1 for x in inv if int(x[1]) > 0)
        ns = len(inv) - nl
        el, es = pd.to_numeric(d["e_long_pb"]), pd.to_numeric(d["e_short_pb"])
        side = (1 if nl < ns else -1) if nl != ns else (1 if float(el.max()) >= float(es.max()) else -1)
        sch = False
        if P.get("inv_regula") == "flex":  # brațul A (rularea 24): primul loc ocupat pe latura cerută → cealaltă latură
            side, sch, motiv = experiment_invatare.latura_flex(self._u3_lichide(acc, D, spreads, btc, ocupate=True),
                                                               acc["pos"], side, nl, ns)
            if not sch and (motiv == "primul loc e ocupat pe ambele laturi" or motiv.startswith("echilibrul")):
                nu = dict(acc.get("inv_flex_nu") or {})
                nu[motiv] = int(nu.get(motiv, 0)) + 1
                acc["inv_flex_nu"] = nu
        col = el if side > 0 else es
        for sym in col.sort_values(ascending=False, kind="stable").index[:5]:  # refuzată de risc → următoarea
            if self._u3_deschide(sid, acc, P, D.loc[sym], sym, side, ts, spreads, btc_px, eq, dd,
                                 float(P.get("activ_risc", 1.0)), True):
                if P.get("inv_regula") == "flex" and sch:
                    acc["inv_flex_n"] = int(acc.get("inv_flex_n", 0) or 0) + 1
                    experiment_invatare.noteaza(acc, "inv_flex", [int(ts), sym, int(side)])
                return

    def _u3_raport(self, sid, ctl_ret: np.ndarray) -> dict:
        """U3: comparația independentă de mărime — pb pe tranzacție (pe închidere și pe mijloc), intrări pe zi, LONG și
        SHORT separat, percentila față de controlul aleator de aceeași frecvență la același număr de tranzacții."""
        t = self.store.df("SELECT side, t0, t1, ret, motiv FROM lab_tranzactii WHERE strategie=?", (sid,))
        a = self.state.get(sid, {})
        out = {"tranzactii": int(len(t)), "refuzate_risc": int(a.get("u3_refuzate", 0) or 0),
               "intrari_24h": len(a.get("u3_intrari") or []), "pb_tranzactie": None, "percentila_aleator_pb": None}
        if t.empty:
            return out
        r = t["ret"].astype(float) * 1e4
        zile = max((int(t["t1"].max()) - int(t["t0"].min())) / 86_400_000, 1.0)
        out.update({"pe_zi": round(len(t) / zile, 1), "pb_tranzactie": round(float(r.mean()), 1),
                    "pb_mediana": round(float(r.median()), 1),
                    "long_n": int((t["side"] > 0).sum()), "short_n": int((t["side"] < 0).sum()),
                    "long_pb": round(float(r[t["side"] > 0].mean()), 1) if (t["side"] > 0).any() else None,
                    "short_pb": round(float(r[t["side"] < 0].mean()), 1) if (t["side"] < 0).any() else None,
                    "stop_pct": round(float((t["motiv"] == "stop").mean() * 100), 1)})
        if sid != CONTROL_U3 and len(ctl_ret) >= 10:
            rng = np.random.default_rng(SEED_ALEATOR)
            n = len(r)
            sim = rng.choice(ctl_ret, size=(int(max(200, min(2000, 2_000_000 // n))), n), replace=True).mean(axis=1)
            out["percentila_aleator_pb"] = round(float((sim < r.mean() / 1e4).mean() * 100), 1)
        return out

    def clasament(self, ts: int, D: pd.DataFrame, btc: str) -> pd.DataFrame:
        """Rangurile D2 la bara `ts` (închisă), numai din trecut: universul de 40 de altcoins și scorurile fiecărui braț.
        Calculat o dată pe bară și folosit de toate brațele (aceleași ore, același univers)."""
        if self._rank_cache is not None and self._rank_cache[0] == ts:
            return self._rank_cache[1]
        out = pd.DataFrame()
        cls = D["clasa"] if "clasa" in D.columns else pd.Series("crypto", index=D.index)
        elig = [s for s in D.index if str(cls.get(s, "crypto")) == "crypto" and _alt(s) and s != btc]
        if elig and btc:
            # Utilizează cheia (symbol, ts), fără parcurgerea întregii arhive pentru o fereastră de 15 zile.
            instrumente = list(dict.fromkeys(elig + [btc]))
            if getattr(self.store, "izolare_istoric", False) is True:
                # Aceeași fereastră (t-360h,t] și același univers, fără concurență
                # pe interpretorul motorului la citirea fiecărei lumânări.
                from .kraken_public_m31 import istoric_local
                cd = istoric_local(self.store, "clasament_lab", (int(ts)-360*H, int(ts)))
                cd = cd.loc[cd["symbol"].isin(instrumente)]
            else:
                chei = ",".join("?" for _ in instrumente)
                cd = self.store.df(f"SELECT symbol, ts, l, c, v FROM candles WHERE symbol IN ({chei}) AND ts > ? AND ts <= ?",
                                   (*instrumente, int(ts) - 360 * H, int(ts)))
            grid = np.arange(int(ts) - 359 * H, int(ts) + H, H, dtype=np.int64)
            C = cd.pivot_table(index="ts", columns="symbol", values="c").reindex(grid)
            if btc in C.columns and C[btc].notna().sum() >= 200 and np.isfinite(C[btc].iloc[-1]):
                usd = (cd.assign(u=cd["c"] * cd["v"]).pivot_table(index="ts", columns="symbol", values="u")
                       .reindex(grid).iloc[-336:])
                istoric = C.iloc[-336:].notna().sum()
                cand = [s for s in elig if s in C.columns and istoric.get(s, 0) >= 336 and np.isfinite(C[s].iloc[-1])]
                if cand:
                    zi = (np.arange(336) // 24)
                    med = usd[cand].fillna(0.0).groupby(zi).sum().median()
                    univ = list(med.sort_values(ascending=False, kind="mergesort").index[:40])
                    lr = np.log(C[univ + [btc]]).diff()
                    w = lr.iloc[-336:]
                    b = w[btc]
                    beta = {}
                    for s in univ:
                        ok = w[s].notna() & b.notna()
                        var = float(b[ok].var()) if ok.sum() > 100 else 0.0
                        beta[s] = float(np.clip(w[s][ok].cov(b[ok]) / var, 0.3, 2.0)) if var > 0 else 1.0
                    beta = pd.Series(beta)
                    w168 = lr[univ].iloc[-168:]
                    sig = w168.std().where(w168.notna().sum() >= 120)       # σ pe 168 h, minimum 120 de ore
                    r24 = np.log(C[univ].iloc[-2] / C[univ].iloc[-26])          # 24 h, fără ultima oră (skip 1)
                    rb24 = float(np.log(C[btc].iloc[-2] / C[btc].iloc[-26]))
                    r3 = np.log(C[univ].iloc[-1] / C[univ].iloc[-4])
                    rb3 = float(np.log(C[btc].iloc[-1] / C[btc].iloc[-4]))
                    ai = D["semnal_rang"] if "semnal_rang" in D.columns else D["semnal"]
                    rng = np.random.default_rng([SEED_ALEATOR, int(ts) // H])
                    out = pd.DataFrame({"b04_brut": r24, "b04_rez": r24 - beta * rb24,
                                        "b05": -(r3 - beta * rb3) / sig,
                                        "rang_ai": pd.to_numeric(ai.reindex(univ), errors="coerce"),
                                        "aleator": rng.permutation(len(univ)).astype(float),
                                        "sigma": sig, "beta": beta}, index=univ)
                    try:  # M8: prezicerile rețelelor neuronale, numai cele încheiate înainte de decizie
                        out = out.join(self._m8_preziceri(int(ts), univ))
                    except Exception as e:
                        if "_m8" not in self._erori:
                            self._erori.add("_m8")
                            self.store.log(f"Laboratorul: prezicerile rețelelor (M8) lipsesc la bara aceasta: {e}", "warn")
                    try:  # D10: grupurile corelate (336 h) și covarianța EWMA (72 h), cu BTC pentru acoperire
                        out["grup"] = _grupuri(w[univ])
                        self._cov = (int(ts), _cov_ewma(w))
                    except Exception as e:
                        if "_d10" not in self._erori:
                            self._erori.add("_d10")
                            self.store.log(f"Laboratorul: riscul D10 lipsește la bara aceasta: {e}", "warn")
                    try:  # D3 (B03): regimul pe ferestrele 48/72/120 h, pe universul barei
                        self._d3_regim(int(ts), C[univ], btc)
                    except Exception as e:
                        if "_d3" not in self._erori:
                            self._erori.add("_d3")
                            self.store.log(f"Laboratorul: regimul D3 lipsește la bara aceasta: {e}", "warn")
                    try:  # D4: rangul de preț B04 rezidual scalat în [-1, 1] + suplimentul de ±1
                        sup_f, sup_fb, zf, zb = self._d4_suplimente(int(ts), univ)
                        baza = _scalat(out["b04_rez"])
                        out["d4_fund"] = baza + sup_f
                        out["d4_fund_baza"] = baza + sup_fb
                        out["z_funding"], out["z_baza"] = zf, zb
                    except Exception as e:
                        if "_d4" not in self._erori:
                            self._erori.add("_d4")
                            self.store.log(f"Laboratorul: suplimentul D4 lipsește la bara aceasta: {e}", "warn")
                    try:  # D5 (B07): saltul eșuat și același salt fără confirmare
                        out = out.join(self._d5_semnale(int(ts), univ, cd, grid))
                    except Exception as e:
                        if "_d5" not in self._erori:
                            self._erori.add("_d5")
                            self.store.log(f"Laboratorul: semnalele D5 lipsesc la bara aceasta: {e}", "warn")
        self._rank_cache = (ts, out)
        return out

    def _m8_preziceri(self, ts: int, univ: list) -> pd.DataFrame:
        """M8: pe universul barei, cea mai nouă prezicere a fiecărei rețele, încheiată înainte de decizie (închiderea barei
        ts, adică ts + 1 h): rețeaua orară (`neuronal_pred`, ts' în [ts − 2 h, ts]: lumânarea ts' e închisă la ts' + 1 h ≤
        ts + 1 h) și cea la minut (`neuronal_pred_1m`, bara de 5 minute g cu g + 5 min ≤ ts + 1 h, din ultimele 30 de
        minute). `in_1m` = piața are prezicere la minut (universul comun al celor trei brațe M8 la 1 h); `aleator_1m` =
        ordinea controlului aleator, altă sămânță decât D2."""
        out = pd.DataFrame(index=list(univ), dtype=float)
        out["retea_ora"] = np.nan
        out["retea_minut"] = np.nan
        q = ",".join("?" * len(univ))
        for tab, col, lo, hi in (("neuronal_pred", "retea_ora", ts - M8_FER_ORA, ts),
                                 ("neuronal_pred_1m", "retea_minut", ts + H - M8_BARA_MIN - M8_FER_MIN,
                                  ts + H - M8_BARA_MIN)):
            if not univ or not self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (tab,)):
                continue
            r = self.store.df(f"SELECT ts, symbol, pred FROM {tab} WHERE ts >= ? AND ts <= ? AND symbol IN ({q})",
                              (int(lo), int(hi), *univ))
            if r is None or r.empty:
                continue
            r = r.sort_values("ts", kind="mergesort").drop_duplicates("symbol", keep="last").set_index("symbol")
            out[col] = pd.to_numeric(r["pred"], errors="coerce").reindex(out.index)
        out["in_1m"] = out["retea_minut"].notna().astype(float)
        out["aleator_1m"] = np.random.default_rng([SEED_ALEATOR, int(ts) // H, 1]).permutation(len(out)).astype(float)
        return out

    def m8_raport(self) -> dict:
        """M8: brațele conduse de rețele (și comparatorul B04 la 1 h), tranzacțiile închise în pb pe valoarea intrării,
        după TOATE costurile: `lab_tranzactii.ret` nu conține comisionul de intrare (5 pb, scăzut din numerar la
        deschidere; semnalat de [CONT]), așa că aici se scade. Pe închidere și pe mijlocul cotației (`lab_mijloc`), LONG și
        SHORT separat; față de controlul aleator și de comparatorul simplu pe ACEEAȘI perioadă (tranzacțiile lor deschise
        de la prima bară de rebalansare a brațului): diferența, t și percentila la același număr de tranzacții."""
        ids = sorted(set(M8_PERECHI) | {x for v in M8_PERECHI.values() for x in v if x})
        q = ",".join("?" * len(ids))
        tr = self.store.df(f"SELECT strategie, side, t0, t1, ret FROM lab_tranzactii WHERE strategie IN ({q})", tuple(ids))
        try:
            mj = self.store.df(f"SELECT strategie, side, t0, t1, notional, pnl_mijloc FROM lab_mijloc "
                               f"WHERE strategie IN ({q})", tuple(ids))
        except Exception:
            mj = pd.DataFrame(columns=["strategie", "side", "t0", "t1", "notional", "pnl_mijloc"])
        tr = tr.assign(pb=pd.to_numeric(tr["ret"], errors="coerce") * 1e4 - FEE * 1e4)
        mj = mj.assign(pb=pd.to_numeric(mj["pnl_mijloc"], errors="coerce")
                       / pd.to_numeric(mj["notional"], errors="coerce").clip(lower=1e-9) * 1e4 - FEE * 1e4)
        out = {}
        for sid, (ctl, cmp_) in M8_PERECHI.items():
            acc = self.state.get(sid) or {}
            if acc.get("m8_de_la") is None:  # brațul n-a ajuns încă la o oră de rebalansare
                continue
            t_start = int(acc["m8_de_la"])

            def sel(df, x):
                return df[(df["strategie"] == x) & (pd.to_numeric(df["t0"], errors="coerce") >= t_start)]

            a, am = sel(tr, sid), sel(mj, sid)
            r = {"de_la": int(t_start), "inchidere": m8_stat(a), "mijloc": m8_stat(am),
                 "rebalansari": int(acc.get("m8_rebal", 0) or 0), "sarite": int(acc.get("m8_sarite", 0) or 0),
                 "cost_usd": _m8_r(acc.get("cost", 0.0), 2), "deschise": len(acc.get("pos") or {})}
            for rol, x in (("control", ctl), ("comparator", cmp_)):
                if not x:
                    continue
                c, cm = sel(tr, x), sel(mj, x)
                r[rol] = {"id": x, "inchidere": m8_stat(c), "mijloc": m8_stat(cm),
                          "fata": m8_fata(a["pb"], c["pb"]), "fata_mijloc": m8_fata(am["pb"], cm["pb"])}
            out[sid] = r
        return out

    def _d3_regim(self, ts: int, alt: pd.DataFrame, btc: str) -> dict:
        """Regimul B03 la bara `ts` pe fiecare fereastră. BTC pe 60 de zile + încălzire (percentila 90 a volatilității
        pe 24 h), altcoins pe grila clasamentului (360 h). Spreadul median al universului intră când `inregistrari`
        are 30 de zile. Rezultatul rămâne în cache pe bară; brațele îl citesc cu `_d3_beta`."""
        n = D3_P_W + 24 + D3_SIG + 200
        grid = np.arange(int(ts) - (n - 1) * H, int(ts) + H, H, dtype=np.int64)
        b = self.store.df("SELECT ts, c FROM candles WHERE symbol=? AND ts > ? AND ts <= ?", (btc, int(grid[0]) - H, int(ts)))
        bs = b.set_index("ts")["c"].astype(float).reindex(grid)
        a = alt.reindex(grid)
        sp = None
        try:  # spreadul median al universului: numai cu 30 de zile de cotații la închiderea barelor
            mn = self.store.query("SELECT MIN(ts) FROM inregistrari")
            if mn and mn[0][0] is not None and int(mn[0][0]) <= int(ts) - D3_P_MIN * H:
                ir = self.store.df("SELECT ts, symbol, spread FROM inregistrari WHERE ts > ? AND ts <= ? AND spread > 0",
                                   (int(grid[0]) - H, int(ts)))
                ir = ir[ir["symbol"].isin(list(alt.columns))]
                sp = ir.groupby("ts")["spread"].median().reindex(grid)
        except Exception:
            sp = None
        out = {}
        for f in D3_FERESTRE:
            r = regim_b03(bs, a, f, sp).iloc[-1]
            out[f] = {"regim": int(r["regim"]), "tb": None if r["tb"] != r["tb"] else round(float(r["tb"]), 3),
                      "largime": None if r["largime"] != r["largime"] else round(float(r["largime"]), 3),
                      "stres": bool(r["stres"])}
        self._regim = (int(ts), out)
        return out

    def _d3_info(self, ts: int, fer: int = 72):
        if self._regim is None or self._regim[0] != int(ts):
            return None
        return self._regim[1].get(int(fer))

    def _d3_beta(self, ts: int, fer: int) -> float:
        """Beta țintă D3: +0,15 bull, −0,15 bear, 0 mixt/stres; regim necunoscut la bara aceasta = 0."""
        r = self._d3_info(ts, fer)
        return D3_BETA * {1: 1.0, -1: -1.0}.get(r["regim"], 0.0) if r else 0.0

    def _d3_contabil(self, acc, P, ts, D, btc, btc_px, eq):
        """Raportul pe regim (B03: „raportează fiecare regim și câte tranziții ai observat”), pe fiecare braț relativ:
        variația equity în bara care tocmai s-a închis se atribuie regimului cunoscut la începutul ei. La D3 și
        contribuția overlay-ului: overlay-ul ținut × randamentul BTC al barei, costul estimat separat."""
        if not D.empty and (self._regim is None or self._regim[0] != int(ts)):
            self.clasament(ts, D, btc)
        fer = int(P.get("d3") or 72)
        prev = acc.get("d3_prev")
        if prev is not None:
            rg = REGIMURI.get(prev[0], "lipsa")
            st = acc.setdefault("d3_reg", {})
            v = st.setdefault(rg, [0, 0.0])
            v[0] += 1
            v[1] += float(eq) - float(prev[1])
            if P.get("d3") and btc_px and prev[2]:
                ov = acc.setdefault("d3_ov_pnl", {})
                ov[rg] = float(ov.get(rg, 0.0)) + float(acc.get("d3_ov", 0.0)) * (float(btc_px) / float(prev[2]) - 1.0)
        info = self._d3_info(ts, fer)
        cur = info["regim"] if info else None
        if prev is not None and cur is not None and prev[0] is not None and cur != prev[0]:
            acc["d3_tranzitii"] = int(acc.get("d3_tranzitii", 0)) + 1
        acc["d3_prev"] = [cur, float(eq), float(btc_px) if btc_px else None]

    def _d5_semnale(self, ts: int, univ: list, cd: pd.DataFrame, grid: np.ndarray) -> pd.DataFrame:
        """B07 pe universul barei, numai din trecut. Saltul la bara j: r(3) = ln(C_j / C_j-3) față de σ orar pe 168 h
        care se termină înaintea saltului (la j-3, minimum 120 de ore), z_168(log(1 + volum USD)) al barei j față de cele
        168 de bare anterioare, Δlog(OI, 3 h) > 0 (instantaneele OI de la închiderea barelor j și j-3).
        „b07”: saltul la t-1 și confirmarea la t (închiderea t sub minimul barei t-1). „salt”: saltul la t, fără confirmare.
        Ambele cer spreadul de acum (închiderea t) sub percentila 75 proprie din cele 168 de ore anterioare."""
        C = cd.pivot_table(index="ts", columns="symbol", values="c").reindex(index=grid, columns=univ)
        L = cd.pivot_table(index="ts", columns="symbol", values="l").reindex(index=grid, columns=univ)
        U = (cd.assign(u=cd["c"] * cd["v"]).pivot_table(index="ts", columns="symbol", values="u")
             .reindex(index=grid, columns=univ))
        lr = np.log(C).diff()
        lu = np.log1p(U.clip(lower=0))
        n = len(grid)
        ir = self.store.df("SELECT ts, symbol, oi, spread FROM inregistrari WHERE ts > ? AND ts <= ?",
                           (int(ts) - 170 * H, int(ts)))
        ir = ir[ir["symbol"].isin(univ)]
        OI = ir.pivot_table(index="ts", columns="symbol", values="oi").reindex(index=grid[-6:], columns=univ)
        SP = ir[ir["spread"] > 0].pivot_table(index="ts", columns="symbol", values="spread").reindex(
            index=grid[-169:], columns=univ)
        sp_now, sp_ist = SP.iloc[-1], SP.iloc[:-1]
        p75 = sp_ist.quantile(0.75).where(sp_ist.notna().sum() >= 24)
        sp_ok = ~(sp_now >= p75)  # fără spread sau fără istoric: nu blochează (filtru de execuție, nu semnal)

        def salt(j):  # j: poziția barei saltului în grilă (n-1 = t, n-2 = t-1)
            r3 = np.log(C.iloc[j] / C.iloc[j - 3])
            w = lr.iloc[j - 3 - 167:j - 2]
            sig = w.std().where(w.notna().sum() >= 120)
            z3 = r3 / (sig * np.sqrt(3))
            zv = _z_robust(lu.iloc[j], lu.iloc[j - 168:j])
            oi1, oi0 = OI.loc[grid[j]], OI.loc[grid[j - 3]]
            doi = np.log(oi1.where(oi1 > 0) / oi0.where(oi0 > 0))
            ok_oi = (doi > 0) if D5_CERE_OI else (doi > 0) | doi.isna()
            return z3, zv, doi, (z3 > D5_SALT) & (zv > D5_ZVOL) & ok_oi

        z3a, zva, doia, sa = salt(n - 2)
        z3b, zvb, doib, sb = salt(n - 1)
        conf = C.iloc[n - 1] < L.iloc[n - 2]
        return pd.DataFrame({"d5_b07": (sa & conf & sp_ok).astype(float), "d5_salt": (sb & sp_ok).astype(float),
                             "d5_z3": z3a.where(sa & conf, z3b), "d5_zvol": zva.where(sa & conf, zvb),
                             "d5_doi": doia.where(sa & conf, doib)}, index=univ)

    def _d5_evenimente(self, sid, acc, P, B, D, ts, spreads, btc, dd):
        """D5: la fiecare oră, simbolurile cu condiția îndeplinită intră SHORT în locul shortului cel mai slab din coș
        (cel mai puțin negativ în clasamentul brațului), cu același risc; dacă simbolul era LONG în coș, poziția se
        închide întâi. Maximum un eveniment pe simbol în 24 h. Ținere 6 h sau stopul comun."""
        R = self.clasament(ts, D, btc)
        col = "d5_b07" if P.get("d5") == "b07" else "d5_salt"
        if R.empty or col not in R.columns:
            return
        ev = R.index[R[col] > 0]
        if not len(ev):
            return
        rang = R[P.get("rang", "b04_rez")] if P.get("rang", "b04_rez") in R.columns else pd.Series(dtype=float)
        ultim = acc.setdefault("d5_ultim", {})
        btc_px = float(B.loc[btc, "c"]) if btc in B.index else None
        rk = P["risc"] * (0.5 if dd >= 0.7 * P["stop_total"] else 1.0)
        for sym in sorted(ev, key=lambda s: -float(R.loc[s, "d5_z3"]) if R.loc[s, "d5_z3"] == R.loc[s, "d5_z3"] else 0.0):
            if int(ts) - int(ultim.get(sym, -10 ** 15)) < 24 * H:
                continue
            ultim[sym] = int(ts)
            acc["d5_semnale"] = acc.get("d5_semnale", 0) + 1
            cur = acc["pos"].get(sym)
            if cur is not None and cur["side"] < 0:
                acc["d5_deja_short"] = acc.get("d5_deja_short", 0) + 1
                continue
            if sym not in D.index or sym not in B.index:
                continue
            r = D.loc[sym]
            px = float(B.loc[sym, "c"])
            if not px == px or px <= 0:
                continue
            sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
            baza = [s for s, p in acc["pos"].items() if p["side"] < 0 and not p.get("ev")]
            vs = max(baza, key=lambda s: _scor(rang, s)) if baza else None
            risc_vs = acc["pos"][vs]["risk"] if vs else None
            px_vs = (float(B.loc[vs, "c"]) if vs in B.index else acc["pos"][vs]["last"]) if vs else None
            if vs:
                self._close(sid, acc, vs, px_vs, ts, "D5 înlocuit", spreads)
            if cur is not None:
                self._close(sid, acc, sym, px, ts, "D5 inversare", spreads)
                acc["d5_inversari"] = acc.get("d5_inversari", 0) + 1
            eq = self._equity(acc, B, btc, btc_px)
            open_risk = sum(p["risk"] for p in acc["pos"].values())
            room = min(eq - acc["zi_start"] * (1 - P["stop_zi"]), eq - acc["peak"] * (1 - P["stop_total"])) - open_risk
            used = sum(p["units"] * p["entry"] for p in acc["pos"].values()) + abs(acc["h_units"]) * (btc_px or 0.0)
            notional = min(risc_vs / sd if risc_vs else 0.25 * eq,       # același risc ca shortul înlocuit
                           eq * rk / sd, eq * P["levier"] - used, eq * P["levier"] * 0.35)
            risk = notional * sd
            if risk > room:
                notional, risk = room / sd, room
            if notional < 10 or risk < eq * 0.0005:
                continue
            entry = px * (1 - (SLIP + spreads.get(sym, 0.0005) / 2))
            acc["cash"] -= notional * FEE
            acc["cost"] = acc.get("cost", 0.0) + notional * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
            acc["pos"][sym] = {"side": -1, "entry": entry, "units": notional / entry, "stop": entry * (1 + sd), "sd": sd,
                               "best": entry, "t0": ts, "held": 0, "risk": risk, "last": px, "clasa": "crypto",
                               "rb": int(ts), "ev": 1, "ev_vs": vs, "ev_vs_px": px_vs, "ev_rau": 0.0}
            self._umbra_intrare(acc["pos"][sym], sym, px, spreads)
            acc["d5_intrari"] = acc.get("d5_intrari", 0) + 1

    def _rebalance_relativ(self, sid, acc, P, B, D, ts, spreads, btc, eq, dd):
        """D2: 2 LONG + 2 SHORT din ranguri distincte; se execută doar schimbarea față de țintă."""
        R = self.clasament(ts, D, btc)
        rang = P.get("rang", "b04_rez")
        sc = R[rang].dropna() if (not R.empty and rang in R) else pd.Series(dtype=float)
        m8 = str(sid).startswith("exp_m8")
        if P.get("univ") == "1m":  # M8: rețeaua la minut, controlul și comparatorul ei pe ACELEAȘI piețe
            in1 = R["in_1m"] if (not R.empty and "in_1m" in R.columns) else pd.Series(dtype=float)
            sc = sc[in1.reindex(sc.index).fillna(0.0).to_numpy(float) > 0]
        k = min(int(P.get("k", 2)), len(sc) // 2)
        if m8:
            acc.setdefault("m8_de_la", int(ts))  # prima bară de rebalansare: de aici se compară cu controlul
        if m8 and (k < int(P.get("k", 2)) or sc.nunique() <= 1):
            # M8: fără preziceri pentru tot coșul (rețeaua încă n-a rulat, aplicația a repornit): rebalansarea se sare;
            # pozițiile rămân (plasa de 12 h), nu se închide nimic și nu se alege la întâmplare
            acc["m8_sarite"] = int(acc.get("m8_sarite", 0) or 0) + 1
            return
        if m8:
            acc["m8_rebal"] = int(acc.get("m8_rebal", 0) or 0) + 1
        # D5: un eveniment încă deschis ocupă locul shortului pe care l-a înlocuit (nu e atins de rebalansare)
        ev = [s for s, p in acc["pos"].items() if p.get("ev")]
        sc = sc.drop(index=ev, errors="ignore")
        k_s = max(k - sum(1 for s in ev if acc["pos"][s]["side"] < 0), 0)
        if k <= 0 or sc.nunique() <= 1:  # fără rang (ex. umbra AI încă goală): nicio țintă, nu se alege la întâmplare
            tgt = {}
        else:
            sc = sc.sort_values(kind="mergesort")
            tgt = {**{s: -1 for s in sc.index[:k_s]}, **{s: 1 for s in sc.index[-k:]}}
        for sym in list(acc["pos"]):  # ce iese din țintă (sau își schimbă sensul) se închide la închiderea barei
            if acc["pos"][sym].get("ev"):
                continue
            if tgt.get(sym) != acc["pos"][sym]["side"]:
                px = float(B.loc[sym, "c"]) if sym in B.index else acc["pos"][sym]["last"]
                self._close(sid, acc, sym, px, ts, "rebalansare", spreads)
            else:
                acc["pos"][sym]["rb"] = int(ts)
        eq = self._equity(acc, B, btc, float(B.loc[btc, "c"]) if btc in B.index else None)
        rk = P["risc"] * (0.5 if dd >= 0.7 * P["stop_total"] else 1.0)
        open_risk = sum(p["risk"] for p in acc["pos"].values())
        room = min(eq - acc["zi_start"] * (1 - P["stop_zi"]), eq - acc["peak"] * (1 - P["stop_total"])) - open_risk
        used = sum(p["units"] * p["entry"] for p in acc["pos"].values()) + abs(acc["h_units"]) * \
            (float(B.loc[btc, "c"]) if btc in B.index else 0.0)
        marime = P.get("marime")
        if marime:  # D10: mărimea după stop pentru fiecare simbol din țintă, apoi (stop_vol) scalarea la σ_p
            nf = {}
            for sym in tgt:
                if sym in D.index:
                    r = D.loc[sym]
                    sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
                    dist = sd + FEE + SLIP + spreads.get(sym, 0.0005) / 2 + D10_GAP
                    nf[sym] = (eq * rk / dist, sd, dist)
            scala = 1.0
            if marime == "stop_vol" and nf:
                scala, sig = self._d10_scala(ts, tgt, nf, R, btc, P, eq)
                if sig is not None:
                    acc["d10_n"] = acc.get("d10_n", 0) + 1
                    acc["d10_scala_s"] = acc.get("d10_scala_s", 0.0) + scala
                    acc["d10_sigma_s"] = acc.get("d10_sigma_s", 0.0) + sig
            # riscul pe grup corelat (același sens) ≤ 0,5%: bugetul grupului se împarte între membrii lui din țintă, ca
            # fiecare simbol din țintă să intre (fără tăiere de tranzacții); pozițiile deja deschise nu se redimensionează
            grp = R["grup"] if "grup" in R.columns else pd.Series(dtype=float)
            gfac, tot = {}, {}
            for sym in nf:
                g = grp.get(sym)
                key = (tgt[sym], g) if (g is not None and g == g) else (tgt[sym], "_" + sym)
                tot[key] = tot.get(key, 0.0) + nf[sym][0] * nf[sym][2]
                gfac[sym] = key
            gfac = {sym: min(1.0, D10_RISC_GRUP * eq / tot[key]) if tot[key] > 0 else 1.0 for sym, key in gfac.items()}
        for side in (1, -1):
            leg = [s for s, d in tgt.items() if d == side]
            inv = {s: 1.0 / max(float(R.loc[s, "sigma"]) if R.loc[s, "sigma"] == R.loc[s, "sigma"] else 0.01, 1e-4)
                   for s in leg}
            for sym in leg:
                if sym in acc["pos"] or sym not in D.index:
                    continue
                r = D.loc[sym]
                px = float(B.loc[sym, "c"]) if sym in B.index else float(r["c"])
                if not px == px or px <= 0:
                    continue
                sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
                if marime:
                    if sym not in nf:
                        continue
                    n0, sd, dist = nf[sym]
                    if gfac[sym] < min(scala, 1.0):  # plafoanele se aplică simultan; se numără când grupul e cel mai strâns
                        acc["d10_grup"] = acc.get("d10_grup", 0) + 1
                    notional = min(n0 * min(scala, gfac[sym]), eq * min(float(P["levier"]), D10_BRUT) - used,
                                   eq * P["levier"] * 0.35)
                    risk = notional * dist
                    if risk > room:
                        notional, risk = room / dist, room
                    if notional < 10:  # fără prag de risc: cele două brațe D10 au aceleași intrări
                        continue
                else:
                    notional = min(0.5 * eq * inv[sym] / sum(inv.values()) * len(leg) / max(k, 1),  # brut 1×, inv. vol
                                   eq * rk / sd,                                  # riscul pe tranzacție (limita ta)
                                   eq * P["levier"] - used, eq * P["levier"] * 0.35)
                    risk = notional * sd
                    if risk > room:
                        notional, risk = room / sd, room
                    if notional < 10 or risk < eq * 0.0005:
                        continue
                entry = px * (1 + side * (SLIP + spreads.get(sym, 0.0005) / 2))
                acc["cash"] -= notional * FEE
                acc["cost"] = acc.get("cost", 0.0) + notional * (FEE + SLIP + spreads.get(sym, 0.0005) / 2)
                acc["pos"][sym] = {"side": side, "entry": entry, "units": notional / entry,
                                   "stop": entry * (1 - side * sd), "sd": sd, "best": entry, "t0": ts, "held": 0,
                                   "risk": risk, "last": px, "clasa": "crypto", "rb": int(ts)}
                self._umbra_intrare(acc["pos"][sym], sym, px, spreads)
                acc["intrari_cos"] = acc.get("intrari_cos", 0) + 1
                used += notional; room -= risk

    def _d10_scala(self, ts, tgt: dict, nf: dict, R: pd.DataFrame, btc: str, P: dict, eq: float) -> tuple:
        """D10 (B19): σ_p zilnic ex ante al țintei la mărimea după stop, cu acoperirea BTC (h = −Σ w·β) dacă brațul o
        are; scala = min(1; 0,5% / σ_p). σ_p = √(24 · wᵀ Σ w), Σ = covarianța EWMA orară (72 h) a barei `ts`."""
        cov = self._cov[1] if (self._cov is not None and self._cov[0] == int(ts)) else None
        if cov is None:
            return 1.0, None
        w = pd.Series({s: tgt[s] * nf[s][0] / max(eq, 1e-9) for s in nf if s in cov.index}, dtype=float)
        if w.empty:
            return 1.0, None
        if P.get("acoperire") and btc in cov.index:
            bet = R["beta"].reindex(w.index).fillna(1.0) if "beta" in R.columns else pd.Series(1.0, index=w.index)
            w[btc] = -float((w * bet).sum())
        S = cov.loc[w.index, w.index].to_numpy(float)
        v = w.to_numpy(float)
        sig = math.sqrt(max(float(v @ S @ v), 0.0) * 24.0)
        if not sig > 0:
            return 1.0, None
        return min(1.0, D10_VOL_TINTA / sig), sig

    def _hedge_account(self, acc, P, B, betas, btc, btc_px, spreads, extra_usd: float = 0.0):
        """Acoperirea BTC la beta 0 (+ `extra_usd`, overlay-ul D3 în USD). Întoarce acoperirea beta 0 în USD."""
        if not btc_px:
            return 0.0
        if not P["acoperire"]:
            if acc["h_units"]:
                self._set_hedge(acc, 0.0, btc_px, spreads.get(btc, 0.0005))
            return 0.0
        n = 0.0
        for s, p in acc["pos"].items():
            if s == btc or p.get("clasa", "crypto") != "crypto":
                continue
            px = float(B.loc[s, "c"]) if s in B.index else p["last"]
            n -= p["side"] * p["units"] * px * betas.get(s, 1.0)
        tgt = (n + float(extra_usd or 0.0)) / btc_px
        if abs(tgt) * btc_px < 10:
            tgt = 0.0
        cur = acc["h_units"]
        if (tgt == 0 and cur != 0) or abs(tgt - cur) > 0.25 * max(abs(tgt), abs(cur), 1e-12):
            self._set_hedge(acc, tgt, btc_px, spreads.get(btc, 0.0005))
        return n

    # ---------- pozițiile de studiu ----------
    def _step_study(self, B, D, ts, settings, spreads, regime):
        P = params_from_settings(settings)
        acc = self.state.setdefault("_studiu", {"pos": {}})
        rows = []
        for sym in list(acc["pos"]):
            if sym not in B.index:
                continue
            p, b = acc["pos"][sym], B.loc[sym]
            side, e = p["side"], p["entry"]
            why = None
            adverse = float(b["l"]) if side > 0 else float(b["h"])
            if (side > 0 and adverse <= p["stop"]) or (side < 0 and adverse >= p["stop"]):
                px = min(p["stop"], float(b["o"])) if side > 0 else max(p["stop"], float(b["o"])); why = "stop"
            else:
                fav = float(b["h"]) if side > 0 else float(b["l"])
                p["best"] = max(p["best"], fav) if side > 0 else min(p["best"], fav)
                if side * (p["best"] - e) / e >= p["sd"]:
                    trail = p["best"] * (1 - side * P["urmarire_k"] * p["sd"])
                    p["stop"] = max(p["stop"], e, trail) if side > 0 else min(p["stop"], e, trail)
                p["held"] += 1
                if p["held"] >= P["tinere"]:
                    px, why = float(b["c"]), "timp"
            if why:
                fill = px * (1 - side * (SLIP + spreads.get(sym, 0.0005) / 2))
                ret = side * (fill - e) / e - FEE * 2
                f = p["f"]
                rows.append((sym, side, p["t0"], ts, ret, why, *f))
                del acc["pos"][sym]
        if rows:
            self.store.executemany("INSERT INTO studiu_pozitii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
        if D.empty:
            return
        for sym, r in D.iterrows():
            if sym in acc["pos"] or abs(float(r["semnal"])) < 0.05 or not float(r["c"]) == float(r["c"]):
                continue
            side = int(np.sign(r["semnal"]))
            px = float(r["c"])
            entry = px * (1 + side * (SLIP + spreads.get(sym, 0.0005) / 2))
            sd = stop_distance(float(r["atr_pct"]), float(r["vol24"]), 6, P["stop_mult"])
            f = [float(r["semnal"]), float(r["consens"]), float(r["vol24"] or 0), float(r["atr_pct"] or 0),
                 float(spreads.get(sym, 0.0005)), str(r.get("clasa", "crypto")), float(regime if regime is not None else -1),
                 float(pd.Timestamp(ts, unit="ms").hour), float(r.get("miscare_asteptata", 0.0))] + \
                [float(r.get(v, 0.0) or 0.0) for v in ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric")]
            acc["pos"][sym] = {"side": side, "entry": entry, "stop": entry * (1 - side * sd), "sd": sd, "best": entry,
                               "t0": ts, "held": 0, "f": f}

    # ---------- rapoarte și promovare ----------
    def ranking(self, settings: dict, min_days: int = 0) -> list:
        eq = self.store.df("SELECT strategie, zi, equity FROM lab_capital ORDER BY zi")
        tr = self.store.df("SELECT strategie, COUNT(*) AS n, AVG(pnl > 0) AS win FROM lab_tranzactii GROUP BY strategie")
        ls = self.store.df("SELECT strategie, side, COUNT(*) AS n, SUM(pnl) AS pnl FROM lab_tranzactii GROUP BY strategie, side")
        ctl = self.store.df("SELECT pnl FROM lab_tranzactii WHERE strategie=?", (CONTROL_ALEATOR,))["pnl"].to_numpy(float)
        n_ref = len(ctl)
        tot = self.store.df("SELECT strategie, SUM(pnl) AS pnl FROM lab_tranzactii GROUP BY strategie").set_index("strategie")["pnl"]
        st = self.store.df("SELECT id, nume, params, adaugat, sursa FROM lab_strategii WHERE activ=1")
        out = []
        prod = eq[eq["strategie"] == "productie"].set_index("zi")["equity"]
        mij = self._umbra_mijloc()
        ctl_u3 = self.store.df("SELECT ret FROM lab_tranzactii WHERE strategie=?", (CONTROL_U3,))["ret"].to_numpy(float)
        for r in st.itertuples(index=False):
            e = eq[eq["strategie"] == r.id].set_index("zi")["equity"]
            if len(e) < max(min_days, 1):
                continue
            dd = float(((e.cummax() - e) / e.cummax()).max() * 100) if len(e) else 0.0
            n = tr[tr["strategie"] == r.id]
            vs = None
            if r.id != "productie" and len(e) >= 2 and len(prod) >= 2:
                common = e.index.intersection(prod.index)
                if len(common) >= 2:
                    vs = round(float((e[common].iloc[-1] / e[common].iloc[0] - prod[common].iloc[-1] / prod[common].iloc[0]) * 100), 2)
            x = self._raport_brat(r.id, e, n, ls, tot, ctl, n_ref)
            x["mijloc"] = mij.get(r.id)  # umbra la mijloc: același set de tranzacții, umplerea la (bid+ask)/2
            if r.id in self._m8:
                x["m8"] = self._m8[r.id]  # M8: rețeaua față de controlul aleator și comparatorul simplu
            if r.id in experiment_levier.BRATE and self._m12:  # M12 (b): brațele oglindă și perechea pe aceleași intrări
                x["m12"] = {**((self._m12.get("brate") or {}).get(r.id) or {}),
                            "pereche": self._m12.get("pereche") if r.id == experiment_levier.LEVIER else
                            self._m12.get("aleator") if r.id == experiment_levier.ALEATOR else None}
            if r.id in experiment_invatare.BRATE and self._inv:  # rularea 24: A / B față de controlul pornit odată
                x["invatare"] = (self._inv.get("brate") or {}).get(r.id)
            # prima măsurătoare: intrările brațului față de aleatorul de pe aceeași bară (scenariile M3)
            x["oportunitati"] = (self._opp.get("brate") or {}).get(r.id)
            pr = {}
            try:
                pr = json.loads(r.params) if r.params else {}
            except (TypeError, ValueError):
                pass
            u1 = r.id == "productie" or _cu_u1(pr)
            if str(r.id).startswith("exp_u3") or u1:  # pb pe tranzacție față de același control aleator (2/bară)
                try:
                    x["u3"] = self._u3_raport(r.id, ctl_u3)
                    if u1:
                        x["u3"]["intrari_u1"] = int((self.state.get(r.id) or {}).get("u1_n", 0) or 0)
                except Exception as e:
                    x["u3"] = {"eroare": str(e)[:120]}
            out.append({**x, "id": r.id, "nume": r.nume, "params": r.params, "sursa": r.sursa, "zile": int(len(e)),
                        "adaugat": int(r.adaugat), "tranzactii": int(n["n"].iloc[0]) if len(n) else 0,
                        "castigatoare_pct": round(float(n["win"].iloc[0]) * 100, 1) if len(n) and n["win"].iloc[0] == n["win"].iloc[0] else None,
                        "rezultat_pct": round((float(e.iloc[-1]) / START_EQ - 1) * 100, 2) if len(e) else 0.0,
                        "scadere_max_pct": round(dd, 2), "fata_de_productie_pct": vs,
                        "stopuri_totale": int((self.state.get(r.id) or {}).get("stop_total", 0) or 0),
                        "validare": (self._valid[1] or {}).get("brate", {}).get(r.id)})
        out.sort(key=lambda x: -x["rezultat_pct"])
        return out

    def validare_raport(self) -> dict:
        """Raportul orar al validării (protocol C): registrul tuturor încercărilor, LCB 95% și DSR pe braț, PBO, ultima
        triere de promovare. Se calculează o dată pe bară (panoul îl cere la fiecare minut)."""
        if self._valid[1] is None or self._valid[0] != self.last_bar:
            try:
                self._valid = (self.last_bar, validare.raport(self.store))
            except Exception as e:
                return {"eroare": str(e)[:200], "triere": self._triere, "scenarii": self._scen.get("raport"),
                        "m8": self._m8, "oportunitati": self._opp, "m12": self._m12, "examen2": self._ex2,
                        "cotatii": self._cot, "k3": self._k3, "invatare": self._inv, "m9": self._m9,
                        "atributie": self._p4, "n3": self._n3, "n3c": self._n3c, "u1": self._u1}
        return {**self._valid[1], "triere": self._triere, "scenarii": self._scen.get("raport"), "m8": self._m8,
                "oportunitati": self._opp, "m12": self._m12, "examen2": self._ex2, "cotatii": self._cot, "k3": self._k3,
                "invatare": self._inv, "m9": self._m9, "atributie": self._p4, "n3": self._n3, "n3c": self._n3c, "u1": self._u1}

    def _raport_brat(self, sid, e, n, ls, tot, ctl, n_ref) -> dict:
        """Raportul cerut de protocol pentru fiecare braț: număr natural de tranzacții, LONG și SHORT separat, cost,
        P&L la număr egal (pe tranzacție × numărul controlului aleator), percentila față de controlul aleator la același
        număr de tranzacții (bootstrap din tranzacțiile controlului) și ponderea celor mai bune 5 zile."""
        nn = int(n["n"].iloc[0]) if len(n) else 0
        sub = ls[ls["strategie"] == sid]
        lo, sh = sub[sub["side"] > 0], sub[sub["side"] < 0]
        pnl = float(tot.get(sid, 0.0) or 0.0)
        out = {"long_n": int(lo["n"].sum()), "long_pnl": round(float(lo["pnl"].sum()), 2),
               "short_n": int(sh["n"].sum()), "short_pnl": round(float(sh["pnl"].sum()), 2),
               "cost_usd": round(float(self.state.get(sid, {}).get("cost", 0.0)), 2),
               "funding_usd": round(float(self.state.get(sid, {}).get("fund_usd", 0.0)), 2),
               "intrari_cos": int(self.state.get(sid, {}).get("intrari_cos", 0) or 0),
               "pnl_pe_tranzactie": round(pnl / nn, 3) if nn else None,
               "pnl_la_n_egal": round(pnl / nn * n_ref, 2) if nn and n_ref else None,
               "percentila_aleator": None, "top5_zile_pct": None}
        a = self.state.get(sid, {})
        if str(sid).startswith("exp_d5") or a.get("d5_ev"):  # D5: evenimentele față de shortul înlocuit (comparatorul pereche)
            ev = a.get("d5_ev") or []
            inc = [x[4] - x[5] for x in ev if x[5] is not None]
            out["d5"] = {"semnale": int(a.get("d5_semnale", 0)), "intrari": int(a.get("d5_intrari", 0)),
                         "inchise": len(ev), "deja_short": int(a.get("d5_deja_short", 0)),
                         "inversari_long": int(a.get("d5_inversari", 0)),
                         "pnl_usd": round(float(sum(x[7] for x in ev)), 2),
                         "incremental_pb": round(float(np.mean(inc)) * 1e4, 1) if inc else None,
                         "incremental_pozitive": f"{sum(1 for x in inc if x > 0)}/{len(inc)}" if inc else None,
                         "squeeze_max_pb": round(max(x[6] for x in ev) * 1e4, 1) if ev else None}
        # D10 și protocolul („limite de cont”): risc pe zile, scăderea pe equity orar, expunerea brută, costul pe capital
        out["scadere_max_orara_pct"] = round(float(a.get("mdd_orar", 0.0)) * 100, 2)
        out["expunere_medie"] = round(float(a["expo_s"]) / int(a["expo_n"]), 3) if int(a.get("expo_n", 0) or 0) else None
        out["cost_pe_capital_pct"] = round(float(a.get("cost", 0.0)) / START_EQ * 100, 2)
        out.update({"medie_zi_pct": None, "sharpe_zi": None, "es95_zi_pct": None})
        if len(e) >= 2:
            rz = pd.concat([pd.Series([float(e.iloc[0]) / START_EQ - 1.0]), e.pct_change().dropna().reset_index(drop=True)])
            kk = max(1, int(math.ceil(0.05 * len(rz))))
            out["medie_zi_pct"] = round(float(rz.mean()) * 100, 3)
            out["es95_zi_pct"] = round(float(rz.sort_values().head(kk).mean()) * 100, 3)  # media celor mai rele 5% zile
            sd_z = float(rz.std())
            out["sharpe_zi"] = round(float(rz.mean()) / sd_z, 3) if sd_z > 0 else None  # randament la aceeași unitate de risc
        if int(a.get("d10_n", 0) or 0) or str(sid).startswith("exp_d10"):
            n10 = int(a.get("d10_n", 0) or 0)
            out["d10"] = {"rebalansari_scalate": n10, "taieri_grup": int(a.get("d10_grup", 0) or 0),
                          "scala_medie": round(float(a.get("d10_scala_s", 0.0)) / n10, 3) if n10 else None,
                          "sigma_p_zi_medie_pct": round(float(a.get("d10_sigma_s", 0.0)) / n10 * 100, 2) if n10 else None}
        if a.get("d3_reg") or str(sid).startswith("exp_d3"):  # B03/D3: fiecare regim și tranzițiile observate
            out["regim"] = {k: {"ore": int(v[0]), "pnl_usd": round(float(v[1]), 2)} for k, v in (a.get("d3_reg") or {}).items()}
            out["regim_tranzitii"] = int(a.get("d3_tranzitii", 0) or 0)
            if str(sid).startswith("exp_d3"):
                ov = a.get("d3_ov_pnl") or {}
                out["d3"] = {"overlay_pnl_usd": {k: round(float(v), 2) for k, v in ov.items()},
                             "overlay_total_usd": round(float(sum(ov.values())), 2),
                             "overlay_cost_estimat_usd": round(float(a.get("d3_cost", 0.0)), 2),
                             "overlay_acum_usd": round(float(a.get("d3_ov", 0.0)), 2),
                             "regim_acum": REGIMURI.get((a.get("d3_prev") or [None])[0], "lipsa")}
        if nn and n_ref >= 10 and sid != CONTROL_ALEATOR:
            rng = np.random.default_rng(SEED_ALEATOR)
            reps = int(max(200, min(1000, 2_000_000 // nn)))  # panoul cere raportul la fiecare minut: calcul plafonat
            sim = rng.choice(ctl, size=(reps, nn), replace=True).sum(axis=1)
            out["percentila_aleator"] = round(float((sim < pnl).mean() * 100), 1)
        if len(e) >= 2:
            d = e.diff().dropna()
            first = float(e.iloc[0]) - START_EQ
            d = pd.concat([pd.Series([first]), d.reset_index(drop=True)])
            s = float(d.sum())
            if abs(s) > 1e-9:
                out["top5_zile_pct"] = round(float(d.sort_values(ascending=False).head(5).sum()) / s * 100, 1)
        return out

    def promotion_candidate(self, min_days=30, min_trades=100, t_min=2.5):
        """La 30 de zile doar triere: randamente zilnice mai bune decât producția cu t ≥ 2,5, minimum 100 de tranzacții,
        fără scădere mai mare. Promovarea cere apoi validarea statistică (protocol C, `validare.verdict`): Holm sau SPA
        pe toată familia comparată cu producția, LCB 95% zilnic > 0 (bootstrap staționar și HAC) și DSR ≥ 0,95 cu toate
        încercările din registru. Prima strategie triată (după t) care trece tot este candidatul; altfel niciuna."""
        self._triere = []
        eq = self.store.df("SELECT strategie, zi, equity FROM lab_capital ORDER BY zi")
        if eq.empty:
            return None
        piv = eq.pivot(index="zi", columns="strategie", values="equity")
        if "productie" not in piv:
            return None
        rp = piv["productie"].pct_change()
        dd_p = float(((piv["productie"].cummax() - piv["productie"]) / piv["productie"].cummax()).max())
        triate, familie = [], []
        for r in self.ranking({}, min_days=min_days):
            if r["id"] == "productie" or r["sursa"] in ("fosta",):
                continue
            if str(r["sursa"]).startswith("experiment"):  # nu au echivalent în setări; verdictul: validarea statistică
                continue
            d = (piv[r["id"]].pct_change() - rp).dropna()
            if len(d) < min_days or d.std() == 0:
                continue
            familie.append(r["id"])  # toată familia comparată cu producția intră în Holm/SPA, nu doar cele triate
            if r["tranzactii"] < min_trades:
                continue
            t = float(d.mean() / d.std() * math.sqrt(len(d)))
            dd_s = r["scadere_max_pct"] / 100
            if t >= t_min and dd_s <= dd_p + 0.02:
                triate.append({**r, "t": round(t, 2)})
        for c in sorted(triate, key=lambda x: -x["t"]):
            try:
                v = validare.verdict(self.store, c["id"], familie)
            except Exception as e:
                v = {"trece": False, "motive": [f"validarea nu a putut rula: {str(e)[:120]}"]}
            self._triere.append({"id": c["id"], "nume": c["nume"], "t": c["t"], "zile": c["zile"],
                                 "trece": bool(v.get("trece")), "motive": v.get("motive", []),
                                 **{k: v.get(k) for k in ("holm_p", "spa_p", "lcb95_zi_pct", "lcb95_hac_zi_pct", "dsr",
                                                          "n_incercari", "familie")}})
            if v.get("trece"):
                return {**c, "validare": v}
        return None

    def promote(self, cand: dict, settings: dict) -> dict:
        """Setările noi pentru aplicație (doar parametrii de strategie, niciodată limitele tale de risc)."""
        p = json.loads(cand["params"])
        changes = {PARAM_SETARI[k]: v for k, v in p.items() if k in PARAM_SETARI}
        old = {k: settings.get(PARAM_SETARI[k]) for k in p if k in PARAM_SETARI}
        # vechea producție rămâne în laborator, ca să se vadă dacă schimbarea a fost bună
        self._insert(_new_id("f"), f"Fostă producție ({time.strftime('%d.%m.%Y')})",
                     {k: old[k] for k in old}, "fosta")
        self.store.execute("UPDATE lab_strategii SET activ=0 WHERE id=?", (cand["id"],))
        # contul strategiei promovate devine contul producției, ca istoria comparației să continue
        if cand["id"] in self.state:
            self.state["productie"] = self.state.pop(cand["id"])
        self.store.execute("DELETE FROM lab_capital WHERE strategie='productie'")
        self.store.execute("UPDATE lab_capital SET strategie='productie' WHERE strategie=?", (cand["id"],))
        self._save()
        return changes

    def study_report(self, days: int = 7) -> dict:
        since = int(time.time() * 1000) - days * 86400_000
        d = self.store.df("SELECT ret, semnal, consens, clasa, motiv FROM studiu_pozitii WHERE t1 >= ?", (since,))
        open_n = len(self.state.get("_studiu", {}).get("pos", {}))
        if d.empty:
            return {"deschise": open_n, "inchise": 0}
        d["forta"] = pd.cut(d["semnal"].abs(), [0, 0.15, 0.25, 0.35, 1.0], labels=["slab", "mediu", "bun", "puternic"])
        g = d.groupby("forta", observed=True)["ret"].agg(["count", "mean"])
        return {"deschise": open_n, "inchise": int(len(d)), "castig_mediu_pct": round(float(d["ret"].mean()) * 100, 3),
                "castigatoare_pct": round(float((d["ret"] > 0).mean()) * 100, 1),
                "pe_forta": {str(k): {"n": int(v["count"]), "castig_mediu_pct": round(float(v["mean"]) * 100, 3)}
                             for k, v in g.iterrows()}}
