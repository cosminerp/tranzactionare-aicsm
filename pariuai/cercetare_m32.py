"""M32 – bibliotecă offline. Nu importă brokerul și nu modifică porțile de validare."""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections import defaultdict
from dataclasses import dataclass, asdict

H = 3600
COHORTE = ("impusa", "explorare", "avantaj", "acoperire_BTC", "spot", "selectiv")
VERSIUNE = "M32-E1-v1"
SCHEMA = """
CREATE TABLE IF NOT EXISTS decizii32 (
  moment INTEGER, versiune TEXT, instrument TEXT, orizont TEXT, cohorta TEXT,
  disponibil INTEGER, tinta INTEGER, continut TEXT NOT NULL, sha TEXT NOT NULL,
  PRIMARY KEY(moment,versiune,instrument,orizont,cohorta));
CREATE TABLE IF NOT EXISTS rezultate32 (
  sha TEXT PRIMARY KEY REFERENCES decizii32(sha), vazut INTEGER, continut TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS unic32 ON decizii32(sha);
CREATE INDEX IF NOT EXISTS tinta32 ON decizii32(versiune,cohorta,orizont,tinta);
CREATE TABLE IF NOT EXISTS invatare32 (
  versiune TEXT PRIMARY KEY, anterior TEXT, pana INTEGER, stare TEXT NOT NULL);
"""


