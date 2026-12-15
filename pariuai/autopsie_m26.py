"""[M29] Autopsia greșelilor: de ce s-a înșelat compania și ce învață din asta.

Ideea proprietarului (15.12): ne uităm înapoi, suprapunem ce a prognozat compania peste ce s-a întâmplat, căutăm MOTIVELE
greșelilor (lichiditate, panică, știri, volum, Bitcoin, agitație…), apoi verificăm dacă motivul prezice greșeala și data
viitoare. Merge → îl păstrăm și îl dăm modelului. Nu merge → nu era motivul real.

Cum se face, fără a ne păcăli singuri:
  • Timpul e tăiat în ferestre de 6 ore. Pentru fiecare fereastră se folosesc prognozele EMISE atunci de companie (nu refăcute)
    și rezultatul real de după 60 de minute.
  • Motivele candidate (peste 50) sunt condiții pe informațiile disponibile în clipa prognozei. Pragurile lor vin NUMAI din
    ferestrele dinainte (până la 7 zile).
  • Un motiv e „descoperit” dacă în ferestrele dinainte greșeala a fost mai mare când era prezent. Apoi e TESTAT pe fereastra
    următoare, pe care nu a văzut-o. Se ține scorul: câte teste, câte confirmări.
  • „Motiv real” = cel puțin 12 teste și confirmări peste întâmplare (test binomial unilateral, corecție Holm, 5%). Regula e
    fixată înainte de a vedea datele și nu se ajustează după rezultat.
  • Motivele reale se propun generațiilor ca intrări noi ale modelului (mutația „motiv+”). Intră în model numai dacă bat
    campionul în competiția obișnuită.
Procesul de cercetare numai CITEȘTE dosarul de date; rezultatele stau în AITrading_lucru/cercetare. Simulare, fără ordine.
"""
from __future__ import annotations

import json
import math
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import numpy as np

from . import model_m26 as MM

FEREASTRA = 6 * 3600
MATURITATE = 3600 + 600          # eticheta de 60 min + rezervă
ANTRENARE_MAX = 28               # ferestre dinainte (7 zile)
ANTRENARE_MIN = 4
PAS_MIN = 5                      # o prognoză la 5 minute (cele vecine sunt aproape identice)
SUPORT_ANTRENARE, SUPORT_TEST = 50, 30
PONDERE_POZITIV = 0.7            # în ≥ 70% din ferestrele dinainte greșeala a fost mai mare cu motivul prezent
TESTE_MIN, ALFA = 12, 0.05
VERSIUNE = "autopsie-2"

NUME = {"r60": "mișcarea din ultima oră", "r15": "mișcarea din ultimele 15 minute", "r5": "mișcarea din ultimele 5 minute",
        "rv60": "agitația prețului din ultima oră", "compresie": "strângerea prețului într-un interval îngust",
        "spread_pb": "diferența cumpărare–vânzare (lichiditatea)", "spread_rel": "diferența cumpărare–vânzare față de obișnuit",
        "activ": "activitatea pieței", "vol_rel": "volumul față de obișnuit", "piata_r60": "mișcarea întregii piețe în ultima oră",
        "dispersie": "cât de diferit se mișcă piețele între ele", "btc_r60": "mișcarea Bitcoin în ultima oră",
        "rel_btc": "mișcarea față de Bitcoin", "lider_r15_lag": "mișcarea liderului, cu întârziere", "stiri_n": "numărul de știri",
        "stiri_ton": "tonul știrilor", "carte": "dezechilibrul din carnetul de ordine", "ctx_sigma": "agitația de fond a pieței",
        "anomalii_1h": "anomaliile din ultima oră"}
