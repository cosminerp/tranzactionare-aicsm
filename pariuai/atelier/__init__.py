"""Atelierul lui Claude: Claude (sau Cosmin, prin el) descrie o regulă într-un limbaj mic și închis (`limbaj.py`); aplicația o calculează în fundal pe tot istoricul nostru orar Kraken, cu costuri adevărate, o judecă
pe un istoric văzut și pe unul ascuns, și numai ce trece devine un braț mic, pe viu, cu 1.000 USD virtuali. Nicio cheie, niciun ordin, nicio comandă primită din afară: numai nume din listă și numere.

Pentru ceilalți (Dirijorul, pagina), numai trei funcții; niciuna nu calculează și nu blochează:
    cere(regula, cine, de_ce)  -> {"id": "…", "stare": "asteapta"|"gata"}  sau  {"refuz": "motivul, pe românește"}; dacă regula nu are destul istoric, și „de_la”: clipa (s) de la care va avea (sau None)
    rezultat(id)               -> dicționar (stare, text, simulare {n, net_pb, t, ascuns, trece}, rezultat, regula…) sau None
    stare()                    -> ce se vede pe pagină (fișierul stare.json)
plus `rezultate(dupa_ms)` = ce s-a terminat de atunci încoace și `descriere()` = limbajul pe scurt, pentru rolul lui Claude.

Fișierul acesta e și paznicul din motor: cu steagul `ATELIER` în rădăcină (primul cuvânt „0” = oprit), pornește procesul separat numai când e ceva de făcut: unul singur, cu prioritatea cea mai mică, o simulare odată. Tace în ferestrele P+V și cât rulează testele supraveghetorului.
Motorul îl pornește cu `ruleaza(engine, data_dir)` într-un fir propriu; se oprește singur, ordonat, când motorul se oprește (`engine._stop`). Numai biblioteca standard."""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import acoperire, limbaj, registru

STEAG = "ATELIER"
PE_ZI, IN_COADA = 24, 24                                     # simulări noi pe zi; cereri care pot aștepta deodată
ORA_MS = 3_600_000
PAUZE_S = (10, 60, 300, 900, 3600)
TESTE_MAX_S = 7200                                           # un „Cod nou detectat” mai vechi de atât a rămas de la o oprire bruscă


def _dosar(data_dir=None) -> Path:
    if data_dir is None:
        from ..config import DATA_DIR
        data_dir = DATA_DIR
    return Path(data_dir) / "atelier"


def are_istoric(d: Path) -> bool:
    return any((d / "panou").glob("baza_*.npz"))


def _coada(d: Path) -> list:
    try:
        return sorted(f for f in (d / "coada").iterdir() if f.suffix == ".json")
    except OSError:
        return []


def cere(regula, cine: str, de_ce: str = "", data_dir=None, acum: int | None = None) -> dict:
    """Pune o simulare la rând. Aceeași regulă cerută a doua oară nu se mai numără: se întoarce rezultatul ei."""
    d, t = _dosar(data_dir), acum or registru.acum_ms()
    if not are_istoric(d):
        return {"refuz": "Atelierul nu are încă istoricul pe calculatorul acesta."}
    st = registru.citeste_json(d / "stare.json", {}) or {}
    try:
        r = limbaj.verifica(regula, st.get("serii"))
    except limbaj.Refuz as e:
        return {"refuz": str(e)}
    lipsa = acoperire.verdict(r, st.get("acoperire"), t / 1000)
    if lipsa:                                                # înainte de orice: nu are din ce fi judecată, deci nu intră la rând și nu se numără la prag
        return {"refuz": lipsa["motiv"], "de_la": lipsa["de_la"]}
    ident = limbaj.amprenta(r)
    zi = t - t % 86_400_000
    q, azi = _coada(d), 0
    if any(f.stem.split("_")[-1] == ident for f in q):
        return {"id": ident, "stare": "asteapta"}
    try:
        with registru.Registru(d) as R:
            x = R.una("SELECT stare FROM simulari WHERE id=?", ident)
            if x and x["stare"] != "esec":
                return {"id": ident, "stare": x["stare"], "veche": True}
            azi = R.cate("SELECT COUNT(*) n FROM simulari WHERE ceruta_la>=?", zi)
            in_db = {y["id"] for y in R.toate("SELECT id FROM simulari WHERE ceruta_la>=?", zi)}
    except (OSError, registru.sqlite3.Error):
        in_db = set()
    azi += sum(1 for f in q if f.stem.split("_")[-1] not in in_db and int(f.stem.split("_")[0]) >= zi)
    if azi >= PE_ZI:
        return {"refuz": f"S-au cerut deja {azi} simulări azi, cel mult {PE_ZI} pe zi. Din nou după miezul nopții UTC."}
    if len(q) >= IN_COADA:
        return {"refuz": "Sunt deja prea multe simulări la rând."}
    (d / "coada").mkdir(parents=True, exist_ok=True)
    registru.scrie_json(d / "coada" / f"{t}_{ident}.json", {"id": ident, "regula": r, "cine": str(cine)[:40], "de_ce": str(de_ce)[:500], "ceruta_la": t})
    return {"id": ident, "stare": "asteapta"}


