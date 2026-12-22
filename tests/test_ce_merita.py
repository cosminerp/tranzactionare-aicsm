"""„Ce merită tranzacționat?”: regula fixă a verdictului (în colectare / pierde / nu bate martorul / candidat), martorii corecți pe
fiecare studiu, economia netă a refuzurilor, pagina numai citește (fără scriere, fără rețea, fără drum spre bursă)."""
import ast
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import ce_merita as CM  # noqa: E402


def ogl(m, nm, bm, bn, bref, ev, rat, am=None, an=None, sm=None, sn=None):
    return {"versiune": "laborator-oglinda-3", "T0_ms": 1, "ferestre": {"de la T0": {
        "politica_actuala": {"mature": m, "net_virtual_usd": nm}, "B": {"mature": bm, "net_virtual_usd": bn, "refuzate": bref, "refuzuri_comparabile": bref,
        "pierderi_evitate_usd": ev, "castiguri_ratate_usd": rat}, "A_traseu": {"mature": am, "net_virtual_usd": an},
        "A_mic": {"mature": am, "net_virtual_usd": an}, "stop_1_25": {"mature": sm, "net_virtual_usd": sn}}}}


def t01_regula_verdictului():
    assert CM.verdict(2, -36.8, None, 30) == "în colectare (2 / 30)"
    assert CM.verdict(40, -5.0, 3.0, 30) == "pierde"
    assert CM.verdict(40, 5.0, -1.0, 30) == "nu bate martorul" and CM.verdict(40, 5.0, None, 30) == "nu bate martorul"
    assert CM.verdict(40, 5.0, 1.0, 30) == "candidat: de confirmat" and CM.verdict(40, 0.0, 5.0, 30) == "egal cu numerarul"     # H09
    t = CM.tabel({}, ogl(2, -36.8, 0, 0.0, 2, 36.8, 0.0), {}, {})
    r = {x["id"]: x for x in t["randuri"]}
    assert r["politica_actuala"]["verdict"] == "martor" and r["B"]["verdict"] == "în colectare (2 / 100)" and r["B"]["mature"] == 2 and r["B"]["economie_neta_usd"] == 36.8
    assert r["B"]["fata_de_martor_usd"] == 36.8 and r["numerar"]["net_usd"] == 0.0
    assert t["concluzie"].startswith("Încă nicio strategie") and t["candidati"] == []
    print("OK   regula fixă: în colectare sub prag; pierde; nu bate martorul; candidat de confirmat; economia netă a refuzurilor = evitat − ratat")


