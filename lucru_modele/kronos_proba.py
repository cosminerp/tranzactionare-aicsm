"""Lucrarea 4 (mandatul 06 §1–2, 07 §2.2): proba completă a plăcii (operație cu sincronizare la cronometrare), apoi Kronos-small
pe datele aplicației: procesor vs placă, același lot și același orizont, cu pregătirea datelor; loturi 1/2/4/8. Ponderile la
revizie fixată, cu sume de control. Viteza și calitatea primesc verdicte separate. Numai citire din aplicație."""
import json
import math
import sys
import time

from _comun import MODELE, PROIECT, log, manifest_pune, rezultat, sha256

import numpy as np
import pandas as pd
import torch

R = {"torch": torch.__version__, "cuda_compilat": torch.version.cuda, "cuda": torch.cuda.is_available()}
torch.set_num_threads(4)
dev_gpu = None
if R["cuda"]:
    R.update(placa=torch.cuda.get_device_name(0), capabilitate=list(torch.cuda.get_device_capability(0)), arhitecturi=torch.cuda.get_arch_list())
    try:
        x = torch.randn(2048, 2048, device="cuda")
        torch.cuda.synchronize()
        t = time.perf_counter()
        for _ in range(20):
            y = x @ x
        torch.cuda.synchronize()
        R["gpu_matmul_ms"] = (time.perf_counter() - t) * 1000 / 20
        dev_gpu = "cuda:0"
    except Exception as e:
        R["eroare_kernel_gpu"] = repr(e)[:400]
xc = torch.randn(2048, 2048)
t = time.perf_counter()
for _ in range(3):
    y = xc @ xc
R["cpu_matmul_ms"] = (time.perf_counter() - t) * 1000 / 3
log("proba plăcii:", R)

# ponderile, la revizie fixată
from huggingface_hub import HfApi, snapshot_download

sys.path.insert(0, str(MODELE / "kronos_src"))
from model import Kronos, KronosPredictor, KronosTokenizer  # noqa: E402

loc = {}
for repo, nume in (("NeoQuasar/Kronos-Tokenizer-base", "tokenizer"), ("NeoQuasar/Kronos-small", "small")):
    d = MODELE / f"kronos_{nume}"
    man_p = MODELE / "manifest_modele.json"
    man = json.loads(man_p.read_text(encoding="utf-8")) if man_p.exists() else {}
    if f"kronos_{nume}" not in man:
        info = HfApi().model_info(repo)
        snapshot_download(repo, revision=info.sha, local_dir=str(d))
        sume = {p.name: sha256(p) for p in d.iterdir() if p.is_file()}
        lic = getattr(getattr(info, "card_data", None), "license", None)
        manifest_pune(f"kronos_{nume}", {"depozit": repo, "revizie": info.sha, "licenta": lic, "sha256": sume})
    loc[nume] = d
tok = KronosTokenizer.from_pretrained(str(loc["tokenizer"]))
mdl = Kronos.from_pretrained(str(loc["small"]))

# datele aplicației: ultimele 420 de bare orare pentru cele mai lichide piețe; ultimele 6 bare sunt păstrate pentru verificare
import sqlite3
con = sqlite3.connect(f"file:{(PROIECT / 'date' / 'memorie.db').as_posix()}?mode=ro", uri=True, timeout=30)
sim = [r[0] for r in con.execute("SELECT symbol FROM candles WHERE ts > (SELECT MAX(ts) FROM candles) - 86400000*2 "
                                  "GROUP BY symbol ORDER BY SUM(v*c) DESC LIMIT 16")]
H, CTX, BAR = 6, 400, 3_600_000


def date_pentru(s):
    g = pd.read_sql("SELECT ts,o,h,l,c,v FROM candles WHERE symbol=? ORDER BY ts DESC LIMIT ?", con, params=(s, CTX + H)).iloc[::-1]
    if len(g) < CTX + H:
        return None
    x = g.iloc[:CTX]
    df = pd.DataFrame({"open": x["o"].values, "high": x["h"].values, "low": x["l"].values, "close": x["c"].values,
                       "volume": x["v"].values, "amount": (x["v"] * x["c"]).values})
    xt = pd.Series(pd.to_datetime(x["ts"].values, unit="ms"))
    yt = pd.Series(pd.to_datetime([int(x["ts"].iloc[-1]) + (i + 1) * BAR for i in range(H)], unit="ms"))
    real = float(g["c"].iloc[-1])
    return df, xt, yt, float(x["c"].iloc[-1]), real


