"""[Adaptat pe API-ul corectat: comparatie_minute, marime_ai.exemple; scenariile identice] Probe reproductibile pentru Electric Wall TAI. Folosește doar SQLite temporar și intrări sintetice.
Comandă din rădăcina copiei de test a proiectului: python probe_tai.py [--benchmark]
Se așteaptă Python 3.11+ și dependențele proiectului deja instalate. Niciun apel către broker.
"""
from pathlib import Path
import tempfile, sqlite3, os, sys, json, time, zlib, statistics, gc
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace as NS
from unittest.mock import patch
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[key]='1'
sys.path.insert(0,str(Path.cwd()))
tmp = tempfile.TemporaryDirectory()
root = Path(tmp.name)
os.environ.update(PARIUAI_DATA=str(root/'date'),AITRADING_LUCRU=str(root/'lucru'))
import numpy as np
from pariuai import generatii_m26 as G, observator_m26 as O, model_m26 as M, marime_ai as R
T=1796083200 // 86400 * 86400
def raport(test,**x):
    print(json.dumps(dict(proba=test,**x),ensure_ascii=False),flush=True)

def risc():
    base=root/'risc'
    base.mkdir()
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('create table trades(mode text, exit_ts integer, size real, entry real, stop real, pnl real)')
        db.executemany("insert into trades values('simulare',?,1,100,99,?)", [((T-3600-i)*1000,1.0 if i%4 else -0.5) for i in range(120)])
        eng=NS(s={'mod':'simulare'},broker=NS(equity=lambda _:eq[0]),prices={},store=NS(query=lambda sql,args: db.execute(sql,args).fetchall()))
        eq=[100]
        def call(t):
            with patch.object(R.time,'time',return_value=t):
                return R.factor(eng,base)
        v=[call(T+i*86400) for i in range(6)]
        raport('aceleasi_inchideri',n=120,k=v)
        eng._marime_ai={}
        (base/R.FISIER).unlink(missing_ok=True)
        s=[]
        for i,e in enumerate([100,110,104]):
            eq[0]=e
            s.append(dict(equity=e,k=call(T+20*i),varf=getattr(eng,'_marime_ai',{}).get('varf')))
        raport('varf_intre_recalculari',etape=s)
        eng.s['mod']='real'
        raport('mod_real_mock',k=call(T+60))
        db.execute("insert into trades values('simulare',?,1,100,99,1)",((T+3600)*1000,))
        raport('inchidere_viitoare_la_replay',n_actual=120,n_citit=len(R.exemple(eng.store,T*1000)[0]))

def scor():
    d=root/'scor'
    d.mkdir()
    g=G.Generatii(d)
    with closing(G._db(d)) as w:
        for i in range(5):
            for cid,ts,val in [('campion',0,0.4+i*0.01),('B',60,0.15)]:
                w.execute('insert into scor(cand_id,minut,n,brier,ll,bu,net_est,n_alese) values(?,?,?,?,?,?,?,?)',(cid,T+i*86400+ts,1,val,0,0,0,0))
        pair=w.execute("select count(*) from scor a join scor b on a.minut=b.minut where a.cand_id='campion' and b.cand_id='B'").fetchone()[0]
        rep=G.comparatie_minute(G.pereche_minute(w,'B','campion',T+6*86400))
        raport('comparatie_pe_date_diferite',minute_comune_sql=pair,**rep)
    F=np.zeros((2,len(M.TRASATURI)))
    F[1,M.IDX['anomalii_1h']]=1
    def model(sgn,seg):
        m=M.model_nou(dict(M.config_baza(),segment=seg))
        m['wd'][0]=2*sgn
        for line in m['wq']:line[0]=100*sgn
        return m
    pa,sp=model(1,None),model(-1,'anomalie')
    standard=lambda m:M.prezice(m,F,F[:,M.IDX['spread_pb']])
    raport('specialist',in_segment=[False,True],decizie_la_evaluare=M.alegere(G._prezice_cand(sp,F,standard(pa)))[0].tolist(),
           decizie_model_singur=M.alegere(standard(sp))[0].tolist())

