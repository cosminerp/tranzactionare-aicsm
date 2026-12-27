import os
os.environ.setdefault("HF_HOME", "hf_cache"); os.environ["HF_HUB_OFFLINE"] = "1"      # numai ce e deja pe calculator: nu se descarcă nimic
from examen_comun import *
import torch
from chronos import BaseChronosPipeline
torch.set_num_threads(3); t0 = time.time(); pipe = BaseChronosPipeline.from_pretrained("amazon/chronos-2", device_map="cpu", torch_dtype=torch.float32)
D, R, H = date(), [], 7
for i, j in joi(D):
    ctx = []
    for q in j: x = np.log(D["c"][max(0, i - 365):i, q]); ctx.append(torch.tensor(x[np.isfinite(x)].astype(np.float32)))
    qs, me = pipe.predict_quantiles(inputs=ctx, prediction_length=H, quantile_levels=[.1, .5, .9]); s = np.array([float(np.asarray(m).reshape(-1)[-1]) - float(c[-1]) for m, c in zip(me, ctx)])
    R.append((i, j, s)); print(int(D["zile"][i]), len(j), round(time.time() - t0), "s", flush=True)
    if len(R) % 20 == 0: scrie("chronos2", D, R, {"model": "amazon/chronos-2", "dispozitiv": "cpu"})
scrie("chronos2", D, R, {"model": "amazon/chronos-2", "dispozitiv": "cpu", "gata": True, "secunde": round(time.time() - t0)})
