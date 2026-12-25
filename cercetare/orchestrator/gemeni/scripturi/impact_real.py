"""Alunecarea adevărată a ordinelor grăbite, din tranzacțiile publice (1.10–23.12): preț mediu față de primul preț atins, pe mărimi. Tranzacțiile din aceeași milisecundă și aceeași parte = un ordin."""
from executie import *
from incarca5 import _cale
R = []
for s in ('GLDX', 'XAU', 'XAUT', 'PAXG', 'US100', 'QQQX', 'SOXL', 'SOXS'):
    x = pd.read_csv(_cale(s, 'executii'), usecols=['ts', 'pret', 'cant', 'taker']); x['usd'] = x.pret * x.cant; sg = np.where(x.taker == 'B', 1, -1); x['ord'] = x.pret * sg
    g = x.sort_values(['ts', 'taker', 'ord']).groupby(['ts', 'taker'], sort=False); o = pd.DataFrame({'usd': g.usd.sum(), 'cant': g.cant.sum(), 'prim': g.pret.first()}); o['mediu'] = o.usd / o.cant; o['sg'] = np.where(o.index.get_level_values(1) == 'B', 1, -1); o['al'] = 1e4 * o.sg * (o.mediu / o.prim - 1)
    zile = 84; r = {'S': s, 'ordine_pe_zi': round(len(o) / zile, 1), 'usd_pe_zi_mediu': round(o.usd.sum() / zile)}
    for a, b in ((0, 1000), (1000, 3000), (3000, 7000), (7000, 15000), (15000, 40000), (40000, 1e9)):
        q = o[(o.usd >= a) & (o.usd < b)]; r[f'{a / 1e3:g}–{b / 1e3:g}k' if b < 1e8 else '>40k'] = f"{len(q)}: {q.al.mean():.1f}" if len(q) else '0'
    R.append(r)
print('număr de ordine : alunecare medie (pb) pe mărimea ordinului'); print(pd.DataFrame(R).to_string(index=False)); pd.DataFrame(R).to_json(LU + 'impact_real.json', orient='records')
