from bani import *
from pariuai.curajos.directie import Directia, soc_10_10
from math import sqrt
def initial():
    k,b,c,e,p=setup()
    d=Directia(k.piete,mkdtemp(),{})
    k.adauga(d)
    d.alegerea=t
    d.zi_risc=t//86400000
    d.m={'model2':1}
    d.cont_ai.umbra={'model2':{'u':{A:100}}}
    vol=.66/sqrt(365)/3
    d.cont_ai.piete={pf:dict(vol=vol,volum=1e9) for pf in k.piete}
    d.zile={pf:[vol,-vol]*30 for pf in k.piete}
    return k,b,c,e,p,d
def initial_order(k,b,c,e,p,d):
    L=d.socoteste(t);e.primeste(L,t)
    k.secunda(t+1000);b.pana_la(t+1250)
    print('first requested',[(x.piata,x.usd) for x in L])
k,b,c,e,p,d=initial()
initial_order(k,b,c,e,p,d)
b.tranzactie(A,t+1500,False,9990,300,ora=t+1450)
k.secunda(t+2000); k.imparte()
print('first filled',k._brut(),c.valoare,k.brut_liber(), k.loc)
d.cont_ai.umbra={'model2':{'u':{B:100}}}
L=d.socoteste(t+2200)
print('second requested',[(x.piata,x.usd) for x in L])
e.primeste(L,t+2200);k.secunda(t+3000);b.pana_la(t+3250)
b.tranzactie(B,t+3500,False,9990,300,ora=t+3450)
k.secunda(t+4000);print('after second filled', k._brut(),c.valoare,k._brut()/c.valoare, "5x",k.brut_liber(), c.net_cant)
print('stress',soc_10_10({'F':20000},{'F':8990/130000}))
k,b,c,e,p,d=initial()
initial_order(k,b,c,e,p,d)
p.date_bune=False
p.suspendata=True
p.clasa="actiuni"
d.cont_ai.umbra={'model2':{'u':{}}}
L=d.socoteste(t+60000)
print('during suspension, demand by player',L,'held by executor',[(x['c'].piata,x['c'].usd) for x in e.tinte.values()])
e.primeste(L,t+60000)
for step in range(1,30):
    k.secunda(t+step*60000)
    e.primeste(d._tine(t+step*60000),t+step*60000)
p.date_bune=True
p.suspendata=False
p.t_redeschisa=t+1799900
p.carte.ts=p.t_redeschisa
p.t_marcaj=t+1799900
p.carte.b,p.carte.a={11995:1000},{12005:1000}
p.carte.bb,p.carte.ba=11995,12005
p.marcaj=120.
k.carte(A,t+1799900)
k.secunda(t+1800000);b.pana_la(t+1800250);k.secunda(t+1801000);b.pana_la(t+1801270)
print('no signal, stale order triggered after 30 mins', c.net_cant,c.poz.get(('directia',A)).mediu)
print('stale status',d.ecran()['text'])
k,b,c,e,p,d=initial()
initial_order(k,b,c,e,p,d);d._ziua(t+1300)
b.tranzactie(A,t+1500,False,9990,300,ora=t+1450)
k.secunda(t+2000);print('pre-drop', d.ieri, d.zile_mele, d.putere)
p.marcaj,p.t_marcaj=70.,t+2800
p.carte.b,p.carte.a={6995:1000},{7005:1000}
p.carte.bb,p.carte.ba=6995,7005
k.carte(A,t+2900)
k.secunda(t+3000)
p.t_marcaj=t+3500
print('mort', k._mort({}))
k.secunda(t+4000)
print('at drop',c.net_total('directia'),c.viata, d.ieri,d.zile_mele, d.putere)
d._ziua(t+86400000)
print('next day',c.net_total('directia'),c.viata, d.ieri,d.zile_mele,d.putere)
