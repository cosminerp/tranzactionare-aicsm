"""Lucrătorul nopții: un proces, un fir, o singură sarcină, scrisă de dirijor într-un fișier. Rezultatul ajunge în `noapte/gata/<sarcina>.json`; nimic nu se socotește de două ori.

Datele lui (`noapte/date`): `tinte/` și `randuri/<simțul>/` din arhiva T1 (barele de 5 minute aduse deja pe calculator), de la 1.01.2024 la 14.10.2026, făcute o dată; zilele vii (de la 24.12.2026) se adaugă
în fiecare noapte din ce a păstrat procesul viu. Ferestrele: se învață până la 30.06.2026 și din zilele vii mai vechi de ZILE_ASCUNSE; copilul și părintele se judecă pe 1.07–14.10.2026, plus ultimele zile vii.
15.10–22.11.2026 (examen) și 23.11–23.12.2026 (luna de probă) nu se citesc deloc aici."""
from __future__ import annotations

import os

for _v in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):      # un singur fir pe proces; înainte de numpy
    os.environ.setdefault(_v, "1")

import faulthandler  # noqa: E402
import functools  # noqa: E402
import importlib  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import traceback  # noqa: E402
from pathlib import Path  # noqa: E402

from . import unelte  # noqa: E402
from .unelte import PACHET, amprenta_pachetului, amprenta_randurilor, citeste, dosar_gol, parintele_viu, prioritate_mica, respira, scrie, sha, varf_gb  # noqa: E402

PORNIT = "am pornit:"                                        # ce scrie un lucrător după ce și-a încărcat modulele
ALT_COD = 9
ZI, ORA = 86400, 3600
BARE_SIMT = ("grafic", "burse", "multime")
PRIMA, REFA = "2025-01-01", 3                                # mersul înainte: prima lună judecată, la câte luni se învață din nou
ZILE_VII, ZILE_ASCUNSE, ZILE_DE_INVATAT = 7, 10, 14          # câte zile vii întregi cer duelul și veghea; câte rămân ascunse pentru copii; câte trebuie strânse ca să merite învățate
VEGHE_T = -2.0                                               # „clar mai prost decât părintele”


# ---------- viața lucrătorului ----------
def _paza(viu, stop):
    """Lucrătorul iese când moare procesul mare, oricum ar muri, sau când i se cere. Nimic nu se citește de la intrarea standard (vezi conducta.py)."""
    while True:
        time.sleep(2)
        if not viu() or os.path.exists(stop):
            os._exit(7)


def _pune_respiratia():
    """Nimic lung nu merge fără să întrebe dacă e voie: învățatul are locul lui (RESPIRA); la examen și la fișiere se pune aici."""
    from .. import comun as C, examen as E, invatare as L, legatura as G
    from ..simturi import bare as B
    L.RESPIRA = respira
    for m, nume in ((C, ("scrie_npz", "aliniaza")), (E, ("corelatii", "t_zile", "_decile", "ln_student", "_treceri", "zile_amestecate")), (L, ("_exact", "_perechi", "brut", "calibreaza")), (G, ("aplica", "dreptate_la")),
                    (B, ("citeste_t1", "randuri_zi"))):
        for n in nume:
            f = getattr(m, n)

            def g(*a, _f=f, **k):
                respira()
                return _f(*a, **k)
            setattr(m, n, functools.wraps(f)(g))


def lucreaza(cale) -> int:
    s, t0 = citeste(cale), time.time()
    print(f"--- {time.strftime('%d.%m %H:%M:%S')} proces {os.getpid()}: încarc modulele", flush=True)
    faulthandler.dump_traceback_later(150, exit=False)       # dacă rămâne aici, jurnalul arată unde
    viu = parintele_viu(s["parinte"])
    prioritate_mica()
    sys.dont_write_bytecode = True
    try:
        import numpy
        import scipy.ndimage  # noqa: F401 — tot ce încarcă biblioteci se încarcă înainte să pornească vreun fir
        from .. import legatura  # noqa: F401
        from ..simturi import bare  # noqa: F401
        faulthandler.cancel_dump_traceback_later()
        print(f"{PORNIT} numpy {numpy.__version__}, în {time.time() - t0:.1f} s", flush=True)
        if s.get("cod") and s["cod"] != amprenta_pachetului():
            print("codul straturilor s-a schimbat de când a pornit noaptea: ies, o ia de la capăt procesul mare", flush=True)
            cod = ALT_COD
        else:
            threading.Thread(target=_paza, args=(viu, s["stop"]), daemon=True).start()
            unelte.TACE, unelte.PRETURI = not s.get("fara_pv"), Path(s["noapte"]).parents[1] / "curajos" / "parcurs.json"
            respira()
            _pune_respiratia()
            r = SARCINI[s["tip"]](s)
            scrie(s["gata"], {"nume": s["nume"], "la": int(time.time()), "secunde": round(time.time() - t0, 1), "gb": varf_gb(), "rezultat": r})
            cod = 0
    except BaseException:  # noqa: BLE001
        traceback.print_exc()
        cod = 1
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(cod)


# ---------- piețele, rândurile ----------
def _unelte():
    """(piețele, clasa fiecăreia, spreadul în pb, costul dus-întors în pb)"""
    import numpy as np
    from .. import comun as C
    P = C.citeste_piete(PACHET / "piete.json")
    k = (citeste(PACHET.parent / "curajos" / "piete.json") or {}).get("piete") or {}
    sp = np.array([float((k.get(p["simbol"]) or {}).get("S") or np.nan) for p in P])
    sp = np.where(np.isfinite(sp), sp, np.nanmedian(sp) if np.isfinite(sp).any() else 13.0)
    return P, C.clase(P), sp, 12 + sp


def _tinte(s) -> str:
    return f"{s['noapte']}/date/tinte"


def _modul(x):
    return importlib.import_module(f"pariuai.straturi.simturi.{x}")


def _lista(mod, parte) -> tuple:
    """(numele, grupurile, numele pe românește) intrărilor unei părți, cu cele din rezervă la urmă (grupul „primite”), dacă simțul are rezervă."""
    from .arhiva import listele
    from .familia import primite
    L = (getattr(mod, "LISTE", None) or {}).get(parte)
    st = dict(zip(L.cod, zip(L.grup, L.om))) if L is not None else {n: (mod.grup(n), mod.om(n)) for n in mod.INTRARI[parte]}
    N, rez = list(listele(mod)[parte]), primite(mod.ID)
    return N, [st[n][0] if n in st else "primite" for n in N], [st[n][1] if n in st else rez.get(n, n) for n in N]


