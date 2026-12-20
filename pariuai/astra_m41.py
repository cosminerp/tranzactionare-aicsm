"""ASTRA 02 — biroul „Astra”: legătura dintre Electric Wall TAI și GPT-6.3 Astra (OpenAI), numai în simulare.

Interfața modulului: stările, ciclul orar (cititor → instantaneu + decizia locală înghețată → furnizor → validare → registru virtual)
și răspunsul pentru pagina „Astra”. Apelurile externe sunt OPRITE la instalare: o cheie prezentă nu autorizează niciun consum;
plafonul e 0 USD până la aprobarea explicită a proprietarului. Firul pornește numai cu fișierul ASTRA_LUCRU în rădăcină.
Nu trimite ordine, nu atinge brokerul, setările, limitele sau poarta spre bani reali; nu scrie în M26, trades sau equity.
"""
import json
import time
from pathlib import Path

from . import astra_adaptor, astra_baza, astra_cheie, astra_cititor, astra_evaluator

VERSIUNE = "astra-m41-2"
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


FEREASTRA_S = 600            # întrebarea pleacă cel târziu la 10 minute după ora cohortei; mai târziu: EXPIRAT, fără apel
ASTEAPTA_DUPA_ORA_S = 20     # prognoza și execuțiile virtuale M26 se scriu chiar la ora fixă; câteva secunde de siguranță
NEPLATIT = {"401_cheie_respinsa", "403_acces_refuzat", "429_limita", "cheie_indisponibila", "adresa_nepermisa", "model_indisponibil", "retea"}
CU_RASPUNS = {"incomplet", "refuz_tehnic", "raspuns_invalid", "model_inlocuit"}


def activ(radacina) -> bool:
    return (Path(radacina) / "ASTRA_LUCRU").exists()


def _m26(data_dir) -> Path:
    return Path(data_dir) / "m26"


def _ora_ro(t) -> str:
    return time.strftime("%d.%m %H:%M", time.gmtime(float(t) + 7200)) if t else "—"


def proceseaza(con, cerere_id: str, ins_id: str, dosar: dict, rasp, primit_la: float) -> dict:
    """Validează răspunsul și scrie deciziile; LONG_SIM/SHORT_SIM valide deschid o poziție în registrul virtual propriu.
    Prețul de intrare după răspuns rămâne NECUNOSCUT până îl măsoară captura de cotații (nu se împrumută din M26)."""
    v = astra_evaluator.valideaza(dosar, ins_id, rasp, primit_la)
    harta = {c["case_id"]: c for c in dosar["cazuri"]}
    E = int(dosar["ora_decizie_utc"])
    con.execute("BEGIN IMMEDIATE")
    try:
        for cid, d in v["decizii"].items():
            con.execute("INSERT OR IGNORE INTO decizie_astra VALUES (?,?,?,?,?,?,?)", (cerere_id, cid, d["actiune"], int(d["valid"]), d["motiv"],
                        json.dumps(d["corp"], ensure_ascii=False) if d["corp"] is not None else None, primit_la))
            if d["valid"] and d["actiune"] in ("LONG_SIM", "SHORT_SIM"):
                pid = f"{cerere_id}/{cid}"
                fid = f"{E}:{harta[cid]['piata']}"
                n = con.execute("INSERT OR IGNORE INTO pozitie_virtuala VALUES (?,?,?,?,?,?,?,?,?)", (pid, cerere_id, cid, fid, harta[cid]["piata"],
                                1 if d["actiune"] == "LONG_SIM" else -1, E, E + 3600, primit_la)).rowcount
                if n:
                    con.execute("INSERT OR IGNORE INTO rezultat (pozitie_id, revizie, stare, disponibil_la) VALUES (?,?,?,?)",
                                (pid, 0, "NECUNOSCUT: prețul accesibil după răspuns nu e încă măsurat", primit_la))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK"); raise
    return v


