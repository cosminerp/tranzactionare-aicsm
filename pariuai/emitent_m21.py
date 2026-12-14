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
STRATEGII_EMISE = ("total_logit_economic", "C_beta_reziduu", "A_economic", "T_mereu", "C_mereu", "cos_total_logit", "impuls")
# „impuls”: angajatul cu regula simplă (sensul mișcării din ultimele H ore) — singura sursă peste aleator în auditul din 13.12;
# AI-ul trebuie să-l bată pe aceleași predicții emise la timp, ca să-și câștige dreptul de a decide singur.
REANTRENARE_ZILE = 7                 # o cohortă-provocator nouă pe săptămână (luni 00 UTC), după emitere
COHORTE_ACTIVE = 3                   # ultimele 3 cohorte, plus referința explicită dacă este mai veche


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


def sha_flux() -> str:
    """Amprenta întregului flux de predicție: trăsături + model + emitere + registru + sursa datelor."""
    import hashlib
    from . import colector_kraken
    h = hashlib.sha256()
    for m in (cm, rg, colector_kraken):
        h.update(Path(m.__file__).read_bytes())
    h.update(Path(__file__).read_bytes())
    return h.hexdigest()[:12]


class Finantare:
    """[M22] Convenția unică pentru registru, cont și reluare: costul orar pe unitate = rata relativă a orei × prețul mark de
    referință AL ACELEI ORE (nu prețul final). Grila e verificată exact: câte o rată pe fiecare oră fixă din (de_la, până_la],
    fără dubluri; altfel None (lipsă, nu zero). Semn: LONG plătește rata pozitivă."""

    def __init__(self, folder: Path):
        self.folder = Path(folder)
        self.cache = {}

    def _serie(self, simbol, tip):
        fi = self.folder / (f"{simbol}_funding.csv" if tip == "f" else f"{simbol}_mark_1h.csv")
        if not fi.exists():
            return None
        mt = fi.stat().st_mtime
        k = (simbol, tip)
        if self.cache.get(k, (None,))[0] != mt:
            d = pd.read_csv(fi)
            if tip == "f":
                x = pd.Series(d["relative_funding_rate"].astype(float).to_numpy(), index=d["epoch_s"].astype("int64").to_numpy() * 1000)
            else:
                c = "close" if "close" in d.columns else d.columns[1]
                x = pd.Series(d[c].astype(float).to_numpy(), index=(d["bar_open_epoch_s"].astype("int64").to_numpy() + 3600) * 1000)
            self.cache[k] = (mt, x)
        return self.cache[k][1]

    def ore(self, simbol, de_la_ms, pana_la_ms):
        f, m = self._serie(simbol, "f"), self._serie(simbol, "m")
        if f is None or m is None:
            return None
        cer = list(range((int(de_la_ms) // H + 1) * H, int(pana_la_ms) // H * H + 1, H))
        if not cer:
            return []
        a = f[(f.index > de_la_ms) & (f.index <= pana_la_ms)]
        if a.index.duplicated().any() or (a.index % H != 0).any() or sorted(a.index.tolist()) != cer or not np.isfinite(a.to_numpy()).all():
            return None
        out = []
        for t in cer:
            ref = m.get(t)
            if ref is None or not np.isfinite(ref) or ref <= 0:
                return None
            out.append((t, float(a.loc[t]), float(ref)))
        return out

    def __call__(self, simbol, de_la_ms, pana_la_ms):
        """Pentru registru: lista (ora, rata relativă, referință) sau None."""
        return self.ore(simbol, de_la_ms, pana_la_ms)


def finantare_din(folder: Path):
    return Finantare(folder)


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
        self._conturi = {}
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

    def _cohorte_urmarite(self, con) -> list:
        """Păstrează referința declarată și ultimele cohorte. Validarea fluxului rămâne obligatorie la emitere."""
        from . import portofoliu_m21 as pm
        toate = self._cohorte(con)
        urmarite = toate[-COHORTE_ACTIVE:]
        ref = (pm.citeste_referinta(self.folder) or {}).get("cohorta")
        if ref and not any(c["id"] == ref for c in urmarite):
            urmarite = [c for c in toate[:-COHORTE_ACTIVE] if c["id"] == ref] + urmarite
        return urmarite

    def flux_valid(self, c: dict) -> bool:
        """Cohorta poate emite numai cu fluxul de predicție cu care a fost înghețată (cod + variabile)."""
        return c.get("sha_flux", c.get("sha_cod")) == (sha_flux() if "sha_flux" in c else cm.sha_cod())

    def cohorta_noua(self, con, acum_ms: int, motiv: str = "") -> str:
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
        cid = rg.cohorta(con, {"sha_model": mod["sha_model"], "sha_cod": cm.sha_cod(), "sha_flux": sha_flux(), "configuratie": cfg,
                               "inghetat_la_ms": int(acum_ms), "creat_ms": int(acum_ms), "fisier_model": f.name, "motiv": motiv}, self.man)
        from . import portofoliu_m21 as pm
        ref = pm.citeste_referinta(self.folder)
        vechi = None
        if ref:
            try:
                vechi = rg.citeste_cohorta(con, ref["cohorta"])
            except Exception:  # noqa: BLE001
                vechi = None
        if ref is None:
            pm.desemneaza_referinta(self.folder, cid, "R1: prima cohortă", acum_ms)
        elif vechi is None or not self.flux_valid(vechi):
            pm.desemneaza_referinta(self.folder, cid, "R2: amprenta fluxului s-a schimbat; cohorta veche nu mai poate emite", acum_ms)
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
        coh = self._cohorte_urmarite(con)
        coh = [c for c in coh if c["inghetat_la_ms"] < T and self.flux_valid(c)]   # cohorta cu alt cod/variabile nu mai emite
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
                    sens["impuls"] = np.sign(np.nan_to_num(Y[f"trend{h}"].to_numpy(float))).astype(int)
                    det["impuls"] = {"p": None, "v_long": [None] * len(Y), "v_short": [None] * len(Y), "cost": [cm.COST_PB] * len(Y)}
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
        for c in self._cohorte_urmarite(con):
            if not self.flux_valid(c):
                continue                                                  # cohortă retrasă (alt cod): nu emite, deci nu „ratează”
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

    # ------------------------------------------------ conturile pe cohortă și referința
    def conturi(self, con) -> dict:
        """[M22] Fiecare cohortă activă are propriul cont virtual; referința e declarată explicit (pm.citeste_referinta)."""
        from . import portofoliu_m21 as pm
        out = {}
        for c in self._cohorte_urmarite(con):
            if c["id"] not in self._conturi:
                self._conturi[c["id"]] = pm.Cont(self.folder, c["id"])
            out[c["id"]] = self._conturi[c["id"]]
        return out

    def ciclu(self, T: int, cont=None) -> dict:
        """Tot ce se întâmplă la o oră fixă T: instantaneu (ceas), emitere, cotații după emitere, maturizare, conturi virtuale.
        Fiecare etapă e cronometrată; termenul se scrie în jurnalul `termen21` (programat, început, final, etape, decalaj, cohorte
        eligibile, emise, ratate, motiv)."""
        inceput = self.ceas()
        et = {}

        def etapa(nume, f, *a, **k):
            t0 = self.ceas()
            try:
                return f(*a, **k)
            finally:
                et[nume] = self.ceas() - t0
        con = rg.deschide(self.db)
        r = {"T": T, "orizonturi": [], "emise": 0, "lipsa": 0}
        try:
            etapa("ceas", self.instantanee, con)
            cs = self._cohorte(con)
            if not cs:
                self.antreneaza_in_fundal("prima cohortă")              # antrenarea nu blochează firul de cotații
            r = etapa("emitere", self.emite_moment, con, T)
            r["ratate_marcate"] = etapa("ratate", self.marcheaza_ratate, con, self.ceas(), de_la_ms=T - 48 * H)
            if not r.get("orizonturi"):
                etapa("date", self.actualizeaza)
            etapa("cotatii", self.instantanee, con, n=8, pauza=self.pauza_cotatii)
            if T % (6 * H) == 0:
                etapa("finantare", self.actualizeaza_finantare)
            fin = finantare_din(self.kr)
            r["maturizare"] = etapa("maturizare", rg.maturizeaza, con, fin, now=self.ceas)
            try:                                                          # [M22 §5.2/§5.4] durata și instantaneul +6 h (observațional)
                from . import durata_m22
                fm = self.folder / "model_continuare.json"
                mod_c = json.loads(fm.read_text(encoding="utf-8")) if fm.exists() else None
                r["post6"] = etapa("post6", durata_m22.inregistreaza_post, con, self.ceas(), mod_c)
                r["durata"] = etapa("durata", durata_m22.maturizeaza_durata, con, fin)
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare_durata"] = str(ex)[:200]
            if cont:
                r["conturi"] = etapa("conturi", self.pas_conturi, con, fin)
            if T % (24 * H) == 0 and pd.Timestamp(T, unit="ms", tz="UTC").dayofweek == 0 and cs and T - cs[-1]["inghetat_la_ms"] >= REANTRENARE_ZILE * 24 * H - H:
                self.antreneaza_in_fundal("provocator săptămânal")
            self.stare.update({"ultimul_ciclu": T, "rezultat": {k: v for k, v in r.items() if k != "conturi"}, "decalaj_ceas_ms": self.ceas.decalaj_ms})
            self.jurnal_termen(con, T, inceput, et, r, "onorat")
            if T % (24 * H) == 0:
                for zz in (T - 24 * H, T - 48 * H):                      # ziua de ieri (maturizată acum) și reluarea celei dinainte
                    try:
                        self.publica_zi(con, zz)
                    except Exception as ex:  # noqa: BLE001
                        self.stare["eroare_publicare"] = str(ex)[:200]
        finally:
            con.close()
        if True:                                                          # starea panoului: la fiecare oră (nu doar la 6 h)
            try:
                self.scrie_stare(cont)
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare_stare"] = str(ex)[:200]
        return r

    def pas_conturi(self, con, fin) -> dict:
        """Coada persistentă: termenele de 24 h neexecutate (în limita ferestrei de cotație) se reiau; apoi expirările și decontarea."""
        out = {}
        for cid, ct in self.conturi(con).items():
            o = {}
            for Tp in ct.restante(con, now=self.ceas):
                o[str(Tp)] = ct.pas(con, Tp, fin, now=self.ceas)
            o["expirate"] = ct.inchide_expirate(con, fin, now=self.ceas)
            o["decontare"] = ct.deconteaza(fin, now=self.ceas)
            ct.evalueaza(con, now=self.ceas)
            out[cid] = o
        # [M23 P0.5] concurenții retrași (ieșiți din cohortele urmărite) nu primesc intrări noi, dar pozițiile și sumele lor
        # nedecontate se termină independent de eligibilitate: expirare la scadența proprie, decontarea orelor rămase
        for cid, ct in self.conturi_in_lichidare(con).items():
            o = {"lichidare": True}
            o["expirate"] = ct.inchide_expirate(con, fin, now=self.ceas)
            o["decontare"] = ct.deconteaza(fin, now=self.ceas)
            ct.evalueaza(con, now=self.ceas)
            out[cid] = o
        return out

    def conturi_in_lichidare(self, con) -> dict:
        """Conturile cohortelor ne-urmărite care mai au poziții deschise sau segmente închise în ultimele 48 h (decontare)."""
        from . import portofoliu_m21 as pm
        urm = {c["id"] for c in self._cohorte_urmarite(con)}
        out = {}
        for c in self._cohorte(con):
            cid = c["id"]
            if cid in urm or not (Path(self.folder) / f"cont_{cid}.db").exists():
                continue
            ct = self._conturi.get(cid) or pm.Cont(self.folder, cid)
            k = ct._con()
            try:
                deschise = any(pm.Cont.pozitii(k, v) for (v,) in k.execute("SELECT DISTINCT varianta FROM tranz21"))
                recente = k.execute("SELECT COUNT(*) FROM segf21 WHERE pana_la >= ?", (int(self.ceas()) - 48 * H,)).fetchone()[0]
            finally:
                k.close()
            if deschise or recente:
                self._conturi[cid] = ct
                out[cid] = ct
        return out

    def jurnal_termen(self, con, T, inceput, etape, r, stare, motiv=None):
        hs = [h for h in (6, 24) if T % (h * H) == 0]
        coh = [c["id"] for c in self._cohorte_urmarite(con) if c["inghetat_la_ms"] < T and self.flux_valid(c)]
        rg.jurnal_termen(con, T, {"programat": T, "inceput": inceput, "final": self.ceas(), "etape_ms": etape, "decalaj_ceas_ms": self.ceas.decalaj_ms,
                                  "orizonturi": hs, "cohorte_eligibile": coh, "emise": r.get("emise", 0), "ratate": r.get("lipsa", 0) + r.get("ratate_marcate", 0),
                                  "stare": stare, "motiv": motiv})

    def antreneaza_in_fundal(self, motiv: str):
        """Antrenarea (minute) într-un fir separat: emiterea și cotațiile nu așteaptă după ea."""
        f = getattr(self, "_fir_antrenare", None)
        if f is not None and f.is_alive():
            return False

        def lucreaza():
            try:
                self.actualizeaza()
                self.actualizeaza_finantare()
                con = rg.deschide(self.db)
                try:
                    self.cohorta_noua(con, self.ceas(), motiv=motiv)
                    from . import durata_m22
                    mc = durata_m22.antreneaza_post(con)                  # modelul de continuare: numai rezultate mature anterioare
                    if mc:
                        (self.folder / "model_continuare.json").write_text(json.dumps(mc), encoding="utf-8")
                finally:
                    con.close()
            except Exception as ex:  # noqa: BLE001
                self.log(f"M21 antrenare ({motiv}): {ex}", "warn")
        self._fir_antrenare = threading.Thread(target=lucreaza, name="antrenare-m21", daemon=True)
        self._fir_antrenare.start()
        return True

    def recupereaza(self, T, acum, pana_la=None):
        """Termen depășit (suspendare, salt de ceas, rețea blocată): fără decizii retroactive; termenul și momentele eligibile depășite
        se marchează explicit „ratate”, apoi se continuă cu cotațiile, maturizarea și conturile."""
        con = rg.deschide(self.db)
        try:
            n = self.marcheaza_ratate(con, acum, de_la_ms=T - 48 * H)
            for t in range(T, (pana_la or T + H), H):                    # fiecare oră sărită, explicit
                self.jurnal_termen(con, t, acum, {}, {"lipsa": n if t == T else 0}, "ratat",
                                   f"termen depășit cu {(acum - t) // 1000} s (suspendare, salt de ceas sau blocaj)")
            self.instantanee(con)
            fin = finantare_din(self.kr)
            rg.maturizeaza(con, fin, now=self.ceas)
        finally:
            con.close()

    def publica_zi(self, con, zi_ms: int) -> dict | None:
        """[M22 §5.6] Publicarea automată a zilei UTC `zi_ms` (cohorta de referință): ferestre onorate și câștigul din direcție, selecție,
        durată, dimensionare și economii de execuție — componente separate (nu se adună între ele, deci nicio dublă contabilizare)."""
        from . import durata_m22, portofoliu_m21 as pm
        ref = (pm.citeste_referinta(self.folder) or {}).get("cohorta")
        f = self.folder / "publicare_m22.json"
        P = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"zile": []}
        zi = pd.Timestamp(zi_ms, unit="ms", tz="UTC").strftime("%Y-%m-%d")
        if any(z["zi"] == zi for z in P["zile"]) or not ref:
            return None
        J = {j["T"]: j for j in rg.termene(con, zi_ms) if j["T"] < zi_ms + 24 * H}
        prog = [zi_ms + i * 6 * H for i in range(4)]
        rows = []
        for k, pl, sha in con.execute("SELECT k, payload, sha FROM pred21 WHERE t = ? AND h = 24 AND strategie = ? AND cohorta = ?",
                                      (zi_ms, pm.STRATEGIE, ref)):
            p = json.loads(pl)
            o = con.execute("SELECT payload FROM out21 WHERE k = ?", (k,)).fetchone()
            d = con.execute("SELECT payload FROM durata22 WHERE k = ?", (k,)).fetchone() if con.execute(
                "SELECT 1 FROM sqlite_master WHERE name = 'durata22'").fetchone() else None
            rows.append((p, json.loads(o[0]) if o else None, json.loads(d[0]) if d else None))
        if not rows or any(o is None for _, o, _ in rows):
            return None                                                  # ziua nu e încă maturizată complet
        u = pm.CAPITAL / 6 / 1e4                                          # USD pe pb la pondere 1
        w = np.array([p["pondere"] for p, _, _ in rows], float)
        L = np.array([o["L_pb"] for _, o, _ in rows])
        S = np.array([o["S_pb"] for _, o, _ in rows])
        net = lambda x: np.where(x > 0, x * L, np.where(x < 0, -x * S, 0.0))   # noqa: E731
        strat = float(net(w).sum() * u)
        directie = float(net(np.full(len(w), w.mean())).sum() * u)
        dur = [((o["L_pb"] - d["iesire6"]["L_pb"]) if p["pondere"] > 0 else (o["S_pb"] - d["iesire6"]["S_pb"])) * abs(p["pondere"]) * u
               for p, o, d in rows if p["pondere"] and d and d.get("iesire6")]
        mr = pm.multiplicatori_rang({p["simbol"]: (int(np.sign(p["pondere"])), (p.get("v_long") if p["pondere"] > 0 else p.get("v_short")) or 0.0)
                                     for p, _, _ in rows if p["pondere"]})
        dim = float(sum(net(np.array([p["pondere"]]))[0] * u * (mr.get(p["simbol"], 0) - 2 / 3) for p, _, _ in rows if p["pondere"]))
        exe = None
        try:
            ct = pm.Cont(self.folder, ref)
            c = ct._con()
            try:
                a = c.execute("SELECT payload FROM pas21 WHERE varianta = 'rotatie' AND T = ?", (zi_ms,)).fetchone()
                b = c.execute("SELECT payload FROM pas21 WHERE varianta = 'diferenta' AND T = ?", (zi_ms,)).fetchone()
                if a and b:
                    exe = json.loads(a[0]).get("cost_executie_usd", 0) - json.loads(b[0]).get("cost_executie_usd", 0)
            finally:
                c.close()
        except Exception:  # noqa: BLE001
            exe = None
        z = {"zi": zi, "cohorta": ref, "ferestre_programate": len(prog), "ferestre_onorate": sum(1 for t in prog if (J.get(t) or {}).get("stare") == "onorat"),
             "pozitii": int((w != 0).sum()), "net_strategie_usd": round(strat, 2), "directie_usd": round(directie, 2), "selectie_usd": round(strat - directie, 2),
             "durata_usd": round(float(sum(dur)), 2) if dur else None, "dimensionare_usd": round(dim, 2), "executie_usd": None if exe is None else round(exe, 2),
             "nota": "direcție + selecție = netul strategiei; durata (24 h − 6 h), dimensionarea (rang − 2/3) și execuția (rotație − diferență) sunt "
                     "comparații separate, nu se adună"}
        P["zile"] = (P["zile"] + [rg._curat(z)])[-400:]
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(P, ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        return z

    def scrie_stare(self, cont=None) -> dict:
        """Fișierul citit de panou (`stare_m21.json`): integritatea registrului, acoperirea, metricile prospective, contul M21,
        ultima cotație și ultima bară. Calculat aici, o dată pe oră, ca pagina să nu recalculeze nimic."""
        o = {"versiune": VERSIUNE, "scris": self.ceas(), "emitent": {k: v for k, v in self.stare.items() if k != "rezultat"},
             "ultimul_rezultat": self.stare.get("rezultat")}
        con = rg.deschide(self.db)
        try:
            v = rg.verifica(con, self.man)
            o["integritate"] = v
            o["cohorte"] = [{**{k: c.get(k) for k in ("id", "sha_model", "sha_cod", "sha_flux", "inghetat_la_ms", "creat_ms", "motiv")},
                             "flux_valid": self.flux_valid(c)} for c in self._cohorte(con)]
            o["sha_flux_curent"] = sha_flux()
            o["termene_72h"] = rg.termene(con, self.ceas() - 72 * H)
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
        from . import portofoliu_m21 as pm
        ref = pm.citeste_referinta(self.folder)
        o["referinta"] = ref
        refid = (ref or {}).get("cohorta")
        if o["integritate"]["ok"]:
            try:
                o["prospectiv"] = rg.metrici_prospective(self.db, self.man, cohorta=refid) if refid else {}
                o["prospectiv_pe_cohorta"] = {c["id"]: rg.metrici_prospective(self.db, self.man, cohorta=c["id"]) for c in o["cohorte"]
                                              if c["id"] != refid}
            except Exception as ex:  # noqa: BLE001
                o["prospectiv"] = {"stare": f"blocat: {ex}"}
        else:
            o["prospectiv"] = {"stare": "verdict blocat: registrul nu trece verificarea de integritate"}
        o["supraveghere"] = rg.supraveghere(self.db, self.ceas())
        try:
            from . import durata_m22
            con = rg.deschide(self.db)
            try:
                o["durata"] = durata_m22.raport(con)
            finally:
                con.close()
        except Exception as ex:  # noqa: BLE001
            o["durata"] = {"stare": f"indisponibil: {ex}"}
        if cont:
            con = rg.deschide(self.db)
            try:
                o["conturi"] = {cid: ct.raport(con, self.ceas()) for cid, ct in self.conturi(con).items()}
            finally:
                con.close()
            o["cont"] = o["conturi"].get(refid) if refid else None       # contul condus de modelul de referință, cu ID complet
            o["cohorta_cont_referinta"] = refid
        f = self.folder / "stare_m21.json"
        tmp = f.with_suffix(".tmp")
        tmp.write_text(json.dumps(cm._curat(o), ensure_ascii=False), encoding="utf-8")
        tmp.replace(f)
        return o

    def ruleaza(self, cont=None):
        """Bucla firului, pe termene orare ABSOLUTE: așteaptă în felii de cel mult 30 s recitind ceasul sincronizat (suspendarea
        Windows și salturile de ceas în ambele sensuri sunt observate), rulează ciclul în fereastra de 60 s, iar un termen depășit
        devine „ratat” fără decizie retroactivă. Între ore: instantanee la cel mult 5 minute, oprite cu 90 s înaintea orei."""
        try:
            self.actualizeaza()
            self.actualizeaza_finantare()
            con = rg.deschide(self.db)
            try:
                self.instantanee(con)
                from . import portofoliu_m21 as pm
                ref = (pm.citeste_referinta(self.folder) or {}).get("cohorta")
                if not any(c["id"] == ref and self.flux_valid(c) for c in self._cohorte_urmarite(con)):
                    self.antreneaza_in_fundal("pornire: lipsește o referință validă pentru fluxul curent")
                n = self.marcheaza_ratate(con, self.ceas(), de_la_ms=self.ceas() - 72 * H)
                if n:
                    self.log(f"M21: {n} predicții marcate ratate după întrerupere (fără rezultat, fără tranzacții)", "warn")
            finally:
                con.close()
        except Exception as ex:  # noqa: BLE001
            self.log(f"M21 pornire: {ex}", "warn")
        acum = self.ceas()
        urmator = acum // H * H if acum - acum // H * H < rg.FEREASTRA_EMITERE_MS - 15_000 else (acum // H + 1) * H   # repornire în fereastră
        while not self.stop.is_set():
            T = urmator
            rest_ms = T + 3_000 - self.ceas()
            if rest_ms > 0:
                if self.stop.wait(min(30.0, rest_ms / 1000)):
                    break
                continue
            acum = self.ceas()
            if acum > T + rg.FEREASTRA_EMITERE_MS:
                urmator = acum // H * H
                if acum > urmator + rg.FEREASTRA_EMITERE_MS - 15_000:
                    urmator += H
                try:
                    self.recupereaza(T, acum, pana_la=max(urmator, T + H))
                except Exception as ex:  # noqa: BLE001
                    self.log(f"M21 recuperare: {ex}", "warn")
                continue
            urmator = T + H
            try:
                r = self.ciclu(T, cont)
                if r.get("emise") or r.get("lipsa"):
                    self.log(f"M21 {pd.Timestamp(T, unit='ms', tz='UTC'):%Y-%m-%d %H:%M}: {r['emise']} predicții emise, {r['lipsa']} lipsă; "
                             f"maturizare {r.get('maturizare')}")
            except Exception as ex:  # noqa: BLE001
                self.stare["eroare"] = str(ex)[:300]
                self.log(f"M21 ciclu: {ex}", "warn")
            limita = urmator - 90_000
            while not self.stop.is_set():
                ramas_ms = limita - self.ceas()
                if ramas_ms <= 0 or self.stop.wait(min(300.0, ramas_ms / 1000)):
                    break
                if self.ceas() >= limita:
                    break                                                 # nicio cerere nouă în rezerva dinaintea orei
                try:
                    con = rg.deschide(self.db)
                    try:
                        self.instantanee(con)
                        if cont:
                            self.pas_conturi(con, finantare_din(self.kr))
                    finally:
                        con.close()
                except Exception as ex:  # noqa: BLE001
                    self.stare["eroare_cotatii"] = str(ex)[:200]