NIVEL = (("q95", ">", "foarte mare"), ("q80", ">", "mare"), ("q20", "<", "mic"), ("q05", "<", "foarte mic"))
COMBINATII = (  # (id, text, [(trăsătură, operator, cuantilă sau număr)])
    ("panica", "panică: toată piața cade și e agitată", [("piata_r60", "<", "q05"), ("rv60", ">", "q80")]),
    ("euforie", "euforie: toată piața urcă și e agitată", [("piata_r60", ">", "q95"), ("rv60", ">", "q80")]),
    ("nelichid", "piață nelichidă: diferență mare cumpărare–vânzare și activitate mică", [("spread_pb", ">", "q80"), ("activ", "<", "q20")]),
    ("volum_fara_miscare", "volum mare, dar prețul stă pe loc", [("vol_rel", ">", "q80"), ("r60", "<", "q80"), ("r60", ">", "q20")]),
    ("spargere", "preț strâns + volum mare (pregătire de spargere)", [("compresie", ">", "q80"), ("vol_rel", ">", "q80")]),
    ("btc_cade_rezista", "Bitcoin cade, dar piața asta rezistă", [("btc_r60", "<", "q05"), ("rel_btc", ">", "q80")]),
    ("btc_urca_ramane", "Bitcoin urcă, dar piața asta rămâne în urmă", [("btc_r60", ">", "q95"), ("rel_btc", "<", "q20")]),
    ("stire_negativa", "știre cu ton negativ", [("stiri_n", ">", 0.0), ("stiri_ton", "<", 0.0)]),
    ("stire_pozitiva", "știre cu ton pozitiv", [("stiri_n", ">", 0.0), ("stiri_ton", ">", 0.0)]),
    ("stire_si_volum", "știre + volum mare", [("stiri_n", ">", 0.0), ("vol_rel", ">", "q80")]),
    ("stire", "există o știre despre piața asta", [("stiri_n", ">", 0.0)]),
    ("volum_fara_stire", "volum foarte mare fără nicio știre (poate cineva știe ceva)", [("vol_rel", ">", "q95"), ("stiri_n", "<", 0.5)]),
    ("miscare_fara_stire", "mișcare foarte mare fără nicio știre", [("r60", ">", "q95"), ("stiri_n", "<", 0.5)]),
    ("cadere_fara_stire", "cădere foarte mare fără nicio știre", [("r60", "<", "q05"), ("stiri_n", "<", 0.5)]),
    ("intoarcere_jos", "a urcat o oră, dar ultimele 5 minute scade (întoarcere)", [("r60", ">", "q80"), ("r5", "<", "q20")]),
    ("intoarcere_sus", "a scăzut o oră, dar ultimele 5 minute urcă (întoarcere)", [("r60", "<", "q20"), ("r5", ">", "q80")]),
    ("supraincalzit", "urcare foarte mare, care continuă", [("r60", ">", "q95"), ("r15", ">", "q80")]),
    ("cadere_libera", "cădere foarte mare, care continuă", [("r60", "<", "q05"), ("r15", "<", "q20")]),
    ("anomalii_agitat", "anomalii + agitație mare", [("anomalii_1h", ">", 0.0), ("rv60", ">", "q80")]),
    ("haos", "piețele se mișcă fiecare în altă direcție și e agitație", [("dispersie", ">", "q80"), ("ctx_sigma", ">", "q80")]),
    ("liniste", "liniște: agitație mică și volum mic", [("rv60", "<", "q20"), ("vol_rel", "<", "q20")]),
    ("carte_cumparatori", "carnetul de ordine e plin de cumpărători", [("carte", ">", "q95")]),
    ("carte_vanzatori", "carnetul de ordine e plin de vânzători", [("carte", "<", "q05")]),
)
# motive numai pentru analiză (nu se pot da modelului, fiindcă nu sunt trăsături de intrare)
ANALIZA = (("sigur", "AI-ul a fost foarte sigur pe el"), ("nesigur", "AI-ul a fost nehotărât"),
           ("ora_asia", "orele Asiei (00–08 UTC)"), ("ora_europa", "orele Europei (08–14 UTC)"),
           ("ora_sua", "orele Americii (14–21 UTC)"), ("ora_noapte", "noaptea (21–24 UTC)"), ("weekend", "sfârșit de săptămână"))


def _rad(rad: Path | None = None) -> Path:
    if rad is None:
        from .company.lucrari import radacina
        rad = radacina() / "cercetare"
    return Path(rad)