def t02_martorii_pe_studiu_si_candidati():
    lab = {"versiune": "laborator-virtual-4", "portofolii": {"de la T0": {"R07": {"mature_eligibile": 135, "net_usd": 50.0, "refuzuri_ipotetice": 0},
           "R07_aleator": {"mature_eligibile": 135, "net_usd": 20.0}, "R07_invers": {"mature_eligibile": 135, "net_usd": -60.0},
           "R07_volum": {"mature_eligibile": 10, "net_usd": 30.0, "date_insuficiente": 2}}}}
    fin = {"versiune": "finantare-v2-3", "capital_initial": 10_000.0, "strategii": [
        {"id": "A2", "nume": "A2", "zile_finale": 31, "capital": 10_050.0}, {"id": "P", "nume": "P", "zile_finale": 31, "capital": 10_010.0},
        {"id": "aleator_01", "nume": "aleator", "zile_finale": 31, "capital": 10_020.0}, {"id": "numerar", "nume": "numerar", "zile_finale": 31, "capital": 10_000.0}]}
    net = {"versiune": "x", "ferestre_inchidere": {"PROSPECTIV": {"variante": {"A": {"tranzactii": 140, "net_usd": -20.0},
           "B_vechi_martor": {"tranzactii": 10, "refuzate": 130, "net_usd": -2.0, "fata_de_A_usd": 18.0, "pierderi_evitate_usd": 25.0, "castiguri_ratate_usd": 7.0}}}}}
    t = CM.tabel(lab, ogl(140, -20.0, 10, -2.0, 130, 25.0, 7.0, 140, -10.0, 140, -4.0), fin, net)
    r = {(x["studiu"], x["id"]): x for x in t["randuri"]}
    assert r[("laborator", "R07")]["fata_de_martor_usd"] == 30.0 and r[("laborator", "R07")]["verdict"] == "candidat: de confirmat"
    assert r[("laborator", "R07_invers")]["verdict"] == "martor" and r[("finantare", "aleator_01")]["verdict"] == "martor" and r[("laborator", "R07_volum")]["verdict"] == "în colectare (10 / 100)"
    assert r[("laborator", "R07_volum")]["nota"] == "date insuficiente: 2"
    assert r[("finantare", "A2")]["martor"] == "numerar" and r[("finantare", "A2")]["verdict"] == "candidat: de confirmat"
    assert r[("finantare", "P")]["martor"] == "aleator_01" and r[("finantare", "P")]["fata_de_martor_usd"] == -10.0 and r[("finantare", "P")]["verdict"] == "nu bate martorul"
    assert r[("oglinda", "B")]["verdict"] == "pierde" and r[("oglinda", "B")]["economie_neta_usd"] == 18.0       # B mai bun decât martorul, dar tot pe minus
    assert r[("oglinda", "stop_1_25")]["fata_de_martor_usd"] == 6.0 and r[("oglinda", "stop_1_25")]["verdict"] == "pierde"
    assert r[("m43_net", "B_net")]["verdict"] == "pierde" and r[("m43_net", "B_net")]["mature"] == 140
    assert set(t["candidati"]) == {"R07", "A2"} and t["concluzie"].startswith("Candidați de confirmat")
    assert all(x["istoric"] is None or isinstance(x["istoric"], str) for x in t["randuri"])
    print("OK   martorii corecți (sens aleator, numerar, aleator_01, politica actuală, A refăcut, A); candidații numai peste prag și peste martor; nimic promovat")


def t03_numai_citire_fara_retea():
    d = tempfile.mkdtemp(); inainte = sorted(os.listdir(d))
    t = CM.raspuns(d)
    assert sorted(os.listdir(d)) == inainte and t["randuri"][-1]["id"] == "numerar" and t["concluzie"].startswith("Încă nicio strategie")
    src = Path(CM.__file__).read_text(encoding="utf-8"); arb = ast.parse(src)
    imp = {a.name.split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.Import) for a in n.names} | {(n.module or "").split(".")[0] for n in ast.walk(arb) if isinstance(n, ast.ImportFrom)}
    assert not imp & {"requests", "urllib", "http", "socket", "ccxt", "broker", "aiohttp", "websocket"}, imp
    assert "write_text" not in src and "open(" not in src and "mode=ro" in src
    for cuv in ("INSERT", "UPDATE ", "DELETE", "CREATE", "DROP", "REPLACE"): assert cuv not in src, cuv
    w = (Path(CM.__file__).parent / "web.py").read_text(encoding="utf-8"); assert '@app.get("/api/monitor/ce_merita")' in w
    print("OK   pagina numai citește rezumatele (director gol: nimic creat); fără rețea, fără bază de date, fără drum spre bursă; ruta înregistrată")


