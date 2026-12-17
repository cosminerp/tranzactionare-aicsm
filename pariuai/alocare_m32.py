"""M32-E2.8. Măsurători contabile și alocare numai pentru simularea locală."""
import math
import sqlite3
import statistics
import time
from collections import defaultdict
from contextlib import closing
from pathlib import Path

EDITIE = "M32-E2.8"
ZI = 86_400_000


def marja(net_pb, spread, credit_pb=0.):
    """E_net include deja costul de bază. Retragem creditul nesigur și stresăm doar suplimentul."""
    valori = (net_pb, spread, credit_pb)
    if any(v is None or not math.isfinite(v) for v in valori) or spread < 0:
        return None
    return net_pb - max(0., credit_pb) - 0.25 * (16. + spread * 10000)


def factor(avantaj, cost, locuri, validat):
    """Cel mult 3× baza, niciodată multiplicarea levierului sau a bugetului total."""
    if not validat or locuri < 1 or not (math.isfinite(avantaj) and math.isfinite(cost) and avantaj > 0 and cost > 0):
        return 1.
    return min(3., max(1., math.sqrt(100 / locuri)), 1. + avantaj / cost)


def dovada(rows, acum, reconciliat):
    # Blocuri zilnice UTC închise. Intrările corelate din aceeași zi nu sunt voturi independente.
    zile = defaultdict(list)
    azi = int(acum) // ZI
    for ts, net, risc in rows:
        if azi - 30 <= int(ts) // ZI < azi and risc > 0 and math.isfinite(risc) and math.isfinite(net):
            zile[int(ts)//ZI].append(net/risc)
    medii = [statistics.mean(zile[z]) for z in sorted(zile)]
    n = sum(map(len, zile.values()))
    limita = None
    if len(medii) >= 2:
        limita = statistics.mean(medii) - 2*statistics.stdev(medii)/math.sqrt(len(medii))
    ok = bool(reconciliat and n >= 100 and len(medii) >= 14 and limita > 0 and min(medii[-3:]) > 0)
    return dict(n=n, zile=len(medii), limita_R=limita, reconciliat=bool(reconciliat), validat=ok)


def citire(cale):
    return sqlite3.connect(Path(cale).resolve().as_uri() + "?mode=ro", uri=True, timeout=.35)


JURNAL = """SELECT trade_id, SUM(suma_usd),
 SUM(CASE WHEN tip LIKE 'comision_%' THEN suma_usd ELSE 0 END),
 SUM(CASE WHEN tip='finantare' THEN suma_usd ELSE 0 END),
 SUM(tip='comision_intrare'),SUM(tip='comision_iesire'),SUM(tip='pnl_realizat')
 FROM jurnal_contabil WHERE mod='simulare' AND trade_id IS NOT NULL
 AND tip IN ('comision_intrare','comision_iesire','pnl_realizat','finantare')
 GROUP BY trade_id"""


def probe(cale, acum):
    with closing(citire(cale)) as db:
        db.execute("BEGIN")
        rec = db.execute("SELECT ts,ok,abatere FROM reconciliere WHERE mod='simulare' ORDER BY ts DESC LIMIT 1").fetchone()
        ok = rec and rec[1] and abs(rec[2]) <= .01 and 0 <= acum-rec[0] <= 2*3600000
        # Fără suplimentări, închideri parțiale, tranzacții încă active sau alte sisteme.
        # Testul de creștere folosește numai costuri măsurate la ambele execuții.
        bilant = list(db.execute(JURNAL))
        j = {k:(net,com,fin) for k,net,com,fin,i,u,p in bilant if i == u == p == 1}
        impact = dict(db.execute("""SELECT trade_id,SUM(MAX(cost_usd,0)) FROM executii
            WHERE mod='simulare' AND trade_id IS NOT NULL AND faza IN ('intrare','iesire')
            GROUP BY trade_id HAVING COUNT(*)=2 AND SUM(faza='intrare')=1
            AND COUNT(cost_usd)=2 AND SUM(sursa_mijloc='cotatie')=2"""))
        # Nicio majorare pe baza unei finanțări favorabile ocazionale.
        stres = {k:net-max(0.,fin)-.25*(abs(com)+impact[k]) for k,(net,com,fin) in j.items() if k in impact}
        date = list(db.execute("""SELECT t.id,t.exit_ts,i.risc_usd,i.sens FROM trades t
            JOIN m15_intentii i ON i.trade_id=t.id AND i.stare='executat' AND i.tip='avantaj'
            WHERE t.mode='simulare' AND t.exit_ts BETWEEN ? AND ? AND i.risc_usd>0
            AND ABS(i.cantitate-t.size)<1e-9 GROUP BY t.id HAVING COUNT(*)=1""", (acum-31*ZI,acum)))
        rez = {sens:dovada([(ts,stres[k],r) for k,ts,r,s in date if s==sens and k in stres],acum,ok)
                for sens in (-1,1)}
        from .levier_m32 import presiune
        total = {k:net for k,net,_,_,i,u,p in bilant if i and u and u==p}
        inchise = db.execute("""SELECT id,exit_ts,side,reason LIKE 'stop-loss%' FROM trades
            WHERE mode='simulare' AND exit_ts BETWEEN ? AND ?""",(acum-21600000,acum)).fetchall()
        for sens,nume in ((-1,'short'),(1,'long')):
            rez[sens]['recent']=presiune([(t,total[k],stop) for k,t,s,stop in inchise if s==nume and k in total],acum)
        return rez


def inchideri(db):
    cur = db.execute("""SELECT id,symbol,side,entry,exit,leverage,exit_ts,reason,ABS(size*entry)
        FROM trades WHERE mode='simulare' AND exit_ts IS NOT NULL ORDER BY exit_ts DESC,id DESC LIMIT 30""")
    lista = [dict(zip(("id","symbol","side","entry","exit","leverage","exit_ts","reason","ultimul_lot"), x)) for x in cur]
    if not lista:
        return []
    ids = tuple(t["id"] for t in lista)
    locuri = ",".join("?" for _ in ids)
    sql = JURNAL.replace("GROUP BY trade_id", "AND trade_id IN ("+locuri+") GROUP BY trade_id")
    j = {k:(net,com,fin,i,u,p) for k,net,com,fin,i,u,p in db.execute(sql,ids)}
    executii = dict(db.execute("""SELECT trade_id,SUM(ABS(cantitate*pret_executie)) FROM executii
        WHERE mod='simulare' AND faza IN ('intrare','adaugare') AND trade_id IN ("""
        +locuri+") GROUP BY trade_id",ids))
    for t in lista:
        net,com,fin,i,u,p = j.get(t["id"], (None,None,None,0,0,0))
        complet = bool(i and u and p and u==p and net is not None)
        t.update(pnl=net if complet else None, comisioane=com, finantare=fin,
                 notional=executii.get(t["id"]), complet=complet, partiale=max(0,u-1))
    return lista


def portofoliu(e):
    if e.s.get("mod")!="simulare" or e.broker is not e.paper:
        raise ValueError("Disponibil numai în simulare")
    b=e.paper
    prices=dict(e.prices)
    poz=[]
    for simbol, p in list(b.positions.items()):
        p=dict(p)
        px=prices.get(simbol)
        poz.append(dict(simbol=simbol, directie="LONG" if p["side"]>0 else "SHORT",
                        intrare=p["entry"], pret=px, stop=p["stop"], levier=p["leverage"], motiv=p["why"],
                        plan=p.get("levier_m32"),
                        notional=abs(p["size"]*p["entry"]), risc=p.get("risk_usd"),
                        pnl=p["side"]*p["size"]*(px-p["entry"]) if px else None))
    with closing(citire(e.store.path)) as db:
        db.execute("BEGIN")
        inc=inchideri(db)
        nr=db.execute("SELECT COUNT(*) FROM trades WHERE mode='simulare' AND exit_ts IS NOT NULL").fetchone()[0]
        rec=db.execute("SELECT abatere FROM reconciliere WHERE mod='simulare' ORDER BY ts DESC LIMIT 1").fetchone()
    cap=b.equity(prices) if prices else None
    total=sum(x["notional"] for x in poz)
    nets=[v["pnl"] for v in inc if v["complet"]]
    distributie={str(v):sum(1 for p in poz if p["levier"]==v) for v in sorted({p["levier"] for p in poz})}
    garantie=sum(p["notional"]/max(1,p["levier"]) for p in poz)
    return dict(calibrare=getattr(e,"_calibrare_m32",None),leviere=distributie,garantie=garantie,adaptive=sum(1 for p in poz if p.get("plan")),
                editie=EDITIE, ts=time.time(), setari={"mod":"simulare"}, capital=cap,
                inceput_zi=e.state.get("capital_inceput_zi"), ultima_bara=e.last_bar_ts, statistici={"nr":nr},
                pozitii=poz,tranzactii=inc,notional=total,levier_intrari=total/cap if cap and cap>0 else None,
                valoare_1pct=total*.01, net=sum(nets) if nets else None, confirmate=len(nets),
                abatere=rec[0] if rec else None,alocare=getattr(e,"alocare_m32",{}))


def actualizeaza(e):
    """Un singur cititor de fundal pentru toate filele. Nicio agregare în firul de decizie."""
    urmator = 0.
    while not e._stop.is_set():
        try:
            raport = portofoliu(e)
            e._raport_m32 = raport
            if time.monotonic() >= urmator:
                date = probe(e.store.path, int(time.time()*1000))
                e._dovezi_m32 = (time.monotonic(), date)
                urmator = time.monotonic()+60
                # Măsurarea rămâne independentă de semnal și de ordine.
                try:
                    from .calibrare_m32 import din_registru
                    with closing(citire(e.store.path)) as db:
                        acum=int(time.time()*1000)
                        e._calibrare_m32=dict(ts=acum/1000,**din_registru(db,acum))
                except Exception as exc:
                    e._calibrare_m32=dict(eroare=type(exc).__name__)
            e._eroare_raport_m32 = None
        except Exception as exc:
            e._eroare_raport_m32 = type(exc).__name__
        e._stop.wait(4)


def ultimele_probe(e):
    t, dovezi = getattr(e, "_dovezi_m32", (0., {}))
    v = getattr(e,"_raport_m32",{}) or {}
    if (time.monotonic()-t > 120 or time.time()-v.get("ts",0)>30 or v.get("abatere") is None
            or abs(v["abatere"])>.01 or getattr(e,"_eroare_raport_m32",None)):
        return {}
    return dovezi
