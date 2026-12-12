"""[RADAR] S6 (mandatul 06 §6): „Ce învață acum” în blocul „Stația de învățare”, numai citire.

Pe fiecare flux de învățare care rulează în aplicație, un rând cu cele opt cifre cerute de mandat:
  sarcina · dispozitivul folosit · simbolurile procesate · observații valide pe minut (ultimele 60 de minute) · rata golurilor ·
  ultima prognoză matură (cu rezultatul ei) · ultimul model comparat (ce cu ce, pe ce, cu ce rezultat) · următoarea rulare.

Fluxurile și sursele (toate din registrele scrise de aplicație; nimic nu se recalculează din model):
  - Kronos pe placa video (mandatul 11 §2): `cicluri.rezumat.kronos.puls` (copia scrisă de motor la fiecare ciclu din baza
    serviciului `kronos.db`) + vocea `kronos` din `predictions` (evaluată de motor după 6 bare);
  - rețeaua la minut și rețeaua orară (`neuronal.py` + `neuronal_backend.py`, S4): `candles_1m` / `candles`,
    `neuronal_pred[_1m]`, `neuronal_istoric[_1m]`, `neuronal_profil`, `neuronal_backend`;
  - academia celor 200 de analiști (`company/academy.py`): `acad_bare`, `acad_scor`, `acad_trials`;
  - prima generație de specialiști (`company/generatia.py`): `gen_puls`, `gen_emisii`, `gen_rezultate`, `gen_modele`;
  - „Cine urmează?” (`company/urmeaza.py`): `uf_puls`, `uf_evenimente`, `uf_prognoze`, `uf_rezultate`, `uf_versiuni`;
  - lucrările executantului (`company/lucrari.py`): ce rulează acum, pe ce resursă, ce e în coadă și ultima terminată.
Dispozitivul: placa video numai când registrul o spune (backendul activ, resursa `gpu_*` a lucrării); altfel procesorul,
cu motivul scris de aplicație. Numele procesorului / plăcii din `st_cheie.hardware` (company/statie.py).
„Observații valide pe minut” = rândurile valide scrise în ultimele 60 de minute / 60; „rata golurilor” = observațiile
așteptate care lipsesc / așteptate (definiția e scrisă pe fiecare rând). Controlul DB = API renumără cu SQL pe alt drum.
Influența asupra ordinelor: zero (numai citire, conexiune `mode=ro`)."""
import json
import math
import sqlite3
import time
from pathlib import Path

VERSIUNE = "radar-invata-1"
MIN = 60_000
H = 3_600_000
ZI = 24 * H
FEREASTRA = H                     # „ultimele 60 de minute”
PAS_MINUT_MS = 10 * MIN           # rețeaua la minut: un pas la 10 minute (engine._neuronal_minut)
PAS_COMPANIE_MS = 5 * MIN         # generația: un pas la ~5 minute (generatia.pas_periodic); academia și „Cine urmează?”: la bare
ORIZONT_VOCI = 6                  # vocile din `predictions`: 6 bare de 1 h
DISPOZITIV = {"numpy": "procesor", "numpy_bucati": "procesor", "einsum": "procesor", "torch_cpu": "procesor (PyTorch)",
              "torch_cuda": "placa video (PyTorch CUDA)"}


def _ro(db):
    p = Path(db)
    if not p.exists():
        raise FileNotFoundError(f"baza nu există: {p}")
    return sqlite3.connect(f"file:{p.as_posix()}?mode=ro", uri=True, timeout=10)


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _json(s, implicit=None):
    try:
        return json.loads(s) if s else implicit
    except (TypeError, ValueError):
        return implicit


def _r(x, d=2):
    try:
        return None if x is None or not math.isfinite(float(x)) else round(float(x), d)
    except (TypeError, ValueError):
        return None


def _rata(lipsa, asteptate):
    return None if not asteptate else round(float(lipsa) / float(asteptate), 4)


def _simboluri(con, tabel: str, col: str = "symbol") -> list:
    """Valorile distincte ale primei coloane din cheia unui tabel (symbol, cand_id), prin salturi pe index (fără parcurgere)."""
    out, s = [], con.execute(f"SELECT MIN({col}) FROM {tabel}").fetchone()[0]
    while s is not None and len(out) < 5000:
        out.append(s)
        s = con.execute(f"SELECT MIN({col}) FROM {tabel} WHERE {col} > ?", (s,)).fetchone()[0]
    return out


def _hardware(con) -> dict:
    if not _tabel(con, "st_cheie"):
        return {}
    r = con.execute("SELECT valoare FROM st_cheie WHERE cheie = 'hardware'").fetchone()
    h = _json(r[0], {}) if r else {}
    cpu = h.get("cpu")
    cpu = cpu[0] if isinstance(cpu, list) and cpu else cpu
    g = h.get("gpu") or {}
    return {"procesor": (cpu or {}).get("Name") if isinstance(cpu, dict) else (h.get("procesor") or None),
            "placa": g.get("model") if g.get("exista") else None}


def _gpu_ora(con, acum) -> dict:
    if not _tabel(con, "st_masuratori"):
        return {}
    n, med, mx = con.execute("SELECT COUNT(*), AVG(gpu_util), MAX(gpu_util) FROM st_masuratori WHERE ts >= ?", (acum - FEREASTRA,)).fetchone()
    return {"minute": int(n or 0), "util_medie": _r(med, 1), "util_max": _r(mx, 1)}


def _gol(**k) -> dict:
    return {"rata": k.get("rata"), "lipsa": k.get("lipsa"), "asteptate": k.get("asteptate"), "definitie": k.get("definitie", "")}


