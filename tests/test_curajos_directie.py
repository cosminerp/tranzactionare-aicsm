"""Contul curajos, jucătorul „Direcția”: din registrul Contului AI (numai citit) la pozițiile mari. Lume falsă, fără rețea, fără ceasul calculatorului."""
import hashlib, importlib, json, math, random, sqlite3, sys, tempfile, types
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
try:
    importlib.import_module("pariuai.curajos.jucator")
except ImportError:                                                     # gazda (agentul CURAJOS) nu e încă lângă noi: interfața din contract
    @dataclass
    class Tinta:
        jucator: str; piata: str; usd: float; t_ms: int = 0; intrare: str = "imediat"; valabil_ms: int = 600_000; insista: bool = True; pret_max: float | None = None; prag_usd: float = 10.0
        siguranta_pct: float | None = None; risc_pct: float | None = None; levier: float | None = None; stop_pb: float | None = None; orizont_s: int | None = None; de_ce: str = ""
    class Jucator:
        def __init__(s, piete, dosar, config): s.piete, s.dosar, s.config, s.gazda = piete, dosar, config, None
    m_ = types.ModuleType("pariuai.curajos.jucator"); m_.Tinta, m_.Jucator = Tinta, Jucator; sys.modules["pariuai.curajos.jucator"] = m_
from pariuai.cont_ai import date as DA  # noqa: E402
from pariuai.cont_ai.registru import Registru  # noqa: E402
from pariuai.curajos import convingere as C, directie as D  # noqa: E402

PRAGURI = D.minim.MINIM, D.PRAG_USD
D.minim.MINIM, D.PRAG_USD = 1.0, 25.0      # aici se verifică semnalele, unul câte unul; pragul de 200 USD are proba lui, la capătul fișierului
PLAFON, D.RISC_POZITIE = D.RISC_POZITIE, 1.0      # la fel plafonul de risc pe poziție

aprox = lambda a, b, e=1e-6: abs(a - b) <= e
ZI, ORA, MIN = 86_400_000, 3_600_000, 60_000
Z0 = 20_830; T0 = Z0 * ZI + 30 * MIN

