"""Elevul lui Claude: o rețea mică, a noastră, care învață din notele pe care Claude le dă piețelor, ca încetul cu încetul să facă singură.

O lecție: la fiecare gândire, Claude dă note piețelor din tabel, de la −3 (cade în următoarele 24 de ore) la +3 (urcă). Elevul a răspuns deja, din aceleași cifre, înainte să vadă notele: acesta e examenul lui, la fiecare
lecție. Abia apoi învață din ele. După 4 și după 24 de ore, prețul spune cine a avut dreptate: Claude, elevul sau banul aruncat.

Treptele sunt scrise dinainte și se schimbă singure, numai din examene: ascultă, răspunde la tablă, lucrează pe hârtie, primește bani, lucrează singur. Când examenele nu mai ies, coboară.
Elevul vede numai cifrele din tabel, nu și știrile; pe acelea le citește Claude. În aplicație, numpy se cere abia când e nevoie de el. Prețurile vin din tabelul contului curajos; ce lipsește rămâne gol."""
from __future__ import annotations

import hashlib
import json
import math
import re
import threading
from pathlib import Path

from ..curajos import claude_limite as LIM
from . import trader
from .unelte import ORA, ZI, cate, citeste_json, durata, inceputul_zilei, nr, ora, ro, scurt

SCHEMA = """
CREATE TABLE IF NOT EXISTS elev_note (t REAL NOT NULL, piata TEXT NOT NULL, nota REAL, spus REAL, x TEXT NOT NULL, pret REAL NOT NULL, misca REAL NOT NULL, dupa_4h REAL, dupa_24h REAL, stare INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (t, piata));
CREATE INDEX IF NOT EXISTS elev_note_stare ON elev_note (stare, t);
CREATE TABLE IF NOT EXISTS elev_hartie (id INTEGER PRIMARY KEY, t REAL NOT NULL, piata TEXT NOT NULL, sens INTEGER NOT NULL, usd REAL NOT NULL, pret REAL NOT NULL, stop_pct REAL NOT NULL, tinta_pct REAL NOT NULL, pana REAL NOT NULL,
  cost_pct REAL NOT NULL, nota REAL NOT NULL, martor INTEGER NOT NULL, inchis REAL, net REAL, iesire TEXT, martor_inchis REAL, martor_net REAL, bani INTEGER NOT NULL DEFAULT 0);
"""
NOTA_MAX, CERUTE = 3, 25                                     # notele merg de la −3 la +3; câte piețe cel puțin la o lecție
CLASE = ("actiuni", "indici", "marfuri", "monede", "valute")
NUME = ("ultima oră", "24 de ore", "7 zile", "Bitcoin în 24 de ore", "Bitcoin în 7 zile", "față de Bitcoin, 24 de ore", "față de Bitcoin, 7 zile", "față de clasa ei, 24 de ore", "clasa ei, 24 de ore", "clasa ei, 7 zile",
        "finanțarea", "volumul", "cât de tare se mișcă", "direcția", "straturile, 4 ore", "straturile, o zi", "geometria", *CLASE)
TREPTE = ("Ascultă", "Răspunde la tablă", "Lucrează pe hârtie", "Primește bani", "Lucrează singur")
LECTII_MIN, NOTE_MIN = 5, 150                                # treapta 1 → 2
EXAMEN_NOTE, EXAMEN_MIN, LA_FEL, LEGATURA = 300, 60, .60, .35      # 2 → 3: din ultimele 300 de note, cel puțin 60 cu părere; de câte ori aceeași parte; cât merg împreună notele
HARTIE_N, HARTIE_ZILE, HARTIE_DIN, HARTIE_T = 40, 7, 60 * ZI, 1.3      # 3 → 4: tranzacții pe hârtie încheiate, și ale lui, și ale martorului; din câte zile; din ce trecut; cât de sigur bate martorul (fără nicio pricepere, trece cam unul din zece)
SINGUR_N, SINGUR_ZILE, SINGUR_T = 100, 30, 2.0               # 4 → 5
SIGUR, DESCHISE, DESCHISE_BANI, ACEEASI_S, INTRE_S = 1.5, 6, 2, 12 * ORA, ORA      # nota de la care intră; câte deodată, pe hârtie și cu bani; pauza pe aceeași piață; pauza între intrări
STOP_ORI, TINTA_ORI, ORIZONT = .8, 1.5, 24 * ORA             # stopul față de mișcarea obișnuită pe zi; ținta față de stop
COST_PCT = .10                                               # comisioanele dus-întors, în %; spreadul se adaugă
PAS_S, SPUNE_S, TARZIU, TINE = 60, 900, 2 * ORA, 6000        # cât de des se uită; cât de des se răsgândește; cât poate întârzia un rezultat; din câte note învață

