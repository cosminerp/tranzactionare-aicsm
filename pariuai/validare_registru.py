"""[LAB] M9 (rularea 25): registrul comun și permanent al TUTUROR încercărilor aplicației, pentru N-ul din Deflated Sharpe.

Până acum DSR-ul (verdictul laboratorului și poarta pentru bani reali, U7) folosea N = numărul de rânduri din
`lab_incercari` (variantele laboratorului și câteva reguli [AI] notate de mână). Dar aplicația a încercat mult mai mult:
analiștii academiei (`acad_trials`), modelele companiei pe birouri (`comp_trials`), experimentele companiei
(`acad_experimente`), arhitecturile încercate de rețeaua orară, de cea la minut și de rețeaua de levier (`*_istoric`,
contorul `incercari`) și experții creierului la fiecare reantrenare (`models.trials`). Protocolul (C, „Deflated Sharpe”):
„Folosește toate variantele”; „Arată N brut … Nu alege N pentru a trece 95%”.

Ce face:
1. `n_comun(store)` — numai citire: reuniunea identităților din toate sursele de acum și din registrul permanent
   (o încercare ștearsă din sursa ei rămâne numărată). Nu creează nimic; o poate folosi și poarta U7.
2. `sincron(store)` — o dată pe bară, din laborator: adaugă încercările noi în `reg_incercari` (append-only,
   INSERT OR IGNORE, nu se rescrie nimic) și fotografia zilei în `reg_audit` (N pe surse, amprenta identităților și lanțul
   zilelor). `verifica(store)` arată orice rând șters sau adăugat cu întârziere după fotografia unei zile.
3. Contoarele (rețele, creier) devin încercări numerotate „#k”; dacă un contor scade (model refăcut de la zero), începe
   o epocă nouă („e2#k”), ca să nu se piardă încercările de după.
Nu schimbă nicio decizie, nicio tranzacție, nicio poziție de studiu; nu citește nimic din viitor."""
import hashlib
import json
import time

VERSIUNE = "m9-1"
H = 3_600_000
ZI = 24 * H

DDL = [
    """CREATE TABLE IF NOT EXISTS reg_incercari (id TEXT PRIMARY KEY, sursa TEXT, culoar TEXT, familie TEXT, nume TEXT,
       creat_la INTEGER, inregistrat_la INTEGER, stare TEXT, metrica TEXT, valoare REAL)""",
    """CREATE TABLE IF NOT EXISTS reg_audit (zi TEXT PRIMARY KEY, versiune TEXT, calculat_la INTEGER, n_total INTEGER,
       pe_sursa TEXT, ids_sha TEXT, lant_sha TEXT)""",
]

# sursa -> (culoarul, descrierea); ordinea e și ordinea din raport
SURSE = {
    "lab": ("LAB/AI", "lab_incercari: variantele laboratorului, brațele live și regulile [AI] notate"),
    "academie": ("AI", "acad_trials: analiștii academiei (toate generațiile, și cei retrași)"),
    "companie": ("COMPANIE", "comp_trials: modelele companiei pe birouri (K3)"),
    "companie_exp": ("COMPANIE", "acad_experimente: experimentele companiei (E1–E3 …)"),
    "retea_1h": ("AI", "neuronal_istoric.incercari: arhitecturile rețelei orare"),
    "retea_1m": ("AI", "neuronal_istoric_1m.incercari: arhitecturile rețelei la minut"),
    "levier": ("AI", "levier_istoric.incercari: arhitecturile rețelei de levier"),
    "creier": ("AI", "models.trials: experții creierului la fiecare reantrenare"),
}


def _tabele(store) -> set:
    return {r[0] for r in store.query("SELECT name FROM sqlite_master WHERE type='table'")}


def _f(x):
    try:
        x = float(x)
        return x if x == x and abs(x) != float("inf") else None
    except (TypeError, ValueError):
        return None


def _contor(rows, ms: bool = True) -> list:
    """Rânduri (ts, incercari, acceptat/stare, valoare) în ordinea timpului -> încercări numerotate, cu epoci."""
    out, ep, prev = [], 1, 0
    for ts, k, st, val in rows:
        try:
            k = int(k or 0)
        except (TypeError, ValueError):
            continue
        if k < prev:            # contorul a pornit de la zero: epocă nouă
            ep, prev = ep + 1, 0
        t = int(ts or 0) * (1 if ms else 1000)
        for j in range(prev + 1, k + 1):
            iid = f"#{j}" if ep == 1 else f"e{ep}#{j}"
            out.append((iid, t, st if j == k else "neales", _f(val)))
        prev = max(prev, k)
    return out


