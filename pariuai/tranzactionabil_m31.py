"""Estimări pentru contracte perpetue liniare USD. Nu trimite ordine.
Preț de intrare la o oră după calcul. Orizont de deținere 6 ore.
"""
import numpy as np

ORA = 3600
ZI = 24 * ORA
COST = 30.0  # scenariu dus-întors în puncte de bază, inclusiv 10 pb pentru spread
REZERVA = 20.0  # în proba cu cotații, spreadul e cuprins deja în bid și ask


def esantioane(ist, la):
    """Fără completarea golurilor. Datele de piață sunt sincronizate la aceeași închidere UTC."""
    # Pentru fiecare oră din zi folosim aceeași fază a grilei de 6 ore ca acum.
    orar = np.arange(la-156*ZI, la+1, ORA)
    coduri = sorted(k for k in ist if k.startswith("PF_") and k.endswith("USD"))
    if not coduri:
        return None
    pret = np.full((len(orar), len(coduri)), np.nan)
    for j,k in enumerate(coduri):
        pret[:,j] = [ist[k].get(int(t)-ORA, np.nan) for t in orar]
    pret[~np.isfinite(pret) | (pret <= 0)] = np.nan
    x = np.log(pret)
    def rand(h):
        r = x - np.roll(x,h,axis=0)
        r[:h] = np.nan
        return r
    r1, r6, r24, r72 = [rand(n) for n in (1,6,24,72)]
    cumul = np.cumsum(np.isfinite(x),axis=0)
    ok = cumul[73:]-cumul[:-73] == 73
    valid = np.zeros_like(pret,dtype=bool)
    valid[73:] = ok
    v = np.cumsum(np.nan_to_num(r1)**2,axis=0)
    vol = np.sqrt(np.maximum(0,(v - np.roll(v,24,axis=0))/24)).clip(.0004,.12)
    total = np.sum(np.isfinite(r6),axis=1).clip(1)
    amplit = np.sum(np.nan_to_num(r6).clip(-.08,.08),axis=1)/total
    breadth = np.sum(r6>0,axis=1)/total
    valid &= total[:,None] >= 5
    i,j = np.nonzero(valid & (((la-orar)%(6*ORA))==0)[:,None])
    v = vol[i,j]
    b = 2*breadth[i]-1
    m = amplit[i]/.01
    r = r6[i,j]/(v*np.sqrt(6))
    z = r24[i,j]/(v*np.sqrt(24))
    w = np.log(v/.005)
    a = 2*np.pi*(orar[i]//ORA%24)/24
    f = np.column_stack((np.ones(len(i)),r1[i,j]/v,r,z,r72[i,j]/(v*np.sqrt(72)),w,
                         m,b,r-m,r*b,z*b,w*r,w*z,np.abs(r),r*z,np.cos(a),np.sin(a),
                         ((orar[i]//ZI+3)%7>=5).astype(float))).clip(-6,6)
    y = np.full(len(i),np.nan)
    fer = np.flatnonzero(i+7<len(orar))
    fer = fer[cumul[i[fer]+7,j[fer]]-cumul[i[fer],j[fer]] == 7]
    y[fer] = (pret[i[fer]+7,j[fer]]/pret[i[fer]+1,j[fer]]-1)*1e4
    return orar[i], np.array(coduri)[j], f, y


def estimeaza(f, y, curent):
    """Regresie ridge multi-obiectiv. Se estimează și mișcările incapabile să acopere costul."""
    clase = np.column_stack((y < -COST, abs(y)<=COST, y > COST)).astype(float)
    tinte = np.column_stack((clase, y.clip(-500,500)))
    l2 = np.eye(f.shape[1])*len(f)*.004
    l2[0,0] = 0
    coef = np.linalg.solve(f.T@f+l2,f.T@tinte)
    rez = curent@coef
    p = rez[:,:3].clip(.001,1)
    p /= p.sum(axis=1,keepdims=True)
    return p, rez[:,3], clase.mean(axis=0)


def alegeri(p, brut):
    return np.where((p[:,2]>.5)&(brut>COST),1,np.where((p[:,0]>.5)&(brut < -COST),-1,0))


def pe_momente(ore, profit):
    """Fiecare moment de intrare are același buget teoretic, împărțit între semnale."""
    if not len(ore):
        return None
    _, ix = np.unique(ore,return_inverse=True)
    return float(np.mean(np.bincount(ix, weights=profit)/np.bincount(ix)))


def studiaza(ist, la):
    e = esantioane(ist, la)
    if e is None:
        return {}
    t, chei, f, y = e
    verificari, observatii, baza, profit, ferestre, ore = [], [], [], [], [], []
    proiectii = {}
    for j in (4,3,2,1,0):
        start = la-j*7*ZI
        invata = (t>=start-120*ZI)&(t+7*ORA<start)&np.isfinite(y)
        test = (t==la) if j==0 else ((t>=start)&(t<start+7*ZI)&np.isfinite(y))
        if invata.sum()<1000 or not test.any():
            continue
        p, brut, reper = estimeaza(f[invata],y[invata],f[test])
        sens = alegeri(p,brut)
        if j==0:
            proiectii = {str(k):dict(jos=float(v[0]),neutru=float(v[1]),sus=float(v[2]),
                                     brut=float(b),sens=int(s))
                         for k,v,b,s in zip(chei[test],p,brut,sens)}
            continue
        r = y[test]
        cls = np.column_stack((r < -COST, abs(r)<=COST, r>COST)).astype(float)
        verificari.extend(np.sum((p-cls)**2,axis=1))
        baza.extend(np.sum((reper-cls)**2,axis=1))
        observatii.extend(np.argmax(p,axis=1)==np.argmax(cls,axis=1))
        a = sens!=0
        net = sens[a]*r[a]-COST
        profit.extend(net)
        ore.extend(t[test][a])
        ferestre.append(dict(inceput=start,n=len(r),selectate=len(net),
                             net_pb=round(float(net.mean()),2) if len(net) else None))
    if not verificari:
        return {}
    n = len(profit)
    medie = float(np.mean(profit)) if n else None
    return dict(ora=int(la),probe=len(verificari),precizie=float(np.mean(observatii)),
                brier=float(np.mean(verificari)),reper=float(np.mean(baza)),cost=COST,
                selectate=n,momente=len(set(ore)),ferestre=ferestre,pe_moment_pb=pe_momente(ore,profit),
                medie_pb=medie,stres_pb=medie-COST if n else None,
                pozitive=int(np.sum(np.array(profit)>0)),estimari=proiectii)

SCHEMA_EXECUTIE = """
CREATE TABLE IF NOT EXISTS proba_6h(
 id TEXT, ora INTEGER, emis REAL, sens INTEGER, sus REAL, jos REAL, neutru REAL, brut REAL,
 intrare REAL, bid0 REAL, ask0 REAL, iesire REAL, bid1 REAL, ask1 REAL, lung REAL, scurt REAL,
 stare TEXT NOT NULL DEFAULT 'programat', PRIMARY KEY(id,ora));
CREATE INDEX IF NOT EXISTS proba_scadenta ON proba_6h(stare,ora);
CREATE INDEX IF NOT EXISTS proba_pe_ora_m32 ON proba_6h(ora,stare,sens,lung,scurt);
"""


def urmareste(db, model, piete, acum):
    """Înregistrare înainte de ora de intrare. După o pauză nu se inventează execuții retrospective."""
    ora = model.get("ora",0)
    if 0 <= acum-ora < ORA:
        db.executemany("""INSERT OR IGNORE INTO proba_6h(id,ora,emis,sens,sus,jos,neutru,brut)
                       VALUES(?,?,?,?,?,?,?,?)""",
                       [(k,ora,acum,v["sens"],v["sus"],v["jos"],v["neutru"],v["brut"])
                        for k,v in model.get("estimari",{}).items()])
    q = {m["id"]:m for m in piete if m.get("activ") and m.get("tip")=="Derivate"
         and 0 < m.get("bid",0) <= m.get("ask",0) and 0 <= acum-m.get("ts",0) <= 120}
    for st, decalaj in (("programat",ORA),("deschis",7*ORA)):
        db.execute("UPDATE proba_6h SET stare='ratat' WHERE stare=? AND ora<?",
                   (st,acum-decalaj-300))
        for k,t,b0,a0 in db.execute("SELECT id,ora,bid0,ask0 FROM proba_6h WHERE stare=? AND ora<=?",
                                    (st,acum-decalaj)).fetchall():
            m = q.get(k)
            if not m or not 0 <= m["ts"]-t-decalaj <= 300:
                continue
            b,a = m["bid"],m["ask"]
            if st=="programat":
                db.execute("UPDATE proba_6h SET stare='deschis',intrare=?,bid0=?,ask0=? WHERE id=? AND ora=?",
                           (m["ts"],b,a,k,t))
            else:
                lung = (b/a0-1)*1e4 - REZERVA
                scurt = (1-a/b0)*1e4 - REZERVA
                db.execute("""UPDATE proba_6h SET stare='inchis',iesire=?,bid1=?,ask1=?,lung=?,scurt=?
                           WHERE id=? AND ora=?""",(m["ts"],b,a,lung,scurt,k,t))
    # Un singur parcurs pe ore. Ambele medii au exact aceleași selecții decontabile.
    return sumar_proba(db, acum)


def sumar_proba(db, acum):
    rand = db.execute("""
        WITH pe_ora AS (
          SELECT ora,COUNT(*) n,SUM(stare='inchis') gata,SUM(stare='inchis' AND sens=0) abt,
                 SUM(stare='ratat') ratate,SUM(stare IN ('deschis','programat')) in_curs,
                 SUM(stare='inchis' AND sens=0 AND lung<=0 AND scurt<=0) fara,
                 SUM(stare='inchis' AND sens IN (-1,1)) alese,
                 SUM(CASE WHEN stare='inchis' THEN CASE sens WHEN 1 THEN lung WHEN -1 THEN scurt END END) suma,
                 COUNT(CASE WHEN stare='inchis' THEN CASE sens WHEN 1 THEN lung WHEN -1 THEN scurt END END) valide
          FROM proba_6h WHERE ora BETWEEN ? AND ? GROUP BY ora)
        SELECT SUM(n), SUM(gata), SUM(abt), SUM(ratate), SUM(valide), SUM(suma)*1.0/NULLIF(SUM(valide),0),
               SUM(fara), SUM(valide>0), AVG(suma*1.0/NULLIF(valide,0)), SUM(in_curs),
               SUM(valide>0 AND (in_curs+ratate+alese-valide)>0), SUM(alese-valide),
               SUM(valide>0 AND in_curs+ratate+alese-valide=0),
               AVG(CASE WHEN in_curs+ratate+alese-valide=0 THEN suma*1.0/NULLIF(valide,0) END)
        FROM pe_ora""", (acum-30*ZI,acum)).fetchone()
    chei = ("total","verificate","abtineri","lipsa","selectate","medie_pb","fara_miscare","momente",
            "pe_moment_pb","in_curs","ore_partiale","net_lipsa","ore_complete","pe_ora_completa_pb")
    r = {k:(v if k.endswith("_pb") else int(v or 0)) for k,v in zip(chei,rand)}
    return dict(r, provizoriu=bool(r["in_curs"] or r["lipsa"] or r["net_lipsa"]),
                interval_zile=30, rezerva_pb=REZERVA, tip="estimare bid/ask", unitate="pb")


class UrmatorulPas:
    """Probabilitatea următoarei schimbări a mijlocului bid/ask observat, cel mult 60 s.
    Învață din sensurile succesive, din spread și din participarea restului pieței.
    Prognosticul este evaluat înainte de actualizare. Fără legătură cu execuția.
    """
    def __init__(self, cale):
        import json
        self.cale = cale
        self.memorie = {}
        self.scor = [0, 0, 0., 0, 0, 0.]
        self.ultim = {}
        self.stare = {}
        self.salvat = 0
        self.eroare = None
        try:
            if cale.is_file():
                d = json.loads(cale.read_text(encoding="utf-8"))
                if d.get("versiune")==1 and len(d["scor"])==6:
                    self.memorie, self.scor = d["memorie"], d["scor"]
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            self.eroare = "Istoricul rapid nu a putut fi restaurat"

    def pas(self, sec, simboluri, mid, spr, noi, stamp):
        import json
        val = {}
        for i in np.flatnonzero(noi & np.isfinite(mid) & (mid>0) & np.isfinite(spr) & (spr>=0)
                                & (stamp>sec-4) & (stamp<=sec+1)):
            k = simboluri[i]
            vechi = self.ultim.get(k)
            if vechi and (sec<=vechi[0] or stamp[i]<=vechi[1]):
                continue
            if vechi and sec-vechi[0]>60:
                vechi = None
            if vechi and mid[i]==vechi[2]:
                continue
            val[k] = (float(mid[i]),float(spr[i]),float(stamp[i]),vechi)
        miscari = {k:int(px>v[2]) for k,(px,_,_,v) in val.items() if v}
        total = sum(miscari.values())
        s = self.scor
        for k,y in miscari.items():
            px,sp,_,v = val[k]
            _,_,p0,sp0,_,chei,prob = v
            # Nu contabilizăm prețuri lipsă, expirate sau neschimbate drept predicții reușite.
            if prob is not None:
                s[0]+=1
                s[1]+=int((prob>.5)==bool(y)) if prob!=.5 else .5
                s[2]+=(prob-y)**2
                if abs(prob-.5)>=.1:
                    lung = prob>.5
                    r = (px*(1-sp/2)/(p0*(1+sp0/2))-1 if lung else 1-px*(1+sp/2)/(p0*(1-sp0/2)))
                    s[3]+=1
                    s[4]+=int(r*1e4>REZERVA)
                    s[5]+=r*1e4-REZERVA
                for c in chei:
                    a,n = self.memorie.get(c,(0.,0.))
                    self.memorie[c] = [a*.998+y,n*.998+1.]
        # Se calculează toate predicțiile numai după verificarea lotului deja ajuns.
        for k,(px,sp,ts,v) in val.items():
            if not v:
                self.ultim[k] = (sec,ts,px,sp,None,(),None)
                continue
            y = miscari[k]
            participare = (total-y)/(len(miscari)-1) if len(miscari)>=8 else .5
            piata = 1 if participare>.6 else -1 if participare<.4 else 0
            ctx = f"{v[4]}:{y}:{piata}:{int(sp>.0005)}"
            chei = ("*:"+ctx,k+":"+ctx)
            a,n = self.memorie.get(chei[0],(0.,0.))
            b,m = self.memorie.get(chei[1],(0.,0.))
            p = (b+40*((a+20)/(n+40)))/(m+40)
            self.ultim[k] = (sec,ts,px,sp,y,chei,p)
        active = {k:v[6] for k,v in self.ultim.items() if v[6] is not None and 0<=sec-v[0]<=60}
        self.stare = dict(ts=sec,noi=len(miscari),active=len(active),verificate=s[0],
                          precizie=s[1]/s[0] if s[0] else None,brier=s[2]/s[0] if s[0] else None,
                          ferme=s[3],pozitive=s[4],net_pb=s[5]/s[3] if s[3] else None,
                          eroare=self.eroare,prognoze=active)
        if sec-self.salvat>=60:
            self.salvat = sec
            tmp = self.cale.with_suffix(".tmp")
            try:
                tmp.write_text(json.dumps(dict(versiune=1,memorie=self.memorie,scor=s),
                                          allow_nan=False,separators=(",",":")),encoding="utf-8")
                tmp.replace(self.cale)
                self.eroare = None
            except OSError:
                self.eroare = "Salvarea modelului rapid se reîncearcă"