_t = lambda v, m: max(-m, min(m, v))


def trasaturi(data, t) -> dict:
    """{piața: {x, pret, misca, spread, poate}}: aceleași cifre pe care le vede Claude în tabel, fiecare măsurată cu mișcarea obișnuită a pieței ei."""
    P = trader.tabelul(data, t) or {}
    if not P:
        return {}
    M, par, geo = trader.din_bare(data, t), trader.parerile(data, t), geometria(data, t)
    R = {}
    for pf, x in P.items():
        m, pret = M.get(pf) or (None, None, None), nr(x.get("pret"))
        if not pret or pret <= 0 or m[0] is None or m[1] is None or not m[2]:
            continue
        u = max(m[2], .2)
        R[pf] = [_t((nr(x.get("h1_pct")) or 0) * 4.9 / u, 4) / 2, _t(m[0] / u, 4) / 2, _t(m[1] / (2.65 * u), 4) / 2, u, x, pret, m]
    b = R.get("PF_XBTUSD") or [0, 0, 0]
    G = {c: [v for pf, v in R.items() if v[4].get("clasa") == c] for c in CLASE}
    med = {c: [sum(v[k] for v in L) / len(L) if L else 0.0 for k in (1, 2)] for c, L in G.items()}
    o = {}
    for pf, (h, z, s, u, x, pret, m) in R.items():
        c = x.get("clasa") if x.get("clasa") in CLASE else "monede"
        v, dr, (a, zi) = nr(x.get("volum_usd")) or 0, nr(x.get("directia_usd")) or 0, par.get(pf) or (None, None)
        val = [h, z, s, b[1], b[2], z - b[1], s - b[2], z - med[c][0], med[c][0], med[c][1], _t((nr(x.get("finantare_zi_pct")) or 0) / .1, 3) / 2, _t((math.log10(max(v, 1e4)) - 7) / 1.5, 2), _t(math.log(u / 3), 2),
               (dr > 0) - (dr < 0), _t((a or 0) / 20, 2), _t((zi or 0) / 50, 2), _t(geo.get(pf, 0.0), 1.5), *(1.0 if c == k else 0.0 for k in CLASE)]
        o[pf] = {"x": [round(float(y), 3) for y in val], "pret": pret, "misca": u, "spread": nr(x.get("spread_pb")) or 0.0, "poate": bool(x.get("se_poate")), "clasa": c, "finantare": nr(x.get("finantare_zi_pct")) or 0.0}
    return o


def geometria(data, t) -> dict:
    """{piața: −1…+1} din figurile proaspete ale creierului geometric; gol cât timp el nu merge."""
    d = citeste_json(Path(data) / "geometrie" / "stare.json") or {}
    la, S = nr(d.get("scris_la")), d.get("semne")
    return {k: float(v) for k, v in S.items() if nr(v) is not None} if la is not None and -120 <= t - la <= 3 * ORA and isinstance(S, dict) else {}


def citeste_note(text, P) -> dict:
    """„BTC +1; NVDA -2; GOLD 0” → {piața: nota}. Ce nu e în tabel sau nu e notă se sare."""
    o = {}
    for m in re.finditer(r"([A-Za-z0-9_&.]{1,24})\s*[:=]?\s*([+\-−–]?)\s*(\d(?:[.,]\d+)?)(?![\d%])", text if isinstance(text, str) else ""):
        pf, v = trader.piata(m[1], P), float(m[3].replace(",", "."))
        if pf and v <= NOTA_MAX:
            o[pf] = -v if m[2] in ("-", "−", "–") else v
    return o


