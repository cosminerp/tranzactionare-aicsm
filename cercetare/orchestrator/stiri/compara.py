"""Compară etichetele oarbe cu aplicația. python3 compara.py A|B [--erori]"""
import json, os, re, sys, tempfile, sqlite3
import numpy as np
os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp())
L = "/home/claude/orch/stiri/lucru/"
def cod(rad):  # tonul și legarea din copia dată
    for m in [m for m in sys.modules if m.startswith("pariuai")]: del sys.modules[m]
    sys.path.insert(0, rad)
    from pariuai import news, stiri_ton
    sys.path.pop(0); return news, stiri_ton
GR = {"GOLD": "XAU XAUT PAXG GLDX", "NDX": "QQQX US100", "OIL": "BRENTOIL WTIOIL", "SPY": "SPYX", "NVDA": "NVDAX", "MSFT": "MSFTX", "AMZN": "AMZNX", "TSLA": "TSLAX",
      "META": "METAX", "COIN": "COINX", "SPCX": "SPCXX", "ANT": "ANTX", "GOOGL": "GOOGLX", "AAPL": "AAPLX", "OPENAI": "OPENAIX", "CRCL": "CRCLX", "HOOD": "HOODX", "MSTR": "MSTRX", "M": "MACRO"}
INV = {b: g for g, l in GR.items() for b in l.split()}
grup = lambda syms: {INV.get(s.split("/")[0], s.split("/")[0]) for s in syms if s}
def f1(y, p):
    r = []
    for k in (-1, 0, 1):
        tp = ((y == k) & (p == k)).sum(); d = (y == k).sum() + (p == k).sum(); r.append(2 * tp / d if d else 0)
    return float(np.mean(r))
def main(lot, erori):
    es = json.load(open(L + lot + "_ascuns.json")); et = {}
    for r in open(L + lot + "_et.txt"):
        i, s, a, t = r.split(); q, _, o = a.partition("/")
        et[int(i)] = ({"-": -1, "+": 1, "0": 0}[s], {x for x in q.split(",") if x and x != "-"}, {x for x in o.split(",") if x}, t)
    c = sqlite3.connect("file:/home/claude/orch/date/extras.db?mode=ro&immutable=1", uri=True)
    b2s = {s.split("/")[0]: s for (s,) in c.execute("SELECT DISTINCT symbol FROM candles")}
    # piețele fără lumânări în copie, dar legate de aplicație (ANTX, MSFTX, MU…), din news.symbols
    for (s,) in c.execute("SELECT DISTINCT symbols FROM news"):
        for x in (s or "").split(","):
            if x and x != "MACRO": b2s.setdefault(x.split("/")[0], x)
    are = grup(b2s.values()) | {'MACRO', 'M'}
    et = {i: (a, {x for x in q if x in are}, o, t) for i, (a, q, o, t) in et.items()}  # piața trebuie să existe în aplicație
    y = np.array([et[i][0] for i in range(len(es))]); w = np.array([r["pop_strat"] for r in es], float); lg = np.array([bool(r["symbols"]) for r in es])
    from collections import Counter
    ns = Counter((r["strat"], bool(r["symbols"])) for r in es); w = np.array([r["pop_strat"] / ns[(r["strat"], bool(r["symbols"]))] for r in es])
    vechi_n, vechi_t = cod(L + "orig"); P = {"voce (lexicon, din bază)": np.array([np.sign(r["sentiment"] or 0) for r in es]),
        "umbra veche": np.array([np.sign(vechi_t.ton(r["title"])) for r in es])}
    lv = [grup(vechi_n.tag_symbols(r["title"], b2s)) for r in es]
    nou_n, nou_t = cod("/home/claude/orch/stiri/copie"); P["umbra reparată"] = np.array([np.sign(nou_t.ton(r["title"])) for r in es])
    ln = [grup(nou_n.tag_symbols(r["title"], b2s)) for r in es]; ldb = [grup((r["symbols"] or "").split(",")) for r in es]
    out = {"lot": lot, "n_ton": int(lg.sum()), "distributie_etichete": {k: int((y[lg] == k).sum()) for k in (-1, 0, 1)}, "ton": {}, "legare": {}}
    for k, p in P.items():
        a, b = y[lg], p[lg]; e = a == b
        out["ton"][k] = dict(acuratete=round(float(e.mean()), 3), macro_f1=round(f1(a, b), 3), acuratete_ponderata=round(float(np.average(e, weights=w[lg])), 3),
            semn_opus=int((a * b < 0).sum()), ratat_ton=int(((a != 0) & (b == 0)).sum()), ton_inventat=int(((a == 0) & (b != 0)).sum()))
    rng = np.random.default_rng(1); a = y[lg]; e1, e0 = (P["umbra reparată"][lg] == a) * 1., (P["umbra veche"][lg] == a) * 1.; ix = rng.integers(0, len(a), (2000, len(a)))
    d = (e1 - e0)[ix].mean(1); out["delta_reparat_vechi"] = dict(medie=round(float((e1 - e0).mean()), 3), ic95=[round(float(x), 3) for x in np.quantile(d, [.025, .975])])
    ev = (P["voce (lexicon, din bază)"][lg] == a) * 1.; d = (e1 - ev)[ix].mean(1); out["delta_reparat_voce"] = dict(medie=round(float((e1 - ev).mean()), 3), ic95=[round(float(x), 3) for x in np.quantile(d, [.025, .975])])
    for k, l in (("aplicatia (din bază)", ldb), ("cod vechi, relegat", lv), ("cod reparat", ln)):
        tp = sum(len(x & (et[i][1] | et[i][2])) for i, x in enumerate(l)); n = sum(map(len, l)); fn = sum(len(et[i][1] - x) for i, x in enumerate(l))
        gr = sum(bool(x - et[i][1] - et[i][2]) for i, x in enumerate(l)); out["legare"][k] = dict(legaturi=n, gresite=n - tp, precizie=round(tp / n, 3), ratate=fn, titluri_cu_gresita=gr)
    t = np.array([et[i][3] for i in range(len(es))]); out["tip_pct"] = {k: round(100 * float((t[lg] == k).mean()), 1) for k in "EPC"}
    out["acuratete_pe_tip_umbra_veche"] = {k: round(float((P["umbra veche"][lg & (t == k)] == y[lg & (t == k)]).mean()), 3) for k in "EPC"}
    print(json.dumps(out, ensure_ascii=False, indent=1)); json.dump(out, open(f"/home/claude/orch/stiri/livrare/corectitudine_{lot}.json", "w"), ensure_ascii=False, indent=1)
    if erori:
        for i, r in enumerate(es):
            if lg[i] and P["umbra reparată"][i] != y[i]: print(f"T {y[i]:+d} voce{int(P['voce (lexicon, din bază)'][i]):+d} umbra{int(P['umbra reparată'][i]):+d} | {r['title'][:170]}")
        for i, r in enumerate(es):
            g, m = ln[i] - et[i][1] - et[i][2], et[i][1] - ln[i]
            if g or m: print("L +", ",".join(g), " -", ",".join(m), "|", r["title"][:150])
main(sys.argv[1], "--erori" in sys.argv)
