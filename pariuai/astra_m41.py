"""ASTRA 02 — biroul „Astra”: legătura dintre Electric Wall TAI și GPT-6.3 Astra (OpenAI), numai în simulare.

Interfața modulului: stările, ciclul orar (cititor → instantaneu + decizia locală înghețată → furnizor → validare → registru virtual)
și răspunsul pentru pagina „Astra”. Apelurile externe sunt OPRITE la instalare: o cheie prezentă nu autorizează niciun consum;
plafonul e 0 USD până la aprobarea explicită a proprietarului. Firul pornește numai cu fișierul ASTRA_LUCRU în rădăcină.
Nu trimite ordine, nu atinge brokerul, setările, limitele sau poarta spre bani reali; nu scrie în M26, trades sau equity.
"""
import json
import time
from pathlib import Path

import threading

from . import astra_adaptor, astra_baza, astra_cheie, astra_cititor, astra_comparatie, astra_elevi, astra_evaluator, astra_executie as EX, astra_lectii

VERSIUNE = "astra-m41-7"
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
    {"pas": "11 elevi locali", "ce": "fiecare învață din altceva (E11: din cele 8 voci Wall TAI); învață de la Astra numai unde Astra a avut dreptate după cost", "stare": "urmează"},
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
    for sint in (False, True):
        if astra_baza.fisier(data_dir, sint).exists(): matureaza(data_dir, acum, sint)
    m26 = Path(m26_dir) if m26_dir else _m26(data_dir)
    if not m26_dir or Path(m26_dir) == _m26(data_dir):
        clasa_elevilor(data_dir, acum, m26)
        comparatie_periodica(data_dir, acum)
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
            deschide_locale(con, r[0], acum)
            ingheata_elevi(con, r[0], E, data_dir, m26, acum)
            proveninta_stiri(con, data_dir, E, acum)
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


LOCAL = "local"


def deschide_locale(con, ins_id: str, acum: float) -> int:
    """Elevul local: deciziile LONG_SIM/SHORT_SIM înghețate devin poziții în același registru virtual, cu aceleași reguli de execuție."""
    n = 0
    E = con.execute("SELECT E FROM instantaneu WHERE id=?", (ins_id,)).fetchone()[0]
    if acum > E + FEREASTRA_S:                       # înghețat prea târziu (de ex. după o repornire): fără poziție, ca și la Astra
        con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"local_expirat:{ins_id}", acum, "decizia locală înghețată după fereastra de 10 minute: fără poziție"))
        return 0
    for cid, fid, sim, act, t in con.execute("SELECT case_id, fid, simbol, actiune, inghetat_la FROM decizie_locala WHERE instantaneu_id=?", (ins_id,)).fetchall():
        if act not in ("LONG_SIM", "SHORT_SIM"): continue
        pid = f"{ins_id}/{LOCAL}/{cid}"
        k = con.execute("INSERT OR IGNORE INTO pozitie_virtuala VALUES (?,?,?,?,?,?,?,?,?)",
                        (pid, f"{ins_id}/{LOCAL}", cid, fid, sim, 1 if act == "LONG_SIM" else -1, E, E + 3600, t)).rowcount
        if k:
            con.execute("INSERT OR IGNORE INTO rezultat (pozitie_id, revizie, stare, disponibil_la) VALUES (?,0,?,?)",
                        (pid, "NECUNOSCUT: poziția e deschisă; prețul accesibil se ia din captura de cotații", acum))
        n += k
    return n


# ---- captura prospectivă de cotații (numai pentru cazurile Astra ale orei + BTC) ---------------------------------------------
BTC = "BTC/USD:USD"
CONTROL_S = 10


def _simboluri_active(data_dir, acum: float) -> set:
    out = set()
    for sint in (False, True):
        c = astra_baza.citire(data_dir, sint)
        if c is None: continue
        try:
            out |= {r[0] for r in c.execute("SELECT DISTINCT d.simbol FROM decizie_locala d JOIN instantaneu i ON i.id = d.instantaneu_id "
                                            "WHERE i.E <= ? AND i.E + 3600 + ? >= ?", (acum, EX.TOLERANTA_IESIRE_S + 30, acum))}
        finally:
            c.close()
    return out | {BTC} if out else out


