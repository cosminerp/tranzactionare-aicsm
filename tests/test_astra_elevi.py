"""ASTRA 02 secț. 7 — lecțiile (contract validat, nimic executat), prima lecție Știri (proveniență), zece elevi locali cu clasament
în USD net, martor vs instruit identici în afară de indicatorul lecției, repornire din punctul de control fără rețea și fără cheie."""
import json, os, socket, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from pariuai import astra_baza as B, astra_cheie as K, astra_elevi as EL, astra_lectii as L, astra_m41 as A
from pariuai import model_m26 as MM

ACUM = 1797800000.0
ELEVI = {e[0] for e in EL.ELEVI}


def t01_provenienta_comunicat_titlu_identic_si_necunoscut():
    ex = L.exemple_sintetice()
    assert ex["comunicat"]["brut"] == 5 and ex["comunicat"]["independente"] == 1                # 5 articole din același comunicat = 1 sursă
    assert ex["titlu_identic"]["brut"] == 2 and ex["titlu_identic"]["independente"] == 2        # titlu identic, surse autentice diferite = 2
    assert ex["fara_proveninta"]["necunoscute"] == 1 and ex["fara_proveninta"]["independente"] == 0   # fără proveniență: necunoscută, nu ghicită
    r = L.surse_independente([{"id": 1, "sursa": "a", "titlu": "t", "original": "c:1"}, {"id": 2, "sursa": "b", "titlu": "altul", "original": "c:1"}])
    assert r["independente"] == 1                                                              # același comunicat, titluri diferite


def _bun():
    return L.lectie_stiri("E02_instruit", ["c1", "c2"], ["c3"], ACUM)


def t02_contractul_lectiei_din_catalog_fara_cod():
    v = L.valideaza_contract(_bun(), {"c1", "c2", "c3"}, ELEVI, ACUM); assert v["aplicabila"], v
    x = _bun(); x["feature_id"] = "sentiment_twitter"
    v = L.valideaza_contract(x, {"c1", "c2", "c3"}, ELEVI, ACUM); assert not v["aplicabila"] and v["propunere"]     # în afara catalogului: propunere
    for strica, cauta in ((lambda x: x.update(cazuri_pro=["c1"]), "izolată"), (lambda x: x.update(cazuri_contra=[]), "contraexemplul"),
                          (lambda x: x.update(cazuri_pro=["c1", "c9"]), "inexistente"), (lambda x: x.update(agent_tinta="campion"), "elev"),
                          (lambda x: x.update(expirare="2026-01-01T00:00:00Z"), "expirată"), (lambda x: x.update(operator_id="prag_minim_net", parametri={"prag_pb": 99}), "limitelor"),
                          (lambda x: x.update(ipoteza="import os; os.system('del')  ipoteză lungă"), "cod"),
                          (lambda x: x.update(criteriu_succes={"metrica": "intuitie", "comparatie": ">", "prag": 0, "cazuri_minime": 100}), "nemăsurabil"),
                          (lambda x: x.update(extra=1), "structură")):
        x = _bun(); strica(x); v = L.valideaza_contract(x, {"c1", "c2", "c3"}, ELEVI, ACUM)
        assert not v["aplicabila"] and any(cauta in e for e in v["erori"]), (cauta, v)


def date_sintetice(n_ore=120, n_sim=60, seed=3):
    """Lumea în care cinci copii ale aceluiași comunicat umflă numărul brut; contează numai sursele independente."""
    rng = np.random.default_rng(seed); nume = list(MM.TRASATURI) + list(MM.IESIRI); X, yL, yS, E, ind_l = [], [], [], [], []
    for h in range(n_ore):
        for s in range(n_sim):
            x = rng.normal(size=len(nume)); ind = rng.poisson(1.0); copii = rng.poisson(3.0) * (rng.random() < 0.5)
            x[nume.index("stiri_n")] = ind + copii                                              # brut = independente + copii
            efect = 25.0 * (ind - 1.0) + rng.normal(0, 20)                                      # numai sursele independente mișcă prețul
            X.append(x); yL.append(efect - 16); yS.append(-efect - 16); E.append(ACUM - (n_ore - h) * 3600); ind_l.append(ind)
    X = np.array(X); E = np.array(E, float)
    return {"n": len(X), "nume": nume, "X": X, "yL": np.array(yL), "yS": np.array(yS), "E": E, "sim": ["s"] * len(X), "disp": E + 3601,
            EL.LECTIE_STIRI: np.array(ind_l, float)}


