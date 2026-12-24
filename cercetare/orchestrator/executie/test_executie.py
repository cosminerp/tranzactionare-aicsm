"""Teste pentru executie.py: secvențe construite de mână și o bucată reală mică (NEAR și SOL, 20.12.2026, 45 min).
Rulare:  python3 -m unittest test_executie   (din folderul livrare)"""
import csv, json, math, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import executie as E
from executie import ExecutorPasiv, Politica, ruleaza

T0 = 1_797_724_800          # o secundă oarecare
AICI = os.path.dirname(os.path.abspath(__file__))


def c(s, bid, ask, ultim=100.0, tr=-50.0, srv=None, bu=None, au=None):
    """Cotație la T0+s; ora tranzacției și a serverului se dau tot față de T0."""
    return dict(sec=T0 + s, bid=bid, ask=ask, ultim=ultim, ts_tranzactie=T0 + tr, ts_server=None if srv is None else T0 + srv, bid_usd=bu, ask_usd=au)


def da(o, L):
    for x in L:
        r = o.cotatie(**x)
    return r


class DeMana(unittest.TestCase):
    """Piață cu pasul 1: bid 100 / ask 104, mijloc 102."""

    def nou(self, sens=1, **p):
        return ExecutorPasiv(sens, 1.0, 300.0, Politica(**p))

    def test_asezat_apoi_umplut_de_o_tranzactie_prin_pret(self):
        o = self.nou()
        self.assertEqual(o.cotatie(**c(0, 100, 104)).stare, "in_drum")
        r = o.cotatie(**c(1, 100, 104)); self.assertEqual((r.stare, r.pret, r.comision_pb), ("asezat", 100.0, 0.0))
        r = o.cotatie(**c(3, 99, 104, ultim=99, tr=2.5, srv=2.9))
        self.assertEqual((r.stare, r.gata, r.pret, r.comision_pb, r.secunde), ("umplut", True, 100.0, 2.0, 3))
        self.assertAlmostEqual(r.cost_pb, (100 - 102) / 102 * 1e4 + 2); self.assertAlmostEqual(r.comision_usd, 0.06)

    def test_tranzactie_exact_la_pretul_nostru_nu_ajunge(self):
        L = [c(0, 100, 104), c(1, 100, 104), c(4, 100, 104, ultim=100, tr=3.0, srv=3.5)]
        self.assertFalse(da(self.nou(), L).gata)
        r = da(self.nou(optimist=True), L); self.assertEqual((r.stare, r.pret), ("umplut", 100.0))

    def test_nimic_in_secunda_asezarii(self):
        o = self.nou()                                              # tranzacția e la 1,8 s: ordinul a ajuns abia în secunda 1
        self.assertFalse(da(o, [c(0, 100, 104), c(1, 100, 104, ultim=99, tr=0.9, srv=1.0), c(2, 100, 104, ultim=99, tr=1.8, srv=2.0)]).gata)

    def test_tranzactie_de_dinainte_nu_conteaza(self):
        self.assertFalse(da(self.nou(), [c(0, 100, 104, ultim=95), c(1, 100, 104, ultim=95), c(9, 100, 104, ultim=95)]).gata)

    def test_pret_ramas_in_urma_fata_de_tranzactie(self):
        """A venit ora tranzacției noi, dar mesajul de preț e mai vechi: prețul de 95 e al tranzacției vechi, nu umple."""
        o = self.nou()
        r = da(o, [c(0, 100, 104, ultim=95), c(1, 100, 104, ultim=95), c(4, 100, 104, ultim=95, tr=3.5, srv=3.2)]); self.assertFalse(r.gata)
        r = o.cotatie(**c(5, 100, 104, ultim=101, tr=3.5, srv=4.1)); self.assertFalse(r.gata)
        # fără ora serverului: se așteaptă fie schimbarea prețului, fie 2 secunde
        o = self.nou()
        r = da(o, [c(0, 100, 104, ultim=95), c(1, 100, 104, ultim=95), c(4, 100, 104, ultim=95, tr=3.5)]); self.assertFalse(r.gata)
        r = o.cotatie(**c(6, 100, 104, ultim=95, tr=3.5)); self.assertEqual(r.stare, "umplut")

    def test_partea_opusa_ajunge_la_noi(self):
        r = da(self.nou(), [c(0, 100, 104), c(1, 100, 104), c(5, 98, 100)])
        self.assertEqual((r.stare, r.pret, r.motiv), ("umplut", 100.0, "partea opusă a ajuns la noi"))

    def test_se_muta_dupa_10_secunde_numai_cand_piata_fuge(self):
        o = self.nou()
        r = da(o, [c(0, 100, 104), c(1, 100, 104), c(5, 103, 107), c(9, 103, 107)]); self.assertEqual((r.stare, r.pret, r.mutari), ("asezat", 100.0, 0))
        r = o.cotatie(**c(10, 103, 107)); self.assertEqual((r.stare, r.pret, r.mutari), ("mutat", 103.0, 1))
        r = o.cotatie(**c(11, 103, 107)); self.assertEqual((r.stare, r.pret), ("asezat", 103.0))
        r = o.cotatie(**c(30, 101, 105)); self.assertEqual((r.stare, r.pret, r.mutari), ("asezat", 103.0, 1))        # piața a venit spre noi: rămânem
        r = o.cotatie(**c(31, 101, 105, ultim=102, tr=30.5, srv=30.9)); self.assertEqual((r.stare, r.pret), ("umplut", 103.0))
        self.assertAlmostEqual(r.cost_pb, (103 - 102) / 102 * 1e4 + 2)

    def test_fix_nu_se_muta(self):
        r = da(self.nou(verifica_s=0), [c(0, 100, 104), c(1, 100, 104), c(12, 110, 114), c(24, 120, 124)]); self.assertEqual((r.pret, r.mutari), (100.0, 0))

    def test_respins_la_sosire_si_reasezat(self):
        o = self.nou()
        r = da(o, [c(0, 100, 101), c(1, 97, 99)]); self.assertEqual((r.stare, r.pret, r.gata), ("mutat", 97.0, False)); self.assertIn("respins", r.motiv)
        r = o.cotatie(**c(2, 97, 99)); self.assertEqual((r.stare, r.pret), ("asezat", 97.0))

    def test_limita_apoi_imediat(self):
        o = self.nou(limita_s=30, alunecare_pb=0.0)
        r = da(o, [c(s, 100, 104) for s in range(0, 31, 5)]); self.assertEqual(r.stare, "trimis_imediat"); self.assertFalse(r.gata)
        r = o.cotatie(**c(31, 100, 105)); self.assertEqual((r.stare, r.pret, r.comision_pb, r.secunde), ("trecut_pe_imediat", 105.0, 5.0, 31))
        self.assertAlmostEqual(r.cost_pb, (105 - 102) / 102 * 1e4 + 5); self.assertAlmostEqual(r.comision_usd, 0.15)

    def test_alunecare_dupa_cantitatea_de_la_primul_nivel(self):
        o = ExecutorPasiv(1, 1.0, 300.0, Politica(limita_s=0), salt_pasi=2.0)
        r = da(o, [c(0, 100, 104), c(1, 100, 104, au=100.0)]); self.assertAlmostEqual(r.pret, 104 + 2 / 3 * 2.0)      # 200 din 300 USD de la nivelul următor

    def test_renunta(self):
        r = da(self.nou(limita_s=20, renunta=True), [c(s, 100, 104) for s in range(0, 25, 4)]); self.assertEqual((r.stare, r.gata, r.pret, r.comision_pb, r.cost_pb), ("renuntat", True, None, 0.0, None))

    def test_vanzarea_e_oglinda(self):
        r = da(self.nou(-1), [c(0, 100, 104), c(1, 100, 104), c(4, 100, 106, ultim=105, tr=3.0, srv=3.5)])
        self.assertEqual((r.stare, r.pret), ("umplut", 104.0)); self.assertAlmostEqual(r.cost_pb, (102 - 104) / 102 * 1e4 + 2)

    def test_treapta(self):
        self.assertEqual(self.nou(treapta=True).cotatie(**c(0, 100, 104)).pret, 101.0)
        self.assertEqual(self.nou(-1, treapta=True).cotatie(**c(0, 100, 104)).pret, 103.0)
        self.assertEqual(self.nou(treapta=True).cotatie(**c(0, 100, 101)).pret, 100.0)

    def test_date_vechi_nu_fac_nimic(self):
        o = self.nou(limita_s=30, alunecare_pb=0.0); da(o, [c(0, 100, 104), c(1, 100, 104)])
        r = o.cotatie(**c(400, 90, 94))                             # gol de 400 s: abia acum aflăm că piața a trecut prin noi
        self.assertEqual((r.stare, r.pret), ("umplut", 100.0))
        o = self.nou(limita_s=30, alunecare_pb=0.0); da(o, [c(0, 100, 104), c(1, 100, 104)])
        self.assertEqual(o.cotatie(**c(400, 110, 114)).stare, "trimis_imediat"); self.assertEqual(o.cotatie(**c(401, 111, 115)).pret, 115.0)

    def test_limita_atinsa_pe_date_vechi_asteapta_o_cotatie_noua(self):
        o = self.nou(limita_s=17, alunecare_pb=0.0); da(o, [c(0, 100, 104), c(1, 100, 104)])     # la secunda 17 ultima cotație are 16 s
        r = o.cotatie(**c(40, 110, 114)); self.assertEqual((r.stare, r.gata), ("trimis_imediat", False))
        self.assertEqual(o.cotatie(**c(41, 111, 116)).pret, 116.0)

    def test_latenta_mai_mare(self):
        o = self.nou(latenta_s=3); r = da(o, [c(s, 100, 104) for s in range(3)]); self.assertEqual(r.stare, "in_drum")
        self.assertEqual(o.cotatie(**c(3, 100, 104)).stare, "asezat")
        o = self.nou(latenta_s=3, limita_s=0, alunecare_pb=0.0); r = da(o, [c(0, 100, 104), c(1, 100, 105), c(2, 100, 106)]); self.assertFalse(r.gata)
        self.assertEqual(o.cotatie(**c(3, 100, 107)).pret, 107.0)
        o = self.nou(latenta_s=3, limita_s=5, alunecare_pb=0.0); r = da(o, [c(s, 100, 104 + s) for s in range(8)]); self.assertEqual((r.stare, r.gata), ("trimis_imediat", False))
        r = o.cotatie(**c(8, 100, 112)); self.assertEqual((r.stare, r.pret, r.secunde), ("trecut_pe_imediat", 112.0, 8))

    def test_cotatii_gresite_sau_repetate_se_ignora(self):
        o = self.nou(); da(o, [c(0, 100, 104), c(1, 100, 104)]); a = o.salveaza()
        for x in (c(2, None, 104), c(2, 104, 100), c(2, float("nan"), 104), c(1, 90, 91), c(0, 90, 91), c(2, 0, 104)):
            o.cotatie(**x)
        self.assertEqual(o.salveaza(), a)

    def test_retras_si_grabit(self):
        o = self.nou(); da(o, [c(0, 100, 104), c(1, 100, 104)]); self.assertEqual(o.renunta_acum().stare, "renuntat"); self.assertTrue(o.r.gata)
        o = self.nou(alunecare_pb=0.0); da(o, [c(0, 100, 104), c(1, 100, 104), c(2, 100, 104)]); self.assertEqual(o.grabeste().stare, "trimis_imediat")
        self.assertEqual(o.renunta_acum().stare, "trimis_imediat")  # nu se mai poate retrage
        r = o.cotatie(**c(3, 101, 105)); self.assertEqual((r.stare, r.pret, r.comision_pb), ("trecut_pe_imediat", 105.0, 5.0))

    def test_dupa_final_nu_se_mai_schimba(self):
        o = self.nou(); r = da(o, [c(0, 100, 104), c(1, 100, 104), c(5, 98, 100)]); self.assertIs(o.cotatie(**c(6, 90, 91)), r)

    def test_repornire_la_mijloc(self):
        L = [c(0, 100, 104), c(1, 100, 104), c(5, 103, 107), c(10, 103, 107), c(11, 103, 107), c(14, 101, 104, ultim=102, tr=13.0, srv=13.5)]
        o = self.nou(); da(o, L[:3]); o2 = ExecutorPasiv.reface(json.loads(json.dumps(o.salveaza()))); self.assertEqual(da(o2, L[3:]), da(o, L[3:])); self.assertEqual(o2.r.stare, "umplut")

    def test_argumente_gresite(self):
        for a in ((0, 1.0, 300.0), (1, 0.0, 300.0), (1, 1.0, -5.0)):
            self.assertRaises(ValueError, ExecutorPasiv, *a)