def _rand(id_, sarcina, ce):
    return {"id": id_, "sarcina": sarcina, "ce_invata": ce, "stare": "fara_date", "dispozitiv": None, "simboluri": None,
            "obs_min": None, "goluri": None, "prognoza": None, "comparat": None, "urmatoarea": None, "nota": ""}


def _urmatoarea(ts_ultim, pas_ms, acum, cum) -> dict:
    if ts_ultim is None:
        return {"ts": None, "intarziat": None, "cum": cum}
    t = int(ts_ultim) + int(pas_ms)
    return {"ts": t, "intarziat": bool(acum > t + max(pas_ms, 10 * MIN)), "cum": cum}


def _directie(pred, real):
    """1 = sensul nimerit, 0 = greșit, None = fără sens (zero)."""
    if pred is None or real is None or pred == 0 or real == 0:
        return None
    return 1 if (pred > 0) == (real > 0) else 0


# ------------------------------------------------------------------------------------------------ Kronos pe placă
def _kronos(con, acum, hw, gpu, lucr) -> dict:
    d = _rand("kronos", "Kronos pe placa video", "prognoza pe 6 h a tuturor piețelor eligibile (inferență, modelul pre-antrenat; "
              "vocea „kronos” intră în ansamblu)")
    puls = []
    if _tabel(con, "cicluri"):
        for ts_b, scris, rz in con.execute("SELECT ts_bara, scris_la, rezumat FROM cicluri WHERE scris_la >= ? ORDER BY scris_la",
                                           (acum - 2 * ZI,)):
            k = (_json(rz, {}) or {}).get("kronos") or {}
            p = k.get("puls") or {}
            if p.get("ts_sursa") is not None:
                puls.append({**p, "_versiune": k.get("versiune"), "_sursa": k.get("sursa"), "_scris": scris,
                             "_proaspete": k.get("proaspete"), "_expirate": k.get("expirate"), "_bara": ts_b})
    unic, vedere = {}, {}
    for p in puls:                                   # un ciclu de știri repetă pulsul barei: o bară = un puls (ultimul ciclu)
        unic[int(p["ts_sursa"])] = p
        if p.get("_proaspete") is not None and p.get("_expirate") is not None and p.get("_bara") is not None:
            vedere[int(p["_bara"])] = (int(p["_proaspete"]), int(p["_expirate"]))   # ce a avut motorul la decizie
    puls = [unic[t] for t in sorted(unic)]
    job = next((j for j in lucr.get("in_lucru", []) if str(j.get("resursa", "")).startswith("gpu_kronos")), None)
    if puls:
        u = puls[-1]
        el, pr = int(u.get("eligibile") or 0), int(u.get("prezise") or 0)
        lipsa_svc = int(u.get("deficit") or 0) + int(u.get("excluse_calitate") or 0)
        f = [p for p in puls if p.get("sfarsit") and int(p["sfarsit"]) >= acum - FEREASTRA]
        n60 = sum(int(p.get("prezise") or 0) for p in f)
        z = [p for p in puls if int(p["ts_sursa"]) >= int(u["ts_sursa"]) - ZI + H]
        # golurile, din vederea MOTORULUI: piețele decise fără o prognoză Kronos pe bara curentă (expirate) / toate piețele cu
        # semnal Kronos cunoscut; pulsul serviciului își numără numai propriile eligibile (o rulare prea devreme, cu 4 piețe
        # care aveau deja bara, dă deficit 0, deși motorul a decis 174 de piețe fără Kronos).
        vu = vedere.get(int(u["ts_sursa"]))
        if vu is not None:
            pr_m, ast, lipsa = vu[0], vu[0] + vu[1], vu[1]
        else:
            pr_m, ast, lipsa = pr, el, lipsa_svc
        b24 = [t for t in vedere if t >= int(u["ts_sursa"]) - ZI + H]
        ast24 = sum(sum(vedere[t]) for t in b24) if b24 else sum(int(p.get("eligibile") or 0) for p in z)
        li24 = sum(vedere[t][1] for t in b24) if b24 else sum(int(p.get("deficit") or 0) + int(p.get("excluse_calitate") or 0) for p in z)
        el24 = ast24
        intarziere = [int(p["inceput"]) - (int(p["ts_sursa"]) + H) for p in z if p.get("inceput")]
        intarziere = sorted(intarziere)[len(intarziere) // 2] if intarziere else 0
        d.update(stare="activ" if acum - int(u.get("sfarsit") or u["_scris"]) < 3 * H else "oprit",
                 simboluri={"procesate": pr_m, "asteptate": ast, "ts": int(u["ts_sursa"]), "versiune": u.get("_versiune"),
                            "serviciu": {"eligibile": el, "prezise": pr, "deficit": int(u.get("deficit") or 0),
                                         "excluse_calitate": int(u.get("excluse_calitate") or 0),
                                         "dupa_inchidere_s": _r((int(u["inceput"]) - int(u["ts_sursa"]) - H) / 1000.0, 1) if u.get("inceput") else None}},
                 obs_min={"valoare": _r(n60 / 60.0, 2), "n": n60, "minute": 60, "ce": "prognoze Kronos"},
                 goluri=_gol(rata=_rata(lipsa, ast), lipsa=lipsa, asteptate=ast,
                             definitie="piețe decise de motor fără o prognoză Kronos pe bara curentă (expirate) / piețe cu semnal Kronos "
                                       "cunoscut; serviciul își raportează separat deficitul propriu"),
                 urmatoarea=_urmatoarea(int(u["ts_sursa"]) + H + intarziere, H, acum, "la închiderea barei următoare + întârzierea mediană a serviciului"))
        d["goluri"]["rata_24h"] = _rata(li24, el24)
        d["durata_s"] = _r(u.get("durata_s"), 1)
    d["dispozitiv"] = {"tip": "placa", "text": "placa video" + (f" ({hw['placa']})" if hw.get("placa") else ""),
                       "detaliu": ("serviciul " + str(job.get("id")) + f", resursa {job.get('resursa')}") if job else
                       "resursa gpu_kronos (serviciul nu apare acum în lucrări)",
                       "gpu_util_medie_1h": gpu.get("util_medie")}
    # ultima prognoză matură: vocea „kronos” evaluată de motor (sensul față de randamentul realizat după 6 bare)
    if _tabel(con, "predictions"):
        r = con.execute("SELECT ts FROM predictions WHERE evaluated = 1 AND voice = 'kronos' AND realized IS NOT NULL "
                        "ORDER BY evaluated DESC, ts DESC LIMIT 1").fetchone()
        if r:
            t = int(r[0])
            rows = con.execute("SELECT symbol, voice, signal, realized, horizon FROM predictions WHERE ts = ? AND evaluated = 1 "
                               "AND realized IS NOT NULL", (t,)).fetchall()
            kr = {s: (sg, re, h) for s, v, sg, re, h in rows if v == "kronos"}
            an = {s: sg for s, v, sg, re, h in rows if v == "ansamblu"}
            hz = int(next(iter(kr.values()))[2] or ORIZONT_VOCI)
            nim = [_directie(sg, re) for sg, re, h in kr.values()]
            nim = [x for x in nim if x is not None]
            sus = [1 if re > 0 else 0 for sg, re, h in kr.values() if re != 0]
            nim_an = [_directie(an.get(s), kr[s][1]) for s in kr if s in an]
            nim_an = [x for x in nim_an if x is not None]
            d["prognoza"] = {"ts": t, "matur_la": t + (hz + 1) * H, "n": len(kr), "cu_sens": len(nim), "nimerite": sum(nim),
                             "rata": _rata(sum(nim), len(nim)), "orizont_h": hz,
                             "text": "sensul prognozei față de randamentul realizat (log, închidere la închidere) după %d bare" % hz}
            d["comparat"] = {"ts": t, "ce": "Kronos față de ansamblul AI și „toate LONG”, pe aceeași bară matură și aceleași piețe",
                             "rezultat": {"kronos": [sum(nim), len(nim)], "ansamblu": [sum(nim_an), len(nim_an)],
                                          "toate_long": [sum(sus), len(sus)]},
                             "versiune": (d.get("simboluri") or {}).get("versiune")}
            if d["stare"] == "fara_date":
                d["stare"] = "activ"
    if not puls and d["stare"] == "fara_date":
        d["nota"] = "Serviciul Kronos nu a raportat încă un puls în ciclurile motorului."
    return d


# ------------------------------------------------------------------------------------------------ rețelele (minut / oră)
def _retea(con, acum, nume, hw) -> dict:
    minut = nume == "minut"
    suf = "_1m" if minut else ""
    tab_c, tab_p, tab_i = ("candles_1m" if minut else "candles"), "neuronal_pred" + suf, "neuronal_istoric" + suf
    bar = 5 * MIN if minut else H
    orz = (12 + 1) * bar if minut else (ORIZONT_VOCI + 1) * H
    d = _rand("retea_" + nume, "Rețeaua la minut" if minut else "Rețeaua orară",
              ("mișcarea pe 60 de minute a piețelor lichide, din bare de 5 minute (un pas la 10 minute; crește cu câte un neuron)"
               if minut else "mișcarea pe 6 h a piețelor tranzacționabile, din bare de 1 h (un pas pe oră; crește cu câte un neuron)"))
    # dispozitivul: backendul activ ales de S4 pe sarcina asta
    if _tabel(con, "neuronal_backend"):
        r = con.execute("SELECT backend, ts, ms_lot FROM neuronal_backend WHERE sarcina = ? AND activ = 1 ORDER BY ts DESC LIMIT 1",
                        (nume,)).fetchone()
        g = con.execute("SELECT disponibil, motiv FROM neuronal_backend WHERE sarcina = ? AND backend = 'torch_cuda' ORDER BY ts DESC LIMIT 1",
                        (nume,)).fetchone()
        if r:
            tip = "placa" if r[0] == "torch_cuda" else "procesor"
            d["dispozitiv"] = {"tip": tip, "text": DISPOZITIV.get(r[0], r[0]) + (f" ({hw['procesor']})" if tip == "procesor" and hw.get("procesor") else
                                                                              (f" ({hw['placa']})" if tip == "placa" and hw.get("placa") else "")),
                               "detaliu": f"backend {r[0]}", "ales_la": int(r[1]),
                               "motiv_placa": (g[1] if g and not g[0] and g[1] else None), "backend": r[0]}
    if d["dispozitiv"] is None:
        d["dispozitiv"] = {"tip": "procesor", "text": "procesor" + (f" ({hw['procesor']})" if hw.get("procesor") else ""),
                           "detaliu": "numpy (fără probă de backend înregistrată)", "backend": None}
    # datele: observații pe minut și golurile, în ultimele 60 de minute de date
    if _tabel(con, tab_c):
        sims = _simboluri(con, tab_c)
        ult = {}
        for s in sims:
            m = con.execute(f"SELECT MAX(ts) FROM {tab_c} WHERE symbol = ?", (s,)).fetchone()[0]
            if m is not None:
                ult[s] = int(m)
        if ult:
            t_max = max(ult.values())
            vii = [s for s, t in ult.items() if t >= t_max - ZI]
            if minut:
                a, b = t_max - FEREASTRA + MIN, t_max + MIN       # 60 de minute încheiate, cu ultimul minut adus
                n = sum(con.execute(f"SELECT COUNT(*) FROM {tab_c} WHERE symbol = ? AND ts >= ? AND ts < ? AND c > 0", (s, a, b)).fetchone()[0]
                        for s in vii)
                ast = 60 * len(vii)
                d["obs_min"] = {"valoare": _r(n / 60.0, 2), "n": n, "minute": 60, "ce": "lumânări de 1 min valide",
                                "de_la": a, "pana_la": b}
                d["goluri"] = _gol(rata=_rata(ast - n, ast), lipsa=ast - n, asteptate=ast,
                                   definitie=f"minute fără lumânare pe piețele urmărite în ultimele 24 h ({len(vii)}), în aceleași 60 de minute")
            else:
                ok = sum(con.execute(f"SELECT COUNT(*) FROM {tab_c} WHERE symbol = ? AND ts = ? AND c > 0", (s, t_max)).fetchone()[0]
                         for s in vii if ult[s] == t_max)
                d["obs_min"] = {"valoare": _r(ok / 60.0, 2), "n": ok, "minute": 60, "ce": "bare de 1 h valide",
                                "de_la": t_max, "pana_la": t_max + H}
                d["goluri"] = _gol(rata=_rata(len(vii) - ok, len(vii)), lipsa=len(vii) - ok, asteptate=len(vii),
                                   definitie="piețe cu date în ultimele 24 h fără o bară validă (preț > 0) pe ultima oră")
            d["simboluri"] = {"urmarite": len(vii), "ts_date": t_max}
    # simbolurile prezise la ultimul pas și ultima prognoză matură
    if _tabel(con, tab_p):
        r = con.execute(f"SELECT ts FROM {tab_p} ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            n = con.execute(f"SELECT COUNT(*) FROM {tab_p} WHERE ts = ?", (int(r[0]),)).fetchone()[0]
            d["simboluri"] = {**(d["simboluri"] or {}), "procesate": int(n), "ts": int(r[0])}
            if (d["simboluri"] or {}).get("urmarite") is not None:
                d["simboluri"]["asteptate"] = d["simboluri"]["urmarite"]
        r = con.execute(f"SELECT ts FROM {tab_p} WHERE realizat IS NOT NULL ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            t = int(r[0])
            rows = con.execute(f"SELECT pred, realizat FROM {tab_p} WHERE ts = ? AND realizat IS NOT NULL", (t,)).fetchall()
            nim = [x for x in (_directie(p, q) for p, q in rows) if x is not None]
            d["prognoza"] = {"ts": t, "matur_la": t + orz, "n": len(rows), "cu_sens": len(nim), "nimerite": sum(nim),
                             "rata": _rata(sum(nim), len(nim)), "ic": _r(_spearman([p for p, q in rows], [q for p, q in rows]), 3),
                             "text": "sensul prezicerii față de mișcarea realizată (eticheta de antrenare), IC = corelația rangurilor pe bară"}
    if _tabel(con, tab_i):
        r = con.execute(f"SELECT ts, neuroni, incercari, acceptat, ic_validare, ic_live_24h, n_live_24h, directie_live_24h, randuri, secunde "
                        f"FROM {tab_i} ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            d["comparat"] = {"ts": int(r[0]), "ce": "rețeaua cu un neuron în plus față de rețeaua curentă, pe validare (zile nevăzute)",
                             "acceptat": int(r[3] or 0), "neuroni": int(r[1] or 0), "incercari": int(r[2] or 0),
                             "ic_validare": _r(r[4], 4), "ic_live_24h": _r(r[5], 4), "n_live_24h": int(r[6] or 0),
                             "directie_live_24h": _r(r[7], 3), "randuri": int(r[8] or 0), "secunde": _r(r[9], 1)}
    scris = None
    if _tabel(con, "neuronal_profil"):
        r = con.execute("SELECT scris_la, secunde FROM neuronal_profil WHERE retea = ? ORDER BY ts DESC LIMIT 1", (nume,)).fetchone()
        if r:
            scris = int(r[0])
            d["durata_s"] = _r(r[1], 1)
    if scris is None and d["comparat"]:
        scris = d["comparat"]["ts"] + bar
    if scris is not None:
        d["urmatoarea"] = _urmatoarea(scris, PAS_MINUT_MS if minut else H, acum,
                                      "la 10 minute după ultimul pas" if minut else "la bara următoare (un pas pe oră)")
        d["stare"] = "activ" if acum - scris < (3 * PAS_MINUT_MS if minut else 3 * H) else "oprit"
    return d


def _spearman(a, b):
    n = len(a)
    if n < 3:
        return None

    def rang(v):
        o = sorted(range(n), key=lambda i: v[i])
        r = [0.0] * n
        i = 0
        while i < n:
            j = i
            while j + 1 < n and v[o[j + 1]] == v[o[i]]:
                j += 1
            for k in range(i, j + 1):
                r[o[k]] = (i + j) / 2.0
            i = j + 1
        return r
    ra, rb = rang(list(a)), rang(list(b))
    ma, mb = sum(ra) / n, sum(rb) / n
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    va = math.sqrt(sum((x - ma) ** 2 for x in ra))
    vb = math.sqrt(sum((y - mb) ** 2 for y in rb))
    return None if va == 0 or vb == 0 else cov / (va * vb)


# ------------------------------------------------------------------------------------------------ academia
def _academie(con, acum, hw) -> dict:
    d = _rand("academie", "Academia (200 de analiști)", "fiecare analist își învață rolul pe fiecare bară (cost, finanțare, "
              "LONG / SHORT, regimul); ipotezele noi trec prin examen")
    d["dispozitiv"] = {"tip": "procesor", "text": "procesor" + (f" ({hw['procesor']})" if hw.get("procesor") else ""),
                       "detaliu": "modele liniare / numpy în procesul aplicației"}
    if not _tabel(con, "acad_bare"):
        return d
    r = con.execute("SELECT ts, scris_la, n_univers, n_eligibile, n_prognoze, n_analisti, durata_ms, intarziere_ms FROM acad_bare "
                    "ORDER BY ts DESC LIMIT 1").fetchone()
    if r:
        d["simboluri"] = {"procesate": int(r[3] or 0), "asteptate": int(r[2] or 0), "ts": int(r[0]), "analisti": int(r[5] or 0)}
        ult = int(r[0])
        n60, bare = 0, set()
        for ts_b, sc, npr in con.execute("SELECT ts, scris_la, n_prognoze FROM acad_bare WHERE ts > ?", (ult - 3 * ZI,)):
            if sc is not None and int(sc) >= acum - FEREASTRA:
                n60 += int(npr or 0)
            if ult - ZI < int(ts_b) <= ult:
                bare.add(int(ts_b) // H)
        d["obs_min"] = {"valoare": _r(n60 / 60.0, 2), "n": n60, "minute": 60, "ce": "prognoze ale analiștilor"}
        lipsa = 24 - min(24, len(bare))
        d["goluri"] = _gol(rata=_rata(lipsa, 24), lipsa=lipsa, asteptate=24, definitie="bare de 1 h fără pasul academiei în ultimele 24 h")
        d["urmatoarea"] = _urmatoarea(int(r[1] or ult), H, acum, "la bara următoare (~1 h după ultimul pas pe bară)")
        d["stare"] = "activ" if acum - int(r[1] or 0) < 3 * H else "oprit"
        d["durata_s"] = _r((r[6] or 0) / 1000.0, 1)
    if _tabel(con, "acad_scor"):
        r = con.execute("SELECT ts FROM acad_scor WHERE stare = 'complete' ORDER BY ts DESC LIMIT 1").fetchone()
        if r:
            t = int(r[0])
            n, net, h = con.execute("SELECT COUNT(*), COALESCE(SUM(n_etichete), 0), MAX(h) FROM acad_scor WHERE ts = ? AND stare = 'complete'",
                                    (t,)).fetchone()
            d["prognoza"] = {"ts": t, "matur_la": t + (int(h or ORIZONT_VOCI) + 1) * H, "n": int(n), "etichete": int(net),
                             "text": "ultima bară cu etichetele complete: analiști × modele punctați (scorul e propriu fiecărui rol)"}
    if _tabel(con, "acad_trials"):
        r = con.execute("SELECT trial_id, analyst_id, model, parinte, stare, decizie, decizie_ts, generatie FROM acad_trials "
                        "WHERE decizie_ts IS NOT NULL ORDER BY decizie_ts DESC LIMIT 1").fetchone()
        if r:
            d["comparat"] = {"ts": int(r[6]), "ce": "o ipoteză nouă a unui analist față de modelul lui curent, la examen",
                             "trial_id": r[0], "analist": r[1], "model": r[2], "parinte": r[3], "stare": r[4],
                             "decizie": (r[5] or "")[:240], "generatie": r[7]}
    return d


# ------------------------------------------------------------------------------------------------ prima generație
def _generatie(con, acum, hw) -> dict:
    d = _rand("generatia", "Prima generație de specialiști", "specialiștii G1 (activitate, direcție, știre nouă, execuție) "
              "emit probabilități pe evenimente și sunt examinați față de reperele R1 / R2")
    d["dispozitiv"] = {"tip": "procesor", "text": "procesor" + (f" ({hw['procesor']})" if hw.get("procesor") else ""),
                       "detaliu": "în procesul aplicației; G1-STI-QWEN (Qwen pe placă) e în așteptare"}
    if not _tabel(con, "gen_emisii"):
        return d
    cands = _simboluri(con, "gen_emisii", "cand_id")   # toți emițătorii, și cei care nu (mai) sunt în gen_candidati
    n60, pros, simb, ult_ts = 0, 0, set(), None
    for c in cands:                                  # pe specialist (prefixul cheii de index); reluările vechi emise acum intră și ele
        a, b = con.execute("SELECT COUNT(*), SUM(CASE WHEN provenienta = 'shadow_prospectiv' THEN 1 ELSE 0 END) FROM gen_emisii "
                           "WHERE cand_id = ? AND emis_la >= ?", (c, acum - FEREASTRA)).fetchone()
        n60 += int(a or 0)
        pros += int(b or 0)
        t = con.execute("SELECT MAX(ts_bara) FROM gen_emisii WHERE cand_id = ?", (c,)).fetchone()[0]
        if t is not None and (ult_ts is None or int(t) > ult_ts):
            ult_ts = int(t)
    if ult_ts is not None:
        for c in cands:
            simb.update(s for (s,) in con.execute("SELECT DISTINCT symbol FROM gen_emisii WHERE cand_id = ? AND ts_bara = ?", (c, ult_ts)))
        d["simboluri"] = {"procesate": len(simb), "ts": ult_ts, "specialisti": len(cands)}
    d["obs_min"] = {"valoare": _r(n60 / 60.0, 2), "n": n60, "minute": 60, "ce": "probabilități emise",
                    "in_timp_real": pros}
    if _tabel(con, "gen_rezultate"):
        n, k = con.execute("SELECT COUNT(*), SUM(CASE WHEN clasa = 9 THEN 1 ELSE 0 END) FROM gen_rezultate WHERE matur_la >= ?",
                           (acum - ZI,)).fetchone()
        d["goluri"] = _gol(rata=_rata(int(k or 0), int(n or 0)), lipsa=int(k or 0), asteptate=int(n or 0),
                           definitie="rezultate maturate în 24 h fără etichetă (clasa 9 = indisponibil: lipsesc prețurile)")
        r = con.execute("SELECT cand_id, cheie, symbol, h, matur_la, clasa, r_pb, net_pb FROM gen_rezultate WHERE clasa != 9 "
                        "ORDER BY matur_la DESC LIMIT 1").fetchone()
        if r:
            e = con.execute("SELECT p, ref_r2, ref_flux, actiune, sens, ts_bara FROM gen_emisii WHERE cand_id = ? AND cheie = ? AND symbol = ? AND h = ?",
                            (r[0], r[1], r[2], r[3])).fetchone() or (None,) * 6
            d["prognoza"] = {"ts": e[5], "matur_la": int(r[4]), "specialist": r[0], "symbol": r[2], "h": int(r[3]), "clasa": int(r[5]),
                             "r_pb": _r(r[6], 1), "net_pb": _r(r[7], 1), "p": _r(e[0], 3), "ref": _r(e[1] if e[1] is not None else e[2], 3),
                             "actiune": e[3], "text": "probabilitatea emisă, clasa observată la termen (0 fără mișcare, 1 sus, 2 jos, 3 ambele)"}
    if _tabel(con, "gen_modele"):
        r = con.execute("SELECT cand_id, h, antrenat_ts, n, scris_la FROM gen_modele ORDER BY scris_la DESC LIMIT 1").fetchone()
        if r:
            ev = {}
            if _tabel(con, "gen_puls"):
                x = con.execute("SELECT valoare FROM gen_puls WHERE cheie = 'evaluare'").fetchone()
                ev = _json(x[0], {}) if x else {}
            po = (((ev.get("toate") or {}).get(r[0]) or {}).get("pe_orizont") or {})
            e = po.get(str(r[1])) or po.get(r[1]) or {}
            ref = e.get("brier_r2") if e.get("brier_r2") is not None else e.get("brier_flux")
            d["comparat"] = {"ts": int(r[4]), "ce": "modelul reantrenat al specialistului față de reperul lui (Brier, mai mic = mai bun)",
                             "specialist": r[0], "h": int(r[1]), "n_antrenare": int(r[3] or 0), "brier": _r(e.get("brier"), 4),
                             "brier_reper": _r(ref, 4), "reper": "R1 / R2" if e.get("brier_r2") is not None else ("flux" if ref is not None else None),
                             "n_mature": e.get("n")}
    if _tabel(con, "gen_puls"):
        r = con.execute("SELECT valoare, scris_la FROM gen_puls WHERE cheie = 'puls'").fetchone()
        if r:
            p = _json(r[0], {}) or {}
            d["urmatoarea"] = _urmatoarea(int(r[1]), PAS_COMPANIE_MS, acum, "la ~5 minute după ultimul pas")
            d["stare"] = "activ" if acum - int(r[1]) < 3 * H else "oprit"
            d["durata_s"] = _r((p.get("durata_ms") or 0) / 1000.0, 1)
            d["activi"] = p.get("activi")
    return d


# ------------------------------------------------------------------------------------------------ „Cine urmează?”
def _urmeaza(con, acum, hw) -> dict:
    d = _rand("urmeaza", "„Cine urmează?”", "după un șoc pe o piață-lider: ce ținte se mișcă în 1–6 h (relațiile se reînvață "
              "pe ferestre și se examinează)")
    d["dispozitiv"] = {"tip": "procesor", "text": "procesor" + (f" ({hw['procesor']})" if hw.get("procesor") else ""),
                       "detaliu": "în procesul aplicației (perechile lider → țintă pe placă: candidat din mandatul 06 §2, neactivat)"}
    if not _tabel(con, "uf_evenimente"):
        return d
    p = {}
    if _tabel(con, "uf_puls"):
        r = con.execute("SELECT valoare, scris_la FROM uf_puls WHERE cheie = 'puls'").fetchone()
        if r:
            p = _json(r[0], {}) or {}
            d["urmatoarea"] = _urmatoarea(int(r[1]), H, acum, "la bara următoare (pasul coordonatorului academiei, o dată pe oră)")
            d["stare"] = "activ" if acum - int(r[1]) < 3 * H else "oprit"
            d["durata_s"] = _r((p.get("durata_ms") or 0) / 1000.0, 1)
    ev = con.execute("SELECT event_id, emis_la, n_universe, n_fara_date FROM uf_evenimente WHERE emis_la >= ?", (acum - ZI,)).fetchall()
    n60 = 0
    for eid, emis, nu, nf in ev:
        if emis is not None and int(emis) >= acum - FEREASTRA:
            n60 += con.execute("SELECT COUNT(*) FROM uf_prognoze WHERE event_id = ?", (eid,)).fetchone()[0]
    d["obs_min"] = {"valoare": _r(n60 / 60.0, 2), "n": int(n60), "minute": 60, "ce": "prognoze țintă × orizont"}
    zi = [(nu, nf) for eid, emis, nu, nf in ev if emis is not None and int(emis) >= acum - ZI and nu]
    nu, nf = sum(int(a or 0) for a, b in zi), sum(int(b or 0) for a, b in zi)
    d["goluri"] = _gol(rata=_rata(nf, nu), lipsa=nf, asteptate=nu, definitie="ținte fără date la emitere / ținte posibile, pe evenimentele din 24 h")
    d["simboluri"] = {"procesate": p.get("piete"), "evenimente_24h": len(zi)}
    r = con.execute("SELECT e.event_id, e.ts, e.sursa, e.sens FROM uf_evenimente e WHERE EXISTS (SELECT 1 FROM uf_rezultate r "
                    "WHERE r.event_id = e.event_id) ORDER BY e.ts DESC LIMIT 1").fetchone()
    if r:
        rez = con.execute("SELECT r.tinta, r.h, r.clasa, p.p_sus, p.p_jos, p.p_fara FROM uf_rezultate r JOIN uf_prognoze p ON p.event_id = r.event_id "
                          "AND p.tinta = r.tinta AND p.h = r.h WHERE r.event_id = ? AND r.clasa IN (0, 1, 2)", (r[0],)).fetchall()
        nim = 0
        for tg, h, cl, ps, pj, pf in rez:
            v = {1: ps or 0, 2: pj or 0, 0: pf or 0}
            nim += int(max(v, key=v.get) == int(cl))
        miscate = sum(1 for x in rez if int(x[2]) in (1, 2))
        mx = max((int(x[1]) for x in rez), default=0)
        d["prognoza"] = {"ts": int(r[1]), "matur_la": int(r[1]) + (mx + 1) * H if rez else None, "event_id": r[0], "sursa": r[2],
                         "sens": r[3], "n": len(rez), "miscate": miscate, "nimerite": nim, "rata": _rata(nim, len(rez)),
                         "text": "clasa cea mai probabilă (sus / jos / fără mișcare) față de clasa observată, pe ținte × orizonturi"}
    if _tabel(con, "uf_versiuni"):
        r = con.execute("SELECT versiune, antrenat_pana, piete, candidati, active, respinse, expira_la, creat_la, schimbari FROM uf_versiuni "
                        "ORDER BY creat_la DESC LIMIT 1").fetchone()
        if r:
            sch = _json(r[8], {}) or {}
            d["comparat"] = {"ts": int(r[7]), "ce": "relațiile reînvățate (versiunea nouă) față de reperul fără relație și față de versiunea anterioară",
                             "versiune": r[0], "antrenat_pana": r[1], "piete": r[2], "candidati": r[3], "active": r[4], "respinse": r[5],
                             "expira_la": r[6], "aparute": sch.get("aparute"), "disparute": sch.get("disparute"), "pastrate": sch.get("pastrate")}
    return d


# ------------------------------------------------------------------------------------------------ lucrările executantului
def _lucrari(stare_lucrari) -> dict:
    L = stare_lucrari or {}

    def disp(res):
        res = str(res or "cpu")
        return "placa video" if res.startswith("gpu") else ("procesor" if res in ("cpu", "citire_db", "text", "verificare", "diag") else res)
    acum_r = [{"id": j.get("id"), "resursa": j.get("resursa"), "dispozitiv": disp(j.get("resursa")), "de_la": j.get("pornit_la"),
               "descriere": (j.get("descriere") or "")[:160]} for j in L.get("in_lucru", [])]
    gata = sorted(L.get("gata", []), key=lambda j: j.get("terminat_la") or 0, reverse=True)
    u = gata[0] if gata else None
    return {"pornit": bool(L.get("pornit")), "in_lucru": acum_r, "coada": len(L.get("coada", [])),
            "ultima": None if not u else {"id": u.get("id"), "cod": u.get("cod"), "terminat_la": u.get("terminat_la"),
                                          "dispozitiv": disp(u.get("resursa")), "descriere": (u.get("descriere") or "")[:200],
                                          "pus_de": u.get("pus_de"), "ultimul_rand": (u.get("ultimele_randuri") or [""])[-1][:200]}}


# ------------------------------------------------------------------------------------------------ API
def invata_db(db, acum_ms=None, stare_lucrari=None, control=True) -> dict:
    """Blocul „Ce învață acum”. `stare_lucrari`: rezultatul `lucrari.stare()` (None = îl citește aici, fără excepții)."""
    t0 = time.time()
    acum = int(acum_ms if acum_ms is not None else time.time() * 1000)
    if stare_lucrari is None:
        try:
            from .company import lucrari
            stare_lucrari = lucrari.stare()
        except Exception as e:                       # noqa: BLE001
            stare_lucrari = {"eroare": f"{type(e).__name__}: {e}"[:200]}
    con = _ro(db)
    try:
        hw = _hardware(con)
        gpu = _gpu_ora(con, acum)
        randuri = []
        for f in (lambda: _kronos(con, acum, hw, gpu, stare_lucrari or {}), lambda: _retea(con, acum, "minut", hw),
                  lambda: _retea(con, acum, "ora", hw), lambda: _academie(con, acum, hw), lambda: _generatie(con, acum, hw),
                  lambda: _urmeaza(con, acum, hw)):
            try:
                randuri.append(f())
            except Exception as e:                   # noqa: BLE001 — un flux stricat nu ascunde restul
                randuri.append({"id": "eroare", "sarcina": "?", "stare": "eroare", "eroare": f"{type(e).__name__}: {e}"[:200]})
        out = {"versiune": VERSIUNE, "acum": acum, "hardware": hw, "gpu_1h": gpu, "randuri": randuri,
               "lucrari": _lucrari(stare_lucrari), "lucrari_eroare": (stare_lucrari or {}).get("eroare"),
               "nota": "Numai citire din registrele aplicației; nu schimbă nicio decizie, ordin, mărime sau setare. "
                       "„Observații / minut” = rândurile valide scrise în ultimele 60 de minute ÷ 60."}
        out["activ"] = sum(1 for r in randuri if r.get("stare") == "activ")
        if control:
            out["control"] = control_db(con, out)
    finally:
        con.close()
    out["durata_s"] = round(time.time() - t0, 3)
    return out


def control_db(con, A) -> dict:
    """DB = API: cifrele rândurilor renumărate cu SQL pe alt drum (agregări pe tot tabelul, fără salturile pe index)."""
    V = []

    def v(ce, db, api):
        V.append({"verificare": ce, "db": db, "api": api, "ok": db == api})
    R = {r.get("id"): r for r in A["randuri"]}
    rm = R.get("retea_minut") or {}
    o = rm.get("obs_min") or {}
    if o.get("de_la") is not None and _tabel(con, "candles_1m"):
        t_max = int(o["pana_la"]) - MIN               # aceeași fereastră; o singură parcurgere a tabelului, fără index
        vii, n = con.execute("SELECT COUNT(DISTINCT CASE WHEN ts >= ? THEN symbol END), "
                             "COALESCE(SUM(CASE WHEN ts >= ? AND ts < ? AND c > 0 THEN 1 ELSE 0 END), 0) FROM candles_1m",
                             (t_max - ZI, o["de_la"], o["pana_la"])).fetchone()
        v("rețeaua la minut: lumânări valide în fereastra de 60 de minute", int(n), o.get("n"))
        v("rețeaua la minut: minute lipsă", 60 * int(vii) - int(n), (rm.get("goluri") or {}).get("lipsa"))
    for rid, tab in (("retea_minut", "neuronal_pred_1m"), ("retea_ora", "neuronal_pred")):
        p = (R.get(rid) or {}).get("prognoza") or {}
        if p.get("ts") is not None and _tabel(con, tab):
            n, k = con.execute(f"SELECT COUNT(*), SUM(CASE WHEN pred * realizat > 0 THEN 1 ELSE 0 END) FROM {tab} "
                               f"WHERE ts = (SELECT MAX(ts) FROM {tab} WHERE realizat IS NOT NULL) AND realizat IS NOT NULL").fetchone()
            v(f"{rid.replace('_', ' ')}: prognoze mature / nimerite", f"{n}/{int(k or 0)}", f"{p.get('n')}/{p.get('nimerite')}")
    kg, ks = (R.get("kronos") or {}).get("goluri") or {}, (R.get("kronos") or {}).get("simboluri") or {}
    if ks.get("ts") is not None and _tabel(con, "cicluri"):
        r = con.execute("SELECT json_extract(rezumat, '$.kronos.expirate') FROM cicluri WHERE ts_bara = ? AND "
                        "json_extract(rezumat, '$.kronos.expirate') IS NOT NULL ORDER BY scris_la DESC LIMIT 1", (int(ks["ts"]),)).fetchone()
        if r:
            v("Kronos: piețe decise fără prognoză proaspătă pe ultima bară", int(r[0]), kg.get("lipsa"))
    pk = (R.get("kronos") or {}).get("prognoza") or {}
    if pk.get("ts") is not None:
        n, k = con.execute("SELECT COUNT(*), SUM(CASE WHEN signal * realized > 0 THEN 1 ELSE 0 END) FROM predictions WHERE voice = 'kronos' "
                           "AND evaluated = 1 AND realized IS NOT NULL AND ts = (SELECT MAX(ts) FROM predictions WHERE voice = 'kronos' "
                           "AND evaluated = 1 AND realized IS NOT NULL)").fetchone()
        v("Kronos: prognoze mature / nimerite", f"{n}/{int(k or 0)}", f"{pk.get('n')}/{pk.get('nimerite')}")
    ra = R.get("academie") or {}
    if ra.get("obs_min") is not None:
        n = con.execute("SELECT COALESCE(SUM(n_prognoze), 0) FROM acad_bare WHERE scris_la >= ?", (A["acum"] - FEREASTRA,)).fetchone()[0]
        v("academia: prognoze scrise în 60 de minute", int(n), ra["obs_min"].get("n"))
        u = con.execute("SELECT MAX(ts) FROM acad_bare").fetchone()[0]
        b = con.execute("SELECT COUNT(DISTINCT ts / ?) FROM acad_bare WHERE ts > ? AND ts <= ?", (H, int(u) - ZI, int(u))).fetchone()[0]
        v("academia: bare fără pas în 24 h", 24 - min(24, int(b)), (ra.get("goluri") or {}).get("lipsa"))
    rg = R.get("generatia") or {}
    if rg.get("obs_min") is not None and _tabel(con, "gen_emisii"):
        n = con.execute("SELECT COUNT(*) FROM gen_emisii WHERE +emis_la >= ?", (A["acum"] - FEREASTRA,)).fetchone()[0]
        v("generația: probabilități emise în 60 de minute", int(n), rg["obs_min"].get("n"))
    ru = R.get("urmeaza") or {}
    if ru.get("obs_min") is not None and _tabel(con, "uf_prognoze"):
        n = con.execute("SELECT COUNT(*) FROM uf_prognoze p JOIN uf_evenimente e ON e.event_id = p.event_id WHERE e.emis_la >= ?",
                        (A["acum"] - FEREASTRA,)).fetchone()[0]
        v("„Cine urmează?”: prognoze scrise în 60 de minute", int(n), ru["obs_min"].get("n"))
    return {"verificari": V, "ok": sum(1 for x in V if x["ok"]), "total": len(V)}
