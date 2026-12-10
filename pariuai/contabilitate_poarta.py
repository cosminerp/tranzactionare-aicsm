"""[CONT] A5 (auditul 7ef2fed; protocolul, „Verdictul de promovare”): cohorta numărată de poarta pentru bani reali.

Protocolul cere „≥ 620 de tranzacții PRIMARE închise” și definește tranzacția ca episod decizional închis pe simbol;
„nu număra hedge, fill parțial, rollover sau poziție de studiu pentru a atinge 620”. Tot acolo: „publică separat
long primar și short primar, P&L, n”.

Până acum `Engine._gate_real` număra toate închiderile din `trades` (mode = simulare), deci și intrările de
învățare (U1, „[învățare]” în `why`: intrări forțate cu 25% din risc când nimic nu trece pragul, nu decizii ale
strategiei). Aici se separă:
- primare: rândurile închise din `trades` fără eticheta de învățare (o poziție pe simbol; adăugările actualizează
  același rând, deci un rând = un episod după netting);
- învățare: rândurile închise cu eticheta „[învățare]” (în afara cohortei);
- acoperire: ajustările BTC din `acoperire` (tabel separat, niciodată în `trades`; raportate, nu numărate);
- studiu: pozițiile virtuale din `studiu_pozitii` (raportate, nu numărate).
Numai citire: nu schimbă decizii, mărimi, limite sau numărul de tranzacții."""
from __future__ import annotations

import math

import pandas as pd

ETICHETA_INVATARE = "[învățare]"   # aceeași ca `engine.ETICHETA_INVATARE` (fără import: modulul rămâne ușor)
MIN_PRIMARE = 620


def este_invatare(why) -> bool:
    return str(why or "").lstrip().startswith(ETICHETA_INVATARE)


def _f(x) -> float:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return v if math.isfinite(v) else 0.0


def _numara(store, sql: str, params=()) -> int:
    try:
        d = store.df(sql, params)
        return 0 if d.empty else int(_f(d.iloc[0, 0]))
    except Exception:  # tabel lipsă (bază veche): 0, cohorta nu depinde de el
        return 0


def cohorta(store, mod: str = "simulare") -> dict:
    """Ce numără poarta (primare) și ce rămâne în afara ei, pe laturi, pentru modul dat."""
    tr = store.df("SELECT id, side, exit_ts, pnl, why FROM trades WHERE mode=?", (mod,))
    out = {"mod": mod, "minim_primare": MIN_PRIMARE,
           "primare": 0, "primare_long": 0, "primare_short": 0,
           "pnl_primare_long": 0.0, "pnl_primare_short": 0.0, "primare_deschise": 0,
           "invatare": 0, "invatare_long": 0, "invatare_short": 0, "pnl_invatare": 0.0, "invatare_deschise": 0,
           "inchise_total": 0}
    for r in tr.itertuples(index=False):
        inv = este_invatare(r.why)
        inchisa = not pd.isna(r.exit_ts)  # NaN / None / NA = deschisă
        lat = "long" if str(r.side).lower() in ("long", "buy", "1") else "short"
        if not inchisa:
            out["invatare_deschise" if inv else "primare_deschise"] += 1
            continue
        out["inchise_total"] += 1
        if inv:
            out["invatare"] += 1
            out[f"invatare_{lat}"] += 1
            out["pnl_invatare"] += _f(r.pnl)
        else:
            out["primare"] += 1
            out[f"primare_{lat}"] += 1
            out[f"pnl_primare_{lat}"] += _f(r.pnl)
    for k in ("pnl_primare_long", "pnl_primare_short", "pnl_invatare"):
        out[k] = round(out[k], 2)
    out["acoperire_ajustari"] = _numara(store, "SELECT COUNT(*) FROM acoperire WHERE mode=?", (mod,))
    out["studiu_pozitii"] = _numara(store, "SELECT COUNT(*) FROM studiu_pozitii WHERE t1 IS NOT NULL")
    out["ok"] = out["primare"] >= MIN_PRIMARE
    out["lipsesc"] = max(0, MIN_PRIMARE - out["primare"])
    return out


def rand_poarta(c: dict) -> dict:
    """Rândul din `Engine._gate_real` (cerința păstrează „620” și „protocol”)."""
    afara = [f"{c['invatare']} de învățare"]
    if c.get("acoperire_ajustari"):
        afara.append(f"{c['acoperire_ajustari']} ajustări de acoperire")
    if c.get("studiu_pozitii"):
        afara.append(f"{c['studiu_pozitii']} poziții de studiu")
    val = (f"{c['primare']} primare (LONG {c['primare_long']}: {c['pnl_primare_long']:+.2f} USD / "
           f"SHORT {c['primare_short']}: {c['pnl_primare_short']:+.2f} USD); în afara cohortei: " + ", ".join(afara))
    return {"cerinta": f"Minimum {MIN_PRIMARE} de tranzacții primare închise (protocol; fără învățare, acoperire, studiu)",
            "valoare": val, "ok": bool(c["ok"])}
