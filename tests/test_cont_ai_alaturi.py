"""Contul AI, exercițiile alăturate: perechea neutră (spot xStock + perpetuu), dividendele și împărțirile de acțiuni. Contul nu e atins de ele. Lume falsă, fără rețea; prețurile împărțirii SNDK din 20.11.2026 sunt cele adevărate."""
import hashlib, json, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai import alaturi as A, cotatii as Q, evenimente as V, instrumente as I, surse  # noqa: E402
from pariuai.cont_ai.cont import Cont  # noqa: E402

ZI, ORA, aprox, N = 86_400, 3_600, lambda a, b, e=1e-6: abs(a - b) <= e, "pereche_neutra"; Z0 = 20_776      # 19.11.2026
# 1. fișa instrumentului: felul, bursa și costul se citesc din nume; modulul autorului e neschimbat și înghețat
assert [I.fisa(s)["fel"] for s in ("PF_XBTUSD", "XS_SNDKxUSD", "OX_BTC")] == ["perpetuu", "spot", "perpetuu"] and [I.bursa(s) for s in ("PF_XBTUSD", "XS_SNDKxUSD", "OX_BTC")] == ["kraken", "kraken", "okx"] and [I.eticheta(s) for s in ("PF_XBTUSD", "PF_XDGUSD", "PF_AAPLXUSD", "PF_AVAXUSD", "XS_AAPLxUSD", "OX_ETH")] == ["BTC", "DOGE", "AAPL", "AVAX", "AAPL spot", "ETH OKX"]
assert all(I.baza(p) == I.baza(x) and I.e_actiune(p) and I.e_actiune(x) and I.e_spot(x) and not I.e_spot(p) for p, x in A.perechile().items()) and len(A.perechile()) == 25 and not any(I.e_actiune(s) for s in ("PF_XBTUSD", "PF_IMXUSD", "PF_AVAXUSD", "OX_SOL")) and I.cost_imediat_pb("XS_AAPLxUSD", 6.0) == 13 and I.cost_imediat_pb("PF_AAPLXUSD", 6.0) == 9
assert hashlib.sha256((M.DOSAR / "perechi" / "neutru_actiuni.py").read_bytes().replace(b"\r\n", b"\n")).hexdigest() == "eb8c0e3cfe9291e839a0dc18299edcd82e603364810628540644c746e980a1eb" and "perechi/neutru_actiuni.py" in M.INGHETATE
# 2. comutarea: perechea nu poate intra în cont din fișierul de surse, dar poate fi oprită
d = Path(tempfile.mkdtemp()); (d / "surse.json").write_text(json.dumps({N: "in_cont", "model": "in_cont"}), encoding="utf-8"); S = surse.descriere(d); assert S[N]["stare"] == "in_exercitiu" and S["model"]["stare"] == "in_cont"; (d / "surse.json").write_text(json.dumps({N: "oprita"}), encoding="utf-8"); assert surse.descriere(d)[N]["stare"] == "oprita"
# 3. tickerul spot: amândouă părțile, spreadul, și „oprită” când nu s-a tranzacționat nimic în 24 de ore
t = Q.din_spot({"result": {"AAPLxUSD": {"a": ["250.5", "1", "1.0"], "b": ["250.0", "1", "2.0"], "c": ["250.2", "1"], "v": ["1", "10"], "p": ["250", "250"], "t": [3, 40], "o": "240"}, "MUxUSD": {"a": ["100.1", "1", "1"], "b": ["100", "1", "1"], "t": [0, 0]}, "RUxUSD": {"a": ["1"], "b": []}, "XxUSD": {"a": ["1", "1", "1"], "b": ["2", "1", "1"], "t": [1, 1]}}}, 5.0)
assert set(t) == {"XS_AAPLxUSD", "XS_MUxUSD"} and t["XS_AAPLxUSD"]["bid"] == 250 and not t["XS_AAPLxUSD"]["oprita"] and t["XS_MUxUSD"]["oprita"] and t["XS_AAPLxUSD"]["volum24"] == 2500 and t["XS_AAPLxUSD"]["rata"] is None and aprox(t["XS_AAPLxUSD"]["zi_pct"], 4.25)


