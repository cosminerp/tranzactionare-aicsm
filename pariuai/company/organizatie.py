"""[AI] M4 (mandatul 08 §1–2), partea a doua: registrul organizației — ciclul de viață al candidaților generației.

Versiunea `orgst-1`. Fără academie paralelă și fără tabele duplicate: citește numai registrul generației
(`company/generatia.py`: gen_candidati, gen_locuri, gen_emisii, gen_rezultate) și `uf_evenimente`; NU scrie în ele
(starea operativă `gen_candidati.stare` și locurile rămân ale planificatorului unic din gen-1).

Stările minime din 08 §2, pentru fiecare candidat (o singură stare curentă, istoric append-only):
  propus              înregistrat; planificatorul îl ia la pasul următor (are loc liber și cotă pe părinte)
  in_coada            așteaptă: locurile sunt ocupate, părintele are deja descendenții permiși sau serviciul de care
                      depinde nu e validat (ex. Qwen „indisponibil”)
  activ_umbra         are loc și emite în umbră, dar nu are încă niciun rezultat matur prospectiv pe orizontul principal
  in_evaluare         are rezultate mature prospective; examenul nu e încă decisiv (sub 10 zile) sau o condiție a
                      criteriului preînregistrat nu se poate măsura din registrul generației
  calificat_simulare  pe ≥ 10 zile prospective, TOATE condițiile criteriului preînregistrat trec: limita inferioară a
                      intervalului bootstrap pe zile > 0, cu Holm pe candidații examinați. Calificarea NU dă influență:
                      ponderea în politica simulată o acordă numai `company/influenta.py` (12 §3), după regulile lui
  suspendat           pe ≥ 10 zile prospective criteriul de respingere e atins (estimarea punctuală, exact cum a fost
                      scris în gen-1), sau candidatul are loc dar nu mai emite deși există evenimente noi (48 h)
  arhivat             suspendat ≥ 14 zile fără revenire. Terminal. Rezultatele rămân în gen_* (nu se șterge nimic);
                      decizia revine la reper (campionul = părintele)

Criteriile sunt cele scrise în `gen_candidati.criteriu_respingere` ÎNAINTE de rezultate; aici sunt doar traduse în
măsurători (orizontul principal preînregistrat h = 3, numai emiteri `shadow_prospectiv`, blocuri de zile):
  G1-ACT  Brier(activitate) față de R1 (`ref_r2`) · R2 și excluderea din organizație: neevaluabile aici
  G1-DIR  Brier condiționat față de flux (`ref_flux`) · netul propunerilor după cost (pb pe zi)
  G1-STI  Brier(activitate) față de R1 al știrilor (`ref_r2`)
  G1-EXE  Brier(avantaj) față de frecvența obișnuită a avantajului (numai rezultatele mature ÎNAINTE de ziua examinată)
          · netul afirmațiilor filtrate: neevaluabil aici (netul celor neexecutate nu e în gen_rezultate)
Fără viitor: o zi intră în examen numai cu rezultatele scrise până la `acum`. Influența asupra ordinelor: zero."""
from __future__ import annotations

import json
import time

import numpy as np
import pandas as pd

H = 3_600_000
ZI = 24 * H
VERSIUNE = "orgst-1"
STARI = ("propus", "in_coada", "activ_umbra", "in_evaluare", "calificat_simulare", "suspendat", "arhivat")
REGULI = {"versiune": VERSIUNE, "orizont": 3, "provenienta": "shadow_prospectiv", "zile_examen": 10, "zile_arhivare": 14,
          "fara_emisii_h": 48, "bootstrap": 2000, "alfa": 0.05, "seed": 7, "interval_ms": H, "locuri_implicit": 4,
          "max_descendenti_implicit": 2}

