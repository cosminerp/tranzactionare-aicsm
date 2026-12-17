"""Repară o singură dată copia locală a numerarului, strict cu simulatorul oprit.
Jurnalul rămâne numai în citire. Strict pentru diferențele auditate din decembrie 2026.
"""
import json, hashlib, os, sqlite3, math, collections, time
from pathlib import Path
from contextlib import closing

def cere(test,mesaj):
    if not test:raise ValueError(mesaj)

from decimal import Decimal
def audit(db,st):
    def q(sql):
        return db.execute(sql).fetchall()
    log=q("select id,tip,suma_usd,trade_id from jurnal_contabil where mod='simulare' order by id")
    rec=q("select ts,inregistrari,abatere from reconciliere where mod='simulare' order by rowid")
    cash=math.fsum(t[2] for t in log)
    delta=float(st['cash'])-cash
    cere(all(math.isfinite(x[2]) for x in log), "sumă invalidă")
    cere(len({k for k,_,_,_ in log})==len(log), "id jurnal repetat")
    inc=collections.defaultdict(list)
    fills=collections.defaultdict(list)
    for k,tip,v,tr in log:
        inc[tr,tip].append(v)
    for tr,f,s,n,p in q("select trade_id,faza,sens,cantitate,pret_executie from executii where mod='simulare' order by rowid"):
        fills[tr,f].append((s,n,p))
    trades=q("select id,side,size,entry,exit,exit_ts,symbol from trades where mode='simulare' order by id")
    checks=collections.defaultdict(list)
    def eq(k,g,a,b,tol=1e-7):
        if not math.isclose(a,b,abs_tol=tol,rel_tol=1e-10):checks[g].append((k,a,b))
    lipsa=[]
    for k,side,size,entry,exit,xt,sym in trades:
        s=1 if side=='long' else -1
        left=fills[k,'intrare']+fills[k,'adaugare']
        right=fills[k,'reducere']+fills[k,'iesire']
        if not left:
            lipsa.append(('intrare',k))
            left=[(s,size,entry)]
        if xt and not fills[k,'iesire']:
            lipsa.append(('iesire',k))
            right=right+[(-s,size,exit)]
        cere(all(v[0]==s for v in left) and all(v[0]==-s for v in right),'sens')
        eq(k,'intrare',entry,sum(n*p for _,n,p in left)/sum(n for _,n,p in left))
        if xt:eq(k,'iesire',exit,right[-1][2])
        eq(k,'comisioane_in',len(inc[k,'comision_intrare']),len(left))
        eq(k,'comisioane_out',len(inc[k,'comision_iesire']),len(right))
        eq(k,'fee_in',sum(inc[k,'comision_intrare']),-math.fsum(x*y*.0005 for _,x,y in left))
        eq(k,'fee_out',sum(inc[k,'comision_iesire']),-math.fsum(x*y*.0005 for _,x,y in right))
        eq(k,'pnl',sum(inc[k,'pnl_realizat']),math.fsum(s*x*(y-entry) for _,x,y in right))
        eq(k,'size',sum(x for _,x,_ in left)-sum(x for _,x,_ in right),0 if xt else size)
        if not xt:
            p=st['positions'][sym]
            eq(k,'open',p['trade_id'],k);eq(k,'open',p['size'],size);eq(k,'open',p['entry'],entry)
    h=q("select symbol,delta,price,pnl,fee from acoperire where mode='simulare' order by rowid")
    u=avg=total=0.
    cere(len(fills[None,'acoperire'])==len(h)==len(inc[None,'acoperire_comision']),'acoperire incompletă')
    for i,(sym,d,p,r,f) in enumerate(h):
        s,x,y=fills[None,'acoperire'][i]
        eq(i,'delta',s*x,d);eq(i,'hpx',y,p);eq(i,'hfee',inc[None,'acoperire_comision'][i],-abs(d)*p*.0005)
        new=u+d
        if abs(new)<1e-12:new=0.
        if u*d<0:
            gross=math.copysign(min(abs(d),abs(u)),u)*(p-avg)
            total+=gross
            eq(i,'gross_h',gross,r,.005001)
            if new*u<0:avg=p
        else:avg=(u*avg+d*p)/new if new else p
        u=new
    eq(None,'hedge',u,sum(p['units'] for p in st['acoperire'].values()))
    eq(None,'pnl_acoperire',sum(inc[None,'acoperire_pnl']),total)
    if u:eq(None,'baza_acoperire',avg,st['acoperire'][sym]['entry'])
    eq(None,'numar_deschis',sum(not t[5] for t in trades),len(st['positions']))
    cere(set(lipsa)=={(f,k) for k in range(1,6) for f in ('intrare','iesire')}|{('intrare',6),('iesire',214)}, "alte execuții lipsă")
    cere(inc[None,'capital_initial']==[10000.] and all(t[1] in ('capital_initial','pnl_realizat','finantare','comision_intrare','comision_iesire','acoperire_pnl','acoperire_finantare','acoperire_comision') for t in log), "sold inițial sau tip necunoscut")
    tids=set(t[0] for t in trades)
    cere(all((t[3] in tids if t[1] in ('pnl_realizat','finantare','comision_intrare','comision_iesire') else t[3] is None) for t in log), "rânduri fără corespondent")
    salturi=[]
    a=0
    for ts,n,d in rec:
        if abs(d-a)>1e-7:
            salturi.append([ts,n,d-a])
            a=d
    return dict(lipsa=lipsa,salturi=salturi,randuri=len(log),cash=cash,delta=delta,erori={k:(len(l),l[:3]) for k,l in checks.items()},trades=len(trades), total_hedge=len(h))

