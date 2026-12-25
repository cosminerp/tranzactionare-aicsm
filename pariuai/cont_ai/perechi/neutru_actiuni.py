"""NEUTRU PE ACȚIUNI: LONG spot xStock + SHORT perpetuul aceleiași acțiuni, pe Kraken. Modul pentru aplicație (bani virtuali). Funcții pure: nu citesc fișiere, nu cer nimic din rețea, nu țin stare ascunsă.

tinte(date, zi) hotărăște la zi 00:00 UTC, numai din zile dinainte de zi. date:
  'finantare'        DataFrame zi UTC × 'PF_…': suma ratelor orare RELATIVE din zi (pozitiv = LONG plătește, SHORT încasează)
  'volum_spot_usd', 'volum_perp_usd'   DataFrame zi × 'PF_…'
  'spread_spot_pb', 'spread_perp_pb'   {PF: puncte de bază} măsurate acum
  'deschise'         {PF: valoarea de acum a spotului / cont}      'oprit'  True dacă frâna pe tot e trasă (din răspunsul de ieri)
  opționale: 'spot_deschis' {PF: bool} (False = spotul nu se tranzacționează acum, nu se atinge perechea); 'baza' {PF: perpetuu/spot - 1}, 'baza_ore' {PF: de câte ore trece de 3%};
             'parte_capital' (0,35), 'plafon' (0,10), 'marja' (0,25), 'fel' ('imediat' sau 'asteptare')
Răspuns: {'perechi': {PF: {'spot','perp','long_spot','short_perp','marja','actiune','fin_30z_an','fin_14z_an'}}, 'inchide': {PF: motiv}, 'oprit': bool, 'capital_folosit': parte din cont}
long_spot și short_perp sunt părți din cont cu aceeași mărime și semn opus: prețul acțiunii nu contează."""
import numpy as np, pandas as pd
PERECHI = {'PF_AAPLXUSD': 'AAPLxUSD', 'PF_AMDUSD': 'AMDxUSD', 'PF_AMZNXUSD': 'AMZNxUSD', 'PF_ANTXUSD': 'ANTxUSD', 'PF_COINXUSD': 'COINxUSD', 'PF_CRCLXUSD': 'CRCLxUSD', 'PF_EWYUSD': 'EWYxUSD', 'PF_GLDXUSD': 'GLDxUSD', 'PF_GOOGLXUSD': 'GOOGLxUSD', 'PF_HOODXUSD': 'HOODxUSD', 'PF_INTCUSD': 'INTCxUSD', 'PF_METAXUSD': 'METAxUSD', 'PF_MRVLUSD': 'MRVLxUSD', 'PF_MSTRXUSD': 'MSTRxUSD', 'PF_MUUSD': 'MUxUSD', 'PF_NBISUSD': 'NBISxUSD', 'PF_NVDAXUSD': 'NVDAxUSD', 'PF_PLTRUSD': 'PLTRxUSD', 'PF_QQQXUSD': 'QQQxUSD', 'PF_SKHYUSD': 'SKHYxUSD', 'PF_SNDKUSD': 'SNDKxUSD', 'PF_SOXLUSD': 'SOXLxUSD', 'PF_SPCXXUSD': 'SPCXxUSD', 'PF_SPYXUSD': 'SPYxUSD', 'PF_TSLAXUSD': 'TSLAxUSD'}
FARA_RISC, ZILE_MEDIE, ZILE_FRANA, ZILE_AMORTIZARE = .04, 30, 14, 90          # regula studiului, neschimbată
VOL_SPOT_MIN, VOL_PERP_MIN, SPREAD_MAX, SPREAD_STOP, BAZA_MAX = 5e4, 1e5, 20., 30., .03
PARTE, PLAFON, LOCURI, MARJA, BANDA = .35, .10, 5, .25, .30
COM_SPOT, COM_PERP = {'imediat': 8., 'asteptare': 0.}, {'imediat': 5., 'asteptare': 2.}      # pb, treapta de bază, 24.12.2026

