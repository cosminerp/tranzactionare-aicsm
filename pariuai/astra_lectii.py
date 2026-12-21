"""ASTRA 02 secț. 7 — cum îi predă Astra fiecărui birou: instrucțiunea profesorului, contractul lecției, catalogul local și prima lecție.

O lecție e DATE: un contract validat față de catalogul local (birouri, elevi, trăsături, operatori, parametri cu limite, criterii
de succes și de infirmare, expirare). Nu se execută nimic din ea (nici Python, nici SQL, shell, formule libere sau configurație).
Ce iese din catalog rămâne „propunere pentru revizuire”, neaplicată. Verdictul profesorului rămâne ipoteză până îl confirmă
rezultatele de piață mature pe cazuri ulterioare. Lecțiile infirmate se păstrează. Nimic nu trece automat în modelul campion.

Prima lecție (biroul Știri): numărul brut de articole față de numărul de surse originale independente. Cinci articole din același
comunicat sunt O sursă; două surse autentice cu titlu identic rămân DOUĂ (titlul singur nu dovedește copierea); fără proveniență:
necunoscută (nu se ghicește). Colectorul păstrează adresa articolului (memorie.db/news.url) și rezumatul fluxului
(stiri_vazute.rezumat), dar stiri.db nu le copiază: Astra le citește de acolo, numai citire, fără să atingă colectorul.
„Originalul” = ID-ul comunicatului / anunțului când adresa îl conține; aceeași adresă = același articol (numărat o dată);
textul rezumatului (≥ 8 cuvinte) unește preluările aceluiași text. Fără original și fără text: necunoscută.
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
    # aceeași adresă canonică = același articol primit pe mai multe fluxuri (Yahoo + Bing ...): se numără o dată
    unic, dupa_url = [], {}
    for a in articole:
        u = a.get("url")
        if u and u in dupa_url:
            x = dupa_url[u]; x["_ids"].append(a.get("id"))
            x["original"] = x.get("original") or a.get("original"); x["text"] = x.get("text") or a.get("text")
            continue
        x = {**a, "_ids": [a.get("id")]}; unic.append(x)
        if u: dupa_url[u] = x
    grupuri, necunoscute = [], []
    for a in unic:
        org = a.get("original"); fp = amprenta(a.get("text") or "")
        if not org and not fp:
            necunoscute.extend(a["_ids"]); continue
        for g in grupuri:
            if (org and org in g["original"]) or (fp and any(_jaccard(fp, f) >= prag for f in g["amprente"])):
                g["articole"].extend(a["_ids"]); g["publicatii"].add(a.get("sursa"))
                if org: g["original"].add(org)
                if fp: g["amprente"].append(fp)
                break
        else:
            grupuri.append({"articole": list(a["_ids"]), "publicatii": {a.get("sursa")}, "original": {org} if org else set(), "amprente": [fp] if fp else []})
    return {"brut": len(articole), "articole_unice": len(unic), "independente": len(grupuri), "necunoscute": len(necunoscute),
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


# „originalul”: colectorul păstrează adresa articolului în memorie.db/news.url (din flux, la recepție) și rezumatul fluxului în
# stiri_vazute.rezumat; stiri.db (M26) nu le copiază. Astra le citește de acolo, numai citire, fără să atingă colectorul.
_PARAM_URMARIRE = re.compile(r"^(utm_|\.tsrc$|tsrc$|guccounter$|guce_|ncid$|cmpid$|ref$|src$|fbclid$|gclid$|mc_cid$|mc_eid$)")
# comunicatul / anunțul original, recunoscut din adresă: același ID = aceeași sursă, oricâte publicații l-au preluat
_ORIGINALE = (
    ("prnewswire", re.compile(r"prnewswire\.com/news-releases/.*-(\d{6,})\.html")),
    ("globenewswire", re.compile(r"globenewswire\.com/(?:[a-z\-]+/)?news-release/\d{4}/\d{2}/\d{2}/(\d{5,})")),
    ("businesswire", re.compile(r"businesswire\.com/news/home/(\d{8,})")),
    ("accesswire", re.compile(r"access(?:news)?wire\.com/(?:newsroom/[^/]+/)?(\d{5,})")),
    ("bitget", re.compile(r"bitget\.com/(?:[a-z\-]+/)?support/articles/(\d{6,})")),
    ("binance", re.compile(r"binance\.com/(?:[a-z\-]+/)?support/announcement/(?:[^/?#]*-)?([0-9a-f]{12,})")),
    ("kraken", re.compile(r"(?:blog|status)\.kraken\.com/(?:[^?#]*/)?([a-z0-9\-]{8,})/?$")),
)


def url_canonic(u: str | None) -> str | None:
    """Adresa fără schemă, „www.”, fragment și parametri de urmărire, fără „/” final. None dacă nu e o adresă http(s)."""
    from urllib.parse import parse_qsl, urlencode, urlsplit
    if not u or not isinstance(u, str): return None
    try:
        x = urlsplit(u.strip())
    except ValueError:
        return None
    if x.scheme not in ("http", "https") or not x.netloc: return None
    gazda = x.netloc.lower()
    gazda = gazda[4:] if gazda.startswith("www.") else gazda
    q = urlencode([(k, v) for k, v in parse_qsl(x.query, keep_blank_values=True) if not _PARAM_URMARIRE.match(k.lower())])
    return gazda + (x.path.rstrip("/") or "") + ("?" + q if q else "")


def original_din_url(u: str | None) -> str | None:
    """ID-ul comunicatului sau al anunțului, numai când adresa îl conține (agenții de comunicate, anunțurile burselor). Altfel None."""
    c = url_canonic(u)
    if not c: return None
    for nume, rx in _ORIGINALE:
        m = rx.search(c)
        if m: return f"{nume}:{m.group(1)}"
    return None


def amprente_stiri(stiri_db, de_la: int, pana_la: int, memorie_db=None) -> list[dict]:
    """Colectarea pentru proveniență (numai citire): știrile disponibile în (de_la, pana_la] — SECUNDE UTC; stiri.db ține ms —
    cu publicația, titlul, adresa canonică (memorie.db/news.url), originalul recunoscut din adresă (comunicat / anunț) și
    textul rezumatului din flux (stiri_vazute.rezumat), dacă există. Ce lipsește rămâne None (nu se ghicește)."""
    import sqlite3
    from pathlib import Path
    f = Path(stiri_db)
    if not f.exists(): return []
    c = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        rr = c.execute("SELECT id, MAX(versiune), sursa, titlu, entitati, disponibil FROM stire WHERE disponibil > ? AND disponibil <= ? GROUP BY id",
                       (int(de_la) * 1000, int(pana_la) * 1000)).fetchall()
    finally:
        c.close()
    url, rez = {}, {}
    m = Path(memorie_db) if memorie_db else f.parent.parent / "memorie.db"
    ids = [r[0] for r in rr]
    if ids and m.exists():
        cm = sqlite3.connect(f"file:{m.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            for k in range(0, len(ids), 400):
                parte = ids[k:k + 400]; ph = ",".join("?" * len(parte))
                url.update(cm.execute(f"SELECT id, url FROM news WHERE id IN ({ph})", parte).fetchall())
                try:
                    rez.update(cm.execute(f"SELECT id, rezumat FROM stiri_vazute WHERE id IN ({ph}) AND rezumat IS NOT NULL", parte).fetchall())
                except sqlite3.Error:
                    pass                                            # stiri_vazute fără rezumat: textul rămâne None
        finally:
            cm.close()
    out = []
    for i, _v, s, t, e, d in rr:
        tx = (rez.get(i) or "").strip()
        tx = tx if len(_norm(tx).split()) >= 8 else None            # sub 8 cuvinte nu e text, e titlu repetat
        out.append({"id": i, "sursa": s, "titlu": t, "entitati": e, "disponibil": d, "url": url_canonic(url.get(i)),
                    "original": original_din_url(url.get(i)), "text": tx,
                    "amprenta_titlu": hashlib.sha1(_norm(t or "").encode()).hexdigest()[:12]})
    return out
