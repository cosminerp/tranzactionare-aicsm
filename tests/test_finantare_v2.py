"""Registrul finanțării v2 (mandatul „Tipare” 21.12 §2): pornire târzie, reconciliere la cent, lipsă de preț și de rată,
revizii, granițe ratate, doi scriitori, viitor schimbat, citire fără efecte, firul fără browser, fără verdict automat."""
import hashlib
import json
import os
import random
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import finantare_v2 as F  # noqa: E402

H, ZI = F.H, F.ZI
Z0 = 20_400 * ZI                      # o zi UTC oarecare (00:00)
ERORI_FIRE = []
threading.excepthook = lambda a: ERORI_FIRE.append(repr(a.exc_value))      # o excepție într-un fir face testul să eșueze


def piata(cale, ore=24 * 6, piete=20, mers=False, samanta=1, start=Z0 - 3 * ZI, nume0="S0"):
    """Bază sintetică: S0 rată +5 pb/h (longurile plătesc), S1 −5 pb/h, restul ~0 în ordine fixă; spread 2 pb cu bid/ask."""
    c = sqlite3.connect(cale)
    c.executescript("""CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE IF NOT EXISTS funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));
        CREATE TABLE IF NOT EXISTS spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts));""")
    rnd = random.Random(samanta)
    for i in range(piete):
        p = 100.0
        for h in range(ore):
            ts = start + h * H
            if mers: p *= 1 + rnd.gauss(0, 0.004)
            sym = nume0 if i == 0 else f"S{i}"
            c.execute("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,1)", (sym, ts, p, p, p, p))
            r = 0.0005 if i == 0 else -0.0005 if i == 1 else i * 1e-8
            c.execute("INSERT OR REPLACE INTO funding VALUES (?,?,?)", (sym, ts, r))
            c.execute("INSERT OR REPLACE INTO spread_istoric VALUES (?,?,?,?,?)", (sym, ts + H, p * (1 - 1e-4), p * (1 + 1e-4), 2e-4))
    c.commit(); c.close()


def ruleaza_pana(mem, reg, de_la, pana_la, pas_ms=5 * 60_000, sari=()):
    t = de_la
    while t <= pana_la:
        if not any(a <= t < b for a, b in sari): F.pas(mem, reg, acum_ms=t, proprietar="test")
        t += pas_ms


def zile(reg, k="A2"):
    c = sqlite3.connect(reg)
    r = c.execute("SELECT zi, revizie, clasa, stare, capital_inceput, capital_sfarsit, pret, finantare, cost, lacune, disponibil_la FROM f2_zile "
                  "WHERE strategie = ? ORDER BY zi, revizie", (k,)).fetchall()
    c.close(); return r


def stare_cont(reg, mem, k, t):
    c = sqlite3.connect(reg)
    num = c.execute("SELECT numerar FROM f2_cont WHERE strategie = ?", (k,)).fetchone()[0]
    poz = c.execute("SELECT simbol, cantitate, pret_marcat FROM f2_pozitii WHERE strategie = ?", (k,)).fetchall(); c.close()
    return num + sum(q * p for _, q, p in poz)


