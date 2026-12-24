"""Deschide seiful O SINGURA data: C3 (01.01.2025-23.12.2026) si B4 (01.09-23.12.2026, numai informativ). Variantele sunt scrise dinainte in protocol.json."""
from familia_c import *
from ruleaza_c import preturi
def finantare_pe_sedinte(pf, idx):
    """Cat incaseaza SHORT intre doua sedinte (suma ratelor orare, cu weekendurile); 0 inainte de listarea pe Kraken."""
    f = finantare_orara()[pf].dropna(); f = f[f.index >= pd.Timestamp('2026-09-04')]; z = f.resample('D').sum().cumsum(); return z.reindex(pd.date_range(idx.min(), idx.max(), freq='D')).ffill().fillna(0.0).reindex(idx).diff().fillna(0.0)
def c3(pana=None):
    P = preturi(yahoo(None)); idx = panou_preturi({'a': P['SOXL'], 'b': P['SOXS']}, pana)[0].dropna().index; return dublu_short(P, pana=pana, fin=(finantare_pe_sedinte('PF_SOXLUSD', idx), finantare_pe_sedinte('PF_SOXSUSD', idx)))
if __name__ == '__main__':
    p = json.load(open(LI + 'protocol.json')); assert 'C3' in p['alegere']['C'] and 'B4' in p['alegere']['B']; out = {}
    d = c3(); n = pe_zile(d.net); assert abs(masoara(n)['dev_total']['net_an_pct'] - 6.3) < .15, masoara(n)['dev_total']
    out['C3'] = deschide_seiful('traditional_relativ', {'varianta': 'C3', 'regula': p['familia_C_relativ']['C3_SOXL_SOXS'], 'banda': .2, 'zi': 'joi'}, n, motiv='01.01.2025-23.12.2026; aleasa pe 2010-2024 (t 2,17)'); print('C3', out['C3']); d.to_pickle(LU + 'C3_tot.pkl')
    from familia_b import B4, evenimente, zilnic
    E = pd.read_pickle(LU + 'evenimente_b.pkl'); e, x = B4(E); z = zilnic(e); n = z.brut - z.cost + z.finantare; assert abs(float(n[:'2026-08-31'].sum()) - .0331) < .002, float(n[:'2026-08-31'].sum())
    out['B4'] = deschide_seiful('traditional_noapte', {'varianta': 'B4', 'regula': p['adaugat_dupa'][0]['regula']}, n['2026-09-01':], motiv='perioada 01.09-23.12.2026 (perpetuele pe actiuni nu exista inainte); alegere februarie-august 2026, t 1,29 sub prag: deschis numai ca informatie'); print('B4', out['B4']); z.to_pickle(LU + 'B4_tot.pkl'); x.to_pickle(LU + 'B4_cazuri.pkl')
    json.dump(out, open(LU + 'rez_seif.json', 'w'), ensure_ascii=False, indent=1, default=str)
