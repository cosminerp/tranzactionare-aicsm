import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

"""Culoarul Știri, rularea 39 (12.12.2026): M2 / mandatul 07 §5 — etichetele lotului 2 (3 etichetatori orbi).

Verifică, fără model și fără rețea:
1. `stiri_lot2_etichete`: amprenta lotului de pe stație (411f8402d2c6), 3 × 205 clase valide; acordul (Cohen κ binar
   1-2 0,849 / 1-3 0,914 / 2-3 0,932, Fleiss κ 0,898, 190 / 204 unanime) și majoritatea (A 136 / C 63 / D 6) reproduse;
2. `stiri_lot2.etichete_lot` le primește pentru lotul cu această amprentă (pe codul vechi: None, „asteapta_etichete”)
   și le refuză pentru alt lot;
3. pasul: cu etichetele, lotul trece de „asteapta_etichete” și pune lucrarea MiniLM (validă pentru executant),
   apoi examenul preînregistrat se scrie o dată (pe similarități construite, într-un dosar temporar);
4. dacă fișierul public al lotului există lângă proiect (pe stație), amprenta lui = AMPRENTA și = amprenta recalculată
   din perechi; reperul „stare” pe majoritate se calculează (fără similarități).
"""
import json
import os
import shutil
import sqlite3
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_sys.path.insert(0, str(ROOT))

from pariuai import stiri_lot as L  # noqa: E402
from pariuai import stiri_lot2 as S  # noqa: E402
from pariuai.company import lucrari  # noqa: E402

PASSED = []
AMP = "411f8402d2c6"


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _bin(c):
    return "U" if c in "DC" else "S" if c in "AK" else "I"


def test_etichete_si_acord():
    from pariuai import stiri_lot2_etichete as E          # pe codul vechi: ImportError
    assert E.AMPRENTA == AMP
    assert sorted(E.ETICHETE) == ["1", "2", "3"]
    for k, s in E.ETICHETE.items():
        assert len(s) == 205 and set(s) <= set("DCKAI"), k
    b = {k: [_bin(c) for c in s] for k, s in E.ETICHETE.items()}
    kap = {}
    for x, y in (("1", "2"), ("1", "3"), ("2", "3")):
        z = [(u, v) for u, v in zip(b[x], b[y]) if "I" not in (u, v)]
        kap[f"{x}-{y}"] = L._kappa([u for u, _ in z], [v for _, v in z])["kappa"]
    assert kap == {"1-2": 0.849, "1-3": 0.914, "2-3": 0.932}, kap
    ok_ = [i for i in range(205) if all(b[k][i] != "I" for k in b)]
    N, m = len(ok_), 3
    pj = sum(sum(b[k][i] == "U" for k in b) for i in ok_) / (N * m)
    P = [(sum(b[k][i] == "U" for k in b) ** 2 + sum(b[k][i] == "S" for k in b) ** 2 - m) / (m * (m - 1)) for i in ok_]
    pe = pj ** 2 + (1 - pj) ** 2
    assert round((sum(P) / N - pe) / (1 - pe), 3) == 0.898
    assert sum(1 for i in ok_ if len({b[k][i] for k in b}) == 1) == 190 and N == 204
    maj = Counter(L._vot([E.ETICHETE[k][i] for k in "123"]) for i in range(205))
    assert dict(maj) == {"A": 136, "C": 63, "D": 6}, maj
    ok("etichetele lotului 2: 3 × 205, κ 0,849 / 0,914 / 0,932, Fleiss 0,898, majoritatea A 136 / C 63 / D 6")


def _public(n=205, amp=AMP):
    per = []
    for i in range(1, n + 1):
        a = f"Bitcoin miner Alpha{i} raises funds for new site number {i}"
        bt = a if i % 7 == 0 else f"Ether staking firm Beta{i} posts quarterly results {i}"
        per.append({"nr": i, "id_a": f"a{i}", "id_b": f"b{i}", "titlu_a": a, "titlu_b": bt,
                    "sursa_a": "x", "sursa_b": "y", "ore": 1.0})
    return {"versiune": S.VERSIUNE, "amprenta": amp, "perechi": per, "n": n, "complet": True}


def test_etichete_lot():
    et = S.etichete_lot(_public())
    assert et is not None and not et.get("_alt_lot") and not et.get("_invalid"), et   # cod vechi: None
    assert sorted(et) == ["1", "2", "3"] and all(len(v) == 205 for v in et.values())
    from pariuai import stiri_lot2_etichete as E
    assert "".join(et["2"][i] for i in range(1, 206)) == E.ETICHETE["2"]
    assert S.etichete_lot(_public(amp="altlot000000")) == {"_alt_lot": True}
    assert S.etichete_lot(_public(n=204)) == {"_invalid": "1"}
    ok("etichete_lot: primite pentru amprenta 411f8402d2c6, refuzate pentru alt lot sau alt număr de perechi")


