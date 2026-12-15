"""[M30] Lecțiile din tranzacții: verdictele pe unghiuri pentru pierderi și câștiguri, agregarea, numai citire."""
import json, os, sqlite3, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import lectii_tranzactii as L
from pariuai.company import reanaliza

ok = True
def v(c, m):
    global ok
    print(("OK " if c else "EȘUAT ") + m); ok &= bool(c)

def caz(net, R=50, brut=None, com=-2.0, fin=0.0, tr=None, alt=None, motiv="", dupa=None):
    return dict(net=net, brut=net - com if brut is None else brut, comisioane=com, finantare=fin, R=R, traseu=tr or {}, alternative=alt or {}, motiv=motiv, dupa=dupa)
ids = lambda c: {u for u, _ in L.unghiuri(c)}
v("directie_gresita" in ids(caz(-40, alt={"sens_invers": 30})), "pierdere: sensul invers câștiga → direcție greșită")
v("trebuia_abtinere" in ids(caz(-40, alt={"sens_invers": -45, "intrare_intarziata_1h": -20, "protectie_p05_40": -40})), "nicio variantă pe plus → trebuia abținere")
v("niciodata_pe_plus" in ids(caz(-40, tr={"acoperire": 0.9, "ts_trecut_pe_plus": None, "max_net": -3, "cedat_de_la_max": 37})), "nicio clipă pe plus")
v("profit_pierdut" in ids(caz(-20, tr={"max_net": 45, "cedat_de_la_max": 65, "ts_trecut_pe_plus": 1, "acoperire": 1})), "a fost pe plus și a ajuns pe minus")
v("putea_mai_sus" in ids(caz(15, tr={"max_net": 70, "cedat_de_la_max": 55, "ts_trecut_pe_plus": 1})), "câștig: putea închide mai sus")
v("iesit_prea_devreme" in ids(caz(20, dupa=40)), "câștig: după ieșire prețul a mai mers → a ieșit prea devreme")
v("iesire_buna" in ids(caz(20, dupa=-40)) and "curata" in ids(caz(20, dupa=-40)), "câștig: prețul s-a întors după ieșire → ieșire bună, tranzacție curată")
v("stop_prea_strans" in ids(caz(-50, motiv="Stop atins", dupa=80)), "stop urmat de revenire → stop prea strâns")
v("stop_a_salvat" in ids(caz(-50, motiv="stop", dupa=-60)), "stop urmat de continuare → stopul a salvat bani")
v("castig_cu_noroc" in ids(caz(25, tr={"abatere_adversa": -46, "max_net": 25, "cedat_de_la_max": 0})), "câștig după ce a fost aproape de stop → noroc")
v("costuri" in ids(caz(-3, brut=4, com=-7)), "câștig brut, pierdere după costuri")
v("intrare_prea_devreme" in ids(caz(-10, alt={"intrare_intarziata_1h": 25})), "intrarea cu o oră mai târziu ieșea mai bine")
v(ids(caz(5, alt={"sens_invers": -9})) == {"curata"}, "efectele mici (sub un sfert de risc) nu devin lecții")
# de la cap la coadă pe o bază de date: numai citire
f = Path(tempfile.mkdtemp(prefix="lectii_")) / "s.db"
con = sqlite3.connect(f)
con.executescript("CREATE TABLE trades (id INTEGER PRIMARY KEY, symbol TEXT, side TEXT, size REAL, leverage REAL, entry_ts INTEGER, entry REAL, stop REAL, target REAL, exit_ts INTEGER, exit REAL, pnl REAL, reason TEXT, mode TEXT, why TEXT); CREATE TABLE candles_1m (symbol TEXT, ts INTEGER, c REAL);")
reanaliza.migreaza(con)
for i, (net, alt, tr, motiv, urm) in enumerate([(-40, {"sens_invers": 30}, {"acoperire": 1, "ts_trecut_pe_plus": None}, "Stop atins", 110.0),
                                                (30, {}, {"max_net": 31, "cedat_de_la_max": 1}, "Profit securizat", 95.0)], 1):
    t1 = 1_000_000_000_000 + i * 10_000_000
    con.execute("INSERT INTO trades VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, "C0", "long", 10.0, 2, t1 - 3_600_000, 100.0, 95.0, None, t1, 100.0, net, motiv, "simulare", ""))
    con.execute("INSERT INTO rean_cazuri VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, "r", "v", 1, t1 - 3_600_000, t1, "C0", 1, net, net + 2, -1, -1, 0, "complet",
                "pierdere" if net < 0 else "castig", 0, 50.0, json.dumps(tr), json.dumps(alt), "[]", "determinată", "analizat", 0, 0))
    con.executemany("INSERT INTO candles_1m VALUES (?,?,?)", [("C0", t1 + k * 60_000, urm) for k in range(1, 61)])
con.commit(); con.close()
m0 = f.stat().st_mtime
d = L.calculeaza(f, forteaza=True)
tz = {t["id"]: {u["id"] for u in t["unghiuri"]} for t in d["tranzactii"]}
v(d["n"] == 2 and d["castiguri"] == 1 and {"directie_gresita", "niciodata_pe_plus", "stop_prea_strans"} <= tz[1], f"pierderea privită din mai multe unghiuri: {sorted(tz[1])}")
v(tz[2] == {"iesire_buna", "curata"}, f"și câștigul primește verdict: {sorted(tz[2])}")
v(d["lectii"][0]["id"] not in ("curata", "iesire_buna") and all(a["titlu"] for a in d["lectii"]), "lecțiile sunt ordonate după cât au costat, cele de corectat primele")
v(f.stat().st_mtime == m0 and d["unghiuri_urmarite"] == len(L.UNGHIURI), "numai citire; " + str(len(L.UNGHIURI)) + " unghiuri urmărite")
print("TOATE OK" if ok else "EȘEC"); sys.exit(0 if ok else 1)