class BucataReala(unittest.TestCase):
    """Aceleași decizii prin simulatorul C (proba_reala.json) și prin modul: tip, secunde, mutări și cost identice."""
    POL = {"15m": Politica(), "5m": Politica(limita_s=300), "60s_verificare": Politica(limita_s=1800, verifica_s=60), "fix_10m": Politica(limita_s=600, verifica_s=0),
           "treapta_5m": Politica(limita_s=300, treapta=True), "renunta_1m": Politica(limita_s=60, renunta=True), "scurt_1m": Politica(limita_s=60), "imediat": Politica(limita_s=0),
           "15m_optimist": Politica(optimist=True), "15m_fara_ts_server": Politica()}

    def test_identic_cu_simulatorul_c(self):
        R = {}
        with open(os.path.join(AICI, "proba_reala.csv")) as f:
            for q in csv.DictReader(f):
                R.setdefault(q["simbol"], []).append(tuple(int(q[k]) if k == "sec" else float(q[k]) for k in ("sec", "bid", "ask", "ultim", "ts_tranzactie", "ts_server", "bid_usd", "ask_usd")))
        with open(os.path.join(AICI, "proba_reala.json")) as f:
            A = json.load(f)
        self.assertGreater(len(A), 500); tip = {"umplut": 1, "trecut_pe_imediat": 0, "renuntat": -1}
        for a in A:
            L = [q if a["politica"] != "15m_fara_ts_server" else q[:5] + (None,) + q[6:] for q in R[a["simbol"]] if q[0] >= a["t"]]
            r = ruleaza(L, a["sens"], a["pas"], marime_usd=300.0, politica=self.POL[a["politica"]], salt_pasi=a["salt"])
            self.assertTrue(r.gata, a); self.assertEqual((tip[r.stare], r.secunde, r.mutari), (a["tip"], a["secunde"], a["mutari"]), a)
            if a["cost"] is not None:
                self.assertAlmostEqual(r.cost_pb, a["cost"], places=6, msg=str(a))