def inchide(o):
    for d in [o,o.p]:
        for v in vars(d).values():
            if isinstance(v,sqlite3.Connection): v.close()
            if isinstance(v,dict):
                for i in v.values():
                    if isinstance(i,sqlite3.Connection):i.close()

def repornire():
    d=root/'restart'
    o=O.Observator(d)
    o._t=T
    o.set_catalog(['S0','S1'],T-3600)
    F=np.zeros((2,len(M.TRASATURI)))
    F[1,M.IDX['anomalii_1h']]=1.
    def model(sgn,seg):
        z=M.model_nou(dict(M.config_baza(),segment=seg))
        z['wd'][0]=2*sgn
        for line in z['wq']:line[0]=100*sgn
        return z
    pa,sp=model(1,None),model(-1,'anomalie')
    ref=G._prezice_cand(sp,F,M.prezice(pa,F,F[:,M.IDX['spread_pb']]))
    ok=o.inlocuieste_campion(sp,'spec','campion','test')
    o.trasaturi=lambda e:(F,np.ones(2,np.int8),None)
    o._prognoza(T)
    raport('specialist_in_observator',acceptat=ok,decizie_evaluata=M.alegere(ref)[0].tolist(),decizie_observator=o.prog[T]['alegere'].tolist())
    quote={s:dict(bid=99.,ask=101.,funding=.0001) for s in o.sym}
    def tick(ob,t):
        ob._t=t
        ob._econ_pas(t,quote,None,None,np.ones(2,dtype=bool))
    tick(o,T+3)
    anterior=sum(x['intrare'] is not None for x in o.econ.values())
    inchide(o)
    o=O.Observator(d)
    dupa=len(o.econ)
    tick(o,T+3601)
    final=o.p.con(O._zi(T)).execute('select count(*) from economic').fetchone()[0]
    raport('repornire',intrari_initiale=anterior,prognoza_reincarcata=T in o.prog,urmarite_la_repornire=dupa,rezultate_dupa_iesire=final)
    inchide(o)

def termene():
    d=root/'temporar'
    o=O.Observator(d)
    g=G.Generatii(d,o)
    a=g.ciclu(T+120,1.8)
    b=g.ciclu(T+600,0.05)
    raport('revenire_dupa_amanare',prima=a.get('antrenare'),a_doua=b.get('stare'))
    max_act=0
    births=0
    for i in range(1,40*4+1):
        r=g.ciclu(T+i*21600+120)
        max_act=max(max_act,r.get('active',0))
        births+=sum(1 for x in r.get('nasteri',[]) if 'născut'==x.get('rezultat'))
    with closing(G._db(d)) as w:
        rep=w.execute("select tip,stare,count(*) from candidat group by tip,stare").fetchall()
        antr=w.execute("select count(*) from versiune v join candidat c on c.id=v.cand_id where c.tip='mutatie'").fetchone()[0]
        raport('40_zile_fara_date',max_active=max_act,noi=births,versiuni_mutatii_antrenate=antr,stari=rep,propuneri_ramase=len(g._alege_mutatii(w,T+41*86400,10)))
    inchide(o)

def date(g,o,slot,minute,piete):
    r=np.random.default_rng(20261215)
    prev=None
    for i in range(minute):
        t=slot-3600-60*(minute-i)
        if prev is not None and prev != O._zi(t):c.commit()
        prev=O._zi(t)
        c=o.p.con(prev)
        F=r.normal(size=(piete,len(M.TRASATURI)))
        F[:,M.IDX["spread_pb"]]=2.
        fb,ff=O._blob(F)
        ob,of=O._blob(r.random((piete,len(M.IESIRI))))
        ab=zlib.compress(np.zeros(piete,np.int8).tobytes())
        pb=zlib.compress(np.full(piete,40,np.float32).tobytes())
        cb=zlib.compress(np.ones(piete,np.int8).tobytes())
        y=25*F[:,0]+r.normal(0,55,piete)
        lb,lf=O._blob(np.c_[y,M.eticheta(y,np.full(piete,40))])
        c.execute('insert into prognoza values (?,?,?,?,?,?,?,?,?,?,?,?,?)',(t,'v',1,t,'hash',ff,fb,of,ob,ab,ab,pb,cb))
        c.execute('insert into eticheta values(?,?,?,?,?)',(t,t+3600,t+3601,lf,lb))
    c.commit()
    return c