def ciclu(data_dir, acum: float | None = None, apel=None, m26_dir=None) -> dict:
    """Un pas orar. Idempotent: rulat de câte ori vrei în aceeași oră, scrie o singură dată și întreabă cel mult o dată."""
    acum = time.time() if acum is None else acum
    st = stare(data_dir); s = st["stare"]
    m26 = Path(m26_dir) if m26_dir else _m26(data_dir)
    E = astra_cititor.ultima_cohorta(m26, acum)
    if E is None: return {"facut": "nimic", "motiv": "nicio cohortă M26 în ultimele două zile"}
    if acum < E + ASTEAPTA_DUPA_ORA_S: return {"facut": "nimic", "motiv": "aștept scrierea cohortei"}
    sintetic = s == "TEST SINTETIC"
    con = astra_baza.baza(data_dir, sintetic)
    try:
        r = con.execute("SELECT id, dosar FROM instantaneu WHERE E=? AND sursa='M26'", (E,)).fetchone()
        if r is None:
            ins = astra_cititor.instantaneu(m26, E, acum)
            if ins.get("eroare"):
                con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"instantaneu_esuat:{E}", acum, ins["eroare"]))
                return {"facut": "nimic", "motiv": ins["eroare"], "E": E}
            astra_cititor.salveaza(con, ins, acum)
            r = con.execute("SELECT id, dosar FROM instantaneu WHERE E=? AND sursa='M26'", (E,)).fetchone()
        ins_id, dosar = r[0], json.loads(r[1])
        furnizor = astra_adaptor.FurnizorSintetic.nume if sintetic else astra_adaptor.MODEL
        if con.execute("SELECT 1 FROM cerere WHERE instantaneu_id=? AND furnizor=?", (ins_id, furnizor)).fetchone():
            return {"facut": "deja", "E": E, "instantaneu": ins_id}
        cid = f"{ins_id}/{furnizor}"
        if not dosar["cazuri"]:
            astra_baza.fara_apel(con, cid, ins_id, furnizor, E, acum, "niciun caz eligibil"); return {"facut": "fara_apel", "motiv": "niciun caz", "E": E}
        if acum > E + FEREASTRA_S:
            astra_baza.fara_apel(con, cid, ins_id, furnizor, E, acum, "EXPIRAT: fereastra de 10 minute după ora cohortei a trecut")
            return {"facut": "fara_apel", "motiv": "expirat", "E": E}
        if s in ("OPRIT", "CONFIGURAT FĂRĂ APEL", "INDISPONIBIL"):
            astra_baza.fara_apel(con, cid, ins_id, furnizor, E, acum, f"stare {s}: niciun apel")
            return {"facut": "fara_apel", "motiv": s, "E": E, "instantaneu": ins_id}
        if sintetic:
            astra_baza.rezerva(con, cid, ins_id, furnizor, E, 0.0, 0.0, acum, numara_bugetul=False)
            astra_baza.treci(con, cid, "trimis", acum)
            rez = astra_adaptor.FurnizorSintetic().raspunde(ins_id, dosar, acum)
            astra_baza.treci(con, cid, "raspuns", acum, cost_usd=0.0, consum=rez["consum"], model_intors=rez["model"], latenta_ms=0)
            v = proceseaza(con, cid, ins_id, dosar, rez["raspuns"], acum)
            return {"facut": "sintetic", "E": E, "instantaneu": ins_id, "lot_ok": v["lot_ok"]}
        # API ACTIV ÎN SIMULARE: rezervare atomică → trimis (scris înainte de plecare) → apel în proces separat
        corp = astra_adaptor.corp_cerere(ins_id, dosar)
        cmax = astra_baza.cost_maxim_usd(astra_adaptor.tokeni_estimati(corp), astra_adaptor.MAX_TOKENI_IESIRE)
        ok, motiv = astra_baza.rezerva(con, cid, ins_id, furnizor, E, cmax, st["plafon_usd_pe_zi"], acum)
        if not ok:
            if not motiv.startswith("dublură"): astra_baza.fara_apel(con, cid, ins_id, furnizor, E, acum, motiv)
            return {"facut": "fara_apel", "motiv": motiv, "E": E}
        astra_baza.treci(con, cid, "trimis", acum)
        rez = (apel or astra_adaptor.apeleaza)(data_dir, corp)
        t = time.time() if apel is None else acum + (rez.get("latenta_ms") or 0) / 1000
        if rez["ok"]:
            astra_baza.treci(con, cid, "raspuns", t, cost_usd=astra_baza.cost_real_usd(rez["consum"]), consum=rez["consum"],
                             model_intors=rez["model"], latenta_ms=rez.get("latenta_ms"))
            v = proceseaza(con, cid, ins_id, dosar, rez["raspuns"], t)
            return {"facut": "api", "E": E, "instantaneu": ins_id, "lot_ok": v["lot_ok"]}
        if rez.get("consum_incert"):
            astra_baza.treci(con, cid, "incert", t, cod=rez["cod"], latenta_ms=rez.get("latenta_ms"))
        elif rez["cod"] in CU_RASPUNS:
            astra_baza.treci(con, cid, "raspuns", t, cost_usd=astra_baza.cost_real_usd(rez.get("consum") or {}), consum=rez.get("consum") or {},
                             model_intors=rez.get("model"), latenta_ms=rez.get("latenta_ms"), cod=rez["cod"])
            proceseaza(con, cid, ins_id, dosar, None, t)               # toate cazurile → INDISPONIBIL, cu motivul
        elif rez["cod"] in NEPLATIT:
            astra_baza.treci(con, cid, "eliberat", t, cod=rez["cod"])
        else:
            astra_baza.treci(con, cid, "esuat", t, cod=rez["cod"])
        return {"facut": "eroare", "cod": rez["cod"], "E": E}
    finally:
        con.close()


