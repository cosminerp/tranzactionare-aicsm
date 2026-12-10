"""[RADAR] M12 (PLAN, Cosmin 10.12 08:28), partea panoului: „la fiecare tranzacție, levierul ales și de ce”.

Până să existe rețeaua de levier ([AI], în umbră), mărimea fiecărei tranzacții vine dintr-o formulă fixă (risk.RiskGate.size):
    noțional = bugetul de risc / (distanța până la stop + costul dus-întors), tăiat la marja liberă (levier_global × capital)
    și la plafonul pe poziție (35% × levierul pieței × capital);
    bugetul de risc = capital × risc_pe_tranzactie_pct × factor (25% la intrările de învățare; prudența AI-ului la celelalte).
Deci cele trei intrări care decid mărimea sunt: bugetul de risc, distanța până la stop și costul. Pe fiecare tranzacție:
    levierul efectiv = noțional / capitalul de la intrare (nu levierul maxim al pieței, 3×, care se scrie în `trades.leverage`);
    riscul la stop = mărime × |intrare − stop inițial| (= 1 R, definiția clasică a „multiplului R”);
    rezultatul în R = netul din registrul contabil ([CONT]; fără el, P&L-ul tranzacției) / riscul la stop.
Rezumatul pe toate tranzacțiile închise e baza „mărime fixă” față de care se va măsura rețeaua de levier (M12 b).
Dacă motivul tranzacției conține „rețeaua de levier …” (scris de [AI] când rețeaua va decide), textul apare lângă formulă.
Doar citește memoria: nu schimbă nicio decizie, mărime, limită sau poziție de studiu. Fără informații din viitor:
mărimea folosește numai datele de la intrare, iar R apare numai după ieșire (provizoriu cât poziția e deschisă)."""
import math
import re

import numpy as np
import pandas as pd

H = 3_600_000
BLOC_H = 6                 # intervalul 95% pe blocuri de 6 h după ora ieșirii (ca în clasamentul laboratorului)
MIN_BLOCURI = 3
PLAFON_POZ = 0.35          # risk.RiskGate.size: per_pos_cap = capital × levier × 0,35
PRAG_GAP_R = -1.2          # pierdere mai mare de 1,2 R = prețul a sărit peste stop (gap) sau costul a fost mult peste model
RE_FACTOR = re.compile(r"risc (\d+(?:[.,]\d+)?)% din normal")
RE_RETEA = re.compile(r"(rețeaua de levier[^|]*)", re.IGNORECASE)


def _f(x, n=2):
    try:
        x = float(x)
        return round(x, n) if math.isfinite(x) else None
    except Exception:
        return None


def _nr(x, n=2) -> str:
    """Număr în stil românesc: virgulă zecimală, minus tipografic."""
    s = f"{x:.{n}f}".replace(".", ",")
    return s.replace("-", "−")


class Capital:
    """Capitalul contului la un moment dat (tabelul `equity`, ts în secunde sau milisecunde; ultimul rând de dinainte)."""

    def __init__(self, store, mod: str, implicit: float = 10000.0):
        self.implicit = float(implicit or 10000.0)
        try:
            e = store.df("SELECT ts, equity FROM equity WHERE mode=? ORDER BY ts", (mod,))
        except Exception:
            e = pd.DataFrame(columns=["ts", "equity"])
        ts = pd.to_numeric(e["ts"], errors="coerce")
        ts = np.where(ts < 1e11, ts * 1000.0, ts)                   # secunde → milisecunde
        ok = np.isfinite(ts) & (pd.to_numeric(e["equity"], errors="coerce") > 0).to_numpy()
        self.ts = np.asarray(ts, dtype=float)[ok]
        self.eq = pd.to_numeric(e["equity"], errors="coerce").to_numpy(dtype=float)[ok]

    def la(self, t_ms) -> float:
        if not len(self.ts):
            return self.implicit
        i = int(np.searchsorted(self.ts, float(t_ms), side="right")) - 1
        return float(self.eq[i]) if i >= 0 else self.implicit


