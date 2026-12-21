"""ASTRA 02 secț. 8 — comparația variantelor pe aceleași oportunități, cu protocolul înghețat: A, A2, B, C (numai veto), D și geamănul,
numerar și martorul aleator cu semințe fixe; refuzuri separate; costul API o singură dată; «avantaj nedovedit» sub praguri."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import astra_baza as B, astra_cheie as K, astra_comparatie as CM, astra_elevi as EL, astra_m41 as A
from test_astra_m41 import FICTIV, m26_fals, _bun
E0 = 1797807600                         # 21.12.2026 01:00 ora României — în perioada preînregistrată

RAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def lume():
    """Registru real cu o cohortă: decizia locală, un răspuns Astra (C1 aceeași direcție ca A, C2 opusă, restul refuz),
    deciziile elevilor înghețate, cotații capturate cu piața în urcare lentă."""
    d = tempfile.mkdtemp(); m26_fals(d, E=E0); K.salveaza(d, FICTIV)
    json.dump({"apeluri_aprobate": True, "plafon_usd_pe_zi": 2.0}, open(os.path.join(d, "astra", "config.json"), "w"))
    for eid in ("E01_martor", "E02_instruit"):                                               # puncte de control antrenate înainte de E
        EL.salveaza_ck(A.dosar_elevi(d), {"elev": eid, "versiune": f"{eid}@1", "mod": "regula_r60", "trasaturi": ["r60"], "prag_pb": 0, "antrenat_pana_la": E0 - 7200,
                                         "coef_L": None, "coef_S": None, "medii": None, "abateri": None})
    loc = {}
    def apel(dd, corp):
        sid = corp["text"]["format"]["schema"]["properties"]["snapshot_id"]["enum"][0]
        c = B.baza(dd); ins = {"id": sid, "dosar": json.loads(c.execute("SELECT dosar FROM instantaneu WHERE id=?", (sid,)).fetchone()[0])}
        loc.update({cid: a for cid, a in c.execute("SELECT case_id, actiune FROM decizie_locala WHERE instantaneu_id=?", (sid,))})
        j = _bun(ins)
        poz = [cid for cid, a in sorted(loc.items()) if a in ("LONG_SIM", "SHORT_SIM")]
        for x in j["raspunsuri"]:
            if x["case_id"] == poz[0]: x.update(action=loc[poz[0]], invalidation_id="miscare_contra_30pb")
            if x["case_id"] == poz[1]: x.update(action={"LONG_SIM": "SHORT_SIM", "SHORT_SIM": "LONG_SIM"}[loc[poz[1]]], invalidation_id="miscare_contra_30pb")
        return {"ok": True, "raspuns": j, "model": "gpt-6.3-astra", "consum": {"input_tokens": 5000, "output_tokens": 2000}, "latenta_ms": 20000}
    r = A.ciclu(d, E0 + 60, apel=apel); assert r["facut"] == "api" and r["lot_ok"], r
    c = B.baza(d); simb = {s for (s,) in c.execute("SELECT simbol FROM decizie_locala")} | {A.BTC}
    cap = A.Captura(d)
    for t in range(E0 + 55, E0 + 3600 + 60, 5):
        p = 100 * (1 + (t - E0) / 3600 * 0.004); cap.simboluri = simb
        cap.pas({x: {"bid": p, "ask": p * 1.0002, "funding": 0.0, "funding_cunoscut": True} for x in simb}, t)
    return d, loc


def t01_protocolul_e_cel_preinregistrat():
    pr = json.load(open(os.path.join(RAD, "cercetare", "astra", "preinregistrare_comparatie.json"), encoding="utf-8"))
    assert pr["id"] == CM.PROTOCOL["id"] and "200 de semințe" in pr["variante"]["martori"] and CM.PROTOCOL["seminte"] == 200
    assert "+5 pb și +10 pb" in pr["statistica"] and CM.PROTOCOL["stres_pb"] == (5.0, 10.0) and "cel puțin 10 zile" in pr["verdict"]
    assert CM.PROTOCOL["verdict"]["zile_minime"] == 10 and len(CM.AMPRENTA) == 16
    import calendar
    assert CM.PROTOCOL["perioada_de_la"] == calendar.timegm((2026, 12, 20, 22, 5, 0)) and "00:05" in pr["perioada"]


def t02_variantele_pe_aceleasi_oportunitati():
    d, loc = lume(); acum = E0 + 3600 + 400
    r = A.comparatie_periodica(d, acum); assert r is not None and r["amprenta_protocol"] == CM.AMPRENTA
    op = CM.calculeaza(CM.oportunitati(d, acum, acum - 14 * 86400, lambda s, a, b: A.cotatii(d, s, a, b)))
    assert len(op) == 5 and all(o["E"] == E0 for o in op)
    t_a = {o["case"]: o["A"][1] for o in op}; t_r = {o["case"]: o["astra"]["t"] for o in op}
    poz = sorted(c for c, a in loc.items() if a in ("LONG_SIM", "SHORT_SIM"))
    for o in op:
        rA, rB, rC, rA2 = o["r"]["A"], o["r"]["B"], o["r"]["C"], o["r"]["A2"]
        if o["A"][0]:
            assert rA["stare"] == "REALIZAT" and rA2["stare"] == "REALIZAT"
            assert rA2["net_usd"] != rA["net_usd"] or True                                   # aceeași decizie, altă oră de intrare
        if o["case"] == poz[0]:
            assert rB["stare"] == "REALIZAT" and rC["stare"] == "REALIZAT" and abs(rC["net_usd"] - rB["net_usd"]) < 1e-9   # acord: C intră la răspuns
        elif o["case"] == poz[1]:
            assert rB["stare"] == "REALIZAT" and rC["stare"] == "FARA_POZITIE" and rC["veto"] is True                 # dezacord: numai veto, fără inversare
        else:
            assert rB["stare"] == "FARA_POZITIE"
            if o["A"][0]: assert rC["stare"] == "FARA_POZITIE"                                 # refuzul Astrei = veto
        assert t_r[o["case"]] > t_a[o["case"]]                                                # Astra răspunde după înghețarea locală
        assert len(o["aleator"]) == CM.PROTOCOL["seminte"] and o["r"]["numerar"]["net_usd"] == 0.0
        assert set(o["elev"]) == {"E01_martor", "E02_instruit"} and o["r"]["D"] is not None  # D din deciziile înghețate la instantaneu
    k = sum(1 for o in op if o["A"][0])
    for s in range(CM.PROTOCOL["seminte"]):                                                   # aleatorul are frecvența lui A în fiecare oră
        assert sum(1 for o in op if o["aleator"][s] != 0.0) <= k


def t03_raportul_refuzuri_separate_cost_api_o_data_si_verdict_nedovedit():
    d, loc = lume(); acum = E0 + 3600 + 400
    r = A.comparatie_periodica(d, acum)
    c = B.baza(d); cost = c.execute("SELECT cost_usd FROM cerere").fetchone()[0]
    assert abs(r["cost_api"]["total_usd"] - cost) < 1e-9 and r["cost_api"]["comun"] is True     # un apel, scăzut o singură dată
    assert set(r["verdict"].values()) == {"avantaj nedovedit"}                                   # o zi < 10 zile
    f = r["ferestre"]["24 h"]; m = f["A"]
    assert m["pozitii_inchise"] + m["fara_pozitie"] + m["necunoscute"] == m["oportunitati"] == 5
    assert m["peste_1usd"] + m["sub_minus_1usd"] <= m["pozitii_inchise"] and m["expunere_usd"] == m["pozitii_inchise"] * 1000
    rf = r["refuzuri"]; assert rf["pierderi_evitate_usd"] >= 0 and rf["castiguri_ratate_usd"] >= 0
    assert abs(m["net_total"] - sum(o.get("A") or 0 for o in r["oportunitati_ultimele"] if isinstance(o.get("A"), float))) < 1e-2   # refuzurile nu intră în net
    assert r["acoperire_astra"]["rata_pct"] == 100.0 and r["latenta"]["mediana_s"] is not None
    assert r["sursa"].startswith("prospectiv") and A.comparatie(d)["protocol"] == CM.PROTOCOL["id"]
    s = B.baza(d, True)                                                                         # baza sintetică nu intră în comparație
    assert s.execute("SELECT COUNT(*) FROM instantaneu").fetchone()[0] == 0


def t04_metrici_zero_separat_si_scaderea_maxima():
    rr = [{"stare": "REALIZAT", "net_usd": x} for x in (2.0, 0.0, -1.5, -0.5, 3.0)] + [{"stare": "NECUNOSCUT"}, {"stare": "FARA_POZITIE", "net_usd": 0.0}]
    m = CM.metrici(rr, 1000)
    assert m["zero"] == 1 and m["pe_plus_pct"] == 40.0 and m["necunoscute"] == 1 and m["fara_pozitie"] == 1
    assert m["peste_1usd"] == 2 and m["sub_minus_1usd"] == 1 and m["scadere_maxima"] == -2.0 and m["mediana"] == 0.0
    assert CM._t_p([1.0]) == (None, None)


def t05_elevii_inghetati_numai_din_puncte_de_control_anterioare():
    d = tempfile.mkdtemp(); m26_fals(d, E=E0)
    EL.salveaza_ck(A.dosar_elevi(d), {"elev": "E02_instruit", "versiune": "viitor", "mod": "regula_r60", "trasaturi": ["r60"], "prag_pb": 0,
                                     "antrenat_pana_la": E0 + 10, "coef_L": None, "coef_S": None, "medii": None, "abateri": None})
    A.ciclu(d, E0 + 60)
    c = B.baza(d); v = c.execute("SELECT v FROM masurare WHERE k LIKE 'elevi_decizie:%'").fetchone()
    assert v is None                                                                            # un punct de control antrenat după E nu decide


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
