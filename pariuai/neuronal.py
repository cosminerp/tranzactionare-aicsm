"""Rețeaua care crește singură (cerută de Cosmin, 8.12.2026): „neuron după neuron”.

O rețea neuronală mică, scrisă în numpy, care învață direct din prețuri, fără reguli:
- intrări: randamentele fiecărei piețe pe 1/3/6/24/72 h față de restul pieței, starea pieței, volatilitatea,
  volumul, ora;
- ieșire: cât va face piața în următoarele 6 h FAȚĂ de celelalte piețe;
- o dată pe oră: reînvață pe datele noi, apoi ÎNCEARCĂ un neuron nou. Neuronul rămâne numai dacă prezicerea
  pe ultimele 14 zile (nevăzute la antrenare) devine mai bună; altfel e aruncat și se notează încercarea;
- fiecare prezicere se salvează (`neuronal_pred`) și se verifică după 6 h pe prețul real (`neuronal_istoric`).

Rulează ÎN UMBRĂ: nu deschide tranzacții și nu schimbă nicio decizie. Intră în decizii doar după ce cifrele
ei live o arată. Fără informații din viitor: antrenarea se oprește cu 6 h (o etichetă) înaintea validării.
"""
from __future__ import annotations

import pickle
import sqlite3
import threading
import time
from pathlib import Path

import numpy as np
import pandas as pd

H = 3_600_000
ORIZONT = 6
ZILE_ISTORIC = 120
ZILE_VALIDARE = 14
NEURONI_MAX = 256
CASTIG_MIN = 0.002          # cu cât trebuie să crească IC-ul pe validare ca neuronul nou să rămână
EPOCI_ORA, EPOCI_NEURON = 2, 4
LOT, LR, L2 = 2048, 0.003, 1e-4
FERESTRE = (1, 3, 6, 24, 72)
_lacat = threading.Lock()
_lacat_1m = threading.Lock()

# Două rețele, același cod: „ora” (bare de 1 h, prezice 6 h) și „minut” (bare de 5 minute făcute din lumânări de
# 1 minut, prezice 60 de minute, pas la 10 minute) — de 12 ori mai multe exemple noi pe oră și verificare după 1 h.
ORA = {"nume": "ora", "tabel": "candles", "bar_ms": H, "grup_ms": H, "ferestre": FERESTRE, "orizont": ORIZONT,
       "zile": ZILE_ISTORIC, "min_bare": 24 * 20, "fisier": "neuronal.pkl", "sufix": "", "live_ms": 30 * H, "intarziere": 1,
       "doar_tranzactionabile": True}
# [AI] rularea 22 (mandatul din 9.12, M1 „fără avantaj artificial”): rețeaua orară învăța ținta de la închiderea barei t,
# care e și în intrări (randamentul pe 1 h). Ultima tranzacție sare între bid și ask, deci o parte din „prezicere” era
# saltul înapoi în spread, care nu se poate câștiga. Acum: ținta de la închiderea barei următoare (ca rețeaua la minut)
# și antrenarea/validarea doar pe piețele pe care se tranzacționează (volum ≥ 250k USD în 24 h, spread < 1% unde se
# cunoaște). Pe copie (14 zile nevăzute, 330 de bare, 2 inițializări): IC pe mijlocul cotației, piețe tranzacționabile,
# −0,000 → +0,035; IC pe toate piețele, pe închidere (cel care includea saltul) +0,089 → +0,048.
TRANZ_VOLUM_MIN = 250_000.0
TRANZ_SPREAD_MAX = 0.01
MINUT = {"nume": "minut", "tabel": "candles_1m", "bar_ms": 60_000, "grup_ms": 300_000, "ferestre": (1, 3, 12, 48, 144),
         "orizont": 12, "zile": 30, "min_bare": 300, "fisier": "neuronal_1m.pkl", "sufix": "_1m", "live_ms": 24 * H,
         "intarziere": 1}   # intrare la bara următoare: prețul barei t nu apare și în intrări, și în țintă (bid/ask bounce)
