"""Reguli pe care AI-ul NU le poate schimba: levier, risc pe tranzacție, stop zilnic, stop total, pariuri corelate."""
import numpy as np
import pandas as pd


COST_MAX = 0.10  # un cost estimat peste 10% din noțional e o eroare de date: nu micșorează poziția mai mult de atât


def market_leverage(settings: dict, symbol: str, max_exchange: float) -> int:
    lev = settings.get("levier_piete", {}).get(symbol, settings.get("levier_global", 2))
    return int(max(1, min(int(lev), int(max_exchange or 50))))


def stop_distance(atr_pct: float, vol: float = None, horizon: int = 6, mult: float = 1.0) -> float:
    """Stop la max(2 x ATR, 1,2 x volatilitatea pe orizont): destul de larg cât să nu fie atins de zgomot.
    `mult` (setarea stop_mult, variată de laborator) îl lărgește sau îl strânge."""
    a = atr_pct if (atr_pct and atr_pct == atr_pct) else 0.01
    v = (vol * horizon ** 0.5 * 1.2) if (vol and vol == vol) else 0.0
    return float(min(min(max(2.0 * a, v, 0.004), 0.08) * float(mult or 1.0), 0.15))


def correlations(candles: pd.DataFrame, symbols: list, bars: int = 300) -> pd.DataFrame:
    sub = candles[candles["symbol"].isin(symbols)]
    if sub.empty:
        return pd.DataFrame()
    piv = sub.pivot_table(index="ts", columns="symbol", values="c").tail(bars)
    return np.log(piv).diff().corr(min_periods=50)


def simbol_carte(k: str) -> str:
    """Cheia din cartea de poziții → simbolul pieței (acoperirea „acoperire:BTC/USD:USD” e BTC)."""
    return str(k).split(":", 1)[1] if str(k).startswith("acoperire:") else str(k)


def corelatii_pentru_dimensionare(candles: pd.DataFrame, candidati, carte, bars: int = 300) -> pd.DataFrame:
    """Mandatul 11 §3: matricea pentru TOȚI candidații care pot ajunge la dimensionare și TOATE expunerile din carte
    (pozițiile aplicației, cele externe, acoperirile), cu aceleași lumânări de la momentul T. Înainte: primii 60 de
    candidați în ordinea de dinaintea filtrării și sortării după E_net — un candidat de pe locul 61, corelat cu o poziție
    vie, urca în clasament și trecea de controlul grupului fiindcă nu era în matrice."""
    sim = list(dict.fromkeys([str(x) for x in candidati] + [simbol_carte(k) for k in carte]))
    return correlations(candles, sim, bars)


