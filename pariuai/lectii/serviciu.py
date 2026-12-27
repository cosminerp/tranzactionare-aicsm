"""Proces local, fără rețea sau cale de întoarcere spre deciziile Curajos."""
import json
import os
import shutil
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..plasa.__main__ import Lacat, _parinte_viu
from .istoric import analiza
from .motor import Motor, M, cod, samanta
from .panou import pagina

COSTURI = ("Scenariu de cercetare la 1.500 USD virtuali. Intrare la următoarea captură de minut, "
           "apoi ieșire la termen. Prețurile de cumpărare și vânzare includ diferența dintre ele. "
           "La fiecare operațiune aplicăm 0,05% comision și 0,01% alunecare. "
           "Finanțarea se aproximează din ratele orare observate între minute. "
           "Cerem volum suficient la primul nivel pe ambele părți ale drumului. "
           "Nu verificăm loturile, locul la coadă, marja sau lichidarea. Prețurile nu sunt garantate.")
RAPORT = 'Cum_invata_Pascal.html'
REZERVA = 4 * 1024**3             # baza ajunge la circa 1,2 GB la 200 de piețe (nouă zile de minute); lecțiile se opresc cu mult înainte să rămână contul fără loc

def scrie(cale, text):
    tmp=cale.with_name("."+cale.name+".tmp")
    tmp.write_text(text,encoding="utf-8")
    tmp.replace(cale)

def citeste(cale):
    try:
        x=json.loads(cale.read_text(encoding="utf-8"))
        return x if isinstance(x,dict) else {}
    except (OSError,ValueError):
        return {}

def marcaj(cale,acum_ms):
    d=citeste(cale)
    if d.get("versiune")!=1:
        return None
    t=int(d['scris_la'])*1000
    if not 0<=acum_ms-t<=90000:return None
    ie={}
    for rand in d['randuri']:
        v=dict(zip(d['coloane'],rand))
        pret=v['pret']
        ie[v['piata']]=[pret,pret,0,0,None,v['se_poate']==1,t]
    return dict(t=t,piete=ie,evenimente=[],ceas_real=True,recuperat=acum_ms-t>15000)