def cost_dus_intors(sp_spot, sp_perp, fel='imediat'):
    """Costul celor patru laturi, fracție din valoarea unei părți. Așteptare: 2 pb selecție adversă presupusă pe spot, formula măsurată de EXECUȚIE pe perpetuu."""
    im = COM_PERP['imediat'] + sp_perp / 2 + 1; pf = im if fel == 'imediat' or sp_perp > 18 else min(im, 2.85 + .40 * sp_perp + .65); s = COM_SPOT['imediat'] + sp_spot / 2 if fel == 'imediat' else COM_SPOT['asteptare'] + 2.
    return 2 * (s + pf) / 1e4
def _fereastra(x, zi, n, coloane):
    return x.reindex(index=pd.date_range(zi - pd.Timedelta(days=n), periods=n), columns=coloane)
def tinte(date, zi):
    zi = pd.Timestamp(zi).normalize(); C = [p for p in PERECHI if p in date['finantare'].columns]; fel = date.get('fel', 'imediat'); A, plaf, mrj = date.get('parte_capital', PARTE), date.get('plafon', PLAFON), date.get('marja', MARJA); desc = {p: float(v) for p, v in date.get('deschise', {}).items() if v}
    f = _fereastra(date['finantare'], zi, ZILE_MEDIE, C); m30 = (f.mean() * 365).where(f.notna().all()); f14 = f.tail(ZILE_FRANA); m14 = (f14.mean() * 365).where(f14.notna().all())
    vs, vp = (_fereastra(date[k], zi, ZILE_MEDIE, C) for k in ('volum_spot_usd', 'volum_perp_usd')); lich = (vs.fillna(0).median() >= VOL_SPOT_MIN) & (vp.fillna(0).median() >= VOL_PERP_MIN) & vs.iloc[-1].notna() & vp.iloc[-1].notna()
    ss, sp = date.get('spread_spot_pb', {}), date.get('spread_perp_pb', {}); piata = date.get('spot_deschis', {}); bz, bo = date.get('baza', {}), date.get('baza_ore', {}); vrea, prag, motiv = {}, {}, {}
    for p in C:
        a, b, tin = m30[p], m14[p], p in desc; s1, s2 = ss.get(p, 1e9), sp.get(p, 20.); prag[p] = FARA_RISC + cost_dus_intors(s1, s2, fel) * 365 / ZILE_AMORTIZARE if s1 < 1e9 else np.inf; ok = bool(lich[p]) and s1 <= (SPREAD_STOP if tin else SPREAD_MAX) and np.isfinite(a)
        if tin:
            if not ok: motiv[p] = 'lichiditate, spread sau date lipsă'
            elif a < FARA_RISC: motiv[p] = 'media finanțării pe 30 de zile sub 4% pe an'
            elif np.nan_to_num(b, nan=-1.) < 0: motiv[p] = 'media finanțării pe 14 zile e negativă (plătim noi)'
            elif abs(bz.get(p, 0.)) > BAZA_MAX and bo.get(p, 0) >= 24: motiv[p] = 'perpetuul stă la peste 3% de spot de cel puțin 24 de ore'
            vrea[p] = p not in motiv
        else: vrea[p] = ok and a > prag[p] and np.nan_to_num(b, nan=-1.) > FARA_RISC
    oprit = bool(date.get('oprit', False)); t14 = [m14[p] for p in desc if p in m14.index and np.isfinite(m14[p])]
    if t14 and np.mean(t14) < FARA_RISC: oprit = True
    elif oprit and any(vrea.values()):
        c14 = [m14[p] for p in C if lich[p] and ss.get(p, 1e9) <= SPREAD_MAX and np.isfinite(m30[p]) and m30[p] > prag[p]]; oprit = not (len(c14) and np.mean(c14) > FARA_RISC)
    if oprit:
        for p in desc: motiv.setdefault(p, 'frâna pe tot: finanțarea medie pe 14 zile a perechilor deschise sub 4% pe an')
        vrea = {p: False for p in C}
    inchis = {p for p in C if not piata.get(p, True)}; tinute = [p for p in C if (p in desc if p in inchis else vrea[p])]; w = min(plaf, A / max(LOCURI, len(tinute))) / (1 + mrj) if tinute else 0.; R = {}
    for p in tinute:
        v = desc.get(p, 0.); act = 'așteaptă deschiderea spotului' if p in inchis else 'deschide' if not v else 'ajustează' if abs(v / w - 1) > BANDA else 'ține'; x = w if act in ('deschide', 'ajustează') else v
        R[p] = {'spot': PERECHI[p], 'perp': p, 'long_spot': x, 'short_perp': -x, 'marja': mrj * x, 'actiune': act, 'fin_30z_an': float(m30[p]) if np.isfinite(m30[p]) else None, 'fin_14z_an': float(m14[p]) if np.isfinite(m14[p]) else None}
    return {'perechi': R, 'inchide': {p: motiv.get(p, 'regula') for p in desc if p not in R}, 'oprit': oprit, 'capital_folosit': sum(v['long_spot'] * (1 + mrj) for v in R.values())}
