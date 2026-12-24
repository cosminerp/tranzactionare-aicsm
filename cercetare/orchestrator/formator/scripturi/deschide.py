import sys; sys.path.insert(0,'/home/claude/orch/s_formator/lucru'); sys.path.insert(0,'/home/claude/orch/comun')
import numpy as np,pandas as pd,json,comun as cm
from baza import nw,W,T0
z=np.load(W+'rez/seif_R5_100.npz'); zile=pd.to_datetime(T0,unit='s')+pd.to_timedelta(np.arange(84),unit='D'); n=z['net'].sum(0); r=pd.Series(n/10000.,index=zile); al=json.load(open('/home/claude/orch/s_formator/livrare/protocol.json'))['alegere_finala']
rez=cm.deschide_seiful('formator',{'varianta':'R5','parametri':al['parametri'],'univers':al['univers']},r['2026-11-23':'2026-12-23'],motiv='alegerea finală din protocol; DEV 12,69 USD/zi, t 5,8; deschis la cererea coordonatorului după rularea pe toate piețele'); print('SEIF prin deschide_seiful:',rez)
s=n[53:84]; m,t=nw(s); print('zile',len(s),'net %.2f USD/zi, t %.2f, Sharpe %.1f, zile pe plus %d%%, cea mai rea %.1f, cea mai bună %.1f, la 50%% %.2f'%(m,t,s.mean()/s.std(ddof=1)*365**.5,100*(s>0).mean(),s.min(),s.max(),m/2)); print('pe zile:',np.round(s,1))