class Captura:
    """Notează bid/ask din vederea numai-citire a fluxului public (feed.vedere): un rând când cotația s-a schimbat, cel mult unul pe
    secundă și simbol, plus un rând de control la 10 s. Cotațiile cu o parte lipsă sau încrucișate nu se scriu (spread absent ≠ 0)."""

    def __init__(self, data_dir):
        self.data_dir = data_dir; self.con = astra_baza.baza(data_dir); self.simboluri: set = set(); self._la = 0.0
        self._ultim: dict = {}; self._scris: dict = {}; self.numaratori = {"scrise": 0, "control": 0, "unilaterale": 0, "lipsa": 0}

    def pas(self, vedere, acum: float) -> int:
        if acum - self._la > 30: self.simboluri = _simboluri_active(self.data_dir, acum); self._la = acum
        sec = int(acum); n = 0
        for sym in self.simboluri:
            x = vedere.get(sym) if vedere is not None else None
            if not x: self.numaratori["lipsa"] += 1; continue
            bid, ask = x.get("bid"), x.get("ask")
            if not EX.valida((0, bid, ask)): self.numaratori["unilaterale"] += 1; continue
            st = (bid, ask); schimbat = st != self._ultim.get(sym)
            control = not schimbat and sec - self._scris.get(sym, 0) >= CONTROL_S
            if (not schimbat and not control) or self._scris.get(sym) == sec: continue
            self.con.execute("INSERT OR IGNORE INTO cotatie VALUES (?,?,?,?,?,?,?,?,?)", (sec, sym, bid, ask, x.get("ts_cotatie"), x.get("ts_primit"),
                             x.get("funding"), 1 if x.get("funding_cunoscut") else 0, 1 if control else 0))
            self._ultim[sym] = st; self._scris[sym] = sec; n += 1; self.numaratori["control" if control else "scrise"] += 1
        return n


def captura(engine, data_dir, pauza_s: float = 1.0):
    cap = Captura(data_dir)
    while not engine._stop.wait(pauza_s):
        try:
            feed = getattr(engine, "feed", None)
            cap.pas(feed.vedere() if feed is not None else None, time.time())
        except Exception:  # noqa: BLE001 — captura nu are voie să oprească nimic
            cap.numaratori["erori"] = cap.numaratori.get("erori", 0) + 1


def cotatii(data_dir, simbol: str, de_la: float, pana_la: float) -> list:
    c = astra_baza.citire(data_dir)
    if c is None: return []
    try:
        return [tuple(r) for r in c.execute("SELECT sec, bid, ask, funding, funding_cunoscut FROM cotatie WHERE simbol=? AND sec BETWEEN ? AND ? ORDER BY sec",
                                            (simbol, int(de_la), int(pana_la) + 1))]
    finally:
        c.close()


# ---- maturarea la termenul comun al cohortei -----------------------------------------------------------------------------------
def matureaza(data_dir, acum: float, sintetic: bool = False) -> int:
    """După E + 3600 + toleranță: intrarea la prima cotație executabilă după decizie + latență, ieșirea la termen, netul după costuri.
    Elevul local și Astra cu exact aceleași reguli. Fără cotații: NECUNOSCUT (nu se împrumută nimic din M26). Revizia 1 = rezultatul."""
    con = astra_baza.baza(data_dir, sintetic); n = 0
    try:
        pend = con.execute("SELECT id, E, dosar FROM instantaneu i WHERE E + 3600 + ? < ? AND NOT EXISTS "
                           "(SELECT 1 FROM masurare m WHERE m.k = 'maturat:' || i.id) ORDER BY E LIMIT 6", (EX.TOLERANTA_IESIRE_S, acum)).fetchall()
        for ins_id, E, dosar in pend:
            dosar = json.loads(dosar); harta = {c["case_id"]: c for c in dosar["cazuri"]}; termen = E + 3600
            cot = {}
            def q(sym):
                if sym not in cot: cot[sym] = cotatii(data_dir, sym, E, termen + EX.TOLERANTA_IESIRE_S)
                return cot[sym]
            # ASTEAPTA confirmate → poziții (verificate numai cu cotații de până la momentul confirmării)
            for cer_id, cid, corp, t_r in con.execute("SELECT d.cerere_id, d.case_id, d.corp, d.scris_la FROM decizie_astra d JOIN cerere c ON c.id = d.cerere_id "
                                                       "WHERE c.instantaneu_id = ? AND d.valid = 1 AND d.actiune = 'ASTEAPTA'", (ins_id,)).fetchall():
                x = json.loads(corp); sim = harta[cid]["piata"]; vu = astra_evaluator._ora(x.get("valid_until_utc")) or t_r
                v = {d["nume"]: d["valoare"] for d in harta[cid]["dovezi"]}
                q0 = EX.prima_cotatie(q(sim), E, E + 300)
                t_c = EX.confirmare(x["condition_id"], q(sim), q(BTC), t_r + EX.LATENTA_S, min(vu, termen), {"mid0": EX.mid(q0) if q0 else None,
                                    "q10": v.get("q10"), "q90": v.get("q90")})
                if t_c is None:
                    con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"asteapta:{cer_id}/{cid}", acum, "neconfirmată până la expirare: fără poziție"))
                    continue
                con.execute("INSERT OR IGNORE INTO pozitie_virtuala VALUES (?,?,?,?,?,?,?,?,?)", (f"{cer_id}/{cid}", cer_id, cid, f"{E}:{sim}", sim,
                            1 if x["actiune_la_confirmare"] == "LONG_SIM" else -1, E, termen, t_c))
            # toate pozițiile cohortei fără rezultat final
            for pid, sim, sens, t_dec in con.execute("SELECT p.id, p.simbol, p.sens, p.scris_la FROM pozitie_virtuala p WHERE p.E = ? AND NOT EXISTS "
                                                     "(SELECT 1 FROM rezultat r WHERE r.pozitie_id = p.id AND r.revizie >= 1)", (E,)).fetchall():
                intr = EX.intrare(q(sim), t_dec, sens); ies = EX.iesire(q(sim), termen, sens) if intr["stare"] == "EXECUTAT" else {"stare": "NECUNOSCUT"}
                r = EX.net(sens, intr, ies)
                stare_r = r["stare"] if r["stare"] != "NECUNOSCUT" else "NECUNOSCUT: " + str(r.get("motiv") or "lipsesc cotațiile")
                con.execute("INSERT OR IGNORE INTO rezultat VALUES (?,?,?,?,?,?,?,?,?)", (pid, 1, stare_r, json.dumps(intr), json.dumps(ies), r.get("net_pb"), r.get("net_usd"),
                            json.dumps({k: r.get(k) for k in ("brut_pb", "cost_adaugat_pb", "spread_intrare_pb", "spread_iesire_pb", "finantare_pb", "finantare_cunoscuta")}), acum))
                n += 1
            con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"maturat:{ins_id}", acum, json.dumps({"pozitii": n})))
    finally:
        con.close()
    return n


