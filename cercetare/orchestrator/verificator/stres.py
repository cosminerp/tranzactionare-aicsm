import sys,json; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *
L='/home/claude/orch/verificator/lucru/'; M=incarca(); T=trasaturi(M); T.pop('X'); zi=M['zi']; a=M['a']; S=np.load(L+'S.npy'); R={}
ser={}
def fa(k,W,**kw):
    c=conturi(W,T,**kw); r=rezumat(c.net,zi); r['brut']=round(36500*c.brut[(zi>='2018-10-02')].mean(),1); r['zile_active']=int((np.abs(W).sum(1)>0)[zi>='2018-10-01'].sum()); r['unitati_medii']=round(float((W!=0).sum(1)[np.abs(W).sum(1)>0].mean()),1)
    R[k]=r; ser[k]=pd.Series(c.net.values,zi); ser[k+'|brut']=pd.Series(c.brut.values,zi); print(k,json.dumps(r,default=float),flush=True); return c
okk,vk,KO,nep=kraken(M)
prim=np.array([pd.Series(M['c'].values[:,i]).first_valid_index() for i in range(len(a))]); cripto_b={'BNB','ARB','SHIB','CKB','BNC','TRB','PHB','BB','AMB','ANTB','MOB','STXB','USDSB','YB','VIB','DGB','GPROB','WENB','BTTB','BB','ANT','QNTB','MOBU'}
act=np.array([x.split('#')[0][:-4].endswith('B') and zi[prim[i]]>=pd.Timestamp('2025-06-01') and x.split('#')[0][:-4] not in ('BB','YB') for i,x in enumerate(a)])
aur=np.array([x.split('#')[0] in('PAXGUSDT','XAUTUSDT') for x in a]); print('actiuni tokenizate',act.sum(),zi[prim[act]].min(),'aur',aur.sum())
stab=np.array([bool(re.match(r'(USD|TUSD|BUSD|DAI|UST|FDUSD|EUR|GBP|AUD|PAX|SUSD|AEUR|XUSD|USTC)',x.split('#')[0][:-4])) for x in a]); print('stabile-nume',list(a[stab]))
W,U=ponderi(S,T); Wa=W; j=(W!=0).sum(0); print('stabile in portofoliu',{a[i]:int(j[i]) for i in np.where(stab&(j>0))[0]})
curat=np.broadcast_to(~(act|aur|stab),S.shape)
fa('R0',W); fa('R0 LONG',ponderi(S,T,short=False)[0]); fa('R0 SHORT',ponderi(S,T,long=False)[0]); fa('R0 SHORT top30',ponderi(S,T,long=False,scurt_top=30)[0])
fa('R0 intarziere1',W,intarz=1); fa('R0 cost dublu',W,cost=2.); W1,_=ponderi(S,T,univ=curat); fa('fara actiuni/aur/stabile',W1); fa('ponderi egale',ponderi(S,T,egal=True)[0])
c,pn,no,ca=conturi(W,T,detalii=True); m=zi>='2018-10-02'; s=pd.Series(c.net.values,zi)[m]
# fara cele mai bune 5% zile (si simetric fara cele mai rele 5%)
R['fara 5% zile bune']=rezumat(s.where(s<s.quantile(.95),0).reindex(zi).fillna(0).values,zi); R['fara 5% bune si 5% rele']=rezumat(s.where((s<s.quantile(.95))&(s>s.quantile(.05)),0).reindex(zi).fillna(0).values,zi)
print({k:(R[k]['an'],R[k]['t']) for k in('fara 5% zile bune','fara 5% bune si 5% rele')})
P=T['of']; Rx=np.full(P.shape,np.nan); Rx[:-8]=P[8:]/P[1:-7]-1; g=np.abs(Rx[W!=0]); q=np.nanquantile(g,.99); cb=np.sign(W)*Rx; qb=np.nanquantile(cb[W!=0],.99); print('prag 1%',q,qb)
fa('fara 1% extreme |r|',np.where(np.abs(Rx)>q,0,W)); fa('fara 1% cele mai favorabile',np.where(cb>qb,0,W))
pa=pd.Series((pn-ca).sum(0),a).sort_values(ascending=False); tot=pa.sum(); R['concentrare']=dict(total=float(tot),primele10={k:round(float(v),3) for k,v in pa[:10].items()},ultimele5={k:round(float(v),3) for k,v in pa[-5:].items()},cota_primele5=float(pa[:5].sum()/tot),cota_primele10=float(pa[:10].sum()/tot),monede_pozitive=float((pa[pa!=0]>0).mean()),n=int((pa!=0).sum())); print(R['concentrare'])
fa('fara cele mai bune 5 monede (ex-post)',np.where(np.isin(a,pa.index[:5]),0,W))
# Kraken la momentul respectiv
print('Kraken eligibile pe an',{y:round(float((okk&T['el'])[zi.year==y].sum(1).mean()),1) for y in range(2018,2027)},'nepotriviri',len(nep))
K0,UK=ponderi(S,T,univ=okk); fa('K0 Kraken-atunci',K0); fa('K0 LONG',ponderi(S,T,univ=okk,short=False)[0]); fa('K0 SHORT',ponderi(S,T,univ=okk,long=False)[0]); fa('K0 SHORT top30',ponderi(S,T,univ=okk,long=False,scurt_top=30)[0])
K1,_=ponderi(S,T,univ=okk,scurt_top=30); fa('K1 PRINCIPALA (short top30, intarziere 1)',K1,intarz=1); fa('K1 fara intarziere',K1); fa('K1 cost dublu',K1,intarz=1,cost=2.)
fa('K1 LONG',ponderi(S,T,univ=okk,short=False)[0],intarz=1); fa('K1 SHORT',ponderi(S,T,univ=okk,long=False,scurt_top=30)[0],intarz=1)
fa('K1 volum Kraken>=250k/zi',ponderi(S,T,univ=okk&(vk>=2.5e5),scurt_top=30)[0],intarz=1); fa('K1 fara aur/stabile',ponderi(S,T,univ=okk&curat,scurt_top=30)[0],intarz=1)
# imprumut SHORT la care netul = 0
for k,w,z in(('R0',W,0),('K1',K1,1)):
    d=conturi(w,T,intarz=z)[m]; R[k+' imprumut_short_prag_rentabilitate_%/an']=round(float(100*d.net.sum()/(d.scurt.sum()/365)),1); print(k,'imprumut prag',R[k+' imprumut_short_prag_rentabilitate_%/an'],'cost pe latura prag x',round(1+d.net.sum()/d.cost.sum(),2))
