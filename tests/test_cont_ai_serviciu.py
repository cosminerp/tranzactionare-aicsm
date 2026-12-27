"""Contul AI, serviciul: ceas și cotații false. O decizie pe zi, ordine care așteaptă, finanțare pe oră, repornire fără dubluri, zile ratate, frâna și oprirea, comutarea surselor, ferestrele planului P+V, pagina."""
import json, math, sys, tempfile, threading, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(R))
from pariuai import cont_ai as M  # noqa: E402
from pariuai.cont_ai import regula, stare, surse  # noqa: E402,F401
from pariuai.cont_ai.cont import Cont  # noqa: E402

regula.P.update(pozitie_min_usd=0.0, marire=1.0)          # aici se verifică serviciul, pe cifrele versiunii 2; mărimile versiunii 3 se verifică la capătul fișierului și în test_cont_ai_bani.py
ZI, ORA = 86_400, 3_600; aprox = lambda a, b, e=1e-6: abs(a - b) <= e; NUME = ["PF_XBTUSD", "PF_ETHUSD"] + [f"PF_S{i}USD" for i in range(12)]; Z0 = 20_815 // 7 * 7 + 1         # vineri
fise = {s: {"tickSize": .01, "contractValueTradePrecision": 4, "tradeable": True} for s in NUME}


