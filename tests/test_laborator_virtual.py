"""Laboratorul virtual (mandatul rev. 2): R07 pe ultima bară completă ↔ redarea în lot, observația scrisă înainte și imuabilă,
restart fără dubluri, ora ratată fără execuție retroactivă, prima cotație DUPĂ scriere, nivelul 1, ieșiri (stop / țintă / 30 h,
gap, aceeași bară = stop), finanțarea pe segmente, martorii, candidatul de învățare, numai citire din memorie, fără drum spre bursă."""
import json
import os
import sqlite3
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import laborator_virtual as LV  # noqa: E402
from pariuai import scalp_reguli as R  # noqa: E402

H, M = LV.H, LV.M
SYM = "BTC/USD:USD"
ERORI = []
threading.excepthook = lambda a: ERORI.append(repr(a.exc_value))


def serie(sens=1, n=102, t0=1_797_000_000_000 // H * H - 200 * H):
    """Opt bare strânse lângă maximul ultimelor 20, media urcă, ultima bară străpunge (oglindit pentru SHORT)."""
    c = [98.0 + 0.002 * i for i in range(n)]
    c[-9:-1] = [100.0] * 8; c[-1] = 101.0
    h = [v + (0.10 if n - 9 <= i < n - 1 else 0.6) for i, v in enumerate(c)]
    l = [v - (0.10 if n - 9 <= i < n - 1 else 0.6) for i, v in enumerate(c)]
    if sens < 0:
        c = [200 - x for x in c]; h, l = [200 - x for x in l], [200 - x for x in h]
    o = [c[0]] + c[:-1]
    o = [min(max(oo, ll), hh) for oo, ll, hh in zip(o, l, h)]
    return [(t0 + i * H, o[i], h[i], l[i], c[i], 5.0) for i in range(n)]


def memorie(cale, randuri, sym=SYM, minute=(), rate=()):
    c = sqlite3.connect(cale)
    c.executescript("CREATE TABLE IF NOT EXISTS candles (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));"
                    "CREATE TABLE IF NOT EXISTS candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));"
                    "CREATE TABLE IF NOT EXISTS funding (symbol TEXT, ts INTEGER, rate REAL, PRIMARY KEY (symbol, ts));")
    c.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", [(sym,) + r for r in randuri])
    c.executemany("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)", [(sym,) + r for r in minute])
    c.executemany("INSERT OR REPLACE INTO funding VALUES (?,?,?)", [(sym,) + r for r in rate])
    c.commit(); c.close()


def cot(bid, ask, ts_s, size=1e9):
    return {"cotatie_bilaterala": True, "bid": bid, "ask": ask, "mid": (bid + ask) / 2, "ts_primit": ts_s, "bid_size": size, "ask_size": size, "last": (bid + ask) / 2}


def mediu(sens=1):
    d = tempfile.mkdtemp(); rr = serie(sens); memorie(d + "/m.db", rr)
    bara = rr[-1][0]
    return d, d + "/m.db", d + "/lv.db", bara


def pas_la(mem, db, acum_ms, tickers=None):
    return LV.pas(mem, db, acum_ms, tickers or {}, "test", 1.0, ceas=lambda: int(acum_ms))      # ceasul simulat al testului


def t01_paritatea_flux_lot():
    for sens in (1, -1):
        rr = serie(sens); b = R.Bare([r[0] // 1000 for r in rr], [r[1] for r in rr], [r[2] for r in rr], [r[3] for r in rr], [r[4] for r in rr], [r[5] for r in rr], 3600)
        s, d, dov = LV.semnal_flux(b)
        assert s == sens and d > 0 and dov["amprenta"]
        for x in (10.0, 500.0):                                                    # lotul vede semnalul abia cu două bare în plus, oricare ar fi ele
            ext = rr + [(rr[-1][0] + k * H, x, x * 1.01, x * 0.99, x, 5.0) for k in range(1, 3)]
            bb = R.Bare([r[0] // 1000 for r in ext], [r[1] for r in ext], [r[2] for r in ext], [r[3] for r in ext], [r[4] for r in ext], [r[5] for r in ext], 3600)
            assert R.semnale(bb, R.Ind(bb), "R07")[-1] == (101, sens, d)
        lung = serie(sens, n=400)                                                  # istoricul lung de referință dă același semnal ca fereastra de 102
        bl = R.Bare([r[0] // 1000 for r in lung], [r[1] for r in lung], [r[2] for r in lung], [r[3] for r in lung], [r[4] for r in lung], [r[5] for r in lung], 3600)
        assert R.r07(bl.n - 1, bl, R.Ind(bl))[0] == sens
    print("OK   paritate: r07 pe ultima bară completă = semnale() în lot (care așteaptă două bare), ambele sensuri; istoric lung = fereastra de 102")


def t02_observatia_inainte_imuabila_restart_ratata():
    d, mem, db, bara = mediu()
    pas_la(mem, db, bara + H - 2 * H)                                              # prima rulare fixează protocolul și T0 (ora următoare)
    c = sqlite3.connect(db); T0 = json.loads(c.execute("SELECT v FROM lv_meta WHERE k='protocol'").fetchone()[0])["T0_ms"]; c.close()
    assert T0 == bara                                                              # bara închisă la T0 + 1h e observată
    r = pas_la(mem, db, bara + H + LV.GRATIE_MS)
    assert r["semnale"] == 1
    c = sqlite3.connect(db)
    o = c.execute("SELECT decizie, semnal, ts_scriere, lista FROM lv_observatii WHERE simbol = ?", (SYM,)).fetchone()
    assert o[0] == "intrare" and o[1] == 1 and o[3] == "original"
    assert c.execute("SELECT COUNT(*) FROM lv_observatii").fetchone()[0] == len(LV.ORIGINAL) + len(LV.SUPLIMENTAR)
    assert c.execute("SELECT COUNT(*) FROM lv_observatii WHERE decizie = 'date incomplete'").fetchone()[0] == len(LV.ORIGINAL) + len(LV.SUPLIMENTAR) - 1
    try: c.execute("UPDATE lv_observatii SET semnal = -1"); assert False
    except sqlite3.DatabaseError as ex: assert "imuabil" in str(ex)
    try: c.execute("UPDATE lv_decizii SET sens = -sens"); assert False
    except sqlite3.DatabaseError as ex: assert "imuabil" in str(ex)
    dec = dict(c.execute("SELECT portofoliu, sens FROM lv_decizii").fetchall())
    vol = c.execute("SELECT decizie, motiv FROM lv_decizii WHERE portofoliu = 'R07_volum'").fetchone(); c.close()
    assert vol[0] == "refuz" and "volum relativ" in vol[1]                         # seria v2 (H-V1): volumul barei = media → refuz
    assert dec["R07"] == 1 and dec["R07_invers"] == -1 and dec["R07_aleator"] == LV.sens_aleator(f"{LV.REGULA}|{SYM}|{bara}") and dec["R07_invatare"] == 1
    pas_la(mem, db, bara + H + LV.GRATIE_MS + 30_000)                              # restart / duplicat: nimic nou
    c = sqlite3.connect(db); assert c.execute("SELECT COUNT(*) FROM lv_decizii").fetchone()[0] == 5; c.close()
    d2, mem2, db2, bara2 = mediu()
    pas_la(mem2, db2, bara2 - H)
    pas_la(mem2, db2, bara2 + H + 40 * M)                                          # citită la 40 min după închidere: ratată, numai ipotetic
    c = sqlite3.connect(db2)
    assert c.execute("SELECT decizie FROM lv_observatii WHERE simbol = ?", (SYM,)).fetchone()[0] == "ratata"
    assert set(r[0] for r in c.execute("SELECT ipotetic FROM lv_pozitii")) == {1}; c.close()
    print("OK   observația scrisă înaintea rezultatului, imuabilă; restart fără dubluri; universul complet (lipsa datelor = „date incomplete”); ora ratată = ipotetic")


def t03_prima_cotatie_dupa_scriere_si_iesirile():
    d, mem, db, bara = mediu()
    pas_la(mem, db, bara - H)
    t = bara + H + LV.GRATIE_MS
    pas_la(mem, db, t, {SYM: cot(100.9, 101.1, (t - 5000) / 1000)})               # cotația e dinaintea scrierii: nu se folosește
    c = sqlite3.connect(db); assert c.execute("SELECT COUNT(*) FROM lv_pozitii WHERE stare = 'asteapta_cotatie'").fetchone()[0] == 5; c.close()
    t2 = t + 3000
    pas_la(mem, db, t2, {SYM: cot(100.9, 101.1, t2 / 1000, size=1e-6)})
    c = sqlite3.connect(db)
    p = dict(c.execute("SELECT d.portofoliu, p.pret_intrare FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id").fetchall())
    assert p["R07"] == 101.1 and p["R07_invers"] == 100.9                          # LONG la ask, SHORT la bid
    lat, ad, q, dist, st, ti = c.execute("SELECT p.latenta_ms, p.adancime, p.cantitate, d.distanta, p.stop, p.tinta FROM lv_pozitii p JOIN lv_decizii d "
                                         "ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone()
    assert lat > 0 and ad.startswith("peste") and abs((101.1 - st) - dist) < 1e-9 and abs((ti - 101.1) - dist) < 1e-9
    risc = 101.1 * q * (dist / 101.1 + 2 * LV.FEE + 0.2 / 101.0 + LV.SALT); assert abs(risc - 100.0) < 1e-6
    c.close()
    t3 = t2 + 10 * M                                                               # ținta atinsă pe cotație: LONG iese, SHORT (invers) e oprit
    pas_la(mem, db, t3, {SYM: cot(ti + 0.01, ti + 0.2, t3 / 1000)})
    c = sqlite3.connect(db)
    rez = dict(c.execute("SELECT d.portofoliu, p.motiv_iesire FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id").fetchall())
    assert rez["R07"] == "țintă" and rez["R07_invers"] == "stop", rez
    br, com, net, fin = c.execute("SELECT p.brut, p.comisioane, p.net, p.finantare FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone()
    assert abs(br - q * dist) < 1e-9 and abs(com + q * (101.1 + ti) * LV.FEE) < 1e-9 and abs(net - (br + com + fin)) < 1e-12
    assert c.execute("SELECT COUNT(*) FROM lv_diagnostice WHERE orizont = '5m'").fetchone()[0] >= 1; c.close()
    print("OK   prima cotație bilaterală DUPĂ scriere (latența, nivelul 1 marcat); LONG la ask, SHORT la bid; risc = bugetul; țintă 1:1 / stop; comisioane pe ambele laturi")


def t07_regula_temporala_unica_a_intrarii():
    """TAI-10H H04: pentru decizia scrisă la T, intrarea cere T < ts_primit ≤ min(acum, T + 900 000 ms) și prospețimea; ambele sensuri."""
    lim = LV.FARA_COTATIE_MS
    for sens in (1, -1):
        def stari(db):
            c = sqlite3.connect(db); r = dict(c.execute("SELECT d.portofoliu, p.stare FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id").fetchall()); c.close(); return r
        def ts_dec(db):
            c = sqlite3.connect(db); v = c.execute("SELECT ts_decizie FROM lv_decizii WHERE portofoliu = 'R07'").fetchone()[0]; c.close(); return v
        # (a) la T nu se deschide nimic (recepția egală cu T nu e „după”); (b) la T + 900 000 ms o cotație validă deschide
        d, mem, db, bara = mediu(sens); pas_la(mem, db, bara - H)
        T = bara + H + LV.GRATIE_MS; pas_la(mem, db, T, {SYM: cot(100.9, 101.1, T / 1000)} if sens > 0 else {SYM: cot(98.9, 99.1, T / 1000)})
        assert ts_dec(db) == T and set(stari(db).values()) == {"asteapta_cotatie"}, stari(db)
        q = cot(100.9, 101.1, (T + lim) / 1000) if sens > 0 else cot(98.9, 99.1, (T + lim) / 1000)
        pas_la(mem, db, T + lim, {SYM: q})
        st = stari(db); assert st["R07"] == "deschisa" and st["R07_invers"] == "deschisa", st
        c = sqlite3.connect(db); assert c.execute("SELECT MIN(ts_cotatie), MAX(ts_cotatie) FROM lv_pozitii WHERE stare = 'deschisa'").fetchone() == (T + lim, T + lim); c.close()
        # (c) prima cotație la T + 900 001 ms: decizia rămâne neexecutată
        d, mem, db, bara = mediu(sens); pas_la(mem, db, bara - H)
        T = bara + H + LV.GRATIE_MS; pas_la(mem, db, T)
        q = cot(100.9, 101.1, (T + lim + 1) / 1000) if sens > 0 else cot(98.9, 99.1, (T + lim + 1) / 1000)
        pas_la(mem, db, T + lim + 1, {SYM: q})
        st = stari(db); assert set(st.values()) == {"neexecutata"}, st
        # (d) o cotație din viitor (recepție la 1 s după ora evaluării) nu deschide nimic înainte de recepție; la recepție deschide
        d, mem, db, bara = mediu(sens); pas_la(mem, db, bara - H)
        T = bara + H + LV.GRATIE_MS; pas_la(mem, db, T)
        q = cot(100.9, 101.1, (T + 2000) / 1000) if sens > 0 else cot(98.9, 99.1, (T + 2000) / 1000)
        pas_la(mem, db, T + 1000, {SYM: q})
        assert set(stari(db).values()) == {"asteapta_cotatie"}, stari(db)
        pas_la(mem, db, T + 2000, {SYM: q})
        st = stari(db); assert st["R07"] == "deschisa" and st["R07_invers"] == "deschisa", st
        # o cotație viitoare nu închide nici poziția deschisă (urmărirea cere recepția ≤ acum)
        c = sqlite3.connect(db); ti, stp = c.execute("SELECT tinta, stop FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone(); c.close()
        dincolo = (ti + 0.5) if sens > 0 else (ti - 0.5)
        pas_la(mem, db, T + 5000, {SYM: cot(dincolo - 0.1, dincolo + 0.1, (T + 6000) / 1000)})
        assert stari(db)["R07"] == "deschisa"
    print("OK   regula temporală unică a intrării (H04): la T nimic; la T + 900 000 ms deschide; prima cotație la T + 900 001 ms = neexecutată; "
          "cotația din viitor nu deschide și nu închide înainte de recepție; LONG și SHORT")


def t08_volumul_relativ_cere_21_de_volume_observate():
    """TAI-10H H05: VR-ul H-V1 cere toate cele 21 de volume; orice NULL → „date insuficiente” (fără intrare, fără refuz ipotetic în grupele
    de volum); zero observat rămâne valid; pe date complete 145 / 100 rămâne sub prag și 150 / 100 trece."""
    v = [100.0] * 20
    assert abs(LV.volum_relativ(v + [145.0], 20)[0] - 1.45) < 1e-12 and LV.volum_relativ(v + [150.0], 20)[0] >= LV.PRAG_VR
    assert LV.volum_relativ([None] + v[1:] + [145.0], 20) == (None, "date insuficiente: volum lipsă în cele 21 de bare")
    assert LV.volum_relativ(v + [float("nan")], 20)[0] is None
    assert abs(LV.volum_relativ([0.0] + v[1:] + [145.0], 20)[0] - 145.0 / 95.0) < 1e-12              # zero observat: valid
    def decizii(vol_ultim, vol_lipsa=None, vol_zero=None):
        d = tempfile.mkdtemp(); rr = [list(r) for r in serie()]
        for k in range(len(rr) - 21, len(rr) - 1): rr[k][5] = 100.0
        rr[-1][5] = vol_ultim
        if vol_lipsa is not None: rr[len(rr) - 1 - vol_lipsa][5] = None
        if vol_zero is not None: rr[len(rr) - 1 - vol_zero][5] = 0.0
        memorie(d + "/m.db", [tuple(r) for r in rr]); bara = rr[-1][0]
        pas_la(d + "/m.db", d + "/lv.db", bara - H); pas_la(d + "/m.db", d + "/lv.db", bara + H + LV.GRATIE_MS)
        c = sqlite3.connect(d + "/lv.db")
        dec = {p: (x, m) for p, x, m in c.execute("SELECT portofoliu, decizie, motiv FROM lv_decizii")}
        poz = {p for (p,) in c.execute("SELECT d.portofoliu FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id")}
        r = LV.rezumat(d + "/lv.db", bara + H + LV.GRATIE_MS + 1000)["portofolii"]["de la T0"]["R07_volum"]
        c.close(); return dec, poz, r
    dec, poz, _ = decizii(145.0); assert dec["R07_volum"][0] == "refuz" and "1.45" in dec["R07_volum"][1], dec
    dec, poz, _ = decizii(150.0); assert dec["R07_volum"][0] == "intrare", dec
    for k in (1, 10, 20):                                                                             # orice volum NULL din cele 20 anterioare
        dec, poz, r = decizii(145.0, vol_lipsa=k)
        assert dec["R07_volum"] == ("date insuficiente", "date insuficiente: volum lipsă în cele 21 de bare"), dec
        assert "R07_volum" not in poz and dec["R07"][0] == "intrare" and "R07" in poz                 # R07 nu folosește volumul
        assert r["date_insuficiente"] == 1 and r["refuzuri_ipotetice"] == 0 and r["intrari"] == 0, r
    dec, poz, _ = decizii(None); assert dec["R07_volum"][0] == "date insuficiente"                  # volumul barei curente lipsă
    dec, poz, _ = decizii(145.0, vol_zero=5); assert dec["R07_volum"][0] == "intrare", dec            # 145 / 95 ≥ 1,5: zero observat e valid
    print("OK   VR (H-V1) cere 21 de volume observate: NULL → date insuficiente, fără intrare și fără refuz ipotetic; zero observat valid; 145 sub prag, 150 trece")


def t04_reconstituire_gap_aceeasi_bara_finantare():
    d, mem, db, bara = mediu()
    pas_la(mem, db, bara - H)
    t = bara + H + LV.GRATIE_MS; pas_la(mem, db, t)
    pas_la(mem, db, t + 2000, {SYM: cot(100.9, 101.1, (t + 2000) / 1000)})
    c = sqlite3.connect(db)
    st, ti, tc = c.execute("SELECT p.stop, p.tinta, p.ts_cotatie FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone(); c.close()
    m0 = (tc // M + 1) * M
    minute = [(m0 + k * M, 101.0, 101.2, 100.95, 101.05, 1.0) for k in range(150)] + [(m0 + 150 * M, 101.0, ti + 0.5, st - 0.5, 101.0, 1.0)]
    memorie(mem, [], minute=minute, rate=[(L, 0.0001) for L in range(tc // H * H, (m0 + 151 * M) // H * H + H, H)])
    pas_la(mem, db, m0 + 160 * M)                                                  # firul a lipsit: traseul pe 1 minut, ținta+stop în aceeași bară = stop
    c = sqlite3.connect(db)
    m, rez, fin, lipsa, px = c.execute("SELECT p.motiv_iesire, p.rezolutie, p.finantare, p.finantare_ore_lipsa, p.pret_iesire FROM lv_pozitii p "
                                       "JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone()
    assert m.startswith("stop") and "prudent" in m and rez == "1 minut" and px == st and lipsa == 0 and fin < 0, (m, rez, fin, lipsa)
    c.close()
    d2, mem2, db2, bara2 = mediu(-1)                                               # SHORT, gap la deschidere peste stop → primul preț accesibil
    pas_la(mem2, db2, bara2 - H); t = bara2 + H + LV.GRATIE_MS; pas_la(mem2, db2, t)
    pas_la(mem2, db2, t + 2000, {SYM: cot(98.9, 99.1, (t + 2000) / 1000)})
    c = sqlite3.connect(db2); st2, tc2 = c.execute("SELECT p.stop, p.ts_cotatie FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone(); c.close()
    m1 = (tc2 // M + 1) * M
    memorie(mem2, [], minute=[(m1, st2 + 1.0, st2 + 1.2, st2 + 0.8, st2 + 1.1, 1.0)])
    pas_la(mem2, db2, m1 + 5 * M)
    c = sqlite3.connect(db2)
    m, px, lipsa = c.execute("SELECT p.motiv_iesire, p.pret_iesire, p.finantare_ore_lipsa FROM lv_pozitii p JOIN lv_decizii d ON d.id = p.decizie_id WHERE d.portofoliu = 'R07'").fetchone()
    assert m == "stop (gap la deschidere)" and px == st2 + 1.0 and lipsa >= 1; c.close()
    print("OK   firul absent: traseul pe 1 minut; ținta și stopul în aceeași bară = stop; gap = primul preț accesibil; finanțarea pe segmente, ora fără rată numărată")


def t05_invatare_numerar_capital_rezumat():
    d, mem, db, bara = mediu()
    pas_la(mem, db, bara - H)
    pas_la(mem, db, bara + H + LV.GRATIE_MS)
    c = sqlite3.connect(db)
    v = c.execute("SELECT versiune, exemple FROM lv_model").fetchone(); assert v[1] == 0 and v[0].startswith("inv-0-")
    c.close()
    t = bara + H + LV.GRATIE_MS + 2000
    pas_la(mem, db, t, {SYM: cot(100.9, 101.1, t / 1000)})
    r = LV.rezumat(db, t + 1000)
    f = r["portofolii"]["de la T0"]
    assert f["R07"]["intrari"] == 1 and f["R07"]["deschise"] == 1 and f["R07"]["net_usd"] is None
    assert set(r["capital"]) == set(LV.PORTOFOLII) and r["capital"]["R07"]["puncte"] >= 1 and r["T0_ms"] == bara
    assert LV.rezumat(tempfile.mkdtemp() + "/lipsa.db")["stare"] == "neînceput"
    print("OK   candidatul de învățare pornește fără exemple (versiunea în fiecare decizie); capitalul marcat pe oră, separat pe portofoliu; rezumat numai citire")


def t06_numai_citire_din_memorie_un_scriitor_fir():
    d, mem, db, bara = mediu()
    o1 = Path(mem).read_bytes()
    pas_la(mem, db, bara - H); pas_la(mem, db, bara + H + LV.GRATIE_MS)
    assert Path(mem).read_bytes() == o1
    c = sqlite3.connect(db); assert LV.inchiriaza(c, "alt", bara + H + LV.GRATIE_MS + 1) is False; c.close()
    assert LV.pas(mem, db, bara + H + LV.GRATIE_MS + 2, {}, "alt", 1.0, ceas=lambda: bara + H + LV.GRATIE_MS + 2)["stare"] == "alt scriitor activ"
    class St:
        path = mem; jurnal = []
        def log(self, m, n): self.jurnal.append((m, n))
    class Mot:
        store = St(); tickers = {}; s = {"risc_pe_tranzactie_pct": 1.0}
    dd = tempfile.mkdtemp()
    o = threading.Event(); f = threading.Thread(target=LV.ruleaza, args=(Mot(), dd), kwargs={"perioada_s": 0.05, "oprire": o}, daemon=True)
    f.start(); o.wait(0.5); o.set(); f.join(5)
    assert LV.raspuns(dd)["versiune"] == LV.VERSIUNE
    Mot.store.path = dd + "/lipsa/m.db"; o2 = threading.Event(); dd2 = tempfile.mkdtemp()
    f2 = threading.Thread(target=LV.ruleaza, args=(Mot(), dd2), kwargs={"perioada_s": 0.05, "oprire": o2}, daemon=True)
    f2.start(); o2.wait(0.3); o2.set(); f2.join(5)
    assert Mot.store.jurnal and Mot.store.jurnal[0][1] == "warn"
    import ast
    arb = ast.parse(Path(LV.__file__).read_text(encoding="utf-8"))
    importuri = {a.name for n in ast.walk(arb) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "") for n in ast.walk(arb) if isinstance(n, ast.ImportFrom)}
    assert importuri <= {"__future__", "hashlib", "json", "math", "random", "sqlite3", "statistics", "threading", "time", "pathlib", ""}, importuri
    cod = "".join(n.value for n in ast.walk(arb) if isinstance(n, ast.Constant) and isinstance(n.value, str) and n is not arb.body[0].value)
    for x in ("create_order", "INSERT INTO trades", "jurnal_contabil", "setari.json", "INSERT INTO candles", "UPDATE candles"):
        assert x not in cod, x
    e = (Path(LV.__file__).parent / "engine.py").read_text(encoding="utf-8"); assert '("laborator_virtual", "LABORATOR_VIRTUAL", "laborator-virtual")' in e
    print("OK   memorie.db neatinsă (numai citire); un singur scriitor; firul scrie fără browser și supraviețuiește erorilor; nimic spre bursă")


if __name__ == "__main__":
    for f in (t01_paritatea_flux_lot, t02_observatia_inainte_imuabila_restart_ratata, t03_prima_cotatie_dupa_scriere_si_iesirile,
              t04_reconstituire_gap_aceeasi_bara_finantare, t05_invatare_numerar_capital_rezumat, t06_numai_citire_din_memorie_un_scriitor_fir, t07_regula_temporala_unica_a_intrarii, t08_volumul_relativ_cere_21_de_volume_observate):
        f()
    assert not ERORI, ERORI
    print("REZULTAT: TOATE OK")
