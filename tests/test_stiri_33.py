import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[ȘTIRI] 33 — Povestea nouă ca declanșator al „Cine urmează?” (U2 = M2, mandatele 05 §3 și 07 §1; rularea 37, 12.12.2026).

Până acum „Cine urmează?” emitea numai după un șoc de preț; știrea era doar atașată. `stiri_urmeaza` (pilot separat,
tabele `ufs_*`) deschide un eveniment la închiderea barei în care a fost recepționată o poveste NOUĂ despre o piață-pilot,
fără revizii ale aceluiași articol, cu aceleași etichete ca `urmeaza.Piata`. Adevăr cunoscut: SOL primește în fiecare zi
o poveste nouă la 10:20 UTC și urcă +4% în bara următoare; ETH primește știri fără efect. Verificări:
1) pică pe codul vechi (lipsește `stiri_urmeaza`);
2) evenimentele: o zi = un eveniment SOL la bara 10:00, impuls „înainte”, ținte = SOL + biroul C01 (nu C02 / C03);
3) revizia (aceeași sursă + URL, titlu complet schimbat, la 2 h) NU deschide o poveste nouă / un eveniment; fără
   deduplicare ar fi deschis (povestea nouă falsă evitată, numărată în raport);
4) modelul M învață din rezultatele mature: pe SOL (numită, h = 1) p_sus > R1 și Brier M < Brier R1 în examen;
5) fără viitor: aceleași prognoze cu lumânările de după T schimbate; emis la T + 5 min = `shadow_prospectiv`;
6) rezultatele: SOL h = 1 = „sus”; „înaintea impulsului”: șoc în 6 h după știre mult peste frecvența obișnuită;
7) idempotent; influență zero: `news` neschimbat, niciun tabel `uf_*` creat;
8) `pas_din_colectare`: nimic pe o bază de test; cu `rapoarte` dat scrie `stiri_urmeaza.json`; `NewsBrain.collect` îl apelează.
Rulează: python tests/test_stiri_33.py"""
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

import numpy as np

TMP = tempfile.mkdtemp(prefix="pariuai_stiri33_")
os.environ["PARIUAI_DATA"] = str(Path(TMP) / "date")
(Path(TMP) / "date").mkdir(parents=True, exist_ok=True)
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

H = 3_600_000
ZI = 24 * H
n_ok = 0
deschise = []


def inchide_tot():
    for c in deschise:
        try:
            c.close()
        except Exception:
            pass


def ok(cond, msg):
    global n_ok
    if not cond:
        print("PICAT:", msg)
        inchide_tot()
        sys.exit(1)
    n_ok += 1
    print("ok:", msg)


try:
    from pariuai import stiri_urmeaza as SU  # noqa: E402
except ImportError as e:
    ok(False, f"modulul stiri_urmeaza lipsește (cod vechi): {e}")
from pariuai import news as N  # noqa: E402
from pariuai.store import Store  # noqa: E402

# ---------- baza sintetică ----------
SIM = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "AVAX/USD:USD", "DOT/USD:USD", "AAVE/USD:USD", "UNI/USD:USD"]
ZILE = 50
T_END = 1_797_000_000_000 // ZI * ZI                  # o miezul nopții UTC
T_START = T_END - ZILE * ZI


def lumanari(sare=True):
    rng = np.random.default_rng(20261212)             # aceeași serie în fiecare bază
    rows = []
    n = ZILE * 24
    for s in SIM:
        p = 100.0
        for j in range(n):
            ts = T_START + j * H
            r = rng.normal(0, 0.003)
            if s == "SOL/USD:USD" and sare and (ts % ZI) == 11 * H:   # bara 11:00 (după știrea de la 10:20)
                r = 0.04
            o = p
            c = p * np.exp(r)
            hi, lo = max(o, c) * 1.0005, min(o, c) * 0.9995
            rows.append((s, ts, o, hi, lo, c, 1000.0))
            p = c
    return rows


def stiri():
    rows = []
    for k in range(ZILE):
        z = T_START + k * ZI
        t = z + 10 * H + 20 * 60_000
        rows.append((f"sol{k}", t, f"Solana kw{k}a kw{k}b kw{k}c", "Feed A", f"https://a.test/sol/{k}", "SOL/USD:USD", 0.1, "crypto", 0.5, t, t))
        if k % 2 == 0:
            t2 = z + 15 * H + 40 * 60_000
            rows.append((f"eth{k}", t2, f"Ether zq{k}a zq{k}b zq{k}c", "Feed B", f"https://b.test/eth/{k}", "ETH/USD:USD", 0.0, "crypto", 0.5, t2, t2))
    # revizia: aceeași sursă + URL (alt parametru de urmărire), titlu complet schimbat, la 2 h după prima versiune
    k = ZILE - 3
    z = T_START + k * ZI
    t = z + 12 * H + 25 * 60_000
    rows.append(("solrev", t, "Traders brace volatility weekend surge", "Feed A", f"https://a.test/sol/{k}?utm_source=x", "SOL/USD:USD",
                 0.0, "crypto", 0.5, t, t))
    return rows


def baza(cale: Path, sare=True):
    cale.parent.mkdir(parents=True, exist_ok=True)
    s = Store(cale)
    s.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", lumanari(sare))
    s.executemany("INSERT OR IGNORE INTO news VALUES (?,?,?,?,?,?,?,?,?,?,?)", stiri())
    s.conn.close()


def hash_news(con):
    return hashlib.sha1(json.dumps(con.execute("SELECT * FROM news ORDER BY id").fetchall()).encode()).hexdigest()


A = Path(TMP) / "a" / "memorie.db"
baza(A)
con = sqlite3.connect(str(A), timeout=30)
deschise.append(con)
h0 = hash_news(con)
acum = T_END                                           # toate barele închise
reluare = 0
for _ in range(20):
    r = SU.pas(con, acum, acum, zile_reluare=14, max_bare=48)
    reluare += r.get("bare", 0)
    if r.get("bare", 0) == 0:
        break
ok(reluare >= 14 * 24 - 2, f"reluarea pe 14 zile în tranșe de 48 de bare ({reluare} bare)")

# ---------- 2) evenimentele ----------
ev = con.execute("SELECT event_id, ts, sursa, impuls, provenienta, n_tinte FROM ufs_evenimente ORDER BY ts").fetchall()
sol = [e for e in ev if e[2] == "SOL/USD:USD"]
eth = [e for e in ev if e[2] == "ETH/USD:USD"]
ok(len(sol) >= 13 and all((e[1] % ZI) == 10 * H for e in sol), f"un eveniment SOL pe zi, la bara 10:00 ({len(sol)})")
ok(len(eth) >= 6 and all((e[1] % ZI) == 15 * H for e in eth), f"evenimentele ETH la bara 15:00 ({len(eth)})")
ok(all(e[3] == "inainte" for e in sol), "SOL: știrea vine înaintea impulsului (fără șoc în cele 6 bare de dinainte)")
ok(all(e[4] == "replay" for e in ev), "reluarea are proveniența `replay`")
eid = sol[-5][0]
tinte = {r[0]: r[1] for r in con.execute("SELECT DISTINCT tinta, rol FROM ufs_prognoze WHERE event_id = ?", (eid,))}
ok(tinte.get("SOL/USD:USD") == "numita" and len({"BTC/USD:USD", "ETH/USD:USD", "XRP/USD:USD"} & set(tinte)) >= 2
   and not ({"AVAX/USD:USD", "DOT/USD:USD", "AAVE/USD:USD", "UNI/USD:USD"} & set(tinte)),
   f"ținte: piața numită + biroul ei (C01, fără cele deja mișcate), nu alte birouri: {sorted(tinte)}")

# ---------- 3) revizia ----------
d = SU.citeste_stiri(con, T_START + 30 * ZI, T_END)
ok("solrev" in set(d.loc[d["revizie"], "id"]) and not bool(d.loc[d["id"] == "solrev", "noua"].iat[0]),
   "revizia (aceeași sursă + URL normalizat, titlu nou) nu e poveste nouă")
bru = SU._povesti_brute(d)
ok(bool(bru[d["id"] == "solrev"].iat[0]), "fără deduplicarea pe articol revizia ar fi pornit o poveste nouă")
t_rev = (T_START + (ZILE - 3) * ZI + 12 * H)
ok(con.execute("SELECT COUNT(*) FROM ufs_evenimente WHERE ts = ?", (t_rev,)).fetchone()[0] == 0,
   "nicio poveste nouă / niciun eveniment la bara reviziei")

# ---------- 4) modelul învață din rezultatele mature ----------
p = con.execute("SELECT p_sus, r1_sus, r4_sus FROM ufs_prognoze WHERE event_id = ? AND tinta = 'SOL/USD:USD' AND h = 1", (eid,)).fetchone()
ok(p is not None and p[0] > 0.6 and p[0] > p[1] + 0.3, f"SOL h = 1: p_sus(M) {p[0]:.2f} față de R1 {p[1]:.2f}")
ex = SU.examen(con)
x = ex["pe_orizont"]["1"]["pe_rol"]["numita"]
ok(x["brier_m"] < x["brier_r1"] - 0.2, f"examen, numită h = 1: Brier M {x['brier_m']:.3f} < R1 {x['brier_r1']:.3f}")
ok(set(ex["pe_orizont"]) == {"1", "3", "6"} and "numita_pe_impuls" in ex["pe_orizont"]["1"], "examenul pe orizont, rol și impuls")

# ---------- 6) rezultatele și „înaintea impulsului” ----------
cls = con.execute("SELECT clasa FROM ufs_rezultate WHERE event_id = ? AND tinta = 'SOL/USD:USD' AND h = 1", (eid,)).fetchone()
ok(cls is not None and cls[0] == 1, "rezultatul SOL h = 1 = „sus” (aceleași etichete ca urmeaza)")
from pariuai.company import urmeaza  # noqa: E402
P = urmeaza.Piata(con, acum)
av = SU.avans(con, P)
ok(av["urmate_de_soc_pct"] is not None and av["urmate_de_soc_pct"] > 2 * av["baza_aceleasi_piete_zile_pct"],
   f"înaintea impulsului: șoc în 6 h după SOL {av['urmate_de_soc_pct']}% față de baza {av['baza_aceleasi_piete_zile_pct']}%")

# ---------- 7) idempotent, influență zero ----------
n1 = con.execute("SELECT COUNT(*) FROM ufs_prognoze").fetchone()[0]
SU.pas(con, acum, acum + 60_000)
ok(con.execute("SELECT COUNT(*) FROM ufs_prognoze").fetchone()[0] == n1, "idempotent: al doilea pas nu dublează nimic")
ok(hash_news(con) == h0, "influență zero: `news` neschimbat")
ok(not [r for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name LIKE 'uf\\_%' ESCAPE '\\'")],
   "niciun tabel `uf_*` creat (setul U1 / generația 1 neatinse)")
rap = SU.raport(con, acum, P)
ok(rap["deduplicare_7_zile"]["povesti_noi_false_evitate"] >= 1 and rap["evenimente"]["total"] == len(ev),
   f"raportul: povești noi false evitate {rap['deduplicare_7_zile']['povesti_noi_false_evitate']}")
con.close()

# ---------- 5) fără viitor + proveniența prospectivă ----------
B, C = Path(TMP) / "b" / "memorie.db", Path(TMP) / "c" / "memorie.db"
baza(B)
baza(C, sare=True)
T_ev = T_END - 2 * ZI + 11 * H                         # T al evenimentului SOL de alaltăieri (bara 10:00)
cb, cc = sqlite3.connect(str(B), timeout=30), sqlite3.connect(str(C), timeout=30)
deschise += [cb, cc]
cc.execute("UPDATE candles SET c = c * 0.9, h = h * 0.9, l = l * 0.9 WHERE ts >= ?", (T_ev,))   # viitorul schimbat
cc.commit()
for c_ in (cb, cc):
    c_.executescript(SU.SCHEMA)
    c_.execute("INSERT OR REPLACE INTO ufs_puls VALUES ('ultima_bara', ?, 0)", (str(T_ev - 2 * H),))
    c_.commit()
    SU.pas(c_, T_ev + 5 * 60_000, T_ev + 5 * 60_000)
q = "SELECT * FROM ufs_prognoze WHERE event_id LIKE ? ORDER BY tinta, h"
eid2 = f"{T_ev - H}:stire:SOL/USD:USD"
rb = cb.execute(q, (eid2,)).fetchall()
ok(len(rb) > 0 and rb == cc.execute(q, (eid2,)).fetchall(), "fără viitor: aceleași prognoze cu lumânările de după T schimbate")
ok(cb.execute("SELECT provenienta FROM ufs_evenimente WHERE event_id = ?", (eid2,)).fetchone()[0] == "shadow_prospectiv",
   "emis la T + 5 min = `shadow_prospectiv`")
cb.close(); cc.close()

# ---------- 8) din colectare ----------
s = Store(Path(TMP) / "b" / "memorie.db")
deschise.append(s.conn)
ok(SU.pas_din_colectare(s)["stare"] == "nu_e_baza_reala", "pe o bază de test nu rulează din colectare")
rd = Path(TMP) / "rap"
r = SU.pas_din_colectare(s, now_ms=T_END, rapoarte=rd, fortat=True)
f = rd / SU.RAPORT_NUME
ok(f.exists() and json.loads(f.read_text(encoding="utf-8"))["versiune"] == SU.VERSIUNE, "cu `rapoarte` dat: stiri_urmeaza.json scris")
apeluri = []
vechi = SU.pas_din_colectare
SU.pas_din_colectare = lambda store, *a, **k: apeluri.append(store) or {"stare": "test"}
try:
    nb = N.NewsBrain(s, lambda: {})
    nb.fetch_rss = lambda: []
    nb.collect()
finally:
    SU.pas_din_colectare = vechi
ok(len(apeluri) == 1 and apeluri[0] is s and getattr(nb, "urmeaza", {}).get("stare") == "test", "NewsBrain.collect apelează pilotul")
s.conn.close()

inchide_tot()
shutil.rmtree(TMP, ignore_errors=True)
print(f"test_stiri_33: toate cele {n_ok} verificări au trecut")
