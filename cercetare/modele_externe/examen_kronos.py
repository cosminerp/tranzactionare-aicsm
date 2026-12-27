from examen_comun import *
import pandas as pd, torch
M = AICI.parent; sys.path.insert(0, str(M / "kronos_src")); t0 = time.time()
from model import Kronos, KronosPredictor, KronosTokenizer  # noqa: E402
dev = "cuda:0" if torch.cuda.is_available() else "cpu"; torch.manual_seed(7)
p = KronosPredictor(Kronos.from_pretrained(str(M / "kronos_small")), KronosTokenizer.from_pretrained(str(M / "kronos_tokenizer")), device=dev, max_context=512)
D, R, L, H, LOT, N = date(), [], 120, 7, 40, 8
for i, j in joi(D):
    x_ts = pd.Series(pd.to_datetime(D["zile"][i - L:i].astype("int64") * 86400, unit="s")); y_ts = pd.Series(pd.to_datetime(D["zile"][i:i + H].astype("int64") * 86400, unit="s")); s = np.full(len(j), np.nan)
    for a in range(0, len(j), LOT):
        k = j[a:a + LOT]; df = [pd.DataFrame({"open": D["o"][i - L:i, q], "high": D["h"][i - L:i, q], "low": D["l"][i - L:i, q], "close": D["c"][i - L:i, q], "volume": np.nan_to_num(D["v"][i - L:i, q]), "amount": np.nan_to_num(D["v"][i - L:i, q] * D["c"][i - L:i, q])}).astype(float).ffill().bfill() for q in k]
        out = p.predict_batch(df_list=df, x_timestamp_list=[x_ts] * len(k), y_timestamp_list=[y_ts] * len(k), pred_len=H, T=1.0, top_p=0.9, sample_count=N, verbose=False)
        s[a:a + LOT] = [np.log(max(float(y["close"].iloc[-1]), 1e-12) / float(D["c"][i - 1, q])) for y, q in zip(out, k)]
    R.append((i, j, s)); print(int(D["zile"][i]), len(j), round(time.time() - t0), "s", flush=True)
    if len(R) % 20 == 0: scrie("kronos", D, R, {"model": "NeoQuasar/Kronos-small", "dispozitiv": dev})
scrie("kronos", D, R, {"model": "NeoQuasar/Kronos-small", "dispozitiv": dev, "gata": True, "secunde": round(time.time() - t0)})
