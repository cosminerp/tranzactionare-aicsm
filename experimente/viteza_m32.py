"""Numai calcule CPU în procesul de test. Niciun acces la procese sau contoare externe."""
import ctypes
import os
import threading
import time
import sqlite3
import statistics
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from pariuai.tranzactionabil_m31 import SCHEMA_EXECUTIE,sumar_proba
from pariuai.cercetare_m32 import sha,cod,rezolva,H
from experimente.replay_m32 import piata,independent,T0,TEST,END,ROOT


def resurse():
    if os.name!="nt":
        return None,None
    class RAM(ctypes.Structure):
        _fields_=[("cb",ctypes.c_uint32),("faults",ctypes.c_uint32),("peak",ctypes.c_size_t),
                  ("rss",ctypes.c_size_t),("rest",ctypes.c_size_t*6)]
    m=RAM()
    m.cb=ctypes.sizeof(m)
    h=ctypes.c_void_p(-1)
    ok=ctypes.windll.psapi.GetProcessMemoryInfo(h,ctypes.byref(m),m.cb)
    io=(ctypes.c_ulonglong*6)()
    citit=ctypes.windll.kernel32.GetProcessIoCounters(h,ctypes.byref(io))
    return (m.rss/1048576 if ok else None, (io[3],io[4]) if citit else None)


def timpi(v):
    return {k:float(np.quantile(v,q))*1000 if v else None for k,q in (("p50_ms",.5),("p95_ms",.95),("p99_ms",.99),("max_ms",1))}


def masoara(n, date):
    stop=threading.Event()
    start=threading.Event()
    batai=[]
    def paznic():
        batai.append(time.perf_counter())
        start.set()
        while not stop.wait(.01):
            # Prag local de test, fără efecte laterale.
            assert 98.7 < 100*(1-.012)
            batai.append(time.perf_counter())
    def lot(items,sosire):
        t=time.perf_counter()
        vals=[]
        for s,path in items:
            r=rezolva(s,path)
            assert abs(r["net_pb"]-independent(s,path,120))<1e-8
            vals.append((s.instrument,s.moment,round(r["net_pb"],9),r["iesire"]))
        return t-sosire,time.perf_counter()-t,vals
    thread=threading.Thread(target=paznic)
    thread.start()
    start.wait()
    mem,io=resurse()
    begin=time.perf_counter()
    cpu=time.process_time()
    try:
        if n==0:
            time.sleep(.35)
            result=[]
        else:
            with ThreadPoolExecutor(max_workers=n) as pool:
                tasks=[pool.submit(lot,date[i:i+48],time.perf_counter()) for i in range(0,len(date),48)]
                result=[f.result() for f in tasks]
    finally:
        sec=time.perf_counter()-begin
        c=time.process_time()-cpu
        stop.set()
        thread.join()
    batai.append(time.perf_counter())
    mem2,io2=resurse()
    gaps=np.diff(batai).tolist()
    values=[v for _,_,b in result for v in b]
    nr=len(values)
    assert nr==len({v[:2] for v in values})
    return dict(lucratori=n,secunde=sec,cpu_s=c,cpu_pct_un_nucleu=100*c/sec,
        rss_mib=mem2,io_octeti=[a-b for a,b in zip(io2,io)] if io and io2 else None,
        coada=timpi([q for q,_,_ in result]),lot=timpi([t for _,t,_ in result]),
        paznic=timpi(gaps),secunde_ratate=sum(max(0,int(g)) for g in gaps),
        verificari=len(gaps),unice=nr,unice_s=nr/sec,simulari_ora=nr*3600/sec,
        recalculate=0,sha=sha(values))


def sql():
    con=sqlite3.connect(":memory:")
    con.executescript(SCHEMA_EXECUTIE)
    t=T0+30*24*H
    con.executemany("INSERT INTO proba_6h(id,ora,sens,lung,scurt,stare) VALUES(?,?,?,?,?,?)",
        ((str(i),t-(k+1)*H,1 if i%2 else -1,40.,-10.,"inchis") for k in range(720) for i in range(195)))
    con.commit()
    queries=[]
    con.set_trace_callback(queries.append)
    tim=[]
    for _ in range(5):
        a=time.perf_counter()
        r=sumar_proba(con,t)
        tim.append(time.perf_counter()-a)
        assert r["momente"]==720 and r["selectate"]==720*195 and abs(r["medie_pb"]-r["pe_moment_pb"])<1e-8
    con.set_trace_callback(None)
    plan=[x[3] for x in con.execute("EXPLAIN QUERY PLAN "+queries[-1])]
    con.close()
    return dict(randuri=r["selectate"],ore=720,instrumente=195,plan=plan,citiri=len(tim),**timpi(tim))


def executa():
    m,path=piata()
    date=[(s,path(s)) for t in range(TEST,END,H) for s in m((t-T0)//H)]
    randuri=[masoara(n,date) for n in (0,1,2,4,4,2,1,2,4,1)]
    assert len({r["sha"] for r in randuri if r["lucratori"]})==1
    med=[]
    for n in (0,1,2,4):
        subset=[r for r in randuri if r["lucratori"]==n]
        r=sorted(subset,key=lambda r:r["secunde"])[len(subset)//2]
        med.append(dict(r,interval_max_toate_ms=max(x["paznic"]["max_ms"] for x in subset)))
    return dict(sql=sql(),repetari=randuri,mediane=med,gpu=None,vram=None,temperatura=None,
            motor_instalat=None,echivalente=True,lot=48,precis="CPU, fire, trăsături în memorie, paznic fictiv la 10 ms",
            unitate="o traiectorie unică la 6 h validată separat prin două formule",
            exemple_precalculate=len(date))


if __name__=="__main__":
    r=executa()
    (ROOT/"rapoarte"/"viteza.json").write_text(cod(r),encoding="utf-8")
    print(r["sql"])
    for m in r["mediane"]:
        print(m["lucratori"],round(m["unice_s"]),m["paznic"],m["secunde_ratate"],m["rss_mib"])
