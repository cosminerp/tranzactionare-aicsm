"""Mandatul 21 — emitentul prospectiv: la închiderea fiecărei bare eligibile (6 h: 00/06/12/18 UTC; 24 h: 00 UTC) aduce datele
publice proaspete, verifică faptul că ultima bară este exact cea închisă acum, aplică modelul ÎNGHEȚAT al cohortei și scrie
predicțiile în registru în cel mult 60 s. Apoi îngheață cotațiile (instantanee Kraken Futures), maturizează predicțiile scadente
numai din registru și mută contul virtual M21. Nimic de aici nu atinge ordinele, cheile sau setările.

Antrenarea (zilnică, în `cercetare_m20`) e separată de emitere: emitentul folosește numai modelele înghețate ale cohortelor.
Ceasul: ora serverului Kraken (decalajul față de ceasul stației e măsurat la fiecare instantaneu), ca fereastra de 60 s să fie
măsurată față de închiderea reală a barei, nu față de un ceas local decalat.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from . import cercetare_m20 as cm
from . import colector_kraken as ck
from . import registru_m21 as rg

VERSIUNE = "emitent-m21-1"
H = rg.H
CONTRACTE = ck.CONTRACTE
URL_TICKERS = "https://futures.kraken.com/derivatives/api/v3/tickers"
# strategiile emise prospectiv (B, acoperită, are două picioare și rămâne în cercetare); coșul concurează cu C
STRATEGII_EMISE = ("total_logit_economic", "C_beta_reziduu", "A_economic", "T_mereu", "C_mereu", "cos_total_logit")
REANTRENARE_ZILE = 7                 # o cohortă-provocator nouă pe săptămână (luni 00 UTC), după emitere
COHORTE_ACTIVE = 3                   # cele mai noi 3 cohorte emit; cele vechi rămân în registru, fără emiteri noi


class Ceas:
    """Ora corectată cu decalajul serverului Kraken (mediana ultimelor măsurători)."""

    def __init__(self):
        self.dec = []

    def masoara(self, server_ms: int, t0: int, t1: int):
        self.dec = (self.dec + [server_ms - (t0 + t1) // 2])[-15:]

    def __call__(self) -> int:
        d = int(np.median(self.dec)) if self.dec else 0
        return time.time_ns() // 1_000_000 + d

    @property
    def decalaj_ms(self):
        return int(np.median(self.dec)) if self.dec else None


def _get_json(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


def citeste_tickers(get=_get_json, ceas: Ceas | None = None):
    t0 = time.time_ns() // 1_000_000
    d = get(URL_TICKERS)
    t1 = time.time_ns() // 1_000_000
    srv = None
    try:
        srv = int(pd.Timestamp(d.get("serverTime")).value // 1_000_000)
    except Exception:  # noqa: BLE001
        srv = None
    if ceas is not None and srv:
        ceas.masoara(srv, t0, t1)
    ts = ceas() if ceas is not None else t1
    out = []
    for x in d.get("tickers") or []:
        s = str(x.get("symbol", "")).upper()
        if s in CONTRACTE:
            out.append((int(ts), s, x.get("bid"), x.get("ask"), x.get("bidSize"), x.get("askSize"), x.get("markPrice"),
                        x.get("fundingRate"), "kraken-futures-v3-tickers", srv))
    return out


def urmatorul_moment(T_ultim, acum_ms: int) -> int:
    """Ora fixă la care rulează următorul ciclu: ora de după ultimul ciclu (nu „ora de după acum”: un instantaneu care se termină
    după ora fixă nu are voie să sară peste ea). Un ciclu întârziat rulează imediat; emiterea lui devine „ratată” dacă a trecut
    fereastra de 60 s, nu se pierde în tăcere."""
    if T_ultim is None:
        return (acum_ms // H + 1) * H
    if acum_ms - (T_ultim + H) > H:                                   # stația a dormit: se reia de la ora curentă; golul e marcat ratat
        return (acum_ms // H) * H
    return T_ultim + H


def pauza_intre_ore(T: int, acum_ms: int, pas_s: float = 300.0) -> float:
    """Secundele până la următorul instantaneu între ore: cel mult 5 minute și niciodată peste T + H − 90 s."""
    return max(0.0, min(pas_s, (T + H - 90_000 - acum_ms) / 1000))


def finantare_din(folder: Path):
    """Ratele relative orare pe (de_la, pana_la]; None dacă seria nu e completă (nu se completează)."""
    cache = {}

    def f(simbol, de_la_ms, pana_la_ms):
        fi = Path(folder) / f"{simbol}_funding.csv"
        if not fi.exists():
            return None
        mt = fi.stat().st_mtime
        if cache.get(simbol, (None,))[0] != mt:
            d = pd.read_csv(fi)
            cache[simbol] = (mt, d.set_index(d["epoch_s"].astype("int64") * 1000)["relative_funding_rate"].astype(float))
        s = cache[simbol][1]
        a = s[(s.index > de_la_ms) & (s.index <= pana_la_ms)]
        ore = int((pana_la_ms // H) - (de_la_ms // H))
        if len(a) < ore or not np.isfinite(a.to_numpy()).all():
            return None
        return a.tolist()
    return f


class Emitent:
    def __init__(self, folder: Path, get=_get_json, ceas: Ceas | None = None, log=None, folder_contract_date=None):
        self.folder = Path(folder)                       # date/m21
        self.kr = self.folder / "kraken"
        self.db = self.folder / "registru.db"
        self.man = self.folder / "manifeste"
        self.get = get
        self.ceas = ceas or Ceas()
        self.log = log or (lambda m, n="info": None)
        self.stop = threading.Event()
        self.stare = {"versiune": VERSIUNE}
        self.pauza_cotatii = 15.0                        # secunde între instantaneele de după emitere (0 în teste, cu ceas injectat)
        self.asteptare_bara = 3.0

    # ------------------------------------------------ date
    def actualizeaza(self, acum_ms: int | None = None) -> dict:
        self.kr.mkdir(parents=True, exist_ok=True)
        r = {}
        acum_s = (acum_ms or self.ceas()) // 1000
        for c in CONTRACTE:
            try:
                r[c] = ck.colecteaza_grafic(self.kr, c, "mark", acum_s=acum_s, get=self.get)
            except Exception as ex:  # noqa: BLE001
                r[c] = {"eroare": str(ex)}
        return r

    def actualizeaza_finantare(self) -> dict:
        r = {}
        for c in CONTRACTE:
            try:
                r[c] = ck.colecteaza_finantare(self.kr, c, get=self.get)
            except Exception as ex:  # noqa: BLE001
                r[c] = {"eroare": str(ex)}
        return r

    # ------------------------------------------------ cohorte
    def _cohorte(self, con) -> list:
        L = []
        for cid, pl, sha in con.execute("SELECT id, payload, sha FROM cohorta21"):
            if rg.digest(pl) != sha:
                raise ValueError("cohortă modificată")
            L.append(json.loads(pl))
        return sorted(L, key=lambda c: c["inghetat_la_ms"])

    def cohorta_noua(self, con, acum_ms: int) -> str:
        D = cm.incarca(self.kr)
        if not D:
            raise ValueError("datele mark lipsesc")
        mod = cm.antreneaza_inghetat(D, pd.Timestamp(acum_ms, unit="ms", tz="UTC"))
        f = self.folder / f"model_{mod['sha_model']}.json"
        f.write_text(json.dumps(mod), encoding="utf-8")
        elim = self.eliminate()
        cfg = {"strategii": [x for x in STRATEGII_EMISE if x not in elim], "eliminate_la_creare": sorted(elim), "orizonturi": [6, 24], "cols": {h: m["cols"] for h, m in mod["orizonturi"].items()},
               "fereastra_emitere_ms": rg.FEREASTRA_EMITERE_MS, "toleranta_cotatie_ms": rg.TOLERANTA_COTATIE_MS,
               "surse": "Kraken Futures mark 1h + ratele relative de finanțare; cotații v3/tickers", "cost": "spread + 5 pb comision + 3 pb alunecare / latură",
               "versiune_emitent": VERSIUNE, "versiune_registru": rg.VERSIUNE}
        cid = rg.cohorta(con, {"sha_model": mod["sha_model"], "sha_cod": cm.sha_cod(), "configuratie": cfg,
                               "inghetat_la_ms": int(acum_ms), "creat_ms": int(acum_ms), "fisier_model": f.name}, self.man)
        self.log(f"M21: cohortă nouă {cid} (model {mod['sha_model']}, înghețat la {pd.Timestamp(acum_ms, unit='ms', tz='UTC')})")
        return cid

    def eliminate(self) -> set:
        """Eliminarea autonomă: o strategie (nu reperul contului și nici coșul) cu cel puțin 30 de zile independente prospective și
        intervalul 95% al netului la cost +50% sub zero nu mai e emisă de cohortele NOI (cohortele existente rămân preînregistrate)."""
        f = self.folder / "stare_m21.json"
        if not f.exists():
            return set()
        try:
            P = json.loads(f.read_text(encoding="utf-8")).get("prospectiv") or {}
        except Exception:  # noqa: BLE001
            return set()
        out = set()
        for h, o in P.items():
            if not isinstance(o, dict):
                continue
            for k, m in o.items():
                base = k.split("@")[0]
                ic = (m or {}).get("ic95_cost50_pb") or [None, None]
                if (base not in ("total_logit_economic", "cos_total_logit") and (m or {}).get("zile_cu_pozitii", 0) >= 30
                        and ic[1] is not None and ic[1] < 0):
                    out.add(base)
        return out

    def _model(self, c: dict) -> dict:
        f = self.folder / c["fisier_model"]
        mod = json.loads(f.read_text(encoding="utf-8"))
        import hashlib
        if hashlib.sha256(json.dumps(mod["orizonturi"], sort_keys=True).encode()).hexdigest()[:12] != c["sha_model"]:
            raise ValueError(f"modelul cohortei {c['id']} nu mai corespunde amprentei")
        return mod

    # ------------------------------------------------ emitere
    def emite_moment(self, con, T: int) -> dict:
        """Predicțiile tuturor cohortelor active pentru momentul T (închiderea barei), pe orizonturile eligibile."""
        hs = [h for h in (6, 24) if T % (h * H) == 0]
        rez = {"T": T, "orizonturi": hs, "emise": 0, "lipsa": 0}
        if not hs:
            return rez
        coh = self._cohorte(con)[-COHORTE_ACTIVE:]
        coh = [c for c in coh if c["inghetat_la_ms"] < T]
        if not coh:
            return rez
        # date proaspete: bara care s-a închis la T trebuie să existe (reîncercări până la ~45 s)
        D, ultim = None, None
        self.actualizeaza_finantare()
        while True:
            self.actualizeaza(T + 1000)   # capătul = T: bara deschisă la T (încă în curs) e exclusă
            D = cm.incarca(self.kr)
            ultim = int(D["P"].dropna(how="any").index.max().value // 1_000_000) if D else None
            if ultim == T or self.ceas() > T + 45_000 or self.stop.is_set():
                break
            time.sleep(self.asteptare_bara)
        X = None
        if D and ultim == T:
            X = cm.trasaturi(D)
            X = X[X["t"] == pd.Timestamp(T, unit="ms", tz="UTC")].sort_values("sym").reset_index(drop=True)
        for c in coh:
            mod = self._model(c)
            for h in hs:
                motiv = None
                if X is None or len(X) != len(CONTRACTE) or X[mod["orizonturi"][str(h)]["cols"]].isna().all(axis=1).any():
                    motiv = f"sursa veche sau incompletă (ultima bară {ultim})"
                Y = None if motiv else X.copy()
                if Y is not None:
                    Y.attrs["h"] = h
                    zz = cm.etichete_context(D, h, T)
                    Y = Y.merge(zz, on="sym", how="left")
                    sens, det = cm.decide(mod["orizonturi"][str(h)], Y, detalii=True)
                    sens["cos_total_logit"] = np.full(len(Y), float(np.mean(sens["total_logit_economic"])))
                    det["cos_total_logit"] = {"p": None, "v_long": [None] * len(Y), "v_short": [None] * len(Y), "cost": [cm.COST_PB] * len(Y)}
                surse = {"mark_ultima_inchidere_ms": ultim, "decalaj_ceas_ms": self.ceas.decalaj_ms}
                for s in c["configuratie"].get("strategii", STRATEGII_EMISE):
                    for i, sym in enumerate(CONTRACTE if Y is None else Y["sym"]):
                        if motiv:
                            rg.lipsa(con, cohorta_id=c["id"], strategie=s, simbol=sym, t=T, h=h, motiv=motiv, now=self.ceas)
                            rez["lipsa"] += 1
                            continue
                        d = det.get(s) or {}

                        def g(key, i=i, d=d):
                            v = d.get(key)
                            if v is None:
                                return None
                            v = v[i]
                            return None if v is None or not np.isfinite(v) else float(v)
                        cols = mod["orizonturi"][str(h)]["cols"]
                        tr = {k: Y.at[i, k] for k in cols + ["vol", "beta"]}
                        w = float(sens[s][i])
                        try:
                            rg.emite(con, cohorta_id=c["id"], strategie=s, simbol=sym, t=T, h=h, ultim_input=ultim, trasaturi=tr, pondere=w,
                                     p=g("p"), v_long=g("v_long"), v_short=g("v_short"), cost_pb=g("cost"),
                                     motiv="valoarea anticipată conservatoare nu depășește costul" if w == 0 else None,
                                     surse=surse, context={"m_trecut": float(Y.at[i, "m_trecut"]) if np.isfinite(Y.at[i, "m_trecut"]) else None},
                                     now=self.ceas)
                            rez["emise"] += 1
                        except rg.Ratat as ex:
                            rg.lipsa(con, cohorta_id=c["id"], strategie=s, simbol=sym, t=T, h=h, motiv=str(ex), now=self.ceas)
                            rez["lipsa"] += 1
        return rez

    def marcheaza_ratate(self, con, acum_ms: int, de_la_ms: int | None = None) -> int:
        """După o întrerupere: momentele eligibile trecute fără predicție devin „ratate” (nicio tranzacție inventată)."""
        n = 0
        for c in self._cohorte(con)[-COHORTE_ACTIVE:]:
            t0 = (max(c["inghetat_la_ms"], de_la_ms or 0) // (6 * H) + 1) * 6 * H
            for T in range(t0, acum_ms - rg.FEREASTRA_EMITERE_MS, 6 * H):
                for h in (6, 24):
                    if T % (h * H):
                        continue
                    for s in c["configuratie"].get("strategii", STRATEGII_EMISE):
                        for sym in CONTRACTE:
                            k = rg.cheie(c["id"], s, sym, T, h)
                            if not con.execute("SELECT 1 FROM pred21 WHERE k = ? UNION SELECT 1 FROM lipsa21 WHERE k = ?", (k, k)).fetchone():
                                rg.lipsa(con, cohorta_id=c["id"], strategie=s, simbol=sym, t=T, h=h, motiv="ratată (stația nu a emis la timp)", now=self.ceas)
                                n += 1
        return n

    def instantanee(self, con, n=1, pauza=0.0) -> int:
        k = 0
        for i in range(n):
            try:
                k += rg.instantaneu(con, citeste_tickers(self.get, self.ceas))
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare_cotatii"] = str(ex)[:200]
            if pauza and i + 1 < n:
                if self.stop.wait(pauza):
                    break
        return k

    def ciclu(self, T: int, cont=None) -> dict:
        """Tot ce se întâmplă la o oră fixă T: instantaneu (ceas), emitere, cotații după emitere, maturizare, cont virtual."""
        con = rg.deschide(self.db)
        try:
            self.instantanee(con)
            cs = self._cohorte(con)
            if not cs:
                self.actualizeaza()
                self.actualizeaza_finantare()
                self.cohorta_noua(con, self.ceas())
                cs = self._cohorte(con)
            r = self.emite_moment(con, T)
            r["ratate_marcate"] = self.marcheaza_ratate(con, self.ceas(), de_la_ms=T - 48 * H)   # orice moment sărit devine „ratat”
            if not r.get("orizonturi"):
                self.actualizeaza()                                       # ultima bară mark la zi și în orele fără decizie (panou)
            self.instantanee(con, n=8, pauza=self.pauza_cotatii)                            # prima cotație după emitere + ieșirile scadente acum
            if T % (6 * H) == 0:
                self.actualizeaza_finantare()
            r["maturizare"] = rg.maturizeaza(con, finantare_din(self.kr), now=self.ceas)
            if cont is not None:
                r["cont"] = cont.pas(con, T, finantare_din(self.kr), now=self.ceas)
                r["cont_expirate"] = cont.inchide_expirate(con, finantare_din(self.kr), now=self.ceas)
            # provocator nou: o dată pe săptămână, după emitere (antrenare separată de emitere, ora exactă a înghețării)
            if T % (24 * H) == 0 and pd.Timestamp(T, unit="ms", tz="UTC").dayofweek == 0 and cs and T - cs[-1]["inghetat_la_ms"] >= REANTRENARE_ZILE * 24 * H - H:
                self.cohorta_noua(con, self.ceas())
            self.stare.update({"ultimul_ciclu": T, "rezultat": {k: v for k, v in r.items() if k != "cont"}, "decalaj_ceas_ms": self.ceas.decalaj_ms})
        finally:
            con.close()
        if T % (6 * H) == 0 or not (self.folder / "stare_m21.json").exists():
            try:
                self.scrie_stare(cont)
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare_stare"] = str(ex)[:200]
        return r

    def scrie_stare(self, cont=None) -> dict:
        """Fișierul citit de panou (`stare_m21.json`): integritatea registrului, acoperirea, metricile prospective, contul M21,
        ultima cotație și ultima bară. Calculat aici, o dată pe oră, ca pagina să nu recalculeze nimic."""
        o = {"versiune": VERSIUNE, "scris": self.ceas(), "emitent": {k: v for k, v in self.stare.items() if k != "rezultat"},
             "ultimul_rezultat": self.stare.get("rezultat")}
        con = rg.deschide(self.db)
        try:
            v = rg.verifica(con, self.man)
            o["integritate"] = v
            o["cohorte"] = [{k: c.get(k) for k in ("id", "sha_model", "sha_cod", "inghetat_la_ms", "creat_ms")} for c in self._cohorte(con)]
            q = con.execute("SELECT MAX(ts) FROM inst21").fetchone()[0]
            o["ultima_cotatie_ms"] = q
            T = rg.tabel(con) if v["ok"] else pd.DataFrame()
            if len(T):
                T = T.sort_values("t", ascending=False)
                o["ultimele_predictii"] = T.head(60)[["t", "h", "strategie", "simbol", "pondere", "stare", "net_pb"]].astype(object).where(T.head(60).notna(), None).to_dict("records")
            o["ratate"] = con.execute("SELECT COUNT(*) FROM lipsa21").fetchone()[0]
        finally:
            con.close()
        D = cm.incarca(self.kr)
        o["ultima_bara_mark_ms"] = int(D["P"].dropna(how="any").index.max().value // 1_000_000) if D else None
        if o["integritate"]["ok"]:
            try:
                o["prospectiv"] = rg.metrici_prospective(self.db, self.man)
            except Exception as ex:  # noqa: BLE001
                o["prospectiv"] = {"stare": f"blocat: {ex}"}
        else:
            o["prospectiv"] = {"stare": "verdict blocat: registrul nu trece verificarea de integritate"}
        if cont is not None:
            o["cont"] = cont.raport()
        f = self.folder / "stare_m21.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cm._curat(o), ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        return o

    def ruleaza(self, cont=None):
        """Bucla firului: sincronizare inițială, marcarea momentelor ratate, apoi câte un ciclu la fiecare oră fixă."""
        try:
            self.actualizeaza()
            self.actualizeaza_finantare()
            con = rg.deschide(self.db)
            try:
                self.instantanee(con)
                if not self._cohorte(con):
                    self.cohorta_noua(con, self.ceas())
                n = self.marcheaza_ratate(con, self.ceas())
                if n:
                    self.log(f"M21: {n} predicții marcate ratate după întrerupere (fără rezultat, fără tranzacții)", "warn")
            finally:
                con.close()
        except Exception as ex:  # noqa: BLE001
            self.log(f"M21 pornire: {ex}", "warn")
        T_ultim = None
        while not self.stop.is_set():
            T = urmatorul_moment(T_ultim, self.ceas())
            if self.stop.wait(max(0.0, (T - self.ceas()) / 1000 + 3.0)):
                break
            T_ultim = T
            try:
                r = self.ciclu(T, cont)
                if r.get("emise") or r.get("lipsa"):
                    self.log(f"M21 {pd.Timestamp(T, unit='ms', tz='UTC'):%Y-%m-%d %H:%M}: {r['emise']} predicții emise, {r['lipsa']} lipsă; "
                             f"maturizare {r.get('maturizare')}")
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare"] = str(ex)[:300]
                self.log(f"M21 ciclu: {ex}", "warn")
            # între ore: un instantaneu la 5 minute (cotația curentă pentru evaluarea contului la lichidare)
            while not self.stop.is_set():
                p = pauza_intre_ore(T, self.ceas())
                if p <= 0 or self.stop.wait(p):
                    break
                try:
                    con = rg.deschide(self.db)
                    try:
                        self.instantanee(con)
                        if cont is not None:
                            cont.evalueaza(con, now=self.ceas)
                    finally:
                        con.close()
                except Exception as ex:  # noqa: BLE001
                    self.stare["eroare_cotatii"] = str(ex)[:200]
