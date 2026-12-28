"""Elevul lui Claude: notele, examenul dinaintea lecției, treptele, tranzacțiile pe hârtie. Lume inventată, fără rețea și fără apeluri."""
import json
import math
import random
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai.curajos import claude_limite as LIM  # noqa: E402
from pariuai.dirijor import elev as EL, hotarari as H, rol, trader  # noqa: E402
from pariuai.dirijor.baza import Baza  # noqa: E402

ORA, ZI, T0 = 3600, 86400, 1_798_300_800
COL = ["piata", "clasa", "pret", "h1_pct", "volum_usd", "spread_pb", "finantare_zi_pct", "directia_usd", "se_poate"]
Baza.SINCRON = "OFF"


class Lume:
    """60 de piețe cu prețuri care merg la întâmplare; un profesor cu o regulă a lui, pe care elevul nu o știe."""

    def __init__(self, samanta=1):
        self.d, self.z = Path(tempfile.mkdtemp()), random.Random(samanta)
        (self.d / "curajos").mkdir()
        self.P = ["PF_XBTUSD"] + [f"PF_M{i}USD" for i in range(39)] + [f"PF_S{i}XUSD" for i in range(16)] + ["PF_SPXUSD", "PF_XAUUSD", "PF_EURUSD", "PF_WTIOILUSD"]
        self.cl = {p: "monede" if p.startswith(("PF_M", "PF_XBT")) else "actiuni" if p.startswith("PF_S") and p.endswith("XUSD") else {"PF_SPXUSD": "indici", "PF_EURUSD": "valute"}.get(p, "marfuri") for p in self.P}
        self.pret, self.m, self.t = {p: 100.0 for p in self.P}, {}, T0
        self.misca()
        self.B = Baza(self.d / "dirijor")
        trader.din_bare, trader.parerile = lambda data, t: dict(self.m), lambda data, t: {}
        self.note = []
        self.e = EL.Elev(self.B, self.d, self.note.append)

    def misca(self):
        self.m = {p: (self.z.gauss(0, 4), self.z.gauss(0, 9), 4.0) for p in self.P}

    def scrie(self, **alt):
        R = [[p, self.cl[p], self.pret[p], 0.1, 5e7, 3.0, 0.02, 0, True] for p in self.P]
        for r in R:
            r[2] = alt.get(r[0], r[2])
        (self.d / "curajos" / "piete_acum.json").write_text(json.dumps({"scris_la": self.t, "coloane": COL, "randuri": R}), "utf-8")

    def profesor(self, p):
        zi, sapt, u = self.m[p]
        return max(-3, min(3, round(1.6 * math.tanh(sapt / u / 1.5) * 2 - (1.5 * zi / u if self.cl[p] != "actiuni" else 0))))

    def gandire(self, cate=40):
        self.scrie()
        self.e.intreaba(self.t)
        text = "; ".join(f"{p[3:-3]} {self.profesor(p):+d}" for p in self.z.sample(self.P, cate))
        r = self.e.lectia(text, self.t + 60)
        self.misca()
        return r


def test_note():
    P = {p: {} for p in ("PF_XBTUSD", "PF_NVDAXUSD", "PF_SOLUSD", "PF_XAUUSD", "PF_1000PEPEUSD")}
    assert EL.citeste_note("BTC +1; NVDA -2; SOL 0; XAU: 2,5; 1000PEPE −3; ALTA +1; SOL2 +1", P) == {"PF_XBTUSD": 1, "PF_NVDAXUSD": -2, "PF_SOLUSD": 0, "PF_XAUUSD": 2.5, "PF_1000PEPEUSD": -3}
    assert EL.citeste_note("BTC +7; SOL 45; NVDA 3%", P) == {} and EL.citeste_note(None, P) == {} == EL.citeste_note({"a": 1}, P)


