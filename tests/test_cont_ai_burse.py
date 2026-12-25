"""Contul AI, exercițiul „două burse” (Kraken și OKX Europe) și citirea plasei adânci: banii separați pe burse, marja la fiecare oră, plățile OKX, împărțirea făcută la ore diferite, ieșirea la 8 săptămâni pe minus. Lume falsă, fără rețea."""
import hashlib, json, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai import alaturi as A, burse as B, evenimente as V, surse  # noqa: E402
from pariuai.cont_ai.cont import Cont  # noqa: E402

ZI, ORA, aprox, ID = 86_400, 3_600, lambda a, b, e=1e-6: abs(a - b) <= e, "doua_burse"; Z0 = 20_776      # 19.11.2026
# 1. modulul autorului e neschimbat și înghețat; exercițiul nu poate intra în cont; tickerul ia numai contractele europene
assert hashlib.sha256((M.DOSAR / "perechi" / "doua_burse_modul.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == "274563da862e9d57caf3b8f6a51e8593db5049fa6d7614fc4b63f91f7c403b01" and {"perechi/doua_burse_modul.py", "burse.py"} <= set(M.INGHETATE)
d = Path(tempfile.mkdtemp()); (d / "surse.json").write_text(json.dumps({ID: "in_cont"}), encoding="utf-8"); S = surse.descriere(d); assert S[ID]["stare"] == "in_exercitiu" and S["formator"]["nume"] == "Plasa adâncă" and S["formator"]["stare"] == "in_exercitiu"
t = B.din_tickere([{"instId": "BTC-USD_UM_XPERP-310404", "bidPx": "100", "askPx": "100.1", "last": "100", "open24h": "80", "volCcy24h": "5"}, {"instId": "BTC-USDT-SWAP", "bidPx": "1", "askPx": "2"}, {"instId": "ETH-USD_UM_XPERP-310404", "bidPx": "", "askPx": "2"}, {"instId": "BTC-USD-270326", "bidPx": "1", "askPx": "2"}], 7.0)
assert set(t) == {"OX_BTC"} and t["OX_BTC"]["volum24"] == 500 and t["OX_BTC"]["zi_pct"] == 25 and t["OX_BTC"]["ts"] == 7


class Lume:
    def __init__(s, zi=Z0):
        s.d, s.t, s.rata, s.pornite, s.jurnal, s.raspuns, s.oprite, s.lista, s.plati = Path(tempfile.mkdtemp()), zi * ZI + 60.0, {}, [], [], None, set(), {}, {}
        s.pret = {"PF_XBTUSD": 90_000.0, "PF_ETHUSD": 3_000.0, "PF_SOLUSD": 200.0, "PF_NVDAXUSD": 180.0, "PF_SNDKUSD": 768.0, **{f"PF_S{i}USD": 10.0 for i in range(9)}}; s.okx = {"OX_BTC": 90_000.0, "OX_ETH": 3_000.0, "OX_SOL": 200.0, "OX_NVDA": 180.0, "OX_SNDK": 768.0}; s.porneste()

    def porneste(s): s.s = M.Serviciu(s.d, setari=dict, cotatii=s.cotatii, porneste=s.copil, rate_istorice=lambda x: {}, ceas=lambda: s.t, jurnal=s.jurnal.append, dormi=lambda x: None, cotatii_alaturi=lambda: {x: s.cot(p, rata=None, oprita=x in s.oprite) for x, p in s.okx.items()})

    def cot(s, p, **k): return {"bid": p * .9998, "ask": p * 1.0002, "bid_n": 1e9, "ask_n": 1e9, "ultim": p, "ts_tranzactie": None, "ts": s.t, "rata": 0.0, "zi_pct": 1.0, "volum24": 1e8, "oprita": False, **k}

    def cotatii(s): return {x: s.cot(p, rata=s.rata.get(x, 0.0), oprita=x in s.oprite) for x, p in s.pret.items()}, s.t

    def copil(s, dosar, a, ce="calcul"):
        s.pornite.append((ce, s.t, a)); lume = s

        class C:
            n = 0
            def stare(c, la):
                c.n += 1
                if c.n < 2: return None
                if ce == "alaturi":
                    if a["actiuni"]: (lume.s.dosar / V.PUBLICA).write_text(json.dumps({k: {"la": lume.t, **lume.lista[k]} for k in a["actiuni"] if k in lume.lista}), encoding="utf-8")
                    return 0, {"zi": a["zi"], "surse": {ID: {**lume.raspuns(a[ID]), "harta": a[ID]["harta"], "plati_okx": lume.plati}} if ID in a and lume.raspuns else {}, "lipsa": {}}
                return 0, {"zi": a["zi"], "surse": {k: {"fel": "pastreaza"} for k in a["carti"]}, "m": a["m"], "piete": {}, "contracte": {x: {} for x in lume.pret}, "regim": {}, "lipsa": [], "eligibile": 5}
            def opreste(c): pass
        return C()

    def mergi(s, pana):
        while s.t < pana: s.t += min(s.s.pas(), max(pana - s.t, 1e-3))

    b = property(lambda s: s.s.cont.umbra[ID])
    randuri = property(lambda s: s.s.reg.citeste())
    ev = property(lambda s: [x[3] for x in s.randuri if x[2] == "eveniment"])
    fisa = property(lambda s: {q["id"]: q for q in M.raspuns(s.d)["surse"]}[ID])


def tine(**w):
    """Răspunsul modulului: perechile cu semnul și mărimea date (plus = LONG Kraken), restul se închid"""
    def f(a): return {"perechi": {n: {"kraken": a["deschise"].get(n) or x, "okx": -x, "actiune": "ține" if a["deschise"].get(n) else "deschide", "diferenta_14z_an": .121 * (1 if x > 0 else -1)} for n, x in w.items()}, "inchide": {n: "diferența medie pe 14 zile s-a întors" for n in a["deschise"] if n not in w}, "oprit": False, "capital_folosit": 0.0}
    return f


# 2. deschiderea: banii de marjă ajung la OKX, unități egale cu semne opuse, cost imediat pe amândouă laturile; contul nu o vede
L = Lume(); L.raspuns = tine(SOL=.04, NVDA=-.04); L.mergi(Z0 * ZI + 42 * 60); c, b = L.s.cont, L.b; assert [x[0] for x in L.pornite] == ["calcul", "alaturi"] and set(b["u"]) == {"PF_SOLUSD", "OX_SOL", "PF_NVDAXUSD", "OX_NVDA"} and b["u"]["PF_SOLUSD"] == -b["u"]["OX_SOL"] == 2.0 and b["u"]["PF_NVDAXUSD"] == -b["u"]["OX_NVDA"] < 0
a = L.pornite[1][2][ID]; assert set(a["harta"]) == {"BTC", "ETH", "SOL", "NVDA", "SNDK"} and a["harta"]["NVDA"] == "PF_NVDAXUSD" and a["volum24"]["SOL"] == 1e8 and all(a["executabil"].values()) and aprox(a["spread_okx_pb"]["SOL"], 4) and L.pornite[1][2]["piete"].endswith("piete.db") and L.pornite[1][2]["actiuni"] == []
assert [x[3] for x in L.randuri if x[2] == "mutare"] == [{"sursa": ID, "din": "kraken", "in": "okx", "suma": 1250.0}] and aprox(b["cost"], 4 * 400 * (5 + 2 + 1) / 1e4, .01) and aprox(sum(b["burse"].values()), b["num"]) and not c.poz and ID not in c.scala
m = B.marje(c.pe_burse(ID)); assert aprox(m["kraken"][0], 1250 - b["cost"] / 2, .01) and aprox(m["okx"][0], 1250 - b["cost"] / 2, .01) and aprox(m["okx"][1], 800, .01); x = L.fisa["exercitiu"]; assert [(q["piata"], q["sens"], q["diferenta_an_pct"]) for q in x["perechi"]] == [("NVDA", "SHORT Kraken, LONG OKX", 12.1), ("SOL", "LONG Kraken, SHORT OKX", 12.1)] and [(q["id"], q["marja_pct"]) for q in x["burse"]] == [("kraken", 156.2), ("okx", 156.2)] and x["capital_folosit_pct"] == 6.4 and {q["bursa"] for q in x["pozitii"]} == {"Kraken", "OKX"} and "LONG la Kraken și SHORT la OKX" in x["perechi"][1]["motiv"] and L.fisa["verdict_la"] == "2027-02-18"
U = Lume(); U.okx["OX_ETH"], U.okx["OX_NVDA"] = 30_000.0, 184.0; q = B.intrare(None, {**U.cotatii()[0], **{s: U.cot(p) for s, p in U.okx.items()}}, U.t)["executabil"]; assert q["SOL"] and q["NVDA"] and not q["ETH"], "unități diferite (de 10 ori) nu se deschid; 2,2% distanță da"
# 3. finanțarea: Kraken pe oră; OKX din plățile publicate, numai cele de după deschidere, o singură dată
L.rata = {"PF_SOLUSD": -.01}; L.mergi(Z0 * ZI + 10 * ORA); assert b["fin"] > .1 and aprox(b["burse"]["okx"] - 1250, b["poz"]["OX_SOL"]["mediu"] * 2 - 400 - b["cost"] / 2 + 400 - 400, .02); L.rata = {}; L.mergi(Z0 * ZI + 11 * ORA); f0 = b["fin"]
L.plati = {"SOL": [[(Z0 * ZI) * 1000, .5], [(Z0 * ZI + 8 * ORA) * 1000, .001], [(Z0 * ZI + 16 * ORA) * 1000, .002]], "NVDA": [[(Z0 * ZI + 8 * ORA) * 1000, .003]]}; L.mergi((Z0 + 1) * ZI + ORA); assert aprox(b["fin"] - f0, 2 * .003 * 200 - 400 * .003, .01) and [(x[3]["sim"], x[3]["n"]) for x in L.randuri if x[2] == "plata"] == [("OX_SOL", 2), ("OX_NVDA", 1)]; f0 = b["fin"]; L.mergi((Z0 + 2) * ZI + ORA); assert b["fin"] == f0
# 4. prețurile celor două burse stau departe o zi: modulul află; marja sub 20% se egalează la oră; sub 5% exercițiul închide tot și iese definitiv
L.okx["OX_SOL"] = 210.0; L.mergi((Z0 + 3) * ZI + 2 * ORA); a = [x for x in L.pornite if x[0] == "alaturi"][-1][2][ID]; assert a["pret_departat"] == {"SOL": False}; L.mergi((Z0 + 4) * ZI + ORA); assert [x for x in L.pornite if x[0] == "alaturi"][-1][2][ID]["pret_departat"] == {"SOL": True} and aprox(a["deschise"]["SOL"], .04, 1e-6) and a["deschise"]["NVDA"] < 0; L.okx["OX_SOL"] = 200.0
G = Lume(); G.raspuns = tine(BTC=.25); G.mergi(Z0 * ZI + ORA); c, b = G.s.cont, G.b; v0 = c.valoare_umbra(ID); G.pret["PF_XBTUSD"] *= 1.32; G.okx["OX_BTC"] *= 1.32; G.mergi(Z0 * ZI + 3 * ORA); q = [x[3] for x in G.randuri if x[2] == "mutare"]; m = B.marje(c.pe_burse(ID)); assert len(q) == 2 and q[1]["din"] == "kraken" and q[1]["in"] == "okx" and aprox(q[1]["suma"], 800, 3) and aprox(m["kraken"][0], m["okx"][0], .02) and aprox(c.valoare_umbra(ID), v0, .05) and aprox(sum(b["burse"].values()), b["num"], 1e-6)
G.pret["PF_XBTUSD"] *= 1.6; G.okx["OX_BTC"] *= 1.6; G.mergi(Z0 * ZI + 5 * ORA); assert not b["poz"] and "bursa ar lichida pozițiile" in b["memorie"]["iesit"] and "de la OKX" in b["memorie"]["iesit"] and G.fisa["verdict"].startswith("A ieșit singură: marja") and any("a ieșit" in j for j in G.jurnal) and b["inchise"]; n = len(G.pornite); G.mergi((Z0 + 2) * ZI); assert not b["poz"] and all(ID not in x[2] for x in G.pornite[n:]) and Cont(G.randuri).umbra[ID] == b; c.verifica()
# 5. împărțirea SNDK la orele ei: OKX la 03:00 (732 la 91,5), Kraken la 13:00 (repornit la 88); perechea stă la ultimul preț sigur până au trecut amândouă; dividendul îl plătește numai SHORT-ul Kraken
H = Lume(); H.raspuns = tine(SNDK=-.05); H.mergi((Z0 + 1) * ZI + ORA); c, b = H.s.cont, H.b; v0, u0 = c.valoare_umbra(ID), dict(b["u"]); H.oprite = {"PF_SNDKUSD"}; H.okx["OX_SNDK"] = 91.5; H.lista = {"SNDK": {"inchidere": 90.0, "impartiri": [["2026-11-20", 8.0]], "dividende": []}}
H.mergi((Z0 + 1) * ZI + 12.9 * ORA); assert b["u"]["OX_SNDK"] == u0["OX_SNDK"] * 8 and b["u"]["PF_SNDKUSD"] == u0["PF_SNDKUSD"] and aprox(c.valoare_umbra(ID), v0, .05); H.oprite = set(); H.pret["PF_SNDKUSD"], H.okx["OX_SNDK"] = 88.0, 88.2; H.mergi((Z0 + 1) * ZI + 14 * ORA); assert b["u"]["PF_SNDKUSD"] == -b["u"]["OX_SNDK"] == u0["PF_SNDKUSD"] * 8 and aprox(c.valoare_umbra(ID) - v0, u0["OX_SNDK"] * 8 * .2, .05)
H.lista["SNDK"]["dividende"] = [["2026-11-21", .5]]; H.lista["SNDK"]["impartiri"] = []; H.mergi((Z0 + 3) * ZI + ORA); e = [x for x in H.ev if x["fel"] == "dividend"]; assert [x["sim"] for x in e] == ["PF_SNDKUSD"] and aprox(b["div"], b["u"]["PF_SNDKUSD"] * .5) and b["div"] < 0
# 6. regula de ieșire: netul pe 8 săptămâni sub zero, numai dacă a avut poziții în cele mai multe zile
b = H.b; b["zile"] = [[Z0 - 60 + i, 5.0] for i in range(64)]; b["exp"] = [[Z0 - 60 + i, .1] for i in range(64)]; assert "8 săptămâni e −" in H.s._de_iesit(ID, Z0 + 3); b["exp"] = [[z, .1 if i > 30 else 0.0] for i, (z, _) in enumerate(b["exp"])]; assert H.s._de_iesit(ID, Z0 + 3) is None; b["exp"] = [[Z0 - 60 + i, .1] for i in range(64)]; b["zile"] = [[Z0 - 60 + i, -99.0] for i in range(64)]; assert H.s._de_iesit(ID, Z0 + 3) is None; b["zile"] = b["zile"][-20:]; assert H.s._de_iesit(ID, Z0 + 3) is None
# 7. ratele Kraken se notează din oră în oră; istoricul public se cere numai când lipsesc zile; o bază ocupată nu oprește contul
D = Path(tempfile.mkdtemp()); zi = V.ziua("2026-12-01"); cer = []
def http(cale): cer.append(cale); return {"rates": [{"timestamp": time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime((zi - 20) * ZI + h * ORA)), "fundingRate": 1.0, "relativeFundingRate": .5 / 8760} for h in range(20 * 24)]}
for h in range((zi - 14) * 24, zi * 24): A.noteaza_rate(D / "a.db", h, {"PF_SOLUSD": .001, **({"PF_ETHUSD": .002} if h % 24 < 12 else {})})
with A.deschide(D / "a.db") as k:
    assert A.finantare_zile(k, ["PF_SOLUSD"], zi, 14, 1e12, http, lambda x: None, lambda: 0) == {} and not cer and aprox(k.execute("SELECT rel FROM fin_zi WHERE sim = 'PF_SOLUSD' AND zi = ?", (zi - 3,)).fetchone()[0], .024); A.finantare_zile(k, ["PF_ETHUSD"], zi, 14, 1e12, http, lambda x: None, lambda: 0); A.finantare_zile(k, ["PF_ETHUSD"], zi, 30, 1e12, http, lambda x: None, lambda: 0); assert len(cer) == 1 and k.execute("SELECT COUNT(*) FROM fin_zi WHERE sim = 'PF_ETHUSD'").fetchone()[0] == 20, "zilele dinainte de listare nu se cer la nesfârșit"
assert (L.s.dosar / "alaturi.db").exists()
with A.deschide(L.s.dosar / "alaturi.db") as k: assert k.execute("SELECT COUNT(DISTINCT ora) FROM fin_ora WHERE sim = 'PF_SOLUSD'").fetchone()[0] > 90
# 8. procesul alăturat, cap la cap, cu răspunsuri publice false: aceleași perechi ca modulul autorului chemat direct; dividendul mare și lipsa listei opresc numai acțiunile
import pandas as pd  # noqa: E402
from pariuai.cont_ai import date as DT  # noqa: E402
from pariuai.cont_ai.perechi import doua_burse_modul as MB  # noqa: E402
N = {"SOL": "PF_SOLUSD", "ETH": "PF_ETHUSD", "NVDA": "PF_NVDAXUSD", "EWY": "PF_EWYUSD", "XAU": "PF_XAUUSD", "DOT": "PF_DOTUSD"}; FK = {"SOL": -.02, "ETH": .05, "NVDA": .20, "EWY": .30, "XAU": .10, "DOT": .0}; FO = {"SOL": .11, "ETH": .06, "NVDA": .02, "EWY": .01, "XAU": .30, "DOT": .2}; inv = {p: n for n, p in N.items()}; D = Path(tempfile.mkdtemp()); cer = []
with DT.deschide(D / "piete.db") as k, k: k.executemany("INSERT INTO bare VALUES (?,?,1,1,1,1,?)", [(p, z, 3e5) for p in ("PF_SOLUSD", "PF_ETHUSD", "PF_DOTUSD") for z in range(zi - 60, zi)])
def kraken(cale): cer.append(cale); a, z = int(cale.split("from=")[1].split("&")[0]) // ZI, int(cale.split("to=")[1]) // ZI; return {"candles": [{"time": d_ * ZI * 1000, "open": 10, "high": 11, "low": 9, "close": 10, "volume": 3e4} for d_ in range(max(a, zi - 60), z)]}
def http2(cale): p = cale.split("symbol=")[1]; return {"rates": [{"timestamp": time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime((zi - 20) * ZI + h * ORA)), "fundingRate": 1.0, "relativeFundingRate": FK[inv[p]] / 8760} for h in range(20 * 24)]}
def okx(cale):
    cer.append(cale)
    if cale.startswith("public/instruments"): return [{"ctValCcy": n, "instId": f"{n}-USD_UM_XPERP-310404", "ruleType": "xperp", "state": "live", "listTime": str((zi - (5 if n == "DOT" else 90)) * ZI * 1000)} for n in N]
    n = cale.split("instId=")[1].split("-")[0]
    if cale.startswith("market/candles"): return [[str((zi - i) * ZI * 1000), "1", "1", "1", "1", "1", "1", "400000", "1"] for i in range(40)]
    return [{"fundingTime": str((zi * ZI - i * 8 * ORA) * 1000), "realizedRate": str(FO[n] / 365 / 3)} for i in range(60)]
