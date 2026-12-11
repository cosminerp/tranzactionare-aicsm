import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""[COMPANIE] 08 — executantul de lucrări (company/lucrari.py): sesiunile fără shell pot rula pe Windows o lucrare pusă în coadă.
Verifică: rulează și închide o lucrare; o singură lucrare odată; refuză scripturi din afara dosarului modele\\ și medii inexistente;
fără dubluri după repornire; așteaptă când discul e sub rezervă; oprește lucrarea care depășește timpul."""
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

RAD = Path(tempfile.mkdtemp(prefix="lucrari_"))
os.environ["AITRADING_LUCRU"] = str(RAD)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import lucrari as L  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def pune(id_, **j):
    d = RAD / "lucrari" / "coada"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{id_}.json").write_text(json.dumps({"id": id_, **j}), encoding="utf-8")


def asteapta(id_, maxim=300):
    t = time.time()
    while time.time() - t < maxim:
        L.pas(RAD)
        if (RAD / "lucrari" / "gata" / f"{id_}.json").exists():
            return json.loads((RAD / "lucrari" / "gata" / f"{id_}.json").read_text(encoding="utf-8"))
        time.sleep(0.3)
    return None


try:
    m = RAD / "modele"
    m.mkdir(parents=True)
    (m / "scrie.py").write_text("import sys, pathlib\npathlib.Path(sys.argv[1]).write_text('gata')\nprint('salut din lucrare')\n", encoding="utf-8")
    (m / "doarme.py").write_text("import time\ntime.sleep(60)\n", encoding="utf-8")
    (m / "scurt.py").write_text("import time\ntime.sleep(2)\n", encoding="utf-8")
    (m / "pica.py").write_text("import sys\nsys.exit(3)\n", encoding="utf-8")
    (RAD.parent / "afara.py").write_text("print('nu')\n", encoding="utf-8")

    pune("a1", script="scrie.py", python="sistem", args=[str(RAD / "rezultat.txt")], timeout_min=2)
    pune("a2", script="scrie.py", python="sistem", args=[str(RAD / "rezultat2.txt")], timeout_min=2)
    r = L.pas(RAD)
    ok(r["stare"] == "pornit" and r["lucrare"] == "a1", "prima lucrare din coadă pornește")
    r2 = L.pas(RAD)
    ok(r2["stare"] in ("ocupat", "pornit") and (r2["stare"] == "ocupat" or (RAD / "lucrari" / "gata" / "a1.json").exists()),
       "a doua nu pornește cât rulează prima (o singură coadă)")
    g = asteapta("a1")
    ok(g is not None and g["cod"] == 0 and (RAD / "rezultat.txt").read_text() == "gata", "lucrarea rulează și se închide cu cod 0")
    ok(any("salut din lucrare" in x for x in g["ultimele_randuri"]), "ieșirea lucrării e în jurnal")
    ok(asteapta("a2") is not None, "apoi pornește următoarea")

    pune("r1", script="../afara.py", python="sistem")
    pune("r2", script="C:/Windows/x.py", python="sistem")
    pune("r3", script="scrie.py", python="nu_exista")
    pune("r4", script="scrie.py", python="..\\x")
    for _ in range(6):
        L.pas(RAD)
    resp = {p.stem: json.loads(p.read_text(encoding="utf-8"))["motiv"] for p in (RAD / "lucrari" / "respinse").glob("*.json")}
    ok(set(resp) == {"r1", "r2", "r3", "r4"}, f"refuzate: script din afara modele\\, cale absolută, mediu inexistent, nume invalid ({len(resp)})")

    pune("a1", script="scrie.py", python="sistem", args=[str(RAD / "x.txt")])
    L.pas(RAD)
    ok((RAD / "lucrari" / "respinse" / "a1.json").exists() and not (RAD / "x.txt").exists(), "același id nu se rulează a doua oară (fără dubluri la repornire)")

    vechi = L.REZERVA_GB
    L.REZERVA_GB = 10**9
    pune("d1", script="scrie.py", python="sistem", args=[str(RAD / "d.txt")])
    r = L.pas(RAD)
    ok(r["stare"] == "asteapta_disc" and (RAD / "lucrari" / "coada" / "d1.json").exists(), "sub rezerva de disc nu pornește nimic, lucrarea rămâne în coadă")
    L.REZERVA_GB = vechi
    ok(asteapta("d1") is not None, "pornește după ce există spațiu")

    pune("t1", script="doarme.py", python="sistem", timeout_min=0.02)
    L.pas(RAD)
    time.sleep(2.0)
    g = asteapta("t1", 30)
    ok(g is not None and g["cod"] is None and "depășit" in g["motiv"], "lucrarea prea lungă e oprită și marcată")
    # lucrari-2: paralel pe resurse diferite, una pe resursă, dependențe
    pune("p1", script="scurt.py", python="sistem", resursa="gpu", timeout_min=2)
    pune("p2", script="scurt.py", python="sistem", resursa="text", timeout_min=2)
    pune("p3", script="scurt.py", python="sistem", resursa="gpu", timeout_min=2)
    pune("c2", script="scrie.py", python="sistem", args=[str(RAD / "c2.txt")], resursa="llm", dupa=["p1"])
    time.sleep(0.05)
    r = L.pas(RAD)
    ok(set(r.get("lucrari", [])) == {"p1", "p2"}, f"resurse diferite pornesc în paralel; a doua pe aceeași resursă și cea cu dependență așteaptă ({r.get('lucrari')})")
    ok((RAD / "lucrari" / "coada" / "p3.json").exists() and (RAD / "lucrari" / "coada" / "c2.json").exists(), "p3 (aceeași placă) și c2 (după p1) rămân în coadă")
    g = asteapta("c2", 300)                         # Windows încărcat (toată suita rulează): pornirea unui proces poate dura secunde
    ok(g is not None and g["cod"] == 0 and asteapta("p3", 300) is not None, "după p1, pornesc și c2 (dependența) și p3 (resursa eliberată)")
    pune("f1", script="pica.py", python="sistem", resursa="x1")
    pune("f2", script="scrie.py", python="sistem", args=[str(RAD / "f2.txt")], resursa="x2", dupa=["f1"])
    asteapta("f1", 300)
    for _ in range(3):
        L.pas(RAD)
    ok((RAD / "lucrari" / "respinse" / "f2.json").exists() and not (RAD / "f2.txt").exists(), "o lucrare al cărei pas anterior a eșuat e respinsă, nu rulează pe un mediu lipsă")
    # regresie (11.12, stație): procesul termină între citirea codului și verificarea „încă rulează?” → nu e „dispărut”
    pune("z1", script="scrie.py", python="sistem", args=[str(RAD / "z1.txt")], resursa="z")
    L.pas(RAD)
    jz = json.loads((RAD / "lucrari" / "in_lucru" / "z1.json").read_text(encoding="utf-8"))
    t_lim = time.time() + 120
    while not (RAD / "lucrari" / "in_lucru" / "z1.cod").exists() and time.time() < t_lim:
        time.sleep(0.2)
    vechi_r = L._ruleaza
    L._ruleaza = lambda pid: False                  # simulează: tasklist nu mai vede procesul (a ieșit chiar atunci)
    real_exists = Path.exists
    prima = {"n": 0}

    def exists_intarziat(self):                     # prima citire a codului „pierde” cursa; a doua îl vede
        if self.name == "z1.cod" and prima["n"] == 0:
            prima["n"] = 1
            return False
        return real_exists(self)
    Path.exists = exists_intarziat
    try:
        L.pas(RAD)
    finally:
        Path.exists = real_exists
        L._ruleaza = vechi_r
    gz = json.loads((RAD / "lucrari" / "gata" / "z1.json").read_text(encoding="utf-8"))
    ok(gz["cod"] == 0 and "motiv" not in gz, f"o lucrare care termină în timpul verificării rămâne reușită, nu „dispărută” ({gz.get('cod')}, {gz.get('motiv')})")
    s = L.stare(RAD)
    ok(s["pornit"] and len(s["gata"]) >= 4 and len(s["respinse"]) == 6 and not s["in_lucru"], "starea se citește din fișiere")
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    time.sleep(1.0)
    shutil.rmtree(RAD, ignore_errors=True)
    try:
        (RAD.parent / "afara.py").unlink()
    except Exception:
        pass
