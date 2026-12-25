"""Creierul la vedere: tot ce îi trebuie paginii ca să refacă, din greutățile și din intrările adevărate, hotărârea unui creier. Aici nu se hotărăște nimic; numai se arată.

    retea(cale)       greutățile unui creier, normalizarea și numele pe românește ale intrărilor lui (`GET /api/creiere/retea?id=ada-1`)
    minut(...)        intrările minutului și ce au ales creierele vii (`date/curajos/neuroni.json`, scris de contul curajos; `GET /api/creiere/neuroni`)

Calculul pe care îl reface pagina (același cu `retea.valori` și `retea.calculeaza`), pentru o piață și o parte, cu x = intrările brute ale creierului, în ordinea din `intrari`:
    z = (x − med) / ab, oprit la ±taie
    pentru fiecare rețea și fiecare sămânță: strat ascuns: z = tanh(z · W + b); ultimul strat: y = z · W + b; apoi media semințelor (la un „sfat”, media membrilor)
    rata = q_usd · exp(y_rata, oprit între rata_lim); câștigul = y_castig · castig_pb; suma = q_usd · exp(y_suma, oprit între suma_lim)
    valoarea = rata · câștigul / 10.000, în USD pe minut, pentru fiecare din cele șase distanțe
Se alege distanța cu valoarea cea mai mare. Dacă ea nu e peste zero sau creierul nu a învățat din piața aceea (`piete`), stă deoparte (−1)."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import threading
import time
import zlib
from pathlib import Path

VERSIUNE = 1
ID = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
LIPSA = -32768
OCTETI_MAX = 78_000
VECHI_S = 180                                                # după trei minute fără unul nou, contul nu mai merge
PARTI = ("LONG", "SHORT")

GRUPURI = (("piata", "Piața"), ("valuri", "Valurile"), ("binance", "Binance"), ("btc_eth", "Bitcoin și Ethereum"), ("ora", "Ora"), ("finantare", "Finanțarea"), ("trecut", "Trecutul"), ("clasa", "Felul pieței"))
RETELE = {"rata": "cât de des ne umple cineva ordinul", "castig": "cât aduce o umplere", "suma": "cât de mare e o umplere"}
DISTANTE = ("foarte aproape", "aproape", "la mijloc", "ceva mai departe", "departe", "foarte departe")


# ---------- numele intrărilor, pentru un om care nu e programator ----------
def _nume_om() -> dict:
    """{numele din cod: (nume pentru amândouă părțile, la LONG, la SHORT, valoarea, întors)}. Ordinul de cumpărare e umplut de vânzări grăbite, cel de vânzare de cumpărări grăbite: de aceea multe
    intrări au nume diferite pe cele două părți.
    valoarea = [fel, a, unitatea, b]: din numărul brut x, ce se scrie pe ecran (S și σ sunt în pb: S = 10 · e^(intrarea 0), σ = 10 · e^(intrarea 1), ale aceleiași piețe și părți):
        exp      a · e^x                      ln1p     a · (e^x − 1)                 lin       a · x
        semn     ± a · (e^|x| − 1)            raport   a · x / (1 − |x|)             scor      a · atanh(x)
        miscare  a · x · σ                    spread   a · (x · max(S/2; 2,5) + b · S/2)
        da_nu    „da” dacă x > 0,5            ora      ora minutului                 zi        luni (x > 0), vineri (x < 0), altă zi (0)
    întors = 1: la SHORT numărul brut e scris cu semn schimbat (plus = în favoarea noastră); mișcarea adevărată a prețului e valoarea la LONG și minus valoarea la SHORT."""
    cand = {1: "în ultimul minut", 5: "în ultimele 5 minute", 15: "în ultimele 15 minute", 60: "în ultima oră"}
    vc, cv = ("vânzări", "cumpărări"), ("cumpărări", "vânzări")
    noi, ei = "spre ordinul nostru", "de partea cealaltă"
    o: dict = {}

    def pune(nume, text, val, intors=0):
        o[nume] = (text, text, text, list(val), intors)

    def flux(nume, sablon, cine, comun, val):
        o[nume] = (comun, sablon.format(cine[0]), sablon.format(cine[1]), list(val), 0)

    pune("ln_S", "diferența obișnuită dintre prețul de cumpărare și cel de vânzare", ("exp", 0.1, "%"))
    pune("ln_sigma", "cât se mișcă prețul de obicei într-un minut", ("exp", 0.1, "%"))
    pune("sigma_fata_de_S", "cât se mișcă prețul într-un minut, față de jumătate din diferența dintre cumpărare și vânzare", ("exp", 1, "ori"))
    pune("sigma_fata_de_ieri", "cât de agitată e piața acum, față de ultimele 24 de ore", ("exp", 1, "ori"))
    pune("ln_volum", "cât se tranzacționează aici într-o zi", ("exp", 1e6, "USD"))
    pune("activitate", "cât se tranzacționează în ultimele 15 minute, față de ultimele 24 de ore", ("exp", 1, "ori"))
    sub, peste = "cu cât sub prețul corect au vândut cei grăbiți, în ultima oră", "cu cât peste prețul corect au cumpărat cei grăbiți, în ultima oră"
    o["platit_n"] = ("cât au cedat la preț cei grăbiți " + noi + ", în ultima oră", sub, peste, ["spread", 0.01, "%", 1], 0)
    o["platit_o"] = ("cât au cedat la preț cei grăbiți " + ei + ", în ultima oră", peste, sub, ["spread", 0.01, "%", 1], 0)
    for h in (1, 5, 15):
        flux(f"val_n{h}", "valuri de {} grăbite, " + cand[h], vc, f"valuri grăbite {noi}, {cand[h]}", ("ln1p", 1, "valuri"))
    for h in (5, 15):
        flux(f"val_o{h}", "valuri de {} grăbite, " + cand[h], cv, f"valuri grăbite {ei}, {cand[h]}", ("ln1p", 1, "valuri"))
    for h in (1, 5, 15, 60):
        flux(f"adanc_n{h}", "bani în valuri adânci de {}, " + cand[h], vc, f"bani în valuri adânci {noi}, {cand[h]}", ("ln1p", 100, "USD"))
    for h in (5, 15):
        flux(f"adanc_o{h}", "bani în valuri adânci de {}, " + cand[h], cv, f"bani în valuri adânci {ei}, {cand[h]}", ("ln1p", 100, "USD"))
    for nume, h, cine, unde in (("cat_n5", 5, vc, noi), ("cat_n15", 15, vc, noi), ("cat_o15", 15, cv, ei)):
        flux(nume, "cât a împins prețul cel mai adânc val de {}, " + cand[h], cine, f"cât a împins prețul cel mai adânc val {unde}, {cand[h]}", ("miscare", 0.01, "%"))
    for nume, h, cine, unde in (("lichid_n15", 15, ("LONG", "SHORT"), noi), ("lichid_n60", 60, ("LONG", "SHORT"), noi), ("lichid_o15", 15, ("SHORT", "LONG"), ei)):
        flux(nume, "poziții de {} închise cu forța, " + cand[h], cine, f"poziții închise cu forța, {unde}, {cand[h]}", ("ln1p", 100, "USD"))
    for h in (1, 5, 15, 60):
        o[f"dez{h}"] = (f"cât de mult apasă spre noi, față de partea cealaltă, {cand[h]}", f"cu cât sunt mai multe vânzări decât cumpărări, {cand[h]}", f"cu cât sunt mai multe cumpărări decât vânzări, {cand[h]}", ["lin", 100, "%"], 0)
    flux("usd_n1", "bani din {} grăbite, " + cand[1], vc, f"bani grăbiți {noi}, {cand[1]}", ("ln1p", 100, "USD"))
    for h in (1, 5, 15):
        flux(f"toate_n{h}", "pe toate piețele: bani în valuri adânci de {}, " + cand[h], vc, f"pe toate piețele: bani în valuri adânci spre partea noastră, {cand[h]}", ("ln1p", 1000, "USD"))
    flux("toate_o5", "pe toate piețele: bani în valuri adânci de {}, " + cand[5], cv, f"pe toate piețele: bani în valuri adânci {ei}, {cand[5]}", ("ln1p", 1000, "USD"))
    for h in (5, 15):
        flux(f"toate_lichid_n{h}", "pe toate piețele: poziții de {} închise cu forța, " + cand[h], ("LONG", "SHORT"), f"pe toate piețele: poziții închise cu forța, spre partea noastră, {cand[h]}", ("ln1p", 1000, "USD"))
    flux("piete_n5", "câte piețe au avut valuri adânci de {}, " + cand[5], vc, f"câte piețe au avut valuri adânci spre partea noastră, {cand[5]}", ("lin", 68, "piețe"))
    flux("piete_o5", "câte piețe au avut valuri adânci de {}, " + cand[5], cv, f"câte piețe au avut valuri adânci {ei}, {cand[5]}", ("lin", 68, "piețe"))
    for h in (1, 5, 15, 60):
        pune(f"misc{h}", "cât s-a mișcat prețul " + cand[h], ("miscare", round(0.01 * h ** 0.5, 6), "%"), 1)
    for h in (1, 5):
        pune(f"misc{h}_abs", "cât de tare s-a mișcat prețul " + cand[h] + ", în sus sau în jos", ("miscare", round(0.01 * h ** 0.5, 6), "%"))
    pune("dif_kraken", "cu cât e Kraken peste Binance, față de obicei", ("spread", 0.01, "%", 0), 1)
    x = ("lin", 1, "× cât de obicei")
    for h in (1, 5, 15, 60):
        pune(f"btc{h}", "cât s-a mișcat Bitcoin " + cand[h], x, 1)
    for h in (5, 15):
        pune(f"eth{h}", "cât s-a mișcat Ethereum " + cand[h], x, 1)
    pune("btc_agitat", "cât de agitat e Bitcoin în ultima oră, față de ultima zi", ("exp", 1, "ori"))
    pune("btc5_abs", "cât de tare s-a mișcat Bitcoin " + cand[5] + ", în sus sau în jos", x)
    for h in (5, 15):
        pune(f"monede{h}", "cât s-au mișcat, în medie, toate monedele " + cand[h], x, 1)
    pune("ora_sin", "ora din zi: prima sau a doua jumătate a zilei", ("ora",))
    pune("ora_cos", "ora din zi: mai aproape de miezul nopții sau de prânz", ("ora",))
    pune("ora_sin2", "ora din zi: în care sfert al zilei suntem", ("ora",))
    pune("ora_cos2", "ora din zi: la marginea sau la mijlocul sfertului", ("ora",))
    pune("weekend", "e sâmbătă sau duminică", ("da_nu",))
    pune("sua", "bursa din New York e deschisă", ("da_nu",))
    pune("sua_inceput", "bursa din New York s-a deschis de mai puțin de 30 de minute", ("da_nu",))
    pune("luni_vineri", "e luni sau vineri", ("zi",))
    pune("fin_primita", "cât primim din finanțare dacă ținem poziția (minus = plătim)", ("semn", 0.01, "% pe oră"))
    pune("fin_marime", "cât de mare e finanțarea, oricine ar plăti-o", ("ln1p", 0.01, "% pe oră"))
    pune("fin_minute", "cât mai e până la următoarea finanțare", ("lin", 60, "minute"))
    from .intrari import BRATE
    for k, d in zip(BRATE, DISTANTE):
        pune(f"scor14_k{k:g}", f"cât de constant au câștigat, în 14 zile, ordinele puse {d}", ("scor", 3, "puncte"))
        pune(f"trei_zile_k{k:g}", f"câștigul pe zi al ordinelor de 100 USD puse {d}, în ultimele 3 zile", ("raport", 0.5, "USD"))
        pune(f"ieri_k{k:g}", f"câștigul de ieri al ordinelor de 100 USD puse {d}", ("raport", 1, "USD"))
    pune("monede", "piața e o monedă", ("da_nu",))
    pune("actiuni", "piața e o acțiune", ("da_nu",))
    pune("marfuri", "piața e o marfă (aur, argint, petrol)", ("da_nu",))
    pune("invers", "piața urcă atunci când acțiunile din spatele ei coboară", ("da_nu",))
    pune("are_binance", "piața există și pe Binance", ("da_nu",))
    return o


OM = _nume_om()


def intrari_om() -> list:
    """Toate cele 89 de intrări, în ordinea lor din `intrari.NUME`."""
    from . import intrari as I
    gr = {i: g for g, L in I.GRUPURI.items() for i in L}
    return [{"i": i, "nume": n, "om": OM[n][0], "om_long": OM[n][1], "om_short": OM[n][2], "grup": gr[i], "valoare": OM[n][3], "intors": OM[n][4]} for i, n in enumerate(I.NUME)]


# ---------- greutățile unui creier ----------
def _b64(a, tip="<f4"):
    import numpy as np
    a = np.asarray(a)
    return {"forma": list(a.shape), "b64": base64.b64encode(np.ascontiguousarray(a, tip).tobytes()).decode("ascii")}


def _un_creier(M, toate) -> dict:
    return {"intrari": [toate[int(i)] for i in M["ix"]], "med": [float(x) for x in M["med"]], "ab": [float(x) for x in M["ab"]],
            "retele": {ce: [[[_b64(w), _b64(b)] for w, b in W] for W in M[ce]] for ce in RETELE}}


def retea(cale) -> dict:
    """Tot creierul, gata de trimis paginii. `cale`: fișierul lui din `date/creiere/modele/`."""
    from . import intrari as I, retea as R
    cale = Path(cale)
    sha = hashlib.sha256(cale.read_bytes()).hexdigest()
    M, toate = R.incarca(cale), intrari_om()
    membri = M.get("membri") or [M]
    o = {"versiune": VERSIUNE, "id": str(M["meta"].get("id") or cale.stem), "nume": str(M["meta"].get("nume") or cale.stem), "sha": sha, "brate": list(I.BRATE), "distante": list(DISTANTE), "q_usd": float(M["q_usd"]),
         "formula": {"taie": R.TAIE, "castig_pb": R.CASTIG_PB, "rata_lim": [-20.0, 1.5], "suma_lim": [-6.0, 1.0]}, "grupuri": [{"id": g, "nume": n, "culoare_nr": j} for j, (g, n) in enumerate(GRUPURI)],
         "retele_om": RETELE, "piete": None if M.get("piete") is None else [str(p) for p in M["piete"]], "parametri": R.parametri(M)}
    if M.get("membri"):
        return {**o, "membri": [_un_creier(m, toate) for m in membri]}
    return {**o, **_un_creier(M, toate)}


_memorie: dict = {}                                          # cale -> (mărime, ora fișierului, eticheta, corpul): greutățile unui creier nu se schimbă niciodată
_lacat = threading.Lock()


def raspuns_retea(dosar_creiere, id_, etag=None) -> tuple:
    """(codul HTTP, corpul, antetele) pentru `GET /api/creiere/retea?id=…`."""
    if not isinstance(id_, str) or not ID.fullmatch(id_):
        return 400, _corp({"eroare": "Lipsește numele creierului."}), {}
    cale = Path(dosar_creiere) / "modele" / f"{id_}.npz"
    try:
        s = cale.stat()
        with _lacat:
            m = _memorie.get(str(cale))
        if m is None or m[:2] != (s.st_size, s.st_mtime_ns):
            d = retea(cale)
            c = _corp(d)
            m = (s.st_size, s.st_mtime_ns, f"{d['sha']}-{zlib.crc32(c):08x}", c)      # și restul contează: numele intrărilor se pot scrie mai bine într-o versiune nouă
            with _lacat:
                if len(_memorie) >= 32:
                    _memorie.clear()
                _memorie[str(cale)] = m
    except FileNotFoundError:
        return 404, _corp({"eroare": "Creierul acesta nu există."}), {}
    except Exception as e:  # noqa: BLE001 — un model stricat nu dărâmă pagina
        return 503, _corp({"eroare": f"Creierul nu se poate citi acum ({type(e).__name__})."}), {}
    antet = {"ETag": f'"{m[2]}"', "Cache-Control": "no-cache"}      # se ține minte, dar se întreabă de fiecare dată dacă mai e același
    if etag and m[2] in etag:
        return 304, b"", antet
    return 200, m[3], antet


def _corp(d) -> bytes:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


# ---------- minutul ----------
def distanta(S, sigma, k):
    """Cât de departe de prețul corect stă ordinul, în pb, când se alege brațul k (indicele în BRATE): regula plasei, cel puțin 5 pb. Dacă umbra ține deja ceva pe partea aceea, plasa îl pune și mai
    departe, până la de două ori; asta nu se vede aici."""
    import numpy as np
    from .intrari import BRATE
    return np.maximum(5.0, np.asarray(S, float) / 2 + np.asarray(BRATE)[np.maximum(k, 0)] * np.asarray(sigma, float))


def minut(t_s, piete, X, bune, creiere: dict, conduce=None, piete_oprite=(), motive=None, text=None, octeti=OCTETI_MAX) -> bytes:
    """Corpul lui `neuroni.json`.
    X [piețe, 2, 89] intrările brute; bune [piețe] = 0 unde în minutul acesta creierele nu au avut voie să hotărască (toate stau deoparte), cu motivul în `motive` {piața: text};
    creiere = {id: (k [piețe, 2] cu −1 = stă deoparte, usd [piețe, 2] cât pune, piețele pe care are voie să stea: nume, mască [piețe] sau None = toate[, amprenta modelului cu care a hotărât])}.
    Se scriu numai piețele despre care un creier viu are ce spune; dacă tot nu încape, rămân cele pe care stau mai multe creiere. Valoarea unei intrări = întregul × scara coloanei ei."""
    import numpy as np
    X, bune, M, motive = np.asarray(X, "f4"), np.asarray(bune, bool), len(piete), motive or {}
    are = np.zeros(M, bool)
    for _k, _u, stie, *_ in creiere.values():
        are |= True if stie is None else stie if np.asarray(stie).dtype == bool else np.isin(np.asarray(piete, str), np.asarray(stie, str))
    L = np.flatnonzero(are if are.any() else np.ones(M, bool))
    rang = bune.astype(float)
    for k, *_ in creiere.values():
        rang += (np.asarray(k) >= 0).sum(1)
    vad = np.isfinite(X).all((1, 2))
    S, sigma = 10 * np.exp(X[:, :, 0].astype(float)), 10 * np.exp(X[:, :, 1].astype(float))
    while True:
        x = np.where(vad[L][:, None, None], X[L], 0.0)
        mare = np.abs(x).max((0, 1)) if len(L) else np.zeros(X.shape[2])
        scara = np.array([float(f"{max(m, 1e-3) / 32000.0:.7g}") for m in mare])
        q = np.where(vad[L][:, None, None], np.rint(x / scara), LIPSA).astype("<i2")
        C = {}
        for i, (k, usd, _s, *sha) in creiere.items():
            k = np.asarray(k)[L].astype(int)
            pb = np.where(k >= 0, distanta(S[L], sigma[L], k), 0.0)
            C[i] = {"k": k.ravel().tolist(), "usd": [int(v) for v in np.rint(np.asarray(usd, float)[L]).ravel()], "pb": [v or 0 for v in np.round(pb, 1).ravel().tolist()], **({"sha": sha[0]} if sha and sha[0] else {})}
        d = {"versiune": VERSIUNE, "t": int(t_s), "piete": [str(piete[j]) for j in L], "parti": list(PARTI), "X": base64.b64encode(q.tobytes()).decode("ascii"), "scara": scara.tolist(), "lipsa": LIPSA,
             "creiere": C, "motive": {str(piete[j]): str(motive.get(str(piete[j])) or "fără date bune acum") for j in L if not bune[j]}, "conduce": conduce or "batran", "piete_oprite": sorted(map(str, piete_oprite)), "text": text}
        c = _corp(d)
        if len(c) <= octeti or len(L) <= 20:
            return c
        raman = max(int(len(L) * octeti / len(c) * 0.98), 20)
        L = np.sort(L[np.argsort(-rang[L], kind="stable")[:raman]])


def scrie(cale, *a, **k):
    """Scrie minutul prin fișier temporar. Se cheamă din firul ajutător al contului."""
    from .hrana import inlocuieste
    cale = Path(cale)
    c = minut(*a, **k)
    tmp = cale.with_name(cale.name + ".tmp")
    tmp.write_bytes(c)
    inlocuieste(tmp, cale)


def raspuns_minut(dosar_curajos, acum=None) -> bytes:
    """Corpul pentru `GET /api/creiere/neuroni`: ultimul minut scris, cu `stare` = „merge” sau „oprit” (contul nu a mai scris de trei minute ori nu a scris niciodată)."""
    cale = Path(dosar_curajos) / "neuroni.json"
    for _ in range(3):
        try:
            c = cale.read_bytes()
            t = re.match(rb'\{"versiune":\d+,"t":(\d+),', c)
            if t is None or not c.endswith(b"}"):
                raise ValueError("altă formă")
            merge = (time.time() if acum is None else acum) - int(t.group(1)) < VECHI_S
            return b'{"stare":"' + (b"merge" if merge else b"oprit") + b'",' + c[1:]
        except FileNotFoundError:
            return _corp({"stare": "oprit", "text": "Contul curajos nu a scris încă niciun minut."})
        except (OSError, ValueError):
            time.sleep(0.02)
    return _corp({"stare": "oprit", "text": "Ultimul minut nu se poate citi chiar acum; se încearcă din nou."})
