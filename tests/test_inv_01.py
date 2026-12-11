import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Mandatul 10 (sesiunea principală): politica care învață și decide (company/invatare.py, inv-1).

Pe baza sintetică a testului generației: campionul inițial (pol-0) decide pe fiecare oportunitate (h = 3) înainte de
rezultat, cu o singură țintă (LONG / SHORT / CASH) și versiunea politicii pe decizie; reluarea și repornirea nu dublează
deciziile; CRO pune veto când lipsește cotația sau când decizia sosește după orizont; candidatul se antrenează numai din
trecut și își schimbă ponderile cu ACELAȘI cod; campionul și candidatul decid amândoi pe evenimentele noi (dezacorduri,
„zero diferențe”); o lecție se formulează din valori mature și se păstrează numai dacă îmbunătățește în afara eșantionului;
incidentele se deschid și se închid; verificarea separată se programează o dată la 4 ore; raportul zilnic; coordinator.pas."""
import json
import os
import shutil
import sqlite3
import tempfile

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_sys.path.insert(0, ROOT)

H = 3_600_000
ZI = 24 * H
T_END = 1_796_000_400_000 - (1_796_000_400_000 % H)
n_ok = 0


def ok(c, m):
    global n_ok
    if not c:
        print("PICAT:", m)
        _sys.exit(1)
    n_ok += 1
    print("ok:", m)


def baza(path):
    from pariuai.store import Store
    from pariuai.company import academy, urmeaza
    Store(path)
    con = sqlite3.connect(path)
    con.executescript(academy.SCHEMA)
    con.executescript(urmeaza.SCHEMA)
    rng = np.random.default_rng(3)
    sim = ["S0/USD:USD", "S1/USD:USD", "S2/USD:USD", "S3/USD:USD"]
    t0 = T_END - 40 * ZI
    rows = []
    for s in sim:
        c = 100.0
        for t in range(t0, T_END + H, H):
            o = c
            c = c * float(np.exp(rng.normal(0, 0.004)))
            rows.append((s, t, o, max(o, c) * 1.001, min(o, c) * 0.999, c, 10.0))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    ev, pg, rz, bz = [], [], [], []
    vers = "rel-test"
    for k, t in enumerate(range(t0 + 10 * ZI, T_END, 6 * H)):
        eid = f"{t}:S0/USD:USD:1"
        af = [{"tinta": "S1/USD:USD", "h": 3, "directie": 1, "p": 0.5, "obisnuit": 0.35, "abatere": 0.15, "prag_pb": 40.0}] if k % 3 == 0 else []
        ev.append((eid, t, t + H, "S0/USD:USD", 1, 3.0, 80.0, 5.0, 75.0, t + H, "replay", vers, 4, 3, 0, 0, json.dumps(af), int(not af), "", "[]", ""))
        for j, tinta in enumerate(sim[1:]):
            for h in (1, 3, 6):
                prag = 40.0 if (k + j) % 2 == 0 else 160.0          # adevărul: pragul mic se atinge des, cel mare rar
                pg.append((eid, tinta, h, 0.30, 0.30, 0.40, prag, 100.0, 0))
                act = rng.random() < (0.85 if prag < 100 else 0.20)
                cls = (1 if rng.random() < 0.5 else 2) if act else 0
                rz.append((eid, tinta, h, cls, 2, (60.0 if cls == 1 else (-60.0 if cls == 2 else 0.0)), t + H + h * H))
    for tinta in sim[1:]:
        for h in (1, 3, 6):
            bz.append((vers, tinta, h, 0.30, 0.30, 500))
    con.executemany(f"INSERT INTO uf_evenimente VALUES ({','.join('?' * 21)})", ev)
    con.executemany("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", pg)
    con.executemany("INSERT INTO uf_rezultate VALUES (?,?,?,?,?,?,?)", rz)
    con.executemany("INSERT INTO uf_baze VALUES (?,?,?,?,?,?)", bz)
    con.execute("INSERT INTO uf_versiuni VALUES (?,?,?,?,?,?,?,?,?,?)", (vers, t0, t0, 4, 0, 0, 0, None, t0, ""))
    con.commit()
    return con, len(ev)



d = tempfile.mkdtemp()
os.environ["AITRADING_LUCRU"] = os.path.join(d, "lucru")
try:
    from pariuai.company import generatia as G, invatare as I
    p = os.path.join(d, "m.db")
    con, n_ev = baza(p)
    acum = T_END + H
    for _ in range(40):
        if not any(G.pas(con, acum, acum)["emise_acum"].values()):
            break
    for _ in range(10):
        r = I.pas(con, acum, acum)
        if not any(r["decizii_noi"].values()):
            break
    n_op = con.execute("SELECT COUNT(*) FROM gen_emisii WHERE cand_id = 'G1-ACT' AND h = 3").fetchone()[0]
    nd = con.execute("SELECT COUNT(*) FROM pol_decizii WHERE pol_id = 'pol-0'").fetchone()[0]
    ok(nd == n_op and con.execute("SELECT COUNT(DISTINCT tinta) FROM pol_decizii WHERE tinta NOT IN ('LONG','SHORT','CASH')").fetchone()[0] == 0,
       f"campionul pol-0 a decis o singură țintă (LONG / SHORT / CASH) pe fiecare din cele {n_op} oportunități h = 3")
    ok(con.execute("SELECT COUNT(*) FROM pol_decizii WHERE pol_id IS NULL OR pol_id = ''").fetchone()[0] == 0, "fiecare decizie poartă versiunea politicii")
    con.close()
    con = sqlite3.connect(p)
    I.pas(con, acum, acum)
    ok(con.execute("SELECT COUNT(*) FROM pol_decizii").fetchone()[0] == nd, "după repornire: aceleași decizii, fără dubluri")
    ok(con.execute("SELECT COUNT(*) FROM pol_rezultate WHERE pol_id = 'pol-0'").fetchone()[0] > 0, "deciziile mature au rezultat (în registrul separat)")
    ok(con.execute("SELECT COUNT(*) FROM pol_decizii d JOIN pol_rezultate r USING (pol_id, cheie, symbol, h) WHERE r.matur_la <= d.ts_bara + ?", (H,)).fetchone()[0] == 0,
       "nicio decizie nu are rezultatul matur înainte de propria bară")

    # candidatul: numai trecutul, ponderi noi cu ACELAȘI cod
    vechi = I.REGULI["min_noi"]
    I.REGULI["min_noi"] = 50
    t_cand = T_END + 2 * ZI
    cid = I._antreneaza_candidat(con, "pol-0", t_cand)
    I.REGULI["min_noi"] = vechi
    con.commit()
    v = dict(zip(("pol_id", "rol", "parinte", "antrenat_pana", "n_date", "cod", "amprenta", "params"),
                 con.execute("SELECT pol_id, rol, parinte, antrenat_pana, n_date, cod, amprenta, params FROM pol_versiuni WHERE pol_id = ?", (cid,)).fetchone()))
    c0 = con.execute("SELECT cod, amprenta FROM pol_versiuni WHERE pol_id = 'pol-0'").fetchone()
    P = json.loads(v["params"])
    L = I.REGULI["limite"]
    ok(v["rol"] == "candidat" and v["parinte"] == "pol-0" and v["antrenat_pana"] == (t_cand // ZI) * ZI and v["n_date"] > 0,
       f"candidatul {cid}: părinte, momentul antrenării, {v['n_date']} decizii mature")
    ok(v["cod"] == c0[0] and v["amprenta"] != c0[1], "ponderile s-au schimbat cu ACELAȘI cod (amprenta politicii diferă, codul nu)")
    ok(L["a1"][0] <= P["a"][1] <= L["a1"][1] and L["b1"][0] <= P["b"][1] <= L["b1"][1] and all(L["a0"][0] <= x <= L["a0"][1] for x in P["a"][:1]),
       "parametrii candidatului stau în limitele prestabilite")
    Dm = I._date_mature(con, "pol-0", v["antrenat_pana"])
    ok(len(Dm) == v["n_date"] and int(Dm["ts_bara"].max()) + 4 * H <= v["antrenat_pana"],
       "candidatul a învățat numai din decizii mature în timpul pieței înainte de momentul antrenării")

    # un eveniment nou, după antrenare: amândouă politicile decid înainte de rezultat; dezacorduri sau „zero diferențe”
    t_nou = (t_cand // H) * H + 2 * H
    rows = []
    c = 100.0
    for s in ("S0/USD:USD", "S1/USD:USD", "S2/USD:USD", "S3/USD:USD"):
        for t in range(T_END + H, t_nou + 8 * H, H):
            rows.append((s, t, c, c * 1.001, c * 0.999, c, 10.0))
    con.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?)", rows)
    eid = f"{t_nou}:S0/USD:USD:1"
    con.execute(f"INSERT INTO uf_evenimente VALUES ({','.join('?' * 21)})", (eid, t_nou, t_nou + H, "S0/USD:USD", 1, 3.0, 80.0, 5.0, 75.0, t_nou + H,
                                                                       "shadow_prospectiv", "rel-test", 4, 3, 0, 0, "[]", 1, "", "[]", ""))
    for tinta in ("S1/USD:USD", "S2/USD:USD", "S3/USD:USD"):
        for h in (1, 3, 6):
            con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid, tinta, h, 0.45, 0.15, 0.40, 40.0, 100.0, 1))
    con.commit()
    em = t_nou + H + 5 * 60_000
    G.pas(con, em, em)
    I.pas(con, em, em)
    dd = con.execute("SELECT pol_id, provenienta FROM pol_decizii WHERE cheie = ?", (eid,)).fetchall()
    ok({x[0] for x in dd} == {"pol-0", cid} and {x[1] for x in dd} == {"shadow_prospectiv"} and len(dd) == 6,
       f"campionul și candidatul au decis amândoi, prospectiv, pe aceleași 3 oportunități ({len(dd)} decizii)")
    cmp = I.comparatie(con, "pol-0", cid)
    ok("dezacorduri" in cmp and (cmp["dezacorduri"] > 0 or "zero diferențe" in cmp.get("verdict", "")),
       f"comparația pereche: {cmp.get('dezacorduri')} dezacorduri ({cmp.get('verdict', 'cu diferențe')})")

    # CRO: decizie sosită după orizont → veto; cotație lipsă → veto
    eid2 = f"{t_nou + H}:S0/USD:USD:1"
    con.execute(f"INSERT INTO uf_evenimente VALUES ({','.join('?' * 21)})", (eid2, t_nou + H, t_nou + 2 * H, "S0/USD:USD", 1, 3.0, 80.0, 5.0, 75.0, t_nou + 2 * H,
                                                                       "shadow_prospectiv", "rel-test", 4, 3, 0, 0, "[]", 1, "", "[]", ""))
    for tinta in ("S1/USD:USD", "NU/USD:USD"):
        for h in (1, 3, 6):
            con.execute("INSERT INTO uf_prognoze VALUES (?,?,?,?,?,?,?,?,?)", (eid2, tinta, h, 0.45, 0.15, 0.40, 40.0, 100.0, 1))
    con.commit()
    tarziu = t_nou + H + H + 20 * 60_000                  # emis la 20 de minute după T: prospectiv
    G.pas(con, tarziu, tarziu)
    I.pas(con, tarziu, tarziu)
    vv = {s: v for s, v in con.execute("SELECT symbol, veto FROM pol_decizii WHERE cheie = ? AND pol_id = 'pol-0'", (eid2,))}
    ok("lipsește" in (vv.get("NU/USD:USD") or ""), f"CRO: cotația lipsă → abținere pe piața afectată ({vv.get('NU/USD:USD')})")
    t_in = con.execute("SELECT ts_intrare FROM pol_decizii WHERE cheie = ? AND symbol = 'S1/USD:USD' AND pol_id = 'pol-0'", (eid2,)).fetchone()[0]
    ok(t_in == t_nou + 3 * H, "decizia sosită după schimbarea prețului intră la prima cotație executabilă de după emitere")

    # lecția: din valori mature, păstrată numai dacă îmbunătățește în afara eșantionului
    rng = np.random.default_rng(5)
    D = pd.DataFrame({"cheie": [f"{T_END + i * H}:SX/USD:USD:1" for i in range(300)], "symbol": "S1/USD:USD",
                      "ts_bara": [T_END - 20 * ZI + i * 1_500_000 * 2 for i in range(300)], "provenienta": "replay",
                      "p_miscare": 0.6, "p_sus": 0.62, "stiut": json.dumps({"celula": "sursa sus · ținta urcase · ore 00–07 UTC"}),
                      "y_miscare": 1.0, "y_sus": (rng.random(300) < 0.30).astype(float), "net_pb": 0.0, "net_usd": 0.0})
    les = I._lectii(D, T_END)
    ok(len(les) == 1 and "prea des o creștere" in les[0]["text"] and les[0]["brier_dupa"] < les[0]["brier_inainte"] and les[0]["populatie"] == 300
       and les[0]["zile"] >= 5 and les[0]["ajustare"] < 0, f"lecția generată din valori: {les[0]['text'][:150] if les else '—'}")
    D2 = D.copy()
    D2["y_sus"] = (rng.random(300) < 0.62).astype(float)
    ok(I._lectii(D2, T_END) == [], "fără abatere semnificativă nu apare nicio lecție")

    # incidente, verificarea separată, raportul zilnic
    con.execute("CREATE TABLE IF NOT EXISTS surse_stiri (cheie TEXT PRIMARY KEY, sursa TEXT, url TEXT, cereri INTEGER, reusite INTEGER, ultima_incercare INTEGER, "
                "ultima_reusita INTEGER, http INTEGER, eroare TEXT, itemi INTEGER, cea_mai_noua_pub INTEGER, ms INTEGER)")
    con.execute("INSERT OR REPLACE INTO surse_stiri VALUES ('x', 'Sursa X', '', 5, 0, ?, ?, 500, 'timeout', 0, 0, 0)", (tarziu, tarziu - 10 * H))
    I._verifica_incidente(con, tarziu)
    ok(con.execute("SELECT stare FROM pol_incidente WHERE inc_id = 'sursa:x'").fetchone()[0] == "deschis", "sursa blocată deschide un incident vizibil")
    con.execute("UPDATE surse_stiri SET ultima_reusita = ? WHERE cheie = 'x'", (tarziu,))
    I._verifica_incidente(con, tarziu + 60_000)
    ok(con.execute("SELECT stare FROM pol_incidente WHERE inc_id = 'sursa:x'").fetchone()[0] == "inchis", "după o citire reușită incidentul se închide")
    ok(con.execute("SELECT numai_dezvoltare FROM pol_incidente WHERE inc_id = 'model:qwen'").fetchone()[0] == 1,
       "Qwen nevalidat = incident care numai sesiunea de dezvoltare îl poate închide; aportul lui = zero, înregistrat explicit")
    m = os.path.join(d, "lucru", "modele")
    os.makedirs(m, exist_ok=True)
    open(os.path.join(m, "verificator_autonomie.py"), "w").write("print('x')\n")
    j1 = I._programeaza_verificare(tarziu)
    j2 = I._programeaza_verificare(tarziu + 60_000)
    lucru = os.environ.pop("AITRADING_LUCRU")
    j3 = I._programeaza_verificare(tarziu + 5 * H, con)      # baza de test, fără dosar de lucru explicit: nu atinge coada reală
    os.environ["AITRADING_LUCRU"] = lucru
    ok(j3 is None, "o bază de test nu poate pune lucrări în coada reală a stației")
    ok(j1 and j2 is None and os.path.exists(os.path.join(d, "lucru", "lucrari", "coada", j1 + ".json")),
       "verificarea autonomiei se programează ca proces separat, o singură dată pe bloc de 4 ore")
    ok(json.loads(con.execute("SELECT valoare FROM pol_puls WHERE cheie = 'raport_zilnic'").fetchone()[0])["zi"] > 0, "raportul zilnic e scris automat")
    S = I.sumar_con(con)
    ok(S["pornit"] and S["campion"] == "pol-0" and S["candidat"] == cid and set(S["stari"]) == {"ruleaza", "a_invatat", "a_schimbat_decizii", "avantaj_confirmat"}
       and S["stari"]["a_invatat"] and not S["stari"]["avantaj_confirmat"], "pagina: cele patru stări distincte; „avantaj confirmat” NU fără promovare")

    # intrarea reală prin coordonator
    from pariuai.company import coordinator as C
    C.pas(con, pd.DataFrame(columns=["ts", "symbol", "h", "net_long_pb", "net_short_pb"]), tarziu + H, tarziu + H)
    ok(json.loads(con.execute("SELECT valoare FROM pol_puls WHERE cheie = 'puls'").fetchone()[0])["ultimul_pas"] == tarziu + H and
       con.execute("SELECT COUNT(*) FROM acad_puls WHERE cheie = 'eroare_invatare'").fetchone()[0] == 0, "coordinator.pas rulează învățarea, fără eroare")
    con.close()
    # pasul propriu din motor (la ~5 minute, nu doar la bare noi): rulează, apoi sare dacă e prea curând
    r1 = G.pas_periodic(p)
    r2 = G.pas_periodic(p)
    ok("generatia" in r1 and "invatare" in r1 and "eroare" not in str(r1.get("invatare", {}))[:30] and r2.get("sarit"),
       f"pasul periodic rulează generația și învățarea, apoi așteaptă intervalul ({list(r1)}, {r2})")
    src = open(os.path.join(ROOT, "pariuai", "engine.py"), encoding="utf-8").read()
    ok("generatia.pas_periodic(self.store.path)" in src, "motorul cheamă pasul periodic la fiecare pas al academiei")
    print(f"TOATE CELE {n_ok} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(d, ignore_errors=True)
