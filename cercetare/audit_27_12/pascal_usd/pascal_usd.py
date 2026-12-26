"""Diagnostic local, numai citire. Contul curajos, Pascal cbd641a. Fără rețea."""
import argparse
import sys
import sqlite3
import time
import math
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from statistics import median
from contextlib import closing

ZI = 86_400_000

def bani(x):
    return "n/d" if x is None else f"{Decimal(str(round(x,9))).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP):,.2f}".translate(str.maketrans(",.",".,"))

def med(a):
    return median(a) if a else None

def profil(valori):
    a = [v for v in valori if math.isfinite(v)]
    if not a:
        return "fără rezultate disponibile"
    wins=[v for v in a if v > 0]
    loss=[v for v in a if v < 0]
    praguri = " | ".join(f"≥{p} USD +{sum(v>=p for v in a)} / −{sum(v<=-p for v in a)}" for p in (20,50,100))
    return (f"{len(a)} închise | net total {bani(math.fsum(a))} USD | media {bani(math.fsum(a)/len(a))} USD\n"
            f"  mediana câștigurilor {bani(med(wins))} | mediana pierderilor {bani(med(loss))} | "
            f"mediana rezultatului absolut {bani(median(map(abs,a)))} USD\n"
            f"  sub 1 USD în valoare absolută {sum(abs(v)<1 for v in a)} | {praguri}")

def net_la_miscare(usd, procent, sens=1, comision_pb=5, alte_costuri_pb=0):
    """Mișcare pozitivă în favoarea poziției. Tarif pe fiecare latură, la valoarea ei."""
    if any(not math.isfinite(v) for v in (usd, procent, comision_pb, alte_costuri_pb)) or sens not in (1,-1) or usd<=0 or min(comision_pb,alte_costuri_pb)<0 or 1+sens*procent/100<=0:
        raise ValueError("Scenariu invalid.")
    m=procent/100
    return usd*(m-(2+sens*m)*comision_pb/10000-alte_costuri_pb/10000)

def filtru(usd_aprobat, stop_pct, tinta_pct, alte_costuri_pb, sens, risc_liber, brut_liber, prag=20, comision_pb=5):
    """Doar evaluarea unei intrări deja validate într-o ramură de simulare.
    Alte costuri în pb pe întregul ciclu, estimate conservator înaintea intrării.
    Nu se apelează pentru ieșiri, reduceri sau ordine de protecție.
    """
    args=(usd_aprobat,stop_pct,tinta_pct,alte_costuri_pb,risc_liber,brut_liber,prag,comision_pb)
    if any(v is None or not math.isfinite(v) or v<0 for v in args) or sens not in (-1,1) or min(usd_aprobat,stop_pct,tinta_pct,risc_liber,brut_liber,prag)<=0 or max(stop_pct,tinta_pct)>=100:
        return {"eligibil":False,"motiv":"date insuficiente sau limite epuizate"}
    loss=-net_la_miscare(1,-stop_pct,sens,comision_pb,alte_costuri_pb)
    # Buget de experiment pe cont virtual de 10.000 USD. Doar micșorare.
    n=math.floor(100*min(usd_aprobat,5000,brut_liber,min(risc_liber,50)/loss))/100
    if n<1500:
        return {"eligibil":False,"motiv":"sub minim după limitarea riscului"}
    rezultat=net_la_miscare(n,tinta_pct,sens,comision_pb,alte_costuri_pb)
    motiv="admis pentru comparație" if rezultat >= prag else "potențial net sub prag"
    return dict(eligibil=rezultat>=prag,motiv=motiv,nominal_usd=n,net_la_tinta=rezultat,net_la_stop=-loss*n)