def rezultat(ident: str, data_dir=None) -> dict | None:
    d = _dosar(data_dir)
    try:
        with registru.Registru(d) as R:
            x = R.una("SELECT * FROM simulari WHERE id=?", str(ident))
            if x:
                return registru.curat(x, R)
    except (OSError, registru.sqlite3.Error):
        pass
    for f in _coada(d):
        if f.stem.split("_")[-1] == ident:
            y = registru.citeste_json(f)
            if y:
                return {**y, "stare": "asteapta", "nume": y["regula"]["nume"], "in_cuvinte": limbaj.in_cuvinte(y["regula"]), "text": "Așteaptă la rând.", "simulare": None, "rezultat": None, "trece": None, "rezerva": False, "brat": None}
    return None


def rezultate(dupa_ms: int = 0, data_dir=None, limita: int = 24) -> list:
    """Simulările terminate după `dupa_ms`, cele mai noi la urmă."""
    try:
        with registru.Registru(_dosar(data_dir)) as R:
            return [registru.curat(x, R) for x in R.toate("SELECT * FROM simulari WHERE gata_la>? ORDER BY gata_la DESC LIMIT ?", int(dupa_ms), int(limita))][::-1]
    except (OSError, registru.sqlite3.Error):
        return []


def stare(data_dir=None) -> dict:
    d = _dosar(data_dir)
    s = registru.citeste_json(d / "stare.json", {}) or {}
    if not are_istoric(d):
        return {**s, "stare": "fara_istoric", "text": "Atelierul așteaptă istoricul de prețuri."}
    r = s.get("in_coada") or []                              # cele trecute deja în registru, plus cele abia cerute
    q = [x for x in map(registru.citeste_json, _coada(d)) if isinstance(x, dict) and {"id", "regula", "ceruta_la"} <= set(x)]
    s["in_coada"] = r + [{"id": x["id"], "nume": x["regula"]["nume"], "ceruta_la": x["ceruta_la"]} for x in q if x["id"] not in {y["id"] for y in r}]
    s.setdefault("stare", "gata")
    s.setdefault("text", "Atelierul e gata; nu s-a cerut încă nicio simulare.")
    s["pauza"] = "Stă cât se testează o versiune nouă a aplicației." if teste_in_curs(d.parent) else "Stă câteva minute, cât lucrează planul P+V." if fereastra() else None
    return s


def descriere(data_dir=None) -> str:
    return limbaj.descriere((registru.citeste_json(_dosar(data_dir) / "stare.json", {}) or {}).get("serii"))


# ---------- paznicul ----------
def fereastra(t=None, inainte=0) -> bool:
    """În ferestrele P+V (din 5 în 5 ore, cu 3 minute înainte și 15 după) Atelierul tace."""
    s = ((time.time() if t is None else t) - 1_798_074_000) % 18_000
    return s < 900 or s >= 18_000 - 180 - inainte


def teste_in_curs(date, t=None) -> bool:
    """Supraveghetorul (`run.py`) rulează chiar acum testele unei versiuni noi: ultimul lui eveniment e „Cod nou detectat” (sau nota că le ia pe rând). Atunci procesorul e al lor și Atelierul stă."""
    e = ((registru.citeste_json(Path(date) / "supraveghetor.json", {}) or {}).get("evenimente") or [{}])[0]
    return isinstance(e, dict) and str(e.get("msg", "")).startswith(("Cod nou detectat", "Testele nu au putut rula deodată")) and 0 <= (time.time() if t is None else t) - float(e.get("ts") or 0) < TESTE_MAX_S


