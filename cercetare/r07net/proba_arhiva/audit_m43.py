"""Audit secundar M43 pentru o copie SQLite statică a simulării. Python 3.10+.
Fără scriere în DB, rețea, setări sau execuții. Nu utilizează cache-ul ori calibrarea M43.
python -B audit_m43.py COPIE.db --pana 2026-12-21T18:42:00Z
Până la ora aleasă inclusiv, pe cohorte de închidere. Nu reconstituie starea de atunci
dintr-o copie ulterioară cu revizii fără data disponibilității. Folosiți instantaneul contemporan.
"""
from collections import defaultdict, Counter
from decimal import Decimal
from pathlib import Path
from datetime import datetime
import argparse, json, sqlite3, math, importlib.util, hashlib
from contextlib import closing

ZI = 86400000
TIPURI = {"pnl_realizat", "comision_intrare", "comision_iesire", "finantare"}

def d(v):
    x = Decimal(str(v))
    if not x.is_finite():
        raise ValueError("Valoare nefinita")
    return x

def rezuma(rows):
    if not rows:
        return {"n": 0}
    p = [a["suma"] for a in rows]
    plus = [x for x in p if x > 0]
    minus = [x for x in p if x < 0]
    def med(v):
        return round(float(sum(v)/len(v)), 5) if v else None
    def semn(v):
        return int(v>0)-int(v<0)
    return dict(n=len(p), pnl_ultima_inchidere=round(float(sum(a['pnl'] for a in rows)), 4),
                jurnal_usd=round(float(sum(p)), 4), plus=len(plus), zero=p.count(0),
                procent_plus=round(100*len(plus)/len(p), 3),
                castig_mediu=med(plus), pierdere_medie=med(minus), medie=med(p),
                schimbari_semn=sum(semn(a['suma'])!=semn(a['pnl']) for a in rows),
                plus_devenit_minus=sum(a['suma']<0<a['pnl'] for a in rows),
                costuri_si_miscare={k:round(float(sum(a['parti'].get(k,0) for a in rows)),5) for k in sorted(TIPURI)})

def eticheta(why):
    for nume in ("învățare impusă","explorare","avantaj"):
        if f"[{nume}]" in why:
            return nume
    return "neclasificat"

def audit(c, pana):
    """Semnul se compară cu jurnalul în precizia stocată, înaintea rotunjirii pentru afișare."""
    c.execute("PRAGMA query_only=ON")
    c.execute("PRAGMA trusted_schema=OFF")
    tabele = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {"trades","jurnal_contabil"} <= tabele:
        raise ValueError("Lipsește jurnalul sau tabelul trades")
    leg = defaultdict(list)
    if "m43_legatura" in tabele:
        for i,sym,tip,ex,ts in c.execute("SELECT trade_id,simbol,tip,exercitiu_m35,ts FROM m43_legatura WHERE ts<=?", (pana,)):
            leg[i].append((sym,tip,ex))
    j = defaultdict(list)
    for i, sym, tip, suma, ts, nota in c.execute(
            "SELECT trade_id,simbol,tip,suma_usd,ts,nota FROM jurnal_contabil "
            "WHERE mod='simulare' AND trade_id IS NOT NULL AND ts<=? ORDER BY id", (pana,)):
        j[i].append((sym,tip,suma,ts,nota or ""))
    v = []
    for i,sym,xt,pnl,why in c.execute("SELECT id,symbol,exit_ts,pnl,why FROM trades "
                "WHERE mode='simulare' AND exit_ts IS NOT NULL AND exit_ts<=? ORDER BY exit_ts,id", (pana,)):
        a = dict(id=i,xt=xt,stare="jurnal_disponibil",grupa=eticheta(why or ""))
        v.append(a)
        if len(leg[i])>1 or (leg[i] and leg[i][0][0]!=sym):
            a["grupa"]="legatura_ambigua"
        elif leg[i]:
            _, tip, ex = leg[i][0]
            a["grupa"]="exercitiu_M35" if ex else (tip or "neclasificat")
        if pnl is None or not j[i]:
            a["stare"]="lipsa_pnl_sau_jurnal"
            continue
        if any(s!=sym or t not in TIPURI or not isinstance(valoare,(int,float)) or not math.isfinite(valoare)
               for s,t,valoare,_,_ in j[i]) or not isinstance(pnl,(int,float)) or not math.isfinite(pnl):
            a["stare"]="verificare_manuală"
            continue
        b=defaultdict(Decimal)
        for _,t,valoare,_,_ in j[i]:
            b[t]+=d(valoare)
        cnt=Counter(x[1] for x in j[i])
        if not {"comision_intrare","comision_iesire","pnl_realizat"} <= b.keys() or cnt["pnl_realizat"]!=cnt["comision_iesire"]:
            # Brokerul poate omite un brut exact zero. Nu îl presupunem.
            a["stare"]="jurnal_minim_incomplet"
            continue
        if b["comision_intrare"]>0 or b["comision_iesire"]>0:
            a["stare"]="comision_de_verificat"
            continue
        a.update(pnl=d(pnl), suma=sum(b.values()), parti=dict(b), fara_finantare="finantare" not in b,
                 refacut=any("reconstituit" in x[-1].lower() for x in j[i]))
    def raport(sub):
        bune=[a for a in sub if a["stare"]=="jurnal_disponibil"]
        return {"inchise":len(sub), "stare":dict(Counter(a["stare"] for a in sub)), "comparatie":rezuma(bune),
                "fara_rand_finantare_neconfirmate":sum(a["fara_finantare"] for a in bune),
                "cu_evenimente_reconstituite":sum(a["refacut"] for a in bune),
                "pe_tip":{g:rezuma([a for a in bune if a["grupa"]==g]) for g in sorted(set(a["grupa"] for a in bune))}}
    return {"pana_ms":pana, "toate":raport(v),
            "ferestre":{f"{n*24}h":raport([a for a in v if a["xt"]>pana-n*ZI]) for n in (1,3,14)},
            "statut":"DOAR DIAGNOSTIC. Suma jurnalizată poate fi incompletă. Verifică separat acoperirea finanțării, "
                     "integritatea execuțiilor, reconcilierile și datele de disponibilitate înainte de calibrare. "
                     "Acoperirea BTC este separată. Spreadul și alunecarea sunt deja în preț. Fără promovare."}

