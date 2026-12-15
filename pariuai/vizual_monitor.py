"""[Monitor] Date pentru vederile grafice (Cosmin, 15.12.2026): rețeaua neuronală desenată, evoluția ei și organigrama companiei
cu circulația informației. Numai citire: fișierele rețelelor (pickle scrise de neuronal.py) și conexiuni mode=ro la baze.
"""
from __future__ import annotations

import json
import pickle
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

INTRARI = {
    "ora": ["Randament 1 h (față de piață)", "Randament 3 h", "Randament 6 h", "Randament 24 h", "Randament 72 h", "Volatilitate",
            "Volum față de obișnuit", "Piață „moartă”", "Piața pe 6 h", "Piața pe 24 h", "Dispersia pieței", "Ora (sin)", "Ora (cos)"],
    "minut": ["Randament 5 min (față de piață)", "Randament 15 min", "Randament 1 h", "Randament 4 h", "Randament 12 h",
              "Volatilitate", "Volum față de obișnuit", "Piață „moartă”", "Piața pe 1 h", "Piața pe 4 h", "Dispersia pieței",
              "Ora (sin)", "Ora (cos)"],
}
FISIERE = {"ora": ("neuronal.pkl", ""), "minut": ("neuronal_1m.pkl", "_1m")}
DESEN_MAX = 32
_cache = {}


def _ro(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=5)


def retea(data_dir: Path, store_path: Path) -> dict:
    t, d = _cache.get("retea", (0, None))
    if d is not None and time.time() - t < 120:
        return d
    out = {}
    for nume, (fis, suf) in FISIERE.items():
        r = dict(nume=nume, orizont="6 h" if nume == "ora" else "60 min")
        try:
            net = pickle.loads((Path(data_dir) / fis).read_bytes())
            W, a = np.asarray(net.W, float), np.asarray(net.a, float)          # W: intrări × neuroni; a: neuroni
            imp = (np.abs(W) * np.abs(a)[None, :]).sum(1)
            imp = imp / imp.sum() if imp.sum() > 0 else imp
            ordine = np.argsort(-np.abs(a))[:DESEN_MAX]                        # neuronii cu cea mai mare greutate la ieșire
            r.update(neuroni=int(W.shape[1]), intrari=INTRARI.get(nume, [f"x{i}" for i in range(W.shape[0])])[:W.shape[0]],
                     importanta=[round(float(x), 4) for x in imp], desenati=[int(i) for i in ordine],
                     W=[[round(float(W[i, j]), 3) for j in ordine] for i in range(W.shape[0])],
                     a=[round(float(a[j]), 3) for j in ordine], incercari=int(getattr(net, "incercari", 0)))
            # diagnostic pe TOȚI neuronii: pe unde nu trece semnalul și unde trece prea mult printr-un singur drum
            amax = float(np.abs(a).max()) if a.size else 0.0
            drum = np.abs(W) * np.abs(a)[None, :]
            tot = float(drum.sum())
            i0, j0 = np.unravel_index(int(np.argmax(drum)), drum.shape) if tot > 0 else (0, 0)
            nume_in = r["intrari"]
            r["diagnostic"] = dict(
                neuroni_fara_efect=int((np.abs(a) < 0.02 * amax).sum()) if amax > 0 else int(a.size),
                neuroni_fara_intrare=int((np.abs(W).max(0) < 1e-6).sum()),
                intrari_nefolosite=[nume_in[i] for i in range(len(nume_in)) if imp[i] < 0.01],
                drum_dominant=dict(intrare=nume_in[int(i0)] if int(i0) < len(nume_in) else f"x{int(i0)}", neuron=int(j0),
                                   pondere_pct=round(100 * float(drum[i0, j0]) / tot, 1) if tot > 0 else 0.0),
                valori_stricate=int((~np.isfinite(W)).sum() + (~np.isfinite(a)).sum()))
        except Exception as e:  # noqa: BLE001
            r["eroare"] = f"rețeaua nu poate fi citită: {e}"[:200]
        try:
            with closing(_ro(store_path)) as c:
                r["istoric"] = [dict(ts=ts, neuroni=n, incercari=inc, acceptat=acc, ic_validare=icv, ic_live=icl, directie_live=dl)
                                for ts, n, inc, acc, icv, icl, dl in c.execute(
                                    f"SELECT ts, neuroni, incercari, acceptat, ic_validare, ic_live_24h, directie_live_24h "
                                    f"FROM neuronal_istoric{suf} ORDER BY ts DESC LIMIT 500")][::-1]
        except Exception as e:  # noqa: BLE001
            r["istoric"] = []
            r["eroare_istoric"] = str(e)[:200]
        out[nume] = r
    d = dict(calculat_la=time.time(), retele=out,
             nota="Fiecare rețea are un singur strat ascuns (tanh) care crește „neuron după neuron”: un neuron nou rămâne numai "
                  "dacă prognoza pe 14 zile nevăzute devine mai bună. Desenul arată neuronii cu cea mai mare greutate spre ieșire; "
                  "grosimea liniei = mărimea legăturii, culoarea = semnul. Importanța unei intrări = suma |legătură| × |ieșire|.")
    _cache["retea"] = (time.time(), d)
    return d


