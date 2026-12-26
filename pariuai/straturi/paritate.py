"""Paritatea: ce a gândit stația într-un minut, față de același minut refăcut cu codul din care învață creierele.

    python -m pariuai.straturi.paritate --dosar date/straturi [--t1 <folderul momente>] [--iesire x.json]
    python paritate.py --cod <folderul aplicației> --dosar date/straturi …      (când aplicația instalată încă nu îl are)

1. Fotografia: la primul minut multiplu de 5, intrările și părerile scrise pentru ecran, toate din aceeași clipă, și barele strânse de proces (`bare/`). Numai citește; procesul viu nu află de el.
2. Barele adevărate: T1 de pe disc; de unde se termină el, zilele întregi din arhiva publică Binance; ziua de azi (și cea de ieri, cât nu e publicată), din răspunsurile ei publice (lumânări la un minut,
   spot, primă, poziții, decontări). Cu cititorii și cu ritmul umplerii: vreo zece minute. Fără T1, barele mai vechi de două zile rămân ale procesului și nu se verifică.
3. Codul de învățare (`Magazie` → `Istoric` → `Cadru` → `din_cadru`) trece o dată peste barele adevărate și o dată peste ale procesului. Așa se vede de unde vine o diferență: „date” = procesul are alte bare;
   „cod” = din aceleași bare procesul a scos altă intrare (o oră veche, o bară venită după minut, o decontare neaflată la vreme).
Scrie un singur fișier mic: numărători, nume de piețe, diferențe în abateri sau în unitățile barelor. Niciun preț."""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib
import json
import os
import queue
import shutil
import sys
import tempfile
import threading
import time
from pathlib import Path

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")
if not __package__ and "--cod" in sys.argv:
    sys.path.insert(0, sys.argv[sys.argv.index("--cod") + 1])

import numpy as np  # noqa: E402

from pariuai.oracol.net import Net  # noqa: E402
from pariuai.oracol.unelte import fereastra_pv  # noqa: E402
from pariuai.straturi import bare_vii as V, comun as C, ecran, lumanari as Lu, retea as Re  # noqa: E402
from pariuai.straturi import simturi as S_  # noqa: E402
from pariuai.straturi.simturi import bare as B  # noqa: E402

VERSIUNE = 1
SIMTURI = ("burse", "multime")
LA_FEL = 0.02                                                # din abaterea intrării
ZILE = 31                                                    # cât trecut se reface
FARA_T1 = 576                                                # barele verificate când nu avem T1
CAMPURI = {**V.TIPURI, "_ga_ok": ("u1", 0)}
DECONTARI = ("fin_", "plata")                                # intrările care depind de decontări: pe acelea procesul nu le ține pe disc
# o aplicație instalată înainte de 26.12 nu are funcțiile acestea
uneste = getattr(V, "decontari", None) or (lambda a, b: b if len(b) >= len(a) else a)
toate, tot = getattr(S_, "toate", None) or (lambda m: m.INTRARI), getattr(S_, "tot", None) or (lambda m, q: m.din_cadru(q))
_modul = lambda s: importlib.import_module(f"pariuai.straturi.simturi.{s}")


# ---------- fotografia ----------
def _json(f):
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def desfa(q) -> np.ndarray:
    """Matricea scrisă de `ecran.intregi`: întregul × scara coloanei; −32768 = lipsă."""
    a = np.frombuffer(base64.b64decode(q["b64"]), "<i2").reshape(q["forma"])
    return np.where(a == -32768, np.nan, a * np.array(q["scara"], "f8"))


def fotografie(d, simturi=SIMTURI, rabdare=420.0) -> dict:
    """{"t", "intrari": {simțul: fișierul lui}, "minut", "stare"}, toate din același minut, multiplu de 5. Un simț care nu gândește lipsește."""
    d, pana = Path(d), time.monotonic() + rabdare
    while True:
        m = _json(d / "minut.json")
        I = {s: q for s in simturi if (q := _json(d / "intrari" / f"{s}.json"))}
        if m and I and m["t"] % V.BARA == 0 and all(q["t"] == m["t"] for q in I.values()):
            return {"t": int(m["t"]), "intrari": I, "minut": m, "stare": _json(d / "stare.json") or {}}
        if time.monotonic() > pana:
            raise SystemExit(f"în {rabdare:.0f} s nu am găsit un minut multiplu de 5 scris întreg în {d}: minut.json la {m and m['t']}, intrările la { {s: q['t'] for s, q in I.items()} }")
        time.sleep(1)