def _cheama(f, **k):
    try:
        return f(**k, verbose=False)
    except TypeError:
        return f(**k)


def _goleste_cache_rope():
    """Kronos (model/module.py, RotaryPositionalEmbedding) ține cos/sin într-un cache pe dispozitivul primei rulări și îl
    refolosește la aceeași lungime: după rularea pe procesor, rularea pe placă dădea „cuda:0 and cpu”. Golim cache-ul."""
    for m in list(mdl.modules()) + list(tok.modules()):
        if hasattr(m, "seq_len_cached"):
            m.seq_len_cached, m.cos_cached, m.sin_cached = None, None, None


def ruleaza(device, lot):
    _goleste_cache_rope()
    torch.manual_seed(7)
    pred = KronosPredictor(mdl, tok, device=device, max_context=512)
    if device.startswith("cuda"):
        torch.cuda.reset_peak_memory_stats()
    t0 = time.perf_counter()
    lote = [sim[i:i + lot] for i in range(0, len(sim), lot)]
    rez = []
    t_date = 0.0
    for grup in lote:
        td = time.perf_counter()
        d = [(s, date_pentru(s)) for s in grup]
        d = [(s, x) for s, x in d if x is not None]
        t_date += time.perf_counter() - td
        if not d:
            continue
        if lot > 1 and hasattr(pred, "predict_batch"):
            out = _cheama(pred.predict_batch, df_list=[x[0] for _, x in d], x_timestamp_list=[x[1] for _, x in d],
                          y_timestamp_list=[x[2] for _, x in d], pred_len=H, T=1.0, top_p=0.9, sample_count=1)
        else:
            out = [_cheama(pred.predict, df=x[0], x_timestamp=x[1], y_timestamp=x[2], pred_len=H, T=1.0, top_p=0.9, sample_count=1)
                   for _, x in d]
        for (s, x), o in zip(d, out):
            p = float(o["close"].iloc[-1])
            rez.append({"simbol": s, "ultim": x[3], "prognoza": p, "real": x[4],
                        "sens_corect": (p - x[3]) * (x[4] - x[3]) > 0})
    if device.startswith("cuda"):
        torch.cuda.synchronize()
    tot = time.perf_counter() - t0
    return {"dispozitiv": device, "lot": lot, "simboluri": len(rez), "total_s": round(tot, 2), "pregatire_date_s": round(t_date, 2),
            "s_pe_simbol": round(tot / max(len(rez), 1), 3),
            "vram_varf_mb": round(torch.cuda.max_memory_allocated() / 2**20, 1) if device.startswith("cuda") else None,
            "sens_corect": sum(r["sens_corect"] for r in rez), "detalii": rez}


R["are_predict_batch"] = hasattr(KronosPredictor, "predict_batch")
R["rulari"] = []
for dev in ["cpu"] + ([dev_gpu] if dev_gpu else []):
    for lot in ([1] if dev == "cpu" else [1, 2, 4, 8]):
        try:
            r = ruleaza(dev, lot)
            log(dev, "lot", lot, r["total_s"], "s,", r["s_pe_simbol"], "s/simbol, VRAM", r["vram_varf_mb"])
            R["rulari"].append(r)
        except Exception as e:
            log("eroare", dev, lot, repr(e)[:300])
            R["rulari"].append({"dispozitiv": dev, "lot": lot, "eroare": repr(e)[:400]})
            if "out of memory" in repr(e).lower():
                torch.cuda.empty_cache()
                break
R["nota_calitate"] = ("sensul pe ultimele 6 bare ale celor mai lichide 16 piețe, o singură mostră: NU e examen; "
                      "examenul prospectiv cere momente noi și reperele din 03–05")
rezultat("kronos", R)
log("gata Kronos")
