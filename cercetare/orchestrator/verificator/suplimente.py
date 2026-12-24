import sys,json,sqlite3; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *
from scipy.stats import rankdata
L='/home/claude/orch/verificator/lucru/'; M=incarca(); T=trasaturi(M); T.pop('X'); zi=M['zi']; a=M['a']; S=np.load(L+'S.npy'); P=T['of']; n=len(zi); R={}
okk,vk,KO,_=kraken(M); m=zi>='2018-10-02'
# 1) martori: selectii aleatorii, aceleasi zile/piete/numar/ponderare; brut pe tranzactie
def martori(univ,st,z,reps=500):
    r=np.random.default_rng(11); g=np.zeros(reps); mod=0; nd=0; el=T['el']&univ
    for d in range(n-9-z):
        j=np.where(el[d]&np.isfinite(S[d])&T['are'][d+1+z])[0]
        if len(j)<15: continue
        j=j[np.argsort(-T['vm'][d,j],kind='stable')][:40]; k=max(1,int(round(len(j)*.2))); x=P[d+8+z,j]/P[d+1+z,j]-1; iv=1/T['v60'][d,j]; js=len(j) if st is None else min(st,len(j)); ks=k if st is None else max(1,int(round(js*.2)))
        f=lambda A:(iv[A]*x[A]).sum(-1)/iv[A].sum(-1)
        o=np.argsort(-S[d,j],kind='stable')[:k]; h=np.argsort(S[d,j[:js]],kind='stable')[:ks]; mod+=.5*f(o)-.5*f(h)
        # SHORT din primele js, apoi LONG din restul
        q=r.random((reps,len(j))); hh=np.argsort(q[:,:js],1)[:,:ks]; q2=q.copy(); np.put_along_axis(q2,hh,9,1); ll=np.argpartition(q2,k-1,1)[:,:k]; g+=.5*f(ll)-.5*f(hh); nd+=1
    g/=nd; mod/=nd; return dict(repetari=reps,model_an=round(100*mod*365/7,1),martor_mediu=round(100*g.mean()*365/7,1),martor_p95=round(100*float(np.quantile(g,.95))*365/7,1),bate_pct=round(100*float((g<mod).mean()),1))
R['martori R0']=martori(np.ones(S.shape,bool),None,0); R['martori K1']=martori(okk,30,1); print(R,flush=True)
# 2) corelatia de rang (IC), saptamani neacoperite + corelatie partiala fata de volatilitate
def ic(univ):
    v=[]
    for d in range(n-9):
        if zi[d]<pd.Timestamp('2018-10-01'): continue
        j=np.where((T['el']&univ)[d]&np.isfinite(S[d])&np.isfinite(T['y'][d]))[0]
        if len(j)<15: continue
        j=j[np.argsort(-T['vm'][d,j])][:40]; y=np.log(P[d+8,j]/P[d+1,j]); A,B,C=[rankdata(q) for q in(S[d,j],y,-T['v60'][d,j])]; c=np.corrcoef([A,B,C]); v.append((zi[d],c[0,1],c[2,1],(c[0,1]-c[0,2]*c[1,2])/np.sqrt((1-c[0,2]**2)*(1-c[1,2]**2))))
    v=pd.DataFrame(v,columns=['z','ic','ic_vol','ic_partial']).set_index('z').resample('W-WED').mean().dropna(); ani=len(v)/52.14
    return {k:dict(medie=round(v[k].mean(),4),t=round(tnw(v[k]),2),din2024=(round(v[k]['2024':].mean(),4),round(tnw(v[k]['2024':]),2)),sapt_pentru_t3=round((3/tnw(v[k]))**2*len(v))) for k in v}
R['IC R0']=ic(np.ones(S.shape,bool)); R['IC Kraken']=ic(okk); print(json.dumps({k:R[k] for k in('IC R0','IC Kraken')},default=float),flush=True)
# 3) noroc de faza: o singura zi pe saptamana
W1,UK=ponderi(S,T,univ=okk,scurt_top=30); W0,_=ponderi(S,T); fz={}
for et,W,z in(('R0',W0,0),('K1',W1,1)):
    fz[et]=[rezumat(conturi(np.where((zi.weekday==k)[:,None],W*7,0),T,intarz=z).net,zi) for k in range(7)]; fz[et]=[(float(x['an']),float(x['t'])) for x in fz[et]]
R['faza (luni..duminica)']=fz; print(fz,flush=True)
# 4) de ce scade pe Kraken: subuniversuri aleatorii de aceeasi marime
s0=pd.Series(conturi(W0,T).net.values,zi); K0,_=ponderi(S,T,univ=okk); sk=pd.Series(conturi(K0,T).net.values,zi); act=np.abs(K0).sum(1)>0; i0=zi[act][0]
d=(s0-sk).loc[i0:].resample('W-WED').sum(); R['R0 minus K0, aceleasi zile']=(round(5214*d.mean(),1),round(tnw(d),2)); R['R0 de la inceputul K0']=rezumat(s0.values,zi,de=str(i0.date()))
R['K1 numai zile active']=rezumat(conturi(W1,T,intarz=1).net,zi,de=str(i0.date()))
nk=(okk&T['el']).sum(1); v=[]
for q in range(40):
    u=np.random.default_rng(100+q).random(len(a)); x=np.where(T['el']&np.isfinite(S),u,9); rk=x.argsort(1).argsort(1); un=rk<nk[:,None]; v.append(float(rezumat(conturi(ponderi(S,T,univ=un)[0],T).net,zi)['an']))
