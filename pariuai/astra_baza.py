"""ASTRA 02 secț. 3–4 — baza proprie a biroului Astra (date/astra/astra.db; proba sintetică în astra_sintetic.db).

Separat de tot restul aplicației: Astra nu scrie în trades, equity, checkpointurile campionului sau registrul M26.
Ce se păstrează: instantanee, decizia locală înghețată ÎNAINTE de întrebare, cereri (cu rezervarea bugetului), decizii Astra,
poziții virtuale, revizii ale rezultatelor, lecții, modele experimentale, măsurători.
  * versiune de schemă în `meta`; tabelele de istorie sunt numai-adăugare (declanșatoare care refuză UPDATE/DELETE);
  * unicitate: un instantaneu pe (oră, sursă), o cerere pe (instantaneu, furnizor), o decizie pe (cerere, caz) → nicio dublare după repornire;
  * bugetul se rezervă atomic (BEGIN IMMEDIATE) înainte de trimitere, inclusiv tokenii de ieșire; un timeout după trimitere
    păstrează rezervarea (consum incert) și nu se retrimite.
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSIUNE = 3            # v2: `cotatie` (captura prospectivă); v3: `lectie_stare`, `elev_rezultat` (lecții și elevi)

# Tariful verificat în documentația oficială OpenAI (pagina modelului gpt-6.3-astra), citită 20.12.2026.
TARIF = {"versiune": "openai-gpt-6.3-astra-2026-12-20", "model": "gpt-6.3-astra", "verificat_la": "2026-12-20",
         "sursa": "https://developers.openai.com/api/docs/models/gpt-6.3-astra",
         "intrare_usd_1m": 8.0, "intrare_cache_usd_1m": 0.40, "iesire_usd_1m": 40.0,
         "prag_context_lung": 272_000, "lung_intrare_usd_1m": 16.0, "lung_intrare_cache_usd_1m": 0.80, "lung_iesire_usd_1m": 60.0}

# stările unei cereri; numărul spune dacă rezervarea încă se socotește cheltuită
STARI_CERERE = ("rezervat", "trimis", "raspuns", "incert", "esuat", "eliberat", "fara_apel")
TRECERI = {"rezervat": {"trimis", "eliberat"}, "trimis": {"raspuns", "incert", "esuat", "eliberat"}}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS instantaneu (id TEXT PRIMARY KEY, E INTEGER NOT NULL, sursa TEXT NOT NULL, scris_la REAL NOT NULL,
    versiune_model TEXT, simboluri_v INTEGER, sha TEXT NOT NULL, univers INTEGER, eligibile INTEGER, excluse TEXT, selectie TEXT,
    dosar TEXT NOT NULL, UNIQUE (E, sursa));
CREATE TABLE IF NOT EXISTS decizie_locala (instantaneu_id TEXT NOT NULL, case_id TEXT NOT NULL, fid TEXT NOT NULL, simbol TEXT,
    actiune TEXT NOT NULL, motiv TEXT, politica TEXT NOT NULL, orizont_min INTEGER NOT NULL, inghetat_la REAL NOT NULL, sha_date TEXT NOT NULL,
    PRIMARY KEY (instantaneu_id, case_id));
CREATE TABLE IF NOT EXISTS cerere (id TEXT PRIMARY KEY, instantaneu_id TEXT NOT NULL, furnizor TEXT NOT NULL, E INTEGER NOT NULL,
    zi TEXT NOT NULL, creat_la REAL NOT NULL, rezervat_usd REAL NOT NULL, stare TEXT NOT NULL, actualizat_la REAL,
    cost_usd REAL, consum TEXT, model_intors TEXT, latenta_ms INTEGER, cod TEXT, tarif TEXT, UNIQUE (instantaneu_id, furnizor));
CREATE TABLE IF NOT EXISTS decizie_astra (cerere_id TEXT NOT NULL, case_id TEXT NOT NULL, actiune TEXT NOT NULL, valid INTEGER NOT NULL,
    motiv TEXT, corp TEXT, scris_la REAL NOT NULL, PRIMARY KEY (cerere_id, case_id));
CREATE TABLE IF NOT EXISTS pozitie_virtuala (id TEXT PRIMARY KEY, cerere_id TEXT NOT NULL, case_id TEXT NOT NULL, fid TEXT NOT NULL,
    simbol TEXT, sens INTEGER NOT NULL, E INTEGER NOT NULL, termen INTEGER NOT NULL, scris_la REAL NOT NULL, UNIQUE (cerere_id, case_id));
CREATE TABLE IF NOT EXISTS rezultat (pozitie_id TEXT NOT NULL, revizie INTEGER NOT NULL, stare TEXT NOT NULL, intrare TEXT, iesire TEXT,
    net_pb REAL, net_usd REAL, cost TEXT, disponibil_la REAL NOT NULL, PRIMARY KEY (pozitie_id, revizie));
CREATE TABLE IF NOT EXISTS lectie (id TEXT PRIMARY KEY, birou TEXT NOT NULL, creat_la REAL NOT NULL, sursa TEXT NOT NULL, corp TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS model_experimental (id TEXT PRIMARY KEY, elev TEXT NOT NULL, versiune TEXT NOT NULL, creat_la REAL NOT NULL,
    sursa TEXT, metrici TEXT);
CREATE TABLE IF NOT EXISTS masurare (k TEXT NOT NULL, ts REAL NOT NULL, v TEXT, PRIMARY KEY (k, ts));
CREATE TABLE IF NOT EXISTS cotatie (sec INTEGER NOT NULL, simbol TEXT NOT NULL, bid REAL, ask REAL, ts_cotatie REAL, primit REAL,
    funding REAL, funding_cunoscut INTEGER, control INTEGER, PRIMARY KEY (simbol, sec)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS lectie_stare (lesson_id TEXT NOT NULL, ts REAL NOT NULL, stare TEXT NOT NULL, motiv TEXT, PRIMARY KEY (lesson_id, ts, stare));
CREATE TABLE IF NOT EXISTS elev_rezultat (rulare TEXT NOT NULL, elev TEXT NOT NULL, versiune TEXT NOT NULL, parinte TEXT, lectii TEXT,
    antrenat_pana_la REAL, test_de_la REAL, test_pana_la REAL, metrici TEXT NOT NULL, scris_la REAL NOT NULL, PRIMARY KEY (rulare, elev));
CREATE INDEX IF NOT EXISTS ix_cerere_zi ON cerere (zi);
CREATE INDEX IF NOT EXISTS ix_inst_E ON instantaneu (E);
"""
_NUMAI_ADAUGARE = ("instantaneu", "decizie_locala", "decizie_astra", "pozitie_virtuala", "rezultat", "lectie", "model_experimental", "cotatie", "lectie_stare", "elev_rezultat")


