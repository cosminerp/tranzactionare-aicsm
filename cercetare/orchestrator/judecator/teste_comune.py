from motorul_meu import *
def an(o): return {'2025-26': masura(o.net['2025':]), '2025': round(100 * o.net['2025':'2025'].sum(), 1), '2026': round(100 * o.net['2026':].sum(), 1), 'DEV': masura(o.net['2022-04-22':'2024'])}
def linie(k, a): s = a['2025-26']; return f"{k:55s} net {s['net_an']:6.1f}  S {s['sharpe']:5.2f}  t {s['t']:5.2f}  DD {s['scadere']:4.1f} | 25: {a['2025']:5.1f} 26: {a['2026']:5.1f} | DEV {a['DEV']['net_an']:6.1f} t {a['DEV']['t']:5.2f}"
