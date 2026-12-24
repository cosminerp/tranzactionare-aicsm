"""Cele două trenduri. Regula săptămânală e funcția înghețată din pariuai/directia_lenta.py, neschimbată; aici doar se pregătesc săptămânile. Se decide joia (sau la prima zi a cărții); între joi se păstrează unitățile."""
import statistics

from ...directia_lenta import tinte as _regula

W = 604_800


def saptamani(bare, zi) -> dict:
    """{începutul săptămânii (secunde): (închidere, volum USD)}; numai săptămâni încheiate înainte de joia săptămânii lui `zi`. bare = [(zi, o, h, l, c, volum USD)]"""
    b, lim = {}, zi // 7
    for z, _o, _h, _l, c, v in bare:
        q = z // 7
        if q < lim and c > 0:
            x = b.get(q * W); b[q * W] = (float(c), (x[1] if x else 0.0) + float(v))
    return b


def _pct(x): return f"{'+' if x >= 0 else '−'}{abs(100 * x):.0f}%"


def _text(b, t, w=None) -> str:
    """Motivul în cuvinte, cu cifrele pe care le vede regula: mișcarea pe 4 și pe 16 săptămâni și câte dintre cele 4 ferestre (2, 4, 8, 16) sunt de acord."""
    r = {k: b[t][0] / b[t - k * W][0] - 1 for k in (2, 4, 8, 16) if t in b and t - k * W in b}
    if 4 not in r or 16 not in r:
        return "Nu mai are destul istoric."
    f = f"{_pct(r[4])} în 4 săptămâni, {_pct(r[16])} în 16"
    if not w:
        return f"Nu mai e între primele 40 de piețe după volum (mișcarea ei: {f})." if sum((x > 0) - (x < 0) for x in r.values()) else f"Nu mai are o direcție clară: {f}."
    return f"{'Urcă' if w > 0 else 'Coboară'}: {f}; {sum(x * w > 0 for x in r.values())} din {len(r)} ferestre spun {'LONG' if w > 0 else 'SHORT'}."


def _motive(date, zi, w, carte) -> dict:
    t = (zi // 7 - 1) * W; o = {s: _text(saptamani(date["bare"][s], zi), t, x) for s, x in w.items()}
    for s in carte["ponderi"]:
        if s not in w:
            o[s] = _text(saptamani(date["bare"].get(s, []), zi), t) if s in date["eligibile"] else "Nu mai îndeplinește regulile de intrare (volum, spread sau scoatere anunțată)."
    return o


def trend_saptamanal(date, zi, carte):
    if zi % 7 and not carte["gol"]:
        return {"fel": "pastreaza"}
    T = _regula({s: saptamani(date["bare"][s], zi) for s in date["eligibile"]}, (zi // 7 - 1) * W); w = {s: x["pondere"] for s, x in T.items() if x["pondere"]}
    return {"fel": "tinta", "ponderi": w, "motive": _motive(date, zi, w, carte)}


def trend_btc_eth(date, zi, carte):
    """media semnelor pe 2/4/8/16 săptămâni × min(1; 10% / abaterea săptămânală pe 12 săptămâni) / 2, pe BTC și ETH"""
    if zi % 7 and not carte["gol"]:
        return {"fel": "pastreaza"}
    w, t = {}, (zi // 7 - 1) * W
    for s in ("PF_XBTUSD", "PF_ETHUSD"):
        b = saptamani(date["bare"].get(s, []), zi); c = [b[t - k * W][0] if t - k * W in b else None for k in range(26)]
        if any(x is None for x in c):
            raise ValueError(f"{s}: lipsesc săptămâni din istoric")
        sd = statistics.pstdev(c[k] / c[k + 1] - 1 for k in range(12)); w[s] = sum((c[0] > c[k]) - (c[0] < c[k]) for k in (2, 4, 8, 16)) / 4 * min(1.0, .10 / sd) / 2
    w = {s: x for s, x in w.items() if x}
    return {"fel": "tinta", "ponderi": w, "motive": _motive(date, zi, w, {"ponderi": {**carte["ponderi"], "PF_XBTUSD": 0, "PF_ETHUSD": 0}})}


SURSE = {"trend_saptamanal": trend_saptamanal, "trend_btc_eth": trend_btc_eth}
