import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 31 — S7 (mandatul 06 §5): fișa cardului „Azi”. `contabilitate_azi` (`azi-1`) + `/api/azi`.

Ce s-a văzut pe stație (12.12 06:45): cardul „Azi” = capital − `inceput_zi` (ziua UTC a motorului, referința fixată la
00:00:00,9 UTC = 02:00 ora României), procentul = Δ / referință; secțiunea „Astăzi” de dedesubt (mandatul 13) are rândul
„Azi (calendar)” de la 00:00 ora României. Pe 11.12 cele două „azi” diferă cu ~21 USD (fereastra 00:00–02:00 RO) și nimic
din pagină nu spune contul, ziua, numitorul sau diferența. Suma observată în trecut („cei 47 USD”, mandatul 06) nu se putea
reconstitui.

Adevăr cunoscut aici (iarnă, UTC+2; datele sunt în 1.12, deci în trecut la orice rulare): ziua calendaristică 1.12 începe la
30.11 22:00 UTC, ziua cardului la 1.12 00:00:00,9 UTC.
  • înainte de 22:00: capital inițial 10.000, realizat −95, comision −5 → numerar 9.900; o poziție valorează +5 la 22:00 → A = 9.905;
  • în fereastra 22:00 → reper: realizat −30, comision −2 (23:00); la reper poziția valorează +8 → referința 9.876 (fotografiată);
  • după reper: finanțare +1,5 (03:00), acoperire −4 și −0,5 (05:00), realizat +20 și comision −1 (06:00); acum (06:30) o poziție
    nouă valorează +3 → capital 9.887;
  ⇒ cardul +11,00 (= +20 − 1 + 1,5 − 4,5 − 5 + 0), procentul 11 / 9.876; „Azi (calendar)” −18,00; card − calendar = +29,00 =
    9.905 − 9.876 = −(−30 − 2 + 3) pe fereastră, rest 0,00.
  • la 05:30:20 cardul era −1,00 (poziția veche valora +10): reconstituit din fotografie + instantaneul de la 05:30:00;
    la 04:05 lipsesc instantaneele 04:00–04:10 → „insuficient”; pe 30.11 nu există fotografia referinței → „insuficient”.
  • după 22:00 UTC (00:30 ora României 2.12) cardul ține încă ziua UTC 1.12: fereastra referință → 22:00 e în card.
