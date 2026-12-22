"""Încasarea finanțării, registrul v2 (mandatul „Tipare” 21.12, §2 și §4) — SIMULARE, nu trimite niciun ordin.

Înlocuiește registrul M42 (care nu a fost instalat): același tipar, dar cu contabilitate credibilă.
  * Un singur scriitor: firul pornit de motor (`Engine._porneste_studii_separate`, steagul FINANTARE_V2), cu închiriere în
    baza registrului (două procese nu scriu amândouă). Pagina numai citește (`rezumat`), fără efecte laterale.
  * PROSPECTIV: hotărârea graniței UTC D se scrie în registru la D (cel mult 15 minute după) și abia apoi se execută, la
    prima cotație orară de după scriere (bid pentru vânzare, ask pentru cumpărare; fără bid/ask: închiderea barei ±
    jumătate din spreadul median, marcată „aproximare”). Prima zi numărată începe la prima graniță UTC de după pornire;
    nimic retroactiv. O graniță ratată (aplicația oprită) se marchează „ratată”: pozițiile deja luate rămân urmărite,
    nimic nu se deschide sau închide cu întârziere.
  * Contabilitatea pe cantități: fiecare execuție, fiecare oră de finanțare și fiecare marcaj sunt evenimente; variația
    capitalului marcat = preț + finanțare − costuri, la cent, pe eveniment, zi și portofoliu. Pozițiile păstrate NU se
    reechilibrează gratuit (deriva ponderilor rămâne); expunerea brută se reduce numai peste 1× capitalul.
  * Finanțarea decontată: întâi rata ABSOLUTĂ oficială Kraken (`st_funding_oficial`, USD pe unitate pe oră), altfel rata
    relativă × prețul orei („aproximare”); semnalul folosește numai ratele publicate până la decizie.
  * Lipsuri: o zi fără marcaj pentru o poziție ținută, fără rata unei ore sau fără cotația execuției rămâne PROVIZORIE,
    cu motiv și acoperire — niciodată „randament zero”. Când datele sosesc, se adaugă o revizie (cu ora disponibilității).
  * Fără verdict automat: rezumatul arată rezultatul brut de cercetare și „avantaj nedovedit”; decizia o ia evaluarea
    pre-înregistrată, separat.

Strategiile (regulile fixate înainte de prima zi):
  A2       control: ordonare după finanțarea medie a zilei încheiate; SHORT în decila de sus, LONG în cea de jos; ieșire
           când instrumentul părăsește zona extremă de 30% în sensul său (regula de rang originală)
  zilnic   aceeași idee refăcută zilnic: SHORT primele 20%, LONG ultimele 20%
  numerar  martor fără poziții
v2-2 (mandatul rev. 2, programul 6; S3 §4): ipoteza P și ablațiile ei, cu GRANIȚA DE START PROPRIE (prima graniță UTC de după
instalarea lor; protocolul înghețat în f2_meta „protocol_P” înaintea primei observații); A2 / zilnic / numerar continuă neatinse.
  P              numai perpetue cu ≥ 20 de ore cu rată în fiecare dintre ultimele două zile încheiate; rangurile A2 de intrare /
                 ieșire pe ziua încheiată; intrare nouă numai dacă AMBELE zile au încasat în sensul ales, rata orei curente e
                 favorabilă și minimul celor două încasări zilnice (pb) > costul dus-întors realist (comision + alunecare +
                 spreadul median) + 5 pb; ieșire suplimentară la semnul nefavorabil al ratei curente; LONG = SHORT ca valoare
                 (câte 50% pe latură, egal între piețele laturii), brut ≤ 1×; o latură goală rămâne numerar (nu se forțează)
  P_fara_semn    fără condiția de persistență / semn (și fără ieșirea la semn)
  P_fara_cost    fără condiția de cost
  P_fara_echil   fără echilibrarea laturilor (pondere egală pe toate piețele alese)
  aleator_01…20  coșuri aleatoare echilibrate: același număr de piețe pe latură ca P, alese din aceleași piețe eligibile
                 (sămânța fixată), pozițiile ținute păstrate cât P păstrează numărul; 200 de martori în raportul de cercetare"""
from __future__ import annotations

import json
import math
import os
import sqlite3
import statistics
import threading
import time
from collections import defaultdict
from pathlib import Path

VERSIUNE = "finantare-v2-3"
ZI = 86_400_000
H = 3_600_000
CAPITAL = 10_000.0
COMISION = 0.0005                    # pe latură
ALUNECARE = 0.0003                   # pe latură
INTARZIERE_MAX_MS = 15 * 60_000      # hotărârea scrisă mai târziu de D + 15 min = „ratată”
LATENTA_MS = 60_000
ZILE_SPREAD = 14
EXPUNERE_MAX = 1.0
STRATEGII_V1 = ("A2", "zilnic", "numerar")
STRATEGII_P = ("P", "P_fara_semn", "P_fara_cost", "P_fara_echil") + tuple(f"aleator_{i:02d}" for i in range(1, 21))
STRATEGII = STRATEGII_V1 + STRATEGII_P
NUME = {"A2": "Încasează finanțarea (A2, iese numai la 30%)", "zilnic": "Martor: aceeași idee, refăcută zilnic", "numerar": "Martor: numerar",
        "P": "Ipoteza P: persistență + cost + laturi egale", "P_fara_semn": "P fără persistență / semn", "P_fara_cost": "P fără condiția de cost",
        "P_fara_echil": "P fără echilibrarea laturilor", **{f"aleator_{i:02d}": f"Martor aleator echilibrat {i:02d}" for i in range(1, 21)}}