def _db(rad: Path) -> sqlite3.Connection:
    rad.mkdir(parents=True, exist_ok=True)
    # Reconstruim din observații. Rezultatele vechi nu pot dovedi ce se știa la t0.
    c = sqlite3.connect(str(rad / "autopsie_v2.db"), timeout=30)
    c.executescript("""
        CREATE TABLE IF NOT EXISTS bloc(set_piete TEXT, t0 INTEGER, n INTEGER, corecte REAL, brier REAL, optimism REAL, top TEXT,
                                        versiune TEXT, PRIMARY KEY(set_piete, t0));
        CREATE TABLE IF NOT EXISTS selectie(set_piete TEXT, t0 INTEGER, tabel TEXT, PRIMARY KEY(set_piete, t0));
        CREATE TABLE IF NOT EXISTS ratari(set_piete TEXT, t0 INTEGER, n_mari INTEGER, anuntate INTEGER, directie_buna INTEGER, top TEXT,
                                          PRIMARY KEY(set_piete, t0));
        CREATE TABLE IF NOT EXISTS test(set_piete TEXT, t0 INTEGER, motiv TEXT, exces_antrenare REAL, exces_test REAL, n_test INTEGER,
                                        optimism REAL, confirmat INTEGER, cond TEXT, PRIMARY KEY(set_piete, t0, motiv));""")
    return c


def incarca(dosar: Path, t0: int, *, limita: int):
    """Fereastra [t0, t0+6h): ce a prognozat compania și ce s-a întâmplat. None dacă nu sunt destule date."""
    from .generatii_m26 import _citeste
    F, p, y, minut, mare, ps, mvs = [], [], [], [], [], [], []
    for r in _citeste(dosar, t0, t0 + FEREASTRA, pas=PAS_MIN, limita=limita):
        if r["lab"] is None:
            continue
        mv = r["lab"][:, 0]
        ok = np.isfinite(mv) & (r["calitate"] > 0) & np.isfinite(r["out"][:, MM.IE["p_crestere"]])
        if not ok.any():
            continue
        F.append(r["F"][ok])
        p.append(r["out"][ok, MM.IE["p_crestere"]])
        y.append((mv[ok] > 0).astype(float))
        minut.append(np.full(int(ok.sum()), r["minut"]))
        mare.append(r["lab"][ok, 1] != 0)                    # mișcare MARE: a trecut pragul de salt (în orice sens)
        ps.append(r["out"][ok, MM.IE["p_salt"]])
        mvs.append(mv[ok])
    if not F:
        return None
    F, p, y, minut = np.vstack(F), np.concatenate(p), np.concatenate(y), np.concatenate(minut)
    # „Greșeala” = cât a greșit PESTE propria nesiguranță declarată: (p − y)² − p(1 − p). O prognoză nehotărâtă (50%) nu e
    # o greșeală; una sigură și falsă este. Media e 0 pentru un model bine calibrat, pozitivă unde se înșală sistematic.
    return dict(F=F, p=p, y=y, minut=minut, mv=np.concatenate(mvs), mare=np.concatenate(mare), p_salt=np.concatenate(ps), err=(p - y) ** 2 - p * (1 - p), brier=(p - y) ** 2)


def cuantile(Fs: list) -> dict:
    F = np.vstack(Fs)
    out = {}
    with np.errstate(all="ignore"):
        for t, i in MM.IDX.items():
            v = F[:, i]
            v = v[np.isfinite(v)]
            if len(v) >= 200:
                q = np.quantile(v, [0.05, 0.2, 0.8, 0.95])
                out[t] = dict(q05=float(q[0]), q20=float(q[1]), q80=float(q[2]), q95=float(q[3]))
    return out


def catalog(Q: dict) -> list:
    """Motivele candidate cu pragurile ferestrei curente: [{id, text, cond (None = numai analiză)}]."""
    out = []
    for t, nume in NUME.items():
        q = Q.get(t)
        if not q or not q["q95"] > q["q05"]:
            continue
        for cheie, op, cuv in NIVEL:
            out.append(dict(id=f"{t}_{cheie}", text=f"{nume}: {cuv}", cond=[[t, op, q[cheie]]]))
    for mid, text, cond in COMBINATII:
        c = []
        for t, op, prag in cond:
            if isinstance(prag, str):
                if t not in Q:
                    c = None
                    break
                prag = Q[t][prag]
            c.append([t, op, float(prag)])
        if c:
            out.append(dict(id=mid, text=text, cond=c))
    out += [dict(id=i, text=t, cond=None) for i, t in ANALIZA]
    return out


