"""M31. Observator în motorul existent. Nu creează ordine și nu depinde de pornirea monitorului."""
import json
import logging
import os
import sqlite3
import subprocess
from pathlib import Path
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing

from . import kraken_public_m31 as k
from .analogii_m31 import estima, motiv, H
from .paznic_m31 import LIMITA
from .tranzactionabil_m31 import SCHEMA_EXECUTIE, urmareste

LOG = logging.getLogger(__name__)
SCHEMA = """
CREATE TABLE IF NOT EXISTS serii(id TEXT PRIMARY KEY, ora INTEGER, bare TEXT);
CREATE TABLE IF NOT EXISTS lectii(
 id TEXT, ora INTEGER, emis REAL, p REAL, sens INTEGER, cost REAL, pret REAL, motiv TEXT,
 rezultat REAL, verificat REAL, PRIMARY KEY(id,ora));
CREATE INDEX IF NOT EXISTS asteptare ON lectii(id,ora) WHERE verificat IS NULL;
CREATE INDEX IF NOT EXISTS recente ON lectii(verificat);
"""


def invata(db, cheie, serie, acum):
    """Închide inclusiv refuzurile. Numai prețul de la ora exactă, niciodată următorul disponibil."""
    preturi = {t + 3600: pret for t, pret in serie}
    for ora, pret, emis in db.execute("SELECT ora,pret,emis FROM lectii WHERE id=? AND verificat IS NULL "
                                      "AND ora<=?", (cheie, acum - H * 3600)).fetchall():
        tinta = ora + H * 3600
        if tinta in preturi and emis < tinta <= acum:
            db.execute("UPDATE lectii SET rezultat=?,verificat=? WHERE id=? AND ora=?",
                       ((preturi[tinta] / pret - 1) * 1e4, acum, cheie, ora))
    # Recalibrare pe ultimele 30 zile terminate UTC. Regularizare spre corecție zero.
    zi = int(acum // 86400) * 86400
    n, eroare = db.execute("SELECT COUNT(*),SUM((rezultat>0)-p) FROM lectii WHERE id=? AND verificat>=? "
                           "AND verificat<? AND rezultat<>0", (cheie, zi - 30 * 86400, zi)).fetchone()
    return max(-.08, min(.08, (eroare or 0.) / (n + 100))) if n >= 24 else 0.


def inscrie(db, m, a, acum):
    if a and 0 <= acum - a["inchidere"] < 3600:
        db.execute("INSERT OR IGNORE INTO lectii(id,ora,emis,p,sens,cost,pret,motiv) VALUES(?,?,?,?,?,?,?,?)",
                   (m["id"], a["inchidere"], acum, a["p"], a["sens"], a["cost"], a["pret"], m["motiv"]))


def regim(serie):
    """ADWIN pe amplitudinea randamentelor. Date deja închise, fără permisiune de ordin."""
    import math
    try:
        from river.drift import ADWIN
    except ImportError:
        return None
    d = ADWIN(delta=.002)
    ultima = None
    for (t0, p0), (t1, p1) in zip(serie[:-1],serie[1:]):
        if t1-t0 == 3600:
            d.update(min(1., abs(math.log(p1/p0)) * 20))
            if d.drift_detected:
                ultima = t1 + 3600
    return dict(ultima=ultima, fereastra=int(d.width))


def episoade(con, acum):
    """Același jurnal net ca în monitor. Nu includem fluxuri incomplete sau încă nematurizate."""
    cap = int(acum * 1000)
    start = (cap // 86400000 - 13) * 86400000
    return con.execute("""SELECT t.entry_ts,t.exit_ts,t.side,
        CASE WHEN t.why LIKE '%[avantaj]%' THEN 'avantaj'
             WHEN t.why LIKE '%[explorare]%' THEN 'explorare'
             WHEN t.why LIKE '%impus%' THEN 'impus' ELSE 'altele' END,
        SUM(j.suma_usd)
        FROM trades t JOIN jurnal_contabil j ON j.trade_id=t.id AND j.mod=t.mode AND j.ts<=?
        AND j.tip IN ('pnl_realizat','finantare','comision_intrare','comision_iesire')
        WHERE t.mode='simulare' AND t.exit_ts BETWEEN ? AND ? GROUP BY t.id
        HAVING SUM(j.tip='comision_intrare')>0 AND SUM(j.tip='pnl_realizat')=SUM(j.tip='comision_iesire')
        AND SUM(j.tip='comision_iesire')>0 AND COUNT(j.suma_usd)=COUNT(*) AND SUM(j.simbol IS NOT t.symbol)=0
        AND SUM(typeof(j.suma_usd) NOT IN ('real','integer'))=0 ORDER BY t.exit_ts,t.id""",
        (cap, start, cap)).fetchall()


def bilant(rows):
    plus = [v for *_,v in rows if v>0]
    minus = [-v for *_,v in rows if v<0]
    castig = sum(plus)/len(plus) if plus else 0
    pierdere = sum(minus)/len(minus) if minus else 0
    net = sum(plus)-sum(minus)
    return dict(n=len(rows), net=round(net,2), castig=castig, pierdere=pierdere,
                raport=castig/pierdere if pierdere else None,
                prag=pierdere/(castig+pierdere) if pierdere and castig else None,
                rata=len(plus)/len(rows) if rows else None,
                factor=sum(plus)/sum(minus) if minus else None,
                medie=net/len(rows) if rows else None)


def frana(rows):
    """Risc redus pentru un grup cu pierderi. Niciodată multiplicare în încercarea de a recupera."""
    b = bilant(rows)
    if b["n"] < 30 or b["medie"] >= 0 or b["factor"] is None:
        return 1.
    return max(.35, min(1., (b["factor"]*b["n"]+20)/(b["n"]+20)))


def verificare_risc(rows):
    # Reconstituire la momentul fiecărei intrări, fără rezultate cunoscute ulterior.
    # Nu schimbă stopurile și nu reinvestește profitul ipotetic.
    alese = [r for r in rows if r[3] == "avantaj"]
    sim = []
    for r in alese:
        factor = frana([v for v in alese if v[1] < r[0] and v[2] == r[2]])
        sim.append((*r[:4],r[4]*factor))
    baza, test = bilant(alese), bilant(sim)
    admis = (len(sim)>=100 and test["net"] > baza["net"] and
             (test["raport"] or 0) > (baza["raport"] or 0))
    return dict(admis=admis,n=len(sim),baza=baza["net"],test=test["net"])


def norm(nume):
    return nume.split(":")[0].removeprefix("PF_").replace("/", "").replace("XBT", "BTC").upper()


def sumar(db):
    n, bune, brier, excluse, ramase = db.execute(
        """SELECT COUNT(rezultat), SUM((rezultat*sens)>0),AVG((p-(rezultat>0))*(p-(rezultat>0))),
        SUM(verificat IS NOT NULL AND motiv<>'Candidat pentru verificare'),SUM(verificat IS NULL)
        FROM lectii WHERE rezultat IS NULL OR rezultat<>0""").fetchone()
    return dict(n=n, corecte=bune or 0, brier=brier, refuzuri=excluse or 0, asteptare=ramase or 0)


class Tendinte:
    """Studiu pe toate clasele. Învață din două fotografii consecutive, fără să deschidă ordine.

    Estimăm P(sus | mișcare nenulă) pe următoarea citire. Frecvențe regularizate,
    cu memorie exponențială pe tip de instrument, impuls și ecart. Păstrăm și
    eroarea martorului pe exact aceleași observații. Nu învățăm din goluri.
    """
    def __init__(self, db):
        db.execute("CREATE TABLE IF NOT EXISTS tendinte31(id INTEGER PRIMARY KEY, stare TEXT NOT NULL)")
        row = db.execute("SELECT stare FROM tendinte31 WHERE id=1").fetchone()
        date = json.loads(row[0]) if row else {}
        self.reguli = date.get("reguli", {})
        self.scor = date.get("scor", dict(n=0, brier=0., martor=0., stationare=0))
        self.ultime = date.get("ultime", {})
        self.rezumat = {}

    def pas(self, db, piete, acum):
        actuale = {}
        for m in piete:
            t, p = m.get("ts"), m.get("mid")
            if m.get("activ") and t and p and p > 0 and -5 <= acum-t <= 90 and "spread" in m:
                actuale[m["id"]] = m
        # Faza 1. Închidem prognozele fixate înainte de citirea curentă.
        noi, grupe = {}, {}
        for k, m in actuale.items():
            t, p = m["ts"], m["mid"]
            vechi = self.ultime.get(k)
            if vechi and t <= vechi[0]:
                continue
            context = "start"
            if vechi and 30 <= t-vechi[0] <= 150:
                _, p0, grupa, probabilitate, martor, emis = vechi
                if t <= emis:
                    continue
                sens = (p > p0) - (p < p0)
                context = str(sens)
                if sens:
                    y = int(sens > 0)
                    self.scor["n"] += 1
                    self.scor["brier"] += (probabilitate-y)**2
                    self.scor["martor"] += (martor-y)**2
                    for nume in (grupa, m["tip"]):
                        c = grupe.setdefault(nume, [0, 0])
                        c[0] += y
                        c[1] += 1
                else:
                    self.scor["stationare"] += 1
            noi[k] = m["tip"] + "/" + context + ("/larg" if m["spread"] > 15 else "/strans")
        for nume, (sus, n) in grupe.items():
            s, total = self.reguli.get(nume, (0., 0.))
            self.reguli[nume] = [.98*s + sus, .98*total + n]
        # Faza 2. Aceeași stare pentru întreg lotul, indiferent de ordinea piețelor.
        for k, grupa in noi.items():
            m = actuale[k]
            s, total = self.reguli.get(m["tip"], (0., 0.))
            reper = (s + 50) / (total + 100)
            s, total = self.reguli.get(grupa, (0., 0.))
            prob = (s + 100*reper) / (total + 100)
            self.ultime[k] = [m["ts"], m["mid"], grupa, prob, reper, acum]
        self.ultime = {k:v for k,v in self.ultime.items() if acum-v[0] <= 150}
        if noi:
            stare = dict(reguli=self.reguli, scor=self.scor, ultime=self.ultime)
            db.execute("INSERT OR REPLACE INTO tendinte31 VALUES(1,?)", (json.dumps(stare, allow_nan=False),))
        n = self.scor["n"]
        self.rezumat = dict(ts=max((v[5] for v in self.ultime.values()), default=None),
                            active=sum(k in self.ultime and self.ultime[k][0] == m["ts"] for k,m in actuale.items()),
                            noi=len(noi), n=n, stationare=self.scor["stationare"],
                            brier=self.scor["brier"]/n if n else None, reper=self.scor["martor"]/n if n else None)


class Studiu(threading.Thread):
    def __init__(self, engine, dosar):
        super().__init__(daemon=True, name="Kraken-M31")
        self.e = engine
        self.cale = dosar / "analogii_m31.db"
        self.stare = {}
        self.index = {}
        self.erori = {}
        self.workers = min(6, max(1, (os.cpu_count() or 2) // 2))
        self.ultim_gpu = 0
        self.gpu = {}
        self.proba = {}
        self.runda = 0
        self.fir_gpu = None
        self.arhiva = {}
        self.financiar = {}
        self.ora_bilant = 0

    def evalueaza(self, acum):
        if acum - self.ora_bilant < 120:
            return
        self.ora_bilant = acum
        try:
            cale = (self.cale.parent / "memorie.db").resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(cale, uri=True, timeout=3)) as con:
                rows = episoade(con, acum)
            self.financiar = dict(bilant(rows), verificare=verificare_risc(rows),
                                  risc={sens:frana([r for r in rows if r[2]==sens and r[3]=="avantaj"])
                                                      for sens in ("long","short")}, ora=acum)
        except sqlite3.Error:
            LOG.warning("M31: registrul net este indisponibil, reîncerc peste două minute")

    def factor_risc(self, sens):
        if time.time() - self.financiar.get("ora",0)>600:
            return .5
        if not self.financiar["verificare"]["admis"]:
            return 1.
        return self.financiar["risc"]["long" if sens>0 else "short"]

    def retroactiv(self):
        """Un cursor persistent per instrument. La reconectare, continuă de la ultima pagină închisă."""
        with closing(sqlite3.connect(self.cale.parent / "arhiva_m31.db", timeout=10)) as db:
            db.executescript("""PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS pagini(id TEXT,ora INTEGER,bare TEXT,n INTEGER,PRIMARY KEY(id,ora));
                CREATE TABLE IF NOT EXISTS cursor(id TEXT PRIMARY KEY,ora INTEGER);""")
            while not self.e._stop.is_set():
                final = int(time.time()//3600)*3600
                coduri = [m["cod"] for m in self.stare.get("piete",[]) if m["tip"]=="Derivate"]
                progres = dict(db.execute("SELECT id,ora FROM cursor"))
                asteapta = 30
                for cod in coduri:
                    inceput = progres.get(cod, 1262304000)
                    if inceput >= final - 1800*3600:
                        continue
                    if self.e._stop.wait(1.5):
                        return
                    try:
                        serie = k.lot_vechi(cod, inceput, final)
                        if not serie:
                            continue
                        with db:
                            db.execute("INSERT OR IGNORE INTO pagini VALUES(?,?,?,?)", (cod, serie[0][0], json.dumps(serie), len(serie)))
                            db.execute("INSERT OR REPLACE INTO cursor VALUES(?,?)", (cod,serie[-1][0]+3600))
                        asteapta = 1
                        n, nr = db.execute("SELECT COUNT(DISTINCT id),SUM(n) FROM pagini").fetchone()
                        self.arhiva = dict(piete=n,bare=nr)
                    except (OSError,ValueError,KeyError,sqlite3.Error):
                        self.e._stop.wait(5)
                self.e._stop.wait(asteapta)

    def resurse(self, in_lucru=False):
        if os.name != "nt":
            return ""
        import ctypes
        class Mem(ctypes.Structure):
            _fields_ = [("lungime", ctypes.c_uint32), ("load", ctypes.c_uint32), ("campuri", ctypes.c_uint64*7)]
        m = Mem()
        m.lungime = ctypes.sizeof(m)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) or m.load > 80:
            return "Rezervă de memorie"
        try:
            cmd = ["nvidia-smi", "--query-gpu=temperature.gpu,memory.free,utilization.gpu", "--format=csv,noheader,nounits"]
            temp, liber, ocupat = map(int, subprocess.check_output(cmd, timeout=6, creationflags=subprocess.CREATE_NO_WINDOW,
                                                                 text=True).splitlines()[0].split(","))
            if temp >= 79 or liber < 1800 or (not in_lucru and ocupat >= 85):
                return "Placa video se răcește sau este ocupată"
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            return "Telemetrie GPU indisponibilă"
        return ""

    def neuronal(self):
        # Același interpret izolat deja folosit de stație pentru Kronos.
        director = Path(os.environ.get("AITRADING_LUCRU", "D:/AITrading_lucru"))
        exe = director / "modele/env_kronos/Scripts/python.exe"
        if not exe.is_file():
            self.gpu = dict(stare="Mediu CUDA indisponibil")
            return
        destinatie = self.cale.parent / "neuronal_m31.json"
        try:
            blocaj = self.resurse()
            if blocaj:
                self.gpu = dict(self.gpu, stare=blocaj)
                return
            if destinatie.exists() and self.runda == 0:
                self.runda = int(json.loads(destinatie.read_text(encoding="utf-8")).get("runda",0))
            self.gpu = dict(self.gpu, stare="Antrenare", ciclu=self.runda+1)
            env = {k: v for k, v in os.environ.items() if k.upper() in
                   {"PATH", "SYSTEMROOT", "WINDIR", "TMP", "TEMP", "NUMBER_OF_PROCESSORS", "USERPROFILE", "APPDATA", "LOCALAPPDATA"}}
            cmd = [str(exe), "-I", "-X", "utf8", str(Path(__file__).with_name("neuronal_m31.py")),
                   str(self.cale.parent), str(destinatie), str(self.runda)]
            with subprocess.Popen(cmd, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                  stdout=subprocess.DEVNULL) as proc:
                start = time.monotonic()
                while proc.poll() is None:
                    if self.e._stop.wait(8) or time.monotonic() - start > 1200 or self.resurse(in_lucru=True):
                        if proc.poll() is None:
                            proc.terminate()
                            self.gpu = dict(self.gpu, stare="Pauză de protecție")
                            return
                if proc.returncode:
                    raise RuntimeError("Ciclul neuronal nu s-a încheiat")
            rez = json.loads(destinatie.read_text(encoding="utf-8"))
            rez.pop("predictii", None)
            self.proba = rez.pop("proba", {})
            self.runda += 1
            self.gpu = rez
            with closing(sqlite3.connect(self.cale, timeout=10)) as db, db:
                db.execute("CREATE TABLE IF NOT EXISTS runde(n INTEGER PRIMARY KEY,ts INTEGER,rezultat TEXT)")
                db.execute("INSERT OR REPLACE INTO runde VALUES(?,?,?)",(self.runda,int(time.time()),json.dumps(rez)))
        except Exception as exc:
            self.gpu = dict(stare="Reîncercare la următorul ciclu", eroare=type(exc).__name__)
            LOG.exception("Calcul neuronal M31 indisponibil")

    def prioritate(self, simbol, sens, net, spot=False):
        a = self.index.get((spot, norm(simbol)))
        if not a or a["inchidere"] != int(time.time() // 3600) * 3600 or a["verificari"] < 32:
            return net
        if a["brier"] is None or a["brier"] >= .25 or a["sens"] == sens:
            return net
        # Un specialist cu rezultate istorice bune poate doar retrograda, niciodată mări riscul.
        ultima = (a.get("regim") or {}).get("ultima")
        if ultima and a["inchidere"] - ultima < 86400:
            return net  # analogiile din vechiul regim nu pot penaliza noua perioadă
        return net - max(0., a["scor"]) * min(.5, 2 * abs(a["p"] - .5))

    def run(self):
        import sys
        pachete = Path(os.environ.get("AITRADING_LUCRU", "D:/AITrading_lucru")) / "modele/m31_pachete"
        if pachete.is_dir() and str(pachete) not in sys.path:
            sys.path.append(str(pachete))
        while not self.e._stop.is_set():
            try:
                with closing(sqlite3.connect(self.cale, timeout=5)) as db, ThreadPoolExecutor(self.workers) as pool:
                    db.executescript("PRAGMA journal_mode=WAL;" + SCHEMA + SCHEMA_EXECUTIE)
                    self.bucla(db, pool)
            except Exception as exc:
                LOG.exception("M31 se reconectează")
                self.stare = dict(self.stare, alerta=type(exc).__name__)
                self.e._stop.wait(30)

    def bucla(self, db, pool):
        clase = ["Spot", "Derivate", "Tokenizat", "Bitnomial"]
        cataloage, liste, rezultate, incercate = {}, {}, {}, {}
        ceas = actualizare = 0
        reper = {}
        tendinte = Tendinte(db)
        reincearca, esecuri = {}, {}
        curenta, gata = None, set()
        while not self.e._stop.is_set():
            acum = time.time()
            ora = int(acum // 3600) * 3600
            self.evalueaza(acum)
            if (self.cale.parent / "memorie.db").exists() and acum - self.ultim_gpu >= 45 and (
                    self.fir_gpu is None or not self.fir_gpu.is_alive()):
                self.ultim_gpu = acum
                self.fir_gpu = threading.Thread(target=self.neuronal, daemon=True, name="Validare-CUDA")
                self.fir_gpu.start()
            if not getattr(self,"fir_arhiva",None) or not self.fir_arhiva.is_alive():
                self.fir_arhiva = threading.Thread(target=self.retroactiv, daemon=True, name="Istoric-Kraken")
                self.fir_arhiva.start()
            if ora != curenta:
                curenta = ora
                # La repornire recalculăm întâi seriile deja descărcate pentru ora curentă.
                gata = {r[0] for r in db.execute("SELECT id FROM serii WHERE ora=?", (ora,))}
                reincearca.clear()
                esecuri.clear()
            schimbare = acum >= ceas
            if schimbare:
                schimb = acum >= actualizare
                def sursa(c):
                    cat = k.catalog(c) if schimb or c not in cataloage else cataloage[c]
                    if not cat:
                        raise ValueError("catalog gol")
                    return cat, k.cotatii(c, cat)
                cereri = {c: pool.submit(sursa, c) for c in clase}
                for c, req in cereri.items():
                    try:
                        cataloage[c], liste[c] = req.result()
                        self.erori.pop(c, None)
                    except Exception as exc:
                        self.erori[c] = type(exc).__name__
                if schimb:
                    actualizare = acum + 900
                ceas = acum + 60
            piete = [m for v in liste.values() for m in v]
            if schimbare:
                with db:
                    tendinte.pas(db, piete, time.time())
            proba = self.proba
            with db:
                urmarire = urmareste(db, proba, liste.get("Derivate", []), time.time())
            test_net = {k:v for k,v in proba.items() if k != "estimari"}
            test_net["urmarire"] = urmarire
            # Rotație completă. Începem cu reperul și piețele lichide în USD.
            piete.sort(key=lambda m: (m["nume"] not in ("XBT/USD", "BTC/USD"), not m.get("usd"), -m.get("vol", 0)))
            rand = [m for m in piete if incercate.get(m["id"]) != ora and reincearca.get(m["id"], 0) <= acum]
            # Previne înfometarea piețelor rămase la schimbarea orei.
            rand.sort(key=lambda m: (m["id"] not in gata, incercate.get(m["id"], 0)))
            lot = []
            for m in rand[:12]:
                cheie = m["id"]
                incercate[cheie] = ora
                row = db.execute("SELECT bare FROM serii WHERE id=? AND ora=?", (cheie, ora)).fetchone()
                pornit = time.monotonic()
                try:
                    if row:
                        serie = json.loads(row[0])
                    else:
                        serie = k.istoric(m)
                        if serie:
                            vechi = db.execute("SELECT bare FROM serii WHERE id=?", (cheie,)).fetchone()
                            if vechi:
                                serie = sorted({**dict(json.loads(vechi[0])), **dict(serie)}.items())
                            with db:
                                db.execute("INSERT OR REPLACE INTO serii VALUES(?,?,?)", (cheie, ora, json.dumps(serie)))
                    esecuri.pop(cheie, None)
                except Exception as exc:
                    m["eroare_serie"] = type(exc).__name__
                    esecuri[cheie] = esecuri.get(cheie, 0) + 1
                    if esecuri[cheie] < 3:
                        incercate[cheie] = ora - 1
                        reincearca[cheie] = time.time() + 90 * esecuri[cheie]
                    continue
                finally:
                    if not row:
                        # Distanță minimă între începuturile cererilor, inclusiv timpul de rețea.
                        self.e._stop.wait(max(0., 1.05 - (time.monotonic()-pornit)))
                if self.e._stop.is_set():
                    return
                if time.time() >= ora + 3600:
                    break
                if m["nume"] in ("XBT/USD", "BTC/USD"):
                    reper = dict(serie)
                with db:
                    delta = invata(db, cheie, serie, time.time())
                # Ipoteze explicite dus-întors în pb, inclusiv alunecare și o rezervă pentru finanțare.
                if "spread" not in m:
                    continue
                cost = m["spread"] + (20 if m["tip"] == "Derivate" else 166)
                lot.append((m, pool.submit(estima, serie, reper, cost, delta), pool.submit(regim, serie[-2000:])))
                if not rezultate and len(lot) >= 3:
                    break
            acum = time.time()
            with db:
                for m, f, detectie in lot:
                    try:
                        a = f.result()
                        if a:
                            a["regim"] = detectie.result()
                    except Exception as exc:
                        m["eroare_serie"] = type(exc).__name__
                        continue
                    m["motiv"] = motiv(m, a, acum)
                    if a:
                        rezultate[m["id"]] = a
                        inscrie(db, m, a, acum)
            index, rows = {}, []
            for m in piete:
                a = rezultate.get(m["id"])
                if a and (a["inchidere"] != int(acum // 3600) * 3600 or "spread" not in m):
                    a = None
                if a:
                    # Prognoza rămâne fixă. La fiecare cotație recalculăm cât din mișcare mai este disponibil.
                    cost = m["spread"] + (20 if m["tip"] == "Derivate" else 166)
                    consumat = a["sens"] * (m["mid"] / a["pret"] - 1) * 1e4
                    ajustare = cost - a["cost"] + max(0., consumat)
                    a = dict(a, cost=cost, net=a["net"]-ajustare, scor=a["scor"]-ajustare)
                r = dict(m, motiv=motiv(m, a, acum))
                curent = tendinte.ultime.get(m["id"])
                if curent and m.get("activ") and m.get("ts") == curent[0] and -5 <= acum-curent[0] <= 90:
                    r["tendinta"] = curent[3]
                if r["motiv"] == "Istoric insuficient sau în curs":
                    if m["id"] in esecuri:
                        r["motiv"] = "Eroare de istoric · reîncercare programată"
                    elif incercate.get(m["id"]) != int(acum//3600)*3600:
                        r["motiv"] = "În așteptarea barei închise"
                    else:
                        r["motiv"] = "Istoric insuficient sau discontinuu"
                if proba.get("ora") == int(acum//3600)*3600 and m["id"] in proba.get("estimari",{}):
                    r["proba"] = proba["estimari"][m["id"]]
                if r["motiv"] in ("Costuri neacoperite", "Incertitudine ridicată", "Lichiditate sau spread"):
                    r["moment"] = "În așteptare · reevaluare la următoarea cotație"
                elif r["motiv"] == "Candidat pentru verificare":
                    r["moment"] = "Selecție · urmează verificarea portofoliului și a riscului"
                else:
                    r["moment"] = "Observare · reevaluare după date noi"
                if a:
                    r.update(a)
                    if r["usd"] and r["tip"] in ("Spot", "Derivate") and r["activ"] and -5 <= acum-r["ts"] <= 120:
                        index[(r["tip"] == "Spot", norm(r["nume"]))] = a
                rows.append(r)
            rows.sort(key=lambda r: (r["motiv"] != "Candidat pentru verificare", -r.get("scor", -1e10)))
            self.index = index
            frecvente = {}
            for r in rows:
                frecvente[r["motiv"]] = frecvente.get(r["motiv"], 0) + 1
            self.stare = dict(ora=acum, piete=rows, motive=frecvente,
                              tendinte=dict(tendinte.rezumat, active=sum("tendinta" in r for r in rows)),
                              procesate=sum(incercate.get(m["id"]) == int(acum//3600)*3600 for m in piete),
                              surse={k: len(v) for k, v in liste.items()},
                              erori=dict(self.erori), lectii=sumar(db), fire=self.workers, neuronal=self.gpu, arhiva=self.arhiva,
                              proba=test_net, financiar=self.financiar, istorice=db.execute("SELECT COUNT(*) FROM serii").fetchone()[0],
                              analizate=sum("p" in r for r in rows), marja=sum(r["marja"] for r in rows))
            if not rand:
                self.e._stop.wait(8)


def vedere(e):
    studiu = getattr(e, "studiu", None)
    rez = dict(getattr(studiu, "stare", {}))
    s = e.s
    b = e.paper
    eq = float(b.equity(dict(e.prices)))
    varf = max(float(e.state.get("maxim_simulare") or eq), eq)
    try:
        canale = b.plafon.azi()
        total = sum(canale.values())
    except (AttributeError, sqlite3.Error):
        canale, total = {}, None
    reconciliere = getattr(getattr(b,"registru",None),"ultima",None) or {}
    rez.update(abatere_usd=reconciliere.get("abatere_usd"), reconciliat=reconciliere.get("ok"),
               capital=eq, varf=varf, deschise=len(b.positions), azi=total, limita=LIMITA, canale=canale,
               zi=s["stop_zilnic_pct"], total=s["stop_total_pct"], ordin=s["risc_pe_tranzactie_pct"],
               levier=s["levier_global"], simulare=s["mod"] == "simulare",
               pauza=bool(e.state.get("oprit_total") or e.state.get("pauza_pana_la") or not s.get("pornit")))
    return rez