def pe_tranzactie(t: dict, capital: float, setari: dict = None, net: float = None) -> dict:
    """Mărimea unei tranzacții și de ce. `t`: rândul din `trades` (side, size, entry, stop, why, leverage, pnl, deschisa);
    `capital`: capitalul la intrare; `net`: netul din registru (închise) sau P&L-ul de acum (deschise)."""
    s = setari or {}
    risc_pct = float(s.get("risc_pe_tranzactie_pct", 1.0) or 1.0)
    lev_glob = float(s.get("levier_global", 3) or 3)
    size, entry, stop = _f(t.get("size"), 12), _f(t.get("entry"), 12), _f(t.get("stop"), 12)
    out = {"levier_efectiv": None, "notional": None, "capital": _f(capital, 2), "risc_stop_usd": None, "risc_pct": None,
           "stop_pct": None, "cost_pct": None, "factor": None, "buget_usd": None, "legat_de": None, "r": None,
           "levier_max": _f(t.get("leverage"), 1), "de_ce": [], "retea": None}
    if not size or not entry or size <= 0 or entry <= 0 or not capital or capital <= 0:
        return out
    notional = abs(size) * entry
    out["notional"] = _f(notional, 2)
    out["levier_efectiv"] = _f(notional / capital, 3)
    sd = abs(stop / entry - 1.0) if (stop and stop > 0) else None
    why = str(t.get("why") or "")
    m = RE_FACTOR.search(why)
    if sd:
        risc = abs(size) * abs(entry - stop)
        out.update({"stop_pct": _f(100 * sd, 2), "risc_stop_usd": _f(risc, 2), "risc_pct": _f(100 * risc / capital, 3)})
        if net is not None and math.isfinite(net) and risc > 0:
            out["r"] = _f(net / risc, 2)
    if m:                                          # intrare de învățare: factorul e scris în motiv (25% din normal)
        factor = float(m.group(1).replace(",", ".")) / 100.0
        buget = capital * risc_pct / 100.0 * factor
        out["factor"], out["buget_usd"] = _f(factor, 3), _f(buget, 2)
        if sd:
            c = buget / notional - sd                  # costul dus-întors pe care l-a pus formula lângă stop
            out["cost_pct"] = _f(100 * c, 3) if 0 <= c < 0.10 else None
    elif sd:                                       # peste prag: factorul = riscul la stop / riscul normal (prudența AI-ului)
        out["factor"] = _f(abs(size) * abs(entry - stop) / (capital * risc_pct / 100.0), 3)
    # ce a limitat mărimea: plafonul pe poziție, bugetul de risc sau marja (ce rămâne)
    cap_poz = capital * float(t.get("leverage") or lev_glob) * PLAFON_POZ
    if notional >= 0.98 * cap_poz:
        out["legat_de"] = "plafonul pe poziție"
    elif out["buget_usd"] and sd and out["cost_pct"] is not None:
        out["legat_de"] = "bugetul de risc"
    elif sd and out["factor"] is not None:
        out["legat_de"] = "bugetul de risc"
    else:
        out["legat_de"] = "necunoscut"
    # cele trei intrări care au decis mărimea, în ordinea formulei
    de_ce = []
    if out["factor"] is not None:
        if m:
            de_ce.append(f"riscul: {_nr(risc_pct * out['factor'], 2)}% din capital = {_nr(out['buget_usd'], 1)} $ "
                         f"({_nr(100 * out['factor'], 0)}% din riscul normal de {_nr(risc_pct, 0)}%: intrare de învățare)")
        else:
            de_ce.append(f"riscul: {_nr(out['risc_pct'], 2)}% din capital = {_nr(out['risc_stop_usd'], 1)} $ până la stop "
                         f"(×{_nr(out['factor'], 2)} din riscul normal de {_nr(risc_pct, 0)}%)")
    if sd:
        de_ce.append(f"stopul la {_nr(100 * sd, 2)}% de preț (cu cât e mai departe, cu atât poziția e mai mică)")
    if out["cost_pct"] is not None:
        de_ce.append(f"costul dus-întors ≈ {_nr(out['cost_pct'], 2)}% (adunat la stop, ca pierderea la stop să rămână în buget)")
    out["de_ce"] = de_ce
    plaf = min(cap_poz, capital * lev_glob)
    out["plafon_pct"] = _f(100 * notional / plaf, 1) if plaf > 0 else None
    r = RE_RETEA.search(why)
    out["retea"] = r.group(1).strip()[:200] if r else None
    return out


def _statistica(x, t_ms) -> dict:
    x = np.asarray(x, dtype=float)
    t = np.asarray(t_ms, dtype="int64")
    ok = np.isfinite(x)
    x, t = x[ok], t[ok]
    n = int(len(x))
    out = {"n": n, "medie": None, "ic95": None, "blocuri": 0}
    if not n:
        return out
    mu = float(x.mean())
    out["medie"] = _f(mu, 3)
    b = t // (BLOC_H * H)
    out["blocuri"] = int(len(np.unique(b)))
    if out["blocuri"] >= MIN_BLOCURI:
        s = pd.Series(x - mu).groupby(b).sum()
        out["ic95"] = _f(1.96 * math.sqrt(float((s ** 2).sum())) / n, 3)
    return out


