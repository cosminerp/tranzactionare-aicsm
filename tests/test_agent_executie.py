"""Agentul de execuție: imediat / limită / numerar pe aceeași cantitate, cotații ulterioare deciziei, executare dovedită numai
de cartea de ordine (nu de o atingere), parțiale, expirare, neevaluabil, aceeași oră finală, învățarea pe grupe."""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from pariuai import agent_executie as ag  # noqa: E402

M = 60_000
H = 60 * M
T0 = 1_797_000_000_000
n = 0


def ok(c, m):
    global n
    if not c:
        print("PICAT:", m)
        sys.exit(1)
    n += 1
    print("ok:", m)


def tk(bid, ask, ts_ms, bs=1.0, as_=1.0, amin=None, amins=None, bmax=None, bmaxs=None, flux=True):
    d = {"bid": bid, "ask": ask, "bid_size": bs, "ask_size": as_, "ts": ts_ms / 1000, "last": (bid + ask) / 2}
    if flux:
        d.update(ask_min=ask if amin is None else amin, ask_min_size=as_ if amins is None else amins,
                 bid_max=bid if bmax is None else bmax, bid_max_size=bs if bmaxs is None else bmaxs)
    return d


def decizie(con, t=T0, sym="A/USD:USD", sens=1, q=1.0, e_net=10.0, sp=10.0, bid=99.95, ask=100.05):
    return ag.inregistreaza(con, symbol=sym, sens=sens, cantitate=q, ticker={"bid": bid, "ask": ask}, e_net_pb=e_net, spread_pb=sp,
                            vol24=5e6, atr_pct=0.02, semnal_ts=t - 2 * M, orizont_ms=6 * H, acum_ms=t)


def drum(con, sym, puncte, pas_ms=30_000, t_end=None):
    """puncte: lista (t, tk) în ordine; pasul agentului rulează la fiecare."""
    for t, x in puncte:
        ag.pas(con, {sym: x}, t)


def rez(con, did):
    return {r[0]: dict(zip(["evaluabil", "cantitate_exec", "pret_mediu", "rezultat_usd", "motiv", "miscare_dupa"], r[1:]))
            for r in con.execute("SELECT alternativa, evaluabil, cantitate_exec, pret_mediu, rezultat_usd, motiv, miscare_dupa "
                                 "FROM exec_rezultate WHERE decizie_id = ?", (did,))}


def liniste(t0, t1, bid=99.95, ask=100.05, pas=60_000, **k):
    return [(t, tk(bid, ask, t, **k)) for t in range(t0, t1, pas)]


S = "A/USD:USD"
# 1) fără observații: E_net pozitiv mare -> imediat; negativ -> numerar
con = sqlite3.connect(":memory:")
d1 = decizie(con, e_net=40.0)
ok(d1["alegere"] == "imediat" and "Execut acum" in d1["explicatie"], f"E_net +40 pb, spread 10: {d1['explicatie'][:90]}")
con2 = sqlite3.connect(":memory:")
d2 = decizie(con2, e_net=-5.0)
ok(d2["alegere"] == "numerar" and "Păstrez numerarul" in d2["explicatie"], "E_net negativ: numerar")
# 2) atingerea nu e executare; imediat la prima cotație STRICT după decizie; aceeași oră finală
drum(con, S, [(T0, tk(99.0, 99.1, T0))] + liniste(T0 + 30_000, T0 + 7 * H, bid=99.95, ask=100.00, pas=30_000))
r = rez(con, d1["id"])
ok(r["imediat"]["pret_mediu"] == 100.00, "imediat: prima cotație de după decizie (cea din același ms e ignorată), la ask")
ok(r["limita"]["evaluabil"] == 1 and r["limita"]["cantitate_exec"] == 0 and "expirat" in r["limita"]["motiv"],
   "bid-ul a stat la limita noastră (atingere), ask-ul n-a coborât la 99,95: neexecutat, expirat = oportunitate ratată")
ok(r["limita"]["rezultat_usd"] == 0 == r["numerar"]["rezultat_usd"], "partea neexecutată valorează 0, ca numerarul")
ok(abs(r["imediat"]["rezultat_usd"] - ((99.95 - 100.00) - 100.00 * ag.FEE - 99.95 * ag.FEE)) < 1e-9, "imediat: ieșire la bid + comisioane")
# 3) execuție parțială dovedită de cantitatea afișată, un episod numărat o dată, apoi expirare
con = sqlite3.connect(":memory:")
d = decizie(con, e_net=40.0)
P = [(T0 + 30_000, tk(99.95, 100.0, T0 + 30_000)),
     (T0 + 60_000, tk(99.90, 100.0, T0 + 60_000, amin=99.95, amins=0.4)),     # vânzătorul a ajuns la 99,95 cu 0,4
     (T0 + 90_000, tk(99.90, 99.95, T0 + 90_000, as_=0.4)),                    # aceeași ofertă, încă afișată: nu e volum nou
     (T0 + 120_000, tk(99.95, 100.05, T0 + 120_000))]
