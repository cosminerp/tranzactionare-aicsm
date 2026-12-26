"""Ce vede pagina: harta creierelor (`stare.json`), ce spune fiecare în minutul acesta (`minut.json`), intrările unui creier (`intrari/<id>.json`) și greutățile lui (din modelul înghețat).
Pagina reface calculul din greutăți și din intrări, cu formulele din `retea.py`; aici nu se rotunjește nimic care ar schimba o hotărâre."""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

import numpy as np

from ..oracol.unelte import cate
from . import comun as K, observatori as Ob, retea as R
from .simturi import toate
from .trecere import STARI, aduna_legaturile

VERSIUNE = 1
STRATURI = [{"nr": 1, "nume": "Simțurile", "ce": "șase creiere, fiecare cu datele și rețeaua lui; niciunul nu vede ce văd ceilalți"},
            {"nr": 2, "nume": "Legăturile", "ce": "ascultă simțurile și învață pe cine să creadă acum"},
            {"nr": 3, "nume": "Hotărârea", "ce": "ce ar face contul: parte, adâncime, sumă, cât ține"}]
LIPSA = -32768


# ---------- scrierea ----------
def _b64(a) -> str:
    return base64.b64encode(np.ascontiguousarray(a).tobytes()).decode("ascii")


def intregi(X) -> dict:
    """Matrice → int16 pe coloane, fiecare cu scara ei: valoarea = întregul × scara coloanei; −32768 = lipsă."""
    X = np.asarray(X, "f8")
    with np.errstate(all="ignore"):
        g = np.nanmax(np.where(np.isfinite(X), np.abs(X), 0.0), tuple(range(X.ndim - 1)), initial=0.0)
    s = np.where(g > 0, g / 32767, 1.0)
    return {"forma": list(X.shape), "scara": [float(f"{v:.9g}") for v in s], "b64": _b64(np.where(np.isfinite(X), np.rint(np.nan_to_num(X) / s), LIPSA).astype("<i2"))}


