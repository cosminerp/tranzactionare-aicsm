"""Colector local incremental. Un singur scriitor per familie și cohortă."""
from collections import defaultdict
import heapq
import json
from pariuai.cercetare_m32 import Umbra, Semnal, H, cod, sha, maturizeaza, estimeaza


class Flux(Umbra):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._goleste()
        self.timp=self.db.execute("SELECT COALESCE(MAX(pana),0) FROM invatare32 WHERE substr(versiune,1,?)=?",
                                   (len(self.prefix),self.prefix)).fetchone()[0]

    def _goleste(self):
        self.cursor=0
        self.grupe=defaultdict(lambda:[0,0,0,0,0])
        self.corectii=defaultdict(float)
        self.ultime=defaultdict(lambda:[0,0])
        self.reper={}
        self.noi=[]
        self.asteapta=[]
        self.in_calibrare=[]

    def emite(self,lot,acum):
        if acum<self.timp:
            raise ValueError("ceas întors")
        if lot:
            r=self.db.execute("""SELECT versiune,continut FROM decizii32 WHERE substr(versiune,1,?)=?
                AND moment=? AND cohorta=? LIMIT 1""",(len(self.prefix),self.prefix,lot[0].moment,self.cohorta)).fetchone()
            if r and (r[0]!=self.versiune or json.loads(r[1])["univers"]!=sorted(s.instrument for s in lot)):
                raise ValueError("moment deja înregistrat")
        return super().emite(lot,acum)

    def _incarca(self,acum):
        # La repornire refacem o singură dată starea din evenimentele imuabile.
        for idx,vazut,raw,rez in self.db.execute("""SELECT r.rowid,r.vazut,d.continut,r.continut FROM rezultate32 r
                JOIN decizii32 d ON d.sha=r.sha WHERE r.rowid>? AND d.cohorta=? AND d.orizont='M31_6h'
                AND substr(d.versiune,1,?)=? ORDER BY r.rowid""",
                (self.cursor,self.cohorta,len(self.prefix),self.prefix)):
            self.cursor=idx
            s=Semnal(**json.loads(raw)["semnal"])
            y=json.loads(rez).get("net_pb")
            if y is not None and s.eligibil:
                heapq.heappush(self.noi,(vazut,idx,s,y))
        while self.noi and self.noi[0][0]<acum:
            v,idx,s,y=heapq.heappop(self.noi)
            k=str(s.grupa())
            self.reper[k]=s
            self.ultime[k][0]+=int(y>0)
            self.ultime[k][1]+=1
            heapq.heappush(self.in_calibrare,(s.moment,idx,v,k,y))
        sep=acum-7*24*H
        while self.in_calibrare and self.in_calibrare[0][0]<sep:
            t,idx,v,k,y=heapq.heappop(self.in_calibrare)
            self.ultime[k][0]-=int(y>0)
            self.ultime[k][1]-=1
            heapq.heappush(self.asteapta,(v,idx,k,y))
        while self.asteapta and self.asteapta[0][0]<sep:
            _,_,k,y=heapq.heappop(self.asteapta)
            for grupa in (k,"total"):
                a=self.grupe[grupa]
                a[0]+=1
                a[1]+=int(y>0)
                a[3]+=int(y<0)
                if y:
                    # Suma compensată din Python 3.12, stabilă și la reluarea din jurnal.
                    j=2 if y>0 else 4
                    x=abs(y)
                    vechi=a[j]
                    total=vechi+x
                    self.corectii[grupa,j]+=((vechi-total)+x if vechi>=x else (x-total)+vechi)
                    a[j]=total
        m={}
        for k,r in self.grupe.items():
            a=r.copy()
            for j in (2,4):
                if self.corectii[k,j]:
                    a[j]+=self.corectii[k,j]
            m[k]=tuple(a)
        cal=defaultdict(lambda:[0,0])
        for k,(w,n) in self.ultime.items():
            if n:
                b=str(int(10*estimeaza(m,self.reper[k])[0]))
                cal[b][0]+=w
                cal[b][1]+=n
        return m,dict(cal)

    def actualizeaza(self,lot,acum):
        if acum<self.timp:
            raise ValueError("ceas întors")
        try:
            with self.db:
                for h,v,r in lot:
                    if v>acum or not self.db.execute("""SELECT 1 FROM decizii32 WHERE sha=? AND cohorta=?
                        AND orizont='M31_6h' AND substr(versiune,1,?)=?""",(h,self.cohorta,len(self.prefix),self.prefix)).fetchone():
                        raise ValueError("rezultat viitor sau alt flux")
                    maturizeaza(self.db,h,v,r)
                m,cal=self._incarca(acum)
                schimbat=bool(m) and cod([self.model,self.cal])!=cod([m,cal])
                if schimbat:
                    nou=self.prefix+str(acum)+":"+sha([m,cal])[:12]
                    self.db.execute("INSERT INTO invatare32 VALUES(?,?,?,?)",(nou,self.versiune,acum,cod([m,cal])))
            self.timp=acum
            if schimbat:
                self.versiune,self.model,self.cal=nou,m,cal
            return schimbat
        except Exception:
            self._goleste()
            raise