# executie la preturile Kraken, saptamanal
def krk(SS):
    w,_=ponderi(SS,T,univ=okk,scurt_top=30); r=[];d0=[];pv=np.zeros(len(a))
    vr=(-np.where(np.isfinite(T['vm']),T['vm'],-1)).argsort(1).argsort(1)
    for d in np.where(zi.weekday==2)[0]:
        if zi[d]<pd.Timestamp('2018-10-01') or d+8>=len(zi): continue
        x=KO[d+1]; e=np.where(np.isfinite(KO[d+8]),KO[d+8],P[d+8]); v=np.where(np.isfinite(x),w[d],0); g=np.where(v!=0,e/x-1,0); ct=np.where(vr[d]<5,.00105,.0018)
        r.append((v*g).sum()-(np.abs(v-pv)*ct).sum()-v[v>0].sum()*.1*7/365); pv=v*(1+g); d0.append(zi[d+8])
    return pd.Series(r,d0)
xk=krk(S); pr=lambda x:dict(an=round(5214*x.mean(),1),t=round(tnw(x),2),per={k:(round(5214*g.mean(),1),round(tnw(g),2)) for k,g in(('<=2020',x[:'2020']),('2021-23',x['2021':'2023']),('>=2024',x['2024':]))},ani={int(y):round(100*g.sum(),1) for y,g in x.groupby(x.index.year)}); R['Kraken preturi reale, saptamanal']=pr(xk); print('Kraken preturi',pr(xk))
# regula simpla si factori
SL=np.where(np.isfinite(S),-T['v60'],np.nan); ST=np.where(np.isfinite(S),T['r30'],np.nan)
R['Kraken preturi reale, regula volatilitate']=pr(krk(SL)); print('regula',pr(krk(SL)))
fa('LV regula vol mica',ponderi(SL,T)[0]); fa('LV Kraken K1',ponderi(SL,T,univ=okk,scurt_top=30)[0],intarz=1); fa('trend30',ponderi(ST,T)[0])
fa('trend30 Kraken',ponderi(ST,T,univ=okk,scurt_top=30)[0],intarz=1)
ro=np.zeros(P.shape); ro[:-1]=np.where(P[:-1]>0,P[1:]/P[:-1]-1,0); ro=np.nan_to_num(ro)
def piata(U): u=np.vstack([U[:1]*0,U[:-1]]).astype(float); return pd.Series((u*ro).sum(1)/np.maximum(u.sum(1),1),zi)
pt,pk=piata(U),piata(UK); btc=pd.Series(ro[:,list(a).index('BTCUSDT#0')],zi)
def fac(k,p,lv,tr):
    o={}
    for et,(x,y) in dict(total=('2018-10-02',None),din2024=('2024',None)).items():
        w=pd.concat([ser[k],p,btc,ser[lv+'|brut'],ser[tr+'|brut']],axis=1).loc[x:y].resample('W-WED').sum(); w=w[w.iloc[:,0]!=0]
        for n_,cs in dict(piata=[1],piata_btc=[1,2],LV=[3],toate=[1,2,3,4]).items():
            b,t=reg(w.iloc[:,0].values,w.iloc[:,cs].values); o[f'{et}:{n_}']=dict(alfa=round(5214*b[0],1),t=round(t[0],2),beta=[round(v,2) for v in b[1:]])
    R['factori '+k]=o; print('factori',k,json.dumps(o,default=float))