# ---- lecții și elevi (secț. 7) ----------------------------------------------------------------------------------------------
CICLU_ELEVI_S = 6 * 3600


def dosar_elevi(data_dir) -> Path:
    return Path(data_dir) / "astra" / "elevi"


def proveninta_stiri(con, data_dir, E: int, acum: float) -> None:
    """Colectarea pentru lecția Știri: pe ora de dinaintea cohortei (secunde; stiri.db ține ms), câte articole, din câte publicații,
    câte titluri distincte, câte au adresă, original (comunicat / anunț) sau text, câte surse independente și câte rămân
    fără proveniență. Numai citire din stiri.db și memorie.db (news.url, stiri_vazute.rezumat); colectorul nu e atins."""
    try:
        art = astra_lectii.amprente_stiri(Path(data_dir) / "m26" / "stiri.db", int(E) - 3600, int(E), Path(data_dir) / "memorie.db")
    except Exception as ex:  # noqa: BLE001
        art = None; motiv = f"{type(ex).__name__}"
    if art is None:
        v = {"eroare": motiv}
    else:
        si = astra_lectii.surse_independente(art)
        v = {"brut": len(art), "publicatii": len({a["sursa"] for a in art if a["sursa"]}), "titluri_distincte": len({a["amprenta_titlu"] for a in art}),
             "cu_adresa": sum(1 for a in art if a.get("url")), "cu_original": sum(1 for a in art if a.get("original")),
             "cu_text": sum(1 for a in art if a.get("text")), "articole_unice": si["articole_unice"], "independente": si["independente"],
             "fara_proveninta": si["necunoscute"], "versiune": "proveninta-2"}
    con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"stiri_proveninta:{int(E)}", acum, json.dumps(v)))


def lectia_stiri(con, acum: float) -> dict:
    """Prima lecție, demonstrată pe exemplele sintetice cerute și aplicată NUMAI elevului instruit (indicatorul lecției)."""
    ex = astra_lectii.exemple_sintetice()
    cazuri = {"sint:comunicat_5_articole", "sint:titlu_identic_2_surse", "sint:fara_proveninta"}
    x = astra_lectii.lectie_stiri("E02_instruit", ["sint:comunicat_5_articole", "sint:titlu_identic_2_surse"], ["sint:fara_proveninta"], acum)
    v = astra_lectii.valideaza_contract(x, cazuri, {e[0] for e in astra_elevi.ELEVI}, acum)
    if astra_lectii.salveaza(con, x, "local, după instrucțiunea profesorului (exemple sintetice)", acum, v) and v["aplicabila"]:
        astra_lectii.stare(con, x["lesson_id"], "aplicată la E02_instruit", acum + 0.001, "numai indicatorul lecției; restul elevului identic cu martorul")
    return {"lectie": x["lesson_id"], "validare": v, "exemple": {k: {kk: vv for kk, vv in r.items() if kk in ("brut", "independente", "necunoscute")} for k, r in ex.items()}}


