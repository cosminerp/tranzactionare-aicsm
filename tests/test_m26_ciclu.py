"""M26 §2, §6 — ciclul 60 → 60 cu ceas virtual: 50 de ore la secundă (8 termene de 6 h), o cădere, repetare deterministă.

Se verifică: o prognoză pe minut după încălzire; fiecare etichetă notată și învățată O SINGURĂ DATĂ (și după cădere: cursorul
e atomic cu ponderile); modificarea viitorului nu schimbă nicio prognoză anterioară; repetarea dă exact aceleași rezultate;
golul căderii e înregistrat explicit; mesajele vechi, duplicate sau cu spread invalid nu intră; ora lipsă a unei piețe dă
„date insuficiente”, nu predicții inventate; finanțarea sosită târziu creează o revizie; checkpointul stricat se restaurează;
întârzierea operațională amână antrenarea; același termen nu se relansează după repornire; validarea respinge o mutație care
ar atinge costurile.
"""
import hashlib
import json
import math
import os
import sqlite3
import sys
import tempfile
import zlib
from pathlib import Path

os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp(prefix="pariuai_m26o_"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np  # noqa: E402

from pariuai import model_m26 as MM  # noqa: E402
from pariuai import raport_m26  # noqa: E402
from pariuai.generatii_m26 import Generatii, holm  # noqa: E402
from pariuai.observator_m26 import Observator  # noqa: E402

OK = []
T0 = 1_800_000_000 // 21600 * 21600
ORE = 50


def check(n, c, i=""):
    OK.append(bool(c))
    print(("OK  " if c else "EȘEC") + " " + n + " " + str(i)[:300])


class Piata:
    def __init__(self, syms, seed=7, schimba_dupa=None):
        self.syms, self.rng, self.p = syms, np.random.default_rng(seed), {x: 100.0 for x in syms}
        self.schimba_dupa = schimba_dupa

    def la(self, t):
        out = {}
        for k, x in enumerate(self.syms):
            r = float(self.rng.normal(0, 0.0004))
            if (t + k) % 3:
                continue
            if x.startswith("BTC") and t % 5400 == 0:
                r += 0.012 * (1 if (t // 5400) % 2 else -1)
            if x.startswith("ETH") and (t - 900) % 5400 == 0:      # urmăritorul liderului, cu 15 min întârziere
                r += 0.012 * (1 if ((t - 900) // 5400) % 2 else -1)
            if self.schimba_dupa and t > self.schimba_dupa:
                r += 0.003
            if x.startswith("X3") and T0 + 20 * 3600 <= t < T0 + 21 * 3600 + 600:
                continue                                          # o oră lipsă pentru o piață
            self.p[x] *= math.exp(r)
            m = self.p[x]
            out[x] = dict(bid=m * 0.9999, ask=m * 1.0001, last=m, ts=t, ts_primit=t, ts_server=t - 0.2, funding=1e-5)
        return out


SYMS = ["BTC/USD:USD", "ETH/USD:USD", "X1/USD:USD", "X2/USD:USD", "X3/USD:USD"]


def ruleaza(dosar, piata, cadere=None, ore=ORE, injectii=True):
    o = Observator(dosar)
    g = Generatii(dosar, o)
    gen = []
    pana = T0 + ore * 3600
    t = T0
    while t < pana:
        tk = piata.la(t)
        if cadere and t == T0 + int(cadere * 3600):
            o = Observator(dosar)                                 # căderea: obiectele se pierd; repornire din disc
            g = Generatii(dosar, o)
            for tt in range(t + 1, t + 45):                       # 45 s fără nicio verificare (piața merge înainte)
                piata.la(tt)
            t += 45
            continue
        if injectii and t == T0 + 10 * 3600 + 7:
            x = tk.get("X1/USD:USD")
            if x:
                tk["X1/USD:USD"] = dict(x, bid=x["ask"] * 1.01)        # spread invalid (bid > ask)
            tk["X2/USD:USD"] = dict(bid=1.0, ask=1.0001, last=1.0, ts=t - 100, ts_server=t - 100)   # mesaj vechi / regresiv
        o.pas(tk, t)
        if t % 21600 == 45:
            r = g.ciclu(t, 0.0)
            gen.append(r)
        t += 1
    return o, g, gen


def amprenta(dosar, pana_la=None):
    h = hashlib.sha256()
    for f in sorted((Path(dosar) / "zi").glob("*.db")):
        c = sqlite3.connect(f)
        for row in c.execute("SELECT minut, f, o, alegere, motiv, prag, calitate FROM prognoza ORDER BY minut"):
            if pana_la is None or row[0] <= pana_la:
                h.update(repr(row).encode())
        if pana_la is None:
            for row in c.execute("SELECT minut, blob FROM eticheta ORDER BY minut"):
                h.update(repr(row).encode())
            for row in c.execute("SELECT forecast_id, revizie, net_long, net_short, net_ales FROM economic ORDER BY forecast_id, revizie"):
                h.update(repr(row).encode())
    return h.hexdigest()


def numara(dosar, tabel):
    return sum(sqlite3.connect(f).execute(f"SELECT COUNT(*) FROM {tabel}").fetchone()[0] for f in (Path(dosar) / "zi").glob("*.db"))


d1 = tempfile.mkdtemp(prefix="m26a_")
o1, g1, gen1 = ruleaza(d1, Piata(SYMS))
st = o1.stare()
prog = numara(d1, "prognoza")
check("o prognoză pe fiecare minut (cu bare închise), pe toate piețele", prog >= ORE * 60 - 2, prog)
n_val = sum(sqlite3.connect(f).execute("SELECT COALESCE(SUM(n),0) FROM scor_minut").fetchone()[0] for f in (Path(d1) / "zi").glob("*.db"))
check("fiecare etichetă notată e învățată o singură dată (actualizări = exemple notate)", st["actualizari_online"] == n_val, (st["actualizari_online"], n_val))
check("cel puțin opt termene de 6 h rulate, fiecare o dată", len([r for r in gen1 if "slot" in r and r.get("stare") is None]) >= 8, len(gen1))
# [audit 15.12 §4] bugete separate: ≤ 8 concurenți (mutații, specialiști, derivă) și ≤ 3 martori (control, înghețat)
check("cel mult 2 copii noi pe ciclu, cel mult 8 concurenți și 3 martori", all(sum(1 for x in r.get("nasteri", []) if x["rezultat"] == "născut"
                                                                       and not x["id"].startswith("ctrl")) <= 2 and r.get("active_concurenti", 0) <= 8
                                                                       and r.get("active_martori", 0) <= 3 for r in gen1),
      [(len([x for x in r.get("nasteri", []) if x["rezultat"] == "născut"]), r.get("active"), r.get("active_concurenti"), r.get("active_martori")) for r in gen1])
check("evaluatorul imuabil: același SHA la fiecare termen", len({r.get("evaluator_sha") for r in gen1 if "evaluator_sha" in r}) == 1)
rap = g1.raport()
check("candidații sunt notați pe aceleași minute, cu părinte și diferența exactă salvate",
      any(c["exemple"] > 0 and c["tip"] == "mutatie" and c["schimbat"] for c in rap["candidati"]) and rap["variante_incercate"] >= 4, rap["variante_incercate"])
check("campionul înghețat la termen e comparat cu cel online (E26-M41)", any(c["tip"] == "inghetat" and c["exemple"] > 0 for c in rap["candidati"]))
r = g1.ciclu(gen1[-1]["slot"] + 100, 0.0)
check("același termen nu se relansează (după repornire)", r.get("stare") == "termen deja rulat")
rc = raport_m26.complet(d1)
check("execuția virtuală a cohortei 00 cu martori (numerar, impuls, inversare, aleatori)",
      rc["economic"].get("oportunitati", 0) > 100 and set(rc["economic"]["net_pb"]) >= {"numerar", "impuls_toate", "inversare_toate",
                                                                                       "selectie_aleatoare_acelasi_numar_pe_sens", "refuz_aleator_aceeasi_activitate"}
      and rc["economic"]["verdict"] == "nedovedit", rc["economic"].get("motiv"))
check("fișele episoadelor (cohorta 00) cu tip, cauză și ipoteze", sum(rc["episoade"]["tipuri"].values()) > 10, rc["episoade"]["tipuri"])
check("alertele la secundă sunt emise și evaluate pe porțiunea rămasă", st["alerte"] > 0 and rc["reactie"]["alerte_evaluate"] > 0,
      (st["alerte"], rc["reactie"]))
# ora lipsă a pieței X3: prognozele imediat după sunt „date insuficiente”
lipsa = []
for fz in sorted((Path(d1) / "zi").glob("*.db")):          # toate partițiile (ordinea fișierelor diferă între sisteme)
    c = sqlite3.connect(fz)
    for minut, cal, mot in c.execute("SELECT minut, calitate, motiv FROM prognoza WHERE minut BETWEEN ? AND ?", (T0 + 21 * 3600 + 600, T0 + 21 * 3600 + 700)):
        lipsa.append((np.frombuffer(zlib.decompress(cal), np.int8)[4], np.frombuffer(zlib.decompress(mot), np.int8)[4]))
check("ora lipsă: calitate 0, refuz „date insuficiente” (nicio predicție inventată)", lipsa and all(q == 0 and m == 3 for q, m in lipsa), lipsa[:3])

d2 = tempfile.mkdtemp(prefix="m26b_")
o2, g2, _ = ruleaza(d2, Piata(SYMS))
check("repetarea produce exact aceleași prognoze, etichete și execuții virtuale", amprenta(d1) == amprenta(d2))

d3 = tempfile.mkdtemp(prefix="m26c_")
lim = T0 + 30 * 3600
o3, _, _ = ruleaza(d3, Piata(SYMS, schimba_dupa=lim), ore=34)
check("modificarea viitorului nu schimbă nicio prognoză anterioară", amprenta(d1, lim) == amprenta(d3, lim))

d4 = tempfile.mkdtemp(prefix="m26d_")
o4, g4, gen4 = ruleaza(d4, Piata(SYMS), cadere=25.3)
check("după cădere: prognozele dinaintea căderii identice cu rularea fără cădere", amprenta(d1, T0 + 25 * 3600) == amprenta(d4, T0 + 25 * 3600))
gol = sqlite3.connect(Path(d4) / "observator.db").execute("SELECT de_la, pana_la, motiv FROM goluri").fetchall()
check("golul căderii e înregistrat explicit", any(a <= T0 + int(25.3 * 3600) + 1 <= b + 1 for a, b, _ in gol), gol)
n4 = sum(sqlite3.connect(f).execute("SELECT COALESCE(SUM(n),0) FROM scor_minut").fetchone()[0] for f in (Path(d4) / "zi").glob("*.db"))
check("după cădere: zero dubluri, fiecare etichetă învățată o dată", o4.stare()["actualizari_online"] == n4, (o4.stare()["actualizari_online"], n4))

# finanțarea decontată sosită târziu: revizie nouă, aceleași prețuri și ore
o1.finantare = lambda s, a, b: [(b, 2e-5, 1.0)]
nrev = o1.revizuieste_finantare(T0 + ORE * 3600 + 3600)
rv = sqlite3.connect(sorted((Path(d1) / "zi").glob("*.db"))[0]).execute(
    "SELECT a.first_executable_at = b.first_executable_at AND a.iesire_la = b.iesire_la, b.finantare FROM economic a JOIN economic b "
    "ON a.forecast_id = b.forecast_id AND b.revizie = a.revizie + 1 LIMIT 5").fetchall()
check("finanțarea sosită târziu: revizie append-only, aceleași prețuri și ore", nrev > 0 and rv and all(x[0] == 1 and x[1].startswith("orară") for x in rv), nrev)

# checkpoint stricat → restaurarea ultimei copii sănătoase
f = Path(d1) / "model_curent.json"
f.write_text(f.read_text(encoding="utf-8").replace('"wj": [', '"wj": [NaN, ', 1), encoding="utf-8")
o5 = Observator(d1)
check("checkpoint stricat → restaurat automat ultimul candidat sănătos", o5.stare_ckpt.get("restaurat_din", "").startswith("model_curent."),
      o5.stare_ckpt.get("restaurat_din"))
# întârziere operațională → antrenarea se amână înaintea monitorizării
g6 = Generatii(d1, o5)
r6 = g6.ciclu(T0 + (ORE + 6) * 3600, intarziere_p99_s=2.5)
check("regresie de latență: antrenarea amânată (monitorizarea are prioritate; termenul nu se consumă — audit 15.12 §4)",
      r6.get("stare") == "amânat" and str(r6.get("antrenare", "")).startswith("amânat"), r6.get("antrenare"))
# validarea evaluatorului imuabil
err = MM.valideaza_config(dict(MM.config_baza(), cost_pb=1.0, schimbat={"cost_pb": 1.0}))
check("o mutație care atinge costurile e respinsă", any("interzisă" in e for e in err) and any("nepermisă" in e for e in err), err)
h = holm({"a": 0.01, "b": 0.02, "c": 0.5})
check("Holm pe familie (a trece, c nu)", h["a"]["trece"] and not h["c"]["trece"], h)
print("REZULTAT:", "TOATE OK" if all(OK) else f"{OK.count(False)} EȘECURI")
sys.exit(0 if all(OK) else 1)
