"""ASTRA 02 secț. 7 — cum îi predă Astra fiecărui birou: instrucțiunea profesorului, contractul lecției, catalogul local și prima lecție.

O lecție e DATE: un contract validat față de catalogul local (birouri, elevi, trăsături, operatori, parametri cu limite, criterii
de succes și de infirmare, expirare). Nu se execută nimic din ea (nici Python, nici SQL, shell, formule libere sau configurație).
Ce iese din catalog rămâne „propunere pentru revizuire”, neaplicată. Verdictul profesorului rămâne ipoteză până îl confirmă
rezultatele de piață mature pe cazuri ulterioare. Lecțiile infirmate se păstrează. Nimic nu trece automat în modelul campion.

Prima lecție (biroul Știri): numărul brut de articole față de numărul de surse originale independente. Cinci articole din același
comunicat sunt O sursă; două surse autentice cu titlu identic rămân DOUĂ (titlul singur nu dovedește copierea); fără proveniență:
necunoscută (nu se ghicește). În aplicație câmpul „originalul” lipsește din colectorul de știri → pe istoric rămâne necunoscut;
colectarea prospectivă se pregătește aici (amprenta fiecărei știri, numai citire din stiri.db).
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import datetime, timezone

PROFESOR_VERSIUNE = "astra-profesor-1"
PROFESOR = ("Ești profesorul agenților locali. Identifică o singură eroare repetabilă cu impact economic. Explică mecanismul posibil, "
            "proba care îl susține și contraexemplul cel mai serios. Propune o schimbare măsurabilă la un singur birou. Precizează ce "
            "informație exista înaintea intrării, cum testăm schimbarea și ce rezultat ar infirma-o. Dacă datele sunt insuficiente, cere "
            "observația lipsă. Nu transforma o pierdere izolată într-o regulă.")
CONTRACT_VERSIUNE = "lectie-1"

BIROURI = ("trend", "revenire", "relatii", "stiri", "maestri", "ml", "kronos", "istoric", "executie")
# trăsăturile și operatorii pe care un elev local îi poate folosi; parametrii au limite fixe
TRASATURI = {
    "stiri_surse_independente": "numărul de surse originale independente din ultima oră (în locul numărului brut de articole)",
    "stiri_proveninta_necunoscuta": "câte articole nu au proveniență verificabilă",
    "ajustare_btc": "randamentul pieței minus partea explicată de BTC (beta pe 60 de minute)",
    "cost_estimat": "costul dus-întors estimat (2×comision + 2×alunecare + spread)",
}
OPERATORI = {
    "inlocuieste_trasatura": {"parametri": {}},
    "prag_minim_net": {"parametri": {"prag_pb": (0.0, 40.0)}},
    "ajustare_btc_pornita": {"parametri": {"pornita": (0, 1)}},
}
METRICI = ("net_usd_pe_tranzactie", "rata_castig", "net_usd_total")


def _ora(s):
    if not isinstance(s, str): return None
    try:
        d = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d.astimezone(timezone.utc).timestamp() if d.tzinfo else None


def valideaza_contract(x: dict, cazuri_existente: set, elevi: set, acum: float) -> dict:
    """{aplicabila, propunere, erori}. Aplicabilă = totul din catalog, cazurile există, parametrii în limite, neexpirată."""
    erori, prop = [], []
    cerute = ("lesson_id", "birou", "agent_tinta", "ipoteza", "cazuri_pro", "cazuri_contra", "feature_id", "operator_id", "parametri",
              "criteriu_succes", "criteriu_infirmare", "versiune", "expirare")
    if not isinstance(x, dict) or set(x) != set(cerute): return {"aplicabila": False, "propunere": False, "erori": ["structură greșită"]}
    if not re.fullmatch(r"L[0-9A-Za-z_\-]{3,40}", str(x["lesson_id"])): erori.append("lesson_id invalid")
    if x["birou"] not in BIROURI: erori.append("birou necunoscut")
    if x["agent_tinta"] not in elevi: erori.append("elev necunoscut")
    if not isinstance(x["ipoteza"], str) or not 10 <= len(x["ipoteza"]) <= 600: erori.append("ipoteză lipsă sau prea lungă")
    for k in ("cazuri_pro", "cazuri_contra"):
        v = x[k]
        if not isinstance(v, list) or any(c not in cazuri_existente for c in v): erori.append(f"{k}: cazuri inexistente")
    if not x["cazuri_contra"]: erori.append("lipsește contraexemplul")
    if len(x["cazuri_pro"]) < 2: erori.append("o pierdere izolată nu devine regulă (cel puțin 2 cazuri pro)")
    if x["feature_id"] is not None and x["feature_id"] not in TRASATURI: prop.append(f"trăsătură în afara catalogului: {x['feature_id']}")
    if x["operator_id"] not in OPERATORI: prop.append(f"operator în afara catalogului: {x['operator_id']}")
    else:
        lim = OPERATORI[x["operator_id"]]["parametri"]
        p = x["parametri"] if isinstance(x["parametri"], dict) else None
        if p is None or set(p) - set(lim): erori.append("parametri nepermiși")
        else:
            for k, (a, b) in lim.items():
                if k in p and not (isinstance(p[k], (int, float)) and a <= p[k] <= b): erori.append(f"{k} în afara limitelor [{a}, {b}]")
    for k in ("criteriu_succes", "criteriu_infirmare"):
        c = x[k]
        if not isinstance(c, dict) or set(c) != {"metrica", "comparatie", "prag", "cazuri_minime"} or c.get("metrica") not in METRICI \
           or c.get("comparatie") not in (">", "<") or not isinstance(c.get("prag"), (int, float)) or not isinstance(c.get("cazuri_minime"), int) \
           or not 20 <= c["cazuri_minime"] <= 5000:
            erori.append(f"{k} nemăsurabil")
    t = _ora(x["expirare"])
    if t is None or t <= acum: erori.append("expirată sau fără expirare")
    for v in json.dumps(x, ensure_ascii=False).lower().split('"'):
        if re.search(r"\b(import|exec|eval|select |insert |delete |drop |os\.|subprocess|powershell)\b", v): erori.append("conține cod: refuzat"); break
    return {"aplicabila": not erori and not prop, "propunere": bool(prop) and not erori, "erori": erori + prop}


def salveaza(con, x: dict, sursa: str, acum: float, verdict: dict) -> bool:
    n = con.execute("INSERT OR IGNORE INTO lectie VALUES (?,?,?,?,?)", (x["lesson_id"], x["birou"], acum, sursa,
                    json.dumps({"contract": x, "verdict_validare": verdict, "profesor": PROFESOR_VERSIUNE}, ensure_ascii=False))).rowcount
    if n: stare(con, x["lesson_id"], "propusă" if not verdict["aplicabila"] else "validată", acum, "; ".join(verdict["erori"]) or None)
    return bool(n)


def stare(con, lesson_id: str, st: str, acum: float, motiv=None) -> None:
    """Istoricul stărilor unei lecții (numai adăugare): validată → aplicată la elev → confirmată / infirmată / expirată."""
    con.execute("INSERT OR IGNORE INTO lectie_stare VALUES (?,?,?,?)", (lesson_id, acum, st, motiv))


# ---- proveniența știrilor ---------------------------------------------------------------------------------------------------
def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def amprenta(text: str, k: int = 5) -> set:
    w = _norm(text).split()
    return {" ".join(w[i:i + k]) for i in range(max(1, len(w) - k + 1))} if w else set()


def _jaccard(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def surse_independente(articole: list[dict], prag: float = 0.8) -> dict:
    """articole: {id, sursa (publicația), titlu, text?, original? (ID-ul comunicatului / URL canonic)}.
    Același `original` → aceeași sursă; fără `original`, același text (amprentă ≥ 0,8) → aceeași sursă; titlul identic SINGUR nu unește.
    Fără `original` și fără text: proveniență necunoscută (numărată separat, nu unită, nu ghicită)."""
    grupuri, necunoscute = [], []
    for a in articole:
        org = a.get("original"); fp = amprenta(a.get("text") or "")
        if not org and not fp:
            necunoscute.append(a.get("id")); continue
        for g in grupuri:
            if (org and org in g["original"]) or (fp and any(_jaccard(fp, f) >= prag for f in g["amprente"])):
                g["articole"].append(a.get("id")); g["publicatii"].add(a.get("sursa"))
                if org: g["original"].add(org)
                if fp: g["amprente"].append(fp)
                break
        else:
            grupuri.append({"articole": [a.get("id")], "publicatii": {a.get("sursa")}, "original": {org} if org else set(), "amprente": [fp] if fp else []})
    return {"brut": len(articole), "independente": len(grupuri), "necunoscute": len(necunoscute),
            "grupuri": [{"articole": g["articole"], "publicatii": sorted(x for x in g["publicatii"] if x)} for g in grupuri],
            "articole_necunoscute": necunoscute}


def exemple_sintetice() -> dict:
    """Cele două cazuri cerute: 5 articole din același comunicat (5 publicații) și două surse autentice cu titlu identic."""
    com = "Compania X anunță listarea tokenului Y pe trei burse noi începând de luni, cu lichiditate asigurată de doi formatori de piață."
    cinci = [{"id": f"a{i}", "sursa": f"pub{i}", "titlu": "X listează Y", "text": com + (" Sursa: comunicat." if i % 2 else ""), "original": None} for i in range(5)]
    doua = [{"id": "b1", "sursa": "Reuters", "titlu": "BTC scade sub 90.000 USD", "text": "Vânzări mari pe bursele americane după datele de inflație; analiștii văd presiune pe termen scurt.", "original": "reuters:1"},
            {"id": "b2", "sursa": "Bloomberg", "titlu": "BTC scade sub 90.000 USD", "text": "Lichidări de poziții cu levier pe bursele asiatice au accelerat căderea în ultima oră.", "original": "bloomberg:7"}]
    fara = [{"id": "c1", "sursa": None, "titlu": "zvon", "text": None, "original": None}]
    return {"comunicat": surse_independente(cinci), "titlu_identic": surse_independente(doua), "fara_proveninta": surse_independente(fara)}


def lectie_stiri(elev_tinta: str, cazuri_pro: list, cazuri_contra: list, acum: float, expira_ore: int = 72) -> dict:
    """Contractul primei lecții, scris local după instrucțiunea profesorului (până la aprobarea apelurilor nu se întreabă Astra)."""
    exp = datetime.fromtimestamp(acum + expira_ore * 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    h = hashlib.sha256(f"stiri|{elev_tinta}|{sorted(cazuri_pro)}|{sorted(cazuri_contra)}".encode()).hexdigest()[:10]
    return {"lesson_id": f"L-stiri-{h}", "birou": "stiri", "agent_tinta": elev_tinta,
            "ipoteza": "Numărul brut de articole supraestimează vestea când mai multe publicații copiază același comunicat; numărul de surse "
                       "originale independente ar trebui să prezică mai bine mișcarea, la ajustarea BTC ținută constantă.",
            "cazuri_pro": list(cazuri_pro), "cazuri_contra": list(cazuri_contra), "feature_id": "stiri_surse_independente",
            "operator_id": "inlocuieste_trasatura", "parametri": {},
            "criteriu_succes": {"metrica": "net_usd_pe_tranzactie", "comparatie": ">", "prag": 0.0, "cazuri_minime": 100},
            "criteriu_infirmare": {"metrica": "net_usd_pe_tranzactie", "comparatie": "<", "prag": 0.0, "cazuri_minime": 100},
            "versiune": CONTRACT_VERSIUNE, "expirare": exp}


def amprente_stiri(stiri_db, de_la: int, pana_la: int) -> list[dict]:
    """Colectarea prospectivă (numai citire din stiri.db): pentru fiecare știre, publicația, titlul, amprenta titlului și dacă
    există câmpul „original”. Colectorul nu are corpul articolului și nici originalul → proveniența rămâne necunoscută pe istoric."""
    import sqlite3
    from pathlib import Path
    f = Path(stiri_db)
    if not f.exists(): return []
    c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        rr = c.execute("SELECT id, MAX(versiune), sursa, titlu, entitati, disponibil FROM stire WHERE disponibil BETWEEN ? AND ? GROUP BY id", (de_la, pana_la)).fetchall()
    finally:
        c.close()
    return [{"id": i, "sursa": s, "titlu": t, "entitati": e, "disponibil": d, "original": None, "text": None,
             "amprenta_titlu": hashlib.sha1(_norm(t or "").encode()).hexdigest()[:12]} for i, _v, s, t, e, d in rr]