def retentie():
    from pariuai import raport_m26 as R26
    d=root/'retentie'
    o=O.Observator(d)
    for i in range(100):
        t=T+i*86400
        c=o.p.con(O._zi(t))
        for j in range(10):
            c.execute("insert into economic values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (str(t)+'-'+str(j),0,'SIM'+str(j),t,t+3,t+3600,t+3601,1,1.,-2.,1.,1.,'orară decontată','{"sens_model":1}','complet','v',t+3602))
        c.commit()
    def rez(z):
        return [z.get(k) for k in ('motiv','verdict')]
    explicit=rez(R26.economic(d,zile=100))
    implicit=rez(R26.complet(d)['economic'])
    o.p.sterge_vechi(o.pastreaza_zile,O._zi(T+100*86400))
    raport('retentie',toate=explicit,raport_implicit=implicit,dupa_curatare=rez(R26.complet(d)['economic']))
    inchide(o)

def loturi(complet):
    d=root/'lot'
    o=O.Observator(d)
    g=G.Generatii(d,o)
    cfgs=[dict(M.config_baza(),l2=x) for x in (0.25,0.5,1.0,3.0)]
    slot=T+18*3600
    minute=(10020 if "--saptamana" in sys.argv else 720) if complet else 15
    c=date(g,o,slot,minute,195)
    def lot():
        x=g._date_antrenare(cfgs[0],slot)
        if x is not None:
            for a in x:a.setflags(write=False)
        return x
    x=lot()
    n=len(x[0])
    def modifica(tarziu):
        for f in (d/'zi').glob('*.db'):
            with closing(sqlite3.connect(f)) as db:
                if tarziu:db.execute('update eticheta set label_available_at=?',(slot+600,))
                else:db.execute('update eticheta set label_available_at=label_end+1')
                db.commit()
    modifica(True)
    tardiv=lot()
    raport('etichete_indisponibile_la_termen',eligibile=0,incluse=0 if tardiv is None else len(tardiv[0]))
    del tardiv
    modifica(False)
    if complet:
        def execute(mod):
            gc.collect()
            t0=time.perf_counter()
            X=lot() if mod!='serie' else None
            def calcul(cfg):
                return M.sha_model(M.antreneaza_lot(cfg,*(X if X is not None else lot())))
            if mod=='comun_2':
                with ThreadPoolExecutor(2) as pool: hs=list(pool.map(calcul,cfgs))
            else: hs=[calcul(cfg) for cfg in cfgs]
            return time.perf_counter()-t0,hs
        timpi={'serie':[],'comun_1':[],'comun_2':[]}
        ref=None
        egal=True
        M.antreneaza_lot(cfgs[0],*(v[:500] for v in x))
        for i in range(3):
            for mod in list(timpi)[i:]+list(timpi)[:i]:
                dur,hs=execute(mod)
                if ref is None:ref=hs
                egal=egal and hs==ref
                timpi[mod].append(round(dur,5))
        med={k:round(statistics.median(v),5) for k,v in timpi.items()}
        raport('benchmark',minute=minute,piete=195,exemple=n,candidati=4,octeti_lot=sum(v.nbytes for v in x),timpi_s=timpi,mediane_s=med,modele_identice=egal,hashuri=ref)
    inchide(o)
if __name__=='__main__':
    risc()
    scor()
    repornire()
    termene()
    retentie()
    loturi('--benchmark' in sys.argv)
    tmp.cleanup()
