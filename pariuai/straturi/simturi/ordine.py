"""Ordinele: ce fac cei grăbiți pe Kraken. Cumpărări și vânzări care nu așteaptă, valuri adânci, poziții închise cu forța, cât a cedat registrul; pe piața proprie și pe toate deodată.

Intrările vin din cele 89 ale plasei (`creiere/intrari.py`), pe care contul curajos le strânge oricum în fiecare minut. Acolo fiecare piață e văzută de două ori, din partea LONG și din partea SHORT;
aici, o singură dată: cumpărări minus vânzări (încotro se apasă) și cumpărări plus vânzări (cât de tare). Mișcările prețului își păstrează semnul adevărat.
Partea „factor” privește la fel toate piețele: aceeași listă de 68 mereu, ca numerele să însemne pe viu ce au însemnat la învățat.
Vorbește despre 5, 15 și 60 de minute și numai despre piețele din care a învățat (`piete` din fișa modelului)."""
from __future__ import annotations

from pathlib import Path

import numpy as np

from ...creiere import intrari as I
from ..comun import CLASE, PAS_S, T_PROBA, T_VIU, citeste_piete, clase
from . import Lista, pe_clase

ID = "ordine"
CE = "cumpărările și vânzările grăbite de pe Kraken, valurile adânci, pozițiile închise cu forța"
BARE = 0                                                     # nu folosește barele Binance

_PE = {"1": "ultimul minut", "5": "ultimele 5 minute", "15": "ultimele 15 minute", "60": "ultima oră"}
# (numele din plasă, cuvintele): la fiecare, coloana LONG = vânzările, coloana SHORT = cumpărările
_FEL = {"val": "valuri", "adanc": "bani în valuri adânci", "cat": "cât a împins prețul cel mai adânc val", "lichid": "poziții închise cu forța", "usd": "bani grăbiți",
        "toate": "pe toate piețele, bani în valuri adânci", "toate_lichid": "pe toate piețele, poziții închise cu forța", "piete": "câte piețe au avut valuri adânci", "platit": "cât au cedat la preț cei grăbiți"}


def _parti(n):
    """„adanc_n15” → („adanc”, „15”)."""
    a, b = n.rsplit("_n", 1)
    return a, b or "60"


PERECHI = tuple(n for n in I.NUME if n.endswith("_n") or "_n" in n and n.rsplit("_n", 1)[1].isdigit())      # văzute din ambele părți: de aici ies diferența și suma
CU_SEMN = ("dez1", "dez5", "dez15", "dez60", "misc1", "misc5", "misc15", "misc60", "dif_kraken", "btc1", "btc5", "btc15", "btc60", "eth5", "eth15", "monede5", "monede15", "fin_primita")
LA_FEL = ("ln_S", "ln_sigma", "sigma_fata_de_S", "sigma_fata_de_ieri", "ln_volum", "activitate", "misc1_abs", "misc5_abs", "btc_agitat", "btc5_abs", "ora_sin", "ora_cos", "ora_sin2", "ora_cos2", "weekend", "sua", "sua_inceput",
          "luni_vineri", "fin_marime", "fin_minute", "actiuni", "marfuri", "invers", "are_binance")
_OM = {"misc": "mișcarea prețului în {}", "dez": "cu cât sunt mai multe cumpărări decât vânzări, în {}", "btc": "mișcarea lui Bitcoin în {}", "eth": "mișcarea lui Ethereum în {}", "monede": "mișcarea tuturor monedelor în {}",
       "dif_kraken": "cu cât e Kraken peste Binance, față de obicei", "fin_primita": "finanțarea: plus = o plătesc cei LONG", "ln_S": "diferența dintre cumpărare și vânzare", "ln_sigma": "cât se mișcă prețul într-un minut",
       "sigma_fata_de_S": "mișcarea față de diferența de preț", "sigma_fata_de_ieri": "agitația față de ultima zi", "ln_volum": "cât se tranzacționează pe zi", "activitate": "activitatea față de ultima zi",
       "misc1_abs": "cât de tare s-a mișcat prețul în ultimul minut", "misc5_abs": "cât de tare s-a mișcat prețul în ultimele 5 minute", "btc_agitat": "agitația lui Bitcoin", "btc5_abs": "cât de tare s-a mișcat Bitcoin în 5 minute",
       "ora_sin": "ora din zi", "ora_cos": "ora din zi", "ora_sin2": "ora din zi, de două ori pe zi", "ora_cos2": "ora din zi, de două ori pe zi", "weekend": "sâmbătă sau duminică", "sua": "bursa din New York e deschisă",
       "sua_inceput": "abia s-a deschis New York", "luni_vineri": "luni (+) sau vineri (−)", "fin_marime": "cât de mare e finanțarea", "fin_minute": "cât mai e până la finanțare", "actiuni": "e acțiune", "marfuri": "e marfă",
       "invers": "urcă atunci când acțiunile coboară", "are_binance": "e și pe Binance"}


