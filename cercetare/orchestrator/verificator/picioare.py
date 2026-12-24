"""alfa fata de piata pe fiecare sens, luat separat"""
import sys,json; sys.path.insert(0,'/home/claude/orch/verificator/cod')
from nucleu import *
L='/home/claude/orch/verificator/lucru/'; M=incarca(); T=trasaturi(M); T.pop('X'); zi=M['zi']; S=np.load(L+'S.npy'); okk=kraken(M)[0]; P=T['of']
ro=np.zeros(P.shape); ro[:-1]=np.nan_to_num(P[1:]/P[:-1]-1); b=ro[:,list(M['a']).index('BTCUSDT#0')]; R={}
for et,un,z in(('Binance',None,0),('Kraken',okk,1)):
    _,U=ponderi(S,T,univ=un); u=np.vstack([U[:1]*0,U[:-1]]).astype(float); p=(u*ro).sum(1)/np.maximum(u.sum(1),1)
    for s in('LONG','SHORT top30'):
        n=conturi(ponderi(S,T,univ=un,short=s!='LONG',long=s=='LONG',scurt_top=30)[0],T,intarz=z).net.values
        for e,x in(('total','2018-10-02'),('din2024','2024')):
            w=pd.DataFrame(dict(n=n,p=p,b=b),zi).loc[x:].resample('W-WED').sum(); w=w[w.n!=0]; q,t=reg(w.n.values,w[['p','b']].values); R[f'{et} {s} {e}']=dict(alfa=round(5214*q[0],1),t=round(t[0],2),beta=[round(v,2) for v in q[1:]])
json.dump(R,open(L+'picioare.json','w'),indent=1,default=float); print(json.dumps(R,indent=0,default=float))
