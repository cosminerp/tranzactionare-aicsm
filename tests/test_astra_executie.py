"""ASTRA 02 secț. 6 — cele două greșeli prinse prin teste: momentul intrării și costul. Plus captura, ASTEAPTA și maturarea
la termenul comun al cohortei, cu elevul local și Astra pe aceleași reguli. Fără rețea, fără cheie."""
import calendar, json, os, sqlite3, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import astra_baza as B, astra_executie as EX, astra_m41 as A
from test_astra_m41 import E0, m26_fals

T10 = calendar.timegm((2026, 12, 21, 10, 0, 0))


def t01_momentul_intrarii_prima_cotatie_dupa_raspuns_si_latenta():
    # semnal 10:00:00, răspuns scris la 10:00:05, latență 1 s → nu 10:00:00, nu 10:00:02, nu 10:00:05: prima cotație validă de la 10:00:06
    cot = [(T10, 99.0, 99.2), (T10 + 2, 98.0, 98.1), (T10 + 5, 97.0, 97.1), (T10 + 6, 100.0, None), (T10 + 7, 101.0, 100.0), (T10 + 8, 102.0, 102.2), (T10 + 9, 1, 2)]
    L = EX.intrare(cot, T10 + 5, +1)
    assert L["stare"] == "EXECUTAT" and L["t"] == T10 + 8 and L["pret"] == 102.2       # 10:00:06 e unilaterală, 10:00:07 încrucișată → sărite
    S = EX.intrare(cot, T10 + 5, -1); assert S["pret"] == 102.0                          # SHORT la bid
    assert EX.intrare(cot, T10 + 5, +1, fereastra_s=1)["stare"] == "NECUNOSCUT"            # în afara ferestrei permise: nu se ia nimic mai târziu
    assert EX.intrare([], T10, +1)["stare"] == "NECUNOSCUT"                                  # fără cotații: necunoscut, nu inventat
    bare = [(T10 - 60, 90, 95, 85, 92), (T10, 92, 99, 91, 98), (T10 + 60, 98, 98.5, 97, 98.2)]
    b = EX.intrare_bare(bare, T10 + 5, +1)
    assert b["t"] == T10 + 60 and b["pret"] == 98 and b["aproximare"]                      # numai deschiderea strict ulterioară, marcată aproximare
    assert EX.net(+1, b, EX.iesire([(T10 + 3600, 99, 99.1)], T10 + 3600, +1))["stare"] == "BLOCAT"    # bara n-are spread → cost necunoscut


def t02_costul_16_si_21_pb_la_1000_usd_si_spread_absent():
    assert EX.rezultat_usd(1000, 18, 16) == 0.20 and EX.rezultat_usd(1000, 18, 21) == -0.30
    assert EX.cost_estimat_pb(0.0) == 16.0 and EX.cost_estimat_pb(5.0) == 21.0              # PaperBroker._fill (spread 0) vs cost.scor_economic (5 pb implicit)
    assert EX.cost_estimat_pb(None) is None                                                  # spread ABSENT ≠ 0 → intrare blocată
    assert EX.spread_pb(100, 100) == 0.0 and EX.spread_pb(None, 100) is None and EX.spread_pb(101, 100) is None
    from pariuai import cost, broker
    assert cost.FEE_PB == round(float(broker.FEE_RATE) * 1e4, 9) == EX.COMISION_PB and cost.SLIP_PB == round(float(broker.SLIPPAGE) * 1e4, 9) == EX.ALUNECARE_PB
    # brutul între prețurile executabile conține deja spreadul: nu se mai adaugă o dată
    i = {"stare": "EXECUTAT", "t": T10, "pret": 100.05, "bid": 99.95, "ask": 100.05, "spread_pb": 10.0, "funding": 0.0001, "funding_cunoscut": True}
    o = {"stare": "EXECUTAT", "t": T10 + 3600, "pret": 100.3, "bid": 100.3, "ask": 100.4, "spread_pb": 9.97}
    r = EX.net(+1, i, o)
    assert abs(r["brut_pb"] - (100.3 / 100.05 - 1) * 1e4) < 1e-3 and r["cost_adaugat_pb"] == 16.0
    assert abs(r["finantare_pb"] - (-1 * 0.0001 * 1 * 1e4)) < 1e-9                         # LONG plătește la rată pozitivă
    assert abs(r["net_pb"] - (r["brut_pb"] - 16 + r["finantare_pb"])) < 1e-3 and abs(r["net_usd"] - r["net_pb"] / 10) < 1e-4    # rotunjiri la 4 zecimale
    rs = EX.net(-1, {**i, "pret": 99.95}, {**o, "pret": 100.4})
    assert rs["finantare_pb"] == 1.0 and rs["brut_pb"] < 0                                   # SHORT încasează finanțarea pozitivă
    assert EX.net(+1, {**i, "funding_cunoscut": False}, o)["finantare_cunoscuta"] is False