def colecteaza(store) -> dict:
    """sursa -> listă de (id_local, familie, nume, creat_la_ms, stare, metrica, valoare). Numai citire."""
    T = _tabele(store)
    S = {k: [] for k in SURSE}
    if "lab_incercari" in T:
        for i, ts, ex, nu, ve, me, va in store.query(
                "SELECT id, ts, experiment, nume, verdict, metrica, valoare FROM lab_incercari"):
            S["lab"].append((str(i), str(ex or ""), str(nu or ""), int(ts or 0) * 1000, ve, me, _f(va)))
    else:                       # registrul laboratorului nu există încă: încercările de dinainte intră oricum la creare
        from . import validare
        for (i, _d, _c, ex, nu, _s, me, va, _n, ve) in validare.INCERCARI_ISTORICE:
            S["lab"].append((str(i), ex, nu, 0, ve, me, _f(va)))
    if "acad_trials" in T:
        for i, an, mo, ge, cr, sta, de in store.query(
                "SELECT trial_id, analyst_id, model, generatie, creat_la, stare, decizie FROM acad_trials"):
            S["academie"].append((str(i), f"academie g{ge}", f"{an} {mo}", int(cr or 0), de or sta, "", None))
    if "comp_trials" in T:
        for i, mo, de, h, rol, la in store.query(
                "SELECT trial_id, model, desk, h, rol, inregistrat_la FROM comp_trials"):
            S["companie"].append((str(i), str(mo), f"{mo} {de} h{h} ({rol})", int(la or 0), rol, "", None))
    if "acad_experimente" in T:
        cols = [r[1] for r in store.query("PRAGMA table_info(acad_experimente)")]
        if cols:
            c_id, c_cr = cols[0], ("creat_la" if "creat_la" in cols else None)
            c_st = "stare" if "stare" in cols else None
            q = f"SELECT {c_id}, {c_cr or 0}, {c_st or 'NULL'} FROM acad_experimente"
            for i, cr, sta in store.query(q):
                S["companie_exp"].append((str(i), "experiment", str(i), int(cr or 0), sta, "", None))
    for src, tab, col in (("retea_1h", "neuronal_istoric", "ic_validare"),
                          ("retea_1m", "neuronal_istoric_1m", "ic_validare"),
                          ("levier", "levier_istoric", "g_validare")):
        if tab in T:
            rows = store.query(f"SELECT ts, incercari, CASE WHEN acceptat THEN 'acceptat' ELSE 'neacceptat' END, {col} "
                               f"FROM {tab} ORDER BY ts")
            for iid, t, st, va in _contor(rows):
                S[src].append((iid, tab, f"{tab} {iid}", t, st, col, va))
    if "models" in T:
        rows = store.query("SELECT ts, trials, status, dsr FROM models ORDER BY version")
        for iid, t, st, va in _contor(rows, ms=False):
            S["creier"].append((iid, "models", f"creier {iid}", t, st, "dsr", va))
    return S


def _ids(S: dict) -> set:
    return {f"{s}:{r[0]}" for s, rows in S.items() for r in rows}


def n_comun(store) -> dict:
    """N pentru DSR = reuniunea încercărilor din toate sursele de acum și din registrul permanent. Numai citire."""
    S = colecteaza(store)
    ids = _ids(S)
    reg = set()
    if "reg_incercari" in _tabele(store):
        reg = {r[0] for r in store.query("SELECT id FROM reg_incercari")}
    toate = ids | reg
    pe = {s: 0 for s in SURSE}
    for i in toate:
        s = i.split(":", 1)[0]
        pe[s] = pe.get(s, 0) + 1
    return {"versiune": VERSIUNE, "n": len(toate), "pe_sursa": pe, "doar_in_registru": len(reg - ids),
            "n_lab": len(S["lab"])}


def _sha(ids) -> str:
    return hashlib.sha256("\n".join(sorted(ids)).encode()).hexdigest()[:16]


def sincron(store, acum_ms: int = None) -> dict:
    """Adaugă încercările noi în registrul permanent și fotografia zilei (append-only). Idempotent."""
    t0 = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    for d in DDL:
        store.execute(d)
    S = colecteaza(store)
    rows = [(f"{s}:{r[0]}", s, SURSE[s][0], r[1], r[2], r[3], acum, None if r[4] is None else str(r[4])[:120],
             r[5], r[6]) for s, rr in S.items() for r in rr]
    n0 = int(store.query("SELECT COUNT(*) FROM reg_incercari")[0][0])
    store.executemany("INSERT OR IGNORE INTO reg_incercari VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
    n1 = int(store.query("SELECT COUNT(*) FROM reg_incercari")[0][0])
    zi = time.strftime("%Y-%m-%d", time.gmtime(acum / 1000))
    if not store.query("SELECT 1 FROM reg_audit WHERE zi=?", (zi,)):
        ids = [r[0] for r in store.query("SELECT id FROM reg_incercari WHERE inregistrat_la<=?", (acum,))]
        pe = dict(store.query("SELECT sursa, COUNT(*) FROM reg_incercari WHERE inregistrat_la<=? GROUP BY sursa",
                              (acum,)))
        prev = store.query("SELECT lant_sha FROM reg_audit WHERE zi<? ORDER BY zi DESC LIMIT 1", (zi,))
        sha = _sha(ids)
        lant = hashlib.sha256(((prev[0][0] if prev else "") + sha).encode()).hexdigest()[:16]
        store.execute("INSERT OR IGNORE INTO reg_audit VALUES (?,?,?,?,?,?,?)",
                      (zi, VERSIUNE, acum, len(ids), json.dumps(pe, sort_keys=True), sha, lant))
    nc = n_comun(store)
    return {**nc, "noi": n1 - n0, "in_registru": n1, "durata_s": round(time.time() - t0, 3),
            "audit": verifica(store)}


def verifica(store) -> dict:
    """Fiecare zi fotografiată: identitățile înregistrate până atunci au aceeași amprentă, iar lanțul e întreg."""
    if "reg_audit" not in _tabele(store):
        return {"zile": 0, "ok": True, "probleme": []}
    prob, prev = [], ""
    for zi, la, n, sha, lant in store.query("SELECT zi, calculat_la, n_total, ids_sha, lant_sha FROM reg_audit ORDER BY zi"):
        ids = [r[0] for r in store.query("SELECT id FROM reg_incercari WHERE inregistrat_la<=?", (la,))]
        if len(ids) != int(n) or _sha(ids) != sha:
            prob.append(f"{zi}: registrul s-a schimbat după fotografie ({n} → {len(ids)} încercări)")
        if hashlib.sha256((prev + sha).encode()).hexdigest()[:16] != lant:
            prob.append(f"{zi}: lanțul zilelor e rupt")
        prev = lant
    z = int(store.query("SELECT COUNT(*) FROM reg_audit")[0][0])
    return {"zile": z, "ok": not prob, "probleme": prob[:5]}
