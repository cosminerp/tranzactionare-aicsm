"""Vocea Kronos: model open-source antrenat pe 12 miliarde de lumânări (opțional, se instalează cu Instaleaza_Kronos.bat).
Dacă nu e instalat, aplicația merge fără el, iar ponderea vocii rămâne 0."""
import math
import sys

import numpy as np
import pandas as pd

from .config import ROOT

KRONOS_DIR = ROOT / "kronos"


class KronosVoice:
    def __init__(self, store):
        self.store = store
        self.predictor = None
        self.error = None

    def available(self) -> bool:
        if self.predictor is not None:
            return True
        if not (KRONOS_DIR / "model").exists():
            self.error = "neinstalat"
            return False
        try:
            sys.path.insert(0, str(KRONOS_DIR))
            import torch
            from model import Kronos, KronosTokenizer, KronosPredictor  # din depozitul Kronos
            tok = KronosTokenizer.from_pretrained("NeoQuasar/Kronos-Tokenizer-base")
            mdl = Kronos.from_pretrained("NeoQuasar/Kronos-small")
            device = "cuda:0" if torch.cuda.is_available() else "cpu"
            self.predictor = KronosPredictor(mdl, tok, device=device, max_context=512)
            self.store.log(f"Kronos încărcat pe {device}")
            return True
        except Exception as e:
            self.error = str(e)[:200]
            return False

    def signals(self, candles: pd.DataFrame, symbols: list, horizon: int, bar_ms: int) -> dict:
        if not symbols or not self.available():
            return {}
        out = {}
        for s in symbols:
            g = candles[candles["symbol"] == s].sort_values("ts").tail(400)
            if len(g) < 200:
                continue
            df = pd.DataFrame({"open": g["o"].values, "high": g["h"].values, "low": g["l"].values,
                               "close": g["c"].values, "volume": g["v"].values,
                               "amount": (g["v"] * g["c"]).values})
            x_ts = pd.Series(pd.to_datetime(g["ts"].values, unit="ms"))
            last = int(g["ts"].iloc[-1])
            y_ts = pd.Series(pd.to_datetime([last + (i + 1) * bar_ms for i in range(horizon)], unit="ms"))
            try:
                pred = self.predictor.predict(df=df, x_timestamp=x_ts, y_timestamp=y_ts, pred_len=horizon,
                                              T=1.0, top_p=0.9, sample_count=3)
                exp_ret = math.log(float(pred["close"].iloc[-1]) / float(g["c"].iloc[-1]))
                vol = float(np.log(g["c"]).diff().tail(48).std() or 0.01)
                out[s] = float(np.tanh(exp_ret / (vol * math.sqrt(horizon))))
            except Exception as e:
                self.error = str(e)[:200]
        return out