def t03_iesirea_la_termen_si_conditiile_ASTEAPTA_cauzale():
    cot = [(T10 + 3599, 50, 50.1), (T10 + 3600, None, 50.2), (T10 + 3605, 50.3, 50.4)]
    assert EX.iesire(cot, T10 + 3600, +1)["pret"] == 50.3 and EX.iesire(cot, T10 + 3600, -1)["pret"] == 50.4
    assert EX.iesire(cot, T10 + 3600, +1, toleranta_s=3)["stare"] == "NECUNOSCUT"
    sus = [(T10 + i, 100 + i * 0.01, 100.02 + i * 0.01) for i in range(0, 700, 5)]
    assert EX.confirmare("r5_devine_pozitiv", sus, sus, T10 + 10, T10 + 700) == T10 + 300   # abia când există un preț de acum 5 minute
    assert EX.confirmare("r5_devine_negativ", sus, sus, T10 + 10, T10 + 700) is None
    assert EX.confirmare("spread_sub_5pb", sus, sus, T10, T10 + 50) == T10                  # 0,02/100 = 2 pb
    assert EX.conditie_indeplinita("pret_peste_q90", sus, sus, T10 + 600, {"mid0": 100.0, "q90": 30}) is True     # 106 > 100 × 1,003
    viitor = sus + [(T10 + 2000, 1.0, 1.01)]
    assert EX.conditie_indeplinita("r5_devine_negativ", viitor, viitor, T10 + 600) is False   # o cotație din viitor nu schimbă trecutul


def t04_captura_scrie_numai_cotatii_bilaterale_si_schimbate():
    d = tempfile.mkdtemp(); m26_fals(d); A.ciclu(d, E0 + 60)                                  # instantaneu → simbolurile orei
    cap = A.Captura(d)
    sim = cap.simboluri if cap.simboluri else A._simboluri_active(d, E0 + 61)
    assert A.BTC in sim and len(sim) == 6
    v = {s: {"bid": 10.0, "ask": 10.1, "ts_cotatie": E0, "ts_primit": E0, "funding": 0.0, "funding_cunoscut": True} for s in sim}
    v["PF_XBTUSD"] = {"bid": None, "ask": 10.0}
    n1 = cap.pas(v, E0 + 61); n2 = cap.pas(v, E0 + 62); n3 = cap.pas(v, E0 + 72)
    assert n1 == 5 and n2 == 0 and n3 == 5 and cap.numaratori["unilaterale"] >= 1            # neschimbat: nimic; la 10 s: rând de control
    c = B.baza(d)
    assert c.execute("SELECT COUNT(*) FROM cotatie WHERE simbol='PF_XBTUSD'").fetchone()[0] == 0
    try: c.execute("DELETE FROM cotatie"); raise AssertionError("ștergere permisă")
    except sqlite3.IntegrityError: pass


