import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # Windows: ieșirea prin pipe e cp1252
    except Exception:
        pass

"""[CONT] 11 — C11 nu blochează celelalte culoare: un tabel sau o coloană nouă, adăugată de alt culoar în codul lui,
e „documentație incompletă” (vizibilă, o dată în log), nu deficiență, și nu pică testele [CONT].

De ce (10.12, rularea 10): P0.6 (C11, 08:01 UTC) număra un tabel nou nedescris ca deficiență, iar `test_cont_09` cerea
ca TOATE tabelele create de codul de acum (store, levier, company, neuronal, scenarii…) să fie documentate. Simulat pe
copia codului: [AI] adaugă un tabel în `levier.SCHEMA` → `test_cont_09` pică; un tabel nou în `store.py` → pică
`test_cont_03`, `test_cont_05` și `test_cont_09`. Supraveghetorul ar fi respins actualizarea acelui culoar și i-ar fi
șters fișierele noi, pentru o lipsă de documentație a culoarului [CONT].
Pică pe codul vechi (P0.6 din 08:01). Rulează: python tests/test_cont_11.py"""
import os
import shutil
import subprocess
import sys
import tempfile

RADACINA = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp(prefix="pariuai_cont11_")
os.environ["PARIUAI_DATA"] = os.path.join(TMP, "date")
sys.path.insert(0, RADACINA)

from pariuai.contabilitate import Registru  # noqa: E402
from pariuai.store import Store  # noqa: E402

PASSED = []
H = 3_600_000
T0 = 1796875200000  # 10.12.2026 04:00 UTC
SETARI = {"mod": "simulare", "capital_simulare": 10000.0, "levier_global": 3, "risc_pe_tranzactie_pct": 1.0,
          "stop_zilnic_pct": 3.0, "stop_total_pct": 10.0, "acoperire_btc": True}
TESTE_CONT = ("test_cont_03.py", "test_cont_05.py", "test_cont_09.py")


def ok(name):
    PASSED.append(name)
    print("  ✔", name)


def _copie_cu_tabele_noi():
    """Copia codului în care „alt culoar” a adăugat, fără să le documenteze: un tabel în `store.py` (creat în orice bază),
    un tabel și o coloană în `levier.SCHEMA` ([AI], creat de `test_cont_09`)."""
    dest = os.path.join(TMP, "copie")
    shutil.copytree(os.path.join(RADACINA, "pariuai"), os.path.join(dest, "pariuai"),
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    os.makedirs(os.path.join(dest, "tests"))
    for t in TESTE_CONT:
        shutil.copy2(os.path.join(RADACINA, "tests", t), os.path.join(dest, "tests", t))
    p = os.path.join(dest, "pariuai", "store.py")
    s = open(p, encoding="utf-8").read()
    i = s.index("CREATE TABLE IF NOT EXISTS")
    s = s[:i] + "CREATE TABLE IF NOT EXISTS tabel_nou_store (ts INTEGER, valoare REAL);\n" + s[i:]
    open(p, "w", encoding="utf-8").write(s)
    p = os.path.join(dest, "pariuai", "levier.py")
    s = open(p, encoding="utf-8").read()
    assert 'SCHEMA = """' in s and "realizat_r REAL," in s
    s = s.replace('SCHEMA = """', 'SCHEMA = """\nCREATE TABLE IF NOT EXISTS levier_nou (ts INTEGER, x REAL);', 1)
    s = s.replace("realizat_r REAL,", "realizat_r REAL, coloana_noua REAL,", 1)
    open(p, "w", encoding="utf-8").write(s)
    return dest


def test_testele_cont_trec_cand_alt_culoar_adauga_tabele():
    dest = _copie_cu_tabele_noi()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    env.pop("PARIUAI_DATA", None)
    picate = []
    for t in TESTE_CONT:
        r = subprocess.run([sys.executable, os.path.join("tests", t)], cwd=dest, capture_output=True, timeout=600,
                           env=env)
        if r.returncode != 0:
            coada = (r.stdout + r.stderr).decode("utf-8", "replace").strip().splitlines()[-2:]
            picate.append(f"{t}: {' | '.join(coada)[:300]}")
    assert not picate, picate
    ok("copia codului cu un tabel nou în store.py și un tabel + o coloană nouă în levier.SCHEMA: "
       f"{', '.join(TESTE_CONT)} trec")


def _baza(tag):
    st = Store(os.path.join(TMP, f"{tag}.db"))
    Registru(st)
    st.executemany("INSERT INTO reconciliere VALUES (?,?,?,?,?,?,?)", [(T0, "simulare", 1.0, 1.0, 0.0, 1, 1),
                                                                     (T0 + H, "simulare", 1.0, 1.0, 0.0, 1, 1)])
    return st


def _c11(rez):
    return next(r for r in rez["controale"] if r["control"] == "C11")


def test_nou_e_documentatie_incompleta_stricat_e_deficienta():
    from pariuai import contabilitate_controale as cc
    st = _baza("clasificare")
    t = cc.TesterControale(st)
    r0 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 600_000)
    assert _c11(r0)["rezultat"] == "eficient", _c11(r0)
    # nou: un tabel și o coloană fără descriere
    st.execute("CREATE TABLE studiu_nou (ts INTEGER, scor REAL)")
    st.execute("ALTER TABLE trades ADD COLUMN eticheta TEXT")
    r1 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 700_000)
    c = _c11(r1)
    assert c["rezultat"] == cc.DOC_INCOMPLETA and c["exceptii"] == 2, c
    assert c["cifra"]["de_documentat"] == 2 and c["cifra"]["grave"] == 0, c
    assert r1["deficiente"] == r0["deficiente"] and "C11" not in r1["rezumat"], r1["rezumat"]
    t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 800_000)   # aceeași bară repetată: nimic nou în log
    loguri = [m for (m,) in st.query("SELECT msg FROM log WHERE level='warn'") if "C11" in m]
    assert len(loguri) == 1 and "studiu_nou" in loguri[0] and cc.DOC_INCOMPLETA in loguri[0], loguri
    # stricat: o coloană documentată redenumită (interogarea standard a ei nu mai rulează) = deficiență
    st.execute("ALTER TABLE executii RENAME COLUMN cost_model_usd TO cost_model")
    r2 = t.testeaza("simulare", SETARI, {}, {}, {}, acum_ms=T0 + H + 900_000)
    c2 = _c11(r2)
    assert c2["rezultat"] == "deficiență" and c2["cifra"]["grave"] == 2, c2   # coloana dispărută + interogarea ei
    assert c2["detalii"][0] == "coloană dispărută: executii.cost_model_usd", c2["detalii"]
    assert r2["deficiente"] == r0["deficiente"] + 1 and "C11" in r2["rezumat"], r2["rezumat"]
    ok(f"C11: tabel + coloană noi = „{cc.DOC_INCOMPLETA}” (2, o dată în log, deficiențe {r0['deficiente']} → "
       f"{r1['deficiente']}); coloană documentată redenumită = deficiență ({c2['exceptii']} excepții)")


if __name__ == "__main__":
    print("[CONT] 11 — C11 nu blochează celelalte culoare (tabel / coloană nouă = documentație incompletă)")
    try:
        test_nou_e_documentatie_incompleta_stricat_e_deficienta()
        test_testele_cont_trec_cand_alt_culoar_adauga_tabele()
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print(f"\nTOATE TESTELE [CONT] 11 AU TRECUT ({len(PASSED)})")