def _luni_trimestru(tr):
    from .. import comun as C
    a = b = C.t_utc(tr + "-01")
    for _ in range(3):
        b = C.margini_luna(C.luna(b))[1]
    return a, min(b, C.T_HOTARARE)


def _randuri(s, simt):
    """Rândurile din anii de învățat și din zilele de alegere: X e citit prin mapare, deci o singură copie în memorie pentru toți lucrătorii."""
    import numpy as np
    d = f"{s['noapte']}/date/randuri/{simt}"
    q, o = citeste(f"{d}/fisa.json"), []
    for pre, n, cine in (("", "propriu", "piata"), ("f_", "factor", "clasa")):
        D = {k: np.load(f"{d}/{pre}{k}.npy") for k in ("t", cine, "ok") if os.path.exists(f"{d}/{pre}{k}.npy")}
        D["X"] = np.asarray(np.load(f"{d}/{pre}X.npy", mmap_mode="r"))
        o.append({**D, **q[n], "scara": np.array(q[n]["scara"], "f4")})
    return o


def _randuri_vii(s, simt, de_la=None, pana_la=None):
    from .. import comun as C
    de_la, pana_la = de_la or C.T_VIU, pana_la or int(time.time())
    return [C.citeste_randuri(f"{s['noapte']}/date/randuri_vii", simt, p, de_la, pana_la, viu=True) if pana_la > de_la else None for p in ("propriu", "factor")]


class Lipite:
    """Două tablouri [n, d] ca unul singur, fără să fie copiat cel mare: cât cere `invatare` de la X (felii, `take`)."""

    def __init__(self, a, b):
        self.a, self.b, self.n, self.shape, self.dtype = a, b, len(a), (len(a) + len(b), a.shape[1]), a.dtype

    def __len__(self):
        return self.shape[0]

    def __getitem__(self, r):
        import numpy as np
        if isinstance(r, slice):
            a, b, _ = r.indices(len(self))
            return np.concatenate([self.a[a:min(b, self.n)], self.b[max(a - self.n, 0):max(b - self.n, 0)]]) if b > self.n else self.a[a:b]
        return self.take(r, 0)

    def take(self, r, _axa=0):
        import numpy as np
        r = np.asarray(r)
        q = r < self.n
        if q.all():
            return self.a.take(r, 0)
        o = np.empty((len(r), self.shape[1]), self.dtype)
        o[q], o[~q] = self.a.take(r[q], 0), self.b.take(r[~q] - self.n, 0)
        return o


def _cu_zilele_vii(P, V, cine):
    """Rândurile vechi, urmate de cele vii, cu scara celor vechi."""
    import numpy as np
    if V is None or list(V["nume"]) != list(P["nume"]):
        return P
    x, g = V["X"].astype("f4") * (V["scara"] / P["scara"]), V["X"] == -32768
    X = np.where(g, -32768, np.clip(np.rint(x), -32767, 32767)).astype("i2")
    return {**P, "t": np.concatenate([P["t"], V["t"]]), cine: np.concatenate([P[cine], V[cine]]), "X": Lipite(P["X"], X), **({"ok": np.concatenate([P["ok"], V["ok"].astype(P["ok"].dtype)])} if "ok" in P else {})}