def ruleaza(engine, data_dir, pauza_s: float = 30.0):
    """Un singur fir de lucru; orice eroare rămâne aici și nu oprește nimic din aplicație."""
    for sint in (False, True):
        try:
            c = astra_baza.baza(data_dir, sint); astra_baza.recupereaza(c, time.time()); c.close()
        except Exception:  # noqa: BLE001
            pass
    while not engine._stop.wait(pauza_s):
        try:
            ciclu(data_dir)
        except Exception as ex:  # noqa: BLE001
            try:
                engine.log(f"Astra: {type(ex).__name__}: {str(ex)[:160]}", "warn")
            except Exception:  # noqa: BLE001
                pass


# ---- ce vede proprietarul înainte de a aproba un apel ---------------------------------------------------------------------
_FICTIV = {"orizont_min": 60, "ora_decizie_utc": 1797768000, "cazuri": [{"case_id": "C1", "piata": "PF_XBTUSD", "activ_de_baza": "BTC",
           "ora_eveniment_utc": 1797768000, "disponibil_la_utc": 1797768000.4,
           "dovezi": [{"id": "C1.r60", "nume": "r60", "valoare": 31.2, "sursa": "M26 trăsături"},
                      {"id": "C1.q50", "nume": "q50", "valoare": 12.5, "sursa": "M26 model"},
                      {"id": "C1.cost_estimat_dus_intors_pb", "nume": "cost_estimat_dus_intors_pb", "valoare": 16.4, "sursa": "M26 cost local (2×8 pb + spread)"}],
           "lipsuri": ["carte"]}], "voci_absente": [], "nota": "exemplu fictiv"}


def pachet_aprobare(data_dir) -> dict:
    """Pachetul reprezentativ, câmpurile trimise, modelul, tariful verificat și costul maxim pe apel și pe zi."""
    c = astra_baza.citire(data_dir); dosar, sursa = None, "exemplu fictiv"
    if c is not None:
        try:
            r = c.execute("SELECT id, dosar FROM instantaneu ORDER BY E DESC LIMIT 1").fetchone()
            if r: dosar, sid, sursa = json.loads(r[1]), r[0], "ultimul instantaneu real (date de piață, fără conturi)"
        finally:
            c.close()
    if dosar is None: dosar, sid = _FICTIV, "S1797768000-fictiv"
    corp = astra_adaptor.corp_cerere(sid, dosar)
    tok = astra_adaptor.tokeni_estimati(corp); cmax = astra_baza.cost_maxim_usd(tok, astra_adaptor.MAX_TOKENI_IESIRE)
    return {"sursa": sursa, "model": astra_adaptor.MODEL, "adresa": astra_adaptor.URL, "store": False, "efort_rationament": astra_adaptor.EFORT,
            "campuri_trimise": ["instrucțiunea fixă (" + astra_evaluator.INSTRUCTIUNE_VERSIUNE + ")", "ora cohortei", "pentru fiecare caz: piața, activul de bază, "
                                "trăsăturile M26 și prognoza modelului (fără alegerea și netul estimat local), pragul, costul estimat, lipsurile", "schema răspunsului"],
            "cazuri": len(dosar["cazuri"]), "probe": sum(len(x["dovezi"]) for x in dosar["cazuri"]), "caractere_trimise": len(json.dumps(corp, ensure_ascii=False)),
            "tokeni_intrare_estimati": tok, "max_tokeni_iesire": astra_adaptor.MAX_TOKENI_IESIRE, "tarif": astra_baza.TARIF,
            "cost_maxim_pe_apel_usd": cmax, "apeluri_maxime_pe_zi": 24, "cost_maxim_pe_zi_usd": round(cmax * 24, 4),
            "exemplu": {"instantaneu": sid, "caz": dosar["cazuri"][0] if dosar["cazuri"] else None}}


