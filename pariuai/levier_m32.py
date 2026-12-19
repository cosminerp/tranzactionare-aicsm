"""Alocare la intrare în simulare. Nu multiplicăm P&L cu levierul."""
import math

def fin(x):
    return isinstance(x,(float,int)) and math.isfinite(x)

def presiune(istoric, acum):
    """Închideri confirmate anterioare pe același sens, cel mult 20 în ultimele 6h."""
    lot=sorted((int(t),v,bool(stop)) for t,v,stop in istoric
               if acum-21600000<=t<acum and fin(v))[-20:]
    n=len(lot)
    stopuri=sum(int(y) for _,_,y in lot)
    net=math.fsum(x for _,x,_ in lot)
    return dict(n=n,stopuri=stopuri,net=net,frana=n>=5 and stopuri*2>=n and net<0)

# [19.12.2026, Cosmin] Treptele de levier urcă odată cu certitudinea MĂSURATĂ (avantajul validat față de cost), nu se opresc la 3×.
# (avantaj/cost minim, levier). Peste 3× numai în profilul de simulare (plafonul îl dă apelantul); pe bani reali plafonul rămâne 3×.
TREPTE=((1.,3),(1.5,5),(2.,7),(3.,10))
PLAFON_REAL=3

def decizie(avantaj,cost,stop_total,limita,validat,frana,confirmat,plafon=PLAFON_REAL):
    """Avantaj după stres în pb, cost dus-întors în pb. Plafon implicit 3× (bani reali); profilul de simulare poate cere până la 10×.
    1× și 2× nu pot depăși vechea dimensionare. De la 3× în sus e nevoie de rezultate independente (validat), iar treapta
    urcă odată cu raportul avantaj/cost: 3× de la 1, 5× de la 1,5, 7× de la 2, 10× de la 3. Levierul nu trece niciodată de
    plafonul setat, de plafonul pieței și de cel la care stopul ar mânca peste un sfert din marjă.
    Returnează și o fracție din dimensiunea veche, separat de marja necesară."""
    if not all(fin(x) and x>0 for x in (avantaj,cost,stop_total,limita)) or limita<1 or not fin(plafon) or plafon<1:
        return None
    maxim=min(int(plafon),int(limita),int(.25/stop_total))
    if maxim<1:return None
    raport=avantaj/cost
    if frana or not confirmat or raport<.25:
        motiv='pierderi pe același sens' if frana else ('date insuficiente' if not confirmat else 'avantaj mic')
        lev=1
    elif validat and raport>=1 and maxim>=3:
        lev=max(l for prag,l in TREPTE if raport>=prag and l<=maxim)
        motiv='avantaj validat' if lev==3 else f'avantaj validat, de {raport:.1f} ori costul'
    else:
        lev=min(2,maxim)
        motiv='avantaj după costuri' if lev==2 else 'plafon de risc'
    # Până la dovadă, 2× reduce doar marja blocată. Expunerea nu se dublează.
    scara=lev/2 if validat else .5
    return dict(levier=lev,scara=scara,raport=raport,motiv=motiv)

def capacitate(t,pret,contract,acum):
    """Nu extrapolăm lichiditate dincolo de cea mai bună cotație bilaterală."""
    try:
        bid,ask=float(t['bid_size']),float(t['ask_size'])
        ts=float(t.get('ts_primit') or t.get('ts'))
    except (TypeError,KeyError,ValueError):
        return None
    if 'ts_server' in t and t['ts_server'] is not None:
        if not fin(t['ts_server']) or not -1<=acum-t['ts_server']<=5:return None
    if not (-1<=acum-ts<=5 and all(fin(x) and x>0 for x in (bid,ask,pret,contract))):
        return None
    # Cel mult 10% din partea mai subțire a carnetului vizibil. Ipoteză de simulare.
    return .10*min(bid,ask)*pret*contract

def marja_libera(b,capital,preturi):
    ocupat=0.
    for sym,p in list(b.positions.items()):
        lev=p.get("leverage") or 1
        px=max(p["entry"],preturi.get(sym) or p["entry"])
        if not fin(lev) or lev<1 or not fin(px):return 0.
        ocupat+=abs(p["size"]*px)/lev
    for sym,p in list(getattr(b,'hedges',{}).items()):
        ocupat+=abs(p["units"])*max(p["entry"],preturi.get(sym) or p["entry"])
    return max(0.,capital-ocupat)

def buget(plan,risc,plafon_initial,rmin,marja,carte):
    if plan is None or any(not fin(x) or x<=0 for x in (risc,plafon_initial,rmin,marja)):return 0.,0.
    # Nu forțăm lotul minim dacă depășește bugetul rămas.
    r=min(risc,max(rmin,plafon_initial*plan["scara"]))
    cap=marja*plan["levier"]
    if carte is not None:cap=min(cap,carte)
    return r,cap
