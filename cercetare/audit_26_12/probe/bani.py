from tempfile import mkdtemp
from pathlib import Path
from pariuai.curajos.casa import Casa 
from pariuai.curajos.piata import PiataVie
from pariuai.curajos.registru import Registru
from pariuai.curajos.jucator import Tinta, Jucator
from pariuai.curajos.convingere import Oportunitate, imparte
from pariuai.curajos import casier 
from pariuai.plasa.bursa import Latenta
from pariuai.plasa.conturi import MAKER, TAKER
A,B = "PF_AUSD","PF_BUSD"
t = 1798509600000
class Proba(Jucator): id="proba"
def setup(studiata=True):
    P={}
    for pf in (A,B):
        p=P[pf]=PiataVie(pf,dict(pas=.01,zecimale=2,S=20.,adv_usd=1e9,beta=1.,binance=None,studiata=studiata))
        p.marcaj,p.t_marcaj,p.sigma,p.baza,p.date_bune=100.,t,10.,0.,True
        p.carte.b,p.carte.a,p.carte.ok={9995:1000},{10005:1000},True
        p.carte.bb,p.carte.ba=9995,10005
    k=Casa('curajos','Contul curajos',P,Latenta(250),Registru(Path(mkdtemp())),lambda : t,lambda u,e: print('err',u,e))
    k.adauga(Proba(P,".",{}))
    return k, k.bursa, k.cont, k.executant, P[A]
k,b,c,e,p=setup()
loc=('proba',A,'a')
b.asteapta(t,loc,'proba',A,'B',10000,1.)
b.pana_la(t+250)
print('at 250:',b.viu[loc].t_viu-t)
b.tranzactie(A,t+300,False,10000,1.,ora=t+100)
print('trade at t+100 seen at 300, amount filled',c.net_cant, 'maker fee',c.poz['proba',A].comision)
k,b,c,e,p=setup()
b.asteapta(t,loc,'proba',A,'B',10000,1.)
b.pana_la(t+250)
p.suspendata=True
p.carte.a={10000:1.};p.carte.ba=10000
print('suspendata',p.inghetata)
b.cotatie(A,t+300);print('after quote',c.net_cant)
k,b,c,e,p=setup()
e.primeste([Tinta("proba", A,30000,t)],t)
k.secunda(t+1000);b.pana_la(t+1270);k.secunda(t+2000)
print('first',k._brut(),c.valoare,k.brut_liber())
k.loc={'proba':30000}
e.primeste([Tinta("proba", A,0,t+2000,intrare="asteptare"), Tinta("proba",B,30000,t+2000,intrare="asteptare")],t+2000)
k.secunda(t+3000);b.pana_la(t+3250)
b.tranzactie(B,t+3500,False,9990,300,ora=t+3450)
k.secunda(t+4000);print('second', k._brut(),c.valoare,k._brut()/c.valoare, "5x",k.brut_liber(), c.net_cant)
k,b,c,e,p=setup(False)
usd=20000
print('imparte cls F', imparte(10000,[dict(jucator='proba',brut_usd=usd,castig_zi_usd=12,pierdere_soc_usd=8990)],3))
c.umplere('proba', A,1,100,200,t,0,MAKER)
print('stress cls F',c.judecata({A:55.05}), k._mort({A:55.05}))
k,b,c,e,p=setup()
op=Oportunitate("proba", A,1,t,60.,80.,orizont_s=600,stop_pb=50,n_dovezi=10000,t_sursa=20,usd_max=1000.,valabil_ms=1000)
e.primeste([op],t);b.pana_la(t+270)
print('before stop',[(x.stare,x.motiv) for x in e.vii.values()])
p.carte.bb,p.carte.ba=9900,9910
p.carte.b,p.carte.a={9900:50},{9910:50}
k.carte(A,t+600)
print('stop',[(x.stare,x.motiv) for x in e.vii.values()])
d=k.stare()
k,b,c,e,p=setup()
k.reia(d,t+1000)
print('restart rebound',[(x.stare,x.motiv) for x in e.vii.values()],c.net_cant,b.drum)
k,b,c,e,p=setup()
p.finantare_ora=0.001
c.umplere('proba',A,1,100,100,t,0,MAKER)
d=k.stare()
k.minut(t+3600000); print('no restart',c.poz['proba',A].finantare)
k,b,c,e,p=setup()
k.reia(d,t+3600000)
k.minut(t+3600000)
print('restart w/o first ticker',c.poz['proba',A].finantare, p.finantare_ora)
k,b,c,e,p=setup()
p.carte.b={9995:1.,9000:1.}
c.umplere('proba',A,1,100,2,t,0,MAKER)
b.imediat(t+1000,loc,'proba',A,'S',1,inchide=True)
b.pana_la(t+1270)
print('bid consumed',b.disponibil(A,'B',9995,1.,t+1300))
c.inchide_piata(A,t+1300,5)
print('forced exit', c.pret_inchidere)
