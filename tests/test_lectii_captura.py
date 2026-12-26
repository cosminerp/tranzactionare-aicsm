"""Probe offline pentru colector, fără cont sau conexiuni externe. python tests/test_lectii_captura.py"""
import json
import os
import subprocess
import sys
import time
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

RAD = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(RAD), str(RAD / "tests")]
from flux_curajos import CeasFals, Flux, LIM, piete, reia

from pariuai.curajos.claude import Claude
from pariuai.curajos import __main__ as PORNIRE
from pariuai.curajos.__main__ import porneste_lectii, tine_lectiile
from pariuai.curajos.convingere import Oportunitate
from pariuai.curajos.jucator import Tinta
from pariuai.curajos.proces import Proces
from pariuai.lectii import captura

T = 1_800_000_000_000
MIN = captura.MINUT


def citeste(cale):
    return json.loads(cale.read_text(encoding="utf-8"))


class TestCaptura(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.flux = Flux()

    def setUp(self):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        self.rad = Path(temp.name)
        self.d = self.rad / "lectii"
        self.i = self.d / "intrari"

    def proces(self, activ=True):
        if activ:
            self.d.mkdir()
            (self.d / "activ").touch()
        p = Proces(self.rad / "curajos", piete=piete(self.flux), ceas=CeasFals(self.flux.t0),
                   lim=LIM, jucatori=(), brate=False, prudent=False)
        self.addCleanup(p.inchide)
        return p

    def test_inactiv(self):
        p = self.proces(False)
        self.assertIsNone(p.casa.captura)
        self.assertIs(p.parcurs, p.casa.povesti)
        p.minut(p.ceas.ms())
        self.assertFalse(self.d.exists())

    @patch("pariuai.curajos.__main__.subprocess.Popen")
    def test_pornire_separata(self, popen):
        p = Mock(date=self.rad)
        self.assertIsNone(porneste_lectii(p))
        popen.assert_not_called()
        self.d.mkdir()
        (self.d / "activ").touch()
        self.assertIs(porneste_lectii(p), popen.return_value)
        args, kw = popen.call_args
        date = str(self.rad.resolve())
        self.assertEqual(args[0], [sys.executable, "-m", "pariuai.lectii", "--date", date, "--parinte", str(os.getpid())])
        self.assertEqual(kw["cwd"], RAD)
        self.assertEqual(kw["env"]["EWT_SIMULARE"], "1")
        self.assertEqual(kw["env"]["PARIUAI_DATA"], date)
        self.assertEqual(kw["stdin"], subprocess.DEVNULL)
        popen.side_effect = OSError("indisponibil")
        self.assertIsNone(porneste_lectii(p))
        p.eroare.assert_called_once()

    def test_se_porneste_din_nou_daca_moare(self):
        """Mor doi, al treilea trăiește: se pornesc trei, unul după altul. La oprirea contului firul se închide, iar fără `activ` nici nu începe."""
        oprire, morti = threading.Event(), [Mock(poll=Mock(return_value=1), returncode=1) for _ in range(2)]
        al_treilea = Mock(poll=Mock(return_value=None))
        with patch.object(PORNIRE, "porneste_lectii", side_effect=[*morti, al_treilea]) as pornit:
            fir = tine_lectiile(Mock(), oprire, pauza=.01)
            for _ in range(300):
                if al_treilea.poll.called:
                    break
                time.sleep(.01)
            self.assertEqual((pornit.call_count, fir.is_alive()), (3, True))
            oprire.set()
            fir.join(3)
            self.assertFalse(fir.is_alive())
        with patch.object(PORNIRE, "porneste_lectii", return_value=None) as pornit:
            fir = tine_lectiile(Mock(), threading.Event(), pauza=.01)
            fir.join(3)
            self.assertEqual((pornit.call_count, fir.is_alive()), (1, False))

    def test_flux_inregistrat(self):
        p = self.proces()
        reia(p, self.flux, p.ceas, pana_la=self.flux.t0 + 340_000)
        p.casa.captura.inchide()
        self.assertFalse(p.casa.captura.fir.is_alive())
        cadre = [citeste(f) for f in sorted(self.i.glob("*.json"))]
        self.assertGreaterEqual(len(cadre), 2)
        self.assertEqual(len(set(x["t"] // MIN for x in cadre)), len(cadre))
        self.assertTrue(any(q[5] for x in cadre for q in x["piete"].values()))
        for x in cadre:
            self.assertEqual(set(x["piete"]), set(self.flux.simboluri))
            for q in x["piete"].values():
                if q[5]:
                    self.assertTrue(0 < q[0] < q[1] and min(q[2:4]) > 0 and q[4] == 1e-5)
                    self.assertTrue(0 <= x["t"] - q[6] <= 15000)

    def test_rate_si_vechime(self):
        p = self.proces()
        m = next(iter(p.piete.values()))
        m.carte.instantaneu(dict(timestamp=T, bids=[dict(price=99, qty=3)], asks=[dict(price=101, qty=7)]))
        m.date_bune = True
        for md, rata in [({}, None), (dict(funding_rate=0), 0.0), (dict(funding_rate=0.01), 0.0001),
                         (dict(relative_funding_rate=-0.0001), -0.0001), (dict(relative_funding_rate=1.5), None)]:
            p.flux._ticker(dict(product_id=m.simbol, markPrice=100, **md), T)
            q = captura.cotatie(m, T)
            self.assertTrue(q[5])
            self.assertEqual(q[2:5], [3, 7, rata])
        for ts in (0, T - 15001, T + 1):
            m.carte.ts = ts
            q = captura.cotatie(m, T)
            self.assertFalse(q[5])
            self.assertLessEqual(q[6], T)
        m.carte.ts = T
        for ts in (0, T - captura.MAX_MARCAJ - 1, T + 1):
            m.t_marcaj = ts
            self.assertFalse(captura.cotatie(m, T)[5])
            p.flux._ticker(dict(product_id=m.simbol, markPrice=100, time=ts, funding_rate=0.), T)
            self.assertEqual(m.t_marcaj, T)
            self.assertFalse(captura.cotatie(m, T)[5])

    def test_urme(self):
        p = self.proces()
        t, k = p.ceas.ms(), p.casa
        m = next(iter(p.piete.values()))
        pf = m.simbol
        m.carte.instantaneu(dict(timestamp=t, bids=[dict(price=.9999, qty=10000)], asks=[dict(price=1.0001, qty=10000)]))
        m.marcaj, m.t_marcaj, m.date_bune, m.sigma = 1., t, True, 10.
        ex = k.executant
        op = Oportunitate("ex", pf, 1, t, 80., 100., 60, 100., n_dovezi=10000, t_sursa=10.)
        ex.primeste([op, op], t)  # acceptat, apoi refuzat ca dublură
        x = next(iter(ex.vii.values()))
        ex.la_ordin(t, x.loc, {"fel": "gata"})
        j = Claude(p.piete, self.rad, {})
        j.gazda = k
        h = j.asteapta["a"] = dict(id="a", piata=pf, sens="SHORT")
        j._refuz(h, "expirat", t)
        j._refuz(h, "dublură", t)
        for sens, cant in ((1, 200), (1, 50), (-1, 50), (-1, 200), (-1, 200)):
            k.cont.umplere("test", pf, sens, 1., cant, t, "proba", 0.0005)
        ex.primeste([Tinta("test", pf, usd) for usd in (0, -100, -200, -300, 50)], t)
        k.captura.minut(t, p.piete, k.cont.poz)
        k.captura.inchide()
        d = citeste(self.i / f"{t}.json")
        self.assertEqual(d["pierdute"], 0)
        self.assertEqual([(e[2], e[3], e[4]) for e in d["evenimente"]],
                         [(1, "cerere", "ex"), (1, "refuz", "ex"), (1, "neexecutat", "ex"),
                          (-1, "refuz", "claude"), (1, "intrare", "test"), (1, "intrare", "test"),
                          (-1, "intrare", "test"), (-1, "cerere", "test"), (1, "cerere", "test"),
                          (-1, "detine", "test")])

    def test_fara_viitor_sau_dubluri(self):
        c = captura.Captura(self.d, lambda *a: None)
        c.noteaza(T + 1, "PF_A", 1, "refuz", "test")
        for t in (T, T + 1, T - MIN, T + MIN):
            c.minut(t, {}, {})
        c.inchide()
        self.assertEqual(len(list(self.i.iterdir())), 2)
        self.assertEqual(citeste(self.i / f"{T}.json")["evenimente"], [])
        self.assertEqual(citeste(self.i / f"{T + MIN}.json")["evenimente"][0][0], T + 1)
        c = captura.Captura(self.d, lambda *a: None)
        c.minut(T + MIN + 5, {}, {})
        c.inchide()
        self.assertEqual(len(list(self.i.iterdir())), 2)

    def test_parerile_creierelor(self):
        """Se citesc exact ca pagina; ce e scris după clipa t, ce e vechi sau stricat nu se ia."""
        import numpy as np
        from pariuai.lectii.captura import parerile
        from pariuai.straturi.comun import ORIZONTURI, SIMTURI
        from pariuai.straturi.ecran import intregi
        self.assertEqual((tuple(ORIZONTURI[1:4]), tuple(SIMTURI)), ((15, 60, 240), captura.SIMTURI))
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as td:
            d = Path(td)
            (d / "straturi").mkdir()
            (d / "geometrie").mkdir()
            self.assertEqual(parerile(d, 1000 * 7000), {})
            m = np.array([[1, 2, -3, 4, 5], [np.nan] * 5, [6, np.nan, 8, 9, 10]]) / 100
            f = d / "straturi" / "minut.json"
            f.write_text(json.dumps({"t": 7000, "piete": ["A", "B", "C"], "creiere": {"burse": {"m": intregi(m.reshape(-1, 1))}, "legatura_scurta": {"m": intregi(m.reshape(-1, 1))}}}), encoding="utf-8")
            (d / "geometrie" / "stare.json").write_text(json.dumps({"scris_la": 6000, "semne": {"A": .25}}), encoding="utf-8")
            o = parerile(d, 1000 * 7030)
            self.assertEqual(sorted(o["simturi"]), ["A", "C"])
            self.assertEqual([None if x is None else round(x, 3) for x in o["simturi"]["A"]], [None] * 6 + [.02, -.03, .04] + [None] * 9)
            self.assertEqual([None if x is None else round(x, 3) for x in o["simturi"]["C"][6:9]], [None, .08, .09])
            self.assertEqual(o["forme"], {"A": .25})
            self.assertEqual(parerile(d, 1000 * 6990), {"forme": {"A": .25}})      # minutul creierelor e după t
            self.assertEqual(parerile(d, 1000 * 7181), {"forme": {"A": .25}})      # vechi
            f.write_text("{", encoding="utf-8")
            self.assertEqual(parerile(d, 1000 * 7030), {"forme": {"A": .25}})

    def test_coada_plina(self):
        elibereaza = threading.Event()
        original = captura.Captura._scrie
        with patch.object(captura.Captura, "_scrie", lambda c: (elibereaza.wait(3), original(c))):
            c = captura.Captura(self.d, lambda *a: None)
            for i in range(5):
                c.minut(T + i * MIN, {}, {})
            self.assertEqual(c.coada.qsize(), 3)
            self.assertEqual(c.sarite, 2)
            self.assertFalse(self.i.exists())
            elibereaza.set()
            c.inchide()
        self.assertEqual(len(list(self.i.iterdir())), 3)
        self.assertEqual(citeste(self.d / "captura.json")["pierdute"], 2)

    def test_limita_disc_si_revenire(self):
        with patch.object(captura, "MAX_CADRE", 1):
            c = captura.Captura(self.d, lambda *a: None)
            c.minut(T, {}, {})
            c.minut(T + MIN, {}, {})
            c.inchide()
            self.assertEqual(len(list(self.i.iterdir())), 1)
            (self.i / f"{T}.json").unlink()
            c = captura.Captura(self.d, lambda *a: None)
            c.minut(T + MIN * 2, {}, {})
            c.inchide()
            self.assertEqual(citeste(self.i / f"{T + MIN * 2}.json")["pierdute"], 1)

    def test_disc_indisponibil(self):
        self.d.mkdir()
        self.i.touch()
        c = captura.Captura(self.d, lambda *a: None)
        c.minut(T, {}, {})
        c.inchide()
        d = citeste(self.d / "captura.json")
        self.assertEqual((d["pierdute"], d["erori_disc"]), (1, 1))


if __name__ == "__main__":
    unittest.main()
