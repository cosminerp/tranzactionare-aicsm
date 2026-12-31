"""Limitele tranzacțiilor hotărâte de Claude, într-un singur loc. Dirijorul verifică forma înainte să scrie, contul curajos verifică din nou tot înainte să deschidă, iar rolul își ia cifrele de aici.
Numai biblioteca standard: modulul se încarcă și în aplicație."""
from __future__ import annotations

import math
from typing import NamedTuple

ODATA = 3                                                    # tranzacții noi la o gândire
MAX_DESCHISE = 8
USD_MIN, USD_MAX, TOTAL_MAX = 1500, 10000, 60000             # o poziție; toate la un loc. La un cont mic, mai puțin: vezi `dupa_cont`
STOP_MIN, STOP_MAX, TINTA_ORI, TINTA_MAX = 0.8, 8.0, 1.2, 50.0      # în % din preț; ținta: cel puțin de 1,2 ori stopul
PIERDERE_MAX, PIERDERE_ZI = 250, 1000                        # USD: la stop, cu comisioane cu tot; într-o zi
ORE_MIN, ORE_MAX = 2, 120
LEVIER_MAX = 10
CASTIG_MIN = 20                                              # USD: atât cel puțin trebuie să aducă o poziție la țintă, cu comisioanele și spreadul scăzute; sub atât nu se intră
DIN_VOLUM, SPREAD_MAX_PB = 0.01, 25                          # partea din volumul pieței pe 24 de ore; diferența dintre cumpărare și vânzare, în sutimi de procent
VECHI_S = 600                                                # o hotărâre mai veche nu se mai execută
MOTIV_MAX = 160
VOLUM_MIN = USD_MIN / DIN_VOLUM                              # sub atâta volum pe zi nu încape nici cea mai mică poziție
# Banii se câștigă. Scris pe 31.12.2026, după 27 de tranzacții cu bani, cele mai multe pierdute, și înainte de prima pe hârtie; pragurile de întoarcere sunt cele ale elevului (dirijor/elev.py)
PIERDE_N = 20                                                # cu bani: după atâtea încheiate, dacă e pe minus și sub martor, trece pe hârtie
HARTIE_N, HARTIE_ZILE, HARTIE_T = 40, 7, 1.3                 # pe hârtie: atâtea perechi, din cel puțin atâtea zile, pe plus, peste martor și cu atâta siguranță → din nou cu bani


def _nr(x) -> float | None:
    try:
        return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None
    except OverflowError:
        return None


def _ro(x) -> str:
    return f"{x:,.10g}".replace(",", "\0").replace(".", ",").replace("\0", ".")


def forma(x) -> tuple[dict | None, str | None]:
    """(tranzacția curată, None) sau (None, de ce nu se poate). Aici stau limitele care nu depind de piață sau de cont."""
    if not isinstance(x, dict):
        return None, "nu e o tranzacție"
    sens = str(x.get("sens") or "").strip().upper()
    if not isinstance(x.get("piata"), str) or not x["piata"]:
        return None, "lipsește piața"
    if sens not in ("LONG", "SHORT"):
        return None, "sensul e LONG sau SHORT"
    v = {k: _nr(x.get(k)) for k in ("usd", "stop_pct", "tinta_pct", "orizont_ore", "incredere")}
    lipsa = [k for k, y in v.items() if y is None]
    if lipsa:
        return None, "lipsește sau nu e număr: " + ", ".join(lipsa)
    if not USD_MIN <= v["usd"] <= USD_MAX:
        return None, f"suma e între {_ro(USD_MIN)} și {_ro(USD_MAX)} USD, nu {_ro(round(v['usd'], 2))}"
    if not STOP_MIN - 1e-9 <= v["stop_pct"] <= STOP_MAX + 1e-9:
        return None, f"stopul e între {_ro(STOP_MIN)}% și {_ro(STOP_MAX)}%, nu {_ro(round(v['stop_pct'], 3))}%"
    if v["tinta_pct"] < TINTA_ORI * v["stop_pct"] - 1e-9:
        return None, f"ținta e cel puțin de {_ro(TINTA_ORI)} ori stopul, adică {_ro(round(TINTA_ORI * v['stop_pct'], 3))}%, nu {_ro(round(v['tinta_pct'], 3))}%"
    if v["tinta_pct"] > TINTA_MAX:
        return None, f"ținta e cel mult {_ro(TINTA_MAX)}%"
    if not ORE_MIN <= v["orizont_ore"] <= ORE_MAX:
        return None, f"orizontul e între {ORE_MIN} și {ORE_MAX} de ore, nu {_ro(round(v['orizont_ore'], 2))}"
    if not 0 <= v["incredere"] <= 1:
        return None, "încrederea e între 0 și 1"
    motiv = " ".join(str(x.get("motiv") or "").split())
    if not motiv:
        return None, "lipsește motivul"
    return {"piata": x["piata"], "sens": sens, **v, "motiv": motiv if len(motiv) <= MOTIV_MAX else motiv[:MOTIV_MAX - 1].rstrip() + "…"}, None


