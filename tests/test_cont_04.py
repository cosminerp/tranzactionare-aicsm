import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
"""[CONT] 04 — U5 (P-URGENT): situația P&L pe zi separată pe tranzacții „învățare” și „peste prag”.

Pe codul vechi pică: `contabilitate_pnl` nu are `tip_tranzactie`, perioadele n-au `pe_tip`, situația n-are
`pe_tip_total` / `deschise_pe_tip`, iar cardul din panou n-are tabelul pe tip. Verifică: clasificarea după eticheta
motorului (cu sau fără diacritice), identitatea Σ tipuri + acoperire + rânduri fără tranzacție = net realizat
(≤ 0,01 USD), numărul de intrări/închise/câștigătoare, netul pe tranzacție = netul din registru, acoperirea în afara
tipurilor, nerealizatul pozițiilor deschise numai din bare încheiate (fără viitor). Rulează: python tests/test_cont_04.py"""
import os
import shutil
import sys
import tempfile
import time

TMP = tempfile.mkdtemp(prefix="pariuai_cont04_")
os.environ["PARIUAI_DATA"] = TMP
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.contabilitate_pnl import SituatiePnL, situatie, text_scurt, tip_tranzactie  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
INV = "[învățare] LONG (crește): E_net +11.0 pb, cel mai bun LONG din 69 piețe lichide"
PRAG = "SHORT (scade): trend -0.18, revenire -0.39, relatii -0.17"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def broker_nou():
    d = tempfile.mkdtemp(dir=TMP)
    st = Store(os.path.join(d, "memorie.db"))
    b = PaperBroker(st, 10000.0)
    b.file = type(b.file)(os.path.join(d, "simulare.json"))
    b.mijloc_fn = lambda s: None
    return st, b


def test_clasificarea():
    assert tip_tranzactie(INV) == "invatare"
    assert tip_tranzactie("[învaţare] SHORT") == "invatare"        # ţ cu sedilă
    assert tip_tranzactie("  [INVATARE] fără diacritice") == "invatare"
    assert tip_tranzactie(PRAG) == "peste_prag"
    assert tip_tranzactie("SHORT ... [învățare] în mijloc") == "peste_prag"   # numai eticheta de la început contează
    assert tip_tranzactie(None) == "peste_prag" and tip_tranzactie("") == "peste_prag"
    ok("clasificarea: „[învățare]” la început (ă/ț, ţ, fără diacritice) = învățare; restul = peste prag")


def test_pe_tip_identitate_si_numere():
    st, b = broker_nou()
    # învățare: LONG câștigător (funding încasat), apoi LONG pierzător; peste prag: SHORT pierzător
    b.open("AAA/USD:USD", 1, 10, 100.0, 95, 3, INV, 5, spread=0.001)
    b.apply_funding("AAA/USD:USD", -0.001, 100.0)                        # LONG încasează 1,00 USD
    b.close("AAA/USD:USD", 104.0, "timp expirat", spread=0.001)
    b.open("BBB/USD:USD", 1, 5, 50.0, 48, 3, INV, 5, spread=0.001)
    b.close("BBB/USD:USD", 48.0, "stop-loss", spread=0.001)
    b.open("CCC/USD:USD", -1, 2, 200.0, 210, 3, PRAG, 20, spread=0.002)
    b.apply_funding("CCC/USD:USD", 0.0005, 200.0)                        # SHORT încasează 0,20 USD
    b.close("CCC/USD:USD", 205.0, "stop-loss", spread=0.002)
    b.set_hedge("BTC/USD:USD", -0.01, 50000.0, spread=0.0002)             # acoperirea nu ține de un tip
    b.set_hedge("BTC/USD:USD", 0.0, 49000.0, spread=0.0002)
    st.execute("INSERT INTO jurnal_contabil (ts, mod, simbol, tip, suma_usd, trade_id, nota) VALUES (?,?,?,?,?,?,?)",
               (int(time.time() * 1000), "simulare", None, "diferenta_neexplicata", -0.05, None, "test"))
    s = SituatiePnL(st, "simulare", 10000.0).situatie(2, 1)
    z = s["zile"][-1]
    L, PT = z["linii"], z["pe_tip"]
    # netul fiecărui tip = Σ rândurilor registrului ale tranzacțiilor de acel tip
    reg = {}
    for tid, suma in st.query("SELECT trade_id, SUM(suma_usd) FROM jurnal_contabil WHERE trade_id IS NOT NULL "
                              "GROUP BY trade_id"):
        reg[tid] = float(suma)
    why = dict(st.query("SELECT id, why FROM trades"))
    for k in ("invatare", "peste_prag"):
        exp = sum(v for tid, v in reg.items() if tip_tranzactie(why[tid]) == k)
        assert abs(PT[k]["net"] - exp) < 0.011, (k, PT[k]["net"], exp)
        assert abs(s["pe_tip_total"][k]["net"] - exp) < 0.011, (k, s["pe_tip_total"][k], exp)
    # identitatea: Σ tipuri + acoperire + fără tranzacție = net realizat; controlul o include
    tot = PT["invatare"]["net"] + PT["peste_prag"]["net"] + L["acoperire"] + z["fara_tranzactie"]
    assert abs(tot - L["net_realizat"]) < 0.011, (tot, L["net_realizat"])
    assert abs(z["fara_tranzactie"] + 0.05) < 1e-9 and L["acoperire"] != 0, (z["fara_tranzactie"], L["acoperire"])
    assert z["control"]["ok"] and abs(z["control"]["abatere_pe_tip_usd"]) <= 0.01 and s["control_ok"], z["control"]
    # numerele
    I, P = PT["invatare"], PT["peste_prag"]
    assert (I["intrari"], I["inchise"], I["castigatoare"], I["directie_nimerita"]) == (2, 2, 1, 1), I
    assert (P["intrari"], P["inchise"], P["castigatoare"], P["directie_nimerita"]) == (1, 1, 0, 0), P
    assert abs(I["net_pe_tranzactie"] - I["net_inchise"] / 2) < 0.006 and abs(I["net_inchise"] - I["net"]) < 0.011, I
    assert abs(I["pct_castigatoare"] - 50.0) < 1e-9 and P["pct_castigatoare"] == 0.0, (I, P)
    # brut la mijloc = factor + selecție, și pe tip; liniile tipurilor dau liniile perioadei (fără acoperire)
    for q in (I, P):
        assert abs(q["factor"] + q["selectie"] - q["brut_mijloc"]) < 0.011, q
        assert abs(q["brut_mijloc"] + q["spread_alunecare"] + q["comisioane"] + q["finantare"] - q["net"]) < 0.011, q
    for k in ("brut_mijloc", "spread_alunecare", "comisioane", "finantare"):
        assert abs(I[k] + P[k] - L[k]) < 0.011, (k, I[k], P[k], L[k])
    assert abs(I["finantare"] - 1.0) < 1e-6 and abs(P["finantare"] - 0.2) < 1e-6, (I["finantare"], P["finantare"])
    # tranzacțiile au tipul
    assert {t["id"]: t["tip"] for t in s["tranzactii"]} == {1: "invatare", 2: "invatare", 3: "peste_prag"}
    txt = text_scurt(s)
    assert "învățare" in txt and "peste prag" in txt, txt
    ok(f"pe tip: învățare {I['net']:+.2f} USD (2 intrări, 1/2 pe plus), peste prag {P['net']:+.2f} (1, 0/1); "
       f"Σ tipuri + acoperire {L['acoperire']:+.2f} + fără tranzacție -0,05 = net realizat {L['net_realizat']:+.2f}")


