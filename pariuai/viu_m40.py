"""[M40] „Rețeaua vie” — datele pentru vederea animată: cum circulă informația de la surse, prin rețelele neuronale și voci,
până la decizie și la pozițiile deschise, plus graficele pozițiilor (intrare, stop, țintă, rezultat în USD).

Numai citire (conexiune SQLite mode=ro și fișierele rețelelor citite de vizual_monitor). Nu trimite ordine, nu schimbă nimic.
Tot ce se desenează vine din date măsurate: importanța intrărilor, numărul de neuroni, semnalele vocilor la ultima bară,
pozițiile din registru. Unde lipsește ceva, câmpul lipsește și vederea spune ce lipsește — fără valori decorative.
"""
from __future__ import annotations

import sqlite3
import time
from contextlib import closing
from pathlib import Path

FAMILII = (("pret", "Mișcarea prețului", ("randament",)),
           ("volatilitate", "Volatilitate", ("volatilitate",)),
           ("volum", "Volum și lichiditate", ("volum", "moart")),
           ("piata", "Piața întreagă", ("piața pe", "dispersia")),
           ("ora", "Ora din zi", ("ora (",)))
VOCI = {"trend": "Trend", "revenire": "Revenire", "relatii": "Relații", "stiri": "Știri", "maestri": "Maeștri", "ml": "Model complet",
        "istoric": "Istoric", "kronos": "Kronos", "retea": "Rețea neuronală"}
MAX_POZITII_DESENATE = 8
MAX_NEURONI = 256            # cât desenăm dintr-o rețea (rețeaua însăși nu trece de atât)
_cache: dict = {"t": 0.0, "d": None}


def _ro(path):
    con = sqlite3.connect(f"file:{Path(path).as_posix()}?mode=ro", uri=True, timeout=4)
    con.execute("PRAGMA query_only=ON")
    return con


def familie(nume_intrare: str) -> str:
    n = (nume_intrare or "").lower()
    for cheie, _titlu, semne in FAMILII:
        if any(s in n for s in semne):
            return cheie
    return "pret"


def greutati(data_dir) -> dict:
    """Legăturile adevărate ale fiecărei rețele: W[intrare][neuron] și a[neuron] (greutatea neuronului spre ieșire).
    Citite din fișierele scrise de neuronal.py, ca în vizual_monitor; ținute 120 s."""
    t, d = _cache.get("gt", 0.0), _cache.get("g")
    if d is not None and time.time() - t < 120:
        return d
    import pickle
    import numpy as np
    from .vizual_monitor import FISIERE, INTRARI
    out = {}
    for nume, (fis, _suf) in FISIERE.items():
        try:
            net = pickle.loads((Path(data_dir) / fis).read_bytes())
            W, a = np.asarray(net.W, float), np.asarray(net.a, float)
            if W.ndim != 2 or a.ndim != 1 or W.shape[1] != a.shape[0] or not np.isfinite(W).all() or not np.isfinite(a).all():
                raise ValueError("formă sau valori nevalide")
            n = min(int(a.shape[0]), MAX_NEURONI)
            out[nume] = {"intrari": (INTRARI.get(nume) or [f"x{i}" for i in range(W.shape[0])])[:W.shape[0]],
                         "a": [round(float(x), 4) for x in a[:n]], "W": [[round(float(x), 3) for x in rand[:n]] for rand in W]}
        except Exception as ex:  # noqa: BLE001
            out[nume] = {"eroare": str(ex)[:120]}
    _cache.update(gt=time.time(), g=out)
    return out


