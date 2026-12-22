"""ASTRA 02 secț. 7 + cerința lui Cosmin („un elev, 10 elevi”) — elevii locali: unsprezece modele mici, diferite, care decid singure,
fără Astra și fără rețea. Toate învață din aceleași rezultate de piață MATURE (etichetele economice M26: net LONG / net SHORT după
costuri, disponibile abia după E + 1 h) și se măsoară la fel: USD net la 1.000 USD pe poziție, pe cazuri ULTERIOARE antrenării.

  * martor și instruit: aceeași stare inițială, aceleași date, același ritm și buget; diferă NUMAI indicatorul lecției
    (știri: numărul brut → surse originale independente). Pe istoric indicatorul lipsește → instruitul îl vede „necunoscut”;
  * fiecare elev are punct de control (JSON): trăsături, medii/abateri, coeficienți, prag, versiunea părinte, lecțiile aplicate,
    amprenta datelor; repornește din el fără rețea, fără cheie și fără răspunsurile profesorului;
  * E11 (21.12): elevul vocilor — învață din semnalele celor 8 voci Wall TAI de la ultima bară decisă de motor ÎNAINTE de E
    (aceeași regulă ca dosarul Astra, astra_cititor.voci_la); ceilalți elevi nu le văd (coloanele „voce_*” nu intră în „toate”);
  * nimic de aici nu ajunge automat în modelul campion și nu trimite ordine.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import time
import warnings
import zlib
from contextlib import closing
from pathlib import Path

from .astra_cititor import VOCI, index_cicluri, voci_la

VERSIUNE = "astra-elevi-3"
NOMINAL_USD = 1000.0
LECTIE_STIRI = "stiri_surse_independente"

# (id, nume, trăsături | None = toate, prag_pb, ridge, mod)
ELEVI = (
    ("E01_martor", "Martor (știri brute)", None, 5.0, 10.0, "invata"),
    ("E02_instruit", "Instruit (surse independente)", None, 5.0, 10.0, "invata+lectie_stiri"),
    ("E03_trend", "Trend", ("r60", "r15", "r5", "piata_r60", "btc_r60", "lider_r15_lag"), 5.0, 10.0, "invata"),
    ("E04_volatilitate", "Volatilitate și lichiditate", ("rv60", "compresie", "spread_pb", "spread_rel", "activ", "vol_rel", "carte", "ctx_sigma"), 5.0, 10.0, "invata"),
    ("E05_model", "Ieșirile modelului M26", ("p_sus_mare", "p_jos_mare", "p_crestere", "q10", "q50", "q90", "incertitudine", "p_salt"), 5.0, 10.0, "invata"),
    ("E06_cost", "Atent la cost", None, 12.0, 10.0, "invata"),
    ("E07_prudent", "Prudent", None, 25.0, 50.0, "invata"),
    ("E08_btc", "Relativ la BTC", ("rel_btc", "btc_r60", "r60", "r15", "dispersie", "piata_r60"), 5.0, 10.0, "invata"),
    ("E09_stiri", "Știri și context", ("stiri_n", "stiri_ton", "anomalii_1h", "ctx_sigma", "r15"), 5.0, 10.0, "invata"),
    ("E10_regula_r60", "Regulă fixă: urmează ora trecută", ("r60",), 0.0, 0.0, "regula_r60"),
    ("E11_voci", "Vocile Wall TAI", tuple("voce_" + v for v in VOCI), 5.0, 10.0, "invata"),
)


def _ro(f):
    return closing(sqlite3.connect(f"file:{Path(f).as_posix()}?mode=ro", uri=True, timeout=5))


def _voci_pe_ora(memorie_db, E: int, simboluri, index=None) -> dict:
    """{simbol: [8 valori sau NaN]} — vocile cunoscute înainte de E (bara decisă ≤ E); lipsa rămâne NaN, nu 0."""
    vv = voci_la(memorie_db, int(E), simboluri, index)
    nan = float("nan")
    return {s: [x[v][1] if v in x and x[v][1] is not None else nan for v in VOCI] for s, x in (vv.get("semnale") or {}).items()}


def date_m26(m26_dir, acum: float, max_zile: int = 10, memorie_db=None) -> dict:
    """Cazurile mature: pentru fiecare cohortă orară E, trăsăturile și ieșirile modelului de la minutul E (cunoscute ÎNAINTE de
    intrare) și eticheta economică finală (ultima revizie, calitate „complet”, disponibilă înainte de `acum`)."""
    import numpy as np
    from . import model_m26 as MM
    m26_dir = Path(m26_dir); nume = list(MM.TRASATURI) + list(MM.IESIRI) + ["voce_" + v for v in VOCI]
    memorie_db = Path(memorie_db) if memorie_db else m26_dir.parent / "memorie.db"
    gol = [float("nan")] * len(VOCI)
    try:
        with _ro(m26_dir / "observator.db") as m:
            versiuni = {v: json.loads(l) for v, l in m.execute("SELECT v, lista FROM simboluri")}
    except sqlite3.Error:
        versiuni = {}
    X, yL, yS, EE, SS, DD = [], [], [], [], [], []
    idx_cicluri = index_cicluri(memorie_db)                       # o singură citire a ciclurilor pe rulare (identic cu interogarea pe oră)
    for f in sorted((m26_dir / "zi").glob("*.db"))[-max_zile:]:
        try:
            with _ro(f) as c:
                # TAI-10H H08: pentru fiecare prognoză, ULTIMA revizie disponibilă până la `acum` (o revizie din viitor nu o mai ascunde
                # pe cea cunoscută), apoi calitatea se verifică pe acea revizie (una incompletă nu cade înapoi pe o revizie mai veche)
                eco = c.execute("""SELECT e.simbol, e.emitted_at, e.net_long, e.net_short, e.disponibil_la FROM economic e
                                   JOIN (SELECT forecast_id, MAX(revizie) r FROM economic WHERE disponibil_la <= ? GROUP BY forecast_id) u
                                     ON u.forecast_id = e.forecast_id AND u.r = e.revizie
                                   WHERE e.data_quality = 'complet' AND e.emitted_at % 3600 = 0""", (acum,)).fetchall()
                pe_ora = {}
                for s, E, nl, ns, disp in eco: pe_ora.setdefault(int(E), []).append((s, nl, ns, disp))
                for E, lst in sorted(pe_ora.items()):
                    p = c.execute("SELECT simboluri_v, f_forma, f, o_forma, o FROM prognoza WHERE minut=?", (E,)).fetchone()
                    if not p or p[0] not in versiuni: continue
                    sim = versiuni[p[0]]
                    F = np.frombuffer(zlib.decompress(p[2]), np.float32).reshape(json.loads(p[1]))
                    O = np.frombuffer(zlib.decompress(p[4]), np.float32).reshape(json.loads(p[3]))
                    if F.shape != (len(sim), len(MM.TRASATURI)) or O.shape != (len(sim), len(MM.IESIRI)): continue
                    idx = {s: i for i, s in enumerate(sim)}
                    vo = _voci_pe_ora(memorie_db, E, [x[0] for x in lst], idx_cicluri)
                    for s, nl, ns, disp in lst:
                        i = idx.get(s)
                        if i is None or nl is None or ns is None: continue
                        X.append(np.concatenate([F[i], O[i], vo.get(s, gol)])); yL.append(nl); yS.append(ns); EE.append(E); SS.append(s); DD.append(disp)
        except sqlite3.Error:
            continue
    if not X:
        return {"n": 0, "nume": nume}
    o = np.argsort(np.array(EE), kind="stable")
    return {"n": len(X), "nume": nume, "X": np.array(X, float)[o], "yL": np.array(yL, float)[o], "yS": np.array(yS, float)[o],
            "E": np.array(EE)[o], "sim": [SS[i] for i in o], "disp": np.array(DD, float)[o]}


def _coloane(d: dict, trasaturi) -> list[int]:
    """None = toate trăsăturile M26 (fără vocile Wall TAI, care sunt numai ale elevului E11)."""
    if trasaturi is None: return [i for i, n in enumerate(d["nume"]) if not str(n).startswith("voce_")]
    return [d["nume"].index(t) for t in trasaturi if t in d["nume"]]


def _matrice(d: dict, cols: list[int], mod: str):
    import numpy as np
    X = d["X"][:, cols].copy()
    nume = [d["nume"][c] for c in cols]
    if "lectie_stiri" in mod and "stiri_n" in nume:
        j = nume.index("stiri_n")
        ind = d.get(LECTIE_STIRI)                           # numărul de surse independente; pe istoric lipsește → necunoscut
        X[:, j] = np.nan if ind is None else ind
        nume[j] = LECTIE_STIRI
    return X, nume


def antreneaza(d: dict, elev: tuple, pana_la: float, parinte=None, lectii=()) -> dict:
    """Ridge pe datele mature (eticheta disponibilă înainte de `pana_la`): două regresii (net LONG, net SHORT, în pb).
    Lipsa (NaN) se înlocuiește cu media (0 după standardizare) și se ține minte câtă lipsă a fost. Întoarce punctul de control."""
    import numpy as np
    eid, nume_e, tr, prag, alfa, mod = elev
    cols = _coloane(d, tr); X, nume = _matrice(d, cols, mod)
    m = d["disp"] <= pana_la
    ck = {"elev": eid, "nume": nume_e, "versiune": f"{eid}@{int(pana_la)}", "parinte": parinte, "lectii": list(lectii), "mod": mod,
          "trasaturi": nume, "prag_pb": prag, "ridge": alfa, "antrenat_pana_la": pana_la, "cazuri": int(m.sum()),
          "amprenta_date": hashlib.sha256(np.ascontiguousarray(d["X"][m]).tobytes() + np.ascontiguousarray(d["yL"][m]).tobytes()).hexdigest()[:16] if m.any() else None,
          "creat_la": time.time(), "cod": VERSIUNE}
    if mod == "regula_r60" or m.sum() < 50 or X.shape[1] == 0:
        ck.update(medii=None, abateri=None, coef_L=None, coef_S=None, lipsa=None)
        return ck
    A = X[m]; lipsa = np.isnan(A).mean(axis=0)
    if (lipsa >= 0.999).all():                                       # nicio trăsătură cunoscută: elevul nu are din ce învăța → nu decide
        ck.update(medii=None, abateri=None, coef_L=None, coef_S=None, lipsa=lipsa.round(4).tolist())
        return ck
    with warnings.catch_warnings():                                  # o coloană complet lipsă (indicatorul lecției pe istoric) e așteptată
        warnings.simplefilter("ignore", RuntimeWarning)
        mu = np.nanmean(A, axis=0); sd = np.nanstd(A, axis=0)
    mu = np.where(np.isnan(mu), 0.0, mu); sd = np.where((sd == 0) | np.isnan(sd), 1.0, sd)
    Z = np.nan_to_num((A - mu) / sd, nan=0.0); Z = np.clip(Z, -6, 6)
    Z1 = np.hstack([Z, np.ones((len(Z), 1))]); R = alfa * np.eye(Z1.shape[1]); R[-1, -1] = 0
    def fit(y):
        y = np.clip(y, -500, 500)                                   # o mișcare extremă nu dictează regula
        return np.linalg.solve(Z1.T @ Z1 + R, Z1.T @ y)
    ck.update(medii=mu.tolist(), abateri=sd.tolist(), coef_L=fit(d["yL"][m]).tolist(), coef_S=fit(d["yS"][m]).tolist(), lipsa=lipsa.round(4).tolist())
    return ck


def decide(ck: dict, X_rand, nume_rand: list) -> list:
    """Decizia elevului numai din punctul lui de control (fără rețea, fără cheie, fără profesor): +1 LONG, −1 SHORT, 0 refuz."""
    import numpy as np
    idx = [nume_rand.index(t) if t in nume_rand else None for t in ck["trasaturi"]]
    X = np.array([[r[i] if i is not None else np.nan for i in idx] for r in X_rand], float)
    if ck["mod"] == "regula_r60":
        return [int(np.sign(x[0])) if np.isfinite(x[0]) else 0 for x in X]
    if ck["coef_L"] is None: return [0] * len(X)
    Z = np.clip(np.nan_to_num((X - np.array(ck["medii"])) / np.array(ck["abateri"]), nan=0.0), -6, 6)
    Z1 = np.hstack([Z, np.ones((len(Z), 1))])
    pL, pS = Z1 @ np.array(ck["coef_L"]), Z1 @ np.array(ck["coef_S"])
    return [1 if (a > ck["prag_pb"] and a >= b) else (-1 if b > ck["prag_pb"] else 0) for a, b in zip(pL, pS)]


def evalueaza(d: dict, ck: dict, de_la: float, pana_la: float = float("inf")) -> dict:
    """Pe cazurile ulterioare antrenării (cohorta după `de_la`): netul realizat al alegerii, în pb și în USD la 1.000 USD/poziție."""
    import numpy as np
    m = (d["E"] > de_la) & (d["E"] <= pana_la)
    if not m.any(): return {"cazuri": 0, "pozitii": 0}
    cols = list(range(len(d["nume"])))                              # toate coloanele; fiecare elev își alege trăsăturile după nume
    X, nume = _matrice(d, cols, "invata+lectie_stiri" if "lectie_stiri" in ck["mod"] else "invata")
    dec = np.array(decide(ck, X[m], nume))
    net = np.where(dec > 0, d["yL"][m], np.where(dec < 0, d["yS"][m], 0.0))
    n = int((dec != 0).sum()); zile = max(1e-9, (d["E"][m].max() - d["E"][m].min() + 3600) / 86400)
    usd = net * NOMINAL_USD / 1e4
    return {"cazuri": int(m.sum()), "pozitii": n, "long": int((dec > 0).sum()), "short": int((dec < 0).sum()),
            "castigatoare": int((net[dec != 0] > 0).sum()), "net_pb_mediu": round(float(net[dec != 0].mean()), 2) if n else None,
            "net_usd_total": round(float(usd.sum()), 2), "net_usd_pe_zi": round(float(usd.sum()) / zile, 2), "zile": round(zile, 2),
            "_decizii": dec}


def salveaza_ck(dosar, ck: dict) -> Path:
    dosar = Path(dosar); dosar.mkdir(parents=True, exist_ok=True)
    f = dosar / f"{ck['elev']}.json"; tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(ck, ensure_ascii=False), encoding="utf-8"); tmp.replace(f)
    return f


def incarca_ck(f) -> dict:
    """Repornire din punctul de control: citește numai fișierul (fără rețea, fără cheie, fără baza profesorului)."""
    return json.loads(Path(f).read_text(encoding="utf-8"))


def ruleaza_clasa(d: dict, acum: float, fractie_test: float = 0.3, dosar_ck=None, con=None, d_la=None) -> dict:
    """Antrenare pe primele ~70% din cohorte (etichete mature înaintea tăieturii), test pe restul, clasament în USD net.
    Plus: martor vs instruit — ce decizii diferă pe cazurile ulterioare și dacă diferența a ajutat sau a dăunat.
    `d_la(T)` (opțional, TAI-10H H08): setul de antrenare reconstruit la momentul T al tăieturii (ultima revizie disponibilă până la T);
    testul rămâne pe `d` (rezultatele ulterioare, separat)."""
    import numpy as np
    if d["n"] == 0: return {"elevi": [], "motiv": "nicio etichetă matură încă"}
    ore = np.unique(d["E"]); taietura = float(ore[int(len(ore) * (1 - fractie_test))])
    rezultate, ck_toate = [], {}
    rulare = f"R{int(acum)}"
    d_ant = d
    if d_la is not None:
        try:
            x = d_la(taietura)
            if x and x.get("n"): d_ant = x
        except Exception:  # noqa: BLE001
            d_ant = d
    for e in ELEVI:
        ck = antreneaza(d_ant, e, taietura, lectii=(["L-stiri"] if "lectie_stiri" in e[5] else []))   # etichete mature înainte de tăietură, la T
        r = evalueaza(d, ck, taietura); dec = r.pop("_decizii", None)
        ck_toate[e[0]] = (ck, dec)
        rezultate.append({"elev": e[0], "nume": e[1], **r, "trasaturi": len(ck["trasaturi"]), "prag_pb": e[3]})
        if dosar_ck: salveaza_ck(dosar_ck, ck)
        if con is not None:
            con.execute("INSERT OR IGNORE INTO elev_rezultat VALUES (?,?,?,?,?,?,?,?,?,?)", (rulare, e[0], ck["versiune"], ck["parinte"], json.dumps(ck["lectii"]),
                        taietura, taietura, float(d["E"].max()), json.dumps(r, ensure_ascii=False), acum))
    rezultate.sort(key=lambda x: (x.get("net_usd_total") or 0), reverse=True)
    for k, x in enumerate(rezultate, 1): x["loc"] = k
    (cm, dm), (ci, di) = ck_toate["E01_martor"], ck_toate["E02_instruit"]
    m = d["E"] > taietura
    dif = np.nonzero(dm != di)[0] if dm is not None and di is not None else []
    nl, ns = d["yL"][m], d["yS"][m]
    def v(dec, i): return nl[i] if dec[i] > 0 else (ns[i] if dec[i] < 0 else 0.0)
    ajut = [float(v(di, i) - v(dm, i)) for i in dif]
    lip = ci.get("lipsa"); j = ci["trasaturi"].index(LECTIE_STIRI) if LECTIE_STIRI in ci["trasaturi"] else None
    comp = {"decizii_diferite": int(len(dif)), "din_care_ajuta": int(sum(1 for x in ajut if x > 0)), "din_care_dauneaza": int(sum(1 for x in ajut if x < 0)),
            "efect_usd": round(sum(ajut) * NOMINAL_USD / 1e4, 2), "indicator_lectie_lipsa_pe_istoric": (lip[j] if lip and j is not None else None),
            "nota": "Pe istoric câmpul „surse independente” lipsește din colectorul de știri, deci instruitul îl vede necunoscut; diferența "
                    "reală apare numai după colectarea prospectivă a provenienței."}
    return {"rulare": rulare, "taietura": taietura, "referinta_numerar": {"nume": "Numerar (nicio poziție)", "net_usd_total": 0.0}, "test_pana_la": float(d["E"].max()), "cazuri": d["n"], "ore": int(len(ore)),
            "elevi": rezultate, "martor_vs_instruit": comp, "fara_astra": True}


def trasaturi_la(m26_dir, E: int) -> tuple[list, dict]:
    """Rândul complet (trăsături + ieșiri M26) al fiecărei piețe la minutul cohortei E — ce știa aplicația înainte de intrare."""
    import numpy as np
    from datetime import datetime, timezone
    from . import model_m26 as MM
    m26_dir = Path(m26_dir); nume = list(MM.TRASATURI) + list(MM.IESIRI) + ["voce_" + v for v in VOCI]
    f = m26_dir / "zi" / f"{datetime.fromtimestamp(int(E), timezone.utc):%Y-%m-%d}.db"
    if not f.exists(): return nume, {}
    try:
        with _ro(f) as c:
            p = c.execute("SELECT simboluri_v, f_forma, f, o_forma, o FROM prognoza WHERE minut=?", (int(E),)).fetchone()
        with _ro(m26_dir / "observator.db") as m:
            r = m.execute("SELECT lista FROM simboluri WHERE v=?", (p[0],)).fetchone() if p else None
    except sqlite3.Error:
        return nume, {}
    if not p or not r: return nume, {}
    sim = json.loads(r[0])
    F = np.frombuffer(zlib.decompress(p[2]), np.float32).reshape(json.loads(p[1]))
    O = np.frombuffer(zlib.decompress(p[4]), np.float32).reshape(json.loads(p[3]))
    if F.shape != (len(sim), len(MM.TRASATURI)) or O.shape != (len(sim), len(MM.IESIRI)): return nume, {}
    vo = _voci_pe_ora(m26_dir.parent / "memorie.db", int(E), sim); gol = [float("nan")] * len(VOCI)
    return nume, {s: [float(v) for v in np.concatenate([F[i], O[i], vo.get(s, gol)])] for i, s in enumerate(sim)}