SAMANTA_P = 20261223
MIN_ORE_ZI = 20
MARJA_P_PB = 5.0
FISIER = "finantare_v2.db"
_SCHEMA = """
CREATE TABLE IF NOT EXISTS f2_meta (cheie TEXT PRIMARY KEY, valoare TEXT);
CREATE TABLE IF NOT EXISTS f2_decizii (strategie TEXT, granita INTEGER, decis_la INTEGER, stare TEXT, tinta TEXT, info TEXT,
  PRIMARY KEY (strategie, granita));
CREATE TABLE IF NOT EXISTS f2_evenimente (id INTEGER PRIMARY KEY AUTOINCREMENT, strategie TEXT, ts INTEGER, tip TEXT, simbol TEXT,
  cantitate REAL, pret REAL, pret_suma REAL, finantare REAL, cost REAL, sursa TEXT, granita INTEGER, scris_la INTEGER);
CREATE TABLE IF NOT EXISTS f2_pozitii (strategie TEXT, simbol TEXT, cantitate REAL, pret_marcat REAL, ts_marcat INTEGER,
  PRIMARY KEY (strategie, simbol));
CREATE TABLE IF NOT EXISTS f2_cont (strategie TEXT PRIMARY KEY, numerar REAL, ts_finantare INTEGER, ts_marcaj INTEGER);
CREATE TABLE IF NOT EXISTS f2_zile (strategie TEXT, zi INTEGER, revizie INTEGER, clasa TEXT, stare TEXT, capital_inceput REAL,
  capital_sfarsit REAL, pret REAL, finantare REAL, cost REAL, pozitii INTEGER, lung INTEGER, scurt INTEGER, expunere REAL,
  acoperire REAL, lacune TEXT, lichidare REAL, disponibil_la INTEGER, PRIMARY KEY (strategie, zi, revizie));
CREATE TRIGGER IF NOT EXISTS f2_ev_fara_modificare BEFORE UPDATE ON f2_evenimente BEGIN SELECT RAISE(ABORT, 'eveniment scris'); END;
CREATE TRIGGER IF NOT EXISTS f2_ev_fara_stergere BEFORE DELETE ON f2_evenimente BEGIN SELECT RAISE(ABORT, 'eveniment scris'); END;
CREATE TRIGGER IF NOT EXISTS f2_zile_fara_modificare BEFORE UPDATE ON f2_zile BEGIN SELECT RAISE(ABORT, 'rând scris: se adaugă revizie'); END;
CREATE TRIGGER IF NOT EXISTS f2_dec_fara_modificare BEFORE UPDATE ON f2_decizii BEGIN SELECT RAISE(ABORT, 'decizie scrisă'); END;
"""