def antreneaza(X, y, w, seminte=5, pasi=260):
    """Cinci rețele mici (16 și 8 neuroni), fiecare pornită din alt loc; răspunsul e media lor."""
    import numpy as np
    X, y, w = np.asarray(X, "f8"), np.asarray(y, "f8") / NOTA_MAX, np.asarray(w, "f8")
    w, R = w / w.sum(), []
    for s in range(seminte):
        g = np.random.default_rng(1000 + s)
        P = [g.normal(0, (2 / (a + b)) ** .5, (a, b)) if b else np.zeros(a) for a, b in ((X.shape[1], 16), (16, 0), (16, 8), (8, 0), (8, 1), (1, 0))]
        m, v = [np.zeros_like(p) for p in P], [np.zeros_like(p) for p in P]
        for k in range(1, pasi + 1):
            a = np.tanh(X @ P[0] + P[1])
            b = np.tanh(a @ P[2] + P[3])
            o = np.tanh((b @ P[4] + P[5])[:, 0])
            d3 = (2 * w * (o - y) * (1 - o * o))[:, None]
            d2 = d3 @ P[4].T * (1 - b * b)
            d1 = d2 @ P[2].T * (1 - a * a)
            D = [X.T @ d1, d1.sum(0), a.T @ d2, d2.sum(0), b.T @ d3, d3.sum(0)]
            for i, q in enumerate(D):
                q = q + (2e-4 * P[i] if P[i].ndim == 2 else 0)
                m[i] = .9 * m[i] + .1 * q
                v[i] = .999 * v[i] + .001 * q * q
                P[i] = P[i] - .02 * (m[i] / (1 - .9 ** k)) / (np.sqrt(v[i] / (1 - .999 ** k)) + 1e-9)
        R.append(P)
    return R


def raspunde(retele, X) -> list[float]:
    """Notele elevului, între −3 și +3."""
    import numpy as np
    X = np.asarray(X, "f8")
    o = [np.tanh((np.tanh(np.tanh(X @ P[0] + P[1]) @ P[2] + P[3]) @ P[4] + P[5])[:, 0]) for P in retele]
    return [round(float(v), 2) for v in NOTA_MAX * np.mean(o, 0)]


# ---------- examenele ----------
def potrivire(L) -> dict:
    """Cât seamănă răspunsurile elevului cu notele lui Claude: {n, la_fel, leg}. La fel = de aceeași parte, unde Claude a dat cel puțin 1."""
    Q = [(r["nota"], r["spus"]) for r in L if r["nota"] is not None and r["spus"] is not None]
    T = [(a, b) for a, b in Q if abs(a) >= 1]
    leg = None
    if len(Q) >= 3:
        ma, mb = (sum(x) / len(Q) for x in zip(*Q))
        sa, sb = sum((a - ma) ** 2 for a, _ in Q), sum((b - mb) ** 2 for _, b in Q)
        leg = sum((a - ma) * (b - mb) for a, b in Q) / math.sqrt(sa * sb) if sa > 0 and sb > 0 else 0.0
    return {"n": len(T), "la_fel": sum(a * b > 0 for a, b in T) / len(T) if T else None, "leg": leg}


def dreptate(L, cine, prag=1.0) -> dict:
    """Unde a avut o părere, de câte ori a mers prețul în partea ei în 24 de ore și cât, în medie, în %."""
    R = [(1 if r[cine] > 0 else -1) * r["dupa_24h"] for r in L if r[cine] is not None and abs(r[cine]) >= prag and r["dupa_24h"] is not None]
    return {"n": len(R), "pct": round(100 * sum(x > 0 for x in R) / len(R), 1) if R else None, "medie_pct": round(sum(R) / len(R), 3) if R else None}


