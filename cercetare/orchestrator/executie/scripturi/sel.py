from analiza import *
R=incarca(); D=R['zi']<2; tr=np.digitize(R['spr'],[2,5,10]); et=['<2','2-5','5-10','>10']
print('selectia adversa (pb, + = impotriva noastra) fata de PRETUL de umplere: la umplere, 1,5,30,60 min | fata de MIJLOCUL de la umplere: 1,5,30,60')
for nume in ('4_asteapta_30m','8_fix_30m','10_treapta_30m'):
    for i in range(4):
        k=D&(tr==i); o='%-16s %-5s'%(nume,et[i])
        for c in ('fm0','fp60','fp300','fp1800','fp3600','fm60','fm300','fm1800','fm3600'):
            m,e=med(R['%s|c|%s'%(nume,c)],R['bloc'],k); o+=' %6.2f±%.2f'%(m,e)+(' |' if c in('fm0','fp3600') else '')
        print(o)
mu=R['4_asteapta_30m|c|mut']; print('mutari medie/mediana pe trepte',[(round(mu[D&(tr==i)].mean(),2),np.median(mu[D&(tr==i)])) for i in range(4)])
# spreadul mediu la decizie pe trepte si costul imediat descompus
for i in range(4):
    k=D&(tr==i); c=R['1_imediat|c|cost'][k]; print(et[i],'spread la decizie medie %.2f med %.2f | imediat - 5 - spread/2 = %.2f'%(R['spr0'][k].mean(),np.median(R['spr0'][k]),(c-5-R['spr0'][k]/2).mean()),'| mediana spr30 %.2f'%np.median(R['spr'][k]))
