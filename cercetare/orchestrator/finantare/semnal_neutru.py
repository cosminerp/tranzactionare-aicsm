"""Neutru pur: LONG spot (acțiune tokenizată) + SHORT perpetuul ei pe Kraken. Funcție pură, regula fixă din protocol (11_N), fără nimic reglat.
finantare = DataFrame zi UTC × 'PF_…', suma ratelor orare relative din zi (pozitiv = LONG plătește, SHORT încasează); se folosesc numai zilele dinainte de zi.
cost_dus_intors = {simbol: fracție} pentru toate cele patru laturi (spot + perpetuu, intrare + ieșire); deschise = simbolurile ținute deja.
Întoarce {simbol: parte din capital}: atât LONG spot și tot atât SHORT perpetuu; restul capitalului e marja (25% din fiecare poziție)."""
import pandas as pd
FARA_RISC, ZILE_MEDIE, ZILE_AMORTIZARE, MARJA, LOCURI_MIN = .04, 30, 90, .25, 5
def tinte_neutru(finantare, zi, cost_dus_intors, deschise=()):
    zi = pd.Timestamp(zi).normalize(); f = finantare[finantare.index < zi].reindex(pd.date_range(zi - pd.Timedelta(days=ZILE_MEDIE), periods=ZILE_MEDIE)); m = f.mean()[f.notna().all()] * 365
    tin = [s for s in cost_dus_intors if s in m.index and (m[s] > FARA_RISC + cost_dus_intors[s] * 365 / ZILE_AMORTIZARE or (s in deschise and m[s] >= FARA_RISC))]
    return {s: 1 / max(LOCURI_MIN, len(tin)) / (1 + MARJA) for s in tin}
if __name__ == '__main__':          # test de reproducere: aceleași intrări și ieșiri ca studiul (neutru.regula), zi cu zi, pe tot anul
    from neutru import *
    F = finantare_kraken(); an = F.loc[F.index[-1] - pd.Timedelta(days=364):]; J = json.load(open(L + 'neutru.json')); X = [s for s, r in J['piete'].items() if r['clasa'] == 'xstock' and r['volum_usd'] >= 1e5]; c = {s: cost_dus_intors(s, 'imediat', 'xstock') for s in X}
    P = pd.DataFrame({s: regula(an[s].dropna(), c[s])[0] for s in X}).reindex(an.index).fillna(0); d = (); rau = 0
    for z in an.index:
        d = tuple(tinte_neutru(an[X], z, c, d)); rau += set(d) != set(P.columns[P.loc[z] > 0])
    print('zile diferite față de studiu:', rau, 'din', len(an)); assert rau == 0; print('ținta de azi (23.12.2026):', {k: round(v, 3) for k, v in tinte_neutru(an[X], an.index[-1], c, d).items()}); print('TEST TRECUT')