def fisier(data_dir, sintetic: bool = False) -> Path:
    return Path(data_dir) / "astra" / ("astra_sintetic.db" if sintetic else "astra.db")


def baza(data_dir, sintetic: bool = False) -> sqlite3.Connection:
    f = fisier(data_dir, sintetic); f.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(f), timeout=30, isolation_level=None, check_same_thread=False)
    c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA busy_timeout=30000")
    c.executescript(SCHEMA)
    for t in _NUMAI_ADAUGARE:
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_fara_modificare BEFORE UPDATE ON {t} BEGIN SELECT RAISE(ABORT, '{t}: numai adăugare'); END")
        c.execute(f"CREATE TRIGGER IF NOT EXISTS {t}_fara_stergere BEFORE DELETE ON {t} BEGIN SELECT RAISE(ABORT, '{t}: numai adăugare'); END")
    c.execute("CREATE TRIGGER IF NOT EXISTS cerere_fara_stergere BEFORE DELETE ON cerere BEGIN SELECT RAISE(ABORT, 'cerere: numai adăugare'); END")
    v = c.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
    if v is None:
        c.execute("INSERT OR IGNORE INTO meta VALUES ('schema', ?)", (str(SCHEMA_VERSIUNE),))
        c.execute("INSERT OR IGNORE INTO meta VALUES ('sintetic', ?)", ("1" if sintetic else "0",))
    elif int(v[0]) > SCHEMA_VERSIUNE:
        c.close(); raise RuntimeError(f"baza Astra are schema {v[0]}, codul știe numai până la {SCHEMA_VERSIUNE}")
    elif int(v[0]) < SCHEMA_VERSIUNE:                 # migrare numai prin adăugare de tabele (CREATE IF NOT EXISTS de mai sus)
        c.execute("UPDATE meta SET v=? WHERE k='schema'", (str(SCHEMA_VERSIUNE),))
    return c


def citire(data_dir, sintetic: bool = False) -> sqlite3.Connection | None:
    f = fisier(data_dir, sintetic)
    if not f.exists(): return None
    return sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=10)


