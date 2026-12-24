"""Partea 3: neutru pur pe Kraken (LONG spot + SHORT perpetuu), cu finanțarea Kraken reală din ultimul an. Fără alegere: o regulă fixă, scrisă în protocol.
Randamentul se dă pe capitalul blocat: 1 USD spot + 0,25 USD marjă pentru fiecare 1 USD SHORT (presupunere). De comparat cu 4% pe an fără risc."""
from baza import *
MARJA = .25; FARA_RISC = .04
SPOT = {'moneda': {'asteptare': .0040, 'imediat': .0080, 'tarif_vechi_asteptare': .0025, 'tarif_vechi_imediat': .0040}, 'xstock': {'asteptare': .0, 'imediat': .0008}}
SPREAD_SPOT = {'moneda': .0005, 'xstock': .0015}          # presupunere: spreadul total pe spot (nu avem carnetul spot); la ordin care așteaptă nu se plătește
def cost_dus_intors(s, fel, clasa):
    sp = SPOT[clasa][fel]; hs = 0 if 'asteptare' in fel else SPREAD_SPOT[clasa] / 2; pf = cost_latura(s, fel='asteptare' if 'asteptare' in fel else 'imediat') / 1e4; return 2 * (sp + hs) + 2 * pf
def regula(f, c, pe_zile=90, prag=FARA_RISC):
    """f = finanțarea pe zi (SHORT încasează). Intră când media pe 30 de zile × 365 > 4% + cost/90 zile; iese sub 4%. Costul: jumătate la intrare, jumătate la ieșire."""
    m = f.rolling(30, min_periods=30).mean().shift(1) * 365; e = 0; P = []; C = []
    for x in m:
        n = e
        if np.isfinite(x): n = 1 if (x > prag + c * 365 / pe_zile) else (0 if x < prag else e)
        else: n = 0
        C.append(abs(n - e) * c / 2); P.append(n); e = n
    P = pd.Series(P, index=f.index); C = pd.Series(C, index=f.index)
    if e: C.iloc[-1] += c / 2
    return P, C
if __name__ == '__main__':
    F = finantare_kraken(); pi = json.load(open(D + 'cost_kraken.json'))['piete']; inst = {x['symbol']: x for x in json.load(open(D + 'kraken_instrumente.json'))}; R = {}
    u = F.index[-1]; an = F.loc[u - pd.Timedelta(days=364):]; port = {}
    for s in F.columns:
        x = an[s].dropna(); vol = (pi.get(s) or {}).get('volum_median_30z_usd') or 0
        if len(x) < 60: continue
        cat = str(inst.get(s, {}).get('category')); clasa = 'xstock' if (cat.lower().startswith('xstock') or s.endswith('XUSD') and not e_moneda(s) and moneda(s) not in ('SPCXX', 'OPENAIX', 'ANTX')) else 'moneda' if (e_moneda(s) or moneda(s) in ('PAXG', 'XAUT')) else 'fara_spot_kraken'
        r = {'clasa': clasa, 'categorie': cat, 'volum_usd': vol, 'zile': len(x), 'finantare_an_pct': round(36500 * float(x.mean()), 1), 'ultimele_90z_an_pct': round(36500 * float(x.tail(90).mean()), 1), 'luni_pozitive_pct': round(100 * float((x.resample('ME').mean() > 0).mean()))}
        if clasa != 'fara_spot_kraken':
            for fel in SPOT[clasa]:
                c = cost_dus_intors(s, fel, clasa); r['cost_dus_intors_pct_' + fel] = round(100 * c, 2); r['tinut_fix_net_pe_capital_an_pct_' + fel] = round(100 * (float(x.mean()) * 365 - c * 365 / len(x)) / (1 + MARJA), 1); y = x.tail(90); r['ultimele_90z_net_pe_capital_an_pct_' + fel] = round(100 * (float(y.mean()) * 365 - c * 365 / 90) / (1 + MARJA), 1)
                P, C = regula(x, c); z = (P * x - C); zi = int(P.sum()); r['regula_' + fel] = {'zile_in_pozitie': zi, 'intrari': int((P.diff().fillna(P) > 0).sum()), 'net_pe_capital_total_pct': round(100 * float(z.sum()) / (1 + MARJA), 2), 'net_pe_capital_cat_e_in_pozitie_an_pct': round(100 * float(z.sum()) / (1 + MARJA) / zi * 365, 1) if zi else None}
                port.setdefault((clasa, fel), {})[s] = (P, z)
        R[s] = r
    SUM = {}
    for (cl, fel), d in port.items():
        ok = {s: v for s, v in d.items() if R[s]['volum_usd'] >= 1e5}; P = pd.DataFrame({s: v[0] for s, v in ok.items()}); Z = pd.DataFrame({s: v[1] for s, v in ok.items()}).fillna(0); n = P.sum(axis=1); r = (Z.sum(axis=1) / n.clip(lower=5)) / (1 + MARJA)      # capital împărțit egal între pozițiile deschise, minimum 5 locuri
        r = r[P.index[0]:]; SUM[cl + '_' + fel] = {'piete_urmarite': len(ok), 'pozitii_medii': round(float(n.mean()), 1), 'net_pe_capital_an_pct': round(36500 * float(r.mean()), 1), 'vol_an_pct': round(100 * float(r.std()) * 365 ** .5, 2), 'peste_fara_risc_pct': round(36500 * float(r.mean()) - 4 * float((n.clip(upper=5) / 5).mean()), 1), 'zile': len(r), 'cel_mai_rau_30z_pct': round(100 * float(r.rolling(30).sum().min()), 2)}
    json.dump({'presupuneri': {'marja_pe_1usd_short': MARJA, 'fara_risc': FARA_RISC, 'comision_spot': SPOT, 'spread_spot_presupus': SPREAD_SPOT}, 'sumar_regula': SUM, 'piete': dict(sorted(R.items(), key=lambda k: -k[1]['finantare_an_pct']))}, open(L + 'neutru.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(SUM, indent=0)); d = pd.DataFrame({k: {a: b for a, b in v.items() if not isinstance(b, dict)} for k, v in R.items()}).T; pd.set_option('display.width', 260)
    for cl in ('xstock', 'moneda'):
        q = d[(d.clasa == cl) & (d.volum_usd.astype(float) > 1e5)].sort_values('ultimele_90z_an_pct', ascending=False); q = q[[c for c in q.columns if q[c].notna().any() and c not in ('clasa', 'categorie')]]; q.columns = [c.replace('_net_pe_capital_an_pct', '').replace('cost_dus_intors_pct', 'c').replace('ultimele', 'u').replace('tinut_fix', 'fix').replace('asteptare', 'ast').replace('imediat', 'im').replace('tarif_vechi', 'tv') for c in q.columns]; print(cl, len(q)); print(q.head(24).to_string())