def _om(n):
    if n in _OM:
        return _OM[n]
    f = n.rstrip("0123456789")
    return _OM[f].format(_PE[n[len(f):]])


def _lista(nume, prefix=""):
    return Lista(("apasă", [(f"{prefix}{n}_dif", f"{_FEL[_parti(n)[0]]}: cumpărări minus vânzări, în {_PE[_parti(n)[1]]}") for n in nume[0]]), ("tărie", [(f"{prefix}{n}_tot", f"{_FEL[_parti(n)[0]]}: cumpărări și vânzări la un loc, în {_PE[_parti(n)[1]]}")
                 for n in nume[0]]), ("mișcări", [(prefix + n, _om(n)) for n in nume[1]]), ("piața", [(prefix + n, _om(n)) for n in nume[2]]))


PROPRIU = _lista((PERECHI, CU_SEMN, LA_FEL))
_F_PERECHI = tuple(n for n in PERECHI if n.startswith(("toate", "piete")))
_F_SEMN = ("btc1", "btc5", "btc15", "btc60", "eth5", "eth15", "monede5", "monede15")
_F_FEL = ("btc_agitat", "btc5_abs", "ora_sin", "ora_cos", "ora_sin2", "ora_cos2", "weekend", "sua", "sua_inceput", "luni_vineri")
_F_MEDII = ("dez1", "dez5", "dez15", "dez60", "misc1", "misc5", "misc15", "misc60")      # media lor pe piețele clasei: cine rămâne în urmă
_g = _lista((_F_PERECHI, _F_SEMN, _F_FEL), "f_")
FACTOR = Lista(*[(g, [(c, o) for c, o, h in zip(_g.cod, _g.om, _g.grup) if h == g]) for g in ("apasă", "tărie", "mișcări", "piața")],
               ("clasa", [("f_medie_" + n, "media clasei: " + _om(n)) for n in _F_MEDII] + [("f_actiune", "clasa acțiunilor"), ("f_marfa", "clasa mărfurilor"), ("f_indice", "clasa indicilor")]))
INTRARI = {"propriu": PROPRIU.cod, "factor": FACTOR.cod}
LISTE = {"propriu": PROPRIU, "factor": FACTOR}
_P, _S, _L = ([I.IX[n] for n in L] for L in (PERECHI, CU_SEMN, LA_FEL))
_FP, _FS, _FL, _FM = ([I.IX[n] for n in L] for L in (_F_PERECHI, _F_SEMN, _F_FEL, _F_MEDII))
_INTORS = np.array([-1.0 if n.startswith("dez") or n == "fin_primita" else 1.0 for n in CU_SEMN], "f4")      # văzute din LONG: plus = apasă vânzătorii, plus = primim noi; aici plus = apasă cumpărătorii, plus = plătesc cei LONG
_INTORS_M = np.array([-1.0 if n.startswith("dez") else 1.0 for n in _F_MEDII], "f4")


def _valori() -> dict:
    """Cum se scrie pe ecran fiecare intrare (formele, în VIU.md). Diferența și suma vin din aceleași două cifre: se arată ele, cumpărările și vânzările."""
    from ...creiere.neuroni import OM
    v = lambda n: list(OM[n][3])
    doua = lambda n, p="": ["doua", v(n), f"{p}{n}_dif", f"{p}{n}_tot", *(("SHORT închise", "LONG închise") if "lichid" in n else ("cumpărări", "vânzări"))]
    P = {f"{n}_{x}": doua(n) for n in PERECHI for x in ("dif", "tot")} | {n: v(n) for n in (*CU_SEMN, *LA_FEL)}
    F = {f"f_{n}_{x}": doua(n, "f_") for n in _F_PERECHI for x in ("dif", "tot")} | {"f_" + n: v(n) for n in (*_F_SEMN, *_F_FEL)}
    F.update({"f_medie_" + n: v(n) if n.startswith("dez") else ["lin", 1, "× cât de obicei"] for n in _F_MEDII}, **{n: ["da_nu"] for n in ("f_actiune", "f_marfa", "f_indice")})
    return {"propriu": P, "factor": F}


VALORI = _valori()


def propriu(X) -> np.ndarray:
    """X [..., 2, 89] (LONG, SHORT) → [..., d] float32."""
    X = np.asarray(X, "f4")
    a, b = X[..., 0, :], X[..., 1, :]
    return np.concatenate([b[..., _P] - a[..., _P], b[..., _P] + a[..., _P], a[..., _S] * _INTORS, a[..., _L]], -1)


