"""Mandatul 22 §5.1/§5.6 — pagina M22 (istoric / prospectiv / exerciții) verificată cu DOM simulat în Node (dacă există), și raportul
sumelor mici pe o bază sintetică."""
import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from pariuai import sume_mici_m22 as sm  # noqa: E402

OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


node = shutil.which("node")
if node:
    r = subprocess.run([node, str(ROOT / "tests" / "verifica_panou_m22.js")], capture_output=True, text=True, timeout=120)
    check("pagina M22 (DOM simulat): istoricul reproduce 287 de poziții, 3.818,56 / −354,21 / 185,18 USD, 57 / 51; tab-urile separate",
          r.returncode == 0 and "Panou M22 OK" in r.stdout, (r.stdout + r.stderr)[-300:])
else:
    print("(node indisponibil pe această mașină: verificarea DOM a paginii M22 sărită)")
h = (ROOT / "pariuai" / "static" / "m22.html").read_text(encoding="utf-8")
check("pagina M22 separă istoricul, simularea prospectivă și exercițiile", all(x in h for x in ('data-src="istoric"', 'data-src="prospectiv"', 'data-src="exercitii"',
                                                                                              "/api/m22/episoade", "/api/m22/publicare", "/api/m22/sume_mici")))
from pariuai import web  # noqa: E402


class _Eng:
    class store:
        path = "nu.db"
    s, state, last_bar_ts = {}, {}, None


routes = {x.path: x for x in web.create_app(_Eng()).routes if hasattr(x, "path")}
check("rutele paginii M22 servesc fișierele (nu 404)", routes["/m22"].endpoint().status_code == 200 and routes["/api/m22/istoric"].endpoint().status_code == 200
      and Path(routes["/m22"].endpoint().path).name == "m22.html")
check("panoul trimite la /m22, pagina citește /api/m22/istoric", 'href="/m22"' in (ROOT / "pariuai" / "static" / "index.html").read_text(encoding="utf-8")
      and "/api/m22/istoric" in h)
with tempfile.TemporaryDirectory() as d:
    con = sqlite3.connect(Path(d) / "e.db")
    con.executescript("""CREATE TABLE m15_stare (ts INTEGER PRIMARY KEY, motiv TEXT, deschise INTEGER, tinta INTEGER, deficit INTEGER, fezabile INTEGER,
      deschise_acum INTEGER, refuzuri TEXT, buget TEXT, urmatorul_eveniment TEXT);
      CREATE TABLE m15_intentii (cheie TEXT PRIMARY KEY, ts INTEGER, simbol TEXT, bara_ts INTEGER, sens INTEGER, cantitate REAL, risc_usd REAL,
      notional REAL, tip TEXT, stare TEXT, trade_id INTEGER, motiv TEXT, versiune TEXT);
      CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL,
      target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT);
      CREATE TABLE jurnal_contabil (id INTEGER PRIMARY KEY, ts INTEGER, mod TEXT, tip TEXT, trade_id INTEGER, suma_usd REAL);""")
    t = int(time.time() * 1000)
    con.execute("INSERT INTO m15_stare VALUES (?,?,?,?,?,?,?,?,?,?)", (t, "bara", 50, 100, 50, 60, 50, json.dumps(
        {"sub lotul minim / 10 USD după plafoane": 7, "grup corelat plin": 3, "bugetul de explorare e consumat": 2, "spread ≥ 1%": 4,
         "estimări lipsă pe un sens (nu se confundă cu zero)": 1}), "{}", ""))
    con.execute("INSERT INTO m15_intentii VALUES ('a',?,'X',0,1,1,1.2,40,'explorare','executat',1,'',' ')", (t,))
    con.execute("INSERT INTO trades VALUES (1,'X','long',1,2,?, 1,1,1,?,1,-0.6,'stop','simulare','')", (t, t))
    for tp, v in (("pnl_realizat", -0.5), ("comision_intrare", -0.05), ("comision_iesire", -0.05), ("finantare", -0.028615)):
        con.execute("INSERT INTO jurnal_contabil (ts, mod, tip, trade_id, suma_usd) VALUES (?,?,?,?,?)", (t, "simulare", tp, 1, v))
    # [M23 P0.3] o tranzacție străină de simulare (fără intenție M15) nu are voie să mute cifra M15
    con.execute("INSERT INTO trades VALUES (2,'Y','short',1,3,?, 1,1,1,?,1,9.87,'tp','simulare','')", (t, t))
    con.commit()
    r = sm.raport(con, {"profil_m15": True, "levier_global": 2})
    con.execute("DELETE FROM jurnal_contabil WHERE tip = 'comision_iesire'")
    r2 = sm.raport(con, {"profil_m15": True, "levier_global": 2})
    con.close()
    check("M23: registru incomplet → fără rezultat final", r2["pozitii_m15"]["stare"] == "date_insuficiente" and "pnl_net_usd" not in r2["pozitii_m15"],
          str(r2["pozitii_m15"]))
    c = r["limitari_pe_categorie"]
    check("limitările pe categorie: lot, corelație, buget, prag, lipsa avantajului", c.get("lot") == 7 and c.get("corelație") == 3 and c.get("buget") == 2
          and c.get("prag") == 4 and c.get("lipsa avantajului") == 1, str(c))
    p = r["pozitii_m15"]
    check("risc la stop, nominal, marjă (levierul efectiv al poziției) și net separate", p["risc_la_stop_mediu_usd"] == 1.2 and p["expunere_nominala_medie_usd"] == 40
          and p["marja_medie_usd"] == 20 and p["stare"] == "complet", str(p))
    check("M23: net M15 din registru (−0,628615), tranzacția străină (+9,87) separată", p["pnl_net_usd"] == -0.628615
          and p["neatribuite_m15"] == {"n": 1, "pnl_tabel_usd": 9.87} and p["pe_tip"]["explorare"]["n"] == 1, str(p))
    check("M23: media net / risc inițial pe episod", abs(p["medie_net_pe_risc_initial"] - round(-0.628615 / 1.2, 4)) < 1e-9, str(p))
    check("profilul M15 confirmat efectiv activ (setare + rulări recente)", r["profil_m15_efectiv_activ"])

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
