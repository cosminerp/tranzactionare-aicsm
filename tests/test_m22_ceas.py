"""Mandatul 22 §1 — programarea termenelor emitentului M21 cu ceas virtual: bucla de producție `ruleaza` + `ciclu`, SQLite temporar,
fără rețea, fără antrenare. Toate cele 24 de ore de pornire × 72 h, întârzieri fluctuante, suspendare Windows, ceas care sare în
ambele sensuri, repornire în interiorul ferestrei, rețea blocată. Proba auditului (proba_ceas22) e inclusă ca primul scenariu."""
import random
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import emitent_m21 as em  # noqa: E402
from pariuai import registru_m21 as rg  # noqa: E402

H = em.H
OK = []


def check(nume, cond, info=""):
    OK.append(bool(cond))
    print(("OK  " if cond else "EȘEC") + f" {nume} {info}")


class Clock:
    decalaj_ms = 0

    def __init__(self, start, end, salturi=None):
        self.ms, self.end = start, end
        self.salturi = dict(salturi or {})           # la momentul virtual x → sare la y (suspendare / ceas corectat)

    def __call__(self):
        return self.ms

    def wait(self, seconds):
        self.ms += max(1, round(seconds * 1000))
        for x in sorted(list(self.salturi)):
            if self.ms >= x:
                self.ms = self.salturi.pop(x)
        return self.is_set()

    def is_set(self):
        return self.ms >= self.end


def ruleaza(start, ore=72, latenta=lambda i: 0, salturi=None, retea_cade=None):
    c = Clock(start, start + ore * H, salturi)
    cicluri, d = [], tempfile.mkdtemp()

    def tickers(*a, **k):
        if retea_cade and retea_cade[0] <= c.ms < retea_cade[1]:
            c.ms += 20_000                                 # cererea blochează 20 s apoi cade
            raise OSError("rețea blocată")
        return []
    with patch.object(em, "citeste_tickers", side_effect=tickers):
        e = em.Emitent(Path(d), get=None, ceas=c)
        e.stop = c
        e.actualizeaza = lambda *a, **kw: None
        e.actualizeaza_finantare = lambda: None
        e.antreneaza_in_fundal = lambda *a, **k: None
        orig = e.ciclu

        def ciclu(t, cont):
            cicluri.append((t, c.ms))
            c.ms += int(latenta(len(cicluri)) * 1000)
            return orig(t, cont)
        e.ciclu = ciclu
        e.ruleaza()
        con = rg.deschide(Path(d) / "registru.db")
        J = rg.termene(con)
        con.close()
    return cicluri, J, e