def castig_pereche(unitati, spot0, spot1, perp0, perp1, finantare_orara_abs):
    """Câștigul unei perechi (USD) pe un interval: aceleași unități pe amândouă părțile; finantare_orara_abs = lista ratelor absolute (USD pe unitate pe oră)."""
    return unitati * ((spot1 - spot0) - (perp1 - perp0) + float(np.sum(finantare_orara_abs)))
def marja_necesara(valoare_short, urcare, mentinere=.05):
    """USD liberi ca SHORT-ul de valoarea dată să nu fie lichidat dacă acțiunea urcă brusc cu 'urcare' (0,3 = 30%). Menținere 5%: treapta de bază pentru clienți din UE."""
    return valoare_short * (urcare + mentinere * (1 + urcare))
def spread_din_ticker(raspuns):
    """Spotul: răspunsul de la https://api.kraken.com/0/public/Ticker?asset_class=tokenized_asset&pair=AAPLxUSD,… -> ({PF: spread pb}, {PF: preț mijloc})."""
    t = raspuns.get('result', raspuns.get('ticker', raspuns)); s, m = {}, {}
    for pf, k in PERECHI.items():
        if k in t:
            a, b = float(t[k]['a'][0]), float(t[k]['b'][0])
            if a > 0 and b > 0: m[pf] = (a + b) / 2; s[pf] = (a - b) / m[pf] * 1e4
    return s, m
def spread_din_futures(raspuns):
    """Perpetuele: răspunsul de la https://futures.kraken.com/derivatives/api/v3/tickers -> ({PF: spread pb}, {PF: preț mijloc}). 'fundingRate' de acolo e absolut (USD pe unitate pe oră): rata relativă = fundingRate / preț."""
    s, m = {}, {}
    for x in raspuns.get('tickers', []):
        pf = str(x.get('symbol', '')).upper()
        if pf in PERECHI and x.get('bid') and x.get('ask'): m[pf] = (x['bid'] + x['ask']) / 2; s[pf] = (x['ask'] - x['bid']) / m[pf] * 1e4
    return s, m
def finantare_pe_zi(rate):
    """rate = {PF: [{'timestamp': ISO, 'relativeFundingRate': x}, …]} (historical-funding-rates) -> DataFrame zi × PF; o zi cu mai puțin de 20 de ore e NaN."""
    return pd.DataFrame({p: pd.Series([float(x['relativeFundingRate']) for x in v], index=pd.to_datetime([x['timestamp'] for x in v], utc=True).tz_localize(None)).resample('D').sum(min_count=20) for p, v in rate.items() if len(v)})
