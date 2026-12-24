# Curba dupa listare (diagnostic declarat): randament anormal mediu pe varsta, fata de BTC+ETH x beta, interval pe blocuri de luni. DEV.
import sys; sys.path.insert(0,'/home/claude/orch/s_listari/livrare'); from motor import *
rng=np.random.default_rng(7); out={}
BINS=[(1,2),(3,6),(7,13),(14,29),(30,59),(60,89),(90,179),(180,365)]
def curba(F,nume,masca=None,vs=None):
    vz=F.varsta if vs is None else vs; be,_,_=F.beta('BTC+ETH'); h=(F.R[:,F.b]+F.R[:,F.e])/2; AR=F.R-np.nan_to_num(be,nan=1.2)*h[:,None]
    ok=F.viu&(vz>=0)&(vz<=365); ok[:,[F.b,F.e]]=False
    if masca is not None: ok&=masca[None]
    t,n=np.nonzero(ok); v=vz[t,n]; a=AR[t,n]; lu=np.asarray(F.zile.to_period('M').astype('int64'))[t]; lu-=lu.min(); L=lu.max()+1
    Sx=np.zeros((L,366)); Nx=np.zeros((L,366)); np.add.at(Sx,(lu,v),a); np.add.at(Nx,(lu,v),1)
    W=rng.multinomial(L,np.ones(L)/L,size=2000)
    r={'monede':int(len(np.unique(n))),'pe_zile':{}}
    for x,y in BINS:
        s=Sx[:,x:y+1].sum(1); c=Nx[:,x:y+1].sum(1); m=s.sum()/c.sum(); b=(W@s)/np.maximum(W@c,1); an=np.asarray(F.zile.year)[t]; sel=(v>=x)&(v<=y)
        r['pe_zile'][f'{x}-{y}']={'medie_pb_zi':round(1e4*m,1),'interval95_pb':[round(1e4*q,1) for q in np.percentile(b,[2.5,97.5])],'t_blocuri':round(m/b.std(),2),'mediana_pb_zi':round(1e4*float(np.median(a[sel])),1),'n_zile_moneda':int(c.sum()),'ani_pb':{int(q):round(1e4*float(a[sel&(an==q)].mean()),1) for q in np.unique(an[sel])}}
    m=np.divide(Sx.sum(0),Nx.sum(0),out=np.zeros(366),where=Nx.sum(0)>0); bs=(W@Sx)/np.maximum(W@Nx,1); 
    for nm,z0 in (('cumulat_de_la_ziua_1',1),('cumulat_de_la_ziua_14',14),('cumulat_de_la_ziua_30',30)):
        c=np.cumsum(m[z0:]); cb=np.cumsum(bs[:,z0:],axis=1); r[nm]={str(d):[round(100*c[d-z0],1)]+[round(100*q,1) for q in np.percentile(cb[:,d-z0],[2.5,97.5])] for d in (7,14,30,60,90,180,365) if d>z0}
    out[nume]=r; print('==',nume,r['monede'],'monede'); 
    for k,x in r['pe_zile'].items(): print(k,x)
    for nm in ('cumulat_de_la_ziua_1','cumulat_de_la_ziua_30'): print(nm,r[nm])
B=Fata('B'); curba(B,'Binance perpetue, varsta de la nastere'); curba(B,'Binance perpetue, varsta de la contractul perpetuu',vs=B.varsta_perp)
S=Fata('S'); are={moneda(x) for x in B.S}; m=np.array([x in are for x in S.M]); curba(S,'Binance spot, toate (si cele scoase)'); curba(S,'Binance spot, numai monede FARA perpetuu in lista de azi',masca=~m)
K=Fata('KC'); curba(K,'Kraken complet (si cele scoase), varsta de la nastere'); curba(K,'Kraken complet, varsta de la listarea pe Kraken',vs=np.where(K.prima[None]>0,np.arange(K.T)[:,None]-K.prima[None],10**6)); vii=set(kraken_zilnic(['c'],complet=False)['c'].columns); mv=np.array([x in vii for x in K.S]); curba(K,'Kraken NUMAI cele vii azi, varsta de la nastere (partinitor)',masca=mv); curba(K,'Kraken numai cele scoase intre timp, varsta de la nastere (partinitor)',masca=~mv)
json.dump(json.loads(json.dumps(out,default=float)),open('/home/claude/orch/s_listari/lucru/curba.json','w'),ensure_ascii=False,indent=1)
