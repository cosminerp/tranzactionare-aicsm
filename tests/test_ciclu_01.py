"""Mandatul 11 §1 (sesiunea principală): fiecare ciclu de decizie înregistrează PRIMA cauză terminală a fiecărui simbol
(pariuai/ciclu.py), o singură dată pe simbol, cu valorile de la decizie; ieșirea anticipată a întregului ciclu are motiv și
nu arată date vechi drept curente; „necunoscut” (None) ≠ 0; cardurile reconciliază plafonul cu populația din risk.size."""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_ciclu_")
os.environ["PARIUAI_DATA"] = TMP
APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

import pandas as pd  # noqa: E402

from pariuai import ciclu, config  # noqa: E402
from pariuai.engine import Engine  # noqa: E402
from pariuai.exchange import SyntheticExchange  # noqa: E402
from pariuai.store import Store  # noqa: E402

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# 1. clasa: prima cauză rămâne, celelalte se adaugă; zero ≠ necunoscut
d = pd.DataFrame({"symbol": ["A", "B", "C", "D"], "ts": [10, 10, 10, 5], "semnal": [0.5, 0.1, 0.6, 0.7], "consens": [3, 3, 1, 3]})
cy = ciclu.Ciclu(d, listate=7)
ok(cy.cauza.get("D") == "date lipsă/vechi", "rândul cu bara mai veche e „date lipsă/vechi”, nu un semnal curent")
cy.eliminate(["A", "B", "C", "D"], ["A", "C", "D"], "sub prag")
cy.eliminate(["A", "C", "D"], ["A"], "fără consens")
cy.marcheaza(["A"], "limită de poziții")
cy.marcheaza(["A"], "risc corelat")
cy.finalizeaza()
rz = cy.rezumat()
ok(cy.cauza == {"D": "date lipsă/vechi", "B": "sub prag", "C": "fără consens", "A": "limită de poziții"} and cy.alte["A"] == ["risc corelat"]
   and cy.alte["D"] == ["fără consens"], "prima cauză terminală rămâne; celelalte filtre sunt păstrate separat")
ok(sum(rz["pe_cauza"].values()) == 4 == rz["total"], "fiecare simbol e numărat o singură dată în cohorta lui")

# 2. motorul: un ciclu complet pe o bursă sintetică
config.save({"capital_simulare": 10000.0, "levier_global": 3, "max_pozitii": 2, "prag_semnal": 0.01, "consens_min": 0, "cost_x": 0.0,
             "pornit": True, "mod": "simulare", "notificari": False, "acoperire_btc": False})
ex = SyntheticExchange(n_crypto=10, n_stocks=2, bars=1300, seed=11)
ex.cursor = 1200
eng = Engine(exchange=ex, store=Store(os.path.join(TMP, "c.db")), fast_test=True)
eng.paper.file = eng.paper.file.with_name("sim_c.json"); eng.paper.reset(10000.0)
eng.state_file = eng.state_file.with_name("stare_c.json"); eng.state = eng._load_state()
eng.lab.file = eng.lab.file.with_name("lab_c.json"); eng.lab.state = {}; eng.lab.last_bar = None
eng.news.fetch_rss = lambda: []
eng.load_markets(); eng.update_candles()
eng.tick()
for _ in range(2):
    ex.advance(1); eng.tick(); eng.on_bar()
con = sqlite3.connect(os.path.join(TMP, "c.db"))
u = ciclu.ultimul(con)
ok(u["exista"] and u["cale"] == "bara" and u["analizate"] == len(eng.decisions), f"ciclul barei e înregistrat ({u.get('analizate')} piețe analizate)")
L = ciclu.lista(con, u["ciclu_id"], None, 0, 500)
ok(L["total"] == u["analizate"] and len({r["simbol"] for r in L["randuri"]}) == L["total"], "fiecare piață analizată are exact o cauză terminală")
pc = u["rezumat"]["pe_cauza"]
ok(sum(pc.values()) == u["analizate"] and set(k for k, v in pc.items() if v) <= set(ciclu.CAUZE), f"cauzele sunt din lista standard ({ {k: v for k, v in pc.items() if v} })")
nd = pc.get("deschis", 0)
ok(nd == len([p for p in eng.broker.positions.values() if not str(p.get('why') or '').startswith('[învățare]')]) and nd <= 2,
   f"„deschis” = pozițiile normale deschise ({nd}), în limita plafonului de 2")
ok(pc.get("limită de poziții", 0) + pc.get("buget", 0) + pc.get("risc corelat", 0) + pc.get("marjă", 0) + pc.get("lot minim", 0) > 0 or nd < 2,
   "candidații de după plafon au cauza lor de dimensionare (limită / buget / corelație / marjă / lot)")
P = u["rezumat"]["pozitii"]
ok(P["plafon"] == 2 and P["aplicatie"] == len(eng.broker.positions) and P["populatie_risk_size"] == len(eng.broker.positions) + len(eng.external),
   "cardul pozițiilor: aplicația, învățarea, externele și populația folosită de risk.size")
ok(u["rezumat"]["kronos"]["proaspete"] is None, "Kronos proaspăt nemăsurat = „necunoscut” (None), nu 0")
pag = ciclu.lista(con, u["ciclu_id"], None, 1, 3)
ok(pag["pagina"] == 1 and len(pag["randuri"]) == min(3, max(0, L["total"] - 3)), "lista se paginează")

# 2b. dimensionarea: 4 candidați puternici, plafon de 2 poziții → cauzele de după plafon sunt înregistrate
import numpy as np  # noqa: E402
dec = eng.decisions
free = [x for x in dec["symbol"] if x not in eng.broker.positions][:4]
base = dec[dec["symbol"].isin(free)].set_index("symbol").loc[free].reset_index()
base["semnal"], base["consens"], base["miscare_asteptata"], base["e_net_pb"] = 0.9, 5, 0.08, [40.0, 30.0, 20.0, 10.0]
eng.s = dict(eng.s, piramidare=False, prag_semnal=0.15, consens_min=2, cost_x=2.0, pornit=True, max_pozitii=2)
eng.meta.size_multiplier = lambda rows: np.ones(len(rows))
eng.trade(base, eng._cache["candles"])
u3 = ciclu.ultimul(con)
pc3 = u3["rezumat"]["pe_cauza"]
dim = {k: v for k, v in pc3.items() if k in ("deschis", "limită de poziții", "buget", "risc corelat", "marjă", "lot minim") and v}
ok(sum(dim.values()) == 4 and pc3.get("deschis", 0) <= 2 and (pc3.get("deschis", 0) == 2) <= (pc3.get("limită de poziții", 0) >= 1),
   f"4 candidați puternici cu plafon 2: fiecare are cauza de dimensionare ({dim})")
L3 = ciclu.lista(con, u3["ciclu_id"], "limită de poziții")
ok(all("motiv" in r["valori"] for r in L3["randuri"]), "refuzul păstrează motivul exact din RiskGate")

# 3. ieșire anticipată: robotul oprit
s = config.load(); s["pornit"] = False; config.save(s); eng.s = config.load()
ex.advance(1); eng.tick(); eng.on_bar()
u2 = ciclu.ultimul(con)
ok(u2["iesire_anticipata"] and "oprit" in u2["iesire_anticipata"] and u2["rezumat"]["pe_cauza"].get("ciclu oprit", 0) + u2["rezumat"]["pe_cauza"].get("sub prag", 0)
   + u2["rezumat"]["pe_cauza"].get("date lipsă/vechi", 0) == u2["analizate"], f"ciclul oprit are motivul lui ({u2['iesire_anticipata']})")
con.close()
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
