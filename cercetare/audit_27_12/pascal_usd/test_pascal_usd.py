"""Teste sintetice folosind ContCurajos, Intregi și schema SQLite din proiectul Pascal.
Rulare din rădăcina copiei de test cu Python din mediul Pascal.
"""
import contextlib, io, sqlite3, sys, tempfile
from pathlib import Path
from math import isclose
from pascal_usd import net_la_miscare, filtru, diagnostic, citeste, profil
sys.path.insert(0,str(Path.cwd()))
from pariuai.curajos.registru import SCHEMA
from pariuai.curajos.cont import ContCurajos
from pariuai.curajos.piata import PiataVie
from pariuai.curajos.intregi import Intregi
from pariuai.plasa.conturi import TAKER

t=1798509600000
def piata():
    p=PiataVie("PF_AUSD",dict(pas=.01, zecimale=2, S=20., adv_usd=1e9,beta=1.,binance=None,studiata=True))
    p.marcaj,p.finantare_ora=100.,0.
    return p

def proba():
    n=0
    for s in (1,-1):
        for u in (25,400,1500,3000,4000,5000):
            for m in (-1,0,.15,1,1.5,2.2,2.75):
                i=Intregi()
                close=[]
                def final(d):
                    i.pozitie(d)
                    close.append(d)
                c=ContCurajos({"PF_AUSD":piata()},10000,la_umplere=i.umplere,la_pozitie=final)
                c.umplere('proba','PF_AUSD',s,100,u/100,t,0,TAKER)
                c.umplere('proba','PF_AUSD',-s,100+s*m,u/100,t+60000,0,TAKER)
                assert len(close)==1 and isclose(close[0]['net'],net_la_miscare(u,m,s),abs_tol=1e-8)
                if u==1500 and m==.15 and s==1:
                    assert i.ecran(t+60000)['mici']['n']==1
                n+=1
    print(n,"scenarii LONG și SHORT verificate cu contabilitatea Pascal la precizie mai bună de 0,000001 USD.")
    print("O poziție de 1.500 USD la +0,15% a intrat la rezultate mici.")
def baza():
    with tempfile.TemporaryDirectory() as td:
        db=Path(td)/'curajos.db'
        with contextlib.closing(sqlite3.connect(db)) as c:
            c.executescript(SCHEMA)
            def inch(d):
                c.execute('INSERT INTO pozitii_inchise VALUES(?,?,?,?,?,?,?,?,?,?)',('curajos',d['nr'],d['viata'],d['jucator'],d['piata'],d['sens'],d['deschisa_la'],d['inchisa_la'],None,d['net']))
            def umplere(d):
                c.execute('INSERT INTO umpleri(cont,nr,viata,jucator,piata,t,sens,cum,pret,cant,usd,comision,net,poz_dupa) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',('curajos',*(d[v] for v in ('nr','viata','jucator','piata','t','sens','cum','pret','cant','usd','comision','net','poz_dupa'))))
            cont=ContCurajos({'PF_AUSD':piata()},10000,la_umplere=umplere,la_pozitie=inch)
            for i,(sens,prix,q) in enumerate([(1,100,40),(-1,100.15,10),(-1,102,30)]):
                cont.umplere('proba','PF_AUSD',sens,prix,q,t+i*1000,0,TAKER)
            c.execute("INSERT INTO pozitii_inchise(cont,nr,inchisa_la,net) VALUES('prudent',3,?,9999)",(t,))
            c.execute("INSERT INTO pozitii_inchise(cont,nr,inchisa_la,net) VALUES('curajos',4,?,9999)",(t+999999,))
            c.commit()
        original=db.read_bytes()
        _,_,l,b,v,grup=citeste(db,7,t+3000)
        assert v==1 and len(l)==1 and b[0][1:4]==(3,2,1) and isclose(l[0][1],57.46925,abs_tol=1e-7)
        assert grup[1]==1 and len(grup[0])==1 and grup[0][0][1]==4000
        buf=io.StringIO()
        with contextlib.redirect_stdout(buf):
            diagnostic(db,7,t+3000)
        assert '57,47' in buf.getvalue() and '≥50 USD +1 / −0' in buf.getvalue()
        assert db.read_bytes()==original
        print("Registre temporare. Trei execuții, o singură poziție, net 57,47 USD. Contul străin și viitorul au fost excluse. Fișierul a rămas identic.")
def inversare():
    from pascal_usd import defalcare
    with contextlib.closing(sqlite3.connect(":memory:")) as c:
        c.executescript(SCHEMA)
        for nr,s,prix,q,dupa in [(1,1,100,10,10),(2,1,110,10,20),(3,-1,90,35,-15),(4,1,95,15,0)]:
            c.execute("INSERT INTO umpleri(cont,nr,jucator,piata,viata,t,sens,pret,cant,poz_dupa) VALUES('curajos',?,'proba','p',1,?,?,?,?,?)",(nr,t+nr,s,prix,q,dupa))
        for nr,s,a in [(3,1,1),(4,-1,3)]:
            c.execute("INSERT INTO pozitii_inchise(cont,nr,jucator,piata,viata,deschisa_la,inchisa_la,net,sens) VALUES('curajos',?,'proba','p',1,?,?,-1,?)",(nr,t+a,t+nr,s))
        r,n=defalcare(c,t,t+100)
        assert [x[1] for x in r]==[2100,1350] and n==2
        print("Intrări suplimentare și inversare LONG către SHORT verificate.")
def reguli():
    f=filtru(4000,1,1.5,5,1,150,10000)
    assert f['eligibil'] and abs(f['net_la_tinta']-53.97)<1e-6
    for v in (None,float('nan'),-1):
        assert not filtru(4000,1,1.5,v,1,150,10000)['eligibil']
    assert not filtru(1500,1,1.2,5,1,150,10000)['eligibil']
    assert not filtru(4000,1,1.5,5,1,150,1200)['eligibil']
    assert not filtru(4000,1,1.5,5,1,1,10000)['eligibil']
    assert not filtru(4000,None,1.5,5,1,150,10000)['eligibil']
    for sens in (1,-1):
        for stop in (.8,1,1.5,2,5):
            for u in (1500,2500,4000,6000):
                r=filtru(u,stop,2.8,5,sens,40,4100)
                if r['eligibil']:
                    assert r['nominal_usd']<=min(4100,u) and -r['net_la_stop']<=40+1e-8 and r['net_la_tinta']>=20
    print("Filtru verificat pentru limitele de risc, buget, țintă și date lipsă.")
if __name__=='__main__':
    if not __debug__: raise SystemExit("Rulează fără opțiunea -O pentru ca verificările să fie active.")
    proba()
    baza()
    inversare()
    reguli()
