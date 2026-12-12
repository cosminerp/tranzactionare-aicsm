"""[AI] Direcția pieței separat de selecție (lista veche, M4 [AI]; protocol B04 / B11, C „Arhitectura”; rularea 48: vocile de
preț spun „scade” pe aproape toate piețele și greșesc împreună când piața urcă, deși ordonează piețele aproape independent).

Întrebarea: din ce câștigă (sau pierde) ansamblul — din NIVELUL comun al barei (o pariere pe direcția întregii piețe, aceeași
pentru toate piețele) sau din SELECȚIE (care piață e mai tare / mai slabă decât celelalte în aceeași bară)? Mandatul cere un
model pentru factorul comun și unul pentru selecția relativă, raportate separat (IC, net), combinate doar la dimensionare și
acoperire. Modulul măsoară, numai citire, influența pe ordine = zero (`brain.decide` neatins):

  1. Datele: aceleași ca `voci_grupare` (fotografia deciziei, Kronos din `predictions`, eticheta netă matură h = 6 din
     `lab_scenarii`), dar cu TOATE barele fotografiate: semnalul ansamblului e cel salvat (cel cu care s-a decis); refacerea
     lui din voci + ponderile barei e verificată unde ponderile simple există. Numai piețele lichide (spread < 1%) cu etichetă.
  2. Descompunerea pe fiecare bară t, pentru ansamblu și pentru fiecare voce: nivelul c_t = media semnalului pe piețele barei,
     selecția e_it = s_it − c_t. Eticheta la fel: mișcarea pieței m_t = media randamentului brut h = 6 pe piețele barei,
     mișcarea proprie = brut − m_t. Raportate separat:
       • partea comună a semnalului = Σ n_t·c_t² / Σ s² (față de 0, semnalul neutru: un nivel constant „scade” contează;
         varianța dintre bare singură l-ar ascunde — încercare picată în test, notată) și semnul nivelului (câte bare spun
         „scade”); `variatie_nivel` = varianța dintre bare / varianța totală, separat;
       • IC de selecție = media pe bare a corelației Spearman între piețe (semnal vs brut; nivelul nu schimbă rangurile);
       • IC de direcție = Spearman pe bare între c_t și m_t, plus nimerirea semnului; IC95 prin bootstrap pe zile.
  3. Netul la frecvență egală (aceleași K = 4 tranzacții pe bară, aceleași piețe lichide, după costuri, h = 6):
       • „actual”   — top K după |s|, latura = semnul lui s (cum alege ansamblul azi);
       • „selecție” — top K după |s − c_t|, latura = semnul abaterii (nivelul scos);
       • „neutru”   — ⌈K/2⌉ LONG cu abaterea cea mai mare + ⌊K/2⌋ SHORT cu cea mai mică (coș fără direcție).
     Diferența actual − selecție = cât aduce (sau costă) nivelul comun la același număr de tranzacții.
  4. Modelul de direcție, separat: reguli fixate aici, numai cu informație de până la T — „vocile” (semnul lui c_t al
     ansamblului), „mom6” / „mom24” (semnul mișcării pieței în ultimele 6 / 24 h, din etichetele deja mature la T), „rev24”
     (invers), „btc24” (mișcarea BTC în 24 h), „long”, „short”, „plat” (fără expunere). Netul unei reguli pe bară = coșul
     tuturor piețelor lichide LONG (media net_long) sau SHORT (media net_short), deci cu costurile fiecărei piețe.
     Walk-forward cu purjare 24 h: pentru fiecare zi, regula cu cel mai bun net pe zilele de până la începutul zilei − 24 h
     (cel puțin 3, cel mult 14), judecată pe ziua respectivă.
  5. Criteriile, preînregistrate ÎNAINTEA rezultatelor de pe stație:
       • selecția: ≥ 14 zile judecate și limita de jos a IC95 (bootstrap pe zile, 2.000) a Δ net zilnic (selecție − actual)
         > 0, la același număr de tranzacții pe bară → propunere: decizia pe abatere + direcția dintr-un model separat;
       • direcția: ≥ 14 zile judecate și limita de jos a IC95 a netului zilnic al regulii alese > 0 (bate „plat” după costuri)
         → propunere de acoperire / dimensionare din model; altfel direcția rămâne în afara deciziei.
     În ambele cazuri rămâne propunere; influența pe ordine rămâne zero până la decizie.
Pasul rulează din `company/coordinator.pas` cel mult o dată la 6 h, pe o conexiune separată numai-citire, și scrie un rând
în `factor_comun`; ruta `/api/factor_comun`.

fc-2 (rularea 50):
  6. Reparația totalurilor: în fc-1 „netul pe toată fereastra” era media zilelor, cu zilele parțiale (prima și ultima, cu
     1–6 bare) cântărite cât o zi întreagă; pe stație o singură bară nouă a mutat „nivelul aduce” de la −12,88 la +33,32 pb.
     Acum totalurile sunt pe tranzacție (Σ net / Σ tranzacții), numai pe zilele complete (aceleași zile ca examenul).
  7. Selecția cu informație proprie, PREÎNREGISTRATĂ (`PREINREGISTRARE`, semnătură stabilă): candidați de selecție scriși
     aici înaintea oricărei zile prospective — `b04_rez` (protocolul B04 ca în laborator: randamentul pe 24 h fără ultima
     oră, minus beta × BTC, beta pe 336 h tăiată la [0,3; 2]; numai lumânări ≤ T), `revenire_inv` (vocea „revenire” cu
     semnul inversat: pe stație ordona piețele invers, t −2,76 în r49 — ales DUPĂ date) și `ml` (cel mai bun t pozitiv,
     +2,05 — ales după date); control `aleator` (rang aleator cu sămânță fixă pe bară). Fiecare candidat e judecat ca
     selecție pură: coșul neutru ⌈K/2⌉ LONG + ⌊K/2⌋ SHORT după scorul lui, față de coșul neutru al ansamblului la ACELAȘI
     număr de tranzacții pe bară, după costuri. Examenul numără numai zilele complete de după preînregistrare (de la
     13.12.2026 00:00 UTC); zilele dinainte sunt „reluare”, raportate separat. Criteriul: ≥ 14 zile prospective, IC de
     selecție mediu > 0 și Δ net zilnic (candidat − ansamblu neutru) cu p unilateral (bootstrap pe zile) sub 0,05 după
     corecția Holm pe cei 3 candidați → propunere de voce de selecție în umbră. Influența pe ordine rămâne zero.

fc-3 (rularea 51): DE CE selecția ansamblului pierde față de un rang aleator (r50: −66,05 față de −43,00 pb pe tranzacție).
  8. `cost_selectie`: aceleași coșuri (actual top |s|, neutru al ansamblului, neutru aleator — aceeași sămânță ca controlul
     fc-2 —, neutru „revenire” inversată), pe aceleași bare și la același număr de tranzacții, descompuse pe tranzacție în
     net = brut în sensul laturii − cost (cost = brut în sens − net: comision, alunecare, spreadul la intrare și ieșire,
     finanțarea), plus spreadul la intrare (sp0, pb), rangul spreadului în bară (0 = cea mai ieftină piață, 1 = cea mai
     scumpă) și cota LONG. Diferența aleator − ansamblu se împarte EXACT în partea din cost (cost_ans − cost_aleator) și
     partea din brut (brut_aleator − brut_ans), pe zile complete, cu IC95 bootstrap pe zile.
  9. Familia PREÎNREGISTRATĂ `fc-3-cost` (înainte de orice cifră a descompunerii de mai sus și de orice zi prospectivă):
     selecția numai printre piețele IEFTINE ale barei (sp0 ≤ mediana sp0 a piețelor lichide ale barei; sp0 = spreadul cotației
     de la T, cunoscut la decizie): `ans_ieftin` (coșul neutru al ansamblului pe jumătatea ieftină), `revenire_inv_ieftin`
     (revenire inversată pe jumătatea ieftină); control `aleator_ieftin` (rang aleator pe jumătatea ieftină, sămânță proprie).
     Reperul = selecția de azi: coșul neutru al ansamblului pe TOATE piețele lichide, la același număr de tranzacții pe bară.
     Criteriul: ≥ 14 zile complete prospective (de la 13.12.2026 00:00 UTC), p unilateral (bootstrap pe zile) al Δ net zilnic
     ≤ 0 sub 0,05 după Holm pe cei 2 candidați → propunere: filtru de cost în selecție, în umbră; separat, Δ față de controlul
     ieftin spune dacă semnalul adaugă ceva peste filtrul de cost. Influența pe ordine rămâne zero; numărul de tranzacții
     pe bară e același (nicio tăiere)."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import voci_grupare as VG

VERSIUNE = "fc-3"
H = VG.H
ZI = VG.ZI
VOCI = list(VG.VOCI)
VOCI_VOT = list(VG.VOCI_VOT)
K_BARA = VG.K_BARA
LICHID_SP = VG.LICHID_SP
MIN_PIETE_BARA = VG.MIN_PIETE_BARA
MIN_BARE_ZI = VG.MIN_BARE_ZI
ZILE_ANTRENARE_MIN = 3
ZILE_ANTRENARE_MAX = 14
PURJARE = 24 * H
MIN_ZILE_EXAMEN = 14
N_BOOT = 2000
SAMANTA = 20261212
PAS_ORE = 6
REGULI_DIRECTIE = ("plat", "vocile", "mom6", "mom24", "rev24", "btc24", "long", "short")
BTC = ("PF_XBTUSD", "PI_XBTUSD", "BTC/USD:USD", "XBT/USD:USD")
# fc-2: candidații de selecție cu informație proprie, scriși ÎNAINTEA oricărei zile prospective (12.12.2026, rularea 50)
PREINREG_LA = 1797071400000                              # 12.12.2026 10:30 UTC: momentul înregistrării (rularea 50)
PROSPECTIV_DE_LA = 1797120000000                         # 13.12.2026 00:00 UTC: prima zi completă de după înregistrare
ALFA = 0.05
B04_ORE = 24
B04_SKIP = 1
B04_BETA_ORE = 336
B04_BETA_MIN = 101
B04_BETA_TAIAT = (0.3, 2.0)
CANDIDATI = {
    "b04_rez": {"sursa": "lumânări (candles), ≤ T", "definitie": "ln(c[T−1h]/c[T−25h]) − beta·(același randament al BTC); "
                "beta = cov/var pe randamentele orare din [T − 335 h; T] (≥ 101 perechi, altfel 1), tăiată la [0,3; 2]",
                "de_ce": "protocolul B04 (comparatorul simplu al laboratorului, exp_d2_b04_rez); neales pe aceste date"},
    "revenire_inv": {"sursa": "fotografia deciziei", "definitie": "−revenire (semnul vocii inversat)",
                     "de_ce": "r49: „revenire” ordona piețele invers (IC selecție −0,043, t −2,76); ALES DUPĂ DATE"},
    "ml": {"sursa": "fotografia deciziei", "definitie": "vocea ml",
           "de_ce": "r49: singurul IC de selecție cu t pozitiv (+0,024, t 2,05 la 08:03); ALES DUPĂ DATE"},
}
CONTROL = {"aleator": {"sursa": "sămânță fixă pe bară", "definitie": "rang aleator (permutare cu sămânța [SAMANTA, ts // H])",
                       "de_ce": "control: arată cât „câștigă” o selecție fără informație"}}
CRITERIU_PROPRIE = {
    "zile_min": MIN_ZILE_EXAMEN, "zile": f"numai zilele complete cu începutul ≥ {PROSPECTIV_DE_LA} (13.12.2026 00:00 UTC)",
    "comparatie": "coșul neutru al candidatului față de coșul neutru al ansamblului, același număr de tranzacții pe bară "
                  "(min(K, piețe cu scor)), după costuri, h = 6",
    "conditii": ["IC de selecție mediu pe zilele prospective > 0",
                 f"p unilateral (bootstrap pe zile, {N_BOOT}) al Δ net zilnic ≤ 0 sub {ALFA} după corecția Holm pe "
                 f"{len(CANDIDATI)} candidați (controlul nu intră în corecție)"],
    "efect": "propunere: voce de selecție în umbră; influența pe ordine rămâne zero până la decizie"}
PREINREGISTRARE = {"versiune": "fc-2-sel", "inregistrat_la": PREINREG_LA, "prospectiv_de_la": PROSPECTIV_DE_LA,
                   "candidati": CANDIDATI, "control": CONTROL, "criteriu": CRITERIU_PROPRIE}


# fc-3: familia „selecție ieftină”, scrisă la 12.12.2026 14:30 UTC (rularea 51), înaintea descompunerii costului pe stație
PREINREG_COST_LA = 1797085800000                         # 12.12.2026 14:30 UTC
SAMANTA_IEFTIN = 20261213
CANDIDATI_COST = {
    "ans_ieftin": {"sursa": "fotografia deciziei + sp0 la T", "definitie": "coșul neutru al ansamblului (abaterea s − c_t) "
                   "numai pe piețele lichide cu sp0 ≤ mediana sp0 a barei",
                   "de_ce": "r39: alegerea dintre cele mai ieftine piețe aducea +8,2 … +8,6 pb peste „cost singur”; r50: "
                            "selecția ansamblului e sub aleator — ipoteza: alege piețe scumpe"},
    "revenire_inv_ieftin": {"sursa": "fotografia deciziei + sp0 la T", "definitie": "−revenire, coș neutru numai pe piețele "
                            "lichide cu sp0 ≤ mediana sp0 a barei",
                            "de_ce": "fc-2: revenire_inv e singurul net pozitiv în reluare (ALES DUPĂ DATE); aici cu filtrul de cost"},
}
CONTROL_COST = {"aleator_ieftin": {"sursa": "sămânță fixă pe bară", "definitie": "rang aleator (permutare cu sămânța "
                                   "[SAMANTA_IEFTIN, ts // H]) numai pe piețele lichide cu sp0 ≤ mediana sp0 a barei",
                                   "de_ce": "control: cât aduce numai filtrul de cost, fără niciun semnal"}}
CRITERIU_COST = {
    "zile_min": MIN_ZILE_EXAMEN, "zile": f"numai zilele complete cu începutul ≥ {PROSPECTIV_DE_LA} (13.12.2026 00:00 UTC)",
    "ieftin": "sp0 (spreadul relativ al cotației de la T) ≤ mediana sp0 a piețelor lichide ale barei",
    "reper": "coșul neutru al ansamblului pe TOATE piețele lichide ale barei (selecția de azi), același număr de tranzacții "
             "pe bară (min(K, piețe ieftine cu scor)), după costuri, h = 6",
    "conditii": [f"p unilateral (bootstrap pe zile, {N_BOOT}) al Δ net zilnic (candidat − reper) ≤ 0 sub {ALFA} după corecția "
                 f"Holm pe {len(CANDIDATI_COST)} candidați (controlul nu intră în corecție)"],
    "interpretare": "Δ față de controlul aleator_ieftin (același filtru, fără semnal) se raportează separat: arată dacă "
                    "semnalul adaugă ceva peste filtrul de cost; nu intră în criteriu",
    "efect": "propunere: filtru de cost în selecție, în umbră; influența pe ordine rămâne zero până la decizie"}
PREINREGISTRARE_COST = {"versiune": "fc-3-cost", "inregistrat_la": PREINREG_COST_LA, "prospectiv_de_la": PROSPECTIV_DE_LA,
                        "candidati": CANDIDATI_COST, "control": CONTROL_COST, "criteriu": CRITERIU_COST}


def semnatura_cost(nume: str, definitie: dict) -> str:
    """Semnătura stabilă a unei ipoteze din familia fc-3-cost (aceeași formă ca `semnatura`, cu criteriul și data familiei)."""
    import hashlib
    txt = json.dumps({"nume": nume, "definitie": definitie, "criteriu": CRITERIU_COST, "inregistrat_la": PREINREG_COST_LA,
                      "prospectiv_de_la": PROSPECTIV_DE_LA}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()[:12]


def semnatura(nume: str, definitie: dict) -> str:
    """Semnătura stabilă a unei ipoteze: aceeași definiție + același criteriu + aceeași dată = același cod, la orice repornire."""
    import hashlib
    txt = json.dumps({"nume": nume, "definitie": definitie, "criteriu": CRITERIU_PROPRIE, "inregistrat_la": PREINREG_LA,
                      "prospectiv_de_la": PROSPECTIV_DE_LA}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()[:12]


SCHEMA = "CREATE TABLE IF NOT EXISTS factor_comun (calculat_la INTEGER PRIMARY KEY, versiune TEXT, rezultat TEXT)"
REGULI = {"versiune": VERSIUNE, "h_eticheta": VG.H_ETICHETA, "piete": f"lichide (spread < {LICHID_SP:.0%}) cu etichetă matură",
          "nivel": "c_t = media semnalului pe piețele barei; selecția = s − c_t",
          "eticheta": "m_t = media randamentului brut h = 6 pe piețele barei; mișcarea proprie = brut − m_t",
          "ic_selectie": "media pe bare a Spearman între piețe (≥ %d piețe în bară)" % MIN_PIETE_BARA,
          "ic_directie": "Spearman pe bare între c_t și m_t; nimerirea semnului; IC95 bootstrap pe zile",
          "frecventa_egala": f"K = {K_BARA} pe bară: actual (|s|), selecție (|s − c_t|), neutru (⌈K/2⌉ LONG + ⌊K/2⌋ SHORT după s − c_t)",
          "directie": {"reguli": list(REGULI_DIRECTIE), "cos": "toate piețele lichide ale barei, media net_long / net_short",
                       "alegere": f"cel mai bun net pe zilele [zi − 24 h − {ZILE_ANTRENARE_MAX} z; zi − 24 h), minimum {ZILE_ANTRENARE_MIN} zile",
                       "intrari": "numai etichete mature la T (mișcarea pieței în ultimele 6 / 24 h) și semnul nivelului ansamblului"},
          "samanta": SAMANTA}
CRITERIU = {"zile_min": MIN_ZILE_EXAMEN, "reesantionare": f"bootstrap pe zile, {N_BOOT}",
            "selectie": "limita de jos a IC95 a Δ net zilnic (selecție − actual) > 0 la același număr de tranzacții pe bară",
            "directie": "limita de jos a IC95 a netului zilnic al regulii alese walk-forward > 0 (bate „plat” după costuri)",
            "efect": "propunere; până la decizie influența pe ordine rămâne zero"}


# ---------------------------------------------------------------- datele
def incarca(con, acum: int, zile: int = VG.ZILE_DATE) -> dict:
    """Ca `voci_grupare.incarca`, dar păstrează și barele fără ponderi salvate (dinainte de 8.12 06:00) și pe cele cu ponderi
    de context: semnalul ansamblului e cel SALVAT în fotografie (cel cu care s-a decis), iar refacerea din voci + ponderi se
    verifică pe barele unde ponderile simple există."""
    tab = VG._tabele(con)
    if not {"lab_scenarii_decizie", "lab_scenarii"} <= tab:
        return {"disponibil": False, "lipsa": sorted({"lab_scenarii_decizie", "lab_scenarii"} - tab)}
    t0 = int(acum) - int(zile) * ZI
    cols = [v for v in VOCI if v != "kronos"]
    D = pd.read_sql("SELECT ts, symbol, ansamblu, " + ", ".join(cols) + " FROM lab_scenarii_decizie "
                    "WHERE ts >= ? AND ts <= ? AND ansamblu IS NOT NULL", con, params=(t0, int(acum)))
    if D.empty:
        return {"disponibil": False, "motiv": "nicio fotografie a deciziei în fereastră"}
    D = D.drop_duplicates(["ts", "symbol"]).reset_index(drop=True)
    D["kronos"] = 0.0
    if "predictions" in tab:
        K = pd.read_sql("SELECT ts, symbol, signal FROM predictions WHERE evaluated IN (0, 1) AND ts >= ? AND ts <= ? "
                        "AND voice = 'kronos' ORDER BY id", con, params=(t0, int(acum)))
        if len(K):
            K = K.drop_duplicates(["ts", "symbol"], keep="first").set_index(["ts", "symbol"])["signal"]
            kr = K.reindex(pd.MultiIndex.from_frame(D[["ts", "symbol"]])).to_numpy(float)
            D["kronos"] = np.where(np.isfinite(kr), kr, 0.0)
    pond, jum = {}, {}
    if "ponderi_decizie" in tab:
        P = pd.read_sql("SELECT ts, ponderi, jumatate FROM ponderi_decizie WHERE ts >= ? AND ts <= ?", con,
                        params=(t0, int(acum)))
        for ts, txt, j in P.itertuples(index=False):
            try:
                w = json.loads(txt)
            except Exception:                            # noqa: BLE001
                continue
            if isinstance(w, dict) and "_context" not in w:
                pond[int(ts)] = [float(w.get(v, 0.0)) for v in VOCI]
                jum[int(ts)] = bool(j)
    E = pd.read_sql("SELECT ts, symbol, sp0, brut_pb, net_long_pb, net_short_pb FROM lab_scenarii WHERE h = ? AND ts >= ? "
                    "AND ts <= ? AND net_long_pb IS NOT NULL", con, params=(VG.H_ETICHETA, t0, int(acum)))
    E = E.drop_duplicates(["ts", "symbol"]).set_index(["ts", "symbol"])
    ix = pd.MultiIndex.from_frame(D[["ts", "symbol"]])
    for c in ("sp0", "brut_pb", "net_long_pb", "net_short_pb"):
        D[c] = E[c].reindex(ix).to_numpy(float) if len(E) else np.nan
    for v in VOCI:
        D[v] = pd.to_numeric(D[v], errors="coerce").fillna(0.0).astype(float)
    D["ansamblu"] = pd.to_numeric(D["ansamblu"], errors="coerce").fillna(0.0).astype(float)
    tsv = D["ts"].astype("int64").to_numpy()
    cu_p = np.array([int(t) in pond for t in tsv], dtype=bool)
    rec = {"randuri_cu_ponderi": int(cu_p.sum()), "identice_1e12": 0, "abatere_max": None}
    if cu_p.any():
        Dp = D[cu_p]
        W = np.array([pond[int(t)] for t in Dp["ts"]], dtype=float)
        J = np.array([jum[int(t)] for t in Dp["ts"]], dtype=bool)
        dif = np.abs(VG.semnal(Dp[VOCI].to_numpy(float), W, J) - Dp["ansamblu"].to_numpy(float))
        rec.update({"identice_1e12": int((dif <= 1e-12).sum()), "abatere_max": float(dif.max())})
    return {"disponibil": True, "D": D, "reconstructie": rec}


# ---------------------------------------------------------------- panoul bare × piețe
class Panou(VG.Fereastra):
    """Fereastra lichidă a lui `voci_grupare` (aceleași rânduri, aceleași matrice NL / NS) plus brutul, nivelul pieței și
    coșul LONG / SHORT al fiecărei bare."""

    def __init__(self, D: pd.DataFrame):
        super().__init__(D)
        nb, ns_ = self.valid.shape
        self.B = np.full((nb, ns_), np.nan)
        if len(self.idx):
            self.B[self.tsc, self.symc] = D["brut_pb"].to_numpy(float)[self.idx]
        self.n_t = self.valid.sum(axis=1).astype(float)
        cnt = np.where(self.n_t > 0, self.n_t, 1.0)
        Bz = np.where(self.valid & np.isfinite(self.B), self.B, 0.0)
        self.m_t = np.where(self.n_t > 0, Bz.sum(axis=1) / cnt, np.nan)
        self.L_t = np.where(self.n_t > 0, np.where(self.valid, self.NL, 0.0).sum(axis=1) / cnt, np.nan)
        self.S_t = np.where(self.n_t > 0, np.where(self.valid, self.NS, 0.0).sum(axis=1) / cnt, np.nan)
        self.SP = np.full((nb, ns_), np.nan)                 # fc-3: spreadul relativ la intrare (sp0, cunoscut la T)
        if len(self.idx):
            self.SP[self.tsc, self.symc] = D["sp0"].to_numpy(float)[self.idx]

    def nivel(self, M: np.ndarray) -> np.ndarray:
        cnt = np.where(self.n_t > 0, self.n_t, 1.0)
        return np.where(self.n_t > 0, np.where(self.valid, M, 0.0).sum(axis=1) / cnt, np.nan)

    def abatere(self, s: np.ndarray) -> np.ndarray:
        """s − c_t pe rândurile lichide ale panoului (în ordinea rândurilor lui D); în afara lor 0."""
        M = self._mat(s)
        c = self.nivel(M)
        e = np.zeros(self.n)
        e[self.idx] = s[self.idx] - c[self.tsc]
        return e

    def net_bare(self, s: np.ndarray, k_bara: np.ndarray = None) -> tuple:
        """Ca `Fereastra.net`, dar pe bară: (suma netului, numărul de tranzacții) ale celor k piețe cu |s| maxim."""
        nb, ns_ = self.valid.shape
        if not nb or not ns_:
            return np.zeros(nb), np.zeros(nb)
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(s)
        A = np.where(self.valid, np.abs(M), -1.0)
        kk = min(K_BARA, ns_)
        top = np.argpartition(-A, kk - 1, axis=1)[:, :kk] if ns_ > kk else np.tile(np.arange(ns_), (nb, 1))
        r = np.arange(nb)[:, None]
        At = A[r, top]
        o = np.lexsort((top, -At), axis=1)
        top = np.take_along_axis(top, o, axis=1)
        alese = np.arange(top.shape[1])[None, :] < k[:, None]
        sg = np.sign(M[r, top])
        v = np.where(sg > 0, self.NL[r, top], np.where(sg < 0, self.NS[r, top], np.nan))
        v = np.where(alese, v, np.nan)
        return np.nansum(v, axis=1), np.isfinite(v).sum(axis=1).astype(float)

    def net_neutru_bare(self, e: np.ndarray, k_bara: np.ndarray = None, masca: np.ndarray = None) -> tuple:
        """⌈k/2⌉ LONG cu scorul cel mai mare + ⌊k/2⌋ SHORT cu cel mai mic, pe fiecare bară: (suma netului, tranzacții).
        `masca` (bare × piețe) restrânge piețele cu scor (ex. B04 fără istoric)."""
        nb, ns_ = self.valid.shape
        tot = np.zeros(nb)
        cnt = np.zeros(nb)
        if not nb or not ns_:
            return tot, cnt
        ok = self.valid if masca is None else (self.valid & masca)
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(e)
        sus = np.where(ok, M, -np.inf)
        jos = np.where(ok, -M, -np.inf)
        o_sus = np.argsort(-sus, axis=1, kind="stable")
        o_jos = np.argsort(-jos, axis=1, kind="stable")
        n_ok = ok.sum(axis=1)
        for b in range(nb):
            kl, ks = int((k[b] + 1) // 2), int(k[b] // 2)
            nv = int(n_ok[b])
            if k[b] <= 0 or nv < 2:
                continue
            kl, ks = min(kl, nv // 2 + nv % 2), min(ks, nv // 2)
            lo = o_sus[b, :kl]
            luate = set(int(j) for j in lo)
            sh = [int(j) for j in o_jos[b, :ks + kl] if int(j) not in luate][:ks]
            v = list(self.NL[b, lo]) + list(self.NS[b, sh])
            v = [x for x in v if np.isfinite(x)]
            if v:
                tot[b], cnt[b] = float(np.sum(v)), len(v)
        return tot, cnt

    def pe_zi(self, tot: np.ndarray, cnt: np.ndarray) -> pd.Series:
        """Media pe zi a netului mediu pe bară (barele fără tranzacții nu intră): definiția zilei din fc-1, neschimbată."""
        are = cnt > 0
        mb = np.where(are, tot / np.where(are, cnt, 1), 0.0)
        cz = np.bincount(self.bara_zi, are.astype(float), minlength=len(self.zile))
        sz = np.bincount(self.bara_zi, mb, minlength=len(self.zile))
        okz = cz > 0
        return pd.Series(sz[okz] / cz[okz], index=self.zile[okz])

    def pe_tranzactie(self, tot: np.ndarray, cnt: np.ndarray, zile=None) -> tuple:
        """fc-2: netul pe tranzacție (Σ net / Σ tranzacții), numai pe barele zilelor date (zilele complete); (pb, tranzacții)."""
        m = np.ones(len(tot), bool) if zile is None else np.isin(self.zile[self.bara_zi], np.asarray(list(zile), dtype=np.int64))
        n = float(cnt[m].sum())
        return (float(tot[m].sum()) / n if n > 0 else float("nan")), int(n)

    def alegere_neutru(self, e: np.ndarray, k_bara: np.ndarray = None, masca: np.ndarray = None) -> tuple:
        """fc-3: EXACT piețele lui `net_neutru_bare`, ca două măști bare × piețe (LONG, SHORT)."""
        nb, ns_ = self.valid.shape
        ML, MS = np.zeros((nb, ns_), bool), np.zeros((nb, ns_), bool)
        if not nb or not ns_:
            return ML, MS
        ok = self.valid if masca is None else (self.valid & masca)
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(e)
        o_sus = np.argsort(-np.where(ok, M, -np.inf), axis=1, kind="stable")
        o_jos = np.argsort(-np.where(ok, -M, -np.inf), axis=1, kind="stable")
        n_ok = ok.sum(axis=1)
        for b in range(nb):
            kl, ks = int((k[b] + 1) // 2), int(k[b] // 2)
            nv = int(n_ok[b])
            if k[b] <= 0 or nv < 2:
                continue
            kl, ks = min(kl, nv // 2 + nv % 2), min(ks, nv // 2)
            lo = o_sus[b, :kl]
            luate = set(int(j) for j in lo)
            sh = [int(j) for j in o_jos[b, :ks + kl] if int(j) not in luate][:ks]
            ML[b, lo] = True
            MS[b, sh] = True
        return ML & np.isfinite(self.NL), MS & np.isfinite(self.NS)

    def alegere_top(self, s: np.ndarray, k_bara: np.ndarray = None) -> tuple:
        """fc-3: EXACT piețele lui `net_bare` (top k după |s|, latura = semnul), ca măști (LONG, SHORT)."""
        nb, ns_ = self.valid.shape
        ML, MS = np.zeros((nb, ns_), bool), np.zeros((nb, ns_), bool)
        if not nb or not ns_:
            return ML, MS
        k = np.full(nb, K_BARA) if k_bara is None else np.asarray(k_bara)
        M = self._mat(s)
        A = np.where(self.valid, np.abs(M), -1.0)
        kk = min(K_BARA, ns_)
        top = np.argpartition(-A, kk - 1, axis=1)[:, :kk] if ns_ > kk else np.tile(np.arange(ns_), (nb, 1))
        r = np.arange(nb)[:, None]
        o = np.lexsort((top, -A[r, top]), axis=1)
        top = np.take_along_axis(top, o, axis=1)
        alese = np.arange(top.shape[1])[None, :] < k[:, None]
        sg = np.sign(M[r, top])
        rr = np.broadcast_to(r, top.shape)
        ML[rr[alese & (sg > 0)], top[alese & (sg > 0)]] = True
        MS[rr[alese & (sg < 0)], top[alese & (sg < 0)]] = True
        return ML & self.valid & np.isfinite(self.NL), MS & self.valid & np.isfinite(self.NS)

    def net_neutru(self, e: np.ndarray, k_bara: np.ndarray = None) -> pd.Series:
        """⌈k/2⌉ LONG cu abaterea cea mai mare + ⌊k/2⌋ SHORT cu cea mai mică, pe fiecare bară; netul mediu pe zi (pb)."""
        return self.pe_zi(*self.net_neutru_bare(e, k_bara))


# ---------------------------------------------------------------- măsurile
def _spearman_bare(P: Panou, M: np.ndarray) -> np.ndarray:
    """Corelația Spearman între piețe pe fiecare bară (semnal vs brut); NaN unde bara are < MIN_PIETE_BARA piețe sau fără
    variație."""
    nb = len(P.bare)
    out = np.full(nb, np.nan)
    for b in range(nb):
        ok = P.valid[b] & np.isfinite(P.B[b])
        if ok.sum() < MIN_PIETE_BARA:
            continue
        a = pd.Series(M[b, ok]).rank().to_numpy(float)
        y = pd.Series(P.B[b, ok]).rank().to_numpy(float)
        if np.std(a) == 0 or np.std(y) == 0:
            continue
        out[b] = float(np.corrcoef(a, y)[0, 1])
    return out


def _spearman(a: np.ndarray, b: np.ndarray) -> float:
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 5:
        return float("nan")
    ra, rb = pd.Series(a[ok]).rank().to_numpy(float), pd.Series(b[ok]).rank().to_numpy(float)
    if np.std(ra) == 0 or np.std(rb) == 0:
        return float("nan")
    return float(np.corrcoef(ra, rb)[0, 1])


def _boot_medie(d: pd.Series, n: int = N_BOOT, seed: int = SAMANTA, dec: int = 2) -> list | None:
    d = d.dropna()
    if len(d) < 2:
        return None
    rng = np.random.default_rng(seed)
    b = rng.choice(d.to_numpy(float), size=(n, len(d)), replace=True).mean(axis=1)
    return [round(float(np.percentile(b, 2.5)), dec), round(float(np.percentile(b, 97.5)), dec)]


def _boot_corelatie(P: Panou, c: np.ndarray, n: int = 500, seed: int = SAMANTA) -> list | None:
    """IC95 al Spearman pe bare (c_t vs m_t) cu bootstrap pe zile întregi (barele aceleiași zile împreună)."""
    ok = np.isfinite(c) & np.isfinite(P.m_t)
    zi = P.bara_zi
    zile = np.unique(zi[ok])
    if len(zile) < 3:
        return None
    rng = np.random.default_rng(seed)
    pe_zi = {z: np.flatnonzero(ok & (zi == z)) for z in zile}
    v = []
    for _ in range(n):
        alese = rng.choice(zile, size=len(zile), replace=True)
        ix = np.concatenate([pe_zi[z] for z in alese])
        r = _spearman(c[ix], P.m_t[ix])
        if np.isfinite(r):
            v.append(r)
    if len(v) < 10:
        return None
    return [round(float(np.percentile(v, 2.5)), 3), round(float(np.percentile(v, 97.5)), 3)]


def descompune(P: Panou, s: np.ndarray, bootstrap: bool = True) -> dict:
    """Partea comună / de selecție a unui semnal (pe rândurile lui D), cu IC-urile separate."""
    M = P._mat(s)
    v = P.valid
    c = P.nivel(M)
    nb = len(P.bare)
    if not nb or not v.any():
        return {"n": 0}
    x = M[v]
    gm = float(x.mean())
    tot = float(((x - gm) ** 2).sum())
    intre = float(np.nansum(P.n_t * (c - gm) ** 2))
    patrat = float((x ** 2).sum())                       # față de 0 (semnalul neutru): nivelul constant contează și el
    comun0 = float(np.nansum(P.n_t * c ** 2))
    ic_b = _spearman_bare(P, M)
    ic_z = pd.Series(ic_b).groupby(P.bara_zi).mean().dropna()
    okc = np.isfinite(c) & np.isfinite(P.m_t) & (c != 0)
    nim = float(np.mean(np.sign(c[okc]) == np.sign(P.m_t[okc]))) if okc.any() else float("nan")
    acop = float(np.mean(x != 0)) if len(x) else 0.0
    r_dir = _spearman(c, P.m_t)
    out = {"n": int(v.sum()), "acoperire": round(acop, 3),
           "parte_comuna": None if patrat <= 1e-18 else round(comun0 / patrat, 3),
           "variatie_nivel": None if tot <= 1e-18 else round(intre / tot, 3),
           "nivel_mediu": round(float(np.nanmean(c)), 4),
           "bare_scade_pct": round(100 * float(np.mean(c[np.isfinite(c)] < 0)), 1),
           "ic_selectie": None if not np.isfinite(ic_b).any() else round(float(np.nanmean(ic_b)), 4),
           "ic_selectie_t_zile": None if len(ic_z) < 3 or ic_z.std(ddof=1) == 0 else
           round(float(ic_z.mean() / (ic_z.std(ddof=1) / np.sqrt(len(ic_z)))), 2),
           "ic_selectie_ic95": _boot_medie(ic_z, dec=4) if bootstrap else None,
           "ic_directie": None if not np.isfinite(r_dir) else round(r_dir, 4),
           "ic_directie_ic95": _boot_corelatie(P, c) if bootstrap else None,
           "nimerire_directie_pct": None if not np.isfinite(nim) else round(100 * nim, 1)}
    return out


def eticheta(P: Panou) -> dict:
    v = P.valid & np.isfinite(P.B)
    if not v.any():
        return {"n": 0}
    x = P.B[v]
    gm = float(x.mean())
    tot = float(((x - gm) ** 2).sum())
    intre = float(np.nansum(P.n_t * (P.m_t - gm) ** 2))
    patrat = float((x ** 2).sum())
    comun0 = float(np.nansum(P.n_t * P.m_t ** 2))
    mt = P.m_t[np.isfinite(P.m_t)]
    return {"n": int(v.sum()), "parte_comuna": None if patrat <= 1e-18 else round(comun0 / patrat, 3),
            "variatie_nivel": None if tot <= 1e-18 else round(intre / tot, 3),
            "miscare_medie_pb": round(float(mt.mean()), 2), "bare_urca_pct": round(100 * float(np.mean(mt > 0)), 1),
            "abatere_m_pb": round(float(mt.std()), 2)}


# ---------------------------------------------------------------- modelul de direcție
def _btc_idx(P: Panou) -> int | None:
    simb = [str(x) for x in P.simb]
    for b in BTC:
        if b in simb:
            return simb.index(b)
    for i, x in enumerate(simb):
        if "XBT" in x.upper() or x.upper().startswith("BTC"):
            return i
    return None


def _trecut(P: Panou, x: np.ndarray, ore: int) -> np.ndarray:
    """x la bara t − ore (NaN dacă bara lipsește): eticheta h = 6 a barei t − 6 h e matură la t."""
    poz = {int(b): i for i, b in enumerate(P.bare)}
    out = np.full(len(P.bare), np.nan)
    for i, b in enumerate(P.bare):
        j = poz.get(int(b) - ore * H)
        if j is not None:
            out[i] = x[j]
    return out


def reguli_directie(P: Panou, c_ans: np.ndarray) -> dict:
    """Semnul ±1 / 0 al fiecărei reguli pe fiecare bară, numai cu informație de până la T."""
    m6 = _trecut(P, P.m_t, VG.H_ETICHETA)
    m24 = sum(_trecut(P, P.m_t, VG.H_ETICHETA * k) for k in (1, 2, 3, 4))
    bi = _btc_idx(P)
    if bi is not None:
        bx = np.where(P.valid[:, bi], P.B[:, bi], np.nan)
        b24 = sum(_trecut(P, bx, VG.H_ETICHETA * k) for k in (1, 2, 3, 4))
    else:
        b24 = np.full(len(P.bare), np.nan)
    z = lambda a: np.where(np.isfinite(a), np.sign(a), 0.0)   # noqa: E731
    nb = len(P.bare)
    return {"plat": np.zeros(nb), "vocile": z(c_ans), "mom6": z(m6), "mom24": z(m24), "rev24": -z(m24), "btc24": z(b24),
            "long": np.ones(nb), "short": -np.ones(nb)}


def net_directie(P: Panou, d: np.ndarray) -> np.ndarray:
    """Netul pe bară (pb) al coșului lichid în sensul d (LONG = media net_long, SHORT = media net_short, 0 = nimic)."""
    return np.where(d > 0, P.L_t, np.where(d < 0, P.S_t, 0.0))


def _pe_zi(P: Panou, x: np.ndarray, masca: np.ndarray = None) -> pd.Series:
    ok = np.isfinite(x) & (P.n_t > 0)
    if masca is not None:
        ok &= masca
    if not ok.any():
        return pd.Series(dtype=float)
    return pd.Series(x[ok]).groupby(P.zile[P.bara_zi[ok]]).mean()


def _zile_complete(P: Panou) -> list:
    nb = pd.Series(P.n_t > 0).groupby(P.bara_zi).sum()
    return [int(P.zile[i]) for i, n in nb.items() if n >= MIN_BARE_ZI]


# ---------------------------------------------------------------- fc-2: selecția cu informație proprie
def scor_b04(con, P: Panou) -> tuple:
    """B04 rezidual (ca brațul `exp_d2_b04_rez` din laborator) pe fiecare bară × piață a panoului, numai din lumânări ≤ T:
    r24 = ln(c[T − 1 h] / c[T − 25 h]) (24 h, fără ultima oră), minus beta × același randament al BTC; beta = cov / var pe
    randamentele orare din [T − 335 h; T] (perechi complete, ≥ B04_BETA_MIN, altfel 1), tăiată la [0,3; 2].
    Întoarce (matricea bare × piețe, NaN unde lipsește, meta)."""
    nb, ns_ = P.valid.shape
    S = np.full((nb, ns_), np.nan)
    bi = _btc_idx(P)
    if not nb or bi is None or "candles" not in VG._tabele(con):
        return S, {"disponibil": False, "motiv": "fără BTC în panou" if bi is None else "fără lumânări"}
    simb = [str(x) for x in P.simb]
    t_lo = int(P.bare.min()) - (B04_BETA_ORE + B04_ORE + 2) * H
    t_hi = int(P.bare.max())
    rows = []
    for i in range(0, len(simb), 400):
        part = simb[i:i + 400]
        q = ("SELECT symbol, ts, c FROM candles WHERE symbol IN (" + ",".join("?" * len(part)) + ") AND ts > ? AND ts <= ?")
        rows.append(pd.read_sql(q, con, params=(*part, t_lo, t_hi)))
    cd = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame(columns=["symbol", "ts", "c"])
    if cd.empty:
        return S, {"disponibil": False, "motiv": "fără lumânări în fereastră"}
    grid = np.arange(t_lo + H, t_hi + H, H, dtype=np.int64)
    C = cd.pivot_table(index="ts", columns="symbol", values="c", aggfunc="last").reindex(index=grid, columns=simb)
    C = C.where(C > 0)
    L = np.log(C)
    R = L.diff()
    btc = simb[bi]
    b = R[btc]
    beta = pd.DataFrame(1.0, index=grid, columns=simb)
    for x in simb:
        if x == btc:
            continue
        ok = R[x].notna() & b.notna()
        xr, br = R[x].where(ok), b.where(ok)
        cov = xr.rolling(B04_BETA_ORE, min_periods=B04_BETA_MIN).cov(br)
        var = br.rolling(B04_BETA_ORE, min_periods=B04_BETA_MIN).var()
        bt = (cov / var.where(var > 0)).clip(*B04_BETA_TAIAT)
        beta[x] = bt.fillna(1.0).to_numpy()
    r24 = L.shift(B04_SKIP) - L.shift(B04_SKIP + B04_ORE)           # la T: ln c[T − 1 h] − ln c[T − 25 h]
    rez = r24.sub(beta.mul(r24[btc], axis=0)) if btc in r24 else r24 * np.nan
    rez[btc] = np.nan                                              # BTC e referința, nu un candidat
    poz = {int(t): i for i, t in enumerate(grid)}
    ib = np.array([poz.get(int(t), -1) for t in P.bare])
    A = rez.to_numpy(float)
    okb = ib >= 0
    S[okb] = A[ib[okb]]
    S = np.where(P.valid, S, np.nan)
    acop = float(np.isfinite(S).sum() / max(1, P.valid.sum()))
    return S, {"disponibil": True, "acoperire": round(acop, 3), "lumanari": int(len(cd))}


def _ic_bare_masca(P: Panou, M: np.ndarray, masca: np.ndarray) -> np.ndarray:
    nb = len(P.bare)
    out = np.full(nb, np.nan)
    for b in range(nb):
        ok = masca[b] & np.isfinite(P.B[b]) & np.isfinite(M[b])
        if ok.sum() < MIN_PIETE_BARA:
            continue
        a = pd.Series(M[b, ok]).rank().to_numpy(float)
        y = pd.Series(P.B[b, ok]).rank().to_numpy(float)
        if np.std(a) == 0 or np.std(y) == 0:
            continue
        out[b] = float(np.corrcoef(a, y)[0, 1])
    return out


def _p_unilateral(d: pd.Series, n: int = N_BOOT, seed: int = SAMANTA) -> float | None:
    """p unilateral pentru „media > 0”: fracțiunea mediilor bootstrap pe zile ≤ 0."""
    d = d.dropna()
    if len(d) < 2:
        return None
    rng = np.random.default_rng(seed)
    b = rng.choice(d.to_numpy(float), size=(n, len(d)), replace=True).mean(axis=1)
    return float(np.mean(b <= 0))


def holm(p: dict, alfa: float = ALFA) -> dict:
    """Corecția Holm (pas cu pas, descendentă): {nume: True dacă respinge H0}. p None = nu respinge."""
    val = sorted([(v, k) for k, v in p.items() if v is not None])
    m = len(p)
    out = {k: False for k in p}
    for j, (v, k) in enumerate(val):
        if v <= alfa / (m - j):
            out[k] = True
        else:
            break
    return out


def selectie_proprie(con, P: Panou, D: pd.DataFrame, e_ans: np.ndarray, zile: list) -> dict:
    """fc-2: candidații preînregistrați (B04 rezidual, revenire inversată, ml) și controlul aleator, fiecare ca selecție
    pură (coș neutru după scorul lui) față de coșul neutru al ansamblului, la același număr de tranzacții pe bară."""
    nb, ns_ = P.valid.shape
    scoruri, meta = {}, {}
    S04, m04 = scor_b04(con, P)
    scoruri["b04_rez"], meta["b04_rez"] = S04, m04
    for nume, voce, semn in (("revenire_inv", "revenire", -1.0), ("ml", "ml", 1.0)):
        x = D[voce].to_numpy(float) if voce in D else np.zeros(len(D))
        M = np.where(P.valid, semn * P._mat(x), np.nan)
        M = np.where(M == 0, np.nan, M)                            # vocea tăcută nu e un scor
        scoruri[nume] = M
        meta[nume] = {"disponibil": bool(np.isfinite(M).any()),
                      "acoperire": round(float(np.isfinite(M).sum() / max(1, P.valid.sum())), 3)}
    A = np.full((nb, ns_), np.nan)
    for b in range(nb):
        rng = np.random.default_rng([SAMANTA, int(P.bare[b]) // H])
        A[b] = rng.permutation(ns_).astype(float)
    scoruri["aleator"] = np.where(P.valid, A, np.nan)
    meta["aleator"] = {"disponibil": True, "acoperire": 1.0}
    Me = P._mat(e_ans)
    zile_c = set(int(z) for z in zile)
    zile_p = sorted(z for z in zile_c if z * ZI >= PROSPECTIV_DE_LA)
    zile_r = sorted(z for z in zile_c if z * ZI < PROSPECTIV_DE_LA)
    rez, p_holm = {}, {}
    for nume, S in scoruri.items():
        masca = np.isfinite(S)
        if not masca.any():
            rez[nume] = {"disponibil": False, **meta.get(nume, {})}
            continue
        nk = masca.sum(axis=1)
        k = np.minimum(K_BARA, nk).astype(int)
        k = np.where(nk >= 2, k, 0)
        S0 = np.where(masca, S, 0.0)
        s_rows = np.zeros(P.n)
        s_rows[P.idx] = S0[P.tsc, P.symc]
        e_rows = np.zeros(P.n)
        e_rows[P.idx] = Me[P.tsc, P.symc]
        bc = P.net_neutru_bare(s_rows, k, masca)
        be = P.net_neutru_bare(e_rows, k, masca)                  # ansamblul pe ACELEAȘI piețe și același număr pe bară
        zc, ze = P.pe_zi(*bc), P.pe_zi(*be)
        ic_b = _ic_bare_masca(P, S, masca)
        ic_z = pd.Series(ic_b).groupby(P.zile[P.bara_zi]).mean()
        d_z = (zc - ze).dropna()

        def bloc(zz):
            zz = [z for z in zz if z in d_z.index]
            d = d_z.reindex(zz)
            icz = ic_z.reindex(zz).dropna()
            tc, ntr = P.pe_tranzactie(*bc, zz)
            te, _ = P.pe_tranzactie(*be, zz)
            return {"zile": len(zz), "tranzactii": ntr,
                    "net_candidat_pb": None if not np.isfinite(tc) else round(tc, 2),
                    "net_ansamblu_neutru_pb": None if not np.isfinite(te) else round(te, 2),
                    "delta_zi_medie_pb": None if not len(d) else round(float(d.mean()), 2),
                    "ic95_delta": _boot_medie(d), "p_unilateral": _p_unilateral(d),
                    "ic_selectie": None if not len(icz) else round(float(icz.mean()), 4),
                    "ic_selectie_t_zile": None if len(icz) < 3 or icz.std(ddof=1) == 0 else
                    round(float(icz.mean() / (icz.std(ddof=1) / np.sqrt(len(icz)))), 2)}
        r = {"semnatura": semnatura(nume, (CANDIDATI.get(nume) or CONTROL.get(nume))), "control": nume in CONTROL,
             **meta.get(nume, {}), "reluare": bloc(zile_r), "prospectiv": bloc(zile_p)}
        rez[nume] = r
        if nume in CANDIDATI:
            p_holm[nume] = r["prospectiv"]["p_unilateral"] if r["prospectiv"]["zile"] >= MIN_ZILE_EXAMEN else None
    trec = holm({k: v for k, v in p_holm.items()}) if p_holm else {}
    for nume, r in rez.items():
        if not r.get("disponibil", True) and "reluare" not in r:
            continue
        pr = r["prospectiv"]
        if r.get("control"):
            r["verdict"] = "control (nu intră în corecția Holm)"
        elif pr["zile"] < MIN_ZILE_EXAMEN:
            r["verdict"] = f"nematur: {pr['zile']} zile prospective din minimum {MIN_ZILE_EXAMEN}"
        elif trec.get(nume) and (pr["ic_selectie"] or 0) > 0:
            r["verdict"] = ("trece: selecția proprie bate coșul neutru al ansamblului pe zile prospective (Holm); propunere: "
                            "voce de selecție în umbră, influența pe ordine rămâne zero")
        else:
            r["verdict"] = "nu trece: Δ net sau IC de selecție nedovedite pe zilele prospective"
    return {"disponibil": True, "preinregistrare": PREINREGISTRARE, "zile_reluare": len(zile_r), "zile_prospective": len(zile_p),
            "candidati": rez}


# ---------------------------------------------------------------- fc-3: de ce selecția ansamblului pierde față de aleator
def _rang_spread(P: Panou) -> np.ndarray:
    """Rangul spreadului în bară, între piețele lichide: 0 = cea mai ieftină, 1 = cea mai scumpă (egalitățile la mijloc)."""
    R = np.full(P.valid.shape, np.nan)
    for b in range(len(P.bare)):
        ok = P.valid[b] & np.isfinite(P.SP[b])
        n = int(ok.sum())
        if n >= 2:
            R[b, ok] = (pd.Series(P.SP[b, ok]).rank(method="average").to_numpy(float) - 1.0) / (n - 1)
    return R


def _componente(P: Panou, ML: np.ndarray, MS: np.ndarray, R: np.ndarray) -> dict:
    """Pe fiecare bară: tranzacții și sumele netului, brutului în sensul laturii, costului (= brut în sens − net), spreadului
    la intrare (pb) și rangului spreadului; cota LONG."""
    Bz = np.where(np.isfinite(P.B), P.B, 0.0)
    NL, NS = np.where(ML, P.NL, 0.0), np.where(MS, P.NS, 0.0)
    br = np.where(ML, Bz, 0.0) - np.where(MS, Bz, 0.0)
    net = NL + NS
    sp = np.where(ML | MS, np.nan_to_num(P.SP) * 1e4, 0.0)
    rg = np.where(ML | MS, np.nan_to_num(R, nan=0.5), 0.0)
    return {"n": (ML | MS).sum(axis=1).astype(float), "nl": ML.sum(axis=1).astype(float), "net": net.sum(axis=1),
            "brut": br.sum(axis=1), "cost": (br - net).sum(axis=1), "spread": sp.sum(axis=1), "rang": rg.sum(axis=1)}


def _pe_tr(P: Panou, c: dict, zile) -> dict:
    m = np.isin(P.zile[P.bara_zi], np.asarray(list(zile), dtype=np.int64))
    n = float(c["n"][m].sum())
    if n <= 0:
        return {"tranzactii": 0}
    f = lambda x: round(float(x[m].sum()) / n, 2)        # noqa: E731
    return {"tranzactii": int(n), "net_pb": f(c["net"]), "brut_in_sens_pb": f(c["brut"]), "cost_pb": f(c["cost"]),
            "spread_intrare_pb": f(c["spread"]), "rang_spread": round(float(c["rang"][m].sum()) / n, 3),
            "cota_long": round(float(c["nl"][m].sum()) / n, 3)}


def _pe_zi_tr(P: Panou, c: dict, cheie: str, zile) -> pd.Series:
    """Media pe tranzacție a componentei, pe fiecare zi completă."""
    z = P.zile[P.bara_zi]
    sn = pd.Series(c["n"]).groupby(z).sum()
    sx = pd.Series(c[cheie]).groupby(z).sum()
    out = (sx / sn.where(sn > 0)).dropna()
    return out[out.index.isin(list(zile))]


def _perm(P: Panou, samanta: int) -> np.ndarray:
    nb, ns_ = P.valid.shape
    A = np.full((nb, ns_), np.nan)
    for b in range(nb):
        A[b] = np.random.default_rng([samanta, int(P.bare[b]) // H]).permutation(ns_).astype(float)
    return A


def _rows(P: Panou, M: np.ndarray) -> np.ndarray:
    x = np.zeros(P.n)
    x[P.idx] = np.where(np.isfinite(M), M, 0.0)[P.tsc, P.symc]
    return x


def cost_selectie(P: Panou, D: pd.DataFrame, s: np.ndarray, e: np.ndarray, k: np.ndarray, zile: list) -> dict:
    """fc-3 §8: coșurile de azi descompuse în brut în sensul laturii și cost, pe aceleași bare și la același număr de
    tranzacții; diferența aleator − ansamblu (neutru) împărțită exact în partea din cost și partea din brut."""
    R = _rang_spread(P)
    A = np.where(P.valid, _perm(P, SAMANTA), np.nan)                  # același rang aleator ca controlul fc-2
    rv = D["revenire"].to_numpy(float) if "revenire" in D else np.zeros(len(D))
    cos = {"actual": P.alegere_top(s, k), "ansamblu_neutru": P.alegere_neutru(e, k),
           "aleator_neutru": P.alegere_neutru(_rows(P, A), k), "revenire_inv_neutru": P.alegere_neutru(-rv, k)}
    C = {nume: _componente(P, *m, R) for nume, m in cos.items()}
    out = {"zile": len(zile), "cosuri": {nume: _pe_tr(P, c, zile) for nume, c in C.items()}}
    okz = np.isin(P.zile[P.bara_zi], np.asarray(list(zile), dtype=np.int64))
    v = P.valid & okz[:, None]
    if v.any():
        cl, cs = (P.B - P.NL)[v], (-P.B - P.NS)[v]
        out["piata_medie"] = {"cost_long_pb": round(float(np.nanmean(cl)), 2), "cost_short_pb": round(float(np.nanmean(cs)), 2),
                              "cost_pb": round(float(np.nanmean(np.r_[cl, cs])), 2),
                              "spread_intrare_pb": round(float(np.nanmean(P.SP[v])) * 1e4, 2)}
    a, b = C["ansamblu_neutru"], C["aleator_neutru"]
    gz = _pe_zi_tr(P, b, "net", zile) - _pe_zi_tr(P, a, "net", zile)
    cz = _pe_zi_tr(P, a, "cost", zile) - _pe_zi_tr(P, b, "cost", zile)
    bz = _pe_zi_tr(P, b, "brut", zile) - _pe_zi_tr(P, a, "brut", zile)
    ta, tb = out["cosuri"]["ansamblu_neutru"], out["cosuri"]["aleator_neutru"]
    if ta.get("tranzactii") and tb.get("tranzactii"):
        dif = round(tb["net_pb"] - ta["net_pb"], 2)
        dc = round(ta["cost_pb"] - tb["cost_pb"], 2)
        db = round(tb["brut_in_sens_pb"] - ta["brut_in_sens_pb"], 2)
        out["aleator_minus_ansamblu"] = {
            "definitie": "pozitiv = ansamblul pierde față de aleator; diferența = partea din cost + partea din brut (exact)",
            "net_pb": dif, "din_cost_pb": dc, "din_brut_pb": db,
            "pe_zi": {"net_medie_pb": None if gz.empty else round(float(gz.mean()), 2), "net_ic95": _boot_medie(gz),
                      "cost_medie_pb": None if cz.empty else round(float(cz.mean()), 2), "cost_ic95": _boot_medie(cz),
                      "brut_medie_pb": None if bz.empty else round(float(bz.mean()), 2), "brut_ic95": _boot_medie(bz)},
            "text": (f"ansamblul neutru {ta['net_pb']} pb față de aleator {tb['net_pb']} pb pe tranzacție ({ta['tranzactii']} "
                     f"tranzacții): diferența {dif} pb = {dc} pb din cost (spread la intrare {ta['spread_intrare_pb']} față de "
                     f"{tb['spread_intrare_pb']} pb, rangul spreadului {ta['rang_spread']} față de {tb['rang_spread']}) + "
                     f"{db} pb din brut (mișcarea în sensul ales)")}
    out["disponibil"] = True
    return out


def selectie_ieftina(P: Panou, D: pd.DataFrame, e_ans: np.ndarray, zile: list) -> dict:
    """fc-3 §9: familia preînregistrată „selecție ieftină” față de selecția de azi (coșul neutru al ansamblului pe toate
    piețele lichide), la același număr de tranzacții pe bară; controlul aleator pe aceeași jumătate ieftină."""
    nb, ns_ = P.valid.shape
    CH = np.zeros((nb, ns_), bool)
    for b in range(nb):
        ok = P.valid[b] & np.isfinite(P.SP[b])
        if ok.sum() >= 2:
            CH[b] = ok & (P.SP[b] <= np.median(P.SP[b, ok]))
    Me = P._mat(e_ans)
    rv = D["revenire"].to_numpy(float) if "revenire" in D else np.zeros(len(D))
    Mr = -P._mat(rv)
    scoruri = {"ans_ieftin": np.where(CH, Me, np.nan),
               "revenire_inv_ieftin": np.where(CH & (Mr != 0), Mr, np.nan),
               "aleator_ieftin": np.where(CH, _perm(P, SAMANTA_IEFTIN), np.nan)}
    e_rows = _rows(P, Me)
    zile_c = set(int(z) for z in zile)
    zile_p = sorted(z for z in zile_c if z * ZI >= PROSPECTIV_DE_LA)
    zile_r = sorted(z for z in zile_c if z * ZI < PROSPECTIV_DE_LA)
    baze, rez, p_holm = {}, {}, {}
    for nume, S in scoruri.items():
        masca = np.isfinite(S)
        nk = masca.sum(axis=1)
        k = np.where(nk >= 2, np.minimum(K_BARA, nk), 0).astype(int)
        bc = P.net_neutru_bare(_rows(P, S), k, masca)
        be = P.net_neutru_bare(e_rows, k)                              # reperul: ansamblul pe TOATE piețele lichide
        baze[nume] = (bc, be)
    zc_ctrl = P.pe_zi(*baze["aleator_ieftin"][0])
    for nume, S in scoruri.items():
        bc, be = baze[nume]
        masca = np.isfinite(S)
        zc, ze = P.pe_zi(*bc), P.pe_zi(*be)
        d_z = (zc - ze).dropna()
        d_ctrl = (zc - zc_ctrl).dropna()
        ic_z = pd.Series(_ic_bare_masca(P, S, masca)).groupby(P.zile[P.bara_zi]).mean()

        def bloc(zz):
            zz = [z for z in zz if z in d_z.index]
            d, dctl = d_z.reindex(zz), d_ctrl.reindex([z for z in zz if z in d_ctrl.index])
            icz = ic_z.reindex(zz).dropna()
            tc, ntr = P.pe_tranzactie(*bc, zz)
            te, _ = P.pe_tranzactie(*be, zz)
            return {"zile": len(zz), "tranzactii": ntr,
                    "net_candidat_pb": None if not np.isfinite(tc) else round(tc, 2),
                    "net_reper_pb": None if not np.isfinite(te) else round(te, 2),
                    "delta_zi_medie_pb": None if not len(d) else round(float(d.mean()), 2),
                    "ic95_delta": _boot_medie(d), "p_unilateral": _p_unilateral(d),
                    "delta_fata_de_control_pb": None if not len(dctl) or nume in CONTROL_COST else round(float(dctl.mean()), 2),
                    "ic95_fata_de_control": None if nume in CONTROL_COST else _boot_medie(dctl),
                    "ic_selectie": None if not len(icz) else round(float(icz.mean()), 4)}
        defin = CANDIDATI_COST.get(nume) or CONTROL_COST.get(nume)
        r = {"semnatura": semnatura_cost(nume, defin), "control": nume in CONTROL_COST,
             "acoperire_ieftin": round(float(masca.sum() / max(1, P.valid.sum())), 3),
             "reluare": bloc(zile_r), "prospectiv": bloc(zile_p)}
        rez[nume] = r
        if nume in CANDIDATI_COST:
            p_holm[nume] = r["prospectiv"]["p_unilateral"] if r["prospectiv"]["zile"] >= MIN_ZILE_EXAMEN else None
    trec = holm(p_holm) if p_holm else {}
    for nume, r in rez.items():
        pr = r["prospectiv"]
        if r["control"]:
            r["verdict"] = "control (nu intră în corecția Holm)"
        elif pr["zile"] < MIN_ZILE_EXAMEN:
            r["verdict"] = f"nematur: {pr['zile']} zile prospective din minimum {MIN_ZILE_EXAMEN}"
        elif trec.get(nume):
            r["verdict"] = ("trece: selecția pe jumătatea ieftină bate selecția de azi pe zile prospective (Holm); propunere: "
                            "filtru de cost în selecție, în umbră; influența pe ordine rămâne zero")
        else:
            r["verdict"] = "nu trece: Δ net nedovedit pe zilele prospective"
    return {"disponibil": True, "preinregistrare": PREINREGISTRARE_COST, "zile_reluare": len(zile_r),
            "zile_prospective": len(zile_p), "candidati": rez}


# ---------------------------------------------------------------- calculul complet
def _verdict_selectie(n_z: int, ic) -> str:
    if n_z < MIN_ZILE_EXAMEN:
        return f"nematur: {n_z} zile judecate din minimum {MIN_ZILE_EXAMEN}"
    if ic and ic[0] > 0:
        return ("selecția fără nivelul comun bate ansamblul actual pe zile nevăzute, la același număr de tranzacții "
                "(propunere: decizia pe abatere + direcția din model separat; influența rămâne zero până la decizie)")
    if ic and ic[1] < 0:
        return "nivelul comun aduce net: scoaterea lui reduce netul (selecția singură pierde)"
    return "nedovedit: IC95 al Δ net zilnic conține 0"


def _verdict_directie(n_z: int, ic) -> str:
    if n_z < MIN_ZILE_EXAMEN:
        return f"nematur: {n_z} zile judecate din minimum {MIN_ZILE_EXAMEN}"
    if ic and ic[0] > 0:
        return "modelul de direcție bate „plat” după costuri pe zile nevăzute (propunere pentru acoperire / dimensionare)"
    return "nedovedit: direcția nu bate statul pe loc după costuri; rămâne în afara deciziei"


def calculeaza(con, acum: int = None) -> dict:
    t_start = time.time()
    acum = int(acum if acum is not None else time.time() * 1000)
    X = incarca(con, acum)
    out = {"versiune": VERSIUNE, "calculat_la": acum, "reguli": REGULI, "criteriu": CRITERIU,
           "influenta_pe_ordine": "zero: brain.decide neschimbat; selecția, coșul neutru și direcția sunt numai umbră"}
    if not X.get("disponibil"):
        out.update({"disponibil": False, "motiv": X.get("motiv") or X.get("lipsa")})
        return out
    D = X["D"]
    s = D["ansamblu"].to_numpy(float)                    # semnalul salvat: cel cu care s-a decis
    P = Panou(D)
    out["date"] = {"randuri": int(len(D)), "lichide_cu_eticheta": int(P.valid.sum()), "bare": int(len(P.bare)),
                   "piete": int(len(P.simb)), "zile": int(len(P.zile)),
                   "de_la": int(D["ts"].min()), "pana_la": int(D["ts"].max()),
                   "btc": None if _btc_idx(P) is None else str(P.simb[_btc_idx(P)]),
                   "reconstructie": X["reconstructie"]}
    out["eticheta"] = eticheta(P)
    out["ansamblu"] = descompune(P, s)
    out["voci"] = {v: descompune(P, D[v].to_numpy(float), bootstrap=False) for v in VOCI_VOT
                   if np.any(D[v].to_numpy(float) != 0)}
    # netul la frecvență egală, pe zile și (fc-2) pe tranzacție, numai pe zilele complete
    zile = _zile_complete(P)
    e = P.abatere(s)
    k = P.k_comun(s, e)
    ba, bs, bn = P.net_bare(s, k), P.net_bare(e, k), P.net_neutru_bare(e, k)
    na, ns_, nn = P.pe_zi(*ba), P.pe_zi(*bs), P.pe_zi(*bn)
    for v, dv in out["voci"].items():
        x = D[v].to_numpy(float)
        ev = P.abatere(x)
        kv = P.k_comun(x, ev)
        a_, _ = P.pe_tranzactie(*P.net_bare(x, kv), zile)
        n_, _ = P.pe_tranzactie(*P.net_neutru_bare(ev, kv), zile)
        dv["net_actual_pb"] = None if not np.isfinite(a_) else round(a_, 2)
        dv["net_neutru_pb"] = None if not np.isfinite(n_) else round(n_, 2)
    k_zi = pd.Series(k).groupby(P.zile[P.bara_zi]).sum() if len(k) else pd.Series(dtype=float)
    rez = []
    for z in zile:
        if z not in na.index:
            continue
        a, b_, c_ = float(na.get(z, np.nan)), float(ns_.get(z, np.nan)), float(nn.get(z, np.nan))
        rez.append({"zi": int(z * ZI), "tranzactii_pe_varianta": int(k_zi.get(z, 0)),
                    "net_actual_pb": round(a, 2), "net_selectie_pb": None if not np.isfinite(b_) else round(b_, 2),
                    "net_neutru_pb": None if not np.isfinite(c_) else round(c_, 2),
                    "delta_pb": None if not np.isfinite(b_) else round(b_ - a, 2),
                    "delta_neutru_pb": None if not np.isfinite(c_) else round(c_ - a, 2)})
    dz = pd.Series([r["delta_pb"] for r in rez], dtype=float)
    dn = pd.Series([r["delta_neutru_pb"] for r in rez], dtype=float)
    ic = _boot_medie(dz)
    n_z = int(dz.notna().sum())
    ta, n_ta = P.pe_tranzactie(*ba, zile)
    ts_, _ = P.pe_tranzactie(*bs, zile)
    tn, _ = P.pe_tranzactie(*bn, zile)
    r2 = lambda x: None if not np.isfinite(x) else round(float(x), 2)   # noqa: E731
    out["examen_selectie"] = {"zile": rez, "zile_judecate": n_z, "tranzactii": n_ta,
                              "metoda_total": "pe tranzacție (Σ net / Σ tranzacții), numai zilele complete (fc-2)",
                              "zile_partiale_excluse": int(len(P.zile) - len(zile)),
                              "net_actual_pb": r2(ta), "net_selectie_pb": r2(ts_), "net_neutru_pb": r2(tn),
                              "delta_medie_pb": None if not n_z else round(float(dz.mean()), 2), "ic95": ic,
                              "delta_neutru_medie_pb": None if not dn.notna().any() else round(float(dn.mean()), 2),
                              "ic95_neutru": _boot_medie(dn),
                              "verdict": _verdict_selectie(n_z, ic)}
    # fc-2: selecția cu informație proprie (preînregistrată), față de coșul neutru al ansamblului
    try:
        out["selectie_proprie"] = selectie_proprie(con, P, D, e, zile)
    except Exception as ex:                              # noqa: BLE001
        out["selectie_proprie"] = {"disponibil": False, "eroare": repr(ex)[:300], "preinregistrare": PREINREGISTRARE}
    # fc-3: de ce selecția ansamblului pierde față de aleator (cost / brut) și familia preînregistrată „selecție ieftină”
    try:
        out["cost_selectie"] = cost_selectie(P, D, s, e, k, zile)
    except Exception as ex:                              # noqa: BLE001
        out["cost_selectie"] = {"disponibil": False, "eroare": repr(ex)[:300]}
    try:
        out["selectie_ieftina"] = selectie_ieftina(P, D, e, zile)
    except Exception as ex:                              # noqa: BLE001
        out["selectie_ieftina"] = {"disponibil": False, "eroare": repr(ex)[:300], "preinregistrare": PREINREGISTRARE_COST}
    # modelul de direcție: regulile fixe și walk-forward cu purjare 24 h
    c_ans = P.nivel(P._mat(s))
    R = reguli_directie(P, c_ans)
    NR = {r: net_directie(P, d) for r, d in R.items()}
    pe_zi_r = {r: _pe_zi(P, x) for r, x in NR.items()}
    out["directie"] = {"reguli": {r: {"net_pb": None if pz.empty else round(float(pz.mean()), 2),
                                      "bare_activ": int(np.sum(R[r] != 0)),
                                      "nimerire_pct": None if not np.any((R[r] != 0) & np.isfinite(P.m_t)) else round(
                                          100 * float(np.mean(np.sign(P.m_t[(R[r] != 0) & np.isfinite(P.m_t)]) ==
                                                              R[r][(R[r] != 0) & np.isfinite(P.m_t)])), 1)}
                                  for r, pz in pe_zi_r.items()}}
    wf = []
    t_bare = P.bare
    zi_bara = P.zile[P.bara_zi]
    for z in zile:
        ds = z * ZI
        lo = max(int(t_bare.min()), ds - PURJARE - ZILE_ANTRENARE_MAX * ZI)
        m_tr = (t_bare >= lo) & (t_bare < ds - PURJARE)
        z_tr = [zz for zz in zile if m_tr[zi_bara == zz].sum() >= MIN_BARE_ZI]
        if len(z_tr) < ZILE_ANTRENARE_MIN:
            continue
        scor = {}
        for r in REGULI_DIRECTIE:
            pz = _pe_zi(P, NR[r], m_tr)
            pz = pz[pz.index.isin(z_tr)]
            scor[r] = float(pz.mean()) if len(pz) else float("-inf")
        best = max(REGULI_DIRECTIE, key=lambda r: (scor[r], -REGULI_DIRECTIE.index(r)))
        ev = pe_zi_r[best].get(z, np.nan)
        voc = pe_zi_r["vocile"].get(z, np.nan)
        wf.append({"zi": int(ds), "regula": best, "scor_antrenare_pb": round(scor[best], 2), "zile_antrenare": len(z_tr),
                   "net_pb": None if not np.isfinite(ev) else round(float(ev), 2),
                   "net_vocile_pb": None if not np.isfinite(voc) else round(float(voc), 2)})
    dd = pd.Series([w["net_pb"] for w in wf], dtype=float)
    icd = _boot_medie(dd)
    n_d = int(dd.notna().sum())
    out["directie"]["walk_forward"] = {"zile": wf, "zile_judecate": n_d,
                                       "net_mediu_pb": None if not n_d else round(float(dd.mean()), 2), "ic95": icd,
                                       "verdict": _verdict_directie(n_d, icd)}
    a = out["ansamblu"]
    out["concluzie"] = {
        "parte_comuna_semnal": a.get("parte_comuna"), "parte_comuna_eticheta": out["eticheta"].get("parte_comuna"),
        "ic_selectie": a.get("ic_selectie"), "ic_directie": a.get("ic_directie"),
        "nivelul_aduce_pb": None if not (np.isfinite(ta) and np.isfinite(ts_)) else round(float(ta - ts_), 2),
        "text": _text(out)}
    out["disponibil"] = True
    out["durata_s"] = round(time.time() - t_start, 2)
    return out


def _text(out: dict) -> str:
    a, et, ex = out["ansamblu"], out["eticheta"], out["examen_selectie"]
    if not a.get("n"):
        return "fără date"
    parti = []
    if a.get("parte_comuna") is not None:
        parti.append(f"{100 * a['parte_comuna']:.0f}% din mărimea semnalului ansamblului (Σs², față de 0) e nivelul comun al "
                     f"barei („scade” pe {a['bare_scade_pct']:.0f}% din bare), față de {100 * (et.get('parte_comuna') or 0):.0f}% "
                     f"din mărimea mișcării pieței (piața a urcat pe {et.get('bare_urca_pct')}% din bare)")
    parti.append(f"IC selecție {a.get('ic_selectie')}, IC direcție {a.get('ic_directie')}")
    if ex.get("net_actual_pb") is not None and ex.get("net_selectie_pb") is not None:
        parti.append(f"la frecvență egală: actual {ex['net_actual_pb']} pb, selecție {ex['net_selectie_pb']} pb, "
                     f"neutru {ex['net_neutru_pb']} pb")
    return "; ".join(parti)


# ---------------------------------------------------------------- pasul periodic și citirea
def pas(con, acum: int = None) -> dict | None:
    """Din `coordinator.pas`: cel mult o dată la PAS_ORE; un rând nou în `factor_comun` (numai adăugare). Calculul rulează pe
    o conexiune separată numai-citire (conexiunea coordonatorului ține BEGIN IMMEDIATE); scrierea e o singură inserare."""
    acum = int(acum if acum is not None else time.time() * 1000)
    con.commit()
    con.execute(SCHEMA)
    con.commit()
    r = con.execute("SELECT MAX(calculat_la) FROM factor_comun").fetchone()
    if r and r[0] is not None and int(r[0]) > acum - PAS_ORE * H:
        return None
    cale = VG._cale(con)
    if cale:
        ro = sqlite3.connect(f"file:{Path(cale).as_posix()}?mode=ro", uri=True, timeout=30)
        try:
            rez = calculeaza(ro, acum)
        finally:
            ro.close()
    else:
        rez = calculeaza(con, acum)
    con.execute("INSERT OR IGNORE INTO factor_comun VALUES (?,?,?)",
                (acum, VERSIUNE, json.dumps(rez, ensure_ascii=False, default=float)))
    con.commit()
    return rez


def sumar(path, live: bool = False) -> dict:
    """Ultimul rând din `factor_comun`; fără rând (sau cu live=True), calculul pe loc pe o conexiune numai-citire."""
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=30)
    try:
        if not live and "factor_comun" in VG._tabele(con):
            r = con.execute("SELECT calculat_la, rezultat FROM factor_comun ORDER BY calculat_la DESC LIMIT 1").fetchone()
            if r:
                d = json.loads(r[1])
                d["sursa"] = "factor_comun"
                d["randuri_istoric"] = int(con.execute("SELECT COUNT(*) FROM factor_comun").fetchone()[0])
                return d
        d = calculeaza(con)
        d["sursa"] = "calcul_pe_loc"
        return d
    finally:
        con.close()
