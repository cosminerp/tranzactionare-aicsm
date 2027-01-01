"""Când se antrenează calculatorul: „acum nu”, „cât e pagina închisă”, „mereu”.   python tests/test_antrenare.py"""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pariuai import antrenare as A  # noqa: E402
from pariuai.dirijor import hotarari as H  # noqa: E402
from pariuai.dirijor.baza import Baza  # noqa: E402

TMP = Path(tempfile.mkdtemp())
T = 1_800_000_000.0


def setup_function(f=None):
    A.pagina_citeste(T)


def test_pagina_se_socoteste_inchisa_dupa_trei_minute():
    assert A.pagina_deschisa(T) and A.pagina_deschisa(T + 179) and not A.pagina_deschisa(T + 180) and not A.pagina_deschisa(T + 9e5)
    assert A.LINISTE_S >= 2 * 60 + 30                        # pagina deschisă cere cel puțin o dată pe minut: o citire ratată nu înseamnă că s-a închis
    assert not A.pagina_deschisa(T - 100)                    # un ceas dat înapoi nu ține antrenarea pe loc


def test_voia_omului_si_pagina():
    d, i = T + 10, T + 1000                                  # deschisă, închisă
    assert [A.e_voie(False, c, t) for c in ("inchisa", "mereu") for t in (d, i)] == [False] * 4      # „acum nu” e „nu”, orice ar fi cu pagina
    assert [A.e_voie(True, "inchisa", d), A.e_voie(True, "inchisa", i), A.e_voie(True, "mereu", d), A.e_voie(True, "mereu", i)] == [False, True, True, True]
    assert A.e_voie(True, None, d) is False                  # o setare stricată se poartă ca „cât e pagina închisă”


def test_setarea_cu_trei_feluri():
    B = Baza(TMP / "b1")
    c = lambda t: (lambda x: (x["pornit"], x["asteapta_pagina"]))(H.comenzi(B, t)["creiere"])
    assert B.setari()["antrenare_cand"] == "inchisa" and c(T + 10) == (False, True) and c(T + 1000) == (True, False)
    pune = lambda v: H.setare(B, H.Lume(), "antrenare_cand", v, T)
    assert pune("nu")["ce"] == "Antrenarea pe calculator: oprită" and c(T + 1000) == (False, False) and c(T + 10) == (False, False)
    assert B.setari()["creiere_pornit"] is False and B.setari()["antrenare_cand"] == "inchisa"      # ține minte ce era înainte de „acum nu”
    assert pune("nu")["stare"] == "la_fel"
    H.setare(B, H.Lume(), "creiere_pornit", True, T)         # comutatorul vechi, cu da și nu, merge mai departe
    assert c(T + 10) == (False, True) and c(T + 1000) == (True, False)
    assert pune("mereu")["ce"] == "Antrenarea pe calculator: mereu" and c(T + 10) == (True, False)
    assert pune("inchisa")["ce"] == "Antrenarea pe calculator: numai cât e pagina închisă" and c(T + 10) == (False, True)
    for v in ("uneori", True, None, 3, ["nu"]):
        try:
            pune(v)
            raise AssertionError(v)
        except H.Respins as e:
            assert "acum nu, cât e pagina închisă sau mereu" in str(e)
    for cine in ("claude", "orchestrator"):                  # numai Cosmin hotărăște pentru calculatorul lui
        r = H.aplica(B, H.Lume(), [{"ce": "creiere.cand", "valoare": "mereu"}], cine, T)[0]
        assert r["stare"] == "respinsa" and B.setari()["antrenare_cand"] == "inchisa", r


def test_ce_citesc_ceilalti():
    """Fabrica, straturile, geometria și lucrările citesc numai comenzi.json."""
    d = TMP / "date"
    B = Baza(d / "dirijor")
    for t, da in ((T + 10, False), (T + 1000, True)):
        assert H.scrie_comenzi(B, d / "dirijor", t, None) and A.pornita(d) is da
    from pariuai.creiere.fabrica import comenzi_bune
    H.scrie_comenzi(B, d / "dirijor", T + 10, None)
    c = comenzi_bune(json.loads((d / "dirijor" / "comenzi.json").read_text("utf-8")))
    assert c["pornit"] is False and c["asteapta_pagina"] is True and comenzi_bune({})["asteapta_pagina"] is False
    (d / "dirijor" / "comenzi.json").write_text("{", "utf-8")
    assert A.pornita(d) and A.pornita(TMP / "nu-exista")     # un fișier stricat sau lipsă: ca înainte, da


def test_dirijorul_scrie_imediat_cand_pagina_se_inchide():
    from pariuai.dirijor import bucla
    d = TMP / "dirijor-viu"
    (d / "DIRIJOR").parent.mkdir(parents=True, exist_ok=True)
    x = bucla.Dirijor.__new__(bucla.Dirijor)                 # numai bucata care scrie comenzile, fără motor
    x.lacat, x.dosar, x.baza, x._nr_scris, x.comenzi_la = threading.RLock(), d / "dirijor", Baza(d / "dirijor"), None, 0.0
    voie = lambda: json.loads((d / "dirijor" / "comenzi.json").read_text("utf-8"))["creiere"]["pornit"]
    x.comenzi(T + 1)
    assert voie() is False
    x.comenzi(T + 179)
    assert voie() is False
    x.comenzi(T + 181)
    assert voie() is True                                    # la câteva secunde, nu la următoarea verificare de 30 de secunde
    A.pagina_citeste(T + 182)
    x.comenzi(T + 183)
    assert voie() is False                                   # a deschis pagina: calculatorul e din nou al lui


def test_numai_un_om_in_fata_paginii_o_tine_deschisa():
    """O pagină ascunsă nu cere nimic; una lăsată deschisă, dar neatinsă, cere fără semnul omului; verificările făcute de programe nu îl au nici ele.
    Pe un server adevărat: stația nu are httpx, deci nici TestClient."""
    import socket
    import urllib.request
    import uvicorn
    from fastapi import FastAPI
    from pariuai import web_cache
    app = FastAPI()
    web_cache.instaleaza(app, None)

    @app.get("/api/ceva")                                    # din memoria paginii, după prima cerere
    def ceva():
        return {"a": 1}

    @app.get("/api/bursa")                                   # calculat de fiecare dată
    def bursa():
        return {"a": 1}
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(600):
        if srv.started:
            break
        time.sleep(.05)

    def cere(cale, antete):
        for i in range(5):                                   # o legătură tăiată de sistem nu e un răspuns
            try:
                with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}{cale}", headers=antete), timeout=60) as r:
                    return r.status
            except OSError:
                if i == 4:
                    raise
                time.sleep(.5)
    for cale in ("/api/ceva", "/api/bursa", "/api/ceva"):
        for antete, da in (({}, False), ({"X-Panou": "monitor"}, False), ({"X-Panou": "monitor", "X-Om": "0"}, False), ({"X-Panou": "monitor", "X-Om": "1"}, True)):
            A.pagina_citeste(0)
            assert cere(cale, antete) == 200 and A.pagina_deschisa(time.time()) is da, (cale, antete)
    srv.should_exit = True


if __name__ == "__main__":
    T0 = [(n, f) for n, f in sorted(globals().items()) if n.startswith("test_") and callable(f)]
    for n, f in T0:
        setup_function()
        f()
        print("ok:", n)
    print(f"TOATE CELE {len(T0)} VERIFICĂRI AU TRECUT")