class Lume:
    """Ceas, prețuri și procese false. Contul are o singură sursă, trendul pe BTC și ETH; perechile vin din răspunsul dat de test."""
    def __init__(s, zi=Z0, ora=.1):
        s.d, s.t, s.rata, s.cereri, s.pornite, s.jurnal, s.raspuns, s.oprite, s.lista, s.fara_spot = Path(tempfile.mkdtemp()), zi * ZI + ora * ORA, {}, 0, [], [], None, set(), {}, False
        s.pret = {"PF_XBTUSD": 90_000.0, "PF_ETHUSD": 3_000.0, **{f"PF_S{i}USD": 10.0 for i in range(10)}}; s.spot = {}
        for p, x in A.perechile().items(): s.pret[p] = s.spot[x] = 200.0
        s.porneste()

    def porneste(s): s.s = M.Serviciu(s.d, setari=dict, cotatii=s.cotatii, porneste=s.copil, rate_istorice=lambda x: {}, ceas=lambda: s.t, jurnal=s.jurnal.append, dormi=lambda x: None, cotatii_alaturi=s.alaturi)

    def cot(s, p, **k): return {"bid": p * .9998, "ask": p * 1.0002, "bid_n": 1e9, "ask_n": 1e9, "ultim": p, "ts_tranzactie": None, "ts": s.t, "rata": 0.0, "zi_pct": 1.0, "volum24": 1e8, "oprita": False, **k}

    def cotatii(s): return {x: s.cot(p, rata=s.rata.get(x, 0.0), oprita=x in s.oprite) for x, p in s.pret.items()}, s.t

    def alaturi(s):
        s.cereri += 1
        if s.fara_spot: raise OSError("fără rețea")
        return {x: s.cot(p, rata=None, oprita=x in s.oprite) for x, p in s.spot.items()}

    def copil(s, dosar, a, ce="calcul"):
        s.pornite.append((ce, s.t, a)); lume = s

        class C:
            n = 0
            def stare(c, la):
                c.n += 1
                if c.n < 2: return None
                if ce == "alaturi":
                    if a["actiuni"]: (lume.s.dosar / V.PUBLICA).write_text(json.dumps({k: {"la": lume.t, **lume.lista[k]} for k in a["actiuni"] if k in lume.lista}), encoding="utf-8")
                    return 0, {"zi": a["zi"], "surse": {N: lume.raspuns(a[N]) if lume.raspuns else {"eroare": "fals"}} if N in a else {}, "lipsa": {}}
                w = {"fel": "tinta", "ponderi": {"PF_XBTUSD": .3, "PF_ETHUSD": .3}, "motive": {"PF_XBTUSD": "Urcă."}}
                return 0, {"zi": a["zi"], "surse": {k: w if k == "trend_btc_eth" else {"fel": "pastreaza"} for k in a["carti"]}, "m": {**a["m"], "trend_btc_eth": .5}, "piete": {x: {"vol": .03, "volum": 1e8} for x in lume.pret}, "contracte": {x: {"tickSize": .01, "contractValueTradePrecision": 4, "tradeable": True} for x in lume.pret}, "regim": {}, "lipsa": [], "eligibile": 5}
            def opreste(c): pass
        return C()

    def mergi(s, pana):
        while s.t < pana: s.t += min(s.s.pas(), max(pana - s.t, 1e-3))

    b = property(lambda s: s.s.cont.umbra[N])
    randuri = property(lambda s: s.s.reg.citeste())
    fel = property(lambda s: [x[2] for x in s.randuri])
    ev = property(lambda s: [x[3] for x in s.randuri if x[2] == "eveniment"])
    fisa = property(lambda s: {q["id"]: q for q in M.raspuns(s.d)["surse"]}[N])