def zi_utc(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")


# ---- costul ------------------------------------------------------------------------------------------------------------
def cost_maxim_usd(tokeni_intrare_estimati: int, max_tokeni_iesire: int, tarif: dict = TARIF) -> float:
    """Cel mai rău caz pentru o cerere: toată intrarea fără cache + toți tokenii de ieșire permiși (inclusiv raționamentul)."""
    lung = tokeni_intrare_estimati > tarif["prag_context_lung"]
    pi = tarif["lung_intrare_usd_1m" if lung else "intrare_usd_1m"]; po = tarif["lung_iesire_usd_1m" if lung else "iesire_usd_1m"]
    return round((tokeni_intrare_estimati * pi + max_tokeni_iesire * po) / 1e6, 6)


def cost_real_usd(consum: dict, tarif: dict = TARIF) -> float:
    """Din câmpul `usage` al răspunsului: intrare (din care cache), ieșire. Estimare după tarif, nu factura confirmată."""
    i = int(consum.get("input_tokens") or 0); o = int(consum.get("output_tokens") or 0)
    cache = int(((consum.get("input_tokens_details") or {}).get("cached_tokens")) or 0)
    lung = i > tarif["prag_context_lung"]
    pi = tarif["lung_intrare_usd_1m" if lung else "intrare_usd_1m"]; pc = tarif["lung_intrare_cache_usd_1m" if lung else "intrare_cache_usd_1m"]
    po = tarif["lung_iesire_usd_1m" if lung else "iesire_usd_1m"]
    return round(((i - cache) * pi + cache * pc + o * po) / 1e6, 6)


def cheltuit_azi(con: sqlite3.Connection, zi: str) -> float:
    """Ce se socotește consumat azi: costul confirmat al răspunsurilor + rezervarea întreagă pentru tot ce e încă deschis sau incert."""
    r = con.execute("""SELECT COALESCE(SUM(CASE WHEN stare='raspuns' THEN COALESCE(cost_usd, rezervat_usd)
                                                 WHEN stare IN ('eliberat','fara_apel') THEN 0 ELSE rezervat_usd END), 0)
                       FROM cerere WHERE zi = ?""", (zi,)).fetchone()
    return float(r[0] or 0)


# ---- rezervare și treceri ----------------------------------------------------------------------------------------------
def rezerva(con: sqlite3.Connection, cerere_id: str, instantaneu_id: str, furnizor: str, E: int, cost_max_usd: float,
            plafon_usd_pe_zi: float, acum: float, numara_bugetul: bool = True) -> tuple[bool, str]:
    """Atomic: verifică unicitatea și plafonul zilei, apoi scrie rezervarea. (True, 'rezervat') sau (False, motiv)."""
    zi = zi_utc(acum)
    con.execute("BEGIN IMMEDIATE")
    try:
        if con.execute("SELECT 1 FROM cerere WHERE instantaneu_id=? AND furnizor=?", (instantaneu_id, furnizor)).fetchone():
            con.execute("ROLLBACK"); return False, "dublură: există deja o cerere pentru acest instantaneu"
        if numara_bugetul:
            if not plafon_usd_pe_zi or plafon_usd_pe_zi <= 0:
                con.execute("ROLLBACK"); return False, "plafon 0 USD: niciun apel"
            if cheltuit_azi(con, zi) + cost_max_usd > plafon_usd_pe_zi + 1e-9:
                con.execute("ROLLBACK"); return False, "buget epuizat pentru azi"
        con.execute("INSERT INTO cerere (id, instantaneu_id, furnizor, E, zi, creat_la, rezervat_usd, stare, actualizat_la, tarif) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)", (cerere_id, instantaneu_id, furnizor, int(E), zi, acum,
                                                    float(cost_max_usd if numara_bugetul else 0.0), "rezervat", acum, TARIF["versiune"]))
        con.execute("COMMIT"); return True, "rezervat"
    except Exception:
        con.execute("ROLLBACK"); raise


def treci(con: sqlite3.Connection, cerere_id: str, stare_noua: str, acum: float, **campuri) -> bool:
    """Trecere numai înainte (rezervat → trimis → răspuns/incert/eșuat/eliberat). Întoarce False dacă trecerea nu e permisă acum."""
    vechi = con.execute("SELECT stare FROM cerere WHERE id=?", (cerere_id,)).fetchone()
    if not vechi or stare_noua not in TRECERI.get(vechi[0], ()): return False
    perm = {"cost_usd", "consum", "model_intors", "latenta_ms", "cod"}
    extra = {k: (json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in campuri.items() if k in perm}
    sets = ", ".join(["stare=?", "actualizat_la=?"] + [f"{k}=?" for k in extra])
    n = con.execute(f"UPDATE cerere SET {sets} WHERE id=? AND stare=?", [stare_noua, acum, *extra.values(), cerere_id, vechi[0]]).rowcount
    return n == 1


def recupereaza(con: sqlite3.Connection, acum: float) -> dict:
    """După o oprire: ce era doar rezervat n-a plecat (se eliberează); ce era trimis are consum incert (rezervarea rămâne, nu se retrimite)."""
    r = {"eliberate": 0, "incerte": 0}
    for (cid,) in con.execute("SELECT id FROM cerere WHERE stare='rezervat'").fetchall():
        r["eliberate"] += treci(con, cid, "eliberat", acum, cod="oprire înainte de trimitere")
    for (cid,) in con.execute("SELECT id FROM cerere WHERE stare='trimis'").fetchall():
        r["incerte"] += treci(con, cid, "incert", acum, cod="oprire după trimitere: consum incert, fără retrimitere")
    return r


def fara_apel(con: sqlite3.Connection, cerere_id: str, instantaneu_id: str, furnizor: str, E: int, acum: float, motiv: str) -> bool:
    """Se notează că pentru instantaneul acesta NU s-a întrebat nimeni (stare, plafon, expirat) — vizibil, fără cost."""
    n = con.execute("INSERT OR IGNORE INTO cerere (id, instantaneu_id, furnizor, E, zi, creat_la, rezervat_usd, stare, actualizat_la, cod, tarif) "
                    "VALUES (?,?,?,?,?,?,0,'fara_apel',?,?,?)", (cerere_id, instantaneu_id, furnizor, int(E), zi_utc(acum), acum, acum, motiv,
                                                                 TARIF["versiune"])).rowcount
    return n == 1