def retele(date_retea: dict, legaturi: dict | None = None) -> list:
    out = []
    for nume, r in (date_retea.get("retele") or {}).items():
        if r.get("eroare") or not r.get("intrari"):
            out.append({"id": nume, "eroare": r.get("eroare") or "rețeaua nu are încă intrări"})
            continue
        fam = {k: 0.0 for k, _t, _s in FAMILII}
        for n, imp in zip(r["intrari"], r.get("importanta") or []):
            fam[familie(n)] += float(imp)
        ist = r.get("istoric") or []
        u = ist[-1] if ist else {}
        g = (legaturi or {}).get(nume) or {}
        out.append({"id": nume, "orizont": r.get("orizont"), "neuroni": int(r.get("neuroni") or 0), "incercari": int(r.get("incercari") or 0),
                    # fiecare intrare și fiecare neuron, cu legăturile lor măsurate (nimic desenat „din ochi”)
                    "intrari": [{"nume": n, "familie": familie(n), "importanta": round(float(imp), 4)}
                                for n, imp in zip(r["intrari"], r.get("importanta") or [])],
                    "a": g.get("a"), "W": g.get("W"), "legaturi_lipsa": g.get("eroare") if not g.get("a") else None,
                    "familii": {k: round(v, 4) for k, v in fam.items()},
                    "ic_validare": u.get("ic_validare"), "ic_live": u.get("ic_live"), "ultima_incercare": u.get("ts"),
                    "acceptata": bool(u.get("acceptat")) if u else None,
                    "neuroni_fara_efect": (r.get("diagnostic") or {}).get("neuroni_fara_efect")})
    return out


def voci(con) -> dict:
    r = con.execute("SELECT id, ts FROM predictions ORDER BY id DESC LIMIT 1").fetchone()
    if not r:
        return {"ts": None, "simboluri": [], "lista": []}
    ultim, ts = int(r[0]), int(r[1])
    brut = con.execute("SELECT voice, symbol, signal FROM predictions WHERE id > ? AND ts = ? ORDER BY id", (ultim - 8000, ts)).fetchall()
    simboluri = sorted({sym for _v, sym, _s in brut})
    loc = {sym: i for i, sym in enumerate(simboluri)}
    pe_voce: dict = {}
    for v, sym, sig in brut:                      # prima copie a barei (cea pe care s-a decis), ca în restul aplicației
        rand = pe_voce.setdefault(v, [None] * len(simboluri))
        if rand[loc[sym]] is None and sig is not None:
            rand[loc[sym]] = round(float(sig), 3)
    lista, ans = [], None
    for v, semnale in pe_voce.items():
        val = [x for x in semnale if x is not None]
        n, sus, jos = len(val), sum(x > 0 for x in val), sum(x < 0 for x in val)
        putere = sum(abs(x) for x in val) / n if n else 0.0
        d = {"id": v, "nume": VOCI.get(v, str(v).capitalize()), "piete": int(n or 0), "sus": int(sus or 0), "jos": int(jos or 0),
             "putere": round(float(putere or 0.0), 4), "semnale": semnale}
        if v == "ansamblu":
            ans = d
        else:
            lista.append(d)
    lista.sort(key=lambda x: -x["piete"])
    return {"ts": ts / 1000, "simboluri": simboluri, "lista": lista, "ansamblu": ans}


