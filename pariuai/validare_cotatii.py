"""[LAB] rularea 21: cotațiile Kraken din oră în oră (`spread_istoric`) definitive și la timp.

Din ele se scriu etichetele M3 (`lab_scenarii`), apoi ale companiei (`comp_maturizare`), ale rețelei de levier
(`levier_umbra`), examenul 2 și umbra „la mijloc”. Pe copia reală (10.12, 12:00 UTC) am găsit două greșeli:

  1. Ora în curs se salva. Kraken dă pentru ora T cotația de la sfârșitul ei (mijlocul e la 14 pb de închiderea
     lumânării T, la 54 pb de deschidere), dar descărcarea lua și ora începută de câteva minute. Rândul rămânea cu
     cotația din minutul descărcării (21,7 pb de deschidere, 38,4 pb de închidere) și, cu INSERT OR IGNORE, rămânea
     așa pentru totdeauna: 7 ore × 195 de piețe, 13,9% din scenariile M3 la 6 h au o latură pe o astfel de oră.
  2. Descărcarea se încerca o dată la 6 h (după o repornire, uneori la 9–10 h). Eticheta la 6 h a unei bare sosea în
     medie la 9,9 h după bară, iar cotația cea mai nouă era în medie cu 3,1 h în urmă (maximum 9,3 h).

Ce face:
  - `doar_complete`: păstrează numai orele încheiate (ts + 1 h ≤ acum); ora în curs se ia la descărcarea următoare;
  - `planifica`: o încercare în fiecare oră, la cel puțin 2 minute după oră (ora tocmai încheiată e definitivă), și
    descărcarea numai dacă ultima a fost într-o oră anterioară; o repornire în aceeași oră nu mai cere nimic;
  - `raport`: prospețimea cotațiilor și a etichetelor M3, orele salvate incomplet (din jurnalul descărcărilor) și
    câte scenarii M3 le folosesc. Doar citește.
Nu schimbă nicio decizie, tranzacție, mărime, limită sau poziție de studiu; nu șterge și nu rescrie nimic.
"""
from __future__ import annotations

import time

H_S = 3600
H_MS = H_S * 1000
MIN_DUPA_ORA_S = 120          # ora T e definitivă la Kraken după T + 1 h; încercăm la ≥ 2 minute după
PLASA_S = 6 * H_S             # vechea regulă (o încercare la 6 h) rămâne ca plasă
MESAJ_VECHI = "Istoricul de spread Kraken (P0.3):%"   # descărcările vechi, care salvau și ora în curs
MESAJ_ORICE = "Istoricul de spread Kraken (P0.3%"


def doar_complete(rows, acum_s: float, interval_s: int = H_S) -> list:
    """Numai cotațiile orelor încheiate: rândul (ts_ms, bid, ask, spread) al orei T rămâne dacă T + interval ≤ acum.
    Ora în curs are cotația din minutul cererii, nu pe cea de la sfârșitul orei, și ar rămâne așa (INSERT OR IGNORE)."""
    lim = (int(acum_s) - int(interval_s)) * 1000
    return [r for r in (rows or []) if int(r[0]) <= lim]


def planifica(acum_s: float, ultima_incercare_s: float | None, ultima_descarcare_s: float | None) -> tuple[bool, bool]:
    """→ (încearcă, descarcă). O încercare în fiecare oră, la ≥ MIN_DUPA_ORA_S după oră (sau după PLASA_S fără
    încercare); descărcarea doar dacă ultima descărcare reușită a fost într-o oră anterioară."""
    acum = float(acum_s)
    ora = int(acum // H_S)
    if acum - ora * H_S < MIN_DUPA_ORA_S:
        return False, False
    ui = float(ultima_incercare_s or 0.0)
    ud = float(ultima_descarcare_s or 0.0)
    incearca = int(ui // H_S) < ora or acum - ui > PLASA_S
    return bool(incearca), bool(incearca and int(ud // H_S) < ora)


def _tabel(store, nume: str) -> bool:
    return bool(store.query("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)))


def ore_incomplete(store) -> list:
    """Orele salvate înainte să se încheie: ora în care a rulat fiecare descărcare veche (din jurnal, mesajul „(P0.3):”),
    dacă există rânduri pentru ea în `spread_istoric`. Descărcările noi („numai ore încheiate”) nu mai salvează ora în
    curs și nu intră aici."""
    if not (_tabel(store, "log") and _tabel(store, "spread_istoric")):
        return []
    tsd = [int(r[0]) for r in store.query("SELECT ts FROM log WHERE msg LIKE ? ORDER BY ts", (MESAJ_VECHI,))]
    ore = sorted({(t * 1000 if t < 10 ** 11 else t) // H_MS * H_MS for t in tsd})
    out = []
    for o in ore:
        r = store.query("SELECT COUNT(*) FROM spread_istoric WHERE ts = ?", (int(o),))
        if r and r[0][0]:
            out.append(int(o))
    return out


def raport(store, acum_ms: int | None = None) -> dict:
    """Prospețimea cotațiilor și a etichetelor M3 + orele salvate incomplet și scenariile atinse. Doar citește."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    out: dict = {"regula": "o descărcare pe oră, la ≥ 2 min după oră; numai orele încheiate"}
    if not _tabel(store, "spread_istoric"):
        return {**out, "eroare": "spread_istoric lipsește"}
    r = store.query("SELECT MAX(ts) FROM spread_istoric WHERE ts <= ?", (acum,))
    ult = int(r[0][0]) if r and r[0][0] is not None else None
    out["ultima_ora_cotata"] = ult
    out["cotatii_in_urma_ore"] = round((acum - (ult + H_MS)) / H_MS, 2) if ult is not None else None
    tsd = [int(x[0]) for x in store.query("SELECT ts FROM log WHERE msg LIKE ? ORDER BY ts DESC LIMIT 8",
                                          (MESAJ_ORICE,))] if _tabel(store, "log") else []
    out["ultimele_descarcari"] = [t * 1000 if t < 10 ** 11 else t for t in tsd]
    inc = ore_incomplete(store)
    out["ore_incomplete"] = len(inc)
    out["ore_incomplete_ultimele"] = inc[-8:]
    if _tabel(store, "lab_scenarii"):
        m = store.query("SELECT h, MAX(ts), COUNT(*) FROM lab_scenarii GROUP BY h")
        out["m3"] = {}
        s = set(inc)
        for h, mx, n in m:
            h = int(h)
            atinse = 0
            if s:
                q = ",".join("?" * len(s))
                atinse = store.query(f"SELECT COUNT(*) FROM lab_scenarii WHERE h = ? AND (ts IN ({q}) OR ts + ? IN ({q}))",
                                     (h, *sorted(s), h * H_MS, *sorted(s)))[0][0]
            out["m3"][f"h{h}"] = {"ultima_bara": int(mx), "eticheta_in_urma_ore": round((acum - int(mx)) / H_MS, 2),
                                  "scenarii": int(n), "cu_ora_incompleta": int(atinse),
                                  "cu_ora_incompleta_pct": round(100.0 * atinse / n, 2) if n else None}
    return out
