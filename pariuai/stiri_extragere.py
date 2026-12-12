"""Extracția structurată a faptului din titlu, examinată pe un lot etichetat orb (mandatul 07 §2.3 + §5; culoarul Știri,
rularea 40, 12.12.2026).

De ce: 07 §2.3 cere de la Qwen3-4B (4 biți, un lucrător, context scurt, JSON constrâns, timeout, fără instrumente și fără
broker) entitatea, evenimentul, fapt / previziune / negare, starea anunțat / confirmat / corectat și o referință textuală
validată în versiunea recepționată, altfel „necunoscut”. Sesiunea principală a instalat modelul (`Qwen/Qwen3-4B-GGUF`
Q4_K_M, sha256 verificat, llama.cpp `llama-completion.exe`) și l-a probat pe un test propriu: JSON 44/44, referință 44/44,
tip 11/14 (sub 80%) → G1-STI-QWEN „indisponibil”. 14 cazuri nu pot spune dacă Qwen e mai bun decât regulile; 07 §5 cere un
lot etichetat independent de modelele evaluate. Acesta e examenul, pe același lot pentru reguli și pentru Qwen:

1. Lotul: cele 295 de titluri distincte ale lotului 2 (construit de aplicație la 12.12 06:01 RO, cu straturile „stare” /
   negative grele), etichetate orb de 3 etichetatori pe TIP (F / P / N / A) și DECIZIE (a / r / m / -), în
   `stiri_extragere_etichete.py` (AMPRENTA a0f4fd5fe72a). Majoritatea = referința.
2. Reperul pe reguli (fixat înainte de a vedea ieșirea lui pe lot): `stiri_stare.stare(titlu)` → TIP = N dacă decizia e
   „respinge”, titlul dezminte sau neagă ceva; altfel P dacă are mărci de previziune; altfel F (regulile nu au „altul”).
   DECIZIE = aproba / respinge / amana / niciuna.
3. Qwen: aplicația pune O lucrare (`LUCRARE`) în coada executantului, resursa „llm” (o singură lucrare de model deodată),
   interpretorul de bază (numai biblioteca standard). Scriptul caută în `D:\\AITrading_lucru\\modele` binarul llama.cpp
   (`llama-completion`, apoi `llama-cli`) și GGUF-ul Qwen3-4B deja descărcat (NICIO descărcare), îi calculează sha256 și îl
   compară cu `manifest_modele.json`; pentru fiecare titlu un proces: context 1.024, `-n 200`, temperatura 0, 4 fire,
   gramatica GBNF (JSON cu câmpuri și valori fixe), raționamentul Qwen3 oprit (`/no_think` + bloc gol), timeout pe titlu.
   Referința („dovada”) și entitatea sunt validate ca subșir al titlului recepționat; altfel „necunoscut”. Ieșirea:
   `rapoarte\\stiri_qwen_extr.json` (parțial la fiecare 20 de titluri, „gata” la sfârșit). `rezultate_qwen.json` al
   sesiunii principale NU e atins (starea G1-STI-QWEN rămâne a ei).
4. Examenul (`PREREG`, scris înainte de orice ieșire Qwen pe lot) → `rapoarte\\stiri_qwen_examen.json`.

Tonul pozitiv nu înseamnă LONG: nimic de aici nu ajunge la direcție, decizii, ordine sau mărimi. Influența pe ordine = 0.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import time
from collections import Counter
from pathlib import Path

VERSIUNE = "stiri-extr-1"
LUCRARE = "stiri_qwen_extr_1"
SCRIPT_NUME = "stiri_qwen_extr.py"
DATE_NUME = "stiri_qwen_extr_date.json"
REZULTAT_NUME = "stiri_qwen_extr.json"
EXAMEN_NUME = "stiri_qwen_examen.json"
PAS_MODEL_S = 3600            # căutarea GGUF-ului pe disc: cel mult o dată pe oră
TIMEOUT_MIN = 240
TIMEOUT_TITLU_S = 150
BOOTSTRAP = 2000
SAMANTA = 20261212

TIP_COD = {"fapt": "F", "previziune": "P", "negare": "N", "altul": "A"}
DEC_COD = {"aproba": "a", "respinge": "r", "amana": "m", "niciuna": "-"}
EVENIMENTE = ("listare", "delistare", "reglementare", "etf", "hack", "rezultate", "achizitie", "parteneriat", "lansare",
              "macro", "pret", "juridic", "altul")
STARI = ("anuntat", "confirmat", "corectat", "necunoscut")

PREREG = {
    "scris": "12.12.2026 ~13:30 ora României, rularea 40, înainte de orice ieșire Qwen pe lot",
    "referinta": "majoritatea celor 3 etichetatori (TIP și DECIZIE), pe toate cele 295 de titluri",
    "trece_daca": {
        "a": "acuratețea TIP a lui Qwen ≥ 0,80",
        "b": "Qwen − reguli pe TIP: limita de jos a intervalului bootstrap 95% (2.000 de reeșantionări pe titluri) > 0",
        "c": "inversiunile de sens (N ↔ F pe TIP, a ↔ r pe DECIZIE) ale lui Qwen ≤ ale regulilor și ≤ 2% din titluri",
        "d": "JSON valid ≥ 98%, dovada validă ≥ 95%, titluri cu ieșire ≥ 95%",
    },
    "verdict": "numai pe rezultatul „gata”; „trece” = a, b, c, d toate. Trecerea NU dă influență: e o propunere pentru "
               "sesiunea principală (G1-STI-QWEN), în umbră, cu examenul prospectiv separat",
}

_ultim = {"model_t": -1e18, "model": None}

PROMPT = (
    "<|im_start|>system\nYou extract structured facts from ONE financial news headline. Use only the headline text. "
    "Answer with JSON only.<|im_end|>\n<|im_start|>user\nFields:\n"
    "- entitate: the main company, asset, person or authority, copied exactly from the headline, or \"necunoscut\".\n"
    "- eveniment: one of listare, delistare, reglementare, etf, hack, rezultate, achizitie, parteneriat, lansare, macro, "
    "pret, juridic, altul.\n"
    "- dovada: the shortest exact span copied from the headline that justifies tip and decizie.\n"
    "- tip: \"fapt\" if the main event already happened or is happening (a price that rose or fell is fapt); "
    "\"previziune\" if it is in the future, planned, expected, rumored, uncertain or a forecast (could, may, will, "
    "expected to, plans to, \"X to do Y\"); \"negare\" if the headline says the main event did NOT happen or was "
    "rejected, refused, denied, blocked, banned, cancelled or failed; \"altul\" for opinion, analysis, guide, list or "
    "no single main event.\n"
    "- decizie: \"aproba\" (approves, authorizes, clears, passes, signs into law), \"respinge\" (rejects, denies, "
    "blocks, bans, vetoes, rules against), \"amana\" (delays, postpones, extends deadline) or \"niciuna\". Mark the "
    "decision even if it is only expected.\n"
    "- stare: \"anuntat\" (announced, planned or filed, not completed), \"confirmat\" (completed or officially "
    "confirmed), \"corectat\" (a correction of an earlier report) or \"necunoscut\".\n"
    "A positive tone does not mean the price will rise. Do not predict prices.\n"
    "Headline: «%s» /no_think<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")

_ALT = lambda xs: " | ".join('"\\"%s\\""' % x for x in xs)        # noqa: E731
GRAMATICA = (
    'root ::= "{" ws "\\"entitate\\":" ws txt "," ws "\\"eveniment\\":" ws ev "," ws "\\"dovada\\":" ws txt "," ws '
    '"\\"tip\\":" ws tip "," ws "\\"decizie\\":" ws dec "," ws "\\"stare\\":" ws st ws "}"\n'
    "ev ::= " + _ALT(EVENIMENTE) + "\n"
    "tip ::= " + _ALT(TIP_COD) + "\n"
    "dec ::= " + _ALT(DEC_COD) + "\n"
    "st ::= " + _ALT(STARI) + "\n"
    'txt ::= "\\"" chr{0,120} "\\""\n'
    'chr ::= [^"\\\\\\x00-\\x1f] | "\\\\" ["\\\\/]\n'
    'ws ::= " "?\n')


# ------------------------------------------------------------------------------------------------ reperul pe reguli
def reguli(titlu: str) -> tuple:
    """(TIP, DECIZIE) după `stiri_stare.stare` (maparea fixată înainte de a vedea ieșirea pe lot)."""
    from .stiri_stare import stare
    s = stare(titlu)
    if s["decizie"] == "respinge" or s["dezminte"] or s["are_negare"]:
        t = "N"
    elif s["previziune"]:
        t = "P"
    else:
        t = "F"
    return t, {"aproba": "a", "respinge": "r", "amana": "m", None: "-"}[s["decizie"]]


def amprenta(titluri) -> str:
    return hashlib.sha256(json.dumps([[a, b] for a, b in titluri], ensure_ascii=False).encode()).hexdigest()[:12]


def etichete():
    """(titluri, majoritate TIP, majoritate DECIZIE, etichetele pe etichetator) sau None dacă modulul lipsește / e invalid."""
    try:
        from . import stiri_extragere_etichete as E
    except Exception:                                   # noqa: BLE001
        return None
    tit = [tuple(x) for x in E.TITLURI]
    if amprenta(tit) != E.AMPRENTA:
        return None
    n = len(tit)
    et = {k: ("".join(E.ETICHETE_TIP[k]), "".join(E.ETICHETE_DECIZIE[k])) for k in sorted(E.ETICHETE_TIP)}
    if any(len(t) != n or len(d) != n for t, d in et.values()):
        return None
    mt = "".join(Counter(et[k][0][i] for k in et).most_common(1)[0][0] for i in range(n))
    md = "".join(Counter(et[k][1][i] for k in et).most_common(1)[0][0] for i in range(n))
    return tit, mt, md, et


def kappa_fleiss(coloane, categorii) -> float:
    n, m = len(coloane[0]), len(coloane)
    tot, p = Counter(), []
    for i in range(n):
        c = Counter(col[i] for col in coloane)
        tot.update(c)
        p.append((sum(v * v for v in c.values()) - m) / (m * (m - 1)))
    pb = sum(p) / n
    pe = sum((tot[k] / (n * m)) ** 2 for k in categorii)
    return (pb - pe) / (1 - pe)


# ------------------------------------------------------------------------------------------------ examenul
def _inversiuni(ref_t, ref_d, t, d) -> int:
    return sum(1 for a, b in zip(ref_t, t) if {a, b} == {"N", "F"}) + \
        sum(1 for a, b in zip(ref_d, d) if {a, b} == {"a", "r"})


def _scor(ref_t, ref_d, t, d) -> dict:
    n = len(ref_t)
    ok_t = sum(a == b for a, b in zip(ref_t, t))
    ok_d = sum(a == b for a, b in zip(ref_d, d))
    cm = Counter(f"{a}>{b}" for a, b in zip(ref_t, t) if a != b)
    f1 = {}
    for c in "arm":
        tp = sum(a == c and b == c for a, b in zip(ref_d, d))
        fp = sum(a != c and b == c for a, b in zip(ref_d, d))
        fn = sum(a == c and b != c for a, b in zip(ref_d, d))
        f1[c] = round(2 * tp / max(2 * tp + fp + fn, 1), 3)
    pe_clasa = {c: [sum(a == c and b == c for a, b in zip(ref_t, t)), sum(a == c for a in ref_t)] for c in "FPNA"}
    return {"n": n, "tip_corect": ok_t, "acuratete_tip": round(ok_t / max(n, 1), 4), "decizie_corecta": ok_d,
            "acuratete_decizie": round(ok_d / max(n, 1), 4), "f1_decizie": f1, "tip_pe_clasa": pe_clasa,
            "inversiuni": _inversiuni(ref_t, ref_d, t, d), "erori_tip": dict(cm.most_common())}


def _bootstrap(ref, a, b, reps=BOOTSTRAP, seed=SAMANTA) -> list:
    """Interval 95% pentru acuratețe(a) − acuratețe(b), reeșantionând titlurile."""
    n = len(ref)
    x = [int(r == u) - int(r == v) for r, u, v in zip(ref, a, b)]
    rng = random.Random(seed)
    m = sorted(sum(x[rng.randrange(n)] for _ in range(n)) / n for _ in range(reps))
    return [round(m[int(0.025 * reps)], 4), round(m[int(0.975 * reps) - 1], 4)]


def examen(rez: dict, et=None) -> dict:
    et = et or etichete()
    if et is None:
        return {"versiune": VERSIUNE, "stare": "fara_etichete"}
    tit, mt, md, pe_et = et
    n = len(tit)
    rt, rd = zip(*[reguli(x[1]) for x in tit])
    rt, rd = "".join(rt), "".join(rd)
    out = {"versiune": VERSIUNE, "stare": "calculat", "amprenta_lot": amprenta(tit), "n_titluri": n,
           "prereg": PREREG, "calculat_la": int(time.time()),
           "acord": {"tip_fleiss": round(kappa_fleiss([v[0] for v in pe_et.values()], "FPNA"), 3),
                     "decizie_fleiss": round(kappa_fleiss([v[1] for v in pe_et.values()], "arm-"), 3),
                     "majoritate_tip": dict(Counter(mt)), "majoritate_decizie": dict(Counter(md))},
           "reguli": _scor(mt, md, rt, rd),
           "reguli_pe_etichetator": {k: _scor(v[0], v[1], rt, rd)["acuratete_tip"] for k, v in pe_et.items()}}
    q = {str(r.get("id")): r for r in (rez.get("rezultate") or [])}
    ok = [i for i, (id_, _) in enumerate(tit) if id_ in q and q[id_].get("json_ok")]
    out["qwen_rulare"] = {k: rez.get(k) for k in ("stare", "motiv", "model", "sha256", "sha256_manifest", "binar",
                                                   "varianta", "latenta_ms_p50", "latenta_ms_p95", "articole_ora",
                                                   "pornit_la", "terminat_la", "versiune_script")}
    acop = sum(1 for id_, _ in tit if id_ in q) / max(n, 1)
    json_ok = sum(1 for id_, _ in tit if q.get(id_, {}).get("json_ok")) / max(n, 1)
    dov_ok = sum(1 for i in ok if q[tit[i][0]].get("dovada_ok")) / max(len(ok), 1)
    if not q:
        out["stare"] = "fara_iesire_qwen"
        out["verdict"] = "nedecis"
        return out
    # titlu fără JSON valid = TIP „?” / DECIZIE „?” (greșit, nu exclus)
    qt = "".join(TIP_COD.get(q.get(id_, {}).get("tip"), "?") if q.get(id_, {}).get("json_ok") else "?" for id_, _ in tit)
    qd = "".join(DEC_COD.get(q.get(id_, {}).get("decizie"), "?") if q.get(id_, {}).get("json_ok") else "?"
                 for id_, _ in tit)
    sq = _scor(mt, md, qt, qd)
    out["qwen"] = sq
    out["qwen_pe_etichetator"] = {k: _scor(v[0], v[1], qt, qd)["acuratete_tip"] for k, v in pe_et.items()}
    out["qwen_calitate"] = {"titluri_cu_iesire": round(acop, 4), "json_valid": round(json_ok, 4),
                            "dovada_valida": round(dov_ok, 4),
                            "entitate_valida": round(sum(1 for i in ok if q[tit[i][0]].get("entitate_ok")) / max(len(ok), 1), 4),
                            "stare": dict(Counter(q[tit[i][0]].get("stare") for i in ok)),
                            "eveniment": dict(Counter(q[tit[i][0]].get("eveniment") for i in ok).most_common())}
    iv = _bootstrap(mt, qt, rt)
    out["qwen_minus_reguli_tip"] = {"delta": round((sq["tip_corect"] - out["reguli"]["tip_corect"]) / n, 4), "ic95": iv}
    # explorator (NU verdict): Qwen pe TIP + regulile pe DECIZIE
    out["explorator_qwen_tip_reguli_decizie"] = _scor(mt, md, qt, rd)
    lim_inv = 0.02 * n
    crit = {"a": sq["acuratete_tip"] >= 0.80, "b": iv[0] > 0,
            "c": sq["inversiuni"] <= out["reguli"]["inversiuni"] and sq["inversiuni"] <= lim_inv,
            "d": json_ok >= 0.98 and dov_ok >= 0.95 and acop >= 0.95}
    out["criterii"] = crit
    if rez.get("stare") != "gata":
        out["stare"] = "partial"
        out["verdict"] = "nedecis (rezultat parțial)"
    else:
        out["verdict"] = "trece" if all(crit.values()) else "nu trece"
    out["exemple_erori"] = [{"titlu": tit[i][1], "majoritate": mt[i] + md[i], "qwen": qt[i] + qd[i], "reguli": rt[i] + rd[i],
                             "dovada": q.get(tit[i][0], {}).get("dovada")}
                            for i in range(n) if qt[i] != mt[i]][:25]
    return out


# ------------------------------------------------------------------------------------------------ lucrarea Qwen
SCRIPT = r'''"""stiri_qwen_extr (culoarul Știri, rularea 40): extracția structurată cu Qwen3-4B (GGUF deja descărcat, llama.cpp deja
instalat) pe lotul etichetat al examenului 07 §2.3. Scris de aplicație (pariuai/stiri_extragere.py). NICIO descărcare, nicio
rețea, niciun instrument, niciun broker. Ieșire: rapoarte/stiri_qwen_extr.json (+ modele/rezultate_stiri_qwen_extr.json)."""
import hashlib, json, os, re, subprocess, sys, time

SARIT = ("env_", "pipcache", "pip_cache", "temp", "tmp", "__pycache__", "lucrari")
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass


def jurnal(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def inventar(modele):
    gguf, binare = [], []
    for rad, dirs, files in os.walk(modele):
        dirs[:] = [d for d in dirs if not d.lower().startswith(SARIT)]
        for f in files:
            fl = f.lower()
            if fl.endswith(".gguf"):
                gguf.append(os.path.join(rad, f))
            elif fl in ("llama-completion.exe", "llama-completion", "llama-cli.exe", "llama-cli"):
                binare.append(os.path.join(rad, f))
    return gguf, binare


def alege_model(gguf):
    q = [p for p in gguf if "qwen3" in os.path.basename(p).lower() and "4b" in os.path.basename(p).lower()]
    q.sort(key=lambda p: (0 if "q4_k_m" in p.lower() else 1, 0 if "instruct" in p.lower() else 1, len(p)))
    return q[0] if q else None


def alege_binar(binare):
    binare = sorted(binare, key=lambda p: (0 if "completion" in os.path.basename(p).lower() else 1, len(p)))
    return binare[0] if binare else None


def manifest_sha(modele, fisier):
    try:
        man = json.load(open(os.path.join(modele, "manifest_modele.json"), encoding="utf-8"))
    except Exception:
        return None, None
    base = os.path.basename(fisier).lower()
    def umbla(x, cale=""):
        if isinstance(x, dict):
            txt = json.dumps(x, ensure_ascii=False).lower()
            if base in txt:
                for k in ("sha256", "suma", "sha", "checksum"):
                    v = x.get(k)
                    if isinstance(v, str) and len(v) == 64:
                        return v.lower(), {kk: x.get(kk) for kk in ("depozit", "repo", "revizie", "revision", "licenta", "license") if kk in x}
                for v in x.values():
                    r = umbla(v)
                    if r[0]:
                        return r
        elif isinstance(x, list):
            for v in x:
                r = umbla(v)
                if r[0]:
                    return r
        return None, None
    return umbla(man)


def scoate_json(text):
    """Ultimul obiect JSON echilibrat din ieșire."""
    ultim = None
    i = 0
    while True:
        a = text.find("{", i)
        if a < 0:
            return ultim
        adanc, j, sir, esc = 0, a, False, False
        while j < len(text):
            c = text[j]
            if sir:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    sir = False
            elif c == '"':
                sir = True
            elif c == "{":
                adanc += 1
            elif c == "}":
                adanc -= 1
                if adanc == 0:
                    try:
                        ultim = json.loads(text[a:j + 1])
                    except Exception:
                        pass
                    break
            j += 1
        i = a + 1


def norm(s):
    return re.sub(r"\s+", " ", (s or "").replace("\u2019", "'").replace("\u2018", "'")).strip().lower()


def main():
    modele = os.path.dirname(os.path.abspath(__file__))
    date = json.load(open(os.path.join(modele, sys.argv[1] if len(sys.argv) > 1 else "stiri_qwen_extr_date.json"),
                          encoding="utf-8"))
    proiect = os.environ.get("AITRADING_PROIECT") or os.path.join(os.path.dirname(os.path.dirname(modele)), "AITrading")
    lucru = os.path.join(modele, "temp_stiri_qwen")
    os.makedirs(lucru, exist_ok=True)
    out = {"versiune_script": date.get("versiune"), "lucrare": date.get("lucrare"), "amprenta_lot": date.get("amprenta_lot"),
           "pornit_la": int(time.time()), "stare": "pornit", "rezultate": []}

    def scrie(final=False):
        for d in (os.path.join(proiect, "rapoarte"), modele):
            try:
                os.makedirs(d, exist_ok=True)
                f = os.path.join(d, "stiri_qwen_extr.json" if d != modele else "rezultate_stiri_qwen_extr.json")
                tmp = f + ".tmp"
                with open(tmp, "w", encoding="utf-8") as fh:
                    json.dump(out, fh, ensure_ascii=False, indent=1)
                os.replace(tmp, f)
            except Exception as e:
                jurnal("nu pot scrie", d, repr(e))

    gguf, binare = inventar(modele)
    out["inventar"] = {"gguf": [os.path.relpath(p, modele) for p in gguf][:30],
                       "binare": [os.path.relpath(p, modele) for p in binare][:30]}
    model = date.get("model_test") or alege_model(gguf)
    exe = date.get("comanda_test") or ([alege_binar(binare)] if alege_binar(binare) else None)
    if not model or not exe:
        out["stare"] = "eroare"
        out["motiv"] = "lipsește " + ("GGUF-ul Qwen3-4B" if not model else "binarul llama.cpp") + " în modele\\ (nicio descărcare)"
        out["continut_modele"] = sorted(os.listdir(modele))[:80]
        jurnal(out["motiv"])
        scrie(True)
        return 2
    out["model"] = os.path.relpath(model, modele) if not date.get("model_test") else os.path.basename(model)
    out["binar"] = os.path.basename(exe[-1])
    jurnal("model", out["model"], "binar", exe)
    t0 = time.time()
    out["sha256"] = sha256(model)
    out["sha256_s"] = round(time.time() - t0, 1)
    ms, meta = manifest_sha(modele, model)
    out["sha256_manifest"] = ms
    out["manifest"] = meta
    out["sha256_potrivit"] = (ms == out["sha256"]) if ms else None
    if ms and ms != out["sha256"]:
        out["stare"] = "eroare"
        out["motiv"] = "sha256 diferit de manifest: modelul NU se folosește"
        scrie(True)
        return 3
    gram = os.path.join(lucru, "schema.gbnf")
    with open(gram, "w", encoding="utf-8") as fh:
        fh.write(date["gramatica"])
    baza = ["-m", model, "-n", "200", "-c", "1024", "-t", str(date.get("fire", 4)), "--temp", "0", "--seed", "1"]
    # A / B cu gramatica GBNF (JSON constrâns); C / D fără ea (dacă versiunea llama.cpp nu acceptă gramatica sau un
    # argument), cu JSON-ul scos din text și validat la fel — varianta folosită e scrisă în rezultat
    g = ["--grammar-file", gram]
    variante = [("A", g + ["--no-display-prompt", "-no-cnv"]), ("B", g + ["--no-display-prompt"]),
                ("C", ["--no-display-prompt", "-no-cnv"]), ("D", [])]
    varianta = None
    lat = []
    titluri = date["titluri"]
    for k, (id_, titlu) in enumerate(titluri):
        pf = os.path.join(lucru, "prompt.txt")
        with open(pf, "w", encoding="utf-8") as fh:
            fh.write(date["prompt"].replace("%s", titlu.replace("«", '"').replace("»", '"'), 1))
        rez = {"id": id_, "json_ok": False}
        incercari = [v for v in variante if varianta is None or v[0] == varianta]
        for nume, extra in incercari:
            cmd = list(exe) + baza + ["-f", pf] + extra
            t1 = time.time()
            try:
                p = subprocess.run(cmd, capture_output=True, timeout=date.get("timeout_titlu_s", 150),
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                iesire = p.stdout.decode("utf-8", "replace")
                cod = p.returncode
                eroare = p.stderr.decode("utf-8", "replace")[-400:]
            except subprocess.TimeoutExpired:
                iesire, cod, eroare = "", -9, "timeout"
            dur = int((time.time() - t1) * 1000)
            j = scoate_json(iesire) if cod == 0 else None
            if j is None and varianta is None and nume != incercari[-1][0]:
                jurnal("varianta", nume, "cod", cod, eroare[-200:].replace("\n", " | "))
                continue
            if j is not None and varianta is None:
                varianta = nume
                out["varianta"] = nume
                out["comanda"] = [os.path.basename(exe[-1])] + baza[2:] + extra
                out["gramatica_folosita"] = "--grammar-file" in extra
            rez["ms"] = dur
            lat.append(dur)
            if j is None:
                rez["cod"] = cod
                rez["brut"] = (iesire[-300:] or eroare[-300:])
            else:
                rez["json_ok"] = all(x in j for x in ("tip", "decizie", "stare", "entitate", "eveniment", "dovada"))
                for x in ("tip", "decizie", "stare", "entitate", "eveniment", "dovada"):
                    rez[x] = j.get(x)
                tn = norm(titlu)
                dv = norm(j.get("dovada"))
                rez["dovada_ok"] = bool(dv) and len(dv) >= 3 and dv in tn
                en = norm(j.get("entitate"))
                rez["entitate_ok"] = en == "necunoscut" or (bool(en) and en in tn)
                if not rez["dovada_ok"]:
                    rez["dovada"] = "necunoscut"
                if not rez["entitate_ok"]:
                    rez["entitate"] = "necunoscut"
            break
        out["rezultate"].append(rez)
        if (k + 1) % 20 == 0:
            out["stare"] = "partial"
            out["facute"] = k + 1
            scrie()
            jurnal(k + 1, "/", len(titluri))
    s = sorted(lat)
    out["latenta_ms_p50"] = s[len(s) // 2] if s else None
    out["latenta_ms_p95"] = s[min(len(s) - 1, int(0.95 * len(s)))] if s else None
    out["articole_ora"] = round(3600_000 / (sum(lat) / len(lat)), 1) if lat else None
    out["json_valid"] = f"{sum(r['json_ok'] for r in out['rezultate'])}/{len(titluri)}"
    out["dovada_valida"] = f"{sum(bool(r.get('dovada_ok')) for r in out['rezultate'])}/{len(titluri)}"
    out["terminat_la"] = int(time.time())
    out["stare"] = "gata" if varianta else "eroare"
    if not varianta:
        out["motiv"] = "nicio variantă de comandă n-a produs JSON (vezi `brut` / jurnalul)"
    scrie(True)
    jurnal("gata", out["json_valid"], out["dovada_valida"], "p50", out["latenta_ms_p50"])
    return 0 if varianta else 4


if __name__ == "__main__":
    sys.exit(main())
'''


def date_lucrare(et=None) -> dict:
    et = et or etichete()
    tit = et[0]
    return {"versiune": VERSIUNE, "lucrare": LUCRARE, "amprenta_lot": amprenta(tit), "titluri": [list(x) for x in tit],
            "prompt": PROMPT, "gramatica": GRAMATICA, "fire": 4, "timeout_titlu_s": TIMEOUT_TITLU_S}


def _scrie(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, p)


def _citeste(p: Path) -> dict:
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except Exception:                                   # noqa: BLE001
        return {}


def are_model(modele: Path, acum: float) -> bool:
    """Există un GGUF Qwen3-4B în modele\\ (fără env_*)? Căutare pe disc cel mult o dată pe PAS_MODEL_S."""
    if _ultim["model"] is not None and acum - _ultim["model_t"] < PAS_MODEL_S and _ultim.get("dosar") == str(modele):
        return _ultim["model"]
    gasit = False
    for rad, dirs, files in os.walk(modele):
        dirs[:] = [d for d in dirs if not d.lower().startswith(("env_", "pipcache", "pip_cache", "temp", "tmp",
                                                                 "__pycache__", "lucrari"))]
        if any(f.lower().endswith(".gguf") and "qwen3" in f.lower() and "4b" in f.lower() for f in files):
            gasit = True
            break
    _ultim.update(model=gasit, model_t=acum, dosar=str(modele))
    return gasit


def pune_lucrarea(rad: Path, acum: float, et=None) -> dict:
    """O singură lucrare (id fix, fără dubluri; o lucrare terminată / respinsă nu se repune: un eșec se repară cu un id
    nou, în cod)."""
    rad = Path(rad)
    modele = rad / "modele"
    luc = rad / "lucrari"
    for d in ("coada", "in_lucru", "gata", "respinse"):
        f = luc / d / f"{LUCRARE}.json"
        if f.exists():
            j = _citeste(f)
            return {"stare": {"coada": "in_coada", "in_lucru": "ruleaza", "gata": "terminata", "respinse": "respinsa"}[d],
                    "cod": j.get("cod"), "motiv": j.get("motiv")}
    _scrie(modele / SCRIPT_NUME, SCRIPT)
    _scrie(modele / DATE_NUME, date_lucrare(et))
    _scrie(luc / "coada" / f"{LUCRARE}.json",
           {"id": LUCRARE, "script": SCRIPT_NUME, "python": "sistem", "resursa": "llm", "args": [DATE_NUME],
            "timeout_min": TIMEOUT_MIN, "pus_de": "culoarul Știri (aplicația), rularea 40",
            "descriere": "07 §2.3: extracția Qwen3-4B (GGUF deja instalat, fără descărcare) pe lotul etichetat orb "
                         "(295 de titluri), comparată cu regulile", "pus_la": acum})
    return {"stare": "pus_in_coada", "id": LUCRARE}


def pas(store=None, rad: Path | None = None, rapoarte: Path | None = None, acum: float | None = None) -> dict:
    """Din `stiri_minilm.pas` (o dată la 2 min, numai pe baza reală): pune lucrarea dacă există etichetele și modelul;
    când rezultatul e „gata” (sau parțial), scrie examenul (o dată pe rezultat)."""
    acum = time.time() if acum is None else acum
    if rad is None or rapoarte is None:
        return {"stare": "nu_e_baza_aplicatiei"}
    rad, rapoarte = Path(rad), Path(rapoarte)
    et = etichete()
    if et is None:
        return {"stare": "fara_etichete"}
    am = amprenta(et[0])
    rez = _citeste(rapoarte / REZULTAT_NUME)
    if rez.get("amprenta_lot") != am:
        rez = {}
    if not rez or rez.get("stare") in ("pornit",):
        if not (rad / "modele").is_dir():
            return {"stare": "fara_dosar_modele"}
        if not are_model(rad / "modele", acum):
            return {"stare": "fara_model"}
        return pune_lucrarea(rad, acum, et)
    if rez.get("stare") == "eroare":
        return {"stare": "eroare_lucrare", "motiv": rez.get("motiv")}
    ex = _citeste(rapoarte / EXAMEN_NUME)
    cheie = f"{rez.get('stare')}:" + hashlib.sha256(json.dumps(rez.get("rezultate") or [], sort_keys=True,
                                                                  ensure_ascii=False).encode()).hexdigest()[:16]
    if ex.get("versiune") == VERSIUNE and ex.get("cheie_rezultat") == cheie:
        return {"stare": "examen_gata", "verdict": ex.get("verdict")}
    ex = examen(rez, et)
    ex["cheie_rezultat"] = cheie
    _scrie(rapoarte / EXAMEN_NUME, ex)
    return {"stare": "examen_scris", "verdict": ex.get("verdict")}
