"""Scenarii făcute de mână pentru sim4: preț de intrare, latență, umplere, coadă la ieșire, retragere, atingere de către un ordin real."""
from registru import *
def ruleaza_mic(book,bina,tr,**kw):
    """book: [(ms,bb,ba)], bina: [(ms,preț)], tr: [(ms,fel,preț,prim,cant,asezat)]"""
    q={**BAZA4,**dict(gol=0.,ret_pb=0.),**kw}; c=Par4()
    for k,v in q.items(): setattr(c,k,v)
    b=np.array(book); n=np.array(bina,float); e=np.array(tr,float).reshape(-1,6); ll=ct.c_longlong; R=np.zeros(8); fil=np.zeros(1000,FIL4); NM=60; d=np.full(len(b),1e5,'f4'); z=lambda x,t:np.ascontiguousarray(np.asarray(x).astype(t))
    A=[z(b[:,0],'i8'),z(b[:,1],'i4'),z(b[:,2],'i4'),d,d,d,d]; N=[z(n[:,0],'i8'),z(n[:,1],'f8')]; E=[z(e[:,0],'i8'),z(e[:,2],'i4'),z(e[:,3],'i4'),z(e[:,4],'f4'),z(e[:,1],'i1'),z(e[:,5],'i8')]; mm=[np.zeros(NM,'f4'),np.full(NM,10.,'f4'),np.full(NM,5.,'f4')]
    k=L4.sim4(ll(0),ll(3600000),ct.c_double(.01),ct.byref(c),ll(len(b)),*[ptr(x) for x in A],ll(len(n)),*[ptr(x) for x in N],ll(len(e)),*[ptr(x) for x in E],ll(0),NM,*[ptr(x) for x in mm],ct.c_double(1e9),ptr(R),ptr(fil),len(fil)); return dict(zip(REZ,R)),fil[:k]
B0=[(0,10000,10010)]; N0=[(0,100.05)]
# țintă: min(100.00*(1-7pb)=99.93; 100.05*(1-(5+10)pb)=99.8999) -> 99.89
r,f=ruleaza_mic(B0,N0,[(100,0,9980,10000,5,0)]); assert len(f)==0,'activ prea devreme'
r,f=ruleaza_mic(B0,N0,[(300,0,9980,10000,5,0)]); assert len(f)==1 and abs(f['p'][0]-99.89)<1e-9 and f['sens'][0]==1 and f['imb'][0]==0,f
r,f=ruleaza_mic(B0,N0,[(300,0,9989,10000,5,0)]); assert len(f)==0,'la preț egal, ordin mai vechi decât al nostru'
r,f=ruleaza_mic(B0,N0,[(300,0,9989,10000,5,280)]); assert len(f)==1,'la preț egal, dar așezat după noi'
# ieșirea: la cel mai bun ask (100.10), la rând; umplere la preț egal numai dacă ordinul executat e mai nou
T=[(300,0,9980,10000,5,0),(5000,1,10010,10010,.4,0),(6000,1,10010,10010,5,5500)]; r,f=ruleaza_mic(B0,N0,T); assert len(f)==2 and abs(f['p'][1]-100.10)<1e-9 and f['inch'][1]==1,f
q=100/100.05; w=q*(100.10-99.89)-q*(99.89+100.10)*2e-4; assert abs(r['net']-w)<1e-4,(r['net'],w)
# registrul coboară brusc: ask real ajunge la prețul nostru înainte să ne mutăm
r,f=ruleaza_mic([(0,10000,10010),(1000,9970,9985)],[(0,100.05),(1000,99.80)],[]); assert len(f)==1 and f['fel'][0]==2 and abs(f['p'][0]-99.89)<1e-9,f
# aceeași cădere, dar Binance o arată cu 400 ms înainte: la 250 ms scăpăm, la 1 s nu
bk=[(0,10000,10010),(3000,9970,9985)]; bn=[(0,100.05),(2600,99.80)]; r,f=ruleaza_mic(bk,bn,[],lat=250); a=len(f); r,f=ruleaza_mic(bk,bn,[],lat=1000,); assert a==0 and len(f)>=1,(a,len(f))
# retragerea: Binance cade 10 pb în 3 s -> fără cumpărare
r,f=ruleaza_mic(B0,[(0,100.05),(4000,99.94)],[(4500,0,9900,10000,5,0)],ret_pb=5.); assert len(f)==0,f
r,f=ruleaza_mic(B0,[(0,100.05),(4000,99.94),(7500,99.95)],[(8000,0,9900,10000,5,0)],ret_pb=5.); assert len(f)==1,'după pauză ordinul se întoarce'
print('sim4: toate scenariile trec')