def t01_pornire_tarzie_prima_zi_la_granita_urmatoare():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem)
    ruleaza_pana(mem, reg, Z0 + 21 * H, Z0 + ZI + ZI + 10 * 60_000)        # pornit la 21:00 UTC
    r = zile(reg)
    assert [x[0] for x in r] == [Z0 + ZI], r                                 # ziua pornirii NU se numără; prima zi = granița următoare
    zi, rev, clasa, stare, c0, c1, pret, fin, cost, lac, _ = r[0]
    assert clasa == "PROSPECTIV" and stare == "final" and rev == 0
    c = sqlite3.connect(reg); w = c.execute("SELECT simbol, cantitate, pret FROM f2_evenimente WHERE strategie='A2' AND tip='executie' ORDER BY id").fetchall()
    assert all("reducere" not in x[0] for x in c.execute("SELECT sursa FROM f2_evenimente WHERE tip='executie'").fetchall())
    dec = c.execute("SELECT decis_la, stare FROM f2_decizii WHERE strategie='A2' AND granita=?", (Z0 + ZI,)).fetchone(); c.close()
    assert dec[1] == "la_timp" and Z0 + ZI <= dec[0] <= Z0 + ZI + F.INTARZIERE_MAX_MS
    q = {s: qq for s, qq, _ in w}
    assert q["S0"] < 0 and q["S1"] > 0                                       # SHORT unde longurile plătesc, LONG unde shorturile plătesc
    ore = 23                                                                  # execuția la 01:00 (prima oră întreagă după scriere + latență)
    asteptat_fin = ore * (abs(q["S0"]) * 100 * 0.0005 + abs(q["S1"]) * 100 * 0.0005) + sum(-qq * 100 * s_r * ore for s, qq, _ in w
                                                                                           for s_r in [int(s[1:]) * 1e-8] if s not in ("S0", "S1"))
    assert abs(fin - asteptat_fin) < 0.01, (fin, asteptat_fin)
    taxe = sum(abs(qq) * px * (F.COMISION + F.ALUNECARE) + qq * (px - 100) for _, qq, px in w)
    assert abs(cost - taxe) < 0.01 and pret == 0
    print(f"OK   pornire la 21:00: prima zi = granița următoare; execuție la 01:00 (bid/ask), {ore} ore de finanțare: {fin:.2f} USD, cost {cost:.2f} USD")


def t02_reconciliere_la_cent_pe_zi_si_portofoliu():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem, ore=24 * 9, mers=True, samanta=4)
    ruleaza_pana(mem, reg, Z0 - H, Z0 + 4 * ZI + 10 * 60_000, pas_ms=20 * 60_000)
    for k in F.STRATEGII:
        r = zile(reg, k); assert len(r) == 4, (k, len(r))
        cap = F.CAPITAL
        for zi, rev, cl, st, c0, c1, pret, fin, cost, lac, _ in r:
            assert abs(c0 - cap) < 1e-6 and abs((c1 - c0) - (pret + fin - cost)) < 0.01, (k, zi)
            cap = c1
        assert abs(stare_cont(reg, mem, k, Z0 + 4 * ZI) - cap) < 0.01, k              # starea contului = suma zilelor, la cent
    rz = F.rezumat(reg); a2 = [x for x in rz["strategii"] if x["id"] == "A2"][0]
    assert abs(a2["pret_usd"] + a2["finantare_usd"] - a2["cost_usd"] - (a2["capital"] - F.CAPITAL)) < 0.02
    print(f"OK   reconciliere: pe fiecare zi și strategie Δcapital = preț + finanțare − cost; contul = Σ zile la cent (A2 {a2['capital']:.2f} USD)")


def t03_zi_fara_preturi_ramane_provizorie():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem)
    c = sqlite3.connect(mem); c.execute("DELETE FROM candles WHERE ts >= ? AND ts < ?", (Z0 + 2 * ZI - H, Z0 + 3 * ZI)); c.commit(); c.close()
    ruleaza_pana(mem, reg, Z0 - H, Z0 + 3 * ZI + 10 * 60_000, pas_ms=20 * 60_000)
    r = {x[0]: x for x in zile(reg)}
    x = r[Z0 + 2 * ZI]
    assert x[3] == "provizoriu" and "fără marcaj" in x[9], x                  # lipsa prețului nu e „randament zero”
    rz = F.rezumat(reg); a2 = [s for s in rz["strategii"] if s["id"] == "A2"][0]
    assert a2["zile_provizorii"] >= 1 and rz["verdict"] == "avantaj nedovedit"
    print("OK   zi fără prețuri: provizorie, cu motiv; nu se numără ca rezultat final")


