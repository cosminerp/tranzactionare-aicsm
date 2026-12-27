"""O dată pe zi, după alegerea contului prudent: scrie tranzacțiile posibile ale zilei, le închide pe cele de acum 7 zile, învață din ele și își scrie concluziile. La câteva minute notează ce țin cele două conturi.
Citește numai: lumânările zilnice și registrul contului prudent (date/cont_ai), starea contului curajos (date/curajos/stare.json). Scrie numai în date/analist. Istoricul nu se șterge."""
import io
import json
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

from . import motor as MO, unghiuri as UN

ZI, H, COST = 86_400, MO.H, 0.001                        # pe latură: comision și jumătate din diferența dintre cumpărare și vânzare
SCHEMA = """
CREATE TABLE IF NOT EXISTS cazuri (zi INTEGER NOT NULL, piata TEXT NOT NULL, unghiuri BLOB, pret REAL, vol REAL, lung REAL, scurt REAL, prudent REAL, curajos REAL, refuz TEXT, misc REAL, PRIMARY KEY (zi, piata)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS zile (zi INTEGER PRIMARY KEY, n INTEGER, ordine REAL, cincimi BLOB, fara REAL, cu REAL);
CREATE TABLE IF NOT EXISTS stare (cheie TEXT PRIMARY KEY, v BLOB);
"""


def _ro(cale):
    return closing(sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=2))