# ---------- datele ----------
def s_date(s):
    """Un trimestru: barele → țintele comune, rândurile simțurilor din bare și legăturile cu lumea (o dată pe zi). Numai ce lipsește: s["simturi"], s["tinte"]."""
    import numpy as np
    from .. import comun as C
    from ..simturi import bare as B, lume as W
    tr, D = s["trimestru"], f"{s['noapte']}/date"
    a, b = _luni_trimestru(tr)
    m, u, t0 = dosar_gol(f"{D}/magazie/{tr}"), dosar_gol(f"{D}/bucati/{tr}"), time.time()
    spune = lambda x: print(f"{tr}: {x} ({time.time() - t0:.0f} s)", flush=True)
    if s.get("piete"):                                       # numai la probe
        tot = B.piete()
        B.piete = lambda _q=[p if i in set(s["piete"]) else {**p, "binance": None} for i, p in enumerate(tot)]: _q
    B.Magazie.construieste(m, s["momente"], a - 31 * ZI, min(b + 3 * ZI, C.T_PROBA), spune=spune)
    I = B.Istoric(m)
    spune(f"{len(I.index)} piețe")
    if not len(I.index):
        raise RuntimeError("nicio piață în trimestrul acesta")
    assert b <= C.T_HOTARARE and I.m.t_b <= C.T_PROBA        # nicio bară din luna închisă, niciun rând din fereastra de examen
    zile, lume = list(B.zile(a, b)), "lume" in s["simturi"]
    if s["tinte"]:
        B.scrie_tintele(f"{D}/tinte", I, a, b)
        spune("țintele")
    if lume:
        st = _lumea(s)
        g, t_lume = W.lumea_pe_ore(st.X), st.t[0]
        grup, leg = np.array([0, 1, 2, 1])[C.clase([B.piete()[i] for i in I.index])], np.full((len(zile), len(B.piete()), len(W.LEG)), np.nan, "f4")
        for n, d0 in enumerate(zile):                        # ca `lume._legaturile_zilei` pe viu: la miezul nopții, din orele încheiate, numai piețele vii atunci
            j, k = int(np.searchsorted(I.ot, d0)), (d0 - int(t_lume)) // ORA
            if j >= W.ORE_LEG and j < len(I.ot) and I.ot[j] == d0 and k >= W.ORE_LEG:
                c = I.O["c"][j - W.ORE_LEG:j + 1]
                q = np.flatnonzero(B.vii(I.F, np.array([d0]))[0] & np.isfinite(c).any(0))
                if len(q):
                    leg[n, I.index[q]] = W.legaturi(c[:, q], grup[q], g[k - W.ORE_LEG + 1:k + 1])
        np.savez(u / "legaturi.npz", zi=np.array(zile, np.int64), leg=leg)
        spune("legăturile cu lumea")
    from .. import simturi
    S, tot = {x: _modul(x) for x in s["simturi"] if x in BARE_SIMT}, getattr(simturi, "tot", None) or (lambda mod, q: mod.din_cadru(q))      # `tot`: și intrările din rezervă
    cap, R = {"t": [], "piata": []}, {x: {"X": [], "ok": [], "tf": [], "cf": [], "Xf": []} for x in S}
    for d0 in zile if S else ():
        q, r, p, _ = B.randuri_zi(I, d0, a, b, C.PAS_S, False)
        if not len(r):
            continue
        rr = np.unique(r)
        k = ((q.tr[r] // C.PAS_S + I.index[p]) % 4 == 0) | (q.tr[r] >= C.T_ALEGERE)      # de învățat ajunge un rând pe oră și piață (pe sferturi diferite); de judecat, toate
        r, p = r[k], p[k]
        cap["t"].append(q.tr[r])
        cap["piata"].append(I.index[p].astype("i2"))
        for x, mod in S.items():
            X, Xf, ok = tot(mod, q)
            R[x]["X"].append(B.strange_x(X[r, p]))
            R[x]["ok"].append(ok[r, p].astype("u1"))
            i, c = np.nonzero(np.isfinite(Xf[rr]).any(-1))
            for n, v in (("tf", q.tr[rr][i]), ("cf", c.astype("i2")), ("Xf", B.strange_x(Xf[rr][i, c]))):
                R[x][n].append(v)
    if S:
        cap = {k: np.concatenate(v) for k, v in cap.items()}
        for x in S:
            np.savez(u / f"{x}.npz", **cap, **{k: np.concatenate(v) for k, v in R[x].items()})
            R[x] = None
        spune(f"{len(cap['t'])} rânduri")
    n = len(I.index)
    del I
    shutil.rmtree(m, ignore_errors=True)
    return {"trimestru": tr, "piete": n, "randuri": len(cap["t"])}


def _lumea(s):
    """Tabelul pe ore al LUMII (din arhivă; se termină la 22.11.2026)."""
    import numpy as np
    from ..simturi import lume as W
    with np.load(s["lume_tabel"], allow_pickle=False) as z:
        st, X = W.Stare(int(z["t"][-1]), len(z["t"])), z["X"]
        for j, n in enumerate(z["nume"]):
            if str(n) in W.S:
                st.X[:, W.S[str(n)]] = X[:, j]
        if not (st.t == z["t"]).all():
            raise ValueError("tabelul lumii are goluri")
    return st


def _scrie_randuri(d, P, F, amprenta):
    """Rândurile unui simț, gata de citit prin mapare de toți lucrătorii deodată. Fișa, la urmă: ea spune că sunt întregi și din ce cod."""
    import numpy as np
    d = dosar_gol(d)
    for pre, D in (("", P), ("f_", F)):
        for k in ("t", "piata", "clasa", "X", "ok"):
            if D.get(k) is not None:
                np.save(d / f"{pre}{k}.npy", D[k])
    scrie(d / "fisa.json", {"amprenta": amprenta, "randuri": len(P["t"]), **{n: {"nume": list(map(str, D["nume"])), "grup": list(map(str, D["grup"])), "om": list(map(str, D["om"])), "scara": np.asarray(D["scara"], float).tolist()} for n, D in (("propriu", P), ("factor", F))}})


def s_unire(s):
    """Trimestrele unui simț din bare, puse cap la cap."""
    import numpy as np
    from ..simturi import bare as B
    x, D = s["linie"], f"{s['noapte']}/date"
    m, Z = _modul(x), [np.load(f"{D}/bucati/{tr}/{x}.npz") for tr in s["trimestre"]]
    ia = lambda k: np.concatenate([z[k] for z in Z])
    L = lambda p: (lambda q: {"nume": q[0], "grup": q[1], "om": q[2], "scara": [float(B.SCARA_X)] * len(q[0])})(_lista(m, p))
    P, F = {"t": ia("t"), "piata": ia("piata"), "ok": ia("ok"), "X": ia("X"), **L("propriu")}, {"t": ia("tf"), "clasa": ia("cf"), "X": ia("Xf"), **L("factor")}
    if (np.diff(P["t"]) < 0).any() or (np.diff(F["t"]) < 0).any():
        raise RuntimeError("rândurile nu sunt în ordinea timpului")
    _scrie_randuri(f"{D}/randuri/{x}", P, F, amprenta_randurilor(x))
    return {"randuri": len(P["t"])}


def s_randuri_lume(s):
    """Simțul „Lumea”: numai orele fixe (acolo toate intrările din arhivă sunt proaspete, ca pe viu), pe rândurile țintelor."""
    import numpy as np
    from .. import comun as C
    from ..simturi import lume as W
    P, cl, _, _ = _unelte()
    D, st = f"{s['noapte']}/date", _lumea(s)
    K, Z = W.calculeaza(st.X), [np.load(f"{D}/bucati/{tr}/legaturi.npz") for tr in s["trimestre"]]
    zi, i = np.unique(np.concatenate([z["zi"] for z in Z]), return_index=True)
    leg, o, loc = np.concatenate([z["leg"] for z in Z])[i], [[], [], [], []], W.locuri([p["baza"] for p in P])
    for a, b in C.bucati_timp(C.T_INCEPUT, C.T_HOTARARE):
        T = C.citeste_tinte(f"{D}/tinte", a, b, ("beta",), [W.BETA_H])
        q = np.flatnonzero(T["t"] % ORA == 0)
        if not len(q):
            continue
        t, p = T["t"][q], T["piata"][q]
        d = (t - 1) // ZI * ZI
        j = np.minimum(np.searchsorted(zi, d), len(zi) - 1)
        x = W.propriu(K, st, t, cl[p], T["beta"][q, 0], loc[p], np.where((zi[j] == d)[:, None], leg[j, p], np.nan))
        for u, v in zip(o, (t, p, x, (K["ok"][st.rand(t)] & (t >= C.t_utc("2024-02-01"))).astype("u1"))):
            u.append(v)
    t, p, X, ok = (np.concatenate(v) for v in o)
    X, sc = C.ca_int16(X)
    tu = np.unique(t)
    Xf, scf = C.ca_int16(W.factor(K, st, tu).reshape(len(tu) * 4, -1))
    G = lambda k: dict(zip(("nume", "grup", "om"), _lista(W, k)))
    _scrie_randuri(f"{D}/randuri/lume", {"t": t, "piata": p, "X": X, "ok": ok, "scara": sc, **G("propriu")}, {"t": np.repeat(tu, 4), "clasa": np.tile(np.arange(4, dtype="i2"), len(tu)), "X": Xf, "scara": scf, **G("factor")}, amprenta_randurilor("lume"))
    return {"randuri": len(t)}


# ---------- zilele vii ----------
def _tinte_vii(s, zile_bare, iesiri, a, b, dosar):
    """Țintele rândurilor vii din [a, b): din barele păstrate și din abaterile pe care le-a socotit procesul viu în clipa aceea. Ce nu s-a încheiat încă e NaN și se pune în nopțile următoare."""
    import numpy as np
    from .. import comun as C
    from ..bare_vii import MORT
    from ..simturi import bare as B
    from . import arhiva
    P = _unelte()[0]
    ix, F = {p["simbol"]: i for i, p in enumerate(P)}, B.fisa(P)
    z0, n = a // ZI - 1, (b - a) // ZI + 3                   # și ziua dinainte (prețul de la miezul nopții), și cele două de după (orizontul de o zi)
    c, m1 = np.full((n * 288, len(P)), np.nan), np.full((n * 288, len(P)), np.nan)
    for zi, f in zile_bare:
        k = C.t_utc(zi) // ZI - z0
        x = arhiva.citeste(f) if 0 <= k < n else None
        if x is not None:
            j = [(u, ix[str(p)]) for u, p in enumerate(x["piete"]) if str(p) in ix]
            u, v = [q[0] for q in j], [q[1] for q in j]
            r = slice(k * 288, (k + 1) * 288)
            bun = x["c"][:, u] != MORT
            c[r, v] = np.where(bun, x["c"][:, u] / 1e6, np.nan)
            m1[r, v] = np.where(bun, (x["o"][:, u].astype("f8") + x["m1"][:, u]) / 1e5, np.nan)
    o = {k: [] for k in ("t", "piata", *C.TINTE, "e1", "fe1")}
    factor = lambda r, *a: np.where(np.isfinite(r).any(-1)[:, None], B.factor(r, *a), np.nan)      # un orizont neîncheiat: „nu știu”, nu „nu s-a mișcat”
    for x in iesiri:
        q = (x["t"] % C.PAS_S == 0) & (x["t"] >= a) & (x["t"] < b)
        j = [(u, ix[str(p)]) for u, p in enumerate(x["piete"]) if str(p) in ix]
        if not q.any() or not j:
            continue
        u, v = np.array([y[0] for y in j]), np.array([y[1] for y in j])
        t, S = x["t"][q], {k: x[k][q][:, u].astype("f8") for k in ("s", "beta", "sf")}
        i = t // 300 - z0 * 288                              # bara care începe la t; prețul de la t e sfârșitul celei dinainte
        pret = lambda w: np.where(((w >= 1) & (w <= len(c)))[:, None], c[np.clip(w - 1, 0, len(c) - 1)][:, v], np.nan)
        g, membru = F["grup"][v], ~F["invers"][v] & ~F["dublura"][v]
        R = {k: np.full((len(t), len(v), C.H), np.nan) for k in ("r0", "r1", "f")}
        for h, w in enumerate(C.ORIZONTURI):
            R["r0"][..., h], R["r1"][..., h] = pret(i + w // 5) - pret(i), pret(i + 1 + w // 5) - pret(i + 1)
            R["f"][..., h] = factor(R["r0"][..., h], S["s"][..., h], g, membru)
        e1 = m1[np.clip(i, 0, len(m1) - 1)][:, v]
        fe1 = factor(e1, S["s"][..., 0], g, membru)
        y, w = np.nonzero(np.isfinite(S["s"]).any(-1) & np.isfinite(pret(i)))
        for k, val in {"t": t[y], "piata": v[w].astype("i2"), **{k: R[k][y, w] for k in R}, **{k: S[k][y, w] for k in S}, "e1": e1[y, w], "fe1": fe1[y, w]}.items():
            o[k].append(val)
    if not o["t"]:
        return 0
    o = {k: np.concatenate(v) for k, v in o.items()}
    _, i = np.unique(C.cheie(o["t"], o["piata"]), return_index=True)
    o = {k: v[i] for k, v in o.items()}
    C.scrie_tinte(dosar, o["t"], o["piata"], *(o[k] for k in C.TINTE), e1=o["e1"], fe1=o["fe1"], pret="ultima tranzactie Binance", de_unde="zilele vii")
    return len(i)


def s_zile(s):
    """Zilele strânse de procesul viu → rândurile fiecărui simț și țintele lor, pe luni. Se refac lunile atinse de zilele noi și de ultimele două făcute (orizontul de o zi se încheie mai târziu)."""
    import numpy as np
    from .. import comun as C, scor
    from . import arhiva
    from .familia import SIMTURI
    N, D, S = Path(s["noapte"]), Path(s["noapte"]) / "date", Path(s["noapte"]).parent
    I, Br = arhiva.zilele(N, "intrari"), arhiva.zilele(N, "bare")
    M = {x: _modul(x) for x in SIMTURI}
    amp, vechi = {x: arhiva.amprenta(m) for x, m in M.items()} | {"baza": amprenta_randurilor()}, citeste(D / "zile.json") or {}
    if vechi.get("amprente") != amp:
        vechi = {}
        shutil.rmtree(D / "randuri_vii", ignore_errors=True)
    if not I:
        return {"zile": 0, "pana_la": None}
    ix, de_la = {p["simbol"]: i for i, p in enumerate(_unelte()[0])}, C.t_utc(vechi["pana_la"]) - 2 * ZI if vechi.get("pana_la") else 0
    luni_, nr = sorted({zi[:7] for zi, _ in I if C.t_utc(zi) >= de_la}), {}
    for l in luni_:
        a, b = C.margini_luna(l)
        a = max(a, C.T_VIU)
        R = {x: {"propriu": [], "factor": []} for x in M}
        for zi, f in I:
            z = arhiva.citeste(f) if zi[:7] == l else None
            if z is None:
                continue
            loc = np.array([ix.get(str(p), -1) for p in z["piete"]])
            for x, am in zip(map(str, z["simturi"]), map(str, z["amprente"])):
                if x not in M or am != amp[x]:               # alte intrări decât cele de acum: rândurile acelea nu mai sunt ale lui
                    continue
                i, j = np.nonzero((z[f"ok_{x}"] != 0) & (loc >= 0))
                R[x]["propriu"].append((z["t"][i], loc[j].astype("i2"), z[f"X_{x}"][i, j].astype("f4")))
                if f"Xf_{x}" in z:
                    i, j = np.nonzero(np.isfinite(z[f"Xf_{x}"]).any(-1))
                    R[x]["factor"].append((z["t"][i], j.astype("i2"), z[f"Xf_{x}"][i, j].astype("f4")))
        for x, m in M.items():
            for parte in ("factor", "propriu"):
                L = R[x][parte]
                if L and sum(len(q[0]) for q in L):
                    t, cine, X = (np.concatenate([q[k] for q in L]) for k in range(3))
                    _, i = np.unique(C.cheie(t, cine), return_index=True)
                    C.scrie_randuri(D / "randuri_vii", x, parte, t[i], cine[i], X[i], *_lista(m, parte), ok=np.ones(len(i), "u1"))
                    nr[x] = nr.get(x, 0) + (len(i) if parte == "propriu" else 0)
        nr["tinte"] = nr.get("tinte", 0) + _tinte_vii(s, Br, scor.Iesiri(S / "iesiri", []).citeste(a, b), a, b, D / "tinte")
    pana = max(zi for zi, _ in I)
    scrie(D / "zile.json", {"pana_la": pana, "amprente": amp})
    return {"zile": len({zi for zi, _ in I}), "pana_la": pana, "randuri": nr}


# ---------- un creier de simț ----------
def _gene(x, g) -> tuple:
    """(genele părții proprii, ale clasei): cât dintr-un rând e dovadă nouă depinde de cât de des sunt rândurile fiecăreia."""
    from ..noapte import gene_pline
    g = gene_pline(g)
    return {**g, "pas_s": 3600}, {**g, "pas_s": 3600 if x == "lume" else 900}


def s_simt(s):
    """Un creier de simț: învață mers înainte (din trei în trei luni, de la 1.01.2025), apoi un singur model, înghețat, din tot ce e voie, vorbește pe zilele ascunse."""
    from .. import comun as C, invatare as L, retea as R
    x, (_, cl, _, cost), (P, F), kw = s["linie"], _unelte(), _randuri(s, s["linie"]), {}
    if s.get("vii_pana"):                                    # zilele vii mai vechi de ZILE_ASCUNSE: și din ele învață modelul care rămâne
        V = _randuri_vii(s, x, pana_la=s["vii_pana"])
        P, F, kw = _cu_zilele_vii(P, V[0], "piata"), _cu_zilele_vii(F, V[1], "clasa"), {"si_din": (C.T_VIU, int(s["vii_pana"])), "viu": True}
    g, gf = _gene(x, s["gene"])
    if not set(P["grup"]) - {"primite"} - set(g.get("fara") or []) and not g.get("cu"):
        raise ValueError("copilul nu mai vede nimic")
    if g.get("clasa") is False or not set(F["grup"]) - set(gf.get("fara") or []):      # numai diferențele dintre piețe, nicio părere despre clasa întreagă
        F = None
    d = dosar_gol(s["unde"])
    r = L.simt(x, P, _tinte(s), cl, F, d / "iesiri", None, g, gf, prima=C.t_utc(PRIMA), refa=REFA, zar=int(s["zar"]), cost_pb=cost, incercari=int(s["incercari"]), spune=lambda m: print(m, flush=True), pana_la=C.T_HOTARARE,
               noaptea=s["noaptea"], nr=s["nr"], parinte=s.get("parinte_nr"), schimbat=s.get("om", ""), **kw)
    r["creier"]["meta"]["nascut_la"] = int(time.time())
    R.salveaza(d / "model.npz", r["creier"])
    return {"sha": sha(d / "model.npz"), "examen": {p: _scurt(e) for p, e in r["examen"].items()}}


def _scurt(e):
    """Din examen, cifrele care se spun."""
    f = lambda x: round(float(x), 5)
    o = {"zile": e["zile"], "trece": bool(e["trece"]), "suspect": e["suspect"], "orizonturi": {}}
    for h, x in e["orizonturi"].items():
        o["orizonturi"][str(h)] = {**{k: f(x[k]) for k in ("cor", "t_cor", "panta", "scor", "t_scor", "brut", "t_brut", "net", "t_net") if k in x}, "randuri": x["randuri"], "zile": x["zile"], "luni_plus": x["luni_plus"]}
    return o


def _spune(s, x, K, de_la, pana_la, viu=False):
    """Ce spune creierul K pe rândurile simțului x din [de_la, pana_la): aceeași socoteală ca pe viu (`retea.calculeaza`), cu clasa potrivită la fiecare clipă. None dacă nu e niciun rând."""
    import numpy as np
    from .. import comun as C, retea as R
    cl = _unelte()[1]
    P, F = _randuri_vii(s, x, de_la, pana_la) if viu else _randuri(s, x)
    if P is None:
        return None
    a, b = np.searchsorted(P["t"], (de_la, pana_la))
    t, p, ok, mf = P["t"][a:b], P["piata"][a:b], np.asarray(P["ok"][a:b]) != 0, None
    if "factor" in K["parti"] and F is not None:
        fa, fb = np.searchsorted(F["t"], (de_la, pana_la))
        mf, lf = R.spune(K["parti"]["factor"], F["X"][fa:fb], F["scara"])
        tf, cf = F["t"][fa:fb], F["clasa"][fa:fb]
    m, ls, bun = np.zeros((b - a, C.H), "f4"), np.zeros((b - a, C.H), "f4"), np.zeros((b - a, C.H), bool)
    for u, v in C.bucati_timp(de_la, pana_la):
        i = np.arange(*np.searchsorted(t, (u, v)))
        if not len(i):
            continue
        T = C.citeste_tinte(_tinte(s), u, v, ("s", "beta", "sf"), viu=viu)
        j = C.aliniaza(t[i], p[i], T["t"], T["piata"])
        i, j = i[j >= 0], j[j >= 0]
        for q in range(0, len(i), 200_000):
            respira()
            ii, jj, g, h = i[q:q + 200_000], j[q:q + 200_000], None, None
            y, z = R.spune(K["parti"]["propriu"], P["X"][a + ii], P["scara"])
            if mf is not None:
                k = C.aliniaza(t[ii], cl[p[ii]], tf, cf)
                g, h = (np.where(k[:, None] >= 0, w[np.maximum(k, 0)], np.nan) for w in (mf, lf))
            y, z = R.aduna(y, z, g, h, T["beta"][jj], T["s"][jj], T["sf"][jj])
            z = R.indreapta(K, z)
            e = np.isfinite(y) & np.isfinite(z) & ok[ii][:, None]
            m[ii], ls[ii], bun[ii] = np.where(e, y, 0), np.where(e, z, 0), e
    return {"t": t, "piata": p, "m": m, "ls": ls, "ok": bun}


def _incarca(x, cale):
    from .. import retea as R
    from .arhiva import listele
    return R.incarca(cale, listele(_modul(x)))


def s_spune(s):
    """Campionul (venit cu codul, întors de pază…) nu are scris ce a spus pe zilele de alegere: se socotește acum, din modelul lui."""
    from .. import comun as C
    x, d = s["linie"], f"{s['noapte']}/iesiri"
    O = _spune(s, x, _incarca(x, s["model"]), C.T_ALEGERE, C.T_HOTARARE)
    shutil.rmtree(f"{d}/{x}", ignore_errors=True)
    C.scrie_iesiri(d, x, O["t"], O["piata"], O["m"], O["ls"], O["ok"], O["t"], de_unde="modelul de pe viu")
    scrie(f"{d}/{x}.json", {"sha": sha(s["model"])})
    return {"randuri": len(O["t"])}


def _pereche(T, A, B, cost, h) -> dict:
    """A față de B, pe aceleași zile: duelul mașinii de noapte și diferența de corelație, pe orizonturi."""
    from .. import examen as E, noapte as N
    d, c = N.duel(T, A, B, h), E.compara(T, A, B, cost[T["piata"]], h)
    return {"media": [round(x, 4) for x in d["media"]], "tot": [round(x, 4) for x in d["tot"]], "cor": [round(x, 6) for x in d["cor"]], "abatere": [round(x, 4) for x in d["abatere"]], "zile": d["zile"],
            "orizonturi": {str(k): {a: [round(float(u), 5) for u in b] for a, b in v.items()} for k, v in c.items()}}


def _vii(s, x, A, B, de_la) -> dict | None:
    """Duelul pe zilele vii de la `de_la` încoace, pe care nu le-a văzut niciunul: A, B = modelele încărcate. None dacă nu sunt destule zile."""
    from .. import comun as C, noapte as N
    acum = int(time.time())
    if (acum - de_la) // ZI < ZILE_VII:
        return None
    T = C.citeste_tinte(_tinte(s), de_la, acum, ("r0", "s"), viu=True)
    O = [_spune(s, x, K, de_la, acum, viu=True) for K in (A, B)]
    if not len(T["t"]) or any(o is None for o in O):
        return None
    d = N.duel(T, *O, list(C.ORIZONTURI_SIMT.get(x, range(C.H))))
    return {k: [round(v, 5) for v in d[k]] if k != "zile" else d[k] for k in ("media", "tot", "cor", "abatere", "zile")} if d["zile"] >= ZILE_VII else None


_t = lambda v: f"{v:+.1f}".replace(".", ",").replace("-", "−")


def _de_ce(d, v, prag, bun) -> str:
    masuri = f"direcția {_t(d['media'][1])}, corelația {_t(d['cor'][1])}, cu totul {_t(d['tot'][1])}"
    return (f"și-a întrecut părintele: {masuri}; trebuia {_t(prag)} la una din ele" if bun else f"nu l-a întrecut limpede: {masuri}; trebuia {_t(prag)}" if v is None or v["tot"][0] >= 0 else
            f"mai slab decât părintele pe {v['zile']} zile vii: {_t(v['tot'][1])}")


def s_judeca(s):
    """Copiii unui simț, fiecare în pereche cu campionul, pe zilele de alegere; apoi, când sunt destule, pe zilele vii: acolo copilul nu are voie să fie mai slab."""
    from .. import comun as C, examen as E, noapte as N
    x, (_, cl, _, cost), h = s["linie"], _unelte(), list(C.ORIZONTURI_SIMT.get(s["linie"], range(C.H)))
    T, prag, o, trec = C.citeste_tinte(_tinte(s), C.T_ALEGERE, C.T_HOTARARE, ("r0", "r1", "s")), N.prag_t(s["incercari"]), {}, {}
    ia = lambda d: E.potriveste(T, C.citeste_iesiri(d, x, C.T_ALEGERE, C.T_HOTARARE))
    A, K = ia(s["campion"]["iesiri"]), None
    for c in s["copii"]:
        d, v = _pereche(T, ia(f"{c['unde']}/iesiri"), A, cost, h), None
        bun = N.castiga(d, s["incercari"])
        if bun:
            K = K or _incarca(x, s["campion"]["model"])
            v = _vii(s, x, _incarca(x, f"{c['unde']}/model.npz"), K, max(C.T_VIU, int(s.get("ascunse_de_la") or 0)))
            bun = v is None or v["tot"][0] >= 0
        o[str(c["nr"])] = {"duel": d, "vii": v, "prag": round(prag, 2), "castiga": bool(bun), "motiv": _de_ce(d, v, prag, bun)}
        if bun:
            trec[c["nr"]] = max(d["media"][1], d["tot"][1], d["cor"][1])
        print(x, c["nr"], o[str(c["nr"])]["motiv"], flush=True)
    return {"copii": o, "ales": max(trec, key=trec.get) if trec else None}


# ---------- stratul 2 ----------
def s_asculta(s):
    """Ce aud legăturile: ce au spus pe zilele de alegere simțurile care vor fi ascultate pe viu după noaptea asta. → dacă s-a schimbat ceva față de ce au auzit legăturile de azi."""
    from .. import comun as C
    from .familia import SIMTURI
    d = Path(s["noapte"]) / "strat2"
    vechi, nou = citeste(d / "asculta.json"), {x: q["sha"] for x, q in s["cine"].items()}
    if vechi != nou:
        dosar_gol(d / "iesiri")
        for x, q in s["cine"].items():
            shutil.copytree(f"{q['iesiri']}/{x}", d / "iesiri" / x, ignore=lambda _d, F: [f for f in F if "_" in f or not C.luna(C.T_ALEGERE - 46 * ZI) <= f[:7] <= C.luna(C.T_HOTARARE)])
        scrie(d / "asculta.json", nou)
    return {"schimbat": vechi != nou, "asculta": nou, "tac": [x for x in SIMTURI if x not in nou]}


def s_legatura(s):
    from .. import comun as C, legatura as G, retea as R
    from ..noapte import gene_pline
    leg, (_, cl, sp, cost), d = s["linie"], _unelte(), dosar_gol(s["unde"])
    D = G.pregateste(leg, _tinte(s), f"{s['noapte']}/strat2/iesiri", cl, pana_la=C.T_HOTARARE, spread=sp)
    r = G.legatura(leg, _tinte(s), f"{s['noapte']}/strat2/iesiri", cl, gene_pline(s["gene"]), spread=sp, cost_pb=cost, zar=int(s["zar"]), incercari=int(s["incercari"]), date=D, dosar_scris=d / "iesiri", spune=lambda m: print(m, flush=True),
                   noaptea=s["noaptea"], nr=s["nr"], parinte=s.get("parinte_nr"), schimbat=s.get("om", ""), asculta=citeste(Path(s["noapte"]) / "strat2" / "asculta.json"))
    r["creier"]["meta"]["nascut_la"] = int(time.time())
    R.salveaza(d / "model.npz", r["creier"])
    ex = r["examen"].get("alegere") or {}
    return {"sha": sha(d / "model.npz"), "examen": {"alegere": _scurt(ex["ea"])} if ex else {}}


def _adunare(T, S, O, cine, h, felii):
    """Simpla adunare a simțurilor `cine`: aceeași abatere ca legătura; tăria, un singur număr pe orizont, din celelalte felii de timp, ca la legătură."""
    import numpy as np
    from .. import comun as C, invatare as L, legatura as G
    i, t = [C.SIMTURI.index(x) for x in cine], T["t"]
    ok = (S["ok"][i] != 0).any(0) & (O["ok"] != 0)
    suma = np.where(S["ok"][i] != 0, S["m"][i], 0).sum(0)
    B, y = {"t": t, "piata": T["piata"], "m": np.zeros_like(suma), "ls": O["ls"], "ok": ok}, np.clip(T["r0"] / np.where(T["s"] > 0, T["s"], np.nan), -12, 12)
    for a, b in felii:
        q, rest = (t >= a) & (t < b), G._departe(t, a, b, h)
        for j in h:
            x = np.flatnonzero(rest & ok[:, j] & np.isfinite(y[:, j]))
            if len(x) > 1000:
                u = L._fara_trecut(suma[x, j:j + 1], t[x])[:, 0]
                k, _ = L._strange(u, y[x, j].astype(float), np.exp(-2 * O["ls"][x, j].astype(float)), np.unique(t[x] // C.ZI, return_inverse=True)[1])
                B["m"][q, j] = k * suma[q, j]
    return B


def s_judeca_legatura(s):
    """Copiii unei legături (sau ai îndoielii) față de cea de azi, pe feliile nevăzute; apoi, la legături, întrebarea: cea aleasă bate simpla adunare a simțurilor?"""
    from .. import comun as C, examen as E, legatura as G, noapte as N
    leg, (_, cl, sp, cost), h = s["linie"], _unelte(), list(C.LEGATURI.get(s["linie"], range(C.H)))
    ia = lambda T, d: E.potriveste(T, C.citeste_iesiri(d, f"{leg}_x", C.T_ALEGERE, C.T_HOTARARE))
    T, prag, o, trec = C.citeste_tinte(_tinte(s), C.T_ALEGERE, C.T_HOTARARE, ("r0", "r1", "s")), N.prag_t(s["incercari"]), {}, {}
    A = ia(T, s["campion"]["iesiri"])
    for c in s["copii"]:
        d = _pereche(T, ia(T, f"{c['unde']}/iesiri"), A, cost, h)
        bun = N.castiga(d, s["incercari"])
        o[str(c["nr"])] = {"duel": d, "vii": None, "prag": round(prag, 2), "castiga": bool(bun), "motiv": _de_ce(d, None, prag, bun)}
        if bun:
            trec[c["nr"]] = max(d["media"][1], d["tot"][1], d["cor"][1])
        print(leg, c["nr"], o[str(c["nr"])]["motiv"], flush=True)
    ales = max(trec, key=trec.get) if trec else None
    del T, A
    if leg not in C.LEGATURI or (ales is None and s.get("bate") is not None):      # părintea e cea de aseară: se știe deja dacă bate adunarea
        return {"copii": o, "ales": ales, "bate_adunarea": s.get("bate")}
    unde = next((f"{c['unde']}/iesiri" for c in s["copii"] if c["nr"] == ales), s["campion"]["iesiri"])
    D = G.pregateste(leg, _tinte(s), f"{s['noapte']}/strat2/iesiri", cl, pana_la=C.T_HOTARARE, spread=sp)
    T, S = D["T"], D["S"]
    del D
    O, F, sume = ia(T, unde), G.felii(T["t"], int(G.GENE["felii"])), {}
    au = [x for i, x in enumerate(C.SIMTURI) if S["ok"][i][:, h].any()]
    J = G.desface_parerile(S, T["t"], cl[T["piata"]])
    for n, S_ in (("adunarea simplă", S), ("adunarea simplă a ce alege fiecare între piețe", {k: v[:len(C.SIMTURI)] for k, v in J.items()})):
        B = _adunare(T, S_, O, au, h, F)
        sume[n] = _pereche(T, O, B, cost, h)
        print(leg, "față de", n, "corelația", sume[n]["cor"], flush=True)
        del B
    return {"copii": o, "ales": ales, "sume": sume, "bate_adunarea": all(d["cor"][0] > 0 for d in sume.values()), "asculta": au}


def _iesiri_leg(s) -> str:
    """Un dosar cu ce au spus simțurile ascultate și legăturile de azi: de aici învață îndoiala."""
    d = dosar_gol(f"{s['unde']}/intrari")
    for a in [f for f in Path(f"{s['noapte']}/strat2/iesiri").iterdir()] + [Path(q) / n for l, q in s["legaturi"].items() for n in (l, f"{l}_x") if (Path(q) / n).is_dir()]:
        shutil.copytree(a, d / a.name)
    return str(d)


def s_indoiala(s):
    from .. import comun as C, indoiala as I, retea as R
    from ..noapte import gene_pline
    _, cl, sp, cost = _unelte()
    d = dosar_gol(s["unde"])
    r = I.indoiala(_tinte(s), _iesiri_leg(s), cl, gene_pline(s["gene"]), spread=sp, cost_pb=cost, dosar_scris=d / "iesiri", zar=int(s["zar"]), incercari=int(s["incercari"]), pana_la=C.T_HOTARARE, spune=lambda m: print(m, flush=True), noaptea=s["noaptea"], nr=s["nr"], parinte=s.get("parinte_nr"),
                   schimbat=s.get("om", ""), asculta=s.get("asculta"))
    r["creier"]["meta"]["nascut_la"] = int(time.time())
    R.salveaza(d / "model.npz", r["creier"])
    shutil.rmtree(d / "intrari", ignore_errors=True)
    ex = r["examen"].get("alegere") or {}
    w = (ex.get("fata_de") or {}).get("legătura singură") or {}
    return {"sha": sha(d / "model.npz"), "examen": {"alegere": _scurt(ex["ea"])} if ex else {}, "ajuta": bool(any(x["scor"][1] >= 2 for x in w.values()) and not any(x["cor"][1] < -1 for x in w.values()))}


# ---------- veghea și punerea pe viu ----------
def s_veghe(s):
    """După șapte zile vii: modelul pus e clar mai prost decât părintele lui, pe aceleași zile?"""
    import numpy as np
    o = {}
    for x, p in s["pusi"].items():
        try:
            d = _vii(s, x, _incarca(x, p["model"]), _incarca(x, p["parinte"]), int(np.ceil(p["la"] / ZI)) * ZI)
        except Exception as e:  # noqa: BLE001 — un părinte care nu se mai poate încărca nu poate nici să se întoarcă
            print(x, f"{type(e).__name__}: {e}", flush=True)
            continue
        if d:
            rau = d["cor"][1] <= VEGHE_T or d["tot"][1] <= VEGHE_T
            o[x] = {"duel": d, "intoarce": bool(rau), "motiv": f"pe {d['zile']} zile vii e clar mai slab decât părintele: corelația {_t(d['cor'][1])}, cu totul {_t(d['tot'][1])}" if rau else ""}
            print(x, o[x], flush=True)
    return o


def s_punere(s):
    """Ultima verificare înainte de viu: fișierul se încarcă cu codul de acum, reface ce a spus copilul judecat, iar părerile lui nu sunt nici constante, nici de alt ordin de mărime decât ale celui de azi."""
    import numpy as np
    from .. import comun as C, examen as E, retea as R
    o = {}
    for x, q in s["modele"].items():
        try:
            simt = x in BARE_SIMT or x == "lume"
            K = _incarca(x, q["model"]) if simt else R.incarca(q["model"])
            Y = next(O for u, v in reversed(C.bucati_timp(C.T_ALEGERE, C.T_HOTARARE)) for O in [C.citeste_iesiri(q["iesiri"], x if simt else f"{x}_x", u, v)] if len(O["t"]))      # ultima lună în care a vorbit
            b = int(Y["t"][-1]) + 1
            a = max(b - 10 * ZI, int(Y["t"][0]))
            Y = {k: v[np.searchsorted(Y["t"], a):] for k, v in Y.items() if k != "orizonturi"}
            h = list(C.ORIZONTURI_SIMT.get(x, range(C.H)) if simt else C.LEGATURI.get(x, range(C.H)))
            if simt:
                X = _spune(s, x, K, a, b)
                Z = E.potriveste(X, Y)
                g = X["ok"] & (Z["ok"] != 0)
                dif = max(float(np.abs(X[c] - Z[c])[g].max(initial=0)) for c in ("m", "ls"))
                if g.sum() < 1000 or dif > 0.02 or (X["ok"] != (Z["ok"] != 0)).any():
                    raise ValueError(f"fișierul nu reface ce a spus copilul judecat (diferență {dif:.3f}, {int(g.sum())} cifre)")
            m = [Y["m"][:, j][Y["ok"][:, j] != 0].astype("f8") if (Y["ok"][:, j] != 0).any() else np.zeros(1) for j in range(C.H)]
            rms, imp = [float(np.sqrt((v ** 2).mean())) for v in m], [float(v.std()) for v in m]
            if max(imp[j] for j in h) < 1e-5:
                raise ValueError("spune același lucru la toate piețele")
            if q.get("vechi"):
                V = C.citeste_iesiri(q["vechi"], x if simt else f"{x}_x", a, b)
                w = [float(np.sqrt((V["m"][:, j][V["ok"][:, j] != 0].astype("f8") ** 2).mean())) if (V["ok"][:, j] != 0).any() else 0.0 for j in range(C.H)]
                r = max(rms[j] / max(w[j], 1e-3) for j in h)
                if r > 10:
                    raise ValueError(f"păreri de {r:.0f} ori mai mari decât ale celui de pe viu")
            o[x] = {"bun": True, "sha": sha(q["model"]), "rms": [round(v, 6) for v in rms]}
        except Exception as e:  # noqa: BLE001 — unul care nu trece nu îi oprește pe ceilalți
            traceback.print_exc()
            o[x] = {"bun": False, "motiv": f"oprit la verificare: {type(e).__name__}: {str(e)[:200]}"}
    print(json.dumps(o, ensure_ascii=False), flush=True)
    return o


SARCINI = {"date": s_date, "unire": s_unire, "randuri_lume": s_randuri_lume, "zile": s_zile, "simt": s_simt, "spune": s_spune, "judeca": s_judeca, "asculta": s_asculta, "legatura": s_legatura, "judeca_legatura": s_judeca_legatura,
           "indoiala": s_indoiala, "veghe": s_veghe, "punere": s_punere}