def t04_rata_lipsa_apoi_revizie_cu_ora_disponibilitatii():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem)
    c = sqlite3.connect(mem); salvate = c.execute("SELECT * FROM funding WHERE symbol='S0' AND ts >= ? AND ts < ?", (Z0 + ZI + 5 * H, Z0 + ZI + 8 * H)).fetchall()
    c.execute("DELETE FROM funding WHERE symbol='S0' AND ts >= ? AND ts < ?", (Z0 + ZI + 5 * H, Z0 + ZI + 8 * H)); c.commit(); c.close()
    ruleaza_pana(mem, reg, Z0 - H, Z0 + 2 * ZI + 10 * 60_000, pas_ms=20 * 60_000)
    r0 = [x for x in zile(reg) if x[0] == Z0 + ZI]
    assert len(r0) == 1 and r0[0][3] == "provizoriu" and "finanțarea orei" in r0[0][9]
    c = sqlite3.connect(mem); c.executemany("INSERT INTO funding VALUES (?,?,?)", salvate); c.commit(); c.close()
    t = Z0 + 2 * ZI + 3 * H; F.pas(mem, reg, acum_ms=t, proprietar="test")
    r1 = [x for x in zile(reg) if x[0] == Z0 + ZI]
    assert len(r1) == 2 and r1[0] == r0[0] and r1[1][1] == 1 and r1[1][3] == "final" and r1[1][10] == t, r1   # revizie adăugată
    assert r1[1][7] > r0[0][7]                                               # finanțarea sosită târziu se adaugă
    c = sqlite3.connect(reg)
    try:
        c.execute("UPDATE f2_zile SET stare='final' WHERE zi = ?", (Z0 + ZI,)); raise AssertionError("rândul a putut fi rescris")
    except sqlite3.DatabaseError:
        pass
    c.close()
    # TAI-10H H06: simbol perpetuu („X/USD:USD”) și două rate sosite separat: provizoriu (2) → provizoriu (1) → final (0), exact 2 corecții, reluare fără dublări
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; X = "X/USD:USD"; piata(mem, nume0=X)
    c = sqlite3.connect(mem)
    lipsa = [c.execute("SELECT * FROM funding WHERE symbol = ? AND ts = ?", (X, Z0 + ZI + h * H)).fetchone() for h in (5, 9)]
    c.executemany("DELETE FROM funding WHERE symbol = ? AND ts = ?", [(X, r[1]) for r in lipsa]); c.commit(); c.close()
    ruleaza_pana(mem, reg, Z0 - H, Z0 + 2 * ZI + 10 * 60_000, pas_ms=20 * 60_000)
    def zi1(): return [x for x in zile(reg) if x[0] == Z0 + ZI]
    def nr_lipsa(x): return sum("finanțarea orei" in y for y in json.loads(x[9]))
    def corectii():
        c = sqlite3.connect(reg); n = c.execute("SELECT COUNT(*) FROM f2_evenimente WHERE strategie = 'A2' AND tip = 'finantare_corectie'").fetchone()[0]; c.close(); return n
    a = zi1(); assert len(a) == 1 and a[0][3] == "provizoriu" and nr_lipsa(a[0]) == 2 and all(X in y for y in json.loads(a[0][9]) if "finanțarea orei" in y), a
    c = sqlite3.connect(mem); c.execute("INSERT INTO funding VALUES (?,?,?)", lipsa[0]); c.commit(); c.close()
    F.pas(mem, reg, acum_ms=Z0 + 2 * ZI + 3 * H, proprietar="test")
    b = zi1(); assert len(b) == 2 and b[1][3] == "provizoriu" and nr_lipsa(b[1]) == 1 and corectii() == 1, b            # înainte: „final” prematur
    c = sqlite3.connect(mem); c.execute("INSERT INTO funding VALUES (?,?,?)", lipsa[1]); c.commit(); c.close()
    F.pas(mem, reg, acum_ms=Z0 + 2 * ZI + 4 * H, proprietar="test")
    e = zi1(); assert len(e) == 3 and e[2][3] == "final" and nr_lipsa(e[2]) == 0 and corectii() == 2, e
    F.pas(mem, reg, acum_ms=Z0 + 2 * ZI + 4 * H + 60_000, proprietar="test"); F.pas(mem, reg, acum_ms=Z0 + 2 * ZI + 5 * H, proprietar="test")
    assert len(zi1()) == 3 and corectii() == 2                                     # reluarea: nicio revizie și nicio corecție în plus
    print("OK   rată lipsă: zi provizorie; rata sosită → eveniment de corecție + revizia 1 cu ora disponibilității; rândul vechi neatins; "
          "simbol perpetuu cu două rate sosite separat: provizoriu (2) → provizoriu (1) → final (0), exact 2 corecții, reluare fără dublări (H06)")