def cod(v):
    return json.dumps(v, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def sha(v):
    return hashlib.sha256(cod(v).encode()).hexdigest()


def pregateste(db):
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    for tabel in ("decizii32","rezultate32","invatare32"):
        for op in ("UPDATE","DELETE"):
            db.execute(f"""CREATE TRIGGER IF NOT EXISTS fix_{tabel}_{op} BEFORE {op} ON {tabel}
                            BEGIN SELECT RAISE(ABORT,'M32: registru imuabil'); END""")
    db.execute("PRAGMA recursive_triggers=ON")


@dataclass(frozen=True)
class Semnal:
    moment: int
    instrument: str
    receptie: int
    sens: int
    p: float
    brut_pb: float
    cost_pb: float
    spread_pb: float
    risc_usd: float
    lichiditate_usd: float
    voturi: tuple
    vechi: bool
    veto: str = ""
    cohorta: str = "selectiv"
    orizont: str = "M31_6h"
    def __post_init__(self):
        if self.cohorta not in COHORTE or self.orizont!="M31_6h" or self.sens not in (-1,0,1):
            raise ValueError("cohortă, orizont sau sens")
        if not self.moment <= self.receptie < self.moment+H or self.moment%H or (self.vechi and not self.sens):
            raise ValueError("ora sau propunere invalidă")
        if not 0 <= self.p <= 1 or min(self.cost_pb,self.spread_pb,self.risc_usd,self.lichiditate_usd)<0:
            raise ValueError("cost, probabilitate sau risc invalid")
        cod(asdict(self))

    @property
    def eligibil(self):
        return bool(self.sens and self.risc_usd>0 and self.lichiditate_usd>=90 and not self.veto)

    def grupa(self, fara=None):
        # Semnal continuu cunoscut la decizie, fără acces la prețul de ieșire.
        score = 0. if fara=="directie" else self.p-.5
        spread = 0. if fara=="lichiditate" else self.spread_pb
        return (int(score>=.08),int(abs(self.brut_pb)>=60),int(spread>=9),int(self.sens==1))


def inscrie(db, s, versiune, univers, analiza, provenienta="umbra"):
    if s.instrument not in univers or s.moment+H<=s.receptie:
        raise ValueError("univers sau recepție")
    obj = dict(semnal=asdict(s),univers=sorted(univers),versiune=versiune,
               provenienta=provenienta,analiza=analiza,accesibile_pana_la=s.receptie,
               traseu=["date","analist","birou","coordonator","risc","selectie"])
    digest=sha(obj)
    pk=(s.moment,versiune,s.instrument,s.orizont,s.cohorta)
    cur=db.execute("INSERT OR IGNORE INTO decizii32 VALUES(?,?,?,?,?,?,?,?,?)",
                   (*pk,s.receptie,s.moment+7*H,cod(obj),digest))
    if not cur.rowcount:
        old=db.execute("""SELECT sha FROM decizii32 WHERE moment=? AND versiune=? AND instrument=?
                          AND orizont=? AND cohorta=?""",pk).fetchone()
        if not old or old[0]!=digest:
            raise ValueError("predicție deja înghețată cu alt conținut")
    return digest


def maturizeaza(db, digest, vazut, rezultat):
    row=db.execute("SELECT tinta FROM decizii32 WHERE sha=?",(digest,)).fetchone()
    if not row or vazut<row[0] or (rezultat.get("iesire") or 0)>vazut:
        raise ValueError("maturizare prematură")
    if rezultat.get("net_pb") is None and not rezultat.get("lipsa"):
        raise ValueError("rezultat necunoscut fără explicație")
    raw=cod(rezultat)
    cur=db.execute("INSERT OR IGNORE INTO rezultate32 VALUES(?,?,?)",(digest,vazut,raw))
    if not cur.rowcount and db.execute("SELECT continut FROM rezultate32 WHERE sha=?",(digest,)).fetchone()[0]!=raw:
        raise ValueError("rezultat contradictoriu")
    return bool(cur.rowcount)


def reconciliere_jurnal(executii):
    """Numai sume semnate decontate. Prețurile de fill includ spreadul și alunecarea."""
    cash=defaultdict(float)
    nr=defaultdict(int)
    vazute=set()
    for r in executii:
        if r["id"] in vazute:
            raise ValueError("eveniment contabil duplicat")
        vazute.add(r["id"])
        typ=r["tip"]
        if typ in {"pnl_realizat","finantare","comision_intrare","comision_iesire"}:
            cash[typ]+=float(r["suma_usd"])
            nr[typ]+=1
    if not nr["comision_intrare"] or not nr["pnl_realizat"] or nr["pnl_realizat"]!=nr["comision_iesire"]:
        return None
    return dict(net_usd=sum(cash.values()), componente=dict(cash))


def rezolva(s, drum, stop=120.):
    """Prețuri bilaterale executabile după latență. Fără umplere din viitor a minutelor absente."""
    if not s.sens or drum is None:
        return dict(net_pb=None,lipsa="sens sau cotație absentă")
    if len(drum)!=7:
        return dict(net_pb=None,lipsa="traseu incomplet")
    semn=s.sens
    taxe=10.
    slip=4.
    marcaje=[]
    fin=0.
    for j,q in enumerate(drum):
        if not q or q.get("ordine_incerta"):
            return dict(net_pb=None,lipsa="cotație absentă sau ordinea pragurilor incertă")
        t=q["ts"]
        if not (s.moment+(1+j)*H<=t<=s.moment+(1+j)*H+300 and 0<q["bid"]<=q["ask"]
                and q["lichiditate"]>=90 and q.get("finantare_pb") is not None):
            return dict(net_pb=None,lipsa="timp, lichiditate sau finanțare incompletă")
        if not j:
            intr=q["ask"] if semn==1 else q["bid"]
            initial=(q["bid"]+q["ask"])/2
        else:
            fin+=semn*q["finantare_pb"]
        exit_px=q["bid"] if semn==1 else q["ask"]
        mid=(q["bid"]+q["ask"])/2
        brut=(mid/initial-1)*semn*1e4
        bilateral=(exit_px/intr-1)*semn*1e4
        spread=brut-bilateral
        net=bilateral-taxe-slip-fin
        marcaje.append(net)
        if j and (bilateral<=-stop or j==6):
            return dict(net_pb=net,brut_pb=brut,spread_pb=spread,finantare_pb=fin,taxe_pb=taxe,
                        alunecare_pb=slip,cost_pb=spread+taxe+slip+fin,marcaje=marcaje,
                        intrare=drum[0]["ts"],iesire=t,motiv="stop" if bilateral<=-stop else "termen")
    raise AssertionError("traseu neîncheiat")


def statistica(net):
    bune=[v for v in net if v>0]
    rele=[-v for v in net if v<0]
    return (len(net),len(bune),sum(bune),len(rele),sum(rele))


def ajusteaza(exemple, data):
    """Doar t+7h < data și observația efectivă < data. Estimări regularizate pe grupe."""
    bucati=defaultdict(list)
    for s,y,observat in exemple:
        if s.moment+7*H>=data or observat<s.moment+7*H or observat>=data or not s.eligibil or y is None:
            continue
        bucati[s.grupa()].append(y)
        bucati["total"].append(y)
    return {str(k):statistica(v) for k,v in bucati.items()}


def estimeaza(model, s, fara=None):
    n,w,g,l,b=model.get("total",(0,0,0.,0,0.))
    if n==0:
        return .5,0.,0.
    nn,ww,gg,ll,bb=model.get(str(s.grupa(fara)),(0,0,0.,0,0.))
    # Includem zero în numitor. Mărimea pierderii este condiționată de un rezultat nepozitiv.
    return ((ww+30*(w+1)/(n+2))/(nn+30), (gg+15*g/max(w,1))/(ww+15),
            (bb+15*b/max(n-w,1))/(nn-ww+15))


def calibrare(model, lot, data):
    stats=defaultdict(lambda:[0,0])
    for s,y,vazut in lot:
        if y is None or not s.eligibil or vazut<s.moment+7*H or max(vazut,s.moment+7*H)>=data:
            continue
        p=estimeaza(model,s)[0]
        g=stats[str(int(p*10))]
        g[0]+=int(y>0)
        g[1]+=1
    return dict(stats)


def decide(model, cal, s, fara=None):
    p,castig,pierdere=estimeaza(model,s,fara)
    w,n=cal.get(str(int(p*10)),(0,0))
    p=(w+50*p)/(n+50)
    ev=p*castig-(1-p)*pierdere
    vechi=bool(s.vechi and s.eligibil)
    alege=bool(vechi and p>.5 and ev>0)
    motiv=(s.veto or "piață sau sens neeligibil") if not s.eligibil else (
        "abținere M31" if not vechi else "acceptat" if alege else "probabilitate insuficientă" if p<=.5 else "valoare netă nepozitivă")
    return dict(vechi=vechi,ales=alege,p_calibrata=p,pierdere_prob=1-p,castig_pb=castig,
                pierdere_pb=pierdere,valoare_neta_pb=ev,motiv=motiv)


class Umbra:
    """Adaptor de cercetare injectat explicit. Starea modelului are versiune separată de politica activă."""
    def __init__(self,db,versiune=VERSIUNE,cohorta="selectiv"):
        pregateste(db)
        self.db,self.cohorta,self.familie=db,cohorta,versiune
        self.prefix=versiune+":"+cohorta+":"
        self.model,self.cal,self.versiune={}, {},self.prefix+"initial"
        r=db.execute("SELECT versiune,stare FROM invatare32 WHERE substr(versiune,1,?)=? ORDER BY pana DESC LIMIT 1",
                     (len(versiune+":"+cohorta+":"),versiune+":"+cohorta+":")).fetchone()
        if r:
            self.versiune=r[0]
            self.model,self.cal=json.loads(r[1])

    def emite(self, lot, acum):
        if not lot or not all(s.moment==lot[0].moment and s.cohorta==self.cohorta and
                              s.receptie<=acum<s.moment+H for s in lot):
            raise ValueError("lot tardiv sau eterogen")
        univers=sorted(s.instrument for s in lot)
        if len(set(univers))!=len(lot):
            raise ValueError("instrument duplicat")
        with self.db:
            ids=[]
            for s in lot:
                vechi=self.db.execute("""SELECT continut FROM decizii32 WHERE moment=? AND versiune=?
                    AND instrument=? AND orizont=? AND cohorta=?""",
                    (s.moment,self.versiune,s.instrument,s.orizont,self.cohorta)).fetchone()
                emis=json.loads(vechi[0])["analiza"]["emis"] if vechi else acum
                ids.append(inscrie(self.db,s,self.versiune,univers,dict(decide(self.model,self.cal,s),
                           emis=emis,univers_eligibil=sorted(x.instrument for x in lot if x.eligibil))))
            return ids

    def actualizeaza(self, lot, acum):
        # Se primește câte un lot extern matur, inclusiv refuzurile evaluabile.
        with self.db:
            nr=0
            for digest,vazut,rez in lot:
                if vazut>acum:
                    raise ValueError("date viitoare")
                if not self.db.execute("""SELECT 1 FROM decizii32 WHERE sha=? AND cohorta=?
                        AND orizont='M31_6h' AND substr(versiune,1,?)=?""",
                        (digest,self.cohorta,len(self.prefix),self.prefix)).fetchone():
                    raise ValueError("alt flux de cercetare")
                nr+=maturizeaza(self.db,digest,vazut,rez)
            date=[]
            for raw,end,v,rez in self.db.execute("""SELECT d.continut,d.tinta,r.vazut,r.continut FROM decizii32 d
                JOIN rezultate32 r USING(sha) WHERE d.orizont='M31_6h' AND d.cohorta=? AND r.vazut<? AND d.tinta<?
                AND substr(d.versiune,1,?)=? ORDER BY d.moment,d.instrument""",
                (self.cohorta,acum,acum,len(self.prefix),self.prefix)):
                date.append((Semnal(**json.loads(raw)["semnal"]),json.loads(rez).get("net_pb"),v))
            sep=acum-7*24*H
            m=ajusteaza(date,sep)
            cal=calibrare(m,(x for x in date if x[0].moment>=sep),acum)
            if not m or cod([self.model,self.cal])==cod([m,cal]):
                return False
            nou=self.familie+":"+self.cohorta+":"+str(acum)+":"+sha([m,cal])[:12]
            self.db.execute("INSERT INTO invatare32 VALUES(?,?,?,?)",(nou,self.versiune,acum,cod([m,cal])))
        self.versiune,self.model,self.cal=nou,m,cal
        return True

    def acoperire(self,acum):
        nr,gata,lipsa,t=self.db.execute("""SELECT COUNT(*),COUNT(r.sha),
            SUM(r.sha IS NOT NULL AND json_extract(r.continut,'$.net_pb') IS NULL),
            MIN(CASE WHEN r.sha IS NULL THEN d.tinta END) FROM decizii32 d LEFT JOIN rezultate32 r USING(sha)
            WHERE d.orizont='M31_6h' AND d.cohorta=? AND substr(d.versiune,1,?)=?""",
            (self.cohorta,len(self.prefix),self.prefix)).fetchone()
        return dict(total=nr,etichete=gata-(lipsa or 0),necunoscute=lipsa or 0,
                    asteapta=nr-gata,pana_la_termen_s=max(0,t-acum) if t else None)
