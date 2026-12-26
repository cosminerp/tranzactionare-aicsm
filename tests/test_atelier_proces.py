"""Atelierul de la cerere la braț: coada, registrul, procesul, datele noi, brațele pe viu, paznicul. Bursa e inventată (un Kraken fals, în memorie), ceasul e al testului. Fără rețea adevărată."""
import json, os, shutil, sys, tempfile, threading, time, urllib.parse
from pathlib import Path
import numpy as np
R = Path(__file__).resolve().parents[1]; sys.path[:0] = [str(R), str(R / "tests")]
import _atelier_sintetic as SI  # noqa: E402
from pariuai import atelier as A  # noqa: E402
from pariuai.atelier import acoperire, aduce, brat, limbaj as L, panou as PN, registru  # noqa: E402
from pariuai.atelier.proces import Proces  # noqa: E402

ORA = 3_600_000; T0 = PN.INCEPUT * ORA; PLUS = 20 * 24
acoperire.MIN_CLASA = 100                                                                   # bursa inventată are numai 110 zile văzute
S, D, Z = SI.bursa(1, ore=SI.ORE + PLUS); radacina = Path(tempfile.mkdtemp(prefix="atelier_p_"))


class Ceas:
    """Ceasul testului; `la(zi, ora, s)` îl mută."""
    def __init__(s): s.t = 0
    def la(s, g, sec=20): s.t = T0 + g * ORA + int(sec * 1000); return s.t
    def ms(s): return int(s.t)
    def s(s_): return s_.t / 1000


