"""[M26 §2.6, §3, §4, §5] Generațiile la fiecare 6 ore UTC (00, 06, 12, 18): îngheață datele, notează candidații pe minutele noi,
reantrenează, compară cu părinții, nasc copii, scriu versiuni, publică verdictul. Fără date suficiente: versiunea rămâne și motivul
se afișează. Același termen nu se relansează după repornire (rândul `generatie` al termenului).

Executorul (acest modul), evaluatorul imuabil (model_m26.scoruri/prag/cost, cu SHA înregistrat) și registrul de versiuni sunt
separate. Un candidat nu își poate schimba examenul, istoricul, costurile sau permisiunile: configurația trece prin
`valideaza_config` (chei interzise, trăsături necunoscute, limite de calcul). Nicio metodă nu atinge riscul sau conturile.

E26-M58 mutație controlată: un copil = o singură schimbare permisă față de părinte, diferența exactă salvată.
E26-M57 naștere din erori recurente: ipotezele fișelor (cohorta 00) repetate în ≥ 3 zile distincte și ≥ 10 cazuri → propunere de
  specialist cu ipoteză, date, părinte și termen de expirare; o singură zi nu creează un birou.
E26-M18 (prin M57/M58): copilul „lider” adaugă numai întârzierea liderului; martorul „lider permutat” rulează în paralel.
E26-M43 derivă: Page–Hinkley pe Brierul orar al campionului; alerta pornește un concurent cu memorie scurtă (fără promovare).
E26-M64: după ≥ 20 de candidați încheiați, tipul mutației se alege din îmbunătățirea istorică pe oră de calcul, cu 20% explorare;
  înainte, uniform. Include eșecurile (nicio selecție a supraviețuitorilor).
Limite de pornire (configurabile, numai calcul): 2 copii noi pe ciclu, 8 concurenți în evaluare, un singur antrenament concurent.

Comparația: diferențe pereche pe zile complete comune (Brier pe 3 clase pe exemplu), t pe blocuri de 1 zi și sensibilitatea pe
blocuri de 2 zile. Respingerea pentru regresie clară e permisă oricând; PROMOVAREA se face numai la termenul fix săptămânal (luni,
00 UTC), cu Holm pe familia candidaților ajunși la termen — nu la fiecare 6 ore. Promovarea schimbă numai campionul de cercetare al
prognozei (simulare), fără nicio autoritate economică.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import time
import zlib
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from . import model_m26 as MM

H = 3600
SLOT = 6 * H
MAX_CONCURENTI = 8                   # concurenți propriu-ziși (mutații, specialiști, derivă); martorii au buget separat
MAX_MARTORI = 3                      # control (lider permutat) + campionul înghețat
COPII_PE_CICLU = 2
MAX_AMANARI = 6                      # [audit §4] reîncercări ale unui termen amânat (pauză progresivă), apoi rulare fără antrenare
PAUZA_AMANARE_S = 60
MIN_MINUTE_ZI_PERECHE = 360          # [audit §2] o zi intră în comparație doar cu ≥ 6 h de minute COMUNE (aceeași mască)
MIN_EXEMPLE_ANTRENARE = 200
MARTORI = ("control", "inghetat")
MIN_ZILE_VERDICT = 3
MIN_ZILE_TERMEN = 5
EXPIRA_ZILE = 14
PAS_ESANTION = 5                     # antrenarea pe lot folosește fiecare al 5-lea minut (determinist)


def _zi(t):
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d")


def _hash(o):
    return hashlib.sha256(json.dumps(o, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _db(dosar):
    w = sqlite3.connect(str(Path(dosar) / "generatii.db"), timeout=10, check_same_thread=False)
    w.executescript("""
    CREATE TABLE IF NOT EXISTS candidat (id TEXT PRIMARY KEY, parinte TEXT, nascut INTEGER, config TEXT, cfg_hash TEXT, stare TEXT,
        motiv TEXT, tip TEXT, expira INTEGER, schimbat TEXT, ipoteza TEXT, inchis INTEGER, ore_calcul REAL DEFAULT 0);
    CREATE TABLE IF NOT EXISTS versiune (version_id TEXT PRIMARY KEY, cand_id TEXT, parent_id TEXT, slot INTEGER, model TEXT, sha TEXT,
        creat REAL, n_antrenare INTEGER);
    CREATE TABLE IF NOT EXISTS scor (cand_id TEXT, minut INTEGER, n INTEGER, brier REAL, ll REAL, bu REAL, net_est REAL, n_alese INTEGER,
        PRIMARY KEY (cand_id, minut));
    CREATE TABLE IF NOT EXISTS generatie (slot INTEGER PRIMARY KEY, rulat_la REAL, corp TEXT);
    CREATE TABLE IF NOT EXISTS ph (k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS etapa (slot INTEGER, etapa TEXT, stare TEXT, incercari INTEGER, motiv TEXT, ult_incercare REAL,
        PRIMARY KEY (slot, etapa));
    """)
    # [audit §2] migrare reversibilă (coloane noi, NULL pe rândurile vechi): cronologia fiecărei versiuni și masca perechilor
    for tabel, col, tip in (("versiune", "limita_info", "INTEGER"), ("versiune", "calc_start", "REAL"), ("versiune", "calc_end", "REAL"),
                            ("versiune", "publicat_la", "REAL"), ("scor", "masca", "INTEGER")):
        if col not in [r[1] for r in w.execute(f"PRAGMA table_info({tabel})")]:
            w.execute(f"ALTER TABLE {tabel} ADD COLUMN {col} {tip}")
    return w


# ---------------------------------------------------------------------------------------------- date din partiții
def _citeste(obs_dosar, de_la, pana_la, pas=1, cu_etichete=True, limita=None):
    """(minute, F, out, alegere, prag, calitate, mișcare, clasă, versiune) pentru emiterile din [de_la, pana_la).
    [audit §2] `limita` = data-limită a informațiilor: o etichetă intră numai dacă label_end ≤ limita ȘI label_available_at ≤ limita
    (altfel rândul apare fără etichetă), iar prognoza numai dacă a fost emisă (emis_la) ≤ limita. Aceeași regulă pentru toate
    sursele: antrenare, notare, selecție de specialiști."""
    from .observator_m26 import _arr
    d = Path(obs_dosar) / "zi"
    rez = []
    for f in sorted(d.glob("*.db")):
        z = f.stem
        z0 = int(datetime.fromisoformat(z).replace(tzinfo=timezone.utc).timestamp())
        if z0 + 86400 <= de_la or z0 >= pana_la:
            continue
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            lim = float("inf") if limita is None else float(limita)
            cond = "" if limita is None else " AND e.label_end <= :lim AND e.label_available_at <= :lim"
            q = ("SELECT p.minut, p.f_forma, p.f, p.o_forma, p.o, p.alegere, p.prag, p.calitate, p.versiune, e.forma, e.blob FROM prognoza p "
                 + ("JOIN" if cu_etichete else "LEFT JOIN") + " eticheta e ON e.minut = p.minut" + cond
                 + " WHERE p.minut >= :a AND p.minut < :b" + ("" if limita is None else " AND p.emis_la <= :lim") + " ORDER BY p.minut")
            for m, ff, fb, of, ob, a, pr, ca, ver, ef, eb in c.execute(q, {"a": de_la, "b": pana_la, "lim": lim}):
                if (m // 60) % pas:
                    continue
                F = _arr(fb, ff).astype(float)
                lab = _arr(eb, ef).astype(float) if eb is not None else None
                rez.append(dict(minut=m, F=F, out=_arr(ob, of).astype(float), alegere=np.frombuffer(zlib.decompress(a), np.int8),
                                prag=np.frombuffer(zlib.decompress(pr), np.float32).astype(float),
                                calitate=np.frombuffer(zlib.decompress(ca), np.int8), versiune=ver, lab=lab))
    return rez


def _prezice_cand(model, F, parinte_out=None):
    out = MM.prezice(model, F, F[:, MM.IDX["spread_pb"]])
    seg = model["cfg"].get("segment")
    if seg and parinte_out is not None:
        mask = segment_masca(seg, F)
        out = np.where(mask[:, None], out, parinte_out)
    return out


def segment_masca(seg, F):
    with np.errstate(all="ignore"):
        if seg == "regim_volatil":
            s = F[:, MM.IDX["ctx_sigma"]]
            return np.nan_to_num(s) > 2 * np.nanmedian(s) if np.isfinite(s).any() else np.zeros(len(F), bool)
        if seg == "compresie":
            return np.nan_to_num(F[:, MM.IDX["compresie"]], nan=1.0) < 0.5
        if seg == "piata":
            return np.abs(np.nan_to_num(F[:, MM.IDX["piata_r60"]])) > 20
        if seg == "anomalie":
            return np.nan_to_num(F[:, MM.IDX["anomalii_1h"]]) > 0
    return np.ones(len(F), bool)


# ---------------------------------------------------------------------------------------------- statistică
def _p_unilateral(t, df):
    """p unilateral P(T ≥ t) pentru Student cu df grade (SciPy, exact); t nefinit sau df < 1 → 1 (conservator)."""
    if t is None or not math.isfinite(t) or df is None or df < 1:
        return 1.0
    try:
        from scipy import stats
        return float(stats.t.sf(t, df))
    except Exception:  # noqa: BLE001 — rezervă: normală (mai puțin conservatoare la df mic → folosită numai fără SciPy)
        return 0.5 * math.erfc(t / math.sqrt(2))


def holm(pv: dict, alfa=0.05) -> dict:
    """Holm–Bonferroni: valori ajustate MONOTONE (maxim cumulat), plafonate la 1; trece până la prima ajustată > alfa."""
    ordine = sorted(pv.items(), key=lambda kv: kv[1])
    m = len(ordine)
    out, stop, prec = {}, False, 0.0
    for j, (k, p) in enumerate(ordine):
        adj = max(prec, min(1.0, p * (m - j)))
        prec = adj
        if stop or adj > alfa:
            stop = True
            out[k] = dict(p=p, p_holm=adj, trece=False)
        else:
            out[k] = dict(p=p, p_holm=adj, trece=True)
    return out


def pereche_minute(w, cid, par, pana_la) -> dict:
    """[audit §2] Perechile candidat/părinte pe INTERSECȚIA EXACTĂ de minute notate, cu aceeași mască de exemple eligibile
    (aceleași simboluri, aceeași calitate): zi -> (n, brier_cand, brier_par, minute_comune). Zilele cu acoperire comună sub
    MIN_MINUTE_ZI_PERECHE (și ziua în curs) sunt excluse și numărate. Fără suprapunere → zero zile ⇒ „date comune insuficiente”."""
    rows = w.execute("SELECT a.minut, a.n, a.brier, b.brier FROM scor a JOIN scor b ON b.minut = a.minut AND b.cand_id = ? "
                     "WHERE a.cand_id = ? AND a.minut < ? AND a.n > 0 AND a.n = b.n "
                     "AND (a.masca IS NULL OR b.masca IS NULL OR a.masca = b.masca)", (par, cid, pana_la)).fetchall()
    zile, excl = {}, {}
    for m, n, bc, bp in rows:
        z = _zi(m)
        x = zile.get(z, [0, 0.0, 0.0, 0])
        x[0] += n
        x[1] += bc
        x[2] += bp
        x[3] += 1
        zile[z] = x
    azi = _zi(pana_la)
    for z in list(zile):
        if z == azi or zile[z][3] < MIN_MINUTE_ZI_PERECHE:
            excl[z] = zile.pop(z)[3]
    return {"zile": zile, "excluse": excl, "minute_comune": len(rows)}


def comparatie_minute(pe: dict, bloc=1) -> dict:
    """Diferența pe exemplu (părinte − candidat; pozitiv = candidatul e mai bun), o observație = o zi cu minute comune."""
    zz = sorted(pe["zile"])
    d = [pe["zile"][z][2] / pe["zile"][z][0] - pe["zile"][z][1] / pe["zile"][z][0] for z in zz]
    if bloc > 1:
        d = [sum(d[i:i + bloc]) / len(d[i:i + bloc]) for i in range(0, len(d), bloc)]
    n = len(d)
    out = dict(zile=n, minute_comune=pe["minute_comune"], zile_excluse=len(pe["excluse"]))
    if n < 2:
        return dict(out, medie=None, t=None, motiv="date comune insuficiente")
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1))
    if sd == 0:
        return dict(out, medie=m, t=None, motiv="dispersie zero: fără test")
    return dict(out, medie=m, t=m / (sd / math.sqrt(n)), se=sd / math.sqrt(n))


def comparatie_pereche(zile_c: dict, zile_p: dict, bloc=1) -> dict:
    """[vechi, păstrat pentru compatibilitate] Pe zile calendaristice comune: NU garantează minute comune — nu se mai
    folosește pentru verdicte (audit 15.12: 5 zile comune cu zero minute comune dădeau t ≈ 38)."""
    """zile: zi -> (n, brier_sum). Diferența pe exemplu (părinte − candidat; pozitiv = candidatul e mai bun), pe zile comune."""
    comune = sorted(set(zile_c) & set(zile_p))
    d = [zile_p[z][1] / zile_p[z][0] - zile_c[z][1] / zile_c[z][0] for z in comune if zile_c[z][0] and zile_p[z][0]]
    if bloc > 1:
        d = [sum(d[i:i + bloc]) / len(d[i:i + bloc]) for i in range(0, len(d), bloc)]
    n = len(d)
    if n < 2:
        return dict(zile=n, medie=None, t=None)
    m = sum(d) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (n - 1)) or 1e-12
    return dict(zile=n, medie=m, t=m / (sd / math.sqrt(n)), se=sd / math.sqrt(n))


# ---------------------------------------------------------------------------------------------- generația
class Generatii:
    def __init__(self, dosar, obs=None, log=None, ceas=None, lucratori=1):
        self.dosar = Path(dosar)
        self.ceas = ceas or time.time            # [audit §2] ora efectivă a publicării (injectabilă în simulări)
        self.lucratori = max(1, int(lucratori))  # [audit §5] lucrători de antrenare (măsurat: 2 pe lotul de probă)
        self.obs = obs
        self.log = log or (lambda m, n="info": None)
        with closing(_db(self.dosar)) as w:
            if not w.execute("SELECT 1 FROM candidat WHERE id = 'campion'").fetchone():
                cfg = MM.config_baza()
                w.execute("INSERT INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                          ("campion", None, 0, json.dumps(cfg), _hash(cfg), "campion", "modelul online (E26-M41)", "campion", None, "{}", None, None, 0))
                w.commit()

    # ---- notarea candidaților pe minutele etichetate (idempotent)
    def noteaza(self, w, pana_la):
        spot = self.dosar.name == "m26_spot"
        if spot:
            from .selectie_istorica import economic
            # Nu amestecăm vechile diagnostice LONG/SHORT cu noile diagnostice spot.
            w.execute("INSERT OR IGNORE INTO ph SELECT 'spot_v2_dupa', COALESCE(MAX(minut), -1) FROM scor")
            w.commit()
        cand = w.execute("SELECT id, config, nascut, tip FROM candidat WHERE stare IN ('activ', 'campion')").fetchall()
        ult = {cid: (w.execute("SELECT MAX(minut) FROM scor WHERE cand_id = ?", (cid,)).fetchone()[0] or 0) for cid, *_ in cand}
        start = min([max(ult[c], nas) for c, _, nas, _ in cand] or [pana_la])
        if start >= pana_la:
            return 0
        rows = _citeste(self.obs.dosar if self.obs else self.dosar, max(start, pana_la - 8 * 86400), pana_la, limita=pana_la)
        vers = {}
        for cid, vid, slot, mj, pub in w.execute("SELECT cand_id, version_id, slot, model, COALESCE(publicat_la, creat) FROM versiune ORDER BY slot"):
            vers.setdefault(cid, []).append((slot, json.loads(mj), pub))
        n = 0
        for r in rows:
            lab = r["lab"]
            if lab is None:
                continue
            mv, cls = lab[:, 0], lab[:, 1].astype(int)
            ok = np.isfinite(mv) & (r["calitate"] > 0)
            if not ok.any():
                continue
            for cid, cfgj, nas, tip in cand:
                if r["minut"] <= ult[cid] or r["minut"] < nas:
                    continue
                if cid == "campion":
                    out = r["out"]
                else:
                    # punctaj prospectiv numai pentru prognoze emise DUPĂ publicarea efectivă a versiunii (nu după termenul ei)
                    vv = [m for s, m, pub in vers.get(cid, []) if s <= r["minut"] and pub is not None and pub <= r["minut"]]
                    if not vv:
                        continue
                    out = _prezice_cand(vv[-1], r["F"], r["out"])
                br, ll, bu = MM.scoruri(out[ok], cls[ok], mv[ok])
                net, alese = 0.0, 0
                if r["minut"] % 3600 == 0:
                    sp = r["F"][:, MM.IDX["spread_pb"]]
                    if spot:
                        k = ok & np.isfinite(sp) & (sp >= 0)
                        net, _, alese = economic(out[k], mv[k], sp[k], True)
                    else:
                        a = r["alegere"][ok] if cid == "campion" else MM.alegere(out[ok])[0]
                        net = float((a * mv[ok] - np.where(a != 0, MM.cost_pb(sp[ok]), 0.0)).sum())
                        alese = int((a != 0).sum())
                w.execute("INSERT OR IGNORE INTO scor (cand_id, minut, n, brier, ll, bu, net_est, n_alese, masca) VALUES (?,?,?,?,?,?,?,?,?)",
                          (cid, r["minut"], int(ok.sum()), float(br.sum()), float(ll.sum()), float(bu.sum()), net,
                           alese, zlib.crc32(np.packbits(ok).tobytes())))
                n += 1
        w.commit()
        return n

    def _zile(self, w, cid, pana_la):
        out = {}
        for m, k, b in w.execute("SELECT minut, n, brier FROM scor WHERE cand_id = ? AND minut < ?", (cid, pana_la)):
            z = _zi(m)
            a = out.get(z, (0, 0.0))
            out[z] = (a[0] + k, a[1] + b)
        azi = _zi(pana_la)
        out.pop(azi, None)                                       # numai zile complete
        return out

    # ---- antrenarea pe lot
    def _lot(self, zile, slot):
        """[audit §5] Lotul brut al unei ferestre, citit O SINGURĂ DATĂ pe termen și reutilizat de toate configurațiile cu aceeași
        fereastră (cheia: dosarul sursă, fereastra, termenul = limita informațiilor, pasul). Imuabil; eliberat după termen."""
        cache = getattr(self, "_cache_lot", None)
        if cache is None or cache[0] != slot:           # cache-ul există numai în timpul unui termen (_antreneaza_toate)
            return _citeste(self.obs.dosar if self.obs else self.dosar, slot - zile * 86400, slot - H, pas=PAS_ESANTION, limita=slot)
        k = (str(self.obs.dosar if self.obs else self.dosar), int(zile), int(slot), PAS_ESANTION)
        if k not in cache[1]:
            cache[1][k] = _citeste(self.obs.dosar if self.obs else self.dosar, slot - zile * 86400, slot - H, pas=PAS_ESANTION, limita=slot)
        return cache[1][k]

    def _date_antrenare(self, cfg, slot):
        zile = int(cfg.get("fereastra_zile", 7))
        if cfg.get("memorie") == "scurta":
            zile = 2
        rows = self._lot(zile, slot)
        F, mv, pr = [], [], []
        for r in rows:
            if r["lab"] is None or r["minut"] + H > slot:        # purjare: ținta trebuie să se fi încheiat înainte de termen
                continue
            ok = np.isfinite(r["lab"][:, 0]) & (r["calitate"] > 0)
            if cfg.get("segment"):
                ok &= segment_masca(cfg["segment"], r["F"])
            F.append(r["F"][ok])
            mv.append(r["lab"][ok, 0])
            pr.append(r["prag"][ok])
        if not F:
            return None
        return np.vstack(F), np.concatenate(mv), np.concatenate(pr)

    def _calcul(self, cid, cfg, slot):
        """Numai calcul (fără scriere): (cid, cfg, model sau None, motiv, n, start, durata, cpu_fir)."""
        t0, m0, start = time.thread_time(), time.monotonic(), self.ceas()
        d = self._date_antrenare(cfg, slot)
        if d is None or len(d[0]) < MIN_EXEMPLE_ANTRENARE:
            return cid, cfg, None, f"date insuficiente ({0 if d is None else len(d[0])} exemple)", 0, start, time.monotonic() - m0, time.thread_time() - t0
        m = MM.antreneaza_lot(cfg, *d)
        if not MM.sanatos(m):
            return cid, cfg, None, "model nesănătos (NaN)", len(d[0]), start, time.monotonic() - m0, time.thread_time() - t0
        return cid, cfg, m, f"antrenat pe {len(d[0])} exemple", len(d[0]), start, time.monotonic() - m0, time.thread_time() - t0

    def _antreneaza_toate(self, w, lista, slot):
        """Lotul comun încărcat ÎNAINTE de paralelizare (o singură citire SQLite pe fereastră), apoi calculul în paralel;
        scrierile — secvențial, în ordinea id-urilor (rezultat identic cu rularea serială)."""
        self._cache_lot = (slot, {})
        try:
            return self._antreneaza_toate_(w, lista, slot)
        finally:
            self._cache_lot = None                       # lotul e eliberat după termen

    def _antreneaza_toate_(self, w, lista, slot):
        for _, cfg in lista:
            self._lot(2 if cfg.get("memorie") == "scurta" else int(cfg.get("fereastra_zile", 7)), slot)
        if self.lucratori > 1 and len(lista) > 1:
            import contextlib
            import os
            from concurrent.futures import ThreadPoolExecutor
            # buget comun de fire BLAS/OpenMP: lucrători × fire ≤ jumătate din procesoarele logice (restul: observator, motor)
            fire = max(1, (os.cpu_count() or 2) // (2 * self.lucratori))
            try:
                from threadpoolctl import threadpool_limits
                lim = threadpool_limits(limits=fire)
            except Exception:  # noqa: BLE001
                lim = contextlib.nullcontext()
            with lim, ThreadPoolExecutor(self.lucratori, thread_name_prefix="m26-antrenare") as ex:
                rez = list(ex.map(lambda x: self._calcul(x[0], x[1], slot), lista))
        else:
            rez = [self._calcul(c, cfg, slot) for c, cfg in lista]
        out = []
        for cid, cfg, m, mot, n, start, dur, cpu in rez:
            if m is not None:
                vid = f"{cid}@{slot}"
                par = w.execute("SELECT parinte FROM candidat WHERE id = ?", (cid,)).fetchone()
                fin = start + dur
                w.execute("INSERT OR IGNORE INTO versiune (version_id, cand_id, parent_id, slot, model, sha, creat, n_antrenare, limita_info, "
                          "calc_start, calc_end, publicat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                          (vid, cid, par[0] if par else None, slot, json.dumps(m), MM.sha_model(m), fin, n, slot, start, fin, self.ceas()))
            w.execute("UPDATE candidat SET ore_calcul = ore_calcul + ? WHERE id = ?", (cpu / 3600, cid))
            out.append((cid, mot))
        return out

    def _antreneaza(self, w, cid, cfg, slot):
        t0, m0, start = time.thread_time(), time.monotonic(), self.ceas()
        d = self._date_antrenare(cfg, slot)
        if d is None or len(d[0]) < MIN_EXEMPLE_ANTRENARE:
            return None, f"date insuficiente ({0 if d is None else len(d[0])} exemple)"
        m = MM.antreneaza_lot(cfg, *d)
        if not MM.sanatos(m):
            return None, "model nesănătos (NaN)"
        vid = f"{cid}@{slot}"
        par = w.execute("SELECT parinte FROM candidat WHERE id = ?", (cid,)).fetchone()
        fin = start + (time.monotonic() - m0)
        w.execute("INSERT OR IGNORE INTO versiune (version_id, cand_id, parent_id, slot, model, sha, creat, n_antrenare, limita_info, "
                  "calc_start, calc_end, publicat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                  (vid, cid, par[0] if par else None, slot, json.dumps(m), MM.sha_model(m), fin, len(d[0]), slot, start, fin, fin))
        # CPU atribuit corect: numai firul acestui calcul (nu tot procesul, care include observatorul)
        w.execute("UPDATE candidat SET ore_calcul = ore_calcul + ? WHERE id = ?", ((time.thread_time() - t0) / 3600, cid))
        return m, f"antrenat pe {len(d[0])} exemple"

    # ---- copii
    def _cfg_campion(self, w):
        return json.loads(w.execute("SELECT config FROM candidat WHERE id = 'campion'").fetchone()[0])

    def _incercat(self, w, cfg):
        """O configurație e consumată numai după un rezultat autentic; „fara_date” (niciodată antrenată) rămâne disponibilă."""
        return w.execute("SELECT id, stare FROM candidat WHERE cfg_hash = ? AND stare != 'fara_date'", (_hash(cfg),)).fetchone()

    def _date_disponibile(self, slot, zile=7) -> int:
        """Numărul de minute cu etichetă disponibilă până la termen (cheap, fără încărcarea tablourilor)."""
        d = Path(self.obs.dosar if self.obs else self.dosar) / "zi"
        n = 0
        for f in sorted(d.glob("*.db")):
            z0 = int(datetime.fromisoformat(f.stem).replace(tzinfo=timezone.utc).timestamp())
            if z0 + 86400 <= slot - zile * 86400 or z0 >= slot:
                continue
            try:
                with closing(sqlite3.connect(f.as_uri() + "?mode=ro", uri=True, timeout=10)) as c:
                    n += c.execute("SELECT COUNT(*) FROM prognoza p JOIN eticheta e ON e.minut = p.minut WHERE p.minut >= ? AND "
                                   "e.label_end <= ? AND e.label_available_at <= ?", (slot - zile * 86400, slot, slot)).fetchone()[0]
            except sqlite3.Error:
                continue
        return n

    def _adauga(self, w, cid, parinte, slot, cfg, tip, schimbat, ipoteza=None):
        err = MM.valideaza_config(dict(cfg, schimbat=schimbat))
        if err:
            return f"respins la validare: {err}"
        if self._incercat(w, cfg):
            return "configurație deja încercată (rezultatul, și negativ, e în registru)"
        w.execute("INSERT INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (cid, parinte, slot, json.dumps(cfg), _hash(cfg), "activ", None, tip, slot + EXPIRA_ZILE * 86400, json.dumps(schimbat), ipoteza, None, 0))
        return "născut"

    def _mutatii_posibile(self, cfg, *, cu_motive=True):
        out = []
        for f in ("l2",):
            for mult in (3.0, 1 / 3):
                v = round(float(cfg.get(f, 1.0)) * mult, 6)
                if 1e-4 <= v <= 1e3:
                    out.append(("l2", v))
        for z in (3, 14):
            if z != cfg.get("fereastra_zile"):
                out.append(("fereastra_zile", z))
        for t in MM.OPTIONALE:
            if t not in cfg["trasaturi"]:
                out.append(("trasaturi+", t))
        for t in ("compresie", "vol_rel", "anomalii_1h", "dispersie"):
            if t in cfg["trasaturi"]:
                out.append(("trasaturi-", t))
        if cfg.get("memorie") != "scurta":
            out.append(("memorie", "scurta"))
        # În replay nu cunoaștem constatările descoperite ulterior de autopsia M29.
        if not cu_motive:
            return out
        # autopsia greșelilor: motivele CONFIRMATE în afara eșantionului se propun ca intrări noi; trec prin aceeași competiție
        try:
            from . import autopsie_m26
            avute = {q["id"] for q in cfg.get("motive") or []}
            if len(avute) < 8:
                for q in autopsie_m26.motive_reale(getattr(self, "dosar", None))[:3]:
                    if q["id"] not in avute:
                        out.append(("motiv+", dict(id=q["id"], text=q["text"], cond=q["cond"])))
        except Exception:  # noqa: BLE001
            pass
        return out

    def _aplica(self, cfg, mut):
        k, v = mut
        c = json.loads(json.dumps(cfg))
        if k == "trasaturi+":
            c["trasaturi"] = c["trasaturi"] + [v]
            if v == "lider_r15_lag":
                c["lider"] = "real"
            if v.startswith("stiri"):
                c["text"] = True
            if v == "carte":
                c["carte"] = True
            return c, {"trasaturi": f"+{v}"}
        if k == "motiv+":
            c["motive"] = list(c.get("motive") or []) + [v]
            return c, {"motive": f"+{v['id']}"}
        if k == "trasaturi-":
            c["trasaturi"] = [t for t in c["trasaturi"] if t != v]
            return c, {"trasaturi": f"-{v}"}
        c[k] = v
        return c, {k: v}

    def _alege_mutatii(self, w, slot, k):
        cfg = self._cfg_campion(w)
        pos = [m for m in self._mutatii_posibile(cfg) if not self._incercat(w, self._aplica(cfg, m)[0])]
        if not pos:
            return []
        rng = np.random.default_rng(slot // SLOT)
        incheiati = w.execute("SELECT schimbat, stare, ore_calcul, id FROM candidat WHERE inchis IS NOT NULL AND tip = 'mutatie'").fetchall()
        if len(incheiati) >= 20:                                 # E26-M64
            castig = {}
            for sch, st, ore, cid in incheiati:
                tip = next(iter(json.loads(sch or "{}")), "?")
                g = castig.setdefault(tip, [0.0, 0.0])
                g[0] += 1.0 if st == "campion_promovat" else 0.0
                g[1] += max(ore or 0.0, 1e-3)
            p = []
            for m in pos:
                tip = "trasaturi" if m[0].startswith("trasaturi") else m[0]
                g = castig.get(tip, [0.0, 1e-3])
                p.append(g[0] / g[1] + 1e-3)
            p = np.array(p) / sum(p)
            p = 0.8 * p + 0.2 / len(pos)
            idx = rng.choice(len(pos), size=min(k, len(pos)), replace=False, p=p)
        else:
            # [M28] cercetarea istorică dă PRIORITATE (nu promovare): promițător × 2, mai slab × 0,5, restul × 1
            try:
                from .cercetare_istorica import prioritati
                # Cercetarea pornește din configurația de bază. Nu extrapolăm la un alt părinte sau altă piață.
                pr = prioritati(set_piete=self.dosar.name, limita=slot) if cfg == MM.config_baza() else {}
            except Exception:  # noqa: BLE001
                pr = {}
            if pr:
                p = np.array([pr.get(json.dumps(list(m)), 1.0) for m in pos], float)
                idx = rng.choice(len(pos), size=min(k, len(pos)), replace=False, p=p / p.sum())
            else:
                idx = rng.choice(len(pos), size=min(k, len(pos)), replace=False)
        return [pos[i] for i in sorted(idx)]

    def _specialisti(self, w, slot):
        """E26-M57: ipotezele recurente din fișe (≥ 3 zile distincte, ≥ 10 cazuri) → propuneri."""
        from collections import defaultdict
        d = Path(self.obs.dosar if self.obs else self.dosar) / "zi"
        cnt, zile = defaultdict(int), defaultdict(set)
        for f in sorted(d.glob("*.db"))[-14:]:
            with closing(sqlite3.connect(str(f), timeout=10)) as c:
                for tip, ip, minut in c.execute("SELECT tip, ipoteze, minut FROM episod WHERE tip IN ('salt_ratat', 'sens_invers', 'semnal_tardiv', 'semnal_fals') "
                                                "AND minut + 3600 <= ?", (slot,)):   # fișa există abia după maturizarea orizontului de 60 min
                    for h in json.loads(ip or "[]"):
                        k = h.split(":")[0]
                        cnt[k] += 1
                        zile[k].add(_zi(minut))
        harta = {"lider": ("trasaturi+", "lider_r15_lag"), "text": ("trasaturi+", "stiri_n"), "regim": ("segment", "regim_volatil"),
                 "compresie": ("segment", "compresie"), "piața": ("segment", "piata"), "anomalie la secundă ignorată de prognoza de minut": ("segment", "anomalie")}
        out = []
        for k in sorted(cnt, key=lambda x: -cnt[x]):
            if cnt[k] >= 10 and len(zile[k]) >= 3 and k in harta:
                out.append((k, harta[k], cnt[k], len(zile[k])))
        return out

    def _martori(self, w) -> int:
        return w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ' AND tip IN ('control', 'inghetat')").fetchone()[0]

    # ---- derivă (E26-M43)
    def _deriva(self, w, pana_la):
        st = json.loads((w.execute("SELECT v FROM ph WHERE k = 'campion'").fetchone() or ['{}'])[0])
        ult = st.get("ult", 0)
        rows = w.execute("SELECT minut, n, brier FROM scor WHERE cand_id = 'campion' AND minut > ? AND minut < ? ORDER BY minut", (ult, pana_la)).fetchall()
        ore = {}
        for m, n, b in rows:
            o = ore.setdefault(m // H, [0, 0.0])
            o[0] += n
            o[1] += b
        alerta = False
        for h in sorted(ore):
            if h * H + H > pana_la:
                break
            x = ore[h][1] / max(ore[h][0], 1)
            st["n"] = st.get("n", 0) + 1
            st["medie"] = st.get("medie", x) + (x - st.get("medie", x)) / st["n"]
            st["m"] = st.get("m", 0.0) + x - st["medie"] - 0.005
            st["M"] = min(st.get("M", 0.0), st["m"])
            if st["n"] > 48 and st["m"] - st["M"] > 0.5:
                alerta = True
                st["m"], st["M"] = 0.0, 0.0
            st["ult"] = h * H + H - 60
        w.execute("INSERT OR REPLACE INTO ph VALUES ('campion', ?)", (json.dumps(st),))
        return alerta

    # ---- termenul
    def ciclu(self, acum_s: int | None = None, intarziere_p99_s: float = 0.0) -> dict:
        acum = int(acum_s or time.time())
        slot = acum // SLOT * SLOT
        with closing(_db(self.dosar)) as w:
            if w.execute("SELECT 1 FROM generatie WHERE slot = ?", (slot,)).fetchone():
                return dict(stare="termen deja rulat", slot=slot)
            # [audit §4] amânarea NU consumă termenul: stare persistentă pe etapă, reîncercare cu pauză progresivă, limită
            et = w.execute("SELECT stare, incercari, ult_incercare FROM etapa WHERE slot = ? AND etapa = 'generatie'", (slot,)).fetchone()
            inc = et[1] if et else 0
            fara_antrenare = False
            if intarziere_p99_s > 1.0:
                if inc < MAX_AMANARI:
                    pauza = PAUZA_AMANARE_S * 2 ** inc
                    motiv = f"amânat: întârzierea p99 {intarziere_p99_s:.2f} s > 1 s (încercarea {inc + 1}/{MAX_AMANARI}, următoarea peste {pauza} s)"
                    w.execute("INSERT OR REPLACE INTO etapa VALUES (?,?,?,?,?,?)", (slot, "generatie", "amânat", inc + 1, motiv, self.ceas()))
                    w.commit()
                    return dict(stare="amânat", slot=slot, antrenare=motiv, urmatoarea_incercare_s=pauza, incercari=inc + 1)
                fara_antrenare = True
            rez = dict(slot=slot, evaluator_sha=MM.sha_evaluator(), nasteri=[], verdicte={}, antrenari={}, promovari=[],
                       incercari=inc + 1, limita_date=slot)
            rez["notate"] = self.noteaza(w, slot)
            campion_z = self._zile(w, "campion", slot)
            # 1. verdicte (respingere oricând la regresie clară; promovare numai la termenul fix săptămânal)
            fix = datetime.fromtimestamp(slot, timezone.utc).weekday() == 0 and slot % 86400 == 0
            familie = {}
            for cid, par, cfgj, tip, exp, nas in w.execute("SELECT id, parinte, config, tip, expira, nascut FROM candidat WHERE stare = 'activ'").fetchall():
                pe = pereche_minute(w, cid, par or "campion", slot)
                c1 = comparatie_minute(pe, 1)
                c2 = comparatie_minute(pe, 2)
                antrenat = w.execute("SELECT 1 FROM versiune WHERE cand_id = ? LIMIT 1", (cid,)).fetchone() is not None
                v = dict(zile=c1["zile"], minute_comune=c1["minute_comune"], zile_excluse=c1["zile_excluse"], diferenta_brier=c1["medie"],
                         t=c1["t"], t_bloc2=c2["t"], tip=tip, motiv_date=c1.get("motiv"))
                if c1["zile"] >= MIN_ZILE_VERDICT and c1["t"] is not None and c1["t"] < -3:
                    w.execute("UPDATE candidat SET stare = 'respins', motiv = ?, inchis = ? WHERE id = ?",
                              (f"regresie clară față de părinte (t = {c1['t']:.2f})", slot, cid))
                    v["verdict"] = "respins (regresie)"
                elif exp and slot >= exp and not antrenat and tip not in MARTORI:
                    # lipsa datelor nu e un rezultat negativ: ipoteza rămâne disponibilă și se reia când datele ajung
                    w.execute("UPDATE candidat SET stare = 'fara_date', motiv = 'expirat fără nicio antrenare (date insuficiente); se reia', "
                              "inchis = ? WHERE id = ?", (slot, cid))
                    v["verdict"] = "fără date (nu e rezultat negativ; ipoteza se reia)"
                elif exp and slot >= exp:
                    w.execute("UPDATE candidat SET stare = 'arhivat', motiv = 'expirat fără avantaj dovedit', inchis = ? WHERE id = ?", (slot, cid))
                    v["verdict"] = "arhivat (expirat)"
                elif c1["zile"] >= MIN_ZILE_TERMEN and c1["t"] is not None and tip not in MARTORI:
                    familie[cid] = _p_unilateral(c1["t"], c1["zile"] - 1)
                    v["verdict"] = "la termen" if fix else "în probă (promovare numai la termenul fix)"
                else:
                    v["verdict"] = f"în probă ({c1['zile']} zile complete)"
                rez["verdicte"][cid] = v
            if fix and familie:
                h = holm(familie)
                rez["holm"] = h
                castig = [c for c, x in h.items() if x["trece"]]
                # [audit §2] un specialist pe segment nu se promovează cât observatorul nu aplică același mecanism
                # specialist/părinte ca evaluarea: rămâne în evaluare (paritate)
                for c in list(castig):
                    if json.loads(w.execute("SELECT config FROM candidat WHERE id = ?", (c,)).fetchone()[0]).get("segment"):
                        castig.remove(c)
                        rez["verdicte"][c]["verdict"] = "trece Holm, dar rămâne în evaluare (specialist: paritate evaluare/observator)"
                if castig:
                    best = max(castig, key=lambda c: rez["verdicte"][c]["diferenta_brier"] or 0)
                    vv = w.execute("SELECT model FROM versiune WHERE cand_id = ? ORDER BY slot DESC LIMIT 1", (best,)).fetchone()
                    cfgb = json.loads(w.execute("SELECT config FROM candidat WHERE id = ?", (best,)).fetchone()[0])
                    if vv and self.obs is not None and self.obs.inlocuieste_campion(json.loads(vv[0]), f"{best}@{slot}", "campion", "Holm la termenul fix"):
                        w.execute("UPDATE candidat SET config = ?, cfg_hash = ? WHERE id = 'campion'", (json.dumps(cfgb), _hash(cfgb)))
                        w.execute("UPDATE candidat SET stare = 'campion_promovat', inchis = ?, motiv = 'Holm la termenul fix' WHERE id = ?", (slot, best))
                        rez["promovari"].append(best)
            # 2. derivă → concurent cu memorie scurtă
            if self._deriva(w, slot):
                cfg = dict(self._cfg_campion(w), memorie="scurta")
                rez["nasteri"].append(dict(id=f"deriva@{slot}", rezultat=self._adauga(w, f"deriva@{slot}", "campion", slot, cfg, "mutatie",
                                                                                     {"memorie": "scurta"}, "E26-M43 derivă")))
            # 3. operațional: întârziere mare → antrenarea se amână (monitorizarea are prioritate)
            disp = self._date_disponibile(slot)
            rez["minute_cu_eticheta_7z"] = disp
            if fara_antrenare:
                rez["antrenare"] = f"rulat fără antrenare după {MAX_AMANARI} amânări (întârzierea p99 {intarziere_p99_s:.2f} s)"
            else:
                active = w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ' AND tip NOT IN ('control', 'inghetat')").fetchone()[0]
                loc = max(0, min(COPII_PE_CICLU, MAX_CONCURENTI - active))
                if disp * 195 // PAS_ESANTION < MIN_EXEMPLE_ANTRENARE and disp < MIN_EXEMPLE_ANTRENARE:
                    # [audit §4] fără date nu se consumă ipoteze: nașterile se amână (motiv vizibil), nu se arhivează
                    rez["nasteri_amanate"] = f"date insuficiente pentru antrenare ({disp} minute etichetate în 7 zile): ipotezele așteaptă"
                    loc = 0
                for k, (tipm, val), n, nz in self._specialisti(w, slot)[:loc]:
                    cfg0 = self._cfg_campion(w)
                    if tipm == "segment":
                        cfg, sch = dict(cfg0, segment=val), {"segment": val}
                    else:
                        cfg, sch = self._aplica(cfg0, ("trasaturi+", val))
                    cid = f"spec-{val}@{slot}"
                    r = self._adauga(w, cid, "campion", slot, cfg, "specialist", sch, f"{k}: {n} cazuri în {nz} zile")
                    rez["nasteri"].append(dict(id=cid, rezultat=r, ipoteza=k))
                    if r == "născut":
                        loc -= 1
                        if val == "lider_r15_lag" and self._martori(w) < MAX_MARTORI:   # martorul E26-M18, buget separat
                            cfgc = dict(cfg, lider="permutat")
                            rez["nasteri"].append(dict(id=f"ctrl-lider-permutat@{slot}",
                                                       rezultat=self._adauga(w, f"ctrl-lider-permutat@{slot}", cid, slot, cfgc, "control", {"lider": "permutat"})))
                for mut in self._alege_mutatii(w, slot, loc):
                    cfg, sch = self._aplica(self._cfg_campion(w), mut)
                    cid = f"mut-{list(sch)[0]}-{_hash(sch)[:6]}@{slot}"
                    r = self._adauga(w, cid, "campion", slot, cfg, "mutatie", sch)
                    rez["nasteri"].append(dict(id=cid, rezultat=r, schimbat=sch))
                    if r == "născut" and mut == ("trasaturi+", "lider_r15_lag") and self._martori(w) < MAX_MARTORI:
                        cfgc = dict(cfg, lider="permutat")
                        rez["nasteri"].append(dict(id=f"ctrl-lider-permutat@{slot}",
                                                   rezultat=self._adauga(w, f"ctrl-lider-permutat@{slot}", cid, slot, cfgc, "control", {"lider": "permutat"})))
                # înghețatul campionului (E26-M41: online vs versiunea înghețată)
                if self.obs is not None:
                    vid = f"inghetat@{slot}"
                    w.execute("UPDATE candidat SET stare = 'arhivat', motiv = 'înlocuit de înghețatul nou', inchis = ? WHERE tip = 'inghetat' AND stare = 'activ'", (slot,))
                    with self.obs.lacat:
                        m = json.loads(json.dumps(self.obs.stare_ckpt["model"]))
                    cfg = dict(m["cfg"], memorie="inghetat")
                    w.execute("INSERT OR IGNORE INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                              (vid, "campion", slot, json.dumps(cfg), _hash([cfg, slot]), "activ", None, "inghetat", slot + 2 * 86400, "{}",
                               "E26-M41: campionul înghețat la termen", None, 0))
                    pub = self.ceas()                       # înghețat ACUM (după o repornire: mai târziu decât termenul) — fără retrodatare
                    w.execute("INSERT OR IGNORE INTO versiune (version_id, cand_id, parent_id, slot, model, sha, creat, n_antrenare, limita_info, "
                              "calc_start, calc_end, publicat_la) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                              (f"{vid}@{slot}", vid, "campion", slot, json.dumps(m), MM.sha_model(m), pub, m.get("n_upd", 0), slot, pub, pub, pub))
                # reantrenarea candidaților activi: lotul comun pe fereastră (citit o dată), calculul în LUCRATORI fire (NumPy
                # eliberează GIL-ul în algebra liniară), un singur coordonator scrie în ordine deterministă
                lista = w.execute("SELECT id, config, tip FROM candidat WHERE stare = 'activ' AND tip != 'inghetat' ORDER BY id").fetchall()
                t_ant = time.monotonic()
                for cid, mot in self._antreneaza_toate(w, [(c, json.loads(j)) for c, j, _ in lista], slot):
                    rez["antrenari"][cid] = mot
                rez["antrenare_s"] = round(time.monotonic() - t_ant, 3)
                rez["lucratori"] = self.lucratori
                self._cache_lot = None
            rez["variante_incercate"] = w.execute("SELECT COUNT(*) FROM candidat WHERE id != 'campion'").fetchone()[0]
            rez["active"] = w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ'").fetchone()[0]
            rez["active_concurenti"] = w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ' AND tip NOT IN ('control', 'inghetat')").fetchone()[0]
            rez["active_martori"] = self._martori(w)
            w.execute("INSERT OR REPLACE INTO etapa VALUES (?,?,?,?,?,?)", (slot, "generatie", "rulat", inc + 1, rez.get("antrenare"), self.ceas()))
            w.execute("INSERT OR IGNORE INTO generatie VALUES (?,?,?)", (slot, time.time(), json.dumps(rez, default=str)))
            w.commit()
            return rez

    def raport(self) -> dict:
        with closing(_db(self.dosar)) as w:
            cand = []
            prag_net = -1
            if self.dosar.name == "m26_spot":
                prag = w.execute("SELECT v FROM ph WHERE k='spot_v2_dupa'").fetchone()
                prag_net = int(prag[0]) if prag else 2**62
            for cid, par, nas, cfgj, st, mot, tip, sch, ip, ore in w.execute(
                    "SELECT id, parinte, nascut, config, stare, motiv, tip, schimbat, ipoteza, ore_calcul FROM candidat ORDER BY nascut DESC, id"):
                n, b = w.execute("SELECT COALESCE(SUM(n),0), COALESCE(SUM(brier),0) FROM scor WHERE cand_id = ?", (cid,)).fetchone()
                ne, na = w.execute("SELECT COALESCE(SUM(net_est),0), COALESCE(SUM(n_alese),0) FROM scor "
                                   "WHERE cand_id = ? AND minut > ?", (cid, prag_net)).fetchone()
                cand.append(dict(id=cid, parinte=par, nascut=nas, stare=st, motiv=mot, tip=tip, schimbat=json.loads(sch or "{}"), ipoteza=ip,
                                 exemple=n, brier=round(b / n, 5) if n else None, net_estimat_pb=round(ne, 1), alegeri=na,
                                 ore_calcul=round(ore or 0, 4)))
            gen = [dict(slot=s, **{k: v for k, v in json.loads(c).items() if k in ("verdicte", "nasteri", "promovari", "antrenare", "variante_incercate",
                                                                                   "active", "evaluator_sha", "notate", "holm")})
                   for s, c in w.execute("SELECT slot, corp FROM generatie ORDER BY slot DESC LIMIT 8")]
            # [audit §2] istoricul posibil afectat, marcat explicit (nu înlocuit în tăcere): scoruri fără mască (perechile vechi pe
            # zile calendaristice) și versiuni fără ora publicării (notate după termen, nu după publicare)
            pre = dict(scoruri_fara_masca=w.execute("SELECT COUNT(*) FROM scor WHERE masca IS NULL").fetchone()[0],
                       versiuni_fara_publicare=w.execute("SELECT COUNT(*) FROM versiune WHERE publicat_la IS NULL").fetchone()[0],
                       nota="Notate înainte de corecțiile din 15.12: rămân în registru, marcate „retrospectiv/pre-audit”; nu intră în "
                            "perechile pe minute comune decât cu n egal; versiunile fără ora publicării sunt notate după `creat` "
                            "(ora reală a scrierii), nu după termen. Nu se recalculează: lipsește masca exactă a exemplelor.")
        return dict(candidati=cand[:40], generatii=gen, variante_incercate=len(cand) - 1, istoric_pre_audit=pre,
                    regim_net=("spot LONG, costuri implicite M27, numai scoruri v2" if self.dosar.name == "m26_spot" else "perpetue"),
                    nota="Brier pe 3 clase pe exemplu (mai mic = mai bun); netul estimat pe cohorta 00 la mijloc (nu executabil) — "
                         "numai pentru comparația între candidați. Promovarea: numai la termenul fix săptămânal, Holm.")