def clasa_elevilor(data_dir, acum: float, m26) -> dict | None:
    """La fiecare 6 ore: unsprezece elevi antrenați pe etichetele mature, testați pe orele ulterioare, clasament în USD net."""
    bloc = int(acum // CICLU_ELEVI_S)
    con = astra_baza.baza(data_dir)
    try:
        if con.execute("SELECT 1 FROM masurare WHERE k=?", (f"elevi:{bloc}",)).fetchone(): return None
        lec = lectia_stiri(con, acum)
        t0 = time.time()
        d = astra_elevi.date_m26(m26, acum)
        r = astra_elevi.ruleaza_clasa(d, acum, dosar_ck=dosar_elevi(data_dir), con=con, d_la=lambda T: astra_elevi.date_m26(m26, T))
        dur = time.time() - t0
        r["durata_s"] = round(dur, 2); r["exemple_pe_secunda"] = round(d.get("n", 0) * len(astra_elevi.ELEVI) / dur, 1) if dur > 0 and d.get("n") else None
        r["lectie_stiri"] = lec
        f = dosar_elevi(data_dir) / "clasament.json"; f.parent.mkdir(parents=True, exist_ok=True)
        tmp = f.with_suffix(".tmp"); tmp.write_text(json.dumps(r, ensure_ascii=False, default=float), encoding="utf-8"); tmp.replace(f)
        con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"elevi:{bloc}", acum, json.dumps({"elevi": len(r.get("elevi", [])), "cazuri": r.get("cazuri")})))
        return r
    finally:
        con.close()


def ingheata_elevi(con, ins_id: str, E: int, data_dir, m26, acum: float) -> dict:
    """Varianta D: decizia elevului instruit și a geamănului său, luată la scrierea instantaneului, din punctul de control de atunci
    (fără profesor). Se îngheață înaintea rezultatului, ca decizia locală; un punct de control antrenat după E nu se folosește."""
    cks = {}
    for eid in ("E01_martor", "E02_instruit"):
        f = dosar_elevi(data_dir) / f"{eid}.json"
        if f.exists():
            ck = astra_elevi.incarca_ck(f)
            if (ck.get("antrenat_pana_la") or 0) < E: cks[eid] = ck
    if not cks: return {}
    nume, rand = astra_elevi.trasaturi_la(m26, E)
    dec = {}
    for cid, sim in con.execute("SELECT case_id, simbol FROM decizie_locala WHERE instantaneu_id=?", (ins_id,)).fetchall():
        if sim not in rand: continue
        dec[cid] = {eid: int(astra_elevi.decide(ck, [rand[sim]], nume)[0]) for eid, ck in cks.items()}
    con.execute("INSERT OR IGNORE INTO masurare VALUES (?,?,?)", (f"elevi_decizie:{ins_id}", acum,
                json.dumps({"decizii": dec, "versiuni": {k: v["versiune"] for k, v in cks.items()}})))
    return dec


def comparatie_periodica(data_dir, acum: float, la_s: float = 600) -> dict | None:
    """La 10 minute: comparația variantelor pe ultimele 14 zile (secț. 8), scrisă în date/astra/comparatie.json."""
    vechi = comparatie(data_dir)
    if vechi and 0 <= acum - float(vechi.get("calculat_la") or 0) < la_s: return None
    if not astra_baza.fisier(data_dir).exists(): return None
    r = astra_comparatie.ruleaza(data_dir, acum, lambda sim, a, b: cotatii(data_dir, sim, a, b), lambda a, b: cotatii(data_dir, BTC, a, b))
    astra_comparatie.salveaza(data_dir, r)
    return r


