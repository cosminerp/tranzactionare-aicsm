"""Semnalul variantei C1 (documentare: NU a trecut, nu se pune in contul comun). Functie pura, fara stare si fara fisiere."""
import numpy as np, pandas as pd
def tinte(date, zi):
    """date = {'c': inchideri orare, 'vol_usd': volum orar in USD}, tabele ora UTC (deschiderea barei) x simbol, cu BTCUSDT si ETHUSDT (sau PF_XBTUSD si PF_ETHUSD).
    zi = ora la care se tranzactioneaza (Timestamp UTC); se folosesc numai barele inchise pana atunci. Intoarce {simbol: pondere}; gol = nicio pozitie."""
    zi = pd.Timestamp(zi); S = [s for s in ('BTCUSDT', 'ETHUSDT', 'PF_XBTUSD', 'PF_ETHUSD') if s in date['c'].columns][:2]; ore = pd.date_range(zi - pd.Timedelta(hours=746), zi - pd.Timedelta(hours=1), freq='h')
    c = date['c'][S].reindex(ore).ffill().to_numpy(float); v = date['vol_usd'][S].reindex(ore).fillna(0).to_numpy(float).sum(1); r = np.concatenate([[np.nan], np.diff(np.log(c), axis=0).mean(1)])
    for t in range(len(ore) - 24, len(ore)):                  # ultimele 24 de bare inchise
        a, b = np.abs(r[t - 720:t]), v[t - 720:t]; ok = np.isfinite(a)
        if ok.sum() >= 600 and r[t] <= -5 * 1.4826 * np.median(a[ok]) and v[t] >= 5 * np.median(b): return {S[0]: 0.5, S[1]: 0.5}
    return {}
