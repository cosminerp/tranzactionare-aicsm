"""Rulările pe DEV (22.09-15.11.2026). Nimic din perioada închisă: simularea se oprește la 15.11."""
from doua_burse_motor import *; from doua_burse_neutru import *; from doua_burse_neutru import neutru as neutru_; from doua_burse_pret import tranzactii, sumar
import time
R = {}; t0 = time.time(); BT = COM + [b for b in XP if b not in COM and b in SPS] + [b for b in KR if b not in XP and SPS.get(b, 99) <= 20]; M = matrice(sorted(set(BT)), redo='--redo' in sys.argv); parte = sys.argv[1] if len(sys.argv) > 1 else 'toate'
if parte in ('q1', 'toate'):
    G = pregateste_arb(M, COM); u = pd.DataFrame(G['U'], G['z'], COM)[DEV0:DEV1]; print('Q1 univers pe zi: început', int(u.iloc[14].sum()), 'sfârșit', int(u.iloc[-1].sum()), 'din', len(COM))
    for nume, N, H in (('1_A14', 14, 30), ('2_A7', 7, 30), ('3_A30', 30, 90)):
        d, h, x = arbitraj(G, N, H, pana=DEV1); y = rezumat_ = None; from doua_burse_motor import rezumat as rz; y = rz(d, DEV0, DEV1); hh = h[DEV0:]; e = hh.kraken + hh.okx; y |= {'pierdere_temporara_orara_pct': round(100 * float((e.cummax().clip(lower=0) - e).max()), 3), 'min_kraken_pct': round(100 * float(hh.kraken.min()), 2), 'min_okx_pct': round(100 * float(hh.okx.min()), 2), 'intrari': sum(j[2] != 'iese' for j in x['jurnal'])}; pb = (x['fin'].sum() - x['cost'].sum()); y['perechi_fin_plus_pct'] = round(100 * float((x['fin'].sum()[x['cost'].sum() > 0] > 0).mean())); R[nume] = y; print(nume, y)
        if nume == '1_A14': fa = x['fin'].sum(); ca = x['cost'].sum(); a = [b for b in COM if e_actiune(b)]; print('   din care acțiuni: fin %', round(100 * float(fa[a].sum()), 3), 'cost', round(100 * float(ca[a].sum()), 3), '| monede: fin', round(100 * float(fa.drop(a).sum()), 3), 'cost', round(100 * float(ca.drop(a).sum()), 3)); print('   poziții la 15.11:', {b: ('K+' if v > 0 else 'O+') for b, v in x['q'].iloc[-1].items() if v}); R[nume]['jurnal'] = x['jurnal']
if parte in ('q2', 'toate'):
    B = sorted(b for b in set(XP) | set(KR) if b in SPS and SPS[b] <= 20); D2 = date_neutru(M, B)
    for nume, N, bu in (('4_W30', 30, ('K', 'O')), ('5_W14', 14, ('K', 'O')), ('numai_Kraken_30', 30, ('K',)), ('numai_Kraken_14', 14, ('K',))):
        d, x = neutru(D2, N, bu, pana=DEV1); from doua_burse_motor import rezumat as rz; y = rz(d, DEV0, DEV1, cap=1.25); y['parte_short_pe_okx_pct'] = round(100 * float(d[DEV0:DEV1].pe_okx.sum() / max(d[DEV0:DEV1].notional.sum(), 1e-9)), 1); R[nume] = y; print(nume, y)
if parte in ('q3', 'toate'):
    for nume, k in (('6_P15', 1.5), ('7_P25', 2.5)): T = tranzactii(M, COM, k, pana=DEV1); R[nume] = sumar(T, DEV0, DEV1); print(nume, R[nume]); a = T[T.baza.map(e_actiune)]; print('   acțiuni', sumar(a, DEV0, DEV1) if len(a) else 0)
f = L.replace('lucru/', 'lucru3/') + 'dev.json'; o = json.load(open(f)) if os.path.exists(f) else {}; json.dump({**o, **R}, open(f, 'w'), ensure_ascii=False, indent=1, default=str); print(round(time.time() - t0, 1), 's')
