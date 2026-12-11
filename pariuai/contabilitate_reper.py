"""[CONT] N2 (Mandatul 03) — reperul zilei, fotografiat în clipa în care motorul îl fixează.

Motorul fixează referința zilei (`capital_inceput_zi`, de la care se măsoară stopul zilnic) la prima verificare de risc
a zilei UTC (`Engine._risk_gate`). Până acum păstra doar suma: nici ora, nici numerarul, nici prețurile cu care a
evaluat pozițiile și acoperirea BTC. Puntea „Azi” (istoric._punte) trebuia deci să ghicească ora (prima măsurare din
`equity` egală cu referința) și să reevalueze pozițiile cu închiderea lumânării orare, iar acoperirea deloc: diferența
rămânea «neatribuită».

Fotografia (`fotografiaza`) scrie, în același moment cu referința:
  ts, capitalul (= referința), numerarul, ultimul rând din `jurnal_contabil` inclus în numerar, fiecare poziție și
  fiecare acoperire cu prețul de marcaj folosit și evaluarea ei; în `stare.json` (cheia `reper_zi_detaliu`) și într-un
  rând append-only din tabelul `reper_zi`.
Identitatea: capital = numerar + Σ evaluări (pozițiile fără preț se evaluează la intrare, = 0, exact ca
`PaperBroker.equity`). Cu ea, puntea devine exactă:
  capital acum − reper = Σ jurnal (rândurile de după `jurnal_id_max`) + (evaluarea acum − evaluarea la reper).
Doar citește brokerul: nu schimbă referința, limitele, pozițiile sau deciziile. Nu ridică excepții spre motor."""
from __future__ import annotations

import json
import time

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS reper_zi (
         id INTEGER PRIMARY KEY AUTOINCREMENT, zi TEXT, ts INTEGER, mod TEXT, capital REAL, numerar REAL,
         evaluare_pozitii REAL, evaluare_acoperiri REAL, jurnal_id_max INTEGER, pozitii TEXT, motiv TEXT)""",
    "CREATE INDEX IF NOT EXISTS ix_reper_zi_mod_zi ON reper_zi(mod, zi)",
    """CREATE TRIGGER IF NOT EXISTS reper_zi_fara_modificare BEFORE UPDATE ON reper_zi
       BEGIN SELECT RAISE(ABORT, 'reper_zi este append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS reper_zi_fara_stergere BEFORE DELETE ON reper_zi
       BEGIN SELECT RAISE(ABORT, 'reper_zi este append-only'); END""",
]
TOLERANTA_USD = 0.006          # capitalul brokerului e rotunjit la cent (broker.money)


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def fotografiaza(store, broker, preturi: dict, mod: str, zi: str, capital: float, motiv: str = "zi_noua",
                 ts: int | None = None) -> dict | None:
    """Fotografia reperului: aceleași prețuri cu care s-a calculat `capital` (broker.equity(preturi)).
    Scrie rândul din `reper_zi` și întoarce dicționarul pentru `stare.json`. None pe modul real / fără numerar."""
    try:
        if getattr(broker, "mode", None) != "simulare" or not hasattr(broker, "cash"):
            return None
        ts = int(ts if ts is not None else time.time() * 1000)
        preturi = preturi or {}
        numerar = float(broker.cash)
        poz, ev_p = [], 0.0
        for sym, p in (getattr(broker, "positions", {}) or {}).items():
            px = _f(preturi.get(sym))
            sursa = "marcaj" if px is not None else "intrare (fără preț de marcaj)"
            if px is None:
                px = float(p["entry"])
            v = float(p["side"]) * float(p["size"]) * (px - float(p["entry"]))
            ev_p += v
            poz.append({"tip": "pozitie", "symbol": sym, "trade_id": p.get("trade_id"), "side": int(p["side"]),
                        "size": float(p["size"]), "entry": float(p["entry"]), "pret": px, "sursa_pret": sursa,
                        "evaluare_usd": v})
        ev_a = 0.0
        for sym, h in (getattr(broker, "hedges", {}) or {}).items():
            px = _f(preturi.get(sym))
            sursa = "marcaj" if px is not None else "intrare (fără preț de marcaj)"
            if px is None:
                px = float(h["entry"])
            v = float(h["units"]) * (px - float(h["entry"]))
            ev_a += v
            poz.append({"tip": "acoperire", "symbol": sym, "trade_id": None, "units": float(h["units"]),
                        "entry": float(h["entry"]), "pret": px, "sursa_pret": sursa, "evaluare_usd": v})
        jid = None
        try:
            r = store.query("SELECT MAX(id) FROM jurnal_contabil WHERE mod=?", (mod,))
            jid = int(r[0][0]) if r and r[0][0] is not None else 0
        except Exception:                                # noqa: BLE001
            jid = None
        foto = {"zi": zi, "ts": ts, "mod": mod, "capital": float(capital), "numerar": numerar,
                "evaluare_pozitii": ev_p, "evaluare_acoperiri": ev_a, "jurnal_id_max": jid, "pozitii": poz,
                "motiv": motiv, "abatere_usd": float(capital) - numerar - ev_p - ev_a}
        try:
            for sql in SCHEMA:
                store.execute(sql)
            store.execute("INSERT INTO reper_zi (zi, ts, mod, capital, numerar, evaluare_pozitii, evaluare_acoperiri, "
                          "jurnal_id_max, pozitii, motiv) VALUES (?,?,?,?,?,?,?,?,?,?)",
                          (zi, ts, mod, float(capital), numerar, ev_p, ev_a, jid, json.dumps(poz, ensure_ascii=False), motiv))
        except Exception as e:                           # noqa: BLE001
            try:
                store.log(f"Reperul zilei: rândul din reper_zi nu a fost scris ({e})", "warn")
            except Exception:                            # noqa: BLE001
                pass
        return foto
    except Exception:                                    # noqa: BLE001
        return None


def din_baza(db, mod: str, zi: str, ref: float | None) -> dict | None:
    """Ultima fotografie a zilei `zi` pentru `mod` din conexiunea de citire a punții (aceeași fotografie a bazei), dacă
    are capitalul egal cu referința de acum (după „Repornește simularea” referința se schimbă și fotografia nu mai e
    valabilă)."""
    try:
        if db.execute("SELECT 1 FROM sqlite_master WHERE name='reper_zi'").fetchone() is None:
            return None
        r = db.execute("SELECT zi, ts, mod, capital, numerar, evaluare_pozitii, evaluare_acoperiri, jurnal_id_max, pozitii, "
                       "motiv FROM reper_zi WHERE mod=? AND zi=? ORDER BY id DESC LIMIT 1", (mod, zi)).fetchone()
        if r is None:
            return None
        foto = {"zi": r[0], "ts": r[1], "mod": r[2], "capital": r[3], "numerar": r[4], "evaluare_pozitii": r[5],
                "evaluare_acoperiri": r[6], "jurnal_id_max": r[7], "pozitii": json.loads(r[8] or "[]"), "motiv": r[9]}
        return foto if valabila(foto, mod, zi, ref) else None
    except Exception:                                    # noqa: BLE001
        return None


def valabila(foto, mod, zi, ref) -> bool:
    try:
        return bool(foto and foto.get("mod") == mod and foto.get("zi") == zi and ref is not None
                    and abs(float(foto["capital"]) - float(ref)) <= TOLERANTA_USD and foto.get("ts"))
    except (TypeError, ValueError, KeyError):
        return False
