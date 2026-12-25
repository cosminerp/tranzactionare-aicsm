"""Baza temei GEMENI: încărcarea prețurilor, a finanțării și a costurilor. Implicit totul se oprește la sfârșitul DEV; TESTUL se citește numai cu test=True (o singură dată, din test_final.py)."""
import sys, os, json, math
sys.path.insert(0, '<lucru>/comun')
import numpy as np, pandas as pd
import comun as C
D = '<lucru>/date/'; G = D + 'formator_gemeni/'; FO = D + 'formator/'; LU = '<lucru>/s_gemeni/lucru/'; LI = '<lucru>/s_gemeni/livrare/'
DEV_FIN = pd.Timestamp('2026-10-01'); DEV_FIN_COREEA = pd.Timestamp('2026-11-15'); TEST_FIN = pd.Timestamp('2026-12-24')
PF = lambda s: s if s.startswith('PF_') else f'PF_{s}USD'
_H = None
def orar(test=False):
    """Barele orare Kraken (tranzacții): dict c, vol; index = începutul orei. c se știe la sfârșitul orei."""
    global _H
    if _H is None: _H = C.panou('kraken_orar.csv.gz')
    fin = TEST_FIN if test else DEV_FIN
    return {k: v[v.index < fin] for k, v in _H.items()}
def finantare(simboluri, test=True):
    """Rata relativă pe oră (fracție din valoare, plătită de LONG). Rândul T = rata orei [T, T+1h), cunoscută la T."""
    f = LU + 'fin.pkl'
    if not os.path.exists(f):
        t = pd.read_csv(D + 'kraken_finantare.csv.gz', usecols=['simbol', 'ts', 'rata_relativa'], dtype={'simbol': 'category'}); t['ts'] = pd.to_datetime(t.ts, utc=True).dt.tz_localize(None).dt.floor('h')
        t = t[t.ts < TEST_FIN]; p = t.pivot_table(index='ts', columns='simbol', values='rata_relativa', observed=True); p.columns = [str(c) for c in p.columns]; p.to_pickle(f)
    p = pd.read_pickle(f); p = p[[PF(s) for s in simboluri if PF(s) in p.columns]]
    return p if test else p[p.index < DEV_FIN]
