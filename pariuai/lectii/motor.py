"""Examen înainte de învățare. Un exemplu = piață × minut × orizont.
Cei doi martori LONG/SHORT sunt alternative ale aceluiași caz. Nu sunt un portofoliu.
Timpul intern este epoch ms UTC. Intrarea se observă în minutul următor.

Ce s-a schimbat față de pachetul primit (27.12.2026), după o reluare pe 106 zile reale, 1 iulie – 14 octombrie 2026, pe 290 de piețe (`cercetare/lectii/README.md`):
  * se învață numai ce deosebește o piață de celelalte în același minut. Mersul întregii piețe se repetă de sute de ori în lecții și, la termene de peste două ore, modelul ajungea mai rău decât banul;
  * o lecție care se suprapune cu vecinele ei cântărește cât partea ei nouă: 1 / (termenul + 1);
  * intră și ce spuneau creierele noastre la ora prognozei (șase simțuri la 15, 60 și 240 de minute, și geometria);
  * netul se estimează din mișcarea față de celelalte piețe, minus costurile știute de acum. În clasament intră numai termenele care și-au dovedit priceperea pe viu;
  * nu mai pornește de la zero: ia din `samanta.json` ce se putea învăța din cele 106 zile, numai la termenele care au bătut banul acolo (5 minute – 12 ore). Dovada pe viu se numără de la zero.
"""
from __future__ import annotations
from functools import lru_cache
import base64
import json
import math
import sqlite3
import time
import zlib
from pathlib import Path
import numpy as np

M = 60_000
H = (1,3,5,15,30,60,120,240,480,720,1440,4320,10080)
USD = 1_500.0
TAXA, ALUN = .0005, .0001
CREIERE, ORI = 6, 3              # simțurile creierului în straturi și termenele lor (15, 60, 240 de minute), vezi `captura.parerile`
D0 = 22                          # 0: geometria; 1–8: mersul de până acum; 9: spreadul; 10–21: ce a făcut Curajos, pe fiecare sens
D = D0 + CREIERE * ORI + CREIERE # apoi părerile creierelor și care dintre ele au vorbit
VERSIUNE = 4
DOVADA_T, DOVADA_ZILE, DIN_DOVADA = 2.0, 5, 30      # un termen e dovedit când bate banul cel puțin 5 bucăți de timp la rând socotite, cu t de 2, în cel mult 30 de zile
SEMNALE, INTRE, VALABIL = 6, 15, 75_000             # câte alegeri trimise deodată spre probă; câte minute între două; cât e valabilă una, în ms
PRIORITATE = dict(detine=1,cerere=2,neexecutat=3,refuz=4,intrare=5)
GRUPE = dict(refuz="refuzate",fara_urma="fara_urma",intrare="intrari",
             cerere="cerute",neexecutat="cerute",detine="detinute",necunoscut="necunoscute")
SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cadre(m INTEGER PRIMARY KEY, t INTEGER NOT NULL, date BLOB NOT NULL,
 x BLOB NOT NULL, predictii BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS rezumate(m INTEGER PRIMARY KEY, t INTEGER, date BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS ore(h INTEGER PRIMARY KEY, date BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS alegeri(m INTEGER PRIMARY KEY, limita INTEGER NOT NULL,
     piata TEXT NOT NULL, sens TEXT NOT NULL, statut TEXT NOT NULL,
     estimat REAL NOT NULL, real REAL);
CREATE INDEX IF NOT EXISTS termen ON alegeri(limita);
CREATE TABLE IF NOT EXISTS cazuri(m INTEGER PRIMARY KEY, date BLOB NOT NULL);
"""
def cod(x):
    return json.dumps(x, ensure_ascii=False,allow_nan=False,separators=(',',':'))
def imp(x):
    return zlib.compress(cod(x).encode(),1)
def des(b):
    return json.loads(zlib.decompress(b))
def bun(x):
    return type(x) in (float,int) and math.isfinite(x)
def mij(q):
    return (q[0]+q[1])*.5
def pereche(t, u):
    return 40_000 <= t-u <= 80_000

def normalizare(t, q, mod):
    if not isinstance(q,(tuple,list)) or len(q)!=7:
        return None
    b,a,qb,qa,r,ok,ts=q
    if not ok or not all(bun(x) for x in (b,a,ts)) or not 0<b<=a or ts<=0 or not 0<=t-ts<=15000:
        return None
    if mod=='marcaje':
        return [b,a,0,0,None,int(ts)]
    # Cantitate ori rată necunoscută nu interzice lecția despre sens.
    return [b,a,qb if bun(qb) and qb>=0 else 0,qa if bun(qa) and qa>=0 else 0,
            r if bun(r) and abs(r)<1 else None,int(ts)]

def urme(L, t, anterior, fara):
    """Păstrează toate evenimentele, folosește un singur statut pe piață și sens la raportare."""
    d, toate = {}, []
    for ev in L:
        if not isinstance(ev,(list,tuple)) or len(ev)!=6: continue
        u,p,s,k,j,motiv=ev
        if not (bun(u) and anterior<u<=t and isinstance(p,str) and s in (-1,1) and k in PRIORITATE):
            continue
        det=(str(j)[:48]+" · "+str(motiv or "")[:160]).strip(" ·")
        toate.append([u,p,s,k,det])
        key=(p,s)
        if key not in d or PRIORITATE[k]>=PRIORITATE[d[key][0]]:
            d[key]=(k,det)
    return d,toate,("necunoscut" if fara else "fara_urma")

def samanta(cale=Path(__file__).with_name('samanta.json')):
    """Starea de pornire, învățată pe date reale vechi (`cercetare/lectii/samanta.py`) → (A, b, ce este) sau None. Un fișier lipsă, stricat ori făcut pentru alte trăsături nu se folosește."""
    try:
        d=json.loads(Path(cale).read_text('utf-8'))
        A,b=[np.frombuffer(zlib.decompress(base64.b64decode(d[k])),'<f8').reshape(f).copy() for k,f in (('A',(len(H),D,D)),('b',(len(H),D,2)))]
        if not (np.isfinite(A).all() and np.isfinite(b).all()):return None
        return A,b,dict(de_la=int(d['de_la']),pana_la=int(d['pana_la']),termene=[int(h) for h in d['termene']])
    except (OSError,ValueError,KeyError,TypeError,zlib.error):
        return None

class Regresie:
    """Ridge incremental, cu reducerea la jumătate a greutății la fiecare șapte zile.
    Două învățături pe termen, din aceleași trăsături: sensul și cât se mișcă, în USD la 1.500, amândouă față de celelalte piețe din același minut.
    `n` numără: lecțiile de sens, neturile LONG și neturile SHORT care s-au putut socoti.
    """
    def __init__(self, stare=None):
        forme=((len(H),D,D),(len(H),D,2),(len(H),3))
        if stare:
            self.A,self.b,self.n=[np.frombuffer(base64.b64decode(z),dtype='<f8').reshape(f).copy() for z,f in zip(stare,forme)]
        else:
            self.A,self.b,self.n=[np.zeros(f) for f in forme]
    def stare(self):
        return [base64.b64encode(z.astype('<f8').tobytes()).decode('ascii') for z in (self.A,self.b,self.n)]
    def trec(self,pasi):
        factor=2**(-pasi/10080)
        self.A*=factor
        self.b*=factor
    def invata(self,i,x,y,numere):
        """x [cazuri, D] brut, y [cazuri, 2]: semnul (−0,5…0,5) și mișcarea în USD. O singură piață nu are cu cine se compara, deci nu învață nimic."""
        self.n[i]+=numere
        if len(x)<2:return
        x,y=relativ(x),y-y.mean(0)
        self.A[i]+=x.T@x/(H[i]+1)
        self.b[i]+=x.T@y/(H[i]+1)
    def coeficienti(self):
        """[termen, D, 2]"""
        return np.linalg.solve(self.A+np.eye(D)*40,self.b)
    def prezic(self,x,cost):
        """→ [piață, termen, 3]: șansa de creștere, netul LONG și netul SHORT. `cost` [piață, termen, 2] = ce costă fiecare sens, în USD."""
        w=self.coeficienti()
        r=np.einsum('nd,hdk->nhk',relativ(x),w)
        return np.stack((np.clip(.5+r[:,:,0],.02,.98),r[:,:,1]-cost[:,:,0],-r[:,:,1]-cost[:,:,1]),2)

def relativ(x):
    return x-x.mean(0) if len(x) else x

def costul(q):
    """Cât costă 1.500 USD la fiecare termen, cu ce se știe acum: comisioane, alunecare, spread și finanțarea la rata orară de acum. → [termen, 2] (LONG, SHORT)"""
    fix=USD*(2*(TAXA+ALUN)+(q[1]-q[0])/mij(q))
    fin=USD*(q[4] or 0.)*np.array(H)/60
    return np.stack((fix+fin,fix-fin),1)

def maxim_net(q1,q2,s):
    """Cotații adverse, o singură treaptă suficientă. Fără reutilizarea unui preț lipsă."""
    if q1[7]!=q2[7] or q1[4] is None or q2[4] is None:return None
    pi,pe=(q1[1],q2[0]) if s==1 else (q1[0],q2[1])
    vi,ve=(q1[3],q2[2]) if s==1 else (q1[2],q2[3])
    pi*=1+s*ALUN
    pe*=1-s*ALUN
    cant=USD/pi
    if cant>min(vi,ve):return None
    return cant*(s*(pe-pi)-(pe+pi)*TAXA-s*(q2[8]-q1[8]))

def contori():
    return dict(invatate=0,recuperate=0,evaluate=0,lipsa=0,scor=0.,scor_fix=0.,refuzate=0,fara_urma=0,
                intrari=0,cerute=0,detinute=0,necunoscute=0,plus20=0,minus20=0,
                plus50=0,minus50=0,plus100=0,minus100=0,erori_abs=0.,estimate_n=0,direct_n=0)

class Motor:
    def __init__(self, cale, sursa="captura", pornire=None):
        if sursa not in ("captura","marcaje"):raise ValueError("Sursă necunoscută")
        self.sursa=sursa
        self.c=sqlite3.connect(cale,timeout=2)
        self.c.execute("PRAGMA journal_mode=WAL")
        self.c.execute("PRAGMA synchronous=FULL")
        self.c.executescript(SCHEMA)
        if self.ia('format') not in (None,[VERSIUNE,sursa,list(H)]):
            self.c.close()
            raise ValueError("Folosește o bază separată pentru fiecare versiune și sursă.")
        self.cadru=lru_cache(maxsize=82)(self._cadru)
        self.ultim=self.ia('ultim',{})
        self.r=Regresie(self.ia('model'))
        if pornire is not None and not self.ultim:                  # numai la primul minut din viață; apoi modelul e cel din bază
            self.r.A,self.r.b=pornire[0].copy(),pornire[1].copy()
            with self.c:self.pun('samanta',pornire[2])
        self.bune=self.dovedite()
    def ia(self,k,implicit=None):
        a=self.c.execute('SELECT v FROM meta WHERE k=?',(k,)).fetchone()
        return json.loads(a[0]) if a else implicit
    def pun(self,k,v):
        self.c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',(k,cod(v)))
    def inchide(self):
        self.cadru.cache_clear()
        self.c.close()
    def _cadru(self,m):
        row=self.c.execute("SELECT t,date,x,predictii FROM cadre WHERE m=?",(m,)).fetchone()
        if not row:return None
        t,b,x,p=row
        dat=des(b)
        return (t,dat["q"],np.frombuffer(x,"<f4").reshape(-1,D),
                np.frombuffer(p,"<f4").reshape(-1,len(H),4),dat["urme"],dat["implicit"],dat["regim"])
    def _x(self,m,Q,categorii,implicit,pareri=None):
        n=len(Q)
        x=np.zeros((n,D),"f8")
        pareri=pareri if isinstance(pareri,dict) else {}
        for i,p in enumerate(Q):
            v=(pareri.get('simturi') or {}).get(p)
            if isinstance(v,list) and len(v)==CREIERE*ORI:
                for j,u in enumerate(v):
                    if bun(u):
                        x[i,D0+j]=math.tanh(20*u)
                        x[i,D0+CREIERE*ORI+j//ORI]=1.
            u=(pareri.get('forme') or {}).get(p)
            if bun(u):x[i,0]=max(-1.,min(1.,u))
        for j,h in enumerate((1,5,15,60)):
            old=self.cadru(m-h)
            if old is None:continue
            for i,(p,q) in enumerate(Q.items()):
                u=old[1].get(p)
                if u is not None and u[6]==q[6]:
                    x[i,j+1]=math.tanh(math.log(mij(q)/mij(u))*200/math.sqrt(h))
                    x[i,5+j]=1.
        for i,(p,q) in enumerate(Q.items()):
            # Ce se știa despre reacția Curajos la ora observării, pe fiecare sens.
            # Absența unei urme e referința. Datele incomplete au propria coloană.
            for l,s in enumerate(("1","-1")):
                k=categorii.get(p,{}).get(s,(implicit,''))[0]
                if k!='fara_urma':
                    x[i,10+l*6+PRIORITATE.get(k,6)-1]=1.
            x[i,9]=math.tanh((q[1]-q[0])/mij(q)*1000)
        return x
    def _noteaza(self,m,t,Q,modele):
        rez=contori()
        per=[]
        lectii=[]
        for i,h in enumerate(H):
            a=self.cadru(m-h-1)
            if a is None:
                per.append([0,0.,0.]);continue
            u,initial,X,Y,urme,implicit,regim=a
            intr=self.cadru(m-h)
            ids,ys,numere=[],[],[0,0,0]
            pierdere=nimerite=0.
            for j,(p,dat) in enumerate(initial.items()):
                q=Q.get(p)
                e=intr[1].get(p) if intr else None
                if not q or not e or q[6]!=dat[6] or e[5]<=u+250 or q[5]<=intr[0]+250:
                    rez['lipsa']+=1
                    continue
                a0,a1=mij(e),mij(q)
                semn=1. if a1>a0 else 0. if a1<a0 else .5
                prob=float(Y[j,i,0])
                # O egalitate se punctează ca jumătate succes și jumătate eșec.
                pierdere+=semn*(1-prob)**2+(1-semn)*prob**2
                nimerite+=.5 if semn==.5 or prob==.5 else float((prob>.5)==(semn==1.))
                if regim=='direct':
                    fix=float(Y[j,i,3])
                    rez['scor_fix']+=semn*(1-fix)**2+(1-semn)*fix**2
                ids.append(j)
                ys.append((semn-.5,USD*(a1/a0-1)))
                are=False
                for l,s in enumerate((1,-1)):
                    net=maxim_net(e,q,s)
                    if net is None:continue
                    numere[l+1]+=1
                    are=True
                    stat,motiv=urme.get(p,{}).get(str(s),(implicit,''))
                    rez[GRUPE[stat]]+=1
                    for lim in (20,50,100):
                        rez['plus'+str(lim)]+=int(net>=lim)
                        rez['minus'+str(lim)]+=int(net<=-lim)
                    estimat=float(Y[j,i,l+1])
                    if regim=='direct':
                        rez['erori_abs']+=abs(estimat-net)
                        rez['direct_n']+=1
                    rez['estimate_n']+=1
                    lectii.append(dict(piata=p,t=u//1000,minute=h,sens="LONG" if s==1 else "SHORT",
                        statut=stat,net=round(net,4),motiv=motiv,probabilitate=round(prob if s==1 else 1-prob,5),
                        regim=regim,estimat=round(estimat,4),intrare=intr[0]//1000,iesire=t//1000))
                rez["evaluate"]+=int(are)
            if ids:
                numere[0]=len(ids)
                modele.invata(i,X[ids].astype("f8"),np.array(ys),numere)
            per.append([len(ids),pierdere,nimerite] if regim=='direct' else [0,0.,0.])
            rez['invatate']+=len(ids)
            if regim == 'recuperat':
                rez['recuperate']+=len(ids)
            else:
                rez['scor']+=pierdere
        return rez,per,lectii
    def pas(self,f):
        t=f['t']
        if type(t)!=int or t<1_000_000_000_000 or not isinstance(f.get('piete'),dict):
            raise ValueError('Cadru invalid, se așteaptă UTC în milisecunde')
        m=t//M
        tic=time.perf_counter()
        with self.c:
            self.c.execute('BEGIN IMMEDIATE')
            vechi=self.ia('ultim',{})
            if t//M<=vechi.get('t',0)//M:return False
            if vechi.get("t")!=self.ultim.get("t"):
                raise RuntimeError("Există alt proces de învățare în același dosar")
            if not vechi:self.pun('format',[VERSIUNE,self.sursa,list(H)])
            lipsa=max(0,m-vechi['t']//M-1) if vechi else 0
            prev=self.cadru(m-1)
            continua=prev and pereche(t,prev[0])
            Q={}
            for p,raw in sorted(f['piete'].items()):
                q=normalizare(t,raw,self.sursa)
                if q is None:continue
                v=prev[1].get(p) if continua else None
                # q[6] începe seria de prețuri, q[7] începe seria ratelor complete.
                # q[8] finanțare cumulată pe o unitate de contract de la începutul seriei.
                complet=v and q[4] is not None and v[4] is not None
                q.extend([v[6] if v else m,v[7] if complet else m,
                          v[8]+v[4]*mij(v)*(t-prev[0])/3600000 if complet else 0.])
                Q[p]=q
            ev=f.get("evenimente",[])
            pierdute=int(f.get("pierdute",0))
            urm,L,implicit=urme(ev,t,prev[0] if continua else t-60000,
                not continua or pierdute!=vechi.get('pierdute',0) or self.sursa!='captura')
            categorii={}
            for (p,s),v in urm.items():categorii.setdefault(p,{})[str(s)]=v
            # Copia se publică numai după commit. Proba de la t folosește exclusiv
            # rezultate care au ajuns deja la termen și cotații văzute până la t.
            nou=Regresie(self.r.stare())
            nou.trec(lipsa+1)
            rez,per,cazuri=self._noteaza(m,t,Q,nou)
            # Verificăm exact ipoteza publicată, fără înlocuitor dacă ei îi lipsesc date.
            scadente=self.c.execute("SELECT m,piata,sens FROM alegeri WHERE limita=?",(m,)).fetchall()
            if scadente:
                rezultate={(c['t']//60,c['piata'],c['sens']):c['net'] for c in cazuri}
                for orig,p,s in scadente:
                    net=rezultate.get((orig,p,s))
                    if net is not None:
                        self.c.execute("UPDATE alegeri SET real=? WHERE m=?",(net,orig))
            x=self._x(m,Q,categorii,implicit,f.get('creiere'))
            y=nou.prezic(x,np.array([costul(q) for q in Q.values()]).reshape(len(Q),len(H),2))
            # O copie păstrată la începutul zilei UTC prezice aceleași cazuri.
            # Nu primește rezultatele din ziua curentă și supraviețuiește repornirilor.
            if not vechi or vechi['t']//M//1440!=m//1440:
                w=self.r.coeficienti()[:,:,0]
                self.pun("fix",w.tolist())
            else:
                w=np.asarray(self.ia("fix"))
            yfix=np.clip(.5+relativ(x)@w.T,.02,.98)
            y=np.concatenate((y,yfix[:,:,None]),axis=2)
            if vechi and vechi['t']//M//60!=m//60:self.bune=self.dovedite()
            clasament=[]
            if self.sursa=="captura":
                for j,(p,q) in enumerate(Q.items()):
                    if q[4] is None:continue
                    for i,h in enumerate(H):
                        if i not in self.bune:continue
                        for l,s in enumerate((1,-1)):
                            if nou.n[i,l+1]<200 or q[3-l]*q[1-l]<USD:continue
                            clasament.append(dict(piata=p,minute=h,sens="LONG" if s==1 else "SHORT",
                                probabilitate=round(float(y[j,i,0] if s==1 else 1-y[j,i,0]),5),
                                estimat=round(float(y[j,i,l+1]),4),n=int(nou.n[i,l+1])))
            clasament.sort(key=lambda z:-z['estimat'])
            # Decidem la scriere, după calcule, dacă predicția a fost la timp.
            creat=int(time.time()*1000) if f.get("ceas_real") else t
            tarziu=f.get("recuperat") or not 0<=creat-t<=15000
            if not tarziu and clasament and clasament[0]["estimat"]>0:
                opt=clasament[0]
                p,s=opt["piata"],opt["sens"]
                fel=categorii.get(p,{}).get("1" if s=="LONG" else "-1",(implicit,''))[0]
                self.c.execute("INSERT INTO alegeri VALUES(?,?,?,?,?,?,NULL)",(
                    m,m+1+opt["minute"],p,s,fel,opt["estimat"]))
                self._trimite(t,m,opt)
            self.c.execute("INSERT INTO cadre VALUES(?,?,?,?,?)",(m,t,
                imp(dict(q=Q,urme=categorii,evenimente=L,implicit=implicit,creat=creat,regim="recuperat" if tarziu else "direct")),
                x.astype('<f4').tobytes(),y.astype('<f4').tobytes()))
            # Păstrăm la nivel de minut exemple de analizat pentru fiecare categorie,
            # fără a antrena exclusiv pe extreme. Toate intrările primare sunt în cadre.
            selection=[]
            for tip in GRUPE:
                eligibile=[k for k in cazuri if k['statut']==tip]
                if not eligibile:continue
                selection.extend([max(eligibile,key=lambda z:z['net']),min(eligibile,key=lambda z:z['net'])] if len(eligibile)>1 else eligibile)
            self.c.execute("INSERT INTO cazuri VALUES(?,?)",(m,imp(selection)))
            self.c.execute("INSERT INTO rezumate VALUES(?,?,?)",(m,t,imp([rez,per])))
            ora=self.c.execute("SELECT date FROM ore WHERE h=?",(m//60,)).fetchone()
            ora=des(ora[0]) if ora else [contori(),[[0,0.,0.] for _ in H],0]
            aduna(ora,[rez,per,1])
            self.c.execute("INSERT OR REPLACE INTO ore VALUES(?,?)",(m//60,imp(ora)))
            self.c.execute("DELETE FROM ore WHERE h<?",(m//60-31*24,))
            for tabel,zile in (("alegeri",40),("cadre",9),("rezumate",31),("cazuri",8)):
                self.c.execute("DELETE FROM "+tabel+" WHERE m<?",(m-zile*1440,))
            info=dict(t=t,creiere=sum(bool(z.any()) for z in x[:,D0+CREIERE*ORI:].T),valide=len(Q),total=len(f['piete']),estimari=len(Q)*len(H)*2,
                lipsesc_minute=lipsa+vechi.get('lipsesc_minute',0),pierdute=pierdute,
                proces_ms=round((time.perf_counter()-tic)*1000,2),clasament=[] if tarziu else clasament[:8],din_urma=bool(tarziu),
                recap=rez,orare=per,actualizari=vechi.get("actualizari",0)+1)
            self.pun("model",nou.stare())
            self.pun("ultim",info)
        self.ultim=info
        self.r=nou
        return True

    def _trimite(self,t,m,opt):
        """Alegerea minutului, spre proba pe sume mici (`curajos/cititori/lectii.py`): numai dintr-un termen dovedit și numai cu un net estimat peste zero, cum e orice alegere din clasament ajunsă aici.
        Cel mult una pe piață cât ține, șase deodată și una la un sfert de oră: altfel aceeași mișcare s-ar trimite de zeci de ori."""
        L=[s for s in self.ia('semnale',[]) if s['m']+s['minute']>m]
        n=self.ia('trimise',0)
        if len(L)<SEMNALE and all(s['piata']!=opt['piata'] for s in L) and m-self.ia('trimis_la',0)>=INTRE:
            sens=1 if opt['sens']=='LONG' else -1
            L.append(dict(id=f"lectie-{m}-{opt['piata']}-{opt['minute']}",m=m,t=t,piata=opt['piata'],sens=sens,minute=opt['minute'],mu_pb=round(1e4*opt['estimat']/USD,2),valabil_pana=t+VALABIL,
                de_ce=f"Lecțiile: față de celelalte piețe, {'urcă' if sens>0 else 'coboară'} în {opt['minute']} de minute, cu {round(100*opt['probabilitate'])}% șanse."))
            self.pun('trimis_la',m)
            self.pun('trimise',n+1)
        self.pun('semnale',L)

    def dovedite(self):
        """Termenele la care prognozele făcute la timp au bătut banul, pe bucăți de timp care nu se suprapun: o zi, sau cât ține termenul dacă ține mai mult."""
        zile={}
        ultim=self.c.execute("SELECT MAX(h) FROM ore").fetchone()[0] or 0
        for h,b in self.c.execute("SELECT h,date FROM ore WHERE h>?",(ultim-24*DIN_DOVADA,)):
            v=des(b)[1]
            for i,x in enumerate(v):
                k=(i,h//(24*max(1,math.ceil(H[i]/1440))))
                a=zile.setdefault(k,[0,0.])
                a[0]+=x[0]
                a[1]+=x[1]
        bune={}
        for i in range(len(H)):
            g=np.array([.25-s/n for (j,_),(n,s) in sorted(zile.items()) if j==i and n])
            if len(g)<DOVADA_ZILE:continue
            ab=float(g.std(ddof=1))
            t=float(g.mean())/(ab/math.sqrt(len(g))) if ab>0 else 0.
            if t>=DOVADA_T:bune[i]=round(t,2)
        return bune

    def interval(self,nume,durata):
        """Agregări la minut pentru ferestre mobile și pe ore pentru interiorul lor."""
        m=self.ultim['t']//M
        a=m-durata+1
        lo,hi=(a+59)//60,(m+1)//60
        total=[contori(),[[0,0.,0.] for _ in H],0]
        if lo<hi:
            for (b,) in self.c.execute("SELECT date FROM ore WHERE h>=? AND h<?",(lo,hi)):
                aduna(total,des(b))
            margini=[(a,lo*60-1),(hi*60,m)]
        else:
            margini=[(a,m)]
        for st,dr in margini:
            for (b,) in self.c.execute("SELECT date FROM rezumate WHERE m BETWEEN ? AND ?",(st,dr)):
                aduna(total,[*des(b),1])
        q,v,nr=total
        nr_direct=q['invatate']-q['recuperate']
        q['brier_fix']=round(q['scor_fix']/nr_direct,8) if nr_direct else None
        q.update(nume=nume,minute=durata,cadre=nr,**scor(q['invatate']-q['recuperate'],q['scor']))
        return q,[dict(minute=h,n=n,nimerite=round(100*k/n,3) if n else None,dovedit=self.bune.get(i),**scor(n,r)) for i,(h,(n,r,k)) in enumerate(zip(H,v))]

    def selectia(self,m):
        out=[]
        for durata in (60,1440,10080,43200):
            n,e,b,plus,minus,medie,urme=self.c.execute(
                """SELECT count(*),count(real),sum(real>0),sum(real>=20),sum(real<=-20),avg(real),
                   sum(statut IN ('fara_urma','refuz') AND real>=20)
                   FROM alegeri WHERE limita>? AND limita<=?""",(m-durata,m)).fetchone()
            out.append(dict(minute=durata,scadente=n,verificate=e,pozitive=b or 0,
                            plus20=plus or 0,minus20=minus or 0,medie=medie,noi=urme or 0))
        return out

    def raport(self):
        if not self.ultim:return {}
        m=self.ultim['t']//M
        intervals=[self.interval(n,k) for n,k in
            (("Ultima oră",60),("24 de ore",1440),("7 zile",10080),("30 de zile",43200))]
        exemple={}
        for (b,) in self.c.execute('SELECT date FROM cazuri WHERE m>? ORDER BY m DESC',(m-60,)):
            for v in des(b):
                key=v['statut'],v['net']>=0
                if key not in exemple or abs(exemple[key]['net'])<abs(v['net']):exemple[key]=v
        return dict(**{k:v for k,v in self.ultim.items() if k not in ('t','orare','recap')},
            t=self.ultim['t']//1000,sursa=self.sursa,samanta=self.ia('samanta'),semnale=self.ia('semnale',[]),trimise=self.ia('trimise',0),ferestre=[z[0] for z in intervals],
            selectia=self.selectia(m),orizonturi=intervals[1][1],luna=intervals[3][1],lectii=list(exemple.values()))

def scor(n,r):
    return dict(brier=round(r/n,8) if n else None,martor=.25 if n else None)

def aduna(total,parte):
    for k,v in parte[0].items():total[0][k]+=v
    for x,y in zip(total[1],parte[1]):
        for j,z in enumerate(y):x[j]+=z
    total[2]+=parte[2]
