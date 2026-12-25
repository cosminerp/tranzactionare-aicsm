import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
"""25.12.2026. Orarul lucrărilor periodice (company/orar.py): o singură dată pe perioadă, și după o repornire, și dacă aplicația a stat oprită la ora
lucrării; în afara deciziilor P+V; niciodată două deodată. Fără rețea, cu ceas fals și cu dosare temporare."""
import json
import os
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

T = Path(tempfile.mkdtemp(prefix="orar_"))
os.environ["AITRADING_LUCRU"], os.environ["PARIUAI_DATA"] = str(T / "nefolosit"), str(T / "nefolosit" / "date")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai.company import lucrari as L, orar as O  # noqa: E402

n, RO = 0, ZoneInfo("Europe/Bucharest")


def ok(c, m, *v):
    global n
    assert c, m + "".join(f"\n  {x!r}" for x in v)
    n += 1
    print("ok:", m)


def ora(text):
    """Ora României → secunde UTC."""
    return datetime.fromisoformat(text).replace(tzinfo=RO).timestamp()


def liber(t):
    """Prima clipă de după `t` cu decizia P+V trecută de 20 de minute."""
    return t if 1200 <= t % 18000 <= 9000 else (t // 18000 + (t % 18000 > 1200)) * 18000 + 1200


class Statie:
    """Un calculator de probă: dosarul de lucru, dosarul de date și ceasul lui. Lucrările nu pornesc; le mutăm noi."""
    def __init__(self, nume, scripturi=("lent/laborator/laborator_lunar.py", "lent/inventar_date.py")):
        self.rad, self.date = T / nume / "lucru", T / nume / "date"
        for s in scripturi:
            self.script(s)

    def script(self, s):
        (self.rad / "modele" / s).parent.mkdir(parents=True, exist_ok=True)
        (self.rad / "modele" / s).write_text("print('gata')\n", encoding="utf-8")

    def pas(self, t):
        return O.pas(self.rad, self.date, t)

    def in_(self, d):
        return sorted(f.stem for f in L._d(self.rad, d).glob("*.json"))

    def muta(self, id_, de, la):
        os.replace(L._d(self.rad, de) / f"{id_}.json", L._d(self.rad, la) / f"{id_}.json")

    def fisier(self):
        return json.loads((self.date / O.FISIER).read_text(encoding="utf-8"))


try:
    # ---------- lista din cod ----------
    lab = next(x for x in O.ORAR if x["nume"] == "laborator")
    ok({k: lab["lucrare"][k] for k in ("script", "python", "args", "resursa", "timeout_min")} == {"script": "lent/laborator/laborator_lunar.py", "python": "sistem", "args": [], "resursa": "laborator", "timeout_min": 120}
       and (lab["zi_luna"], lab["ora"], lab["de_la"]) == (2, (5, 30), "2027-01-02"), "laboratorul: lunar, pe 2, după 05:30, din 2 ianuarie 2027")
    s = Statie("lista")
    ok(len({x["nume"] for x in O.ORAR}) == len(O.ORAR) and all(1 <= x.get("zi_luna", 1) <= 28 and 0 <= x.get("zi_saptamana", 0) <= 6 and L.valideaza(s.rad, x["lucrare"])[0]
       and O.PV_DE_LA + 60 * x["lucrare"]["timeout_min"] <= O.PV_PANA_LA for x in O.ORAR), "fiecare intrare: nume propriu, zi care există în orice lună, primită de executant, încape între două decizii P+V")
    ok([O.scadenta(lab, ora(t)) for t in ("2027-01-02T05:29:59", "2027-01-02T05:30:00", "2027-02-01T12:00:00", "2027-07-02T05:30:00")] ==
       [("2026-12-02", 1796182200.0), ("2027-01-02", 1798860600.0), ("2027-01-02", 1798860600.0), ("2027-07-02", 1798860600.0 + 181 * 86400 - 3600)], "scadența e după ora României, vara și iarna")

    # ---------- o singură dată pe perioadă ----------
    s = Statie("a")
    doar_lab = patch.object(O, "ORAR", (lab,))
    doar_lab.start()
    ok(s.pas(ora("2026-12-25T12:00")) == [] and s.pas(ora("2027-01-02T05:29")) == [] and s.in_("coada") == [], "înainte de prima scadență nu pune nimic")
    t0 = ora("2027-01-02T05:30")
    puse = [(t, r) for t in range(int(t0), int(t0) + 6 * 3600, 60) if (r := s.pas(t))]
    t1 = puse[0][0]
    ok(len(puse) == 1 and puse[0][1] == ["laborator_2027-01-02"] and 900 <= t1 % 18000 <= 9800 and t1 - t0 < 5 * 3600, "la prima ocazie de după 05:30, în afara deciziei P+V, o singură dată", puse)
    j = json.loads((s.rad / "lucrari/coada/laborator_2027-01-02.json").read_text(encoding="utf-8"))
    ok(j == {"id": "laborator_2027-01-02", **lab["lucrare"]}, "lucrarea din coadă e exact cea din listă", j)
    f = s.fisier()
    ok(f["puse"]["laborator"] == [{"scadenta": "2027-01-02", "id": "laborator_2027-01-02", "pusa_la": datetime.fromtimestamp(t1, RO).isoformat(timespec="seconds"), "dupa_min": round((t1 - t0) / 60)}] and f["asteapta"] == {},
       "ce s-a pus și când rămâne în fișier", f)
    s.muta("laborator_2027-01-02", "coada", "gata")
    ok(all(s.pas(t) == [] for t in range(int(t1), int(t1) + 30 * 86400, 7200)) and s.in_("coada") == [], "o lună întreagă, cu reporniri (starea e numai în fișier): nu se repetă")
    (s.date / O.FISIER).unlink()
    ok(s.pas(liber(t1 + 86400)) == [] and s.fisier()["puse"]["laborator"][0]["gasita_in"] == "gata", "fișierul pierdut: lucrarea e găsită la executant și nu se repetă", s.fisier())
    ok(s.pas(liber(ora("2027-02-02T05:30"))) == ["laborator_2027-02-02"], "luna următoare: din nou")

    # ---------- aplicația oprită ----------
    s = Statie("b")
    ok(s.pas(liber(ora("2027-01-09T14:00"))) == ["laborator_2027-01-02"] and s.fisier()["puse"]["laborator"][0]["dupa_min"] > 7 * 1440, "oprită la ora lucrării: se pune la prima ocazie, o săptămână mai târziu")
    s = Statie("c")
    s.pas(liber(ora("2027-01-02T06:00")))
    s.muta("laborator_2027-01-02", "coada", "gata")
    ok(s.pas(liber(ora("2027-05-20T10:00"))) == ["laborator_2027-05-02"] and s.in_("coada") == ["laborator_2027-05-02"], "oprită patru luni: numai ultima perioadă, o dată")
    s = Statie("d")
    s.pas(liber(ora("2031-03-03T10:00")))
    s.muta("laborator_2031-03-02", "coada", "gata")
    ok(s.pas(liber(ora("2027-01-03T10:00"))) == ["laborator_2027-01-02"], "un ceas greșit (anul 2031) nu blochează lunile adevărate")

    # ---------- decizia P+V, locul liber, scriptul ----------
    s, c = Statie("e"), int(ora("2027-01-02T06:00")) // 18000 * 18000 + 18000
    ok([bool(Statie(f"e{k}").pas(c + k)) for k in (-60, 0, 899, 900, 9800, 9801, 16999, 18000 + 900)] == [False, False, False, True, True, False, False, True], "numai dacă încape întreagă între două decizii P+V")
    s.pas(c + 9801)
    ok(s.fisier()["asteapta"] == {"laborator": {"scadenta": "2027-01-02", "motiv": "nu încape înaintea următoarei decizii P+V"}}, "de ce așteaptă se vede în fișier", s.fisier())
    for k in range(L.MAX_PARALEL):
        (L._d(s.rad, "in_lucru") / f"altceva{k}.json").write_text("{}")
    ok(s.pas(c + 1000) == [] and "loc liber" in s.fisier()["asteapta"]["laborator"]["motiv"], "executantul e plin: așteaptă, ca să nu pornească mai târziu peste o decizie")
    (L._d(s.rad, "in_lucru") / "altceva0.json").unlink()
    ok(s.pas(c + 1060) == ["laborator_2027-01-02"] and s.fisier()["asteapta"] == {}, "s-a eliberat un loc: pleacă")
    s = Statie("f", ())
    ok(s.pas(c + 1000) == [] and s.fisier()["asteapta"]["laborator"]["motiv"] == "scriptul nu e pe calculator: lent/laborator/laborator_lunar.py", "scriptul lipsește: nu se irosește perioada")
    s.script("lent/laborator/laborator_lunar.py")
    ok(s.pas(c + 1060) == ["laborator_2027-01-02"], "a apărut scriptul: pleacă")
    doar_lab.stop()

    # ---------- două scadente deodată: 2 mai 2027 e duminică ----------
    s = Statie("g")
    t = liber(ora("2027-05-02T05:30"))
    ok(s.pas(t) == ["laborator_2027-05-02"] and s.pas(t + 60) == [], "două scadente: întâi laboratorul, singur")
    s.muta("laborator_2027-05-02", "coada", "in_lucru")
    ok(s.pas(t + 120) == [] and "laborator_2027-05-02" in s.fisier()["asteapta"]["inventar"]["motiv"], "cât rulează, a doua așteaptă")
    s.muta("laborator_2027-05-02", "in_lucru", "gata")
    ok(s.pas(t + 180) == ["inventar_2027-05-02"], "apoi a doua")
    s.muta("inventar_2027-05-02", "coada", "gata")
    zile = [r[0] for t_ in range(int(t), int(t) + 22 * 86400, 1800) for r in [s.pas(t_)] if r and not s.muta(r[0], "coada", "gata")]
    ok(zile == ["inventar_2027-05-09", "inventar_2027-05-16", "inventar_2027-05-23"], "inventarul: în fiecare duminică, o dată", zile)

    # ---------- prin bucla adevărată a executantului ----------
    s = Statie("h")
    ceas = liber(ora("2027-01-02T05:30"))

    class Gata(BaseException):
        pass

    def pauza(sec):
        raise Gata
    with patch.dict(os.environ, {"AITRADING_LUCRU": str(s.rad)}), patch.object(O.config, "DATA_DIR", s.date), patch.object(O.time, "time", lambda: ceas), patch.object(L, "REZERVA_GB", 0.0), \
            patch.object(L.time, "sleep", pauza):
        try:
            L._bucla()
        except Gata:
            pass
    ok(s.in_("in_lucru") == ["laborator_2027-01-02"] and s.in_("coada") == [] and s.fisier()["puse"]["laborator"], "bucla executantului: pusă și pornită în același pas")
    t = time.time()
    while time.time() - t < 120 and not (s.rad / "lucrari/gata/laborator_2027-01-02.json").exists():
        L.pas(s.rad, ceas + 60)
        time.sleep(.3)
    g = json.loads((s.rad / "lucrari/gata/laborator_2027-01-02.json").read_text(encoding="utf-8"))
    ok(g["cod"] == 0 and g["ultimele_randuri"] == ["gata"], "a rulat până la capăt", g)
    print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
finally:
    shutil.rmtree(T, ignore_errors=True)