# ---------------------------------------------------------------- 1. funcțiile pure
m = {"PF_A": "Urcă: +5% în 4 săptămâni, +9% în 16; 4 din 4 ferestre spun LONG.", "PF_B": "Coboară: −3% în 4 săptămâni, −1% în 16; 3 din 4 ferestre spun SHORT."}; w = {"PF_A": .02, "PF_B": -.01}
x = D.tarii("trend_saptamanal", m, w, {}); assert x == {"PF_A": 1.0, "PF_B": .5}; y = D.dupa_tarie("trend_saptamanal", w, x); assert aprox(y["PF_A"], -y["PF_B"]) and aprox(y["PF_A"], .015)      # la trend tăria nu schimbă mărimea: un semnal 4 din 4 și unul 3 din 4 primesc la fel
mA = {"PF_A": "Locul 1 din 40 în clasamentul modelului: se mișcă 3,8% pe zi.", "PF_B": "Locul 8 din 40 în clasamentul modelului: se mișcă 6% pe zi."}; x = D.tarii("model", mA, w, {}); y = D.dupa_tarie("model", w, x); assert x["PF_A"] > 1 > x["PF_B"] and aprox(y["PF_A"], .02 * (1 + x["PF_A"]) / 2) and D.tarii("model", {}, w, {}) == {"PF_A": 1.0, "PF_B": 1.0}
x = D.tarii("model2", {}, {"PF_A": .02, "PF_B": -.01}, {"PF_A": .05, "PF_B": .05}); assert aprox(x["PF_A"], 4 / 3) and aprox(x["PF_B"], 2 / 3) and D.dupa_tarie("model2", w, x) == w      # modelul 2 o are deja în ponderi
import numpy as np  # noqa: E402
z = np.array([.02, -.02] * 30); assert aprox(D.riscul({"PF_A": 1.0}, {"PF_A": z}, {"PF_A": .02}), .02, 1e-9) and aprox(D.riscul({"PF_A": 1.0, "PF_B": -1.0}, {"PF_A": z}, {"PF_A": .02, "PF_B": .03}), .05, 1e-9) and D.riscul({}, {}, {}) == 0 and aprox(D.riscul({"PF_A": 1.0, "PF_B": -1.0}, {"PF_A": z, "PF_B": z}, {"PF_A": .02, "PF_B": .02}), math.sqrt(.2 * 2) * .02, 1e-9)      # LONG și SHORT pe același lucru se anulează, dar nu de tot
carti = {"trend_btc_eth": {"PF_A": .5}, "model2": {"PF_A": -.1, "PF_B": .3}}; ta = {"trend_btc_eth": {"PF_A": 1.0}, "model2": {"PF_A": .5, "PF_B": 1.5}}; rz = random.Random(4); zile = {p: np.array([rz.gauss(0, .03) for _ in range(60)]) for p in ("PF_A", "PF_B")}; vol = {"PF_A": .03, "PF_B": .03}; mare = {"PF_A": 1e12, "PF_B": 1e12}; mu = {"trend_btc_eth": .5, "model2": .5}
def T(ind, valoare=10_000, volum=mare, **k): return D.tinte(carti, ta, mu, zile, vol, volum, valoare, ind, **k)
for i in (1, 2, 3): assert aprox(T(i)["risc_zi"], .66 / math.sqrt(365) * C.KELLY[i], 1e-9) and T(i)["taiat_de"] is None      # oscilația pe zi e exact cea a treptei
assert aprox(T(3)["brut"], 2 * T(2)["brut"], 1e-6) and aprox(T(3, 5_000)["brut"], T(3)["brut"] / 2, 1e-6) and T(3)["usd"]["PF_A"] > 0 < T(3)["usd"]["PF_B"]
t = T(3, loc_usd=1_000); assert aprox(t["brut"], 1_000, 1e-6) and t["taiat_de"] == "levier"; linistit = {p: v / 50 for p, v in zile.items()}; t = D.tinte(carti, ta, mu, linistit, {p: .0006 for p in vol}, mare, 10_000, 3); assert aprox(t["brut"], 50_000, 1e-3) and t["taiat_de"] == "levier"      # piețe moarte: expunerea nu trece de 5 × contul
t = T(3, volum={"PF_A": 20_000, "PF_B": 1e12}); assert aprox(t["usd"]["PF_A"], 200) and t["lichiditate"] == ["PF_A"] and D.tinte({}, {}, {}, {}, {}, {}, 10_000, 3)["usd"] == {} and T(3, putere=0)["usd"] == {} and "PF_A" not in T(3, oprite={"PF_A"})["usd"]
M = D.mutari({"a": 1000, "b": 1000, "c": -500, "d": 20, "e": 300}, {"a": 800, "b": 1000, "c": 500, "f": 400, "g": 5, "h": 25}); assert M == {"c": -500, "e": 300, "f": 0.0, "g": 0.0, "h": 0.0}, M      # 800 față de 1.000 rămâne; ce s-a întors, ce e nou și ce nu mai e dorit se mută
assert D.mutari({"a": 1000, "b": 1000}, {"a": 800, "b": 800}) == {"a": 1000, "b": 1000} and D.mutari({"a": 1000, "b": 1000}, {"a": 1000, "b": 950}) == {}      # tot contul a rămas în urmă cu peste 10%: se readuce
assert aprox(D.soc_10_10({"a": 1000, "b": -1000}, {"a": .05, "b": .05}), -325 + 250) and D.soc_10_10({"a": 1000}, {"a": .5}) == -800 and D.soc_10_10({}, {}) == 0      # o zi ca 10.10.2025: LONG pierde 32,5% la o piață care se mișcă 5% pe zi, SHORT câștigă 25%
g, ab = D.siguranta_pozitiei(1, {"trend_btc_eth": .5, "trend_saptamanal": .1}, {}); assert aprox(g, .124) and .53 < C.siguranta(g, ab) < .56; g2, _ = D.siguranta_pozitiei(-1, {"trend_btc_eth": .5}, {}); assert aprox(g2, -.124)      # cele două trenduri nu se adună: spun același lucru


# ---------------------------------------------------------------- 2. lumea falsă
S = {"trend_btc_eth": "trend", "trend_saptamanal": "trend", "model2": "model", "model": "model", "finantare": "finantare"}
P = ["PF_XBTUSD", "PF_ETHUSD"] + [f"PF_M{i}USD" for i in range(10)]


class Poz:
    def __init__(s, cant, mediu): s.cant, s.mediu = cant, mediu


class Piata:
    def __init__(s, pret): s.marcaj, s.spread_pb = pret, 5.0
    mijloc = property(lambda s: s.marcaj)
    def marja(s, usd, general=False): return (.02, .01) if general else (.1, .05)


class Cont:
    def __init__(s, piete): s.piete, s.poz, s.baza, s.bani = piete, {}, 10_000.0, 0.0
    def net_jucator(s, j): return s.bani + sum(x.cant * s.piete[p].marcaj for (q, p), x in s.poz.items() if q == j)
    valoare, vechi = property(lambda s: s.baza + s.net_jucator("directia")), {}
    def net_total(s, j): return s.vechi.get(j, 0.0) + s.net_jucator(j)


class Gazda:
    def __init__(s, piete): s.cont, s.indrazneala, s.loc = Cont(piete), 3, {}
    def umple(s, tinte):
        for c in tinte:
            p = s.cont.piete[c.piata].marcaj; x = s.cont.poz.setdefault((c.jucator, c.piata), Poz(0.0, p)); n = c.usd / p; s.cont.bani -= (n - x.cant) * p; x.cant, x.mediu = n, p


