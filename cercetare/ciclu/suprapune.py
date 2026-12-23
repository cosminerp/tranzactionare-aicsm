"""Diagnostic retrospectiv, strict local. Python 3.10+. Nu importă TAI.
python -I -B suprapune.py --test
python -I -B suprapune.py instantaneu.db episoade.json MOMENT_UTC_MS
Vezi Mandat.txt pentru contractul datelor. În ieșire nu apar ID-uri, sume sau simboluri.
"""
import json,sys,math,sqlite3,statistics
from pathlib import Path
from collections import Counter,defaultdict
H=3600000
def valid(x):
 return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
def vr(db,s,t,entry):
 if t+H>entry:return 'necunoscut'
 data=db.execute('SELECT ts,v FROM candles WHERE symbol=? AND ts BETWEEN ? AND ? ORDER BY ts',(s,t-20*H,t)).fetchall()
 if len(data)!=21 or any(ts!=t-(20-i)*H or not valid(v) or v<0 for i,(ts,v) in enumerate(data)):return 'necunoscut'
 tot=sum(v for _,v in data[:-1])
 if tot<=0:return 'necunoscut'
 return '>=1.5' if 20*data[-1][1]>=1.5*tot else '<1.5'
def group(rows):
 stats=[x[0] for x in rows]
 return dict(n=len(rows),zile_iesire_UTC=len(set(x[2] for x in rows)),net_mediu_pb=round(statistics.mean(stats),4),
             pct_net_pozitiv=round(100*sum(v>0 for v in stats)/len(stats),2),
             medie_R_individual=round(statistics.mean(x[1] for x in rows),5))
