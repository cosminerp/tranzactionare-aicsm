"""Tabela finanțării reale Kraken pe piață (90 și 365 de zile), pentru costul de ținere al tuturor surselor.
Semn: pozitiv = LONG plătește, SHORT încasează; negativ = SHORT plătește, LONG încasează. Unități: % pe an din valoarea poziției."""
import sys; sys.path.insert(0, '/home/claude/orch/comun')
from comun import *
AN = 365
def orar():
    t = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category'})
    t['ts'] = pd.to_datetime(t.ts, utc=True).dt.tz_localize(None); t = t[t.ts < TAIERE]
    return t.pivot(index='ts', columns='simbol', values='rata_relativa')
def zilnic(H=None):
    """Finanțarea Kraken pe zi UTC: suma ratelor orare relative (fracție din valoare, plătită de LONG)."""
    H = orar() if H is None else H; d = H.resample('D').sum(min_count=20); d.columns = list(d.columns); return d
if __name__ == '__main__':
    F = zilnic(); u = F.index[-1]; F90 = F.loc[u - pd.Timedelta(days=89):]; F365 = F.loc[u - pd.Timedelta(days=364):]; pi = json.load(open(D + 'cost_kraken.json'))['piete']; T = {}
    for s in F.columns:
        a, b = F90[s].dropna(), F365[s].dropna()
        if len(b) < 14: continue
        w = lambda x: round(100 * AN * float(x), 2)
        T[s] = {'moneda': moneda(s), 'fel': 'moneda' if e_moneda(s) else 'altceva (actiune, indice, metal, energie, valuta)', 'volum_median_30z_usd': (pi.get(s) or {}).get('volum_median_30z_usd'),
                'zile_90': len(a), 'zile_365': len(b), 'mediana_an_pct_90': w(a.median()) if len(a) >= 14 else None, 'media_an_pct_90': w(a.mean()) if len(a) >= 14 else None,
                'mediana_an_pct_365': w(b.median()), 'media_an_pct_365': w(b.mean()), 'zile_cu_long_platind_pct_365': round(100 * float((b > 0).mean()), 1), 'p05_an_pct_365': w(b.quantile(.05)), 'p95_an_pct_365': w(b.quantile(.95))}
    T = dict(sorted(T.items(), key=lambda k: -(k[1]['volum_median_30z_usd'] or 0)))
    m = [v for v in T.values() if v['fel'] == 'moneda']; q = lambda L, c: round(float(np.median([v[c] for v in L if v[c] is not None])), 2)
    rez = {'nota': 'Finantare reala Kraken Futures, % pe an din valoare. Pozitiv = LONG plateste si SHORT incaseaza; negativ = invers. Foloseste media pentru costul asteptat, mediana pentru ziua obisnuita.', 'pana_la': str(u.date()), 'piete': len(T),
           'monede': {'numar': len(m), 'mediana_medianelor_90': q(m, 'mediana_an_pct_90'), 'mediana_medianelor_365': q(m, 'mediana_an_pct_365'), 'mediana_mediilor_90': q(m, 'media_an_pct_90'), 'mediana_mediilor_365': q(m, 'media_an_pct_365')}, 'tabel': T}
    json.dump(rez, open('/home/claude/orch/s_finantare/livrare/finantare_kraken.json', 'w'), ensure_ascii=False, indent=1)
    print(rez['monede']); d = pd.DataFrame(T).T; pd.set_option('display.width', 220); print(d.drop(columns=['fel', 'moneda']).head(30).to_string())
    g = d[d.fel == 'moneda'].reset_index(); g['treapta'] = pd.cut(np.arange(len(g)), [-1, 4, 19, 39, 79, 1000], labels=['1-5', '6-20', '21-40', '41-80', 'peste 80'])
    for c in ('media_an_pct_90', 'mediana_an_pct_90', 'media_an_pct_365', 'mediana_an_pct_365'): g[c] = g[c].astype(float)
    print(g.groupby('treapta', observed=True)[['media_an_pct_90', 'mediana_an_pct_90', 'media_an_pct_365', 'mediana_an_pct_365']].median())
    a = d[d.fel != 'moneda']; print(a.drop(columns=['fel']).to_string())
