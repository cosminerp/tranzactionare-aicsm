"""Commit comun pentru numerar, poziții și jurnal. Exclusiv PaperBroker local."""
import copy
import functools
import hashlib
import json
import os
import sqlite3
import threading
from pathlib import Path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else '-'


def publica(path, data):
    tmp=path.with_suffix(".confirmat.tmp")
    with tmp.open("wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)


def recupereaza(store,path):
    """O întrerupere între COMMIT și replace lasă fișierul predecesor intact.
    Nu suprascrie o salvare manuală, o resetare sau un registru diferit."""
    db=store.conn
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='m32_confirmat'").fetchone():return
    row=db.execute("SELECT anterior,stare,ultim FROM m32_confirmat WHERE id=1").fetchone()
    if not row or digest(path)!=row[0]:return
    ultim,sold=db.execute("SELECT MAX(id),SUM(suma_usd) FROM jurnal_contabil WHERE mod='simulare'").fetchone()
    if ultim!=row[2] or sold is None or abs(float(json.loads(row[1])['cash'])-sold)>1e-6:
        raise RuntimeError("Verificarea recuperării simulării a eșuat")
    publica(path,row[1])


class Salvare:
    def __init__(self,b):
        self.b=b
        self.vechi=copy.deepcopy((b.cash,b.positions,b.hedges))
        self.scrie=False
        self.date=None

    def pregateste(self):
        if not self.scrie:return
        b=self.b
        db=b.store.conn
        if not db.in_transaction:raise RuntimeError("Tranzacție de simulare întreruptă")
        self.date=json.dumps(dict(cash=str(b.cash),positions=b.positions,acoperire=b.hedges),
                             ensure_ascii=False).encode()
        db.execute("""CREATE TABLE IF NOT EXISTS m32_confirmat
            (id INTEGER PRIMARY KEY CHECK(id=1), anterior TEXT, stare BLOB, ultim INTEGER)""")
        db.execute("""INSERT OR REPLACE INTO m32_confirmat VALUES
            (1,?,?,(SELECT MAX(id) FROM jurnal_contabil WHERE mod='simulare'))""",
            (digest(b.file),self.date))

    def anuleaza(self):
        self.b.cash,self.b.positions,self.b.hedges=self.vechi

    def confirma(self):
        if self.date is not None:
            try:
                publica(self.b.file,self.date)
                self.b.esec_salvare=False
            except OSError:
                # Plata este deja confirmată. Nu o retrimite.
                self.b.esec_salvare=True
                self.b.store.log("Copie de numerar întârziată. Registrul și pozițiile sunt confirmate în baza simulării.","warn")


def atomic(fn):
    @functools.wraps(fn)
    def ruleaza(b,*args,**kw):
        if b.mode!="simulare" or not getattr(b,"atomic_m32",False):
            return fn(b,*args,**kw)
        store=b.store
        def aplica():
            if store._salvare_m32 is None:store._salvare_m32=Salvare(b)
            return fn(b,*args,**kw)
        if getattr(store,"_in_stop_simulat",False) and store._lock.owner==threading.get_ident():
            return aplica()
        out=[]
        if not store.incearca_stop_simulat(lambda:out.append(aplica())):
            raise sqlite3.OperationalError("Simularea nu a putut rezerva scrierea. Numerarul nu s-a modificat.")
        return out[0]
    return ruleaza