class Lume:
    """Ceas, prețuri și un calcul fals; ține minte când s-a cerut ceva."""
    def __init__(s, dosar, setari=None, stari=None, ora=23.8):
        s.t, s.pret, s.rata, s.dosar, s.setari, s.cereri, s.calcule, s.jurnal, s.raspuns, s.cod, s.sp = Z0 * ZI + ora * ORA, {x: 100.0 * (i + 1) for i, x in enumerate(NUME)}, 0.0, Path(dosar), setari or {}, [], [], [], None, 0, 4.0; s.gol, s.ist, s.scoase = set(), [], set()
        if stari: (s.dosar / "cont_ai").mkdir(); (s.dosar / "cont_ai" / "surse.json").write_text(json.dumps(stari), encoding="utf-8")
        s.porneste()

    def porneste(s): s.s = M.Serviciu(s.dosar, setari=lambda: s.setari, cotatii=s.cotatii, porneste=s.copil, rate_istorice=s.istoric, ceas=lambda: s.t, jurnal=s.jurnal.append, dormi=lambda x: None)

    def istoric(s, x): s.ist.append((s.t, x)); return {h * ORA: s.rata for h in range(int(s.t // ORA) - 400, int(s.t // ORA) + 1)}

    def cotatii(s):
        s.cereri.append(s.t); lat = lambda x: 4000 if x in s.gol else s.sp; return {x: {"bid": p * (1 - lat(x) / 2e4), "ask": p * (1 + lat(x) / 2e4), "bid_n": 1e9, "ask_n": 1e9, "ultim": p, "ts_tranzactie": s.t - 60, "ts": s.t, "rata": s.rata, "zi_pct": 1.0, "volum24": 1e8, "oprita": False} for x, p in s.pret.items() if x not in s.scoase}, s.t

    def copil(s, dosar, a, ce="calcul"):
        if ce == "antrenare": return s.antrenare(a)
        s.calcule.append((s.t, a)); lume = s

        class C:
            n = 0
            def stare(c, la):
                c.n += 1; return None if c.n < 2 else (lume.cod, lume.rezultat(a)) if lume.cod == 0 else (lume.cod, "fals")
            def opreste(c): pass
        return C()

    def rezultat(s, a):
        r = s.raspuns(a) if s.raspuns else {}; return {"zi": a["zi"], "surse": {k: r.get(k, {"fel": "pastreaza"}) for k in a["carti"]}, "m": s.m if hasattr(s, "m") else a["m"], "piete": {x: {"vol": .03, "volum": 1e8, "inchidere": 1.0} for x in NUME}, "contracte": {x: v for x, v in fise.items() if x not in s.scoase}, "regim": {"acum": "lateral", "de_la": 1}, "lipsa": [], "eligibile": len(NUME)}

    def mergi(s, pana, pas=None):
        """Merge în pași, ca bucla reală, până la secunda dată."""
        while s.t < pana:
            dt = s.s.pas(); s.t += min(dt if pas is None else pas, max(pana - s.t, 1e-3))

    def stare(s): return M.raspuns(s.dosar)


tinta = lambda **w: {"fel": "tinta", "ponderi": {("PF_" + k + "USD"): v for k, v in w.items()}, "motive": {("PF_" + k + "USD"): "Urcă." for k in w}}
# 1. pornirea: înainte de 00:16 nu se decide nimic; pagina are toate câmpurile din contract
assert surse.descriere()["model2"]["reducere"] == .5 and {k: v["stare"] for k, v in surse.descriere().items()} == {"trend_btc_eth": "in_cont", "trend_saptamanal": "in_cont", "model2": "in_cont", "model": "in_exercitiu", "finantare": "in_exercitiu", "formator": "in_exercitiu", "pereche_neutra": "in_exercitiu", "doua_burse": "in_exercitiu"}
L = Lume(tempfile.mkdtemp(), stari={"finantare": "in_cont"}); assert L.stare() == {"stare": "nepornit"}; D1 = (Z0 + 1) * ZI; L.mergi(D1 + 60); x = L.stare(); assert x["stare"] == "incalzire" and not L.calcule and not L.s.cont.zile and x["cont"]["valoare_usd"] == 10000 and x["cont"]["total_usd"] == 0
CAMPURI = {"cont": "start_usd start_la valoare_usd azi_usd azi_pct total_usd total_pct scadere_max_pct expunere_bruta_pct expunere_neta_pct levier risc_tinta_pct", "executie": "tranzactii asteptare_pct cost_mediu_pb comisioane_usd spread_usd finantare_usd economisit_usd", "urmatoarea": "la ce", "regim": "acum de_la", "invatare": "ultima mesaj campion candidat jurnal"}
assert set("la stare mesaj versiune cont curba btc pozitii ordine inchise surse piete regim executie urmatoarea invatare judecator jurnal decizia burse inghetate note".split()) == set(x) and x["burse"] == [{"id": "kraken", "nume": "Kraken", "bani_usd": 10000.0, "deschis_usd": 0.0, "marja_pct": None}] and x["inghetate"] == [] and all(set(v.split()) <= set(x[k]) for k, v in CAMPURI.items()) and x["executie"]["cost_mediu_pb"] is None and x["cont"]["risc_tinta_pct"] == 15 and x["cont"]["risc_tinta_acum_pct"] is None and x["cont"]["risc_text"] is None and x["cont"]["risc_marime_intreaga_pct"] == 11
assert [q["id"] for q in x["surse"]] == ["trend_btc_eth", "trend_saptamanal", "model2", "model", "finantare", "formator", "pereche_neutra", "doua_burse"] and all(set("id nume ce_face castiga_cand stare pondere_pct castig_usd dovada verdict_la verdict".split()) <= set(q) and "siguranta_pct" in q["dovada"] for q in x["surse"]) and len(x["judecator"]) == 4 and x["judecator"][0]["rezultat"] is None and x["urmatoarea"]["la"] == ((Z0 + 1) * ZI + 16 * 60) * 1000
g2 = {q["id"]: q["reguli"] for q in x["surse"]}; assert all(t in g2["model2"] for t in ("jumătate din mărime", "12% din vârf", "la 26 de săptămâni e sub −3%", "la 52 de săptămâni e sub zero", "13 săptămâni", "0,9")) and "10% din vârf" in g2["finantare"] and L.s.reg.citeste()[0][3]["surse"]["model2"]["reguli"] == g2["model2"] == L.s.cont.surse["model2"]["reguli"], "regulile surselor stau și în registru, și în pagină"
# 2. prima decizie: la 00:16, o singură dată; compensare între surse; o parte din ordine se umplu așteptând, restul intră imediat după 15 minute
L.m = {"trend_btc_eth": .5, "trend_saptamanal": .5, "finantare": .4, "model": 0.0, "model2": 0.0, "formator": 0.0}; RASP = lambda a: {"trend_btc_eth": tinta(XBT=.4, ETH=.4), "trend_saptamanal": tinta(XBT=-.1, S1=.2, S2=-.2), "finantare": tinta(S3=.5, S4=-.5), "model": tinta(S5=.5, S6=-.5)}; L.raspuns = RASP
L.mergi(D1 + 15 * 60 + 50); assert not L.calcule; L.mergi(D1 + 17 * 60 + 30); c = L.s.cont; assert len(L.calcule) == 1 and L.calcule[0][1]["direct"] and all(v["gol"] for v in L.calcule[0][1]["carti"].values()) and set(L.calcule[0][1]["carti"]) == {"trend_btc_eth", "trend_saptamanal", "finantare", "model", "model2"} and L.calcule[0][1]["parti"]["model"] == 0 and L.calcule[0][1]["parti"]["finantare"] == .5 and L.calcule[0][1]["parti"]["model2"] == 1 and L.calcule[0][1]["reia"]
assert c.zile == {Z0 + 1: "scrisă"} and len(c.ordine) == 6 and not c.poz and L.stare()["stare"] == "ruleaza" and len(L.stare()["ordine"]) == 6 and L.stare()["ordine"][0]["fel"] == "asteapta"
o = {q["sim"]: q["du"] * q["mij"] for q in c.ordine.values()}; assert aprox(o["PF_XBTUSD"], .5 * 4000 - .5 * 1000, .02) and aprox(o["PF_ETHUSD"], 1666.67, .1) and aprox(o["PF_S3USD"], 1666.67, .1) and "PF_S5USD" not in o, "suma surselor; plafonul de 1% la 2 abateri; exercițiul nu pune bani"
for s_ in ("PF_XBTUSD", "PF_S1USD"): L.pret[s_] *= .99                                 # prețul vine peste ordinul de cumpărare: umplut la prețul lui
L.mergi(D1 + 19 * 60); assert len(c.poz) == 2 and c.exec["asteptate"] == 2 and aprox(c.poz["PF_XBTUSD"]["mediu"], 100 * (1 - 2e-4), .011) and aprox(c.poz["PF_XBTUSD"]["com"], abs(c.poz["PF_XBTUSD"]["u"]) * c.poz["PF_XBTUSD"]["mediu"] * 2e-4, 1e-6)
# 2b. riscul din pagină e cel al mărimilor de acum, nu ținta din protocol: jumătate din mărime = jumătate din risc
r1 = L.stare()["cont"]["risc_tinta_acum_pct"]; s1 = dict(c.scala); c.scala = {k: v / 2 for k, v in s1.items()}; L.s._scrie_stare(L.t); x = L.stare()["cont"]; assert r1 > 5 and aprox(x["risc_tinta_acum_pct"], r1 / 2, .06) and "circa " + regula.numar(x["risc_tinta_acum_pct"]) + "% pe an" in x["risc_text"]; c.scala = {k: v / 20 for k, v in s1.items()}; L.s._scrie_stare(L.t); assert "La mărime întreagă ar fi circa" in L.stare()["cont"]["risc_text"]; c.scala = s1; L.s._scrie_stare(L.t)
# 3. repornire cu ordine în așteptare: se retrag și se refac din poziția de acum, nimic nu se dublează
inainte = {k: v["u"] for k, v in c.poz.items()}; L.porneste(); c = L.s.cont; assert len(c.ordine) == 4 and not L.s.executori; L.mergi(D1 + 19 * 60 + 30); assert len(c.ordine) == 4 and {k: v["u"] for k, v in c.poz.items()} == inainte; L.mergi(D1 + 36 * 60); assert not c.ordine and len(c.poz) == 6 and c.exec["tranzactii"] == 6 and c.exec["asteptate"] == 2; c.verifica()
v = sum(z["u"] * L.pret[s_] for s_, z in c.poz.items()); assert aprox(v, sum(q["du"] * q["mij"] for _, _, t, d in L.s.reg.citeste() if t == "ordin" for q in d["ordine"] if q["id"] > 6) + sum(z["u"] * L.pret[s_] for s_, z in c.poz.items() if s_ in inainte), 25)
pista = [t for _, _, t, _ in L.s.reg.citeste()]; assert pista.count("decizie") == 1 and pista.count("umplere") == 6 and pista.count("anulare") == 4, "pista completă rămâne în registru"
# 4. o zi întreagă: finanțarea pe oră intră la cent, pe poziții și pe surse; exercițiul modelului se mișcă, dar nu în bani
L.raspuns = None; L.rata = .002; L.mergi(D1 + ORA); f0, u = c.exec["finantare"], {k: z["u"] for k, z in c.poz.items()}; e0 = c.umbra["model"]["fin"]; L.mergi(D1 + 11 * ORA); ore = c.fin_la / 3.6e6 - (D1 + ORA) / ORA; assert ore >= 9; assert aprox(c.exec["finantare"] - f0, -sum(u.values()) * .002 * ore, 1e-6) and c.ore_lipsa == 0 and aprox(c.umbra["model"]["fin"] - e0, -sum(c.umbra["model"]["u"].values()) * .002 * ore, 1e-6) and c.castig_sursa("model") == 0; c.verifica()
pz = {q["piata"]: q for q in L.stare()["pozitii"]}; assert pz["BTC"]["sens"] == "LONG" and [q[0] for q in pz["BTC"]["surse"]] == ["trend_btc_eth", "trend_saptamanal"] and pz["BTC"]["motiv"].startswith("Trend Bitcoin și Ethereum: Urcă.") and pz["S2"]["sens"] == "SHORT" and aprox(sum(q["castig_usd"] for q in L.stare()["surse"] if q["stare"] == "in_cont"), L.stare()["cont"]["total_usd"], .05) and L.stare()["regim"]["acum"] == "lateral"
# 4b. lista piețelor: sensul poziției și motivul sursei din cont care trage cel mai mult în sensul ei, nu al unui exercițiu; o dată de început imposibilă a stării pieței devine null
assert L.stare()["regim"] == {"acum": "lateral", "de_la": None} and M.stare._regim({"acum": "urcare", "de_la": 1_798_000_000_000}, 1_798_200_000_000)["de_la"] == 1_798_000_000_000 and M.stare._regim({"acum": "urcare", "de_la": 1_798_300_000_000}, 1_798_200_000_000)["de_la"] is None and M.stare._regim({}, 5) == {"acum": None, "de_la": None}
Lp = Lume(tempfile.mkdtemp()); Lp.m = {**L.m, "model2": .8}; spune = lambda t, **w: {**tinta(**w), "motive": {f"PF_{k}USD": t for k in w}}
Lp.raspuns = lambda a: {"finantare": spune("Exercițiu, deci LONG.", XBT=.9, S5=.3), "model": spune("Alt exercițiu, deci LONG.", XBT=.8, S7=-.2), "trend_saptamanal": spune("Trag puțin, deci SHORT.", XBT=-.1, S3=.05), "trend_btc_eth": spune("Trag cel mai mult, deci SHORT.", XBT=-.35), "model2": {**spune("Trag invers, deci LONG.", XBT=.05, S3=-.12), "pastrate": {}}}; Lp.mergi(D1 + ORA)
pt, ps = {q["piata"]: q for q in Lp.stare()["piete"]}, {q["piata"]: q["sens"] for q in Lp.stare()["pozitii"]}; assert ps["BTC"] == pt["BTC"]["sens"] == "SHORT" and pt["BTC"]["motiv"] == "Trag cel mai mult, deci SHORT." and pt["BTC"]["in_cont"] and pt["S3"]["sens"] == ps["S3"] == "SHORT" and pt["S3"]["motiv"] == "Trag invers, deci LONG." and not pt["S5"]["in_cont"] and (pt["S5"]["sens"], pt["S5"]["motiv"]) == ("LONG", "Exercițiu, deci LONG.") and (pt["S7"]["sens"], pt["S7"]["motiv"]) == ("SHORT", "Alt exercițiu, deci LONG."), pt
assert all(q["motiv"] != "Exercițiu, deci LONG." for q in pt.values() if q["in_cont"])
assert not L.calcule[1:] and "trend_btc_eth" in c.motive
# 5. aplicația oprită o noapte: ziua rămâne ratată, orele de finanțare vin din istoricul public, pozițiile rămân
n = c.exec["tranzactii"]; f0 = c.exec["finantare"]; t0 = c.fin_la; assert not L.ist; L.t = (Z0 + 2) * ZI + 9 * ORA; L.porneste(); c = L.s.cont; L.s.pas(); assert not L.ist and c.fin_la == t0, "istoricul mare nu se cere în primele 16 minute ale orei"; L.mergi((Z0 + 2) * ZI + 9.4 * ORA); L.t += 300; L.s.pas(); assert {x for _, x in L.ist} == set(c.poz) and len(L.ist) == len(c.poz) and all(t % ORA >= 960 for t, _ in L.ist), "numai piețele din cont, o singură dată"; L.mergi((Z0 + 2) * ZI + 10 * ORA + 60); L.t = c.fin_la / 1000; assert c.zile[Z0 + 2] == "ratată" and c.exec["tranzactii"] == n and aprox(c.exec["finantare"] - f0, -sum(u.values()) * .002 * (L.t - t0 / 1000) / ORA, 1e-6) and c.ore_lipsa == 0; assert not [q for q in L.calcule if q[1]["zi"] == Z0 + 2]
n = len(L.ist); f0 = c.exec["finantare"]; t0 = c.fin_la; L.t = (Z0 + 2) * ZI + 11 * ORA - 20; L.s.urm_cot = 0; L.s.pas(); L.t += 60; L.porneste(); c = L.s.cont; L.s.pas(); assert len(L.ist) == n and c.fin_la > t0 and aprox(c.exec["finantare"] - f0, -sum(u.values()) * .002 * (c.fin_la - t0) / 3.6e6, 1e-6) and c.ore_lipsa == 0, "o repornire scurtă peste ora fixă nu cere istoricul"
# 6. calculul care cade se reia; cel oprit de minutul 57 se reia la ora următoare; după 6 ore ziua e ratată
D3 = (Z0 + 3) * ZI; L.cod = 1; L.mergi(D3 + ORA); a = [t - D3 for t, q in L.calcule if q["zi"] == Z0 + 3]; assert len(a) == 3 and 16 * 60 <= a[0] < 17 * 60 and any("a eșuat" in j for j in L.jurnal) and "se reia singur" in L.stare()["mesaj"]; L.cod = 3; L.mergi(D3 + 3 * ORA); a = [t - D3 for t, q in L.calcule if q["zi"] == Z0 + 3]; assert len(a) == 5 and all(16 * 60 <= x % ORA < 43 * 60 for x in a); L.cod = 0; L.mergi(D3 + 3 * ORA + 30 * 60); assert c.zile[Z0 + 3] == "scrisă"; assert {q["piata"]: q for q in L.stare()["pozitii"]}["BTC"]["motiv"].startswith("Trend Bitcoin și Ethereum: Urcă."), "într-o zi în care trendul nu se mută, motivul lui rămâne"
# 7. comutarea unei surse fără instalare: pozițiile ei se închid, exercițiul ei merge mai departe
(L.s.dosar / "surse.json").write_text('\ufeff{"finantare": "in_exercitiu", "alta": "in_cont", "model": "prostii"}', encoding="utf-8"); D4 = (Z0 + 4) * ZI; L.mergi(D4 + ORA); assert c.surse["finantare"]["stare"] == "in_exercitiu" and c.surse["model"]["stare"] == "in_exercitiu" and not {"PF_S3USD", "PF_S4USD"} & set(c.poz) and c.umbra["finantare"]["u"] and len(c.inchise) == 2 and not c.aloc["finantare"]; c.verifica(); assert L.stare()["cont"]["risc_marime_intreaga_pct"] == 10.1, "două familii independente, fiecare cu cel mult 60% din țintă, modelul 2 la jumătate"; q = {x["id"]: x for x in L.stare()["surse"]}; assert q["finantare"]["stare"] == "in_exercitiu" and q["finantare"]["pondere_pct"] == 0 and q["finantare"]["castig_usd"] == q["finantare"]["exercitiu_usd"]; (L.s.dosar / "surse.json").unlink()
# 7b. regula de oprire a unei surse: exercițiul finanțării scade cu 10% → iese din cont la alegerea următoare și nu mai intră nici după ce își revine; exercițiul merge mai departe
L6 = Lume(tempfile.mkdtemp(), stari={"finantare": "in_cont"}); L6.m, L6.raspuns = L.m, RASP; L6.mergi(D1 + ORA); c = L6.s.cont; L6.raspuns = None; assert {"PF_S3USD", "PF_S4USD"} <= set(c.poz); L6.pret["PF_S3USD"] *= .79; L6.mergi(D1 + ZI + 15 * 60); assert "PF_S3USD" in c.poz and L6.calcule[-1][1]["parti"]["finantare"] == .5
L6.mergi(D1 + ZI + ORA); q = {x["id"]: x for x in L6.stare()["surse"]}["finantare"]; assert L6.calcule[-1][1]["parti"]["finantare"] == 0 and c.surse["finantare"]["stare"] == "in_exercitiu" and not {"PF_S3USD", "PF_S4USD"} & set(c.poz) and c.umbra["finantare"]["u"] and q["stare"] == "in_exercitiu" and "Scoasă din cont" in q["verdict"] and "10%" in q["verdict"], q["verdict"]
assert "nu mai e în cont" in c.inchise[-1]["motiv"] and "PF_XBTUSD" in c.poz; L6.pret["PF_S3USD"] *= 1.5; L6.mergi(D1 + 2 * ZI + ORA); assert c.surse["finantare"]["stare"] == "in_exercitiu" and "PF_S3USD" not in c.poz and c.valoare_umbra("finantare") > 0; c.verifica()
# 8. frâna și oprirea: la −20% tot se închide imediat, exercițiul continuă, repornește numai fișierul pus de Cosmin
L2 = Lume(tempfile.mkdtemp(), {"risc_pe_tranzactie_pct": 900}); L2.m = {k: 3.0 if k == "trend_btc_eth" else 0.0 for k in L.m}; L2.raspuns = lambda a: {"trend_btc_eth": tinta(XBT=.5, ETH=.5)}; regula_risc = regula.P["risc_piata"]; regula.P["risc_piata"] = 9.0; L2.mergi(D1 + ORA); c = L2.s.cont; assert aprox(sum(abs(z["u"]) * L2.pret[s_] for s_, z in c.poz.items()), 30000, 30); L2.raspuns = None
for x in ("PF_XBTUSD", "PF_ETHUSD"): L2.pret[x] *= .965                                   # −10,5% din cont
L2.mergi((Z0 + 2) * ZI + ORA); e = sum(abs(z["u"]) * L2.pret[s_] for s_, z in c.poz.items()); assert aprox(c.scala["trend_btc_eth"], 3 * .75, 1e-9) and "75%" in L2.stare()["mesaj"] and c.exec["tranzactii"] == 4, (c.scala, L2.stare()["mesaj"])
for x in ("PF_XBTUSD", "PF_ETHUSD"): L2.pret[x] *= .93
p_ = dict(L2.pret); L2.pret["PF_XBTUSD"] *= .5; L2.t += 400; L2.s.pas(); L2.pret = p_; L2.t += 20; L2.pret = {k_: v_ / .93 if k_ in ("PF_XBTUSD", "PF_ETHUSD") else v_ for k_, v_ in p_.items()}; L2.s.pas(); assert not c.oprit and len(c.poz) == 2, "o singură cotație greșită nu închide contul"; L2.pret = p_
L2.mergi((Z0 + 2) * ZI + 2 * ORA); assert c.oprit and not c.poz and not c.ordine and L2.stare()["stare"] == "oprit" and "numai Cosmin" in L2.stare()["mesaj"] and c.umbra["trend_btc_eth"]["u"]; v = c.valoare(); L2.mergi((Z0 + 3) * ZI + 2 * ORA); assert not c.poz and c.zile[Z0 + 3] == "scrisă" and c.valoare() == v
(L2.s.dosar / "reporneste").write_text("da"); L2.mergi((Z0 + 3) * ZI + 3 * ORA); assert not c.oprit and len(c.poz) == 0 and c.varf == v; L2.mergi((Z0 + 4) * ZI + 2 * ORA); assert len(c.poz) == 2 and L2.stare()["stare"] == "ruleaza" and not (L2.s.dosar / "reporneste").exists()
# 9. o limită mai strictă în setări se aplică la pasul următor: stop zilnic de 3%
L2.setari = {"risc_pe_tranzactie_pct": 900, "stop_zilnic_pct": 3.0}
for x in ("PF_XBTUSD", "PF_ETHUSD"): L2.pret[x] *= .97
L2.mergi(L2.t + 900); assert c.pauza == Z0 + 4 and not c.poz and L2.stare()["stare"] == "pauza"; L2.mergi((Z0 + 5) * ZI + ORA); assert c.poz and L2.stare()["stare"] == "ruleaza"; regula.P["risc_piata"] = regula_risc
# 10. amprenta: fișier schimbat = nu pornește; regulă nouă declarată = merge mai departe și rămâne scris
vechi, ing = M.amprenta, (M.inghetat.AMPRENTA, M.inghetat.CONTINUA)
M.amprenta = lambda: "alta"
try: L2.porneste(); assert False
except RuntimeError as ex: assert "nu se potrivește" in str(ex)
M.amprenta, M.inghetat.AMPRENTA, M.inghetat.CONTINUA = lambda: "noua", "noua", ()
try: L2.porneste(); assert False
except RuntimeError as ex: assert "altă regulă" in str(ex)
nr_ = L2.s.reg.ultimul(); M.inghetat.CONTINUA = (c.amprenta,); juma = M.inghetat.PORNIRE_LA_JUMATATE; M.inghetat.PORNIRE_LA_JUMATATE = (c.amprenta,); L2.porneste(); assert L2.s.cont.amprenta == "noua" and len(L2.s.cont.versiuni) == 1 and L2.s.cont.poz.keys() == c.poz.keys(); M.amprenta = vechi; M.inghetat.AMPRENTA, M.inghetat.CONTINUA = ing
from pariuai.cont_ai.registru import Registru  # noqa: E402
cop = Registru(L2.s.dosar / f"cont_ai_inainte_{c.amprenta[:8]}.db"); assert cop.ultimul() == nr_ == L2.s.reg.ultimul() - 2 and cop.ultima_amprenta() == c.amprenta and L2.s.reg.ultima_amprenta() == "noua" and Cont(cop.citeste()).valoare() == c.valoare() and not list(L2.s.dosar.glob("*.tmp")), "registrul de dinainte rămâne întreg, pentru drumul înapoi"
# 10b. un cont pornit la jumătate din mărime, din defectul primului calcul, primește o singură notă în registru; mărimile lui nu se schimbă din asta
k_ = L2.s.cont; assert [x[2] for x in L2.s.reg.citeste()][-2:] == ["versiune", "nota"] and k_.note[0]["cheie"] == "pornire_la_jumatate" and "circa jumătate" in k_.note[0]["text"] and k_.m == c.m and k_.scala == c.scala and k_.valoare() == c.valoare() and k_.note[0]["m"] == {q: v for q, v in next(d for _, _, t, d in L2.s.reg.citeste() if t == "decizie")["m"].items() if v}
M.amprenta, M.inghetat.AMPRENTA, M.inghetat.CONTINUA = lambda: "si mai noua", "si mai noua", ("noua",); L2.porneste(); assert [x[2] for x in L2.s.reg.citeste()][-2:] == ["nota", "versiune"] and len(L2.s.cont.note) == 1; L2.s._scrie_stare(L2.t); assert [x["text"] for x in L2.stare()["note"]] == [M.NOTA_PORNIRE]
M.amprenta = vechi; M.inghetat.AMPRENTA, M.inghetat.CONTINUA = ing; M.inghetat.PORNIRE_LA_JUMATATE = juma
zi0 = Lume(tempfile.mkdtemp(), ora=10.02); zi0.m, zi0.raspuns = L.m, RASP; zi0.mergi(Z0 * ZI + 10.2 * ORA); assert not zi0.calcule and zi0.stare()["urmatoarea"]["la"] == (Z0 * ZI + 10 * ORA + 16 * 60) * 1000; zi0.mergi(Z0 * ZI + 11 * ORA); assert zi0.calcule[0][1]["reia"] and zi0.s.cont.zile == {Z0: "scrisă"} and len(zi0.s.cont.poz) == 4 and 16 * 60 <= zi0.calcule[0][0] % ORA < 18 * 60; d_ = zi0.stare()["decizia"]; assert d_["zi_date"] == "2026-12-24" and d_["date_pana_la"] == Z0 * ZI * 1000 and 10.2 < d_["intarziere_ore"] < 10.4 and "24.12.2026" in zi0.stare()["mesaj"] and "10,3 ore" in d_["text"], d_; zi0.mergi(D1 + ORA); assert zi0.stare()["decizia"]["intarziere_ore"] < .4 and "minute" in zi0.stare()["decizia"]["text"] and "24.12" not in zi0.stare()["mesaj"]; assert zi0.s.cont.zile == {Z0: "scrisă", Z0 + 1: "scrisă"} and len(zi0.calcule) == 2, "prima alegere vine îndată după pornire, a doua la 00:16"
# 11. 29 de zile: nicio cerere multă, niciun calcul și niciun ordin nou în minutele planului P+V (0–15 la orele cu ora de la epocă % 5 = 0)
lin = Lume(tempfile.mkdtemp(), ora=6.6); lin.cod = 3; lin.mergi(D1 - ORA); ds = [b - a for a, b in zip(lin.cereri, lin.cereri[1:])]; assert 300 <= min(ds) <= max(ds) <= 321, "fără ordine: o cerere ușoară la 5 minute"
M.PERIOADA_COT = 1500.0; L3 = Lume(tempfile.mkdtemp(), stari={"finantare": "in_cont"}); L3.m = L.m; k = [0]
def mereu(a): k[0] += 1; s_ = 1 if k[0] % 2 else -1; return {"trend_btc_eth": tinta(XBT=.4 * s_, ETH=.4 * s_), "finantare": tinta(S3=.5 * s_, S4=-.5 * s_)}
L3.raspuns = mereu; L3.mergi((Z0 + 30) * ZI); pv = lambda t: int(t // ORA) % 5 == 0 and t % ORA < 16 * 60; assert len(L3.calcule) == 29 and set(L3.s.cont.zile.values()) == {"scrisă"} and not any(pv(t) for t, _ in L3.calcule) and not any(pv(la / 1000) for _, la, t, _ in L3.s.reg.citeste() if t in ("ordin", "umplere", "decizie"))
assert min(b - a for a, b in zip(L3.cereri, L3.cereri[1:])) >= 6.9 and sum(1 for t in L3.cereri if pv(t)) < 30 * 5 * 3, "în ferestre rămâne numai cererea ușoară de evaluare"
x = L3.stare(); assert len(x["judecator"]) == 4 and "% de la pornire. Siguranță " in x["judecator"][0]["rezultat"] and L3.s.cont.verificari[4]["tranzactii"] > 50 and x["judecator"][1]["rezultat"] is None and len(x["curba"]) < 400 and x["surse"][0]["verdict"] and len(json.dumps(x)) < 200_000 and Cont(L3.s.reg.citeste()).valoare() == L3.s.cont.valoare()
# 12. o carte de ordine goală nu strică nimic; un rând care nu se poate socoti nu ajunge în registru; ce nu s-a închis la oprire se închide când revine cotația
L4 = Lume(tempfile.mkdtemp()); L4.m, L4.raspuns, L4.gol = L.m, RASP, {"PF_S1USD"}; L4.mergi(D1 + ORA); c = L4.s.cont; assert c.zile == {Z0 + 1: "scrisă"} and len(c.poz) == 3 and "PF_S1USD" not in c.poz and "PF_S1USD" not in c.umbra["trend_saptamanal"]["u"] and "PF_S2USD" in c.umbra["trend_saptamanal"]["u"]; c.verifica()
nr = L4.s.reg.ultimul()
try: L4.s._scrie(int(L4.t * 1000), [("evaluare", {"pret": {}, "btc": None}), ("umplere", {"id": 999, "pret": 1.0, "comision": 0.0})]); assert False
except KeyError: assert L4.s.stricat and L4.s.reg.ultimul() == nr
L4.porneste(); assert L4.s.cont.nr == nr and not L4.s.stricat and L4.s.cont.poz == c.poz and L4.s.cont.valoare() == c.valoare()
n = len(L4.cereri); L4.s.refa = True; L4.mergi(D1 + ORA + 15 * 60); assert len(L4.cereri) - n <= 5 and L4.s.refa, "în afara minutelor de lucru nu se cer cotații la 7 secunde"
regula.P["risc_piata"] = 9.0; L5 = Lume(tempfile.mkdtemp(), {"risc_pe_tranzactie_pct": 900}); L5.m = {k: 3.0 if k == "trend_btc_eth" else 0.0 for k in L.m}; L5.raspuns = lambda a: {"trend_btc_eth": tinta(XBT=.5, ETH=.5)}; L5.mergi(D1 + ORA); c = L5.s.cont; assert len(c.poz) == 2; L5.raspuns = None; L5.gol = {"PF_ETHUSD"}; L5.pret["PF_XBTUSD"] *= .8
L5.mergi(D1 + 2 * ORA + 30 * 60); assert c.oprit and set(c.poz) == {"PF_ETHUSD"} and not c.ordine; L5.gol = set(); L5.mergi(D1 + 3 * ORA + 30 * 60); assert not c.poz and L5.stare()["stare"] == "oprit"; c.verifica(); regula.P["risc_piata"] = regula_risc
class Mort:
    n = 0
    def __init__(s, *a, **k_): Mort.n += 1; s.stricat = Mort.n == 1
    def pas(s): raise KeyError("rând")
    def inchide(s): s.inchis = True
class Fara_asteptare(threading.Event):
    n = 0
    def wait(s, t): s.n += 1; return s.set() if s.n >= 3 else None
class FalsJ:
    def __init__(s): s.store, s.j = s, []
    def log(s, m, n): s.j.append(m)
from pariuai import config as CFG  # noqa: E402
RAD, CFG.ROOT = CFG.ROOT, Path(tempfile.mkdtemp()); (CFG.ROOT / "CONT_AI").write_text("1", encoding="utf-8"); fj, S0 = FalsJ(), M.Serviciu; M.Serviciu = Mort; M.ruleaza(fj, Path(tempfile.mkdtemp()), Fara_asteptare()); M.Serviciu = S0; CFG.ROOT = RAD; assert Mort.n == 2 and len(fj.j) == 1, "după o eroare la scriere serviciul se reface din registru, o singură dată; aceeași eroare intră în jurnal o dată la 30 de minute"
# 13. modelul 2 se antrenează o dată pe lună, noaptea, după alegerea zilei; o antrenare căzută se reia în noaptea următoare; reducerea unei surse lasă contul mai puțin investit, fără să mărească alta
L7 = Lume(tempfile.mkdtemp(), stari={"model2": {"stare": "in_cont", "reducere": 1}}); (L7.dosar / "cont_ai" / "model2").mkdir(); (L7.dosar / "cont_ai" / "model2" / "istoric.npz").write_bytes(b"x"); L7.m = {**L.m, "model2": .8}; L7.raspuns = lambda a: {"trend_btc_eth": tinta(XBT=.3, ETH=.3), "model2": {**tinta(S1=.15, S2=-.15), "pastrate": {}}}; AN = []; L7.bine = False; IAN = 20_819 * ZI
def antreneaza(a):
    AN.append((L7.t, a))
    class C:
        n = 0
        def stare(c, la):
            c.n += 1
            if c.n < 4: return None
            if not L7.bine: return 1, "memorie puțină"
            (Path(a["dosar"]) / f"model_{a['luna']}.json").write_text("{}"); return 0, {"luna": a["luna"], "bun": True, "randuri": 700_000, "zile": 3_420, "piete": 800, "corelatie": .97, "fata_de": "2026-12", "secunde": 60}
        def opreste(c): pass
    return C()
L7.antrenare = antreneaza; L7.mergi(IAN - 60); assert not AN and "din studiu" in L7.stare()["invatare"]["mesaj"] and "ianuarie 2027" in L7.stare()["invatare"]["mesaj"] and L7.stare()["invatare"]["ultima"] is None; c = L7.s.cont; assert aprox(c.scala["model2"] / c.scala["trend_btc_eth"], .8 / .5, 1e-9); b0 = abs(c.poz["PF_S1USD"]["u"]), abs(c.poz["PF_XBTUSD"]["u"])
(L7.s.dosar / "surse.json").write_text(json.dumps({"model2": {"stare": "in_cont", "reducere": .5}, "model": {"reducere": 7}, "finantare": {"stare": "alta"}}), encoding="utf-8"); L7.mergi(IAN + 6 * ORA); assert len(AN) == 1 and IAN + ORA <= AN[0][0] < IAN + 6 * ORA and 16 * 60 <= AN[0][0] % ORA < 43 * 60 and AN[0][1]["luna"] == "2027-01" and "nu a reușit" in L7.stare()["invatare"]["jurnal"][0]["text"] and any("antrenarea modelului 2" in j for j in L7.jurnal)
assert c.surse["model2"]["reducere"] == .5 and c.surse["model"]["reducere"] == 1 and c.surse["finantare"]["stare"] == "in_exercitiu" and aprox(abs(c.poz["PF_S1USD"]["u"]) / b0[0], .5, .02) and aprox(abs(c.poz["PF_XBTUSD"]["u"]) / b0[1], 1, .02), "jumătate din modelul 2, trendul neschimbat"; c.verifica()
L7.bine = True; L7.mergi(IAN + 4 * ZI); assert len(AN) == 2 and int(AN[1][0] // ZI) == 20_820 and L7.stare()["invatare"]["campion"] == "model2 2027-01" and "0,97" in L7.stare()["invatare"]["jurnal"][0]["text"] and "februarie 2027" in L7.stare()["invatare"]["mesaj"] and L7.stare()["invatare"]["ultima"] > IAN * 1000
# 14. o piață scoasă de Kraken nu rămâne în cont: se închide la ultimul preț știut, și în exercițiu, și în bani; una fără cotație dar cu contract rămâne
c = L7.s.cont; assert {"PF_S1USD", "PF_S2USD"} <= set(c.poz) and "PF_S1USD" in c.umbra["model2"]["u"]; L7.raspuns = None; n, v = c.exec["tranzactii"], c.valoare(); L7.scoase, L7.gol = {"PF_S1USD"}, {"PF_S2USD"}; L7.mergi(L7.t + ZI); assert "PF_S1USD" not in c.poz and "PF_S1USD" not in c.umbra["model2"]["u"] and "PF_S2USD" in c.poz and "PF_S2USD" in c.umbra["model2"]["u"] and "scos piața" in c.inchise[-1]["motiv"] and c.exec["tranzactii"] == n + 1 and aprox(c.valoare(), v, 2); c.verifica(); assert Cont(L7.s.reg.citeste()).valoare() == c.valoare()
# 14b. aplicația moare între alegere și ordine: la repornire ordinele pleacă în aceeași zi, o singură dată; o eroare trecătoare la trimitere se reia la pasul următor
trimite = M.Serviciu._trimite
def moare(*a, **k_): raise SystemError("cădere simulată")
def felurile(l): return [t for _, _, t, _ in l.s.reg.citeste()]
for repornita in (True, False):
    L8 = Lume(tempfile.mkdtemp()); L8.m, L8.raspuns, M.Serviciu._trimite = L.m, RASP, moare
    try: L8.mergi(D1 + ORA); assert False
    except SystemError: M.Serviciu._trimite = trimite
    assert felurile(L8)[-1] == "decizie" and L8.t < D1 + 20 * 60 and not L8.s.stricat; L8.t += 60
    if repornita: L8.porneste()
    L8.mergi(D1 + ORA); c = L8.s.cont; assert len(c.poz) == 4 and not c.ordine and felurile(L8).count("ordin") == 1 and felurile(L8).count("decizie") == 1, (repornita, "ordinele alegerii de azi nu așteaptă ziua de mâine")
    n = c.exec["tranzactii"]; L8.porneste(); L8.mergi(D1 + 3 * ORA); assert L8.s.cont.exec["tranzactii"] == n and felurile(L8).count("ordin") == 1; L8.s.cont.verifica()
# 14c. un preț rupt de o clipă nu urcă vârful, deci nici frâna nu se pune degeaba; o creștere care ține două evaluări îl urcă
c = L8.s.cont; v0, x = c.varf, L8.pret["PF_XBTUSD"]; L8.mergi(D1 + 4 * ORA - 5); L8.pret["PF_XBTUSD"] = x * 3; L8.t, L8.s.urm_cot = D1 + 4 * ORA + 1, 0.0; L8.s.pas(); assert c.curba[-1][1] > 1.2 * v0 and c.varf == v0, "o singură citire ruptă"
L8.pret["PF_XBTUSD"] = x; L8.mergi(D1 + 6 * ORA); assert c.varf < 1.001 * v0 and c.scadere(c.valoare()) < .01
r_ = ("evaluare", {"pret": {"PF_XBTUSD": x * 3}, "btc": None}); L8.s._scrie(int(L8.t * 1000), [r_, r_]); assert c.varf < 1.001 * v0, "două evaluări din aceeași clipă sunt o singură citire"
L8.t += 1; L8.pret["PF_XBTUSD"] = x * 1.05; L8.mergi(D1 + 9 * ORA); assert aprox(c.varf, max(v_[1] for v_ in c.curba[-2:]), 1) and c.varf > 1.005 * v0; L8.s.cont.verifica(); assert Cont(L8.s.reg.citeste()).varf == c.varf
# 14d. datele fixate la pornire: la 4 săptămâni se scrie o singură dată ce a adus așteptarea ordinelor; la 13 numai cum stă contul
def sari(l, z, sec=600): l.t = z * ZI + sec; l.porneste(); return l.s.cont          # aplicația a stat oprită până în ziua aceea
L9 = Lume(tempfile.mkdtemp()); L9.m, L9.raspuns = L.m, lambda a: {"trend_btc_eth": tinta(XBT=.4, ETH=.4)}; L9.mergi(D1 + ORA); L9.raspuns = None; x = L9.stare(); z0 = L9.s.cont.start // 1000 // ZI; J_ = lambda l: {q["saptamani"]: q for q in l.stare()["judecator"]}
assert [(q["saptamani"], q["sansa_minus_pct"], q["interval_pct"], q["prag_pct"], q["total_pct"], q["trece"], q["rezultat"]) for q in x["judecator"]] == [(4, 42, [-4.7, 7.6], None, None, None, None), (13, 36, [-7.8, 15.1], None, None, None, None), (26, 32, [-9.1, 22.9], -5.0, None, None, None), (52, 26, [-9.9, 36.2], 0.0, None, None, None)]
assert x["versiune"] == "c2" and x["cont"]["asteptat_an_pct"] == 12.5 and x["cont"]["regula_oprire"] == "Contul închide tot și se oprește la −20% față de vârf, la 26 de săptămâni dacă e sub −5% și la 52 de săptămâni dacă e sub zero. Repornește numai Cosmin." and x["executie"]["asteptare"]["propunere"] is None and x["executie"]["asteptare"]["verificare_la"] == x["judecator"][0]["data"] and "se vede dacă așteptarea" in x["executie"]["asteptare"]["text"]
c = sari(L9, z0 + 28); L9.mergi((z0 + 28) * ZI + 15 * 60 + 50); assert not c.verificari; e_ = dict(c.exec); L9.mergi((z0 + 28) * ZI + 2 * ORA); w = c.verificari[4]; assert set(c.verificari) == {4} and w["trece"] and w["tranzactii"] == e_["tranzactii"] == 2 and aprox(w["economisit_usd"], e_["economisit"], .006) and aprox(w["total_pct"], 100 * (w["valoare"] / 1e4 - 1), .006)
a_ = L9.stare()["executie"]["asteptare"]; assert e_["economisit"] < 0 and a_["propunere"] == "imediat" and a_["economisit_usd"] == w["economisit_usd"] and "a pierdut" in a_["text"] and "Propunere: ordinele să intre imediat." in a_["text"] and J_(L9)[4]["total_pct"] == w["total_pct"] and "de la pornire" in J_(L9)[4]["rezultat"] and felurile(L9).count("verificare") == 1
c.verificari[4] = {**w, "economisit_usd": 3.1, "economisit_t": .4}; from pariuai.cont_ai.stare import _asteptare  # noqa: E402
a_ = _asteptare(c); assert a_["propunere"] == "asteapta" and "a adus 3,10 USD, deci ordinele așteaptă în continuare. Diferența e mică și poate fi întâmplare." in a_["text"]; c.verificari[4] = w
# 14e. la 26 de săptămâni sub −5%: a doua citire confirmă, contul închide tot și se oprește; o singură citire greșită nu îl oprește; după repornirea lui Cosmin aceeași dată nu îl mai oprește
p_ = dict(L9.pret)
for x in ("PF_XBTUSD", "PF_ETHUSD"): L9.pret[x] *= .83
c = sari(L9, z0 + 91); L9.mergi((z0 + 91) * ZI + ORA); assert c.verificari[13]["trece"] and c.verificari[13]["total_pct"] < -5 and not c.oprit and len(c.poz) == 2, "la 13 săptămâni nu e niciun prag"
c = sari(L9, z0 + 182, 16 * 60 + 5); L9.s.pas(); assert not c.oprit and 26 not in c.verificari and L9.s.alarma; q_ = dict(L9.pret); L9.pret = p_; L9.t += 20; L9.s.urm_cot = 0; L9.s.pas(); assert c.verificari[26]["trece"] and not c.oprit and len(c.poz) == 2, "o singură citire greșită nu închide contul"
L10 = Lume(tempfile.mkdtemp()); L10.m, L10.raspuns = L9.m, lambda a: {"trend_btc_eth": tinta(XBT=.4, ETH=.4)}; L10.mergi(D1 + ORA); L10.raspuns = None; L10.pret = q_; c = sari(L10, z0 + 182); L10.mergi((z0 + 182) * ZI + ORA); w = c.verificari[26]; x = L10.stare()
assert set(c.verificari) == {4, 13, 26} and c.oprit and not c.poz and not c.ordine and w["trece"] is False and w["total_pct"] < -5 and c.scadere(c.valoare()) < .08 and x["stare"] == "oprit" and x["mesaj"].startswith("Oprit: la 26 de săptămâni contul e la −") and "sub pragul de −5%; judecătorul îl rejudecă. Repornește numai Cosmin." in x["mesaj"] and "sub pragul de −5%: contul s-a oprit." in J_(L10)[26]["rezultat"] and J_(L10)[26]["trece"] is False
f_ = felurile(L10); assert f_.count("verificare") == 3 and f_.count("oprire") == 1; (L10.s.dosar / "reporneste").write_text(""); L10.raspuns = lambda a: {"trend_btc_eth": tinta(XBT=.4, ETH=.4)}; L10.mergi((z0 + 184) * ZI); assert not c.oprit and len(c.poz) == 2 and felurile(L10).count("oprire") == 1; L10.raspuns = None
# 14f. la 52 de săptămâni sub zero contul se oprește; pe plus merge mai departe; un cont oprit deja primește numai rândul cu ce era; registrul recitit dă aceeași stare
c = sari(L10, z0 + 364); L10.mergi((z0 + 364) * ZI + ORA); assert c.oprit and c.verificari[52]["trece"] is False and not c.poz and "la 52 de săptămâni contul e la −" in c.oprit["motiv"] and ", sub zero; " in c.oprit["motiv"] and "sub zero: contul s-a oprit." in J_(L10)[52]["rezultat"]; k_ = Cont(L10.s.reg.citeste()); assert k_.verificari == c.verificari and k_.valoare() == c.valoare() and k_.exec == c.exec; c.verifica()
L9.pret = {x: v * 1.3 for x, v in p_.items()}; c = sari(L9, z0 + 364); L9.mergi((z0 + 364) * ZI + ORA); assert c.verificari[52]["trece"] and c.verificari[52]["total_pct"] > 0 and not c.oprit and len(c.poz) == 2; c.verifica()
L11 = Lume(tempfile.mkdtemp()); L11.mergi(D1 + 60); L11.s._scrie(int(L11.t * 1000), [("oprire", {"scadere_pct": 20.0, "motiv": "de probă"})]); L11.s.cont.capital *= 1.2; w = L11.s._verificari(L11.s.valoare() / 1.2, z0 + 182); assert [bool(m) for _, m in w] == [False, False, True]; L11.s.cont.capital /= 1.2
# 15. motorul: fără steag sau cu 0 nu pornește; cu 1 pornește firul; o eroare ajunge numai în jurnal și în pagină
from pariuai import engine as E  # noqa: E402
class Fals:
    def __init__(s): s.store, s.j, s.tickers = s, [], {}
    def log(s, m, n): s.j.append(m)
rad, S0, bat = E.config.ROOT, M.Serviciu, []; E.config.ROOT = Path(tempfile.mkdtemp()); f_ = E.config.ROOT / "CONT_AI"
def viu(*a, **k_): bat.append(threading.current_thread().name); raise SystemExit
M.Serviciu = viu; E.Engine._porneste_studii_separate(Fals()); f_.write_text("0", encoding="utf-8"); E.Engine._porneste_studii_separate(Fals()); f_.write_text("nu", encoding="utf-8"); E.Engine._porneste_studii_separate(Fals()); time.sleep(.5); assert not bat and not M.pornit()
f_.write_text("1\r\n", encoding="utf-8"); E.Engine._porneste_studii_separate(Fals()); t_ = time.time()
while not bat and time.time() - t_ < 120: time.sleep(.05)
assert bat == ["cont-ai"] and M.pornit(); M.Serviciu = S0
fa, stop, S0, d = Fals(), threading.Event(), M.Serviciu, Path(tempfile.mkdtemp())
def cade(*a, **k_): stop.set(); raise RuntimeError("amprenta nu se potrivește")
M.Serviciu = cade; M.ruleaza(fa, d, stop); M.Serviciu = S0; E.config.ROOT = rad; assert len(fa.j) == 1 and "amprenta" in fa.j[0] and M.raspuns(d)["stare"] == "oprit" and "amprenta" in M.raspuns(d)["mesaj"] and not list((d / "cont_ai").glob("*.tmp"))
s = "".join(p.read_text(encoding="utf-8") for p in M.DOSAR.rglob("*.py")); assert not any(x in s for x in ("AddOrder", "sendorder", "api_key", "api_secret", "ghic"))
# mărimile versiunii 3, cap la cap: prima alegere după trecerea de la o regulă veche își ia mărimea întreagă, iar contul nu deschide nimic sub 200 USD; istoricul rămâne
regula.P.update(pozitie_min_usd=200.0, marire=1.7); V = M.inghetat.INAINTE_DE_3[0]; d3 = tempfile.mkdtemp()
L3 = Lume(d3); L3.raspuns = lambda a: {"trend_btc_eth": tinta(XBT=.5, ETH=.5)}; L3.mergi(L3.t + 3 * ORA); assert L3.s.cont.ultima and not L3.s._intrare(L3.t, int(L3.t // ZI))["direct"], "la o versiune la fel, mărimea se mută numai joia"
L3.s.cont.versiuni.append([int(L3.t * 1000) + 1, V]); assert L3.s._intrare(L3.t, int(L3.t // ZI))["direct"], "prima alegere după versiunea 2 ia mărimea de pe istoric"
L3.s.cont.versiuni[-1][0] = L3.s.cont.ultima - 1; assert not L3.s._intrare(L3.t, int(L3.t // ZI))["direct"] and all(abs(o["du"]) * o["mij"] >= 199 for o in L3.s.cont.ordine.values())
print("OK contul AI: serviciul")