def pozitii(con, acum_ms: int) -> dict:
    randuri = con.execute("SELECT id, symbol, side, size, leverage, entry_ts, entry, stop, target FROM trades "
                          "WHERE exit_ts IS NULL AND mode = 'simulare' AND entry > 0 AND size > 0").fetchall()
    are_1m = bool(con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='candles_1m'").fetchone())
    toate = []
    for tid, sym, side, size, lev, ets, intr, stop, tinta in randuri:
        s = 1 if str(side).lower() in ("long", "buy") else -1
        pret = None
        if are_1m:
            q = con.execute("SELECT c FROM candles_1m WHERE symbol = ? AND ts > ? ORDER BY ts DESC LIMIT 1", (sym, acum_ms - 1_800_000)).fetchone()
            pret = float(q[0]) if q and q[0] else None
        if pret is None:
            q = con.execute("SELECT c FROM candles WHERE symbol = ? ORDER BY ts DESC LIMIT 1", (sym,)).fetchone()
            pret = float(q[0]) if q and q[0] else None
        usd = float(size) * float(intr)
        pnl = s * float(size) * (pret - float(intr)) if pret else None
        toate.append({"id": tid, "simbol": sym, "sens": s, "intrare": float(intr), "stop": float(stop) if stop else None,
                      "tinta": float(tinta) if tinta else None, "pret": pret, "usd": round(usd, 2), "levier": lev,
                      "pnl_usd": round(pnl, 2) if pnl is not None else None,
                      "pnl_pct": round(100 * s * (pret / float(intr) - 1), 2) if pret else None, "de_la": int(ets) / 1000 if ets else None})
    toate.sort(key=lambda p: -p["usd"])
    for p in toate[:MAX_POZITII_DESENATE]:
        bare = []
        de_la = int((p["de_la"] or 0) * 1000)
        if are_1m:
            bare = con.execute("SELECT ts, o, h, l, c FROM candles_1m WHERE symbol = ? AND ts >= ? ORDER BY ts DESC LIMIT 180",
                               (p["simbol"], max(de_la - 3_600_000, acum_ms - 6 * 3_600_000))).fetchall()[::-1]
            p["bara"] = "1 minut"
        if len(bare) < 20:
            bare = con.execute("SELECT ts, o, h, l, c FROM candles WHERE symbol = ? ORDER BY ts DESC LIMIT 96", (p["simbol"],)).fetchall()[::-1]
            p["bara"] = "1 oră"
        p["bare"] = [[int(t) // 1000, o or c, h or c, l or c, c] for t, o, h, l, c in bare if c]
    cu_pret = [p for p in toate if p["pnl_usd"] is not None]
    return {"lista": [{k: v for k, v in p.items() if k != "bare"} for p in toate], "desenate": toate[:MAX_POZITII_DESENATE],
            "total": {"pozitii": len(toate), "long": sum(p["sens"] > 0 for p in toate), "short": sum(p["sens"] < 0 for p in toate),
                      "expunere_usd": round(sum(p["usd"] for p in toate), 2), "pnl_usd": round(sum(p["pnl_usd"] for p in cu_pret), 2),
                      "fara_pret": len(toate) - len(cu_pret)}}


def probleme(out: dict, acum_ms: int) -> list:
    """Ce nu merge, citit din aceleași date ca desenul — fiecare rând cu locul, măsura și pragul, ca să poată fi dat mai departe
    ca sarcină. Praguri fixe: neuron fără efect = sub 2% din cea mai mare greutate spre ieșire; intrare nefolosită = sub 1% din
    greutatea intrărilor; voce „pe o singură parte” = cel puțin 90% din piețe cu același semn (minimum 20 de piețe)."""
    pr = []

    def adauga(grav, unde, text):
        pr.append({"grav": grav, "unde": unde, "text": text})
    for r in out.get("retele") or []:
        nume = f"Rețeaua „{r['id']}”"
        if r.get("eroare"):
            adauga("rosu", nume, f"nu poate fi citită: {r['eroare']}")
            continue
        a = r.get("a") or []
        if a:
            amax = max(abs(x) for x in a)
            morti = sum(1 for x in a if abs(x) < 0.02 * amax) if amax > 0 else len(a)
            if morti:
                adauga("galben", nume, f"neuroni fără efect la ieșire (sub 2% din cel mai puternic): {morti} din {len(a)}")
        elif r.get("legaturi_lipsa"):
            adauga("galben", nume, f"legăturile dintre neuroni nu pot fi citite: {r['legaturi_lipsa']}")
        ic = r.get("ic_validare")
        if ic is not None and ic <= 0:
            adauga("rosu", nume, f"legătura cu realitatea pe date nevăzute este {ic:+.3f} (zero sau sub zero: prognoza ei nu urmărește piața)")
        if r.get("acceptata") is False:
            adauga("galben", nume, f"ultima încercare de creștere a fost respinsă; rămâne la {r.get('neuroni')} neuroni după {r.get('incercari')} încercări")
        slabe = [x["nume"] for x in r.get("intrari") or [] if x["importanta"] < 0.01]
        if slabe:
            adauga("galben", nume, "intrări aproape nefolosite (sub 1%): " + ", ".join(slabe))
        tari = [x for x in r.get("intrari") or [] if x["importanta"] > 0.5]
        if tari:
            adauga("galben", nume, f"o singură intrare duce {100 * tari[0]['importanta']:.0f}% din greutate: {tari[0]['nume']}")
    v = out.get("voci") or {}
    if v.get("ts") and acum_ms / 1000 - v["ts"] > 2 * 3600:
        adauga("rosu", "Vocile", f"ultima prognoză are {(acum_ms / 1000 - v['ts']) / 3600:.1f} ore")
    lista = list(v.get("lista") or [])
    maxim = max((x["piete"] for x in lista), default=0)
    for x in lista + ([v["ansamblu"]] if v.get("ansamblu") else []):
        unde = "Decizia (ansamblul)" if x["id"] == "ansamblu" else f"Vocea „{x['nume']}”"
        n = x["piete"]
        if n >= 20 and max(x["sus"], x["jos"]) >= 0.9 * n:
            parte = "în sus" if x["sus"] > x["jos"] else "în jos"
            adauga("rosu" if x["id"] == "ansamblu" else "galben", unde,
                   f"spune „{parte}” pe {100 * max(x['sus'], x['jos']) / n:.0f}% din piețe ({max(x['sus'], x['jos'])} din {n}): nu deosebește piețele între ele")
        if n and x["putere"] < 0.02:
            adauga("galben", unde, f"semnal aproape nul (tăria medie {x['putere']:.3f})")
        if x["id"] != "ansamblu" and maxim and n < 0.5 * maxim:
            adauga("galben", unde, f"acoperă numai {n} piețe din {maxim}")
    p = out.get("pozitii") or {}
    t = p.get("total") or {}
    if t.get("fara_pret"):
        adauga("galben", "Pozițiile", f"poziții fără preț recent (nu pot fi evaluate acum): {t['fara_pret']}")
    fara_stop = [x["simbol"].split("/")[0] for x in p.get("lista") or [] if x.get("stop") is None]
    if fara_stop:
        adauga("rosu", "Pozițiile", f"poziții fără stop: {len(fara_stop)} — " + ", ".join(fara_stop[:8]))
    aproape = []
    for x in p.get("lista") or []:
        if x.get("stop") is not None and x.get("pret"):
            total = abs(x["intrare"] - x["stop"])
            ramas = x["sens"] * (x["pret"] - x["stop"])
            if total > 0 and ramas < 0.2 * total:
                aproape.append(x["simbol"].split("/")[0])
    if aproape:
        adauga("galben", "Pozițiile", f"poziții aproape de stop (sub o cincime din drum): {len(aproape)} — " + ", ".join(aproape[:8]))
    return pr


def raspuns(store_path, data_dir, date_retea: dict | None = None, acum_ms: int | None = None, legaturi: dict | None = None) -> dict:
    """Un singur răspuns pentru vedere; ținut 15 s."""
    if _cache["d"] is not None and time.time() - _cache["t"] < 15 and acum_ms is None:
        return _cache["d"]
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    out = {"calculat_la": acum / 1000, "familii": [{"id": k, "nume": t} for k, t, _s in FAMILII], "lipsuri": []}
    try:
        if date_retea is None:
            from . import vizual_monitor
            date_retea = vizual_monitor.retea(Path(data_dir), Path(store_path))
        if legaturi is None:
            try:
                legaturi = greutati(data_dir)
            except Exception as ex:  # noqa: BLE001
                legaturi = {}
                out["lipsuri"].append(f"legăturile rețelelor: {str(ex)[:120]}")
        out["retele"] = retele(date_retea, legaturi)
    except Exception as ex:  # noqa: BLE001
        out["retele"] = []
        out["lipsuri"].append(f"rețelele neuronale: {str(ex)[:120]}")
    try:
        with closing(_ro(store_path)) as con:
            try:
                out["voci"] = voci(con)
            except Exception as ex:  # noqa: BLE001
                out["voci"] = {"ts": None, "lista": []}
                out["lipsuri"].append(f"vocile: {str(ex)[:120]}")
            try:
                out["pozitii"] = pozitii(con, acum)
            except Exception as ex:  # noqa: BLE001
                out["pozitii"] = {"lista": [], "desenate": [], "total": {"pozitii": 0, "long": 0, "short": 0, "expunere_usd": 0.0, "pnl_usd": 0.0, "fara_pret": 0}}
                out["lipsuri"].append(f"pozițiile: {str(ex)[:120]}")
    except Exception as ex:  # noqa: BLE001
        out["lipsuri"].append(f"baza de date: {str(ex)[:120]}")
    try:
        out["probleme"] = probleme(out, acum)
    except Exception as ex:  # noqa: BLE001
        out["probleme"] = []
        out["lipsuri"].append(f"lista de probleme: {str(ex)[:120]}")
    if acum_ms is None:
        _cache.update(t=time.time(), d=out)
    return out