def rezumat(randuri: list, setari: dict = None) -> dict:
    """Pe toate tranzacțiile închise: levierul efectiv, riscul și rezultatul în R (mărimea fixă de acum = baza M12)."""
    s = setari or {}
    inch = [r for r in randuri if not r.get("deschisa") and (r.get("marime") or {}).get("r") is not None]
    toate = [r for r in randuri if (r.get("marime") or {}).get("levier_efectiv") is not None]
    out = {"n": len(inch), "n_toate": len(toate), "levier_global": _f(s.get("levier_global", 3), 1)}
    if toate:
        lev = np.array([r["marime"]["levier_efectiv"] for r in toate], dtype=float)
        rp = np.array([r["marime"]["risc_pct"] for r in toate if r["marime"].get("risc_pct") is not None], dtype=float)
        out.update({"levier_median": _f(np.median(lev), 3), "levier_max": _f(lev.max(), 3),
                    "risc_median_pct": _f(np.median(rp), 3) if len(rp) else None})
    if not inch:
        return out
    R = np.array([r["marime"]["r"] for r in inch], dtype=float)
    T = np.array([r.get("iesire_ts") or r.get("intrare_ts") for r in inch], dtype="int64")
    out["r"] = _statistica(R, T)
    for k, f in (("long", lambda r: r["sens"] == "LONG"), ("short", lambda r: r["sens"] == "SHORT"),
                 ("invatare", lambda r: r.get("invatare")), ("peste_prag", lambda r: not r.get("invatare"))):
        sel = [i for i, r in enumerate(inch) if f(r)]
        out[k] = _statistica(R[sel], T[sel]) if sel else {"n": 0, "medie": None, "ic95": None, "blocuri": 0}
    j = int(np.argmin(R))
    out["cea_mai_mare_pierdere"] = {"id": inch[j]["id"], "nume": inch[j]["nume"], "r": _f(R[j], 2)}
    out["peste_stop"] = int((R < PRAG_GAP_R).sum())
    out["stop_atins"] = int(sum(1 for r in inch if "stop" in str(r.get("iesire_motiv") or "").lower()))
    return out


def toate(store, mod: str = "simulare", setari: dict = None, now_ms: int = None) -> list:
    """Toate tranzacțiile contului cu mărimea lor (pentru rezumat: nu doar cele din 24 h)."""
    s = setari or {}
    cap = Capital(store, mod, s.get("capital_simulare", 10000.0))
    try:
        df = store.df("SELECT id, symbol, side, size, leverage, entry_ts, entry, stop, exit_ts, pnl, reason, why FROM trades "
                      "WHERE mode=? ORDER BY id", (mod,))
    except Exception:
        return []
    if df.empty:
        return []
    neturi = _neturi(store, mod, s.get("capital_simulare", 10000.0))
    out = []
    for r in df.itertuples(index=False):
        xt = pd.to_numeric(r.exit_ts, errors="coerce")
        deschisa = bool(pd.isna(xt) or (now_ms is not None and xt > now_ms))
        net = None if deschisa else neturi.get(int(r.id), _f(r.pnl, 6))
        t = {"side": r.side, "size": r.size, "entry": r.entry, "stop": r.stop, "why": r.why, "leverage": r.leverage}
        why = str(r.why or "")
        out.append({"id": int(r.id), "nume": str(r.symbol).split("/")[0], "sens": "LONG" if str(r.side).lower() == "long"
                    else "SHORT", "invatare": why.startswith("[învățare]"), "deschisa": deschisa,
                    "intrare_ts": int(r.entry_ts), "iesire_ts": None if deschisa else int(xt),
                    "iesire_motiv": None if deschisa else str(r.reason or ""),
                    "marime": pe_tranzactie(t, cap.la(r.entry_ts), s, net)})
    return out


def _neturi(store, mod: str, capital: float) -> dict:
    """Netul fiecărei tranzacții închise din registrul contabil (fill + comisioane + funding), cheie: id."""
    try:
        from .contabilitate_pnl import SituatiePnL
        tr = SituatiePnL(store, mod, capital).tranzactii()
    except Exception:
        return {}
    out = {}
    for k, v in (tr or {}).items():
        try:
            if v.get("net") is not None:
                out[int(k)] = float(v["net"])
        except Exception:
            pass
    return out