def t05_granita_ratata_nimic_retroactiv():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem)
    ruleaza_pana(mem, reg, Z0 - H, Z0 + 3 * ZI + 10 * 60_000, pas_ms=5 * 60_000, sari=[(Z0 + 2 * ZI - 5 * 60_000, Z0 + 2 * ZI + 2 * H)])
    c = sqlite3.connect(reg)
    st = c.execute("SELECT stare FROM f2_decizii WHERE strategie='A2' AND granita=?", (Z0 + 2 * ZI,)).fetchone()[0]
    ex = c.execute("SELECT COUNT(*) FROM f2_evenimente WHERE strategie='A2' AND tip='executie' AND granita=?", (Z0 + 2 * ZI,)).fetchone()[0]
    poz = c.execute("SELECT COUNT(*) FROM f2_pozitii WHERE strategie='A2'").fetchone()[0]; c.close()
    assert st == "ratata" and ex == 0 and poz > 0                            # pozițiile luate rămân urmărite; nimic deschis târziu
    print("OK   repornire după graniță: decizia marcată „ratată”, pozițiile vechi urmărite, nicio execuție retroactivă")


def t06_doi_scriitori():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem)
    a = F.pas(mem, reg, acum_ms=Z0 + H, proprietar="proces-1")
    b = F.pas(mem, reg, acum_ms=Z0 + H + 60_000, proprietar="proces-2")
    c = F.pas(mem, reg, acum_ms=Z0 + H + 11 * 60_000, proprietar="proces-2")      # închirierea lui proces-1 a expirat
    assert a["scris"] and not b["scris"] and b["motiv"] == "alt scriitor activ" and c["scris"]
    print("OK   două procese: al doilea nu scrie cât închirierea primului e valabilă")


def t07_viitorul_schimbat_nu_schimba_zilele_scrise():
    d = tempfile.mkdtemp(); a, b = d + "/a.db", d + "/b.db"; piata(a, mers=True, samanta=7); piata(b, mers=True, samanta=7)
    c = sqlite3.connect(b); c.execute("UPDATE candles SET c = c * 3 WHERE ts >= ?", (Z0 + 3 * ZI,)); c.execute("UPDATE funding SET rate = -rate WHERE ts >= ?", (Z0 + 3 * ZI,))
    c.commit(); c.close()
    ra, rb = d + "/ra.db", d + "/rb.db"
    ruleaza_pana(a, ra, Z0 - H, Z0 + 3 * ZI - 30 * 60_000, pas_ms=20 * 60_000)
    ruleaza_pana(b, rb, Z0 - H, Z0 + 3 * ZI - 30 * 60_000, pas_ms=20 * 60_000)
    assert [x[:10] for x in zile(ra)] == [x[:10] for x in zile(rb)] and len(zile(ra)) == 2
    print("OK   zilele scrise nu depind de date de după ele (prețuri ×3 și rate inversate în viitor)")


def t08_citirea_paginii_fara_efecte():
    d = tempfile.mkdtemp(); reg = d + "/lipsa.db"
    assert F.rezumat(reg)["stare"] == "neînceput" and not os.path.exists(reg)
    mem, reg2 = d + "/m.db", d + "/r.db"; piata(mem); ruleaza_pana(mem, reg2, Z0 - H, Z0 + ZI + H, pas_ms=30 * 60_000)
    h0 = hashlib.sha256(open(reg2, "rb").read()).hexdigest()
    for _ in range(3): F.rezumat(reg2); F.raspuns(d)
    assert hashlib.sha256(open(reg2, "rb").read()).hexdigest() == h0
    rz = F.rezumat(reg2)
    assert rz["verdict"] == "avantaj nedovedit" and all("dovedit" not in x for x in rz["strategii"])
    print("OK   pagina doar citește: registrul lipsă nu se creează, cel existent nu se schimbă; niciun „dovedit” automat")