class RiskGate:
    def __init__(self, settings: dict, equity: float, day_start_equity: float, peak: float):
        self.s = settings
        self.equity = equity
        self.day_start = day_start_equity
        self.peak = peak  # maximul atins de cont: stopul total se mută în sus odată cu profitul

    def daily_breached(self) -> bool:
        return self.equity <= self.day_start * (1 - self.s["stop_zilnic_pct"] / 100.0)

    def total_breached(self) -> bool:
        return self.equity <= self.peak * (1 - self.s["stop_total_pct"] / 100.0)

    def drawdown_pct(self) -> float:
        return 100.0 * (1 - self.equity / self.peak) if self.peak else 0.0

    def preventive_scale(self) -> float:
        """De la 70% din drumul spre stopul total (ex. -7% din -10%), riscul pe tranzacție se înjumătățește."""
        return 0.5 if self.drawdown_pct() >= 0.7 * self.s["stop_total_pct"] else 1.0

    def room_left(self, open_positions: dict) -> float:
        """Protejează și maximul istoric, inclusiv înainte de atingerea stopului total."""
        from .paznic_m31 import buget
        riscuri = [p.get("risk_usd") for p in open_positions.values()]
        if any(r is None or not np.isfinite(r) or r < 0 for r in riscuri):
            return 0.0
        return buget(self.equity, self.day_start, self.peak, sum(riscuri),
                     self.s["stop_zilnic_pct"], self.s["stop_total_pct"])

    def size(self, symbol: str, price: float, atr_pct: float, max_exchange: float, open_positions: dict,
             corr: pd.DataFrame, side: int, risk_scale: float = 1.0, vol: float = None, horizon: int = 6,
             cost_frac: float = 0.0):
        """Returnează (unități, levier, distanță stop) sau (0, motiv).
        `cost_frac`: costul execuției dus-întors ca fracție din noțional (comisioane, alunecare, jumătate de spread la
        intrare și la ieșire). Mărimea se face pe distanța până la stop PLUS acest cost, ca pierderea reală la stop să fie
        bugetul de risc, nu mai mult (controlul C3, 8.12: NATGAS cu spread 0,59% pierdea 1,44 × riscul declarat).
        0 (implicit) = ca înainte."""
        if sum(1 for k in open_positions if not str(k).startswith("acoperire:")) >= int(self.s["max_pozitii"]):
            return 0, "număr maxim de poziții atins"
        lev = market_leverage(self.s, symbol, max_exchange)
        sd = stop_distance(atr_pct, vol, horizon, self.s.get("stop_mult", 1.0))
        risk_pct = self.s["risc_pe_tranzactie_pct"] / 100.0 * risk_scale
        # riscul rămas până la stopul zilnic: poziția nouă nu poate risca mai mult decât a mai rămas din bugetul zilei
        room = self.room_left(open_positions)
        if room <= 0 or not np.isfinite(risk_pct) or risk_pct <= 0 or not np.isfinite(price) or price <= 0:
            return 0, "buget de risc epuizat sau date invalide"
        risk_pct = min(risk_pct, self.s["risc_pe_tranzactie_pct"] / 100.0)
        trade_risk = min(self.equity * risk_pct, room)
        if trade_risk < self.equity * 0.001:
            return 0, "bugetul de risc al zilei e consumat"
        # pariuri corelate = un singur pariu mare. Mandatul 11 §3: controlul se face pentru ORICE candidat (nu numai când
        # simbolul e în matrice). Corelația lipsă sau istoricul insuficient (sub 50 de bare comune): regula CONSERVATOARE
        # explicită — o poziție pe aceeași latură se socotește în același grup, iar motivul refuzului o spune.
        if corr is not None:
            same_bet, necunoscute = 0.0, 0
            for s2, p in open_positions.items():
                r2 = float(p.get("risk_usd") or 0.0)
                if r2 <= 0:
                    continue
                k2 = simbol_carte(s2)
                c = None
                if not corr.empty and symbol in corr.columns and k2 in corr.columns:
                    c = corr.loc[symbol, k2]
                if c is None or not np.isfinite(c):
                    if p["side"] == side:
                        same_bet += r2
                        necunoscute += 1
                    continue
                if (c > 0.7 and p["side"] == side) or (c < -0.7 and p["side"] != side):
                    same_bet += r2
            cluster_cap = self.equity * self.s["stop_zilnic_pct"] / 100.0 * 0.5  # un grup corelat: max jumătate din bugetul zilei
            if same_bet + trade_risk > cluster_cap:
                if necunoscute:
                    return 0, ("prea expus pe același tip de mișcare (corelație necunoscută sau istoric insuficient: "
                               "tratată conservator ca pariu corelat)")
                return 0, "prea expus pe același tip de mișcare (poziții corelate)"
        c = float(cost_frac) if (cost_frac is not None and cost_frac == cost_frac and cost_frac > 0) else 0.0
        notional_risk = trade_risk / (sd + min(c, COST_MAX))
        cap_total = self.equity * int(self.s["levier_global"])
        used = sum(p["notional"] for p in open_positions.values())
        avail = cap_total - used
        per_pos_cap = self.equity * lev * 0.35
        notional = min(notional_risk, avail, per_pos_cap)
        if notional < 10:
            return 0, "nu mai e marjă disponibilă la levierul ales"
        return notional / price, lev, sd
