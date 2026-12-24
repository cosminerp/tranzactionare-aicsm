"""Citirea datelor (prin comun.py) pentru nucleul Model2."""
import sys, os; sys.path.insert(0, '/home/claude/orch/comun'); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from comun import *
def finantare_zi(fis):
    """Suma ratelor pe zi UTC (fractie din pozitie), din fisierul lung simbol,ts,rata[...]"""
    try: t = pd.read_csv(D + fis)
    except EOFError:                                      # fisier trunchiat: se citeste ce exista (anuntat coordonatorului)
        import io, zlib; z = zlib.decompressobj(31); b = z.decompress(open(D + fis, 'rb').read()); b = b[:b.rfind(b'\n')]; t = pd.read_csv(io.BytesIO(b)); print('ATENTIE: fisier trunchiat', fis, t.simbol.nunique(), 'simboluri', t.simbol.iloc[-1]); t = t[t.simbol != t.simbol.iloc[-1]]
    t = t[t.ts.notna()]; ts = t.ts if t.ts.dtype.kind in 'if' else None
    h = pd.Timedelta(hours=1)                            # plata de la 00:00 apartine zilei care tocmai s-a incheiat (cine intra la 00:00 n-o mai plateste)
    zi = (pd.to_datetime(ts, unit='ms') - h).dt.floor('D') if ts is not None else (pd.to_datetime(t.ts, utc=True).dt.tz_localize(None) - h).dt.floor('D')
    col = 'rata_relativa' if 'rata_relativa' in t.columns else [c for c in t.columns if c not in ('simbol', 'ts')][0]
    x = t.assign(zi=zi).groupby(['zi', 'simbol'])[col].sum().unstack(); x.index = pd.DatetimeIndex(x.index); return x[x.index < TAIERE]
def incarca_date():
    d = {'spot': panou('zilnic.csv.gz'), 'perp': panou('binance_perp_zilnic.csv.gz'), 'kraken': kraken_zilnic()}          # complet: si contractele scoase intre timp
    if os.path.exists(D + 'binance_prima_zilnic.csv.gz'): d['prima'] = panou('binance_prima_zilnic.csv.gz')
    if os.path.exists(D + 'binance_finantare.csv.gz'): d['fin_binance'] = finantare_zi('binance_finantare.csv.gz')
    if os.path.exists(D + 'kraken_finantare.csv.gz'): d['fin_kraken'] = finantare_zi('kraken_finantare.csv.gz')
    return d
