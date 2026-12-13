"""M18 §7.1: colectorul Kraken — paginare cu cursor, reluare din ultima bară închisă, deduplicare, goluri numărate, cursor blocat
oprește, bara curentă nescrisă. Fără rețea (furnizor simulat)."""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pariuai import colector_kraken as ck  # noqa: E402

OK = True
def ok(c, m):
    global OK
    print(("ok: " if c else "PICAT: ") + m); OK = OK and bool(c)

H = 3600
T0 = ck.START_IMPLICIT
lipsa = {T0 + 5 * H}                               # o oră lipsă la furnizor
apeluri = []
def furnizor(url):
    apeluri.append(url)
    q = dict(x.split("=") for x in url.split("?")[1].split("&"))
    a, b = int(q["from"]), int(q["to"])
    bare = [t for t in range(a, b, H) if t not in lipsa][:4]          # pagini de câte 4
    return {"candles": [{"time": t * 1000, "open": 1, "high": 2, "low": 0.5, "close": 1 + t % 7, "volume": 3} for t in bare],
            "more_candles": len(bare) == 4}
d = Path(tempfile.mkdtemp())
m = ck.colecteaza_grafic(d, "PF_XBTUSD", "mark", acum_s=T0 + 10 * H + 1800, get=furnizor)
ok(m["n"] == 9 and m["ultimul_inchis"] == T0 + 9 * H, f"paginare: 10 bare închise minus una lipsă = 9; bara curentă (a 11-a) nescrisă ({m['n']})")
ok(m["ore_lipsa"] == 1 and m["goluri"] == [[T0 + 5 * H, T0 + 5 * H, 1]], "golul e numărat și listat, nu completat")
n_ap = len(apeluri)
m2 = ck.colecteaza_grafic(d, "PF_XBTUSD", "mark", acum_s=T0 + 12 * H + 10, get=furnizor)
ok(m2["n"] == 11 and apeluri[n_ap].endswith(f"from={T0 + 10 * H}&to={T0 + 12 * H}"), "reluare din ultima bară închisă, fără duplicate")
ok(len(set(json.loads((d / "PF_XBTUSD_mark_1h.json").read_text())["sha256"])) > 1, "manifest cu amprenta SHA-256")
def blocat(url):
    return {"candles": [{"time": T0 * 1000, "close": 1}], "more_candles": True}
d2 = Path(tempfile.mkdtemp())
(d2 / "x").write_text("")
try:
    ck.colecteaza_grafic(d2, "PF_ETHUSD", "mark", acum_s=T0 + 20 * H, get=lambda u: {"candles": [{"time": (T0 - H) * 1000, "close": 1}], "more_candles": True})
    ok(False, "cursorul blocat oprește colectarea")
except ValueError:
    ok(True, "cursorul care nu avansează oprește colectarea (nu buclă infinită)")
r = ck.ruleaza(Path(tempfile.mkdtemp()), contracte=("PF_SOLUSD",), get=lambda u: {"candles": [], "rates": [{"timestamp": "2026-01-01T00:00:00.000Z", "fundingRate": 0.1, "relativeFundingRate": 1e-5}]})
ok(r["PF_SOLUSD"]["funding"]["n"] == 1, "finanțarea efectivă păstrată")
print("REZULTAT:", "TOATE OK" if OK else "EȘEC")
sys.exit(0 if OK else 1)
