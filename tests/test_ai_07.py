"""[AI] 07 — frontiera frecvență–avantaj (protocol: „Frontiera frecvență–avantaj”, „Pragul 0,35”).
Pe 8.12.2026 aplicația nu mai deschisese nicio tranzacție de 18 ore: pragul 0,35 cu modelul v2 a fost atins doar pe
6.12 seara (8 episoade), iar testul pentru bani reali cere 6,89 episoade/zi. Nu exista nicio cifră care să spună cât
ar da fiecare prag sau top K. Acum, la fiecare bară, `brain.status()["frontiera"]` arată pe predicțiile live verificate,
pentru fiecare regulă: episoade/zi, brut, cost (comision + alunecare + spread la intrare și la ieșire), funding, net pb,
LONG și SHORT separat. Rulează: python tests/test_ai_07.py"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass
import math
import os
import shutil
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ai07_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

from pariuai import cost  # noqa: E402
from pariuai.brain import Brain  # noqa: E402
from pariuai.meta import MetaModel  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1_796_000_400_000 - (1_796_000_400_000 % H)


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _pred(st, ts, sym, sig, exp, real, evaluated=1, voice="ansamblu"):
    st.execute("INSERT INTO predictions (ts, symbol, voice, horizon, signal, expected, price, realized, evaluated, regime) "
               "VALUES (?,?,?,?,?,?,?,?,?,?)", (int(ts), sym, voice, 6, float(sig), float(exp), 100.0,
                                                 None if real is None else float(real), int(evaluated), -1))


def _reg(st, ts, sym, spread, funding=0.0):
    st.execute("INSERT OR IGNORE INTO inregistrari VALUES (?,?,?,?,?,?,?,?)",
               (int(ts), sym, 100.0, 100.0, float(spread), float(funding), 0.0, 1e6))


def _cons(st, ts, sym, consens):
    st.execute("INSERT OR IGNORE INTO jurnal_ai (ts, symbol, semnal, consens, horizon, evaluated) VALUES (?,?,?,?,?,?)",
               (int(ts), sym, 0.0, int(consens), 6, 0))


def _store():
    st = Store(os.path.join(TMP, "frontiera.db"))
    MetaModel(st)  # tabelul jurnal_ai (consensul de la decizie)
    # A: SHORT la T0, prețul scade 2% în 6 ore (brut +200 pb); spread 20 pb la intrare, 40 pb la ieșire;
    #    funding +0,01%/oră: SHORT încasează 6 pb. Net = 200 − (16 + 30) + 6 = 160 pb.
    _pred(st, T0, "AAA", -0.40, -0.0100, math.log(0.98))
    _reg(st, T0, "AAA", 0.0020, 0.0001)
    _reg(st, T0 + 6 * H, "AAA", 0.0040)
    _cons(st, T0, "AAA", 4)
    # copia a doua a aceleiași bare (repornire, alt semn): nu contează, decizia s-a luat pe prima
    _pred(st, T0, "AAA", +0.50, +0.0200, math.log(0.98))
    # B: LONG semnalat 7 bare la rând: un episod la T0 și unul nou abia la T0 + 6 h (orizontul s-a încheiat)
    for i in range(7):
        _pred(st, T0 + i * H, "BBB", 0.40, 0.0050, math.log(1.01))
        _reg(st, T0 + i * H, "BBB", 0.0010)
        _cons(st, T0 + i * H, "BBB", 1)          # consens 1: sub consensul cerut de decizia de acum
    # C: piață fără nicio tranzacție în 6 ore (mișcare exact 0): fără verdict
    _pred(st, T0, "CCC", -0.60, -0.0300, 0.0)
    _reg(st, T0, "CCC", 0.0900)
    # D: predicție încă neverificată (orizontul nu s-a încheiat): nu are voie să intre
    _pred(st, T0 + 6 * H, "DDD", 0.90, 0.0500, None, evaluated=0)
    _reg(st, T0 + 6 * H, "DDD", 0.0005)
    # E/F: la T0 + 1 h, E se aștepta la mult (E_net mare) dar a pierdut; F se aștepta la puțin dar a câștigat mult.
    #      Top 1 după E_net trebuie să aleagă E (doar ce se știa la decizie), nu F.
    _pred(st, T0 + H, "EEE", 0.10, 0.0300, math.log(0.99))
    _reg(st, T0 + H, "EEE", 0.0010)
    _pred(st, T0 + H, "FFF", 0.10, 0.0001, math.log(1.05))
    _reg(st, T0 + H, "FFF", 0.0010)
    # o voce (nu ansamblul) nu intră în frontieră
    _pred(st, T0, "GGG", 0.99, 0.0, math.log(1.10), voice="ml")
    _reg(st, T0, "GGG", 0.0010)
    return st


def test_frontiera():
    st = _store()
    f = cost.frontiera(st, T0 + 13 * H, prag=0.35, consens_min=2)
    r = {x["regula"]: x for x in f["reguli"]}
    p35 = r["|semnal| ≥ 0.35"]
    assert p35["episoade"] == 3, p35          # AAA + BBB de 2 ori; nu CCC (fără verdict), nu DDD (neverificat), nu GGG
    assert f["bare"] == 7, f["bare"]
    aaa = 200 - (2 * 5 + 2 * 3 + (20 + 40) / 2) + 6
    bbb = 100 - (16 + 10)
    assert abs(p35["net_short_pb"] - aaa) < 0.05, (p35["net_short_pb"], aaa)
    assert p35["short"] == 1 and p35["long"] == 2 and abs(p35["net_long_pb"] - bbb) < 0.05, p35
    ok(f"costul pe episod = 16 pb + (spread intrare + spread ieșire)/2, SHORT încasează fundingul: net {aaa:.0f} pb "
       f"(brut +200, cost 46, funding +6); copia a doua a barei, piața fără tranzacții și predicția neverificată nu intră")
    assert p35["semnale_pe_zi"] > p35["episoade_pe_zi"], p35
    assert p35["episoade_24h"] == 3, p35          # toate în ultimele 24 de bare verificate
    ok(f"episoade, nu semnale: BBB semnalat 7 bare la rând = 2 episoade de 6 ore "
       f"({p35['semnale_pe_zi']} semnale/zi → {p35['episoade_pe_zi']} episoade/zi)")
    dec = r["decizia de acum (|semnal| ≥ 0.35, consens ≥ 2)"]
    assert dec["episoade"] == 1 and dec["short"] == 1, dec      # BBB are consens 1: nu ar fi intrat
    top1 = r["top 1/bară după E_net"]
    assert top1["episoade"] >= 2 and top1["net_long_pb"] < 0, top1
    ok(f"decizia de acum folosește consensul salvat la decizie (1 episod); top 1/bară după E_net alege doar după ce se "
       f"știa la decizie (EEE, pierdere), nu după rezultat (FFF, +500 pb)")
    assert f["frecventa_tinta"] == round(620 / 90, 2) and f["exploratoriu"] is True
    assert all(k in p35 for k in ("brut_pb", "cost_pb", "net_pb", "ic95_pb", "nimerit", "net_long_pb", "net_short_pb"))
    ok(f"ținta 6,89 episoade/zi și eticheta „exploratoriu” sub 14 zile; cea mai bună regulă azi: {f['cea_mai_buna']}")

    # în aplicație: calculată la fiecare bară, odată cu învățarea, și arătată în starea creierului
    br = Brain(st, lambda: {"prag_semnal": 0.35, "consens_min": 2})
    br.learn_from_outcomes({"AAA": (T0 + 13 * H, {})}, H)
    fr = br.status()["frontiera"]
    assert fr and fr["bare"] == 7 and len(fr["reguli"]) == len(f["reguli"]), fr
    ok(f"brain.status()['frontiera'] la fiecare bară: {len(fr['reguli'])} reguli, {fr['bare']} bare verificate")


if __name__ == "__main__":
    try:
        test_frontiera()
        print(f"\nTOATE CELE {len(PASSED)} VERIFICĂRI AU TRECUT")
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
