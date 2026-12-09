"""Regimul pieței, descoperit de AI (fără praguri puse de mână): un model de grupare (Gaussian Mixture)
învață singur câte stări distincte are piața după trend, volatilitate, lărgime și dispersie,
apoi fiecare stare primește un nume din propriile ei caracteristici."""
import numpy as np
import pandas as pd

INPUTS = ["lead_r24", "lead_r72", "lead_vol", "breadth", "dispersion", "vol_ratio_med"]


def market_table(df: pd.DataFrame) -> pd.DataFrame:
    """Din rândurile (piață, bară) face un rând pe bară cu starea pieței ca întreg."""
    g = df.groupby("ts")
    t = pd.DataFrame({
        "lead_r24": g["lead_r24"].median(),
        "lead_r72": g["lead_r72"].median() if "lead_r72" in df else g["lead_r24"].median(),
        "lead_vol": g["vol24"].median(),
        "breadth": g["r24"].apply(lambda x: float((x > 0).mean())),
        "dispersion": g["r24"].std(),
        "vol_ratio_med": g["vol_ratio"].median(),
    })
    return t.replace([np.inf, -np.inf], np.nan).dropna()


class RegimeModel:
    def __init__(self):
        self.gm = None
        self.mu = None
        self.sd = None
        self.names = {}

    def fit(self, df: pd.DataFrame, n: int = 4) -> dict:
        from sklearn.mixture import GaussianMixture
        t = market_table(df)
        if len(t) < 300:
            return {}
        X = t[INPUTS].values
        self.mu, self.sd = X.mean(0), X.std(0) + 1e-12
        Z = (X - self.mu) / self.sd
        self.gm = GaussianMixture(n_components=n, covariance_type="full", random_state=7, n_init=3).fit(Z)
        lab = self.gm.predict(Z)
        cent = t.assign(r=lab).groupby("r")[INPUTS].mean()
        vol_hi = cent["lead_vol"].quantile(0.75)
        for r, c in cent.iterrows():
            if c["lead_vol"] >= vol_hi and c["lead_vol"] > cent["lead_vol"].median() * 1.3:
                nm = "volatil"
            elif c["lead_r72"] > 0.01 and c["breadth"] > 0.55:
                nm = "creștere largă"
            elif c["lead_r72"] < -0.01 and c["breadth"] < 0.45:
                nm = "scădere largă"
            else:
                nm = "lateral"
            self.names[int(r)] = nm
        counts = pd.Series(lab).value_counts(normalize=True)
        return {int(r): {"nume": self.names[int(r)], "pondere_timp": round(float(counts.get(r, 0)), 3)} for r in cent.index}

    def predict(self, df: pd.DataFrame) -> pd.Series:
        """Regimul pentru fiecare bară din df (index = ts)."""
        if self.gm is None:
            return pd.Series(dtype=int)
        t = market_table(df)
        if t.empty:
            return pd.Series(dtype=int)
        Z = (t[INPUTS].values - self.mu) / self.sd
        return pd.Series(self.gm.predict(Z), index=t.index)

    def save(self, path):
        import pickle
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps({"gm": self.gm, "mu": self.mu, "sd": self.sd, "names": self.names}))
        tmp.replace(path)

    def load(self, path):
        import pickle
        if path.exists():
            try:
                st = pickle.loads(path.read_bytes())
                self.gm, self.mu, self.sd, self.names = st["gm"], st["mu"], st["sd"], st["names"]
            except Exception:
                pass

    def name(self, r) -> str:
        return self.names.get(int(r), "necunoscut") if r is not None and r == r else "necunoscut"