def control_perechi(c,pana,S,N):
    """Comparația schimbă doar numărătorul M43 pe aceleași ID-uri. Nu salvează calibrarea.
    Noționalul vechi rămâne intenționat același, inclusiv după reduceri. Rezultatul este diagnostic.
    """
    c.execute("PRAGMA query_only=ON")
    ep={e['id']:e for e in N.episoade(c.execute,"simulare",0,pana,pana)}
    original, corectat, excluse=[],[],Counter()
    for t in S.tranzactii(c):
        if t['t_iesire']>pana:
            continue
        x=ep.get(t['id'])
        if not x or not x['complet']:
            excluse[x['motiv'] if x else 'episod lipsă']+=1
            continue
        if not (math.isfinite(t['notional']) and t['notional']>0 and math.isfinite(t['pnl'])):
            excluse['valoare nevalidă']+=1
            continue
        original.append(t)
        corectat.append(dict(t,pnl=x['net'],net_pb=x['net']*10000/t['notional']))
    def rez(v):
        cal=S.calibreaza(v,pana)
        b=S.variante(v,cal)['B']
        return {"A_usd":round(math.fsum(t['pnl'] for t in v),4),
                "B_usd":round(math.fsum(t['pnl'] for t in v if t['est_pb'] is None or t['est_pb']>=S.PRAG_B_PB),4),
                "B_evitata":b["pierderi_evitate_usd"],"B_ratata":b["castiguri_ratate_usd"],
                "C_grupe_acceptate":sum(q['accepta'] for q in cal['grupe']),"C_grupe_calculate":len(cal['grupe'])}
    return {"n":len(original),"excluse":dict(excluse),"M43":rez(original),"control_M34":rez(corectat),
            "avertisment":"Retrospectiv, aceeași bază size × entry M43. Calibrare descriptivă numai în memorie. "
                          "Nu reprezintă un nou test al calibrării înghețate. Verifică separat lipsurile finanțării."}

def module_verificate(repo):
    # Încarcă exclusiv cele două componente pure inspectate, fără pornirea pachetului aplicației.
    for nume,h in (("selectie_m43","bfbb730c917121fe6359544df9f156de44141279ddbc54e591408da512e265b9"),
                   ("net_episod","3a167177cc9b29a305be3d4b068d097005f58ecd3acdef2c613c4959e77996fe")):
        p=repo/"pariuai"/(nume+".py")
        raw=p.read_bytes().replace(b"\r\n",b"\n")
        if hashlib.sha256(raw).hexdigest()!=h:
            raise ValueError(f"{nume} diferă de versiunea analizată 7db5877. Folosește copia reviziei pentru martor.")
        spec=importlib.util.spec_from_file_location(nume,p)
        mod=importlib.util.module_from_spec(spec)
        exec(compile(raw,str(p),"exec"),mod.__dict__)
        yield mod

def copie_stop(S,t,drum):
    """Descompunere algebrică valabilă numai pentru simulatorul liniar M43 existent.
    Primește un traseu validat de apelant. Nu corectează limitele simulatorului de preț.
    """
    a=S.simuleaza(t,drum,1.0)
    b=S.simuleaza(t,drum,S.FACTOR_STOP)
    if not a or not b or a["notional"]<=0:
        return None
    control=S.simuleaza(dict(t,notional=b["notional"]),drum,1.0)
    if not math.isclose(a["risc_initial"],b["risc_initial"],abs_tol=1e-8):
        raise ValueError("risc diferit")
    return dict(A=a["pnl"], A_mic=control["pnl"], B=b["pnl"], marime=control["pnl"]-a["pnl"],
                stop_la_aceeasi_marime=b["pnl"]-control["pnl"], factor_marime=b["notional"]/a["notional"])

def main():
    pa=argparse.ArgumentParser(description=__doc__)
    pa.add_argument("copie",type=Path)
    pa.add_argument("--pana",required=True)
    pa.add_argument("--repo",type=Path,help="Opțional, copia 7db5877 pentru comparația pe aceleași închideri")
    arg=pa.parse_args()
    dt=datetime.fromisoformat(arg.pana.replace("Z","+00:00"))
    if dt.tzinfo is None:
        pa.error("Folosește fusul orar explicit")
    p=arg.copie.resolve(strict=True)
    if any(Path(str(p)+ext).exists() for ext in ("-wal","-shm","-journal")):
        pa.error("Copia trebuie să fie statică și completă, produsă cu SQLite backup.")
    with closing(sqlite3.connect(p.as_uri()+"?mode=ro&immutable=1",uri=True)) as c:
        limita=int(dt.timestamp()*1000)
        out=audit(c,limita)
        if arg.repo:
            out["control_perechi"]=control_perechi(c,limita,*module_verificate(arg.repo))
        print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()