def de_facut(d: Path, t_ms: int) -> list:
    """Ce e de făcut acum: „coada”, „ora” (brațele, după fiecare oră încheiată), „zi” (datele noi, o dată pe zi), „rezerva” (refacerile, la o lună sau la trei)."""
    if not are_istoric(d):
        return []
    s = registru.citeste_json(d / "stare.json", {}) or {}
    nou = not s.get("acoperire") or s.get("istoric") != acoperire.fisiere(d / "panou")             # o versiune mai veche sau fișiere de istoric noi: se socotește din nou ce acoperă
    o = ["coada"] if _coada(d) or nou or s.get("in_coada") or s.get("lucreaza") else []            # și cele trecute în registru, dar neterminate (o fereastră, testele, o oprire bruscă)
    if (s.get("brate") or s.get("de_inchis")) and t_ms // ORA_MS > s.get("ora_facuta", 0) and t_ms % ORA_MS >= 5000:
        o.append("ora")
    if t_ms - s.get("panou_incercat_la", 0) >= 2 * ORA_MS and (t_ms - 80 * 60_000) // 86_400_000 > (s.get("panou_la", 0) - 80 * 60_000) // 86_400_000:
        o.append("zi")                                       # după 01:20 UTC, când bursa a încheiat și zilnicele
    if s.get("urmatoarea_rezerva") and t_ms >= s["urmatoarea_rezerva"]:
        o.append("rezerva")
    return o


def activ(radacina, steag=STEAG) -> bool:
    try:
        r = (Path(radacina) / steag).read_text(encoding="utf-8-sig", errors="replace").split()
    except OSError:
        return False
    return r[:1] != ["0"]


def porneste_copil(radacina, dosar, cmd=None, linistit=True):
    """Procesul copil: prioritatea cea mai mică, un singur fir, fără fereastră; conducta lui de intrare e ținută de noi (închiderea ei = oprire). `linistit=False` numai în teste: pe un calculator plin,
    un proces cu prioritatea cea mai mică poate aștepta oricât."""
    Path(dosar).mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    steaguri = (getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | (getattr(subprocess, "IDLE_PRIORITY_CLASS", 0x40) if linistit else 0)) if os.name == "nt" else 0
    jurnal = Path(dosar) / "proces.log"
    try:
        if jurnal.stat().st_size > 1_000_000:
            jurnal.replace(jurnal.with_suffix(".vechi.log"))
    except OSError:
        pass
    with jurnal.open("ab") as f:
        return subprocess.Popen(cmd or [sys.executable, "-X", "utf8", "-m", "pariuai.atelier", "--dosar", str(dosar), "--parinte", str(os.getpid())], cwd=str(radacina), env=env, stdin=subprocess.PIPE, stdout=f,
                                stderr=subprocess.STDOUT, creationflags=steaguri)


def opreste_copil(p, rabdare_s=15):
    if p is None or p.poll() is not None:
        return None if p is None else p.returncode
    try:
        p.stdin.close()
    except OSError:
        pass
    try:
        return p.wait(rabdare_s)
    except subprocess.TimeoutExpired:
        p.kill()
        return p.wait(10)


def supravegheaza(radacina, dosar, oprire: threading.Event, noteaza=lambda m: None, porneste=porneste_copil, pas_s=5.0, acum=time.time, limita_s=2400):
    """Bucla firului din motor: când e ceva de făcut și nu e fereastră P+V, pornește procesul; el face tot ce e la rând și iese."""
    p, t0, caderi, dupa = None, 0.0, 0, 0.0
    dosar = Path(dosar)
    try:
        while not oprire.is_set():
            vrea = activ(radacina)
            if p is not None and p.poll() is not None:
                caderi = 0 if p.returncode == 0 else caderi + 1
                if caderi:
                    pauza = PAUZE_S[min(caderi - 1, len(PAUZE_S) - 1)]
                    dupa = acum() + pauza
                    noteaza(f"atelierul: procesul s-a oprit (cod {p.returncode}); reîncerc peste {pauza} s")
                p = None
            teste = teste_in_curs(dosar.parent, acum())
            if p is not None and (not vrea or teste or acum() - t0 > limita_s):
                opreste_copil(p, 60)                         # simularea începută se întoarce la rând
                p = None
            if p is None and vrea and not teste and acum() >= dupa and not fereastra(acum(), 60) and de_facut(dosar, int(acum() * 1000)):
                try:
                    p, t0 = porneste(radacina, dosar), acum()
                except Exception as e:  # noqa: BLE001 — motorul nu are voie să sufere
                    caderi += 1
                    dupa = acum() + PAUZE_S[min(caderi - 1, len(PAUZE_S) - 1)]
                    noteaza(f"atelierul: procesul nu a pornit ({type(e).__name__}: {str(e)[:120]})")
            oprire.wait(pas_s)
    finally:
        opreste_copil(p)


def ruleaza(engine, data_dir):
    """Chemată de motor într-un fir propriu, numai cu steagul ATELIER."""
    from ..config import ROOT

    def noteaza(m):
        try:
            engine.store.log(m, "warn")
        except Exception:  # noqa: BLE001
            pass
    supravegheaza(ROOT, _dosar(data_dir), engine._stop, noteaza)