def _sens(v) -> int:
    """Sensul unei poziții din broker: număr (+1 / −1) sau text (long / short)."""
    try:
        return 1 if float(v) > 0 else -1 if float(v) < 0 else 0
    except (TypeError, ValueError):
        t = str(v).lower()
        return 1 if t in ("long", "buy") else -1 if t in ("short", "sell") else 0


def organigrama(engine, data_dir: Path) -> dict:
    """Cifrele vii pentru organigramă (structura și fluxul sunt desenate în pagină)."""
    t, d = _cache.get("org", (0, None))
    if d is not None and time.time() - t < 60:
        return d
    data_dir = Path(data_dir)
    out = dict(calculat_la=time.time())
    try:
        from . import radar_tranzactii
        out["voci"] = [dict(k=v, nume=radar_tranzactii.NUME.get(v, v)) for v in radar_tranzactii._voci()]
    except Exception:  # noqa: BLE001
        out["voci"] = []
    for k, f in (("generatii", data_dir / "m26" / "generatii_raport.json"), ("generatii_spot", data_dir / "m26_spot" / "generatii_raport.json"),
                 ("observator", data_dir / "m26" / "stare_m26.json")):
        try:
            x = json.loads(f.read_text(encoding="utf-8"))
            if k == "observator":
                out[k] = {q: x.get(q) for q in ("piete", "actualizari_online", "p99_ms", "prognoze_in_asteptare", "versiune")}
            else:
                u = x.get("ultimul_termen") or {}
                out[k] = dict(active=u.get("active"), concurenti=u.get("active_concurenti"), martori=u.get("active_martori"),
                              variante_incercate=x.get("variante_incercate"))
        except Exception:  # noqa: BLE001
            out[k] = None
    try:
        b = engine.broker
        poz = list((b.positions or {}).values())
        out["portofoliu"] = dict(pozitii=len(poz), long=sum(1 for p in poz if _sens(p.get("side")) > 0),
                                 short=sum(1 for p in poz if _sens(p.get("side")) < 0))
    except Exception:  # noqa: BLE001
        out["portofoliu"] = None
    try:
        co = getattr(engine, "_m26", None)
        sp = getattr(co, "spot", None) if co is not None else None
        if sp is not None:
            x = sp.stare()
            out["spot"] = dict(piete=(x.get("observator") or {}).get("piete"), legate=x.get("legate_de_perpetue"),
                               portofoliu=x.get("portofoliu"))
    except Exception:  # noqa: BLE001
        pass
    try:
        from .company.lucrari import radacina
        rz = json.loads((radacina() / "cercetare" / "rezumat.json").read_text(encoding="utf-8"))
        out["cercetare"] = dict(experimente=rz.get("experimente_total"))
    except Exception:  # noqa: BLE001
        out["cercetare"] = None
    _cache["org"] = (time.time(), out)
    return out
