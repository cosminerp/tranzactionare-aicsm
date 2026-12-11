"""[CONT] P2b (c) — stopul zilnic și cel total al contului virtual al FIRMEI (company/positions.py, `pm_*`) la CRO-ul lui.

Până acum CRO-ul contului firmei avea doar plafoanele (poziție 10%, brut 100%) și starea necunoscută; pierderea zilei și
cea totală nu puteau opri nimic. Aici, la fiecare decizie, din ce știe contul ÎNAINTEA deciziei (fără viitor):
  - capitalul de acum = marcajul la cotațiile barei (`marcheaza(..., scrie=False)`, deja calculat de `decide`);
  - capitalul de la începutul zilei UTC = ultimul marcaj scris ÎNAINTE de 00:00 UTC (altfel capitalul inițial);
  - vârful = max(capitalul inițial, toate marcajele scrise înainte, capitalul de acum).
Pierderea zilei = acum / început − 1; pierderea totală = acum / vârf − 1 (ca la CRO-ul companiei, `risk_control.stare_cont`).
Limitele sunt cele ale CRO-ului companiei: certificate (3% / 10%) sau ale proprietarului, dacă sunt MAI STRICTE
(`risk_control.citeste_limite` + `limite_efective`); valorile relaxate de pe demo (100%) nu le slăbesc.
Stop atins = nicio CREȘTERE de expunere (ca la starea necunoscută); reducerile și ieșirile la termen trec. Nu închide forțat
nimic, nu schimbă plafoanele, setările sau capitalul. Starea intră în rezumatul deciziei (`pm_decizii.rezumat`, cheia
`stop_cont`), deci orice verdict se poate reconstitui din rândul lui."""
from __future__ import annotations

ZI_MS = 86_400_000
MOTIV = "stopul contului firmei e atins"


def limite(limite_proprietar: dict | None = None, citeste: bool = True, con=None) -> dict:
    """Stopurile efective + sursa lor. `limite_proprietar` dat = se folosește ca atare (teste, reluări); altfel se citesc
    din setari.json prin `risk_control.citeste_limite` (DOAR cele două stopuri; fără seif, fără chei)."""
    from .company import risk_control as rc
    meta = {}
    if limite_proprietar is None and citeste:
        try:
            limite_proprietar, meta = rc.citeste_limite(con)
        except Exception as e:     # noqa: BLE001
            limite_proprietar, meta = {}, {"sursa_citire": "certificate (eroare la citire)", "eroare": repr(e)[:200]}
    lim = rc.limite_efective(limite_proprietar)
    surse = {k: ("proprietar" if lim[k] < rc.LIMITE[k] else "certificat") for k in lim}
    return {**lim, "surse": surse, "versiune": rc.versiune_limite(lim), "sursa_citire": meta.get("sursa_citire", "dat la apel")}


def stare(con, cont: str, ts: int, capital_acum, capital_initial: float = 10_000.0, lim: dict | None = None) -> dict:
    """Ce știe CRO-ul contului `cont` la decizia `ts`. `capital_acum` None (marcaj necunoscut) = stop necunoscut: decizia
    e deja blocată la creșteri de starea necunoscută, aici nu se inventează o pierdere."""
    ts = int(ts)
    lim = lim or limite()
    zi0 = ts // ZI_MS * ZI_MS
    r = con.execute("SELECT capital FROM pm_marcaje WHERE cont = ? AND ts < ? AND capital IS NOT NULL ORDER BY ts DESC LIMIT 1",
                    (cont, zi0)).fetchone()
    eq0 = float(r[0]) if r else float(capital_initial)
    v = con.execute("SELECT MAX(capital) FROM pm_marcaje WHERE cont = ? AND ts < ? AND capital IS NOT NULL", (cont, ts)).fetchone()[0]
    varf = max(float(capital_initial), float(v) if v is not None else float(capital_initial))
    out = {"ts": ts, "inceput_zi": eq0, "stop_zilnic_pct": lim["stop_zilnic_pct"], "stop_total_pct": lim["stop_total_pct"],
           "versiune_limite": lim.get("versiune"), "surse": lim.get("surse"), "sursa_citire": lim.get("sursa_citire")}
    if capital_acum is None:
        return {**out, "capital": None, "varf": varf, "pierdere_zi_pct": None, "pierdere_totala_pct": None,
                "stop_zi": False, "stop_total": False, "atins": False, "cunoscut": False}
    c = float(capital_acum)
    varf = max(varf, c)
    pz = (c / eq0 - 1.0) * 100 if eq0 > 0 else 0.0
    pt = (c / varf - 1.0) * 100 if varf > 0 else 0.0
    sz, st = pz <= -lim["stop_zilnic_pct"], pt <= -lim["stop_total_pct"]
    return {**out, "capital": c, "varf": varf, "pierdere_zi_pct": pz, "pierdere_totala_pct": pt,
            "stop_zi": bool(sz), "stop_total": bool(st), "atins": bool(sz or st), "cunoscut": True}


def motiv(s: dict) -> str:
    return (f"{MOTIV}: ziua {s['pierdere_zi_pct']:+.2f}% (limita -{s['stop_zilnic_pct']:g}%), total "
            f"{s['pierdere_totala_pct']:+.2f}% (limita -{s['stop_total_pct']:g}%): nicio creștere de expunere; reducerile trec")


def sumar_cont(con, cont: str) -> dict:
    """Pentru `positions.sumar`: starea stopului la ultima decizie și de câte ori a blocat o creștere."""
    import json
    r = con.execute("SELECT rezumat FROM pm_decizii WHERE cont = ? ORDER BY ts DESC LIMIT 1", (cont,)).fetchone()
    ultima = None
    if r:
        try:
            ultima = json.loads(r[0]).get("stop_cont")
        except Exception:          # noqa: BLE001
            ultima = None
    blocate = con.execute("SELECT COUNT(*) FROM pm_tinte t JOIN pm_decizii d ON d.decizie_id = t.decizie_id "
                          "WHERE d.cont = ? AND t.verdict = 'blocat' AND t.motiv LIKE ?", (cont, MOTIV + "%")).fetchone()[0]
    return {"ultima": ultima, "tinte_blocate_de_stop": int(blocate)}