class KrakenFals:
    """Răspunde ca API-ul public: instrumente, prețuri, lumânări (pe pagini de 300), analitice. Adevărul e în D și Z; nimic de după ceas."""
    def __init__(s, ceas, vii=None): s.ceas, s.cereri, s.vii, s.cade, s.alt = ceas, [], vii or [x for x in S if x != "PF_M05USD"], None, {}
    def __call__(s, url):
        u = urllib.parse.urlparse(url); q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}; p = u.path.strip("/").split("/"); s.cereri.append(url); assert u.netloc == "futures.kraken.com" and not A.fereastra(s.ceas.s())
        if s.cade: raise s.cade
        g = (s.ceas.ms() - T0) // ORA                                                       # ora în curs
        if p[-1] == "instruments": return json.dumps({"instruments": [{"symbol": x.lower() if k % 2 else x, "category": "xStocks" if x in SI.ACTIUNI else "DeFi", "tradeable": True} for k, x in enumerate(s.vii)] + [{"symbol": "PF_USDTUSD", "category": "Stablecoin"}, {"symbol": "FI_XBTUSD_270326"}]}).encode()
        if p[-1] == "tickers":
            o = []
            for x in s.vii:
                i = g - 1 - D[x]["t0"]
                if 0 <= i < len(D[x]["c"]): c = float(D[x]["c"][i]); o.append({"symbol": x, "last": c, "bid": c * .999, "ask": c * 1.001, "markPrice": c, "vol24h": float(D[x]["vol"][max(i - 23, 0):i + 1].sum()), "fundingRate": float(np.nan_to_num(D[x]["fin"][i])) * c, **s.alt.get(x, {})})
            return json.dumps({"tickers": o}).encode()
        if "trade" in p:
            x, d = p[4], D[p[4]]; a, b = int(q["from"]) // 3600 - PN.INCEPUT, (int(q["to"]) + 1) // 3600 - PN.INCEPUT; I = [i for i in range(max(a, d["t0"]), min(b, g + 1, d["t0"] + len(d["c"]))) if not d["gol"][i - d["t0"]]]; f = lambda k, i: str(float(d[k][i - d["t0"]]))  # noqa: E731
            return json.dumps({"candles": [{"time": (i + PN.INCEPUT) * ORA, "open": f("c", i), "high": f("h", i), "low": f("l", i), "close": f("c", i), "volume": f("vol", i)} for i in I[:300]], "more_candles": len(I) > 300}).encode()
        x, tip, a, pas = p[4], p[5], int(q["since"]) // 3600 - PN.INCEPUT, int(q["interval"]); j = S.index(x)
        if tip == "funding": assert pas == 3600; I = [i for i in range(max(a, D[x]["t0"]), min(g + 1, D[x]["t0"] + len(D[x]["c"])))]; v = {"relativeRate": [["0", "0", "0", str(float(D[x]["fin"][i - D[x]["t0"]]))] for i in I]}; t = [(i + PN.INCEPUT) * 3600 for i in I]
        else:
            nume = {"open-interest": "oi", "long-short-ratio": "raport_long", "future-basis": "prima", "liquidation-volume": "lichidari", "aggressor-differential": "agresor"}[tip]; I = [z for z in range(max(a // 24, 0), min(g // 24 + 1, len(Z["oi"])))]; w = [None if Z[nume][z, j] != Z[nume][z, j] else str(float(Z[nume][z, j])) for z in I]
            t = [(z * 24 + PN.INCEPUT) * 3600 for z in I]; v = [["0", "0", "0", y] for y in w] if nume == "oi" else {"basis": w} if nume == "prima" else w
        return json.dumps({"result": {"timestamp": t, "data": v, "more": False}}).encode()


def casa(nume, zi=SI.ZILE): d = radacina / nume; SI.scrie(d / "atelier" / "panou", S, D, Z, zi * 24); return d
def proces(d, ceas, kr, **k): opr = threading.Event(); return Proces(d / "atelier", net=aduce.Retea(get=kr, pe_s=1e9, oprire=opr, dormi=lambda s: None, ceas=ceas.s), ceas=ceas.ms, oprire=opr, **k)


B = {"nume": "O regulă de probă", "univers": {"clasa": "toate", "volum_min_usd": 50000, "cel_mult_piete": 40}, "cand": [{"serie": "volum_24h_raport", "op": ">", "prag": 1.2}], "sens": "LONG", "tine_ore": 8, "stop_pct": 5, "cel_mult_deodata": 10}
ceas = Ceas()

# 1. Fără istoric: refuz pe românește, nu eroare; nimic de făcut.
gol = radacina / "gol"; assert "istoric" in A.cere(B, "Claude", "", gol)["refuz"] and A.stare(gol)["stare"] == "fara_istoric" and A.rezultat("x", gol) is None and A.rezultate(0, gol) == [] and A.de_facut(gol / "atelier", 0) == [] and len(A.descriere(gol)) > 3000 and not gol.exists()

# 2. Cererea: la rând, o singură dată; motivul refuzului; 24 pe zi, de la toți.
g0 = SI.ORE + 27; t = ceas.la(g0 + next(k for k in range(5) if not A.fereastra((T0 + (g0 + k) * ORA) / 1000 + 20)) + 0); g0 = (t - T0) // ORA; d = casa("a"); a = A.cere(B, "Claude", "mecanismul: volum", d, t); assert a["stare"] == "asteapta" and len(a["id"]) == 16
assert A.cere({**B, "nume": "Alt nume"}, "Cosmin", "", d, t) == a and "Sensul" in A.cere({**B, "sens": "sus"}, "Claude", "", d, t)["refuz"] and len(A.stare(d)["in_coada"]) == 1 and A.rezultat(a["id"], d)["text"] == "Așteaptă la rând." and "coada" in A.de_facut(d / "atelier", t)
for k in range(23): assert "id" in A.cere({**B, "tine_ore": 10 + k}, "Claude", "", d, t + 1 + k), k
assert "24" in A.cere({**B, "tine_ore": 99}, "Claude", "", d, t)["refuz"]

# 3. Procesul: ia coada, socotește, judecă, scrie. Un fișier stricat în coadă nu oprește nimic. Fără rețea, simulările merg oricum.
(d / "atelier" / "coada" / "1_stricat.json").write_text("{rupt", encoding="utf-8"); (d / "atelier" / "coada" / "2_altceva.json").write_text('{"id": 3}', encoding="utf-8"); kr = KrakenFals(ceas); kr.cade = OSError("fără rețea"); p = proces(d, ceas, kr); vazute_ = []; sim_ = p.simuleaza
def simuleaza_(x): sim_(x); s = A.stare(d); vazute_.append({"in_coada": len(s["in_coada"])})
p.simuleaza = simuleaza_; n = p.ruleaza(); p.inchide()
x = A.rezultat(a["id"], d); assert n == 2 and vazute_[0]["in_coada"] == 23 and vazute_[-1]["in_coada"] == 0 and x["stare"] == "gata" and x["nr"] == 1 and x["cine"] == "Claude" and x["simulare"]["n"] > 100 and set(x["simulare"]) == {"n", "net_pb", "t", "ascuns", "trece", "pe_activ"} and x["simulare"]["pe_activ"] == 0 and x["rezultat"]["vazut"]["pe_ani"] and "pb pe tranzacție după costuri" in x["text"] and "ascuns" not in x and not list((d / "atelier" / "coada").iterdir())
st = A.stare(d); assert st["cerute"] == 24 and st["stare"] == "gata" and st["lucreaza"] is None and st["in_coada"] == [] and st["prag_t"] == round((2 * np.log(24)) ** .5, 2) and st["ultima"]["simulare"] and len(st["serii"]) == len(L.SERII) and "nu au venit" in st["eroare_zi"] and len(A.rezultate(0, d)) == 24 and A.rezultate(t, d) == []
with registru.Registru(d / "atelier") as r_: ascuns = json.loads(r_.una("SELECT ascuns FROM simulari WHERE id=?", a["id"])["ascuns"])["ascuns"]; assert ascuns["n"] >= 20 and sorted(y["nr"] for y in r_.toate("SELECT nr FROM simulari")) == list(range(1, 25))
assert str(ascuns["net_pb"]) not in json.dumps(x) and str(ascuns["net_pb"]) not in json.dumps(st)                            # cifra ascunsă nu iese nicăieri
assert A.cere(B, "Claude", "", d, t) == {"id": a["id"], "stare": "gata", "veche": True} and "refuz" in A.cere({**B, "tine_ore": 99}, "Claude", "", d, t) and "id" in A.cere({**B, "tine_ore": 99}, "Claude", "", d, t + 86_400_000)      # ziua următoare se poate din nou
t = ceas.la(g0 + 24); kr.cade = OSError("fără rețea"); p = proces(d, ceas, kr, limita_s=-1.0); p.ruleaza(); p.inchide(); y = A.rezultat(L.amprenta(L.verifica({**B, "tine_ore": 99})), d); assert y["stare"] == "esec" and "secunde de calcul" in y["text"] and "id" in A.cere({**B, "tine_ore": 99}, "Claude", "", d, t)    # prea mult calcul: eșec spus, se poate cere din nou

# 3b. O oprire la mijloc (testele supraveghetorului, o fereastră, o cădere): ce a intrat deja în registru se termină la pornirea următoare, fără să mai fie cerut.
d = casa("a2"); ids = [A.cere({**B, "tine_ore": 20 + k}, "Claude", "", d, t + k)["id"] for k in range(3)]; p = proces(d, ceas, kr); sim_ = p.simuleaza; p.simuleaza = lambda x: (sim_(x), p.oprire.set()); assert p.ruleaza() == 1; p.inchide()
assert [A.rezultat(i, d)["stare"] for i in ids] == ["gata", "asteapta", "asteapta"] and not list((d / "atelier" / "coada").iterdir()) and len(A.stare(d)["in_coada"]) == 2 and "coada" in A.de_facut(d / "atelier", t)
p = proces(d, ceas, kr); p.oprire.set(); puls_ = p.R.una("SELECT * FROM simulari WHERE id=?", ids[1])
try: p.simuleaza(puls_); raise AssertionError
except aduce.Oprit: assert A.rezultat(ids[1], d)["stare"] == "asteapta"                      # oprită în mijlocul calculului: înapoi la rând
p.inchide(); s_ = json.loads((d / "atelier" / "stare.json").read_text(encoding="utf-8")); s_.update(in_coada=[], lucreaza={"id": ids[1]}); registru.scrie_json(d / "atelier" / "stare.json", s_); assert "coada" in A.de_facut(d / "atelier", t)         # calculatorul s-a stins cât calcula
p = proces(d, ceas, kr); p.ruleaza(); p.inchide(); assert [A.rezultat(i, d)["stare"] for i in ids] == ["gata"] * 3 and sorted(A.rezultat(i, d)["nr"] for i in ids) == [1, 2, 3] and "coada" not in A.de_facut(d / "atelier", t)

vechi_ = A.rezultat(ids[0], d); registru.scrie_json(d / "atelier" / "coada" / f"{t}_{ids[0]}.json", {"id": ids[0], "regula": L.verifica({**B, "tine_ore": 20}), "cine": "altul", "de_ce": "", "ceruta_la": t + 5}); p = proces(d, ceas, kr); p.ruleaza(); p.inchide(); assert A.rezultat(ids[0], d) == vechi_        # o cerere rămasă în dosar după o cădere nu șterge rezultatul și nu ia alt număr

# 3c. Fără destul istoric: refuz pe loc, cu motivul și cu ce se poate cere în loc; nu intră la rând și nu se numără. Înainte de prima numărătoare (o versiune mai veche a lăsat starea fără ea) nu se refuză nimic, dar procesul pornește singur ca să o facă.
ACT = {**B, "nume": "Duminica, la acțiuni", "univers": {"clasa": "actiuni", "volum_min_usd": 50000, "cel_mult_piete": 40}, "cand": [{"serie": "ziua", "op": "=", "prag": 6}, {"serie": "pret_abateri_24h", "op": ">", "prag": .1}], "stop_pct": None}
d = casa("ac"); veche_ = {"serii": list(L.SERII), "panou_la": t, "panou_incercat_la": t, "scris_la": t}; registru.scrie_json(d / "atelier" / "stare.json", veche_); assert A.de_facut(d / "atelier", t) == ["coada"]; p = proces(d, ceas, kr); p.ruleaza(); p.inchide(); st = A.stare(d)
assert A.de_facut(d / "atelier", t) == [] and st["istoric"] == ["baza_1.npz"] and sum(st["acoperire"]["contract"]["toate"][0]["z"]) == 110 and st["piete_istoric"] == len(S) and st["cerute"] == 0
x = A.cere(ACT, "Claude", "", d, t); assert set(x) == {"refuz", "de_la"} and x["refuz"].startswith("Prea puțin istoric: clasa „actiuni” are 110 zile de istoric văzut la 50.000 USD pe zi, dar regula poate intra numai în ") and "de pe la" in x["refuz"] and x["de_la"] > t / 1000 and not list((d / "atelier" / "coada").glob("*")) and A.stare(d)["in_coada"] == [], x
# una care trece de verificarea de pe loc (aici: starea nu are încă numărătoarea), dar nu are cum să fie judecată: procesul spune același lucru, fără calcul și fără număr de ordine
registru.scrie_json(d / "atelier" / "stare.json", veche_); i = A.cere(ACT, "Claude", "", d, t)["id"]; j = A.cere({**B, "tine_ore": 11}, "Claude", "", d, t + 1)["id"]; p = proces(d, ceas, kr); p.ruleaza(); x, y = A.rezultat(i, d), A.rezultat(j, d)
assert x["stare"] == "esec" and x["nr"] is None and x["simulare"] is None and x["trece"] is None and x["text"].startswith("Nu s-a putut calcula: Prea puțin istoric: clasa „actiuni”") and x["rezultat"]["de_la"] > t / 1000 and x["urmatoarea"] == int(1000 * x["rezultat"]["de_la"]) and y["stare"] == "gata" and y["nr"] == 1, x
# fișiere noi de istoric: cele care nu avuseseră din ce fi judecate se refac acum, nu peste trei luni, și își păstrează numărul de ordine; celelalte își așteaptă data
RARA = {**B, "nume": "Prea rară", "tine_ore": 5, "cand": [{"serie": "pret_abateri_24h", "op": ">", "prag": 50}]}; k_ = A.cere(RARA, "Claude", "", d, t + 2)["id"]; p.ruleaza(); x = A.rezultat(k_, d); assert x["nr"] == 2 and x["simulare"]["n"] == 0 and "condițiile nu se potrivesc niciodată împreună" in x["text"] and x["urmatoarea"] == t + 90 * 86_400_000; p.inchide()
SI.scrie(d / "atelier" / "panou", S[:3], D, {k: x[:, :3] for k, x in Z.items()}, SI.ORE, nume="baza_2.npz"); assert A.de_facut(d / "atelier", t + 60_000) == ["coada"]; t = ceas.la((t - T0) // ORA, 300); p = proces(d, ceas, kr); p.ruleaza(); x, z, w_ = A.rezultat(k_, d), A.rezultat(j, d), A.rezultat(i, d); p.inchide()
assert w_["stare"] == "esec" and w_["gata_la"] == t and w_["nr"] is None                       # și cea refuzată se încearcă din nou; tot nu are destul
assert x["gata_la"] == t and x["nr"] == 2 and len(x["istoric"]) == 2 and z["gata_la"] == y["gata_la"] and len(z["istoric"]) == 1 and A.stare(d)["istoric"] == ["baza_1.npz", "baza_2.npz"] and A.de_facut(d / "atelier", t) == []
acoperire.MIN_ZILE = 5; t = ceas.la((t - T0) // ORA + 24 * 200, 400); t += 2 * ORA * A.fereastra(t / 1000); ceas.t = t; registru.scrie_json(d / "atelier" / "stare.json", {**A.stare(d), "panou_la": t, "panou_incercat_la": t}); assert A.de_facut(d / "atelier", t) == ["rezerva"]; p = proces(d, ceas, kr); p.ruleaza(); w_ = A.rezultat(i, d); p.inchide(); acoperire.MIN_ZILE = 20
assert w_["stare"] == "gata" and w_["nr"] == 3 and w_["simulare"]["n"] > 0 and w_["urmatoarea"] == t + 90 * 86_400_000, w_                                                                         # la data ei, când are destul istoric, se calculează singură și abia atunci primește număr
# un rezultat pe activul de bază se spune ca atare, cu cifrele lui
with registru.Registru(d / "atelier", scrie=True) as r_:
    v_ = json.loads(r_.una("SELECT rezultat FROM simulari WHERE id=?", j)["rezultat"]); v_.update(pe_activ={"n": 1540, "zile": 700, "net_pb": -3.2, "t": -.8, "de_la": "2022-04-01", "ce": ["PF_XAGUSD", "PF_XAUUSD"]}, pe_contract={"n": 21, "net_pb": 4.0, "t": .2}); r_.db.execute("UPDATE simulari SET rezultat=? WHERE id=?", (json.dumps(v_), j))
x = A.rezultat(j, d); assert x["simulare"]["pe_activ"] == 1540 and "Din ele, 1.540 sunt pe activul de bază, nu pe contractul Kraken (argintul (fondul SLV), aurul (PAXG, de pe Binance)): net −3,2 pb, t −0,80; pe contract, 21, net 4,0 pb." in x["text"], x["text"]

# 4. Datele noi: tot ce lipsește de la bursă, exact; pe disc la fel ca în memorie; o piață nouă intră, una scoasă iese; se reia după o întrerupere.
d = casa("b"); kr = KrakenFals(ceas); g1 = SI.ORE + 5 * 24 + 1; x = D["PF_QQQXUSD"]; PN.scrie(d / "atelier" / "panou" / "activ_1.npz", ["PF_QQQXUSD"], ["indici"], [False], [0], *([x[k][:SI.ORE]] for k in ("c", "h", "l")), [1 / x["c"][:SI.ORE]], [np.full(SI.ORE, np.nan)], {k: np.full((1, 1), np.nan, "f4") for k in PN.ZILNICE}, 0, {"PF_QQQXUSD": [2000]})      # cu un activ de bază în panou, aducerea zilnică merge la fel
while A.fereastra((T0 + g1 * ORA) / 1000 + 1500) or A.fereastra((T0 + g1 * ORA) / 1000 + 3000): g1 += 1
x = D["PF_M10USD"]; k = g1 - x["t0"]; x["gol"][k - 3:k] = True; x["vol"][k - 3:k] = 0                       # o piață vie, fără nicio tranzacție în ultimele trei ore: același preț, volum zero, până la zi
for q in ("c", "h", "l"): x[q][k - 3:k] = x["c"][k - 4]
t = ceas.la(g1, 1500); assert "zi" in A.de_facut(d / "atelier", t); p = proces(d, ceas, kr); p.ruleaza(); st = A.stare(d); assert st["panou_la"] == t and st["ultima_aducere"]["piete"] == len(S) - 1 and not st.get("eroare_zi") and "zi" not in A.de_facut(d / "atelier", t + ORA) and "zi" in A.de_facut(d / "atelier", t + 24 * ORA)
for P in (p.P, PN.Panou(d / "atelier" / "panou")):
    m = P.nr["PF_QQQXUSD*"]; assert P.ora_max == g1 and P.activ[m] and P.activ.sum() == 1 and not P.vii[m] and len(P.c[m]) == SI.ORE and P.schimbari[m] == [2000] and "PF_QQQXUSD*" not in SI.piete_din(d / "atelier" / "panou" / "coada.npz") and not any("QQQXUSD*" in u or "QQQXUSD%2A" in u for u in kr.cereri)
    for s in S:
        m, x = P.nr[s], D[s]; k = min(g1 - x["t0"], len(x["c"])); c = P.c[m]
        if s == "PF_M05USD": assert not P.vii[m] and len(c) == 3500; continue
        assert len(c) == k and np.allclose(c, x["c"][:k], rtol=1e-6), s
        assert np.allclose(P.h[m], x["h"][:k], rtol=6e-5) and np.allclose(P.l[m], x["l"][:k], rtol=6e-5) and np.allclose(P.v[m], (x["vol"] * x["c"])[:k], rtol=8e-4)
        f = P.fin[m]; ok = np.isfinite(f); assert ok[-24 * 4:].mean() > .9 and np.allclose(f[ok], x["fin"][:k][ok], atol=2e-9); j = S.index(s); z = g1 // 24
        for q in ("oi", "raport_long", "prima", "lichidari", "agresor"): assert np.allclose(P.zi[q][SI.ZILE:z, m], Z[q][SI.ZILE:z, j], rtol=1e-6) and np.isnan(P.zi[q][z:, m]).all(), (s, q)
p.inchide(); assert len(kr.cereri) < 400
t = ceas.la(g1 + 24, 1500); t += 6 * ORA * A.fereastra(t / 1000); ceas.t = t; noua = dict(D["PF_M03USD"]); D["PF_NOUAUSD"] = {**{k: v[-(PLUS - 5 * 24):] for k, v in noua.items() if k != "t0"}, "t0": SI.ORE + 5 * 24}; S.append("PF_NOUAUSD"); Z = {k: np.hstack([x, x[:, [3]]]) for k, x in Z.items()}
kr = KrakenFals(ceas, [s for s in S if s not in ("PF_M05USD", "PF_M04USD")]); p = proces(d, ceas, kr); vechi = kr.__call__; stop = p.oprire; p.net.get = lambda u: (stop.set() if len(kr.cereri) == 60 else None, vechi(u))[1]; p.ruleaza(); assert p.st["ultima_aducere"]["oprit"] and p.st["panou_la"] < t and "zi" in A.de_facut(d / "atelier", t + 60_000); facute_ = p.st["zi_inceputa"]["piete"]; assert 5 < len(facute_) < 15 and p.st["zi_inceputa"]["la"] == t; inc_ = t; p.inchide()                                            # se reia repede, nu peste două ore
t = ceas.la((t - T0) // ORA + 3, 1500); t += 2 * ORA * A.fereastra(t / 1000); ceas.t = t; kr.cereri.clear(); p = proces(d, ceas, kr); p.ruleaza(); P = p.P; m = P.nr["PF_NOUAUSD"]; assert not [u for u in kr.cereri if any(f"/{s}/" in u for s in facute_)] and all(any(f"/{s}/" in u for u in kr.cereri) for s in kr.vii if s not in facute_)      # continuă de unde a rămas
assert len(P.activ) == len(P.S) == P.med.shape[1] and not P.activ[m] and P.activ.sum() == 1 and p.st["piete_istoric"] == len(S)
assert p.st["panou_la"] == inc_ and p.st["zi_inceputa"] is None and P.clase[m] == "monede" and P.t0[m] == SI.ORE + 5 * 24 and P.vii[m] and not P.vii[P.nr["PF_M04USD"]] and np.allclose(P.c[m], D["PF_NOUAUSD"]["c"][:len(P.c[m])], rtol=1e-6); p.inchide()
kr = KrakenFals(ceas); L_ = proces(casa("pag"), ceas, kr).net.lumanari("PF_M01USD", 100, 1300); assert L_[0] == 100 and len(L_[1]) == 1200 and np.allclose(L_[1], D["PF_M01USD"]["c"][100:1300]) and len(kr.cereri) == 4                       # paginile de lumânări, puse cap la cap
d6 = casa("d6"); g6 = next(g for g in range(g1, g1 + 9) if A.fereastra((T0 + (g + 1) * ORA) / 1000) and not A.fereastra((T0 + g * ORA) / 1000 + 3000)); ceas.la(g6, 3000); kr = KrakenFals(ceas); p = proces(d6, ceas, kr); p.net.get = lambda u, k_=kr: (k_(u), ceas.la(g6, 3500) if len(k_.cereri) == 20 else None)[0]
p.ruleaza(); assert len(kr.cereri) == 20 and p.st["ultima_aducere"]["oprit"] and not p.st.get("panou_la"); p.inchide()                                                                           # o fereastră începută în mijlocul aducerii: nicio cerere după ea
g2 = next(g for g in range(g1, g1 + 6) if A.fereastra((T0 + g * ORA) / 1000 + 5)); ceas.la(g2, 5); kr = KrakenFals(ceas); p = proces(d, ceas, kr); A.cere(B, "Claude", "", d, ceas.ms()); assert p.ruleaza() == 0 and not kr.cereri and A.stare(d)["in_coada"]; p.inchide()                  # fereastra P+V: nici rețea, nici calcul
assert all(A.fereastra(1798074000 + 18000 * k + x) for k in (-3, 0, 7) for x in (-179, 0, 899)) and not any(A.fereastra(1798074000 + 18000 * k + x) for k in (0, 7) for x in (-181, 901, 9000)) and A.fereastra(1798074000 - 200, 60)

# 5. Brațul viu: intră la „ask”, iese la „bid” la ora lui, cu comision, finanțare și acoperire; stopul; locurile; semnalele pentru contul curajos.
S.remove("PF_NOUAUSD"); Z = {k: x[:, :-1] for k, x in Z.items()}; d = casa("c"); g = SI.ORE + 2
while any(A.fereastra((T0 + (g + k) * ORA) / 1000 + 20) for k in range(4)): g += 1
R1 = L.verifica({"nume": "Mereu, monede mari", "univers": {"clasa": "mari", "volum_min_usd": 50000, "cel_mult_piete": 5}, "cand": [{"serie": "varsta_zile", "op": ">", "prag": 1}], "sens": "SHORT", "tine_ore": 2, "acoperire": "btc", "cel_mult_deodata": 4})
R2 = L.verifica({"nume": "Cu stop strâns", "univers": {"clasa": "mari", "volum_min_usd": 50000, "cel_mult_piete": 3}, "cand": [{"serie": "varsta_zile", "op": ">", "prag": 1}], "sens": "LONG", "tine_ore": 100, "stop_pct": .3, "cel_mult_deodata": 1})
rez = {"net_pb": 12.0, "vazut": {"n": 500, "zile": 90, "piete": 5, "net_pb": 12.0, "t": 3.3, "abatere_pb": 300.0}, "n": 500, "t": 3.3}; kr = KrakenFals(ceas); t = ceas.la(g); p = proces(d, ceas, kr); p.st.update(panou_la=t, panou_incercat_la=t, ora_facuta=0)
for q in (R1, R2):
    p.R.adauga({"id": L.amprenta(q), "regula": q, "cine": "Claude", "de_ce": "", "ceruta_la": t}); p.R.gata(L.amprenta(q), {**rez, "trece": True, "nr": 1, "ascuns": "trece", "date_pana": "", "prag_t": 2, "de_ce_nu": [], "vazut_pana": "2022-01-01"}, {}, 1, t); p.R.porneste_brat(L.amprenta(q), q, rez, t)
p.scrie_stare(); assert "ora" in A.de_facut(d / "atelier", t) and "ora" not in A.de_facut(d / "atelier", t - 16_000); p.ruleaza(); st = A.stare(d); assert st["ora_facuta"] == t // ORA and "ora" not in A.de_facut(d / "atelier", t + 60_000) and "ora" in A.de_facut(d / "atelier", t + ORA)
b1, b2 = st["brate"]; assert b1["capital"] == 1000 and len(b1["deschise"]) == 4 and len(b2["deschise"]) == 1 and all(x["sens"] == -1 and x["usd"] == 250 and abs(x["pret_in"] / (D[x["piata"]]["c"][g - 1 - D[x["piata"]]["t0"]] * .999) - 1) < 1e-9 and x["pana_la"] == t + 2 * ORA for x in b1["deschise"]) and b2["deschise"][0]["usd"] == 1000
sm = json.loads((d / "atelier" / "semnale.json").read_text(encoding="utf-8")); assert len(sm["semnale"]) == 5 and len(sm["deschise"]) == 5 and all(x["la"] == t and x["valabil_pana"] == t + 600_000 and x["mu_pb"] == 12 and x["sd_pb"] == 300 and x["n"] == 500 and x["t"] == 3.3 and x["t_corectat"] == round((3.3 ** 2 - 2 * np.log(2)) ** .5, 2) and x["de_ce"].startswith("Când") for x in sm["semnale"]) and len({x["id"] for x in sm["semnale"]}) == 5
prime = {x["piata"]: x for x in b1["deschise"]}; stop = b2["deschise"][0]
for k in (1, 2): t = ceas.la(g + k); p.ruleaza()
rand = p.R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NOT NULL", L.amprenta(R1)); assert len(rand) == 4 and {x["motiv"] for x in rand} == {"timp"} and len(p.R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", L.amprenta(R1))) == 4                  # a ieșit și a intrat din nou la aceeași oră
btc = D["PF_XBTUSD"]
for x in rand:
    c = D[x["piata"]]; i = g - 1 - c["t0"]; pi, po = c["c"][i] * .999, c["c"][i + 2] * 1.001; f = c["fin"][i + 1:i + 3].sum(); n = -(po / pi - 1) + f - .0012
    if x["piata"] != "PF_XBTUSD": n += btc["c"][g + 1] * .999 / (btc["c"][g - 1] * 1.001) - 1 - btc["fin"][g:g + 2].sum() - .0012
    assert abs(x["net_pb"] - 1e4 * n) < .2 and abs(x["net_usd"] - 250 * n) < .01 and x["deschisa_la"] == T0 + g * ORA + 20_000, (x, 1e4 * n)
x = p.R.una("SELECT * FROM brat_tranzactii WHERE brat=? ORDER BY nr LIMIT 1", L.amprenta(R2)); c = D[x["piata"]]; i = g - c["t0"]; pi = c["c"][i - 1] * 1.001; ps = pi * .997; rau = [min(c["l"][i], c["c"][i] * .999), min(c["l"][i + 1], c["c"][i + 1] * .999)]; k = next(k for k in (0, 1) if rau[k] <= ps); assert x["motiv"] == "stop" and abs(x["pret_out"] - (ps + .1 * (rau[k] - ps))) < 1e-6 * pi and x["inchisa_la"] == T0 + (g + k + 1) * ORA + 20_000

# 5b. Cititorul din contul curajos: ia fiecare semnal o singură dată, numai cât e proaspăt, numai fără acoperire; și după o repornire.
from pariuai.curajos import cititori, convingere  # noqa: E402
gasite = [c for c in cititori.gaseste(lambda *a: (_ for _ in ()).throw(AssertionError(a))) if c.id == "atelier"]; assert len(gasite) == 1
f_ = d / "atelier" / "semnale.json"; semn = [{**x, "la": 1000, "valabil_pana": 601_000, "tine_pana": 8 * ORA} for x in sm["semnale"]]; pune = lambda L_, **k: registru.scrie_json(f_, {"versiune": 1, "semnale": L_, **k})  # noqa: E731
C_ = gasite[0]({s: None for s in S}, d / "curajos", {}); assert C_.fisier == f_; f_.unlink(); assert list(C_.la_secunda(10)) == []; f_.write_text("{rupt", encoding="utf-8"); assert list(C_.la_secunda(3000)) == []
pune(semn); o = C_.la_secunda(5000); lb = [x for x in semn if x["acoperire"] == "nimic"]; assert len(o) == len(lb) == 1 and isinstance(o[0], convingere.Oportunitate) and o[0].fel.startswith("atelier.Cu stop strâns [") and o[0].sens == 1 and o[0].mu_pb == 12 and o[0].stop_pb == 30 and abs(o[0].orizont_s - (8 * ORA - 5000) / 1000) < 1e-6 and o[0].n_dovezi == 500 and o[0].t_ms == 5000 and o[0].pret_max > lb[0]["pret"]
assert list(C_.la_secunda(5500)) == [] and list(C_.la_secunda(9000)) == []; pune(semn, x=1); assert list(C_.la_secunda(12000)) == []                                                    # același semnal, fișier rescris: nu se ia a doua oară
D_ = gasite[0]({s: None for s in S}, d / "curajos", {"date": d}); D_.reia(json.loads(json.dumps(C_.stare()))); assert list(D_.la_secunda(12000)) == []
E_ = gasite[0]({s: None for s in S}, d / "curajos", {"date": d}); assert list(E_.la_secunda(601_000)) == []; pune([{**lb[0], "stop_pct": None, "t_corectat": .4, "sens": -1}], y=2); o = E_.la_secunda(4000 + 600_000 - 5000); assert len(o) == 1 and o[0].stop_pb == 1200 and o[0].n_dovezi == 0 and o[0].t_sursa is None and o[0].sens == -1 and o[0].pret_max < lb[0]["pret"]
pune([{**lb[0], "piata": "PF_NICIUNA"}, {**lb[0], "mu_pb": -3}, {**lb[0], "mu_pb": None}]); assert list(gasite[0]({s: None for s in S}, d / "curajos", {"date": d}).la_secunda(5000)) == []

# 5c. Barele puse la oră din prețuri (fără maxime și minime adevărate) sunt înlocuite de prima aducere zilnică, oricâte zile au trecut.
P = p.P; m = P.nr["PF_M01USD"]; x = D["PF_M01USD"]; k = g + 2 - x["t0"]; assert len(P.c[m]) == k and not np.allclose(P.h[m][-2:], x["h"][k - 2:k], rtol=6e-5); d5 = casa("c5"); q = proces(d5, ceas, kr); Q = q.P; ap = SI.ORE + 40 - x["t0"]; Q.adauga(m, SI.ORE, x["c"][ap - 40:ap] * 1.01, x["c"][ap - 40:ap] * 1.01, x["c"][ap - 40:ap] * 1.01, np.ones(40)); Q.aseaza()
g5 = next(k for k in range(SI.ORE + 40, SI.ORE + 60) if not A.fereastra((T0 + k * ORA) / 1000 + 1500)); t5 = ceas.la(g5, 1500); aduce.adu_la_zi(Q, q.net, g5, SI.ORE); k = min(g5 - x["t0"], len(Q.c[m])); assert np.allclose(Q.h[m][:k], x["h"][:k], rtol=6e-5) and np.allclose(Q.c[m][:k], x["c"][:k], rtol=1e-6); q.inchide()

# 6. Lumea se strică: prețuri lipsă → ora se sare; o cincime pierdută → brațul se oprește și regula merge în rezervă.
kr.cade = OSError("fără rețea"); g += 3
while A.fereastra((T0 + g * ORA) / 1000 + 20): g += 1
t = ceas.la(g); p.ruleaza(); assert "nu au venit" in p.st["eroare_ora"] and p.st["ora_facuta"] == t // ORA; kr.cade = None; i1 = L.amprenta(R1); p_ = p.R.una("SELECT pornit_la FROM brate WHERE id=?", i1)["pornit_la"]
pierde = lambda usd, la, id_=i1, pr=p: pr.R.db.execute("INSERT INTO brat_tranzactii(brat, piata, sens, usd, deschisa_la, pret_in, pana_la, inchisa_la, net_pb, net_usd) VALUES (?, 'PF_XBTUSD', 1, 250, ?, 1, 1, ?, -8000, ?)", (id_, la, la + 1, usd))  # noqa: E731
def urmatoarea_ora():
    global g, t
    g += 1
    while A.fereastra((T0 + g * ORA) / 1000 + 20): g += 1
    t = ceas.la(g); p.ruleaza(); return A.stare(d)
pierde(-900, p_ - 10); st = urmatoarea_ora(); assert len(st["brate"]) == 2                    # o pierdere dinaintea pornirii de acum nu îl oprește
pierde(-201, p_ + 10); g += 1
while A.fereastra((T0 + g * ORA) / 1000 + 20): g += 1
t = ceas.la(g); p.ruleaza(); st = A.stare(d); assert [b["nume"] for b in st["brate"]] == ["Cu stop strâns"] and [x["nume"] for x in st["rezerva"]] == ["Mereu, monede mari"] and not p.R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", i1)
x = A.rezultat(i1, d); assert x["brat"] == "oprit" and "a pierdut o cincime" in x["text"] and x["trece"] and x["rezerva"] and x["urmatoarea"] == t + 30 * 24 * ORA
# refacerea o găsește iar bună: brațul pornește din nou și nu se mai oprește din pricina pierderilor vechi
p.R.gata(i1, {**rez, "trece": True, "nr": 1, "ascuns": "trece", "date_pana": "", "prag_t": 2, "de_ce_nu": [], "vazut_pana": "2022-01-01"}, {}, 1, t); assert p.R.da_brate(t) == 1; st = urmatoarea_ora(); b = next(b for b in st["brate"] if b["id"] == i1)
assert b["porniri"] == 2 and b["tranzactii"] == 0 and b["net_usd"] == 0 and len(b["deschise"]) == 4 and A.rezultat(i1, d)["brat"] == "viu" and len(urmatoarea_ora()["brate"]) == 2; pierde(-201, t + 1); assert len(urmatoarea_ora()["brate"]) == 1

# 6b. Cele 12 locuri: a treisprezecea regulă care trece așteaptă, spune asta, și primește braț când se eliberează unul; un braț a cărui regulă nu mai trece cedează locul; pozițiile lui se închid, chiar dacă nu mai e niciun braț viu.
bun = lambda t_, trece=True: {**rez, "trece": trece, "t": t_, "nr": 1, "ascuns": "trece", "date_pana": "", "prag_t": 2, "de_ce_nu": [] if trece else ["probă"], "vazut_pana": "2022-01-01"}  # noqa: E731
reguli = [L.verifica({**R2, "nume": f"Regula {k:02d}", "tine_ore": 200 + k}) for k in range(14)]; nr_ = {}
for k, q in enumerate(reguli): nr_[k] = L.amprenta(q); p.R.adauga({"id": nr_[k], "regula": q, "cine": "Claude", "de_ce": "", "ceruta_la": t}); p.R.gata(nr_[k], bun(3.3), {}, 1, t + k); p.R.da_brate(t + k)
p.scrie_stare(); st = A.stare(d); assert len(st["brate"]) == 12 and [x["nume"] for x in st["asteapta_brat"]] == ["Regula 11", "Regula 12", "Regula 13"] and A.rezultat(nr_[11], d)["brat"] == "asteapta" and "așteaptă să se elibereze" in A.rezultat(nr_[11], d)["text"] and A.rezultat(nr_[0], d)["brat"] == "viu"
p.R.gata(nr_[11], bun(3.4), {}, 1, t + 99); assert [x["nume"] for x in p.R.asteapta_brat()][0] == "Regula 11"                                                                          # o refacere nu îl trimite la coada rândului
pierde(-300, t + 50, nr_[3]); st = urmatoarea_ora(); assert "Regula 03" not in [b["nume"] for b in st["brate"]] and "Regula 11" in [b["nume"] for b in st["brate"]] and len(st["brate"]) == 12 and [x["nume"] for x in st["asteapta_brat"]] == ["Regula 12", "Regula 13"]
p.R.gata(nr_[5], bun(1.8, False), {}, 1, t); p.R.gata(nr_[6], bun(1.2, False), {}, 1, t); assert p.R.da_brate(t) == 2 and p.R.una("SELECT motiv FROM brate WHERE id=?", nr_[6])["motiv"].startswith("regula nu mai trece") and p.R.asteapta_brat() == [] and len(p.R.brate()) == 12 and A.rezultat(nr_[6], d)["brat"] == "oprit"
for b in p.R.brate(): p.R.opreste_brat(b["id"], "probă", t)
p.R.db.execute("UPDATE simulari SET trece=0"); p.scrie_stare(); st = A.stare(d); deschise_ = p.R.cate("SELECT COUNT(*) n FROM brat_tranzactii WHERE inchisa_la IS NULL"); assert st["brate"] == [] and st["de_inchis"] == deschise_ >= 8 and "ora" in A.de_facut(d / "atelier", t + ORA); st = urmatoarea_ora(); assert st["de_inchis"] == 0 and "ora" not in A.de_facut(d / "atelier", t + ORA) and {x["motiv"] for x in p.R.toate("SELECT motiv FROM brat_tranzactii WHERE inchisa_la=?", t)} == {"braț oprit"}; p.inchide()

# 6c. Limita de 200 USD vede și pierderea deschisă, după costul ieșirii: la atingere brațul închide tot și se oprește.
d = casa("limita"); g = SI.ORE + 2
while any(A.fereastra((T0 + (g + k) * ORA) / 1000 + 20) for k in range(3)): g += 1
R3 = L.verifica({"nume": "Ține mult, fără stop", "univers": {"clasa": "mari", "volum_min_usd": 50000, "cel_mult_piete": 4}, "cand": [{"serie": "varsta_zile", "op": ">", "prag": 1}], "sens": "LONG", "tine_ore": 300, "cel_mult_deodata": 4}); i3 = L.amprenta(R3)
trece_ = {**rez, "trece": True, "nr": 1, "ascuns": "trece", "date_pana": "", "prag_t": 2, "de_ce_nu": [], "vazut_pana": "2022-01-01"}; kr = KrakenFals(ceas); t = ceas.la(g); p = proces(d, ceas, kr); p.st.update(panou_la=t, panou_incercat_la=t, ora_facuta=0)
p.R.adauga({"id": i3, "regula": R3, "cine": "Claude", "de_ce": "", "ceruta_la": t}); p.R.gata(i3, trece_, {}, 1, t); p.R.da_brate(t); p.scrie_stare(); p.ruleaza(); vii_ = lambda: p.R.toate("SELECT * FROM brat_tranzactii WHERE brat=? AND inchisa_la IS NULL", i3); assert len(vii_()) == 4  # noqa: E731
cade = lambda f: kr.alt.update({x["piata"]: {"last": x["pret_in"] * f, "bid": x["pret_in"] * f, "ask": x["pret_in"] * f, "markPrice": x["pret_in"] * f} for x in vii_()})  # noqa: E731
cade(.802); st = urmatoarea_ora(); assert len(vii_()) == 4 and st["brate"][0]["net_usd"] == 0                                                                                                              # −198 USD din preț, −1,2 comisioane: încă merge
cade(.8005); st = urmatoarea_ora(); x = p.R.toate("SELECT * FROM brat_tranzactii WHERE brat=?", i3); assert st["brate"] == [] and not vii_() and {y["motiv"] for y in x} == {"braț oprit"} and len(x) == 4 and -201.5 < sum(y["net_usd"] for y in x) <= -200, x      # −199,5 din preț: numai cu costul ieșirii trece de limită
assert [y["nume"] for y in st["rezerva"]] == ["Ține mult, fără stop"] and "a pierdut o cincime" in A.rezultat(i3, d)["text"]
p.R.gata(i3, trece_, {}, 1, t); p.R.da_brate(t); p.scrie_stare(); urmatoarea_ora(); assert len(vii_()) == 4; la_ = p.R.brate()[0]["pornit_la"] + 1                                                                         # pornit din nou: închisul și deschisul se adună
pierde(100, la_, i3, p); cade(.7512); assert len(urmatoarea_ora()["brate"]) == 1 and len(vii_()) == 4; pierde(-60, la_, i3, p); assert urmatoarea_ora()["brate"] == [] and not vii_()                      # +100 închis, −250 deschis: merge; cu încă −60 închis: se oprește
x = {"sens": 1, "pret_in": 10.0, "acoperire": json.dumps([{"piata": "PF_XBTUSD", "cota": 1.0, "pret_in": float(p.P.c[p.P.nr["PF_XBTUSD"]][-1]) / .7}])}; assert abs(brat.net_la(p.P, x, 7.0, {}, 0.0) - (-.3 + .3 - .0024)) < 1e-6                                   # acoperirea fără cotații: ultimul preț știut, nu zero
p.inchide()

# 7. Trece → braț; refacerea lunară: din rezervă se poate trezi singur, un braț care nu mai ține se oprește.
SS, DD, ZZ = SI.bursa(3, .03); d = radacina / "e"; SI.scrie(d / "atelier" / "panou", SS, DD, ZZ); t = ceas.la(SI.ORE + 1, 1500); t += 2 * ORA * A.fereastra(t / 1000); ceas.t = t; q = {"nume": "Prima negativă", "univers": {"clasa": "toate", "volum_min_usd": 50000, "cel_mult_piete": 100}, "cand": [{"serie": "prima", "op": "<", "prag": -.001}, {"serie": "ora", "op": "=", "prag": 2}], "sens": "LONG", "tine_ore": 24, "acoperire": "btc", "cel_mult_deodata": 20}
i = A.cere(q, "Claude", "", d, t)["id"]; kr = KrakenFals(ceas); kr.cade = OSError("fără rețea"); p = proces(d, ceas, kr); p.ruleaza(); x = A.rezultat(i, d); st = A.stare(d); assert x["trece"] and "braț mic" in x["text"] and [b["id"] for b in st["brate"]] == [i] and st["trecute"] == 1 and st["urmatoarea_rezerva"] == t + 30 * 24 * ORA
p.R.opreste_brat(i, "probă", t); p.R.db.execute("UPDATE simulari SET rezerva=1, trece=0 WHERE id=?", (i,)); p.scrie_stare(panou_la=t + 40 * 24 * ORA, panou_incercat_la=t + 40 * 24 * ORA); t2 = t + 30 * 24 * ORA + 5 * ORA * 0; t2 += 2 * ORA * A.fereastra(t2 / 1000); ceas.t = t2; assert "rezerva" in A.de_facut(d / "atelier", t2); p.ruleaza(); x = A.rezultat(i, d); assert x["trece"] and len(x["istoric"]) == 2 and x["nr"] == 1 and [b["id"] for b in A.stare(d)["brate"]] == [i]
P = p.P; m = [k for k in range(len(P.S)) if P.S[k] not in ("PF_XBTUSD",)]
for k in m: r_ = np.random.default_rng(k).normal(-.0004, .004, len(P.c[k])); f = np.exp(np.cumsum(r_)).astype("f4") * 100; P.h[k], P.l[k] = f * (P.h[k] / P.c[k]), f * (P.l[k] / P.c[k]); P.c[k] = f
P._memorie.clear(); ceas.t = t2 + 31 * 24 * ORA; ceas.t += 2 * ORA * A.fereastra(ceas.t / 1000); p.st["ora_facuta"] = ceas.t // ORA; p.scrie_stare(); p.ruleaza(); x = A.rezultat(i, d); assert not x["trece"] and A.stare(d)["brate"] == [] and len(x["istoric"]) == 3, x["text"]; p.inchide()

# 7b. Nimic nu adoarme de tot: o regulă slabă (t cel mult 1) se reface la 90 de zile, una din rezervă și una care trece, la 30.
d = casa("f90"); t = ceas.la(g0); i = A.cere({**B, "sens": "SHORT", "tine_ore": 3}, "Claude", "", d, t)["id"]; kr = KrakenFals(ceas); kr.cade = OSError("fără rețea"); p = proces(d, ceas, kr); p.ruleaza(); x = A.rezultat(i, d); assert not x["trece"] and x["simulare"]["t"] <= 1 and not x["rezerva"] and x["urmatoarea"] == t + 90 * 24 * ORA and "peste trei luni" in x["text"] and x["brat"] is None
for k, cate in ((89, 1), (90, 2)): ceas.t = t + k * 24 * ORA; p.st.update(panou_la=ceas.t, panou_incercat_la=ceas.t); p.scrie_stare(); assert ("rezerva" in A.de_facut(d / "atelier", ceas.ms())) is (cate == 2) and (A.fereastra(ceas.s(), 30) or (p.ruleaza(), len(A.rezultat(i, d)["istoric"]))[1] == cate), k
p.inchide()

# 8. Paznicul: pornește numai când e ceva de făcut, cu steagul pus, în afara ferestrelor; după o cădere așteaptă.
class Copil:
    def __init__(s, cod): s.returncode, s.cod, s.stdin = None, cod, open(os.devnull, "wb")
    def poll(s): s.returncode = s.cod; return s.cod
    def wait(s, _=None): return s.cod
rad = radacina / "rad"; rad.mkdir(); opr = threading.Event(); porniri = []; acum = [T0 / 1000 + SI.ORE * 3600 + 4000.0]
while A.fereastra(acum[0], 60) or A.fereastra(acum[0] + 700, 60): acum[0] += 3600
def paznic(cod, pasi, dt=5):
    porniri.clear(); opr.clear(); n = [0]
    def ceasul(): return acum[0]
    class Opr:
        def is_set(s): return n[0] >= pasi
        def wait(s, x): n[0] += 1; acum[0] += dt
    A.supravegheaza(rad, d / "atelier", Opr(), lambda m: porniri.append(m), lambda r_, q: (porniri.append(acum[0]), Copil(cod))[1], acum=ceasul); return [x for x in porniri if not isinstance(x, str)]
A.cere({**B, "tine_ore": 77}, "Claude", "", d, int(acum[0] * 1000)); assert paznic(0, 5) == []; (rad / "ATELIER").write_text("0 oprit", encoding="utf-8"); assert paznic(0, 5) == []; (rad / "ATELIER").write_text("1", encoding="utf-8"); assert len(paznic(0, 4)) >= 2; x = paznic(1, 30); assert len(x) == 3 and x[1] - x[0] >= 10 and x[2] - x[1] >= 60 and any("cod 1" in y for y in porniri if isinstance(y, str))
acum[0] = 1798074000.0 + 100; assert paznic(0, 5) == []
# cât rulează testele supraveghetorului, tace; după ele, pornește; un copil pornit înaintea lor e oprit ordonat
acum[0] = 1798074000.0 + 5000; sv = d / "supraveghetor.json"; pune = lambda m, t_: sv.write_text(json.dumps({"evenimente": [{"ts": int(t_), "msg": m}, {"ts": 1, "msg": "Cod nou detectat (vechi)"}]}), encoding="utf-8")  # noqa: E731
pune("Cod nou detectat (abc). Rulez toate testele înainte să-l folosesc…", acum[0] - 60); assert paznic(0, 5) == [] and A.teste_in_curs(d, acum[0]) and not A.teste_in_curs(d, acum[0] + 9000)
pune("Testele nu au putut rula deodată (OSError: x); le rulez pe rând.", acum[0] - 60); assert paznic(0, 3) == []
pune("Actualizare instalată (abc); toate testele au trecut.", acum[0] - 60); assert len(paznic(0, 3)) >= 1; sv.write_text("{rupt", encoding="utf-8"); assert len(paznic(0, 3)) >= 1 and not A.teste_in_curs(radacina / "nicaieri")
class Lung(Copil):
    def __init__(s): super().__init__(0); s.oprit = None; s.stdin = s
    def close(s): s.oprit = s.oprit or n_[0]
    def poll(s): return 0 if s.oprit else None
    def wait(s, _=None): assert s.oprit is not None; return 0
lung, n_ = Lung(), [0]
class OprT:
    def is_set(s): return n_[0] >= 9
    def wait(s, x): n_[0] += 1; acum[0] += 5; pune("Cod nou detectat (y).", acum[0]) if n_[0] == 3 else None
sv.unlink(); pornite = []; A.supravegheaza(rad, d / "atelier", OprT(), lambda m: None, lambda r_, q: (pornite.append(1), lung)[1], acum=lambda: acum[0]); assert lung.oprit == 3 and len(pornite) == 1                            # oprit la prima privire de după „Cod nou detectat”, nu la sfârșit
sv.write_text(json.dumps({"evenimente": [{"ts": int(time.time()) - 5, "msg": "Cod nou detectat (y)."}]}), encoding="utf-8"); assert "versiune nouă" in A.stare(d)["pauza"]; sv.unlink(); assert A.stare(d)["pauza"] is None or "P+V" in A.stare(d)["pauza"]

ceas.t = int(acum[0] * 1000); pune("Cod nou detectat (z).", acum[0]); kr = KrakenFals(ceas); p = proces(d, ceas, kr); assert p.ruleaza() == 0 and not kr.cereri and A.stare(d)["in_coada"]; p.inchide(); sv.unlink()                       # și procesul însuși se uită

# 9. Procesul adevărat, pornit ca de motor: cu conducta DESCHISĂ încarcă tot, face coada, scrie starea și iese singur cu cod 0 (pe Windows, o citire blocantă a conductei l-ar fi ținut pe loc). Într-o fereastră P+V nu atinge nimic.
d = casa("f", SI.ZILE + 20); acum_ = int(time.time() * 1000); (d / "atelier" / "stare.json").write_text(json.dumps({"panou_la": acum_, "panou_incercat_la": acum_}), encoding="utf-8"); i = A.cere(B, "Claude", "", d)["id"]; la_margine = any(A.fereastra(time.time() + k) != A.fereastra() for k in (45, 120, 300)); tacere = A.fereastra(None, 30)
jurnal = lambda: (d / "atelier" / "proces.log").read_text(encoding="utf-8", errors="replace")  # noqa: E731
q = A.porneste_copil(R, d / "atelier", linistit=False); capat = time.monotonic() + 600
while time.monotonic() < capat and q.poll() is None and (A.stare(d).get("scris_la") or 0) < acum_: time.sleep(.1)
assert not q.stdin.closed and A.stare(d)["scris_la"] >= acum_, jurnal()                                                                                                             # starea a apărut cât conducta era deschisă
cod = q.wait(600); assert not q.stdin.closed and cod == 0, jurnal()
if not la_margine: assert A.rezultat(i, d)["stare"] == ("asteapta" if tacere else "gata") and (tacere or A.stare(d)["acoperire"]["niveluri"] == list(acoperire.NIVELURI)), jurnal()
q.stdin.close()
for k in range(6): A.cere({**B, "tine_ore": 300 + k}, "Claude", "", d)
q = A.porneste_copil(R, d / "atelier", linistit=False); q.stdin.close(); assert q.wait(600) == 0, jurnal()                                                                          # conducta închisă: se oprește ordonat, iar ce n-a apucat rămâne la rând
assert all(A.rezultat(x["id"], d) for x in A.stare(d)["in_coada"]) and "Traceback" not in jurnal(), jurnal()
shutil.rmtree(radacina, ignore_errors=True)
print("ATELIER_PROCES_OK")