def deschide(*P, w=.05):
    """Răspunsul procesului alăturat: ține perechile date la mărimea w, închide restul"""
    def f(a): return {"perechi": {p: {"spot": "", "perp": p, "long_spot": a["deschise"].get(p) or w, "short_perp": -w, "marja": .35 * w, "actiune": "ține" if a["deschise"].get(p) else "deschide", "fin_30z_an": .142, "fin_14z_an": .12} for p in P}, "inchide": {p: "media finanțării pe 30 de zile sub 4% pe an" for p in a["deschise"] if p not in P}, "oprit": False, "capital_folosit": w}
    return f


SN, XN, AA, XA = "PF_SNDKUSD", "XS_SNDKxUSD", "PF_AAPLXUSD", "XS_AAPLxUSD"
# 4. perechea se mută o dată pe zi, numai după ce alegerea contului e scrisă și ordinele ei s-au terminat; aceleași unități, semne opuse, cost imediat pe amândouă laturile; contul nu o vede
L = Lume(); L.raspuns = deschide(SN, AA); L.pret[SN], L.spot[XN] = 768.1, 767.4; L.mergi(Z0 * ZI + 17 * 60); assert [x[0] for x in L.pornite] == ["calcul"]; L.mergi(Z0 * ZI + 42 * 60); c, b = L.s.cont, L.b
assert [x[0] for x in L.pornite] == ["calcul", "alaturi"] and not c.ordine and set(c.poz) == {"PF_XBTUSD", "PF_ETHUSD"} and set(b["u"]) == {SN, XN, AA, XA} and b["u"][XN] == -b["u"][SN] and aprox(b["u"][XN] * 767.4, 500) and aprox(b["u"][XA] * 200, 500) and L.fel.count("alaturi") == 1 and L.fel.index("alaturi") > max(i for i, x in enumerate(L.fel) if x == "umplere")
assert aprox(b["cost"], 500 * ((10 + 2) + (5 + 2 + 1)) / 1e4 * 2, .01) and aprox(c.valoare_umbra(N), -b["cost"], .01) and not {SN, XN} & set(c.scala) and N not in c.scala and not c.m.get(N) and not any(c.aloc[N]) and c.piete_tinute() >= {SN, XN}
a = [x for x in L.pornite if x[0] == "alaturi"][0][2]; assert a["actiuni"] == [] and set(a[N]["spread_spot_pb"]) == set(A.perechile()) and all(a[N]["spot_deschis"].values()) and a["zi"] == Z0 and a["pana_la"] == Z0 * ZI + 57 * 60 and "carti" not in a; k = [x for x in L.pornite if x[0] == "calcul"][0][2]; assert N not in k["m"] and N not in k["carti"] and not any(s.startswith("XS_") for s in k["spreaduri"]) and not any(s.startswith("XS_") for s in k["preturi"])
x, e = L.fisa, L.fisa["exercitiu"]; assert x["stare"] == "in_exercitiu" and x["alaturi"] and x["verdict_la"] == "2027-02-18" and [q["piata"] for q in e["perechi"]] == ["AAPL", "SNDK"] and e["perechi"][1]["finantare_an_pct"] == 14.2 and "prețul nu contează" in e["perechi"][1]["motiv"] and aprox(e["capital_folosit_pct"], 13.5, .1)
assert {(q["piata"], q["fel"], q["bursa"], q["sens"]) for q in e["pozitii"]} == {("SNDK spot", "spot", "Kraken", "LONG"), ("SNDK", "perpetuu", "Kraken", "SHORT"), ("AAPL spot", "spot", "Kraken", "LONG"), ("AAPL", "perpetuu", "Kraken", "SHORT")}
assert not any("spot" in q["piata"] or q["piata"] == "SNDK" for q in M.raspuns(L.d)["piete"]) and all(q["bursa"] == "Kraken" and q["fel"] == "perpetuu" for q in M.raspuns(L.d)["pozitii"]) and x["pondere_pct"] == 0
q = [x[3] for x in L.randuri if x[2] == "alaturi"][0]["masuri"]; assert len(q) == 25 and q["SNDK"] == [aprox(q["SNDK"][0], 9.1, .06) and q["SNDK"][0], 4.0, 4.0] and q["AAPL"] == [0.0, 4.0, 4.0], "baza și spreadurile, din aceeași clipă, pentru judecător"
# 5. finanțarea vine numai pe perpetuu; prețul acțiunii nu contează
L.rata = {SN: .01, AA: .002}; L.mergi(Z0 * ZI + 12 * ORA + 60); u = b["u"][XN], b["u"][XA]; assert aprox(b["fin"], (u[0] * .01 + u[1] * .002) * (c.fin_la / 3.6e6 - Z0 * 24 - 1), .03) and b["fin"] > .1 and c.ore_lipsa == 0 and b["poz"][XN]["fin"] == 0; L.rata = {}; L.mergi(Z0 * ZI + 14 * ORA)
v0 = c.valoare_umbra(N, L.s._preturi(b["u"])); L.pret[AA] *= 1.2; L.spot[XA] *= 1.2; L.mergi(L.t + 400); assert aprox(c.valoare_umbra(N, L.s._preturi(b["u"])), v0, .1) and not L.s.inghetate; L.pret[AA] /= 1.2; L.spot[XA] /= 1.2; L.mergi(Z0 * ZI + 16 * ORA)
# 6. împărțirea SNDK, 8 la 1, cu orele și prețurile ei: spotul trece la 01:00, perpetuul stă suspendat și repornește la 13:00 la 88, nu la 95,9. Din împărțire nu se câștigă și nu se pierde nimic
Z1 = Z0 + 1; L.oprite = {SN}; L.mergi(Z1 * ZI + 50 * 60); v0, u0, f0 = c.valoare_umbra(N), dict(b["u"]), b["fin"]; assert len([x for x in L.pornite if x[0] == "alaturi"]) == 2 and u0[XN] == -u0[SN]
L.spot[XN] = 95.4; L.mergi(Z1 * ZI + 2 * ORA); assert set(L.s.inghetate) == {XN} and aprox(c.valoare_umbra(N), v0, .05) and b["u"] == u0 and [q["piata"] for q in M.raspuns(L.d)["inghetate"]] == ["SNDK spot"] and SN not in L.s.cot and XN not in L.s.cot and XA in L.s.cot
L.lista = {"SNDK": {"inchidere": 91.0, "impartiri": [["2026-11-20", 8.0]], "dividende": []}}; L.mergi(Z1 * ZI + 7.9 * ORA); assert b["u"][XN] == u0[XN] * 8 and b["u"][SN] == u0[SN] and not L.s.inghetate and SN not in L.s.cot and aprox(c.valoare_umbra(N), v0, .05), "lista se citește din nou în aceeași zi; perpetuul încă nu a trecut, deci perechea rămâne la ultimul preț sigur"
L.pret[SN], L.spot[XN], L.oprite = 88.0, 87.8, set(); L.mergi(Z1 * ZI + 14 * ORA); assert [(x["sim"], x["factor"]) for x in L.ev] == [(XN, 8.0), (SN, 8.0)] and b["u"][SN] == u0[SN] * 8 == -b["u"][XN] and aprox(b["poz"][SN]["mediu"], 768.1 / 8, .01) and aprox(b["poz"][XN]["mediu"], 767.4 / 8, .01)
assert aprox(c.valoare_umbra(N) - v0, b["fin"] - f0 + u0[XN] * 8 * ((87.8 - 88.0) - (767.4 - 768.1) / 8), .05) and abs(c.valoare_umbra(N) - v0) < 1 and not M.raspuns(L.d)["inghetate"] and SN in L.s.cot, "fără tratarea împărțirii, o singură latură ar fi arătat 442 USD pierdere"
k = Cont(L.randuri); assert k.umbra[N] == b and k.valoare() == c.valoare() and k.evenimente == c.evenimente; c.verifica()
# 7. o cădere adevărată (fără nicio împărțire în lista citită după 24 de ore) se socotește; la monede nu se îngheață nimic, niciodată
L.pret[AA], L.spot[XA] = 100.0, 100.0; v1 = c.valoare_umbra(N); L.lista["AAPL"] = {"inchidere": 100.0, "impartiri": [], "dividende": []}; L.mergi(Z1 * ZI + 16 * ORA); assert set(L.s.inghetate) == {AA, XA}; L.porneste(); L.s.pas(); c, b = L.s.cont, L.b; assert set(L.s.inghetate) == {AA, XA} and L.s.inghetate[AA]["de_la"] < Z1 * ZI + 15 * ORA, "o repornire nu uită de când stă înghețată"
L.pret["PF_ETHUSD"] = 1500.0; e0 = c.valoare(); L.mergi(Z1 * ZI + 17 * ORA + 400); assert aprox(c.pret["PF_ETHUSD"], 1500) and c.valoare() < e0 - 100 and "PF_ETHUSD" not in L.s.inghetate and b["u"][XA] == 2.5; L.mergi((Z1 + 1) * ZI + 23 * ORA); assert not L.s.inghetate and aprox(c.pret[AA], 100) and aprox(c.pret[XA], 100) and b["u"][XA] == -b["u"][AA] == 2.5 and aprox(c.valoare_umbra(N), v1, .05) and not any(x["sim"] in (AA, XA) for x in L.ev)
# 8. dividendul: SHORT-ul plătește brutul, spotul primește 70% în jetoane, o singură dată; perechea pierde numai impozitul
Z2 = Z1 + 2; L.mergi(Z2 * ZI + 60); v2, ua, m0 = c.valoare_umbra(N), b["u"][XA], b["poz"][XA]["mediu"]; L.lista["AAPL"]["dividende"] = [["2026-11-21", .5], ["2026-11-10", 9.0]]; L.mergi(Z2 * ZI + ORA); E = [x for x in L.ev if x["fel"] == "dividend"]
assert [(x["sim"], x["zi"], x["suma"]) for x in E] == [(AA, "2026-11-21", .5), (XA, "2026-11-21", .5)] and aprox(b["u"][XA], ua * (1 + .7 * .5 / 100), 1e-9) and b["u"][AA] == -ua and aprox(b["div"], -ua * .5 * .3, 1e-9) and aprox(c.valoare_umbra(N), v2 - ua * .5 * .3, .01) and aprox(b["poz"][XA]["u"] * b["poz"][XA]["mediu"], ua * m0) and L.fisa["exercitiu"]["dividende_usd"] == round(-ua * .15, 2)
L.mergi((Z2 + 1) * ZI + ORA); assert len([x for x in L.ev if x["fel"] == "dividend"]) == 2, "un dividend se scrie o singură dată"
# 9. închiderea: amândouă laturile deodată; fără cotația uneia perechea nu se atinge; un exercițiu căzut rămâne cum e și contul merge mai departe
L.raspuns = deschide(AA); L.oprite = {XN}; L.mergi((Z2 + 2) * ZI + ORA); assert set(b["u"]) == {SN, XN, AA, XA}; L.oprite = set(); L.raspuns = None; n = len(c.zile); L.mergi((Z2 + 3) * ZI + ORA); assert set(b["u"]) == {SN, XN, AA, XA} and len(c.zile) == n + 1 and any("pereche_neutra: fals" in j for j in L.jurnal)
L.raspuns = deschide(AA); L.mergi((Z2 + 4) * ZI + ORA); assert set(b["u"]) == {AA, XA} and [x["sim"] for x in b["inchise"]] == [SN, XN] and "sub 4% pe an" in b["inchise"][0]["motiv"] and set(b["perechi"]) == {AA}
L.fara_spot = True; L.mergi((Z2 + 4) * ZI + 2 * ORA); n, q0 = len(c.zile), len(L.pornite); L.mergi((Z2 + 5) * ZI + ORA); assert len(c.zile) == n + 1 and Z2 + 5 not in c.zile_alaturi and [x[0] for x in L.pornite[q0:]] == ["calcul"] and any("cotațiile spot" in j for j in L.jurnal) and set(b["u"]) == {AA, XA}; L.fara_spot = False; L.mergi((Z2 + 5) * ZI + 2 * ORA); assert c.zile_alaturi[Z2 + 5] == "scrisă"; c.verifica()
# 10. o împărțire mică (5 la 4), nevăzută ca salt: lista o îndreaptă; una făcută înainte de deschidere nu se aplică
L.pret[AA], L.spot[XA] = 80.0, 80.0; L.lista["AAPL"] = {"inchidere": 80.0, "impartiri": [["2026-11-27", 1.25], ["2026-11-01", 2.0]], "dividende": []}; ua, v3 = b["u"][AA], c.valoare_umbra(N); L.mergi((Z2 + 6) * ZI + ORA); assert aprox(b["u"][AA], ua * 1.25) and aprox(c.valoare_umbra(N), v3, .4) and len({x["sim"] for x in L.ev if x["zi"] == "2026-11-27"}) == 2 and not any(x["zi"] == "2026-11-01" for x in L.ev)
# 11. lista scrisă de mână hotărăște la fel; rândurile greșite se lasă afară; o citire goală nu șterge nimic
(L.s.dosar / V.DE_MANA).write_text('\ufeff{"spcx": {"impartiri": [["2026-12-01", 5], ["prost", 2], ["2026-12-02", -1], 7]}, "X": 3}', encoding="utf-8"); assert V.lista(L.s.dosar)["SPCX"]["impartiri"] == [["2026-12-01", 5.0]] and V.hotaraste(500.0, 104.0, V.ziua("2026-12-01") * ZI, V.lista(L.s.dosar)["SPCX"], set()) == ("impartire", ["2026-12-01", 5.0]) and V.lista(Path(tempfile.mkdtemp())) == {}
r = V.aduce(L.s.dosar, ["SNDK", "ANT", "MU"], citeste=lambda s: {"SNDK": [("2026-11-19", 95.9, 0.0, 0.0), ("2026-11-20", 80.8, 0.0, 8.0), ("2026-12-01", 90.0, 1.25, 0.0)], "ANT": []}[s], dormi=lambda x: None, ceas=lambda: 77.0); x = V.lista(L.s.dosar); assert set(r) == {"ANT", "MU"} and x["SNDK"] == {"la": 77.0, "inchidere": 90.0, "impartiri": [["2026-11-20", 8.0]], "dividende": [["2026-12-01", 1.25]], "mari": [["2026-12-01", .01547]]} and x["AAPL"]["impartiri"]
# 12. regulile de după verdict: numai opresc. EWY, cu dividendele ei adevărate, nu se ține în decembrie; sub 10% pe an se închid toate; sub 10% nu se deschide nimic; fără listă publică nu se deschide; cu spotul închis se așteaptă
zi = V.ziua("2026-12-10"); EW, BUN = {"la": 1.0, "inchidere": 140.0, "impartiri": [], "dividende": [], "mari": [["2025-12-16", .022]]}, {"la": 1.0, "inchidere": 1.0, "impartiri": [], "dividende": [], "mari": []}; LI = {"EWY": EW, "AAPL": BUN, "MU": BUN, "SNDK": BUN}; EY = "PF_EWYUSD"
def rasp(f, desc=(), inchise=()):
    per = {p: {"long_spot": .05, "actiune": "ține" if p in desc else "deschide", "fin_30z_an": f[p]} for p in f}; return A.frane({"perechi": per, "inchide": {}, "oprit": False, "capital_folosit": 0.0, "fin_30z": f}, {"deschise": {p: .05 for p in desc}, "spot_deschis": {p: p not in inchise for p in f}}, LI, zi)