def t05_maturarea_local_si_astra_pe_aceleasi_reguli_fara_M26():
    d = tempfile.mkdtemp(); m26_fals(d); os.makedirs(os.path.join(d, "astra"), exist_ok=True)
    json.dump({"test_sintetic": True}, open(os.path.join(d, "astra", "config.json"), "w"))
    A.ciclu(d, E0 + 60)                                                                      # instantaneu + decizie locală + răspuns sintetic
    s = B.baza(d, True); n_loc = s.execute("SELECT COUNT(*) FROM pozitie_virtuala WHERE cerere_id LIKE '%/local'").fetchone()[0]
    assert n_loc >= 1
    simb = {r[0] for r in s.execute("SELECT simbol FROM pozitie_virtuala")} | {A.BTC}
    cap = A.Captura(d)
    for t in range(E0 + 61, E0 + 3600 + 30, 7):                                              # piața urcă încet; spread 2 pb
        p = 100 * (1 + (t - E0) / 3600 * 0.003)
        cap.simboluri = simb; cap.pas({x: {"bid": p, "ask": p * 1.0002, "funding": 0.0, "funding_cunoscut": True} for x in simb}, t)
    assert A.matureaza(d, E0 + 3600 + 60, True) == 0                                          # înainte de termen + toleranță: nimic
    n = A.matureaza(d, E0 + 3600 + 200, True); assert n >= n_loc
    assert A.matureaza(d, E0 + 3600 + 300, True) == 0                                         # o singură dată
    rez = s.execute("SELECT p.cerere_id, p.sens, r.stare, r.intrare, r.net_pb FROM pozitie_virtuala p JOIN rezultat r ON r.pozitie_id = p.id AND r.revizie = 1").fetchall()
    for cer, sens, st, intr, npb in rez:
        intr = json.loads(intr); assert st == "REALIZAT"
        t_dec = s.execute("SELECT scris_la FROM pozitie_virtuala WHERE cerere_id = ? LIMIT 1", (cer,)).fetchone()[0]
        assert intr["t"] >= t_dec + EX.LATENTA_S                                             # niciodată înainte de decizie + latență
        assert (npb > -16) if sens > 0 else (npb < -16)                                     # piață în urcare: LONG peste −16, SHORT sub
    rr = A.rezultate(s); assert rr["local"]["realizate"] == n_loc and "_s" not in rr["local"]
    # baza reală (OPRIT) nu primește nimic din proba sintetică; M26 nu e citit pentru net
    assert "net_long" not in open(A.__file__, encoding="utf-8").read() and "economic" not in open(EX.__file__, encoding="utf-8").read().split('"""', 2)[2]


def t06_fara_cotatii_rezultatul_ramane_necunoscut():
    d = tempfile.mkdtemp(); m26_fals(d); A.ciclu(d, E0 + 60)                                  # OPRIT: numai elevul local
    A.matureaza(d, E0 + 3600 + 200)
    c = B.baza(d)
    st = [r[0] for r in c.execute("SELECT stare FROM rezultat WHERE revizie = 1")]
    assert st and all(x.startswith("NECUNOSCUT") for x in st)
    assert c.execute("SELECT COUNT(*) FROM rezultat WHERE revizie = 1 AND net_pb IS NOT NULL").fetchone()[0] == 0


def t07_decizie_inghetata_dupa_fereastra_nu_deschide_pozitie():
    d = tempfile.mkdtemp(); m26_fals(d); A.ciclu(d, E0 + 700)                                 # după o repornire: prea târziu
    c = B.baza(d)
    assert c.execute("SELECT COUNT(*) FROM decizie_locala").fetchone()[0] == 5                # decizia se păstrează
    assert c.execute("SELECT COUNT(*) FROM pozitie_virtuala").fetchone()[0] == 0              # dar fără poziție
    i = {"stare": "EXECUTAT", "t": T10 + 10, "pret": 1.0, "spread_pb": 1.0}; o = {"stare": "EXECUTAT", "t": T10 + 5, "pret": 1.1}
    assert EX.net(+1, i, o)["stare"] == "NECUNOSCUT"


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