fac('R0',pt,'LV regula vol mica','trend30'); fac('LV regula vol mica',pt,'LV regula vol mica','trend30'); fac('K1 PRINCIPALA (short top30, intarziere 1)',pk,'LV Kraken K1','trend30 Kraken'); fac('fara actiuni/aur/stabile',pt,'LV regula vol mica','trend30')
def dif(k,x,y):
    w=pd.concat([ser[x],ser[y]],axis=1).loc['2018-10-02':].resample('W-WED').sum(); w=w[(w!=0).any(axis=1)]; b,t=reg(w.iloc[:,0].values,w.iloc[:,1:].values); d=w.iloc[:,0]-w.iloc[:,1]
    v={p:(round(5214*g.mean(),1),round(tnw(g),2)) for p,g in(('total',d),('<=2020',d[:'2020']),('2021-23',d['2021':'2023']),('>=2024',d['2024':]))}
    R['dif '+k]=dict(diferenta=v,alfa_peste_regula_net=round(5214*b[0],1),t_alfa=round(t[0],2),beta=round(b[1],2),corelatie=round(w.corr().iloc[0,1],2)); print('dif',k,json.dumps(R['dif '+k],default=float))
dif('R0-LV','R0','LV regula vol mica'); dif('K1-LV','K1 PRINCIPALA (short top30, intarziere 1)','LV Kraken K1')
import os
for k in('seminte34','purj30','faravol','numaivol','placebo'):
    f=L+f'S_{k}.npy'
    if os.path.exists(f):
        s2=np.load(f); fa('scor '+k,ponderi(s2,T)[0]); fa('scor '+k+' K1',ponderi(s2,T,univ=okk,scurt_top=30)[0],intarz=1); dif(k+'-LV','scor '+k,'LV regula vol mica'); dif(k+' K1-LV','scor '+k+' K1','LV Kraken K1')
# martori: 500 permutari ale scorului in aceleasi zile si piete
for k,uu,kw,z in(('R0',U,{},0),('K1',UK,dict(scurt_top=30),1)):
    r=np.random.default_rng(11); v=[]
    # permutare constanta 7 zile nu e necesara: rulajul martorului e scutit, se compara brutul
    for _ in range(int(sys.argv[1]) if len(sys.argv)>1 else 0):
        w,_u=ponderi(np.where(uu,r.random(S.shape),np.nan),T,**kw); v.append(36500*conturi(w,T,intarz=z).brut[m].mean())
    if v: b=R['R0' if k=='R0' else 'K1 PRINCIPALA (short top30, intarziere 1)']['brut']; R['martori '+k]=dict(n=len(v),brut_model=b,medie=round(float(np.mean(v)),1),p95=round(float(np.quantile(v,.95)),1),bate_pct=round(100*float(np.mean(np.array(v)<b)),1)); print(k,R['martori '+k])
json.dump(R,open(L+'stres.json','w'),indent=1,default=float); pd.DataFrame(ser).to_csv(L+'serii.csv')