class Elev:
    """Tot ce ține de elev, într-un loc. Metodele nu aruncă în afară decât erori de bază de date; Dirijorul le prinde."""

    def __init__(self, B, data, jurnal=lambda m: None):
        self.B, self.data, self.jurnal, self.lacat = B, Path(data), jurnal, threading.RLock()
        with B.lacat:
            B.c.executescript(SCHEMA)
            if "fin_pct" not in [r[1] for r in B.c.execute("PRAGMA table_info(elev_hartie)")]:
                B.c.execute("ALTER TABLE elev_hartie ADD COLUMN fin_pct REAL")      # finanțarea pe 24 de ore, % (+ = plătește LONG); gol la cele dinainte, unde era în cost
        self.retele, self.banca, self.acum, self.pas_la, self.spus_la, self.pe_ecran, self.de_scris = None, None, {}, 0.0, 0.0, None, False

    # ---------- lecția ----------
    def invata(self, t=None) -> int:
        """Învață din nou, din toate notele păstrate (cele noi cântăresc mai mult). Întoarce din câte."""
        L = self.B.randuri("SELECT t, nota, x FROM elev_note WHERE nota IS NOT NULL ORDER BY t DESC LIMIT ?", TINE)
        L = [(r["t"], r["nota"], json.loads(r["x"])) for r in L]
        L = [r for r in L if len(r[2]) == len(NUME)]
        if len(L) < 20:
            return 0
        ult = L[0][0]
        R = antreneaza([r[2] for r in L], [r[1] for r in L], [(.5 + abs(r[1])) * .5 ** ((ult - r[0]) / (30 * ZI)) for r in L])
        with self.lacat:
            self.retele = R
        return len(L)

    def intreaba(self, t) -> dict:
        """Înainte ca Claude să răspundă: cifrele din tabel și ce ar zice elevul."""
        T = trasaturi(self.data, t)
        if T and self.retele is None:
            self.invata()
        s = raspunde(self.retele, [v["x"] for v in T.values()]) if T and self.retele else [None] * len(T)
        self.banca = {"t": t, "T": T, "spus": dict(zip(T, s))}
        return self.banca

    def lectia(self, text, t) -> str | None:
        """Notele din răspunsul lui Claude: întâi examenul (ce spusese elevul), apoi învățătura. Întoarce o frază pentru jurnal."""
        b, self.banca = self.banca, None
        if not b or not b["T"] or t - b["t"] > ORA:
            return None
        N = citeste_note(text, b["T"])
        if not N:
            return None
        with self.B:
            for pf, n in N.items():
                v = b["T"][pf]
                self.B.pune("INSERT OR REPLACE INTO elev_note (t, piata, nota, spus, x, pret, misca) VALUES (?,?,?,?,?,?,?)", b["t"], pf, n, b["spus"].get(pf), json.dumps(v["x"]), v["pret"], v["misca"])
        e = potrivire([{"nota": n, "spus": b["spus"].get(pf)} for pf, n in N.items()])
        self.invata()
        self.spus_la = 0.0
        self.pe_ecran = None
        return f"lecția elevului: {cate(len(N), 'o notă', 'note')}" + (f", la fel ca Claude {round(100 * e['la_fel'])} din 100" if e["la_fel"] is not None else "")

    # ---------- treptele ----------
    def hartia(self, t, zile=HARTIE_DIN) -> dict:
        L = self.B.randuri("SELECT * FROM elev_hartie WHERE net IS NOT NULL AND martor_net IS NOT NULL AND inchis>=? ORDER BY MAX(inchis, martor_inchis)", t - zile)      # o tranzacție al cărei martor e încă deschis nu se numără
        v = [r["net"] for r in L]
        cat = lambda v: (lambda med, ab: med / ab * math.sqrt(len(v)) if ab > 0 else 0.0)(sum(v) / len(v), math.sqrt(sum((x - sum(v) / len(v)) ** 2 for x in v) / (len(v) - 1))) if len(v) > 1 else 0.0
        med = sum(v) / len(v) if v else 0.0
        ab = math.sqrt(sum((x - med) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else 0.0
        return {"n": len(L), "plus": sum(x > 0 for x in v), "net": round(sum(v), 2), "t_martor": round(cat([r["net"] - r["martor_net"] for r in L]), 2), "martor": round(sum(r["martor_net"] or 0 for r in L), 2), "zile": round((L[-1]["inchis"] - L[0]["t"]) / ZI, 1) if L else 0.0, "t": med / ab * math.sqrt(len(v)) if ab > 0 else 0.0}

    def treapta(self, t) -> tuple[int, str]:
        """(treapta 1–5, ce mai lipsește până la următoarea)."""
        q = self.B.rand("SELECT COUNT(*) AS n, COUNT(DISTINCT t) AS l FROM elev_note WHERE nota IS NOT NULL")
        if q["l"] < LECTII_MIN or q["n"] < NOTE_MIN:
            lipsa = [y for y in (cate(LECTII_MIN - q["l"], "o lecție", "lecții") if q["l"] < LECTII_MIN else "", cate(NOTE_MIN - q["n"], "o notă", "note") if q["n"] < NOTE_MIN else "") if y]
            return 1, "Mai are de ascultat " + " și ".join(lipsa) + "."
        e = potrivire(self.B.randuri("SELECT nota, spus FROM elev_note WHERE nota IS NOT NULL AND spus IS NOT NULL ORDER BY t DESC, piata LIMIT ?", EXAMEN_NOTE))
        if e["n"] < EXAMEN_MIN or e["la_fel"] < LA_FEL or (e["leg"] or 0) < LEGATURA:
            return 2, (f"Trece mai sus când răspunde la fel ca Claude la cel puțin {round(100 * LA_FEL)} din 100" + (f"; acum e la {round(100 * e['la_fel'])}." if e["la_fel"] is not None else "."))
        h = self.hartia(t)
        if h["n"] < HARTIE_N or h["zile"] < HARTIE_ZILE or h["net"] <= 0 or h["net"] <= h["martor"] or h["t_martor"] < HARTIE_T:
            return 3, f"Primește bani după {HARTIE_N} de tranzacții pe hârtie, din cel puțin {HARTIE_ZILE} zile, cu câștig și mai bune decât la noroc; are {h['n']}."
        if h["n"] < SINGUR_N or h["zile"] < SINGUR_ZILE or h["t"] < SINGUR_T:
            return 4, f"Lucrează singur după {SINGUR_N} de tranzacții și {SINGUR_ZILE} de zile cu un câștig care nu mai poate fi noroc; are {h['n']}."
        return 5, "Hotărăște singur între gândirile lui Claude; Claude îl verifică la fiecare lecție."

    # ---------- viața de zi cu zi ----------
    def pas(self, t) -> bool:
        """Chemat des; lucrează cel mult o dată pe minut. True = s-a schimbat ceva pe ecran."""
        if 0 <= t - self.pas_la < PAS_S:
            return False
        self.pas_la = t
        P = trader.tabelul(self.data, t) or {}
        if not P:
            return False
        pret = {pf: p for pf, x in P.items() if (p := nr(x.get("pret"))) and p > 0}
        s = self._scadente(pret, t) + self._pe_hartie(pret, t)
        if t - self.spus_la >= SPUNE_S or t < self.spus_la:
            T = trasaturi(self.data, t)
            if T and self.retele is None:
                self.invata()
            if T:
                self.spus_la = t
                self.acum = {pf: {"nota": n, **{k: T[pf][k] for k in ("pret", "misca", "spread", "poate", "clasa", "finantare")}} for pf, n in zip(T, raspunde(self.retele, [v["x"] for v in T.values()]))} if self.retele else {}
                self._intra(t)
                s += 1
        if s:
            self.pe_ecran = None
        return bool(s)

    def _scadente(self, pret, t) -> int:
        """Ce s-a întâmplat după 4 și după 24 de ore; un rezultat pierdut (aplicația oprită) rămâne gol."""
        n = 0
        with self.B:
            for st, ore, col in ((0, 4, "dupa_4h"), (1, 24, "dupa_24h")):
                for r in self.B.randuri("SELECT t, piata, pret FROM elev_note WHERE stare=? AND t<=? LIMIT 400", st, t - ore * ORA):
                    p = pret.get(r["piata"]) if t - r["t"] - ore * ORA <= TARZIU else None
                    if p is None and t - r["t"] - ore * ORA <= TARZIU:
                        continue
                    self.B.pune(f"UPDATE elev_note SET {col}=?, stare=? WHERE t=? AND piata=?", round(100 * (p / r["pret"] - 1), 4) if p else None, st + 1, r["t"], r["piata"])
                    n += 1
        return n

    def _pe_hartie(self, pret, t) -> int:
        """Stopul, ținta și termenul tranzacțiilor pe hârtie, ale lui și ale martorului (aceeași tranzacție, cu sensul tras la sorți)."""
        n = 0
        for r in self.B.randuri("SELECT * FROM elev_hartie WHERE net IS NULL OR martor_net IS NULL"):
            p = pret.get(r["piata"])
            if p is None and t < r["pana"] + TARZIU:
                continue
            for sens, col in ((r["sens"], ""), (r["martor"], "martor_")):
                if r[col + "net"] is not None:
                    continue
                m = 100 * sens * (p / r["pret"] - 1) if p else 0.0
                ce = "stop" if m <= -r["stop_pct"] else "tinta" if m >= r["tinta_pct"] else "orizont" if t >= r["pana"] else None
                if ce:
                    fin = sens * r["fin_pct"] * min(max(t - r["t"], 0), ORIZONT) / (24 * ORA) if r["fin_pct"] is not None else 0.0      # cât a ținut fiecare, pe sensul lui: poate și primi
                    net = round(r["usd"] * (m - r["cost_pct"] - fin) / 100, 2)
                    self.B.pune(f"UPDATE elev_hartie SET {col}inchis=?, {col}net=?" + ("" if col else ", iesire='" + ce + "'") + " WHERE id=?", t, net, r["id"])
                    n += 1
        return n

    def _intra(self, t):
        """De la treapta a treia: cel mult o intrare pe oră, unde e cel mai sigur. De la a patra, primele două merg și în contul curajos, cu cea mai mică sumă."""
        tr = self.treapta(t)[0]
        if tr < 3 or t - (self.B.una("SELECT MAX(t) FROM elev_hartie") or 0) < INTRE_S or (self.B.una("SELECT COUNT(*) FROM elev_hartie WHERE net IS NULL") or 0) >= DESCHISE:
            return
        oprite = {r["piata"] for r in self.B.randuri("SELECT piata FROM elev_hartie WHERE net IS NULL OR t>=?", t - ACEEASI_S)}
        L = sorted(((abs(v["nota"]), pf) for pf, v in self.acum.items() if v["poate"] and v["spread"] <= LIM.SPREAD_MAX_PB and v["clasa"] != "valute" and pf not in oprite), reverse=True)
        if not L or L[0][0] < SIGUR:
            return
        pf, v = L[0][1], self.acum[L[0][1]]
        sens, stop = 1 if v["nota"] > 0 else -1, round(_t(max(STOP_ORI * v["misca"], LIM.STOP_MIN), LIM.STOP_MAX), 2)
        tinta, usd = round(TINTA_ORI * stop, 2), float(LIM.USD_MIN)
        bani = tr >= 4 and (self.B.una("SELECT COUNT(*) FROM elev_hartie WHERE net IS NULL AND bani=1") or 0) < DESCHISE_BANI
        martor = 1 if hashlib.sha256(f"{pf}{int(t)}".encode()).digest()[0] & 1 else -1
        cost = COST_PCT + v["spread"] / 100
        with self.B:
            id_ = self.B.pune("INSERT INTO elev_hartie (fin_pct, t, piata, sens, usd, pret, stop_pct, tinta_pct, pana, cost_pct, nota, martor, bani) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", v["finantare"], t, pf, sens, usd, v["pret"], stop, tinta, t + ORIZONT, round(cost, 4), v["nota"], martor, int(bani))
            if bani:
                S = self.B.ia("tranzactii")
                S = S if isinstance(S, dict) else {}
                o = {"id": f"elev-{id_}", "t": round(t, 1), "piata": pf, "sens": "LONG" if sens > 0 else "SHORT", "usd": usd, "stop_pct": stop, "tinta_pct": tinta, "orizont_ore": 24, "incredere": .55, "motiv": f"Elevul, singur: nota {ro(v['nota'], 1, True)}, învățată din notele lui Claude."}
                self.B.seteaza("tranzactii", {**S, "deschide": [*(S.get("deschide") or [])[-trader.PASTREAZA:], o]}, t=t)
                self.de_scris = True
        self.jurnal(f"elevul intră {'cu bani' if bani else 'pe hârtie'}: {scurt(pf)} {'LONG' if sens > 0 else 'SHORT'}, nota {ro(v['nota'], 1, True)}")

    # ---------- ce se vede ----------
    def capitol(self, t) -> str:
        """Două rânduri pentru raportul lui Claude: cum a mers lecția trecută și unde a greșit elevul."""
        u = self.B.una("SELECT MAX(t) FROM elev_note WHERE nota IS NOT NULL")
        if u is None:
            return "\n\n## Elevul tău\nÎncă nicio lecție: notele de acum sunt primele."
        L = self.B.randuri("SELECT * FROM elev_note WHERE t=?", u)
        e, tr = potrivire(L), self.treapta(t)
        G = sorted((r for r in L if r["spus"] is not None and r["nota"] is not None and abs(r["nota"] - r["spus"]) >= 1.5), key=lambda r: -abs(r["nota"] - r["spus"]))[:3]
        R = self.B.randuri("SELECT nota, spus, dupa_24h FROM elev_note WHERE dupa_24h IS NOT NULL ORDER BY t DESC LIMIT 2000")
        a, b = dreptate(R, "nota"), dreptate(R, "spus")
        return (f"\n\n## Elevul tău\nTreapta {tr[0]} din {len(TREPTE)}: {TREPTE[tr[0] - 1].lower()}. Lecția trecută, acum {durata(t - u)}: " + (f"la fel ca tine {round(100 * e['la_fel'])} din 100." if e["la_fel"] is not None else "încă nu răspundea.")
                + (" Cel mai departe de tine: " + ", ".join(f"{scurt(r['piata'])} (tu {ro(r['nota'], 0, True)}, el {ro(r['spus'], 1, True)})" for r in G) + "." if G else "")
                + (f" După 24 de ore, notele tale au nimerit partea de {ro(a['pct'], 0)} ori din 100 ({a['n']} note, în medie {ro(a['medie_pct'], 2, True)}%)" + (f", ale lui de {ro(b['pct'], 0)} ({b['n']})" if b["n"] else "") + "." if a["n"] else ""))

    def ecran(self, t) -> dict:
        """Pentru pagină; se reface numai când s-a schimbat ceva."""
        if self.pe_ecran is not None and 0 <= t - self.pe_ecran[0] < 300:
            return self.pe_ecran[1]
        B, tr = self.B, self.treapta(t)
        T = [r["t"] for r in B.randuri("SELECT DISTINCT t FROM elev_note WHERE nota IS NOT NULL ORDER BY t DESC LIMIT 40")]
        lectii = []
        for u in T[::-1]:
            e = potrivire(B.randuri("SELECT nota, spus FROM elev_note WHERE t=?", u))
            lectii.append({"t": int(u), "n": e["n"], "nota": round(10 * e["la_fel"], 1) if e["la_fel"] is not None else None})
        ult = B.randuri("SELECT piata, nota, spus, dupa_24h FROM elev_note WHERE t=? AND nota IS NOT NULL ORDER BY ABS(nota) DESC, piata", T[0]) if T else []
        D = B.randuri("SELECT nota, spus, dupa_24h FROM elev_note WHERE dupa_24h IS NOT NULL ORDER BY t DESC LIMIT 5000")
        q = B.rand("SELECT COUNT(*) AS n, COUNT(DISTINCT t) AS l FROM elev_note WHERE nota IS NOT NULL")
        top = sorted(((pf, v) for pf, v in self.acum.items() if v["poate"]), key=lambda k: -abs(k[1]["nota"]))[:8]
        h, pret = self.hartia(t), {pf: v["pret"] for pf, v in self.acum.items()}
        des = [{"piata": r["piata"], "sens": "LONG" if r["sens"] > 0 else "SHORT", "usd": r["usd"], "de_la": int(r["t"]), "pana_la": int(r["pana"]), "bani": bool(r["bani"]),
                "net": round(r["usd"] * (100 * r["sens"] * (pret[r["piata"]] / r["pret"] - 1) - r["cost_pct"]) / 100, 2) if r["piata"] in pret else None} for r in B.randuri("SELECT * FROM elev_hartie WHERE net IS NULL ORDER BY t DESC")]
        inch = [{"piata": r["piata"], "sens": "LONG" if r["sens"] > 0 else "SHORT", "usd": r["usd"], "net": r["net"], "iesire": r["iesire"], "inchisa_la": int(r["inchis"]), "martor": r["martor_net"], "bani": bool(r["bani"])}
                for r in B.randuri("SELECT * FROM elev_hartie WHERE net IS NOT NULL ORDER BY inchis DESC LIMIT 12")]
        z = nr((B.ia("lectie_refuzata") or {}).get("la")) or 0
        d = {"treapta": tr[0], "trepte": list(TREPTE), "text": tr[1] + (f" Azi nu mai are lecție: la {ora(z, t)} filtrul lui Claude nu a primit cererea. Mâine o cere din nou." if z >= inceputul_zilei(t) else ""), "lectii": q["l"], "note": q["n"], "istoric": lectii,
             "ultima": {"t": int(T[0]), "randuri": [{"piata": r["piata"], "claude": r["nota"], "elev": r["spus"], "dupa_24h": r["dupa_24h"]} for r in ult[:12]], "cate": len(ult)} if T else None,
             "dreptate": {"claude": dreptate(D, "nota"), "elev": dreptate(D, "spus")}, "acum": [{"piata": pf, "nota": v["nota"]} for pf, v in top], "spus_la": int(self.spus_la) or None,
             "hartie": {**{k: h[k] for k in ("n", "plus", "net", "martor", "zile")}, "deschise": des, "inchise": inch}}
        self.pe_ecran = (t, d)
        return d