def defalcare(c,start,sfarsit):
    """Leagă umplerile de ID-ul ultimei execuții. O inversare închide și redeschide.
    Pentru costuri și rezultat păstrăm netul din registru. Nu refacem marcajele.
    """
    capete={n:(j,p,v,a,net,s) for n,j,p,v,a,net,s in c.execute(
        """SELECT nr,jucator,piata,viata,deschisa_la,net,sens FROM pozitii_inchise
        WHERE cont='curajos' AND inchisa_la BETWEEN ? AND ?""",(start,sfarsit))
        if net is not None and math.isfinite(net) and a and a<=sfarsit}
    if not capete:return [],0
    inceput=max(min(h[3] for h in capete.values()),sfarsit-60*ZI)
    active={}
    gasite=[]
    for n,j,p,v,t,s,pret,q,dupa in c.execute(
        """SELECT nr,jucator,piata,viata,t,sens,pret,cant,poz_dupa FROM umpleri
        WHERE cont='curajos' AND t BETWEEN ? AND ? ORDER BY nr""",(inceput,sfarsit)):
        k=(j,p,v)
        if s not in (-1,1) or any(x is None or not math.isfinite(x) for x in (pret,q,dupa)) or pret<=0 or q<=0:
            active.pop(k,None)
            continue
        vechi=dupa-s*q
        if abs(vechi)*pret<1e-6:vechi=0.
        f=active.get(k)
        if f and not math.isclose(f[0],vechi,rel_tol=1e-9,abs_tol=1e-9):
            active.pop(k,None)
            f=None
        if vechi and vechi*dupa<=0:
            h=capete.get(n)
            if f and h and h[:3]==k and h[3]==f[1] and h[5]*vechi>0:
                gasite.append((j,f[2],h[4]))
            active.pop(k,None)
            f=None
        if dupa==0:continue
        aport=pret*min(abs(dupa),q) if dupa*s>0 else 0
        if not vechi or vechi*dupa<0:
            active[k]=(dupa,t,aport)
        elif f:
            active[k]=(dupa,f[1],f[2]+aport)
    return gasite,len(capete)

def arata_intrari(grup):
    rows,n=grup
    print(f"\nSUME INTRATE | {len(rows)} din {n} poziții cu net și oră de intrare au fost reconstituite.")
    print("Suma tuturor intrărilor pe poziție, inclusiv suplimentările. Poate depăși expunerea simultană.")
    if not rows:return
    for j in sorted({r[0] for r in rows},key=str):
        js=[(u,v) for jj,u,v in rows if jj==j and u>0]
        if not js:continue
        print(f"  {j} | intrare mediană {bani(median(u for u,_ in js))} USD | mișcare netă absolută mediană {bani(median(abs(v)/u*100 for u,v in js))}% din intrări")
        for a,b,tag in [(0,500,"sub 500"),(500,1500,"500 până sub 1.500"),(1500,3000,"1.500 până sub 3.000"),(3000,math.inf,"de la 3.000")]:
            vv=[v for u,v in js if a<=u<b]
            if vv:print(f"    {tag} USD | {len(vv)} poziții | mediană absolută {bani(median(map(abs,vv)))} USD | net total {bani(math.fsum(vv))} USD")


def citeste(db,zile,acum=None):
    """Date în milisecunde. Nu scrie în registru. Nu amestecă fracțiunile cu pozițiile."""
    sfarsit=int(time.time()*1000) if acum is None else acum
    start=sfarsit-zile*ZI
    if not db.is_file():
        raise FileNotFoundError("Nu am găsit registrul contului curajos. Indică fișierul curajos.db.")
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as c:
        c.execute('PRAGMA query_only=ON')
        c.execute('PRAGMA trusted_schema=OFF')
        c.execute('BEGIN')
        q=('curajos',start,sfarsit)
        inchise=c.execute("""SELECT jucator,net,deschisa_la,inchisa_la,viata FROM pozitii_inchise
                       WHERE cont=? AND inchisa_la BETWEEN ? AND ? ORDER BY nr""",q).fetchall()
        bucati=c.execute("""SELECT jucator,COUNT(*),COUNT(net),SUM(CASE WHEN net IS NOT NULL AND ABS(net)<1 THEN 1 ELSE 0 END),
                             SUM(comision),COUNT(comision) FROM umpleri
                             WHERE cont=? AND t BETWEEN ? AND ? GROUP BY jucator""",q).fetchall()
        viitor=c.execute("SELECT COUNT(*) FROM pozitii_inchise WHERE cont='curajos' AND inchisa_la>?",(sfarsit,)).fetchone()[0]
        grup=defalcare(c,start,sfarsit)
        c.rollback()
    return start,sfarsit,inchise,bucati,viitor,grup