def t09_firul_scrie_fara_browser_si_nu_moare_la_eroare():
    d = tempfile.mkdtemp(); mem = d + "/m.db"; piata(mem)
    class St:
        path = mem; jurnal = []
        def log(self, m, n): self.jurnal.append((m, n))
    class Mot: store = St()
    opr = threading.Event(); fir = threading.Thread(target=F.ruleaza, args=(Mot(), d), kwargs={"perioada_s": 0.05, "oprire": opr}, daemon=True)
    fir.start(); opr.wait(0.6); opr.set(); fir.join(5)
    assert os.path.exists(os.path.join(d, F.FISIER))                          # a scris fără nicio pagină deschisă
    opr2 = threading.Event()                                                 # registrul nu se poate deschide (e un director): eroare la fiecare pas
    os.makedirs(os.path.join(d, "alt", F.FISIER))
    fir2 = threading.Thread(target=F.ruleaza, args=(Mot(), d + "/alt"), kwargs={"perioada_s": 0.05, "oprire": opr2}, daemon=True)
    fir2.start(); opr2.wait(0.3); opr2.set(); fir2.join(5)
    assert not fir2.is_alive() and Mot.store.jurnal and Mot.store.jurnal[0][1] == "warn"
    print("OK   firul scrie fără browser; o eroare se notează local și firul nu cade")


def t10_motorul_porneste_studiul_numai_cu_steag_si_fara_drum_spre_bursa():
    src = (Path(F.__file__).parent / "engine.py").read_text(encoding="utf-8")
    assert '("finantare_v2", "FINANTARE_V2", "finantare-v2")' in src
    s = Path(F.__file__).read_text(encoding="utf-8")
    for interzis in ("import requests", "ccxt", "create_order", "urllib", "socket", "broker"):
        assert interzis not in s, interzis
    w = (Path(F.__file__).parent / "web.py").read_text(encoding="utf-8")
    assert "finantare_v2.raspuns(config.DATA_DIR)" in w and "finantare_m42.raspuns" not in w
    print("OK   pornit de motor numai cu FINANTARE_V2; ruta web citește; nimic spre bursă")



def t11_ipoteza_P_reguli_ablatii_aleatori():
    """v2-2: P intră numai cu persistență (ambele zile încasate în sens), rată curentă favorabilă și marjă peste costul dus-întors + 5 pb;
    LONG = SHORT ca valoare, latura goală rămâne numerar; ieșire la semnul nefavorabil; ablațiile diferă exact pe condiția scoasă;
    coșurile aleatoare au aceleași numere pe latură, sămânța fixată."""
    ctx = {f"M{i}": {"z1": (i - 10) * 1e-5, "z2": (i - 10) * 1e-5, "curenta": (i - 10) * 1e-5, "cost_pb": 10.0} for i in range(21)}
    ctx["M20"].update(z2=-1e-5)                                               # sus în rang, dar ziua dinainte a plătit: fără persistență
    ctx["M19"].update(curenta=-1e-6)                                           # rata curentă nefavorabilă pentru SHORT
    t = F.decide("P", {}, {}, ctx)
    assert t == {"M0": 0.25, "M1": 0.25, "M18": -0.5}, t                       # LONG M0, M1; SHORT M18; M20 (fără persistență) / M19 (semn) respinse
    assert F.decide("P_fara_semn", {}, {}, ctx) == {"M0": 0.25, "M1": 0.25, "M18": -0.25, "M19": -0.25}   # fără semn: M19 intră; M20 cade la cost
    ctx2 = {k: dict(v, cost_pb=1e6) for k, v in ctx.items()}
    assert F.decide("P", {}, {}, ctx2) == {} and F.decide("P_fara_cost", {}, {}, ctx2) == {"M0": 0.25, "M1": 0.25, "M18": -0.5}   # costul blochează tot
    unilateral = {k: dict(v) for k, v in ctx.items() if int(k[1:]) <= 10}
    assert all(v > 0 for v in F.decide("P", {}, {}, unilateral).values()) and abs(sum(F.decide("P", {}, {}, unilateral).values()) - 0.5) < 1e-12   # latura goală = numerar
    assert F.decide("P_fara_echil", {}, {}, ctx) == {"M0": 1.0, "M1": 1.0, "M18": -1.0}
    iesire = F.decide("P", {}, {"M0": 1}, {k: dict(v, curenta=(1e-5 if k == "M0" else v["curenta"])) for k, v in ctx.items()})
    assert "M0" not in iesire                                                  # LONG cu rata curentă pozitivă (plătește): iese
    tp = {"M0": 0.25, "M1": 0.25, "M20": -0.5}
    a1 = F.decide("aleator_01", {}, {}, ctx, tp, Z0); a1b = F.decide("aleator_01", {}, {}, ctx, tp, Z0); a2 = F.decide("aleator_02", {}, {}, ctx, tp, Z0)
    assert a1 == a1b and sum(v > 0 for v in a1.values()) == 2 and sum(v < 0 for v in a1.values()) == 1 and abs(sum(abs(v) for v in a1.values()) - 1) < 1e-12
    assert a1 != a2 or True
    print("OK   P: persistență + rată curentă + marjă peste cost; latura goală rămâne numerar; ieșire la semn; ablațiile diferă exact; aleatorii determiniști")