class Formula(unittest.TestCase):
    def test_valori(self):
        self.assertAlmostEqual(E.cost_latura_imediat(3.6), 7.0)
        self.assertAlmostEqual(E.cost_latura_pasiv(1.0, 50.0), 2.85 + 0.40 + 0.325, places=6)
        self.assertAlmostEqual(E.timp_asteptare_min(5.0, 50.0), 0.2 + 0.35 + 0.85)

    def test_creste_cu_spreadul_agitatia_si_graba(self):
        v = [E.cost_latura_pasiv(s, 100.0) for s in (0.2, 1, 3, 6, 10, 15)]; self.assertEqual(v, sorted(v))
        v = [E.cost_latura_pasiv(5.0, 80.0, u) for u in (0, 10, 60, 300)]; self.assertEqual(v, sorted(v)); self.assertGreater(v[3], E.cost_latura_imediat(5.0))
        self.assertEqual(E.alege(5.0, 80.0, 0)[0], "asteapta"); self.assertEqual(E.alege(5.0, 80.0, 600)[0], "imediat")

    def test_fara_dovezi_costul_imediat(self):
        for s, v in ((30.0, 60.0), (5.0, 0.0), (5.0, float("nan")), (5.0, None)):
            self.assertEqual(E.cost_latura_pasiv(s, v), E.cost_latura_imediat(s))

    def test_economia_nu_trece_de_diferenta_de_comision(self):
        for s in (1, 5, 10, 18, 25):
            for v in (150, 300):
                self.assertLessEqual(E.cost_latura_imediat(s) - E.cost_latura_pasiv(s, v), 3.0 + 1e-9)


if __name__ == "__main__":
    unittest.main()
