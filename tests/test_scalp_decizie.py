"""TAI-SCALP-01 secț. 8 — decizia cu explicație numerică și mărimea în USD."""
import ast, inspect, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import scalp_decizie as Z


def t01_miscarea_necesara():
    assert abs(Z.miscare_necesara_pb(21, 1, 1000) - 31) < 1e-9          # exemplul din mandat
    assert abs(Z.miscare_necesara_pb(21, 5, 100) - 521) < 1e-9
    assert len(Z.tabel_marime()) == 12 and Z.tabel_marime()[0]["miscare_necesara_pb"] == 121.0


def t02_asteptare_cand_costul_nu_e_acoperit():
    r = Z.decide(0.55, 33, 21)                                          # (2·0,55−1)·33 = 3,3 pb < 21
    assert r["decizie"] == "ASTEPTARE" and r["ev_long_pb"] < 0 and r["ev_short_pb"] < 0 and "cost" in r["de_ce"]


def t03_long_si_short_in_oglinda():
    a, b = Z.decide(0.80, 100, 21), Z.decide(0.20, 100, 21)
    assert a["decizie"] == "LONG" and b["decizie"] == "SHORT" and a["ev_long_pb"] == b["ev_short_pb"] == 39.0
    assert abs(a["usd_asteptat"] - 3.9) < 1e-9


def t04_prudenta_si_date_vechi():
    assert Z.decide(0.62, 100, 21)["decizie"] == "ASTEPTARE"            # 24−21 = +3 pb, dar cu 5 puncte eroare: 14−21 < 0
    assert Z.decide(0.80, 100, 21, varsta_date_s=500)["decizie"] == "ASTEPTARE"
    assert Z.decide(0.80, 100, 21, acoperire=0.3)["decizie"] == "ASTEPTARE"


def t05_intoarcerea_plateste_inchiderea():
    fara, cu = Z.decide(0.80, 100, 21), Z.decide(0.80, 100, 21, pozitie=-1, cost_inchidere_pb=10.5)
    assert cu["ev_long_pb"] == fara["ev_long_pb"] - 10.5


def t06_fara_levier_si_fara_drum_spre_ordine():
    assert "levier" not in inspect.signature(Z.decide).parameters
    arb = ast.parse(open(Z.__file__, encoding="utf-8").read())
    assert not [n for n in ast.walk(arb) if isinstance(n, (ast.Import, ast.ImportFrom))]


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
