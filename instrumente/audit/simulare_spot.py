"""Experiment sintetic, reproductibil. Nu citește date, setări sau conturi de tranzacționare.

Antrenează un model M26 pe un semnal artificial. Îl îngheață înaintea a două regimuri
de test, unul cu semnal persistent și unul cu semnal inversat. Execuția trece prin M27.
Compară cu o copie de încredere a implementării anterioare (--baza), dacă este furnizată.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
from pariuai import model_m26 as M, portofoliu_spot as P

SEED = 20261216
SIMBOLURI = [f"SPOT:TEST{i}/USD" for i in range(8)]
T0 = 1_798_000_000 // 3600 * 3600


def flux(seed=SEED, regim="inversare"):
    r = np.random.default_rng(seed)

    def intrari(n):
        F = r.normal(size=(n, len(M.TRASATURI)))
        F[:, M.IDX["spread_pb"]] = 10
        return F

    F = intrari(2000)
    y = 190 * F[:, 0] + r.normal(0, 180, len(F))
    model = M.antreneaza_lot(M.config_baza(), F, y, np.full(len(F), 70.0))
    for k in range(240):
        t = T0 + k * 7200
        F = intrari(len(SIMBOLURI))
        out = M.prezice(model, F, F[:, M.IDX["spread_pb"]])
        semn = {"inversare": 1 if k < 120 else -1, "persistent": 1,
                "revenire": -1 if k < 120 else 1, "zgomot": 0}[regim]
        schimbare = semn * 190 * F[:, 0] + r.normal(0, 180, len(F))
        # La o pereche din cinci ultima cotație precedă momentul admis, apoi fluxul lipsește 35 s.
        lipsa = r.random(len(F)) < 0.20
        def piata(sec, iesire=False):
            return {s: dict(bid=99.95 * factor, ask=100.05 * factor, vol24=100_000,
                            ts_primit=t + (1 if sec == 3 and lipsa[i] else sec))
                    for i, s in enumerate(SIMBOLURI)
                    for factor in [float(np.exp(schimbare[i] / 1e4)) if iesire else 1.]}
        yield t, dict(out=out, calitate=np.ones(len(F))), piata(0), piata(3), piata(3604, True)


def executa(modul, date, stres):
    with tempfile.TemporaryDirectory() as d:
        taxa = (P.TAXA_PB + P.ALUNECARE_PB) * (1.5 if stres else 1.) - P.ALUNECARE_PB
        p = modul.PortofoliuSpot(d, taxa_pb=taxa)
        try:
            for t, prog, initial, intrare, iesire in date:
                p.decide(t, prog, SIMBOLURI, initial)
                p.pas(t + 3, intrare)
                p.pas(t + 36, {})
                p.pas(t + 3604, iesire)
            raport = p.raport()
            rows = p.db.execute("SELECT decizie_ts, SUM(net_usd) FROM pozitii WHERE stare='inchis' GROUP BY decizie_ts ORDER BY decizie_ts").fetchall()
            profit, pierdere = p.db.execute("SELECT SUM(max(net_usd,0)), -SUM(min(net_usd,0)) FROM pozitii WHERE stare='inchis'").fetchone()
            if raport["deschise"] or abs(raport["net_usd"] - (profit - pierdere)) > 0.006:
                raise AssertionError("registru neînchis sau nereconciliat")
            capital = 10000. + np.cumsum([0.] + [r[1] for r in rows])
            varf = np.maximum.accumulate(capital)
            return dict(inchise=raport["inchise"], anulate=raport["anulate"], brut_usd=raport["brut_usd"],
                        pauza_umbra=raport.get("pauza_umbra"),
                        costuri_usd=raport["taxe_usd"], net_usd=raport["net_usd"],
                        castigatoare_pct=round(100 * raport["castigatoare"] / raport["inchise"], 2),
                        factor_profit=round(profit / pierdere, 3) if pierdere else None,
                        scadere_max_la_inchideri_pct=round(100 * float(np.max((varf - capital) / varf)), 4),
                        net_pe_regim_usd=[round(sum(v for t, v in rows if (t >= T0 + 120 * 7200) == rev), 2)
                                         for rev in (False, True)])
        finally:
            p.db.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--baza", type=Path, help="copie de încredere a portofoliu_spot.py anterior")
    ap.add_argument("--verificare", action="store_true", help="20 de probe suplimentare, fără reglare de parametri")
    args = ap.parse_args()
    if args.verificare:
        probe = {}
        for regim in ("persistent", "inversare", "revenire", "zgomot"):
            probe[regim] = []
            for seed in range(101, 106):
                rezultat = executa(P, list(flux(seed, regim)), False)
                probe[regim].append(dict(seed=seed, **rezultat["pauza_umbra"]))
        print(json.dumps(probe, indent=2))
        sys.exit(0)
    mod = {"curent": P}
    if args.baza:
        spec = importlib.util.spec_from_file_location("pariuai.spot_initial", args.baza)
        initial = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(initial)
        mod["initial"] = initial
    date = list(flux())
    print(json.dumps(dict(seed=SEED, oportunitati=len(date) * len(SIMBOLURI), reper_numerar_usd=0,
                          rezultate={k: {"normal": executa(m, date, False), "taxe_plus_50": executa(m, date, True)}
                                     for k, m in mod.items()}), indent=2))
