"""Descrierea seifului pentru varianta deschisă (R5), fără nicio alegere nouă. python3 dupa_seif.py 100|200"""
from seif import *
from evaluare import fisa
from val_general import minute
Q=float(sys.argv[1]); P=Plin(); W_={n:latime(P,1,k) for n,k in KR.items()}; kw=dict(Q=Q,cap=3*Q); S={n:umbra(P,w,**kw) for n,w in W_.items()}; K,A5=masti(P,S); w,on=aplica(P,K,A5,W_); r=r3(P,w,on=on,umpleri=True,**kw); O={}
for nume,z0,z1 in (('DEV',14,53),('SEIF',53,84)):
    f=fisa(P,r,z0,z1); O[nume]=f; x=r['net'][:,z0:z1].sum(1)/(z1-z0); g=r['fil']; g=g[(g['minut']>=z0*1440)&(g['minut']<z1*1440)]; I=g['x']==0
    print('%s, ordin %d: %.2f USD/zi (t %.1f, Sharpe %.1f), la 50%% %.2f | %.1f pb pe rulaj %d | zile+ %d%%, cea mai rea %.1f, scădere max %.1f | fără 3 zile %.2f, fără cea mai bună piață %.2f | %s, ≥0,10 USD/zi: %d, ≤−0,10: %d | BTC sus/jos/stă %s | cota max din volum %.2f%%, total %.3f%% | comision %.2f, finanțare %.3f, ieșiri imediate %.2f | intrări/zi %.0f, active/zi %.1f, stoc mediu %d, net max %d'%(nume,Q,f['net_usd_zi'],f['t'],f['sharpe'],f['net_usd_zi']/2,f['pb_pe_rulaj'],f['rulaj_usd_zi'],f['zile_plus_pct'],f['cea_mai_rea_zi_usd'],f['scadere_max_usd'],f['fara_cele_mai_bune_3_zile'],f['fara_cea_mai_buna_piata'],f['piete_pe_plus'],(x>=.1).sum(),(x<=-.1).sum(),' / '.join('%s (t %s, %d zile)'%(f[k]['net_usd_zi'],f[k]['t'],f[k]['zile']) for k in ('btc_urca','btc_coboara','btc_sta')),f['cota_max_din_volum_pct'],f['cota_totala_pct'],f['comisioane_usd_zi'],f['finantare_usd_zi'],f['iesiri_imediate_usd_zi'],I.sum()/(z1-z0),(A5[:,z0:z1]>=0).sum(0).mean(),f['stoc_mediu_usd'],f['net_max_usd']))
    print('    cele mai bune:',list(f['pe_piata_usd_zi'].items())[:10],'cele mai rele:',list(f['pe_piata_usd_zi'].items())[-6:])
pl,brut,net=minute(P,r); 
for nume,a,b in (('DEV',14*1440,53*1440),('SEIF',53*1440,84*1440)): c=np.convolve(pl[a:b],np.ones(60),'valid'); i=int(c.argmin()); print('  %s: cele mai rele 60 min %.1f USD (până la %s); stoc brut maxim %.0f, net maxim %.0f'%(nume,c.min(),time.strftime('%d.%m %H:%M',time.gmtime(T0+(a+i+60)*60)),brut[a+1:b+1].max(),np.abs(net[a+1:b+1]).max()))
json.dump(O,open(W+'rez/dupa_seif_%d.json'%Q,'w'),ensure_ascii=False); np.savez(W+'rez/r5_plin_%d.npz'%Q,net=r['net'],tax=r['tax'],fin=r['fin'],rul=r['rul'],imed=r['imed'],expo=r['expo'],pf=np.array(P.pf),A5=A5)