def barele_procesului(d, t, de_la) -> tuple:
    """(simbolurile, {câmp: [bare, M]}, primul pas pe care îl ține) pentru pașii [de_la, t / 300), din fișierele mapate ale procesului, numai citite."""
    d = Path(d) / "bare"
    q = json.loads((d / "fisa.json").read_text(encoding="utf-8"))
    M, R, i = len(q["simboluri"]), V.N5 + 2 + V.REZERVA5, np.arange(de_la, t // V.BARA) - q["cinci"][0]
    k, o = (i >= 0) & (i < R), {}
    for x, (tip, gol) in CAMPURI.items():
        f = d / f"cinci_{x}.bin"
        o[x] = np.full((len(i), M), gol, tip)
        if f.is_file():
            o[x][k] = np.memmap(f, tip, "r", shape=(R, M))[i[k]]
    return q["simboluri"], o, max(q["cinci"][0], de_la)


# ---------- barele adevărate ----------
def _umple_rare(A, a):
    """Ultima poziție și ultimul raport știute, duse înainte peste rândurile de la `a` încolo, ca în T1."""
    for x, gol, sosit in (("oi", V.MORT, "oi_ok"), ("ga", V.FARA, "_ga_ok")):
        u = float(A[x][a - 1]) if a else gol
        v = V.umple(np.where(A[sosit][a:] > 0, A[x][a:].astype("f8"), np.nan)[:, None], np.array([np.nan if u == gol else u]))[:, 0]
        A[x][a:] = np.nan_to_num(v, nan=gol).astype(A[x].dtype)


def _din_arhiva(u, ia, j, A, de_la, a, capat):
    """Zilele UTC întregi de la pasul `a` încolo, din arhiva zilnică, până la prima nepublicată. → pasul de la care mai lipsește."""
    while (a // 288 + 1) * 288 <= capat:
        c = A["c"][a - de_la - 1] if a > de_la else V.MORT
        inchidere, r = float(np.exp(c / 1e6)) if c > V.MORT and a % 288 == 0 else None, []

        def o_zi(j, zi):
            r.append(u._zi_din_arhiva(j, zi, inchidere))
        for _f, _j, pasi, d in ia(o_zi, j, a // 288):
            k = (pasi >= a) & (pasi < capat)
            for x, v in d.items():
                A[x][pasi[k] - de_la] = v[k]
        if not r or r[-1] is None:
            break
        a = (a // 288 + 1) * 288
    return a


def _din_raspunsuri(u, ia, j, p, A, de_la, a, capat):
    """Pașii [a, capat) ai unei piețe, din răspunsurile publice. Se cere cu o bară mai devreme: prima mișcare se socotește de la închiderea ei."""
    m0, n = a * 5 - 5, (capat - a) * 5 + 5

    def minute(f, campuri):
        X = np.full((campuri, n, 1), np.nan)
        for _f, _j, _c, m, Y in ia(f, j, m0, capat * 5):
            k = (m >= m0) & (m < m0 + n)
            X[:, m[k] - m0, 0] = Y[:, k]
        return X
    X = minute(u.minute_contract, 7)
    if not np.isfinite(X[3]).any():
        return False
    d = V.aduna5(X[:, 5:], V.umple(X[3, :5])[-1])
    ce = d.pop("_ce")
    if p.get("spot"):
        S = minute(u.minute_spot, 3)
        with np.errstate(all="ignore"):
            scara = V.scara_spot(X[3] / S[0])
        d.update(V.aduna_spot(V.spot5(S[:, 5:], V.umple(S[0, :5])[-1]), ce, np.array([scara])))
    for x, v in d.items():
        A[x][a - de_la:] = v[:, 0]
    for f, cate in ((u.prima, capat - a + 60), (u.rapoarte, capat - a + 1)):      # prima se cere de la ceasul adevărat înapoi: cu o oră în plus, cât ține refacerea
        for _f, _j, pasi, dd in ia(f, j, cate):
            k = (pasi >= a) & (pasi < capat)
            for x, v in dd.items():
                A[x][pasi[k] - de_la] = v[k]
    return True


def barele_adevarate(P, t, t1=None, net=None, vechi=None, spune=print) -> tuple:
    """({contractul Binance: ({câmp: [bare]}, decontările, primul pas verificat)}, [ce nu a mers]) pentru ultimele `ZILE` zile până la t. `vechi(j)` = {câmp: [bare]} ale procesului, pentru ce nu are T1."""
    capat, q, o, greseli = t // V.BARA, queue.SimpleQueue(), {}, []
    de_la, u = capat - ZILE * 288, Lu.Umplere(q, P, net or Net(Lu.GAZDE, threading.Event()), ceas=lambda: t + 1.0)

    def ia(f, *a):
        for _ in range(3):
            while fereastra_pv(time.time()) and not getattr(net, "proba", None):      # în ferestrele deciziilor P+V nu se cere nimic
                time.sleep(5)
            try:
                f(*a)
                break
            except Lu.Pauza as e:
                time.sleep(min(600.0, max(1.0, e.pana_la - time.time())))
            except Exception as e:  # noqa: BLE001 — o piață fără răspuns nu le oprește pe celelalte; rămâne scrisă
                greseli.append(f"{P[a[0]]['binance']} {f.__name__}: {type(e).__name__}: {str(e)[:120]}")
                time.sleep(.5)
        L = []
        while not q.empty():
            L.append(q.get())
        return L
    J = {p["binance"]: j for j, p in reversed(list(enumerate(P))) if p.get("binance")}
    for n, (s, j) in enumerate(sorted(J.items(), key=lambda x: x[1])):
        A, fin, a, verificat = {x: np.full(capat - de_la, gol, tip) for x, (tip, gol) in CAMPURI.items()}, np.zeros((0, 3)), capat - FARA_T1, capat - FARA_T1
        r = Lu.din_t1(Path(t1) / "b5T" / f"{s}.npz") if t1 else None
        if r is not None and r[0] + len(r[1]["ok"]) > a:
            p0, d, fin = r
            i, a = max(p0, de_la), min(p0 + len(d["ok"]), capat)
            for x, v in d.items():
                A[x][i - de_la:a - de_la] = v[i - p0:a - p0]
            fin, verificat = fin[fin[:, 0] <= t], i
        elif vechi is not None:
            for x, v in vechi(j).items():
                A[x][:a - de_la] = v[:a - de_la]
        if net is None and a < capat:
            greseli.append(f"{s}: T1 se termină cu {capat - a} bare înainte de clipă, iar rețeaua e oprită")
        elif net is not None:
            a = _din_arhiva(u, ia, j, A, de_la, a, capat)
            if a < capat and not _din_raspunsuri(u, ia, j, P[j], A, de_la, a, capat):
                greseli.append(f"{s}: nicio lumânare")
            for _f, _j, f in ia(u.finantare, j, 200):
                fin = uneste(fin, f[f[:, 0] <= t])
        _umple_rare(A, a - de_la)
        o[s] = A, fin, verificat
        if n % 20 == 19:
            spune(f"barele adevărate: {n + 1} din {len(J)} piețe")
    return o, greseli


# ---------- codul de învățare ----------
def cu_codul_de_invatare(bare, t, simturi, dosar) -> tuple:
    """({simțul: (X [m, intrări], ok [m], m, ls [m, 5])}, [m] simbolurile): clipa t așa cum ar vedea-o învățarea, din barele date {contractul: ({câmp: [bare]}, decontările)}, ultima terminată la t."""
    tmp = Path(tempfile.mkdtemp(prefix="paritate_"))
    try:
        (tmp / "momente" / "b5T").mkdir(parents=True)
        for s, (A, fin, *_r) in bare.items():
            n = len(A["ok"])
            np.savez(tmp / "momente" / "b5T" / f"{s}.npz", **{f"{x}|n|{np.dtype(V.TIPURI[x][0]).str[1:]}": A[x] for x in V.TIPURI}, **{"t0|n|i8": np.array([(t // V.BARA - n) * V.BARA * 1000], "<i8"),
                     "fin_t|n|i8": np.rint(fin[:, 0] * 1000).astype("<i8"), "fin_h|n|f4": fin[:, 1].astype("<f4"), "fin_r|n|f8": fin[:, 2]})
        zi = (t - 1) // C.ZI * C.ZI
        I = B.Istoric(B.Magazie.construieste(tmp / "magazie", tmp / "momente", zi - ZILE * C.ZI, zi + C.ZI, viu=True).d)
        x = I.m.felie(zi - C.ZI - B.ORA_S, zi + C.ZI)
        q, o = B.Cadru(x, *I.ore(zi + C.ZI), I.F, np.flatnonzero(x["t"] == t)), {}
        P = I.m.P
        for s in simturi:
            X, Xf, ok = tot(_modul(s), q)
            m, ls, bun = Re.calculeaza(Re.incarca(Path(dosar) / "modele" / f"{s}.npz", toate(_modul(s))), X[0], ok[0] & B.vii(I.F, [t])[0], Xf[0], C.clase(P), *(np.asarray(getattr(q, k))[0].astype("f4") for k in ("beta", "s", "sf")))
            o[s] = np.asarray(X[0], "f8"), bun.any(1), np.where(bun, m, np.nan), np.where(bun, ls, np.nan)
        I.m.x.clear()                                        # Windows nu lasă fișierele mapate șterse
        return o, [p["simbol"] for p in P]
    finally:
        shutil.rmtree(tmp, True)


# ---------- comparația ----------
def _cate(x, n):
    return round(float(x) / max(int(n), 1), 5)


def compara_barele(simboluri, A, baza, adevar, P, t) -> dict:
    """Pe câmpuri și pe vechime: ce parte din barele procesului e alta decât cea adevărată (peste o unitate de rotunjire), câte îi lipsesc, unde."""
    capat, o = t // V.BARA, {}
    n = len(A["c"])
    for nume, a, b in (("ultima ora", 12, 0), ("ultima zi", 288, 12), ("ziua dinainte", 576, 288), ("mai vechi", n, 576)):
        L, S = {}, slice(n - a, n - b)
        for x in V.TIPURI:
            alte = una = tot = 0
            unde, mari = {}, []
            for j, s in enumerate(simboluri):
                r = adevar.get(P[j].get("binance"))
                if r is None:
                    continue
                D, viu = r[0], r[0]["c"][S] > V.MORT
                viu &= np.arange(capat - a, capat - b) >= max(r[2], baza)
                if x in ("ph", "pl", "pc"):
                    viu &= (D["pr_ok"][S] > 0) & (A["pr_ok"][S, j] > 0)
                dif = np.abs(A[x][S, j].astype("i8") - D[x][S].astype("i8"))[viu]
                rau = dif > (x not in ("ok", "oi_ok", "pr_ok"))      # la semne, și o unitate e o diferență adevărată
                tot, una, alte = tot + len(dif), una + int(((dif > 0) & ~rau).sum()), alte + int(rau.sum())
                if rau.any():
                    unde[s] = int(rau.sum())
                    mari.append(dif[rau])
            if una or alte:
                L[x] = {"altele": _cate(alte, tot), "cu_o_unitate": _cate(una, tot), "piete": len(unde), "unde": dict(sorted(unde.items(), key=lambda y: -y[1])[:6]), "cat_mijloc": int(np.median(np.concatenate(mari))) if mari else 1}
        o[nume] = L
    lipsa = {s: k for j, s in enumerate(simboluri) if (r := adevar.get(P[j].get("binance"))) is not None and (k := int(((r[0]["c"] > V.MORT) & (A["c"][:, j] <= V.MORT) & (np.arange(capat - n, capat) >= max(r[2], baza))).sum()))}
    return {"campuri": o, "lipsesc_procesului": {"piete": len(lipsa), "bare": sum(lipsa.values()), "unde": dict(sorted(lipsa.items(), key=lambda y: -y[1])[:12])}}


def compara_simtul(s, foto, minut, adevar, proces, sA, sP, C_) -> dict:
    """Un simț: intrările din fotografie față de cele refăcute din barele adevărate (`adevar`) și din ale procesului (`proces`); apoi părerile."""
    X, sF, Pp = desfa(foto["X"]), foto["piete"], C_["parti"]["propriu"]
    N = toate(_modul(s))["propriu"][:X.shape[1]]
    ab = np.array([dict(zip(Pp["intrari"], Pp["ab"])).get(n, np.nan) for n in N], "f8")
    with np.errstate(all="ignore"):                          # o intrare pe care modelul nu o vede (din rezervă): abaterea ei din clipa aceasta
        ab = np.where(ab < 1e20, ab, np.nan_to_num(np.std(np.where(np.isfinite(adevar[0]), adevar[0], np.nan_to_num(np.nanmedian(adevar[0], 0))), 0))[:len(N)])
    prag = LA_FEL * ab + .51 * np.array(foto["X"]["scara"])
    q = (minut.get("creiere") or {}).get(s)
    M = {k: desfa(q[k]).reshape(-1, 5) if q else np.full((len(sF), 5), np.nan) for k in ("m", "ls")}
    com = [x for x in sF if x in sA and x in sP]
    f, a, p = ([L.index(x) for x in com] for L in (sF, sA, sP))
    XF, XA, XP, mF, mA, mP, lF, lA = X[f], adevar[0][a][:, :len(N)], proces[0][p][:, :len(N)], M["m"][f], adevar[2][a], proces[2][p], M["ls"][f], adevar[3][a]
    vF, vA = np.isfinite(mF).any(1), adevar[1][a]
    v = vF & vA
    alta = lambda x, y: ~((np.abs(x - y) <= prag) | (np.isnan(x) & np.isnan(y)))
    d, dd, dc = alta(XF, XA) & v[:, None], alta(XP, XA) & v[:, None], alta(XF, XP) & v[:, None]
    o = {"model": str(foto.get("sha", ""))[:12], "piete": len(sF), "comune": len(com), "vorbesc_pe_viu": int(np.isfinite(M["m"]).any(1).sum()), "vorbesc_la_invatat": int(vA.sum()),
         "tac_numai_pe_viu": [com[i] for i in np.flatnonzero(vA & ~vF)], "tac_numai_la_invatat": [com[i] for i in np.flatnonzero(vF & ~vA)], "fara_pereche_la_invatat": [x for x in sF if x not in com][:20],
         "intrari_la_fel": _cate((~d[v]).sum(), d[v].size), "piete_cu_toate_la_fel": int((~d[v]).all(1).sum()), "intrari": {}, "pareri": {}, "piete_altfel": {}}
    for i in np.argsort(-d.sum(0)):
        if d[:, i].any():
            z = np.abs(XF - XA)[v, i] / (ab[i] or 1.0)
            z = z[np.isfinite(z)]
            o["intrari"][N[i]] = {"altfel": int(d[:, i].sum()), "lipsa_pe_viu": int((np.isnan(XF) & ~np.isnan(XA))[v, i].sum()), "lipsa_la_invatat": int((~np.isnan(XF) & np.isnan(XA))[v, i].sum()), "din_date": int((d & dd & ~dc)[:, i].sum()),
                                  "din_cod": int((d & dc & ~dd)[:, i].sum()), "din_amandoua": int((d & dc & dd)[:, i].sum()), "decontari": N[i].startswith(DECONTARI), "abateri_mijloc": round(float(np.median(z)), 4) if len(z) else None,
                                  "abateri_99": round(float(np.quantile(z, .99)), 3) if len(z) else None, "unde": [com[k] for k in np.argsort(-np.nan_to_num(np.abs(XF - XA)[:, i], nan=1e9) * d[:, i])[:5] if d[k, i]]}
    for k in np.argsort(-d.sum(1))[:15]:
        if d[k].any():
            o["piete_altfel"][com[k]] = {"intrari": int(d[k].sum()), "din_date": int((d & dd & ~dc)[k].sum()), "din_cod": int((d & dc & ~dd)[k].sum())}
    for h, nume in enumerate(C.ORIZONTURI):
        w = v & np.isfinite(mF[:, h]) & np.isfinite(mA[:, h])
        if w.sum() > 5 and np.std(mA[w, h]) > 0:
            z = np.abs(mF - mA)[w, h] / np.std(mA[w, h])
            o["pareri"][str(nume)] = {"seamana": round(float(np.corrcoef(mF[w, h], mA[w, h])[0, 1]), 5), "cu_barele_procesului": round(float(np.corrcoef(mF[w, h], np.nan_to_num(mP[w, h]))[0, 1]), 5),
                                      "diferenta_mijloc": round(float(np.median(z)), 4), "cea_mai_mare": round(float(z.max()), 4), "la": com[int(np.flatnonzero(w)[z.argmax()])], "alt_semn": int((np.sign(mF) != np.sign(mA))[w, h].sum()),
                                      "ls_diferenta_cea_mai_mare": round(float(np.abs(lF - lA)[w, h].max()), 4), "ok_altfel": int((np.isfinite(mF[:, h]) != np.isfinite(mA[:, h])).sum())}
    return o


# ---------- totul ----------
def _amprente() -> dict:
    """Primele cifre din amprenta fiecărui fișier de cod de care depind intrările: ca să se știe ce era instalat."""
    r = Path(V.__file__).parent
    return {f: hashlib.sha256((r / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:10] for f in ("bare_vii.py", "lumanari.py", "proces.py", "viu.py", "simturi/bare.py", "simturi/burse.py", "simturi/multime.py")}


def fa(dosar, t1=None, net=None, simturi=SIMTURI, rabdare=420.0, spune=print) -> dict:
    """Tot drumul, pentru dosarul `date/straturi`. net=None: fără rețea (T1 trebuie să ajungă până la clipă)."""
    dosar = Path(dosar)
    F = fotografie(dosar, simturi, rabdare)
    t = F["t"]
    capat = t // V.BARA
    simboluri, A, baza = barele_procesului(dosar, t, capat - ZILE * 288)
    ora = time.strftime("%d.%m.%Y %H:%M UTC", time.gmtime(t))
    spune(f"fotografia de la {ora}: {', '.join(F['intrari'])}; {len(simboluri)} piețe")
    lista = {p["simbol"]: p for p in B.piete()}
    P = [{**lista[s], "spot": lista[s].get("spot") if lista[s].get("are_spot") else None} if s in lista else {"simbol": s} for s in simboluri]
    adevar, greseli = barele_adevarate(P, t, t1, net, lambda j: {x: v[:, j] for x, v in A.items()}, spune)
    proces = {p["binance"]: ({x: v[:, j] for x, v in A.items()}, adevar[p["binance"]][1]) for j, p in enumerate(P) if p.get("binance")}
    S = list(F["intrari"])
    (yA, sA), (yP, sP) = cu_codul_de_invatare(adevar, t, S, dosar), cu_codul_de_invatare(proces, t, S, dosar)
    st = F["stare"]
    o = {"versiune": VERSIUNE, "t": t, "ora": ora, "cod": _amprente(), "stare": {**{k: st.get(k) for k in ("t", "stare")}, **(st.get("hrana") or {}), **(st.get("proces") or {})}, "t1": bool(t1), "retea": net is not None,
         "bare": compara_barele(simboluri, A, baza, adevar, P, t), "simturi": {s: compara_simtul(s, F["intrari"][s], F["minut"], yA[s], yP[s], sA, sP, Re.incarca(dosar / "modele" / f"{s}.npz")) for s in S}, "greseli": greseli[:40], "cate_greseli": len(greseli)}
    o["text"] = pe_scurt(o)
    return o


def pe_scurt(o) -> list:
    L = [f"{o['ora']}. Barele care lipsesc procesului: {o['bare']['lipsesc_procesului']['bare']}, la {o['bare']['lipsesc_procesului']['piete']} piețe. Răspunsuri greșite: {o['cate_greseli']}."]
    for s, q in o["simturi"].items():
        L.append(f"{s}: {100 * q['intrari_la_fel']:.2f}% din intrări la fel; {q['piete_cu_toate_la_fel']} piețe din {q['vorbesc_la_invatat']} cu toate la fel; tac numai pe viu {len(q['tac_numai_pe_viu'])}, numai la învățat {len(q['tac_numai_la_invatat'])}.")
        L += [f"   {n}: altfel la {x['altfel']} piețe (din date {x['din_date']}, din cod {x['din_cod']}, din amândouă {x['din_amandoua']}; lipsă pe viu {x['lipsa_pe_viu']})" for n, x in list(q["intrari"].items())[:8]]
        L += [f"   părerea la {h} de minute seamănă {x['seamana']}, alt semn la {x['alt_semn']} piețe" for h, x in q["pareri"].items()]
    return L


def main(argv=None) -> int:
    a = argparse.ArgumentParser(description="Compară ce a gândit stația într-un minut cu același minut refăcut cu codul de învățare.")
    a.add_argument("--dosar", required=True, help="date/straturi")
    a.add_argument("--t1", help="folderul `momente` (cel cu b5T), dacă e pe calculator")
    a.add_argument("--simturi", default=",".join(SIMTURI))
    a.add_argument("--iesire", help="unde se scrie rezultatul (implicit: <dosar>/paritate/<clipa>.json)")
    a.add_argument("--fara-net", action="store_true", help="numai cu T1 de pe disc")
    a.add_argument("--cod", help="folderul aplicației, când fișierul e rulat din afara ei")
    a = a.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):                   # consola Windows nu știe diacriticele
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    o = fa(a.dosar, a.t1, None if a.fara_net else Net(Lu.GAZDE, threading.Event()), a.simturi.split(","), spune=lambda x: print(time.strftime("%H:%M:%S"), x, flush=True))
    f = Path(a.iesire) if a.iesire else Path(a.dosar) / "paritate" / time.strftime("%Y%m%d_%H%M.json", time.gmtime(o["t"]))
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(ecran.curat(o), ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(o["text"]), f"scris: {f}", sep="\n", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
