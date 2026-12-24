"""M35 — dovada direcției. Un „avantaj” presupune că AI-ul știe încotro merge piața. Măsurat pe 6–17.12 (38.814 predicții):
semnalul spune „scade” în 97% din cazuri, iar precizia lui (56,6%) este exact ponderea scăderilor (56,7%). Asta nu e
pricepere: e o singură părere, repetată. Cât timp semnalul nu bate regula „mereu același sens” pe rezultate deja cunoscute,
intrările rămân exerciții, cu sensul ales prin echilibrare (nu se mai strânge expunere pe un singur sens).

Numai citire. Fără praguri alese pe rezultate: testul e unul singur, fixat dinainte (t ≥ 2 pe blocuri independente de un
orizont, cel puțin 20 de blocuri). Fără date deloc nu există dovadă de avantaj: în simulare pot continua numai exercițiile
echilibrate; o intrare economică rămâne blocată."""
from __future__ import annotations

import math

VERSIUNE = "dovada-directie-1"
ZILE = 7
MIN_PIETE = 20          # sub atâtea piețe verificate într-o bară, bara nu intră
MIN_BLOCURI = 20        # blocuri independente (un orizont fiecare)
T_MIN = 2.0


def _t(v: list[float]) -> float:
    k = len(v)
    if k < 2:
        return 0.0
    m = sum(v) / k
    var = sum((x - m) ** 2 for x in v) / (k - 1)
    if var <= 0:
        return math.inf if m > 0 else (-math.inf if m < 0 else 0.0)
    return m / math.sqrt(var / k)


def masoara(rows, orizont_ms: int) -> dict:
    """rows: (ts_ms, simbol, pret_mijloc, semnal). Rezultatul unei predicții = prețul aceleiași piețe după un orizont."""
    orizont_ms = int(orizont_ms)
    pret = {}
    for ts, sym, mid, _ in rows:
        if mid is not None and mid > 0:
            pret[(sym, int(ts))] = float(mid)
    bare: dict[int, list] = {}
    for ts, sym, mid, sem in rows:
        if sem is None or not mid or mid <= 0 or sem == 0 or not math.isfinite(float(sem)):
            continue
        m2 = pret.get((sym, int(ts) + orizont_ms))
        if m2 is None or m2 == mid:
            continue
        bare.setdefault(int(ts), []).append((float(sem), m2 / float(mid) - 1.0))
    bare = {t: L for t, L in bare.items() if len(L) >= MIN_PIETE}
    n = sum(len(L) for L in bare.values())
    out = dict(versiune=VERSIUNE, n=n, bare=len(bare), blocuri=0, dovedit=False, fara_date=(n == 0), corect_pct=None,
               constant_pct=None, sens_constant=0, short_pct=None, relativ_pct=None, t=None, t_relativ=None)
    if not n:
        out["motiv"] = "fără predicții verificate"
        return out
    sus = sum(1 for L in bare.values() for _, r in L if r > 0)
    sens_c = 1 if sus * 2 > n else -1
    blocuri: dict[int, list] = {}
    ok = rel_ok = scurt = 0
    for t, L in bare.items():
        k = len(L)
        ms = sorted(s for s, _ in L)[k // 2]
        mr = sorted(r for _, r in L)[k // 2]
        a = sum(1 for s, r in L if (s > 0) == (r > 0))
        c = sum(1 for _, r in L if (r > 0) == (sens_c > 0))
        q = sum(1 for s, r in L if (s - ms > 0) == (r - mr > 0))
        ok += a; rel_ok += q; scurt += sum(1 for s, _ in L if s < 0)
        blocuri.setdefault(t // orizont_ms, []).append(((a - c) / k, q / k - 0.5))
    d = [sum(x[0] for x in B) / len(B) for B in blocuri.values()]
    dr = [sum(x[1] for x in B) / len(B) for B in blocuri.values()]
    t_dir, t_rel = _t(d), _t(dr)
    out.update(blocuri=len(d), corect_pct=round(100 * ok / n, 1), constant_pct=round(100 * max(sus, n - sus) / n, 1),
               sens_constant=sens_c, short_pct=round(100 * scurt / n, 1), relativ_pct=round(100 * rel_ok / n, 1),
               t=round(t_dir, 2) if math.isfinite(t_dir) else t_dir, t_relativ=round(t_rel, 2) if math.isfinite(t_rel) else t_rel)
    if len(d) < MIN_BLOCURI:
        out["motiv"] = f"prea puține rezultate ({len(d)} din {MIN_BLOCURI} blocuri)"
    elif t_dir >= T_MIN:
        out["dovedit"] = True
        out["motiv"] = "semnalul bate regula „mereu același sens”"
    else:
        out["motiv"] = (f"semnalul nimerește {out['corect_pct']}%, regula „mereu {'LONG' if sens_c > 0 else 'SHORT'}” "
                        f"{out['constant_pct']}% — direcția nu e dovedită")
    return out


def citeste(interogare, acum_ms: int, orizont_ms: int) -> list:
    """Deciziile ultimelor ZILE zile din `lab_scenarii_decizie` (preț de mijloc + semnalul ansamblului), fără niciun calcul:
    apelantul poate elibera lacătul bazei înainte de `masoara`. `interogare(sql, parametri)` → rânduri (ex. `Store.query`)."""
    try:
        return interogare("SELECT ts, symbol, mid0, ansamblu FROM lab_scenarii_decizie WHERE ts >= ? AND ts <= ?",
                          (int(acum_ms) - ZILE * 86_400_000 - int(orizont_ms), int(acum_ms)))
    except Exception as ex:  # noqa: BLE001
        if "no such table" not in str(ex):
            raise                      # orice altă eroare de citire: apelantul ține direcția nedovedită
        return []                      # bază nouă, fără tabelul de decizii: nu există ce măsura


def stare(executa, acum_ms: int, orizont_ms: int) -> dict:
    """Citire + măsurătoare. `executa` = `execute` al unei conexiuni."""
    return masoara(citeste(lambda sql, p: executa(sql, p).fetchall(), acum_ms, orizont_ms), orizont_ms)
