"""Flux înregistrat pentru testele contului curajos și ale jucătorilor lui: registrul adevărat Kraken Futures (evenimente publice de ordine, unite pe 250 ms, nivelurile până la 1,2% de preț), tranzacțiile, marcajul și tranzacțiile
Binance pentru PF_FETUSD și PF_MONUSD, 04.11.2026, 14:24–15:45 UTC. Trece prin același cod ca datele vii (`FluxViu.mesaj`), cu ora lui.

    from flux_curajos import CeasFals, Flux, piete, reia
    F = Flux(); C = CeasFals(F.t0); P = Proces(dosar, piete=piete(F), ceas=C, lim=LIM); reia(P, F, C)"""
import json
import tempfile
import time
from pathlib import Path

import numpy as np

from pariuai.curajos import casierie, plasa_mare
from pariuai.curajos.flux import fise_statice
from pariuai.curajos.piata import PiataVie

CALE = Path(__file__).with_name("date_curajos") / "flux_fet_mon.npz"
# probele nu atârnă de cele două fișiere care se schimbă fără cod: aici casierul stă în umbră, iar costul căderilor e cel de la scrierea lor (fișierele vii se verifică în test_curajos_casieria.py)
_F = Path(tempfile.mkdtemp(prefix="curajos_fise_"))
(_F / "casier.json").write_text('{"stare": "umbra", "treapta": 3}', encoding="utf-8")
_M = json.loads(plasa_mare.FISA.read_text(encoding="utf-8"))
_M["caderi"].update(usd_pe_zi=12.6, zi_ca_10_10_la_minim_usd=7350, zi_ca_10_10_la_inchidere_usd=4050, zi_ca_10_10_la_cate_zile=250, masurat=False)
(_F / "marimi.json").write_text(json.dumps(_M, ensure_ascii=False), encoding="utf-8")
casierie.FISIER, plasa_mare.FISA = _F / "casier.json", _F / "marimi.json"
casierie.procesor = lambda: 0.0                              # nici de cât de repede merge calculatorul: încetineala casierului se verifică în `test_viteza`, cu un ceas al ei
LIM = dict(tacere_kraken_ms=10**9, tacere_binance_ms=10**9, marcaj_vechi_ms=10**8, binance_ritm_min=0.5)      # înregistrarea are numai două piețe, deci tace mult mai des decât un flux viu
MARJA_10 = [{"numNonContractUnits": 0, "initialMargin": 0.1, "maintenanceMargin": 0.05}, {"numNonContractUnits": 500000, "initialMargin": 0.2, "maintenanceMargin": 0.1}]
MARJA_20 = [{"numNonContractUnits": 0, "initialMargin": 0.05, "maintenanceMargin": 0.025}]


class CeasFals:
    """Ora vine din flux."""
    corectie = corectie_binance = 0.0
    eroare_ms = 1.0

    def __init__(self, t=0):
        self.t = int(t)

    def ms(self):
        return self.t

    def brut(self):
        return float(self.t)

    def masoara(self, *_a, **_k):
        return True


class Flux:
    def __init__(self, cale=CALE):
        d = np.load(cale)
        self.simboluri, self.pas = [str(x) for x in d["piete"]], d["pas"].tolist()
        self.t0, self.t1 = int(d["t0"]), int(d["t1"])
        self.L = list(zip((d["dt"].astype("i8") + self.t0).tolist(), d["fel"].tolist(), d["piata"].tolist(), d["parte"].tolist(), d["P"].tolist(), d["q"].tolist()))
        self.inst = [[d[f"inst{i}{s}"].tolist() for s in (0, 1)] for i in range(len(self.simboluri))]


def piete(F) -> dict:
    """PiataVie pentru fiecare simbol din flux, cu marja europeană de 10× (5% la întreținere)."""
    st = fise_statice()["piete"]
    return {pf: PiataVie(pf, {**st[pf], "pas": pas, "zecimale": 0}, {"makerProtectionMillis": 20, "marginSchedules": {"europa": {"retail": MARJA_10}}, "marginLevels": MARJA_20}) for pf, pas in zip(F.simboluri, F.pas)}


def reia(P, F, C, pana_la=None, de_la=None, intarziere_ms=0, incalzire=True):
    """Trece fluxul prin gazdă ca pe unul viu: mesajele la ora lor, bătaia de ceas la 100 ms. Întoarce secundele de calcul."""
    f, t00 = P.flux, time.process_time()
    pana_la, C.t = pana_la or F.t1, max(C.t, de_la or F.t0)
    pf = [f.piete[s] for s in F.simboluri]
    f.mesaj(("K", None, "sus", ""), C.t)
    f.mesaj(("B", None, "sus", ""), C.t)
    seq, niv = [0] * len(pf), [[{int(a): b for a, b in x} for x in y] for y in F.inst]
    L, k = F.L, 0
    while k < len(L) and L[k][0] < C.t:                      # pornire din mijloc: registrul de la ora aceea
        _t, fel, i, parte, p, q = L[k]
        if fel == 0:
            niv[i][parte][p] = q
        k += 1
    for i, p in enumerate(pf):
        f.mesaj(("K", json.dumps({"feed": "book_snapshot", "product_id": p.simbol, "timestamp": C.t, "seq": 0, "bids": [{"price": a * p.pas, "qty": b} for a, b in niv[i][0].items() if b > 0],
                                  "asks": [{"price": a * p.pas, "qty": b} for a, b in niv[i][1].items() if b > 0]})), C.t)
        if incalzire and p.sigma is None:                    # abaterea și diferența obișnuită, ca din lumânările de dinainte
            v = next(x[5] for x in L if x[1] == 3 and x[2] == i)
            m = C.t // 60000
            s = (p.sigma_studiu if hasattr(p, "sigma_studiu") else fise_statice()["piete"][p.simbol].get("sigma")) or 8.0
            lum = {m - 240 + j: v * (1 + s * 1e-4 * (0.5 if j % 2 else -0.5)) for j in range(240)}
            f.mesaj(("R", (p.simbol, lum, {a: b * p.scara for a, b in lum.items()})), C.t)
    urm = C.t
    while k < len(L) and L[k][0] < pana_la:
        x = L[k][0]
        while urm + 100 <= x:
            urm += 100
            C.t = urm
            f.goleste_schimbarile(urm)
            f.bate(urm)
        C.t = max(x + intarziere_ms, urm)
        while k < len(L) and L[k][0] == x:
            _t, fel, i, parte, p, q = L[k]
            k += 1
            m = pf[i]
            if fel == 0:
                seq[i] += 1
                f.mesaj(("K", json.dumps({"feed": "book", "product_id": m.simbol, "side": "sell" if parte else "buy", "seq": seq[i], "price": p * m.pas, "qty": q, "timestamp": x})), C.t)
            elif fel == 1:
                f.mesaj(("K", json.dumps({"feed": "trade", "product_id": m.simbol, "side": "buy" if parte else "sell", "type": "fill", "seq": k, "time": x, "qty": q, "price": p * m.pas})), C.t)
            elif fel == 2:
                f.mesaj(("K", json.dumps({"feed": "ticker", "product_id": m.simbol, "markPrice": q, "relative_funding_rate": 1e-5, "volumeQuote": 2e6})), C.t)
            else:
                f.mesaj(("B", json.dumps({"data": {"e": "aggTrade", "s": m.binance, "p": repr(q * m.scara), "q": "1", "T": x, "m": False}})), C.t)
        f.goleste_schimbarile(C.t)
    return time.process_time() - t00
