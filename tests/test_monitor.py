"""Regresii pentru monitor. Nu pornește motorul, colectoarele sau conturile."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if __name__ == "__main__":
    os.environ.setdefault("PARIUAI_DATA", tempfile.mkdtemp(prefix="panou_"))

from pariuai import model_m26 as mm
from pariuai import monitor
from pariuai.observator_m26 import Observator


class MonitorTest(unittest.TestCase):
    def test_inainte_de_pornire(self):
        m = monitor.Monitor(NS(s={"mod": "simulare", "cheie": "secret-test"}))
        p = m.puls()
        self.assertFalse(p["activ"])
        self.assertIsNone(p["emis"])
        self.assertIs(m.puls(), p)
        self.assertEqual(m.piete(), {"acum": None, "anterior": None})
        self.assertNotIn("secret-test", json.dumps(p, allow_nan=False))

    def test_resurse(self):
        s = monitor.statie
        with (patch.object(s, "_cpu_timpi", side_effect=[(30, 100), (55, 200), (90, 300)]),
              patch.object(monitor.os, "cpu_count", return_value=4),
              patch.object(monitor.time, "process_time", side_effect=[1., 2., 3.]),
              patch.object(s, "_gpu", side_effect=AssertionError("GPU interogat suplimentar")),
              patch.object(s, "ultima_placa", (100, {"util": 42, "model": "GPU", "driver": "test"})),
              patch.object(s, "_memorie", return_value=(12, 32, None)),
              patch.object(s, "_ram_app_mb", return_value=1073.741824)):
            r = monitor.Resurse()
            self.assertIsNone(r.citeste(5)["cpu"])
            p = r.citeste(6)
            self.assertEqual([p[k] for k in ("cpu", "proces", "ocupat", "rss")], [75., 25., 20., 1.])
            self.assertEqual(p["gpu"]["util"], 42)
            self.assertNotIn("driver", p["gpu"])
            self.assertIsNone(r.citeste(50)["cpu"])

    def test_placa_imediat_zero_si_intrare_invalida(self):
        s = monitor.statie
        raspuns = (0, "GPU, 123, 8192, 0, 0, [N/A]", "")
        asteptari = []
        stop = NS(is_set=lambda: False, wait=lambda timp: asteptari.append(timp) or True)
        with patch.object(s, "ultima_placa", None), patch.object(s, "_run", side_effect=[
                raspuns, (0, "GPU, 123", ""), (0, "GPU, 123, 8192, 100, N/A, 50", ""), TimeoutError()]):
            s._bucla_placa(stop)
            self.assertEqual(asteptari, [3])
            citire = monitor._placa()
            self.assertEqual((citire["util"], citire["vram_folosit_mb"], citire["temp"]), (0, 0, None))
            for _ in range(3):
                self.assertFalse(s._masoara_placa())
                self.assertEqual(monitor._placa(), citire)
            self.assertNotIn("driver", citire)

    def test_placa_un_singur_fir(self):
        s = monitor.statie
        with patch.object(s, "_fir_placa", None), patch.object(s.threading, "Thread") as fir:
            oprire = object()
            self.assertIs(s.porneste_placa(oprire), s.porneste_placa(oprire))
            fir.return_value.start.assert_called_once()

    def test_fluxuri_independente(self):
        prog = (["BTC", "ETH"], dict(minut=120, calitate=[1, 0], alegere=[0, 0]))
        sp = NS(obs=NS(monitor_pasi=[(124, 2, 1, .2, 0)], monitor_prognoza=prog),
                interval=5, feed=NS(last_error="mesaj privat", last_msg=124))
        co = NS(spot=sp, monitor_stiri=dict(ts=123, noi=0, corectii=1))
        f = monitor._fluxuri(NS(), co, None, [(124, 210, 80, 2, 0)])
        self.assertEqual(f["spot"]["pasi"], [[124, 2, 1]])
        self.assertEqual(f["futures"]["pasi"], [[124, 210, 80]])
        self.assertEqual((f["spot"]["prognoze"], f["spot"]["selectate"]), (1, 0))
        self.assertEqual(f["stiri"]["noi"], 0)
        self.assertNotIn("privat", json.dumps(f))

    def test_date_incomplete(self):
        p = dict(minut=120, versiune="test", calitate=[0], alegere=[0], motiv=[3])
        r = monitor._lot((["AAA"], p), [float("nan")])
        self.assertEqual(r["randuri"], [dict(simbol="AAA", motiv=3, sens=0, realizat=None)])
        self.assertIsNone(r["intrari"])
        json.dumps(r, allow_nan=False)

    def test_observator(self):
        with tempfile.TemporaryDirectory() as d:
            obs = Observator(d)
            try:
                self._ciclu(obs)
            finally:
                obs.meta.close()
                for con in obs.p._con.values():
                    con.close()

    def _ciclu(self, obs):
        t = 1_800_000_000 + 60
        obs.set_catalog(["ZZZ", "AAA"], t - 8000)
        for i in range(-130, 0):
            b = obs._bara_goala(2)
            b[:, :4] = 100 + i * .01
            b[:, 4:7] = [.0002, 45, 60]
            obs.ist.append((t + i * 60, b))
        # Proiecțiile se încrucișează. Prima proiecție devine mediana după sortare.
        model = obs.stare_ckpt["model"]
        model["wq"][0][1] = 2.
        model["wq"][1][0], model["wq"][2][0] = -100, 100
        obs._t = t - 3540
        obs._prognoza(t - 3540)
        for sec in range(t, t + 61):
            obs.pas({"AAA": dict(bid=100., ask=100.1, ts=sec, last=100., ts_server=sec)}, sec)
        fir = NS(th=NS(is_alive=lambda: True), eroare=None)
        m = monitor.Monitor(NS(_m26=NS(obs=obs, fir=fir)))
        sha = mm.sha_model(obs.stare_ckpt["model"])
        with patch.object(obs.p, "con", side_effect=AssertionError("acces SQL")):
            p = m.puls()
            self.assertEqual(len(p["pasi"]), 60)
            self.assertEqual(p["pasi"][-1][:3], (t + 60, 2, 1))
            self.assertEqual(p["emis"] - p["notat"], 3600)
            lot = m.piete()
            self.assertIs(lot, m.piete())
            self.assertEqual(mm.sha_model(obs.stare_ckpt["model"]), sha)
            for batch in lot.values():
                self.assertEqual([r["simbol"] for r in batch["randuri"]], ["AAA", "ZZZ"])
                r = batch["randuri"][0]
                x = r["mediana"]
                self.assertAlmostEqual(x["baza"] + x["rest"] + sum(x["factori"].values()), r["q50"], places=4)
                self.assertAlmostEqual(x["factori"]["r60"], 16)
                self.assertNotIn("wq", json.dumps(batch, allow_nan=False))
            self.assertNotIn("realizat", lot["acum"]["randuri"][0])
            self.assertIsNotNone(lot["anterior"]["randuri"][0]["realizat"])

    def test_rute(self):
        try:
            from fastapi.testclient import TestClient
        except (ImportError, RuntimeError):
            TestClient = None                       # stația nu are httpx: același test pe un server uvicorn real (nu se omite)
        from pariuai.web import create_app
        app = create_app(NS())
        cache = app.state.web_cache
        with (TestClient(app, base_url="http://127.0.0.1:8765") if TestClient else _ServerReal(app)) as client:
            self.assertIn("monitor.js", client.get("/").text)
            self.assertIn("Monitor AI", client.get("/clasic").text)
            self.assertNotIn("clipboard", client.get("/static/monitor.js").text.lower())
            self.assertEqual(client.get("/static/monitor.css").status_code, 200)
            for path in ["/api/monitor/puls", "/api/monitor/piete"]:
                r = client.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.headers["Cache-Control"], "no-store")
                self.assertNotIn(path, cache.d)
            client.get("/api/m25", headers={"X-Panou": "monitor"})
            self.assertEqual(cache.d["/api/m25"]["cerut_la"], 0.)
            self.assertIsNone(cache._fir)


class _ServerReal:
    """Client minimal (urllib) pentru un server uvicorn pe 127.0.0.1, cu aceeași interfață folosită de test_rute."""

    def __init__(self, app):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            self.port = s.getsockname()[1]
        import uvicorn
        self.srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=self.port, log_level="error"))

    def __enter__(self):
        import socket
        import threading
        import time
        threading.Thread(target=self.srv.run, daemon=True).start()
        for _ in range(200):
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=.2).close()
                break
            except OSError:
                time.sleep(.05)
        return self

    def __exit__(self, *a):
        self.srv.should_exit = True

    def get(self, path, headers=None):
        import urllib.error
        import urllib.request
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", headers=headers or {})
        try:
            r = urllib.request.urlopen(req, timeout=20)
            corp, cod, hdr = r.read(), r.status, r.headers
        except urllib.error.HTTPError as e:
            corp, cod, hdr = e.read(), e.code, e.headers
        return NS(status_code=cod, text=corp.decode("utf-8", "replace"), headers=hdr)   # HTTPMessage: nume de antet fără majuscule obligatorii


if __name__ == "__main__":
    unittest.main()
