"""Dupa seif, numai ca verificare a preturilor si a concentrarii in 2025-2026 (nu schimba nimic)."""
from final import *
M,nm,nume,q,o,dk,db,Wk,Wb=construieste('12'); s=scoruri(M,nume); R={}; A=lambda x:round(36500*float(x.mean()),1); sh=lambda x:round(float(x.mean()/x.std()*365**.5),2); a='2025-01-01'
RK0=M.RK; M.RK=np.where(np.isfinite(RK0),np.nan_to_num(M.R),np.nan); d,_=M.ruleaza(s,'kraken',neted=1,**q); M.RK=RK0; r=d.net.loc[a:]; R['preturi Binance pe universul Kraken']=(A(r),sh(r),round(nw_t(r),2))
viu=set(kraken_zilnic(complet=False)['c'].columns); kv=np.array([k in viu for k in M.kraken]); rk0=M.rk; M.rk=M.rang(np.where(M.kr&kv[None],M.kvm,np.nan)); d,_=M.ruleaza(s,'kraken',neted=1,**q); M.rk=rk0; r=d.net.loc[a:]; R['numai contractele vii azi']=(A(r),sh(r),round(nw_t(r),2))
t0=int(np.searchsorted(M.T,pd.Timestamp(a))); p=(Wk*np.nan_to_num(M.RK))[t0:]; c=p.sum(0); i=np.argsort(-c); x=dk.net.loc[a:]; R['concentrare']={'monede':int((c!=0).sum()),'pe_plus_pct':round(100*float((c[c!=0]>0).mean()),1),'cota_primele_5':round(float(np.sort(c)[::-1][:5].sum()/c.sum()),2),'primele_5':[(str(M.activ[j]),round(100*float(c[j]),1)) for j in i[:5]],'ultimele_5':[(str(M.activ[j]),round(100*float(c[j]),1)) for j in i[::-1][:5]],'fara_1pct_cele_mai_bune_zile':A(x[x<x.quantile(.99)]),'fara_1pct_bune_si_rele':A(x[(x<x.quantile(.99))&(x>x.quantile(.01))])}
fr=(dk.fin.loc[a:'2025-12-16'],dk.fin.loc['2025-12-17':]); R['finantare: estimata pana la 16.12.2025, reala dupa']=(A(fr[0]),A(fr[1])); R['net 17.12.2025 - 23.12.2026, cu finantare reala']=(A(dk.net.loc['2025-12-17':]),sh(dk.net.loc['2025-12-17':]),round(nw_t(dk.net.loc['2025-12-17':]),2))
m=100*x.resample('ME').sum(); R['luni']={str(k.date())[:7]:round(float(v),1) for k,v in m.items()}; R['luni_plus_pct']=round(100*float((m>0).mean()))
sp=M.spb['kraken'][t0:]; U=np.nan_to_num(M.rk[t0:],nan=1e9)<=100; R['spread median top 100']=round(float(np.nanmedian(sp[U])),1)
for k,v in R.items(): print(k,v)
json.dump(R,open(L+'dupa_seif2.json','w'),ensure_ascii=False,indent=1,default=float)