class Lume:
    def __init__(s):
        s.d = Path(tempfile.mkdtemp()); (s.d / "cont_ai").mkdir(); (s.d / "curajos").mkdir(); s.piete = {p: Piata(100.0 * (i + 1)) for i, p in enumerate(P)}; s.reg = Registru(s.d / "cont_ai" / "cont_ai.db"); r = random.Random(2)
        with DA.deschide(s.d / "cont_ai" / "piete.db") as c, c:
            for p in P:
                y = 100.0
                for q in range(Z0 - 90, Z0 + 12): y *= math.exp(r.gauss(0, .04)); c.execute("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", (p, q, y, y, y, y, 1e8))
        s.reg.scrie(T0 - ORA, [("start", {"capital": 10_000.0, "amprenta": "x", "m": {k: 0.0 for k in S}, "surse": {k: {"familie": f, "parte": 1.0, "reducere": 1.0, "stare": "in_cont", "reguli": ""} for k, f in S.items()}})])
        s.g = Gazda(s.piete); s.j = s.jucator()

    def jucator(s): j = D.Directia(s.piete, s.d / "curajos", {"date": s.d}); j.gazda = s.g; return j

    def alege(s, zi, la, semn=1, fara=()):
        """O zi din registrul Contului AI, scrisă cu funcțiile lui"""
        pret = {p: x.marcaj for p, x in s.piete.items()}; W = {"trend_btc_eth": {"PF_XBTUSD": -.4 * semn, "PF_ETHUSD": -.2 * semn}, "trend_saptamanal": {p: (-1) ** i * .03 for i, p in enumerate(P[2:])}, "model2": {p: (-1) ** (i // 2) * .02 * (i + 1) for i, p in enumerate(P[2:])}, "model": {P[4]: .2, P[7]: -.2}, "finantare": {P[3]: .5}}
        mot = {"trend_btc_eth": {"PF_XBTUSD": "Coboară: −22% în 4 săptămâni, −39% în 16; 4 din 4 ferestre spun SHORT.", "PF_ETHUSD": "Coboară: −10% în 4 săptămâni, −36% în 16; 3 din 4 ferestre spun SHORT."}, "model": {P[4]: "Locul 2 din 40 în clasamentul modelului: se mișcă 4,0% pe zi.", P[7]: "Locul 39 din 40 în clasamentul modelului: se mișcă 4,0% pe zi."}}
        s.reg.scrie(la, [("decizie", {"zi": zi, "pret": pret, "m": {k: .1 for k in S}, "scala": {k: 0.0 for k in S}, "cap_ref": 10_000.0, "piete": {p: {"vol": .04, "volum": 1e8} for p in P}, "eligibile": 12, "erori": {}, "lipsa": [], "regim": {}, "motive": {k: mot.get(k, {}) for k in S},
                                      "umbra": {k: {"u": {p: v * 10_000 / pret[p] for p, v in w.items() if p not in fara}, "cost": {}, "transe": [], "lipsa": 0, "memorie": {}} for k, w in W.items()}})])

    def pas(s, t):
        """un minut al gazdei: umple pe loc ce se cere; întoarce numai mutările, iar cererile „ține așa cum e” le pune în s.tine"""
        L = s.j.la_minut(t); s.g.umple([c for c in L if c.prag_usd <= 10]); s.tine = [c for c in L if c.prag_usd > 10]; return [c for c in L if c.prag_usd <= 10]


amprenta = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()
# 3. fără Contul AI sau fără nicio alegere: nu ține nimic și o spune
L = Lume(); assert L.pas(T0) == [] and "Aștept prima alegere" in L.j.ecran()["text"] and L.j.cerere() is None; gol = D.Directia(L.piete, L.d / "curajos", {"date": L.d / "altundeva"}); gol.gazda = L.g; assert gol.la_minut(T0) == [] and "nu e pornit" in gol.ecran()["text"]
# 4. prima alegere: pozițiile intră cu ordine care așteaptă, la mărimea treptei 3; finanțarea nu intră; fiecare poartă siguranța adevărată, riscul, levierul și de ce
L.alege(Z0, T0 + MIN); f_ = L.d / "cont_ai" / "cont_ai.db"; inainte = amprenta(f_), sorted(x.name for x in f_.parent.iterdir()); q = L.pas(T0 + 2 * MIN); v = {c.piata: c for c in q}
assert set(v) == set(P) and any("Invers spune: Trend săptămânal" in c.de_ce and c.siguranta_pct < 50 for c in q) and all(c.intrare == "asteptare" and c.insista and c.stop_pb is None and c.jucator == "directia" for c in q) and v["PF_XBTUSD"].usd < 0 and "ferestre spun SHORT" in v["PF_XBTUSD"].de_ce and "Trend Bitcoin și Ethereum" in v["PF_XBTUSD"].de_ce
assert all(40 <= c.siguranta_pct <= 58 and 0 < c.risc_pct < 60 and 1 <= c.levier <= 10 for c in q), [(c.piata, c.siguranta_pct, c.risc_pct, c.levier) for c in q]; d = L.j.detalii; assert aprox(d["risc_zi"], .66 / math.sqrt(365), 1e-9) and d["taiat_de"] is None and aprox(sum(abs(c.usd) for c in q), d["brut"], 1); assert aprox(v["PF_XBTUSD"].risc_pct, abs(v["PF_XBTUSD"].usd) * 2 * .04 * 7 ** .5 / 100, .02)      # riscul = 2 abateri în 7 zile
assert (amprenta(f_), sorted(x.name for x in f_.parent.iterdir())) == inainte, "registrul Contului AI e numai citit: niciun octet schimbat, niciun fișier nou lângă el"
c = L.j.cerere(); assert aprox(c["pierdere_soc_usd"], max(-D.soc_10_10(d["usd"], {p: .04 for p in P}), 0), .01) and "10.10.2025" in L.j.ecran()["text"]; assert c["jucator"] == "directia" and aprox(c["brut_usd"], d["brut"], 1) and aprox(c["castig_zi_usd"], 10_000 * .66 ** 2 / 365, .1)      # Kelly întreg la putere 0,66: circa 12 USD pe zi așteptați la 10.000
Q = Lume(); Q.alege(Z0, T0 + MIN); (Q.d / "cont_ai" / "piete.db").unlink(); assert len(Q.pas(T0 + 2 * MIN)) >= 9 and not (Q.d / "cont_ai" / "piete.db").exists() and Q.j.detalii["brut"] < .6 * d["brut"]      # fără istoricul prețurilor pozițiile sunt mai mici, nu mai mari, iar fișierul lipsă nu e creat de noi
try:
    with D._ro(f_) as c_: c_.execute("CREATE TABLE strain (a)")
    raise SystemExit("registrul Contului AI s-a putut scrie")
except sqlite3.OperationalError as ex_: assert "readonly" in str(ex_)
Q = Lume(); Q.alege(Z0, T0 + MIN); blocat = sqlite3.connect(Q.d / "cont_ai" / "piete.db", isolation_level=None); blocat.execute("BEGIN EXCLUSIVE"); assert Q.pas(T0 + 2 * MIN) == [] and Q.j.eroare is None; blocat.execute("ROLLBACK"); blocat.close(); assert len(Q.pas(T0 + 3 * MIN)) == 12      # Contul AI tocmai scria în baza lui: se reia peste un minut
# 5. în aceeași oră nu mai face nimic; la minutul 20 al orei verifică și lasă în pace ce e în bandă
assert L.pas(T0 + 3 * MIN) == [] and len(L.tine) == 12 and all(c.prag_usd >= .29 * abs(c.usd) and aprox(c.usd, v[c.piata].usd, .01) and not c.insista for c in L.tine)      # pozițiile ajunse la țintă se țin: gazda nu le mai ajustează la fiecare mișcare de preț
assert [L.pas(T0 + k * MIN) + L.tine for k in (4, 10)] == [[], []] and L.pas(T0 + ORA) == [] and L.j.ora_facuta == (T0 + ORA) // ORA
W = Lume(); W.alege(Z0, T0 + MIN); W.j.la_minut(T0 + 2 * MIN); assert W.j.la_minut(T0 + 10 * MIN) == [] and len(W.j.in_lucru) == 12 and W.j.la_minut(T0 + 25 * MIN) == [] and not W.j.in_lucru      # o poziție care nu s-a umplut deloc în 20 de minute nu se „ține”; o reia verificarea orară
# 6. poziția cea mai mare merge 15% contra: contul scade, iar riscul se reface la mărimea contului de acum, la verificarea orară
g_ = max(v, key=lambda p: abs(v[p].usd)); L.piete[g_].marcaj *= 1 - .15 * math.copysign(1, v[g_].usd); pierdut = 10_000 - L.g.cont.valoare; assert pierdut > 200; q = L.pas(T0 + 2 * ORA); assert L.j.detalii["risc_zi"] * L.g.cont.valoare < .66 / math.sqrt(365) * 10_000 and abs(sum(abs(x.cant) * L.piete[p].marcaj for (_, p), x in L.g.cont.poz.items()) / L.j.detalii["brut"] - 1) < .31
# 7. treapta coboară de la 3 la 1: în minutul următor pozițiile se micșorează de patru ori; loc puțin de la gazdă: încape în el
L.g.indrazneala = 1; b3 = L.j.detalii["brut"]; q = L.pas(T0 + 2 * ORA + MIN); assert q and .2 < sum(abs(c.usd) for c in q) / b3 < .3 and L.j.ecran()["treapta"] == 1
L.g.indrazneala, L.g.loc = 3, {"directia": 4_000.0}; q = L.pas(T0 + 2 * ORA + 2 * MIN); assert aprox(L.j.detalii["brut"], 4_000, 1) and L.j.detalii["taiat_de"] == "levier" and L.j.cerere()["brut_usd"] > 10_000 and "plafonul contului" in L.j.ecran()["text"]; L.g.loc = {}
# 8. o alegere nouă în registru se simte în minutul următor: trendul s-a întors, deci BTC trece din SHORT în LONG; o piață scoasă de sursă se închide, cu motivul ei
L.pas(T0 + 3 * ORA); L.alege(Z0 + 1, T0 + 24 * ORA, semn=-1, fara=(P[9],)); q = {c.piata: c for c in L.pas(T0 + 24 * ORA + MIN)}; assert q["PF_XBTUSD"].usd > 0 and q[P[9]].usd == 0 and "nu o mai ține" in q[P[9]].de_ce
# 9. spread mare: nu se adaugă, numai se micșorează; piață anunțată pentru scoatere: se închide
L.piete[P[5]].spread_pb = 300.0; h = L.g.cont.poz[("directia", P[5])]; h.cant *= .5; L.g.cont.poz[("directia", P[6])].cant *= .5; q = {c.piata: c for c in L.pas(T0 + 25 * ORA)}; assert P[5] not in q and P[6] in q
(L.d / "cont_ai" / "contracte.json").write_text(json.dumps({P[8]: {"tradeable": False}}), encoding="utf-8"); q = {c.piata: c for c in L.pas(T0 + 26 * ORA)}; assert q[P[8]].usd == 0 and "scoatere" in q[P[8]].de_ce
# 10. repornire: starea trece prin JSON; prima verificare nu repetă ordinele deja umplute
st = json.loads(json.dumps(L.j.stare())); L.j = L.jucator(); L.j.reia(st); L.j.reia({}); q = L.pas(T0 + 26 * ORA + 5 * MIN); assert q == [], q
# 11. un rând pe care versiunea asta nu-l cunoaște: păstrează ce știa și o spune; registru vechi de peste 3 zile: iese din tot
L.reg.scrie(T0 + 27 * ORA, [("ceva_nou", {})]); q = L.pas(T0 + 28 * ORA); assert q == [] and "nu se poate citi" in L.j.ecran()["text"] and L.j.detalii["usd"]
q = L.pas(T0 + 24 * ORA + 73 * ORA); assert {c.piata for c in q if c.usd == 0} == {p for (_, p), x in L.g.cont.poz.items()} - {p for p in P if L.g.cont.poz[("directia", p)].cant == 0 and p not in {c.piata for c in q}} and all(c.usd == 0 and "nu mai sunt proaspete" in c.de_ce for c in q) and not any(x.cant for x in L.g.cont.poz.values()) and L.pas(T0 + 98 * ORA) == []

# ---------------------------------------------------------------- 12. ce am zis și ce a ieșit, după 7 zile; puterea se mută încet din zilele vii
L = Lume(); L.alege(Z0, T0 + MIN); L.pas(T0 + 2 * MIN); L.pas(T0 + 3 * MIN); assert len(L.j.zise) == 12
for z in range(1, 9):
    for p in P: L.piete[p].marcaj *= 1.01
    L.alege(Z0 + z, T0 + z * ZI); L.pas(T0 + z * ZI + MIN)
t = L.j.ecran()["siguranta_verificata"]; n = sum(x["n"] for x in t); assert n == 3 and L.j.cal.j["directia"]["tot"][0] < 6 and all(40 <= x["zis_pct"] <= 60 for x in t), t      # două zile de câte 12 poziții s-au împlinit; merg împreună și se repetă zilnic, deci pe ecran sunt circa 3 rezultate, nu 24
assert len(L.j.zile_mele) == 8 and .5 < L.j.putere < .8 and D.Directia(L.piete, L.d, {"date": L.d}).putere == .66
# 13. contul a renăscut: intră din nou, la mărimea contului nou
for x in L.g.cont.poz.values(): x.cant = 0.0
L.g.cont.bani = 0.0; L.j.viata_noua(T0 + 8 * ZI + 2 * MIN); q = L.pas(T0 + 8 * ZI + 3 * MIN); assert len(q) == 12

# ---------------------------------------------------------------- 14. votul orar: nu schimbă nicio poziție, numai se notează ce ar fi adus
def lume_vot(cu):
    L = Lume(); f = L.d / "memorie.db"
    if cu:
        with closing(sqlite3.connect(f)) as c, c: c.executescript("CREATE TABLE predictions (id INTEGER PRIMARY KEY, ts INTEGER, symbol TEXT, voice TEXT, horizon INTEGER, signal REAL, expected REAL, price REAL); CREATE INDEX ix ON predictions(ts);"); vot(L, T0, +1)
    L.alege(Z0, T0 + MIN); return L
def vot(L, t, semn):
    with closing(sqlite3.connect(L.d / "memorie.db")) as c, c: c.executemany("INSERT INTO predictions (ts, symbol, voice, horizon, signal) VALUES (?,?,?,6,?)", [(t, {"PF_XBTUSD": "BTC", "PF_ETHUSD": "ETH"}.get(p, p[3:-3]) + "/USD:USD", v, .2 * semn) for p in P for v in ("ansamblu", "trend")])
A, B = lume_vot(True), lume_vot(False); qa, qb = A.pas(T0 + 2 * MIN), B.pas(T0 + 2 * MIN); assert [(c.piata, round(c.usd, 6)) for c in qa] == [(c.piata, round(c.usd, 6)) for c in qb]; sh = sum(c.usd < 0 for c in qa); assert 0 < sh < 12 and sum(x["contra"] for x in A.j.vot_viu) == sh      # votul spune LONG: SHORT-urile ar fi așteptat
# BTC urcă 2% cât SHORT-ul lui ar fi așteptat; un LONG intrat pe loc scade 3%, dar nu e meritul votului, care era de acord cu el
A.piete["PF_XBTUSD"].marcaj *= 1.02; A.piete[next(c.piata for c in qa if c.usd > 0)].marcaj *= .97; vot(A, T0 + ORA, +1); A.pas(T0 + ORA + 4 * MIN); assert A.j.ecran()["votul_orar"]["intrari"] == 12 - sh and len(A.j.vot_viu) == sh; vot(A, T0 + 2 * ORA, -1); A.pas(T0 + 2 * ORA + 4 * MIN); e = A.j.ecran()["votul_orar"]
assert e["intrari"] == 12 and e["amanate"] == sh and e["zile"] == 1 and aprox(e["castig_pb_pe_intrare"], 200 / 12, .06) and len((A.d / "curajos" / "directie_votul.jsonl").read_text(encoding="utf-8").splitlines()) == 12, e      # SHORT pe BTC amânat două ore: vindea cu 2% mai sus
# nicio poziție de câțiva dolari (hotărârea proprietarului, 27.12.2026): cu pragul adevărat, suma fiecărei părți rămâne, dar stă în poziții de cel puțin 200 USD
D.minim.MINIM, D.PRAG_USD = PRAGURI; assert PRAGURI == (200.0, 100.0)
from pariuai import minim as MI  # noqa: E402
U = {f"L{i}": 90.0 + i for i in range(20)} | {f"S{i}": -100.0 - i for i in range(10)} | {"C1": 60.0, "C2": 70.0, "C3": 75.0, "mare": 3000.0}; W = MI.concentreaza(U, {}, grupa=lambda p: p[0] == "C")
lg, sh, co = [[u for p, u in W.items() if p[0] in q] for q in ("Lm", "S", "C")]; assert all(abs(u) >= 200 for u in W.values()) and abs(sum(lg) - sum(u for p, u in U.items() if p[0] in "Lm")) < 1 and abs(sum(sh) + 1045) < 1 and len(co) == 1 and abs(sum(co) - 205) < 1, W      # companiile își țin banii lor: 205 USD într-una singură, nu risipiți între monede
assert MI.concentreaza({"a": 50.0, "b": 20.0}, {}) == {} and MI.concentreaza({"a": 60.0}, {}) == {} and MI.concentreaza({}, {"a": 500.0}) == {}, "din sume prea mici nu se face o poziție: nici 60 USD nu se întind până la 200"
T0_ = {"a": 5.0, "b": 900.0, "c": -4.0, "d": 80.0}; H_ = {"a": 12.0, "c": 7.0, "d": 260.0, "e": 9.0}; W = MI.concentreaza(T0_, H_); assert W["a"] == 12.0 and "c" not in W and "e" not in W and "d" not in W and abs(W["b"] - 985) < 1e-6, W      # cea de 12 USD stă; ce s-a întors sau nu mai e dorit se închide; cea mare rămasă fără semnal destul de tare își dă banii
assert MI.concentreaza({"a": 140.0, "b": 150.0}, {"a": 200.0})["a"] == 290.0 and set(MI.concentreaza({"a": 140.0, "b": 150.0}, {})) == {"b"}, "o poziție ținută are întâietate la semnale aproape la fel"
assert MI.tinte({"a": 400.0, "b": 390.0}, {}, {"a": 1000.0, "b": 30.0}) == {"a": 430.0} and MI.tinte({"a": -400.0}, {}, {"a": 250.0}) == {"a": -250.0} and MI.tinte({"a": 400.0}, {"a": 20.0}, {"a": 50.0}) == {"a": 20.0}, "cât încape pe piață"
assert not MI.se_muta(300, 250) and MI.se_muta(400, 250) and MI.se_muta(0, 5) and MI.se_muta(-200, 200) and not MI.se_muta(0, 0) and not MI.se_muta(1200, 1000) and MI.se_muta(1251, 1000)
# părerea analistului: goală cât timp nu și-a trecut examenul; după aceea aceiași bani pe fiecare parte, altfel împărțiți
def cu_scor(scor=None):
    A = Lume(); A.alege(Z0, T0 + MIN)
    if scor: (A.d / "analist").mkdir(); (A.d / "analist" / "scoruri.json").write_text(json.dumps(scor), encoding="utf-8")
    return {c.piata: c.usd for c in A.pas(T0 + 2 * MIN) if c.usd}
ZA = (T0 + 2 * MIN) // 86_400_000; sc = {p: [i, -i] for i, p in enumerate(P)}; x, y, z = cu_scor(), cu_scor({"zi": ZA, "dovedit": False, "scor": sc}), cu_scor({"zi": ZA, "dovedit": True, "scor": sc})
suma = lambda q, s: sum(u for u in q.values() if u * s > 0); assert x == y != z and all(abs(u) >= 200 for u in (*x.values(), *z.values())) and all(abs(suma(x, s) - suma(z, s)) < .02 * abs(suma(x, s)) for s in (1, -1)), (x, z)
# nicio poziție nu riscă singură peste 3% din cont (31.12.2026)
assert PLAFON == 0.03
K = D.cu_plafon({"a": -3000.0, "b": 900.0, "c": 5000.0, "d": 260.0, "e": 12.0}, {"d": 500.0, "e": 12.0}, {"a": .064, "b": .02, "c": .3, "d": .5}, 10_000.0) if not setattr(D, "RISC_POZITIE", PLAFON) else None
r7 = 2 * 7 ** .5; assert aprox(K["a"], -300 / (r7 * .064), 1e-6) and K["b"] == 900 and "c" not in K and aprox(K["d"], 300 / (r7 * .5), 1e-6) and K["e"] == 12, K      # tăiată, neatinsă, sub 200 și neținută: nu se deschide; ținută: se micșorează; cea veche, mică, stă
def cu_risc(plafon):
    D.RISC_POZITIE = plafon; A = Lume(); A.alege(Z0, T0 + MIN); q = [c for c in A.pas(T0 + 2 * MIN) if c.usd]; return {c.piata: c.usd for c in q}, max(c.risc_pct for c in q), A.j.ecran()["text"]
f, rf, _t = cu_risc(1.0); g, rg, tx = cu_risc(PLAFON); assert rf > 3.05 >= rg > 2.5 and set(g) <= set(f) and all(abs(g[p]) <= abs(f[p]) + 1 and g[p] * f[p] > 0 for p in g) and sum(map(abs, g.values())) < sum(map(abs, f.values())), (rf, rg)      # riscul scris pe ecran e chiar cel plafonat; banii tăiați nu trec la altele
assert "Nicio poziție nu riscă singură peste 3% din cont" in tx, tx
# plafonul nu așteaptă banda: o poziție ținută se taie de cum trece cu o zecime peste el, oricât de puțin ar fi de tăiat; sub atât stă pe loc. Riscul scris e cel de acum, nu cel de la cerere
for ori, taie in ((1.06, False), (1.2, True)):
    A = Lume(); A.alege(Z0, T0 + MIN); A.pas(T0 + 2 * MIN); r = {p: A.j.risc_acum(p, u) for p, u in A.j._tinut().items()}; p0 = max(r, key=r.get); assert 2.9 < r[p0] < 3.05, r
    A.g.cont.poz[("directia", p0)].cant *= ori; r1 = A.j.risc_acum(p0, A.j._tinut()[p0]); assert aprox(r1, r[p0] * ori, .15); c = {x.piata: x for x in A.pas(T0 + ORA)}
    assert (p0 in c) == taie and max(A.j.risc_acum(p, u) for p, u in A.j._tinut().items()) < 3.31, (ori, p0, c.keys())
assert A.j.risc_acum("PF_NIMICUSD", 500.0) is None
# Strategul: ele la 0,896 din mărimea lor, el la mărimea lui, o singură poziție pe piață; fără părerea lui de azi, totul e ca înainte
from pariuai import strateg as ST  # noqa: E402
D.RISC_POZITIE, D.minim.MINIM, D.PRAG_USD = 99.0, 1.0, 1.0
def cu_strategul(w, zi=None):
    A = Lume(); A.alege(Z0, T0 + MIN)
    if w: (A.d / "curajos" / "strateg.json").write_text(json.dumps({"versiune": 1, "zi": Z0 if zi is None else zi, "cate": 100, "piete": {p: {"w": x, "relativ": x, "liber": 0.0, "loc": i + 1, "vol": .05, "volum": 5e8} for i, (p, x) in enumerate({**{f"PF_ALTA{i}USD": .01 for i in range(40)}, **w}.items())}}), encoding="utf-8"); A.j.strateg.P = A.j.strateg._citeste(); assert A.j.strateg.P
    q = {c.piata: c for c in A.pas(T0 + 2 * MIN) if c.usd}; return A, q
wS = {p: (-1) ** i * (12 + 2 * i) for i, p in enumerate(P[:9])}; A0, q0 = cu_strategul(None); A1, q1 = cu_strategul(wS); v = A1.j.gazda.cont.valoare; ro = C.oscilatie_zi(A1.j.putere, int(A1.j.gazda.indrazneala)); asteptat = {p: ST.DIRECTIA_ORI * A0.j.detalii["usd"].get(p, 0.0) + ST.STRATEG_ORI * ro * v * wS.get(p, 0.0) for p in set(A0.j.detalii["usd"]) | set(wS)}; D1 = A1.j.detalii
assert set(D1["usd"]) == {p for p, u in asteptat.items() if abs(u) >= 1} and all(aprox(D1["usd"][p], asteptat[p], .02) for p in D1["usd"]), (D1["usd"], asteptat); assert not any("ALTA" in p for p in D1["usd"]) and aprox(D1["brut"], sum(map(abs, D1["usd"].values())), 1e-6) and D1["risc_zi"] > 0
p1 = next(p for p in P[:9] if A0.j.detalii["usd"].get(p) and wS[p] * D1["usd"][p] > 0 and abs(D1["surse"][p]["strateg"]) > .3 * sum(map(abs, D1["surse"][p].values()))); assert "Strategul: Locul" in q1[p1].de_ce and "după cât ar ține rețeaua" in q1[p1].de_ce and 40 <= q1[p1].siguranta_pct <= 60, q1[p1].de_ce
e0, e1 = A0.j.ecran(), A1.j.ecran(); assert "cele două modele și după Strateg" in e1["text"] and {k: e1["strateg"][k] for k in ("lucreaza", "ziua", "piete", "eroare", "hartie")} == {"lucreaza": True, "ziua": Z0, "piete": 9, "eroare": None, "hartie": {"zile": 0, "usd": 0}} and len(e1["strateg"]["primele"]) == 6 and all(x["usd"] > 0 and (x["sens"] == "LONG") == (wS[x["piata"]] > 0) for x in e1["strateg"]["primele"]) and [x["usd"] for x in e1["strateg"]["primele"]] == sorted((x["usd"] for x in e1["strateg"]["primele"]), reverse=True) and aprox(e1["strateg"]["usd"], sum(ST.STRATEG_ORI * ro * v * abs(x) for x in wS.values()), 2) and "Strateg" not in e0["text"] and e0["strateg"]["lucreaza"] is False and json.dumps(e1, allow_nan=False)
A2, q2 = cu_strategul(wS, Z0 - 3); assert {p: c.usd for p, c in q2.items()} == {p: c.usd for p, c in q0.items()} and A2.j.ecran()["strateg"]["lucreaza"] is False      # o părere de acum trei zile nu mai contează: Direcția lucrează întreagă
x = D.alatura({"usd": {"a": 100.0, "b": -50.0}, "risc_zi": .01, "brut": 150.0, "taiat_de": None, "lichiditate": ["b"], "surse": {"a": {"model": .02, "model2": -.01}, "b": {"model": -.01}}}, {"a": 1.0, "c": 2.0}, .02, 10_000.0, {"a": 1e6, "b": 1e6, "c": 2_000.0}, {}, {}); assert aprox(x["usd"]["a"], ST.DIRECTIA_ORI * 100 + ST.STRATEG_ORI * 200, 1e-9) and aprox(x["usd"]["b"], -ST.DIRECTIA_ORI * 50, 1e-9) and x["usd"]["c"] == 20.0 and x["lichiditate"] == ["b", "c"] and aprox(sum(x["surse"]["a"].values()), x["usd"]["a"], 1e-9) and x["surse"]["a"]["model"] > 0 > x["surse"]["a"]["model2"], x
x = D.alatura({"usd": {"a": 100.0}, "risc_zi": .01, "brut": 100.0, "taiat_de": None, "lichiditate": [], "surse": {"a": {"model": .02}}}, {"a": 900.0}, .02, 10_000.0, {"a": 1e9}, {}, {}, 5.0); assert aprox(x["brut"], 50_000.0, 1e-6) and x["taiat_de"] == "levier"      # plafonul contului rămâne
D.minim.MINIM, D.PRAG_USD = PRAGURI; D.RISC_POZITIE = PLAFON
print("OK contul curajos: direcția")