def masca(b: dict, m: dict, prag_sigur=None) -> np.ndarray:
    if m["cond"] is not None:
        return MM.masca_motiv(b["F"], m["cond"])
    ora = (b["minut"] // 3600) % 24
    i = m["id"]
    if i == "sigur":
        return np.abs(b["p"] - 0.5) > (prag_sigur or 0.15)
    if i == "nesigur":
        return np.abs(b["p"] - 0.5) < 0.02
    if i == "weekend":
        return ((b["minut"] // 86400 + 3) % 7) >= 5          # luni=0, 1970-01-01 a fost joi
    a, z = {"ora_asia": (0, 8), "ora_europa": (8, 14), "ora_sua": (14, 21), "ora_noapte": (21, 24)}[i]
    return (ora >= a) & (ora < z)


def _exces(b: dict, k: np.ndarray):
    n = int(k.sum())
    if n == 0:
        return 0, 0.0, 0.0
    return n, float(b["err"][k].mean() - b["err"].mean()), float((b["p"][k] - b["y"][k]).mean())


def binom_p(k: int, n: int) -> float:
    """P(X ≥ k) pentru X ~ Binomial(n, 0,5): șansa de a vedea atâtea confirmări din întâmplare."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n if n else 1.0


def holm(ps: list) -> list:
    ordine = sorted(range(len(ps)), key=lambda i: ps[i])
    out, maxim = [1.0] * len(ps), 0.0
    for rang, i in enumerate(ordine):
        maxim = max(maxim, min(1.0, ps[i] * (len(ps) - rang)))
        out[i] = maxim
    return out


def ruleaza(dosar: Path, rad: Path | None = None, acum: float | None = None, limita_s: float = 600, log=lambda m: None) -> int:
    """Analizează ferestrele încheiate și neanalizate ale setului `dosar` (m26 sau m26_spot). Întoarce câte ferestre noi."""
    dosar, rad = Path(dosar), _rad(rad)
    sp = dosar.name
    acum = time.time() if acum is None else acum
    zile = sorted(f.stem for f in (dosar / "zi").glob("*.db"))
    if not zile:
        return 0
    from datetime import datetime, timezone
    start = int(datetime.fromisoformat(zile[0]).replace(tzinfo=timezone.utc).timestamp())
    blocuri = [t for t in range(start, int(acum - FEREASTRA - MATURITATE) + 1, FEREASTRA)]
    t_stop, noi, memo = time.monotonic() + limita_s, 0, {}

    def get(t, la):
        # Evaluare la termen fix (sfârșitul blocului + 70 min). Pentru selecția
        # ipotezelor la ora 'la', niciun rezultat ulterior acestei ore nu există.
        # Blocul imediat precedent are deci două versiuni în memoria temporară.
        limita = min(la, t + FEREASTRA + MATURITATE)
        cheie = t, limita
        if cheie not in memo:
            memo[cheie] = incarca(dosar, t, limita=limita)
            for vechi in [k for k in memo if k[0] < la - (ANTRENARE_MAX + 2) * FEREASTRA]:
                memo.pop(vechi)
        return memo[cheie]

    with closing(_db(rad)) as w:
        facute = {t for (t,) in w.execute("SELECT t0 FROM bloc WHERE set_piete = ?", (sp,))}
        for t0 in blocuri:
            if t0 in facute:
                continue
            if time.monotonic() > t_stop:
                break
            b = get(t0, t0 + FEREASTRA + MATURITATE)
            if b is None or len(b["err"]) < 200:
                w.execute("INSERT OR IGNORE INTO bloc VALUES (?,?,?,?,?,?,?,?)", (sp, t0, 0, None, None, None, "[]", VERSIUNE))
                w.commit()
                continue
            inainte = [x for x in (get(t, t0) for t in blocuri if t0 - ANTRENARE_MAX * FEREASTRA <= t < t0) if x is not None and len(x["err"]) >= 200]
            Q = cuantile([x["F"] for x in inainte] or [b["F"]])       # fără istorie: numai descriere, fără teste
            with np.errstate(all="ignore"):
                ps = float(np.quantile(np.abs(np.concatenate([x["p"] for x in inainte] or [b["p"]]) - 0.5), 0.9))
            top = []
            for m in catalog(Q):
                k = masca(b, m, ps)
                n, ex, opt = _exces(b, k)
                if n >= SUPORT_TEST:
                    top.append(dict(id=m["id"], text=m["text"], n=n, exces=round(ex, 5), optimism=round(opt, 4),
                                    scor=ex * math.sqrt(n)))
                if len(inainte) < ANTRENARE_MIN:
                    continue
                exa = [e for nn, e, _ in (_exces(x, masca(x, m, ps)) for x in inainte) if nn >= SUPORT_ANTRENARE]
                if len(exa) < 3 or np.mean(np.array(exa) > 0) < PONDERE_POZITIV or np.mean(exa) <= 0:
                    continue                                          # nu e „descoperit” pe trecut → nu se testează
                if n < SUPORT_TEST:
                    continue
                w.execute("INSERT OR REPLACE INTO test VALUES (?,?,?,?,?,?,?,?,?)",
                          (sp, t0, m["id"], float(np.mean(exa)), ex, n, opt, int(ex > 0), json.dumps(m["cond"])))
            # [mișcări ratate] mișcările MARI ale ferestrei: câte fuseseră anunțate (p_salt în primele 20% ale ferestrei; un model
            # orb ar anunța 20%), la câte direcția era bună, și ce motive apar mai des la cele NEanunțate decât în general
            mr = b["mare"]
            if mr.sum() >= 20:
                with np.errstate(all="ignore"):
                    anunt = b["p_salt"] >= np.nanquantile(b["p_salt"], 0.8)
                ratat = mr & ~anunt
                tr_ = []
                for m in catalog(Q):
                    k = masca(b, m, ps)
                    if k.sum() >= SUPORT_TEST and ratat.sum() >= 10:
                        lift = float(k[ratat].mean() / max(1e-9, k.mean()))
                        if lift > 1.3:
                            tr_.append(dict(id=m["id"], text=m["text"], de_cate_ori=round(lift, 2), n=int(k[ratat].sum())))
                w.execute("INSERT OR REPLACE INTO ratari VALUES (?,?,?,?,?,?)", (sp, t0, int(mr.sum()), int((mr & anunt).sum()),
                          int(((b["p"] > 0.5) == (b["y"] > 0.5))[mr].sum()),
                          json.dumps(sorted(tr_, key=lambda x: -x["de_cate_ori"] * math.sqrt(x["n"]))[:5], ensure_ascii=False)))
            # [decizii profitabile] prognozele ferestrei, împărțite în 10 trepte după cât de sigur era AI-ul (|p − 50%|): pe fiecare
            # treaptă, câte au fost corecte și cât ar fi adus o intrare în sensul prognozat, în puncte de bază, înainte și după
            # costul dus-întors din evaluatorul imuabil (2 × COST_PB_LATURA). Treapta 10 = cele mai sigure 10%.
            sig = np.abs(b["p"] - 0.5)
            rang = np.argsort(np.argsort(sig, kind="stable"), kind="stable") * 10 // len(sig)
            sens = np.where(b["p"] > 0.5, 1.0, -1.0)
            brut = sens * b["mv"]
            tab = [[int((rang == k).sum()), int((brut[rang == k] > 0).sum()), float(brut[rang == k].sum())] for k in range(10)]
            w.execute("INSERT OR REPLACE INTO selectie VALUES (?,?,?)", (sp, t0, json.dumps(tab)))
            top = sorted(top, key=lambda x: -x["scor"])[:8]
            w.execute("INSERT OR REPLACE INTO bloc VALUES (?,?,?,?,?,?,?,?)",
                      (sp, t0, len(b["err"]), float(np.mean((b["p"] > 0.5) == (b["y"] > 0.5))), float(b["brier"].mean()),
                       float((b["p"] - b["y"]).mean()), json.dumps(top, ensure_ascii=False), VERSIUNE))
            w.commit()
            noi += 1
        rezumat(w, sp, rad)
    log(f"autopsie {sp}: {noi} ferestre noi")
    return noi


def rezumat(w, sp: str, rad: Path) -> dict:
    texte = {}
    for t, nume in NUME.items():
        for cheie, _, cuv in NIVEL:
            texte[f"{t}_{cheie}"] = f"{nume}: {cuv}"
    texte.update({i: t for i, t, _ in COMBINATII})
    texte.update(dict(ANALIZA))
    blocuri = [dict(t0=t, n=n, corecte=c, brier=b, optimism=o) for t, n, c, b, o in w.execute(
        "SELECT t0, n, corecte, brier, optimism FROM bloc WHERE set_piete = ? AND n > 0 ORDER BY t0 DESC LIMIT 120", (sp,))][::-1]
    ultim = w.execute("SELECT t0, top FROM bloc WHERE set_piete = ? AND n > 0 ORDER BY t0 DESC LIMIT 1", (sp,)).fetchone()
    motive = []
    for mid, n, k, ea, et, opt in w.execute(
            "SELECT motiv, COUNT(*), SUM(confirmat), AVG(exces_antrenare), AVG(exces_test), AVG(optimism) FROM test WHERE set_piete = ? "
            "GROUP BY motiv", (sp,)):
        cond = w.execute("SELECT cond FROM test WHERE set_piete = ? AND motiv = ? ORDER BY t0 DESC LIMIT 1", (sp, mid)).fetchone()[0]
        motive.append(dict(id=mid, text=texte.get(mid, mid), teste=n, confirmate=int(k or 0), p=binom_p(int(k or 0), n),
                           exces_test=et, exces_antrenare=ea, optimism=opt, cond=json.loads(cond) if cond else None))
    for m, ph in zip(motive, holm([m["p"] for m in motive])):
        m["p_holm"] = ph
        m["real"] = bool(m["teste"] >= TESTE_MIN and ph < ALFA and (m["exces_test"] or 0) > 0)
        m["intrare"] = m["cond"] is not None
    motive.sort(key=lambda m: (not m["real"], m["p_holm"], -m["teste"]))
    rt = w.execute("SELECT t0, n_mari, anuntate, directie_buna, top FROM ratari WHERE set_piete = ? ORDER BY t0 DESC LIMIT 60", (sp,)).fetchall()[::-1]
    nm = sum(r[1] for r in rt)
    ratari = dict(ferestre=[dict(t0=r[0], n_mari=r[1], anuntate_pct=100 * r[2] / r[1], directie_pct=100 * r[3] / r[1]) for r in rt if r[1]],
                  n_mari=nm, anuntate_pct=100 * sum(r[2] for r in rt) / nm if nm else None,
                  directie_pct=100 * sum(r[3] for r in rt) / nm if nm else None, reper_orb_pct=20.0,
                  ultimele_motive=json.loads(rt[-1][4]) if rt else [])
    acc = np.zeros((10, 3))
    nf = 0
    for (tb,) in w.execute("SELECT tabel FROM selectie WHERE set_piete = ? ORDER BY t0 DESC LIMIT 60", (sp,)):
        acc += np.array(json.loads(tb), float)
        nf += 1
    cost = 2 * MM.COST_PB_LATURA
    selectie = dict(ferestre=nf, cost_pb=cost, trepte=[dict(treapta=k + 1, n=int(acc[k, 0]), corect_pct=100 * acc[k, 1] / acc[k, 0],
                                                         brut_pb=acc[k, 2] / acc[k, 0], net_pb=acc[k, 2] / acc[k, 0] - cost)
                                                    for k in range(10) if acc[k, 0] > 0])
    d = dict(versiune=VERSIUNE, set_piete=sp, calculat_la=time.time(), blocuri=blocuri, motive=motive, ratari=ratari, selectie=selectie,
             candidate=len(texte), ultimul=dict(t0=ultim[0], top=json.loads(ultim[1])) if ultim else None,
             reguli=dict(fereastra_ore=FEREASTRA // 3600, teste_min=TESTE_MIN, alfa=ALFA, pondere_pozitiv=PONDERE_POZITIV,
                         nota="Pragurile și descoperirea vin numai din ferestrele dinainte; testul e pe fereastra următoare, nevăzută."))
    f = rad / f"autopsie_v2_{sp}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, default=float), encoding="utf-8")
    tmp.replace(f)
    return d


def citeste(sp: str = "m26", rad: Path | None = None) -> dict | None:
    try:
        return json.loads((_rad(rad) / f"autopsie_v2_{sp}.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None


def motive_reale(dosar=None, rad: Path | None = None) -> list:
    """Motivele confirmate care pot fi intrări ale modelului (au condiții pe trăsături), cele mai sigure primele."""
    d = citeste(Path(dosar).name if dosar else "m26", rad)
    return [m for m in (d or {}).get("motive", []) if m.get("real") and m.get("intrare")]