def audit(db,ep,t):
 # Atribuim numai date verificate pe ID, simbol, sens și oră. Păstrăm n-urile lipsă.
 db.execute('pragma query_only=ON');db.execute('pragma trusted_schema=OFF')
 ids=Counter(x['id'] for x in ep);cnt=Counter();groups=defaultdict(list)
 for e in ep:
  if ids[e['id']]!=1:cnt['id_neunic']+=1;continue
  if e['eligibil_lectie']!=1 or not valid(e['pb_C']) or not valid(e['R_C']):cnt['neeligibil_sau_fara_unitati']+=1;continue
  s,d,en,ex=e['simbol'],e['sens'],e['t_intrare'],e['t_iesire']
  if d not in (-1,1) or not 0<en<ex<=t:cnt['cronologie_sau_sens_invalid']+=1;continue
  it=db.execute('select cheie,simbol,sens,bara_ts,versiune from m15_intentii where trade_id=?',(e['id'],)).fetchall()
  if len(it)!=1 or tuple(it[0][1:3])!=(s,d) or not valid(it[0][3]):cnt['fara_intentie_unica_valida']+=1;continue
  key,_,_,b,vers=it[0]
  if b+H>en:cnt['bara_neinchisa']+=1;continue
  v=vr(db,s,b,en)
  # Spread în fracție, măsurat la selecție și persistat după încercarea de deschidere. Nu e spread la ieșire.
  m=db.execute('select spread_intrare from m23_enet where cheie=? and trade_id=? and simbol=? and sens=?',(key,e['id'],s,d)).fetchall()
  f=m[0][0] if len(m)==1 else None
  sp='necunoscut' if not valid(f) or not 0<=f<1 else '<=5' if f<=.0005 else '5..15' if f<=.0015 else '>15'
  m=db.execute('select ts_decizie,sens_folosit from m43_legatura where cheie=? and trade_id=? and simbol=? and bara_ts=?',(key,e['id'],s,b)).fetchall()
  side='necunoscut';sign='necunoscut'
  if len(m)==1 and m[0][1]==d and valid(m[0][0]) and b+H<=m[0][0]<=en:
   p=db.execute('select e_long_pb,e_short_pb from m19_decizii where simbol=? and bara_ts=? and ts=?',(s,b,m[0][0])).fetchall()
   if len(p)==1 and all(map(valid,p[0])):
    a,z=p[0];side='egalitate' if a==z else 'acord' if (a-z)*d>0 else 'opus'
    score=a if d==1 else z
    sign='pozitiv' if score>0 else 'negativ' if score<0 else 'zero'
  cnt['incluse']+=1
  if side=='necunoscut':cnt['fara_legatura_exacta']+=1
  if sp=='necunoscut':cnt['spread_lipsa']+=1
  if v=='necunoscut':cnt['volum_lipsa']+=1
  # Execuții alese, nu refuzuri. Fără simboluri în rezultat. Nicio diferență nu identifică singură un efect cauzal.
  for k in ['24h','72h','14z','toate']:
   if k!='toate' and ex<=t-{'24h':24,'72h':72,'14z':336}[k]*H:continue
   for label in ('toate','sens','m19','scor','volum','spread','intersectie'):
    parts=dict(toate=(),sens=(d,),m19=(side,),scor=(sign,),volum=(v,),spread=(sp,),intersectie=(d,side,sign,v,sp))[label]
    groups[(k,e['clasa'],vers,label,*parts)].append((e['pb_C'],e['R_C'],ex//(24*H)))
 return dict(taietura_ms=t,randuri=len(ep),acoperire=dict(cnt),campuri_intersectie=['fereastra','clasa','versiune','tip','sens','max_M19_vs_folosit','scor_folosit','VR','spread_pb'],
             grupe=[dict(cheie=list(k),**group(v)) for k,v in groups.items()])
def test():
 c=sqlite3.connect(':memory:')
 c.executescript('''create table candles(symbol,ts,v);
 create table m15_intentii(cheie,simbol,sens,bara_ts,versiune,trade_id);
 create table m23_enet(cheie,trade_id,simbol,sens,spread_intrare);
 create table m43_legatura(cheie,trade_id,simbol,bara_ts,ts_decizie,sens_folosit);
 create table m19_decizii(simbol,bara_ts,ts,e_long_pb,e_short_pb);''')
 eps=[];t=1000*H
 for i in range(6):
  b=(900+5*i)*H;s=str(i);en=b+H+500
  c.executemany('insert into candles values(?,?,?)',[(s,b-(20-j)*H,None if i==1 and j==0 else 0 if i==2 and j==0 else 150 if j==20 else 100) for j in range(21)])
  c.execute('insert into m15_intentii values(?,?,1,?,"test",?)',(s,s,b,i))
  c.execute('insert into m23_enet values(?,?,?,1,?)',(s,i,s,[.0005,.0015,.002,None,.0001,.001][i]))
  c.execute('insert into m43_legatura values(?,?,?,?,?,1)',(s,i,s,b,en+1 if i==3 else en-1))
  c.execute('insert into m19_decizii values(?,?,?,?,?)',(s,b,en-1,[1,-1,0,2,1,1][i],0))
  eps.append(dict(id=i,simbol=s,sens=1,clasa='test',eligibil_lectie=i!=4,pb_C=i-1,R_C=.01*(i-1),t_intrare=en,t_iesire=t+1 if i==5 else en+6*H))
 a=audit(c,eps,t);c.close()
 r=[g for g in a['grupe'] if g['cheie'][0]=='toate' and g['cheie'][3]=='intersectie']
 expected=[['acord','pozitiv','>=1.5','<=5'],['opus','negativ','necunoscut','5..15'],['egalitate','zero','>=1.5','>15'],['necunoscut','necunoscut','>=1.5','necunoscut']]
 if [g['cheie'][5:] for g in r]!=expected or a['acoperire']['incluse']!=4 or any(g['cheie'][0]=='24h' for g in a['grupe']):raise AssertionError(a)
 print('OK. Șase episoade sintetice. Patru incluse. Unul neeligibil și unul viitor excluse. NULL distinct de 0, limite 5/15 pb, sens opus, egalitate și legătură viitoare verificate.')
if __name__=='__main__':
 if sys.argv[1:]==['--test']:test()
 elif len(sys.argv)==4:
  p=Path(sys.argv[1]).resolve(strict=True)
  if any(Path(str(p)+s).exists() for s in ['-shm','-wal','-journal']):raise SystemExit('Folosește un instantaneu offline consolidat, fără fișiere laterale.')
  c=sqlite3.connect(p.as_uri()+'?mode=ro&immutable=1',uri=True)
  try:print(json.dumps(audit(c,json.loads(Path(sys.argv[2]).read_text(encoding='utf-8-sig')),int(sys.argv[3])),ensure_ascii=False,indent=2))
  finally:c.close()
 else:raise SystemExit(__doc__)
