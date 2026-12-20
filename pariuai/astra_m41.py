"""ASTRA 02 — biroul „Astra”: legătura dintre Electric Wall TAI și GPT-6.3 Astra (OpenAI), numai în simulare.

Starea de acum (20.12.2026): pagina, păstrarea protejată a cheii și stările conexiunii. Apelurile externe sunt OPRITE:
o cheie prezentă nu autorizează niciun consum; plafonul e 0 USD până la aprobarea explicită a proprietarului.
Nu trimite ordine, nu atinge brokerul, setările, limitele sau poarta spre bani reali.
"""
import json
import time
from pathlib import Path

from . import astra_cheie

VERSIUNE = "astra-m41-1"
MODEL = "gpt-6.3-astra"
STARI = ("OPRIT", "TEST SINTETIC", "CONFIGURAT FĂRĂ APEL", "API ACTIV ÎN SIMULARE", "INDISPONIBIL")

# drumul informației; „stare” spune cinstit ce există în cod acum
LEGATURA = [
    {"pas": "Sursa locală", "ce": "prognozele pe 60 de minute, semnalele vocilor, știrile, costul estimat", "stare": "există în aplicație"},
    {"pas": "Instantaneu validat", "ce": "cel mult 5 cazuri pe oră, numai cu ce se știa la ora deciziei; fără conturi, solduri sau chei", "stare": "urmează"},
    {"pas": "Decizii paralele", "ce": "decizia aplicației, înghețată înainte de întrebare ‖ decizia lui Astra: LONG, SHORT, așteaptă sau refuză", "stare": "urmează"},
    {"pas": "Simulator izolat", "ce": "poziție virtuală în registrul propriu al lui Astra, la primul preț accesibil după răspuns", "stare": "urmează"},
    {"pas": "Rezultate mature", "ce": "după 60 de minute, net după cost, pe LONG și pe SHORT", "stare": "urmează"},
    {"pas": "Lecție", "ce": "o singură greșeală repetabilă, cu exemplu și contraexemplu, pentru un singur birou", "stare": "urmează"},
    {"pas": "10 elevi locali", "ce": "fiecare învață din altceva; învață de la Astra numai unde Astra a avut dreptate după cost", "stare": "urmează"},
    {"pas": "Proba fără Astra", "ce": "elevii decid singuri pe cazuri noi, cu Astra deconectată; scorul e în USD net", "stare": "urmează"},
]


def _config(data_dir) -> dict:
    f = Path(data_dir) / "astra" / "config.json"
    try:
        c = json.loads(f.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 — fără fișier: totul oprit
        c = {}
    return {"apeluri_aprobate": bool(c.get("apeluri_aprobate", False)), "plafon_usd_pe_zi": float(c.get("plafon_usd_pe_zi", 0) or 0),
            "test_sintetic": bool(c.get("test_sintetic", False))}


def stare(data_dir) -> dict:
    cfg = _config(data_dir); cheie = astra_cheie.verifica(data_dir)
    if cheie.startswith("indisponibilă"):
        s, de_ce = "INDISPONIBIL", "cheia există, dar nu poate fi desfăcută de acest utilizator Windows: " + cheie.split(": ", 1)[-1]
    elif cheie == "ok" and cfg["apeluri_aprobate"] and cfg["plafon_usd_pe_zi"] > 0:
        s, de_ce = "API ACTIV ÎN SIMULARE", f"apeluri aprobate, plafon {cfg['plafon_usd_pe_zi']:.2f} USD pe zi"
    elif cheie == "ok":
        s, de_ce = "CONFIGURAT FĂRĂ APEL", "cheia e pusă și protejată; niciun apel nu pleacă până nu aprobi datele trimise și plafonul în USD"
    elif cfg["test_sintetic"]:
        s, de_ce = "TEST SINTETIC", "furnizor de probă, fără rețea; rezultatele lui nu intră în cele reale"
    else:
        s, de_ce = "OPRIT", "nu a fost introdusă nicio cheie"
    return {"stare": s, "de_ce": de_ce, "cheie": cheie, "plafon_usd_pe_zi": cfg["plafon_usd_pe_zi"] if s == "API ACTIV ÎN SIMULARE" else 0.0, "apeluri_aprobate": cfg["apeluri_aprobate"]}


def raspuns(data_dir, doar_simulare: bool) -> dict:
    """Pentru pagina „Astra”. Numai citire; nu face niciun apel extern și nu întoarce nimic din cheie."""
    acum = time.time()
    return {"versiune": VERSIUNE, "simulare": True, "profil_doar_simulare": bool(doar_simulare), "model": MODEL, "acum": acum, **stare(data_dir),
            "apeluri_azi": 0, "cost_azi_usd": 0.0, "legatura": LEGATURA, "stari_posibile": list(STARI),
            "ce_pleaca": ["semnalele și prognozele aplicației pentru cel mult 5 piețe pe oră", "titluri de știri, marcate ca date neîncrezătoare", "costul estimat și lichiditatea"],
            "ce_nu_pleaca": ["chei, conturi, solduri, ordine", "codul aplicației", "istoricul conversațiilor", "date personale"]}