def diagnostic(db,zile,acum=None):
    inceput,sfarsit,L,B,viitor,grup=citeste(db,zile,acum)
    data=lambda t:datetime.fromtimestamp(t/1000,timezone.utc).strftime('%Y-%m-%d %H:%M')
    print(f"Pascal | Contul curajos | {data(inceput)} – {data(sfarsit)} UTC")
    print("Poziții închise în interval, inclusiv cele începute mai devreme. Toate reluările contului.")
    print("Cifre din registrul local. Rezultatul este cel contabilizat de Pascal.")
    if viitor:
        print(f"Atenție, {viitor} închideri datate în viitor au fost excluse.")
    A=defaultdict(list)
    for j,v,a,b,viata in L:
        if v is not None and math.isfinite(v):
            A[j].append((v,(b-a)/3600000 if a and a<=b else None))
    total=[v for rows in A.values() for v,_ in rows]
    print("\nTOTAL",profil(total))
    if len(total)!=len(L):
        print(f"Net necunoscut la {len(L)-len(total)} poziții, excluse din calcule.")
    print("Numărul de perioade distincte de viață cu închideri",len({x[4] for x in L}))
    for j,rows in sorted(A.items(),key=lambda x:str(x[0])):
        print("\n",j,profil([v for v,_ in rows]))
        print("  durată mediană în ore",bani(med([h for _,h in rows if h is not None])))
    arata_intrari(grup)
    print("\nEXECUȚII în interval, inclusiv la poziții încă deschise")
    for j,n,k,m,com,nc in B:
        print(f"  {j} | {n} execuții | {k} cu parte de ieșire | {m} ieșiri cu rezultat absolut sub 1 USD | comisioane {bani(com if n==nc else None)} USD")
    if not B: print("  Nicio execuție disponibilă în acest interval.")
    print("Pragurile sunt cumulative. Plus și minus arată numărul de câștiguri și pierderi.")
    print("Nu aduna execuțiile la poziții și nu scădea din nou comisioanele.")
    print("Suma închiderilor nu include pozițiile deschise. Nu reprezintă variația totală a contului.")

def exemplu():
    print("EXEMPLU SINTETIC | 10.000 USD virtuali | LONG | 5 pb comision pe fiecare parte")
    print("Fără finanțare, diferență de cotații ori alunecare în acest prim calcul.")
    for usd,m in [(1500,.15),(400,1),(1500,1),(3000,1),(5000,1),(5000,-1),(5000,2.2)]:
        print(bani(usd),"USD la",bani(m),"% =>",bani(net_la_miscare(usd,m)),"USD")
    print("Exemplu de filtru, incluzând încă 5 pb pe ciclu pentru alte costuri estimate")
    for usd,tinta in [(1500,1.2),(4000,1.5),(4000,2.75)]:
        r=filtru(usd,1,tinta,5,1,150,10000)
        print(f"{bani(usd)} USD | ținta {bani(tinta)}% | {r['motiv']} | rezultat la țintă {bani(r['net_la_tinta'])} USD | la stop {bani(r['net_la_stop'])} USD")

if __name__=='__main__':
    if hasattr(sys.stdout,"reconfigure"):sys.stdout.reconfigure(encoding="utf-8")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--db',type=Path,default=Path('date/curajos/curajos.db'))
    ap.add_argument('--zile',type=int,choices=range(1,61),default=7,metavar='1..60')
    ap.add_argument('--exemplu',action='store_true')
    a=ap.parse_args()
    if a.exemplu:exemplu()
    else:
        try:diagnostic(a.db,a.zile)
        except (OSError,sqlite3.Error) as e:ap.exit(2,"Diagnostic indisponibil. "+str(e)+"\n")