class DupaCont(NamedTuple):
    usd_max: int
    total: int
    pierdere: int                                            # la un stop
    pierdere_zi: int


def dupa_cont(valoare: float) -> DupaCont:
    """Limitele în USD la cât are contul acum: întregi de la 25.000 USD în sus, mai mici sub atât (la 10.000 USD: 5.000 o poziție, 24.000 la un loc, 150 la un stop, 500 pe zi)."""
    v = max(float(valoare or 0.0), 0.0)
    return DupaCont(*(int(pas * round(min(sus, parte * v) / pas)) for sus, parte, pas in ((USD_MAX, .5, 1000), (TOTAL_MAX, 2.4, 1000), (PIERDERE_MAX, .015, 50), (PIERDERE_ZI, .05, 100))))


def pierde(n: int, net: float, claude: float, martor: float) -> bool:
    """Cu bani: destule tranzacții ca să se vadă, pe minus, și mai slab decât aceeași tranzacție cu sensul tras la sorți."""
    return n >= PIERDE_N and net < 0 and claude < martor


def dovada(perechi, de_la: float, acum: float) -> dict:
    """Pe hârtie: perechile [ora, Claude, martorul] de când a trecut pe hârtie → câte, din câte zile, cu cât, cât de sigur, și dacă a câștigat dreptul la bani."""
    v = [(float(a), float(b)) for t, a, b in perechi if t >= de_la]
    n, net, martor = len(v), sum(a for a, _b in v), sum(b for _a, b in v)
    d = [a - b for a, b in v]
    med = sum(d) / n if n else 0.0
    ab = math.sqrt(sum((x - med) ** 2 for x in d) / (n - 1)) if n > 1 else 0.0
    zile, t = max(acum - de_la, 0.0) / 86400, med / ab * math.sqrt(n) if ab > 0 else 0.0
    return {"n": n, "zile": round(zile, 1), "plus": sum(a > 0 for a, _b in v), "net": round(net, 2), "martor": round(martor, 2), "t": round(t, 2), "trece": n >= HARTIE_N and zile >= HARTIE_ZILE and net > 0 and net > martor and t >= HARTIE_T}


def castig_la_tinta(usd: float, tinta_pct: float, cost_pb: float) -> float:
    """Cât aduce la țintă, cu costul dus-întors scăzut. E un potențial, nu o șansă."""
    return usd * (tinta_pct / 100 - max(cost_pb, 0.0) / 1e4)


def suma_la_stop(stop_pct: float, cost_pb: float, pierdere: float = PIERDERE_MAX) -> float:
    """Cea mai mare poziție care pierde la stop cel mult `pierdere`, cu comisioanele și spreadul ei."""
    return pierdere / (stop_pct / 100 + max(cost_pb, 0.0) / 1e4)