# condițiile criteriului preînregistrat în gen-1, pe familie: (cheie, tip, referința, descriere)
CONDITII = {
    "activitate": [("brier_vs_r1", "brier", "ref_r2", "Brier(activitate) < Brier(R1) pe h = 3"),
                   ("brier_vs_r2", "extern", None, "Brier < Brier(R2): R2 e în examenul U1 [LAB] (validare_urmeaza), nu în gen_emisii"),
                   ("excludere", "extern", None, "excluderea lui schimbă netul organizației (09 C): comparația prin excludere nu există încă")],
    "directie": [("brier_vs_flux", "brier", "ref_flux", "Brier condiționat < Brier(flux) pe h = 3"),
                 ("net_propuneri", "net", None, "netul propunerilor după cost > 0 (pb pe zi)")],
    "stire_noua": [("brier_vs_r1_stiri", "brier", "ref_r2", "Brier(activitate) < Brier(R1 al știrilor) pe aceleași piețe și ore")],
    "executie": [("brier_vs_frecventa", "brier_frecventa", None, "Brier(avantaj) < frecvența obișnuită a avantajului (rezultate mature anterioare zilei)"),
                 ("filtrare_net", "extern", None, "filtrarea după el îmbunătățește netul afirmațiilor: netul afirmațiilor neexecutate nu e în gen_rezultate")],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS organizatie_stari (cand_id TEXT PRIMARY KEY, stare TEXT, de_la INTEGER, motiv TEXT, dovada TEXT,
  versiune TEXT, verificat_la INTEGER);
CREATE TABLE IF NOT EXISTS organizatie_istoric (cand_id TEXT, la INTEGER, stare TEXT, din_stare TEXT, motiv TEXT, dovada TEXT,
  versiune TEXT, PRIMARY KEY (cand_id, la)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS organizatie_puls (cheie TEXT PRIMARY KEY, valoare TEXT, scris_la INTEGER);
"""


def _tabel(con, nume) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (nume,)).fetchone() is not None


def _reguli_gen() -> dict:
    try:
        from . import generatia
        return {"locuri": int(generatia.REGULI["locuri"]), "max_descendenti": int(generatia.REGULI["max_descendenti"]),
                "orizont": int(generatia.REGULI["orizont_principal"])}
    except Exception:                                            # noqa: BLE001
        return {"locuri": REGULI["locuri_implicit"], "max_descendenti": REGULI["max_descendenti_implicit"], "orizont": REGULI["orizont"]}


# ------------------------------------------------------------------------------------------------ examenul pe zile
def _bootstrap(zilnic: np.ndarray, seed: int, n: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(zilnic), size=(n, len(zilnic)))
    return zilnic[idx].mean(axis=1)


def _rezultate(con, cand_id: str, h: int, acum: int, prov: str | None = None) -> pd.DataFrame:
    """Rândurile mature, prospective, pe orizontul principal, cu rezultatul scris până la `acum` (fără viitor)."""
    return pd.read_sql(
        "SELECT g.ts_bara, g.p, g.ref_r2, g.ref_flux, g.actiune, r.y, r.net_pb, r.matur_la FROM gen_emisii g "
        "JOIN gen_rezultate r ON r.cand_id = g.cand_id AND r.cheie = g.cheie AND r.symbol = g.symbol AND r.h = g.h "
        "WHERE g.cand_id = ? AND g.h = ? AND g.provenienta = ? AND r.scris_la <= ?",
        con, params=(cand_id, int(h), prov or REGULI["provenienta"], int(acum)))


def _frecventa_anterioara(con, cand_id: str, h: int, zile: list, acum: int) -> dict:
    """Frecvența obișnuită a avantajului, știută la începutul fiecărei zile: rezultatele mature (orice proveniență) cu
    matur_la < începutul zilei. Fără viitor."""
    d = pd.read_sql("SELECT matur_la, y FROM gen_rezultate WHERE cand_id = ? AND h = ? AND y IS NOT NULL AND scris_la <= ? ORDER BY matur_la",
                    con, params=(cand_id, int(h), int(acum)))
    out = {}
    if d.empty:
        return out
    m = d["matur_la"].to_numpy()
    cy = np.cumsum(d["y"].to_numpy(float))
    for z in zile:
        k = int(np.searchsorted(m, int(z) * ZI, side="left"))
        if k >= 20:                                              # cel puțin 20 de rezultate anterioare, altfel ziua nu are reper
            out[int(z)] = float(cy[k - 1] / k)
    return out


def _zilnic(df: pd.DataFrame, tip: str, ref: str | None, frecv: dict | None) -> pd.Series:
    """Valoarea zilnică a unei condiții (pozitiv = candidatul e mai bun)."""
    if df.empty:
        return pd.Series(dtype=float)
    d = df.copy()
    d["zi"] = (d["ts_bara"] // ZI).astype(int)
    if tip == "brier":
        d = d[d["y"].notna() & d["p"].notna() & d[ref].notna()]
        if d.empty:
            return pd.Series(dtype=float)
        e = (d[ref] - d["y"]) ** 2 - (d["p"] - d["y"]) ** 2
        return e.groupby(d["zi"]).mean()
    if tip == "brier_frecventa":
        d = d[d["y"].notna() & d["p"].notna()]
        d = d[d["zi"].isin(list((frecv or {}).keys()))]
        if d.empty:
            return pd.Series(dtype=float)
        f = d["zi"].map(frecv).astype(float)
        e = (f - d["y"]) ** 2 - (d["p"] - d["y"]) ** 2
        return e.groupby(d["zi"]).mean()
    if tip == "net":
        d = d[d["actiune"].astype(str).str.startswith("propune") & d["net_pb"].notna()]
        if d.empty:
            return pd.Series(dtype=float)
        return d.groupby("zi")["net_pb"].sum()
    return pd.Series(dtype=float)


def examen(con, cand_id: str, familie: str, acum: int, prov: str | None = None) -> dict:
    """Condițiile criteriului preînregistrat, pe zile prospective; p unilateral din bootstrap pe zile (Holm se aplică
    în `evalueaza`, peste candidați)."""
    h = _reguli_gen()["orizont"]
    df = _rezultate(con, cand_id, h, acum, prov)
    zile = sorted(set((df["ts_bara"] // ZI).astype(int))) if not df.empty else []
    frecv = None
    out = {"orizont": h, "randuri_mature": int(len(df)), "zile": len(zile), "conditii": []}
    for cheie, tip, ref, desc in CONDITII.get(familie, []):
        c = {"cheie": cheie, "descriere": desc, "tip": tip}
        if tip == "extern":
            c.update({"stare": "neevaluabil", "zile": None})
            out["conditii"].append(c)
            continue
        if tip == "brier_frecventa" and frecv is None:
            frecv = _frecventa_anterioara(con, cand_id, h, zile, acum)
        z = _zilnic(df, tip, ref, frecv).sort_index()
        c["zile"] = int(len(z))
        if len(z) == 0:
            c["stare"] = "fara_date"
            out["conditii"].append(c)
            continue
        v = z.to_numpy(float)
        bs = _bootstrap(v, REGULI["seed"], REGULI["bootstrap"])
        c.update({"medie_zilnica": round(float(v.mean()), 6), "interval_95": [round(float(np.quantile(bs, .025)), 6), round(float(np.quantile(bs, .975)), 6)],
                  "p_unilateral": round(float((np.sum(bs <= 0) + 1) / (len(bs) + 1)), 4), "_bs": bs})
        if len(z) < REGULI["zile_examen"]:
            c["stare"] = "insuficient"
        elif v.mean() <= 0:
            c["stare"] = "pica"                                  # criteriul de respingere, punctual, cum e scris în gen-1
        else:
            c["stare"] = "de_confirmat"                          # se decide după Holm (trece / insuficient)
        out["conditii"].append(c)
    return out


# ------------------------------------------------------------------------------------------------ starea fiecărui candidat
def _istoric_suspendat_de_la(con, cand_id: str) -> int | None:
    if not _tabel(con, "organizatie_stari"):
        return None
    r = con.execute("SELECT stare, de_la FROM organizatie_stari WHERE cand_id = ?", (cand_id,)).fetchone()
    return int(r[1]) if r and r[0] == "suspendat" else None


def _stare_curenta(con, cand_id: str) -> str | None:
    if not _tabel(con, "organizatie_stari"):
        return None
    r = con.execute("SELECT stare FROM organizatie_stari WHERE cand_id = ?", (cand_id,)).fetchone()
    return r[0] if r else None


def evalueaza(con, acum: int, prov: str | None = None) -> list:
    """Starea fiecărui candidat al generației, calculată numai din registre (numai citire). `prov` = 'replay' dă PROBA pe
    reluare (aceleași reguli pe emiterile din reluare): numai pentru verificarea mecanismului, nu e dovadă și nu se scrie."""
    if not _tabel(con, "gen_candidati"):
        return []
    rg = _reguli_gen()
    cand = pd.read_sql("SELECT c.cand_id, c.familie, c.parinte, c.stare AS stare_gen, c.motiv, c.creat_la, l.loc "
                       "FROM gen_candidati c LEFT JOIN gen_locuri l ON l.cand_id = c.cand_id ORDER BY c.creat_la, c.cand_id", con)
    ocupate = int(cand["loc"].notna().sum())
    par_activi = cand[cand["loc"].notna()].groupby("parinte").size().to_dict()
    ult_ev = con.execute("SELECT MAX(emis_la) FROM uf_evenimente").fetchone()[0] if _tabel(con, "uf_evenimente") else None
    rez = []
    for x in cand.itertuples(index=False):
        r = {"cand_id": x.cand_id, "familie": x.familie, "parinte": x.parinte, "stare_gen": x.stare_gen,
             "loc": None if pd.isna(x.loc) else int(x.loc)}
        precedenta = _stare_curenta(con, x.cand_id) if prov is None else None
        if precedenta == "arhivat":
            r.update({"stare": "arhivat", "motiv": "arhivat anterior (stare terminală); rezultatele rămân în gen_*", "examen": None})
            rez.append(r)
            continue
        if r["loc"] is None:
            ex = None
            if x.stare_gen == "indisponibil":
                st, mot = "in_coada", f"așteaptă serviciul de care depinde: {str(x.motiv or 'nevalidat')[:200]}"
            elif x.stare_gen != "propus":
                st, mot = "in_coada", f"fără loc acordat de planificator (starea în gen-1: {x.stare_gen})"
            elif ocupate >= rg["locuri"]:
                st, mot = "in_coada", f"locurile planificatorului sunt ocupate ({ocupate}/{rg['locuri']})"
            elif par_activi.get(x.parinte, 0) >= rg["max_descendenti"]:
                st, mot = "in_coada", f"părintele „{x.parinte}” are deja {par_activi.get(x.parinte, 0)} descendenți activi (maximum {rg['max_descendenti']})"
            else:
                st, mot = "propus", "loc liber și cotă pe părinte: planificatorul îl ia la pasul următor"
        else:
            ex = examen(con, x.cand_id, x.familie, acum, prov)
            ult = con.execute("SELECT MAX(emis_la) FROM gen_emisii WHERE cand_id = ?", (x.cand_id,)).fetchone()[0]   # și rândurile h = 0 (eveniment procesat, nimic de emis)
            fara = (x.familie != "stire_noua" and ult_ev is not None and (ult is None or int(ult_ev) - int(ult) > REGULI["fara_emisii_h"] * H))
            if fara:
                st, mot = "suspendat", f"are loc, dar nu emite de peste {REGULI['fara_emisii_h']} h deși există evenimente noi"
            elif ex["randuri_mature"] == 0:
                st, mot = "activ_umbra", f"emite în umbră; niciun rezultat matur prospectiv pe h = {ex['orizont']} încă"
            else:
                st, mot = "in_evaluare", None                    # se decide după Holm, mai jos
        r.update({"stare": st, "motiv": mot, "examen": ex})
        rez.append(r)
    # Holm peste candidații examinați (condițiile măsurabile, cu ≥ zile_examen zile)
    teste = [(i, j, c["p_unilateral"]) for i, r in enumerate(rez) if r.get("examen") for j, c in enumerate(r["examen"]["conditii"])
             if c.get("stare") in ("de_confirmat", "pica")]
    m = len(teste)
    for k, (i, j, p) in enumerate(sorted(teste, key=lambda t: t[2])):
        c = rez[i]["examen"]["conditii"][j]
        prag = REGULI["alfa"] / (m - k)
        c["alfa_holm"] = round(prag, 5)
        if c["stare"] == "de_confirmat":
            c["limita_inferioara_holm"] = round(float(np.quantile(c["_bs"], prag)), 6)
            c["stare"] = "trece" if c["limita_inferioara_holm"] > 0 else "insuficient"
    for r in rez:
        ex = r.get("examen")
        if ex:
            for c in ex["conditii"]:
                c.pop("_bs", None)
        if r["stare"] != "in_evaluare":
            continue
        st_c = [c["stare"] for c in ex["conditii"]]
        if "pica" in st_c:
            nume = [c["cheie"] for c in ex["conditii"] if c["stare"] == "pica"]
            r["stare"], r["motiv"] = "suspendat", f"criteriul de respingere atins pe ≥ {REGULI['zile_examen']} zile prospective: {', '.join(nume)}"
        elif st_c and all(s == "trece" for s in st_c):
            r["stare"], r["motiv"] = "calificat_simulare", (f"toate condițiile trec pe {ex['zile']} zile prospective (bootstrap pe zile, Holm); "
                                                             "calificarea nu dă influență: ponderea o acordă numai company/influenta.py")
        else:
            lipsa = [c["cheie"] for c in ex["conditii"] if c["stare"] in ("neevaluabil", "fara_date")]
            zile = ex["zile"]
            r["motiv"] = (f"{zile}/{REGULI['zile_examen']} zile prospective cu rezultate mature pe h = {ex['orizont']}"
                          + (f"; neevaluabile aici: {', '.join(lipsa)}" if lipsa else "")
                          + ("" if st_c else f"; criteriul familiei „{r['familie']}” nu e tradus în măsurători ({VERSIUNE})"))
            if zile < REGULI["zile_examen"]:
                r["examen_cel_mai_devreme"] = int((int(acum) // ZI + (REGULI["zile_examen"] - zile)) * ZI)
    # arhivarea: suspendat continuu ≥ zile_arhivare
    for r in rez:
        if r["stare"] == "suspendat":
            de_la = _istoric_suspendat_de_la(con, r["cand_id"]) if prov is None else None
            if de_la is not None and int(acum) - de_la >= REGULI["zile_arhivare"] * ZI:
                r["stare"], r["motiv"] = "arhivat", (f"suspendat {REGULI['zile_arhivare']} zile fără revenire; rezultatele rămân în gen_*, "
                                                     "decizia revine la reper (părintele)")
    return rez


def _dovada(r: dict) -> str:
    ex = r.get("examen") or {}
    return json.dumps({"stare_gen": r.get("stare_gen"), "loc": r.get("loc"), "zile": ex.get("zile"), "randuri_mature": ex.get("randuri_mature"),
                       "conditii": [{k: c.get(k) for k in ("cheie", "stare", "zile", "medie_zilnica", "interval_95", "p_unilateral",
                                                           "alfa_holm", "limita_inferioara_holm")} for c in ex.get("conditii", [])]},
                      ensure_ascii=False, default=str)


def pas(con, acum: int, emis: int, fortat: bool = False) -> dict:
    """O dată pe oră (din coordinator.pas): starea curentă în `organizatie_stari`, schimbările în `organizatie_istoric`
    (append-only; aceeași stare nu se rescrie, deci repornirea nu creează dubluri), fotografia în `organizatie_puls`."""
    if not _tabel(con, "gen_candidati"):
        return {"versiune": VERSIUNE, "sarit": "generația nu există încă"}
    con.executescript(SCHEMA)
    r0 = con.execute("SELECT scris_la FROM organizatie_puls WHERE cheie = 'puls'").fetchone()
    if r0 and not fortat and int(emis) - int(r0[0]) < REGULI["interval_ms"]:
        return {"versiune": VERSIUNE, "sarit": "pas recent"}
    t0 = time.time()
    rez = evalueaza(con, int(max(acum, emis)))                   # rezultatele deja scrise (ceasul emiterii), nimic din viitor
    schimbari = 0
    for r in rez:
        vechi = con.execute("SELECT stare FROM organizatie_stari WHERE cand_id = ?", (r["cand_id"],)).fetchone()
        dov = _dovada(r)
        if vechi is None or vechi[0] != r["stare"]:
            con.execute("INSERT OR IGNORE INTO organizatie_istoric VALUES (?,?,?,?,?,?,?)",
                        (r["cand_id"], int(emis), r["stare"], vechi[0] if vechi else None, r["motiv"], dov, VERSIUNE))
            con.execute("INSERT OR REPLACE INTO organizatie_stari VALUES (?,?,?,?,?,?,?)",
                        (r["cand_id"], r["stare"], int(emis), r["motiv"], dov, VERSIUNE, int(emis)))
            schimbari += 1
        else:
            con.execute("UPDATE organizatie_stari SET motiv = ?, dovada = ?, verificat_la = ? WHERE cand_id = ?",
                        (r["motiv"], dov, int(emis), r["cand_id"]))
    pe_stare = {s: sum(1 for r in rez if r["stare"] == s) for s in STARI}
    puls = {"versiune": VERSIUNE, "scris_la": int(emis), "candidati": len(rez), "pe_stare": pe_stare, "schimbari": schimbari,
            "durata_ms": int((time.time() - t0) * 1000)}
    con.execute("INSERT OR REPLACE INTO organizatie_puls VALUES ('puls', ?, ?)", (json.dumps(puls), int(emis)))
    con.commit()
    return puls


# ------------------------------------------------------------------------------------------------ citirea (panou / API)
def stare(con, acum: int | None = None, reluare: bool = False) -> dict:
    """Pentru API: starea calculată acum (numai citire), starea scrisă la ultimul pas și istoricul schimbărilor.
    `reluare=True`: proba aceluiași examen pe emiterile din reluare (nu e dovadă; nu se scrie nimic)."""
    acum = int(acum if acum is not None else time.time() * 1000)
    rez = evalueaza(con, acum, "replay" if reluare else None)
    for r in rez:
        if r.get("examen_cel_mai_devreme"):
            r["examen_cel_mai_devreme_utc"] = pd.Timestamp(r["examen_cel_mai_devreme"], unit="ms").strftime("%Y-%m-%d")
    ist = []
    if _tabel(con, "organizatie_istoric"):
        ist = [{"cand_id": a, "la": b, "stare": c, "din_stare": d, "motiv": e} for a, b, c, d, e in con.execute(
            "SELECT cand_id, la, stare, din_stare, motiv FROM organizatie_istoric ORDER BY la DESC, cand_id LIMIT 200")]
    puls = None
    if _tabel(con, "organizatie_puls"):
        p = con.execute("SELECT valoare FROM organizatie_puls WHERE cheie = 'puls'").fetchone()
        puls = json.loads(p[0]) if p else None
    return {"versiune": VERSIUNE, "as_of": acum, "proba_pe_reluare": bool(reluare), "stari_definite": list(STARI), "reguli": REGULI,
            "pe_stare": {s: sum(1 for r in rez if r["stare"] == s) for s in STARI}, "candidati": rez, "istoric": ist, "ultimul_pas": puls,
            "nota": ("Calificarea pentru simulare nu dă influență: ponderea în politica simulată o acordă numai company/influenta.py; "
                     "influența asupra ordinelor și a contului real = zero. Examen numai pe emiteri prospective, pe blocuri de zile; "
                     "reluarea nu e dovadă.")}


def stare_db(db, reluare: bool = False) -> dict:
    from .urmeaza import _ro
    con = _ro(db)
    try:
        return stare(con, reluare=reluare)
    finally:
        con.close()
