"""Finanțarea relativă (F7): LONG unde finanțarea Binance pe 7 zile e mică, SHORT unde e mare, fără risc de piață. Regula e în finantare_f7.py, neschimbată (agentul FINANȚARE); aici doar se pregătesc tabelele."""
import pandas as pd

from . import finantare_f7 as F7

ZILE = 200                                            # regula privește cel mult 120 de zile înapoi


def _zi(z): return pd.Timestamp("1970-01-01") + pd.Timedelta(days=int(z))


def tabele(date, zi, tinute) -> dict:
    S = [s for s in date["monede"] if (s in date["eligibile"] or s in tinute) and s in date["finantare"] or s == F7.BTC]; idx = pd.date_range(_zi(zi - ZILE), _zi(zi - 1), freq="D"); o = {}
    for k, i in (("deschidere", 1), ("inchidere", 4), ("volum", 5)):
        o[k] = pd.DataFrame({s: pd.Series({_zi(b[0]): (b[i] / b[4] if i == 5 else b[i]) for b in date["bare"][s] if zi - ZILE <= b[0] < zi}) for s in S}, dtype="float64").reindex(idx)
    o["finantare"] = pd.DataFrame({s: pd.Series({_zi(z): r for z, r in date["finantare"].get(s, {}).items() if z < zi}, dtype="float64") for s in S}, dtype="float64").reindex(idx)
    return o


def finantare(date, zi, carte):
    """Acoperirea (partea de BTC care anulează riscul de piață) se ține minte separat, fiindcă BTC e și o piață obișnuită în clasament."""
    d = tabele(date, zi, carte["ponderi"]); f = d["finantare"].iloc[-7:]
    if f.notna().all().sum() < F7.MINP:
        raise ValueError("lipsește finanțarea Binance pe ultimele 7 zile")
    d["pozitii"], d["acoperire"] = {s: w for s, w in carte["ponderi"].items() if s in d["inchidere"].columns}, float((carte.get("memorie") or {}).get("acoperire", 0.0)); w = F7.tinte(d, _zi(zi))
    if len(w) < F7.MINP:
        raise ValueError("prea puține piețe eligibile")
    f = (f.mean() * 365 * 100).dropna().sort_values(ascending=False); loc = {x: i + 1 for i, x in enumerate(f.index)}

    def text(x, p):
        if x == F7.BTC and x not in loc:
            return "Acoperire: anulează riscul de piață al celorlalte."
        c = f"{'LONG plătește' if f[x] >= 0 else 'LONG e plătit cu'} {abs(f[x]):.0f}% pe an, locul {loc[x]} din {len(f)}" if x in loc else ""
        if not p:
            return f"Finanțarea s-a apropiat de restul pieței: {c}." if c else "A ieșit din lista piețelor cu volum destul."
        a = "mulțimea e înghesuită pe LONG, deci SHORT" if p < 0 else "poziția costă puțin sau e plătită, deci LONG"
        return f"{c}: {a}." + (" Include acoperirea riscului de piață." if x == F7.BTC else "")
    m = {x: text(x, w.get(x, 0.0)) for x in set(w) | set(carte["ponderi"])}
    return {"fel": "tinta", "ponderi": w, "pastrate": carte["ponderi"], "motive": m, "memorie": {"acoperire": float(d["acoperire_noua"])}}


SURSE = {"finantare": finantare}
