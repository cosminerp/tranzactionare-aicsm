"""Mandatul 22 §2 — reproducerile din probe_cont22 transformate în regresii cu comportamentul corect (inclusiv după repornire):
cotația întârziată + scadența pe poziție, finanțarea decontată separat de execuție, cohortele cu cont propriu și referință
declarată, reconcilierea capitalului, alocarea pe rang și decizia marginală (păstrare și refuz)."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import portofoliu_m21 as pm  # noqa: E402
from pariuai import registru_m21 as rg  # noqa: E402

H = rg.H
T = 20000 * 24 * H
U = T + 24 * H
S = "PF_XBTUSD"
OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


def cohort(r, v="1"):
    return rg.cohorta(r, dict(sha_model="model" + v, sha_cod="cod", configuratie={}, inghetat_la_ms=T - H))


def emit(r, co, t, w, s=S, **k):
    return rg.emite(r, cohorta_id=co, strategie=pm.STRATEGIE, simbol=s, t=t, h=24, ultim_input=t, trasaturi={"x": 1}, pondere=w,
                    now=lambda: t + 1000, **k)


def quotes(r, t, lipsa=(), offset=2000, px=100.0):
    rg.instantaneu(r, [(t + offset, s, px, px + 0.02, 100., 100., None, None, "test", None) for s in pm.rg_contracte() if s not in lipsa])


def fin_ok(rata=0.0001, ref=100.0):
    return lambda s, a, b: [(t, rata, ref) for t in range((a // H + 1) * H, b // H * H + 1, H)]


def fin_lipsa(s, a, b):
    return None


with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    # ---- 1) cotația întârziată: așteaptă până la +120 s, apoi termenul se înregistrează; poziția expirată se închide EXACT o dată la
    #         prima cotație validă de după scadență (+150 s), inclusiv după repornire (cont nou pe aceeași bază)
    r = rg.deschide(d / "r1.db")
    co = cohort(r)
    c = pm.Cont(d / "c1", co)
    emit(r, co, T, 1)
    quotes(r, T)
    c.pas(r, T, fin_ok(), now=lambda: T + 110_000)
    emit(r, co, U, 0)
    quotes(r, U, lipsa=(S,))
    a = c.pas(r, U, fin_ok(), now=lambda: U + 110_000)
    check("+110 s: aștept cotația (coada de reîncercări)", a.get("stare", "").startswith("aștept"))
    check("coada persistentă conține termenul neexecutat", U in c.restante(r, now=lambda: U + 115_000))
    b = c.pas(r, U, fin_ok(), now=lambda: U + 135_000)
    check("+135 s: termen înregistrat cu activul expirat, fără deschidere retroactivă", any("date expirate" in x for x in b["diferenta"]["divergente"]))
    quotes(r, U, offset=150_000)
    c2 = pm.Cont(d / "c1", co)                                    # „repornire”: același cont, obiect nou
    inch = c2.inchide_expirate(r, fin_ok(), now=lambda: U + 151_000)
    poz = c2.raport(r, U + 151_000)["diferenta"]["pozitii"]
    check("+151 s: poziția expirată închisă la cotația de +150 s", S in inch.get("diferenta", []) and S not in poz, str(inch))
    din_nou = c2.inchide_expirate(r, fin_ok(), now=lambda: U + 400_000)
    cc = sqlite3.connect(c2.db)
    n = cc.execute("SELECT COUNT(*), MIN(ts_cotatie) FROM tranz21 WHERE varianta = 'diferenta' AND faza = 'inchidere_scadenta'").fetchone()
    cc.close()
    check("închisă exact o dată, la cotația la care chiar s-a putut ieși", din_nou == {} and n[0] == 1 and n[1] == U + 150_000, str(n))
    rp = c2.raport(r, U + 400_000)
    check("costul ieșirilor la scadență raportat separat", rp["diferenta"]["iesiri_la_scadenta_cost_usd"] > 0)
    check("restanța dispare după execuție", U not in c2.restante(r, now=lambda: U + 400_000))
    r.close()

    # ---- 2) finanțarea: lipsa ratei nu publică cost 0 definitiv; segmentele se decontează ulterior, chiar după închidere
    r = rg.deschide(d / "r2.db")
    co = cohort(r)
    c = pm.Cont(d / "c2", co)
    emit(r, co, T, 1)
    quotes(r, T)
    c.pas(r, T, fin_lipsa, now=lambda: T + 110_000)
    emit(r, co, U, 0)
    quotes(r, U)
    c.pas(r, U, fin_lipsa, now=lambda: U + 110_000)
    rp = c.raport(r, U + 110_000)
    check("rată lipsă → „provizoriu”, ore nedecontate numărate", rp["provizoriu"] and rp["ore_finantare_nedecontate"] >= 24 * len(pm.VARIANTE),
          f"({rp['ore_finantare_nedecontate']} ore)")
    st = c.deconteaza(fin_ok(0.0001, 100.0), now=lambda: U + 210_000)
    rp = c.raport(r, U + 210_000)
    q = 16.665                                                    # 10.000/6/100.01 rotunjit la lotul 0,0001… verificat din tranzacții
    cc = sqlite3.connect(c.db)
    qq = cc.execute("SELECT qty FROM tranz21 WHERE varianta = 'rotatie' AND faza = 'deschidere'").fetchone()[0]
    ore = cc.execute("SELECT COUNT(*), COUNT(DISTINCT ora) FROM dec21 WHERE varianta = 'rotatie'").fetchone()
    cc.close()
    asteptat = qq * 0.0001 * 100.0 * 24
    check("decontarea reluată după închiderea cantității: 24 de ore, grilă exactă, fără dubluri", ore == (24, 24) and not rp["provizoriu"], str(ore))
    check("suma = cantitate × rata orei × referința orei (nu × preț final)", abs(rp["rotatie"]["finantare_decontata_usd"] - round(asteptat, 2)) < 0.011,
          f"({rp['rotatie']['finantare_decontata_usd']} vs {asteptat:.2f})")
    check("semn: LONG plătește rata pozitivă", rp["rotatie"]["finantare_decontata_usd"] > 0)
    st2 = c.deconteaza(fin_ok(0.0001, 100.0), now=lambda: U + 999_000)
    check("decontarea e idempotentă (a doua oară nu adaugă nimic)", st2["ore_decontate"] == 0)
    r.close()

    # ---- 3) cohortele: două modele cu sensuri opuse → fiecare cont își urmează cohorta; fără alegere după hash
    r = rg.deschide(d / "r3.db")
    ca, cb = sorted([cohort(r, "a"), cohort(r, "b")])
    emit(r, ca, T, -1)
    emit(r, cb, T, 1)
    quotes(r, T)
    A, B = pm.Cont(d / "c3", ca), pm.Cont(d / "c3", cb)
    A.pas(r, T, fin_ok(), now=lambda: T + 130_000)
    B.pas(r, T, fin_ok(), now=lambda: T + 130_000)
    pa, pb = A.raport(r, T + 130_000)["diferenta"]["pozitii"], B.raport(r, T + 130_000)["diferenta"]["pozitii"]
    check("fiecare cohortă are contul ei (sensuri opuse păstrate)", pa.get(S, 0) < 0 < pb.get(S, 0), f"{pa} {pb}")
    try:
        pm.Cont(d / "c3b").pas(r, T, fin_ok(), now=lambda: T + 130_000)
        check("contul fără cohortă refuză să aleagă între cohorte după hash", False)
    except ValueError:
        check("contul fără cohortă refuză să aleagă între cohorte după hash", True)
    m = rg.metrici_prospective(d / "r3.db", cohorta=ca)
    ref = pm.desemneaza_referinta(d / "c3", cb, "R1: prima cohortă", T)
    check("referința declarată prin ID complet, cu reguli versionate și istoric", ref["cohorta"] == cb and ref["reguli"]["versiune"] == 1 and ref["istoric"])
    r.close()

    # ---- 4) reconcilierea capitalului: inițial + realizat + latent − comisioane − alunecare − finanțare − ieșire ipotetică
    r = rg.deschide(d / "r4.db")
    co = cohort(r)
    c = pm.Cont(d / "c4", co)
    emit(r, co, T, 1)
    quotes(r, T, px=100.0)
    c.pas(r, T, fin_ok(), now=lambda: T + 130_000)
    quotes(r, T, offset=3 * H, px=103.0)
    c.deconteaza(fin_ok(0.0001, 100.0), now=lambda: T + 3 * H + 10_000)
    rec = c.raport(r, T + 3 * H + 10_000)["rotatie"]
    suma = (rec["capital_initial_usd"] + rec["realizat_usd"] + rec["latent_usd"] - rec["comisioane_usd"] - rec["alunecare_usd"]
            - rec["finantare_decontata_usd"] - rec["cost_iesire_ipotetica_usd"])
    cc = sqlite3.connect(c.db)
    num = pm.Cont.numerar(cc, "rotatie")
    cc.close()
    qq = 16.665
    lich = num + qq * 103.0 - qq * 103.0 * pm.FX
    check("reconcilierea închide pe capitalul la lichidare", abs(suma - rec["capital_lichidare_usd"]) < 0.02 and abs(lich - rec["capital_lichidare_usd"]) < 0.05,
          f"({suma:.2f} / {rec['capital_lichidare_usd']} / {lich:.2f})")
    check("latent_usd nu mai e None; spreadul raportat informativ, nescăzut a doua oară", rec["latent_usd"] is not None and rec["spread_implicit_in_pret_usd"] > 0)
    r.close()

    # ---- 5) alocarea pe rang (M22 §5.3) și martorul 2/3
    m = pm.multiplicatori_rang({"A": (1, 10.0), "B": (1, 20.0), "C": (1, 30.0), "D": (-1, 5.0)})
    check("rang: trei ranguri → 1/3, 2/3, 1 din limită; n = 1 → 2/3", abs(m["A"] - 1 / 3) < 1e-9 and abs(m["B"] - 2 / 3) < 1e-9 and abs(m["C"] - 1) < 1e-9
          and abs(m["D"] - 2 / 3) < 1e-9, str(m))
    check("rang: media pe grup = 2/3 (același buget teoretic), niciun activ peste plafon",
          abs((m["A"] + m["B"] + m["C"]) / 3 - 2 / 3) < 1e-9 and max(m.values()) <= 1)
    m2 = pm.multiplicatori_rang({"A": (1, 10.0), "B": (1, 10.0)})
    check("rang: egalitățile mediate", abs(m2["A"] - 2 / 3) < 1e-9 and abs(m2["B"] - 2 / 3) < 1e-9)
    check("limita 1.666,67 USD: 556 / 1.111 / 1.667 USD", [round(x * 1666.67) for x in (m["A"], m["B"], m["C"])] == [556, 1111, 1667])

    # ---- 6) decizia marginală: păstrare și refuz, cu v_long/v_short/cost/banda cunoscute la decizie
    r = rg.deschide(d / "r6.db")
    co = cohort(r)
    c = pm.Cont(d / "c6", co)
    emit(r, co, T, 1, s="PF_XBTUSD", v_long=30.0, v_short=-50.0, cost_pb=16.0)
    emit(r, co, T, 1, s="PF_ETHUSD", v_long=30.0, v_short=-50.0, cost_pb=16.0)
    quotes(r, T)
    c.pas(r, T, fin_ok(), now=lambda: T + 130_000)
    emit(r, co, U, 0, s="PF_XBTUSD", v_long=5.0, v_short=-40.0, cost_pb=16.0)    # păstrare: 5 + 8 = 13 > banda 8
    emit(r, co, U, 0, s="PF_ETHUSD", v_long=-10.0, v_short=-30.0, cost_pb=16.0)  # refuz: −10 + 8 = −2 ≤ 8
    quotes(r, U)
    o = c.pas(r, U, fin_ok(), now=lambda: U + 130_000)
    mg = o["marginal"]
    check("marginal: păstrare când valoarea păstrării depășește banda", [x["simbol"] for x in mg["pastrari_marginale"]] == ["PF_XBTUSD"], str(mg["pastrari_marginale"]))
    check("marginal: refuz (închidere) când nu o depășește", [x["simbol"] for x in mg["refuzuri_marginale"]] == ["PF_ETHUSD"])
    rp = c.raport(r, U + 130_000)
    check("marginal ține XBT, diferența l-a închis", "PF_XBTUSD" in rp["marginal"]["pozitii"] and "PF_XBTUSD" not in rp["diferenta"]["pozitii"])
    r.close()

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