def _json(d) -> bytes:
    return json.dumps(d, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def curat(x):
    """Numere numpy, tablouri și NaN (din hotărâri) în forme pe care le știe JSON."""
    if isinstance(x, dict):
        return {str(k): curat(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [curat(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    return None if isinstance(x, float) and not np.isfinite(x) else x


def scrie(cale, corp: bytes):
    cale = Path(cale)
    cale.parent.mkdir(parents=True, exist_ok=True)
    tmp = cale.with_name(cale.name + ".tmp")
    tmp.write_bytes(corp)
    K.inlocuieste(tmp, cale)


COLOANE_H = ("piata", "parte", "fapta", "pb", "usd", "levier", "asteptat_pb", "cost_pb", "tine_min", "fara_pb", "fara_usd")
CEL_MULT = 150_000                                           # octeți, pentru minutul întreg


def hotarare(r) -> dict | None:
    """Ce a întors un creier din stratul 3 (`pas`), strâns pentru pagină: coloanele folosite, rândurile, motivele grupate pe text. Forma e în VIU.md."""
    if r is None:
        return None
    r = r if isinstance(r, dict) else {"randuri": r}
    L, mot = [v for v in r.get("randuri") or () if v.get("piata") is not None], {}
    au = {c for v in L for c, x in v.items() if x is not None}
    col = [c for c in COLOANE_H if c in au] + sorted(au - set(COLOANE_H))
    for p, m in (r.get("motive") or {}).items():
        mot.setdefault(str(m), []).append(int(p))
    sc = lambda x: float(f"{x:.5g}") if isinstance(x, float) and np.isfinite(x) else x
    return {"mod": "bani" if r.get("mod") == "bani" else "umbra", "text": str(r.get("text") or ""), "coloane": col, "randuri": [[sc(x) for x in curat([v.get(c) for c in col])] for v in L], "motive": mot}


def _spus(m, ls, ok) -> dict:
    return {"m": intregi(np.where(ok, m, np.nan).reshape(-1, 1)), "ls": intregi(np.where(ok, ls, np.nan).reshape(-1, 1))}


def minut(c, E, creiere, acum=None, texte=None) -> bytes:
    """c = Clipa; E = ce a întors `Trecere.treci`; creiere = `Trecere.toate`; texte = {creierul: {"scurt", "vede"}} (`texte.py`). „creiere”: {id: {"m", "ls"} [M × 5], pe rânduri; −32768 = nu știe}.
    Observatorii din stratul 2 (`E["O"]`) stau lângă ceilalți, cu numele lor în „observa”. „impreuna” e capătul stratului 2; cât nu e niciunul ascultat, al observatorilor, cu „proba” = 1."""
    S, L, O = E["S"], {**E["L"], **(E.get("O") or {})}, E.get("O") or {}
    proba = acum is None and bool(O)
    acum = aduna_legaturile(L, c.M) if proba else acum
    C = {cr.id: _spus(S["m"][i], S["ls"][i], S["ok"][i]) for i, cr in enumerate(c_ for c_ in creiere if c_.strat == 1) if S["ok"][i].any()}
    C.update({i: _spus(d["m"], d["ls"], np.asarray(d["ok"]) != 0) for i, d in L.items()})
    d = {"versiune": VERSIUNE, "t": c.t, "piete": [p["simbol"] for p in c.piete], "nume": [p.get("baza") or p["simbol"] for p in c.piete], "clasa": [K.CLASE[k] for k in c.clasa], "orizonturi": list(K.ORIZONTURI),
         "s": intregi(1e4 * np.asarray(c.s)), "creiere": C, "umbra": [cr.id for cr in creiere if cr.strat == 1 and getattr(cr, "umbra", "")], "observa": [i for i in K.STRAT2 if i in O], "texte": texte or {},
         "asculta": {i: {"simturi": list(K.SIMTURI), "greutati": intregi(np.moveaxis(np.asarray(d["greutati"], "f4"), 0, -1).reshape(-1, len(K.SIMTURI))),
                         **({} if d.get("medii") is None else {"medii": np.round(np.asarray(d["medii"], "f8"), 7).tolist()})} for i, d in L.items() if d.get("greutati") is not None},
         "hotarari": {i: hotarare(r) for i, r in E["H"].items()}, "impreuna": None if acum is None else {**_spus(acum["m"], acum["ls"], acum["ok"]), "incredere": intregi(np.where(acum["ok"], acum["incredere"], np.nan).reshape(-1, 1)), **({"proba": 1} if proba else {})}}
    b = _json(d)
    if len(b) > CEL_MULT:                                    # întâi pleacă motivele; hotărârile rămân
        for r in d["hotarari"].values():
            if r:
                r["motive"] = {}
        b = _json(d)
    return b


def intrari(c, cr) -> bytes | None:
    """Intrările brute ale unui simț sau ale unei legături, pentru toate piețele, plus tot ce cere `retea.aduna`: beta, s, sf și rândul clasei."""
    if cr.X is None:
        return None
    return _json({"versiune": VERSIUNE, "id": cr.id, "t": c.t, "sha": cr.sha, "piete": [p["simbol"] for p in c.piete], "clasa": [int(k) for k in c.clasa], "X": intregi(cr.X), "Xf": None if cr.Xf is None else intregi(cr.Xf),
                  **{x: intregi(np.asarray(getattr(c, x))) for x in ("beta", "s", "sf")}})


def valori(T) -> dict:
    """Ce știe codul despre intrările fiecărui creier: {"valori": {creierul: {partea: {intrarea: cum se scrie valoarea ei}}} (din `VALORI`; formele, în VIU.md), "intrari": {creierul: {partea: [numele, în
    ordinea coloanelor lui X]}}}. Se scrie o dată, la pornire; `raspuns_retea` le pune lângă greutăți, fără să încarce simțurile în procesul aplicației."""
    o, L = {}, {c.id: {p: list(x) for p, x in toate(c.modul).items()} for c in T.toate if isinstance(getattr(c.modul, "INTRARI", None), dict)}
    for c in T.toate:
        v = getattr(c.modul, "VALORI", None) if c.strat < 3 else None
        if isinstance(v, dict) and v:                        # `legatura.py` le dă pe ale tuturor celor trei creiere ale stratului 2: fiecare își ia partea
            o[c.id] = {p: {n: list(x) for n, x in L.items()} for p, L in v.items() if c.strat == 1 or (p == "incredere") == (c.id == "indoiala")}
    return curat({"valori": o, "intrari": L})


def _varsta(t, acum) -> int | None:
    return None if t is None else max(0, int(acum - t))


def _examen(x):
    """Examenul din fișă, cât încape pe ecran: la fiecare perioadă, dacă a trecut și legătura cu ce a urmat, pe orizonturi. Fișa întreagă (zeci de KB la un creier din noapte) rămâne în model."""
    if not isinstance(x, dict) or not any(isinstance(v, dict) and isinstance(v.get("orizonturi") or (v.get("ea") or {}).get("orizonturi"), dict) for v in x.values()):
        return x
    o = {}
    for p, v in x.items():
        v = v.get("ea") if isinstance(v, dict) and isinstance(v.get("ea"), dict) else v
        if isinstance(v, dict) and isinstance(v.get("orizonturi"), dict):
            o[p] = {**{k: v[k] for k in ("zile", "trece") if k in v}, "orizonturi": {h: {k: z[k] for k in ("cor", "t_cor") if k in z} for h, z in v["orizonturi"].items() if isinstance(z, dict)}}
    return o


def _invatat(m) -> dict:
    """Din ce a învățat un creier. Unde fișa nu spune până când, se ia din mersul înainte: ultimul model a învățat numai din ce se încheiase cu o zi înaintea ferestrei pe care o judecă."""
    o = {k: m[k] for k in ("de_la", "pana_la", "zile", "randuri", "incercari", "examen") if k in m}
    if "examen" in o:
        o["examen"] = _examen(o["examen"])
    p = m.get("pasi")
    p = p.get("propriu") if isinstance(p, dict) else p
    p = p[-1] if isinstance(p, list) and p and isinstance(p[-1], dict) else {}
    if isinstance(p.get("de_la"), (int, float)):
        o.setdefault("pana_la", int(p["de_la"]) - K.ZI)
    if p.get("randuri"):
        o.setdefault("randuri", int(p["randuri"]))
    return o


def _nascut(m):
    """Când s-a născut un creier: secunde epoch sau „AAAA-LL-ZZ”; None dacă fișa lui nu spune."""
    if m.get("nascut_la"):
        return m["nascut_la"]
    z = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", str(m.get("facut_la") or ""))
    return f"{z[3]}-{z[2]}-{z[1]}" if z else None


def copiii(dosar, acum) -> dict:
    """{creierul: {"nume", "text"}}: copilul care învață chiar acum sau, dacă nu învață niciunul, ultimul judecat, din ce scrie noaptea în `noapte/stare.json`. Unul care a câștigat nu mai e copil: e chiar
    creierul de pe ecran. Fără noapte: gol."""
    try:
        s, o = json.loads((Path(dosar) / "noapte" / "stare.json").read_text(encoding="utf-8")), {}
        if s.get("versiune") == 2:                           # noaptea din aplicație (`crestere`): mai mulți copii învață deodată
            for r in s.get("ultimele") or ():
                if not r.get("castigat"):
                    o[r["creier"]] = {"nume": f"copilul {int(r['nr'])}", "text": "nu a putut fi crescut" if r.get("eroare") else "judecat pe zile ascunse, nu l-a întrecut"}
            for r in (s.get("la_lucru") or ()) if 0 <= acum - s["t"] < 1800 else ():
                o[r["creier"]] = {"nume": f"copilul {int(r['nr'])}", "text": f"învață acum: {r['text']}"}
            return o
        for r in s.get("ultimele") or ():
            o.pop(r["creier"], None)
            if not r.get("castigat"):
                o[r["creier"]] = {"nume": f"copilul {int(r['nr'])}", "text": "nu a putut fi crescut" if r.get("eroare") else "judecat pe zile ascunse, nu l-a întrecut"}
        x = re.fullmatch(r"([a-z_]+): (copilul \d+) \((.+)\)", s.get("text") or "")
        if x and 0 <= acum - s["t"] < 6 * 3600:
            o[x[1]] = {"nume": x[2], "text": f"învață acum: {x[3]}"}
        return o
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def noaptea(dosar, acum) -> dict | None:
    """Pentru pagină, din `noapte/stare.json`: {"text": ce face acum sau ce a făcut, "t", "merge", "copii", "schimbari", "azi_noapte": [propoziții], "la_lucru": [{creier, nr, text}], "linii": {creierul: {incercari,
    schimbari, campion, arbore: [{nr, parinte, om, stare, motiv, nascut_la}]}}}. stare: campion, fost, pierdut, cazut, intors, asteapta. None dacă noaptea nu a lucrat niciodată."""
    try:
        s = json.loads((Path(dosar) / "noapte" / "stare.json").read_text(encoding="utf-8"))
        return {"t": int(s["t"]), "merge": s.get("stare") == "merge" and 0 <= acum - s["t"] < 600, "noaptea": s.get("noaptea"), "text": str(s.get("text") or ""), "copii": int(s.get("copii_azi") or 0),
                "schimbari": int(s.get("schimbari_azi") or 0), "azi_noapte": s.get("azi_noapte") or [], "la_lucru": s.get("la_lucru") or [], "linii": s.get("linii") or {}} if s.get("versiune") == 2 else None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def geometria(dosar, acum) -> list:
    """Creierul geometric trăiește în procesul lui (`pariuai/geometrie`); pe hartă stă lângă simțuri. Nicio legătură nu îl ascultă: părerea lui o văd Claude și elevul. Gol cât nu merge."""
    try:
        s = json.loads((Path(dosar).parent / "geometrie" / "stare.json").read_text(encoding="utf-8"))
        if s.get("stare") != "merge" or not -300 <= acum - s["scris_la"] <= 3 * 3600:
            return []
        e, L, n = s.get("examen"), s.get("acum") or [], int(s["piete"])
        nume = lambda p: re.sub(r"^PF_|X?USD$", "", p).replace("XBT", "BTC")  # noqa: E731
        cea = f"{L[0]['nume']} pe {nume(L[0]['piata'])}, {L[0]['ceas']}" if L else ""
        din = f"{int(s.get('invatat_din') or 0):,}".replace(",", ".")
        cum = "câștigă și după costuri, dar încă poate fi noroc" if e and (e.get("net_pct") or 0) > 0 else "alege bine formele, dar câștigul se duce pe costuri"
        note = "" if not e else (f" La examen a luat {e['nota']:.1f}: ".replace(".", ",", 1) + ("a trecut." if e["trecut"] else cum + "."))
        return [{"id": "geometria", "nume": "Geometria", "strat": 1, "ce": "formele de pe grafic: canale, triunghiuri, steaguri, Fibonacci, armonice", "stare": "gandeste", "text": "gândește o dată pe oră", "orizonturi": [60, 240, 1440], "piete": n, "din": n, "ms": None,
                 "sha": None, "scor": [], "vede": f"Caută 48 de forme pe {n} de piețe, pe trei ceasuri. În ultimele 24 de ore a văzut {int(s.get('forme_24h') or 0)}." + (f" Cea mai bine notată acum: {cea}." if cea else ""), "scurt": f"{int(s.get('forme_24h') or 0)} de forme azi",
                 "eticheta": f"Creier învățat din {din} de forme.{note} Îl văd Claude și elevul lui; contul încă nu.", **({} if e and e["trecut"] else {"umbra": cum if e else "nu a dat încă examenul"})}]
    except (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError):
        return []


def cu_geometria(L, dosar, acum) -> list:
    i = max((k + 1 for k, x in enumerate(L) if x["strat"] == 1), default=0)
    return [*L[:i], *geometria(dosar, acum), *L[i:]]


def fisa_creier(cr, scor, M, text=None) -> dict:
    """text = {"scurt", "vede"} din minutul acesta: la ce se uită creierul și ce a văzut (`texte.py`)."""
    d = {"id": cr.id, "nume": cr.nume, "strat": cr.strat, "ce": str(getattr(cr.modul, "CE", "") or ""), "stare": cr.stare, "text": STARI[cr.stare] + (f": {cr.text}" if cr.text else ""), "orizonturi": [K.ORIZONTURI[h] for h in cr.orizonturi],
         "piete": cr.cate, "din": M, "ms": None if cr.ms is None else round(cr.ms, 1), "sha": None if cr.regula else cr.sha, "scor": scor.fisa(cr.id, cr.amprenta) if cr.amprenta else []}
    if text:
        d["vede"], d["scurt"] = str(text.get("vede") or ""), str(text.get("scurt") or "")
    if Ob.eticheta(cr):
        d["eticheta"] = Ob.eticheta(cr)
    if cr.regula:
        d["regula"] = cr.regula["text"]
        d["text"] += f"; {cr.regula['text']}"
    if cr.C is not None and not cr.regula:
        P = cr.C["parti"]
        d.update(parametri=R.parametri(cr.C), neuroni=int(sum(W.shape[1] for p in P.values() for Q in p["retele"] for W, _b in Q)), grupuri=list(dict.fromkeys(g for p in P.values() for g in p["grup"])),
                 invatat=_invatat(cr.C["meta"]))
        if _nascut(cr.C["meta"]) is not None:
            d["nascut_la"] = _nascut(cr.C["meta"])
        if cr.umbra:
            d["umbra"] = cr.umbra
            d["text"] += f"; în umbră: {cr.umbra}. Se măsoară pe viu; celelalte creiere nu îl ascultă"
    if cr.straine:
        d["straine"] = cr.straine[:20]
        d["text"] += f"; {cate(len(cr.straine), 'intrare e', 'intrări sunt', True)} departe de tot ce a văzut la învățat: {', '.join(cr.straine[:3])}"
    if d["ms"] is not None and d["ms"] > 1500:
        d["text"] += f"; socotește încet, {d['ms'] / 1000:.1f} s".replace(".", ",")
    return d


def harta(p, acum) -> dict:
    """`p` = procesul. Creierele, straturile, cine pe cine ascultă (în medie, în minutul acesta) și de unde vine hrana."""
    T, L = p.trecere, p.ultimul or {}
    leg, copii = [], copiii(p.d, acum)
    for i, d in {**(L.get("L") or {}), **(L.get("O") or {})}.items():
        g = d.get("greutati")
        if g is not None:
            g, ok = np.asarray(g, "f8"), np.asarray(d["ok"]) != 0
            for k, s in enumerate(K.SIMTURI):
                v = g[k][ok]
                if v.size and np.isfinite(v).any():
                    leg.append({"din": s, "in": i, "greutate": round(float(np.nanmean(v)), 4)})
    vii = [c for c in T.toate if c.stare == "gandeste"]
    for i, r in (L.get("H") or {}).items():                  # numai când hotărârea chiar joacă după legături; în umbră, linia lipsește
        if isinstance(r, dict) and r.get("mod") == "bani":
            leg += [{"din": s, "in": i, "greutate": round(float(w), 4)} for s, w in (r.get("asculta") or {}).items() if w and w == w and s in {c.id for c in vii}]
    return {"versiune": VERSIUNE, "scris_la": int(acum), "t": p.t_ult, "simulare": True, "stare": p.stare, "text": p.text(), "straturi": STRATURI, "creiere": cu_geometria([{**fisa_creier(c, p.scor, p.M, (getattr(p, "texte_acum", None) or {}).get(c.id)), **({"copil": copii[c.id]} if c.id in copii else {})} for c in T.toate], p.d, acum), "legaturi": leg,
            "piete": p.M, "vii": len(vii), "orizonturi": list(K.ORIZONTURI), "hrana": p.hrana(acum), "proces": p.proces(), **({"noapte": n} if (n := noaptea(p.d, acum)) else {})}


# ---------- citirea, pentru pagină ----------
_corpuri: dict = {}


def raspuns_minut(dosar, id_=""):
    """(cod, corp): minutul întreg sau intrările unui creier."""
    d = Path(dosar)
    if id_ and not re.fullmatch(r"[a-z0-9_-]{1,40}", id_):
        return 400, b'{"stare":"nume gresit"}'
    f = d / "intrari" / f"{id_}.json" if id_ else d / "minut.json"
    for _ in range(3):
        try:
            return 200, f.read_bytes()
        except FileNotFoundError:
            break
        except OSError:                                      # chiar se înlocuiește
            continue
    return (404, '{"stare":"nu are intrări acum"}'.encode()) if id_ else (200, '{"stare":"nepornit"}'.encode())


def raspuns_retea(dosar, id_, etag=None):
    """(cod, corp, antete): greutățile unui creier, din modelul lui. Același model = 304."""
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", id_ or ""):
        return 400, b"{}", {}
    f = Path(dosar) / "modele" / f"{id_}.npz"
    try:
        st = f.stat()
        fv = Path(dosar) / "valori.json"
        semn = (str(f), st.st_mtime_ns, st.st_size, fv.stat().st_mtime_ns if fv.exists() else 0)
        if _corpuri.get(id_, (None,))[0] != semn:
            try:
                V = json.loads(fv.read_bytes()) if semn[3] else {}
            except (OSError, ValueError):
                V = {}
            J = R.pentru_ecran(R.incarca(f, (V.get("intrari") or {}).get(id_), valori=None))      # numai pentru desenat; dacă intrările mai înseamnă același lucru hotărăște procesul (`Creier.incarca`)
            V = (V.get("valori") or {}).get(id_, {})
            for p, P in J["parti"].items():
                for q in P["intrari"]:
                    if q["nume"] in V.get(p, {}):
                        q["valoare"] = V[p][q["nume"]]
            if len(_corpuri) > 20:
                _corpuri.clear()
            _corpuri[id_] = semn, _json(J)
    except (FileNotFoundError, R.AlteIntrari):
        return 404, '{"stare":"creierul încă învață"}'.encode(), {}
    except (OSError, ValueError, KeyError):
        return 503, b"{}", {}
    e = f'"{abs(hash(_corpuri[id_][0])):x}"'
    if etag and etag == e:
        return 304, b"", {"ETag": e}
    return 200, _corpuri[id_][1], {"ETag": e}
