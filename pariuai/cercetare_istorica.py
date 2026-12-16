"""[M28] Cercetarea istorică în timpul liber (audit 15.12 §4 ultimul punct; Cosmin, 15.12: „să folosim resursele, calculatoarele
la maxim”). Un PROCES SEPARAT de aplicație (lucrare de prioritate scăzută prin company/lucrari.py), deci nu poate întârzia
observatorul la secundă și nu împarte GIL-ul cu motorul.

Ce face, pe datele deja observate (perpetue `m26` și spot `m26_spot`), numai citire:
- „walk-forward”: pentru fiecare zi UTC d: antrenare pe [d − 7 z, d) cu limita informațiilor = d (aceeași purjare ca la
  generații), test pe prognozele zilei d; configurația de bază și fiecare mutație propusă, pe ACELEAȘI exemple de test;
- perioada finală neatinsă: ultimele ZILE_REZERVATE zile încheiate nu se folosesc niciodată aici (rămân pentru testul prospectiv);
- primul rezultat reușit este înghețat pe (set, cod, configurație, zi); nu combinăm revizii ale aceleiași zile.
- paralel pe LUCRATORI fire (implicit procesoare − 2), cu algebra liniară limitată la 1 fir pe lucrător;
- rezultat: `AITrading_lucru/cercetare/cercetare.db` + `rezumat.json` (pe configurație: zile, Δ Brier medie, t, stare).
  Prioritate doar pe setul propriu, cu Holm, log-loss și diagnostic net orar la costuri normale și +50%. Fără promovări.
Separare: istoria (aici), testele sintetice și viitorul prospectiv (generații) nu se amestecă.
Rulare: python -m pariuai.cercetare_istorica --date D:\\AITrading\\date [--lucratori N] [--minute 340]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import sys
import threading
import time
from collections import Counter
from concurrent.futures import Future
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

ZILE_REZERVATE = 2
ZI = 86400
PAS_TEST = 5
SETURI = ("m26", "m26_spot")


def _sha_cod() -> str:
    h = hashlib.sha256()
    for f in ("model_m26.py", "generatii_m26.py", "cercetare_istorica.py", "selectie_istorica.py", "portofoliu_spot.py"):
        h.update((Path(__file__).parent / f).read_bytes())
    return h.hexdigest()[:12]


def _db(rad: Path) -> sqlite3.Connection:
    rad.mkdir(parents=True, exist_ok=True)
    w = sqlite3.connect(str(rad / "cercetare.db"), timeout=30)
    w.executescript("""PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS rezultat (cheie TEXT PRIMARY KEY, set_piete TEXT, cod TEXT, cfg_hash TEXT, config TEXT, zi TEXT,
        versiune_date INTEGER, n_test INTEGER, brier_baza REAL, brier_cand REAL, ll_baza REAL, ll_cand REAL, dif_brier REAL,
        durata_s REAL, cpu_s REAL, ts REAL);
    CREATE TABLE IF NOT EXISTS diagnostic_orar (cheie TEXT PRIMARY KEY, n INTEGER, baza REAL, cand REAL, stres REAL, alese INTEGER);
    CREATE TABLE IF NOT EXISTS sesiune (start REAL PRIMARY KEY, sfarsit REAL, experimente INTEGER, lucratori INTEGER, cod TEXT);""")
    return w


def _gen(dosar: Path):
    """Generații FĂRĂ constructor: numai funcțiile pure (mutații, lot de antrenare cu limita informațiilor). Constructorul ar
    crea/scrie generatii.db în dosarul de date — procesul de cercetare nu scrie nimic acolo."""
    from .generatii_m26 import Generatii
    g = Generatii.__new__(Generatii)
    g.dosar, g.obs, g._cache_lot, g.lucratori = Path(dosar), None, None, 1
    g.ceas, g.log = time.time, (lambda m, n="info": None)
    return g


def zile_disponibile(dosar: Path) -> list[str]:
    zile = sorted(f.stem for f in (dosar / "zi").glob("*.db"))
    azi = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    zile = [z for z in zile if z < azi]
    return zile[:-ZILE_REZERVATE] if len(zile) > ZILE_REZERVATE else []


def experimente(dosar: Path) -> list[tuple]:
    """[(zi, cfg_baza, cfg_cand, eticheta)] pentru toate zilele cu ≥ 7 zile de istorie înainte."""
    from . import model_m26 as MM
    g = _gen(dosar)
    baza = MM.config_baza()
    cfgs = [(json.dumps(m), g._aplica(baza, m)[0]) for m in g._mutatii_posibile(baza, cu_motive=False)]
    cfgs = [(e, c) for e, c in cfgs if not c.get("segment")]          # specialiștii: numai în generații (paritate)
    zile = zile_disponibile(dosar)
    out = []
    for i, z in enumerate(zile):
        if i < 7:
            continue
        for et, c in cfgs:
            # Numai ferestre complete. Nu prezentăm șapte zile de istoric drept o probă pe 14.
            necesare = max(7, int(c.get("fereastra_zile", 7)))
            if i >= necesare and (datetime.fromisoformat(z) - datetime.fromisoformat(zile[i - necesare])).days == necesare:
                out.append((z, baza, c, et))
    return out


class _LotZi:
    """Partajare doar pe zi și sesiune. Primul fir produce lotul; inclusiv o eroare îi trezește pe toți."""
    def __init__(self, dosar, zi):
        self.dosar = dosar
        self.d0 = int(datetime.fromisoformat(zi).replace(tzinfo=timezone.utc).timestamp())
        self.g = _gen(dosar)
        self._lacat = threading.Lock()
        self._date = {}

    def o_data(self, cheie, calcul):
        with self._lacat:
            primul = cheie not in self._date
            if primul:
                self._date[cheie] = Future()
            f = self._date[cheie]
        if primul:
            try:
                f.set_result(calcul())
            except BaseException as exc:
                f.set_exception(exc)
                raise
        return f.result()

    def antrenare(self, cfg):
        # Configurațiile fără segment diferă numai prin fereastră la construirea lotului brut.
        zile = 2 if cfg.get("memorie") == "scurta" else int(cfg.get("fereastra_zile", 7))
        return self.o_data(("antrenare", zile, cfg.get("segment")), lambda: self.g._date_antrenare(cfg, self.d0))

    def baza(self, cfg):
        from . import model_m26 as MM
        from .generatii_m26 import _citeste
        tr = self.antrenare(cfg)
        if tr is None or len(tr[0]) < 200:
            return None
        # Ultima oră este purjată dacă rezultatele ei ajung în ziua următoare, chiar la marginea rezervei.
        sfarsit = self.d0 + ZI
        rows = _citeste(self.dosar, self.d0, sfarsit, pas=PAS_TEST, limita=sfarsit - 1)
        return MM.antreneaza_lot(cfg, *tr), len(tr[0]), rows


def _scor(dosar, zi, cfg_b, cfg_c, lot=None):
    import numpy as np
    from . import model_m26 as MM
    from .selectie_istorica import economic
    t0, c0 = time.monotonic(), time.thread_time()
    lot = lot or _LotZi(dosar, zi)
    val = lot.o_data("baza", lambda: lot.baza(cfg_b))
    if val is None:
        return None
    mb, versiune, rows = val
    tr_c = lot.antrenare(cfg_c)
    if tr_c is None or len(tr_c[0]) < 200:
        return None
    mc = MM.antreneaza_lot(cfg_c, *tr_c)
    acc = np.zeros(4)
    n = ore = alese = 0
    net_b = net_c = stres = 0.0
    spot = Path(dosar).name == "m26_spot"
    for r in rows:
        if r["lab"] is None:
            continue
        mv, cls = r["lab"][:, 0], r["lab"][:, 1]
        ok = np.isfinite(mv) & np.isin(cls, [0, 1, 2]) & (r["calitate"] > 0)
        if not ok.any():
            continue
        sp = r["F"][:, MM.IDX["spread_pb"]]
        ob, oc = MM.prezice(mb, r["F"], sp), MM.prezice(mc, r["F"], sp)
        bb, lb, _ = MM.scoruri(ob[ok], cls[ok].astype(int), mv[ok])
        bc, lc, _ = MM.scoruri(oc[ok], cls[ok].astype(int), mv[ok])
        acc += [float(np.sum(bb)), float(np.sum(bc)), float(np.sum(lb)), float(np.sum(lc))]
        n += int(ok.sum())
        if r["minut"] % 3600 == 0:
            k = ok & np.isfinite(sp) & (sp >= 0)
            ore += int(k.sum())
            net_b += economic(ob[k], mv[k], sp[k], spot)[0]
            net, risc, active = economic(oc[k], mv[k], sp[k], spot)
            net_c += net
            stres += risc
            alese += active
    if n == 0:
        return None
    if not np.isfinite(acc).all() or not all(math.isfinite(x) for x in (net_b, net_c, stres)):
        raise ValueError("scor istoric nefinit")
    return dict(n=n, versiune=versiune, brier_b=acc[0] / n, brier_c=acc[1] / n, ll_b=acc[2] / n, ll_c=acc[3] / n,
                economie=(ore, net_b, net_c, stres, alese), durata=time.monotonic() - t0, cpu=time.thread_time() - c0)


def rezumat(rad: Path) -> dict:
    from .selectie_istorica import clasifica
    cod = _sha_cod()
    with closing(_db(rad)) as w:
        rows = w.execute("""SELECT r.set_piete, r.cfg_hash, r.config, r.zi, r.dif_brier, r.ll_baza - r.ll_cand,
                            d.n, d.baza, d.cand, d.stres, d.alese FROM rezultat r
                            LEFT JOIN diagnostic_orar d ON d.cheie = r.cheie WHERE r.cod = ? ORDER BY r.ts, r.cheie""", (cod,)).fetchall()
        ses = w.execute("SELECT start, sfarsit, experimente, lucratori FROM sesiune ORDER BY start DESC LIMIT 1").fetchone()
        tot = w.execute("SELECT COUNT(*), COALESCE(SUM(cpu_s), 0) FROM rezultat").fetchone()
    out = clasifica(rows)
    r = dict(calculat_la=time.time(), cod=cod, experimente_total=tot[0], cpu_ore_total=round(tot[1] / 3600, 2),
             configuratii=out, ultima_sesiune=dict(zip(("start", "sfarsit", "experimente", "lucratori"), ses)) if ses else None,
             nota="Δ Brier = baza − candidat. Net estimat în pb/oportunitate la ore fixe, cu refuzuri, spread și costurile "
                  "implicite ale fiecărui set, fără finanțare sau execuții. Doar prioritizare, nicio promovare.")
    tmp = rad / "rezumat.tmp"
    tmp.write_text(json.dumps(r, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(rad / "rezumat.json")
    return r


def prioritati(rad: Path | None = None, set_piete="m26", limita=None) -> dict:
    """Pentru generații: {mutație (json): factor} — 2 pentru „promițător”, 0,5 pentru „mai slab”; restul 1."""
    try:
        if rad is None:
            from .company.lucrari import radacina
            rad = radacina() / "cercetare"
        r = json.loads((rad / "rezumat.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return {}
    if (set_piete not in SETURI or r.get("cod") != _sha_cod()
            or (limita is not None and not 0 < float(r.get("calculat_la") or 0) <= limita)):
        return {}
    out = {}
    for c in r.get("configuratii", []):
        if c.get("set_piete") != set_piete:
            continue
        f = c.get("factor")
        out[c["mutatie"]] = f if f in (0.5, 1.0, 2.0) else 1.0
    return out


def _scrie_json(f: Path, d):
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=str), encoding="utf-8")
    tmp.replace(f)


class Dozator:
    """[M28] AI-ul își alege singur câți lucrători folosește (Cosmin, 15.12: „decizia de a trece de la 4 la 6 și la 8 să aparțină
    AI-ului”). Regula, fixă: la fiecare FEREASTRA_S se citește starea observatorului principal (stare_m26.json, scrisă de aplicație
    în fiecare minut): întârzierea p99 și secundele ratate.
    - crește cu PAS lucrători dacă p99 < PRAG_CRESTERE și nu s-a ratat nicio secundă nouă în fereastră (până la `maxim`);
    - scade imediat cu PAS dacă p99 ≥ PRAG_SCADERE sau s-au ratat secunde (până la 1);
    - stare veche / lipsă (aplicația nu scrie) → nu crește (prudență).
    Fiecare decizie, cu cifrele ei, se păstrează în `dozator.json` (istoric) — vizibilă în monitor."""
    FEREASTRA_S = 600
    PAS = 2
    PRAG_CRESTERE = 0.7
    PRAG_SCADERE = 0.85

    def __init__(self, date_dir: Path, start: int, maxim: int | None = None, log=print, citeste=None, ceas=time.time):
        self.f = Path(date_dir) / "m26" / "stare_m26.json"
        self.maxim = max(1, int(maxim if maxim is not None else (os.cpu_count() or 2) - 2))
        self.limita = min(self.maxim, max(1, int(start)))
        self.erori = 0
        self.log, self.ceas = log, ceas
        self._citeste = citeste or self._din_fisier
        self.istoric = []
        self._ref = None
        self._lacat = threading.Condition()
        self.iesire = None

    def _din_fisier(self):
        try:
            d = json.loads(self.f.read_text(encoding="utf-8"))
            return float(d["intarziere_p99_s"]), int(d["secunde_ratate"]), float(d["scris_la"])
        except Exception:  # noqa: BLE001
            return None

    def decide(self):
        x = self._citeste()
        acum = self.ceas()
        vechi = self.limita
        if x is None or not all(math.isfinite(v) and v >= 0 for v in x) or not 0 <= acum - x[2] <= 180:
            motiv, nou = "starea observatorului lipsește sau e veche: nu cresc", self.limita
        else:
            p99, ratate, _ = x
            noi = 0 if self._ref is None else max(0, ratate - self._ref)
            self._ref = ratate
            if p99 >= self.PRAG_SCADERE or noi > 0:
                nou = max(1, self.limita - self.PAS)
                motiv = f"scad: p99 {p99:.2f} s, {noi} secunde ratate noi"
            elif p99 < self.PRAG_CRESTERE and self.limita < self.maxim:
                nou = min(self.maxim, self.limita + self.PAS)
                motiv = f"cresc: p99 {p99:.2f} s < {self.PRAG_CRESTERE} s, 0 secunde ratate"
            else:
                nou = self.limita
                motiv = f"rămân: p99 {p99:.2f} s" + (" (la maxim)" if self.limita >= self.maxim else "")
        with self._lacat:
            self.limita = nou
            self._lacat.notify_all()
        self.istoric.append(dict(ts=acum, de_la=vechi, la=nou, motiv=motiv))
        if nou != vechi:
            self.log(f"cercetare: lucrători {vechi} → {nou} ({motiv})")
        if self.iesire is not None:
            try:
                _scrie_json(self.iesire, self.stare())
            except OSError:
                pass
        return nou

    def ruleaza(self, lista, calcul, scrie, t_end):
        """`maxim` fire; firul i ia sarcini numai cât timp i < limita. Scrierea: în firul apelant, în ordinea sosirii."""
        import queue
        q, rez = queue.Queue(), queue.Queue()
        for x in lista:
            q.put(x)
        gata = threading.Event()

        def fir(i):
            while not gata.is_set():
                with self._lacat:
                    while i >= self.limita and not gata.is_set() and not q.empty() and self.ceas() < t_end:
                        self._lacat.wait(1.0)
                if gata.is_set() or q.empty() or self.ceas() >= t_end:
                    return                                     # firele în așteptare ies și ele când coada s-a golit
                try:
                    x = q.get_nowait()
                except queue.Empty:
                    return
                try:
                    rez.put((x, calcul(x)))
                except Exception as e:  # noqa: BLE001
                    rez.put((x, {"eroare": str(e)[:200]}))
        th = [threading.Thread(target=fir, args=(i,), daemon=True) for i in range(min(self.maxim, q.qsize()))]
        for t in th:
            t.start()
        facute, urm = 0, self.ceas() + self.FEREASTRA_S
        try:
            while any(t.is_alive() for t in th) or not rez.empty():
                try:
                    x, r = rez.get(timeout=1.0)
                    if r is not None and "eroare" in r:
                        self.erori += 1
                        self.log(f"experiment nereușit: {r['eroare']}")
                    elif r is not None:
                        scrie(x, r)
                        facute += 1
                except queue.Empty:
                    pass
                if self.ceas() >= urm:
                    self.decide()
                    urm = self.ceas() + self.FEREASTRA_S
        finally:
            gata.set()
            with self._lacat:
                self._lacat.notify_all()
            for t in th:
                t.join()
        return facute

    def stare(self):
        return dict(limita=self.limita, maxim=self.maxim, erori=self.erori, reguli=dict(fereastra_s=self.FEREASTRA_S, pas=self.PAS,
                    creste_sub_p99_s=self.PRAG_CRESTERE, scade_de_la_p99_s=self.PRAG_SCADERE), istoric=self.istoric[-50:])


def ruleaza(date_dir: Path, rad: Path, lucratori: int, minute: float, log=print, maxim: int | None = None) -> int:
    import contextlib
    from .generatii_m26 import _hash
    t_end = time.time() + minute * 60
    cod = _sha_cod()
    start = time.time()
    try:
        from threadpoolctl import threadpool_limits
        lim = threadpool_limits(limits=1)
    except Exception:  # noqa: BLE001
        lim = contextlib.nullcontext()
    facute = 0
    with closing(_db(rad)) as w, lim:
        for sp in SETURI:                                 # [M29] autopsia greșelilor: rapidă, înaintea experimentelor
            if (date_dir / sp / "zi").exists():
                try:
                    from . import autopsie_m26
                    autopsie_m26.ruleaza(date_dir / sp, rad, limita_s=min(600.0, minute * 20), log=log)
                except Exception as e:  # noqa: BLE001
                    log(f"autopsie {sp}: {e!r}")
        vazute = {k.rsplit("|", 1)[0] for (k,) in w.execute("SELECT cheie FROM rezultat WHERE cod=?", (cod,))}
        lista = []
        for sp in SETURI:
            dosar = date_dir / sp
            if not (dosar / "zi").exists():
                continue
            for zi, cb, cc, et in experimente(dosar):
                cheie_partiala = f"{sp}|{cod}|{_hash(cc)}|{zi}"
                if cheie_partiala in vazute:
                    continue
                lista.append((sp, dosar, zi, cb, cc, et, cheie_partiala))
        log(f"cercetare: {len(lista)} experimente noi, pornire cu {lucratori} lucrători")

        # Nicio memorie globală între rulări. Eliberăm loturile când ultimul calcul al zilei s-a terminat.
        ramase = Counter((x[1], x[2]) for x in lista)
        loturi = {k: _LotZi(*k) for k in ramase}
        lacat = threading.Lock()

        def calcul(x):
            k = (x[1], x[2])
            try:
                return _scor(*x[1:5], lot=loturi[k])
            finally:
                with lacat:
                    ramase[k] -= 1
                    if not ramase[k]:
                        del loturi[k]

        def scrie(x, r):
            sp, _, zi, _, cc, et, chp = x
            w.execute("INSERT OR IGNORE INTO rezultat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (f"{chp}|{r['versiune']}", sp, cod, _hash(cc), et, zi, r["versiune"], r["n"], r["brier_b"], r["brier_c"],
                       r["ll_b"], r["ll_c"], r["brier_b"] - r["brier_c"], r["durata"], r["cpu"], time.time()))
            w.execute("INSERT OR IGNORE INTO diagnostic_orar VALUES (?,?,?,?,?,?)",
                      (f"{chp}|{r['versiune']}", *r["economie"]))
            w.commit()

        try:                                              # se continuă de la ultima limită aleasă de dozator (nu de la zero)
            prec = json.loads((rad / "dozator.json").read_text(encoding="utf-8"))
            lucratori = int(prec.get("limita") or lucratori)
            ist = prec.get("istoric") or []
        except Exception:  # noqa: BLE001
            ist = []
        ctl = Dozator(date_dir, lucratori, maxim, log=log)
        ctl.istoric, ctl.iesire = ist, rad / "dozator.json"
        _scrie_json(ctl.iesire, ctl.stare())
        facute = ctl.ruleaza(lista, calcul, scrie, t_end)
        w.execute("INSERT OR REPLACE INTO sesiune VALUES (?,?,?,?,?)", (start, time.time(), facute, ctl.limita, cod))
        w.commit()
    _scrie_json(rad / "dozator.json", ctl.stare())
    rezumat(rad)
    return facute


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True)
    ap.add_argument("--iesire", default=None)
    ap.add_argument("--lucratori", type=int, default=max(1, (os.cpu_count() or 2) // 2 - 2))   # 12 logice → 4 (prudent; se mărește după măsurare)
    ap.add_argument("--maxim", type=int, default=max(1, (os.cpu_count() or 2) - 2))   # plafonul dozatorului: 12 logice → 10
    ap.add_argument("--minute", type=float, default=340)
    a = ap.parse_args(argv)
    rad = Path(a.iesire) if a.iesire else Path(os.environ.get("AITRADING_LUCRU", Path(a.date).resolve().parents[1] / "AITrading_lucru")) / "cercetare"
    n = ruleaza(Path(a.date), rad, a.lucratori, a.minute, maxim=a.maxim)
    print(f"cercetare: {n} experimente terminate")
    return 0


if __name__ == "__main__":
    sys.exit(main())


LANSATOR = """# Generat de aplicație (M28): pornește cercetarea istorică în mediul aplicației, cu prioritate scăzută.
import subprocess, sys
sys.exit(subprocess.call([{py!r}, "-X", "utf8", "-m", "pariuai.cercetare_istorica", "--date", {date!r}, "--minute", "340"
                          ] + {extra!r}, cwd={proiect!r}))
"""


def asigura_lansator(modele: Path, proiect: Path, date_dir: Path, py: str, extra: list | None = None) -> Path:
    """Scrie (sau actualizează) lansatorul din AITrading_lucru/modele; întoarce calea lui."""
    f = Path(modele) / "cercetare_istorica.py"
    txt = LANSATOR.format(py=str(py), date=str(date_dir), proiect=str(proiect), extra=list(extra or []))
    if not f.exists() or f.read_text(encoding="utf-8") != txt:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(txt, encoding="utf-8")
    return f
