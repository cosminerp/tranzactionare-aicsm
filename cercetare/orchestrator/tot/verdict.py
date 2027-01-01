"""Cele trei condiții scrise dinainte, pentru varianta aleasă. python3 verdict.py <varianta>"""
import sys, pickle, numpy as np, pandas as pd
L = 'lucru/'; v = sys.argv[1]; sh = lambda x: float(x.mean() / x.std() * 252 ** .5); x = pickle.load(open(f'{L}regula_{v}_ex.pkl', 'rb'))[0]; l = pickle.load(open(f'{L}regula_L_ex.pkl', 'rb'))[0]; x, l = x.align(l, join='inner')
an = {int(a): round(sh(y), 2) for a, y in x.groupby(x.index.year)}; am = x / x.std() + l / l.std()
print('Sharpe', round(sh(x), 2), 'pe an', an, '| coșul L', round(sh(l), 2), '| împreună', round(sh(am), 2), '| corelație', round(float(x.corr(l)), 2)); print('1)', sh(x) >= .5, '2)', sum(q > 0 for q in an.values()) >= 3, '3)', sh(am) >= sh(l) + .1)