yahoo = lambda s: [("2025-12-04", 100.0, 0.0, 0.0), ("2025-12-05", 98.0, 2.2, 0.0), ("2026-11-30", 100.0, 0.0, 0.0)] if s == "EWY" else [("2026-11-30", 100.0, 0.0, 0.0)]
x = {"deschise": {"ETH": -.03, "SOL": .035}, "oprit": False, "spread_kraken_pb": {n: 4.0 for n in N}, "spread_okx_pb": {n: 4.0 for n in N}, "volum24": {n: 1e6 for n in N}, "executabil": {n: True for n in N}, "pret_departat": {}, "harta": N}; ar = {"zi": zi, "amprenta": M.amprenta(), "dosar": str(D), "db": str(D / "a.db"), "piete": str(D / "piete.db"), "pana_la": 1e12, "actiuni": [], ID: x}
r = A.lucreaza(ar, http=http2, kraken=kraken, yahoo=yahoo, okx=okx, dormi=lambda q: None, ceas=lambda: 1.0 * zi * ZI); y = r["surse"][ID]; assert "eroare" not in y, y; assert {n: (q["actiune"], q["kraken"] > 0) for n, q in y["perechi"].items()} == {"SOL": ("ține", True), "NVDA": ("deschide", False), "XAU": ("deschide", True)} and "anul trecut a plătit" in y["nu_se_deschid"]["EWY"] and set(y["inchide"]) == {"ETH"} and len(y["plati_okx"]["ETH"]) == 15 and "DOT" not in y["perechi"], y
z = pd.Timestamp("2026-12-01"); idx = pd.date_range(z - pd.Timedelta(days=31), periods=31); tab = lambda F: pd.DataFrame({n: [F[n]] * 31 for n in N}, index=idx); q = MB.tinte({"fin_kraken": tab({n: v / 365 for n, v in FK.items()}), "fin_okx": tab({n: v / 365 for n, v in FO.items()}), "volum_kraken_usd": tab(dict.fromkeys(N, 3e5)), "volum_okx_usd": tab(dict.fromkeys(N, 4e5)), "zile_listate": {n: 5 if n == "DOT" else 60 for n in N}, **{k: x[k] for k in ("spread_kraken_pb", "spread_okx_pb", "deschise", "oprit")}}, z)
assert set(q["perechi"]) == set(y["perechi"]) | {"EWY"} and all(aprox(q["perechi"][n]["kraken"], y["perechi"][n]["kraken"]) and aprox(q["perechi"][n]["diferenta_14z_an"], y["perechi"][n]["diferenta_14z_an"], 1e-9) for n in y["perechi"]) and q["inchide"] == y["inchide"] and not any("PF_SOLUSD" in s for s in cer), "volumele pe care le are deja contul nu se cer din nou"
r = A.lucreaza({**ar, "pana_la": 0, "actiuni": []}, http=http2, kraken=kraken, yahoo=yahoo, okx=okx, dormi=lambda q: None, ceas=lambda: 1.0); assert "se continuă mâine" in r["surse"][ID]["eroare"]
# 9. plasa adâncă: numai citită, o valoare pe zi în registru; un fișier vechi sau stricat nu strică nimic
P_ = Lume(); (P_.d / "plasa").mkdir(); f = P_.d / "plasa" / "stare.json"; s = lambda n, la: f.write_text(json.dumps({"versiune": 1, "scris_la": la, "stare": "merge", "text": "Merge: ordine virtuale pe 28 din 30 piețe.", "pornit_la": Z0 * ZI, "zile_de_la_pornire": 3.4, "verdict_final_la": (Z0 + 30) * ZI, "verdict": None, "capital_usd": 10000, "cont": {"net_total": n, "net_azi": 1.5}}), encoding="utf-8")
F = lambda: {q["id"]: q for q in M.raspuns(P_.d)["surse"]}["formator"]; P_.mergi(Z0 * ZI + 30 * 60); assert F()["exercitiu_usd"] is None and not P_.s.cont.extern
s(12.5, Z0 * ZI + 2 * ORA); P_.mergi(Z0 * ZI + 2 * ORA + 400); x = F(); assert x["exercitiu_usd"] == 12.5 and x["castig_usd"] == 12.5 and x["zile_exercitiu"] == 3 and x["verdict_la"] == "2026-12-19" and x["exercitiu"]["curba"][-1][1] == 10012.5 and x["pondere_pct"] == 0 and x["mesaj"].startswith("Merge") and len(P_.s.cont.extern["formator"]) == 1; P_.mergi(Z0 * ZI + 20 * ORA); assert len(P_.s.cont.extern["formator"]) == 1 and F()["exercitiu"]["vechi"]
P_.mergi((Z0 + 1) * ZI + 50 * 60); assert len(P_.s.cont.extern["formator"]) == 1, "o stare veche nu se notează ca valoare a zilei noi"
s(-3.0, (Z0 + 1) * ZI + ORA); P_.mergi((Z0 + 1) * ZI + 2 * ORA + 700); assert [v for _, v in P_.s.cont.extern["formator"]] == [12.5, -3.0]; f.write_text("{rupt", encoding="utf-8"); P_.mergi((Z0 + 3) * ZI); assert len(P_.s.cont.extern["formator"]) == 2 and F()["exercitiu_usd"] is None and Cont(P_.randuri).extern == P_.s.cont.extern
print("OK contul AI: două burse și plasa")
