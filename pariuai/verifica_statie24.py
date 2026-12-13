"""Verificare numai în citire a rezultatului M24 al stației. Nu este un certificat economic.
python verifica_statie24.py <directorul date/m24>
Cod 0 = dovezi minime pe patru termene, 2 = încă insuficiente sau erori. Nu pornește motorul.
"""
import argparse,json,sqlite3,time,hashlib
from pathlib import Path
from contextlib import closing

H=3600000
P=6*H
def sha(x):
    return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,allow_nan=False,separators=(",",":")).encode()).hexdigest()
def check(d,ms):
    db=d/"m24-r1.db"
    fail=[]
    def test(ok,motiv):
        if not ok:fail.append(motiv)
    with closing(sqlite3.connect(db.resolve().as_uri()+'?mode=ro',uri=True,timeout=2)) as c:
        c.execute('PRAGMA query_only=ON')
        c.execute("BEGIN")
        ts=json.loads((d/'control.json').read_text(encoding="utf-8"))
        control=c.execute('SELECT puls,eroare FROM control WHERE id=1').fetchone()
        test(control and 0<=ms-control[0]<=1200000,"puls absent sau vechi")
        test(0<=ms-ts['pana_la']<=P+H,"controlul M15 și academia sunt învechite")
        test('episoade' in ts.get('m15',{}),'lipsesc episoadele M15 sau schema')
        test(ts.get('roluri',{}).get('numar',0)>0,'recensământul analiștilor lipsește')
        test(ts.get('roluri',{}).get('cu_perechi',0)>0,'zero analiști cu perechi de decizii')
        rows=c.execute("""SELECT a.t,a.scris,a.stare,a.sha,a.corp,b.scris,b.sha,b.corp FROM sloturi a
             LEFT JOIN scoruri b ON a.t=b.t ORDER BY a.t DESC LIMIT 4""").fetchall()
        test(len(rows)==4,'sub patru termene înregistrate')
        if rows:
            test(0<=ms-rows[0][0]<=P+H,"lipsește ultimul termen")
        hashes=set()
        scored=0
        for i,(t,w,st,h,p,s,sh,r) in enumerate(rows):
            test(t%P==0 and rows[0][0]-t==i*P,"pauză între termene")
            test(st=="emis",str(t)+" / "+st)
            if st!="emis":continue
            x=json.loads(p)
            test(sha(x)==h,"amprentă predicție invalidă")
            test(w<=ms and t<=w<t+45*60000 and x["ultima_eticheta"]<t,"ordine temporală invalidă")
            test(x["intrare_la"]==t+H and x["matur_la"]==t+7*H,"orizont eronat")
            test(len(x["brat"])==11 and len(x["model"]["beta"])==11,"eliminări incomplete")
            hashes.add(x["hash_antrenare"])
            if r is not None:
                z=json.loads(r)
                scored+=1
                test(sha(z)==sh and x['matur_la']<s<=ms,"rezultat prea devreme sau corupt")
                test(len(z["voce"])==10,"lipsesc contribuții")
                test(abs(z['net']-z['directie_cu_finantare']-z['componenta_comuna'])<1e-6,"zi neînchisă aritmetic")
            elif ms>t+9*H:
                fail.append(str(t)+" / decontare întârziată cu peste două ore")
        test(len(hashes)>=2,'lipsă dovadă că s-au schimbat datele de antrenare')
        test(scored>=2,'sub două rezultate maturizate')
        return dict(stare="insuficient" if fail else "minim tehnic observat",probleme=fail,
                    termene=len(rows),evaluate=scored,amprente_date_distincte=len(hashes),
                    nota="Fără verdict de profit. Verifică separat SHA instalat, ceasul și jurnalul aplicației.")
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("m24",type=Path)
    p=ap.parse_args()
    try:out=check(p.m24,int(time.time()*1000))
    except Exception as e:out=dict(stare="insuficient",probleme=[str(e)])
    print(json.dumps(out,ensure_ascii=False,indent=2))
    raise SystemExit(2 if out["probleme"] else 0)