P += liniste(T0 + 150_000, T0 + 7 * H, bid=100.95, ask=101.05, pas=30_000)
drum(con, S, P)
r = rez(con, d["id"])
ok(abs(r["limita"]["cantitate_exec"] - 0.4) < 1e-12 and "parțial" in r["limita"]["motiv"], f"parțial 0,4 din 1, restul expirat: {r['limita']['motiv']}")
ok(abs(r["limita"]["rezultat_usd"] - (0.4 * (100.95 - 99.95) - 0.4 * 99.95 * ag.FEE - 0.4 * 100.95 * ag.FEE)) < 1e-9,
   "rezultatul pe cantitatea cerută: numai 0,4 executat contează, restul 0")
ok(json.loads(r["limita"]["miscare_dupa"]).get("5min_pb") is not None, "mișcarea prețului după executare e înregistrată")
p = con.execute("SELECT termen_ts, ramas, stare FROM exec_pasiv").fetchone()
ok(p[0] == T0 + ag.TERMEN_MS and abs(p[1] - 0.6) < 1e-12 and p[2] == "partial_expirat", "termenul, cantitatea rămasă și starea scrise")
# 4) numai instantanee (fără extremele fluxului) și gol de cotații: neevaluabil, scos din comparație
con = sqlite3.connect(":memory:")
d = decizie(con)
drum(con, S, [(t, tk(99.95, 100.05, t, flux=False)) for t in range(T0 + 30_000, T0 + 7 * H, 60_000)])
ok(rez(con, d["id"])["limita"]["evaluabil"] == 0, "numai instantanee: ordinul pasiv e neevaluabil")
con = sqlite3.connect(":memory:")
d = decizie(con)
drum(con, S, [(T0 + 30_000, tk(99.95, 100.05, T0 + 30_000)), (T0 + 10 * M, tk(99.95, 100.05, T0 + 10 * M))]
     + liniste(T0 + 11 * M, T0 + 7 * H))
r = rez(con, d["id"])
ok(r["limita"]["evaluabil"] == 0 and "gol" in r["limita"]["motiv"], "gol de 9,5 minute cât ordinul era activ: neevaluabil")
rp = ag.raport(con)
ok(rp["semnale_comparate"] == 0 and rp["pasiv_neevaluabil"] == 1, "semnalele neevaluabile nu intră în conturile comparate")
# 5) învățarea: 8 observații în care ordinul pasiv se execută integral și câștigă mai mult -> agentul alege limita
con = sqlite3.connect(":memory:")
t = T0
for k in range(ag.MIN_OBS):
    d = decizie(con, t=t, e_net=40.0)
    P = [(t + 30_000, tk(99.95, 100.05, t + 30_000)), (t + 60_000, tk(99.80, 99.90, t + 60_000, amin=99.90, amins=5.0))]
    P += liniste(t + 90_000, t + 7 * H, bid=100.20, ask=100.30, pas=30_000)
    drum(con, S, P)
    t += 8 * H
e = ag.estimari(con, ag.grupa(5e6, 10.0, 0.02, 2.0), t)
ok(e["limita"]["n"] == ag.MIN_OBS and e["limita"]["p_executare"] == 1.0 and e["nivel"] == 0,
   f"estimările din grupa proprie: n {e['limita']['n']}, executare {e['limita']['p_executare']:.0%}")
d = decizie(con, t=t, e_net=40.0)
ok(d["alegere"] == "limita" and "Aștept la limită" in d["explicatie"], f"agentul a învățat: {d['explicatie'][:110]}")
rp = ag.raport(con)
ok(rp["semnale_comparate"] == ag.MIN_OBS and rp["conturi_usd"]["limita"] > rp["conturi_usd"]["imediat"] > rp["conturi_usd"]["numerar"] == 0,
   f"conturile comparabile pe aceleași semnale: {rp['conturi_usd']}")
# 6) nicio cotație la ora finală: nu se inventează rezultatul
con = sqlite3.connect(":memory:")
d = decizie(con)
drum(con, S, liniste(T0 + 30_000, T0 + 2 * H, pas=30_000))
ag.pas(con, {}, T0 + 7 * H)
ok(rez(con, d["id"])["imediat"]["evaluabil"] == 0, "fără cotație la ora finală: neevaluabil, nimic inventat")
print(f"TOATE CELE {n} VERIFICĂRI AU TRECUT")