def comparatie(data_dir) -> dict | None:
    try:
        return json.loads((Path(data_dir) / "astra" / "comparatie.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def clasament(data_dir) -> dict | None:
    f = dosar_elevi(data_dir) / "clasament.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def rezultate(c) -> dict:
    """Ultima revizie a fiecărei poziții: pe elev (local / Astra), câte, câte realizate, net mediu în pb și total la 1.000 USD."""
    rr = c.execute("""SELECT CASE WHEN p.cerere_id LIKE '%/local' THEN 'local' ELSE 'astra' END, r.stare, r.net_pb, r.net_usd
                      FROM pozitie_virtuala p JOIN rezultat r ON r.pozitie_id = p.id
                      WHERE r.revizie = (SELECT MAX(revizie) FROM rezultat x WHERE x.pozitie_id = p.id)""").fetchall()
    out = {}
    for elev, st, npb, usd in rr:
        o = out.setdefault(elev, {"pozitii": 0, "realizate": 0, "deschise": 0, "necunoscute": 0, "net_pb_mediu": None, "net_usd_total": 0.0, "_s": 0.0})
        o["pozitii"] += 1
        if st == "REALIZAT": o["realizate"] += 1; o["_s"] += npb; o["net_usd_total"] = round(o["net_usd_total"] + usd, 4)
        elif str(st).startswith("NECUNOSCUT: poziția e deschisă"): o["deschise"] += 1
        else: o["necunoscute"] += 1
    for o in out.values():
        suma = o.pop("_s")
        o["net_pb_mediu"] = round(suma / o["realizate"], 2) if o["realizate"] else None
    return out


def ruleaza(engine, data_dir, pauza_s: float = 30.0):
    """Un singur fir de lucru; orice eroare rămâne aici și nu oprește nimic din aplicație."""
    for sint in (False, True):
        try:
            c = astra_baza.baza(data_dir, sint); astra_baza.recupereaza(c, time.time()); c.close()
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=captura, args=(engine, data_dir), daemon=True, name="astra-captura").start()
    ultima = ("", 0.0)
    while not engine._stop.wait(pauza_s):
        try:
            ciclu(data_dir)
        except Exception as ex:  # noqa: BLE001
            msg = f"Astra: {type(ex).__name__}: {str(ex)[:160]}"
            if msg != ultima[0] or time.time() - ultima[1] > 600:         # aceeași eroare cel mult o dată la 10 minute
                ultima = (msg, time.time())
                try:
                    engine.store.log(msg, "warn")                           # numai jurnalul local (fără notificări externe)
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
                                "trăsăturile M26 și prognoza modelului (fără alegerea și netul estimat local), pragul, costul estimat, semnalele celor 8 voci Wall TAI "
                                "de la ultima bară decisă înainte de ora cohortei (fără ansamblul local), lipsurile", "schema răspunsului"],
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
                "decizii_locale": c.execute("SELECT COUNT(*) FROM decizie_locala").fetchone()[0], "ultimul": ultimul, "rezultate": rezultate(c),
                "cotatii_capturate": (c.execute("SELECT COUNT(*) FROM cotatie").fetchone()[0] if not sintetic else None)}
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
    rz = real.get("rezultate") or {}; cl = clasament(data_dir)
    leg[3]["stare"] = (f"funcționează: {real.get('pozitii', 0)} poziții virtuale, {real.get('cotatii_capturate') or 0} cotații capturate"
                       if real.get("pozitii") else "în cod; prima poziție la următoarea cohortă")
    n_real = sum(x.get("realizate", 0) for x in rz.values())
    leg[4]["stare"] = f"funcționează: {n_real} poziții închise la termen" if n_real else "în cod; primele rezultate la o oră după prima poziție"
    leg[5]["stare"] = "prima lecție (Știri: surse independente) validată și aplicată elevului instruit" if cl and cl.get("lectie_stiri") else "în cod"
    if cl and cl.get("elevi"):
        leg[6]["stare"] = f"funcționează: {len(cl['elevi'])} elevi antrenați pe {cl.get('cazuri', 0)} cazuri mature"
        leg[7]["stare"] = f"funcționează: clasament pe {cl.get('ore', 0)} ore, fără Astra; scor în USD net"
    return {"versiune": VERSIUNE, "simulare": True, "profil_doar_simulare": bool(doar_simulare), "model": MODEL, "acum": acum, **stare(data_dir),
            "fir_pornit": lucreaza, "apeluri_azi": real.get("cereri_azi", {}).get("raspuns", 0) if real.get("exista") else 0,
            "cost_azi_usd": real.get("cheltuit_azi_usd", 0.0) if real.get("exista") else 0.0, "real": real, "sintetic": sint,
            "legatura": leg, "stari_posibile": list(STARI), "aprobare": pachet_aprobare(data_dir), "elevi": clasament(data_dir), "comparatie": comparatie(data_dir),
            "ce_pleaca": ["semnalele și prognozele aplicației pentru cel mult 5 piețe pe oră", "costul estimat și lichiditatea", "ora cohortei"],
            "ce_nu_pleaca": ["chei, conturi, solduri, ordine", "alegerea și netul estimat local", "codul aplicației", "istoricul conversațiilor", "date personale"]}