def consuma(a, rad, acum_ms):
    """Preluare exclusiv din coada proprie, în ordine. Ștergem numai după tranzacție."""
    cont=0
    cale=rad/"intrari"
    probleme=[]
    for f in sorted((p for p in cale.glob("*.json") if p.stem.isdigit()),key=lambda p:int(p.stem)):
        if f.is_symlink() or not f.is_file():continue
        t=int(f.stem)
        if t>acum_ms:
            probleme.append("Captură datată în viitor. Aștept verificarea ceasului.")
            break
        if shutil.disk_usage(rad).free<REZERVA:
            probleme.append("Spațiu liber sub 4 GB. Învățarea așteaptă.")
            break
        try:
            d=json.loads(f.read_text(encoding="utf-8"))
            if not isinstance(d,dict) or t!=d.get("t") or not isinstance(d.get("evenimente",[]),list):
                raise ValueError("Format sau oră incorectă")
            d.update(ceas_real=True,recuperat=acum_ms-t>15000)
            nou=a.pas(d)
        except (ValueError,TypeError,KeyError,OverflowError,IndexError):
            f.rename(f.with_suffix(".invalid-"+str(time.time_ns())))
            probleme.append("Captură invalidă păstrată pentru verificare.")
            continue
        if nou or a.ultim.get("t")==t or a.c.execute("SELECT 1 FROM cadre WHERE t=? AND m=?",(t,t//M)).fetchone():
            f.unlink()
        else:
            f.rename(f.with_suffix(".tardiv-"+str(time.time_ns())))
            probleme.append("Minut deja depășit. Copia diferită a fost izolată.")
        cont+=int(nou)
    return cont,probleme

class Vecin:
    """Analistul tranzacțiilor (pariuai/analist) lucrează în același proces, câteva secunde pe zi. O greșeală a lui nu atinge lecțiile: se scrie lângă datele lui și se reia peste un sfert de oră."""
    def __init__(self,date):
        self.date,self.a,self.urm=date,None,0.

    def minut(self,acum):
        if acum<self.urm:return
        self.urm=acum+60
        try:
            if self.a is None:
                from ..analist.serviciu import Analist
                self.a=Analist(self.date)
            self.a.minut(acum)
        except Exception:
            self.inchide()
            self.urm=acum+900
            (self.date/"analist").mkdir(parents=True,exist_ok=True)
            scrie(self.date/"analist"/"ultima_eroare.txt",traceback.format_exc())

    def inchide(self):
        a,self.a=self.a,None
        if a is not None:
            try:a.inchide()
            except Exception:pass


class Resurse:
    def __init__(self):
        self.t,self.cpu=time.monotonic(),time.process_time()

    def citire(self):
        acum,cpu=time.monotonic(),time.process_time()
        procent=round(100*(cpu-self.cpu)/max(.001,acum-self.t),2)
        self.t,self.cpu=acum,cpu
        mem=None
        try:
            if sys.platform=="win32":
                import ctypes as c
                from ctypes import wintypes as w
                class Memorie(c.Structure):
                    _fields_=[("cb",w.DWORD),("faults",w.DWORD),("maxim",c.c_size_t),
                              ("lucru",c.c_size_t),("altele",c.c_size_t*6)]
                m=Memorie()
                m.cb=c.sizeof(m)
                kernel=c.WinDLL("kernel32")
                kernel.GetCurrentProcess.restype=w.HANDLE
                proc=c.WinDLL("psapi").GetProcessMemoryInfo
                proc.argtypes=[w.HANDLE,c.POINTER(Memorie),w.DWORD]
                if proc(kernel.GetCurrentProcess(),c.byref(m),m.cb):mem=m.lucru
            elif sys.platform=="linux":
                mem=int(Path("/proc/self/statm").read_text().split()[1])*os.sysconf("SC_PAGE_SIZE")
        except Exception:
            pass
        return dict(cpu=procent,ram=round(mem/1e6,1) if mem else None,fire=os.cpu_count(),
                    gpu="Acest model folosește procesorul. Nu rezervă memorie video.")

def stare(a,acum,istoric,resurse,alerte=(),demo=False):
    d=a.raport() or dict(t=None,sursa=a.sursa)
    note=list(alerte)
    if d.get('lipsesc_minute'):
        note.append(f"Minute fără captură între prima și ultima observație: {d['lipsesc_minute']}.")
    if d.get("din_urma"):
        note.append("Ultimul minut a fost recuperat. Aștept o observație la timp pentru clasament.")
    if d.get("t") and not 0<=acum-d["t"]<=90:
        d["clasament"]=[]
    d.update(acum=acum,istoric=istoric,resurse=resurse,alerta=" ".join(note),demo=demo,
             costuri=COSTURI if a.sursa=="captura" else "Lipsesc prețurile de execuție. Nu calculăm dolari.",
             acoperire="Acoperim piețele din fluxul Curajos. Un refuz cere o dovadă explicită. "
             "Lipsa unei urme nu dovedește că Pascal nu a analizat piața. La mai multe evenimente "
             "pe același sens, intrarea are prioritate, apoi refuzul."
             + (" Modelul a pornit cu ce se putea învăța din date reale vechi, 1 iulie – 14 octombrie 2026, "
                "la termenele de la 5 minute la 12 ore. Notele de aici se dau numai pe prognoze făcute la timp, pe viu." if d.get("samanta") else ""))
    return d

def publica(rad,d):
    scrie(rad/'stare.json',cod(d))
    if d.get('sursa')=='captura' and not d.get('demo'):
        acum=1000*d['acum']
        scrie(rad/'semnale.json',cod(dict(versiune=1,scris_la=d['acum'],semnale=[s for s in d.get('semnale') or [] if s['t']<=acum<s['valabil_pana']])))
    scrie(rad/RAPORT,pagina(d))
    if d.get("t"):
        ora=d["t"]//3600
        dos=rad/"ore"
        dos.mkdir(exist_ok=True)
        fis=dos/f"{ora}.json"
        rez={k:d.get(k) for k in ("t","actualizari","total","valide","pierdute","ferestre","orizonturi","selectia","sursa")}
        if not fis.exists():
            for f in dos.glob("*.json"):
                if f.stem.isdigit() and int(f.stem)<ora-31*24:
                    f.unlink()
        scrie(fis,cod(rez))

def executa(date,o_data=False,parinte=None,redus=False):
    sursa="marcaje" if redus else "captura"
    rad=date/"lectii"
    if redus:rad=rad/"marcaje"
    rad.mkdir(parents=True,exist_ok=True)
    activ=rad/"activ"
    viu=_parinte_viu(parinte) if parinte else (lambda:True)
    lacat=Lacat(rad/"proces.lock")
    a=vecin=None
    try:
        for _ in range(10 if parinte else 1):
            if lacat.incuie():break
            if parinte:time.sleep(.6)
        else:return 3
        res=Resurse()
        a=Motor(rad/"invatare.sqlite",sursa,samanta() if sursa=="captura" else None)
        ist=citeste(rad/"istoric.json")
        vecin=Vecin(date)
        oper=None
        ultima=0
        precedent=None
        with ThreadPoolExecutor(1,thread_name_prefix="istoric") as pool:
            while viu() and (not parinte or activ.is_file()):
                ms=time.time_ns()//1_000_000
                acum=ms//1000
                alerte=[]
                schimbat=False
                try:
                    if oper is None and ist.get('ora')!=acum//3600:
                        oper=pool.submit(analiza,date,acum)
                        ora=acum//3600
                    if oper is not None and (oper.done() or o_data):
                        try:ist=oper.result()
                        except Exception as e:
                            ist=dict(stare="indisponibil",text=f"Citirea arhivei a eșuat ({type(e).__name__}).")
                        ist["ora"]=ora
                        oper=None
                        schimbat=True
                        scrie(rad/"istoric.json",cod(ist))
                    if shutil.disk_usage(rad).free<REZERVA:
                        alerte.append("Spațiu liber sub 4 GB. Învățarea așteaptă.")
                    elif redus:
                        f=marcaj(date/"curajos"/"piete_acum.json",ms)
                        if f:schimbat=a.pas(f) or schimbat
                        else:alerte.append("Lipsește un tabel recent de prețuri.")
                    else:
                        n,alerte=consuma(a,rad,ms)
                        schimbat=schimbat or bool(n)
                        cap=citeste(rad/"captura.json")
                        if cap.get("erori_disc",0):alerte.append(f"Erori la scrierea capturilor: {cap['erori_disc']}.")
                        if cap.get("pierdute",0)>a.ultim.get("pierdute",0):alerte.append("Capturi sau evenimente pierdute după ultimul minut citit.")
                        if not activ.is_file():alerte.append("Captura automată nu este activată.")
                    if schimbat or o_data or acum-ultima>=60 or precedent!=alerte:
                        d=stare(a,int(time.time()),ist,res.citire(),alerte)
                        publica(rad,d)
                        ultima,precedent=acum,alerte
                    vecin.minut(acum)
                    if o_data:return 0
                except Exception:
                    scrie(rad/"ultima_eroare.txt",traceback.format_exc())
                    if o_data:raise
                    time.sleep(2)
                time.sleep(2)
    finally:
        if vecin:vecin.inchide()
        if a:a.inchide()
        lacat.f.close()
    return 0
