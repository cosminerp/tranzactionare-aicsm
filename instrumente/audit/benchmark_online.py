"""Compară pe date sintetice două implementări M26. Exemplu: --baza rapoarte/baza/pariuai/model_m26.py."""
import argparse
import copy
import importlib.util
import json
import os
from pathlib import Path
import statistics
import sys
import time

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import numpy as np
from pariuai import model_m26 as M


def masoara(baza, n, repetari=11):
    r = np.random.default_rng(16)
    F = r.normal(size=(n, len(M.TRASATURI)))
    F[::7, 4] = np.nan
    y = 40 * F[:, 0] + r.normal(0, 60, n)
    y[::23] = np.nan
    prag = np.full(n, 50.0)
    cfg = M.config_baza()
    cfg["motive"] = [dict(id="r", text="test", cond=[["r60", ">", 0]])]
    model = M.model_nou(cfg)
    v = {"initial": baza, "nou": M}
    timp, cpu = {k: [] for k in v}, {k: [] for k in v}
    for i in range(repetari + 1):
        rezultat = {}
        for k in (list(v) if i % 2 else reversed(v)):
            m = copy.deepcopy(model)
            t, c = time.perf_counter(), time.process_time()
            v[k].actualizeaza(m, F, y, prag)
            if i:
                timp[k].append(1000 * (time.perf_counter() - t))
                cpu[k].append(1000 * (time.process_time() - c))
            rezultat[k] = m
        if rezultat["initial"] != rezultat["nou"]:
            raise AssertionError("parametrii modelului diferă")
        model = rezultat["nou"]
    med = {k: round(statistics.median(timp[k]), 3) for k in v}
    return dict(piete=n, repetari=repetari, mediana_ms=med, reducere_pct=round(100 * (1 - med["nou"] / med["initial"]), 1),
                cpu_total_ms={k: round(sum(cpu[k]), 1) for k in v}, modele_identice=True, sha=M.sha_model(model))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--baza", type=Path, required=True, help="copie de încredere a model_m26.py anterior")
    args = ap.parse_args()
    spec = importlib.util.spec_from_file_location("model_vechi", args.baza)
    baza = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(baza)
    print(json.dumps([masoara(baza, n) for n in (100, 195, 390)], indent=2))
