"""Calculele mari ale simulatorului, fără server nou și fără conexiuni externe."""
import json
import os
import sqlite3
import subprocess
import sys
import threading
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

OPERATII = ("minut", "statistici", "capital", "pnl", "pnl_lab", "directie", "miscari", "evenimente",
            "probabilitate", "generatii", "retea", "companie", "repornire", "organizatie",
            "cronologie", "decizie_control", "lant", "urmeaza_control", "birou", "tranzactii",
            "ceo", "instrumente", "academie", "laborator", "control")
_rapoarte = threading.BoundedSemaphore(2)
# Fără așteptare în spatele tuturor rapoartelor lansate de pagina clasică.
_conducere = threading.BoundedSemaphore(1)
_minut = threading.BoundedSemaphore(1)
_academie = threading.BoundedSemaphore(1)


def disponibil(e):
    from . import config
    return (config.DOAR_SIMULARE and getattr(e, "_fir_control", None) is not None
            and e.s.get("mod") == "simulare" and e.broker is e.paper
            and Path(e.store.path).resolve() == (Path(config.DATA_DIR)/"memorie.db").resolve())


def ruleaza(e, operatie, **optiuni):
    if operatie not in OPERATII or not disponibil(e):
        raise ValueError("Operație rezervată simulatorului")
    return _lanseaza(e.store.path, operatie, float(e.s.get("capital_simulare", 10000.)), optiuni)


def _lanseaza(cale, operatie, capital, optiuni):
    env = {k:v for k,v in os.environ.items() if k.upper() in {
        "SYSTEMROOT","WINDIR","COMSPEC","SYSTEMDRIVE","PATH","TEMP","TMP","USERPROFILE","HOME",
        "NUMBER_OF_PROCESSORS","PROCESSOR_ARCHITECTURE","OS","AITRADING_LUCRU","LOCALAPPDATA","APPDATA"}}
    env.update(EWT_SIMULARE="1", PARIUAI_DATA=str(Path(cale).resolve().parent),
               PYTHON_KEYRING_BACKEND="keyring.backends.fail.Keyring",
               OPENBLAS_NUM_THREADS="2", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")
    antrenare = operatie == "minut"
    limita = {"academie": 900, "minut": 360, "decizie_control": 180}.get(operatie, 65)
    with (_academie if operatie == "academie" else _minut if antrenare
          else _conducere if operatie in ("companie","ceo") else _rapoarte):
        r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).resolve()), operatie],
                           input=json.dumps([capital, optiuni], allow_nan=False).encode(), env=env,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           timeout=limita,
                           # Când stația encodează video, prioritatea redusă poate înfometa chiar și
                           # citirile scurte. Concurența rămâne limitată prin semafoare și firele BLAS.
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode:
        raise RuntimeError(f"Calcul {operatie} întrerupt ({r.returncode})")
    return json.loads(r.stdout)


class Citire:
    def __init__(self, path, con):
        self.path, self.conn = path, con

    def query(self, sql, params=()):
        return self.conn.execute(sql, params).fetchall()

    def df(self, sql, params=()):
        import pandas as pd
        return pd.read_sql_query(sql, self.conn, params=params)


