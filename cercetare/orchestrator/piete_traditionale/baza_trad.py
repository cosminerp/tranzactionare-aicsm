"""Baza temei TRADITIONAL: citirea datelor Yahoo si Kraken ne-crypto, cu etichete de zi corecte. Ziua d = data UTC a sedintei; e cunoscuta la d+1 00:00 UTC."""
import sys, os; sys.path.insert(0, '/home/claude/orch/comun')
from comun import *
import comun
LU = '/home/claude/orch/s_traditional/lucru/'; LI = '/home/claude/orch/s_traditional/livrare/'
SFARSIT_ALEGERE_B = pd.Timestamp('2026-08-31')

def yahoo(camp='adj', pana=None):
    """{simbol: Series} din traditional_zilnic + traditional_lung (seria mai lunga castiga). Eticheta = data UTC a (deschiderii + 2 ore): valutele deschid la 23:00 UTC vara, Sydney la 23:00."""
    f = LU + 'yahoo.pkl'; src = [D + x for x in ('traditional_zilnic.csv.gz', 'traditional_lung.csv.gz') if os.path.exists(D + x)]
    if not os.path.exists(f) or os.path.getmtime(f) < max(os.path.getmtime(x) for x in src):
        O = {}
        for x in src:
            t = pd.read_csv(x); t['zi'] = (pd.to_datetime(t.ts, unit='s') + pd.Timedelta(hours=2)).dt.floor('D'); t = t[(t.zi < TAIERE)]
            for s, g in t.groupby('simbol'):
                g = g.dropna(subset=['c']); g = g[g.c > 0].drop_duplicates('zi', keep='last').set_index('zi').sort_index()[['ts', 'o', 'h', 'l', 'c', 'vol', 'adj']]
                if s not in O or len(g) > len(O[s]): O[s] = g
        pd.to_pickle(O, f)
    O = pd.read_pickle(f)
    return {s: g[camp][:pana] if pana is not None else g[camp] for s, g in O.items()} if camp else O

def orar_kraken():
    """Bare orare ale perpetuelor ne-crypto (+BTC, ETH): dict camp -> DataFrame ora x simbol. Bara T acopera [T, T+1h); deschiderea ei = primul pret dupa T."""
    f = LU + 'orar_trad.pkl'
    t = pd.read_pickle(f); idx = pd.date_range(t.dt.min(), t.dt.max(), freq='h')
    return {c: t.pivot(index='dt', columns='simbol', values=c).reindex(idx) for c in ('o', 'h', 'l', 'c', 'vol')}
def finantare_orara():
    """Rata relativa pe ora (pozitiv = LONG plateste). Index = ora in care se aplica."""
    x = pd.read_pickle(LU + 'fin_trad.pkl'); x['ora'] = x.dt.dt.floor('h'); p = x.pivot_table(index='ora', columns='simbol', values='rata_relativa', aggfunc='last'); return p.reindex(pd.date_range(p.index.min(), p.index.max(), freq='h'))
def sedinte_sua():
    """Sedintele bursei americane din barele ^GSPC: deschidere si inchidere in UTC (zilele scurte 2026: 27.11 si 24.12, inchid la 18:00 UTC)."""
    g = yahoo(None)['^GSPC']; d = pd.DataFrame({'desch': pd.to_datetime(g.ts, unit='s')}); d = d['2025-12-01':]; ora = d.desch.dt.strftime('%H:%M'); d = d[ora.isin(['13:30', '14:30'])]
    d['inch'] = d.desch + pd.Timedelta(hours=6.5); s = d.index.isin([pd.Timestamp('2026-11-27'), pd.Timestamp('2026-12-24')]); d.loc[s, 'inch'] = d.desch[s] + pd.Timedelta(hours=3.5); return d
def pe_zile(r):
    """Serie cu zile lucratoare -> calendar complet (sambata si duminica 0), ca masoara() sa anualizeze corect cu 365."""
    r = r.dropna(); return r.reindex(pd.date_range(r.index.min(), r.index.max(), freq='D')).fillna(0.0)
