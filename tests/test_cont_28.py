import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""[CONT] rularea 30 — S1 (mandatul 06 §1 și §6): tabelul „înainte / după” al stației. `contabilitate_statie` (`statie-s1-1`).

Ce s-a văzut pe stație (12.12 02:35): `/api/statie` dă procesorul pe 24 h amestecat (mediu 17,4%, p95 57%, max 100%), fără să
spună cât din zi a rulat supraveghetorul suita de teste pe aceeași mașină. Din `date\\supraveghetor.json`, în ultimele ~21,6 h:
34 de rulări ale suitei (~20 min fiecare) și 33 de instalări (10 min de probă fiecare) → aplicația a fost singură doar ~259 de
minute. Fără separare, „înainte” și „după” compară zile cu alt număr de încărcări, nu același volum de muncă.

Adevăr cunoscut aici (24 h, un rând pe minut în `st_masuratori`, ferestre de 10 min în `performanta`):
  • evenimentele supraveghetorului: pornire, o actualizare instalată, o respingere după teste (aplicația rămâne pe cod), o
    actualizare în probă peste care pică testele altei actualizări (aplicația repornește pe versiunea bună);
  • minutele: necunoscut 240, pornire 40, teste 80, normal 1.080; procesorul total 20 / 40 / 90 / 15%, al aplicației
    2 / 8 / 1 / 3% (+2 pe build-ul aaaa) — cifrele pe clase trebuie să iasă exact;
  • latența: bucla 2.000 ms în minutele normale, 8.000 ms în teste;
  • build-urile: aaaa → bbbb → dddd → bbbb (revenirea apare ca rând separat);
  • debitul (3.600 de oportunități = 150 / oră), antrenarea (mediana 7 s), erorile din fereastră, acoperirea cotațiilor (95,8%).
