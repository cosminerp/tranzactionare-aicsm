"""Fișa completă a unei variante, pe zile: DEV 15.10–22.11 (sau seiful, numai la final)."""
from motor import *
import pandas as pd
sys.path.insert(0,'/home/claude/orch/comun'); import comun as cm
def btc_zile(nz):
    c=cm.kraken_zilnic(['c'],numai_monede=False)['c']['PF_XBTUSD']; z=pd.to_datetime(T0,unit='s')+pd.to_timedelta(np.arange(nz),unit='D'); return (100*c.pct_change()).reindex(z).to_numpy(),z
def fisa(P,r,z0=14,z1=None,cont=10000.,scara=1.):
    z1=P.NZ if z1 is None else z1; b,z=btc_zile(z1); N=r['net'][:,z0:z1]*scara; n=N.sum(0)+r['bz'][z0:z1,0]*scara; b=b[z0:]; m,t=nw(n); o=dict(zile=len(n),net_usd_zi=round(float(m),2),net_pct_zi=round(100*float(m)/cont,3),net_an_pct=round(36500*float(m)/cont,1),t=round(float(t),2),sharpe=round(float(m/n.std(ddof=1)*365**.5),1),zile_plus_pct=round(100*float((n>0).mean())),cea_mai_rea_zi_usd=round(float(n.min()),1),scadere_max_usd=round(float((np.maximum.accumulate(np.r_[0,n.cumsum()])-np.r_[0,n.cumsum()]).max()),1))
    for nume,k in (('btc_urca',b>1),('btc_coboara',b<-1),('btc_sta',np.abs(b)<=1)):
        x=n[k]; o[nume]=dict(zile=int(k.sum()),net_usd_zi=round(float(x.mean()),2) if len(x) else None,t=round(float(x.mean()/(x.std(ddof=1)/len(x)**.5)),2) if len(x)>2 and x.std()>0 else None)
    s=np.sort(n)[::-1]; o['fara_cele_mai_bune_3_zile']=round(float(s[3:].sum()/len(n)),2); pp_=N.sum(1)/len(n); o['fara_cea_mai_buna_piata']=round(float(m-pp_.max()),2); o['piete_pe_plus']='%d din %d'%((pp_>0).sum(),(r['rul'][:,z0:z1].sum(1)>0).sum())
    vz=np.array([d['vz'][z0:z1].sum() for d in P.d]); ru=r['rul'][:,z0:z1].sum(1); o['rulaj_usd_zi']=round(float(ru.sum()*scara/len(n))); o['pb_pe_rulaj']=round(float(n.sum()/max(ru.sum()*scara,1)*1e4),2); o['cota_max_din_volum_pct']=round(float(100*np.max(ru*scara/np.maximum(vz,1))),2); o['cota_totala_pct']=round(float(100*ru.sum()*scara/vz.sum()),3)
    o['comisioane_usd_zi']=round(float(r['tax'][:,z0:z1].sum()*scara/len(n)),2); o['finantare_usd_zi']=round(float(r['fin'][:,z0:z1].sum()*scara/len(n)),3); o['iesiri_imediate_usd_zi']=round(float(r['imed'][:,z0:z1].sum()*scara/len(n)),2); o['stoc_mediu_usd']=round(float(r['expo'][z0:z1,0].mean()*scara)); o['net_max_usd']=round(float(r['expo'][z0:z1,3].max()*scara))
    o['pe_piata_usd_zi']={p[3:-3]:round(float(x),2) for p,x in sorted(zip(P.pf,pp_),key=lambda a:-a[1])}; o['pe_zile_usd']={str(d.date()):round(float(x),2) for d,x in zip(z[z0:],n)}; return o
if __name__=='__main__':
    P=Piete(); 
    for n,k in (('R1',1),('R2',2),('R3',3.5)):
        o=fisa(P,ruleaza3(P,latime(P,1,k),dbb=7.,x1=1,wies=0.)); o.pop('pe_zile_usd'); print(n,json.dumps(o,ensure_ascii=False))
