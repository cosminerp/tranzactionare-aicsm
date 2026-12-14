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
MAX_CONCURENTI = 8
COPII_PE_CICLU = 2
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
    """)
    return w


# ---------------------------------------------------------------------------------------------- date din partiții
def _citeste(obs_dosar, de_la, pana_la, pas=1, cu_etichete=True):
    """(minute, F, out, alegere, prag, calitate, mișcare, clasă, versiune) pentru emiterile din [de_la, pana_la)."""
    from .observator_m26 import _arr
    d = Path(obs_dosar) / "zi"
    rez = []
    for f in sorted(d.glob("*.db")):
        z = f.stem
        z0 = int(datetime.fromisoformat(z).replace(tzinfo=timezone.utc).timestamp())
        if z0 + 86400 <= de_la or z0 >= pana_la:
            continue
        with closing(sqlite3.connect(str(f), timeout=10)) as c:
            q = ("SELECT p.minut, p.f_forma, p.f, p.o_forma, p.o, p.alegere, p.prag, p.calitate, p.versiune, e.forma, e.blob FROM prognoza p "
                 + ("JOIN" if cu_etichete else "LEFT JOIN") + " eticheta e ON e.minut = p.minut WHERE p.minut >= ? AND p.minut < ? ORDER BY p.minut")
            for m, ff, fb, of, ob, a, pr, ca, ver, ef, eb in c.execute(q, (de_la, pana_la)):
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
    """p unilateral pentru t (aproximare normală pentru df ≥ 3; conservator: Student cu corecție Cornish-Fisher simplă)."""
    if not math.isfinite(t):
        return 1.0
    z = t * (1 - 1 / (4 * max(df, 1))) / math.sqrt(1 + t * t / (2 * max(df, 1)))
    return 0.5 * math.erfc(z / math.sqrt(2))


def holm(pv: dict, alfa=0.05) -> dict:
    ordine = sorted(pv.items(), key=lambda kv: kv[1])
    m = len(ordine)
    out, stop = {}, False
    for j, (k, p) in enumerate(ordine):
        adj = min(1.0, p * (m - j))
        if stop or adj > alfa:
            stop = True
            out[k] = dict(p=p, p_holm=adj, trece=False)
        else:
            out[k] = dict(p=p, p_holm=adj, trece=True)
    return out


def comparatie_pereche(zile_c: dict, zile_p: dict, bloc=1) -> dict:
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
    def __init__(self, dosar, obs=None, log=None):
        self.dosar = Path(dosar)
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
        cand = w.execute("SELECT id, config, nascut, tip FROM candidat WHERE stare IN ('activ', 'campion')").fetchall()
        ult = {cid: (w.execute("SELECT MAX(minut) FROM scor WHERE cand_id = ?", (cid,)).fetchone()[0] or 0) for cid, *_ in cand}
        start = min([max(ult[c], nas) for c, _, nas, _ in cand] or [pana_la])
        if start >= pana_la:
            return 0
        rows = _citeste(self.obs.dosar if self.obs else self.dosar, max(start, pana_la - 8 * 86400), pana_la)
        vers = {}
        for cid, vid, slot, mj in w.execute("SELECT cand_id, version_id, slot, model FROM versiune ORDER BY slot"):
            vers.setdefault(cid, []).append((slot, json.loads(mj)))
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
                    vv = [m for s, m in vers.get(cid, []) if s <= r["minut"]]
                    if not vv:
                        continue
                    out = _prezice_cand(vv[-1], r["F"], r["out"])
                br, ll, bu = MM.scoruri(out[ok], cls[ok], mv[ok])
                if cid == "campion":
                    a = r["alegere"][ok]
                else:
                    a, _ = MM.alegere(out[ok])
                net = float((a * mv[ok] - np.where(a != 0, MM.cost_pb(r["F"][ok, MM.IDX["spread_pb"]]), 0.0)).sum()) if r["minut"] % 3600 == 0 else 0.0
                w.execute("INSERT OR IGNORE INTO scor VALUES (?,?,?,?,?,?,?,?)",
                          (cid, r["minut"], int(ok.sum()), float(br.sum()), float(ll.sum()), float(bu.sum()), net, int((a != 0).sum()) if r["minut"] % 3600 == 0 else 0))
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
    def _date_antrenare(self, cfg, slot):
        zile = int(cfg.get("fereastra_zile", 7))
        if cfg.get("memorie") == "scurta":
            zile = 2
        rows = _citeste(self.obs.dosar if self.obs else self.dosar, slot - zile * 86400, slot - H, pas=PAS_ESANTION)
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

    def _antreneaza(self, w, cid, cfg, slot):
        t0 = time.process_time()
        d = self._date_antrenare(cfg, slot)
        if d is None or len(d[0]) < 200:
            return None, f"date insuficiente ({0 if d is None else len(d[0])} exemple)"
        m = MM.antreneaza_lot(cfg, *d)
        if not MM.sanatos(m):
            return None, "model nesănătos (NaN)"
        vid = f"{cid}@{slot}"
        par = w.execute("SELECT parinte FROM candidat WHERE id = ?", (cid,)).fetchone()
        w.execute("INSERT OR IGNORE INTO versiune VALUES (?,?,?,?,?,?,?,?)", (vid, cid, par[0] if par else None, slot, json.dumps(m),
                                                                              MM.sha_model(m), time.time(), len(d[0])))
        w.execute("UPDATE candidat SET ore_calcul = ore_calcul + ? WHERE id = ?", ((time.process_time() - t0) / 3600, cid))
        return m, f"antrenat pe {len(d[0])} exemple"

    # ---- copii
    def _cfg_campion(self, w):
        return json.loads(w.execute("SELECT config FROM candidat WHERE id = 'campion'").fetchone()[0])

    def _incercat(self, w, cfg):
        return w.execute("SELECT id, stare FROM candidat WHERE cfg_hash = ?", (_hash(cfg),)).fetchone()

    def _adauga(self, w, cid, parinte, slot, cfg, tip, schimbat, ipoteza=None):
        err = MM.valideaza_config(dict(cfg, schimbat=schimbat))
        if err:
            return f"respins la validare: {err}"
        if self._incercat(w, cfg):
            return "configurație deja încercată (rezultatul, și negativ, e în registru)"
        w.execute("INSERT INTO candidat VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (cid, parinte, slot, json.dumps(cfg), _hash(cfg), "activ", None, tip, slot + EXPIRA_ZILE * 86400, json.dumps(schimbat), ipoteza, None, 0))
        return "născut"

    def _mutatii_posibile(self, cfg):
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
                                                "AND minut < ?", (slot,)):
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
            rez = dict(slot=slot, evaluator_sha=MM.sha_evaluator(), nasteri=[], verdicte={}, antrenari={}, promovari=[])
            rez["notate"] = self.noteaza(w, slot)
            campion_z = self._zile(w, "campion", slot)
            # 1. verdicte (respingere oricând la regresie clară; promovare numai la termenul fix săptămânal)
            fix = datetime.fromtimestamp(slot, timezone.utc).weekday() == 0 and slot % 86400 == 0
            familie = {}
            for cid, par, cfgj, tip, exp, nas in w.execute("SELECT id, parinte, config, tip, expira, nascut FROM candidat WHERE stare = 'activ'").fetchall():
                zc = self._zile(w, cid, slot)
                zp = self._zile(w, par or "campion", slot) if par != "campion" else campion_z
                c1 = comparatie_pereche(zc, zp, 1)
                c2 = comparatie_pereche(zc, zp, 2)
                v = dict(zile=c1["zile"], diferenta_brier=c1["medie"], t=c1["t"], t_bloc2=c2["t"], tip=tip)
                if c1["zile"] >= MIN_ZILE_VERDICT and c1["t"] is not None and c1["t"] < -3:
                    w.execute("UPDATE candidat SET stare = 'respins', motiv = ?, inchis = ? WHERE id = ?",
                              (f"regresie clară față de părinte (t = {c1['t']:.2f})", slot, cid))
                    v["verdict"] = "respins (regresie)"
                elif exp and slot >= exp:
                    w.execute("UPDATE candidat SET stare = 'arhivat', motiv = 'expirat fără avantaj dovedit', inchis = ? WHERE id = ?", (slot, cid))
                    v["verdict"] = "arhivat (expirat)"
                elif c1["zile"] >= MIN_ZILE_TERMEN and c1["t"] is not None and tip not in ("inghetat", "control"):
                    familie[cid] = _p_unilateral(c1["t"], c1["zile"] - 1)
                    v["verdict"] = "la termen" if fix else "în probă (promovare numai la termenul fix)"
                else:
                    v["verdict"] = f"în probă ({c1['zile']} zile complete)"
                rez["verdicte"][cid] = v
            if fix and familie:
                h = holm(familie)
                rez["holm"] = h
                castig = [c for c, x in h.items() if x["trece"]]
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
            if intarziere_p99_s > 1.0:
                rez["antrenare"] = f"amânată: întârzierea p99 {intarziere_p99_s:.2f} s > 1 s"
            else:
                active = w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ'").fetchone()[0]
                loc = max(0, min(COPII_PE_CICLU, MAX_CONCURENTI - active))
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
                        if val == "lider_r15_lag":               # martorul E26-M18: lider permutat, aceeași structură
                            cfgc = dict(cfg, lider="permutat")
                            rez["nasteri"].append(dict(id=f"ctrl-lider-permutat@{slot}",
                                                       rezultat=self._adauga(w, f"ctrl-lider-permutat@{slot}", cid, slot, cfgc, "control", {"lider": "permutat"})))
                for mut in self._alege_mutatii(w, slot, loc):
                    cfg, sch = self._aplica(self._cfg_campion(w), mut)
                    cid = f"mut-{list(sch)[0]}-{_hash(sch)[:6]}@{slot}"
                    r = self._adauga(w, cid, "campion", slot, cfg, "mutatie", sch)
                    rez["nasteri"].append(dict(id=cid, rezultat=r, schimbat=sch))
                    if r == "născut" and mut == ("trasaturi+", "lider_r15_lag"):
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
                    w.execute("INSERT OR IGNORE INTO versiune VALUES (?,?,?,?,?,?,?,?)", (f"{vid}@{slot}", vid, "campion", slot, json.dumps(m),
                                                                                          MM.sha_model(m), time.time(), m.get("n_upd", 0)))
                # reantrenarea candidaților activi (un singur antrenament concurent: secvențial, în acest fir)
                for cid, cfgj, tip in w.execute("SELECT id, config, tip FROM candidat WHERE stare = 'activ' AND tip != 'inghetat'").fetchall():
                    m, mot = self._antreneaza(w, cid, json.loads(cfgj), slot)
                    rez["antrenari"][cid] = mot
            rez["variante_incercate"] = w.execute("SELECT COUNT(*) FROM candidat WHERE id != 'campion'").fetchone()[0]
            rez["active"] = w.execute("SELECT COUNT(*) FROM candidat WHERE stare = 'activ'").fetchone()[0]
            w.execute("INSERT OR IGNORE INTO generatie VALUES (?,?,?)", (slot, time.time(), json.dumps(rez, default=str)))
            w.commit()
            return rez

    def raport(self) -> dict:
        with closing(_db(self.dosar)) as w:
            cand = []
            for cid, par, nas, cfgj, st, mot, tip, sch, ip, ore in w.execute(
                    "SELECT id, parinte, nascut, config, stare, motiv, tip, schimbat, ipoteza, ore_calcul FROM candidat ORDER BY nascut DESC, id"):
                n, b = w.execute("SELECT COALESCE(SUM(n),0), COALESCE(SUM(brier),0) FROM scor WHERE cand_id = ?", (cid,)).fetchone()
                ne, na = w.execute("SELECT COALESCE(SUM(net_est),0), COALESCE(SUM(n_alese),0) FROM scor WHERE cand_id = ?", (cid,)).fetchone()
                cand.append(dict(id=cid, parinte=par, nascut=nas, stare=st, motiv=mot, tip=tip, schimbat=json.loads(sch or "{}"), ipoteza=ip,
                                 exemple=n, brier=round(b / n, 5) if n else None, net_estimat_pb=round(ne, 1), alegeri=na,
                                 ore_calcul=round(ore or 0, 4)))
            gen = [dict(slot=s, **{k: v for k, v in json.loads(c).items() if k in ("verdicte", "nasteri", "promovari", "antrenare", "variante_incercate",
                                                                                   "active", "evaluator_sha", "notate", "holm")})
                   for s, c in w.execute("SELECT slot, corp FROM generatie ORDER BY slot DESC LIMIT 8")]
        return dict(candidati=cand[:40], generatii=gen, variante_incercate=len(cand) - 1,
                    nota="Brier pe 3 clase pe exemplu (mai mic = mai bun); netul estimat pe cohorta 00 la mijloc (nu executabil) — "
                         "numai pentru comparația între candidați. Promovarea: numai la termenul fix săptămânal, Holm.")
