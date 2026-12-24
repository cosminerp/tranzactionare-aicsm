"""Verificarea primei alegeri: calcul scris separat (fără codul aplicației), pe lumânări citite acum. Numai citire."""
import json, math, sqlite3, time, urllib.request as u
API="https://api.kraken.com/0/public/"; W=604800; S0=1798070400; T=S0-W
def g(c):
    for i in range(4):
        r=json.load(u.urlopen(u.Request(API+c,headers={"User-Agent":"verificare"}),timeout=20))
        if not r["error"]: return r["result"]
        time.sleep(6)
    raise RuntimeError(r["error"])
FARA=set("USDT USDC DAI USDG PYUSD USDS USDD TUSD USDP EURT EURC EURQ USDQ USDR EUROP AUDX USD1 RLUSD USDE UST USTC GBP EUR AUD CAD CHF JPY ZGBP ZEUR ZAUD ZCAD ZJPY TBTC WBTC PAXG XAUT USAT USDUC AUSD MUSD BUSD FDUSD KUSD".split())
P={k:v["wsname"].split("/")[0] for k,v in g("AssetPairs").items() if (v.get("wsname") or "").endswith("/USD") and v.get("aclass_base","currency")=="currency" and v.get("status","online")=="online"}
P={k:n for k,n in P.items() if n not in FARA}
c=sqlite3.connect("file:D:/AITrading/date/directia_lenta.db?mode=ro",uri=True)
A={r[0]:r[1:] for r in c.execute("SELECT perechea,moneda,pondere,trend,pret_in,spread_pb FROM pozitii WHERE s0=?",(S0,))}
tk=g("Ticker"); vol={k:float(tk[k]["v"][1])*float(tk[k]["p"][1]) for k in P if k in tk}
L=set(sorted(vol,key=vol.get,reverse=True)[:130])|set(A)
R=[];pret={}
for k in L:
    r=g("OHLC?pair=%s&interval=10080"%k); b=[x for n,v in r.items() if n!="last" for x in v]; time.sleep(1.4)
    pret[k]=next((float(x[1]) for x in b if x[0]==S0),None)
    b=[x for x in b if x[0]<=T and float(x[4])>0]
    if len(b)<26 or b[-1][0]!=T: continue
    p={(T-x[0])//W:float(x[4]) for x in b}; v={(T-x[0])//W:float(x[5])*float(x[6]) for x in b}
    r=[p[i]/p[i+1]-1 for i in range(12) if i in p and i+1 in p]
    if len(r)<10: continue
    m=sum(r)/len(r); sd=math.sqrt(sum((x-m)**2 for x in r)/len(r)); q=sorted(v.get(i,0.) for i in range(8)); med=(q[3]+q[4])/2
    if med<5e5 or sd<=0: continue
    if 16 not in p: tr=0.
    else:
        h=[i for i in (2,4,8,16) if i in p]; tr=sum((p[0]>p[i])-(p[0]<p[i]) for i in h)/len(h)
    R.append((med,k,tr,min(1,.1/sd)))
R.sort(reverse=True); U=R[:40]; B={k:(tr,tr*m/len(U)) for _,k,tr,m in U if tr}
o={"citite":len(L),"eligibile":len(R),"univers":len(U),"al_40_lea_volum":U[-1][0],"volum_24h_minim_citit":min(vol[k] for k in L if k in vol),"mele":len(B),"aplicatie":len(A),"numai_aplicatie":[A[k][0] for k in A if k not in B],"numai_separat":[P[k] for k in B if k not in A],
 "dif_max_pondere":max([abs(A[k][1]-B[k][1]) for k in A if k in B] or [None]),"trend_diferit":[A[k][0] for k in A if k in B and abs(A[k][2]-B[k][0])>1e-9],"abatere_pret_max_pct":max([(abs(A[k][3]/pret[k]-1)*100,A[k][0]) for k in A if pret.get(k)] or [None]),
 "long":sum(x[1] for x in A.values() if x[1]>0),"short":sum(x[1] for x in A.values() if x[1]<0),"n_long":sum(x[1]>0 for x in A.values()),"spread_max":max((x[4],x[0]) for x in A.values())}
json.dump(o,open("D:/AITrading_lucru/modele/lent/prima.json","w",encoding="utf-8"),ensure_ascii=False,indent=1); print(o)