def t04_decizii_grupate_si_starea_datelor():
    """Secțiunea „decizii”: din bazele laboratorului și oglinzii (numai citire), grupate SIMULARE ÎN TIMP REAL / DATE INSUFICIENTE / ISTORIC,
    cu semnal, cost și marjă prudentă (laborator), estimarea M43 și pragul (oglindă), alegere, motiv, rezultat sau „în maturizare”, martorul."""
    import json, sqlite3
    from pariuai import laborator_virtual as LV, laborator_oglinda as LO
    d = tempfile.mkdtemp()
    c = sqlite3.connect(d + "/laborator_virtual.db"); c.executescript(LV.SCHEMA)
    for k, (dec, mot, st, net) in enumerate((("intrare", None, "inchisa", 12.5), ("refuz", "volum relativ 1.20 < 1.5", "deschisa", None), ("date insuficiente", "date insuficiente: volum lipsă în cele 21 de bare", None, None))):
        ch = f"R07_1h|X/USD:USD|{k}"
        c.execute("INSERT INTO lv_observatii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (ch, "v", "R07", "X/USD:USD", "original", 1000 + k, 2000 + k, 2000 + k, 1, 0.5, 100.0,
                  "intrare", None, json.dumps({"vr": 1.2, "atr": 0.4}), 12.0, 23.0, 100.0))
        c.execute("INSERT INTO lv_decizii (portofoliu, versiune_model, cheie, simbol, lista, sens, decizie, motiv, ts_decizie, distanta, risc_usd) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  ("R07_volum", "x", ch, "X/USD:USD", "original", 1, dec, mot, 3000 + k, 0.5, 100.0))
        if st: c.execute("INSERT INTO lv_pozitii (decizie_id, ipotetic, stare, net, finantare_ore_lipsa) VALUES (?,?,?,?,0)", (k + 1, 1 if dec == "refuz" else 0, st, net))
    c.commit(); c.close()
    o = sqlite3.connect(d + "/laborator_oglinda.db"); o.executescript(LO.SCHEMA)
    o.execute("INSERT INTO lo_intrari VALUES (1,'Y/USD:USD',1,5000,5001,100,10,99,12,-20.0,'m43','explorare',21600000,8.33,NULL)")
    o.execute("INSERT INTO lo_intrari VALUES (2,'Z/USD:USD',-1,5100,5101,100,10,101,NULL,NULL,NULL,'explorare',21600000,NULL,'risc inițial nedocumentat')")
    for tid, port, dec in ((1, "B", "refuz"), (1, "politica_actuala", "intrare"), (2, "B", "date insuficiente"), (2, "politica_actuala", "date insuficiente")):
        o.execute("INSERT INTO lo_decizii VALUES (?,?,?,?,?,?,?)", (tid, port, dec, "estimarea dinaintea plafonului -20.0 pb < -15 pb" if dec == "refuz" else None, 5001, 10, 99))
    for port in ("B", "politica_actuala"):
        o.execute("INSERT INTO lo_rezultate (trade_id, portofoliu, ts, stare, net_virtual) VALUES (1,?,6000,?,-17.37)", (port, "matur (ipotetic)" if port == "B" else "matur"))
    o.commit(); o.close()
    r = CM.decizii(d, acum_ms=10_000)
    lab = [x for x in r["randuri"] if x["studiu"] == "laborator"]; og = [x for x in r["randuri"] if x["studiu"] == "oglinda"]
    assert [x["grup"] for x in lab] == [CM.GRUP_LIPSA, CM.GRUP_SIM, CM.GRUP_SIM] and lab[0]["rezultat"] == "fără poziție"
    assert lab[1]["rezultat"] == "în maturizare" and lab[1]["motiv"].startswith("volum relativ") and lab[2]["net_usd"] == 12.5 and lab[2]["cost_pb"] == 12.0 and lab[2]["marja_prudenta_pb"] == 23.0
    assert lab[2]["dovezi"]["vr"] == 1.2
    assert og[0]["grup"] == CM.GRUP_LIPSA and og[1]["estimare_pb"] == -20.0 and og[1]["alegere"] == "refuz" and og[1]["rezultat"] == "ipotetic matur" and og[1]["martor_usd"] == -17.37
    assert sum(1 for x in r["randuri"] if x["grup"] == CM.GRUP_IST) == len(CM.ISTORIC)
    sd = r["stare_date"]; assert sd["laborator"]["in_maturizare"] == 1 and sd["oglinda"]["in_maturizare"] == 0 and sd["varsta_datelor_s"] == 5
    assert CM.decizii(d, acum_ms=5500)["stare_date"]["oglinda"]["in_maturizare"] == 1
    assert CM.decizii(d, acum_ms=5500)["randuri"][1]["rezultat"] == "în maturizare"      # rezultatul matur după T nu apare la T
    print("OK   decizii grupate SIMULARE / DATE INSUFICIENTE / ISTORIC: semnal, cost, marjă, estimare, alegere, motiv, dovezi, rezultat sau în maturizare, martorul; starea datelor")


if __name__ == "__main__":
    for f in (t01_regula_verdictului, t02_martorii_pe_studiu_si_candidati, t03_numai_citire_fara_retea, t04_decizii_grupate_si_starea_datelor):
        f()
    print("REZULTAT: TOATE OK")
