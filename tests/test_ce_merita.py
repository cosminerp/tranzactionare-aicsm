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
    assert CM.verdict(40, 5.0, 1.0, 30) == "candidat: de confirmat"
    t = CM.tabel({}, ogl(2, -36.8, 0, 0.0, 2, 36.8, 0.0), {}, {})
    r = {x["id"]: x for x in t["randuri"]}
    assert r["politica_actuala"]["verdict"] == "martor" and r["B"]["verdict"] == "în colectare (2 / 30)" and r["B"]["mature"] == 2 and r["B"]["economie_neta_usd"] == 36.8
    assert r["B"]["fata_de_martor_usd"] == 36.8 and r["numerar"]["net_usd"] == 0.0
    assert t["concluzie"].startswith("Încă nicio strategie") and t["candidati"] == []
    print("OK   regula fixă: în colectare sub prag; pierde; nu bate martorul; candidat de confirmat; economia netă a refuzurilor = evitat − ratat")


def t02_martorii_pe_studiu_si_candidati():
    lab = {"versiune": "laborator-virtual-4", "portofolii": {"de la T0": {"R07": {"mature_eligibile": 35, "net_usd": 50.0, "refuzuri_ipotetice": 0},
           "R07_aleator": {"mature_eligibile": 35, "net_usd": 20.0}, "R07_invers": {"mature_eligibile": 35, "net_usd": -60.0},
           "R07_volum": {"mature_eligibile": 10, "net_usd": 30.0, "date_insuficiente": 2}}}}
    fin = {"versiune": "finantare-v2-2", "capital_initial": 10_000.0, "strategii": [
        {"id": "A2", "nume": "A2", "zile_finale": 8, "capital": 10_050.0}, {"id": "P", "nume": "P", "zile_finale": 8, "capital": 10_010.0},
        {"id": "aleator_01", "nume": "aleator", "zile_finale": 8, "capital": 10_020.0}, {"id": "numerar", "nume": "numerar", "zile_finale": 8, "capital": 10_000.0}]}
    net = {"versiune": "x", "ferestre_inchidere": {"PROSPECTIV": {"variante": {"A": {"tranzactii": 40, "net_usd": -20.0},
           "B_vechi_martor": {"tranzactii": 10, "refuzate": 30, "net_usd": -2.0, "fata_de_A_usd": 18.0, "pierderi_evitate_usd": 25.0, "castiguri_ratate_usd": 7.0}}}}}
    t = CM.tabel(lab, ogl(40, -20.0, 10, -2.0, 30, 25.0, 7.0, 40, -10.0, 40, -4.0), fin, net)
    r = {(x["studiu"], x["id"]): x for x in t["randuri"]}
    assert r[("laborator", "R07")]["fata_de_martor_usd"] == 30.0 and r[("laborator", "R07")]["verdict"] == "candidat: de confirmat"
    assert r[("laborator", "R07_invers")]["verdict"] == "martor" and r[("finantare", "aleator_01")]["verdict"] == "martor" and r[("laborator", "R07_volum")]["verdict"] == "în colectare (10 / 30)"
    assert r[("laborator", "R07_volum")]["nota"] == "date insuficiente: 2"
    assert r[("finantare", "A2")]["martor"] == "numerar" and r[("finantare", "A2")]["verdict"] == "candidat: de confirmat"
    assert r[("finantare", "P")]["martor"] == "aleator_01" and r[("finantare", "P")]["fata_de_martor_usd"] == -10.0 and r[("finantare", "P")]["verdict"] == "nu bate martorul"
    assert r[("oglinda", "B")]["verdict"] == "pierde" and r[("oglinda", "B")]["economie_neta_usd"] == 18.0       # B mai bun decât martorul, dar tot pe minus
    assert r[("oglinda", "stop_1_25")]["fata_de_martor_usd"] == 6.0 and r[("oglinda", "stop_1_25")]["verdict"] == "pierde"
    assert r[("m43_net", "B_net")]["verdict"] == "pierde" and r[("m43_net", "B_net")]["mature"] == 40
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
    assert "write_text" not in src and ".execute(" not in src and "open(" not in src
    w = (Path(CM.__file__).parent / "web.py").read_text(encoding="utf-8"); assert '@app.get("/api/monitor/ce_merita")' in w
    print("OK   pagina numai citește rezumatele (director gol: nimic creat); fără rețea, fără bază de date, fără drum spre bursă; ruta înregistrată")


if __name__ == "__main__":
    for f in (t01_regula_verdictului, t02_martorii_pe_studiu_si_candidati, t03_numai_citire_fara_retea):
        f()
    print("REZULTAT: TOATE OK")