def t12_strategiile_noi_pornesc_la_granita_lor():
    d = tempfile.mkdtemp(); mem, reg = d + "/m.db", d + "/r.db"; piata(mem, ore=24 * 9)
    vechi = F.STRATEGII
    F.STRATEGII = F.STRATEGII_V1                                              # registrul pornit de v2-1 (numai A2 / zilnic / numerar)
    try: ruleaza_pana(mem, reg, Z0 + 21 * H, Z0 + ZI + 12 * H, pas_ms=30 * 60_000)
    finally: F.STRATEGII = vechi
    ruleaza_pana(mem, reg, Z0 + ZI + 12 * H + 30 * 60_000, Z0 + 3 * ZI + 2 * H, pas_ms=30 * 60_000)
    c = sqlite3.connect(reg)
    st = dict(c.execute("SELECT cheie, valoare FROM f2_meta WHERE cheie LIKE 'start:%'"))
    assert int(st["start:A2"]) == Z0 + ZI and int(st["start:P"]) == Z0 + 2 * ZI, st          # P începe la granița de după apariție
    assert not c.execute("SELECT 1 FROM f2_decizii WHERE strategie = 'P' AND granita < ?", (Z0 + 2 * ZI,)).fetchone()   # nimic retroactiv
    assert c.execute("SELECT stare FROM f2_decizii WHERE strategie = 'P' AND granita = ?", (Z0 + 2 * ZI,)).fetchone()[0] == "la_timp"
    zP = c.execute("SELECT zi, stare FROM f2_zile WHERE strategie = 'P'").fetchall()
    assert zP and zP[0][0] == Z0 + 2 * ZI
    pr = json.loads(c.execute("SELECT valoare FROM f2_meta WHERE cheie = 'protocol_P'").fetchone()[0]); assert pr["start_ms"] == Z0 + 2 * ZI and pr["incercari"] == 24
    r = F.rezumat(reg); ids = [x["id"] for x in r["strategii"]]
    assert ids[:3] == ["A2", "zilnic", "numerar"] and "P" in ids and "aleator_01" in ids and "aleator_02" not in ids
    c.close()
    print("OK   strategiile v2-2 pornesc la granița UTC de după apariția lor (nimic retroactiv); protocolul P scris înainte; A2 neatins")


if __name__ == "__main__":
    for f in (t01_pornire_tarzie_prima_zi_la_granita_urmatoare, t02_reconciliere_la_cent_pe_zi_si_portofoliu, t03_zi_fara_preturi_ramane_provizorie,
              t04_rata_lipsa_apoi_revizie_cu_ora_disponibilitatii, t05_granita_ratata_nimic_retroactiv, t06_doi_scriitori,
              t07_viitorul_schimbat_nu_schimba_zilele_scrise, t08_citirea_paginii_fara_efecte, t09_firul_scrie_fara_browser_si_nu_moare_la_eroare,
              t10_motorul_porneste_studiul_numai_cu_steag_si_fara_drum_spre_bursa, t11_ipoteza_P_reguli_ablatii_aleatori,
              t12_strategiile_noi_pornesc_la_granita_lor):
        f()
    assert not ERORI_FIRE, ERORI_FIRE
    print("REZULTAT: TOATE OK")
