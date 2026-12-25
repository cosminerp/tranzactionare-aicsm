"""Contul curajos, „Direcția” cap-coadă: un registru adevărat înregistrat (FET și MON, 04.11.2026) trece prin gazda întreagă, iar jucătorul își ia direcțiile dintr-un registru al Contului AI scris pentru test. Fără rețea."""
import json, math, random, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "tests")]
try:
    from flux_curajos import LIM, CeasFals, Flux, piete, reia
    from pariuai.curajos.proces import Proces
except ImportError as e:                                                # gazda nu e lângă noi
    print("sărit: lipsește gazda contului curajos", e); sys.exit(0)
from pariuai.cont_ai import date as DA  # noqa: E402
from pariuai.cont_ai.registru import Registru  # noqa: E402
from pariuai.curajos import convingere as C  # noqa: E402

FET, MON, ZI = "PF_FETUSD", "PF_MONUSD", 86_400_000
F = Flux(); d = Path(tempfile.mkdtemp()) / "date"; (d / "cont_ai").mkdir(parents=True); (d / "curajos").mkdir(); zi = F.t0 // ZI; Z = piete(F); pret = {p: next(x[5] for x in F.L if x[1] == 2 and x[2] == i) for i, p in enumerate(F.simboluri)}; r = random.Random(3)
with DA.deschide(d / "cont_ai" / "piete.db") as c, c:
    for p in F.simboluri:
        y = pret[p]
        for q in range(zi - 90, zi): y *= math.exp(r.gauss(0, .05)); c.execute("INSERT INTO bare VALUES (?,?,?,?,?,?,?)", (p, q, y, y, y, y, 1e7))
S = {"trend_btc_eth": "trend", "trend_saptamanal": "trend", "model2": "model", "model": "model"}; reg = Registru(d / "cont_ai" / "cont_ai.db")
def alege(la, semn): reg.scrie(la, [("decizie", {"zi": zi, "pret": pret, "m": {k: .1 for k in S}, "scala": {k: 0.0 for k in S}, "cap_ref": 1e4, "piete": {p: {"vol": .05, "volum": 5e6} for p in pret}, "eligibile": 2, "erori": {}, "lipsa": [], "regim": {}, "motive": {k: {} for k in S},
    "umbra": {k: {"u": ({FET: semn * .06 * 1e4 / pret[FET], MON: -semn * .06 * 1e4 / pret[MON]} if k in ("trend_saptamanal", "model2") else {}), "cost": {}, "transe": [], "lipsa": 0, "memorie": {}} for k in S}})])
reg.scrie(F.t0 - ZI, [("start", {"capital": 1e4, "amprenta": "x", "m": {k: 0.0 for k in S}, "surse": {k: {"familie": f, "parte": 1.0, "reducere": 1.0, "stare": "in_cont", "reguli": ""} for k, f in S.items()}})]); alege(F.t0 - 600_000, 1)
def gazda(ceas): return Proces(d / "curajos", date=d, piete=piete(F), ceas=ceas, lim=LIM, jucatori=("directie",), brate=False, prudent=False)
ceas = CeasFals(F.t0); P = gazda(ceas); j = P.casa.jucatori["directia"]; assert j.nume == "Direcția"
reia(P, F, ceas, pana_la=F.t0 + 25 * 60_000); K = P.casa.cont; are = lambda P: {p: x.cant * (P.piete[p].marcaj or x.mediu) for (q, p), x in P.casa.cont.poz.items() if q == "directia" and x.cant}; h = are(P)
# 1. în 25 de minute pozițiile sunt gata: FET LONG, MON SHORT, la mărimea cerută (treapta 3), cele mai multe umplute așteptând; nicio eroare
assert P.casa.indrazneala == 3 and not P.casa.opriti and not [e for e in P.erori if "irec" in e], list(P.erori)
D = j.detalii["usd"]; assert set(h) == {FET, MON} and h[FET] > 0 > h[MON] and all(abs(h[p] / D[p] - 1) < .15 for p in h), (h, D); assert sum(map(abs, h.values())) <= C.PLAFON_BRUT[3] * K.valoare * 1.02
T = [u for u in P.casa.ultimele if u["jucator"] == "directia"]; assert not [u for u in T if u["ce"] == "închide"] and len(T) <= 12, [(u["piata"], u["ce"], round(u["usd"])) for u in T]      # după ce a ajuns la țintă o ține: nu cumpără și nu vinde câțiva dolari la fiecare mișcare de preț
st = json.loads(json.dumps(__import__("pariuai.curajos.ecran", fromlist=["x"]).ecranul(P, ceas.t), default=str)); e = next(x for x in st["jucatori"] if x["id"] == "directia"); assert "poziții pe zile" in e["text"] and e["pornit"] and "votul_orar" in e and any(x["jucator"] == "directia" and x["de_ce"] and 40 < x["siguranta_pct"] < 60 and x["risc_pct"] > 0 for x in st["pozitii"]), e
# 2. gazda se oprește și pornește din nou: pozițiile rămân, nu se cumpără încă o dată; alegerea întoarsă din registru le întoarce și pe ele
n0 = K.nr; P.scrie(ceas.t); P.reg.inchide() if hasattr(P.reg, "inchide") else None; c2 = CeasFals(ceas.t); Q = gazda(c2); reia(Q, F, c2, de_la=ceas.t, pana_la=ceas.t + 4 * 60_000); h2 = are(Q); assert all(abs(h2[p] / h[p] - 1) < .12 for p in h), (h, h2)
alege(c2.t - 1_000, -1); reia(Q, F, c2, de_la=c2.t, pana_la=c2.t + 22 * 60_000); h3 = are(Q); assert h3[FET] < 0 < h3[MON] and not Q.casa.opriti, (h3, list(Q.erori))
print("OK contul curajos: direcția prin gazda întreagă")