x = rasp({EY: .3, AA: .2, SN: .09, "PF_ANTXUSD": .5}); assert set(x["perechi"]) == {AA} and "anul trecut a plătit" in x["nu_se_deschid"][EY] and "sub 10,0%" in x["nu_se_deschid"][SN] and "listă publică" in x["nu_se_deschid"]["PF_ANTXUSD"] and not x["inchide"] and not x["oprit"] and aprox(x["capital_folosit"], .05 * 1.35)
x = rasp({EY: .3, AA: .2}, desc=(EY, AA)); assert set(x["perechi"]) == {AA} and "2,2% din preț" in x["inchide"][EY] and not x["oprit"]; x = rasp({EY: .3, AA: .2}, desc=(EY, AA), inchise=(EY,)); assert set(x["perechi"]) == {EY, AA} and not x["inchide"]
x = rasp({AA: .12, SN: .07, "PF_MUUSD": .4}, desc=(AA, SN)); assert not x["perechi"] and set(x["inchide"]) == {AA, SN} and x["oprit"] and "pe 30 de zile a perechilor deschise e 9,5% pe an, sub 10,0%" in x["inchide"][AA] and set(x["nu_se_deschid"]) == {"PF_MUUSD"}
x = rasp({AA: .14, SN: .07}, desc=(AA, SN)); assert set(x["perechi"]) == {AA, SN} and not x["oprit"], "media, nu fiecare pereche"; assert V.dividend_mare({**BUN, "dividende": [["2026-12-14", .02]]}, zi, A.Q) == "dividend de 2,0% din preț pe 14.12.2026" and V.dividend_mare({**BUN, "dividende": [["2026-12-14", .005]]}, zi, A.Q) is None and V.dividend_mare({"de_mana": True}, zi, A.Q) is None
# 13. procesul alăturat, cap la cap, cu răspunsuri publice false: aceleași perechi ca modulul autorului chemat direct; a doua oară nu mai cere ce are; o piață fără răspuns nu le oprește pe celelalte
import pandas as pd  # noqa: E402
from pariuai.cont_ai.perechi import neutru_actiuni as NA  # noqa: E402
zi = V.ziua("2026-11-10"); D = Path(tempfile.mkdtemp()); cer = []; REL = {AA: .15, SN: .30, "PF_MUUSD": .02, EY: .25}; vol = lambda p: 3e5 if p in REL else 1e4
def kraken(cale):
    p = cale.split("/")[0]; cer.append(cale)
    if p == "PF_COINXUSD": raise OSError("nu răspunde")
    a, z = int(cale.split("from=")[1].split("&")[0]) // ZI, int(cale.split("to=")[1]) // ZI; return {"candles": [{"time": d * ZI * 1000, "open": 10, "high": 11, "low": 9, "close": 10, "volume": vol(p) / 10} for d in range(max(a, zi - 80), z)]}
