"""Observatorul simulării. Trăiește în supraveghetor, în afara firelor de antrenare."""
from collections import deque
from contextlib import closing
import json
import math
import sqlite3
import statistics
import time
import urllib.request


class Integritate:
    def __init__(self, radacina, dosar, port):
        self.root, self.dosar, self.port = radacina, dosar, port
        self.vechi = None
        self.serie = deque(maxlen=240)
        self.reporniri = []
        self.esecuri = 0
        self.verificat = 0.
        self.baza = "în așteptare"
        self.path = dosar / "integritate_m32.json"
        self.client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            d = json.loads(self.path.read_text(encoding="utf-8"))
            self.reporniri = [float(t) for t in d["reporniri"] if math.isfinite(float(t))]
            self.serie.extend(float(x) for x in d["istoric"] if 0 < float(x) < 12)
        except (OSError,ValueError,TypeError,KeyError):
            pass

    def proba(self, d, acum, pornit):
        self.reporniri = [t for t in self.reporniri if acum-t < 3600]
        c = d.get("control") or {}
        tic, n = c.get("ts"), c.get("cicluri")
        if (d.get("mod")!="simulare" or not tic or not n or abs(d.get("ts",0)-acum)>12 or
                not pornit <= tic <= acum+2):
            self.esecuri = 0
            self.vechi = None
            return dict(stare="semnal neverificat", reporneste=False)
        ident = (tic,n)
        varsta = max(acum-tic,0.)
        ritm = c.get("p95_s")
        if self.vechi != ident and ritm and 0 < ritm < 12 and varsta < 6 and not c.get("eroare"):
            self.serie.append(float(ritm))
        median = statistics.median(self.serie) if self.serie else 2.
        mad = statistics.median(abs(x-median) for x in self.serie) if self.serie else 0.
        prag = max(6.,min(15.,median+6*max(.35,mad)))
        suspect = varsta>prag or bool(c.get("eroare"))
        stare = "arhivare întârziată" if c.get("eroare_masurare") else "activ"
        # Nu modificăm ora ultimului control integral. Cerem dovadă că atât
        # bucla cât și colectorul continuă să lucreze, inclusiv în lipsa rețelei.
        def recent(camp, limita):
            t = c.get(camp)
            return isinstance(t, (int, float)) and t >= pornit and -1 <= acum-t <= limita
        fara_pret = (c.get("eroare") == "CotatiiInsuficiente" and
                     (c.get("lipsa") or c.get("cotatii") == 0) and recent("incercare", 6) and
                     (recent("rezerva_terminata", 45) or (c.get("cotatii") or 0) > 0))
        self.esecuri = self.esecuri+1 if not fara_pret and varsta>=60 and ident==self.vechi else 0
        self.vechi = ident
        permis = (self.esecuri>=3 and varsta>=90 and acum-pornit>=150 and len(self.reporniri)<2
                  and (not self.reporniri or acum-max(self.reporniri)>600) and self.baza!="anomalie")
        return dict(stare="cotații insuficiente" if fara_pret else "blocat" if varsta>=60 else "întârziere" if suspect else stare,
                    prag_s=round(prag,2),varsta_s=round(varsta,2),pulsuri=n,
                    esecuri=self.esecuri,reporneste=permis,erori=c.get("erori"),lipsa=c.get("lipsa"),
                    etapa=(d.get("fluxuri") or {}).get("etapa"),cod_eroare=c.get("eroare"))

    def verifica_baza(self):
        # Citire scurtă, numai tabelele simulării. Nu se deschide un registru nou.
        with closing(sqlite3.connect((self.dosar/"memorie.db").as_uri()+"?mode=ro",uri=True,timeout=.3)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            start = time.monotonic()
            db.set_progress_handler(lambda: int(time.monotonic()-start>1.5), 5000)
            for tab in ("trades","jurnal_contabil","executii"):
                if db.execute("PRAGMA quick_check("+tab+")").fetchone()!=("ok",):
                    return "anomalie"
            if db.execute("""SELECT 1 FROM trades WHERE mode='simulare'
                  AND (entry<=0 OR (exit_ts IS NOT NULL AND exit_ts<entry_ts)) LIMIT 1""").fetchone():
                return "anomalie"
        return "ok"

    def pas(self, pornit):
        if not (self.root/"SIMULARE_M31").is_file():
            return False
        try:
            with self.client.open(f"http://127.0.0.1:{self.port}/api/monitor/puls",timeout=2) as r:
                d=json.load(r)
        except (OSError,ValueError):
            d={}
        acum=time.time()
        st=self.proba(d,acum,pornit)
        if acum-self.verificat>=600 and st["stare"] in ("activ","arhivare întârziată"):
            try:
                self.baza=self.verifica_baza()
            except sqlite3.Error:
                self.baza="neverificat"
            self.verificat=acum
        if st["reporneste"]:
            self.reporniri.append(acum)
            self.esecuri=0
        st.update(ts=acum, istoric=list(self.serie),reporniri=self.reporniri,baza=self.baza,verificat=self.verificat)
        tmp=self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(st,ensure_ascii=False,allow_nan=False),encoding="utf-8")
        tmp.replace(self.path)
        return st["reporneste"]