def verifica(nume, start, cicluri, J, ore=72):
    T = [t for t, _ in cicluri]
    dubluri = len(T) != len(set(T))
    in_fereastra = all(t <= at <= t + rg.FEREASTRA_EMITERE_MS for t, at in cicluri)
    asteptate = [start // H * H + i * H for i in range(0, ore + 1) if start // H * H + i * H > start - rg.FEREASTRA_EMITERE_MS + 15_000]
    acoperite = {j["T"] for j in J}
    lipsa = [t for t in asteptate if t not in acoperite and t < start + ore * H - 60_000]
    return dubluri, in_fereastra, lipsa


# 1) proba auditului: prima oră 01 sau 02 UTC, durată suplimentară 0 / 30 / 120 s → toate cele 24 de cicluri, 4 ferestre de 6 h, 1 de 24 h
for prima in (1, 2):
    for dt in (0, 30, 120):
        t0 = (20000 * 24 + prima) * H
        cic, J, _ = ruleaza(t0 - 10_000, ore=24, latenta=lambda i, dt=dt: dt)
        ore = [t // H % 24 for t, _ in cic]
        check(f"proba22: prima oră {prima:02d} UTC, +{dt} s", [t for t, _ in cic][:24] == [t0 + i * H for i in range(24)]
              and sum(h % 6 == 0 for h in ore[:24]) == 4 and ore[:24].count(0) == 1, f"({len(cic)} cicluri)")

# 2) toate cele 24 de ore de pornire × 72 h, cu întârzieri fluctuante (0–50 s) și minute de pornire aleatoare
rng = random.Random(22)
probleme = []
for ora in range(24):
    start = (20010 * 24 + ora) * H + rng.randint(0, 59) * 60_000 + rng.randint(0, 59_000)
    cic, J, _ = ruleaza(start, 72, latenta=lambda i: rng.uniform(0, 50))
    dub, fer, lip = verifica("", start, cic, J)
    if dub or not fer or lip:
        probleme.append((ora, dub, fer, lip[:3]))
check("24 de ore de pornire × 72 h: fiecare oră exact o dată, în fereastra de 60 s, nicio oră pierdută", not probleme, str(probleme[:3]))

# 3) suspendare Windows: ceasul sare 3 h înainte în timpul așteptării → termenele sărite devin „ratate”, fără cicluri retroactive
start = (20020 * 24 + 5) * H + 7 * 60_000
salt = start + 2 * H + 30 * 60_000
cic, J, _ = ruleaza(start, 12, salturi={salt: salt + 3 * H})
T = [t for t, _ in cic]
rat = [j["T"] for j in J if j["stare"] == "ratat"]
check("suspendare 3 h: niciun ciclu retroactiv, termenul depășit marcat „ratat”, apoi reluare la timp",
      all(t <= at <= t + 60_000 for t, at in cic) and len(rat) >= 1 and len(T) == len(set(T)), f"(ratate {len(rat)}, cicluri {len(T)})")
cic_ore = sorted({j["T"] for j in J})
check("suspendare: fiecare oră sărită are rând „ratat” în jurnal (nicio oră lipsă)", len(rat) == 3 and all(b - a == H for a, b in zip(cic_ore, cic_ore[1:])),
      f"(ratate {len(rat)})")

# 4) ceasul sare înapoi 30 min: nicio dublură de termen
start = (20030 * 24 + 3) * H + 1000
cic, J, _ = ruleaza(start, 10, salturi={start + 3 * H + 20 * 60_000: start + 3 * H - 10 * 60_000})
T = [t for t, _ in cic]
check("ceas care sare înapoi: niciun termen dublat", len(T) == len(set(T)) and len(J) == len({j['T'] for j in J}))

# 5) repornire în interiorul ferestrei (la +20 s): termenul curent se onorează încă, fără retrodatare
T0 = (20040 * 24 + 6) * H
cic, J, _ = ruleaza(T0 + 20_000, 3)
check("repornire la +20 s după ora fixă: termenul curent onorat în fereastră", cic and cic[0][0] == T0 and cic[0][1] <= T0 + 60_000, str(cic[:1]))
cic, J, _ = ruleaza(T0 + 55_000, 3)
check("repornire la +55 s: termenul curent NU mai e încercat (ar depăși fereastra)", cic and cic[0][0] == T0 + H)

# 6) rețea blocată 2 h: cererile cad, bucla nu se oprește și nu sare ore
start = (20050 * 24 + 1) * H + 5 * 60_000
cic, J, e = ruleaza(start, 8, retea_cade=(start + H, start + 3 * H))
dub, fer, lip = verifica("", start, cic, J, 8)
check("rețea blocată: fiecare oră în jurnal, fără dubluri, eroarea de cotații reținută", not dub and not lip and "eroare_cotatii" in e.stare, str(lip))

# 7) jurnalul termenului: programat, început, final, etape, decalaj, cohorte eligibile, emise, ratate, stare
cic, J, _ = ruleaza((20060 * 24 + 23) * H + 30 * 60_000, 3)
j = J[0]
check("jurnalul are toate câmpurile cerute", all(k in j for k in ("programat", "inceput", "final", "etape_ms", "decalaj_ceas_ms", "cohorte_eligibile",
                                                                   "emise", "ratate", "stare")), str(sorted(j)))

# 8) supraveghetorul independent: alertă la termen eligibil lipsă, chiar dacă firul e viu
with tempfile.TemporaryDirectory() as d:
    con = rg.deschide(Path(d) / "registru.db")
    T6 = (20070 * 24 + 6) * H
    rg.jurnal_termen(con, T6 - H, {"stare": "onorat"})
    con.close()
    sv = rg.supraveghere(Path(d) / "registru.db", T6 + 6 * 60_000)
    check("supraveghetor: termenul 06 UTC lipsă → alertă", any("nu apare" in a for a in sv["alerte"]), str(sv["alerte"]))
    con = rg.deschide(Path(d) / "registru.db")
    rg.jurnal_termen(con, T6, {"stare": "onorat"})
    con.close()
    sv = rg.supraveghere(Path(d) / "registru.db", T6 + 6 * 60_000)
    check("supraveghetor: termen onorat → fără alertă; următorul termen eligibil publicat", not sv["alerte"] and sv["urmatorul_termen_eligibil"] == T6 + 6 * H
          and sv["ultimul_termen_eligibil_onorat"] == T6)

with tempfile.TemporaryDirectory() as d:
    con = rg.deschide(Path(d) / "registru.db")
    rg.cohorta(con, {"sha_model": "m", "sha_cod": "c", "configuratie": {}, "inghetat_la_ms": (20080 * 24 + 19) * H + 25 * 60_000})
    con.close()
    acum = (20080 * 24 + 19) * H + 45 * 60_000
    sv = rg.supraveghere(Path(d) / "registru.db", acum, pornit_la_ms=acum - 20 * 60_000)
    check("supraveghetor: fără alerte false pentru termene de dinaintea pornirii / jurnalului", not sv["alerte"], str(sv["alerte"]))
    sv = rg.supraveghere(Path(d) / "registru.db", acum + 5 * H + 20 * 60_000, pornit_la_ms=acum - 20 * 60_000)
    check("supraveghetor: după pornire, termenul 00 UTC lipsă dă alertă", any("nu apare" in a for a in sv["alerte"]), str(sv["alerte"]))

print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