PIETE_1M = 60

SCHEMA_1M = "CREATE TABLE IF NOT EXISTS candles_1m (symbol TEXT, ts INTEGER, o REAL, h REAL, l REAL, c REAL, v REAL, PRIMARY KEY (symbol, ts));"

SCHEMA = """
CREATE TABLE IF NOT EXISTS neuronal_pred (ts INTEGER, symbol TEXT, pred REAL, realizat REAL, PRIMARY KEY (ts, symbol));
CREATE TABLE IF NOT EXISTS neuronal_istoric (ts INTEGER PRIMARY KEY, neuroni INTEGER, incercari INTEGER, acceptat INTEGER,
  ic_validare REAL, ic_live_24h REAL, n_live_24h INTEGER, directie_live_24h REAL, randuri INTEGER, secunde REAL);
"""


# ---------- date ----------
def _pret(db: Path, acum_ms: int, cfg: dict = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    cfg = cfg or ORA
    G = int(cfg["grup_ms"])
    try:                          # [AI] S4 partea 2: fereastra ținută în memorie, citite numai ultimele ore (rezultat identic)
        from . import neuronal_backend as nb
        df = nb.citeste_fereastra(db, cfg["tabel"], ("c", "v"), acum_ms - cfg["zile"] * 24 * H, acum_ms,
                                  nb.MARJA_ORA_MS if G == H else nb.MARJA_MINUT_MS)
    except Exception:
        df = pd.DataFrame()
    if df.empty:
        return pd.DataFrame(), pd.DataFrame()
    if G != int(cfg["bar_ms"]):   # lumânări de 1 minut -> bare de 5 minute; doar barele complete (ultimul minut prezent)
        df["g"] = df["ts"] // G * G
        df = df.sort_values("ts")
        a = df.groupby(["symbol", "g"]).agg(c=("c", "last"), v=("v", "sum"), u=("ts", "max"),
                                              n=("c", "count")).reset_index()
        a = a[(a["u"] == a["g"] + G - int(cfg["bar_ms"])) & (a["n"] == G // int(cfg["bar_ms"]))]
        df = a.rename(columns={"g": "ts"})[["symbol", "ts", "c", "v"]]
        if df.empty:
            return pd.DataFrame(), pd.DataFrame()
    H_ = G
    c = df.pivot(index="ts", columns="symbol", values="c").sort_index()
    v = df.pivot(index="ts", columns="symbol", values="v").sort_index()
    idx = np.arange(int(c.index.min()), int(c.index.max()) + H_, H_)
    c = c.reindex(idx).ffill(limit=3)
    v = v.reindex(idx).fillna(0.0)
    return c, v


def tranzactionabile(db: Path, c: pd.DataFrame, v: pd.DataFrame, ts: np.ndarray, sym: np.ndarray) -> np.ndarray:
    """Rândurile (bară × piață) pe care se poate tranzacționa la momentul barei, doar din trecut: volumul în USD pe
    ultimele 24 de bare ≥ 250k și spreadul Kraken (`spread_istoric`, cotația de la închiderea barei) < 1% unde există.
    Fără cotație cunoscută decide doar volumul (istoricul de spread începe mai târziu decât lumânările)."""
    usdv = (c * v).rolling(24, min_periods=12).sum()
    k = pd.MultiIndex.from_arrays([np.asarray(ts, dtype="int64"), np.asarray(sym, dtype=object)])
    vol = usdv.stack(future_stack=True).reindex(k).to_numpy(dtype=float)
    ok = np.isfinite(vol) & (vol >= TRANZ_VOLUM_MIN)
    try:                          # [AI] S4 partea 2: aceeași fereastră ținută în memorie (cotațiile nu se rescriu)
        from . import neuronal_backend as nb
        mq = nb.citeste_fereastra(db, "spread_istoric", ("bid", "ask"), int(np.min(ts)), int(np.max(ts)), nb.MARJA_ORA_MS)
    except Exception:
        mq = pd.DataFrame()
    if len(mq):
        b, a = mq["bid"].astype(float), mq["ask"].astype(float)
        mq = mq.assign(sp=(a - b) / ((a + b) / 2)).replace([np.inf, -np.inf], np.nan)
        sp = mq.pivot_table(index="ts", columns="symbol", values="sp", aggfunc="last").stack(future_stack=True)
        spv = sp.reindex(k).to_numpy(dtype=float)
        ok &= ~(np.isfinite(spv) & (spv >= TRANZ_SPREAD_MAX))
    return ok


def trasaturi(c: pd.DataFrame, v: pd.DataFrame, cfg: dict = None) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Întoarce X (n, d), y (n,; NaN unde viitorul nu e cunoscut), ts (n,), simbol (n,). Doar trecutul în X."""
    cfg = cfg or ORA
    FER, OR_ = tuple(cfg["ferestre"]), int(cfg["orizont"])
    lc = np.log(c.where(c > 0))
    col = []
    piata = {}
    for w in FER:
        r = lc - lc.shift(w)
        med = r.median(axis=1)
        piata[w] = med
        col.append(r.sub(med, axis=0))                 # față de restul pieței
    r1 = lc - lc.shift(1)
    col.append(r1.rolling(24, min_periods=12).std())  # volatilitatea
    lv = np.log1p(v.clip(lower=0))
    col.append(lv - lv.rolling(168, min_periods=24).mean())  # volumul față de obișnuit
    col.append((r1 == 0).rolling(24, min_periods=12).mean())  # cât de „moartă” e piața
    D_ = int(cfg.get("intarziere", 0))
    y = (lc.shift(-(OR_ + D_)) - lc.shift(-D_))   # cu întârziere: de la închiderea barei următoare
    y = y.sub(y.mean(axis=1), axis=0)
    y = y.div(y.std(axis=1).replace(0, np.nan), axis=0).clip(-3, 3)
    T, S = lc.shape
    X = np.stack([a.to_numpy(dtype=float) for a in col], axis=2)            # T, S, k
    extra = np.stack([piata[FER[2]].to_numpy(dtype=float), piata[FER[3]].to_numpy(dtype=float),
                      lc.sub(lc.shift(FER[3])).std(axis=1).to_numpy(dtype=float),
                      np.sin(2 * np.pi * ((lc.index.to_numpy() // H) % 24) / 24),
                      np.cos(2 * np.pi * ((lc.index.to_numpy() // H) % 24) / 24)], axis=1)  # T, 5
    X = np.concatenate([X, np.repeat(extra[:, None, :], S, axis=1)], axis=2).reshape(T * S, -1)
    ts = np.repeat(lc.index.to_numpy(dtype=np.int64), S)
    sym = np.tile(np.asarray(lc.columns, dtype=object), T)
    yy = y.to_numpy(dtype=float).reshape(-1)
    bun = np.isfinite(X).all(axis=1)
    return X[bun], yy[bun], ts[bun], sym[bun]


# ---------- rețeaua ----------
class Retea:
    def __init__(self, d: int, seed: int = 0):
        self.rng = np.random.default_rng(seed)
        self.mu, self.sd = np.zeros(d), np.ones(d)
        self.W = self.rng.normal(0, 0.3, (d, 1)); self.b = np.zeros(1)
        self.a = np.zeros(1); self.c = 0.0
        self.incercari = 0
        self._adam = None

    @property
    def neuroni(self) -> int:
        return int(self.W.shape[1])

    def copie(self) -> "Retea":
        r = Retea.__new__(Retea)
        r.rng = np.random.default_rng(int(self.rng.integers(1 << 31)))
        r.mu, r.sd = self.mu.copy(), self.sd.copy()
        r.W, r.b, r.a, r.c = self.W.copy(), self.b.copy(), self.a.copy(), float(self.c)
        r.incercari, r._adam = self.incercari, None
        return r

    def norm(self, X):
        return np.clip((X - self.mu) / self.sd, -5, 5)

    def prezice(self, X) -> np.ndarray:
        return np.tanh(self.norm(X) @ self.W + self.b) @ self.a + self.c

    def adauga_neuron(self):
        d = self.W.shape[0]
        self.W = np.concatenate([self.W, self.rng.normal(0, 0.3, (d, 1))], axis=1)
        self.b = np.append(self.b, 0.0)
        self.a = np.append(self.a, 0.0)   # pornește cu ieșirea 0: rețeaua veche nu se strică la adăugare
        self._adam = None

    def invata(self, X, y, epoci: int, backend: str | None = None, Z=None):
        """Adam pe loturi de LOT, ordinea din generatorul rețelei. `backend` (S4, `neuronal_backend`): numai CUM se face
        calculul unei epoci (numpy = referința; numpy_bucati / einsum / torch_*: aceleași formule, toleranțe declarate)."""
        from . import neuronal_backend as nb
        Z = self.norm(X) if Z is None else Z
        n = len(Z)
        if self._adam is None:
            self._adam = [[np.zeros_like(p), np.zeros_like(p)] for p in (self.W, self.b, self.a, np.zeros(1))] + [0]
        f = nb.epoca(backend)
        for _ in range(epoci):
            ordine = self.rng.permutation(n)
            f(self, Z, y, ordine, LOT, LR, L2)


def ic(pred: np.ndarray, y: np.ndarray, ts: np.ndarray) -> float:
    """Media corelațiilor de rang pe fiecare oră (între piețe): măsoară dacă le ordonează bine. [AI] S4: aceeași măsură,
    calculată vectorizat (`neuronal_backend.ic_vect`) după ce, la prima folosire, dă aceeași cifră ca referința."""
    from . import neuronal_backend as nb
    return nb.ic(pred, y, ts, ic_ref)


def ic_ref(pred: np.ndarray, y: np.ndarray, ts: np.ndarray) -> float:
    """Referința IC (o funcție Python pe fiecare bară)."""
    if len(pred) < 50:
        return float("nan")
    d = pd.DataFrame({"p": pred, "y": y, "t": ts})
    r = d.groupby("t").apply(lambda g: g["p"].rank().corr(g["y"].rank()) if len(g) >= 10 else np.nan)
    return float(r.mean())


# ---------- pasul orar ----------
def pas(db: Path, data_dir: Path, spune=None, acum_ms: int | None = None, zile_validare: int = ZILE_VALIDARE,
        cfg: dict = None) -> dict:
    """Un pas: reînvață, încearcă un neuron, prezice ora curentă, verifică prezicerile vechi. Nu aruncă erori în afară."""
    cfg = cfg or ORA
    _lacat = _lacat_1m if cfg["sufix"] else globals()["_lacat"]
    BAR, OR_, SUF = int(cfg["grup_ms"]), int(cfg["orizont"]) + int(cfg.get("intarziere", 0)), cfg["sufix"]
    val_ms = 0
    if not _lacat.acquire(blocking=False):
        return {"sarit": "pasul anterior încă rulează"}
    t0 = time.time()
    from . import neuronal_backend as nb
    cr = nb.Cronometru()        # [AI] S4: profilul pasului (ceas și procesorul firului, pe etape)
    eticheta = cfg["nume"] if SUF in ("", "_1m") else cfg["nume"] + SUF
    try:
        acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
        with cr("citire"):
            c, v = _pret(db, acum, cfg)
        if c.empty or len(c) < cfg["min_bare"]:
            return {"sarit": f"prea puține date ({len(c)} bare din {cfg['min_bare']})"}
        with cr("trasaturi"):
            X, y, ts, sym = trasaturi(c, v, cfg)
        if not len(ts):
            return {"sarit": "prea puține rânduri"}
        ultim = int(ts.max())
        if SUF == "_1m" and acum_ms is None and acum-ultim > 3*BAR:
            return {"sarit": "ultima bară de antrenare este veche"}
        cunoscut = np.isfinite(y)
        val_ms = min(zile_validare * 24 * H, int(0.25 * (ultim - int(ts.min()))))   # istoric scurt: ultimul sfert
        prag_val = ultim - val_ms
        antr = cunoscut & (ts < prag_val - OR_ * BAR)   # embargo de o etichetă
        val = cunoscut & (ts >= prag_val)
        filtru = "toate piețele"
        if cfg.get("doar_tranzactionabile"):   # [AI] M1: învață și se judecă doar pe piețele pe care se tranzacționează
            with cr("filtru"):
                tz = tranzactionabile(db, c, v, ts, sym)
            if (antr & tz).sum() >= 3000 and (val & tz).sum() >= 500:
                antr, val, filtru = antr & tz, val & tz, "piețe tranzacționabile"
        if antr.sum() < 3000 or val.sum() < 500:
            return {"sarit": "prea puține rânduri"}
        fisier = Path(data_dir) / cfg["fisier"]
        net = None
        if fisier.exists():
            try:
                net = pickle.loads(fisier.read_bytes())
                if net.W.shape[0] != X.shape[1]:
                    net = None
            except Exception:
                net = None
        nou = net is None
        if nou:
            net = Retea(X.shape[1])
        with cr("pregatire"):
            net.mu, net.sd = X[antr].mean(axis=0), X[antr].std(axis=0) + 1e-9
            Xa, ya, Xv, yv, tv = X[antr], y[antr], X[val], y[val], ts[val]
            Za = net.norm(Xa)             # aceeași normalizare pentru rețea, martor și candidat (copie = aceleași mu / sd)
        ales = {"backend": "numpy"}
        try:                              # [AI] S4: cel mai rapid backend care trece toleranța, pe datele sarcinii (la 24 h)
            with cr("alegere"):
                ales = nb.alege(eticheta, net, Za, ya, db=db, acum_ms=acum)
        except Exception as e:            # noqa: BLE001
            ales = {"backend": "numpy", "eroare": f"{type(e).__name__}: {e}"[:200]}
        bk = ales.get("backend") or "numpy"
        with cr("antrenare"):
            net.invata(Xa, ya, 6 if nou else EPOCI_ORA, backend=bk, Z=Za)
        with cr("ic"):
            ic0 = ic(net.prezice(Xv), yv, tv)
        acceptat = 0
        if net.neuroni < NEURONI_MAX:
            # Comparație corectă (mandatul din 9.12, punctul 6): candidatul cu un neuron în plus concurează cu ACEEAȘI
            # rețea antrenată la fel de mult, nu cu rețea neantrenată în plus. Altfel „neuronul a ajutat” poate însemna
            # doar „a mai învățat 4 epoci”.
            martor = net.copie()
            with cr("antrenare"):
                martor.invata(Xa, ya, EPOCI_NEURON, backend=bk, Z=Za)
            with cr("ic"):
                ic_m = ic(martor.prezice(Xv), yv, tv)
            cand = net.copie()
            cand.adauga_neuron()
            with cr("antrenare"):
                cand.invata(Xa, ya, EPOCI_NEURON, backend=bk, Z=Za)
            with cr("ic"):
                ic1 = ic(cand.prezice(Xv), yv, tv)
            incercari = net.incercari + 1
            if np.isfinite(ic_m) and (not np.isfinite(ic0) or ic_m >= ic0):
                net, ic0 = martor, ic_m          # antrenamentul în plus a ajutat: îl păstrăm, fără neuron
            if np.isfinite(ic1) and (not np.isfinite(ic0) or ic1 > ic0 + CASTIG_MIN):
                net, ic0, acceptat = cand, ic1, 1
            net.incercari = incercari
        placa = None
        if cfg["nume"] == "ora" and not SUF:   # [AI] S4: o singură lucrare pe placa video (env_kronos), numai pe baza reală
            try:
                rad, rap = nb.dosare(db)
                if rad is not None and rad.parent.exists():
                    with cr("lucrare_placa"):
                        placa = nb.pune_lucrarea_gpu(rad, rap, net, Za, ya)
            except Exception as e:        # noqa: BLE001
                placa = {"stare": "eroare", "motiv": f"{type(e).__name__}: {e}"[:200]}
        net._adam = None
        cr_s = cr("scriere")
        cr_s.__enter__()
        tmp = fisier.with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps(net))
        tmp.replace(fisier)

        con = sqlite3.connect(Path(db), timeout=30)
        try:
            con.executescript(SCHEMA.replace("neuronal_pred", "neuronal_pred" + SUF).replace("neuronal_istoric", "neuronal_istoric" + SUF))
            acumX = ts == ultim
            p = net.prezice(X[acumX])
            con.executemany(f"INSERT OR IGNORE INTO neuronal_pred{SUF} (ts, symbol, pred) VALUES (?,?,?)",
                            [(ultim, str(s), float(q)) for s, q in zip(sym[acumX], p)])
            con.commit()  # eliberăm scrierea înainte de a construi etichetele în memorie
            # verificarea prezicerilor vechi pe prețul real (aceeași etichetă ca la antrenare)
            real = {(int(a), str(b)): float(q) for a, b, q in zip(ts[cunoscut], sym[cunoscut], y[cunoscut])}
            de_verificat = con.execute(f"SELECT ts, symbol FROM neuronal_pred{SUF} WHERE realizat IS NULL AND ts <= ?",
                                       (ultim - OR_ * BAR,)).fetchall()
            con.executemany(f"UPDATE neuronal_pred{SUF} SET realizat = ? WHERE ts = ? AND symbol = ?",
                            [(real[k], k[0], k[1]) for k in de_verificat if k in real])
            con.commit()
            live = pd.read_sql(f"SELECT ts, pred, realizat FROM neuronal_pred{SUF} WHERE realizat IS NOT NULL AND ts >= ?", con,
                               params=(ultim - int(cfg["live_ms"]),))
            ic_live = ic(live["pred"].to_numpy(), live["realizat"].to_numpy(), live["ts"].to_numpy()) if len(live) else float("nan")
            tare = live[live["pred"].abs() >= live["pred"].abs().quantile(0.8)] if len(live) else live
            directie = float((np.sign(tare["pred"]) == np.sign(tare["realizat"])).mean()) if len(tare) else float("nan")
            rez = {"neuroni": net.neuroni, "incercari": net.incercari, "acceptat": acceptat, "ic_validare": ic0,
                   "ic_live_24h": ic_live, "n_live_24h": int(len(live)), "directie_live_24h": directie,
                   "randuri": int(antr.sum()), "secunde": round(time.time() - t0, 1), "filtru": filtru,
                   "intarziere": int(cfg.get("intarziere", 0))}
            con.execute(f"INSERT OR REPLACE INTO neuronal_istoric{SUF} VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (ultim, rez["neuroni"], rez["incercari"], acceptat, _f(ic0), _f(ic_live), rez["n_live_24h"],
                         _f(directie), rez["randuri"], rez["secunde"]))
            try:                          # [AI] S4: profilul pasului și, când s-a refăcut, proba backendurilor
                cr_s.__exit__(None, None, None)
                prof = cr.rezumat()
                # [AI] S4 partea 4 (rularea 46): de unde a venit fereastra la acest pas (completă / incrementală, din memorie
                # sau din copia de pe disc după o repornire) și câte rânduri s-au citit efectiv din bază
                tabele = [cfg["tabel"]] + (["spread_istoric"] if cfg.get("doar_tranzactionabile") else [])
                prof["fereastra_pas"] = {t: (nb.stare_cache().get(t) or {}).get("ultima") for t in tabele}
                icb = nb.stare_ic().get("backend") or "pandas"
                if ales.get("probe") and ales.get("scris") is None:
                    nb.scrie_probe(con, eticheta, ales, ultim, int(len(Za)), net.neuroni)
                nb.scrie_profil(con, eticheta, ultim, prof, bk, icb, rez["randuri"], net.neuroni)
                rez.update(backend=bk, ic_backend=icb, profil={"total_ms": prof["total_ms"], "dominanta": prof["dominanta"]},
                           placa=placa)
            except Exception as e:        # noqa: BLE001
                rez["eroare_profil"] = f"{type(e).__name__}: {e}"[:200]
            con.commit()
        finally:
            con.close()
        if spune:
            live_txt = (f"live {rez['n_live_24h']} preziceri verificate, IC {ic_live:+.3f}, direcție corectă la cele mai "
                        f"sigure {directie * 100:.0f}%") if rez["n_live_24h"] else \
                f"primele verificări live peste {OR_ * BAR // 60_000} min"
            nume = "Rețeaua la minut (în umbră, prezice 60 min)" if SUF else "Rețeaua care crește singură (în umbră)"
            spune(f"{nume}: {net.neuroni} neuroni "
                  f"({'neuron nou păstrat' if acceptat else 'neuronul încercat n-a ajutat, aruncat'}; "
                  f"{net.incercari} încercări), IC pe {val_ms / 86_400_000:.1f} zile nevăzute {ic0:+.3f}; {live_txt}.")
        return rez
    except Exception as e:  # rețeaua nu are voie să oprească aplicația
        if spune:
            try:
                spune(f"Rețeaua care crește singură: pas sărit ({type(e).__name__}: {e})", "warn")
            except Exception:
                pass
        return {"eroare": f"{type(e).__name__}: {e}"}
    finally:
        _lacat.release()


def _f(x):
    return None if x is None or not np.isfinite(x) else float(x)


# ---------- prețurile la minut ----------
def colecteaza_1m(ex, db: Path, tickers: dict, n: int = PIETE_1M, acum_ms: int | None = None) -> dict:
    """Aduce lumânările de 1 minut pentru cele mai lichide `n` piețe (spread < 1%) în `candles_1m`. Doar lumânări închise.
    Prima dată ia cât dă bursa (până la 2000 de minute pe piață), apoi doar ce e nou. O piață care dă eroare e sărită."""
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    ales = sorted(((float(t.get("vol24") or 0.0), s) for s, t in (tickers or {}).items()
                   if t.get("spread") is not None and float(t.get("spread")) < 0.01 and float(t.get("vol24") or 0) > 0), reverse=True)[:n]
    con = sqlite3.connect(Path(db), timeout=30)
    noi, erori = 0, 0
    try:
        con.executescript(SCHEMA_1M)
        ultim = dict(con.execute("SELECT symbol, MAX(ts) FROM candles_1m GROUP BY symbol").fetchall())
        for _, sym in ales:
            try:
                since = int(ultim[sym]) + 60_000 if sym in ultim else None
                if since is not None and since > acum - 60_000:
                    continue
                r = ex.ohlcv(sym, "1m", since, 2000) or []
                r = [(sym, int(x[0]), x[1], x[2], x[3], x[4], x[5]) for x in r
                     if x and x[4] is not None and int(x[0]) + 60_000 <= acum]   # fără lumânarea neînchisă
                if r:
                    con.executemany("INSERT OR REPLACE INTO candles_1m VALUES (?,?,?,?,?,?,?)", r)
                    con.commit()
                    noi += len(r)
            except Exception:
                erori += 1
        # Citește primul minut indexat pentru fiecare simbol înainte de a lua rezervarea de scriere.
        prag = acum - 45 * 24 * H
        vechi = [(s, prag) for s in ultim if con.execute(
            "SELECT 1 FROM candles_1m WHERE symbol=? AND ts<? LIMIT 1", (s,prag)).fetchone()]
        if vechi:
            con.executemany("DELETE FROM candles_1m WHERE symbol=? AND ts<?", vechi)
        con.commit()
    finally:
        con.close()
    return {"piete": len(ales), "lumanari_noi": noi, "erori": erori}