R['subuniversuri aleatorii ca marime Kraken']=dict(medie=round(np.mean(v),1),sd=round(np.std(v),1),min=min(v),max=max(v),K0=float(rezumat(sk.values,zi)['an'])); print({k:R[k] for k in list(R)[-4:]},flush=True)
# 5) contracte perpetue Kraken din aplicatie: acoperire, spread, finantare reala (~6 luni)
c=sqlite3.connect('file:/home/claude/orch/date/extras.db?mode=ro',uri=True); lim=1798070400000
f=pd.read_sql(f'select symbol,ts,rate from funding where ts<{lim}',c); sp=pd.read_sql(f'select symbol,ts,spread from spread_istoric where ts<{lim}',c); cv=pd.read_sql(f'select symbol,ts/86400000 z,sum(v*c) vol from candles where ts<{lim} group by symbol,z',c)
nm=lambda s:s.str.split('/').str[0].replace({'XBT':'BTC','XDG':'DOGE'})
for q in(f,sp,cv): q['b']=nm(q.symbol)
f['z']=f.ts//86400000; fz_=f.groupby(['b','z']).rate.sum(); ore=f.groupby(['b','z']).size().median(); fz_=fz_.to_dict(); vol=cv.groupby('b').vol.median(); spm=sp.groupby('b').spread.median()
zz=np.array([x.value//86400000000000 for x in zi]) if zi.unit=='ns' else (zi.values.astype('datetime64[D]').astype(int)); b=[x.split('#')[0][:-4] for x in a]; perp=set(cv.b)
print('ore pe zi',ore,'perioada',pd.to_datetime(f.ts.min(),unit='ms'),pd.to_datetime(f.ts.max(),unit='ms'),'perpetue',len(perp))
o={}
for et,W,z in(('R0',W0,0),('K1',W1,1)):
    _,pn,no,_c=conturi(W,T,intarz=z,detalii=True); q=(zz>=f.z.min()+1)&(zz<=f.z.max()); fl=fs=nl=ns=cl=cs=tl=ts=0.; ss=[]; vs=[]
    for d in np.where(q)[0]:
        for i in np.where(np.abs(no[d])>1e-9)[0]:
            x=no[d,i]; h=b[i] in perp; r=fz_.get((b[i],zz[d]))
            if x<0: ts-=x; cs-=x*h; ss.append(spm.get(b[i],np.nan)); vs.append(vol.get(b[i],np.nan))
            else: tl+=x; cl+=x*h
            if r is not None:
                if x<0: fs+=-x*r; ns-=x
                else: fl-=x*r; nl+=x
    o[et]=dict(zile=int(q.sum()),acoperire_LONG=round(cl/tl,2),acoperire_SHORT=round(cs/ts,2),finantare_LONG_pct_an=round(36500*fl/nl,1),finantare_SHORT_pct_an=round(36500*fs/ns,1),spread_median_SHORT_pb=round(1e4*np.nanmedian(ss),1),spread_p90_SHORT_pb=round(1e4*np.nanquantile(ss,.9),1),volum_median_perp_SHORT_usd_zi=round(np.nanmedian(vs)),net_pe_perioada_pct=round(100*(pn.sum(1)[q].sum()),1))
R['perpetue Kraken 6 luni']=o; print(json.dumps(o,default=float))
# 6) decomp. diferentei fata de el
e=pd.read_csv('/home/claude/orch/antrenare/lucru/serie_A.csv',index_col=0,parse_dates=True); q=pd.concat([e.net,s0],axis=1).dropna(); w=q.resample('W-WED').sum(); R['fata de seria lui']=dict(corelatie_zi=round(q.corr().iloc[0,1],3),corelatie_sapt=round(w.corr().iloc[0,1],3),lui=round(36500*q.iloc[:,0].mean(),1),al_meu=round(36500*q.iloc[:,1].mean(),1),brut_lui=round(36500*e.brut.mean(),1),cost_fin_lui=round(36500*(e.cost+e.fin).mean(),1),dif_t=round(tnw(w.iloc[:,1]-w.iloc[:,0]),2)); 
H=np.load('/home/claude/orch/antrenare/lucru/scor_zilnic.npz')['A'].astype(float)
nl=[k.replace('USDT','USDT') for k in a]; import re as _r
try:
    sys.path.insert(0,'/home/claude/orch/antrenare/livrare'); import studiu_zilnic as Z; col=[k if '#' in k else k+'#0' for k in Z.date()['c'].columns]; H=pd.DataFrame(H,columns=col).reindex(columns=a).values[:n]
    R['scorurile lui in contabilitatea mea']=rezumat(conturi(ponderi(H,T)[0],T).net,zi)
    hk=ponderi(H,T,univ=okk,scurt_top=30)[0]; R['scorurile lui, K1']=rezumat(conturi(hk,T,intarz=1).net,zi)
except Exception as ex: print('ex',ex)
print(json.dumps({k:R[k] for k in list(R)[-3:]},default=float)); json.dump(R,open(L+'suplimente.json','w'),indent=1,default=float)
