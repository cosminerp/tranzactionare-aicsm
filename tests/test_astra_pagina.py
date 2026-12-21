"""ASTRA 02 secț. 9 — datele paginii Astra: patru secțiuni, filtre și paginare, cronologia unui caz, „nemăsurat” pentru ce lipsește,
nicio cerere externă și nimic din cheie; pagina vorbește numai cu API-ul local."""
import json, os, re, socket, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from pariuai import astra_cheie as K, astra_m41 as A, astra_pagina as P
from test_astra_comparatie import lume, E0
from test_astra_m41 import FICTIV

RAD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _fara_retea(f):
    vechi = socket.socket
    def interzis(*a, **k): raise AssertionError("cerere de rețea din pagină")
    socket.socket = interzis
    try: return f()
    finally: socket.socket = vechi


def t01_decizii_filtre_paginare_si_cronologie():
    d, loc = lume(); A.matureaza(d, E0 + 3600 + 200); A.comparatie_periodica(d, E0 + 3600 + 400)
    import time as T
    vechi = T.time; T.time = lambda: E0 + 3600 + 500
    try:
        r = _fara_retea(lambda: P.decizii(d, {"perioada": "72h"}, 1, 10))
        assert r["total"] == 5 and r["pagini"] == 1 and len(r["randuri"]) == 5
        x = r["randuri"][0]
        assert set(x) >= {"ora", "instrument", "tai", "astra", "motiv", "dezacord", "pret_accesibil", "net_usd", "maturitate"}
        n_dez = sum(1 for y in r["randuri"] if y["dezacord"])
        assert n_dez == sum(1 for y in r["randuri"] if y["tai"] != y["astra"]) and n_dez >= 1    # orice decizie diferită (inclusiv direcția opusă la C2)
        assert P.decizii(d, {"perioada": "72h", "dezacord": "da"}, 1, 10)["total"] == n_dez
        assert P.decizii(d, {"perioada": "72h", "maturitate": "închis"}, 1, 10)["total"] == sum(1 for a in loc.values() if a in ("LONG_SIM", "SHORT_SIM"))
        assert P.decizii(d, {"perioada": "72h", "simbol": "zzz"}, 1, 10)["total"] == 0
        assert P.decizii(d, {"perioada": "72h"}, 1, 999)["marime"] == 200 and P.decizii(d, {"perioada": "72h"}, "x", "y")["pagina"] == 1
        inchis = [y for y in r["randuri"] if y["maturitate"] == "închis"][0]
        c = _fara_retea(lambda: P.caz(d, inchis["id"]))
        assert c["cronologie"] and c["dovezi"] and c["astra"]["actiune"] and c["pozitii"] and c["pozitii"][0]["rezultat"]["stare"] == "REALIZAT"
        assert any(dv["citata_de_astra"] for dv in c["dovezi"])
        assert P.caz(d, "fara-separator")["eroare"] and P.caz(d, "S1|C9")["eroare"]
    finally:
        T.time = vechi


def t02_birouri_rezultate_sistem_si_nemasurat():
    d, loc = lume(); A.matureaza(d, E0 + 3600 + 200); A.comparatie_periodica(d, E0 + 3600 + 400)
    b = _fara_retea(lambda: P.birouri(d))
    assert {x["birou"] for x in b["birouri"]} >= {"trend", "stiri", "maestri", "kronos"}
    assert [x for x in b["birouri"] if x["birou"] == "kronos"][0]["a_furnizat"] == P.NEMASURAT       # fără date: „nemăsurat”, nu inventat
    assert [x for x in b["birouri"] if x["birou"] == "stiri"][0]["lectii"]                             # lecția Știri
    r = _fara_retea(lambda: P.rezultate(d)); assert "variante" in r and "cazuri" not in r
    rc = P.rezultate_cazuri(d, "A", 1, 10); assert rc["total"] >= 1 and all(isinstance(x["A"], float) for x in rc["randuri"])
    s = _fara_retea(lambda: P.sistem(d))
    assert s["resurse"]["gpu"] == P.NEMASURAT and s["resurse"]["vram"] == P.NEMASURAT and "cloud" in s["resurse"]["nota_gpu"]
    assert s["buget"]["plafon_usd_pe_zi"] == 2.0 and s["latenta_astra_ms"]["n"] == 1 and s["tokeni"]["intrare"] == 5000
    gol = tempfile.mkdtemp()
    assert P.rezultate(gol)["stare"] == P.NEMASURAT and P.decizii(gol, {}, 1, 10)["total"] == 0
    for x in (b, r, s): assert FICTIV not in json.dumps(x, ensure_ascii=False)


def t03_pagina_vorbeste_numai_cu_api_local_si_pastreaza_filtrele():
    js = open(os.path.join(RAD, "pariuai", "static", "astra.js"), encoding="utf-8").read()
    assert "openai.com" not in js.replace("platform.openai.com", "") and "api.openai" not in js
    cai = set(re.findall(r"get\('([a-z/_]+)", js)) | set(re.findall(r"citeste\('([a-z/_]+)", js))
    assert cai and all(c.startswith("monitor/astra") for c in cai), cai
    assert "sessionStorage" in js and "document.hidden" in js and "SIMULARE" in js
    for s in ("Decizii", "Birouri și lecții", "Rezultate", "Sistem"): assert s in js
    css = open(os.path.join(RAD, "pariuai", "static", "monitor.css"), encoding="utf-8").read()
    assert ".astra-luminos{color-scheme:light" in css and "#c8102e" in css
    web = open(os.path.join(RAD, "pariuai", "web.py"), encoding="utf-8").read()
    for r in ("decizii", "caz", "birouri", "rezultate", "rezultate_cazuri", "sistem"): assert f'"/api/monitor/astra/{r}"' in web
    src = open(P.__file__, encoding="utf-8").read()
    assert "urllib" not in src and "astra_adaptor" not in src and "citeste(" not in src.replace("def citeste", "")   # fără rețea, fără cheie


if __name__ == "__main__":
    for nume, f in sorted(globals().items()):
        if nume.startswith("t0") and callable(f): f(); print("ok", nume)
    print("TOATE TESTELE AU TRECUT")