def test_deschise_fara_viitor():
    st, b = broker_nou()
    b.open("NAT/USD:USD", 1, 100, 3.0, 2.9, 3, INV, 5, spread=0.0)
    b.open("XYZ/USD:USD", -1, 10, 20.0, 21, 3, PRAG, 5, spread=0.0)
    acum = int(time.time() * 1000)
    t_inch = (acum // H) * H - H       # bara încheiată la ultima oră plină
    t_curs = (acum // H) * H           # bara în curs (se termină după acum): nu se folosește
    st.executemany("INSERT INTO candles VALUES (?,?,?,?,?,?,?)",
                   [("NAT/USD:USD", t_inch, 3.1, 3.1, 3.1, 3.1, 1.0), ("NAT/USD:USD", t_curs, 9.9, 9.9, 9.9, 9.9, 1.0),
                    ("XYZ/USD:USD", t_inch, 19.0, 19.0, 19.0, 19.0, 1.0)])
    e_nat = st.query("SELECT entry FROM trades WHERE symbol='NAT/USD:USD'")[0][0]
    e_xyz = st.query("SELECT entry FROM trades WHERE symbol='XYZ/USD:USD'")[0][0]
    D = SituatiePnL(st, "simulare", 10000.0).deschise_pe_tip(acum)
    assert D["invatare"]["n"] == 1 and D["invatare"]["piete"] == ["NAT"], D
    assert abs(D["invatare"]["nerealizat"] - round(100 * (3.1 - e_nat), 2)) < 0.006, (D, e_nat)
    assert abs(D["peste_prag"]["nerealizat"] - round(-10 * (19.0 - e_xyz), 2)) < 0.006, (D, e_xyz)
    s = SituatiePnL(st, "simulare", 10000.0).situatie(1, 1)
    z = s["zile"][-1]["pe_tip"]
    assert (z["invatare"]["intrari"], z["peste_prag"]["intrari"]) == (1, 1) and z["invatare"]["inchise"] == 0, z
    assert z["invatare"]["net"] < 0 and z["invatare"]["comisioane"] < 0, z   # comisionul de intrare e deja realizat
    ok(f"deschise pe tip: nerealizat din ultima bară încheiată (învățare {D['invatare']['nerealizat']:+.2f}, "
       f"peste prag {D['peste_prag']['nerealizat']:+.2f}); bara în curs nu intră; comisionul de intrare e în net")


def test_panou():
    st, b = broker_nou()
    v = situatie(st, "simulare", 10000.0)
    assert "pe_tip_total" in v and "deschise_pe_tip" in v and v["nume_tip"]["invatare"] == "Învățare"
    html = open(os.path.join(ROOT, "pariuai", "static", "index.html"), encoding="utf-8").read()
    assert 'id="tPnlTip"' in html and "pe_tip_total" in html and "deschise_pe_tip" in html, "cardul pe tip lipsește"
    ok("panoul: tabelul „Pe tip” (Azi / Ieri / Săpt. / Total + intrări) în cardul „Situația P&L”, din /api/pnl")


if __name__ == "__main__":
    print("[CONT] 04 — P&L pe învățare / peste prag (U5)")
    try:
        for f in (test_clasificarea, test_pe_tip_identitate_si_numere, test_deschise_fara_viitor, test_panou):
            f()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"OK: {len(PASSED)} teste")