def _scrie(cale, d):
    tmp = cale.with_name("." + cale.name + ".tmp"); tmp.write_text(json.dumps(d, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    for i in range(20):
        try:
            tmp.replace(cale); return
        except PermissionError:                              # pe Windows, pagina îl poate citi chiar acum
            time.sleep(.05)


def _json(cale):
    try:
        d = json.loads(Path(cale).read_text(encoding="utf-8")); return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def samanta():
    with np.load(Path(__file__).with_name("samanta.npz"), allow_pickle=False) as z:
        d = {k: z[k] for k in z.files}
    d["fapte"] = json.loads(d["fapte"].tobytes().decode()); return d


def _n(x, z=2):
    return round(float(x), z) if x is not None and math.isfinite(float(x)) else None


class Analist:
    def __init__(self, date):
        self.date = Path(date); self.rad = self.date / "analist"; self.rad.mkdir(parents=True, exist_ok=True); self.c = sqlite3.connect(self.rad / "analist.db", timeout=10); self.c.executescript(SCHEMA); self.S = samanta(); self.urm = 0.0
        m = self._ia("model")
        if m is None:
            self.XX, self.Xy = self.S["XX"].astype(float), self.S["Xy"].astype(float)
        else:
            with np.load(io.BytesIO(m)) as z:
                self.XX, self.Xy = z["XX"], z["Xy"]
        self.co = MO.rezolva(self.XX, self.Xy); self.hartie = json.loads(self._ia("hartie") or '{"fara": {}, "cu": {}, "zi": null}')

    def _ia(self, k):
        r = self.c.execute("SELECT v FROM stare WHERE cheie=?", (k,)).fetchone(); return r and r[0]

    def _pune(self, k, v):
        self.c.execute("INSERT OR REPLACE INTO stare VALUES (?, ?)", (k, v))

    # ---------- ce știe ----------
    def _bare(self, zi):
        """(piețele, {o, h, l, c, u}: zile × piețe, ultima linie = ziua dinainte, vechimea); None dacă ziua dinainte nu a venit încă"""
        f = self.date / "cont_ai" / "piete.db"
        if not f.exists():
            return None
        with _ro(f) as c:
            R = c.execute("SELECT sim, zi, o, h, l, c, usd FROM bare WHERE zi >= ? AND zi < ?", (zi - UN.ZILE, zi)).fetchall(); V = dict(c.execute("SELECT sim, COUNT(*) FROM bare WHERE zi < ? GROUP BY sim", (zi,)))
        sim = sorted({r[0] for r in R}); k = {s: i for i, s in enumerate(sim)}
        if "PF_XBTUSD" not in k:
            return None
        M = np.full((5, UN.ZILE, len(sim)), np.nan)
        for s, z, *x in R:
            M[:, z - zi + UN.ZILE, k[s]] = [math.nan if q is None else q for q in x]
        return (sim, M, np.array([V.get(s, 0) for s in sim])) if np.isfinite(M[3, -1, k["PF_XBTUSD"]]) else None

    def _cont(self):
        """contul prudent, refăcut din registrul lui"""
        from ..cont_ai.cont import Cont
        f = self.date / "cont_ai" / "cont_ai.db"
        if not f.exists():
            return None
        with _ro(f) as c:
            return Cont((nr, la, tip, json.loads(d)) for nr, la, tip, d in c.execute("SELECT nr, la, tip, date FROM evenimente ORDER BY nr"))

    # ---------- o zi ----------
    def zi(self, zi) -> bool:
        """Tot ce e de făcut într-o dimineață, într-o singură scriere. False dacă datele zilei nu sunt gata."""
        B = self._bare(zi)
        if B is None:
            return False
        sim, (o, h, l, c, u), varsta = B; k = {s: i for i, s in enumerate(sim)}; A = self._cont(); ales = A is not None and A.ultima is not None and A.ultima // 1000 // ZI == zi      # pentru o zi recuperată mai târziu nu se știe ce voiau sursele atunci
        W = {s: np.zeros(len(sim)) for s in UN.SURSE}
        if ales:
            for s in UN.SURSE:
                for p, x in A.umbra.get(s, {"u": {}})["u"].items():
                    if p in k and np.isfinite(c[-1, k[p]]):
                        W[s][k[p]] = x * c[-1, k[p]] / 1e4
        with self.c:
            self._invata(zi, sim, c)
            U, ok, vol, _ = UN.o_zi(o, h, l, c, u, W, k["PF_XBTUSD"], varsta); P = self.S["praguri"].astype(float); lg, sc = (MO.trepte(U, s, P) @ self.co for s in (1, -1)); refuz = A.refuzuri if ales else {}
            self.c.executemany("INSERT OR REPLACE INTO cazuri VALUES (?,?,?,?,?,?,?,?,?,?,?)", [(zi, s, U[i].tobytes(), float(c[-1, i]), float(vol[i]), float(lg[i]), float(sc[i]), None, None, (refuz.get(s) or None) and str(refuz[s])[:120], None) for s, i in k.items() if ok[i]])
            self.scor = {s: (float(lg[i]), float(sc[i])) for s, i in k.items() if ok[i]}; self._hartie(zi, k, c, u, A if ales else None); self._pune("ultima", zi)
            b = io.BytesIO(); np.savez(b, XX=self.XX, Xy=self.Xy); self._pune("model", b.getvalue()); self._pune("hartie", json.dumps(self.hartie))
        self.conturile(zi); return True

    def _invata(self, zi, sim, c):
        """Tranzacțiile ale căror 7 zile s-au încheiat: ce au adus, cât de bine le-a ordonat și lecția. Lansate sau nu, contează la fel."""
        for (z,) in self.c.execute("SELECT DISTINCT zi FROM cazuri WHERE misc IS NULL AND zi <= ? AND zi > ? ORDER BY zi", (zi - H, zi - UN.ZILE + H)).fetchall():
            R = self.c.execute("SELECT piata, unghiuri, pret, vol, lung FROM cazuri WHERE zi=? ORDER BY piata", (z,)).fetchall(); k = {s: i for i, s in enumerate(sim)}; m = np.full(len(R), np.nan); a = UN.ZILE - (zi - z)
            for n, (s, _, pret, _, _) in enumerate(R):
                if s in k:
                    x = c[a:a + H, k[s]]; x = x[np.isfinite(x)]; m[n] = x[-1] / pret - 1 if len(x) and pret else np.nan      # un contract scos între timp se socotește la ultimul lui preț
            U = np.stack([np.frombuffer(r[1], np.float32) for r in R]).astype(float); f = np.isfinite(m)
            if f.sum() < 8:
                continue
            U, v = U[f], np.array([r[3] for r in R])[f]; y = MO.rezultate(m[f], v); P = self.S["praguri"].astype(float)
            for s, q in zip((1, -1), y):
                X = MO.trepte(U, s, P); self.XX += X.T @ X; self.Xy += X.T @ q
            self.c.executemany("UPDATE cazuri SET misc=? WHERE zi=? AND piata=?", [(float(x), z, R[i][0]) for i, x in enumerate(m) if np.isfinite(x)])
            self.c.execute("INSERT INTO zile (zi, n, ordine, cincimi) VALUES (?,?,?,?) ON CONFLICT(zi) DO UPDATE SET n=excluded.n, ordine=excluded.ordine, cincimi=excluded.cincimi", (z, int(f.sum()), _n(MO.ordine(np.array([r[4] for r in R])[f], y[0]), 6), MO.cincimi(U, m[f]).astype(np.float32).tobytes()))
            self.co = MO.rezolva(self.XX, self.Xy)

    def _hartie(self, zi, k, c, u, A):
        """Contul prudent pe hârtie, de două ori: cum e și cu mărimile date de analist. Numai așa se vede dacă părerea lui aduce bani, nu numai dacă ordonează bine."""
        from ..minim import se_muta, tinte
        z0, r = self.hartie["zi"], {s: c[-1, i] / c[-2, i] - 1 for s, i in k.items() if np.isfinite(c[-1, i]) and np.isfinite(c[-2, i])}; net = {}
        T = {}
        if A is not None:
            for x, a in A.scala.items():
                for s, q in A.umbra.get(x, {"u": {}})["u"].items():
                    if s in k and np.isfinite(c[-1, k[s]]):
                        T[s] = T.get(s, 0.) + a * q * float(c[-1, k[s]])
        lim = {s: .01 * float(np.nan_to_num(np.nanmean(u[-30:, i]))) for s, i in k.items()} if T else {}
        for e in ("fara", "cu"):
            H_ = {s: x * (1 + r.get(s, 0.)) for s, x in self.hartie[e].items()} if z0 is not None else {}; castig = sum(x * r.get(s, 0.) for s, x in self.hartie[e].items()) if z0 is not None else 0.
            if T:
                F = MO.factori(T, self.scor, MO.EXAMEN["tarie"]) if e == "cu" else {}; W = tinte({s: x * F.get(s, 1.) for s, x in T.items()}, H_, lim); N = {s: W.get(s, 0.) if se_muta(W.get(s, 0.), H_.get(s, 0.)) else H_.get(s, 0.) for s in set(W) | set(H_)}; N = {s: x for s, x in N.items() if x}
                castig -= COST * sum(abs(N.get(s, 0.) - H_.get(s, 0.)) for s in set(N) | set(H_)); H_ = N
            net[e], self.hartie[e] = castig, {s: round(x, 4) for s, x in H_.items()}
        if z0 is not None:
            self.c.execute("INSERT INTO zile (zi, fara, cu) VALUES (?,?,?) ON CONFLICT(zi) DO UPDATE SET fara=excluded.fara, cu=excluded.cu", (zi, net["fara"], net["cu"]))
        self.hartie["zi"] = zi

    def conturile(self, zi):
        """Ce țin acum conturile din tranzacțiile zilei: cea mai mare sumă văzută în ziua aceea"""
        P, C = {}, {}
        for x in _json(self.date / "cont_ai" / "stare.json").get("pozitii") or ():
            if x.get("simbol") and x.get("valoare_usd"):
                P[x["simbol"]] = x["valoare_usd"] * (1 if x.get("sens") == "LONG" else -1)
        for x in _json(self.date / "curajos" / "stare.json").get("pozitii") or ():
            if x.get("piata") and x.get("usd"):
                C[x["piata"]] = C.get(x["piata"], 0.) + x["usd"] * (1 if x.get("sens") == "LONG" else -1)
        with self.c:
            for col, T in (("prudent", P), ("curajos", C)):
                self.c.executemany(f"UPDATE cazuri SET {col}=? WHERE zi=? AND piata=? AND ({col} IS NULL OR ABS({col})<?)", [(round(x, 2), zi, s, abs(x)) for s, x in T.items()])

    # ---------- ce spune ----------
    def examenul(self) -> dict:
        R = self.c.execute("SELECT zi, ordine, cu - fara FROM zile ORDER BY zi").fetchall(); o = [(z, x) for z, x, _ in R if x is not None]; b = [(z, x) for z, _, x in R if x is not None]; E = MO.EXAMEN
        to, tb = (MO.t_saptamani([z for z, _ in L], [x for _, x in L]) if L else None for L in (o, b))
        return {"zile": len(o), "cer": E["zile"], "ordine": _n(np.mean([x for _, x in o]), 4) if o else None, "t": _n(to), "bani_usd": _n(sum(x for _, x in b)) if b else None, "t_bani": _n(tb), "dovedit": bool(len(o) >= E["zile"] and to is not None and to >= E["t_ordine"] and tb is not None and tb >= E["t_bani"])}

    def concluzii(self) -> list:
        """Ce a văzut că ține: pentru fiecare unghi, câte la sută din piețele cele mai de sus și cele mai de jos au bătut mijlocul zilei, pe tot trecutul și în ultimul an"""
        S = self.S; z = list(S["zile"]); C = list(S["ci"].astype(float))
        for a, b in self.c.execute("SELECT zi, cincimi FROM zile WHERE cincimi IS NOT NULL ORDER BY zi"):
            z.append(a); C.append(np.frombuffer(b, np.float32).reshape(2, MO.NU).astype(float))
        z, C = np.array(z), np.stack(C); an = z > z.max() - 365; o = []
        for j, (k, _, cine) in enumerate(UN.UNGHIURI):
            d = C[:, 0, j] - C[:, 1, j]; t, ta = MO.t_saptamani(z, d), MO.t_saptamani(z[an], d[an]); t, ta = t or 0., ta or 0.; dif = float(np.nanmean(d)); la_fel = ta * t > 0
            o.append({"cheie": k, "cine": cine, "sus": _n(np.nanmean(C[:, 0, j]), 1), "jos": _n(np.nanmean(C[:, 1, j]), 1), "t": _n(t, 1), "t_an": _n(ta, 1), "bine": dif > 0, "stare": "ține" if abs(t) >= 3 and la_fel and abs(ta) >= 1.5 else "slăbit" if abs(t) >= 3 else "nesigur" if abs(t) >= 2 else "nimic"})
        return sorted(o, key=lambda x: ({"ține": 0, "slăbit": 1, "nesigur": 2, "nimic": 3}[x["stare"]], -abs(x["t"])))

    def lansate(self) -> dict:
        """Media rezultatelor la 7 zile, în %, după costuri: ce au ținut conturile și ce s-a studiat fără să fie lansat (în sensul în care credea mai mult analistul). Numai pe viu."""
        o = {}
        for cine, unde, semn in (("prudent", "prudent IS NOT NULL", "SIGN(prudent)"), ("curajos", "curajos IS NOT NULL", "SIGN(curajos)"), ("nelansate", "prudent IS NULL AND curajos IS NULL", "CASE WHEN lung >= scurt THEN 1 ELSE -1 END")):
            semn = semn.replace("SIGN(prudent)", "(CASE WHEN prudent > 0 THEN 1 ELSE -1 END)").replace("SIGN(curajos)", "(CASE WHEN curajos > 0 THEN 1 ELSE -1 END)")
            n, m = self.c.execute(f"SELECT COUNT(*), AVG(100.0 * ({semn} * misc) - ?) FROM cazuri WHERE misc IS NOT NULL AND {unde}", (200 * COST,)).fetchone(); o[cine] = [n, _n(m)]
        return o

    def stare(self, acum) -> dict:
        ultima = self._ia("ultima"); f = self.S["fapte"]; n, inc = self.c.execute("SELECT COUNT(*), COUNT(misc) FROM cazuri").fetchone(); azi = self.c.execute("SELECT piata, lung, scurt, prudent, curajos FROM cazuri WHERE zi=?", (ultima,)).fetchall() if ultima is not None else []
        x = [r for r in azi if r[1] is not None]; m = np.array([r[1] - r[2] for r in x]) if x else np.zeros(0); i = np.argsort(-m) if len(m) else []
        pareri = [{"piata": x[q][0], "sens": s, "prudent": x[q][3], "curajos": x[q][4]} for s, L in (("LONG", list(i[:5])), ("SHORT", list(i[::-1][:5]))) for q in L] if len(m) >= 10 else []
        return {"versiune": 1, "acum": int(acum), "zi": ultima, "studiate": f["cazuri"] + 2 * n, "invatate": f["cazuri"] + 2 * inc, "pe_viu": 2 * n, "pe_viu_incheiate": 2 * inc, "azi": 2 * len(azi), "de_la": f["de_la"] * ZI, "unghiuri": MO.NU, "piete": f["piete"],
                "concluzii": self.concluzii(), "examen": {"trecut": f["examen"], "viu": self.examenul(), "regula": MO.EXAMEN}, "lansate": {"trecut": {"lansate": f["lansate"], "studiate": f["studiate"]}, "viu": self.lansate()}, "pareri": pareri}

    # ---------- ceasul ----------
    def minut(self, acum):
        """Chemat des; face ceva numai când e de făcut. Întoarce True dacă a scris."""
        if acum < self.urm:
            return False
        self.urm = acum + 300; zi, ultima = int(acum // ZI), self._ia("ultima")
        if ultima is not None and ultima >= zi:
            self.conturile(zi); self.urm = acum + 900; _scrie(self.rad / "stare.json", self.stare(acum)); return True
        ales = (_json(self.date / "cont_ai" / "stare.json").get("decizia") or {}).get("la")
        if not (ales and ales // 1000 // ZI == zi) and acum % ZI < 7 * 3600:      # întâi alege contul prudent (după 00:16 UTC): de la el vin lumânările zilei și ce vor sursele. Dacă azi nu mai alege, se lucrează fără el
            return False
        for z in range(max(ultima + 1, zi - UN.ZILE + 2 * H) if ultima is not None else zi, zi + 1):      # zilele cât a stat aplicația oprită se recuperează
            if not self.zi(z) and z == zi:
                return False
        E = self.examenul(); _scrie(self.rad / "scoruri.json", {"zi": self._ia("ultima"), "la": int(acum), "dovedit": E["dovedit"], "scor": {s: [round(a, 5), round(b, 5)] for s, (a, b) in getattr(self, "scor", {}).items()}})
        _scrie(self.rad / "stare.json", self.stare(acum)); return True

    def inchide(self):
        self.c.close()


def scoruri(date, zi) -> dict:
    """{piața: (LONG, SHORT)} pentru mărimile conturilor: numai după examenul trecut și numai părerile de azi sau de ieri. Altfel {}: contul lucrează ca fără el."""
    d = _json(Path(date) / "analist" / "scoruri.json")
    if d.get("dovedit") is not True or not isinstance(d.get("zi"), int) or not 0 <= zi - d["zi"] <= 1:
        return {}
    return {s: (float(a), float(b)) for s, (a, b) in d["scor"].items()}
