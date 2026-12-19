"""Regresie de siguranță. Niciun text de confirmare nu poate ocoli poarta pentru bani reali."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path
from types import SimpleNamespace as NS

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # rulabil direct de supraveghetor
from pariuai import web  # noqa: E402


assert web.poarta_real_trecuta(NS(gate_real=lambda: {"trecut": True}))
assert not web.poarta_real_trecuta(NS(gate_real=lambda: {"trecut": False}))
assert not web.poarta_real_trecuta(NS(gate_real=lambda: {}))
assert not web.poarta_real_trecuta(NS(gate_real=lambda: None))


def defect():
    raise RuntimeError("poarta nu a putut fi calculată")


assert not web.poarta_real_trecuta(NS(gate_real=defect))
sursa = inspect.getsource(web.create_app)
assert "ACCEPT RISCUL" not in sursa
assert 'body.get("confirmare")' not in sursa
assert "if not poarta_real_trecuta(engine):" in sursa
print("OK poarta reală: numai verdictul explicit pozitiv permite continuarea; derogarea lipsește")


# ---- ruta HTTP, cu un motor fals: numai verdictul pozitiv explicit ajunge la salvare; textul de confirmare nu schimbă nimic ----
def _ruta():
    import asyncio
    import json
    from unittest.mock import patch

    from pariuai import config

    class Cerere:
        def __init__(self, corp):
            self.corp = corp

        async def json(self):
            return self.corp

    def defect():
        raise RuntimeError("poarta nu a putut fi calculată")

    cazuri = (("pozitiv explicit", lambda: {"trecut": True}, True), ("fals", lambda: {"trecut": False}, False),
              ("incomplet", lambda: {}, False), ("None", lambda: None, False), ("excepție", defect, False))
    setari = dict(config.DEFAULTS, kraken_api_key="x", kraken_api_secret="y", mod="simulare")
    for nume, poarta, trece in cazuri:
        for confirmare in (None, "ACCEPT RISCUL"):
            salvari = []
            motor = NS(gate_real=poarta, s=dict(setari), say=lambda *a, **k: None, _live_ok=True, live=None,
                       state={}, store=None)
            with patch.object(config, "DOAR_SIMULARE", False), patch.object(config, "load", lambda: dict(setari)), \
                    patch.object(config, "save", lambda ch: salvari.append(dict(ch)) or dict(setari, **ch)), \
                    patch.object(config, "public_view", lambda s: {"mod": s["mod"]}):
                app = web.create_app(motor)
                ruta = next(r.endpoint for r in app.routes if getattr(r, "path", "") == "/api/setari" and "POST" in r.methods)
                corp = {"mod": "real"}
                if confirmare:
                    corp["confirmare"] = confirmare
                rasp = asyncio.run(ruta(Cerere(corp)))
            if trece:
                assert rasp.status_code == 200 and salvari and salvari[0]["mod"] == "real", (nume, confirmare)
                # plafoanele profilului de test nu trec pe bani reali
                assert salvari[0]["stop_zilnic_pct"] <= config.STOP_ZILNIC_MAX_REAL, salvari
                assert salvari[0]["stop_total_pct"] <= config.STOP_TOTAL_MAX_REAL, salvari
            else:
                assert rasp.status_code == 400 and not salvari, (nume, confirmare, rasp.status_code, salvari)
                assert "blocat" in json.loads(rasp.body)["eroare"], nume
    print("OK ruta /api/setari: 5 verdicte × cu/fără text de confirmare; în cazurile blocate nu se salvează nimic")


_ruta()


# ---- bugetul portofoliului se poate schimba din rută numai în profilul de test și chiar ajunge la salvare ----
def _buget():
    import asyncio
    from unittest.mock import patch

    from pariuai import config

    class Cerere:
        def __init__(self, corp):
            self.corp = corp

        async def json(self):
            return self.corp

    assert "m15_buget_pct" in config.DEFAULTS and config.DEFAULTS["m15_buget_pct"] == 1.2, "cheia trebuie să existe, altfel salvarea o aruncă"
    setari = dict(config.DEFAULTS, mod="simulare")
    for profil_test, cerut, asteptat in ((True, 5, 5.0), (True, 50, 10.0), (False, 5, None)):
        salvari = []
        motor = NS(gate_real=lambda: {"trecut": False}, s=dict(setari), say=lambda *a, **k: None, _live_ok=True, live=None, state={}, store=None)
        with patch.object(config, "DOAR_SIMULARE", profil_test), patch.object(config, "load", lambda: dict(setari)), \
                patch.object(config, "save", lambda ch: salvari.append(dict(ch)) or dict(setari, **ch)), \
                patch.object(config, "public_view", lambda s: {"mod": s["mod"]}):
            app = web.create_app(motor)
            ruta = next(r.endpoint for r in app.routes if getattr(r, "path", "") == "/api/setari" and "POST" in r.methods)
            asyncio.run(ruta(Cerere({"m15_buget_pct": cerut})))
        primit = (salvari[0] if salvari else {}).get("m15_buget_pct")
        assert primit == asteptat, (profil_test, cerut, primit, asteptat)
    print("OK bugetul portofoliului: setabil numai în profilul de test, plafonat la 10%")


_buget()
