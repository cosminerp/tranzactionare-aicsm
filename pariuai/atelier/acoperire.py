"""Câtă istorie are fiecare clasă și dacă o regulă are din ce fi judecată.

Procesul scrie în `stare.json`, la „acoperire”, câte zile și câte piețe are fiecare clasă, la mai multe praguri de volum (`socoteste`). Din asta, `verdict(regula, acoperire)` spune pe loc, fără panou și fără calcul, că o
regulă nu are cum să adune destule tranzacții: ce lipsește, ce se poate cere în loc și de când va fi destul. Se numără numai zile și piețe, niciodată câștiguri, deci partea ascunsă rămâne ascunsă.

Sunt trei numărători: „contract” (contractele Kraken, pe istoricul văzut), „activ” (la metale și indici, împreună cu activul de bază dinaintea contractului: numai pentru regulile făcute din preț, calendar și Bitcoin) și
„ascuns” (ultimele 90 de zile). Numai biblioteca standard: o folosesc și motorul, și dirijorul."""
from __future__ import annotations

import math
import time
from pathlib import Path

from .clase import CLASE, CU_ACTIV
from .limbaj import CALENDAR, NUMAI_CONTRACT, nr

NIVELURI = (50_000, 100_000, 250_000, 500_000, 1_000_000, 2_500_000, 10_000_000, 50_000_000)      # USD pe zi
MIN_CLASA = 120                                              # zile văzute: sub patru luni, orice cifră e o întâmplare a pieței de atunci
MIN_VAZUT, MIN_ZILE, MIN_ASCUNS = 30, 20, 20                 # cât cere dovada: tranzacții și zile diferite pe istoricul văzut, tranzacții pe cel ascuns
ZI_S = 86_400


def fisiere(dosar) -> list:
    """Fișierele fixe ale panoului (fără coada care crește zilnic). Când se schimbă, acoperirea și regulile cu prea puține tranzacții se socotesc din nou."""
    return sorted(f.name for tipar in ("baza_*.npz", "activ_*.npz") for f in Path(dosar).glob(tipar))


# ---------- numărătoarea (în proces, cu panoul în memorie) ----------
def _tabel(P, U, de_la: int, pana: int) -> dict:
    """Universul (zile × piețe) dintre două zile, cu contractele pe același lucru socotite o piață: „z” = câte zile au ceva de tranzacționat, pe zilele săptămânii (0 = luni); „pz” = zile × piețe, la fel; „p” = câte piețe;
    „max” = cele mai multe deodată; „i” = de câte ori a intrat o piață în univers; „iz” = de câte ori s-a trecut de la nicio piață la una."""
    import numpy as np
    W = np.zeros((pana - de_la, len(P.S)), bool)
    for m in np.flatnonzero(U[de_la:pana].any(0)):
        W[:, P.active.index(P.active[m])] |= U[de_la:pana, m]
    n = W.sum(1)
    zi = (np.arange(de_la, pana) + 1) % 7                    # ziua 0 a panoului, 22.03.2022, a fost marți
    intra = lambda x: int(x[0].sum() + (x[1:] & ~x[:-1]).sum()) if len(x) else 0  # noqa: E731
    return {"z": np.bincount(zi[n > 0], minlength=7).tolist(), "pz": np.bincount(zi, n, 7).astype(int).tolist(), "p": int(W.any(0).sum()), "max": int(n.max(initial=0)), "i": intra(W), "iz": intra(n > 0)}


