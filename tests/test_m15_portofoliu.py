"""[M15 §3–4, §9] Coordonatorul portofoliului (10 / 100 / 100) pe copii izolate: dimensionarea mecanică, prețul constant,
120 de piețe fezabile → 100 de poziții distincte, trei ieșiri → completat la 100 în primul ciclu, 10 / 7 / 0 fezabile, trecerea
de primii cinci, evenimente duble și cădere între intenție și salvare, oprirea globală, lipsa prețului și modul real."""
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="pariuai_m15p_")
os.environ["PARIUAI_DATA"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from pariuai import portofoliu_m15 as pm  # noqa: E402
from pariuai.broker import PaperBroker  # noqa: E402
from pariuai.risk import RiskGate  # noqa: E402
from pariuai.store import Store  # noqa: E402

# [M37] Testele de aici verifică regulile de intrare cu avantaj; premisa lor este o direcție deja dovedită.
# (Fără dovadă pozitivă, portofoliul deschide numai exerciții echilibrate — verificat în test_portofoliu_m35.py.)
from pariuai.portofoliu_m15 import Coordonator as _Coordonator_m37  # noqa: E402
_Coordonator_m37._dovada_directie = lambda self, e, s: {"dovedit": True, "motiv": "premisa testului"}

n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


# 1) dimensionarea mecanică din mandat
d = pm.dimensioneaza(1.20, 100.0, 0.02, 0.0018, 0.0, 0.0, 0.0001)
ok(d["cantitate"] == 0.5504 and abs(d["notional"] - 55.04) < 1e-9, f"0,5504 unități, 55,04 USD noțional: {d}")
ok(round(100 * d["risc"], 2) == 119.99, f"riscul planificat pentru 100 de locuri: {100 * d['risc']:.4f} USD")
ok(pm.dimensioneaza(0.10, 100.0, 0.02, 0.0018) is None, "sub 10 USD noțional după rotunjire: refuzat (minimul păstrat)")


# 2) un motor fals, izolat: brokerul fictiv real, cotații bilaterale, decizii pe N piețe
class Motor:
    def __init__(self, nume, n_piete, e_net=40.0, capital=10_000.0):
        self.store = Store(os.path.join(TMP, f"{nume}.db"))
        self.paper = PaperBroker(self.store, capital)
        self.paper.file = Path(TMP) / f"{nume}.json"
        self.paper.reset(capital)
        self.broker = self.paper
        self.s = {"mod": "simulare", "pornit": True, "profil_m15": True, "stop_zilnic_pct": 100.0, "stop_total_pct": 100.0,
                  "risc_pe_tranzactie_pct": 1.0, "levier_global": 3, "max_pozitii": 25, "orizont_bare": 6, "stop_mult": 1.0}
        self.state, self.external, self.markets = {}, {}, []
        self.tickers, self.say = {}, (lambda *a, **k: None)
        self.piete(n_piete, e_net)

    def piete(self, k, e_net=40.0, bilaterale=True):
        acum = time.time()
        syms = [f"S{i:03d}/USD:USD" for i in range(k)]
        self.tickers = {s: ({"bid": 99.99, "ask": 100.01, "mid": 100.0, "ts": acum, "funding": 0.0, "vol24": 5e6} if bilaterale else
                            {"mid": 100.0, "ts": acum, "spread": 0.0005, "vol24": 5e6}) for s in syms}
        rng = np.random.default_rng(1)
        self.decided = pd.DataFrame({"symbol": syms, "ts": 1_797_000_000_000, "semnal": 0.1, "vol24": 0.01, "atr_pct": 0.01,
                                     "e_long_pb": [e_net - i * 0.01 for i in range(k)], "e_short_pb": -50.0})
        ts = np.arange(400) * 3_600_000
        # [M22+] ușor crescătoare: impulsul pe 6 h confirmă sensul LONG al estimărilor (regula CRO „AI contra impulsului”)
        self.candles = pd.concat([pd.DataFrame({"symbol": s, "ts": ts, "c": 100 * np.exp(np.cumsum(0.002 + rng.normal(0, 0.001, 400)))}) for s in syms]) \
            if k else pd.DataFrame(columns=["symbol", "ts", "c"])

    def _hedge_book(self):
        return {}

    def _profil_m15(self):
        return self.s.get("mod") == "simulare" and self.broker is self.paper

    def _agent_executie(self, *a, **k):
        pass

    def gate(self):
        eq = self.paper.equity({})
        return RiskGate({**self.s, "max_pozitii": 100}, eq, eq, max(eq, 10_000.0))

    def ruleaza(self, motiv="bara"):
        if not hasattr(self, "coord"):
            self.coord = pm.Coordonator(self)
        return self.coord.ruleaza(self.decided, self.candles, self.gate(), {}, motiv)


try:
    # M32-E2.7. Ramura selectivă a simulatorului și netul complet, inclusiv reducerea.
    from pariuai import alocare_m32 as al
    from unittest.mock import patch
    for et,scor,validat in (("sub",.7,False),("baza",60.,False),("valid",60.,True)):
        mt=Motor("alocare_"+et,1,scor)
        mt._fir_control=True
        mt._control_actual=lambda:True
        mt.paper.selectiv=True
        mt.paper.atomic_m32=True
        from pariuai import stop_m24
        stop_m24.migreaza(mt.store.conn)
        mt.store._stop_ev_ok=True
        mt.prices={"S000/USD:USD":100.}
        mt.last_bar_ts=None
        mt.markets=[dict(symbol="S000/USD:USD",levier_cunoscut=True,max_levier=3)]
        mt.tickers["S000/USD:USD"].update(bid_size=500.,ask_size=500.,funding_cunoscut=True)
        with patch.object(al,"ultimele_probe",return_value={1:{"validat":validat,"reconciliat":True}}):
            rezultat=mt.ruleaza()
        if et=="sub":
            ok(not mt.paper.positions and mt.alocare_m32["virtuale"]==1, "Semnalul fragil rămâne pentru studiu")
            continue
        sym="S000/USD:USD"
        riscat=mt.paper.positions[sym]["risk_usd"]
        ok(0 < riscat <= (3.60001 if validat else 1.20001), "Plafonul pe poziție se aplică după alocare")
        if validat:
            ok(1.79<riscat<=1.8 and mt.paper.positions[sym]["leverage"]==3,"Levier 3 numai după validare, cel mult 1,5 ori baza pe semnal")
        else:
            ok(mt.paper.positions[sym]["leverage"]==2 and riscat<=.6,"2× fără dovadă nu crește riscul")
        initial=mt.paper.positions[sym]["size"]
        mt.paper.reduce(sym,initial*.35,101.,"parțial",spread=.0002)
        mt.paper.close(sym,99.,"final",spread=.0002)
        rap=al.portofoliu(mt)
        t=rap["tranzactii"][0]
        ok(t["complet"] and t["partiale"]==1 and t["notional"]>10 and abs(rap["net"]-(float(mt.paper.cash)-10000))<1e-5, "Netul include prima taxă și reducerea")
        mt.store.conn.close()
    m = Motor("a", 120)
    st = m.ruleaza()
    ok(len(m.paper.positions) == 100 and st["afisaj"] == "100/100", f"120 de piețe fezabile: {st['afisaj']}, refuzuri {st['refuzuri']}")
    ok(len({pm.activ_economic(s) for s in m.paper.positions}) == 100, "100 de poziții principale distincte")
    risc = sum(p["risk_usd"] for p in m.paper.positions.values())
    ok(risc <= 0.012 * 10_000 + 1e-6, f"riscul simultan în bugetul de 1,2%: {risc:.2f} USD")
    with m.store._lock:
        ex = m.store.conn.execute("SELECT stare, COUNT(*) FROM m15_intentii GROUP BY stare").fetchall()
    ok(dict(ex).get("executat") == 100 and "rezervat" not in dict(ex), f"intenții reconciliate cu execuțiile: {ex}")
    # trei ieșiri pe stop -> completat la 100 în primul ciclu, fără reintrarea aceleiași predicții
    iesite = list(m.paper.positions)[:3]
    for s in iesite:
        p = m.paper.positions[s]
        m.coord.exclude_dupa_stop(s, p)
        m.paper.close(s, p["stop"], "stop-loss", spread=0.0002)
    st = m.ruleaza("iesire")
    ok(len(m.paper.positions) == 100 and not set(iesite) & set(m.paper.positions), f"după 3 stopuri: {st['afisaj']}, fără reintrare pe aceeași predicție")
    ok(st["deschise_acum"] == 3, "exact trei înlocuitori, fără rotație artificială")
    # evenimente duble: un al doilea apel în aceeași bară nu dublează nimic
    st2 = m.ruleaza("iesire")
    ok(len(m.paper.positions) == 100 and st2["deschise_acum"] == 0, "eveniment dublu: nicio poziție în plus, maximum 100")

    # [M16 §7] 100 de poziții, reducere parțială (rămân 100), apoi închidere (99) și completare (100)
    s_r = next(iter(m.paper.positions))
    pr = m.paper.positions[s_r]
    ok(m.paper.reduce(s_r, pr["size"] / 2, 100.0, "test", spread=0.0002) is not None and len(m.paper.positions) == 100,
       "reducerea parțială nu eliberează un loc: 100")
    m.coord.exclude_dupa_stop(s_r, pr)
    m.paper.close(s_r, 100.0, "închisă", spread=0.0002)
    ok(len(m.paper.positions) == 99, "după închidere: 99")
    m.ruleaza("iesire")
    ok(len(m.paper.positions) == 100, "completat imediat cu un înlocuitor fezabil: 100")

    # 3) 10, 7 și 0 piețe fezabile; revenirea lichidității
    for k in (10, 7, 0):
        mk = Motor(f"k{k}", k)
        st = mk.ruleaza()
        ok(len(mk.paper.positions) == k and st["deficit"] == 100 - k, f"{k} fezabile → {st['afisaj']}, deficit {st['deficit']}")
    mk.piete(12)
    st = mk.ruleaza()
    ok(len(mk.paper.positions) == 12, "lichiditatea revine: completat automat, nicio poziție inventată")

    # 4) estimări negative: sub 10 se deschide lotul minim de explorare („învățare impusă”); peste primii cinci
    mn = Motor("neg", 30, e_net=-18.0)
    st = mn.ruleaza()
    imp = [p for p in mn.paper.positions.values() if "învățare impusă" in p["why"]]
    ok(all(p["notional"] < 60 for p in imp), "„învățare impusă” = lotul minim viabil, nu un loc întreg")
    ok(len(imp) == 10, f"cu toate estimările negative: exact 10 loturi „învățare impusă”, apoi explorare în buget ({st['afisaj']})")
    ok(len(mn.paper.positions) > 5, "selecția trece dincolo de primii cinci")

    # 5) cădere între intenție și salvare: intenția rămasă „rezervat” e reconciliată la repornire, fără dublură
    mc = Motor("cadere", 5)
    with mc.store._lock:
        pm.migreaza(mc.store.conn)
        mc.store.conn.execute("INSERT INTO m15_intentii VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              ("S000/USD:USD:1797000000000:1", 1, "S000/USD:USD", 1797000000000, 1, 0.5, 1.2, 50.0, "avantaj", "rezervat", None, "x", "t"))
        mc.store.conn.commit()
    st = mc.ruleaza()
    cash1, poz1 = str(mc.paper.cash), sorted(mc.paper.positions)
    with mc.store._lock:
        rz = mc.store.conn.execute("SELECT stare FROM m15_intentii WHERE cheie = 'S000/USD:USD:1797000000000:1'").fetchone()[0]
    ok(rz == "esuat" and "S000/USD:USD" not in mc.paper.positions, "intenția întreruptă: reconciliată ca eșuată, cheia blochează dublura")
    import json as _j   # „repornire”: proiecția JSON a brokerului, regenerabilă, trebuie să fie identică
    stj = _j.loads(mc.paper.file.read_text(encoding="utf-8"))
    ok(sorted(stj["positions"]) == poz1 and stj["cash"] == cash1, "după repornire: sold și poziții identice cu cele dinainte")

    # 6) oprirea globală, lipsa prețului, modul real
    mo = Motor("stop", 20)
    mo.state["oprit_total"] = True
    st = mo.ruleaza()
    ok(len(mo.paper.positions) == 0 and "oprit" in st, "stop global: zero intrări noi")
    ml = Motor("fara_pret", 20)
    ml.piete(20, bilaterale=False)
    st = ml.ruleaza()
    ok(len(ml.paper.positions) == 0 and st["refuzuri"].get("fără cotație bilaterală (spreadul implicit nu e acceptat)") == 20,
       "fără bid / ask: zero intrări (spreadul implicit 0,0005 nu face o piață eligibilă)")
    mr = Motor("real", 20)
    mr.s["mod"] = "real"
    st = mr.ruleaza()
    ok(len(mr.paper.positions) == 0 and "oprit" in st, "modul real: coordonatorul nu completează nimic")

    # 7) prețul constant: 103 tranzacții a câte 0,5504 unități la 100, cost 0,18% -> −10,204416 USD
    mp = Motor("constant", 0)
    for i in range(103):
        s = f"C{i:03d}/USD:USD"
        mp.paper.mijloc_fn = None
        mp.paper._mijloc = lambda *_: None
        assert mp.paper.open(s, 1, 0.5504, 100.0, 98.0, 1, "test", 1.2, spread=0.0002)
        mp.paper.close(s, 100.0, "timp", spread=0.0002)
    ok(round(float(mp.paper.cash) - 10_000.0, 6) == -10.204416, f"preț constant: pierderea = costul complet {float(mp.paper.cash) - 10_000:.6f}")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