Pică pe codul vechi (`contabilitate_statie` lipsește; `statie.sumar` fără „s1”)."""
import json
import os
import shutil
import sqlite3
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

MIN = 60_000
H = 3_600_000
T1 = 1_797_000_000_000 - (1_797_000_000_000 % (10 * MIN))
T0 = T1 - 24 * H
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        raise AssertionError("PICAT: " + m)
    n_ok += 1
    print("ok:", m)


def s(ms):
    return int((T1 - ms) // 1000)        # evenimentele supraveghetorului sunt în secunde


EV = [  # cele mai noi primele, ca în run.py
    {"ts": s(4 * H + 10 * MIN), "msg": "Actualizare respinsă: testele nu au trecut (x). Revin la versiunea bună 20261212-020000-bbbbbb000002."},
    {"ts": s(4 * H + 30 * MIN), "msg": "Cod nou detectat (eeeeee000005). Rulez toate testele înainte să-l folosesc…"},
    {"ts": s(4 * H + 40 * MIN), "msg": "Actualizare instalată (dddddd000004); toate testele au trecut. Urmăresc 10 minute să văd că merge."},
    {"ts": s(5 * H), "msg": "Cod nou detectat (dddddd000004). Rulez toate testele înainte să-l folosesc…"},
    {"ts": s(9 * H + 40 * MIN), "msg": "Actualizare respinsă: testele nu au trecut (y). Revin la versiunea bună 20261212-010000-bbbbbb000002."},
    {"ts": s(10 * H), "msg": "Cod nou detectat (cccccc000003). Rulez toate testele înainte să-l folosesc…"},
    {"ts": s(17 * H + 30 * MIN), "msg": "Versiunea bbbbbb000002 merge bine: e noua versiune bună."},
    {"ts": s(17 * H + 40 * MIN), "msg": "Actualizare instalată (bbbbbb000002); toate testele au trecut. Urmăresc 10 minute să văd că merge."},
    {"ts": s(18 * H), "msg": "Cod nou detectat (bbbbbb000002). Rulez toate testele înainte să-l folosesc…"},
    {"ts": s(20 * H), "msg": "Pornit. Versiunea de acum: aaaaaa000001. Aplicația: http://127.0.0.1:8765"},
]
# clasa așteptată a fiecărui minut, scrisă direct din scenariu (nu din cod)
ZONE = [(24 * H, 20 * H, "necunoscut"), (20 * H, 19 * H + 50 * MIN, "pornire"), (19 * H + 50 * MIN, 18 * H, "normal"),
        (18 * H, 17 * H + 40 * MIN, "teste"), (17 * H + 40 * MIN, 17 * H + 30 * MIN, "pornire"), (17 * H + 30 * MIN, 10 * H, "normal"),
        (10 * H, 9 * H + 40 * MIN, "teste"), (9 * H + 40 * MIN, 5 * H, "normal"), (5 * H, 4 * H + 40 * MIN, "teste"),
        (4 * H + 40 * MIN, 4 * H + 30 * MIN, "pornire"), (4 * H + 30 * MIN, 4 * H + 10 * MIN, "teste"),
        (4 * H + 10 * MIN, 4 * H, "pornire"), (4 * H, 0, "normal")]
CPU_T = {"necunoscut": 20.0, "pornire": 40.0, "teste": 90.0, "normal": 15.0}
CPU_A = {"necunoscut": 2.0, "pornire": 8.0, "teste": 1.0, "normal": 3.0}


def zona(ts):
    for a, b, cl in ZONE:
        if T1 - a <= ts < T1 - b:
            return cl
    raise ValueError(ts)


d = tempfile.mkdtemp(prefix="test_cont_28_")
con = None
try:
    from pariuai import contabilitate_performanta as CPF
    from pariuai import contabilitate_statie as CS
    from pariuai.company import statie as ST

    db = os.path.join(d, "memorie.db")
    with open(os.path.join(d, "supraveghetor.json"), "w", encoding="utf-8") as f:
        json.dump({"cod": "bbbbbb000002", "evenimente": EV}, f, ensure_ascii=False)
    con = sqlite3.connect(db)
    con.executescript(ST.SCHEMA)
    con.execute(CPF.SCHEMA)
    con.execute("INSERT INTO st_cheie VALUES ('hardware', ?, ?)", (json.dumps({"nuclee_logice": 12}), T0))
    asteptat = {c: [] for c in CPU_T}
    for k in range(24 * 60):
        ts = T0 + k * MIN
        cl = zona(ts)
        app = CPU_A[cl] + (2.0 if cl == "normal" and ts < T1 - 18 * H else 0.0)   # build-ul aaaa e mai scump cu 2 pp
        asteptat[cl].append((CPU_T[cl], app))
        con.execute("INSERT INTO st_masuratori VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ts, CPU_T[cl], app, 45.0 - (5.0 if cl == "teste" else 0.0), 64.0, 20.0, 600.0 + (400.0 if cl == "pornire" else 0.0),
                     215.0, 1.0, 1900.0, 8192.0, 45.0, 20))
    # latența: 6 bucle / minut, 2.000 ms normal, 8.000 ms în teste, 4.000 ms la pornire / necunoscut
    for w in range(144):
        fer = T0 + w * 10 * MIN
        cl = zona(fer + 5 * MIN)
        v = {"normal": 2000.0, "teste": 8000.0}.get(cl, 4000.0)
        b = CPF._bin(v)
        con.execute("INSERT INTO performanta VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (fer, "bucla", 60, 0, v, v, v, v, 60 * v, json.dumps({str(b): 60}), None, fer))
        con.execute("INSERT INTO performanta VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (fer, "tick", 60, 2 if w == 100 else 0, 10.0, 10.0, 10.0, 10.0, 600.0, json.dumps({str(CPF._bin(10.0)): 60}), None, fer))
        if w % 6 == 0:
            con.execute("INSERT INTO performanta VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (fer, "decizie_dupa_inchidere", 1, 0, 30000.0, 30000.0, 30000.0, 30000.0, 30000.0, json.dumps({str(CPF._bin(30000.0)): 1}), None, fer))
    con.execute("CREATE TABLE lab_scenarii_decizie (ts INTEGER, symbol TEXT, mid0 REAL, PRIMARY KEY (ts, symbol)) WITHOUT ROWID")
    con.execute("CREATE TABLE spread_istoric (symbol TEXT, ts INTEGER, bid REAL, ask REAL, spread REAL, PRIMARY KEY (symbol, ts))")
    for hh in range(24):
        for j in range(150):
            con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,1.0)", (T0 + hh * H, f"S{j}"))
            if hh not in (3, 4) or j < 75:
                con.execute("INSERT INTO spread_istoric VALUES (?,?,1.0,1.001,0.001)", (f"S{j}", T0 + hh * H))
    con.execute("INSERT INTO lab_scenarii_decizie VALUES (?,?,1.0)", (T0 - H, "VECHI"))         # în afara ferestrei
    con.execute("CREATE TABLE neuronal_profil (retea TEXT, ts INTEGER, scris_la INTEGER, secunde REAL, etape TEXT, backend TEXT, ic_backend TEXT, "
                "randuri INTEGER, neuroni INTEGER, fire INTEGER, versiune TEXT, PRIMARY KEY (retea, ts))")
    for i, sec in enumerate((6.0, 7.0, 8.0)):
        con.execute("INSERT INTO neuronal_profil (retea, ts, secunde) VALUES ('orara', ?, ?)", (T0 + (i + 1) * H, sec))
    con.execute("CREATE TABLE acad_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER)")
    con.execute("INSERT INTO acad_puls VALUES ('eroare_conturi_pereche', 'ValueError(x)', ?)", (T1 - 2 * H,))
    con.execute("INSERT INTO acad_puls VALUES ('eroare_urmeaza', 'vechi', ?)", (T0 - 5 * H,))
    con.execute("INSERT INTO acad_puls VALUES ('alt_puls', '1', ?)", (T1 - H,))
    con.commit()
    con.close()
    con = None

    # 1) intervalele supraveghetorului
    iv = CS.intervale(EV, T0, T1)
    ok(iv["numar"] == {"teste": 4, "instalari": 2, "respingeri": 2, "reporniri": 1}, f"evenimentele din fereastră: {iv['numar']}")

    r = CS.raport(db, acum_ms=T1 + 30_000)
    ok(r["versiune"] == "statie-s1-1" and r["fereastra"] == [T0, T1], "raportul acoperă exact ultimele 24 h (minute întregi)")
    mn = r["minute"]
    ok(mn["masurate"] == 1440 and mn["asteptate"] == 1440 and mn["acoperire_pct"] == 100.0, f"minute măsurate {mn['masurate']} / {mn['asteptate']}")
    ok(mn["pe_clasa"] == {"normal": 1080, "teste": 80, "pornire": 40, "necunoscut": 240}, f"minutele pe clase: {mn['pe_clasa']}")

    # 2) procesorul pe clase = exact cel construit
    P = r["procesor"]
    for cl in ("normal", "teste", "pornire", "necunoscut"):
        mt = round(sum(x[0] for x in asteptat[cl]) / len(asteptat[cl]), 1)
        ma = round(sum(x[1] for x in asteptat[cl]) / len(asteptat[cl]), 1)
        ok(P[cl]["total"]["mediu"] == mt and P[cl]["aplicatie"]["mediu"] == ma, f"procesorul „{cl}”: total {P[cl]['total']['mediu']}% (= {mt}), "
           f"aplicația {P[cl]['aplicatie']['mediu']}% (= {ma})")
    tot = [x for v in asteptat.values() for x in v]
    ok(P["toate"]["total"]["mediu"] == round(sum(x[0] for x in tot) / len(tot), 1) and P["toate"]["total"]["max"] == 90.0,
       f"pe toate minutele, amestecat: total mediu {P['toate']['total']['mediu']}%, max {P['toate']['total']['max']}%")
    ok(P["teste"]["total"]["p95"] == 90.0 and P["normal"]["total"]["p95"] == 15.0, "p95 al procesorului: 90% în teste, 15% normal")
    ma_n = sum(x[1] for x in asteptat["normal"]) / len(asteptat["normal"])
    ok(P["normal"]["aplicatie"]["cpu_s_pe_ora"] == round(round(ma_n, 1) / 100 * 12 * 3600), f"aplicația, normal: {P['normal']['aplicatie']['cpu_s_pe_ora']} "
       "secunde-procesor / oră (12 nuclee logice)")
    M = r["memorie"]
    ok(M["ram_app_max_mb"] == 1000.0 and M["ram_liber_min_gb"] == 40.0 and M["vram_max_mb"] == 1900.0, f"memoria: {M}")

    # 3) latența pe clase
    L = r["latenta"]["bucla"]
    ok(abs(L["normal"]["p95_ms"] - 2000) <= 200 and abs(L["teste"]["p50_ms"] - 8000) <= 800 and abs(L["toate"]["p99_ms"] - 8000) <= 800,
       f"bucla: p95 normal {L['normal']['p95_ms']} ms, p50 teste {L['teste']['p50_ms']} ms, p99 toate {L['toate']['p99_ms']} ms")
    ok(L["normal"]["n"] == 60 * 108 and L["teste"]["n"] == 60 * 8, f"ferestrele pe clase: {L['normal']['n']} / {L['teste']['n']} bucle")
    ok(r["latenta"]["decizie_dupa_inchidere"]["toate"]["n"] == 24, "închidere → decizie: 24 de bare")

    # 4) build-urile (revenirea după respingere = rând separat)
    B = r["pe_build"]
    ok([x["build"] for x in B] == ["aaaaaa000001", "bbbbbb000002", "dddddd000004", "bbbbbb000002"], f"build-urile: {[x['build'] for x in B]}")
    ok([x["minute_normale"] for x in B] == [110, 730, 0, 240], f"minutele normale pe build: {[x['minute_normale'] for x in B]}")
    ok(B[0]["cpu_app_mediu"] == 5.0 and B[1]["cpu_app_mediu"] == 3.0 and B[3]["cpu_app_mediu"] == 3.0,
       f"aplicația pe build: {B[0]['cpu_app_mediu']}% → {B[1]['cpu_app_mediu']}% (după = înainte − 2 pp, exact)")
    ok(B[0]["de_la"] == T1 - 20 * H and B[1]["de_la"] == T1 - 17 * H - 40 * MIN and B[2]["de_la"] == T1 - 4 * H - 40 * MIN
       and B[3]["de_la"] == T1 - 4 * H - 10 * MIN and B[3]["pana_la"] == T1, "intervalele build-urilor")
    ok(abs(B[1]["bucla_p95_ms"] - 2000) <= 200, f"bucla p95 pe build-ul bbbb: {B[1]['bucla_p95_ms']} ms")

    # 5) debit, antrenare, erori, acoperire
    D = r["debit"]
    ok(D["oportunitati_evaluate"] == 3600 and D["oportunitati_pe_ora"] == 150.0 and D["piete_pe_bara_mediana"] == 150, f"debitul: {D}")
    ok(r["antrenare"]["orara"] == {"n": 3, "mediana_s": 7.0, "p95_s": 7.9, "max_s": 8.0}, f"antrenarea: {r['antrenare']}")
    E = r["erori"]
    ok([e["cheie"] for e in E["coordonator"]] == ["eroare_conturi_pereche"] and E["pasi_motor_total"] == 2 and E["respingeri_supraveghetor"] == 2,
       f"erorile din fereastră: {[e['cheie'] for e in E['coordonator']]}, pași {E['pasi_motor_total']}, respingeri {E['respingeri_supraveghetor']}")
    A = r["acoperire_date"]["cotatii_orare"]
    ok(A["ore_cu_cotatii"] == 24 and A["simboluri_max"] == 150 and A["acoperire_pct"] == 95.8, f"acoperirea cotațiilor: {A}")

    # 6) /api/statie: blocul „s1” lângă sumarul vechi; tabelul în Markdown
    sm = ST.sumar(db, acum_ms=T1 + 30_000)
    ok(sm.get("s1", {}).get("versiune") == "statie-s1-1" and sm["s1"]["minute"]["pe_clasa"]["teste"] == 80 and "ultimele_24h" in sm,
       "statie.sumar (→ /api/statie) are blocul „s1”, iar sumarul vechi rămâne")
    t = CS.text_tabel(r)
    ok(t.startswith("| Măsura | Toate minutele | Normal | Teste supraveghetor | Pornire |") and "| 1440 / 1440 |" in t.replace(" | ", " | "),
       "tabelul în Markdown pentru COMPANY_PROGRESS.md")

    # 7) fără evenimente: totul „necunoscut”, fără erori
    r0 = CS.raport(db, acum_ms=T1 + 30_000, evenimente=[])
    ok(r0["minute"]["pe_clasa"]["necunoscut"] == 1440 and r0["pe_build"] == [], "fără supraveghetor: toate minutele „necunoscut”")
    # 8) cache: aceeași fereastră reală nu se recalculează în 10 minute
    a = CS.raport(db, evenimente=EV)
    b = CS.raport(db, evenimente=EV)
    ok(a is b, "raportul în timp real e ținut 10 minute (o singură citire a bazei)")
finally:
    import gc
    try:
        if con is not None:
            con.close()
    except Exception:
        pass
    gc.collect()
    shutil.rmtree(d, ignore_errors=True)
    ok(not os.path.exists(d), "baza temporară se poate șterge (nicio conexiune rămasă deschisă)")
print(f"test_cont_28: {n_ok} verificări trecute")