def t03_martor_si_instruit_difera_numai_prin_indicator_iar_lectia_se_masoara_pe_cazuri_ulterioare():
    d = date_sintetice(); r = EL.ruleaza_clasa(d, ACUM)
    el = {x["elev"]: x for x in r["elevi"]}
    assert len(r["elevi"]) == len(EL.ELEVI) == 11 and [x["loc"] for x in r["elevi"]] == list(range(1, 12)) and r["fara_astra"] is True
    assert all(r["elevi"][i]["net_usd_total"] >= r["elevi"][i + 1]["net_usd_total"] for i in range(len(r["elevi"]) - 1))      # clasament în USD net
    m, i = el["E01_martor"], el["E02_instruit"]
    assert i["net_usd_total"] > m["net_usd_total"], (i, m)                                       # în lumea sintetică lecția ajută
    c = r["martor_vs_instruit"]; assert c["decizii_diferite"] > 0 and c["din_care_ajuta"] > c["din_care_dauneaza"] and c["efect_usd"] > 0
    em = [e for e in EL.ELEVI if e[0] == "E01_martor"][0]; ei = [e for e in EL.ELEVI if e[0] == "E02_instruit"][0]
    assert em[2:5] == ei[2:5]                                                                    # aceleași trăsături, prag, regularizare
    cm = EL.antreneaza(d, em, r["taietura"]); ci = EL.antreneaza(d, ei, r["taietura"])
    assert cm["amprenta_date"] == ci["amprenta_date"] and cm["cazuri"] == ci["cazuri"]           # aceleași date și același ritm
    dif = [a for a, b in zip(cm["trasaturi"], ci["trasaturi"]) if a != b]
    assert dif == ["stiri_n"]                                                                    # singura diferență: indicatorul lecției
    d2 = dict(d); d2.pop(EL.LECTIE_STIRI)                                                        # pe istoric indicatorul lipsește
    assert EL.antreneaza(d2, ei, r["taietura"])["lipsa"][ci["trasaturi"].index(EL.LECTIE_STIRI)] == 1.0


def t04_repornire_din_punctul_de_control_fara_retea_fara_cheie_fara_profesor():
    d = date_sintetice(); tmp = tempfile.mkdtemp(); r = EL.ruleaza_clasa(d, ACUM, dosar_ck=tmp)
    m = d["E"] > r["taietura"]
    X, nume = EL._matrice(d, EL._coloane(d, None), "invata+lectie_stiri")
    inainte = {e[0]: EL.decide(EL.incarca_ck(os.path.join(tmp, e[0] + ".json")), X[m][:200], nume) for e in EL.ELEVI}
    vechi_socket, vechi_cheie = socket.socket, K.citeste
    def interzis(*a, **k): raise AssertionError("rețea sau cheie folosită la repornire")
    socket.socket = interzis; K.citeste = interzis
    try:
        for e in EL.ELEVI:
            ck = EL.incarca_ck(os.path.join(tmp, e[0] + ".json"))
            assert ck["versiune"] and "amprenta_date" in ck and ck["cod"] == EL.VERSIUNE
            assert EL.decide(ck, X[m][:200], nume) == inainte[e[0]]
    finally:
        socket.socket, K.citeste = vechi_socket, vechi_cheie
    assert json.load(open(os.path.join(tmp, "E02_instruit.json")))["lectii"] == ["L-stiri"]


def t05_etichetele_numai_mature_si_testul_numai_dupa_taietura():
    d = date_sintetice(); r = EL.ruleaza_clasa(d, ACUM)
    ck = EL.antreneaza(d, EL.ELEVI[0], r["taietura"])
    assert ck["cazuri"] == int((d["disp"] <= r["taietura"]).sum())                               # nicio etichetă disponibilă după tăietură
    assert all(x["cazuri"] == int((d["E"] > r["taietura"]).sum()) for x in r["elevi"])
    assert EL.ruleaza_clasa({"n": 0, "nume": []}, ACUM)["elevi"] == []


def t06_ciclul_scrie_lectia_si_clasamentul_si_nu_atinge_campionul():
    from test_astra_m41 import E0, m26_fals
    d = tempfile.mkdtemp(); m26_fals(d); A.ciclu(d, E0 + 60)
    c = B.baza(d)
    st = [s for (s,) in c.execute("SELECT stare FROM lectie_stare ORDER BY ts")]
    assert st[:2] == ["validată", "aplicată la E02_instruit"], st
    assert c.execute("SELECT birou, sursa FROM lectie").fetchone()[0] == "stiri"
    assert A.ciclu(d, E0 + 90)["facut"] == "deja" and c.execute("SELECT COUNT(*) FROM lectie").fetchone()[0] == 1     # o dată pe 6 ore
    assert A.clasament(d) is not None and A.raspuns(d, True, d)["elevi"] is not None
    for mod in (EL, L):
        src = open(mod.__file__, encoding="utf-8").read()
        for interzis in ("checkpoint_campion", "model_curent.json", "broker", "engine", "INSERT INTO trades"):
            assert interzis not in src, (mod.__name__, interzis)


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