def _rezumat(data_dir, sintetic: bool) -> dict:
    c = astra_baza.citire(data_dir, sintetic)
    if c is None: return {"exista": False}
    try:
        zi = astra_baza.zi_utc(time.time())
        n_ins = c.execute("SELECT COUNT(*) FROM instantaneu").fetchone()[0]
        ult = c.execute("SELECT id, E, univers, eligibile, excluse, scris_la FROM instantaneu ORDER BY E DESC LIMIT 1").fetchone()
        cereri = dict(c.execute("SELECT stare, COUNT(*) FROM cerere WHERE zi=? GROUP BY stare", (zi,)).fetchall())
        ultimul = None
        if ult:
            cer = c.execute("SELECT id, stare, cod, cost_usd FROM cerere WHERE instantaneu_id=? ORDER BY creat_la DESC LIMIT 1", (ult[0],)).fetchone()
            ast = dict(c.execute("SELECT case_id, actiune FROM decizie_astra WHERE cerere_id=?", (cer[0],)).fetchall()) if cer else {}
            cazuri = [{"case_id": k, "piata": s, "locala": a, "astra": ast.get(k, "—")}
                      for k, s, a in c.execute("SELECT case_id, simbol, actiune FROM decizie_locala WHERE instantaneu_id=? ORDER BY case_id", (ult[0],))]
            ex = json.loads(ult[4] or "{}")
            ultimul = {"id": ult[0], "ora": _ora_ro(ult[1]), "univers": ult[2], "eligibile": ult[3], "excluse": len(ex.get("excluse", [])),
                       "neselectate": len(ex.get("neselectate", [])), "scris": _ora_ro(ult[5]), "cazuri": cazuri,
                       "cerere": {"stare": cer[1], "cod": cer[2], "cost_usd": cer[3]} if cer else None}
        return {"exista": True, "instantanee": n_ins, "cereri_azi": cereri, "cheltuit_azi_usd": round(astra_baza.cheltuit_azi(c, zi), 6),
                "pozitii": c.execute("SELECT COUNT(*) FROM pozitie_virtuala").fetchone()[0],
                "decizii_locale": c.execute("SELECT COUNT(*) FROM decizie_locala").fetchone()[0], "ultimul": ultimul}
    finally:
        c.close()


def raspuns(data_dir, doar_simulare: bool, radacina=None) -> dict:
    """Pentru pagina „Astra”. Numai citire; nu face niciun apel extern și nu întoarce nimic din cheie."""
    acum = time.time(); real = _rezumat(data_dir, False); sint = _rezumat(data_dir, True)
    lucreaza = activ(radacina) if radacina else None
    leg = [dict(x) for x in LEGATURA]
    if real.get("instantanee"):
        leg[1]["stare"] = f"funcționează: {real['instantanee']} instantanee, ultimul la {real['ultimul']['ora']}"
        leg[2]["stare"] = "decizia locală se îngheață la fiecare oră; Astra: " + ("întrebată" if real.get("cereri_azi", {}).get("raspuns") else "niciun apel (apelurile sunt oprite)")
    else:
        leg[1]["stare"] = "în cod; pornește la prima oră exactă" if lucreaza else "în cod; firul nu e pornit"
        leg[2]["stare"] = "în cod (validare strictă, registru propriu)"
    return {"versiune": VERSIUNE, "simulare": True, "profil_doar_simulare": bool(doar_simulare), "model": MODEL, "acum": acum, **stare(data_dir),
            "fir_pornit": lucreaza, "apeluri_azi": real.get("cereri_azi", {}).get("raspuns", 0) if real.get("exista") else 0,
            "cost_azi_usd": real.get("cheltuit_azi_usd", 0.0) if real.get("exista") else 0.0, "real": real, "sintetic": sint,
            "legatura": leg, "stari_posibile": list(STARI), "aprobare": pachet_aprobare(data_dir),
            "ce_pleaca": ["semnalele și prognozele aplicației pentru cel mult 5 piețe pe oră", "costul estimat și lichiditatea", "ora cohortei"],
            "ce_nu_pleaca": ["chei, conturi, solduri, ordine", "alegerea și netul estimat local", "codul aplicației", "istoricul conversațiilor", "date personale"]}