def verificat(a):
    cere(not a['erori'],'diferențe între execuții și registru')
    cere(len(a['salturi'])==3 and all(n==k and abs(v-d)<1e-8 for (_,n,v),(k,d) in zip(a['salturi'],[(3059,-1.0546748909),(8699,.0182992565),(10884,.0090900005)])), 'abatere neidentificată')
    cere(abs(sum(t[2] for t in a['salturi'])-a['delta'])<1e-7 and abs(a['delta']+1.02728563394)<1e-7,'numerar diferit')

def repara(folder,backup):
    from socket import create_connection
    try:
        with create_connection(('127.0.0.1',8765),timeout=8):raise ValueError('simulator activ')
    except ConnectionRefusedError:pass
    folder=Path(folder).resolve()
    cere((folder.parent/'SIMULARE_M31').is_file(),'doar simulare')
    fn=folder/'simulare.json'
    vechi=fn.read_bytes()
    st=json.loads(vechi)
    cere((backup/fn.name).read_bytes()==vechi,'copia de revenire diferă')
    with closing(sqlite3.connect((folder/'memorie.db').as_uri()+'?mode=ro',uri=True)) as db:
        db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN")
        a=audit(db,st)
        if abs(a['delta'])<1e-7:return 'deja reconciliat'
        verificat(a)
        # Reconstituim soldul din toate valorile, fără rotunjire intermediară.
        nou=sum((Decimal(str(x[0])) for x in db.execute("select suma_usd from jurnal_contabil where mod='simulare' order by id")),Decimal(0))
        cere(abs(float(nou)-a['cash'])<1e-7,'total')
        st['cash']=str(nou)
        payload=json.dumps(st,ensure_ascii=False).encode()
        a.update(vechi=hashlib.sha256(vechi).hexdigest(),nou=hashlib.sha256(payload).hexdigest(),ora=time.time(),numerar_vechi=json.loads(vechi)['cash'],numerar_nou=str(nou))
        with (backup/'reconciliere.json').open('x',encoding='utf8') as f:json.dump(a,f,indent=2)
        tmp=fn.with_suffix('.m32-numerar')
        with tmp.open('xb') as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        cere(fn.read_bytes()==vechi,'stare schimbată')
        os.replace(tmp,fn)
        b=audit(db,json.loads(fn.read_bytes()))
        cere(abs(b['delta'])<1e-7 and not b['erori'],'verificare refuzată')
        return b['delta']