def calculeaza(cale, operatie, capital, optiuni):
    if operatie == "academie":
        from pariuai.company import academy
        # Rezervarea existentă din Academie exclude o a doua rulare după repornire.
        rez = academy.pas(cale)
        return {k:rez[k] for k in ("bare_noi","prognoze","scoruri","schimbari","durata_ms","sarit","nimic_nou") if k in rez}
    if operatie == "minut":
        from pariuai import neuronal
        # Un singur antrenament la un moment dat, inclusiv după repornirea motorului.
        with (cale.parent/"minut_m32.lock").open("a+b") as f:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                except OSError:
                    return {"sarit": "pasul anterior încă rulează"}
            else:
                import fcntl
                try:
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    return {"sarit": "pasul anterior încă rulează"}
            rez = neuronal.pas(cale, cale.parent, cfg=neuronal.MINUT)
            return {k:rez[k] for k in ("neuroni","randuri","secunde","sarit","eroare") if k in rez}
    with closing(sqlite3.connect(cale.as_uri()+"?mode=ro", uri=True, timeout=4)) as db:
        db.execute("PRAGMA query_only=ON")
        st = Citire(cale, db)
        e = SimpleNamespace(store=st, broker=SimpleNamespace(mode="simulare"),
                            s={"mod":"simulare","capital_simulare":capital})
        if operatie == "statistici":
            from pariuai import statistici_monitor
            return statistici_monitor.calculeaza(e, cale.parent, forteaza=True)
        if operatie == "capital":
            from pariuai import panou
            return panou.capital(e)
        if operatie == "pnl":
            from pariuai import contabilitate_pnl
            return contabilitate_pnl.situatie(st, "simulare", capital)
        if operatie == "pnl_lab":
            from pariuai import contabilitate_lab
            return contabilitate_lab.situatie_lab(st, "simulare")
        if operatie == "directie":
            from pariuai import radar_tranzactii
            return radar_tranzactii.directie_voci(st)
        if operatie == "tranzactii":
            from pariuai import radar_tranzactii
            return radar_tranzactii.tranzactii_azi(st, "simulare", preturi=optiuni.get("preturi", {}),
                    setari=dict(optiuni.get("limite", {}), capital_simulare=capital))
        if operatie == "birou":
            from pariuai import radar_birou
            return radar_birou.pagina(st, optiuni.get("desk") or None)
        if operatie == "ceo":
            from pariuai import radar_ceo
            return radar_ceo.pagina(cale, "simulare", optiuni.get("limite"), optiuni.get("stare"),
                    optiuni.get("pozitii"), optiuni.get("acoperire"), optiuni.get("preturi"))
        if operatie == "instrumente":
            from pariuai import radar_ceo_instrument
            return radar_ceo_instrument.lista(cale, "simulare", dict.fromkeys(optiuni.get("simboluri", [])))
        if operatie == "laborator":
            from pariuai import radar_laborator
            return radar_laborator.clasament(st, optiuni.get("strategii"), optiuni.get("stari"), "simulare", capital)
        if operatie == "control":
            from pariuai import radar_control
            return radar_control.pagina(cale, "simulare", optiuni.get("poarta"), optiuni.get("stare"),
                                       cale.parent/"supraveghetor.json")
        if operatie == "miscari":
            from pariuai import stiri_miscari as m
            return m.raport(st, None, optiuni["ore"], m.VOL_MIN, m.PRAG_Z, optiuni["clase"])
        if operatie == "evenimente":
            from pariuai import stiri_eveniment
            return stiri_eveniment.raport(st, None, optiuni["zile"], optiuni["clase"])
        if operatie == "probabilitate":
            from pariuai import panou, radar_probabilitate
            rez = panou.confluence(e)
            rez["masura"] = radar_probabilitate.masura(st)
            return rez
        if operatie == "generatii":
            from pariuai import radar_generatii
            return radar_generatii.raport(st)
        if operatie == "retea":
            from pariuai import radar_retea
            return radar_retea.raport(st)
        if operatie == "companie":
            from pariuai import radar_companie
            return radar_companie.raport(st)
        if operatie == "repornire":
            from pariuai import contabilitate_repornire
            return contabilitate_repornire.din_motor(e, False)
        if operatie == "organizatie":
            from pariuai.company import organizatie
            return organizatie.stare_db(cale, reluare=bool(optiuni.get("reluare")))
        if operatie == "cronologie":
            from pariuai import cronologie_m20
            rez = cronologie_m20.raport(db)
            rez.pop("_episoade", None)
            return rez
        if operatie == "decizie_control":
            from pariuai import radar_decizie
            return radar_decizie.control_db(cale, "simulare")
        if operatie == "lant":
            from pariuai import radar_lant
            return radar_lant.lant(cale, optiuni["desk"], optiuni.get("ts"), bool(optiuni.get("intrari")))
        if operatie == "urmeaza_control":
            from pariuai import radar_urmeaza
            from pariuai.company import urmeaza
            acum, k = optiuni["acum"], optiuni["n"]
            api = urmeaza.sumar(cale, acum_ms=acum, n=k)
            rez = radar_urmeaza.control_bloc(cale, api, acum, k)
            rez["legaturi"] = radar_urmeaza.legaturi_afisate(api)
            return rez
    raise ValueError("Operație necunoscută")


if __name__ == "__main__":
    if os.environ.get("EWT_SIMULARE") != "1" or len(sys.argv) != 2 or sys.argv[1] not in OPERATII:
        raise SystemExit(2)
    cale = Path(os.environ["PARIUAI_DATA"]).resolve()/"memorie.db"
    if not cale.is_file():
        raise SystemExit(3)
    def fara_retea(event, args):
        if event in ("socket.connect","socket.bind","socket.getaddrinfo","socket.sendto","subprocess.Popen"):
            raise PermissionError("Calcul local fără rețea sau procese suplimentare")
    sys.addaudithook(fara_retea)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    sys.modules["keyring"] = None
    capital, optiuni = json.load(sys.stdin.buffer)
    result = calculeaza(cale, sys.argv[1], capital, optiuni)
    sys.stdout.buffer.write(json.dumps(result, default=lambda x:x.item(), separators=(",",":")).encode())
