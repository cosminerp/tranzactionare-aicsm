"""Știri: sănătatea fiecărei surse (mandatul 10 §2.1; culoarul Știri, rularea 33, 11.12.2026).

De ce. Pe stație, la 11.12 07:06 UTC, verificarea autonomiei (`invatare._verifica_incidente`) avea 40 de incidente
„sursă de știri fără citire reușită” (> 6 h sau „niciodată”), dintre care:
- 26 erau chei care NU mai sunt citite deloc: 4 grupuri Yahoo de dinainte de schimbarea listei de acțiuni (70 h) și
  22 de căutări Bing pe o singură monedă sau pe grupuri vechi (8–19 h). Nu sunt blocate: nu mai sunt în rotație;
- 14 erau surse reale cu erori: 11 grupuri GDELT (HTTP 429 / timeout, „niciodată”), CoinDesk oficial (429), Decrypt
  (timeout) și CoinJournal (502) — ultimele două „niciodată” doar pentru că `surse_stiri.ultima_reusita` se rescrie
  la fiecare pornire cu starea instanței noi (aplicația repornește la fiecare actualizare).
Din tabelul vechi nu se putea spune care sursă e sănătoasă și fără noutăți, care e blocată și care nu mai e folosită.

Ce ține acest modul, pe cheie (tabelul `surse_sanatate`, separat de `surse_stiri`, ca o revenire la codul vechi să nu
strice scrierea tabelului vechi, care are 12 coloane fixe):
- ultimul succes și ultima ȘTIRE NOUĂ (titlu pe care sursa nu-l mai dăduse: nu e în `stiri_vazute` pentru ea),
  păstrate peste reporniri;
- erorile consecutive și pauza progresivă (stiri_surse.asteptare_s), reîncărcate la pornire;
- cursorul: cea mai nouă oră de publicare văzută (crește numai);
- latența: mediana (prima recepție − publicare) pe ultimele știri noi citite în timp real;
- golurile: o citire reușită după o întrerupere în care NICIUN titlu nu se suprapune cu ce știam, iar cel mai vechi
  titlu e mai nou decât cursorul => titlurile dintre cursor și el pot fi pierdute; se numără și se păstrează intervalul;
- starea: sanatoasa / fara_noutati (răspunde, nimic nou) / erori (1–2 consecutive) / blocata (≥ 3 consecutive sau
  nicio reușită de mult timp) / retrasa (cheia nu mai e în configurație și n-a mai fost cerută de 6 h) / noua.
Instantaneul pentru Cosmin și pentru culoare: `rapoarte/stiri_surse.json` (în afara codului, deci nu declanșează
supraveghetorul), scris cel mult o dată la 10 minute.

Numai observație: nu schimbă ce știri intră, orele lor, legarea sau vocea știri.
"""
import json
import os
import time
from collections import deque
from pathlib import Path

TABEL = "surse_sanatate"
COLOANE = ("cheie", "sursa", "tip", "activa", "interval_s", "stare", "motiv", "erori_consecutive", "ultima_incercare",
           "ultima_reusita", "ultima_noua", "noi_ultima", "noi_total", "citiri", "cursor_pub", "latenta_med_ms",
           "latenta_n", "pauza_pana", "goluri", "gol_de", "gol_pana", "eroare", "actualizat", "prima_observare")
SCHEMA = (f"CREATE TABLE IF NOT EXISTS {TABEL} (cheie TEXT PRIMARY KEY, sursa TEXT, tip TEXT, activa INTEGER, "
          "interval_s INTEGER, stare TEXT, motiv TEXT, erori_consecutive INTEGER, ultima_incercare INTEGER, "
          "ultima_reusita INTEGER, ultima_noua INTEGER, noi_ultima INTEGER, noi_total INTEGER, citiri INTEGER, "
          "cursor_pub INTEGER, latenta_med_ms INTEGER, latenta_n INTEGER, pauza_pana INTEGER, goluri INTEGER, "
          "gol_de INTEGER, gol_pana INTEGER, eroare TEXT, actualizat INTEGER, prima_observare INTEGER)")

PRAG_BLOCATA = 3            # erori consecutive de la care sursa e „blocată”
FARA_NOUTATI_MS = 6 * 3_600_000   # fără nicio știre nouă de atât timp (răspunzând) => „fără noutăți”
RETRASA_MS = 6 * 3_600_000  # cheie în afara configurației, necerută de atât timp => „retrasă”
LATENTA_N = 50              # câte știri noi intră în mediana latenței
INSTANTANEU_S = 600         # rapoarte/stiri_surse.json cel mult o dată la 10 minute
ORDINE = ("blocata", "erori", "fara_noutati", "sanatoasa", "noua", "retrasa")