def factor(X, ok, clasa, reper) -> np.ndarray:
    """X [M, 2, 89], ok [M], clasa [M] (indicele din comun.CLASE), reper [M] = piețele din lista fixă de 68 → [4 clase, d_f]. NaN dacă nu e nicio piață bună."""
    X, bune = np.asarray(X, "f4"), np.asarray(ok, bool) & reper
    o = np.full((len(CLASE), len(FACTOR)), np.nan, "f4")
    if not bune.any():
        return o
    # ce e la fel la toate piețele se ia ca mijloc, nu de la prima: o singură piață cu date vechi nu strică rândul
    a, b = np.median(X[bune][:, 0], 0), np.median(X[bune][:, 1], 0)
    comun = np.concatenate([b[_FP] - a[_FP], b[_FP] + a[_FP], a[_FS], a[_FL]])
    G, o3 = np.array([0, 1, 2, 1])[np.asarray(clasa)], np.zeros((3, len(_FM)), "f4")
    for g in range(3):
        q = bune & (G == g)
        if q.any():
            o3[g] = X[q][:, 0][:, _FM].mean(0) * _INTORS_M
    o[:, :len(comun)] = comun
    o[:, len(comun):len(comun) + len(_FM)] = pe_clase(o3.T).T
    o[:, -3:] = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], "f4")
    return o


# ---------- rândurile din care învață ----------
def randuri(bucati, piete, pas=PAS_S) -> tuple:
    """Din intrările brute păstrate zi cu zi (`scor.IntrariKraken`; zilele din studiu au aceeași formă), cu aceleași funcții ca pe viu: (propriu, factor), în forma cerută de `invatare.simt`.
    `piete` = lista din piete.json; `piata` = locul în ea. pas = din câte în câte secunde (300 sau 900)."""
    ix, cl = {p["simbol"]: i for i, p in enumerate(piete)}, clase(piete)
    P, F = {"t": [], "piata": [], "X": []}, {"t": [], "clasa": [], "X": []}
    for b in bucati:
        loc = np.array([ix.get(str(p), -1) for p in b["piete"]])
        o = np.argsort(np.where(loc < 0, 1 << 30, loc))[:int((loc >= 0).sum())]      # piețele cunoscute, în ordinea listei
        clasa, reper = cl[loc[o]], np.array([str(b["piete"][j]) in I.REPER for j in o])
        for i in np.flatnonzero(b["t"] % pas == 0):
            X = b["X"][i][o].astype("f4")
            ok = (b["ok"][i][o] != 0) & np.isfinite(X).all((1, 2))
            if not ok.any():
                continue
            t, j = int(b["t"][i]), np.flatnonzero(ok)
            Xf = factor(np.nan_to_num(X), ok, clasa, reper)
            q = np.flatnonzero(np.isfinite(Xf).any(1))
            for D, k, v, x in ((P, "piata", loc[o][j].astype("i2"), propriu(X[j])), (F, "clasa", q, Xf[q])):
                D["t"].append(np.full(len(v), t, "i8"))
                D[k].append(v)
                D["X"].append(x)
    if not P["t"]:
        return None, None
    return tuple({**{k: np.concatenate(v) for k, v in D.items()}, "nume": L.cod, "grup": L.grup, "om": L.om} for D, L in ((P, PROPRIU), (F, FACTOR)))


def istoric(dosar, de_la, pana_la, viu=False, pas=PAS_S) -> tuple:
    """Pentru noapte: rândurile din `<dosar>/kraken/` (zilele studiului și cele păstrate pe viu). Luna de probă nu se citește; zilele vii, numai cu viu=True."""
    from ..scor import IntrariKraken
    k, o = IntrariKraken(Path(dosar) / "kraken", []), []
    for a, b in ((int(de_la), min(int(pana_la), T_PROBA)), (max(int(de_la), T_VIU), int(pana_la) if viu else 0)):
        for x in k.citeste(a, b) if a < b else ():
            q = (x["t"] >= a) & (x["t"] < b)
            if q.any():
                o.append({**x, "t": x["t"][q], "X": x["X"][q], "ok": x["ok"][q]})
    return randuri(o, citeste_piete(Path(__file__).resolve().parents[1] / "piete.json"), pas)


def intrari(c) -> dict | None:
    if c.ordine is None:
        return None
    X, ok = c.ordine
    return {"X": propriu(X), "ok": ok & np.isfinite(X).all((1, 2)), "Xf": factor(np.nan_to_num(X), ok & np.isfinite(X).all((1, 2)), c.clasa, np.array([p["simbol"] in I.REPER for p in c.piete]))}