def test_lectiile():
    L = Lume()
    a = L.gandire()
    assert a == "lecția elevului: 40 de note" and L.B.una("SELECT COUNT(*) FROM elev_note WHERE spus IS NOT NULL") == 0 and L.e.treapta(L.t)[0] == 1, "la prima lecție nu are ce răspunde"
    d = json.loads(json.dumps(L.e.ecran(L.t), allow_nan=False))
    assert d["treapta"] == 1 and d["lectii"] == 1 and d["note"] == 40 and d["istoric"][0]["nota"] is None and "4 lecții și 110 note" in d["text"], d["text"]
    for _ in range(9):
        L.t += 2 * ORA
        r = L.gandire()
    assert "la fel ca Claude" in r
    e = EL.potrivire(L.B.randuri("SELECT nota, spus FROM elev_note ORDER BY t DESC LIMIT 160"))
    assert e["la_fel"] > .75 and e["leg"] > .6, e                    # învață regula profesorului, pe piețe și clipe pe care nu le văzuse
    ist = L.e.ecran(L.t)["istoric"]
    assert ist[-1]["nota"] > 7 and L.e.treapta(L.t)[0] == 3, (ist, L.e.treapta(L.t))
    c = L.e.capitol(L.t + ORA)
    assert "Treapta 3 din 5" in c and "la fel ca tine" in c and len(c) < 700
    assert L.e.lectia("BTC +1", L.t) is None, "fără întrebare nu e lecție"      # notele trebuie legate de cifrele din aceeași clipă
    L.e.intreaba(L.t)
    assert L.e.lectia("BTC +1", L.t + 2 * ORA) is None and L.e.lectia("", L.t) is None


def test_dupa_24h():
    L = Lume(2)
    L.gandire(60)
    t = L.t
    for p in L.P:
        L.pret[p] = 103.0 if p == "PF_XBTUSD" else 98.0
    L.t = t + 4 * ORA + 30
    L.scrie()
    assert L.e.pas(L.t) and not L.e.pas(L.t + 10), "cel mult o dată pe minut"
    assert L.B.una("SELECT dupa_4h FROM elev_note WHERE piata='PF_XBTUSD'") == 3.0 and L.B.una("SELECT COUNT(*) FROM elev_note WHERE dupa_24h IS NOT NULL") == 0
    L.t = t + 24 * ORA + 100
    L.scrie()
    L.e.pas(L.t)
    R = L.B.randuri("SELECT * FROM elev_note")
    a = EL.dreptate(R, "nota")
    assert a["n"] == sum(abs(r["nota"]) >= 1 for r in R) and a["pct"] == round(100 * sum((r["nota"] > 0) == (r["piata"] == "PF_XBTUSD") for r in R if abs(r["nota"]) >= 1) / a["n"], 1) and EL.dreptate(R, "spus")["n"] == 0
    L.misca()
    L.gandire(60)                                                    # aplicația oprită trei zile: rezultatul s-a pierdut, nu se inventează
    u = L.t
    L.t += 3 * ZI
    L.scrie()
    L.e.pas(L.t)
    L.e.pas(L.t + 61)
    assert L.B.una("SELECT COUNT(*) FROM elev_note WHERE t=? AND (dupa_4h IS NOT NULL OR dupa_24h IS NOT NULL)", u) == 0 and L.B.una("SELECT MIN(stare) FROM elev_note") == 2


def test_hartia():
    L = Lume(3)
    for _ in range(8):
        L.gandire()
        L.t += 2 * ORA
    assert L.e.treapta(L.t)[0] == 3
    L.scrie()
    L.e.spus_la = 0
    L.e.pas(L.t)
    r = L.B.rand("SELECT * FROM elev_hartie")
    v = L.e.acum[r["piata"]]
    assert abs(r["nota"]) == max(abs(x["nota"]) for p, x in L.e.acum.items() if x["clasa"] != "valute") and r["sens"] * v["nota"] > 0 and r["stop_pct"] == 3.2 and r["tinta_pct"] == 4.8 and r["bani"] == 0 and r["usd"] == LIM.USD_MIN
    L.t += 61
    L.scrie()
    L.e.pas(L.t)
    assert L.B.una("SELECT COUNT(*) FROM elev_hartie") == 1, "cel mult una pe oră"
    L.t += 61
    L.scrie(**{r["piata"]: 100.0 * (1 + r["sens"] * .05)})
    L.e.pas(L.t)
    q = L.B.rand("SELECT * FROM elev_hartie WHERE id=?", r["id"])
    assert q["iesire"] == "tinta" and abs(q["net"] - 1500 * (5 - q["cost_pct"]) / 100) < .02 and (q["martor_net"] == q["net"] if q["martor"] == q["sens"] else q["martor_net"] < -60), q
    d = json.loads(json.dumps(L.e.ecran(L.t), allow_nan=False))
    assert d["hartie"]["n"] == 1 and d["hartie"]["inchise"][0]["iesire"] == "tinta" and d["treapta"] == 3


