"""Electric Wall TAI • audit privat • 22.12.2026 • Python 3.10+ fără pachete externe.
python -I -S -B TAI_Probe_2026-12-22.py
python -I -S -B TAI_Probe_2026-12-22.py CALE_COPIE_7e1891d
Modul simplu reproduce aritmetica. Modul cu argument verifică și fragmentele
inspectate din 7e1891d30e1267421ce7842c040f4adbc0cf86ce. Niciun modul TAI
nu este importat. Se folosesc date sintetice și SQLite în memorie. Fișierele
sunt numai citite. O versiune diferită este refuzată în mod deliberat.
OK înseamnă că diagnosticul se reproduce, nu că aplicația este corectată.
"""
import collections, hashlib, json, math, random, sqlite3, statistics, sys, textwrap
from decimal import Decimal
from pathlib import Path

PINS = {
 'pariuai/agent_executie.py':'12a18de7b3c85e86068604b8e0108f89370c8dffe3951fe2ac80a313aef0fc7f',
 'pariuai/astra_executie.py':'416f8419fdb2331fd45ca5c56c4ee70bc4e07355ccdce6649425411c3961b645',
 'pariuai/broker.py':'3cb633c00c45ee158d1a8aa5559b1c13010d55fa9b646e04061a100c0d00430d',
 'cercetare/rev2/grup500.py':'321080d1f5d9136127b30801dbbfedc7572e076e86d7b2d692380860bcb3de3c',
 'cercetare/rev2/infirmare_b_v2.py':'328a1478192c88effc4bc0d288163d960a3e57b71359ec39e1324743fbe9062f',
}
def verify(ok, label):
    if not ok:
        raise AssertionError(label)

def source(root, name, ranges):
    path = next(p for p in PINS if p.endswith('/'+name+'.py'))
    raw = (root/path).read_bytes().replace(b'\r\n',b'\n')
    verify(hashlib.sha256(raw).hexdigest() == PINS[path], 'Versiune diferită sau octeți modificați în '+path)
    lines = raw.decode('utf-8').split('\n')
    scope = dict(json=json, collections=collections, math=math, statistics=statistics,
                 random=random, Decimal=Decimal, ZI=86400000, vol=lambda e:0)
    for start,end in ranges:
        snippet = textwrap.dedent('\n'.join(lines[start-1:end]))
        exec(compile(snippet, path, 'exec'),scope)
    return scope

def percentile(values, result, count):
    if not count or len(set(values)) < 2:
        return None
    return 100 * (sum(v<result for v in values) + 0.5*values.count(result))/len(values)

def compare(root=None):
    if root:
        ag = source(root,'agent_executie',[(34,57),(321,371)])
        br = source(root,'broker',[(10,15),(231,233)])
        ast = source(root,'astra_executie',[(22,24),(94,112)])
        gr = source(root,'grup500',[(31,45)])
        h = source(root,'infirmare_b_v2',[(10,68)])
    print('Mod:', 'funcții inspectate la 7e1891d' if root else 'aritmetică independentă')
    for s in [1,-1]:
        a,b = 100.0,100.0+s*0.13
        m0,m1 = a-s*0.01,b+s*0.01
        q=10
        fee=0.0005
        net0=s*q*(b-a)-q*fee*(a+b)
        ai,bi = a+s*m0*0.0003, b-s*m1*0.0003
        net1=s*q*(bi-ai)-q*fee*(ai+bi)
        net2=1000*(s*(b/a-1)-0.0016)
        if root:
            con = sqlite3.connect(':memory:')
            con.executescript(ag['SCHEMA'])
            d=dict(id='T',symbol='SYN',sens=s,cantitate=q,pret_ref=m0,bid0=m0-.01,ask0=m0+.01,ts=0,final_ms=3600000)
            for t,m in [(1000,m0),(3600000,m1)]:
                con.execute("INSERT INTO exec_cotatii(symbol,ts,bid,ask,bid_size,ask_size) VALUES('SYN',?,?,?,?,?)",(t,m-.01,m+.01,100,100))
            verify(ag['_maturizeaza'](con,d,dict(stare='expirat',executii='[]')), 'maturizare')
            raw=con.execute("SELECT rezultat_usd FROM exec_rezultate WHERE alternativa='imediat'").fetchone()[0]
            con.close()
            pin=br['_fill'](m0,s,0.02/m0)
            pout=br['_fill'](m1,-s,0.02/m1)
            broker=float(q*(s*(pout-pin)-br['FEE_RATE']*(pin+pout)))
            astra=ast['net'](s,dict(stare='EXECUTAT',pret=a,t=1,funding_cunoscut=True,funding=0),
                             dict(stare='EXECUTAT',pret=b,t=3600))['net_usd']
            for x,y in [(raw,net0),(broker,net1),(astra,net2)]:
                verify(abs(x-y)<1e-6,'diferență față de calculul independent')
        verify(net0>0>net1 and net2<0,'semn divergent')
        print('LONG' if s==1 else 'SHORT',f'agent {net0:+.6f}, formulă PaperBroker {net1:+.6f}, Astra {net2:+.6f} USD')
    values=[0.0]*200
    old=100*sum(v<=0 for v in values)/len(values)
    if root:
        r=gr['selectie']([dict(est_vechi=-25,net=-1,R_C=-1,t_intrare=1000,sens=1) for _ in range(9)])
        verify(r['B_pastrate']==0 and r['aleator_200']['B_percentila']==old,'grup500')
    verify(old==100 and percentile(values,0,0) is None and percentile(values,0,5) is None,'egalități')
    verify(percentile([-1,0,0,1],0,2)==50,'rang mediu')
    print('9 refuzuri, 200 martori egali: percentila veche 100, propusă N/A.')
    events=[]
    scores=[]
    for day in range(12):
        win=day in (0,4,8)
        yes,no=(2.,1.8) if win else (-.1,-1.)
        scores.append((yes-no,2*yes))
        for sym in ['X','Y']:
            for acc,val in [(True,yes),(False,no)]:
                events.append(dict(simbol=sym,t_intrare=day*86400000+1000,net=val*10,risc_C=10,notional_C=1000,acc=acc))
    def trim(i):
        excluded=sorted(range(12),key=lambda d:-scores[d][i])[:3]
        return {k:x for k,x in enumerate(scores) if k not in excluded}
    rel=trim(0)
    cash=trim(1)
    totals=lambda t:[round(math.fsum(x[i] for x in t.values()),3) for i in [0,1]]
    verify(totals(rel)==[6.,10.8] and totals(cash)==[8.1,-1.8],'H10')
    if root:
        test=h['analiza'](events,lambda e:e['acc'],lambda e:.5)
        verify(test['verdict']=='merită confirmare prospectivă','verdict inițial H10')
        test['scenarii']['fara_top3_numerar']=h['rez'](cash)
        check=h['verdict'](test['scenarii'])
        verify(check['verdict'].startswith('avantaj absolut nedovedit'),'H10 după scenariu suplimentar')
    print('H10 față de numerar: +10,8 R după top relativ, -1,8 R după top absolut.')
    net=-24.06-499.54-314.77+73.11
    verify(round(net,2)==-765.26 and round(net+499.54,2)==-265.72,'descompunere istorică')
    print('Fără diferența de execuție, celelalte componente fixe: -265,72 USD.')
    print('OK — diagnostice reproduse. Nu s-au rulat motorul sau brokerul.')

if __name__=='__main__':
    compare(Path(sys.argv[1]) if len(sys.argv)>1 else None)
