from analiza import *
R=incarca(); n=len(R['t']); print('decizii',n,'piete',len(set(R['sim'])),'pe zile',np.bincount(R['zi']))
D=R['zi']<2; tr=np.digitize(R['spr'],[2,5,10]); et=['<2','2-5','5-10','>10']
print('pe trepte (toate / 20-21):',[(et[i],int((tr==i).sum()),int(((tr==i)&D).sum()),len(set(R['sim'][tr==i]))) for i in range(4)])
def tab(k,titlu):
    print('\n==',titlu,'n=',k.sum())
    for nume,_ in POL:
        o='%-22s'%nume
        for rg in 'co':
            if '%s|%s|cost'%(nume,rg) not in R: continue
            c=R['%s|%s|cost'%(nume,rg)]; ti=R['%s|%s|tip'%(nume,rg)]; dt=R['%s|%s|dt'%(nume,rg)]; m,e=med(c,R['bloc'],k); f=k&(ti==1); q=np.nanpercentile(c[k],[50,90])
            o+=' | %s %6.2f±%.2f med %6.2f p90 %6.1f umpl %5.1f%% t_med %5.0fs t_medie %5.0fs'%(rg,m,e,*q,100*f.sum()/k.sum(),np.median(dt[f]) if f.any() else np.nan,dt[f].mean() if f.any() else np.nan)
        print(o)
tab(D,'20-21.12 (alegere) toate')
for i in range(4): tab(D&(tr==i),'20-21.12 treapta '+et[i])
