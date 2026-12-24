"""Inventarul ferestrelor P+V: numai numărători și stări. Nu citește p, sens, selecție sau prețuri (orbire)."""
import sys, json, sqlite3, time
sys.path.insert(0,"D:/AITrading"); from pariuai import plan_pv as v
D="D:/AITrading/date/"; H=3600000; ac=int(time.time()*1000); c=sqlite3.connect(f"file:{D}plan_pv.db?mode=ro",uri=True)
o={"citit":time.strftime("%d.%m %H:%M:%S",time.localtime()),"amprenta_ok":v.amprenta_model()==v.MODEL["amprenta"]=="e807090e2ab6b43c","PLAN_PV":open("D:/AITrading/PLAN_PV").read().strip(),"ferestre":[]}
r=c.execute("SELECT valoare FROM pv_meta WHERE cheie='protocol'").fetchone(); o["protocol_ok"]=bool(r) and r[0]==json.dumps(v.protocol(),sort_keys=True)
b=v.T0-H
while b+H+v.ASTEPTARE_MS<ac:
    if (b//H)%5==4:
        R=c.execute("SELECT simbol,stare,motiv,ts_decizie FROM pv_cazuri WHERE bara_ts=?",(b,)).fetchall(); n={"inchidere":time.strftime("%d.%m %H:%M",time.localtime((b+H)/1000)),"prezent":0,"neeligibil":0,"ratat":0,"fara_rand":[s for s in v.MODEL["univers"] if s not in {x[0] for x in R}],"stari":{},"motive":{}}
        for s,st,m,t in R:
            n["prezent" if st not in("neeligibil","ratat") else st]+=1; n["stari"][st]=n["stari"].get(st,0)+1
            if m: n["motive"].setdefault(m,[]).append(s.split("/")[0])
        t=[(x[3]-b-H)/1000 for x in R]
        if t: n["decizie_dupa_inchidere_s"]=[round(min(t)),round(max(t))]
        o["ferestre"].append(n)
    b+=H
s=json.load(open(D+"supraveghetor.json",encoding="utf-8")); o["cod"]=s["cod"]; o["ultimul"]=s["evenimente"][0]["msg"][:80]
import urllib.request as u
q=time.time(); k=json.load(u.urlopen("https://api.kraken.com/0/public/Time",timeout=15))["result"]["unixtime"]; o["ceas_abatere_s"]=round(q-k,1)
try:
    m=sqlite3.connect(f"file:{D}memorie.db?mode=ro",uri=True); o["bare_ora_curenta"]=m.execute("SELECT COUNT(*) FROM candles WHERE ts=? AND symbol IN (%s)"%",".join("?"*40),((ac//H-1)*H,*v.MODEL["univers"])).fetchone()[0]
except Exception as e: o["bare_ora_curenta"]=str(e)
json.dump(o,open("D:/AITrading_lucru/modele/lent/inventar_pv.json","w",encoding="utf-8"),ensure_ascii=False,indent=1); print("gata")