def tip_cheie(cheie: str) -> str:
    k = str(cheie or "")
    if k.startswith("GDELT"):
        return "gdelt"
    if k.startswith("Bing ("):
        return "bing"
    if k.startswith("Yahoo Finance"):
        return "yahoo"
    if k.startswith("Anunț "):
        return "anunt_bursa"
    return "rss"


def creeaza(store) -> None:
    store.execute(SCHEMA)
    # (rularea 33b) coloanele adăugate după prima instalare (tabelul există deja pe stație)
    cols = {r[1] for r in store.query(f"PRAGMA table_info({TABEL})")}
    if "prima_observare" not in cols:
        store.execute(f"ALTER TABLE {TABEL} ADD COLUMN prima_observare INTEGER")


def _median(v):
    s = sorted(v)
    n = len(s)
    if not n:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def stare(r: dict, acum_ms: int) -> tuple:
    """(stare, motiv) pentru un rând (dict cu coloanele de mai sus)."""
    acum_ms = int(acum_ms)
    iv = max(int(r.get("interval_s") or 0), 120)
    ui, ur, un = r.get("ultima_incercare"), r.get("ultima_reusita"), r.get("ultima_noua")
    err = int(r.get("erori_consecutive") or 0)
    if not r.get("activa"):
        if ui is None or acum_ms - int(ui) > RETRASA_MS:
            return "retrasa", "nu mai e în configurație și n-a mai fost cerută de peste 6 h"
    if ui is None:
        return "noua", "încă necerută"
    if ur is None and err <= 0:  # (rularea 33b) cerută, fără nicio reușită cunoscută și fără erori numărate încă
        return "noua", "cerută, încă fără o citire reușită cunoscută"
    if err >= PRAG_BLOCATA:
        return "blocata", f"{err} erori consecutive ({str(r.get('eroare') or '')[:80]})"
    # încă cerută, cu erori, iar ultima reușită e veche: blocată chiar sub PRAG_BLOCATA (ex. pauze lungi între cereri)
    lung = max(6 * iv * 1000, 3_600_000)
    if err > 0 and ur is not None and acum_ms - int(ur) > lung:
        return "blocata", f"nicio citire reușită de {(acum_ms - int(ur)) / 3.6e6:.1f} h ({str(r.get('eroare') or '')[:80]})"
    if err > 0:
        return "erori", f"{err} {'eroare' if err == 1 else 'erori'} consecutive ({str(r.get('eroare') or '')[:80]})"
    po = r.get("prima_observare")
    if un is None and po is not None and acum_ms - int(po) < FARA_NOUTATI_MS:
        # (rularea 33b) fără istoric de noutăți (ex. căutările Bing / GDELT la prima instalare): nu e încă „fără noutăți”
        return "noua", "răspunde; urmărită de mai puțin de 6 h, fără istoric de noutăți"
    if un is None or acum_ms - int(un) > FARA_NOUTATI_MS:
        return "fara_noutati", ("răspunde, dar nicio știre nouă " +
                                ("de la prima observare" if un is None else f"de {(acum_ms - int(un)) / 3.6e6:.1f} h"))
    return "sanatoasa", "răspunde și aduce știri noi"


