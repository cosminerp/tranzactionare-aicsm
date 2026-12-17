"""Calibrare pe sens a rezultatului net al poziției, fără modificarea ordinelor."""
import math
from collections import defaultdict
from statistics import mean

H=3600000
MIN_ORE=8
FEREASTRA=72
# Protocol fix. Raportul brut al erorilor extreme nu poate dicta următoarea decizie.
def corectie(blocuri, ora):
    erori=[sum(v)/len(v) for h,v in blocuri.items() if ora-FEREASTRA<=h<=ora-7 and v]
    if len(erori)<MIN_ORE:return None,len(erori)
    return min(0.,max(-50.,math.fsum(erori)/(len(erori)+12))),len(erori)

def masoara(rows, acum):
    """Intrare, disponibilitate rezultat, estimare pb, net USD, valoare intrare USD.
    La ora h, ultima cohortă permisă este h-7. O singură pondere pe oră UTC.
    Un rezultat publicat ulterior nu este folosit la intrări anterioare."""
    lot=[]
    for tin,valid,pb,net,val in rows:
        if not all(v is not None and math.isfinite(v) for v in (tin,valid,pb,net,val)):continue
        if not 0<tin<=valid<acum or val<=0:continue
        real=net*10000/val
        if not math.isfinite(real):continue
        lot.append((int(tin)//H,int(valid),pb,real,net,val))
    lot.sort()
    viitor=sorted(lot,key=lambda r:r[1])
    i=0
    ist=defaultdict(list)
    def intra(ora):
        nonlocal i
        while i<len(viitor) and viitor[i][1]<ora*H:
            h,_,pb,real,_,_=viitor[i]
            ist[h].append(max(-200.,min(200.,real-pb)))
            i+=1
    evaluari=[]
    ora_veche=None
    for ora,valid,pb,real,net,val in lot:
        if ora!=ora_veche:
            intra(ora)
            delta,n=corectie(ist,ora)
            ora_veche=ora
        if delta is not None:
            evaluari.append((abs(real-pb),abs(real-(pb+delta)),pb+delta>0,net,ora))
    intra(acum//H)
    delta,n=corectie(ist,acum//H)
    a=mean(t[0] for t in evaluari) if evaluari else None
    b=mean(t[1] for t in evaluari) if evaluari else None
    return dict(cazuri=len(lot),ore=n,corectie_pb=delta,examene=len(evaluari),
                ore_test=len({t[4] for t in evaluari}),eroare_pb=a,ajustat_pb=b,
                net=math.fsum(t[4] for t in lot),prognozat=math.fsum(t[2]*t[5]/10000 for t in lot),
                pastrate=sum(t[2] for t in evaluari),
                castiguri_omise=sum(not t[2] and t[3]>0 for t in evaluari),
                pierderi_evitate=sum(not t[2] and t[3]<0 for t in evaluari),
                net_test=math.fsum(t[3] for t in evaluari),
                net_pas=math.fsum(t[3] for t in evaluari if t[2]))

def din_registru(db,acum):
    # Nu acceptăm etichete inserate retroactiv după intrarea inițială.
    # Limită de 60 s pentru salvarea estimării de intrare și plafon de 30 zile în raport.
    sql="""WITH et AS (
    SELECT trade_id,MAX(ts) publicat,SUM(suma_usd) net, -SUM(CASE WHEN tip='comision_intrare' THEN suma_usd ELSE 0 END) taxa,
           SUM(tip='comision_intrare') i,SUM(tip='comision_iesire') u,SUM(tip='pnl_realizat') p
    FROM jurnal_contabil WHERE mod='simulare' AND trade_id IS NOT NULL AND tip IN
    ('comision_intrare','comision_iesire','pnl_realizat','finantare') GROUP BY trade_id),
    lot AS (SELECT trade_id,SUM(ABS(cantitate*pret_executie)) val FROM executii
    WHERE mod='simulare' AND faza IN ('intrare','adaugare') GROUP BY trade_id)
    SELECT t.side,t.entry_ts,MAX(t.exit_ts,et.publicat),x.e_net,et.net,lot.val
    FROM trades t JOIN et ON et.trade_id=t.id JOIN lot ON lot.trade_id=t.id JOIN m23_enet x ON x.trade_id=t.id
    WHERE t.mode='simulare' AND t.exit_ts IS NOT NULL AND t.entry_ts>=? AND x.tip='avantaj'
    AND x.sens=CASE WHEN t.side='short' THEN -1 ELSE 1 END AND x.ts BETWEEN t.entry_ts-60000 AND t.entry_ts+60000
    AND x.ts<t.exit_ts AND et.i=1 AND et.u=et.p AND et.u>0 AND et.taxa>0
    GROUP BY t.id HAVING COUNT(*)=1"""
    lot=list(db.execute(sql,(acum-30*24*H,)))
    return {s:masoara([r[1:] for r in lot if r[0]==s],acum) for s in ('short','long')}