def _tabele(P, univers: dict, taie: int, cu_activ: bool) -> tuple:
    """(văzut, ascuns)"""
    U = P.in_univers(univers)
    K = U & ~P.activ[None, :]
    return _tabel(P, U if cu_activ else K, 0, taie), _tabel(P, K, taie, P.ora_max // 24)


def socoteste(P, ascuns_zile: int) -> dict:
    """Acoperirea tuturor claselor."""
    taie = P.ora_max // 24 - ascuns_zile
    o = {"zile_vazute": taie, "niveluri": list(NIVELURI), "contract": {}, "activ": {}, "ascuns": {}}
    for cl in CLASE:
        for v in NIVELURI:
            u = {"clasa": cl, "volum_min_usd": float(v), "cel_mult_piete": 100}
            a, b = _tabele(P, u, taie, False)
            o["contract"].setdefault(cl, []).append(a)
            o["ascuns"].setdefault(cl, []).append(b)
            if cl in CU_ACTIV and P.activ.any():
                o["activ"].setdefault(cl, []).append(_tabele(P, u, taie, True)[0])
    return o


def exact(P, r, ascuns_zile: int) -> dict:
    """La fel, dar numai pentru regula asta, cu volumul și cu numărul ei de piețe: verificarea dinaintea calculului."""
    u, taie = r["univers"], P.ora_max // 24 - ascuns_zile
    a, b = _tabele(P, u, taie, not de_contract(r))
    return {"zile_vazute": taie, "niveluri": [u["volum_min_usd"]], "contract": {u["clasa"]: [a]}, "activ": {}, "ascuns": {u["clasa"]: [b]}}


# ---------- judecata ----------
def de_contract(r) -> list:
    """Seriile regulii care există numai pe contractul Kraken."""
    return [c["serie"] for c in r["cand"] if c["serie"].startswith(NUMAI_CONTRACT)]


def _permise(r, serie: str, cate: int) -> list:
    """Zilele (0 = luni) sau orele la care regula are voie să dea semnal."""
    C = [c for c in r["cand"] if c["serie"] == serie]
    return [x for x in range(cate) if all(x < c["prag"] if c["op"] == "<" else x > c["prag"] if c["op"] == ">" else x == c["prag"] for c in C)]


def incape(r, m) -> tuple:
    """(zilele clasei, zilele în care regula poate intra, câte tranzacții ar putea face cel mult). Ultima e o margine adevărată de sus: tranzacțiile de pe aceeași piață, și cele de pe același loc, stau la cel puțin
    `tine_ore` una de alta, deci într-o perioadă neîntreruptă de L ore încap cel mult L / tine_ore + 1."""
    zile, ore, H, K = _permise(r, "ziua", 7), len(_permise(r, "ora", 24)), r["tine_ore"], r["univers"]["cel_mult_piete"]
    pz = lambda Q: min(sum(m["pz"][k] for k in Q), K * sum(m["z"][k] for k in Q))  # noqa: E731
    Z, zp = sum(m["z"]), sum(m["z"][k] for k in zile)
    if r["stop_pct"] or r["tinta_pct"]:                      # o poziție se poate încheia oricât de repede, iar locul ei se eliberează
        return Z, zp, pz(zile) * ore
    return Z, zp, int(min(pz(zile) * min(ore, math.ceil(24 / H)), pz(range(7)) * 24 / H + (m["i"] if K >= m["max"] else K * Z), r["cel_mult_deodata"] * (Z * 24 / H + m["iz"])))


def _la(A, fel: str, clasa: str, volum: float) -> dict | None:
    """Numărătoarea de la cel mai mare prag care nu trece de volumul cerut: poate fi prea îngăduitoare, niciodată prea aspră."""
    L = (A.get(fel) or {}).get(clasa)
    k = max((i for i, v in enumerate(A["niveluri"]) if v <= volum), default=0)
    return L[k] if L else None


def cate(n, unu: str, multe: str) -> str:
    """„o zi”, „12 zile”, „1.637 de zile”."""
    return unu if n == 1 else f"{nr(n)} {multe}" if n == 0 or 0 < n % 100 < 20 else f"{nr(n)} de {multe}"


def _lipsa(r, A) -> tuple | None:
    """Ce lipsește cel mai mult: (textul, peste câte zile va fi destul; None = nu se știe). None = nu lipsește nimic."""
    clasa, volum = r["univers"]["clasa"], r["univers"]["volum_min_usd"]
    v = (None if de_contract(r) else _la(A, "activ", clasa, volum)) or _la(A, "contract", clasa, volum)
    if v is None:
        return None
    f = 2 if any(c["serie"] not in CALENDAR for c in r["cand"]) else 1      # celelalte condiții lasă afară o parte din zile: se cere loc pentru de două ori cât cere dovada
    Z, zp, n = incape(r, v)
    if not Z:
        return f"nicio piață din clasa „{clasa}” nu a avut {nr(volum)} USD pe zi pe istoricul văzut", None
    cap, o = f"clasa „{clasa}” are {cate(Z, 'o zi', 'zile')} de istoric văzut la {nr(volum)} USD pe zi", []
    if Z < MIN_CLASA:
        o.append((f"{cap}, pe {cate(v['p'], 'o piață', 'piețe')}; trebuie cel puțin {MIN_CLASA} de zile", MIN_CLASA - Z))
    if zp < f * MIN_ZILE:
        k = len(_permise(r, "ziua", 7))
        o.append((f"{cap}, dar regula poate intra numai în {zp} dintre ele; trebuie cel puțin {f * MIN_ZILE}", math.ceil((f * MIN_ZILE - zp) * 7 / k) if k else None))
    elif n < f * MIN_VAZUT:
        o.append((f"{cap}, în care încap cel mult {cate(n, 'o tranzacție', 'tranzacții')} de {cate(r['tine_ore'], 'o oră', 'ore')}; trebuie loc pentru {f * MIN_VAZUT}", math.ceil(Z * (f * MIN_VAZUT / max(n, 1) - 1))))
    h = _la(A, "ascuns", clasa, volum)
    if h is not None and incape(r, h)[2] < MIN_ASCUNS:
        o.append((f"în ultimele 90 de zile, cele ascunse, încap cel mult {cate(incape(r, h)[2], 'o tranzacție', 'tranzacții')} ale regulii, iar proba cere {MIN_ASCUNS}", None))
    return max(o, key=lambda x: math.inf if x[1] is None else x[1]) if o else None


def verdict(r, A, acum=None, alte=None) -> dict | None:
    """None = are din ce fi judecată, sau acoperirea nu se știe încă. Altfel {„motiv”: pe românește, cel mult 300 de semne, cu ce se poate cere în loc; „de_la”: clipa (s) de la care va fi destul istoric, sau None}.
    `alte` = acoperirea tuturor claselor, când `A` e numai a regulii (`exact`): din ea se aleg propunerile."""
    if not isinstance(A, dict) or not A.get("niveluri") or not isinstance(A.get("contract"), dict):
        return None
    x = _lipsa(r, A)
    if x is None:
        return None
    u, o, alte = r["univers"], [], A if alte is None else alte
    destul = lambda q: isinstance(alte, dict) and (alte.get("contract") or {}).get(q["univers"]["clasa"]) and _lipsa(q, alte) is None  # noqa: E731
    cu = lambda **k: {**r, "univers": {**u, **k}}  # noqa: E731
    jos = next((v for v in reversed(alte.get("niveluri") or []) if v < u["volum_min_usd"] and destul(cu(volum_min_usd=float(v)))), None)
    if jos:
        o.append(f"aceeași regulă cu volum_min_usd {jos}")
    if de_contract(r) and destul({**r, "cand": [c for c in r["cand"] if not c["serie"].startswith(NUMAI_CONTRACT)] or [{"serie": "pret_schimbare_1h"}]}):
        o.append(f"o regulă fără {de_contract(r)[0]}: din preț, oră și zi se calculează și pe activul de bază")
    clase = [c for c in CLASE if c != u["clasa"] and destul(cu(clasa=c, volum_min_usd=min(u["volum_min_usd"], 500_000.0)))]
    if clase:
        o.append("ideea pe " + (", ".join(clase[:-1]) + " sau " if len(clase) > 1 else "") + clase[-1])
    if not o and r["tine_ore"] > 24:
        o.append("o poziție ținută mai puțin")
    de_la = None if x[1] is None or x[1] > 400 else (time.time() if acum is None else acum) + x[1] * ZI_S
    t, cand = f"Prea puțin istoric: {x[0]}.", f" Aici va fi destul de pe la {time.strftime('%d.%m.%Y', time.gmtime(de_la))}." if de_la else ""
    bucati = [f" Cere în loc {'; sau '.join(o[:k])}." for k in range(len(o), 0, -1)]
    return {"motiv": t + next((b for b in bucati if len(t + b + cand) <= 300), "") + cand, "de_la": de_la}


# ---------- pe scurt, pentru Claude ----------
def pe_scurt(A) -> list:
    """Un rând cu zilele și piețele fiecărei clase; al doilea, despre activul de bază, când există."""
    if not isinstance(A, dict) or not A.get("niveluri") or not isinstance(A.get("contract"), dict):
        return []
    o, cu = [], []
    for cl in CLASE:
        volum = 500_000 if cl in ("toate", "mari", "mici") else 100_000
        m, a = _la(A, "contract", cl, volum), _la(A, "activ", cl, volum)
        if m is None:
            continue
        z = sum((a or m)["z"])
        jos = sum((_la(A, "activ", cl, 0) or _la(A, "contract", cl, 0))["z"])
        o.append(f"{cl} {cate(z, 'o zi', 'zile')}, {cate((a or m)['p'], 'o piață', 'piețe')}" + ("" if z >= MIN_CLASA else f" (destul numai de la {nr(A['niveluri'][0])} USD)" if jos >= MIN_CLASA else " (prea puțin)"))
        if a and sum(a["z"]) > sum(m["z"]):
            cu.append(f"{cl} {cate(sum(m['z']), 'o zi', 'zile')}")
    r = ["Istoric văzut, la 500.000 USD pe zi la monede și 100.000 la restul: " + "; ".join(o) + f". Ce nu are destul istoric ({MIN_CLASA} de zile și loc pentru destule tranzacții) se refuză pe loc și nu se numără."] if o else []
    return r + (["La metale și indici, partea veche e activul de bază, nu contractul Kraken; intră numai la reguli din preț, oră, zi și Bitcoin. Cu volum, finanțare sau poziții rămân numai zilele contractului: " + ", ".join(cu) + "."] if cu else [])