class _Store:
    def __init__(self, path):
        self.path = path

    def query(self, sql, params=()):
        c = sqlite3.connect(str(self.path))
        try:
            return c.execute(sql, params).fetchall()
        finally:
            c.close()


def test_pas_cu_etichete():
    tmp = Path(tempfile.mkdtemp(prefix="stiri35_"))
    try:
        rad, rap = tmp / "AITrading_lucru", tmp / "rapoarte"
        rap.mkdir(parents=True)
        pub = _public()
        (rap / S.PERECHI_NUME).write_text(json.dumps(pub), encoding="utf-8")
        st = _Store(tmp / "nu_se_deschide.db")                   # lotul există: pasul nu interoghează baza
        acum = (S.T0_MS + 40 * S.ORA_MS) / 1000
        assert S.pas(st, rad, rap, acum)["stare"] == "fara_mediu_text"     # cod vechi: „asteapta_etichete”
        exe = rad / "modele" / "env_text" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        exe.parent.mkdir(parents=True)
        exe.write_text("")
        r = S.pas(st, rad, rap, acum + 100)
        assert r == {"stare": "pus_in_coada", "id": S.LUCRARE}, r
        job = json.loads((rad / "lucrari" / "coada" / f"{S.LUCRARE}.json").read_text(encoding="utf-8"))
        cmd, motiv = lucrari.valideaza(rad, job)
        assert motiv is None and cmd[2:] == [S.DATE_NUME, S.REZULTAT_NUME]
        d = json.loads((rad / "modele" / S.DATE_NUME).read_text(encoding="utf-8"))
        assert d["amprenta_lot"] == AMP and len(d["perechi"]) == 205
        assert S.pas(st, rad, rap, acum + 200)["stare"] == "in_coada"
        from pariuai import stiri_lot2_etichete as E
        per = [{"cheie": f"r{p['nr']}", "sim": 0.9 if E.ETICHETE["1"][p["nr"] - 1] in "DC" else 0.2}
               for p in pub["perechi"]]
        (rap / S.REZULTAT_NUME).write_text(json.dumps({"amprenta_lot": AMP, "perechi": per}), encoding="utf-8")
        r = S.pas(st, rad, rap, acum + 300)
        assert r["stare"] == "examen_scris", r
        ex = json.loads((rap / S.EXAMEN_NUME).read_text(encoding="utf-8"))
        assert ex["stare"] == "calculat" and ex["amprenta_lot"] == AMP and ex["n"] == 205
        assert ex["clase_majoritate"] == {"A": 136, "C": 63, "D": 6} and ex["influenta_pe_ordine"] == 0
        assert ex["prereg"]["prag_minilm"] == 0.80 and set(ex["criterii"]) == {"a_acoperire", "b_precizie",
                                                                               "c_contradictii"}
        assert ex["acord_binar"]["1-2"]["kappa"] == 0.849
        t = (rap / S.EXAMEN_NUME).stat().st_mtime_ns
        assert S.pas(st, rad, rap, acum + 400)["stare"] == "examen_gata"
        assert (rap / S.EXAMEN_NUME).stat().st_mtime_ns == t
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok("pasul: cu etichetele pune lucrarea MiniLM (validă), apoi scrie examenul preînregistrat o singură dată")


def test_lotul_de_pe_statie():
    f = ROOT / "rapoarte" / S.PERECHI_NUME
    if not f.exists():
        ok("lotul de pe stație: fișierul lipsește aici (verificare sărită)")
        return
    pub = json.loads(f.read_text(encoding="utf-8"))
    if pub.get("amprenta") != AMP:
        ok(f"lotul de pe stație: alt lot ({pub.get('amprenta')}), verificare sărită")
        return
    assert S.amprenta(pub["perechi"]) == AMP and len(pub["perechi"]) == 205
    et = S.etichete_lot(pub)
    assert sorted(et) == ["1", "2", "3"]
    from pariuai.stiri_stare import contrazic
    maj = {p["nr"]: L._vot([et[k][p["nr"]] for k in "123"]) for p in pub["perechi"]}
    act = {p["nr"]: bool(L.uneste_actual(p["titlu_a"], p["titlu_b"])) for p in pub["perechi"]}
    con = {p["nr"]: bool(contrazic(p["titlu_a"], p["titlu_b"])) for p in pub["perechi"]}
    nrs = [n for n in maj if maj[n] != "I"]
    pred = [act[n] and not con[n] for n in nrs]
    pos = [maj[n] in "DC" for n in nrs]
    tp = sum(a and b for a, b in zip(pos, pred))
    assert (round(tp / sum(pred), 3), round(tp / sum(pos), 3)) == (0.833, 0.652)
    ok("lotul de pe stație: amprenta 411f8402d2c6 recalculată; reperul „stare” pe majoritate 0,833 / 0,652")


if __name__ == "__main__":
    test_etichete_si_acord()
    test_etichete_lot()
    test_pas_cu_etichete()
    test_lotul_de_pe_statie()
    print(f"\nTOATE TESTELE AU TRECUT ({len(PASSED)}/4)")