def _istoric(L, n, zile, net, martor):
    z = random.Random(5)
    for i in range(n):
        a = L.t - zile * ZI + i * zile * ZI / n
        L.B.pune("INSERT INTO elev_hartie (t, piata, sens, usd, pret, stop_pct, tinta_pct, pana, cost_pct, nota, martor, inchis, net, iesire, martor_inchis, martor_net) VALUES (?,?,1,1500,100,3,4.5,?,.13,2,1,?,?,'orizont',?,?)",
                 a, "PF_M1USD", a + ZI, a + zile * ZI / n, net + z.gauss(0, 20), a + ZI, martor)


def test_treptele():
    for n, zile, net, martor, treapta in ((40, 10, 12, 1, 4), (39, 10, 12, 1, 3), (60, 5, 12, 1, 3), (60, 10, -8, -9, 3), (60, 10, 12, 30, 3), (120, 40, 12, 1, 5), (120, 40, 3.0, 0.0, 4), (120, 40, 1.0, 0.0, 3)):
        L = Lume(4)
        for _ in range(8):
            L.gandire()
            L.t += ORA
        _istoric(L, n, zile, net, martor)
        assert L.e.treapta(L.t)[0] == treapta, (n, zile, net, martor, L.e.treapta(L.t))
    L.B.pune("UPDATE elev_note SET spus=-spus")
    assert L.e.treapta(L.t)[0] == 2, "examenul picat îl coboară, orice a făcut pe hârtie"


def test_cu_bani():
    """La treapta a patra, tranzacția ajunge pe drumul tranzacțiilor lui Claude, în limitele lui."""
    L = Lume(6)
    for _ in range(8):
        L.gandire()
        L.t += ORA
    _istoric(L, 45, 12, 12, 1)
    L.scrie()
    L.e.pas(L.t)
    S = L.B.ia("tranzactii")
    assert L.e.de_scris and len(S["deschide"]) == 1, S
    o = S["deschide"][0]
    curat, nu = LIM.forma(o)
    assert nu is None and curat["usd"] == LIM.USD_MIN and o["id"].startswith("elev-") and o["motiv"].startswith("Elevul") and trader.scrie(L.B, L.d / "dirijor", L.t)
    assert json.loads((L.d / "dirijor" / "tranzactii.json").read_text("utf-8"))["deschide"][0]["id"] == o["id"]


def test_fara_tabel():
    L = Lume(7)
    assert EL.trasaturi(L.d, L.t) == {} and L.e.intreaba(L.t)["T"] == {} and not L.e.pas(L.t) and L.e.lectia("BTC +1", L.t) is None and L.e.ecran(L.t)["treapta"] == 1
    (L.d / "geometrie").mkdir()
    (L.d / "geometrie" / "stare.json").write_text(json.dumps({"scris_la": L.t, "semne": {"PF_XBTUSD": .8, "PF_M1USD": None}}), "utf-8")
    assert EL.geometria(L.d, L.t) == {"PF_XBTUSD": .8} and EL.geometria(L.d, L.t + 4 * ORA) == {}


def test_forma():
    s = H.schema(False, True)
    assert "lectia" in s["required"] and s["properties"]["lectia"] == {"type": "string"} and "lectia" not in H.schema()["properties"] and "`lectia`" in rol.ELEV and "`lectia`" in trader.SARCINA_LECTIEI and len(EL.NUME) == 22
    f = H.schema(False, True, lectie=False)                  # în ziua în care filtrul a refuzat lecția, restul se cere la fel
    assert "lectia" not in f["properties"] and "lectia" not in f["required"] and "tranzactii" in f["required"] and "`lectia`" not in rol.TRADER + trader.SARCINA


if __name__ == "__main__":
    for k, f in list(globals().items()):
        if k.startswith("test_"):
            f()
            print("ok", k)
    print("Testele elevului: toate trec")