# ------------------------------------------------------------------------------------------------ date (numai citire)
class Piata:
    """Ce știa aplicația: închideri orare, rate orare, spreaduri — citite din memorie.db, numai citire."""

    def __init__(self, cale_memorie, de_la_ms: int, pana_la_ms: int):
        self.inch = defaultdict(dict); self.rata = defaultdict(dict); self.abs = defaultdict(dict)
        self.bidask = defaultdict(dict); self.spr = defaultdict(lambda: defaultdict(list))
        c = sqlite3.connect(f"file:{Path(cale_memorie).as_posix()}?mode=ro", uri=True, timeout=60)
        try:
            c.execute("PRAGMA query_only=ON")
            for s, ts, cl in c.execute("SELECT symbol, ts, c FROM candles WHERE c > 0 AND ts >= ? AND ts < ?", (de_la_ms, pana_la_ms)):
                self.inch[s][int(ts)] = float(cl)                     # bara ts se închide la ts + 1 h
            for s, ts, r in c.execute("SELECT symbol, ts, rate FROM funding WHERE rate IS NOT NULL AND ts >= ? AND ts < ?", (de_la_ms, pana_la_ms)):
                self.rata[s][int(ts)] = float(r)
            try:
                for s, ts, a in c.execute("SELECT symbol, ts, absolut FROM st_funding_oficial WHERE absolut IS NOT NULL AND ts >= ? AND ts < ?", (de_la_ms, pana_la_ms)):
                    self.abs[s][int(ts)] = float(a)
            except sqlite3.Error:
                pass
            try:
                for s, ts, b, a, sp in c.execute("SELECT symbol, ts, bid, ask, spread FROM spread_istoric WHERE ts >= ? AND ts < ?",
                                                 (de_la_ms - (ZILE_SPREAD + 1) * ZI, pana_la_ms)):
                    if b and a and a > b and sp and 0 < sp < 0.5:
                        self.bidask[s][int(ts)] = (float(b), float(a))
                        self.spr[int(ts) // ZI][s].append(float(sp))
            except sqlite3.Error:
                pass
        finally:
            c.close()

    def marcaj(self, s, t_ms):
        """Prețul de marcaj la momentul t (o graniță orară): închiderea barei t − 1 h. None dacă lipsește (nu se ghicește)."""
        return self.inch.get(s, {}).get(int(t_ms) - H)

    def spread_median(self, s, zi_ms):
        """Spreadul median al pieței pe cele 14 zile dinaintea zilei `zi_ms` — numai trecut."""
        z = int(zi_ms) // ZI; v = []
        for d in range(z - ZILE_SPREAD, z): v.extend(self.spr.get(d, {}).get(s, []))
        return statistics.median(v) if v else None

    def cotatie(self, s, t_ms, sens):
        """Prețul executabil la ora t (cumpărare = ask, vânzare = bid) și sursa; None dacă nu există cotație."""
        ba = self.bidask.get(s, {}).get(int(t_ms))
        if ba: return (ba[1] if sens > 0 else ba[0]), "bid/ask"
        m, sp = self.marcaj(s, t_ms), self.spread_median(s, t_ms)
        if m is None or sp is None: return None, None
        return m * (1 + sp / 2 if sens > 0 else 1 - sp / 2), "închidere ± spread median (aproximare)"

    def flux_finantare(self, s, L, cantitate):
        """Fluxul orei [L, L + 1 h) pentru o poziție de `cantitate` unități (+ = încasat). (None, motiv) dacă lipsește rata."""
        a = self.abs.get(s, {}).get(int(L))
        if a is not None: return -cantitate * a, "oficial absolut"
        r = self.rata.get(s, {}).get(int(L)); p = self.marcaj(s, L + H) or self.marcaj(s, L)
        if r is None or p is None: return None, "rată sau preț lipsă"
        return -cantitate * r * p, "relativ × preț (aproximare)"

    def finantare_zi(self, zi_ms):
        """Media ratei relative a fiecărei piețe în ziua [zi, zi + 24 h) — publicată până la sfârșitul zilei."""
        out = {}
        for s, ore in self.rata.items():
            v = [r for L, r in ore.items() if zi_ms <= L < zi_ms + ZI]
            if len(v) >= 12: out[s] = sum(v) / len(v)
        return out


# --------------------------------------------------------------------------------------------------------- reguli
def _rang(valori: dict) -> dict:
    s = sorted(valori.items(), key=lambda kv: kv[1]); n = len(s); out = {}; i = 0
    while i < n:
        j = i
        while j + 1 < n and s[j + 1][1] == s[i][1]: j += 1
        for k in range(i, j + 1): out[s[k][0]] = ((i + 1) + (j + 1)) / 2 / n
        i = j + 1
    return out


def _semn(x):
    return 0 if not x else (1 if x > 0 else -1)


def context_P(piata, D) -> dict:
    """Ce era publicat la granița D: cele două zile încheiate (medie, ore cu rată), rata orei de dinaintea graniței, costul
    dus-întors realist în pb (comision + alunecare pe ambele laturi + spreadul median al celor 14 zile anterioare)."""
    out = {}
    for s, ore in piata.rata.items():
        z1 = [r for L, r in ore.items() if D - ZI <= L < D]; z2 = [r for L, r in ore.items() if D - 2 * ZI <= L < D - ZI]
        if len(z1) < MIN_ORE_ZI or len(z2) < MIN_ORE_ZI: continue
        sp = piata.spread_median(s, D)
        out[s] = {"z1": sum(z1) / len(z1), "z2": sum(z2) / len(z2), "curenta": ore.get(D - H), "cost_pb": None if sp is None else (2 * (COMISION + ALUNECARE) + sp) * 1e4}
    return out


def _decide_P(strategie, ctx, detinute):
    """Regulile P (și ablațiile), pe contextul publicat la graniță. Ținta cu ponderi (fracțiuni din capital, semnate)."""
    if not ctx: return {}
    r = _rang({s: x["z1"] for s, x in ctx.items()})
    semn = strategie != "P_fara_semn"; cost = strategie != "P_fara_cost"; echil = strategie != "P_fara_echil"
    t = {}
    for s, x in r.items():
        c = ctx[s]; cur = detinute.get(s, 0)
        if cur == -1 and x < 0.7: cur = 0                                  # ieșirile A2
        if cur == 1 and x > 0.3: cur = 0
        if cur and semn and c["curenta"] is not None and _semn(-cur * c["curenta"]) < 0: cur = 0   # ieșire la semnul nefavorabil
        if not cur and (x >= 0.9 or x <= 0.1):
            d = -1 if x >= 0.9 else 1
            inc1, inc2 = -d * c["z1"] * 24 * 1e4, -d * c["z2"] * 24 * 1e4   # încasarea zilnică în sensul ales (pb)
            ok = True
            if semn: ok = ok and inc1 > 0 and inc2 > 0 and c["curenta"] is not None and -d * c["curenta"] > 0
            if cost: ok = ok and c["cost_pb"] is not None and min(inc1, inc2) > c["cost_pb"] + MARJA_P_PB
            if ok: cur = d
        if cur: t[s] = cur
    for s, cur in detinute.items():                                        # fără context publicat: se păstrează
        if s not in ctx and cur: t[s] = cur
    if not echil or not t: return {s: float(v) for s, v in t.items()} if not echil else {}
    L = [s for s, v in t.items() if v > 0]; S = [s for s, v in t.items() if v < 0]
    return {**{s: 0.5 / len(L) for s in L}, **{s: -0.5 / len(S) for s in S}}


def _decide_aleator(strategie, ctx, detinute, tinta_P, D):
    """Coș aleator echilibrat: câte piețe pe latură are P, din aceleași piețe eligibile; pozițiile ținute rămân cât încap."""
    import random
    rnd = random.Random(f"{SAMANTA_P}:{strategie}:{D}")
    nL = sum(1 for v in tinta_P.values() if v > 0); nS = sum(1 for v in tinta_P.values() if v < 0)
    t = {}
    for sens, n in ((1, nL), (-1, nS)):
        tin = sorted(s for s, v in detinute.items() if v == sens)
        rnd.shuffle(tin); tin = tin[:n]
        rest = sorted(s for s in ctx if s not in tin and s not in detinute)
        rnd.shuffle(rest)
        for s in tin + rest[:max(0, n - len(tin))]: t[s] = sens * 0.5 / n
    return t


def decide(strategie: str, fin_zi: dict, detinute: dict, ctx: dict | None = None, tinta_P: dict | None = None, D: int = 0) -> dict:
    """Ținta {simbol: ±1 (pondere egală) sau ± fracțiune din capital} pentru granița următoare. `detinute` = sensul pozițiilor ținute."""
    if strategie in ("P", "P_fara_semn", "P_fara_cost", "P_fara_echil"): return _decide_P(strategie, ctx or {}, detinute)
    if strategie.startswith("aleator_"): return _decide_aleator(strategie, ctx or {}, detinute, tinta_P or {}, D)
    if strategie == "numerar" or not fin_zi: return {}
    r = _rang(fin_zi); t = {}
    if strategie == "zilnic":
        for s, x in r.items():
            if x >= 0.8: t[s] = -1
            elif x <= 0.2: t[s] = 1
        return t
    for s, x in r.items():                                            # A2, regula de rang originală
        cur = detinute.get(s, 0)
        if cur == -1 and x < 0.7: cur = 0
        if cur == 1 and x > 0.3: cur = 0
        if x >= 0.9: cur = -1
        elif x <= 0.1: cur = 1
        if cur: t[s] = cur
    for s, cur in detinute.items():                                   # o piață fără rata zilei: se păstrează (nu se presupune ieșirea)
        if s not in r and cur: t[s] = cur
    return t


# -------------------------------------------------------------------------------------------------------- registru
def _deschide(cale_registru):
    reg = sqlite3.connect(str(cale_registru), timeout=30)
    reg.executescript(_SCHEMA)
    return reg


def _meta(reg):
    return dict(reg.execute("SELECT cheie, valoare FROM f2_meta").fetchall())


def inchiriaza(reg, proprietar: str, acum_ms: int, durata_ms: int = 10 * 60_000) -> bool:
    """Un singur scriitor: închirierea din f2_meta, luată într-o tranzacție IMMEDIATE. Alt proces nu scrie cât e valabilă."""
    reg.execute("BEGIN IMMEDIATE")
    try:
        r = reg.execute("SELECT valoare FROM f2_meta WHERE cheie = 'scriitor'").fetchone()
        if r:
            p, pana = json.loads(r[0])
            if p != proprietar and pana > acum_ms:
                reg.execute("ROLLBACK"); return False
        reg.execute("INSERT OR REPLACE INTO f2_meta VALUES ('scriitor', ?)", (json.dumps([proprietar, acum_ms + durata_ms]),))
        reg.execute("COMMIT"); return True
    except Exception:
        reg.execute("ROLLBACK"); raise


def _pozitii(reg, k):
    return {s: [q, p, t] for s, q, p, t in reg.execute("SELECT simbol, cantitate, pret_marcat, ts_marcat FROM f2_pozitii WHERE strategie = ?", (k,))}


def _cont(reg, k):
    r = reg.execute("SELECT numerar, ts_finantare, ts_marcaj FROM f2_cont WHERE strategie = ?", (k,)).fetchone()
    return list(r) if r else None


def _ev(reg, k, ts, tip, s, q, p, pret_suma, fin, cost, sursa, granita, acum):
    reg.execute("INSERT INTO f2_evenimente (strategie, ts, tip, simbol, cantitate, pret, pret_suma, finantare, cost, sursa, granita, scris_la) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (k, int(ts), tip, s, q, p, pret_suma, fin, cost, sursa, granita, int(acum)))


def _executa(reg, piata, k, granita, tinta, acum, t_exec, note):
    """Duce pozițiile la țintă la ora t_exec: ieșiri, intrări (capital marcat / număr de ținte), reducere numai peste 1×."""
    poz = _pozitii(reg, k); cont = _cont(reg, k)
    numerar = cont[0]
    def valoare():
        return numerar + sum(q * (piata.marcaj(s, t_exec) or p) for s, (q, p, _) in poz.items())
    def tranzactie(s, dq, motiv):
        nonlocal numerar
        sens = 1 if dq > 0 else -1
        px, sursa = piata.cotatie(s, t_exec, sens)
        m = piata.marcaj(s, t_exec)
        if px is None or m is None:
            note.append(f"{s}: fără cotație la execuție ({motiv}) — neexecutat"); return False
        taxa = abs(dq) * px * (COMISION + ALUNECARE)
        cost_spread = dq * (px - m)                                   # cât plătești peste marcaj (spreadul o singură dată)
        numerar -= dq * px + taxa
        q0, p0, _ = poz.get(s, [0.0, m, t_exec])
        pret_suma = q0 * (m - p0)                                     # marcajul de până la execuție, ca să nu se piardă variația
        q1 = q0 + dq
        if abs(q1) < 1e-12: poz.pop(s, None)
        else: poz[s] = [q1, m, t_exec]
        _ev(reg, k, t_exec, "executie", s, dq, px, pret_suma, 0.0, taxa + cost_spread, f"{sursa}; {motiv}", granita, acum)
        return True
    detinute = {s: (1 if q > 0 else -1) for s, (q, _, _) in poz.items()}
    for s, sens in list(detinute.items()):                            # ieșiri și schimbări de sens
        if _semn(tinta.get(s, 0)) != sens: tranzactie(s, -poz[s][0], "ieșire")
    noi = [s for s, sens in tinta.items() if s not in poz]
    if tinta:
        ponderi = any(abs(v) != 1 for v in tinta.values())             # v2-2: țintă cu ponderi (P: laturi egale)
        v0 = valoare(); felie = v0 / len(tinta) * (1 - 0.002)         # rezervă pentru costul intrării: expunerea brută rămâne sub 1×
        for s in sorted(noi):
            m = piata.marcaj(s, t_exec)
            if m: tranzactie(s, (tinta[s] * v0 * (1 - 0.002) if ponderi else tinta[s] * felie) / m, "intrare")
            else: note.append(f"{s}: fără preț la intrare — neexecutat")
    bruta = sum(abs(q) * (piata.marcaj(s, t_exec) or p) for s, (q, p, _) in poz.items())
    v = valoare()
    if v > 0 and bruta > EXPUNERE_MAX * v * 1.0001:                  # numai peste 1×: reducere proporțională, cu cost
        f = EXPUNERE_MAX * v / bruta
        for s in sorted(poz):
            tranzactie(s, -poz[s][0] * (1 - f), "reducere la 1×")
    reg.execute("DELETE FROM f2_pozitii WHERE strategie = ?", (k,))
    reg.executemany("INSERT INTO f2_pozitii VALUES (?,?,?,?,?)", [(k, s, q, p, t) for s, (q, p, t) in poz.items()])
    reg.execute("UPDATE f2_cont SET numerar = ? WHERE strategie = ?", (numerar, k))


def _finanteaza_si_marcheaza(reg, piata, k, pana_la, acum, lacune):
    """Decontează orele de finanțare încheiate și marchează pozițiile la fiecare graniță orară până la `pana_la`."""
    cont = _cont(reg, k); poz = _pozitii(reg, k); numerar = cont[0]; L = cont[1]
    while L + H <= pana_la:
        for s in sorted(poz):
            q, p, tm = poz[s]
            if tm > L: continue                                       # intrată după începutul orei: ora nu se datorează
            f, sursa = piata.flux_finantare(s, L, q)
            if f is None:
                lacune.append(f"{s}: finanțarea orei {L} lipsă"); f = 0.0; sursa = "LIPSĂ (obligație necunoscută)"
            numerar += f
            _ev(reg, k, L + H, "finantare", s, q, None, 0.0, f, 0.0, sursa, None, acum)
        L += H
        for s in sorted(poz):                                         # marcaj la ora L (variația de preț, eveniment separat)
            q, p, tm = poz[s]
            m = piata.marcaj(s, L)
            if m is None: continue                                    # lipsă: rămâne la ultimul marcaj; ziua va fi provizorie
            if m != p:
                _ev(reg, k, L, "marcaj", s, q, m, q * (m - p), 0.0, 0.0, "închiderea barei", None, acum)
            poz[s] = [q, m, max(tm, L) if tm <= L else tm]
    reg.execute("DELETE FROM f2_pozitii WHERE strategie = ?", (k,))
    reg.executemany("INSERT INTO f2_pozitii VALUES (?,?,?,?,?)", [(k, s, q, p, t) for s, (q, p, t) in poz.items()])
    reg.execute("UPDATE f2_cont SET numerar = ?, ts_finantare = ?, ts_marcaj = ? WHERE strategie = ?", (numerar, L, L, k))


def _capital(reg, piata, k, t):
    cont = _cont(reg, k); poz = _pozitii(reg, k)
    lips = [s for s in poz if piata.marcaj(s, t) is None]
    v = cont[0] + sum(q * p for s, (q, p, _) in poz.items())          # la ultimul marcaj cunoscut
    lich = sum(abs(q) * p * ((piata.spread_median(s, t) or 0.01) / 2 + COMISION + ALUNECARE) for s, (q, p, _) in poz.items())
    return v, lips, lich, poz


def _delta_anterior(reg, k, zi):
    """Capitalul la începutul zilei = capitalul inițial + variațiile (ultima revizie) ale zilelor dinainte."""
    r = reg.execute("""SELECT COALESCE(SUM(z.pret + z.finantare - z.cost), 0) FROM f2_zile z JOIN (SELECT zi, MAX(revizie) r FROM f2_zile
                       WHERE strategie = ? AND zi < ? GROUP BY zi) u ON u.zi = z.zi AND u.r = z.revizie WHERE z.strategie = ?""", (k, zi, k)).fetchone()
    return CAPITAL + r[0]


def _scrie_zi(reg, piata, k, zi, clasa, acum, lacune_zi, verifica_starea=True):
    """Rândul zilei [zi, zi + 24 h) din evenimente: capitalul de sfârșit = început + preț + finanțare − costuri (identitate).
    La scrierea normală, aceeași valoare se verifică și din starea contului (numerar + cantități × marcaj) — la cent."""
    ev = reg.execute("SELECT COALESCE(SUM(pret_suma),0), COALESCE(SUM(finantare),0), COALESCE(SUM(cost),0) FROM f2_evenimente "
                     "WHERE strategie = ? AND ts > ? AND ts <= ?", (k, zi, zi + ZI)).fetchone()
    cap0 = _delta_anterior(reg, k, zi)
    cap1 = cap0 + ev[0] + ev[1] - ev[2]
    stare_cont, lips, lich, poz = _capital(reg, piata, k, zi + ZI)
    if verifica_starea and abs(stare_cont - cap1) >= 0.01:
        raise AssertionError(f"reconciliere {k} {zi}: stare {stare_cont:.4f} ≠ evenimente {cap1:.4f}")
    rev = reg.execute("SELECT COALESCE(MAX(revizie), -1) + 1 FROM f2_zile WHERE strategie = ? AND zi = ?", (k, zi)).fetchone()[0]
    if verifica_starea:
        lacune = sorted(set(lacune_zi + [f"{s}: fără marcaj la închiderea zilei" for s in lips]))
        n_tot = max(1, len(poz)); acop = 1 - len(lips) / n_tot
        fel = (len(poz), sum(q > 0 for q, _, _ in poz.values()), sum(q < 0 for q, _, _ in poz.values()), sum(abs(q) * p for s, (q, p, _) in poz.items()), round(acop, 4), lich)
    else:                                                             # revizie: pozițiile zilei rămân cele din rândul anterior
        lacune = sorted(set(lacune_zi))
        fel = reg.execute("SELECT pozitii, lung, scurt, expunere, acoperire, lichidare FROM f2_zile WHERE strategie = ? AND zi = ? ORDER BY revizie DESC LIMIT 1",
                          (k, zi)).fetchone()
    ex = reg.execute("SELECT valoare FROM f2_meta WHERE cheie = ?", (f"executat:{k}:{zi}",)).fetchone()
    neexecutate = [x for x in (json.loads(ex[0])[1] if ex else []) if "neexecutat" in x]
    if neexecutate:                                                   # ținta zilei nu a putut fi atinsă: nu e rezultatul strategiei
        lacune = sorted(set(lacune + neexecutate))
    stare = "date insuficiente" if neexecutate else ("final" if not lacune else "provizoriu")
    reg.execute("INSERT INTO f2_zile VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (k, zi, rev, clasa, stare, cap0, cap1, ev[0], ev[1], ev[2], fel[0], fel[1], fel[2], fel[3], fel[4],
                 json.dumps(lacune[:40], ensure_ascii=False), fel[5], int(acum)))
    return cap1 - cap0, ev


def _lacune_finantare(reg, k, zi) -> list:
    """Lacunele de finanțare ale zilei [zi, zi + 24 h) pentru strategia k, din ID-urile evenimentelor „LIPSĂ” încă necorectate
    (TAI-10H H06: niciodată din textul mesajelor afișate — „X/USD:USD” nu se mai taie la două puncte)."""
    return [f"{s}: finanțarea orei {ts - H} lipsă" for s, ts in reg.execute(
        "SELECT simbol, ts FROM f2_evenimente WHERE strategie = ? AND tip = 'finantare' AND sursa LIKE 'LIPSĂ%' AND ts > ? AND ts <= ? "
        "AND id NOT IN (SELECT CAST(substr(cheie, 10) AS INTEGER) FROM f2_meta WHERE cheie LIKE 'corectat:%') ORDER BY ts, simbol", (k, zi, zi + ZI))]


def _corecteaza(reg, piata, acum) -> set:
    """Finanțarea unei ore care lipsea la decontare și a sosit între timp: eveniment de corecție (ora originală, scris acum).
    Întoarce zilele care primesc revizie. Evenimentul „LIPSĂ” rămâne (nu se rescrie nimic)."""
    zile = set()
    for i, k, ts, s, q in reg.execute("SELECT id, strategie, ts, simbol, cantitate FROM f2_evenimente WHERE tip = 'finantare' AND sursa LIKE 'LIPSĂ%' "
                                      "AND ts > ?", (acum - 7 * ZI,)).fetchall():
        if reg.execute("SELECT 1 FROM f2_meta WHERE cheie = ?", (f"corectat:{i}",)).fetchone(): continue
        f, sursa = piata.flux_finantare(s, ts - H, q)
        if f is None: continue
        _ev(reg, k, ts, "finantare_corectie", s, q, None, 0.0, f, 0.0, f"{sursa}; corecție pentru evenimentul {i}", None, acum)
        reg.execute("UPDATE f2_cont SET numerar = numerar + ? WHERE strategie = ?", (f, k))
        reg.execute("INSERT INTO f2_meta VALUES (?,?)", (f"corectat:{i}", str(acum)))
        zile.add((k, ((ts - 1) // ZI) * ZI))
    return zile


def pas(cale_memorie, cale_registru, acum_ms: int | None = None, proprietar: str | None = None, clasa: str = "PROSPECTIV", piata=None) -> dict:
    """Un pas al scriitorului unic: hotărăște granițele la timp, execută, decontează finanțarea, scrie zilele încheiate."""
    acum = int(time.time() * 1000) if acum_ms is None else int(acum_ms)
    proprietar = proprietar or f"{os.getpid()}:{threading.get_ident()}"
    reg = _deschide(cale_registru)
    try:
        if not inchiriaza(reg, proprietar, acum):
            return {"scris": False, "motiv": "alt scriitor activ"}
        meta = _meta(reg)
        if "prima_granita" not in meta:                               # prima graniță UTC de DUPĂ pornire; nimic retroactiv
            prima = (acum // ZI + 1) * ZI
            reg.executemany("INSERT INTO f2_meta VALUES (?,?)", [("prima_granita", str(prima)), ("versiune", VERSIUNE),
                            ("pornit", str(acum)), ("clasa", clasa)])
            for k in STRATEGII: reg.execute("INSERT OR IGNORE INTO f2_cont VALUES (?,?,?,?)", (k, CAPITAL, prima, prima))
            reg.commit(); meta = _meta(reg)
        prima = int(meta["prima_granita"]); clasa = meta.get("clasa", clasa)
        start = {}
        for k in STRATEGII:                                            # v2-2: fiecare strategie nouă începe la granița UTC de după apariția ei
            r = reg.execute("SELECT valoare FROM f2_meta WHERE cheie = ?", (f"start:{k}",)).fetchone()
            if r is None:
                st0 = prima if k in STRATEGII_V1 else max(prima, (acum // ZI + 1) * ZI)
                reg.execute("INSERT INTO f2_meta VALUES (?,?)", (f"start:{k}", str(st0)))
                reg.execute("INSERT OR IGNORE INTO f2_cont VALUES (?,?,?,?)", (k, CAPITAL, st0, st0))
                start[k] = st0
            else:
                start[k] = int(r[0])
        if "P" in start and not reg.execute("SELECT 1 FROM f2_meta WHERE cheie = 'protocol_P'").fetchone():
            reg.execute("INSERT INTO f2_meta VALUES (?,?)", ("protocol_P", json.dumps({
                "versiune": VERSIUNE, "start_ms": start["P"], "scris_la": acum, "univers": f"perpetue cu ≥ {MIN_ORE_ZI} ore cu rată în fiecare din ultimele 2 zile",
                "control": "A2 (neatins)", "martori": ["numerar", "zilnic", "20 de coșuri aleatoare echilibrate în registru", "200 în raportul de cercetare"],
                "ablatii": ["P_fara_semn", "P_fara_cost", "P_fara_echil"], "costuri": "5 pb comision + 3 pb alunecare pe latură; spreadul median; marja 5 pb",
                "incercari": len(STRATEGII_P), "plan_statistic": "diferențe zilnice pereche față de A2, numerar și mediana martorilor aleatori; IC 95% pe blocuri de zile; Holm; zile provizorii excluse",
                "oprire": "fără oprire sau promovare automată; evaluarea pre-înregistrată separat"}, ensure_ascii=False)))
        reg.commit()
        if acum < prima:
            reg.commit(); return {"scris": True, "asteapta_granita": prima}
        if piata is None:
            de_la = min(_cont(reg, k)[1] for k in STRATEGII if start[k] <= acum) if any(start[k] <= acum for k in STRATEGII) else prima
            piata = Piata(cale_memorie, max(prima, de_la) - 8 * ZI, acum + H)
        lacune = defaultdict(list); note = defaultdict(list); rezultat = {"decizii": [], "zile": [], "revizii": []}
        D = prima
        while D <= acum:
            ctx, tinta_P = None, None
            for k in STRATEGII:
                if D < start[k]: continue
                cont = _cont(reg, k)
                if cont[1] < D:                                       # finanțarea și marcajele până la graniță
                    _finanteaza_si_marcheaza(reg, piata, k, D, acum, lacune[(k, D - ZI)])
                dec = reg.execute("SELECT stare, tinta, decis_la FROM f2_decizii WHERE strategie = ? AND granita = ?", (k, D)).fetchone()
                if dec is None:
                    if acum - D <= INTARZIERE_MAX_MS:
                        det = {s: (1 if q > 0 else -1) for s, (q, _, _) in _pozitii(reg, k).items()}
                        if k in STRATEGII_P and ctx is None: ctx = context_P(piata, D)
                        if k.startswith("aleator_") and tinta_P is None:
                            r0 = reg.execute("SELECT tinta FROM f2_decizii WHERE strategie = 'P' AND granita = ?", (D,)).fetchone()
                            tinta_P = json.loads(r0[0]) if r0 and r0[0] not in (None, "null") else {}
                        tinta = decide(k, piata.finantare_zi(D - ZI), det, ctx, tinta_P, D)
                        reg.execute("INSERT INTO f2_decizii VALUES (?,?,?,?,?,?)", (k, D, acum, "la_timp", json.dumps(tinta),
                                    json.dumps({"piete_cu_rata": len(piata.finantare_zi(D - ZI))})))
                        reg.commit(); rezultat["decizii"].append((k, D, "la_timp"))
                        dec = ("la_timp", json.dumps(tinta), acum)
                    else:
                        reg.execute("INSERT INTO f2_decizii VALUES (?,?,?,?,?,?)", (k, D, acum, "ratata", json.dumps(None),
                                    json.dumps({"motiv": "aplicația nu a rulat la graniță; pozițiile luate rămân, nimic retroactiv"})))
                        rezultat["decizii"].append((k, D, "ratata")); dec = ("ratata", "null", acum)
                if dec[0] == "la_timp" and not reg.execute("SELECT 1 FROM f2_evenimente WHERE strategie = ? AND granita = ? LIMIT 1", (k, D)).fetchone() \
                        and not reg.execute("SELECT 1 FROM f2_meta WHERE cheie = ?", (f"executat:{k}:{D}",)).fetchone():
                    t_exec = ((int(dec[2]) + LATENTA_MS + H - 1) // H) * H        # prima oră întreagă după scriere + latență
                    if t_exec <= acum:
                        if _cont(reg, k)[1] < t_exec:
                            _finanteaza_si_marcheaza(reg, piata, k, t_exec, acum, lacune[(k, D)])
                        _executa(reg, piata, k, D, json.loads(dec[1]), acum, t_exec, note[(k, D)])
                        reg.execute("INSERT INTO f2_meta VALUES (?,?)", (f"executat:{k}:{D}", json.dumps([t_exec, note[(k, D)][:40]], ensure_ascii=False)))
            if D + ZI <= acum:                                        # ziua [D, D+24 h) e încheiată
                for k in STRATEGII:
                    if D < start[k]: continue
                    if reg.execute("SELECT 1 FROM f2_zile WHERE strategie = ? AND zi = ? AND stare = 'final'", (k, D)).fetchone():
                        continue
                    if _cont(reg, k)[1] < D + ZI:
                        _finanteaza_si_marcheaza(reg, piata, k, D + ZI, acum, lacune[(k, D)])
                    ultima = reg.execute("SELECT stare FROM f2_zile WHERE strategie = ? AND zi = ? ORDER BY revizie DESC LIMIT 1", (k, D)).fetchone()
                    if ultima is None:
                        _scrie_zi(reg, piata, k, D, clasa, acum, lacune[(k, D)]); rezultat["zile"].append((k, D))
                reg.commit()
            D += ZI
        for k, zi in sorted(_corecteaza(reg, piata, acum)):            # reviziile zilelor cu finanțare sosită târziu
            if reg.execute("SELECT 1 FROM f2_zile WHERE strategie = ? AND zi = ?", (k, zi)).fetchone():
                lac = json.loads(reg.execute("SELECT lacune FROM f2_zile WHERE strategie = ? AND zi = ? ORDER BY revizie DESC LIMIT 1", (k, zi)).fetchone()[0])
                ramase = [x for x in lac if "finanțarea orei" not in x] + _lacune_finantare(reg, k, zi)
                _scrie_zi(reg, piata, k, zi, clasa, acum, ramase, verifica_starea=False); rezultat["revizii"].append((k, zi))
        reg.commit()
        return {"scris": True, **rezultat}
    finally:
        reg.close()


# ---------------------------------------------------------------------------------------------- citire (fără efecte)
def rezumat(cale_registru) -> dict:
    """Numai citire: nu creează, nu scrie, nu pornește nimic."""
    f = Path(cale_registru)
    if not f.exists():
        return {"versiune": VERSIUNE, "stare": "neînceput", "strategii": []}
    reg = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=10)
    try:
        meta = _meta(reg)
        out = {"versiune": VERSIUNE, "clasa": meta.get("clasa"), "prima_granita": int(meta["prima_granita"]) // 1000 if "prima_granita" in meta else None,
               "capital_initial": CAPITAL, "cost": "5 pb comision + 3 pb alunecare pe latură; spreadul prin prețul bid/ask", "verdict": "avantaj nedovedit",
               "strategii": []}
        for k in STRATEGII:
            st = reg.execute("SELECT valoare FROM f2_meta WHERE cheie = ?", (f"start:{k}",)).fetchone()
            if k in STRATEGII_P and k != "P" and not k.startswith("P_") and k != "aleator_01":
                continue                                               # pagina: P, ablațiile și primul martor aleator; restul în raport
            r = reg.execute("""SELECT z.zi, z.stare, z.capital_inceput, z.capital_sfarsit, z.pret, z.finantare, z.cost, z.pozitii, z.lung, z.scurt,
                                      z.expunere, z.acoperire, z.lichidare FROM f2_zile z
                               JOIN (SELECT zi, MAX(revizie) r FROM f2_zile WHERE strategie = ? GROUP BY zi) u ON u.zi = z.zi AND u.r = z.revizie
                               WHERE z.strategie = ? ORDER BY z.zi""", (k, k)).fetchall()
            delta = [x[4] + x[5] - x[6] for x in r]
            cap = CAPITAL + sum(delta)
            fin = [d for x, d in zip(r, delta) if x[1] == "final"]
            v = [d / CAPITAL for d in fin]; n = len(v)
            m = sum(v) / n if n else 0.0
            sd = math.sqrt(sum((x - m) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
            poz = reg.execute("SELECT COUNT(*), SUM(cantitate > 0), SUM(cantitate < 0) FROM f2_pozitii WHERE strategie = ?", (k,)).fetchone()
            cont = reg.execute("SELECT numerar FROM f2_cont WHERE strategie = ?", (k,)).fetchone()
            ratate = reg.execute("SELECT COUNT(*) FROM f2_decizii WHERE strategie = ? AND stare = 'ratata'", (k,)).fetchone()[0]
            out["strategii"].append({
                "id": k, "nume": NUME[k], "start": int(st[0]) // 1000 if st else None, "zile_finale": n, "zile_provizorii": sum(1 for x in r if x[1] != "final"),
                "capital": round(cap, 2), "total_pct": round(100 * (cap / CAPITAL - 1), 2),
                "pret_usd": round(sum(x[4] for x in r), 2), "finantare_usd": round(sum(x[5] for x in r), 2), "cost_usd": round(sum(x[6] for x in r), 2),
                "ultima_zi_usd": round(delta[-1], 2) if r else None, "ultima_zi_stare": r[-1][1] if r else None,
                "lichidare_usd": round(r[-1][12], 2) if r else None, "expunere_usd": round(r[-1][10], 2) if r else 0.0,
                "t_brut_cercetare": round(m / (sd / math.sqrt(n)), 2) if n >= 5 and sd > 0 else None,
                "pozitii": poz[0] or 0, "lung": poz[1] or 0, "scurt": poz[2] or 0, "decizii_ratate": ratate,
                "numerar": round(cont[0], 2) if cont else None})
        return out
    finally:
        reg.close()


def raspuns(data_dir) -> dict:
    """Pentru pagină: numai citire."""
    return rezumat(Path(data_dir) / FISIER)


# ------------------------------------------------------------------------------------------------ firul scriitor
def ruleaza(engine, data_dir, perioada_s: int = 300, oprire: threading.Event | None = None):
    """Pornit o singură dată de motor. Un pas la 5 minute; o eroare se notează local (o dată la 10 minute) și firul continuă."""
    reg = Path(data_dir) / FISIER
    vazute = {}
    while not (oprire and oprire.is_set()):
        try:
            pas(engine.store.path, reg)
        except Exception as ex:  # noqa: BLE001
            k = f"{type(ex).__name__}: {str(ex)[:160]}"
            if time.time() - vazute.get(k, 0) > 600:
                vazute[k] = time.time()
                try: engine.store.log(f"finantare_v2: {k}", "warn")
                except Exception: pass  # noqa: BLE001
        if oprire: oprire.wait(perioada_s)
        else: time.sleep(perioada_s)
