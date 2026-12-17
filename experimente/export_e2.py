"""Export unilateral prin listă explicită de coloane, fără importuri din aplicația instalată."""
import os,sqlite3,sys,re,hashlib,hmac,time,json,math,datetime as dt
from pathlib import Path
from contextlib import closing
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"rapoarte"/"E2"
H=3600000
PLAN=json.loads((ROOT/"experimente/e2_plan.json").read_text(encoding="utf-8"))
CAP=int(dt.datetime.fromisoformat(PLAN["limita"]).timestamp()*1000)
SRC=Path("D:/AITrading/date/memorie.db")
START=CAP-185*24*H
tipuri=("comision_intrare","comision_iesire","pnl_realizat","finantare")


def exporta():
    if not (SRC.parent.parent/"SIMULARE_M31").is_file() or not SRC.is_file():
        raise ValueError("Lipsește reperul simulării")
    OUT.mkdir(exist_ok=True,parents=True)
    job=OUT/"istoric_anonim.sqlite"
    tmp=OUT/"in_curs.sqlite"
    if job.exists() or tmp.exists():
        raise FileExistsError("Export deja inițiat. Păstrează proba originală.")
    secret=os.urandom(32)
    def anon(k):
        return hmac.digest(secret,str(k).encode(),"sha256")[:12].hex()
    def valid(s):
        return bool(re.fullmatch(r"[A-Z0-9._-]{1,28}/USD:USD",s or ""))
    with closing(sqlite3.connect(SRC.as_uri()+"?mode=ro",uri=True,timeout=2)) as c, closing(sqlite3.connect(tmp)) as d:
        c.execute("PRAGMA query_only=ON")
        c.execute("PRAGMA trusted_schema=OFF")
        c.execute("PRAGMA cache_size=-6000")
        c.execute("PRAGMA temp_store=MEMORY")
        d.executescript("""
        CREATE TABLE piata(simbol TEXT, ora INTEGER, inchidere REAL, bid REAL, ask REAL, rata REAL, PRIMARY KEY(simbol,ora)) WITHOUT ROWID;
        CREATE TABLE episoade(cod TEXT PRIMARY KEY,simbol TEXT,sens INTEGER,intrare INTEGER,iesire INTEGER,cohorta TEXT,
                             comision_intrare REAL,comision_iesire REAL,realizat REAL,finantare REAL,cost_executie REAL,
                             notional REAL,net REAL,stare TEXT,ultim INTEGER,calitate TEXT);
        CREATE TABLE proba(simbol TEXT,ora INTEGER,emis REAL,sens INTEGER,sus REAL,jos REAL,brut REAL,stare TEXT,
                           PRIMARY KEY(simbol,ora)) WITHOUT ROWID;
        """)
        capturat=int(time.time()*1000)
        c.execute("BEGIN")
        c.row_factory=sqlite3.Row
        rows=c.execute("""SELECT id,symbol,CASE upper(side) WHEN 'LONG' THEN 1 WHEN 'SHORT' THEN -1 ELSE 0 END AS sens,
            entry_ts,exit_ts,CASE WHEN why LIKE '%[avantaj]%' THEN 'avantaj' WHEN why LIKE '%[explorare]%' THEN 'explorare'
            WHEN why LIKE '%impus%' THEN 'impus' WHEN why LIKE '%[învățare]%' THEN 'exercitiu' ELSE 'neatribuit' END AS cohorta
            FROM trades WHERE mode='simulare' AND entry_ts<=? ORDER BY entry_ts,id""",(capturat,)).fetchall()
        def agrega(sql):
            return {r[0]:r for r in c.execute(sql,(capturat,))}
        contabil=agrega("""SELECT j.trade_id,SUM(j.tip='comision_intrare') ni,SUM(j.tip='comision_iesire') ne,
            SUM(j.tip='pnl_realizat') np,SUM(j.tip='finantare') nf,
            SUM(CASE WHEN j.tip='comision_intrare' THEN j.suma_usd ELSE 0 END) ci,
            SUM(CASE WHEN j.tip='comision_iesire' THEN j.suma_usd ELSE 0 END) ce,
            SUM(CASE WHEN j.tip='pnl_realizat' THEN j.suma_usd ELSE 0 END) pnl,
            SUM(CASE WHEN j.tip='finantare' THEN j.suma_usd ELSE 0 END) fin,
            SUM(j.simbol IS NOT t.symbol OR typeof(j.suma_usd) NOT IN ('real','integer')) erori,
            MAX(j.ts) ultim FROM jurnal_contabil j JOIN trades t ON j.trade_id=t.id AND j.mod=t.mode
            WHERE t.mode='simulare' AND j.ts<=? AND j.tip IN ('comision_intrare','comision_iesire','pnl_realizat','finantare')
            GROUP BY j.trade_id""")
        fills=agrega("""SELECT e.trade_id,SUM(e.faza IN ('intrare','adaugare')) ni,SUM(e.faza IN ('iesire','reducere')) ne,
            SUM(e.faza='iesire') finale,SUM(e.cost_usd) cost,
            SUM(CASE WHEN e.faza IN ('intrare','adaugare') THEN abs(e.pret_executie*e.cantitate) ELSE 0 END) nom,
            SUM(e.sursa_mijloc!='cotatie' OR e.cost_usd IS NULL OR e.simbol IS NOT t.symbol) proxy,
            SUM(CASE WHEN e.faza IN ('intrare','adaugare') THEN e.cantitate ELSE -e.cantitate END) ramas,
            SUM(e.cantitate) total FROM executii e JOIN trades t ON e.trade_id=t.id AND e.mod=t.mode
            WHERE e.mod='simulare' AND e.ts<=? AND e.faza IN ('intrare','adaugare','iesire','reducere') GROUP BY e.trade_id""")
        for t in rows:
            if not valid(t["symbol"]):
                raise ValueError("instrument din afara listei permise")
            j=contabil.get(t["id"])
            e=fills.get(t["id"])
            complet=bool(t["sens"] and j and j["ni"] and j["np"] and j["np"]==j["ne"] and not j["erori"])
            detaliat=bool(complet and e and e["finale"]==1 and e["ni"]==j["ni"] and e["ne"]==j["ne"]
                        and abs(e["ramas"])<=1e-8*max(1,e["total"]) and e["nom"]>0)
            stare=("deschis" if not t["exit_ts"] or t["exit_ts"]>capturat else "incomplet" if not complet else
                   "finantare_neconfirmata" if not j["nf"] else "executii_neconfirmate" if not detaliat else "decontat")
            val=[j[k] for k in ("ci","ce","pnl","fin")] if j else [None]*4
            if j and not j["nf"]:val[-1]=None
            net=math.fsum(val) if stare=="decontat" else None
            d.execute("INSERT INTO episoade VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (anon(t["id"]),t["symbol"],t["sens"],t["entry_ts"],t["exit_ts"],t["cohorta"],*val,
                       e["cost"] if detaliat else None,e["nom"] if detaliat else None,net,stare,j["ultim"] if j else None,
                       "bid_ask" if detaliat and not e["proxy"] else "referinta_sau_lipsa"))
        c.rollback()
        # Citiri scurte pe simbol. Nu se ține o tranzacție SQLite în timpul compresiei ori antrenării.
        univers=sorted(s for s, in c.execute("SELECT DISTINCT symbol FROM spread_istoric") if valid(s))
        for s in univers:
            c.execute("BEGIN")
            x={}
            for table,cols,offset,lim in (("candles","c",0,START),("spread_istoric","bid,ask",1,CAP-72*24*H),("funding","rate",3,CAP-72*24*H)):
                for t,*v in c.execute(f"SELECT ts,{cols} FROM {table} WHERE symbol=? AND ts>=? AND ts<? ORDER BY ts",(s,lim,CAP)):
                    if t%H:continue
                    a=x.setdefault(t,[None]*4)
                    a[offset:offset+len(v)]=[float(z) if z is not None and math.isfinite(float(z)) else None for z in v]
            c.rollback()
            d.executemany("INSERT INTO piata VALUES(?,?,?,?,?,?)",((s,t,*v) for t,v in sorted(x.items())))
            time.sleep(.007)
        with closing(sqlite3.connect((SRC.parent/"analogii_m31.db").as_uri()+"?mode=ro",uri=True,timeout=2)) as p:
            p.execute("PRAGMA query_only=ON")
            p.execute("PRAGMA trusted_schema=OFF")
            d.executemany("INSERT INTO proba VALUES(?,?,?,?,?,?,?,?)",
                (r for r in p.execute("SELECT id,ora,emis,sens,sus,jos,brut,stare FROM proba_6h WHERE emis<=?",(capturat/1000,))
                 if re.fullmatch("PF_[A-Z0-9]+USD",r[0]) and r[-1] in ("inchis","ratat","deschis","programat")))
        d.commit()
        assert d.execute("PRAGMA integrity_check").fetchone()==("ok",)
        meta=dict(data_export_utc=dt.datetime.fromtimestamp(capturat/1000,dt.timezone.utc).isoformat(),
                  politica=PLAN["id"],sursa="Kraken Futures, istoric public local și tranzacții simulate",fus="UTC",
                  simboluri=len(univers),campuri="Simboluri publice, valori de piață și fluxuri agregate USD. Fără cheie de legătură exportată.",
                  evenimente=d.execute("select stare,count(*) from episoade group by 1").fetchall(),
                  sensuri=d.execute("select sens,count(*) from episoade group by 1").fetchall(),
                  proba=d.execute("select stare,count(*) from proba group by 1").fetchall(),
                  piata=d.execute("select count(*),count(inchidere),count(bid),count(rata),min(ora),max(ora) from piata").fetchone(),
                  ultima_decontare_ms=d.execute("select max(ultim) from episoade where stare='decontat'").fetchone()[0],
                  sha_plan=hashlib.sha256((ROOT/"experimente/e2_plan.json").read_bytes()).hexdigest())
    tmp.replace(job)
    with job.open("rb") as f:meta["sha256"]=hashlib.file_digest(f,"sha256").hexdigest()
    (OUT/"manifest_export.json").write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding="utf-8")
    print(meta)


if __name__=="__main__":
    exporta()