class Registru:
    """Starea în memorie, pe cheie; se încarcă din `surse_sanatate` la pornire și se scrie după fiecare ciclu."""

    def __init__(self):
        self.r = {}           # cheie -> dict (coloanele)
        self._lat = {}        # cheie -> deque de latențe (ms), numai în memorie
        self._ultim_instantaneu = 0.0

    # ---------- persistență ----------
    def incarca(self, store) -> int:
        try:  # numai coloanele care există (o coloană nouă lipsește până la ALTER)
            cols = [c for c in COLOANE if c in {r[1] for r in store.query(f"PRAGMA table_info({TABEL})")}]
            rows = store.query(f"SELECT {', '.join(cols)} FROM {TABEL}")
        except Exception:
            return 0
        for row in rows:
            d = {c: None for c in COLOANE}
            d.update(zip(cols, row))
            if d.get("prima_observare") is None:
                d["prima_observare"] = d.get("actualizat")
            self.r[str(d["cheie"])] = d
        return len(rows)

    def initializeaza(self, store) -> int:
        """Prima pornire cu acest modul: ultimul succes din `surse_stiri` și ultima știre nouă din `stiri_vazute`
        (pe numele sursei: fluxuri RSS, Yahoo, anunțuri), ca starea să nu înceapă de la „niciodată”. Nu suprascrie
        valorile deja ținute. Întoarce câte chei au primit o valoare."""
        n = 0
        try:
            for k, s, ur, ui, err, cer, reu in store.query(
                    "SELECT cheie, sursa, ultima_reusita, ultima_incercare, eroare, cereri, reusite FROM surse_stiri"):
                k = str(k)
                nou = k not in self.r
                d = self._rand(k, s)
                if nou:
                    d["ultima_incercare"] = ui
                    if err:  # (rularea 33b) eroarea instanței de dinainte: cel puțin una; toate, dacă n-a reușit nimic
                        d["erori_consecutive"] = max(1, int(cer or 0)) if not int(reu or 0) else 1
                        d["eroare"] = str(err)[:200]
                if d.get("ultima_reusita") is None and ur:
                    d["ultima_reusita"] = int(ur)
                    n += 1
        except Exception:
            pass
        try:
            ultim = {str(s): int(t) for s, t in store.query(
                "SELECT sursa, MAX(first_seen) FROM stiri_vazute GROUP BY sursa") if t}
        except Exception:
            ultim = {}
        for k, d in self.r.items():
            if d.get("ultima_noua") is None and d.get("tip") in ("rss", "yahoo", "anunt_bursa"):
                t = ultim.get(str(d.get("sursa") or k))
                if t:
                    d["ultima_noua"] = t
                    n += 1
        return n

    def pentru_cititor(self) -> dict:
        """cheie -> {erori_consecutive, pauza_pana}: pauzele progresive continuă după o repornire."""
        return {k: {"erori_consecutive": int(d.get("erori_consecutive") or 0), "pauza_pana": int(d.get("pauza_pana") or 0)}
                for k, d in self.r.items() if int(d.get("erori_consecutive") or 0) > 0}

    def salveaza(self, store, chei=None) -> None:
        ks = list(self.r) if chei is None else [k for k in chei if k in self.r]
        rows = [tuple(self.r[k].get(c) for c in COLOANE) for k in ks]
        if rows:
            store.executemany(f"INSERT OR REPLACE INTO {TABEL} ({', '.join(COLOANE)}) VALUES "
                              f"({', '.join('?' * len(COLOANE))})", rows)

    # ---------- actualizare ----------
    def _rand(self, cheie, sursa=None):
        d = self.r.get(cheie)
        if d is None:
            d = {c: None for c in COLOANE}
            d.update(cheie=cheie, sursa=sursa or cheie, tip=tip_cheie(cheie), activa=1, erori_consecutive=0,
                     noi_total=0, citiri=0, goluri=0, prima_observare=int(time.time() * 1000))
            self.r[cheie] = d
        return d

    def dupa_citire(self, cheie: str, rec: dict, items: list, noi: list, acum_ms: int, interval_s: int = 0,
                    live: bool = True, rotatie: bool = False) -> dict:
        """rec: starea Cititor pentru cheie (eroare, http, ultima_incercare, ultima_reusita, pauza_pana,
        erori_consecutive); items: [(id, pub)] din citirea de acum; noi: [(id, pub)] care nu erau în `stiri_vazute`
        pentru această sursă; live: citire în timp real (nu prima citire după pornire)."""
        d = self._rand(cheie, rec.get("sursa"))
        acum_ms = int(acum_ms)
        d["sursa"] = rec.get("sursa") or d.get("sursa") or cheie
        d["activa"] = 1
        if interval_s:
            d["interval_s"] = int(interval_s)
        d["ultima_incercare"] = int(rec.get("ultima_incercare") or acum_ms)
        d["citiri"] = int(d.get("citiri") or 0) + 1
        d["pauza_pana"] = int(rec.get("pauza_pana") or 0)
        err = str(rec.get("eroare") or "")
        if err:
            d["erori_consecutive"] = int(rec.get("erori_consecutive") or (int(d.get("erori_consecutive") or 0) + 1))
            d["eroare"] = err[:200]
            d["noi_ultima"] = 0
            return d
        prev_err = int(d.get("erori_consecutive") or 0)
        prev_ok = d.get("ultima_reusita")
        d["erori_consecutive"] = 0
        d["eroare"] = ""
        d["ultima_reusita"] = int(rec.get("ultima_reusita") or acum_ms)
        cur = d.get("cursor_pub")
        pubs = [int(p) for _, p in items if p is not None]
        # golul: după o întrerupere (erori sau o pauză mai lungă de 3 intervale), niciun titlu din citire nu era cunoscut
        # și cel mai vechi e mai nou decât cursorul => titlurile dintre cursor și el pot lipsi. Nu pentru căutări (Bing,
        # GDELT), unde fiecare citire e altă fereastră.
        intrerupt = prev_err > 0 or (prev_ok is not None and acum_ms - int(prev_ok) > 3 * max(int(interval_s or 120), 120) * 1000)
        if (not rotatie and cur is not None and pubs and intrerupt and len(noi) == len(items)
                and min(pubs) > int(cur)):
            d["goluri"] = int(d.get("goluri") or 0) + 1
            d["gol_de"], d["gol_pana"] = int(cur), min(pubs)
        if pubs:
            d["cursor_pub"] = max(pubs + ([int(cur)] if cur is not None else []))
        d["noi_ultima"] = len(noi)
        if noi:
            d["ultima_noua"] = acum_ms
            d["noi_total"] = int(d.get("noi_total") or 0) + len(noi)
            if live:
                q = self._lat.setdefault(cheie, deque(maxlen=LATENTA_N))
                for _, p in noi:
                    if p is not None and int(p) <= acum_ms:
                        q.append(acum_ms - int(p))
                if q:
                    d["latenta_med_ms"] = int(_median(q))
                    d["latenta_n"] = len(q)
        return d

    def marcheaza(self, active: set, acum_ms: int) -> None:
        """Cheile din configurația de acum sunt active; celelalte nu. Stările se recalculează."""
        for k, d in self.r.items():
            d["activa"] = 1 if k in active else 0
            d["stare"], d["motiv"] = stare(d, acum_ms)
            d["actualizat"] = int(acum_ms)

    # ---------- raport ----------
    def raport(self, acum_ms: int = None) -> dict:
        acum_ms = int(acum_ms or time.time() * 1000)
        surse = []
        for k, d in self.r.items():
            s, m = stare(d, acum_ms)
            surse.append({**{c: d.get(c) for c in COLOANE}, "stare": s, "motiv": m})
        surse.sort(key=lambda x: (ORDINE.index(x["stare"]) if x["stare"] in ORDINE else 9, x["tip"] or "", x["cheie"]))
        pe_stare = {s: sum(1 for x in surse if x["stare"] == s) for s in ORDINE}
        pe_tip = {}
        for x in surse:
            if x["stare"] != "retrasa":
                pe_tip.setdefault(x["tip"], {}).setdefault(x["stare"], 0)
                pe_tip[x["tip"]][x["stare"]] += 1
        active = [x for x in surse if x["stare"] != "retrasa"]
        lat = [x["latenta_med_ms"] for x in active if x.get("latenta_med_ms") is not None]
        return {"as_of": acum_ms, "versiune": "sanatate-1", "n_chei": len(surse), "n_active": len(active),
                "pe_stare": pe_stare, "pe_tip": pe_tip,
                "blocate": [x["cheie"] for x in surse if x["stare"] == "blocata"],
                "goluri": sum(int(x.get("goluri") or 0) for x in active),
                "latenta_mediana_surse_ms": None if not lat else int(_median(lat)),
                "surse": surse,
                "nota": "blocata = ≥ 3 erori consecutive sau nicio reușită de mult timp; fara_noutati = răspunde, dar "
                        "nimic nou de 6 h; retrasa = nu mai e în configurație (nu e incident)."}

    def scrie_instantaneu(self, dosar, acum_ms: int = None, fortat: bool = False, extra: dict = None):
        """rapoarte/stiri_surse.json (scriere atomică), cel mult o dată la INSTANTANEU_S secunde."""
        now = (acum_ms / 1000.0) if acum_ms else time.time()
        if not fortat and now - self._ultim_instantaneu < INSTANTANEU_S:
            return None
        self._ultim_instantaneu = now
        try:
            d = Path(dosar)
            d.mkdir(parents=True, exist_ok=True)
            f = d / "stiri_surse.json"
            tmp = d / "stiri_surse.json.tmp"
            rap = self.raport(acum_ms)
            rap.update(extra or {})
            tmp.write_text(json.dumps(rap, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, f)
            return f
        except Exception:
            return None


def dosar_rapoarte(store) -> Path:
    """rapoarte/ lângă dosarul bazei (D:\\AITrading\\date\\memorie.db -> D:\\AITrading\\rapoarte), ca la raportul zilnic."""
    p = Path(getattr(store, "path", "memorie.db"))
    return (p.parent.parent if p.parent.name == "date" else p.parent) / "rapoarte"