Pică pe codul vechi (`contabilitate_azi` lipsește, `/api/azi` nu există)."""
import gc
import json
import os
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
MIN = 60_000


def U(s):  # "2026-12-01 06:30:00" UTC -> ms
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp() * 1000)


L = U("2026-11-30 22:00:00")
T_REF = U("2026-12-01 00:00:00") + 900
ACUM = U("2026-12-01 06:30:00")
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        raise AssertionError("PICAT: " + m)
    n_ok += 1
    print("ok:", m)


def numerar_la(rows, t):
    return sum(s for ts, tip, s in rows if ts <= t)


def construieste(path):
    from pariuai import contabilitate_reper as CR
    con = sqlite3.connect(path)
    con.executescript("""
      CREATE TABLE equity (ts INTEGER, mode TEXT, equity REAL, PRIMARY KEY (ts, mode));
      CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER, mod TEXT, simbol TEXT, tip TEXT,
                                    suma_usd REAL, trade_id INTEGER, nota TEXT);
      CREATE TABLE trades (id INTEGER PRIMARY KEY, mode TEXT, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER,
                           entry REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, stop REAL, why TEXT);
    """)
    for sql in CR.SCHEMA:
        con.execute(sql)
    J = [(U("2026-11-29 00:00:00"), "capital_initial", 10000.0),
         (U("2026-11-29 01:00:00"), "pnl_realizat", -95.0), (U("2026-11-29 01:00:00"), "comision_iesire", -5.0),
         (U("2026-11-30 23:00:00"), "pnl_realizat", -30.0), (U("2026-11-30 23:00:00"), "comision_iesire", -2.0),
         (U("2026-12-01 03:00:00"), "finantare", 1.5),
         (U("2026-12-01 05:00:00"), "acoperire_pnl", -4.0), (U("2026-12-01 05:00:00"), "acoperire_comision", -0.5),
         (U("2026-12-01 06:00:00"), "pnl_realizat", 20.0), (U("2026-12-01 06:00:00"), "comision_iesire", -1.0)]
    for ts, tip, s in J:
        con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd) VALUES (?,?,?,?,?)", (ts, "simulare", "X/USD:USD", tip, s))
    jid = con.execute("SELECT MAX(id) FROM jurnal_contabil WHERE ts<=?", (T_REF,)).fetchone()[0]
    # reperul fotografiat: numerar 9.868 + poziția +8
    con.execute("INSERT INTO reper_zi (zi, ts, mod, capital, numerar, evaluare_pozitii, evaluare_acoperiri, jurnal_id_max, pozitii, motiv) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)", ("2026-12-01", T_REF, "simulare", 9876.0, 9868.0, 8.0, 0.0, jid,
                                                  json.dumps([{"tip": "pozitie", "symbol": "X/USD:USD", "evaluare_usd": 8.0}]), "zi_noua"))

    def ev(t):  # evaluarea pozițiilor deschise la clipa t (adevărul construit)
        if t < U("2026-11-30 22:00:00"):
            return 5.0
        if t < T_REF - 900:
            return 5.0 + 3.0 * (t - L) / (2 * H)             # 5 → 8 în fereastră
        if t < U("2026-12-01 05:30:00"):
            return 8.0
        if t < U("2026-12-01 06:00:00"):
            return 10.0
        return 3.0                                           # poziția nouă
    t = U("2026-11-30 20:00:00")
    while t <= ACUM:
        if not (U("2026-12-01 04:00:00") <= t < U("2026-12-01 04:10:00")):    # golul din instantanee
            con.execute("INSERT INTO equity VALUES (?,?,?)", (t // 1000, "simulare", round(numerar_la(J, t) + ev(t), 2)))
        t += MIN
    con.commit()
    con.close()
    return J


class _Store:
    def __init__(self, path):
        self.path = path


class _Broker:
    mode = "simulare"

    def __init__(self, cash):
        self.cash = cash
        self.positions = {"Y/USD:USD": {"side": 1, "size": 1.0, "entry": 100.0, "trade_id": 7}}
        self.hedges = {}

    def equity(self, prices):
        return round(self.cash + sum(p["side"] * p["size"] * (prices.get(s, p["entry"]) - p["entry"]) for s, p in self.positions.items()), 2)


d = tempfile.mkdtemp(prefix="pariuai_cont29_")
try:
    from pariuai import contabilitate_azi as CA
    from pariuai import web
    db = os.path.join(d, "memorie.db")
    J = construieste(db)
    num_acum = numerar_la(J, ACUM)
    ok(abs(num_acum - 9884.0) < 1e-9, f"numerarul de acum din registru = 9.884 ({num_acum})")
    inst = {"capital": 9887.0, "zi": "2026-12-01", "reper_zi": 9876.0, "capital_start": 10000.0, "reper_detaliu": None,
            "pozitii": {"Y/USD:USD": {"side": 1, "size": 1.0, "entry": 100.0}}, "acoperiri": {}, "preturi": {"Y/USD:USD": 103.0},
            "numerar": 9884.0}

    # 1) ora României fără tzdata: regula UE, comparată cu zoneinfo unde există
    ok(CA.decalaj_ro_ms(U("2026-03-29 00:59:59")) == 2 * H and CA.decalaj_ro_ms(U("2026-03-29 01:00:00")) == 3 * H
       and CA.decalaj_ro_ms(U("2026-10-25 00:59:59")) == 3 * H and CA.decalaj_ro_ms(U("2026-10-25 01:00:00")) == 2 * H,
       "trecerea la ora de vară / iarnă: ultima duminică din martie / octombrie, 01:00 UTC")
    ok(CA.miezul_noptii_ro(ACUM) == L and CA.miezul_noptii_ro(U("2026-07-01 12:00:00")) == U("2026-06-30 21:00:00")
       and CA.miezul_noptii_ro(U("2026-11-30 21:59:59")) == U("2026-11-29 22:00:00"), "miezul nopții ora României (iarnă / vară)")
    try:
        from zoneinfo import ZoneInfo
        tz = ZoneInfo("Europe/Bucharest")
        rau = 0
        for k in range(0, 3 * 365 * 24, 7):
            t = U("2025-01-01 00:30:00") + k * H
            loc = datetime.fromtimestamp(t / 1000, tz)
            m = int(loc.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)
            rau += CA.miezul_noptii_ro(t) != m or CA.decalaj_ro_ms(t) != int(loc.utcoffset().total_seconds() * 1000)
        ok(rau == 0, f"aceeași oră ca zoneinfo pe 3 ani (3.754 de momente): {rau} diferențe")
    except Exception as e:                    # pe Windows fără tzdata: regula singură
        print("zoneinfo indisponibil:", e)

    # 2) fișa cardului: contul, modul, instantaneul, referința, numitorul, descompunerea
    F = CA.fisa(db, "simulare", inst, acum_ms=ACUM, setari={"stop_zilnic_pct": 3.0, "capital_simulare": 10000.0})
    ok(F["versiune"] == "azi-1" and F["disponibil"] and F["cont"]["id"] == "principal" and F["cont"]["mod"] == "simulare"
       and any("pm_" in x for x in F["cont"]["nu_include"]), "contul: principalul motorului, modul simulare, fără firma virtuală")
    ok(F["instantaneu"]["capital_usd"] == 9887.0 and F["instantaneu"]["ts"] == ACUM and F["instantaneu"]["pozitii_deschise"] == 1,
       f"instantaneul: capitalul 9.887 la {F['instantaneu']['ts_ro']}")
    R = F["referinta"]
    ok(R["usd"] == 9876.0 and R["la_ms"] == T_REF and R["fotografie"] and R["la_ro"] == "01.12 02:00:00" and R["numerar_usd"] == 9868.0,
       f"referința 9.876 la {R['la_ro']} ora României, fotografiată (numerar 9.868)")
    P = F["procent"]
    ok(P["numarator_usd"] == 11.0 and P["numitor_usd"] == 9876.0 and P["valoare_pct"] == round(1100 / 9876, 3)
       and "nu capitalul inițial" in P["numitorul_este"], f"procentul: 11,00 / 9.876 = {P['valoare_pct']}%")
    ok(F["prag_pauza"]["usd"] == round(9876 * 0.97, 2), "pragul pauzei de sub card = referința × (1 − stopul zilnic)")
    D = F["descompunere"]
    ok(D["realizat"] == 20.0 and D["comisioane"] == -1.0 and D["comision_iesire"] == -1.0 and D["finantare"] == 1.5
       and D["acoperiri"] == -4.5 and D["variatia_pozitiilor_deschise"] == -5.0 and D["diferenta_de_reconciliat"] == 0.0,
       f"descompunerea §5: realizat / comisioane / finanțare / acoperiri / poziții / de reconciliat = {[D[k] for k in ('realizat', 'comisioane', 'finantare', 'acoperiri', 'variatia_pozitiilor_deschise', 'diferenta_de_reconciliat')]}")
    ok(D["control"]["abatere_usd"] == 0.0 and D["reconciliat_la_cent"], "suma rândurilor = cardul, la cent")

    # 3) față de „Astăzi (calendar)”: aceeași clipă, alt început de zi
    A = F["fata_de_astazi"]
    ok(A["disponibil"] and A["inceput_calendar_ms"] == L and A["capital_la_inceput_calendar_usd"] == 9905.0 and A["azi_calendar_usd"] == -18.0,
       f"„Azi (calendar)” de la {A['inceput_calendar_ro']}: 9.887 − 9.905 = −18,00")
    ok(A["diferenta_card_minus_calendar_usd"] == 29.0 and A["fereastra"]["de_la_ms"] == L and A["fereastra"]["pana_la_ms"] == T_REF,
       "card − calendar = +29,00 = capitalul la 00:00 RO − referința; fereastra 00:00 → 02:00 RO")
    E = A["explicatie_usd"]
    ok(E["realizat"] == -30.0 and E["comisioane"] == -2.0 and E["variatia_pozitiilor_deschise"] == 3.0 and E["miscarea_ferestrei"] == -29.0
       and E["rest"] == 0.0, f"fereastra explicată: realizat −30, comision −2, poziția +3 → −29, rest 0 ({E})")

    # 4) după 22:00 UTC: cardul ține încă ziua UTC, calendarul a trecut la ziua nouă
    con = sqlite3.connect(db)
    J2 = J + [(U("2026-12-01 21:00:00"), "pnl_realizat", 7.0)]
    con.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd) VALUES (?,?,?,?,?)", (J2[-1][0], "simulare", "Y/USD:USD", "pnl_realizat", 7.0))
    t = ACUM + MIN
    while t <= U("2026-12-01 22:30:00"):
        con.execute("INSERT INTO equity VALUES (?,?,?)", (t // 1000, "simulare", round(numerar_la(J2, t) + 3.0, 2)))
        t += MIN
    con.commit()
    con.close()
    con = None
    acum2 = U("2026-12-01 22:30:00")
    F2 = CA.fisa(db, "simulare", {**inst, "capital": 9894.0}, acum_ms=acum2)
    A2 = F2["fata_de_astazi"]
    ok(F2["card_usd"] == 18.0 and A2["inceput_calendar_ms"] == U("2026-12-01 22:00:00") and A2["azi_calendar_usd"] == 0.0
       and A2["diferenta_card_minus_calendar_usd"] == 18.0 and A2["fereastra"]["de_la_ms"] == T_REF
       and "e în card" in A2["fereastra"]["sens"] and A2["explicatie_usd"]["rest"] == 0.0,
       f"00:30 ora României: cardul +18 (ziua UTC 1.12), calendarul 0 (2.12); fereastra 02:00 → 00:00 e în card ({A2['explicatie_usd']})")

    # 5) reconstituirea unei sume observate
    r = CA.reconstituie(db, "simulare", U("2026-12-01 05:30:20"), observat_usd=-1.0, acum_ms=ACUM)
    ok(r["suficient"] and r["card_usd"] == -1.0 and r["instantaneu"]["ts"] == U("2026-12-01 05:30:00") and r["instantaneu"]["gol_s"] == 20.0,
       f"05:30:20 UTC: cardul −1,00 din fotografia referinței + instantaneul de la 05:30:00 ({r['instantaneu']['ts_ro']})")
    Dr = r["descompunere"]
    ok(Dr["finantare"] == 1.5 and Dr["acoperiri"] == -4.5 and Dr["realizat"] == 0.0 and Dr["variatia_pozitiilor_deschise"] == 2.0
       and Dr["diferenta_de_reconciliat"] == 0.0 and r["control_registru_la_reper"]["abatere_usd"] == 0.0,
       f"descompunerea la momentul acela: finanțare +1,5, acoperiri −4,5, poziția +2, rest 0 ({Dr})")
    Ar = r["fata_de_astazi"]
    ok(Ar["disponibil"] and Ar["azi_calendar_usd"] == -30.0 and Ar["diferenta_card_minus_calendar_usd"] == 29.0 and Ar["explicatie_usd"]["rest"] == 0.0,
       "la momentul reconstituit: „Azi (calendar)” −30,00, card − calendar +29,00, rest 0")
    ok(r["fata_de_observat"]["coincide"] and r["momente_la_suma_observata"]["n"] == 30
       and r["momente_la_suma_observata"]["primul_ro"] == "01.12 07:30:00",
       f"suma observată −1,00 coincide; cardul a stat la ea 30 de minute, de la 07:30 ora României ({r['momente_la_suma_observata']})")
    g = CA.reconstituie(db, "simulare", U("2026-12-01 04:05:00"), acum_ms=ACUM)
    ok(not g["suficient"] and g["lipseste"] == ["equity"] and g["cel_mai_apropiat"]["gol_s"] == 360.0 and "card_usd" not in g,
       "04:05: ultimul instantaneu e cu 6 minute înainte → insuficient, fără estimare")
    z = CA.reconstituie(db, "simulare", U("2026-11-30 23:30:00"), observat_usd=-47.0, acum_ms=ACUM)
    ok(not z["suficient"] and z["lipseste"] == ["reper_zi"] and "2026-12-01" in z["motiv"] and "card_usd" not in z,
       "ziua 30.11 nu are fotografia referinței → insuficient (nu se ghicește referința)")
    ok(not CA.reconstituie(db, "simulare", ACUM + H, acum_ms=ACUM)["suficient"], "un moment din viitor nu se reconstituie")

    # 6) ruta /api/azi (fără TestClient: ruta se apelează direct) + rândul din panou
    class Eng:
        store = _Store(db)
        broker = _Broker(9884.0)
        prices = {"Y/USD:USD": 103.0}
        state = {"zi": "2026-12-01", "capital_inceput_zi": 9876.0}
        s = {"mod": "simulare", "capital_simulare": 10000.0, "stop_zilnic_pct": 3.0}
    app = web.create_app(Eng())
    routes = {x.path: x for x in app.routes if hasattr(x, "path")}
    ok("/api/azi" in routes, "ruta /api/azi există")
    jr = json.loads(routes["/api/azi"].endpoint(la=U("2026-12-01 05:30:20"), observat=-1.0).body)
    ok(jr.get("suficient") and jr.get("card_usd") == -1.0, f"/api/azi?la=…&observat=… reconstituie ({jr.get('card_usd')})")
    jn = json.loads(routes["/api/azi"].endpoint(la=None, observat=None).body)
    ok(jn.get("versiune") == "azi-1" and jn.get("cont", {}).get("id") == "principal" and jn.get("referinta", {}).get("usd") == 9876.0
       and jn.get("instantaneu", {}).get("capital_usd") == 9887.0, "/api/azi fără parametri: fișa de acum, din motor")
    html = open(os.path.join(ROOT, "pariuai", "static", "index.html"), encoding="utf-8").read()
    ok('id="azK"' in html and "function loadAziCard" in html and "/api/azi" in html and 'id="kZi"' in html,
       "panoul: rândul „Cardul «Azi»” în secțiunea „Astăzi”; cardul rămâne neschimbat")
finally:
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
    ok(not os.path.exists(d), "baza temporară se poate șterge (nicio conexiune rămasă deschisă)")
print(f"test_cont_29: {n_ok} verificări trecute")
