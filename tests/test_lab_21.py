import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[LAB] 21 — K3 partea 2 (`k3-2`): fereastra sigilată a fiecărei încercări a companiei. Dezvoltarea = zilele
încheiate ale încercării, cel puțin 14 (cifrele, Holm și verdictul NUMAI pe ele), înghețată la prima trecere
(`comp_trial_dezvoltare`); următoarele 7 zile = sigiliul, consultat o singură dată, după ce fereastra s-a maturizat
(`comp_trial_sigiliu`, INSERT OR IGNORE).

Pe codul vechi (k3-1) pică: cifrele încercării se schimbă când se schimbă etichetele din zilele 15–21, iar candidatul e
declarat „promovabil_pe_birou” la ziua 16, fără nicio confirmare pe date nefolosite."""
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import numpy as np  # noqa: E402

from pariuai import experiment_scenarii as es  # noqa: E402
from pariuai import validare_companie as K  # noqa: E402
from pariuai.company import orchestration  # noqa: E402

H = 3_600_000
ZI = 24 * H
T0 = (1_796_000_000_000 // ZI) * ZI
UNIV = ["BTC/USD:USD", "ETH/USD:USD", "SOL/USD:USD", "XRP/USD:USD", "BNB/USD:USD", "DOGE/USD:USD", "ADA/USD:USD",
        "TRX/USD:USD"]                                         # biroul C01, 8 instrumente
SP = 0.002
CAMP, BUN, SLAB = "specialist-ridge-v1", "specialist-v2-h6", "specialist-v2-zgomot"


def ok(m):
    print("OK", m)


def _net(brut):
    nl, ns = es.net_pb(1.0, 1.0 + brut / 1e4, SP, SP, 0.0)
    return float(nl), float(ns)


def construieste(cale, zile=24):
    """4 bare pe zi. Campionul alege bine (locurile 2–3) în primele 14 zile și pe dos după aceea (avantajul dispare);
    candidatul BUN alege perfect (locurile 1–2) mereu; candidatul SLAB alege la întâmplare. Ansamblul e zgomot."""
    con = sqlite3.connect(cale)
    con.executescript(orchestration.SCHEMA)
    con.executescript(orchestration.SCHEMA_V2)
    con.executescript(orchestration.SCHEMA_K3)
    con.execute(es.SCHEMA_SCENARII)
    con.execute(es.SCHEMA_DECIZIE)
    rng = np.random.default_rng(21)
    for z in range(zile):
        for o in range(4):
            ts = T0 + z * ZI + o * 6 * H
            brut = rng.normal(0, 120, len(UNIV))
            ans = rng.normal(0, 0.2, len(UNIV))
            for s, b, a in zip(UNIV, brut, ans):
                nl, ns = _net(b)
                con.execute("INSERT INTO lab_scenarii VALUES (?,?,?,?,?,?,?,?,?)", (ts, s, 6, SP, SP, 0.0, float(b), nl, ns))
                con.execute("INSERT INTO comp_manifest VALUES (?,?,?,?,?,?,?)", (ts, s, "C01", SP, float(a), 1, ts))
            o_ = [UNIV[i] for i in np.argsort(-brut)]
            camp = (o_[1:3], o_[-3:-1]) if z < 14 else (o_[-3:-1], o_[1:3])
            for s in camp[0]:
                con.execute("INSERT INTO comp_oportunitati (ts, desk, symbol, sens, h, model, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "C01", s, 1, 6, CAMP, 0))
            for s in camp[1]:
                con.execute("INSERT INTO comp_oportunitati (ts, desk, symbol, sens, h, model, experiment) VALUES (?,?,?,?,?,?,?)",
                            (ts, "C01", s, -1, 6, CAMP, 0))
            al = list(rng.permutation(UNIV))
            for model, lung, scurt in ((BUN, o_[:2], o_[-2:]), (SLAB, al[:2], al[-2:])):
                for s in lung:
                    con.execute("INSERT INTO comp_candidati (ts, model, desk, symbol, sens, h, experiment) VALUES (?,?,?,?,?,?,?)",
                                (ts, model, "C01", s, 1, 6, 1))
                for s in scurt:
                    con.execute("INSERT INTO comp_candidati (ts, model, desk, symbol, sens, h, experiment) VALUES (?,?,?,?,?,?,?)",
                                (ts, model, "C01", s, -1, 6, 1))
    con.commit()
    return con


def _inc(ev, model):
    return next(x for x in ev["incercari"] if x["model"] == model and x["desk"] == "C01")


def test_reguli_k3_2_inghetate():
    assert K.VERSIUNE == "k3-2" and K.AMPRENTA == "3e551fde5927", K.AMPRENTA
    assert K.AMPRENTA_K3_1 == "edc3f8f59360", "k3-1 rămâne înghețat: fotografiile vechi sunt pe el"
    assert K.REGULI_K3["zile_minime"] == 14 and K.REGULI_K3["zile_sigilate"] == 7
    # aceleași martori și aceeași statistică; numai ferestrele sunt noi
    for k in ("martori", "replici_aleator", "bootstrap", "bloc_zile_medie", "alfa", "corectie"):
        assert K.REGULI_K3[k] == K.REGULI_K3_1[k], k
    # identitatea încercării nu depinde de regulile de validare: registrul nu se dublează la k3-2
    assert K.identitate(CAMP, "C01", 6)["trial_id"] == K.identitate(CAMP, "C01", 6)["trial_id"]
    ok(f"regulile k3-2 sunt înghețate (amprenta {K.AMPRENTA}); k3-1 păstrat ({K.AMPRENTA_K3_1}); ≥ 14 + 7 zile")


def test_dezvoltarea_nu_vede_fereastra_sigilata():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        con = construieste(Path(d) / "c.db")
        acum = T0 + 14 * ZI + 7 * H                         # zilele 0–13 încheiate (ziua 14 are prima etichetă)
        ev = K.evalueaza(con, acum)
        c, b, z = _inc(ev, CAMP), _inc(ev, BUN), _inc(ev, SLAB)
        assert c["metrici"]["zile"] == 14 and c["metrici"]["bare"] == 56, c["metrici"]["zile"]
        assert c["metrici"]["pana_la"] < T0 + 14 * ZI, "ziua 14, neîncheiată, nu intră în dezvoltare"
        # cine trece dezvoltarea NU e declarat „cu avantaj” / „promovabil” fără sigiliu: dezvoltarea se îngheață
        assert c["verdict"] == b["verdict"] == "trece_dezvoltarea_asteapta_sigiliul", (c["verdict"], c["motiv"], b["motiv"])
        dz = dict(ev["dezvoltari_noi"])
        assert set(dz) == {c["trial_id"], b["trial_id"]} and all(v["pana_la"] == T0 + 14 * ZI for v in dz.values())
        assert c["sigiliu"]["stare"].startswith("sigilat (necitit)") and not ev["sigilii_noi"]
        assert z["verdict"] == "respins" and z["trial_id"] not in dz, "cine nu trece nu îngheață nimic"
        # regula veche, la ziua 16: candidatul e promovabil imediat, iar zilele 15–16 intră în cifre
        ev1 = K.evalueaza(con, T0 + 16 * ZI, "k3-1")
        v1 = _inc(ev1, CAMP)
        assert _inc(ev1, BUN)["verdict"] == "promovabil_pe_birou", "regula veche: promovat la ziua 16, fără sigiliu"
        assert v1["metrici"]["zile"] == 16, "regula veche: zilele 15–16 intră în cifrele încercării"
        # k3-2 la ziua 16, cu dezvoltarea înghețată: aceleași cifre ca la trecere
        ev16 = K.evalueaza(con, T0 + 16 * ZI, dezvoltari=dz)
        for m in (CAMP, BUN):
            assert json.dumps(_inc(ev, m)["metrici"], sort_keys=True) == json.dumps(_inc(ev16, m)["metrici"], sort_keys=True), m
            assert _inc(ev16, m)["fereastra"]["zile_sigilate_disponibile"] == 2
            assert _inc(ev16, m)["verdict"] == "trece_dezvoltarea_asteapta_sigiliul" and _inc(ev16, m)["fereastra"]["inghetata"]
        # o dezvoltare înghețată rămâne trecută chiar dacă p-ul Holm s-ar schimba (registru mai mare)
        dz_fals = {**dz, K.identitate(SLAB, "C01", 6)["trial_id"]: {**dz[c["trial_id"]], "zile": 14}}
        assert _inc(K.evalueaza(con, T0 + 16 * ZI, dezvoltari=dz_fals), SLAB)["verdict"] == "trece_dezvoltarea_asteapta_sigiliul"
        # etichetele din fereastra sigilată se schimbă: cifrele dezvoltării rămân identice (k3-1: se schimbă)
        con.execute("UPDATE lab_scenarii SET net_long_pb = net_long_pb - 900, net_short_pb = net_short_pb - 300 "
                    "WHERE ts >= ?", (T0 + 14 * ZI,))
        con.commit()
        ev2 = K.evalueaza(con, T0 + 16 * ZI, dezvoltari=dz)
        for m in (CAMP, BUN):
            a, w = _inc(ev16, m), _inc(ev2, m)
            assert json.dumps(a["metrici"], sort_keys=True) == json.dumps(w["metrici"], sort_keys=True), m
            assert a["verdict"] == w["verdict"]
        v1b = _inc(K.evalueaza(con, T0 + 16 * ZI, "k3-1"), CAMP)
        assert v1b["metrici"]["net_pb_idee"] != v1["metrici"]["net_pb_idee"], "k3-1 citea zilele 15–16"
        # sub 14 zile: insuficient; o zi neîncheiată (fără etichete după ea, sub h + 30 h) nu se numără
        c10 = _inc(K.evalueaza(con, T0 + 10 * ZI), CAMP)
        assert c10["verdict"] == "insuficient" and "încheiate de dezvoltare" in c10["motiv"], c10["motiv"]
        c14 = _inc(K.evalueaza(con, T0 + 14 * ZI + 2 * H), CAMP)
        assert c14["verdict"] == "insuficient" and c14["metrici"]["zile"] == 13, (c14["verdict"], c14["motiv"])
        con.close()
    ok("cifrele și verdictul se calculează numai pe zilele încheiate ale dezvoltării, înghețată la prima trecere; "
       "etichetele de după nu le schimbă; cine trece așteaptă sigiliul (k3-1 declara candidatul promovabil la ziua 16)")


def test_sigiliul_consultat_o_singura_data():
    from pariuai import laborator
    from pariuai.store import Store
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        cale = Path(d) / "c.db"
        construieste(cale).close()
        st = Store(cale)
        # ziua 14: dezvoltarea trece și se îngheață (o singură dată)
        K._CACHE.clear()
        rd = K.pas(st, T0 + 14 * ZI + 7 * H)
        assert rd["ferestre"]["dezvoltari_inghetate_acum"] == 2 and st.query("SELECT COUNT(*) FROM comp_trial_dezvoltare")[0][0] == 2
        # fereastra sigilată are 7 zile, dar nu s-a maturizat (ziua 21 încă fără etichete): nu se citește
        K._CACHE.clear()
        r0 = K.pas(st, T0 + 21 * ZI + H)
        assert r0["ferestre"]["dezvoltari_inghetate_acum"] == 0 and r0["ferestre"]["dezvoltare_inghetata"] == 2
        assert r0["ferestre"]["sigilii_consultate"] == 0 and r0["ferestre"]["asteapta_sigiliul"] == 2, r0["ferestre"]
        assert st.query("SELECT COUNT(*) FROM comp_trial_sigiliu")[0][0] == 0
        # maturizată: consultată o singură dată, prin laborator (raportul validării)
        K._CACHE.clear()

        class _L:
            pass
        lab = _L()
        lab.store, lab._erori, lab._k3 = st, set(), {}
        laborator.Laborator._k3_pas(lab, T0 + 21 * ZI + 6 * H)
        r1 = lab._k3
        assert r1["versiune"] == "k3-2" and r1["ferestre"]["sigilii_consultate_acum"] == 2, r1["ferestre"]
        rows = {t: (v, json.loads(j)) for t, v, j in st.query("SELECT trial_id, verdict, rezultat FROM comp_trial_sigiliu")}
        tc, tb, ts_ = (K.identitate(m, "C01", 6)["trial_id"] for m in (CAMP, BUN, SLAB))
        assert rows[tc][0] == "campion_fara_avantaj_la_sigiliu", rows[tc]          # avantajul a dispărut după ziua 14
        assert rows[tb][0] == "promovabil_pe_birou", rows[tb]                       # avantajul real se confirmă
        assert rows[tb][1]["conditii"] == {"net": True, "aleator": True, "simplu": True, "campion": True}
        assert ts_ not in rows, "candidatul care nu trece dezvoltarea nu deschide sigiliul"
        assert rows[tb][1]["de_la"] == T0 + 14 * ZI and rows[tb][1]["pana_la"] == T0 + 21 * ZI and rows[tb][1]["zile"] == 7
        pb = {x["model"]: x for x in r1["pe_birou"]["C01"]}
        assert pb[BUN]["verdict"] == "promovabil_pe_birou" and pb[CAMP]["verdict"] == "campion_fara_avantaj_la_sigiliu"
        assert pb[SLAB]["verdict"] == "respins" and pb[SLAB]["sigiliu"] == "sigilat (necitit)"
        # a doua consultare nu există: etichetele sigiliului se schimbă, verdictul scris rămâne, niciun rând nou
        st.execute("UPDATE lab_scenarii SET net_long_pb = -net_long_pb, net_short_pb = -net_short_pb WHERE ts >= ? AND ts < ?",
                   (T0 + 14 * ZI, T0 + 21 * ZI))
        K._CACHE.clear()
        r2 = K.pas(st, T0 + 22 * ZI)
        assert st.query("SELECT COUNT(*) FROM comp_trial_sigiliu")[0][0] == 2 and r2["ferestre"]["sigilii_consultate_acum"] == 0
        pb2 = {x["model"]: x for x in r2["pe_birou"]["C01"]}
        assert pb2[BUN]["verdict"] == "promovabil_pe_birou" and pb2[CAMP]["verdict"] == "campion_fara_avantaj_la_sigiliu"
        assert json.loads(st.query("SELECT rezultat FROM comp_trial_sigiliu WHERE trial_id = ?", (tb,))[0][0]) == rows[tb][1]
        # fotografia zilei poartă amprenta regulilor k3-2
        assert st.query("SELECT reguli FROM comp_audit ORDER BY zi DESC LIMIT 1")[0][0] == K.AMPRENTA
        st.conn.close()
    ok("sigiliul se deschide numai după ce dezvoltarea trece și fereastra s-a maturizat, o singură dată: campionul al "
       "cărui avantaj dispare e oprit la sigiliu, candidatul cu avantaj real e promovabil; a doua rulare citește verdictul scris")


if __name__ == "__main__":
    test_reguli_k3_2_inghetate()
    test_dezvoltarea_nu_vede_fereastra_sigilata()
    test_sigiliul_consultat_o_singura_data()
    print("TOATE TRECUTE")