def http(cale):
    cer.append(cale)
    if cale.startswith("OHLC"): p = {x[3:]: q for q, x in A.perechile().items()}[cale.split("pair=")[1].split("&")[0]]; return {"result": {"last": 1, "X": [[(zi - 70 + i) * ZI, "10", "11", "9", "10", "10", str(vol(p) / 10), 5] for i in range(71)]}}
    p = cale.split("symbol=")[1]; return {"rates": [{"timestamp": time.strftime("%Y-%m-%dT%H:00:00Z", time.gmtime((zi - 40) * ZI + h * ORA)), "fundingRate": 1.0, "relativeFundingRate": REL[p] / 8760} for h in range(41 * 24)]}
yahoo = lambda s: [("2025-12-15", 100.0, 0.0, 0.0), ("2025-12-16", 98.0, 2.2, 0.0), ("2026-11-09", 100.0, 0.0, 0.0)] if s == "EWY" else [("2026-11-09", 100.0, 0.0, 0.0)]
gol = {"deschise": {}, "oprit": False, "spread_spot_pb": {p: 6.0 for p in A.perechile()}, "spread_perp_pb": {p: 6.0 for p in A.perechile()}, "spot_deschis": {p: True for p in A.perechile()}, "baza": {}, "baza_ore": {}}
ar = {"zi": zi, "amprenta": M.amprenta(), "dosar": str(D), "db": str(D / "alaturi.db"), "pana_la": 1e12, "actiuni": [], N: gol}; r = A.lucreaza(ar, http=http, kraken=kraken, yahoo=yahoo, dormi=lambda x: None, ceas=lambda: 1.0 * zi * ZI); x = r["surse"][N]
assert set(x["perechi"]) == {AA, SN, EY} and x["perechi"][SN]["actiune"] == "deschide" and aprox(x["perechi"][SN]["fin_30z_an"], .30, 1e-9) and aprox(x["perechi"][SN]["long_spot"], .35 / 5 / 1.35) and "perpetuul nu are" in r["lipsa"][N]["PF_COINXUSD"] and len([q for q in cer if "historical" in q]) == 4 and "PF_MUUSD" not in x["perechi"], x
idx = pd.date_range("2026-10-01", periods=40); f = pd.DataFrame({p: [REL.get(p, 0) / 365] * 40 for p in A.perechile()}, index=idx); v = pd.DataFrame({p: [vol(p)] * 40 for p in A.perechile()}, index=idx); y = NA.tinte({"finantare": f, "volum_spot_usd": v, "volum_perp_usd": v, "parte_capital": .35, "plafon": .10, "marja": .35, **gol}, pd.Timestamp("2026-11-10")); assert set(y["perechi"]) == set(x["perechi"]) and all(aprox(y["perechi"][p]["long_spot"], x["perechi"][p]["long_spot"]) for p in y["perechi"])
n = len(cer); A.lucreaza(ar, http=http, kraken=kraken, yahoo=yahoo, dormi=lambda x: None, ceas=lambda: 1.0 * zi * ZI); assert all("COINX" in q for q in cer[n:]), "ce s-a adus rămâne"; x = A.lucreaza({**ar, "zi": V.ziua("2026-11-10"), N: {**gol, "deschise": {EY: .05}}}, http=http, kraken=kraken, yahoo=yahoo, dormi=lambda x: None, ceas=lambda: 1.0 * zi * ZI)["surse"][N]; assert x["perechi"][EY]["actiune"] in ("ține", "ajustează")
fi, fo = D / "i.json", D / "o.json"; fi.write_text(json.dumps({**ar, "amprenta": "alta"}), encoding="utf-8"); assert A.main(fi, fo) == 3; fi.write_text(json.dumps({**ar, "pana_la": 0}), encoding="utf-8"); (D / "alaturi.db").unlink(); assert A.main(fi, fo, http=http, kraken=kraken, yahoo=yahoo, dormi=lambda x: None) == 3; fi.write_text(json.dumps(ar), encoding="utf-8"); assert A.main(fi, fo, http=http, kraken=kraken, yahoo=yahoo, dormi=lambda x: None, ceas=lambda: 1.0 * zi * ZI) == 0 and set(json.loads(fo.read_text(encoding="utf-8"))["surse"][N]["perechi"]) == {AA, SN, EY}
# 14. procesul separat adevărat, pornit ca în aplicație: aici fără timp de lucru, deci nu cere nimic din rețea și se întoarce cu „se reia la ora următoare”
p = M.Copil(D, {**ar, "pana_la": 0}, ce="alaturi"); t_ = time.time()
while p.stare(0) is None and time.time() - t_ < 600: time.sleep(.1)
c_ = p.stare(0); assert c_[0] == 3 and "perechea neutră: s-a ajuns la" in c_[1], c_; p.opreste()
print("OK contul AI: exercițiile alăturate")
